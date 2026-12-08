"""Regression coverage for the desktop workbench additions."""

import json
import os
import zipfile

import pytest

from src.core.box_model import BoxConfig, BoxesConfig, ensure_box_directories, resolve_box_directory
from src.core.config_bundle import apply_pending_restore, export_bundle, queue_restore
from src.services.desktop_scanner import DesktopScanner


def test_dry_run_preserves_files_and_applies_global_exclusions(tmp_path):
    desktop = tmp_path / "desktop"
    desktop.mkdir()
    archive = tmp_path / "archive"
    archive.mkdir()
    normal = tmp_path / "normal"
    normal.mkdir()
    for name in ("old.md", "keep.md", "new.md"):
        (desktop / name).write_text(name, encoding="utf-8")
    for name in ("old.md", "keep.md"):
        os.utime(desktop / name, (100_000, 100_000))
    scanner = DesktopScanner(str(desktop), {
        "archive": (str(archive), {"ext:md", "age:7", "exclude-prefix:keep"}),
        "normal": (str(normal), {"ext:md", "age:7"}),
    }, remembered={".md": "archive"})

    preview = scanner.scan_once(preview=True)

    assert preview.planned == [(str(desktop / "old.md"), "archive")]
    assert sorted(path.name for path in desktop.iterdir()) == ["keep.md", "new.md", "old.md"]
    assert not list(archive.iterdir()) and not list(normal.iterdir())
    assert scanner.last_result is None and not scanner.conflicts


def test_portal_does_not_create_or_relocate_an_external_directory(tmp_path):
    root = tmp_path / "box-root"
    external = tmp_path / "external"
    root.mkdir()
    external.mkdir()
    box = BoxConfig("external", "Box", external_dir=str(external))

    ensure_box_directories(BoxesConfig(str(root), [box]))

    assert os.path.samefile(resolve_box_directory(str(root), box), external)
    assert not (root / box.name).exists()
    box.external_dir = str(tmp_path.anchor)
    assert resolve_box_directory(str(root), box) is None


def test_config_bundle_restore_preserves_previous_files(tmp_path):
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    for root in (source, destination):
        (root / "config").mkdir(parents=True)
        (root / "config" / "settings.json").write_text(
            json.dumps({"enable_auto_filing": True, "theme_name": root.name}), encoding="utf-8",
        )
        (root / "config" / "boxes.json").write_text(
            json.dumps({"root_dir": str(tmp_path), "boxes": []}), encoding="utf-8",
        )
    bundle = tmp_path / "backup.zip"

    export_bundle(bundle, source)
    queue_restore(bundle, destination)
    assert apply_pending_restore(destination)
    settings = json.loads((destination / "config" / "settings.json").read_text(encoding="utf-8"))
    assert settings["theme_name"] == "source"
    assert settings["enable_auto_filing"] is False
    backup = next((destination / "config").glob("before_restore-*.zip"))
    with zipfile.ZipFile(backup) as archive:
        assert json.loads(archive.read("config/settings.json"))["theme_name"] == "destination"


def test_config_bundle_rejects_entries_outside_config_and_themes(tmp_path):
    bundle = tmp_path / "invalid.zip"
    with zipfile.ZipFile(bundle, "w") as archive:
        archive.writestr("themes/../config/extra.json", "{}")

    with pytest.raises(ValueError):
        queue_restore(bundle, tmp_path)

    assert not (tmp_path / "config").exists()


def test_search_indexes_pinyin_and_initials(tmp_path):
    from src.ui.box_search import index_boxes

    (tmp_path / "报告.pdf").touch()
    entries, unreadable = index_boxes([("work", "Work", str(tmp_path))])

    assert unreadable == 0
    assert entries[0].box_id == "work"
    assert entries[0].keys == ("报告.pdf", "baogao.pdf", "bg.pdf")


