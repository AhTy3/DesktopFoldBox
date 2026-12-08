"""SettingsDialog 视觉层级与回收站文案契约。"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QPushButton

from src.core.box_model import BoxConfig, BoxesConfig
from src.ui.settings_dialog import SettingsDialog
from src.ui.style_helper import StyleHelper


def _app():
    return QApplication.instance() or QApplication([])


def _dialog():
    _app()
    return SettingsDialog(
        BoxesConfig(root_dir="D:/desktop-fold-box", boxes=[
            BoxConfig(id="box-1", name="工作"),
        ]),
        {},
    )


def test_settings_dialog_has_current_page_header_and_save_hint():
    dialog = _dialog()
    try:
        assert dialog._page_title.text() == "界面"
        assert dialog._page_hint.text()
        assert "保存" in dialog._save_state_label.text()
        old_size = dialog.icon_size_slider.value()
        dialog.icon_size_slider.setValue(old_size + 1)
        assert "未保存" in dialog._save_state_label.text()
        dialog._nav.setCurrentRow(2)
        assert dialog._page_title.text() == "收纳与安全"
    finally:
        dialog.deleteLater()
        _app().processEvents()


def test_settings_dialog_uses_recycle_bin_action_wording():
    dialog = _dialog()
    try:
        labels = [label.text() for label in dialog.findChildren(QLabel)]
        labels += [check.text() for check in dialog.findChildren(QCheckBox)]
        assert any("清空至回收站" in text for text in labels)
        assert not any("删除到废纸篓" in text for text in labels)
        assert dialog.btn_open_trash.text() == "打开回收站..."
        assert dialog.delete_mode_combo.itemText(0) == "应用回收站 (trash)"
        assert any(button.text() == "打开回收站..."
                   for button in dialog.findChildren(QPushButton))
    finally:
        dialog.deleteLater()
        _app().processEvents()


def test_settings_controls_follow_theme_accent_without_replacing_native_checkbox():
    panel_style = StyleHelper.settings_panel_style()
    input_style = StyleHelper.settings_input_style()
    checkbox_style = StyleHelper.checkbox_style()

    assert "QSlider::sub-page:horizontal" in panel_style
    assert f"background:{StyleHelper.accent()}" in panel_style
    assert f"color:{StyleHelper.theme().text_primary}" in input_style
    assert f"color:{StyleHelper.theme().text_secondary}" in checkbox_style
    assert "QCheckBox::indicator" not in checkbox_style
