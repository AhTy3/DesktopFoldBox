"""
LayoutSettingsWidget — 布局体验设置区块

从 settings_dialog.py 提取，负责：
  - 启动临时显示 / 显示桌面时隐藏
  - 网格吸附 / 网格大小
  - 边缘吸附 / 吸附距离
  - 防重叠
  - 文件名显示模式
  - 缩放开关
  - 收件箱阈值
"""

import logging

from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QComboBox, QSlider, QSpinBox, QCheckBox
from PySide6.QtCore import Qt

from src.core.autostart import is_autostart_enabled
from src.ui.style_helper import StyleHelper

logger = logging.getLogger(__name__)


class LayoutSettingsWidget(QWidget):
    """布局体验设置区块"""

    def __init__(self, app_settings: dict, parent=None):
        super().__init__(parent)
        self._settings = app_settings
        self._build_ui()

    def _build_ui(self):
        from PySide6.QtWidgets import QFormLayout
        form = QFormLayout(self)
        form.setSpacing(8)
        form.setContentsMargins(0, 0, 0, 0)

        chk_style = StyleHelper.checkbox_style()

        # 分区标题
        sec = QLabel("布局体验")
        sec.setStyleSheet(StyleHelper.section_title_style())
        form.addRow(sec)

        # 开机启动
        self.autostart_check = QCheckBox("登录 Windows 后自动启动 DesktopFoldBox")
        self.autostart_check.setStyleSheet(chk_style)
        self.autostart_check.setChecked(is_autostart_enabled())
        form.addRow("开机启动:", self.autostart_check)

        # Win+D 显示桌面
        self.show_desktop_boxes_check = QCheckBox("Win+D 显示桌面时保持盒子显示")
        self.show_desktop_boxes_check.setStyleSheet(chk_style)
        self.show_desktop_boxes_check.setChecked(
            self._settings.get("show_boxes_on_show_desktop", True)
        )
        form.addRow("显示桌面:", self.show_desktop_boxes_check)

        # 分隔
        sep1 = QLabel("")
        sep1.setFixedHeight(4)
        form.addRow(sep1)

        # 网格吸附
        self.snap_grid_check = QCheckBox("启用网格吸附（拖动时对齐网格）")
        self.snap_grid_check.setStyleSheet(chk_style)
        self.snap_grid_check.setChecked(self._settings.get("snap_to_grid", True))
        form.addRow("网格吸附:", self.snap_grid_check)

        # 网格大小
        self.grid_size_spin = QSpinBox()
        self.grid_size_spin.setRange(4, 40)
        self.grid_size_spin.setValue(self._settings.get("grid_size", 12))
        self.grid_size_spin.setSuffix(" px")
        self.grid_size_spin.setFixedHeight(30)
        form.addRow("网格大小:", self.grid_size_spin)

        self.auto_fit_check = QCheckBox("根据文件数量自动调整盒子大小")
        self.auto_fit_check.setStyleSheet(chk_style)
        self.auto_fit_check.setChecked(self._settings.get("auto_fit_content", False))
        self.auto_fit_check.setToolTip(
            "文件增加或减少时自动调整展开尺寸，尽量完整显示内容。\n"
            "最大不超过当前屏幕；超出一屏的内容可滚动查看。\n"
            "关闭后保留当前大小，可手动缩放；重新启动会记住每个盒子的状态和尺寸。"
        )
        form.addRow("自适应盒子大小:", self.auto_fit_check)

        # 内容较多时会增加列数，尽量利用屏幕完整显示。
        self.grid_columns_spin = QSpinBox()
        self.grid_columns_spin.setRange(1, 8)
        self.grid_columns_spin.setValue(self._settings.get("grid_columns", 4))
        self.grid_columns_spin.setSuffix(" 列")
        self.grid_columns_spin.setFixedHeight(30)
        form.addRow("适应内容列数:", self.grid_columns_spin)

        # 边缘吸附
        self.edge_snap_check = QCheckBox("启用边缘吸附（靠近屏幕边缘时自动吸附）")
        self.edge_snap_check.setStyleSheet(chk_style)
        self.edge_snap_check.setChecked(self._settings.get("edge_snap_enabled", True))
        form.addRow("边缘吸附:", self.edge_snap_check)

        # 吸附距离
        self.edge_snap_dist_slider = QSlider(Qt.Horizontal)
        self.edge_snap_dist_slider.setRange(5, 50)
        self.edge_snap_dist_slider.setValue(self._settings.get("edge_snap_distance", 20))
        self.edge_snap_dist_label = QLabel(f"{self._settings.get('edge_snap_distance', 20)} px")
        self.edge_snap_dist_label.setStyleSheet(StyleHelper.settings_muted_label_style())
        self.edge_snap_dist_slider.valueChanged.connect(
            lambda v: self.edge_snap_dist_label.setText(f"{v} px"))
        es_row = QHBoxLayout()
        es_row.addWidget(self.edge_snap_dist_slider)
        es_row.addWidget(self.edge_snap_dist_label)
        form.addRow("吸附距离:", es_row)

        # 分隔
        sep2 = QLabel("")
        sep2.setFixedHeight(4)
        form.addRow(sep2)

        # 文件名显示模式
        self.filename_mode_combo = QComboBox()
        self.filename_mode_combo.addItems(["完整换行 (wrap)", "尾部省略 (tail)", "中间省略 (middle)"])
        fm = self._settings.get("filename_display_mode", "middle")
        fm_map = {"wrap": 0, "tail": 1, "middle": 2}
        self.filename_mode_combo.setCurrentIndex(fm_map.get(fm, 2))
        self.filename_mode_combo.setMinimumHeight(34)
        form.addRow("文件名模式:", self.filename_mode_combo)

        # 分隔
        sep3 = QLabel("")
        sep3.setFixedHeight(4)
        form.addRow(sep3)

        # 缩放
        self.resize_enabled_check = QCheckBox("允许拖动盒子边缘/角落缩放大小")
        self.resize_enabled_check.setStyleSheet(chk_style)
        self.resize_enabled_check.setChecked(self._settings.get("resize_enabled", True))
        form.addRow("缩放:", self.resize_enabled_check)

    def get_values(self) -> dict:
        fm_idx = self.filename_mode_combo.currentIndex()
        fm_map = {0: "wrap", 1: "tail", 2: "middle"}
        return {
            "autostart_enabled": self.autostart_check.isChecked(),
            "show_boxes_on_show_desktop": self.show_desktop_boxes_check.isChecked(),
            "snap_to_grid": self.snap_grid_check.isChecked(),
            "grid_size": self.grid_size_spin.value(),
            "grid_columns": self.grid_columns_spin.value(),
            "auto_fit_content": self.auto_fit_check.isChecked(),
            "edge_snap_enabled": self.edge_snap_check.isChecked(),
            "edge_snap_distance": self.edge_snap_dist_slider.value(),
            "filename_display_mode": fm_map.get(fm_idx, "middle"),
            "resize_enabled": self.resize_enabled_check.isChecked(),
        }

    def reset_to_defaults(self) -> list[str]:
        """恢复布局子组件控件到 DEFAULT_SETTINGS 默认值。"""
        from src.core.box_model import DEFAULT_SETTINGS

        fm_map = {"wrap": 0, "tail": 1, "middle": 2}
        self.autostart_check.setChecked(DEFAULT_SETTINGS["autostart_enabled"])
        self.show_desktop_boxes_check.setChecked(DEFAULT_SETTINGS["show_boxes_on_show_desktop"])
        self.snap_grid_check.setChecked(DEFAULT_SETTINGS["snap_to_grid"])
        self.grid_size_spin.setValue(DEFAULT_SETTINGS["grid_size"])
        self.grid_columns_spin.setValue(DEFAULT_SETTINGS["grid_columns"])
        self.auto_fit_check.setChecked(DEFAULT_SETTINGS["auto_fit_content"])
        self.edge_snap_check.setChecked(DEFAULT_SETTINGS["edge_snap_enabled"])
        self.edge_snap_dist_slider.setValue(DEFAULT_SETTINGS["edge_snap_distance"])
        self.filename_mode_combo.setCurrentIndex(
            fm_map.get(DEFAULT_SETTINGS["filename_display_mode"], 2)
        )
        self.resize_enabled_check.setChecked(DEFAULT_SETTINGS["resize_enabled"])
        return [
            "autostart_enabled", "show_boxes_on_show_desktop", "snap_to_grid",
            "grid_size", "grid_columns", "auto_fit_content", "edge_snap_enabled",
            "edge_snap_distance", "filename_display_mode", "resize_enabled",
        ]
