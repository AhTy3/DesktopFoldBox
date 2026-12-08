"""ITER-034 自动归纳设置面板单元测试。"""
from PySide6.QtWidgets import QApplication
from src.core.box_model import BoxesConfig, BoxConfig
from src.ui.auto_filing_widget import AutoFilingSettingsWidget


def _app():
    return QApplication.instance() or QApplication([])


def test_widget_populates_from_box_rules():
    _app()
    box = BoxConfig(id="b1", name="工作", rules=["word", "kw:报告"])
    cfg = BoxesConfig(root_dir="D:/x", boxes=[box])
    w = AutoFilingSettingsWidget(cfg, {})

    # 总开关默认关
    assert w.enable_check.isChecked() is False
    panel = w._box_widgets["b1"]
    # word 类型勾选、关键字显示
    checked = {rid for rid, _chk in panel.type_checks if _chk.isChecked()}
    assert "word" in checked
    assert "报告" in panel.kw_edit.text()


def test_get_values_writes_rules_back_and_enable():
    _app()
    box = BoxConfig(id="b1", name="工作", rules=[])
    cfg = BoxesConfig(root_dir="D:/x", boxes=[box])
    w = AutoFilingSettingsWidget(cfg, {"enable_auto_filing": True})
    assert w.enable_check.isChecked() is True

    # 勾选 word + pdf 类型，关键字填“合同,报告”
    panel = w._box_widgets["b1"]
    for rid, chk in panel.type_checks:
        chk.setChecked(rid in ("word", "pdf"))
    panel.kw_edit.setText("合同 , 报告")

    vals = w.get_values()
    assert vals["enable_auto_filing"] is True
    assert set(box.rules) == {"word", "pdf", "kw:合同", "kw:报告"}


def test_apply_to_config_is_idempotent():
    _app()
    box = BoxConfig(id="b1", name="工作", rules=["word", "kw:报告"])
    cfg = BoxesConfig(root_dir="D:/x", boxes=[box])
    w = AutoFilingSettingsWidget(cfg, {})
    w.apply_to_config()
    w.apply_to_config()
    # 二次调用不重复添加关键字
    kws = [r for r in box.rules if r.startswith("kw:")]
    assert kws == ["kw:报告"]


def test_settings_dialog_constructs_with_auto_filing():
    _app()
    from src.ui.settings_dialog import SettingsDialog
    cfg = BoxesConfig(root_dir="D:/x", boxes=[BoxConfig(id="b1", name="工作")])
    dlg = SettingsDialog(cfg, {})
    try:
        assert hasattr(dlg, "auto_filing_widget")
        assert dlg.auto_filing_widget is not None
    finally:
        dlg.close()


def test_prog_keyword_input_collected():
    _app()
    box = BoxConfig(id="b1", name="工具", rules=[])
    cfg = BoxesConfig(root_dir="D:/x", boxes=[box])
    w = AutoFilingSettingsWidget(cfg, {})
    panel = w._box_widgets["b1"]
    panel.prog_edit.setText(" cc-switch , codex ")
    entries = panel.collect_rules()
    assert "prog:cc-switch" in entries
    assert "prog:codex" in entries


def test_prog_rules_roundtrip_populate_input():
    _app()
    box = BoxConfig(id="b1", name="工具", rules=["prog:cc-switch", "kw:报告"])
    cfg = BoxesConfig(root_dir="D:/x", boxes=[box])
    w = AutoFilingSettingsWidget(cfg, {})
    panel = w._box_widgets["b1"]

    w.apply_to_config()
    out = set(box.rules)
    assert "prog:cc-switch" in out
    assert "kw:报告" in out


def test_remembered_entries_are_listed_and_removable():
    _app()
    box = BoxConfig(id="b1", name="图片盒", rules=["image"])
    cfg = BoxesConfig(root_dir="D:/x", boxes=[box],
                     remembered={".png": "b1", ".jpg": "b1"})
    w = AutoFilingSettingsWidget(cfg, {})

    assert set(w._remembered_working) == {".png", ".jpg"}

    w._forget(".png")
    assert set(w._remembered_working) == {".jpg"}

    w.apply_to_config()
    assert cfg.remembered == {".jpg": "b1"}


def test_remembered_empty_state_and_unknown_box_label():
    _app()
    box = BoxConfig(id="b1", name="图片盒")
    cfg = BoxesConfig(root_dir="D:/x", boxes=[box], remembered={})
    w = AutoFilingSettingsWidget(cfg, {})
    assert w._remembered_working == {}

    # 未知 box_id 显示原始 id，不抛异常
    w._remembered_working[".gif"] = "missing"
    w._rebuild_remembered_rows()
    w.apply_to_config()
    assert cfg.remembered == {".gif": "missing"}
