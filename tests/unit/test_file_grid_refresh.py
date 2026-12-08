import os
import shutil
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from types import SimpleNamespace

from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtWidgets import QApplication, QLabel

from src.ui.file_grid import FileGrid
from src.ui.file_grid_menu import FileGridMenu
from src.ui.fold_box_interaction import FoldBoxInteractionHelper


def _app():
    return QApplication.instance() or QApplication([])


def _wait_for_refresh():
    deadline = time.monotonic() + 0.35
    while time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.01)


def test_refresh_real_directory_respects_limit_and_emits_directory_count(tmp_path):
    _app()
    for index in range(12):
        (tmp_path / f"file-{index:02d}.txt").write_text("content", encoding="utf-8")

    grid = FileGrid()
    grid.MAX_VISIBLE = 7
    emitted = []
    grid.file_count_changed.connect(emitted.append)

    grid.set_directory(str(tmp_path))

    assert grid.list_widget.count() == 7
    assert len(grid._items) == 7
    assert emitted[-1] == 12
    assert grid.directory_count == 12
    assert grid.count_status_label.text() == "显示 7 / 匹配 12 / 总计 12"
    for index in range(grid.list_widget.count()):
        real_path = grid.list_widget.item(index).data(Qt.UserRole)
        assert os.path.isfile(real_path)


def test_refresh_default_grid_renders_every_file_in_directory(tmp_path):
    _app()
    for index in range(24):
        (tmp_path / f"file-{index:02d}.txt").write_text("content", encoding="utf-8")

    grid = FileGrid()
    emitted = []
    grid.file_count_changed.connect(emitted.append)
    grid.set_directory(str(tmp_path))

    assert grid.list_widget.count() == 24
    assert len(grid._items) == 24
    assert emitted[-1] == 24

    grid.set_filter("file-01")
    assert grid.count_status_label.text() == "正在搜索..."
    _wait_for_refresh()
    assert grid.count_status_label.text() == "匹配 1 / 共 24"


def test_file_context_menu_includes_properties_and_uses_native_opener(tmp_path, monkeypatch):
    _app()
    target = tmp_path / "sample.txt"
    target.write_text("content", encoding="utf-8")
    grid = FileGrid()
    grid.set_directory(str(tmp_path))
    item = grid.list_widget.item(0)

    menu = grid._menu_helper.build_menu(item)
    assert any(action.text() == "属性" for action in menu.actions())

    opened = []
    monkeypatch.setattr(
        FileGridMenu,
        "_open_system_properties",
        staticmethod(lambda path: opened.append(path) or True),
    )
    assert grid._menu_helper.show_properties(str(target)) is True
    assert opened == [str(target)]


def test_empty_state_distinguishes_empty_directory_and_search_results(tmp_path):
    _app()
    grid = FileGrid()
    grid.resize(320, 220)
    grid.show()
    QApplication.processEvents()
    grid.set_directory(str(tmp_path))

    assert not grid.empty_label.isHidden()
    assert "拖入文件" in grid.empty_label.text()
    assert grid.empty_label.geometry() == grid.list_widget.geometry()

    grid.set_empty_state_suppressed(True)
    assert grid.empty_label.isHidden()
    grid.set_empty_state_suppressed(False)
    assert not grid.empty_label.isHidden()

    (tmp_path / "visible.txt").write_text("content", encoding="utf-8")
    grid.refresh()
    assert grid.empty_label.isHidden()

    grid.set_filter("missing")
    _wait_for_refresh()
    assert not grid.empty_label.isHidden()
    assert "没有匹配" in grid.empty_label.text()
    grid.hide()


class _DragEvent:
    def __init__(self, urls, modifiers=Qt.NoModifier):
        self.accepted = False
        self.ignored = False
        self._mime_data = QMimeData()
        self._mime_data.setUrls(urls)
        self._modifiers = modifiers

    def mimeData(self):
        return self._mime_data

    def keyboardModifiers(self):
        return self._modifiers

    def acceptProposedAction(self):
        self.accepted = True

    def ignore(self):
        self.ignored = True


