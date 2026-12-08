"""设置对话框输出契约：get_settings 不得写入未声明键（防野键）。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from src.core.box_model import SETTINGS_FIELDS, BoxConfig, BoxesConfig
from src.ui.settings_dialog import SettingsDialog


def _app():
    return QApplication.instance() or QApplication([])


def test_get_settings_keys_are_all_declared():
    _app()
    cfg = BoxesConfig(root_dir="D:/x", boxes=[BoxConfig(id="b1", name="盒")])
    dlg = SettingsDialog(cfg, {})
    try:
        result = dlg.get_settings()
    finally:
        dlg.close()

    undeclared = sorted(set(result) - set(SETTINGS_FIELDS))
    assert undeclared == [], f"get_settings 写入未声明键: {undeclared}"
