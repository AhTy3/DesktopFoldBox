"""
ThemeSettingsWidget — 主题设置区块

从 settings_dialog.py 提取，负责：
  - 主题选择 (theme_name)
  - 强调色 (accent_color)
  - 圆角大小 (corner_radius)
  - 窗口阴影 (shadow_enabled)
  - 紧凑模式 (compact_mode)
"""

import logging

from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QComboBox, QSlider, QCheckBox
from PySide6.QtCore import Qt

from src.ui.style_helper import StyleHelper

logger = logging.getLogger(__name__)


class ThemeSettingsWidget(QWidget):
    """主题设置区块"""

    def __init__(self, app_settings: dict, parent=None):
        super().__init__(parent)
        self._settings = app_settings
        self._build_ui()

    def _build_ui(self):
        from PySide6.QtWidgets import QFormLayout
        form = QFormLayout(self)
        form.setSpacing(8)
        form.setContentsMargins(0, 0, 0, 0)

        # 分区标题
        sec = QLabel("🎨 主题设置")
        sec.setStyleSheet(StyleHelper.section_title_style())
        form.addRow(sec)

        # 主题选择
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["浅色玻璃 (light_glass)", "深色玻璃 (dark_glass)",
                                    "蓝灰 (blue_gray)", "极简白 (minimalist_white)"])
        tn = self._settings.get("theme_name", "light_glass")
        tn_map = {"light_glass": 0, "dark_glass": 1, "blue_gray": 2, "minimalist_white": 3}
        self.theme_combo.setCurrentIndex(tn_map.get(tn, 0))
        self.theme_combo.setMinimumHeight(34)
        form.addRow("主题:", self.theme_combo)

        # 强调色
        self.accent_edit = type("QLineEdit", (QLabel,), {})("QLineEdit")  # placeholder trick won't work
        from PySide6.QtWidgets import QLineEdit
        self.accent_edit = QLineEdit(self._settings.get("accent_color", "#4A90D9"))
        self.accent_edit.setMinimumHeight(34)
        self.accent_edit.setPlaceholderText("#RRGGBB")
        form.addRow("强调色:", self.accent_edit)

        # 圆角滑块
        cr_row = QHBoxLayout()
        cr_row.setSpacing(10)
        self.corner_radius_slider = QSlider(Qt.Horizontal)
        self.corner_radius_slider.setRange(4, 20)
        self.corner_radius_slider.setValue(self._settings.get("corner_radius", 12))
        self.corner_radius_label = QLabel(f"{self.corner_radius_slider.value()}px")
        self.corner_radius_label.setMinimumWidth(36)
        self.corner_radius_label.setStyleSheet(StyleHelper.settings_slider_value_style())
        self.corner_radius_slider.valueChanged.connect(
            lambda v: self.corner_radius_label.setText(f"{v}px")
        )
        cr_row.addWidget(self.corner_radius_slider)
        cr_row.addWidget(self.corner_radius_label)
        form.addRow("圆角大小:", cr_row)

        # 标题栏透明度系数（1.0 = 与内容一致；越小标题栏越淡）
        to_row = QHBoxLayout()
        to_row.setSpacing(10)
        self.title_ratio_slider = QSlider(Qt.Horizontal)
        self.title_ratio_slider.setRange(40, 100)
        self.title_ratio_slider.setValue(
            int(self._settings.get("title_opacity_ratio", 1.0) * 100))
        self.title_ratio_label = QLabel(f"{self.title_ratio_slider.value()}%")
        self.title_ratio_label.setMinimumWidth(36)
        self.title_ratio_label.setStyleSheet(StyleHelper.settings_slider_value_style())
        self.title_ratio_slider.valueChanged.connect(
            lambda v: self.title_ratio_label.setText(f"{v}%")
        )
        to_row.addWidget(self.title_ratio_slider)
        to_row.addWidget(self.title_ratio_label)
        form.addRow("标题栏浓度:", to_row)

        chk_style = StyleHelper.checkbox_style()

        # 阴影
        self.shadow_check = QCheckBox("绘制窗口阴影")
        self.shadow_check.setStyleSheet(chk_style)
        self.shadow_check.setChecked(self._settings.get("shadow_enabled", True))
        form.addRow("阴影:", self.shadow_check)

        # 紧凑模式
        self.compact_check = QCheckBox("紧凑模式（更小内边距）")
        self.compact_check.setStyleSheet(chk_style)
        self.compact_check.setChecked(self._settings.get("compact_mode", False))
        form.addRow("紧凑:", self.compact_check)

    def get_values(self) -> dict:
        tn_idx = self.theme_combo.currentIndex()
        tn_map = {0: "light_glass", 1: "dark_glass", 2: "blue_gray", 3: "minimalist_white"}
        return {
            "theme_name": tn_map.get(tn_idx, "light_glass"),
            "accent_color": self.accent_edit.text().strip() or "#4A90D9",
            "corner_radius": self.corner_radius_slider.value(),
            "title_opacity_ratio": self.title_ratio_slider.value() / 100.0,
            "shadow_enabled": self.shadow_check.isChecked(),
            "compact_mode": self.compact_check.isChecked(),
        }

    def reset_to_defaults(self) -> list[str]:
        """恢复主题子组件控件到 DEFAULT_SETTINGS 默认值。"""
        from src.core.box_model import DEFAULT_SETTINGS

        tn_map = {"light_glass": 0, "dark_glass": 1, "blue_gray": 2, "minimalist_white": 3}
        self.theme_combo.setCurrentIndex(tn_map.get(DEFAULT_SETTINGS["theme_name"], 0))
        self.accent_edit.setText(DEFAULT_SETTINGS["accent_color"])
        self.corner_radius_slider.setValue(DEFAULT_SETTINGS["corner_radius"])
        self.title_ratio_slider.setValue(int(DEFAULT_SETTINGS["title_opacity_ratio"] * 100))
        self.shadow_check.setChecked(DEFAULT_SETTINGS["shadow_enabled"])
        self.compact_check.setChecked(DEFAULT_SETTINGS["compact_mode"])
        return [
            "theme_name", "accent_color", "corner_radius",
            "title_opacity_ratio", "shadow_enabled", "compact_mode",
        ]