class _TextLabel:
    def __init__(self):
        self._text = ""

    def text(self):
        return self._text

    def setText(self, value):
        self._text = value


class _StateManager:
    def __init__(self):
        self.events = []

    def dispatch(self, event):
        self.events.append(event)


class _DropBox:
    def __init__(self, box_dir, manager=None):
        self.box_dir = str(box_dir)
        self.config = SimpleNamespace(name="工作盒")
        self.manager = manager
        self._state_mgr = _StateManager()
        self._drag_hovered = False
        self._drop_hint = _TextLabel()
        self.feedback = []

    def _set_drop_feedback(self, active):
        self.feedback.append(active)

    def _get_expanded_size(self):
        return (280, 240)

    def update(self):
        pass


def test_drag_feedback_and_preview_follow_ctrl_changes(tmp_path):
    target = tmp_path / "payload.txt"
    target.write_text("content", encoding="utf-8")
    box = _DropBox(tmp_path)
    helper = FoldBoxInteractionHelper(box)
    url = QUrl.fromLocalFile(str(target))
    event = _DragEvent([url])

    helper.handle_drag_enter(event)

    assert event.accepted is True
    assert box._drag_hovered is True
    assert box.feedback == [True]
    assert box._drop_hint.text() == "移动到「工作盒」"

    copy_event = _DragEvent([url], Qt.ControlModifier)
    helper.handle_drag_move(copy_event)
    assert copy_event.accepted is True
    assert box._drop_hint.text() == "复制到「工作盒」"

    helper.handle_drag_leave()

    assert box._drag_hovered is False
    assert box.feedback == [True, True, False]


def test_invalid_or_non_local_drag_is_ignored_without_success_preview(tmp_path):
    box = _DropBox(tmp_path)
    helper = FoldBoxInteractionHelper(box)
    event = _DragEvent([QUrl("https://example.invalid/file.txt")])

    helper.handle_drag_enter(event)

    assert event.accepted is False
    assert event.ignored is True
    assert box._drag_hovered is False
    assert box.feedback == []
    assert box._drop_hint.text() == ""


def test_folder_drag_preview_does_not_promise_copy_even_with_ctrl(tmp_path):
    folder = tmp_path / "folder"
    folder.mkdir()
    box = _DropBox(tmp_path)
    helper = FoldBoxInteractionHelper(box)
    event = _DragEvent([QUrl.fromLocalFile(str(folder))], Qt.ControlModifier)

    helper.handle_drag_enter(event)

    assert event.accepted is True
    assert box._drop_hint.text() == "放入文件夹（释放后选择操作）"


def test_symlink_grid_path_is_preserved_but_drag_is_rejected(tmp_path):
    _app()
    external_dir = tmp_path / "external"
    external_dir.mkdir()
    target = external_dir / "target.txt"
    target.write_text("outside", encoding="utf-8")
    box_dir = tmp_path / "box"
    box_dir.mkdir()
    link = box_dir / "alias.txt"
    try:
        link.symlink_to(target)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"当前 Windows 环境不允许创建符号链接: {exc}")

    grid = FileGrid()
    grid.set_directory(str(box_dir))
    link_item = next(
        item for item in (
            grid.list_widget.item(index)
            for index in range(grid.list_widget.count())
        )
        if item.data(Qt.UserRole) == os.path.abspath(str(link))
    )
    assert link_item.data(Qt.UserRole) == os.path.abspath(str(link))

    box = _DropBox(box_dir)
    helper = FoldBoxInteractionHelper(box)
    event = _DragEvent([QUrl.fromLocalFile(str(link))])
    helper.handle_drag_enter(event)

    assert event.accepted is False
    assert event.ignored is True
    assert box.feedback == []
    assert target.read_text(encoding="utf-8") == "outside"


