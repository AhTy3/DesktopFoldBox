"""Exercise background shutdown and desktop workbench regressions."""

import ctypes
from ctypes import wintypes
from threading import Event
from types import SimpleNamespace
import zipfile

import pytest
from PySide6.QtCore import QEvent, QRect, QStandardPaths, QTimer, Qt
from PySide6.QtGui import QColor, QFocusEvent, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QLineEdit, QPlainTextEdit, QTreeWidget

from src.core.box_model import BoxConfig, BoxesConfig
from src.core.box_rules import EXCLUDE_NAME_PREFIX
from src.core.config_bundle import RestoreFailed, apply_pending_restore
from src.desktop.global_hotkeys import GlobalHotkeys, WM_HOTKEY
from src.services.desktop_scanner import DesktopScanner
from src.services.scan_scheduler import ScanScheduler, shutdown_scan_pool
from src.ui import thumbnail_cache
from src.ui.auto_filing_widget import AutoFilingSettingsWidget
from src.ui.box_search import BoxSearchDialog, SearchEntry
from src.ui.grid_interaction import _FilenameEditor, show_preview
from src.ui.screen_layouts import ScreenLayouts


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("corrupt", [True, False])
def test_startup_quarantines_invalid_bundle_once(tmp_path, corrupt):
    config = tmp_path / "config"
    config.mkdir()
    settings = config / "settings.json"
    settings.write_bytes(b"original")
    pending = config / "pending_restore.zip"
    if corrupt:
        pending.write_bytes(b"bad zip")
    else:
        with zipfile.ZipFile(pending, "w") as archive:
            archive.writestr("config/settings.json", "{}")
            archive.writestr("config/boxes.json", '{"root_dir":"unavailable","boxes":[]}')
    original = pending.read_bytes()

    with pytest.raises(RestoreFailed, match="已隔离恢复包"):
        apply_pending_restore(tmp_path)

    assert not apply_pending_restore(tmp_path)
    assert next(config.glob("pending_restore.failed-*.zip")).read_bytes() == original
    assert settings.read_bytes() == b"original"


def test_scheduler_stop_and_shutdown_wait_for_running_job(app, tmp_path):
    started, exited = Event(), Event()
    notifications = []

    def run_scan(*, cancelled, notify):
        started.set()
        assert not notify
        if cancelled.wait(3):
            exited.set()

    scheduler = ScanScheduler(str(tmp_path), 60_000, run_scan, lambda: notifications.append(True))
    scheduler.start()
    try:
        scheduler._dispatch()
        assert started.wait(3)
        scheduler._dispatch()
        assert scheduler.busy and scheduler._pending
    finally:
        scheduler.stop()
        shutdown_scan_pool()
    app.processEvents()
    assert exited.is_set()
    assert not scheduler.busy and not notifications


def test_conflict_snapshot_cannot_mutate_queue(app, tmp_path):
    source = tmp_path / "notes.md"
    source.touch()
    scanner = DesktopScanner(str(tmp_path), {
        name: (str(tmp_path / name), {"ext:md"}) for name in ("first", "second")
    })
    first_result = scanner.scan_once()
    snapshot = scanner.conflicts
    snapshot[0].box_ids.clear()
    scanner.update_rules({"changed": (str(tmp_path / "changed"), {"ext:md"}), **scanner.boxes}, {})
    scanner.scan_once()

    assert first_result.conflicts[0].box_ids == {"first", "second"}
    assert scanner.take_conflicts()[0].box_ids == {"first", "second", "changed"}
    assert not scanner.conflicts


def test_native_hotkey_message_dispatches_registered_callback(app, monkeypatch):
    called = []
    hotkeys = GlobalHotkeys(app, ())
    hotkeys._callbacks[2] = lambda: called.append(True)
    message = wintypes.MSG(message=WM_HOTKEY, wParam=2)
    monkeypatch.setattr(QTimer, "singleShot", lambda _delay, callback: callback())
    assert hotkeys.nativeEventFilter(b"windows_dispatcher_MSG", ctypes.addressof(message)) == (True, 0)
    assert called == [True]
    assert hotkeys.nativeEventFilter(b"other", ctypes.addressof(message)) == (False, 0)


def test_search_arrows_choose_result_and_enter_opens_it(app, monkeypatch):
    dialog = BoxSearchDialog(SimpleNamespace(boxes=[]))
    entries = [SearchEntry("box", "Box", name, name, (name,)) for name in ("a.txt", "b.txt")]
    dialog._indexed((entries, 0))
    opened = []
    monkeypatch.setattr(dialog, "_open", lambda item: opened.append(item.data(Qt.UserRole)))
    dialog.query.setText(".txt")
    QTest.keyClick(dialog.query, Qt.Key_Down)
    QTest.keyClick(dialog.query, Qt.Key_Down)
    QTest.keyClick(dialog.query, Qt.Key_Return)
    QTest.keyClick(dialog.query, Qt.Key_Up)
    assert opened == entries[1:]
    assert dialog.matches.currentRow() == 0
    dialog.shutdown()


