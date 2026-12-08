import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

from src.ui.settings_layout import LayoutSettingsWidget


def _app():
    return QApplication.instance() or QApplication([])


def test_layout_settings_does_not_expose_removed_startup_controls():
    _app()
    settings = {
        "startup_temp_show": True,
        "startup_temp_show_seconds": 10,
        "show_boxes_on_show_desktop": True,
    }
    widget = LayoutSettingsWidget(settings)
    values = widget.get_values()
    labels = [label.text() for label in widget.findChildren(QLabel)]

    assert "startup_temp_show" not in values
    assert "startup_temp_show_seconds" not in values
    assert not hasattr(widget, "startup_show_check")
    assert not hasattr(widget, "startup_show_sec_slider")
    assert "启动时临时显示盒子" not in labels
    widget.deleteLater()
    _app().processEvents()


def test_layout_settings_keeps_desktop_visibility_setting():
    _app()
    widget = LayoutSettingsWidget({"show_boxes_on_show_desktop": False})

    assert widget.get_values()["show_boxes_on_show_desktop"] is False
    widget.deleteLater()
    _app().processEvents()


def test_auto_fit_setting_is_opt_in_and_can_be_saved():
    _app()
    widget = LayoutSettingsWidget({})
    assert widget.get_values()['auto_fit_content'] is False
    widget.auto_fit_check.setChecked(True)
    assert widget.get_values()['auto_fit_content'] is True
    widget.deleteLater()
    _app().processEvents()