def test_ctrl_drop_copies_after_preview_changes_to_copy_mode(tmp_path):
    source = tmp_path / "payload.txt"
    source.write_text("content", encoding="utf-8")
    box_dir = tmp_path / "box"
    box_dir.mkdir()
    history = []
    reports = []

    def append_history(action, **values):
        history.append((action, values))
        return True

    manager = SimpleNamespace(
        history_service=SimpleNamespace(append=append_history),
        refresh_all_boxes=lambda: None,
        _report_batch=lambda *args: reports.append(args),
    )
    box = _DropBox(box_dir, manager)
    helper = FoldBoxInteractionHelper(box)
    url = QUrl.fromLocalFile(str(source))

    helper.handle_drag_enter(_DragEvent([url]))
    ctrl_move = _DragEvent([url], Qt.ControlModifier)
    helper.handle_drag_move(ctrl_move)
    assert box._drop_hint.text() == "复制到「工作盒」"

    drop_event = _DragEvent([url], Qt.ControlModifier)
    helper.handle_drop(drop_event)

    assert drop_event.accepted is True
    assert source.read_text(encoding="utf-8") == "content"
    assert (box_dir / source.name).read_text(encoding="utf-8") == "content"
    assert history and history[0][1]["target"] == str(box_dir / source.name)
    assert reports and reports[0][0] == 1 and reports[0][1] == []
    assert box.feedback[-1] is False


def test_drop_without_ctrl_moves_after_move_preview(tmp_path):
    source = tmp_path / "payload.txt"
    source.write_text("content", encoding="utf-8")
    box_dir = tmp_path / "box"
    box_dir.mkdir()
    move_calls = []
    reports = []

    def move_into_box(path, box, overwrite=False):
        move_calls.append((path, box, overwrite))
        target = box_dir / os.path.basename(path)
        shutil.move(path, target)
        return True, ""

    manager = SimpleNamespace(
        _file_service=SimpleNamespace(move_into_box=move_into_box),
        refresh_all_boxes=lambda: None,
        _report_batch=lambda *args: reports.append(args),
    )
    box = _DropBox(box_dir, manager)
    helper = FoldBoxInteractionHelper(box)
    event = _DragEvent([QUrl.fromLocalFile(str(source))])

    helper.handle_drag_enter(event)
    assert box._drop_hint.text() == "移动到「工作盒」"

    helper.handle_drop(event)

    assert os.path.normcase(move_calls[0][0]) == os.path.normcase(str(source))
    assert move_calls[0][1:] == (box, False)
    assert not source.exists()
    assert (box_dir / source.name).read_text(encoding="utf-8") == "content"
    assert reports and reports[0][0] == 1 and reports[0][1] == []
    assert box.feedback[-1] is False


def test_folder_drop_rejects_target_inside_source_before_moving(tmp_path, monkeypatch):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    box_dir = source_dir / "box"
    box_dir.mkdir()
    calls = []

    class _MoveDialog:
        MOVE = 1
        SHORTCUT = 2

        def __init__(self, *_args):
            pass

        def exec(self):
            return self.MOVE

    monkeypatch.setattr(
        "src.ui.fold_box_interaction.FolderDropDialog", _MoveDialog,
    )
    manager = SimpleNamespace(
        _file_service=SimpleNamespace(
            move_into_box=lambda *args, **kwargs: calls.append((args, kwargs)),
        ),
    )
    helper = FoldBoxInteractionHelper(_DropBox(box_dir, manager))

    result = helper._handle_folder_drop(str(source_dir))

    assert result[0] is False
    assert "自身" in result[1]
    assert calls == []
    assert source_dir.is_dir()


def test_drag_preview_uses_real_file_icon(tmp_path):
    _app()
    target = tmp_path / "preview.txt"
    target.write_text("content", encoding="utf-8")

    from src.ui.file_grid import DraggableListWidget
    preview = DraggableListWidget._drag_preview(str(target))

    assert not preview.isNull()


def test_filter_refresh_is_debounced_to_one_render(tmp_path, monkeypatch):
    _app()
    for index in range(3):
        (tmp_path / f"file-{index}.txt").write_text("content", encoding="utf-8")

    grid = FileGrid()
    grid.set_directory(str(tmp_path))
    renders = []
    original_refresh = grid.refresh
    monkeypatch.setattr(grid, "refresh", lambda: (renders.append(1), original_refresh())[1])

    grid.set_filter("f")
    grid.set_filter("fi")
    grid.set_filter("fil")
    assert renders == []
    _wait_for_refresh()
    assert len(renders) == 1
    assert grid._filter_text == "fil"


