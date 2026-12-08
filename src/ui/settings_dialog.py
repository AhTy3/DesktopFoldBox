"""
SettingsDialog - 设置对话框

从 desktop_layer.py 提取的独立 QDialog。
"""

from src.ui.donation_dialog import show_donation
import os
import logging

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QDialog,
    QLineEdit, QFormLayout, QSlider, QComboBox, QScrollArea,
    QMessageBox, QSpinBox, QCheckBox,
    QListWidget, QStackedWidget,
)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices

from src.ui.style_helper import StyleHelper
from src.version import __version__
from src.core.box_model import BoxesConfig
from src.utils.paths import get_config_path
from src.ui.settings_theme import ThemeSettingsWidget
from src.ui.settings_drawer import DrawerSettingsWidget
from src.ui.settings_layout import LayoutSettingsWidget
from src.ui.auto_filing_widget import AutoFilingSettingsWidget

logger = logging.getLogger(__name__)


class SettingsDialog(QDialog):
    """设置对话框（完整版）"""

    _PAGE_INFO = (
        ("界面", "调整主题、透明度和文件图标的呈现方式"),
        ("交互与布局", "控制悬停展开、吸附和抽屉的工作节奏"),
        ("收纳与安全", "管理自动归纳、删除确认和回收站行为"),
        ("存储", "查看、迁移和打开盒子的真实存储位置"),
        ("高级", "管理托盘、配置目录和首次设置入口"),
    )

    def __init__(self, config: BoxesConfig, app_settings: dict = None, parent=None, history_service=None):
        super().__init__(parent)
        self.config = config
        self._settings = dict(app_settings or {})
        self._history = history_service
        self._boxes_reconfigured = False
        self._pending_boxes = None
        self._storage_migration_requested = False
        self.setWindowTitle(f"DesktopFoldBox 设置 v{__version__}")
        StyleHelper.fit_dialog_to_screen(self, 720, 640, min_width=540, min_height=420)
        self.setStyleSheet(
            f"{StyleHelper.dialog_style()} "
            f"{StyleHelper.settings_input_style()} "
            f"{StyleHelper.settings_panel_style()}"
        )
        self._new_storage_root = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 16, 22, 12)
        outer.setSpacing(8)

        title = QLabel(f"桌面折叠盒 设置  v{__version__}")
        title.setStyleSheet(StyleHelper.heading_style(17))
        outer.addWidget(title)
        intro = QLabel("把显示、交互和收纳方式调成适合你的桌面工作流")
        intro.setObjectName("settingsIntro")
        outer.addWidget(intro)

        body = QHBoxLayout()
        body.setSpacing(10)

        self._nav = QListWidget()
        self._nav.setObjectName("settingsNav")
        self._nav.setFixedWidth(138)
        self._nav.setStyleSheet(StyleHelper.nav_style())
        for text in ("界面", "交互与布局", "收纳与安全", "存储", "高级"):
            self._nav.addItem(text)
        self._nav.setCurrentRow(0)

        self._search_edit = QLineEdit()
        self._search_edit.setObjectName("settingsSearch")
        self._search_edit.setPlaceholderText("搜索设置…")
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.setMinimumHeight(30)

        self._stack = QStackedWidget()
        self._stack.setObjectName("settingsPageStack")
        self._stack.addWidget(self._build_page_show())
        self._stack.addWidget(self._build_page_interact())
        self._stack.addWidget(self._build_page_filing())
        self._stack.addWidget(self._build_page_storage())
        self._stack.addWidget(self._build_page_advanced())

        page_content = QVBoxLayout()
        page_content.setSpacing(8)
        self._page_title = QLabel()
        self._page_title.setObjectName("settingsPageTitle")
        self._page_hint = QLabel()
        self._page_hint.setObjectName("settingsPageHint")
        page_content.addWidget(self._page_title)
        page_content.addWidget(self._page_hint)
        page_content.addWidget(self._stack, 1)
        self._nav.currentRowChanged.connect(self._on_page_changed)
        self._on_page_changed(0)

        nav_column = QVBoxLayout()
        nav_column.setSpacing(6)
        nav_column.addWidget(self._search_edit)
        nav_column.addWidget(self._nav)
        body.addLayout(nav_column)
        body.addLayout(page_content, 1)
        outer.addLayout(body, 1)

        # 底部：恢复默认（左下角隔离） / 状态提示 / 取消 / 保存
        btn_layout = QHBoxLayout()
        self.btn_restore_defaults = QPushButton("恢复默认")
        self.btn_restore_defaults.setMinimumSize(80, 34)
        self.btn_restore_defaults.setAutoDefault(False)
        self.btn_restore_defaults.setStyleSheet(StyleHelper.secondary_button_style())
        self.btn_restore_defaults.clicked.connect(self._reset_to_defaults)
        btn_layout.addWidget(self.btn_restore_defaults)
        self._save_state_label = QLabel("修改后点击“保存”生效")
        self._save_state_label.setObjectName("settingsSaveState")
        btn_layout.addWidget(self._save_state_label)
        btn_layout.addStretch()
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setMinimumSize(80, 34)
        self.btn_cancel.setAutoDefault(False)
        self.btn_cancel.setStyleSheet(StyleHelper.cancel_button_style())
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)
        self.btn_save = QPushButton("保存")
        self.btn_save.setMinimumSize(80, 34)
        self.btn_save.setAutoDefault(False)
        self.btn_save.setStyleSheet(StyleHelper.save_button_style())
        self.btn_save.clicked.connect(self._validate_and_accept)
        btn_layout.addWidget(self.btn_save)
        outer.addLayout(btn_layout)

        # QComboBox 弹出列表是独立视图，须直接绑定样式以免继承深色调色板。
        popup_style = StyleHelper.settings_combo_popup_style()
        for combo in self.findChildren(QComboBox):
            combo.view().setStyleSheet(popup_style)
        self._bind_change_feedback()
        from src.ui.settings_search import SettingsResetController, SettingsSearchController

        self._search_controller = SettingsSearchController(self)
        self._search_edit.textChanged.connect(self._search_controller.apply_filter)
        self._reset_controller = SettingsResetController(self)

    def _reset_to_defaults(self):
        """恢复所有可映射设置项到出厂默认值（二次确认，保存后生效）。"""
        reply = QMessageBox.question(
            self,
            "确认恢复默认",
            "确定要将当前设置恢复为出厂默认值吗？\n（恢复后需点击“保存”才会写入配置）",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        changed = self._reset_controller.reset()
        if changed:
            self._mark_settings_dirty()
            self._show_status(f"已恢复 {len(changed)} 项默认值，点击“保存”生效")

    def _show_status(self, text: str):
        self._save_state_label.setText(text)

    def _on_page_changed(self, index: int):
        """切换分类时同步页面标题和说明，降低导航认知成本。"""
        index = max(0, min(index, len(self._PAGE_INFO) - 1))
        title, hint = self._PAGE_INFO[index]
        self._stack.setCurrentIndex(index)
        self._page_title.setText(title)
        self._page_hint.setText(hint)

    def _bind_change_feedback(self):
        """给设置控件接入轻量未保存提示，不改变保存时机。"""
        for widget in self.findChildren(QCheckBox):
            widget.stateChanged.connect(lambda *_: self._mark_settings_dirty())
        for widget in self.findChildren(QComboBox):
            widget.currentIndexChanged.connect(lambda *_: self._mark_settings_dirty())
        for widget in self.findChildren(QLineEdit):
            widget.textChanged.connect(lambda *_: self._mark_settings_dirty())
        for widget in self.findChildren(QSlider) + self.findChildren(QSpinBox):
            widget.valueChanged.connect(lambda *_: self._mark_settings_dirty())

    def _mark_settings_dirty(self):
        self._save_state_label.setText("有未保存更改 · 点击“保存”应用")

    # ---- 分类页容器 ----

    def _new_page(self):
        """返回 (页面QWidget, 页内QFormLayout)，页内可滚动。"""
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setStyleSheet("QScrollArea{background:transparent;}")
        inner = QWidget()
        inner.setStyleSheet("background:transparent;")
        form = QFormLayout(inner)
        form.setSpacing(9)
        form.setContentsMargins(0, 6, 0, 6)
        scroll.setWidget(inner)
        lay.addWidget(scroll)
        return w, form

    # ---- 界面 ----
    def _build_page_show(self):
        w, form = self._new_page()
        chk = StyleHelper.checkbox_style()

        self.theme_widget = ThemeSettingsWidget(self._settings)
        form.addRow(self.theme_widget)

        self.default_opacity_slider, self.default_opacity_label, opacity_row = \
            self._make_slider_row(30, 100, int(self._settings.get("default_opacity", 0.85) * 100), "%")
        form.addRow("默认透明度:", opacity_row)

        self.icon_size_slider, self.icon_size_label, icon_row = \
            self._make_slider_row(24, 96, self._settings.get("icon_size", 48), "px", tick_interval=8)
        form.addRow("图标尺寸:", icon_row)

        self.filename_lines_combo = QComboBox()
        self.filename_lines_combo.addItems(["1 行", "2 行", "3 行"])
        self.filename_lines_combo.setCurrentIndex(max(0, min(2, self._settings.get("filename_lines", 1) - 1)))
        self.filename_lines_combo.setMinimumHeight(32)
        form.addRow("文件名行数:", self.filename_lines_combo)

        self.icon_follow_check = QCheckBox("文件图标跟随盒子透明度")
        self.icon_follow_check.setStyleSheet(chk)
        icon_follow = self._settings.get("icon_follow_opacity", False)
        if not icon_follow:
            icon_follow = (self._settings.get("opacity_mode", "background") == "window")
        self.icon_follow_check.setChecked(icon_follow)
        form.addRow("透明度模式:", self.icon_follow_check)

        self.show_count_check = QCheckBox("标题栏显示文件数量")
        self.show_count_check.setStyleSheet(chk)
        self.show_count_check.setChecked(self._settings.get("show_file_count", True))
        form.addRow("文件数量:", self.show_count_check)
        return w

    # ---- 交互与布局 ----
    def _build_page_interact(self):
        w, form = self._new_page()
        chk = StyleHelper.checkbox_style()

        z_layout = QHBoxLayout()
        z_layout.setSpacing(10)
        self.z_order_combo = QComboBox()
        self.z_order_combo.addItems(["智能 (smart)", "桌面层 (desktop)", "浮动置顶 (floating)"])
        z_mode = self._settings.get("z_order_mode", "smart")
        self.z_order_combo.setCurrentIndex({"smart": 0, "desktop": 1, "floating": 2}.get(z_mode, 0))
        self.z_order_combo.setMinimumHeight(32)
        self.z_order_combo.setMinimumWidth(200)
        self.z_order_combo.setStyleSheet(StyleHelper.settings_combo_style())
        z_layout.addWidget(self.z_order_combo)
        z_layout.addStretch()
        form.addRow("显示层级模式:", z_layout)

        self.auto_collapse_spin = QSpinBox()
        self.auto_collapse_spin.setRange(0, 10)
        self.auto_collapse_spin.setValue(self._settings.get("auto_collapse_delay_ms", 1000) // 1000)
        self.auto_collapse_spin.setSuffix(" 秒")
        self.auto_collapse_spin.setMinimumHeight(32)
        form.addRow("自动折叠延迟:", self.auto_collapse_spin)

        self.temp_show_slider, self.temp_show_label, temp_row = \
            self._make_slider_row(3, 15, self._settings.get("temp_show_seconds", 5), " 秒", tick_interval=1)
        form.addRow("临时显示时长:", temp_row)

        self.hover_expand_check = QCheckBox("鼠标悬停自动展开盒子")
        self.hover_expand_check.setStyleSheet(chk)
        self.hover_expand_check.setChecked(self._settings.get("hover_expand_enabled", True))
        form.addRow("悬停展开:", self.hover_expand_check)

        self.auto_pending_check = QCheckBox("外部拖出后自动移入待确认区")
        self.auto_pending_check.setStyleSheet(chk)
        self.auto_pending_check.setChecked(self._settings.get("outbox_auto_pending", False))
        form.addRow("拖出行为:", self.auto_pending_check)

        self.folder_first_check = QCheckBox("文件夹优先显示")
        self.folder_first_check.setStyleSheet(chk)
        self.folder_first_check.setChecked(self._settings.get("folder_first", True))
        form.addRow("排序:", self.folder_first_check)
        self.recent_first_check = QCheckBox("最近修改的文件置顶")
        self.recent_first_check.setStyleSheet(chk)
        self.recent_first_check.setChecked(self._settings.get("recent_first", False))
        form.addRow("", self.recent_first_check)

        self.drawer_widget = DrawerSettingsWidget(self._settings)
        form.addRow(self.drawer_widget)
        self.layout_widget = LayoutSettingsWidget(self._settings)
        form.addRow(self.layout_widget)
        return w

    # ---- 收纳与安全 ----
    def _build_page_filing(self):
        w, form = self._new_page()
        chk = StyleHelper.checkbox_style()

        sec1 = QLabel("📥 收件箱")
        sec1.setStyleSheet(StyleHelper.section_title_style())
        form.addRow(sec1)
        self.inbox_threshold_slider, self.inbox_threshold_label, ib_row = \
            self._make_slider_row(5, 100, self._settings.get("inbox_file_threshold", 20), " 项", tick_interval=5)
        form.addRow("阈值提醒:", ib_row)

        sec2 = QLabel("🗂 自动归纳")
        sec2.setStyleSheet(StyleHelper.section_title_style())
        form.addRow(sec2)
        self.auto_filing_widget = AutoFilingSettingsWidget(self.config, self._settings)
        form.addRow(self.auto_filing_widget)

        sec3 = QLabel("🛡 回收站")
        sec3.setStyleSheet(StyleHelper.section_title_style())
        form.addRow(sec3)
        self.enable_delete_check = QCheckBox("启用盒内「清空至回收站」")
        self.enable_delete_check.setStyleSheet(chk)
        self.enable_delete_check.setChecked(self._settings.get("enable_inbox_delete", True))
        form.addRow("盒内删除:", self.enable_delete_check)
        self.confirm_delete_check = QCheckBox("删除前显示确认对话框")
        self.confirm_delete_check.setStyleSheet(chk)
        self.confirm_delete_check.setChecked(self._settings.get("confirm_before_delete", True))
        form.addRow("删除确认:", self.confirm_delete_check)
        self.delete_mode_combo = QComboBox()
        self.delete_mode_combo.addItems(["应用回收站 (trash)", "系统回收站 (recycle)"])
        dm = self._settings.get("default_delete_mode", "trash")
        self.delete_mode_combo.setCurrentIndex(0 if dm == "trash" else 1)
        self.delete_mode_combo.setMinimumHeight(32)
        form.addRow("删除模式:", self.delete_mode_combo)
        self.btn_open_trash = QPushButton("打开回收站...")
        self.btn_open_trash.setStyleSheet(StyleHelper.primary_button_style())
        self.btn_open_trash.clicked.connect(self._open_trash_manager)
        form.addRow("管理:", self.btn_open_trash)
        return w

    # ---- 存储 ----
    def _build_page_storage(self):
        w, form = self._new_page()
        self.root_dir_edit = QLineEdit(self.config.root_dir)
        self.root_dir_edit.setMinimumHeight(34)
        form.addRow("根目录:", self.root_dir_edit)

        self.storage_root_label = QLabel(self._settings.get("storage_root", self._settings.get("root_dir", "D:\\桌面折叠盒")))
        self.storage_root_label.setStyleSheet(StyleHelper.settings_storage_label_style())
        self.storage_root_label.setWordWrap(True)
        form.addRow("当前路径:", self.storage_root_label)

        storage_btn_layout = QHBoxLayout()
        storage_btn_layout.setSpacing(6)
        self.btn_change_storage = QPushButton("更改存储位置...")
        self.btn_change_storage.setMinimumHeight(30)
        self.btn_change_storage.setStyleSheet(StyleHelper.secondary_button_style())
        self.btn_change_storage.clicked.connect(self._change_storage_root)
        storage_btn_layout.addWidget(self.btn_change_storage)
        self.btn_open_storage = QPushButton("打开存储目录")
        self.btn_open_storage.setMinimumHeight(30)
        self.btn_open_storage.setStyleSheet(StyleHelper.secondary_button_style())
        self.btn_open_storage.clicked.connect(self._open_storage_dir)
        storage_btn_layout.addWidget(self.btn_open_storage)
        self.btn_migrate_storage = QPushButton("保存时执行迁移")
        self.btn_migrate_storage.setMinimumHeight(30)
        self.btn_migrate_storage.setStyleSheet(StyleHelper.migrate_button_style())
        self.btn_migrate_storage.clicked.connect(self._migrate_storage)
        storage_btn_layout.addWidget(self.btn_migrate_storage)
        form.addRow("操作:", storage_btn_layout)
        return w

    # ---- 高级 ----
    def _build_page_advanced(self):
        w, form = self._new_page()
        chk = StyleHelper.checkbox_style()

        self.show_tray_check = QCheckBox("显示系统托盘图标")
        self.show_tray_check.setStyleSheet(chk)
        self.show_tray_check.setChecked(self._settings.get("show_tray_icon", True))
        form.addRow("系统托盘:", self.show_tray_check)

        self.desktop_compatibility_check = QCheckBox("Win+D 安全兼容模式")
        self.desktop_compatibility_check.setChecked(
            self._settings.get("desktop_compatibility_mode", False),
        )
        self.desktop_compatibility_check.setToolTip(
            "启用后只根据盒子可见性变化判断是否恢复，适用于显示桌面行为异常的系统。",
        )
        form.addRow(self.desktop_compatibility_check)

        root_ok = os.path.isdir(self.config.root_dir)
        stats = QLabel(f"盒子: {len(self.config.boxes)}  目录: {'OK' if root_ok else '!'}")
        stats.setStyleSheet(StyleHelper.settings_stats_style())
        form.addRow("状态:", stats)

        btn = QHBoxLayout()
        btn.setSpacing(6)
        b1 = QPushButton("配置目录")
        b1.setFixedHeight(30)
        b1.setStyleSheet(StyleHelper.secondary_button_style())
        b1.clicked.connect(self._open_config_dir)
        btn.addWidget(b1)
        b2 = QPushButton("盒子根目录")
        b2.setFixedHeight(30)
        b2.setStyleSheet(StyleHelper.secondary_button_style())
        b2.clicked.connect(self._open_box_root)
        btn.addWidget(b2)
        b3 = QPushButton("首次设置向导")
        b3.setFixedHeight(30)
        b3.setStyleSheet(StyleHelper.first_run_button_style())
        b3.clicked.connect(self._reopen_first_run_wizard)
        btn.addWidget(b3)
        b4 = QPushButton("☕ 赞助作者")
        b4.setFixedHeight(30)
        b4.setStyleSheet(StyleHelper.donate_button_style())
        b4.clicked.connect(self._show_donation)
        btn.addWidget(b4)
        form.addRow("工具:", btn)
        from src.ui.backup_buttons import backup_buttons

        form.addRow(backup_buttons(self))
        return w

    @staticmethod
    def _make_slider_row(min_v: int, max_v: int, default: int,
                         suffix: str, label_width: int = 40,
                         tick_interval: int = 0):
        """创建 QSlider + QLabel 行，返回 (slider, label, row_layout)"""
        row = QHBoxLayout()
        row.setSpacing(10)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(min_v, max_v)
        slider.setValue(default)
        if tick_interval > 0:
            slider.setTickPosition(QSlider.TicksBelow)
            slider.setTickInterval(tick_interval)
        label = QLabel(f"{default}{suffix}")
        label.setMinimumWidth(label_width)
        label.setStyleSheet(StyleHelper.settings_slider_value_style())
        slider.valueChanged.connect(lambda v, lb=label, sfx=suffix: lb.setText(f"{v}{sfx}"))
        row.addWidget(slider)
        row.addWidget(label)
        return slider, label, row

    def _setting(self, key, default=None):
        return self._settings.get(key, default)

    def _validate_and_accept(self):
        """保存前校验根目录路径安全"""
        from src.core.config_migration import is_path_safe
        root = self._new_storage_root or self.root_dir_edit.text().strip()
        if root and not is_path_safe(root):
            QMessageBox.warning(
                self, "路径不安全",
                f"不允许设置为系统敏感目录:\n{root}\n\n请选择其他路径。"
            )
            return

        if not self.auto_filing_widget.confirm_enable(root):
            return

        if root != self.config.root_dir and self._storage_migration_requested:
            from src.ui.storage_migrator import migrate_storage

            target_root = self._new_storage_root
            errors = migrate_storage(self, self.config, target_root)
            self._storage_migration_requested = False
            if errors is None:
                return
            if self._history:
                history_saved = self._history.append(
                    "storage_migrate",
                    source=self.config.root_dir,
                    target=target_root,
                    box="*",
                    status="ok" if not errors else "failed",
                )
                if history_saved is False:
                    QMessageBox.warning(
                        self, "历史记录保存失败",
                        "存储迁移结果已处理，但迁移历史未能保存。",
                    )
            if errors:
                self._new_storage_root = None
                self.root_dir_edit.setText(self.config.root_dir)
                self.storage_root_label.setText(self.config.root_dir)
                return
        elif root != self.config.root_dir:
            reply = QMessageBox.question(
                self, "确认更改存储位置",
                f"现有文件仍保留在原位置:\n{self.config.root_dir}\n\n"
                f"保存后应用将从新位置读取:\n{root}\n\n"
                "本次不会迁移现有文件。是否继续？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return

        self.accept()

    def _open_config_dir(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(get_config_path()))

    def _open_box_root(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.config.root_dir))

    def _show_donation(self):
        show_donation(self)

    def _open_trash_manager(self):
        """打开回收站管理器"""
        from src.ui.trash_dialog import TrashManagerDialog
        dlg = TrashManagerDialog(self.config.root_dir, self)
        dlg.exec()

    def _reopen_first_run_wizard(self):
        """重新打开首次设置向导"""
        from src.ui.setup_wizard import SetupWizard
        wizard = SetupWizard(self)
        result = wizard.exec()
        if result == 1:
            choices = wizard.get_choices()
            from src.core.config_migration import is_path_safe
            if not is_path_safe(choices["storage_root"]):
                logger.warning("重新向导选择了不安全的 storage_root: %s", choices["storage_root"])
                QMessageBox.warning(self, "路径不安全", "已选择的存储位置不安全，已跳过应用。")
                return
            self._new_storage_root = choices["storage_root"]
            self._settings["storage_root"] = choices["storage_root"]
            self._settings["root_dir"] = choices["storage_root"]
            self._settings["z_order_mode"] = choices["z_order"]
            self._settings["theme_name"] = choices["theme"]
            self._settings["first_run_completed"] = True
            z_idx = {"smart": 0, "desktop": 1, "floating": 2}.get(choices["z_order"], 0)
            self.z_order_combo.setCurrentIndex(z_idx)
            tn_idx = {"light_glass": 0, "dark_glass": 1, "blue_gray": 2, "minimalist_white": 3}.get(
                choices["theme"], 0
            )
            self.theme_widget.theme_combo.setCurrentIndex(tn_idx)
            from src.core.box_model import build_initial_box_configs
            names = None if choices["box_mode"] == "recommended" else choices["box_names"]
            self._pending_boxes = build_initial_box_configs(names)
            self._boxes_reconfigured = True
            self.root_dir_edit.setText(choices["storage_root"])
            self.storage_root_label.setText(choices["storage_root"])
            self.storage_root_label.repaint()

    @property
    def boxes_reconfigured(self) -> bool:
        return self._boxes_reconfigured

    @property
    def pending_boxes(self):
        return self._pending_boxes

    # ---- 存储位置管理（委托 StorageMigrator） ----

    def _change_storage_root(self):
        from src.ui.storage_migrator import change_storage_root
        result = change_storage_root(self, self.config)
        if result:
            self._new_storage_root = result
            self._storage_migration_requested = False
            self.storage_root_label.setText(result)

    def _open_storage_dir(self):
        from src.ui.storage_migrator import open_storage_dir
        open_storage_dir(self._new_storage_root or self.config.root_dir)

    def _migrate_storage(self):
        if not self._new_storage_root:
            QMessageBox.information(self, "提示", "请先点击“更改存储位置”选择新路径。")
            return
        self._storage_migration_requested = True
        QMessageBox.information(
            self, "迁移已安排",
            "迁移将在你点击设置窗口“保存”并确认后开始。\n"
            "若迁移未完整完成，设置将保留原存储位置。"
        )

    def get_settings(self) -> dict:
        z_idx = self.z_order_combo.currentIndex()
        z_map = {0: "smart", 1: "desktop", 2: "floating"}
        dm_idx = self.delete_mode_combo.currentIndex()
        dm_map = {0: "trash", 1: "recycle"}
        storage_root = self._new_storage_root or self.root_dir_edit.text().strip()

        result = {
            "root_dir": storage_root,
            "storage_root": storage_root,
            "default_opacity": self.default_opacity_slider.value() / 100.0,
            "icon_size": self.icon_size_slider.value(),
            "filename_lines": self.filename_lines_combo.currentIndex() + 1,
            "auto_collapse_delay_ms": self.auto_collapse_spin.value() * 1000,
            "z_order_mode": z_map.get(z_idx, "smart"),
            "temp_show_seconds": self.temp_show_slider.value(),
            "icon_follow_opacity": self.icon_follow_check.isChecked(),
            "hover_expand_enabled": self.hover_expand_check.isChecked(),
            "show_file_count": self.show_count_check.isChecked(),
            "show_tray_icon": self.show_tray_check.isChecked(),
            "desktop_compatibility_mode": self.desktop_compatibility_check.isChecked(),
            "outbox_auto_pending": self.auto_pending_check.isChecked(),
            "folder_first": self.folder_first_check.isChecked(),
            "recent_first": self.recent_first_check.isChecked(),
            "inbox_file_threshold": self.inbox_threshold_slider.value(),
            "enable_inbox_delete": self.enable_delete_check.isChecked(),
            "confirm_before_delete": self.confirm_delete_check.isChecked(),
            "default_delete_mode": dm_map.get(dm_idx, "trash"),
        }
        # 合并子组件值（子组件值覆盖主组件中的同名键，如 theme_name）
        result.update(self.theme_widget.get_values())
        result.update(self.drawer_widget.get_values())
        result.update(self.auto_filing_widget.get_values())
        result.update(self.layout_widget.get_values())
        return result