def test_thumbnail_pool_finishes_and_delivers_image(app, tmp_path, monkeypatch):
    cache = thumbnail_cache._ThumbnailCache()
    cache._dir = tmp_path / "thumbs"
    monkeypatch.setattr(thumbnail_cache, "_cache", cache)
    source = tmp_path / "source.png"
    image = QImage(25, 10, QImage.Format_RGB32)
    image.fill(QColor("red"))
    assert image.save(str(source))
    label = QLabel()
    thumbnail_cache.request_thumbnail(str(source), 20, label)
    assert cache._pool.waitForDone(3000)
    app.processEvents()
    assert label.pixmap().width() == 20
    thumbnail_cache.shutdown_thumbnail_cache()
    assert thumbnail_cache._cache is None


def test_filename_editor_closes_on_focus_loss(app):
    editor = _FilenameEditor()
    editor.show()
    QApplication.sendEvent(editor, QFocusEvent(QEvent.FocusOut))
    assert editor.isHidden()


def test_long_text_preview_can_scroll(app, tmp_path, monkeypatch):
    path = tmp_path / "preview.txt"
    path.write_text("a long preview line\n" * 300, encoding="utf-8")
    observed = []

    def inspect(dialog):
        dialog.show()
        app.processEvents()
        viewer = dialog.findChild(QPlainTextEdit)
        observed.extend([viewer.isReadOnly(), viewer.verticalScrollBar().maximum() > 0,
                         "预览到此为止" in viewer.toPlainText()])
        dialog.close()

    monkeypatch.setattr(QDialog, "exec", inspect)
    show_preview(QLineEdit(), str(path))
    assert observed == [True, True, True]


def test_global_exclusions_merge_legacy_rules_and_feed_preview(app, tmp_path, monkeypatch):
    box = BoxConfig("box", "Box", rules=["ext:md", "exclude-prefix:keep"])
    config = BoxesConfig(str(tmp_path), [box], filing_exclusions=[EXCLUDE_NAME_PREFIX + "stay.md"])
    panel = AutoFilingSettingsWidget(config)
    import src.ui.filing_preview as preview
    observed = []
    monkeypatch.setattr(preview, "show_filing_preview",
                        lambda *_args, exclusions: observed.extend(exclusions))
    panel.preview(config.root_dir)
    panel.apply_to_config()
    assert set(observed) == set(config.filing_exclusions) == {"exclude-prefix:keep", EXCLUDE_NAME_PREFIX + "stay.md"}
    assert box.rules == ["ext:md"]


def test_screen_layout_clamps_saved_boxes_and_retains_expanded_size(tmp_path):
    area = QRect(0, 0, 800, 600)
    screen = SimpleNamespace(availableGeometry=lambda: area)
    cfg = BoxConfig("box", "Box")
    moved = []
    box = SimpleNamespace(config=cfg, _display_mode="box", _saved_expanded_size=(100, 100),
                          move_screen=lambda x, y: moved.append((x, y)), apply_state=lambda: None)
    layouts = ScreenLayouts.__new__(ScreenLayouts)
    layouts.manager = SimpleNamespace(boxes=[box])
    layouts.app = SimpleNamespace(primaryScreen=lambda: screen, screens=lambda: [screen], screenAt=lambda _: None)
    layouts._apply({"box": [950, 1200, 200, 150]})
    assert moved == [(600, 450)]
    assert box._saved_expanded_size == (200, 150)
    assert not layouts._setting_layout


def test_filing_preview_dialog_reports_plans_without_moving_files(app, tmp_path, monkeypatch):
    from src.ui.filing_preview import show_filing_preview

    desktop = tmp_path / "desktop"
    desktop.mkdir()
    source = desktop / "notes.md"
    source.touch()
    storage = tmp_path / "storage"
    box = BoxConfig("box", "Notes")
    (storage / box.name).mkdir(parents=True)
    monkeypatch.setattr(QStandardPaths, "writableLocation", lambda _location: str(desktop))
    result = []
    timer = QTimer()

    def check_preview():
        dialog = app.activeModalWidget()
        if dialog is None:
            return
        tree = dialog.findChild(QTreeWidget)
        if tree.topLevelItemCount():
            result.append((tree.topLevelItem(0).text(0), tree.topLevelItem(0).text(1)))
            dialog.reject()

    timer.timeout.connect(check_preview)
    timer.start(10)
    timeout = QTimer()
    timeout.setSingleShot(True)
    timeout.timeout.connect(lambda: app.activeModalWidget().reject())
    timeout.start(3000)
    try:
        assert not show_filing_preview(None, str(storage), [(box, {"ext:md"})], {}, False)
    finally:
        timer.stop()
        timeout.stop()
        shutdown_scan_pool()
    assert result == [("notes.md", "Notes")]
    assert source.exists()
