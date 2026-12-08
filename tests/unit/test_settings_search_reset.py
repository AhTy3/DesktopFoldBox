"""设置搜索与恢复默认控制器（S-1/S-2）。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from src.core.box_model import DEFAULT_SETTINGS, BoxConfig, BoxesConfig
from src.ui.settings_dialog import SettingsDialog
from src.ui.settings_search import SettingsResetController, SettingsSearchController


def _app():
    return QApplication.instance() or QApplication([])


def _dialog():
    _app()
    cfg = BoxesConfig(root_dir="D:/x", boxes=[BoxConfig(id="b1", name="盒")])
    dlg = SettingsDialog(cfg, {})
    return dlg


def test_search_registry_captures_form_rows():
    dlg = _dialog()
    try:
        controller = SettingsSearchController(dlg)
        labels = [t for _p, _f, _r, t in controller._rows]
        assert len(labels) >= 10
        assert any("自动折叠" in t for t in labels)
        assert any("图标" in t for t in labels)
    finally:
        dlg.close()


def test_search_filters_rows_and_nav_with_clear_restore():
    dlg = _dialog()
    try:
        controller = SettingsSearchController(dlg)
        controller.apply_filter("折叠")
        # 命中行可见、未命中行隐藏
        rows = [(f, r, t) for p, f, r, t in controller._rows]
        fold_rows = [x for x in rows if "折叠" in x[2]]
        other_rows = [x for x in rows if "折叠" not in x[2] and x[2]]
        assert fold_rows, "应至少命中自动折叠行"
        assert all(f.isRowVisible(r) for f, r, _t in fold_rows)
        assert all(not f.isRowVisible(r) for f, r, _t in other_rows)
        hidden_pages = [dlg._nav.item(i).isHidden() for i in range(dlg._nav.count())]
        assert any(hidden_pages) and not all(hidden_pages)

        controller.apply_filter("")
        assert all(f.isRowVisible(r) for f, r, _t in rows)
        assert not any(dlg._nav.item(i).isHidden() for i in range(dlg._nav.count()))
    finally:
        dlg.close()


def test_reset_restores_factory_defaults_and_reports_keys():
    dlg = _dialog()
    try:
        dlg.icon_size_slider.setValue(100)
        dlg.default_opacity_slider.setValue(20)
        dlg.hover_expand_check.setChecked(False)
        dlg.folder_first_check.setChecked(False)
        dlg.z_order_combo.setCurrentIndex(1)  # desktop

        controller = SettingsResetController(dlg)
        changed = controller.reset()

        assert "icon_size" in changed
        assert dlg.icon_size_slider.value() == DEFAULT_SETTINGS["icon_size"]
        assert dlg.default_opacity_slider.value() == int(DEFAULT_SETTINGS["default_opacity"] * 100)
        assert dlg.hover_expand_check.isChecked() == DEFAULT_SETTINGS["hover_expand_enabled"]
        assert dlg.folder_first_check.isChecked() == DEFAULT_SETTINGS["folder_first"]
        assert dlg.z_order_combo.currentIndex() == 0
        assert "auto_collapse_delay_ms" in changed
        assert dlg.auto_collapse_spin.value() == DEFAULT_SETTINGS["auto_collapse_delay_ms"] // 1000
    finally:
        dlg.close()