def test_icon_cache_has_explicit_bounded_capacity():
    from src.ui.file_grid import ICON_CACHE_MAXSIZE, _get_file_icon

    assert ICON_CACHE_MAXSIZE == 500
    assert _get_file_icon.cache_info().maxsize == ICON_CACHE_MAXSIZE


def test_icon_pixmap_cache_has_explicit_bounded_capacity():
    from src.ui.file_grid import ICON_PIXMAP_CACHE_MAXSIZE, _get_file_icon_pixmap

    assert ICON_PIXMAP_CACHE_MAXSIZE == 500
    assert _get_file_icon_pixmap.cache_info().maxsize == ICON_PIXMAP_CACHE_MAXSIZE


def test_debug_logging_refresh_still_renders_items(tmp_path):
    _app()
    (tmp_path / "logged.txt").write_text("content", encoding="utf-8")
    grid = FileGrid()
    grid.set_debug_logging(True)
    emitted = []
    grid.file_count_changed.connect(emitted.append)

    grid.set_directory(str(tmp_path))

    # 回归：debug 分支曾调用未定义的 _cache_key，异常被吞导致整个网格渲染为空
    assert grid.list_widget.count() == 1
    assert len(grid._items) == 1
    assert emitted[-1] == 1


def test_refresh_style_invalidates_icon_cache_and_repaints(tmp_path, monkeypatch):
    _app()
    target = tmp_path / "styled.txt"
    target.write_text("content", encoding="utf-8")
    grid = FileGrid()
    grid.set_directory(str(tmp_path))

    calls = []
    monkeypatch.setattr("src.ui.file_grid._clear_icon_cache", lambda: calls.append(1))

    grid.refresh_style()

    assert calls == [1]
    item = grid.list_widget.item(0)
    icon_label = grid.list_widget.itemWidget(item).findChild(QLabel, "fileIcon")
    assert icon_label is not None
    assert not icon_label.pixmap().isNull()


def test_context_menu_multi_select_disables_single_target_actions(tmp_path):
    _app()
    for index in range(3):
        (tmp_path / f"multi-{index}.txt").write_text("content", encoding="utf-8")
    grid = FileGrid()
    grid.set_directory(str(tmp_path))
    items = [grid.list_widget.item(i) for i in range(3)]
    for item in items:
        item.setSelected(True)

    menu = grid._menu_helper.build_menu(items)
    labels = {action.text(): action for action in menu.actions()}

    for single_only in ("打开", "重命名", "属性", "操作记录", "复制完整路径"):
        assert labels[single_only].isEnabled() is False
    assert labels["移回桌面"].isEnabled() is True
    assert "已选 3 项" in labels
    assert "清空 3 项至回收站" in labels


def test_context_menu_multi_select_emits_path_list(tmp_path):
    _app()
    for index in range(2):
        (tmp_path / f"batch-{index}.txt").write_text("content", encoding="utf-8")
    grid = FileGrid()
    grid.set_directory(str(tmp_path))
    items = [grid.list_widget.item(i) for i in range(2)]
    for item in items:
        item.setSelected(True)
    emitted = []
    grid.file_move_to_desktop_requested.connect(emitted.append)

    menu = grid._menu_helper.build_menu(items)
    next(a for a in menu.actions() if a.text() == "移回桌面").trigger()

    assert len(emitted) == 1
    assert set(emitted[0]) == {
        os.path.abspath(str(tmp_path / f"batch-{i}.txt")) for i in range(2)
    }


def test_search_debounce_does_not_delay_double_click_open_signal(tmp_path):
    _app()
    target = tmp_path / "instant.txt"
    target.write_text("content", encoding="utf-8")
    grid = FileGrid()
    grid.set_directory(str(tmp_path))
    opened = []
    grid.file_double_clicked.connect(opened.append)
    item = grid.list_widget.item(0)

    grid.set_filter("instant")
    grid.on_item_double_clicked(item)

    assert opened == [os.path.abspath(str(target))]