def test_box_search_match_list_starts_copy_drag_with_file_url(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QDrag
    from PySide6.QtWidgets import QAbstractItemView, QApplication, QListWidgetItem
    from src.ui.box_search import SearchEntry, _DraggableMatchList

    QApplication.instance() or QApplication([])
    sample = tmp_path / "demo.txt"
    sample.write_text("hi", encoding="utf-8")

    captured = {}

    def fake_exec(self, actions):
        captured["actions"] = actions
        captured["urls"] = [u.toLocalFile() for u in self.mimeData().urls()]
        return Qt.CopyAction

    monkeypatch.setattr(QDrag, "exec", fake_exec)

    listing = _DraggableMatchList()
    listing.setDragEnabled(True)
    listing.setDragDropMode(QAbstractItemView.DragOnly)
    item = QListWidgetItem("demo.txt", listing)
    item.setData(Qt.UserRole, SearchEntry("b1", "Box", str(sample), "demo.txt", ("demo.txt",)))
    listing.setCurrentItem(item)

    listing.startDrag(Qt.CopyAction)

    assert captured["actions"] == Qt.CopyAction
    assert [os.path.normpath(p) for p in captured["urls"]] == [os.path.normpath(os.fspath(sample))]


def test_paste_clipboard_to_dir_handles_files_image_url_and_text(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtGui import QImage
    from src.ui.grid_interaction import paste_clipboard_to_dir

    box_dir = tmp_path / "box"
    box_dir.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("hello", encoding="utf-8")

    # 1. Local file URL -> copied into box
    file_mime = QMimeData()
    file_mime.setUrls([QUrl.fromLocalFile(str(outside))])
    saved_files = paste_clipboard_to_dir(str(box_dir), file_mime)
    assert len(saved_files) == 1
    assert (box_dir / "outside.txt").read_text(encoding="utf-8") == "hello"

    # 2. Image -> saved as 截图_*.png
    img_mime = QMimeData()
    img = QImage(8, 8, QImage.Format_ARGB32)
    img.fill(0xFF336699)
    img_mime.setImageData(img)
    saved_imgs = paste_clipboard_to_dir(str(box_dir), img_mime, image=img)
    assert len(saved_imgs) == 1 and saved_imgs[0].endswith(".png")

    # 3. Single URL -> saved as 链接_*.url
    url_mime = QMimeData()
    url_mime.setText("https://example.com/docs")
    saved_urls = paste_clipboard_to_dir(str(box_dir), url_mime)
    assert len(saved_urls) == 1 and saved_urls[0].endswith(".url")
    assert "URL=https://example.com/docs" in open(saved_urls[0], encoding="utf-8").read()

    # 4. Plain text -> saved as 剪贴板_*.txt
    txt_mime = QMimeData()
    txt_mime.setText("待办事项\n1. 测试")
    saved_txts = paste_clipboard_to_dir(str(box_dir), txt_mime)
    assert len(saved_txts) == 1 and saved_txts[0].endswith(".txt")
    assert open(saved_txts[0], encoding="utf-8").read() == "待办事项\n1. 测试"


def test_drag_hover_temporarily_expands_collapsed_box_and_restores_on_leave():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from types import SimpleNamespace
    from PySide6.QtCore import QObject
    from PySide6.QtWidgets import QApplication
    from src.ui.fold_box_interaction import FoldBoxInteractionHelper

    QApplication.instance() or QApplication([])
    calls = []

    class _FakeBox(QObject):
        def __init__(self):
            super().__init__()
            self._drag_hovered = True
            self._collapsed = True
            self._pinned = False
            self._display_mode = "box"
            self._drawer_collapse_timer = SimpleNamespace(stop=lambda: None)
            self._state_mgr = SimpleNamespace(
                dispatch=lambda ev: calls.append(("dispatch", ev)),
                request_collapse_state=lambda collapsed, ev: calls.append(("req", collapsed, ev))
                or setattr(self, "_collapsed", collapsed) or True,
            )

        def _set_drop_feedback(self, _active):
            pass

        def update(self):
            pass

    box = _FakeBox()
    helper = FoldBoxInteractionHelper(box)

    helper._expand_on_drag_hover()
    assert helper._drag_temp_expanded is True
    assert box._collapsed is False
    assert ("req", False, "HOVER_EXPAND") in calls

    box._drag_hovered = False
    helper.handle_drag_leave()
    assert helper._drag_temp_expanded is False
    assert box._collapsed is True
    assert ("req", True, "AUTO_COLLAPSE") in calls


def test_intrinsic_grid_calculates_columns_and_distributes_remainder():
    from src.utils.box_layout import compute_intrinsic_grid, compute_subgrid_name_height, compute_cell_height

    # Narrow container falls back to 1 column at min_cell_w
    assert compute_intrinsic_grid(60, min_cell_w=72, cell_h=88, spacing=6) == (1, 72, 88)

    # 3 columns fit: 3 * 72 + 4 * 6 = 240; at 270px, remainder 30px is shared across 3 cols (+10px each)
    cols, cell_w, cell_h = compute_intrinsic_grid(270, min_cell_w=72, cell_h=88, spacing=6)
    assert cols == 3
    assert cell_w == 82
    assert cell_h == 88

    name_h = compute_subgrid_name_height(line_spacing=15, lines=2)
    assert name_h == 34
    assert compute_cell_height(48, name_h) == 102


def test_file_grid_items_align_to_subgrid_and_scale_text_width(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QSize
    from PySide6.QtWidgets import QApplication, QLabel
    from src.ui.file_grid import FileGrid

    QApplication.instance() or QApplication([])
    short_file = tmp_path / "a.txt"
    long_file = tmp_path / "这是一个特别长的文件名用来测试子网格对齐与宽网格显示.txt"
    short_file.write_text("1", encoding="utf-8")
    long_file.write_text("2", encoding="utf-8")

    grid = FileGrid()
    grid._filename_lines = 2
    grid.list_widget.setGridSize(QSize(120, 96))

    w_short, _ = grid.create_file_item_widget(str(short_file))
    w_long, _ = grid.create_file_item_widget(str(long_file))

    n_short = w_short.findChild(QLabel, "fileName")
    n_long = w_long.findChild(QLabel, "fileName")
    assert n_short.minimumHeight() == n_short.maximumHeight()
    assert n_short.height() == n_long.height()
    assert n_long.maximumWidth() == 104  # 120 - 16 (scales with intrinsic cell width)


def test_file_peek_card_inspects_dir_text_and_renders_without_focus(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtWidgets import QApplication
    from src.ui.file_peek_card import FilePeekCard, inspect_peek_payload

    QApplication.instance() or QApplication([])
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "sub").mkdir()
    (folder / "note.txt").write_text("第一行摘要\n第二行摘要", encoding="utf-8")

    dir_info = inspect_peek_payload(str(folder))
    assert dir_info["kind"] == "dir"
    assert dir_info["badge"] == "+2 项"
    assert "[目录] sub" in dir_info["lines"]
    assert "note.txt" in dir_info["lines"]

    text_info = inspect_peek_payload(str(folder / "note.txt"))
    assert text_info["kind"] == "text"
    assert text_info["lines"] == ["第一行摘要", "第二行摘要"]

    card = FilePeekCard()
    assert card.testAttribute(Qt.WA_ShowWithoutActivating)
    assert card.testAttribute(Qt.WA_TransparentForMouseEvents)
    card.show_for(str(folder), QRect(100, 100, 80, 90))
    assert card.isVisible()
    card.close()
