"""逆向防呆交互修复的离屏单元测试。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from src.core.box_model import DEFAULT_SETTINGS, BoxConfig, BoxesConfig
from src.ui.emergency_panel import EmergencyPanel
from src.ui.fold_box_title_bar import FoldBoxTitleBar
from src.ui.folder_drop_dialog import FolderDropDialog
from src.ui.settings_dialog import SettingsDialog
from src.ui.setup_wizard import SetupWizard


def _app():
    return QApplication.instance() or QApplication([])


def test_wizard_reconfigure_cancelled_does_not_mutate_original_config(monkeypatch, tmp_path):
    """P0: 设置窗口内跑完首次向导后点取消，不得篡改原 BoxesConfig 与 app_settings。"""
    _app()
    orig_boxes = [BoxConfig(id="b1", name="工作")]
    orig_root = str(tmp_path / "orig")
    cfg = BoxesConfig(root_dir=orig_root, boxes=orig_boxes)
    app_settings = {"theme_name": "light_glass", "z_order_mode": "smart"}
    dlg = SettingsDialog(cfg, app_settings)
    new_root = str(tmp_path / "new_root")

    class _FakeWizard:
        def __init__(self, parent=None):
            pass

        def exec(self):
            return 1

        def get_choices(self):
            return {
                "storage_root": new_root,
                "box_mode": "custom",
                "box_names": ["新盒A", "新盒B"],
                "z_order": "floating",
                "theme": "dark_glass",
            }

    import src.ui.setup_wizard as wizard_mod
    monkeypatch.setattr(wizard_mod, "SetupWizard", _FakeWizard)

    try:
        dlg._reopen_first_run_wizard()
        dlg.reject()

        assert cfg.root_dir == orig_root
        assert [b.name for b in cfg.boxes] == ["工作"]
        assert app_settings["theme_name"] == "light_glass"
        assert app_settings["z_order_mode"] == "smart"
        assert dlg.boxes_reconfigured is True
        assert [b.name for b in dlg.pending_boxes] == ["新盒A", "新盒B"]
    finally:
        dlg.close()


def test_restore_defaults_requires_confirmation_and_resets_subwidgets(monkeypatch):
    """P1: 点击恢复默认需二次确认，且确认后完整重置主面板与子组件。"""
    _app()
    cfg = BoxesConfig(root_dir="D:/x", boxes=[BoxConfig(id="b1", name="盒")])
    dlg = SettingsDialog(cfg, {"theme_name": "dark_glass", "filename_lines": 3})
    try:
        dlg.icon_size_slider.setValue(96)
        dlg.theme_widget.theme_combo.setCurrentIndex(1)
        dlg.drawer_widget.drawer_max_spin.setValue(12)
        dlg.layout_widget.grid_columns_spin.setValue(7)
        dlg.auto_filing_widget.enable_check.setChecked(True)
        dlg.filename_lines_combo.setCurrentIndex(2)

        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.No)
        dlg._reset_to_defaults()
        assert dlg.icon_size_slider.value() == 96
        assert dlg.theme_widget.theme_combo.currentIndex() == 1

        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.Yes)
        dlg._reset_to_defaults()
        assert dlg.icon_size_slider.value() == DEFAULT_SETTINGS["icon_size"]
        assert dlg.filename_lines_combo.currentIndex() == DEFAULT_SETTINGS["filename_lines"] - 1
        assert dlg.theme_widget.theme_combo.currentIndex() == 0
        assert dlg.drawer_widget.drawer_max_spin.value() == DEFAULT_SETTINGS["drawer_max_items"]
        assert dlg.layout_widget.grid_columns_spin.value() == DEFAULT_SETTINGS["grid_columns"]
        assert dlg.auto_filing_widget.enable_check.isChecked() is DEFAULT_SETTINGS["enable_auto_filing"]
    finally:
        dlg.close()


def test_title_bar_elides_long_name_without_pushing_pin_button_offscreen():
    """P1: 超长标题在窄盒子下应省略显示，且不把固定按钮和计数徽标挤出可视区。"""
    app = _app()
    long_name = "超长盒子名称测试_" * 12
    bar = FoldBoxTitleBar(long_name, "#4A90D9")
    try:
        bar.set_file_count(18)
        bar.resize(220, 36)
        bar.show()
        app.processEvents()

        assert bar.btn_pin.geometry().right() <= bar.width()
        assert bar.count_label.geometry().right() <= bar.btn_pin.geometry().left()
        assert bar.name_label.toolTip() == long_name
        assert len(bar.name_label.text()) < len(long_name)
    finally:
        bar.deleteLater()
        app.processEvents()


def test_core_dialogs_are_not_hard_fixed_and_avoid_accidental_enter_default():
    """P1 & P2: 核心弹窗允许缩放到屏幕内，且高危/底部按钮不开启 autoDefault 陷阱。"""
    _app()
    cfg = BoxesConfig(root_dir="D:/x", boxes=[BoxConfig(id="b1", name="盒")])
    settings_dlg = SettingsDialog(cfg, {})
    wizard = SetupWizard()
    panel = EmergencyPanel(manager=None)
    drop_dlg = FolderDropDialog("重要资料")
    try:
        assert settings_dlg.minimumWidth() < settings_dlg.maximumWidth()
        assert wizard.minimumWidth() < wizard.maximumWidth()
        assert panel.minimumWidth() < panel.maximumWidth()

        assert settings_dlg.btn_restore_defaults.autoDefault() is False
        assert settings_dlg.btn_cancel.autoDefault() is False
        assert settings_dlg.btn_save.autoDefault() is False

        for btn in drop_dlg.findChildren(QPushButton):
            assert btn.autoDefault() is False
            assert btn.isDefault() is False
    finally:
        settings_dlg.close()
        wizard.close()
        panel.close()
        drop_dlg.close()


def test_settings_search_switches_away_from_hidden_current_page():
    """P2: 搜索隐藏当前激活分页时，自动切换到首个可见分页，避免右侧显示幽灵页。"""
    _app()
    cfg = BoxesConfig(root_dir="D:/x", boxes=[BoxConfig(id="b1", name="盒")])
    dlg = SettingsDialog(cfg, {})
    try:
        dlg._nav.setCurrentRow(4)  # 高级页
        dlg._search_edit.setText("默认透明度")
        cur = dlg._nav.currentRow()
        assert cur == 0
        assert not dlg._nav.item(cur).isHidden()
        assert dlg._stack.currentIndex() == 0
    finally:
        dlg.close()


def test_copy_path_flashes_button_inline_without_blocking_dialog(monkeypatch):
    """零打断微交互：复制路径后按钮原地变态为 '✓ 已复制'，无提示时使用轻量 Toast。"""
    app = _app()
    from src.ui.base_dialog import BaseManagerDialog

    class _DummyDialog(BaseManagerDialog):
        def refresh(self):
            pass

    dlg = _DummyDialog("测试")
    btn = QPushButton("复制路径", dlg)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("不应弹窗")))
    try:
        dlg._copy_path("D:/tmp/demo.txt", trigger_btn=btn)
        assert app.clipboard().text() == "D:/tmp/demo.txt"
        assert btn.text() == "✓ 已复制"

        dlg._copy_path("")
    finally:
        dlg.close()


def test_backup_buttons_use_non_blocking_status_feedback(monkeypatch, tmp_path):
    """零打断微交互：配置导出成功后不弹模态框，改用轻量状态提示。"""
    _app()
    from PySide6.QtWidgets import QFileDialog, QWidget
    import src.ui.backup_buttons as backup_mod

    class _Host(QWidget):
        def __init__(self):
            super().__init__()
            self.status_messages = []

        def _show_status(self, text):
            self.status_messages.append(text)

    host = _Host()
    target = str(tmp_path / "backup.zip")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (target, "zip"))
    monkeypatch.setattr(backup_mod, "export_bundle", lambda path: None)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("不应弹窗")))

    try:
        backup_mod._export(host)
        assert len(host.status_messages) == 1
        assert "backup.zip" in host.status_messages[0]
    finally:
        host.close()


def test_auto_filing_remembered_row_hover_reveal_and_status_toast():
    """Hover Reveal 降噪与轻量 Toast 替换安全。"""
    app = _app()
    from src.ui.auto_filing_widget import _HoverRevealRow
    from src.ui.status_feedback import show_status

    removed = []
    row = _HoverRevealRow(".png → 图片", lambda: removed.append(".png"))
    t1 = t2 = None
    try:
        assert row._effect.opacity() == 0.0
        row._animate_opacity(1.0)
        assert row._anim is not None
        row.clear_btn.click()
        assert removed == [".png"]

        t1 = show_status("第一条提示", timeout_ms=500)
        t2 = show_status("第二条提示", timeout_ms=500)
        app.processEvents()
        assert t1 is not None and t2 is not None
    finally:
        if t2 is not None:
            t2.close()
        if row._anim is not None:
            row._anim.stop()
        row.close()
        row.deleteLater()
        app.processEvents()
