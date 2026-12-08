"""DesktopManager.resolve_conflict 的冲突归属记忆契约（F-1）。

用轻量替身直接调用未绑定方法，避免构造完整 DesktopManager 窗口。
"""
from types import SimpleNamespace

from src.ui.desktop_layer import DesktopManager


class _Scanner:
    def __init__(self):
        self.removed = []
        self.remembered = {}

    def remove_conflict(self, path):
        self.removed.append(path)


def _fake_manager(scanner, saved, moved):
    box = SimpleNamespace(config=SimpleNamespace(id="doc", name="文档盒"))
    manager = SimpleNamespace(
        _scanner=scanner,
        boxes=[box],
        boxes_config=SimpleNamespace(remembered={}),
        _file_service=SimpleNamespace(
            move_into_box=lambda path, b: (moved.append(path) or True, "ok")
        ),
        request_save=lambda: saved.append(1),
    )
    manager._remembered_map = lambda: dict(manager.boxes_config.remembered)
    return manager


def test_resolve_conflict_remembers_extension(tmp_path):
    target = tmp_path / "报告.docx"
    target.write_text("x", encoding="utf-8")
    scanner = _Scanner()
    saved, moved = [], []
    manager = _fake_manager(scanner, saved, moved)

    ok, _msg = DesktopManager.resolve_conflict(
        manager, str(target), "doc", remember=True)

    assert ok is True
    assert scanner.removed == [str(target)]
    assert manager.boxes_config.remembered == {".docx": "doc"}
    assert scanner.remembered == {".docx": "doc"}
    assert saved == [1]


def test_resolve_conflict_without_remember_does_not_persist(tmp_path):
    target = tmp_path / "报告.docx"
    target.write_text("x", encoding="utf-8")
    scanner = _Scanner()
    saved, moved = [], []
    manager = _fake_manager(scanner, saved, moved)

    ok, _msg = DesktopManager.resolve_conflict(manager, str(target), "doc")

    assert ok is True
    assert manager.boxes_config.remembered == {}
    assert saved == []
