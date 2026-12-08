from src.ui.desktop_layer import DesktopManager
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


class _ArrangeManager:
    def __init__(self):
        self.calls = []

    def apply_layout_preset(self, preset_name):
        self.calls.append(preset_name)


def test_apply_layout_preset_delegates_without_extra_state():
    manager = object.__new__(DesktopManager)
    manager._arrange_mgr = _ArrangeManager()

    manager.apply_layout_preset("minimal")

    assert manager._arrange_mgr.calls == ["minimal"]


def test_status_feedback_delegates_to_feedback_helper(monkeypatch):
    manager = object.__new__(DesktopManager)
    calls = []
    monkeypatch.setattr(
        "src.ui.desktop_layer.show_status",
        lambda message, level="success": calls.append((message, level)),
    )

    manager._show_status_feedback("已完成")
    assert calls == [("已完成", "success")]


def test_refresh_all_boxes_coalesces_repeated_requests():
    app = QApplication.instance() or QApplication([])
    manager = object.__new__(DesktopManager)

    class _Box:
        def __init__(self):
            self.refresh_count = 0

        def refresh_files(self):
            self.refresh_count += 1

    boxes = [_Box(), _Box()]
    manager.boxes = boxes

    manager.refresh_all_boxes()
    manager.refresh_all_boxes()
    assert all(box.refresh_count == 0 for box in boxes)

    QTest.qWait(60)
    app.processEvents()
    assert [box.refresh_count for box in boxes] == [1, 1]
    manager._refresh_timer.stop()


def test_on_box_state_changed_updates_collapsed_and_saves():
    """ITER-033：用户主动切换后立即落盘 collapsed，不依赖后续几何事件。"""
    from src.core.box_model import BoxesConfig, BoxConfig

    manager = object.__new__(DesktopManager)
    save_calls = []
    manager.request_save = lambda: save_calls.append(1)
    manager.boxes_config = BoxesConfig(boxes=[
        BoxConfig(id="work", name="工作材料"),
        BoxConfig(id="tools", name="常用工具", collapsed=False),
    ])

    manager.on_box_state_changed("work", True)

    assert manager.boxes_config.boxes[0].collapsed is True
    assert manager.boxes_config.boxes[1].collapsed is False
    assert save_calls == [1]



def test_build_scanner_boxes_filters_ruleless(tmp_path):
    from src.core.box_model import BoxesConfig, BoxConfig
    manager = object.__new__(DesktopManager)
    (tmp_path / "盒1").mkdir()
    manager.boxes_config = BoxesConfig(root_dir=str(tmp_path), boxes=[
        BoxConfig(id="b1", name="盒1", rules=["word"]),
        BoxConfig(id="b2", name="盒2", rules=[]),
    ])
    out = manager._build_scanner_boxes()
    assert set(out) == {"b1"}
    assert out["b1"][1] == {"word"}


def test_sync_scanner_starts_when_enabled_and_stops_when_disabled(tmp_path):
    app = QApplication.instance() or QApplication([])
    from src.core.box_model import BoxesConfig, BoxConfig
    manager = object.__new__(DesktopManager)
    (tmp_path / "盒1").mkdir()
    manager.boxes_config = BoxesConfig(root_dir=str(tmp_path), boxes=[
        BoxConfig(id="b1", name="盒1", rules=["word"]),
    ])
    from src.services.history_service import HistoryService
    manager.history_service = HistoryService()
    manager.app_settings = {"enable_auto_filing": True}
    manager._app_setting = lambda k, d=False: {"enable_auto_filing": True}.get(k, d)
    manager._sync_scanner()
    assert manager._scanner is not None
    assert manager._scanner.is_running()
    manager._scanner.stop()

    # 关闭总控 → 停止并清空 scanner
    manager.app_settings = {"enable_auto_filing": False}
    manager._app_setting = lambda k, d=False: {"enable_auto_filing": False}.get(k, d)
    manager._sync_scanner()
    assert getattr(manager, "_scanner", None) is None


def test_resolve_conflict_moves_and_removes():
    from types import SimpleNamespace
    manager = object.__new__(DesktopManager)

    class _Scanner:
        def __init__(self):
            self.conflicts = [{"path": "P"}]

        def remove_conflict(self, path):
            self.conflicts.clear()
            return True

    manager._scanner = _Scanner()
    b1 = SimpleNamespace(config=SimpleNamespace(id="b1"))
    manager.boxes = [b1]
    calls = []

    class _FS:
        def move_into_box(self, path, box):
            calls.append((path, box))
            return True, "ok"

    manager._file_service = _FS()
    ok, msg = manager.resolve_conflict("P", "b1")
    assert ok
    assert calls == [("P", b1)]
    assert manager._scanner.conflicts == []


def test_resolve_conflict_without_scanner_returns_error():
    manager = object.__new__(DesktopManager)
    manager._scanner = None
    manager.boxes = []
    ok, msg = manager.resolve_conflict("P", "b1")
    assert not ok


def test_scanner_feedback_includes_skipped_files():
    from src.services.filing_feedback import FilingSummary

    manager = object.__new__(DesktopManager)
    messages = []
    manager._tray_manager = type(
        "Tray", (), {"show_filing_feedback": messages.append}
    )()
    scanner = type("Scanner", (), {})()
    scanner.last_summary = FilingSummary(skipped=2)

    manager._on_scanner_scan_finished(scanner)

    assert messages == ["2 个文件归纳失败，已保留原位置"]


def test_scanner_feedback_refreshes_boxes_after_files_move():
    from src.services.filing_feedback import FilingSummary

    manager = object.__new__(DesktopManager)
    manager._tray_manager = type(
        "Tray", (), {"show_filing_feedback": lambda *_args: None}
    )()
    refreshes = []
    manager.refresh_all_boxes = lambda: refreshes.append(True)
    scanner = type("Scanner", (), {})()
    scanner.last_summary = FilingSummary(moved=[("desktop/a.docx", "box/a.docx")])

    manager._on_scanner_scan_finished(scanner)

    assert refreshes == [True]


def test_undo_last_filing_refreshes_boxes_only_after_success():
    manager = object.__new__(DesktopManager)
    refreshes = []

    class _Scanner:
        def undo_last_filing(self):
            return True, "desktop/a.docx"

    manager._scanner = _Scanner()
    manager.refresh_all_boxes = lambda: refreshes.append(True)

    ok, _msg = manager.undo_last_filing()

    assert ok
    assert refreshes == [True]
