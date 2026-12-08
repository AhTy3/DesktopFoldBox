"""更名：目标文件夹已存在时直接显示那个盒子。

行为契约（2026-11-11 用户要求）：
- 目录已存在 → 不搬、不覆盖、不删原目录，直接把盒子切到该文件夹显示；
- 目录不存在 → 维持老逻辑（改目录名 / 建目录）；
- 目标是文件不是文件夹 → 拒绝，不做任何改动；
- 保存配置失败 → 回滚盒子名与显示目录，磁盘内容不动。
"""

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from src.core.box_model import BoxConfig
from src.ui import fold_box_rename as ops_mod
from src.ui.fold_box_operations import FoldBoxOperationsHelper


class _Label:
    def __init__(self):
        self.text = ""

    def setText(self, text):  # noqa: N802 (Qt 命名)
        self.text = text


class _TitleBar:
    def __init__(self):
        self.name_label = _Label()


class _FakeBox:
    def __init__(self, cfg, root, manager):
        self.config = cfg
        self.manager = manager
        self.title_bar = _TitleBar()
        self.box_dir = os.path.join(str(root), cfg.name)
        self.visible = True
        self.switched = []
        self.sync_calls = 0

    def set_box_directory(self, directory):
        self.box_dir = directory
        self.switched.append(directory)

    def _sync_available_boxes(self):
        self.sync_calls += 1


class _FakeTray:
    def __init__(self):
        self.messages = []

    def show_filing_feedback(self, message):
        self.messages.append(message)


class _FakeManager:
    def __init__(self, root, boxes):
        self.boxes_config = SimpleNamespace(root_dir=str(root), boxes=boxes)
        self.boxes = []
        self.saved = 0
        self.save_result = True
        self._tray_manager = _FakeTray()

    def save_state(self):
        self.saved += 1
        return self.save_result


def _setup(tmp_path, old="旧盒子"):
    root = tmp_path / "boxes"
    root.mkdir()
    cfg = BoxConfig(id="box_a", name=old)
    manager = _FakeManager(root, [cfg])
    box = _FakeBox(cfg, root, manager)
    manager.boxes = [box]
    return FoldBoxOperationsHelper(box), box, manager, cfg, root


def _patch_dialog(monkeypatch, new_name, answer=True):
    monkeypatch.setattr(
        ops_mod,
        "QInputDialog",
        SimpleNamespace(getText=lambda *a, **k: (new_name, answer)),
    )
    warnings = []
    monkeypatch.setattr(
        ops_mod,
        "QMessageBox",
        SimpleNamespace(warning=lambda *a, **k: warnings.append(a[1:])),
    )
    return warnings


def test_rename_to_existing_folder_switches_display(tmp_path, monkeypatch):
    helper, box, manager, cfg, root = _setup(tmp_path)
    (root / "旧盒子").mkdir()
    (root / "旧盒子" / "旧.txt").write_text("old", encoding="utf-8")
    (root / "新盒子").mkdir()
    (root / "新盒子" / "新.txt").write_text("new", encoding="utf-8")

    warnings = _patch_dialog(monkeypatch, "新盒子")
    helper.rename_box()

    assert warnings == []
    assert cfg.name == "新盒子"
    assert box.title_bar.name_label.text == "新盒子"
    assert box.box_dir == str(root / "新盒子")
    assert box.switched[-1] == str(root / "新盒子")
    assert manager.saved == 1
    # 磁盘：原目录与目标目录都在，没搬、没删、没覆盖
    assert (root / "旧盒子" / "旧.txt").read_text(encoding="utf-8") == "old"
    assert (root / "新盒子" / "新.txt").read_text(encoding="utf-8") == "new"
    assert manager._tray_manager.messages == ["已显示现有文件夹：新盒子（原文件夹保留）"]


def test_rename_to_missing_folder_still_renames_directory(tmp_path, monkeypatch):
    helper, box, manager, cfg, root = _setup(tmp_path)
    (root / "旧盒子").mkdir()
    (root / "旧盒子" / "a.txt").write_text("a", encoding="utf-8")

    warnings = _patch_dialog(monkeypatch, "新盒子")
    helper.rename_box()

    assert warnings == []
    assert cfg.name == "新盒子"
    assert not (root / "旧盒子").exists()
    assert (root / "新盒子" / "a.txt").read_text(encoding="utf-8") == "a"
    assert manager.saved == 1


def test_rename_to_existing_file_is_rejected(tmp_path, monkeypatch):
    helper, box, manager, cfg, root = _setup(tmp_path)
    (root / "旧盒子").mkdir()
    (root / "新盒子").write_text("i am a file", encoding="utf-8")

    warnings = _patch_dialog(monkeypatch, "新盒子")
    helper.rename_box()

    assert warnings and "不是文件夹" in warnings[0][1]
    assert cfg.name == "旧盒子"
    assert box.box_dir == str(root / "旧盒子")
    assert manager.saved == 0


def test_switch_rolls_back_when_save_fails(tmp_path, monkeypatch):
    helper, box, manager, cfg, root = _setup(tmp_path)
    (root / "旧盒子").mkdir()
    (root / "新盒子").mkdir()
    (root / "新盒子" / "b.txt").write_text("b", encoding="utf-8")
    manager.save_result = False

    warnings = _patch_dialog(monkeypatch, "新盒子")
    helper.rename_box()

    assert cfg.name == "旧盒子"
    assert box.title_bar.name_label.text == "旧盒子"
    assert box.box_dir == str(root / "旧盒子")
    assert warnings and "恢复原盒子名" in warnings[0][1]
    assert (root / "新盒子" / "b.txt").read_text(encoding="utf-8") == "b"


def test_rename_to_another_box_name_is_rejected(tmp_path, monkeypatch):
    helper, box, manager, cfg, root = _setup(tmp_path)
    (root / "旧盒子").mkdir()
    manager.boxes_config.boxes.append(BoxConfig(id="box_b", name="新盒子"))

    warnings = _patch_dialog(monkeypatch, "新盒子")
    helper.rename_box()

    assert warnings and "已有同名盒子" in warnings[0][1]
    assert cfg.name == "旧盒子"


def test_all_boxes_refresh_available_names(tmp_path, monkeypatch):
    helper, box, manager, cfg, root = _setup(tmp_path)
    (root / "旧盒子").mkdir()
    (root / "新盒子").mkdir()
    sibling = _FakeBox(BoxConfig(id="box_c", name="兄弟"), root, manager)
    manager.boxes.append(sibling)

    _patch_dialog(monkeypatch, "新盒子")
    helper.rename_box()

    assert sibling.sync_calls >= 1
    assert box.sync_calls >= 1
