"""
SetupWizard - 首次启动设置向导

从 desktop_layer.py 提取的独立 QDialog。
"""

import os

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QPlainTextEdit, QMessageBox, QWidget,
)
from PySide6.QtCore import Qt

# ponytail: 向导和重命名共用 core 的文件名校验，避免维护两套规则。
from src.core.safety import _is_valid_filename
from src.ui.style_helper import StyleHelper


class SetupWizard(QDialog):
    """首次启动设置向导"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("欢迎使用 DesktopFoldBox")
        StyleHelper.fit_dialog_to_screen(self, 560, 480, min_width=440, min_height=360)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._choices = {
            "storage_root": os.path.join(os.path.expanduser("~"), "Documents", "DesktopFoldBox"),
            "box_mode": "recommended",
            "box_names": [],
            "display_mode": "box",
            "z_order": "smart",
            "theme": "light_glass",
        }
        self._current_page = 0
        self._pages = [
            self._build_page_storage,
            self._build_page_boxes,
            self._build_page_display,
            self._build_page_zorder,
            self._build_page_theme,
        ]

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)

        # 圆角容器
        self._container = QWidget()
        self._container.setObjectName("wizardPage")
        self._container.setStyleSheet(StyleHelper.setup_wizard_style())
        self._container_layout = QVBoxLayout(self._container)
        self._container_layout.setContentsMargins(32, 28, 32, 24)
        self._outer.addWidget(self._container)

        self._container_layout.addStretch()
        self._render_page(0)

    def _clear_container(self):
        while self._container_layout.count():
            item = self._container_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def _render_page(self, idx: int):
        self._clear_container()
        if idx < len(self._pages):
            self._pages[idx]()
        self._render_nav()

    def _render_nav(self):
        nav = QHBoxLayout()
        nav.setSpacing(8)
        if self._current_page > 0:
            btn_back = QPushButton("← 上一步")
            btn_back.setObjectName("wizBack")
            btn_back.clicked.connect(self._go_back)
            nav.addWidget(btn_back)
        else:
            nav.addStretch()

        nav.addStretch()

        if self._current_page < len(self._pages) - 1:
            btn_next = QPushButton("下一步 →")
            btn_next.setObjectName("wizNext")
            btn_next.clicked.connect(self._go_next)
            nav.addWidget(btn_next)
        else:
            btn_done = QPushButton("完成设置")
            btn_done.setObjectName("wizNext")
            btn_done.clicked.connect(self._finish)
            nav.addWidget(btn_done)

        self._container_layout.addLayout(nav)

    # ---- Page builders ----

    def _build_page_storage(self):
        title = QLabel("选择存储位置")
        title.setObjectName("wizTitle")
        self._container_layout.addWidget(title)
        desc = QLabel("文件存放的根目录。后续可在设置中更改。")
        desc.setObjectName("wizDesc")
        desc.setWordWrap(True)
        self._container_layout.addWidget(desc)
        self._container_layout.addSpacing(16)

        opts = [
            (os.path.join(os.path.expanduser("~"), "Documents", "DesktopFoldBox"),
             "用户文档目录（推荐）"),
            ("D:\\桌面折叠盒", "D:\\桌面折叠盒"),
        ]
        for val, label in opts:
            btn = QPushButton()
            btn.setObjectName("wizSelect")
            btn.setCheckable(True)
            btn.setText(f"  {'●' if self._choices['storage_root'] == val else '○'}  {label}")
            btn.clicked.connect(lambda checked, v=val: self._select_storage(v))
            self._container_layout.addWidget(btn)

        self._container_layout.addSpacing(8)
        custom_layout = QHBoxLayout()
        self._custom_path_edit = QLineEdit()
        self._custom_path_edit.setObjectName("wizPath")
        self._custom_path_edit.setPlaceholderText("或输入自定义路径...")
        custom_layout.addWidget(self._custom_path_edit)
        btn_custom = QPushButton("使用此路径")
        btn_custom.setStyleSheet(StyleHelper.setup_wizard_custom_btn_style())
        btn_custom.clicked.connect(self._apply_custom_storage)
        custom_layout.addWidget(btn_custom)
        self._container_layout.addLayout(custom_layout)

        self._container_layout.addStretch()

    def _select_storage(self, val: str):
        self._choices["storage_root"] = val
        self._render_page(self._current_page)

    def _apply_custom_storage(self):
        path = self._custom_path_edit.text().strip()
        if path:
            self._choices["storage_root"] = path
            self._render_page(self._current_page)

    def _build_page_boxes(self):
        title = QLabel("创建收纳盒子")
        title.setObjectName("wizTitle")
        self._container_layout.addWidget(title)
        desc = QLabel("可使用推荐的四个默认盒子，或自行输入盒子名称。每行一个名称。")
        desc.setObjectName("wizDesc")
        desc.setWordWrap(True)
        self._container_layout.addWidget(desc)
        self._container_layout.addSpacing(12)

        for mode, label in [
            ("recommended", "推荐设置（4 个默认盒子，不创建收件箱）"),
            ("custom", "自定义创建盒子"),
        ]:
            marker = "●" if self._choices["box_mode"] == mode else "○"
            btn = QPushButton(f"  {marker}  {label}")
            btn.setObjectName("wizSelect")
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, value=mode: self._select_box_mode(value))
            self._container_layout.addWidget(btn)

        if self._choices["box_mode"] == "custom":
            self._container_layout.addSpacing(8)
            self._box_names_edit = QPlainTextEdit("\n".join(self._choices["box_names"]))
            self._box_names_edit.setPlaceholderText("项目资料\n待处理\n常用工具")
            self._box_names_edit.setFixedHeight(120)
            self._container_layout.addWidget(self._box_names_edit)

        self._container_layout.addStretch()

    def _select_box_mode(self, mode: str):
        if hasattr(self, "_box_names_edit"):
            self._choices["box_names"] = self._parse_box_names()
        self._choices["box_mode"] = mode
        self._render_page(self._current_page)

    def _parse_box_names(self) -> list[str]:
        try:
            raw_names = self._box_names_edit.toPlainText().splitlines()
        except RuntimeError:
            raw_names = self._choices["box_names"]
        return self.validate_box_names(raw_names)

    @classmethod
    def validate_box_names(cls, names) -> list[str]:
        """返回可安全映射为 Windows 子目录的盒子名；任一无效则拒绝整组。"""
        cleaned = [str(name).strip() for name in names if str(name).strip()]
        if not cleaned or len(cleaned) != len({name.casefold() for name in cleaned}):
            return []
        if any(not _is_valid_filename(name) for name in cleaned):
            return []
        return cleaned

    def _validate_box_choice(self) -> bool:
        if self._choices["box_mode"] != "custom":
            return True
        names = (
            self._parse_box_names()
            if self._current_page == 1
            else self.validate_box_names(self._choices["box_names"])
        )
        if not names:
            QMessageBox.warning(
                self,
                "盒子名称无效",
                "请至少输入一个不重复的名称，且不要使用路径符号或 Windows 保留名称。",
            )
            return False
        self._choices["box_names"] = names
        return True

    def _build_page_display(self):
        title = QLabel("选择显示方式")
        title.setObjectName("wizTitle")
        self._container_layout.addWidget(title)
        desc = QLabel("浮动盒子可自由拖放，边缘抽屉自动吸附到屏幕边缘。")
        desc.setObjectName("wizDesc")
        desc.setWordWrap(True)
        self._container_layout.addWidget(desc)
        self._container_layout.addSpacing(12)

        items = [("box", "浮动盒子 — 自由拖放，不遮挡桌面"),
                 ("drawer", "边缘抽屉 — 吸附到屏幕边缘")]
        for val, label in items:
            btn = QPushButton(f"  {'●' if self._choices['display_mode'] == val else '○'}  {label}")
            btn.setObjectName("wizSelect")
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, v=val: self._select_display(v))
            self._container_layout.addWidget(btn)

        self._container_layout.addStretch()

    def _select_display(self, val: str):
        self._choices["display_mode"] = val
        self._render_page(self._current_page)

    def _build_page_zorder(self):
        title = QLabel("选择层级模式")
        title.setObjectName("wizTitle")
        self._container_layout.addWidget(title)
        desc = QLabel("层级模式定义了盒子在桌面上的显示方式。")
        desc.setObjectName("wizDesc")
        desc.setWordWrap(True)
        self._container_layout.addWidget(desc)
        self._container_layout.addSpacing(12)

        items = [
            ("smart", "智能模式 — 平时在底层，鼠标悬停时置顶"),
            ("desktop", "桌面层 — 始终在桌面图标下方"),
            ("floating", "浮动置顶 — 始终在桌面图标上方"),
        ]
        for val, label in items:
            btn = QPushButton(f"  {'●' if self._choices['z_order'] == val else '○'}  {label}")
            btn.setObjectName("wizSelect")
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, v=val: self._select_zorder(v))
            self._container_layout.addWidget(btn)

        self._container_layout.addStretch()

    def _select_zorder(self, val: str):
        self._choices["z_order"] = val
        self._render_page(self._current_page)

    def _build_page_theme(self):
        title = QLabel("选择主题")
        title.setObjectName("wizTitle")
        self._container_layout.addWidget(title)
        desc = QLabel("选择你喜欢的视觉风格，后续可在设置中更改。")
        desc.setObjectName("wizDesc")
        desc.setWordWrap(True)
        self._container_layout.addWidget(desc)
        self._container_layout.addSpacing(12)

        items = [
            ("light_glass", "浅色玻璃 — 明亮通透"),
            ("dark_glass", "深色玻璃 — 沉稳深色"),
            ("blue_gray", "蓝灰 — 冷静蓝灰调"),
            ("minimalist_white", "极简白 — 纯粹简约"),
        ]
        for val, label in items:
            btn = QPushButton(f"  {'●' if self._choices['theme'] == val else '○'}  {label}")
            btn.setObjectName("wizSelect")
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, v=val: self._select_theme(v))
            self._container_layout.addWidget(btn)

        self._container_layout.addStretch()

    def _select_theme(self, val: str):
        self._choices["theme"] = val
        self._render_page(self._current_page)

    # ---- Navigation ----

    def _go_next(self):
        if self._current_page == 1 and not self._validate_box_choice():
            return
        if self._current_page < len(self._pages) - 1:
            self._current_page += 1
            self._render_page(self._current_page)

    def _go_back(self):
        if self._current_page > 0:
            self._current_page -= 1
            self._render_page(self._current_page)

    def _skip_all(self):
        self.done(0)

    def _finish(self):
        if not self._validate_box_choice():
            return
        self.done(1)

    def get_choices(self) -> dict:
        return dict(self._choices)
