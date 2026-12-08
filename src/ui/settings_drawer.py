"""
DrawerSettingsWidget — 抽屉模式设置区块

从 settings_dialog.py 提取，负责：
  - 默认视图状态 (default_view_state)
  - 抽屉悬停展开/收起延迟
  - 抽屉折叠标签大小 / 最多文件数
  - 抽屉自适应尺寸 / 宽高比例
  - 抽屉动画开关
  - 隐藏文件后缀
  - 快速投递热区
"""

import logging

from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QComboBox, QSlider, QSpinBox, QCheckBox
from PySide6.QtCore import Qt

from src.ui.style_helper import StyleHelper

logger = logging.getLogger(__name__)


class DrawerSettingsWidget(QWidget):
    """抽屉模式设置区块"""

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
        sec = QLabel("📐 日用体验")
        sec.setStyleSheet(StyleHelper.section_title_style())
        form.addRow(sec)

        # 默认视图状态
        self.default_view_combo = QComboBox()
        self.default_view_combo.addItems(["胶囊态 (capsule)", "抽屉态 (drawer)", "面板态 (panel)"])
        dv = self._settings.get("default_view_state", "drawer")
        dv_idx = {"capsule": 0, "drawer": 1, "panel": 2}.get(dv, 1)
        self.default_view_combo.setCurrentIndex(dv_idx)
        self.default_view_combo.setMinimumHeight(34)
        form.addRow("默认视图状态:", self.default_view_combo)

        # 抽屉悬停展开延迟
        self.drawer_hover_spin = QSpinBox()
        self.drawer_hover_spin.setRange(50, 2000)
        self.drawer_hover_spin.setValue(self._settings.get("drawer_hover_delay_ms", 200))
        self.drawer_hover_spin.setSuffix(" ms")
        self.drawer_hover_spin.setSingleStep(50)
        self.drawer_hover_spin.setMinimumHeight(34)
        form.addRow("抽屉悬停展开延迟:", self.drawer_hover_spin)

        # 抽屉离开收起延迟
        self.drawer_collapse_spin = QSpinBox()
        self.drawer_collapse_spin.setRange(200, 10000)
        self.drawer_collapse_spin.setValue(self._settings.get("drawer_collapse_delay_ms", 2000))
        self.drawer_collapse_spin.setSuffix(" ms")
        self.drawer_collapse_spin.setSingleStep(100)
        self.drawer_collapse_spin.setMinimumHeight(34)
        form.addRow("抽屉离开收起延迟:", self.drawer_collapse_spin)

        # 抽屉折叠标签大小
        drawer_size_row = QHBoxLayout()
        drawer_size_row.setSpacing(10)
        self.drawer_collapsed_slider = QSlider(Qt.Horizontal)
        self.drawer_collapsed_slider.setRange(20, 80)
        self.drawer_collapsed_slider.setValue(self._settings.get("drawer_collapsed_size", 36))
        self.drawer_collapsed_label = QLabel(f"{self.drawer_collapsed_slider.value()}px")
        self.drawer_collapsed_label.setMinimumWidth(36)
        self.drawer_collapsed_label.setStyleSheet(StyleHelper.settings_slider_value_style())
        self.drawer_collapsed_slider.valueChanged.connect(
            lambda v: self.drawer_collapsed_label.setText(f"{v}px")
        )
        drawer_size_row.addWidget(self.drawer_collapsed_slider)
        drawer_size_row.addWidget(self.drawer_collapsed_label)
        form.addRow("抽屉折叠大小:", drawer_size_row)

        # 0 表示不限制，避免文件被抽屉视图静默截断。
        self.drawer_max_spin = QSpinBox()
        self.drawer_max_spin.setRange(0, 99)
        self.drawer_max_spin.setValue(self._settings.get("drawer_max_items", 99))
        self.drawer_max_spin.setSuffix(" 个（0=不限）")
        self.drawer_max_spin.setToolTip("设为 0 时显示抽屉中的全部文件")
        self.drawer_max_spin.setMinimumHeight(34)
        form.addRow("抽屉文件显示上限:", self.drawer_max_spin)

        # 抽屉尺寸自动适配
        self.drawer_auto_size_check = QCheckBox("根据屏幕分辨率自动计算抽屉尺寸")
        self.drawer_auto_size_check.setStyleSheet(chk_style)
        self.drawer_auto_size_check.setChecked(self._settings.get("drawer_auto_size", True))
        form.addRow("抽屉自适应:", self.drawer_auto_size_check)

        # 抽屉宽度比例
        dw_row = QHBoxLayout()
        dw_row.setSpacing(10)
        self.drawer_width_slider = QSlider(Qt.Horizontal)
        self.drawer_width_slider.setRange(10, 90)
        self.drawer_width_slider.setValue(int(self._settings.get("drawer_width_ratio", 0.55) * 100))
        self.drawer_width_label = QLabel(f"{self.drawer_width_slider.value()}%")
        self.drawer_width_label.setMinimumWidth(36)
        self.drawer_width_label.setStyleSheet(StyleHelper.settings_slider_value_style())
        self.drawer_width_slider.valueChanged.connect(
            lambda v: self.drawer_width_label.setText(f"{v}%")
        )
        dw_row.addWidget(self.drawer_width_slider)
        dw_row.addWidget(self.drawer_width_label)
        form.addRow("抽屉宽度比例:", dw_row)

        # 抽屉高度比例
        dh_row = QHBoxLayout()
        dh_row.setSpacing(10)
        self.drawer_height_slider = QSlider(Qt.Horizontal)
        self.drawer_height_slider.setRange(5, 70)
        self.drawer_height_slider.setValue(int(self._settings.get("drawer_height_ratio", 0.24) * 100))
        self.drawer_height_label = QLabel(f"{self.drawer_height_slider.value()}%")
        self.drawer_height_label.setMinimumWidth(36)
        self.drawer_height_label.setStyleSheet(StyleHelper.settings_slider_value_style())
        self.drawer_height_slider.valueChanged.connect(
            lambda v: self.drawer_height_label.setText(f"{v}%")
        )
        dh_row.addWidget(self.drawer_height_slider)
        dh_row.addWidget(self.drawer_height_label)
        form.addRow("抽屉高度比例:", dh_row)

        # 抽屉动画
        self.drawer_anim_check = QCheckBox("抽屉展开/收起使用平滑动画（200ms）")
        self.drawer_anim_check.setStyleSheet(chk_style)
        self.drawer_anim_check.setChecked(self._settings.get("drawer_animation_enabled", True))
        form.addRow("抽屉动画:", self.drawer_anim_check)

        # 隐藏文件后缀
        self.hide_ext_check = QCheckBox("文件网格中不显示文件扩展名")
        self.hide_ext_check.setStyleSheet(chk_style)
        self.hide_ext_check.setChecked(self._settings.get("hide_file_extension", True))
        form.addRow("文件显示:", self.hide_ext_check)

    def get_values(self) -> dict:
        dv_idx = self.default_view_combo.currentIndex()
        dv_map = {0: "capsule", 1: "drawer", 2: "panel"}
        return {
            "default_view_state": dv_map.get(dv_idx, "drawer"),
            "drawer_hover_delay_ms": self.drawer_hover_spin.value(),
            "drawer_collapse_delay_ms": self.drawer_collapse_spin.value(),
            "drawer_collapsed_size": self.drawer_collapsed_slider.value(),
            "drawer_max_items": self.drawer_max_spin.value(),
            "drawer_auto_size": self.drawer_auto_size_check.isChecked(),
            "drawer_width_ratio": self.drawer_width_slider.value() / 100.0,
            "drawer_height_ratio": self.drawer_height_slider.value() / 100.0,
            "drawer_animation_enabled": self.drawer_anim_check.isChecked(),
            "hide_file_extension": self.hide_ext_check.isChecked(),
        }

    def reset_to_defaults(self) -> list[str]:
        """恢复抽屉子组件控件到 DEFAULT_SETTINGS 默认值。"""
        from src.core.box_model import DEFAULT_SETTINGS

        dv_idx = {"capsule": 0, "drawer": 1, "panel": 2}.get(
            DEFAULT_SETTINGS["default_view_state"], 1
        )
        self.default_view_combo.setCurrentIndex(dv_idx)
        self.drawer_hover_spin.setValue(DEFAULT_SETTINGS["drawer_hover_delay_ms"])
        self.drawer_collapse_spin.setValue(DEFAULT_SETTINGS["drawer_collapse_delay_ms"])
        self.drawer_collapsed_slider.setValue(DEFAULT_SETTINGS["drawer_collapsed_size"])
        self.drawer_max_spin.setValue(DEFAULT_SETTINGS["drawer_max_items"])
        self.drawer_auto_size_check.setChecked(DEFAULT_SETTINGS["drawer_auto_size"])
        self.drawer_width_slider.setValue(int(DEFAULT_SETTINGS["drawer_width_ratio"] * 100))
        self.drawer_height_slider.setValue(int(DEFAULT_SETTINGS["drawer_height_ratio"] * 100))
        self.drawer_anim_check.setChecked(DEFAULT_SETTINGS["drawer_animation_enabled"])
        self.hide_ext_check.setChecked(DEFAULT_SETTINGS["hide_file_extension"])
        return [
            "default_view_state", "drawer_hover_delay_ms", "drawer_collapse_delay_ms",
            "drawer_collapsed_size", "drawer_max_items", "drawer_auto_size",
            "drawer_width_ratio", "drawer_height_ratio", "drawer_animation_enabled",
            "hide_file_extension",
        ]
