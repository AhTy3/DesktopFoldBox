"""fit_content_size 宽高联算与折叠态守卫（批 B）。

现状缺陷：只算高度不算宽度（修不了"小盒子横着占地"）、列数硬编码 4、
折叠态执行会撑开窗口与状态机对抗。本组测试钉住：
1. 纯函数 compute_fit_size 的宽高公式与列数钳位；
2. fit_content_size 读 grid_columns 设置、折叠态 no-op、展开态落盘。
"""

import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect, QSize
from PySide6.QtWidgets import QApplication

from src.ui.fold_box_operations import FoldBoxOperationsHelper
from src.ui.fold_box_state import compute_fit_size
from src.ui.fold_box_state import compute_auto_fit_size
from src.ui.fold_box import FoldBox
from src.core.box_model import BoxConfig, BoxSize, BoxPosition, BoxesConfig


def fit_content_size(box):
    FoldBoxOperationsHelper(box).fit_content_size()


def _app():
    return QApplication.instance() or QApplication([])


class _FakeListWidget:
    def __init__(self, count):
        self._count = count

    def count(self):
        return self._count

    def gridSize(self):
        return QSize(96, 100)


class _FakeStateMgr:
    def __init__(self, collapsed):
        self._collapsed = collapsed

    def is_effectively_collapsed(self):
        return self._collapsed


class _FakeToolbar:
    def __init__(self, visible=True, height=28):
        self._visible = visible
        self._height = height

    def isVisible(self):
        return self._visible

    def height(self):
        return self._height


def _fake_box(count, collapsed=False, settings=None, screen=None):
    box = SimpleNamespace()
    box.TITLE_HEIGHT = 40
    box.file_grid = SimpleNamespace(list_widget=_FakeListWidget(count))
    box._toolbar = _FakeToolbar()
    box._state_mgr = _FakeStateMgr(collapsed)
    box.manager = SimpleNamespace(app_settings=settings or {})
    box.config = SimpleNamespace(size=SimpleNamespace(width=360, height=240))
    box._saved_expanded_size = (360, 240)
    box.resized = None
    box.save_count = 0
    if screen is not None:
        box.screen = lambda: SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 800, 600))

    def _resize(w, h):
        box.resized = (w, h)

    def _save():
        box.save_count += 1

    box.resize = _resize
    box._save_box_config = _save
    return box


# ---- 纯函数 ----


def test_compute_fit_size_six_items_four_columns():
    _app()
    w, h = compute_fit_size(count=6, grid_w=64, grid_h=100, cols=4,
                            title_h=40, toolbar_h=28)
    assert (w, h) == (4 * 64 + 6, 40 + 28 + 2 * 100 + 6)


def test_compute_fit_size_zero_items_keeps_minimum_height():
    _app()
    w, h = compute_fit_size(count=0, grid_w=64, grid_h=100, cols=4,
                            title_h=40, toolbar_h=0)
    assert (w, h) == (64 + 6, 40 + 60)


def test_compute_fit_size_clamps_columns():
    _app()
    w_low, _ = compute_fit_size(count=10, grid_w=64, grid_h=100, cols=0,
                                title_h=40, toolbar_h=0)
    assert w_low == 1 * 64 + 6
    w_high, _ = compute_fit_size(count=10, grid_w=64, grid_h=100, cols=99,
                                 title_h=40, toolbar_h=0)
    assert w_high == 8 * 64 + 6


# ---- fit_content_size 行为 ----


def test_fit_uses_grid_columns_setting():
    _app()
    box = _fake_box(count=6, settings={"grid_columns": 2})

    fit_content_size(box)

    assert box.resized == (2 * 96 + 6, 40 + 28 + 3 * 100 + 6)
    assert box.config.size.width == box.resized[0]
    assert box.config.size.height == box.resized[1]
    assert box._saved_expanded_size == box.resized
    assert box.save_count == 1


def test_fit_defaults_to_four_columns_without_setting():
    _app()
    box = _fake_box(count=6, settings={})

    fit_content_size(box)

    assert box.resized == (4 * 96 + 6, 40 + 28 + 2 * 100 + 6)


def test_fit_noop_when_collapsed():
    _app()
    box = _fake_box(count=6, collapsed=True)

    fit_content_size(box)

    assert box.resized is None
    assert box.config.size.width == 360
    assert box.config.size.height == 240
    assert box.save_count == 0


def test_fit_clamps_to_available_screen():
    _app()
    box = _fake_box(count=40, settings={"grid_columns": 4}, screen=True)
    # 40 项 4 列 → 10 行 → 高远超 600 的可用屏幕

    fit_content_size(box)

    assert box.resized[1] <= 600
    assert box.resized[0] <= 800


def test_auto_fit_adds_columns_to_show_all_rows_within_screen():
    width, height = compute_auto_fit_size(60, 80, 90, 4, 20, 80, 1000, 600)
    columns = (width - 20) // 80
    rows = (height - 80) // 90
    assert columns > 4
    assert columns * rows >= 60
    assert width <= 1000 and height <= 600


def test_startup_clamp_keeps_saved_expanded_size_for_collapsed_box(real_box):
    from src.utils.box_layout import clamp_boxes

    box, _folder = real_box(collapsed=True)
    assert box.height() == box.TITLE_HEIGHT
    for _ in range(2):
        clamp_boxes([box], box.screen().availableGeometry())
        assert (box.config.size.width, box.config.size.height) == (430, 330)


def test_collapsed_box_opens_within_screen_after_content_grows(real_box):
    box, _folder = real_box(count=12, collapsed=True)
    area = box.screen().availableGeometry()
    box.move_screen(area.right() + 1 - box.width(), area.bottom() + 1 - box.height())
    box.set_auto_fit_content(True)
    box._ops._auto_fit_content_size()
    assert box._saved_expanded_size[1] > box.height()
    box._state_mgr.request_collapse_state(False)
    _app().processEvents()
    assert area.contains(box.frameGeometry())


@pytest.fixture
def real_box(tmp_path):
    app = _app()
    boxes = []

    def make(count=12, collapsed=False, mode='box', edge='left', saved_config=None):
        folder = tmp_path / (saved_config.name if saved_config else str(len(boxes)))
        folder.mkdir(exist_ok=True)
        for index in range(count):
            (folder / f'item-{index:03}.txt').write_text('content', encoding='utf-8')
        config = saved_config or BoxConfig(
            id=folder.name, name=folder.name, collapsed=collapsed, display_mode=mode,
            view_state='drawer' if mode == 'drawer' else 'panel', edge=edge,
            size=BoxSize(430, 330), position=BoxPosition(30, 40),
        )
        manager = SimpleNamespace(
            app_settings={'grid_columns': 4},
            boxes_config=BoxesConfig(root_dir=str(tmp_path), boxes=[config]),
            request_save=lambda: None,
        )
        box = FoldBox(config, str(folder), manager)
        box.state_changed.connect(lambda _id, value: setattr(config, 'collapsed', value))
        boxes.append(box)
        box._drawer_animation_enabled = False
        box._hover_expand_enabled = False
        box._post_init_layout()
        box.show()
        app.processEvents()
        return box, folder

    yield make
    for box in boxes:
        if hasattr(box._ops, '_fit_timer'):
            box._ops._fit_timer.stop()
            box._ops._content_refresh_timer.stop()
        box.close()
        box.deleteLater()
    app.processEvents()


def test_auto_fit_grows_shrinks_and_displays_all_items(real_box):
    box, folder = real_box(count=1)
    box.set_auto_fit_content(True)
    box._ops._auto_fit_content_size()
    small_size = box._saved_expanded_size
    for index in range(1, 12):
        (folder / f'item-{index:03}.txt').write_text('content', encoding='utf-8')
    box.refresh_files()
    box._ops._auto_fit_content_size()
    _app().processEvents()
    box.file_grid.list_widget.doItemsLayout()
    assert box._saved_expanded_size[1] > small_size[1]
    assert box.file_grid.list_widget.verticalScrollBar().maximum() == 0
    for path in list(folder.iterdir())[1:]:
        path.unlink()
    box.refresh_files()
    box._ops._auto_fit_content_size()
    assert box._saved_expanded_size == small_size


def test_auto_fit_does_not_open_collapsed_box_or_shrink_for_search(real_box):
    box, _folder = real_box(collapsed=True)
    box.set_auto_fit_content(True)
    box._ops._auto_fit_content_size()
    saved_size = box._saved_expanded_size
    assert box._collapsed is True
    assert box.height() == box.TITLE_HEIGHT
    box.file_grid.set_filter('not-a-file')
    box.refresh_files()
    box._ops._auto_fit_content_size()
    assert box._saved_expanded_size == saved_size
    assert box.config.collapsed is True


@pytest.mark.parametrize('edge', ['left', 'right', 'top', 'bottom'])
def test_content_fitted_drawer_stays_on_screen_and_restores_state(real_box, edge):
    box, _folder = real_box(mode='drawer', edge=edge)
    box._apply_display_mode()
    assert box._collapsed is False
    assert box.config.collapsed is False
    box._drawer_max_items = 2
    box.set_auto_fit_content(True)
    box._ops._auto_fit_content_size()
    _app().processEvents()
    assert box.file_grid.list_widget.count() == 12
    assert box.size().width() == box._saved_expanded_size[0]
    assert box.size().height() == box._saved_expanded_size[1]
    assert box.screen().availableGeometry().contains(box.frameGeometry())
    box.set_auto_fit_content(False)
    assert box.file_grid.list_widget.count() == 2


def test_restart_does_not_replace_drawer_size_with_screen_ratio(real_box):
    box, _folder = real_box(mode='drawer')
    box._drawer_helper.set_drawer_adaptive_prefs(True, 0.55, 0.24)
    assert box._get_expanded_size() == (430, 330)
    assert box._drawer_helper._get_expanded_drawer_size() == (430, 330)
    assert (box.width(), box.height()) == (430, 330)


@pytest.mark.parametrize('mode', ['box', 'drawer'])
@pytest.mark.parametrize('collapsed', [False, True])
def test_saved_size_and_state_survive_configuration_reload(real_box, tmp_path, monkeypatch,
                                                         mode, collapsed):
    from src.core import box_model

    monkeypatch.setattr(box_model, 'get_config_path', lambda name: str(tmp_path / name))
    box, _folder = real_box(mode=mode, collapsed=collapsed)
    box._saved_expanded_size = (512, 400)
    box.config.size = BoxSize(512, 400)
    assert box_model.save_boxes_config(box.manager.boxes_config)
    restored = box_model.load_boxes_config()
    restarted, _folder = real_box(saved_config=restored.boxes[0])
    restarted._apply_display_mode()
    _app().processEvents()
    assert restarted._collapsed is collapsed
    assert restarted.config.collapsed is collapsed
    assert restarted._saved_expanded_size == (512, 400)
    if not collapsed:
        assert (restarted.width(), restarted.height()) == (512, 400)


@pytest.mark.parametrize('edge', ['left', 'right', 'top', 'bottom'])
def test_drawer_animation_preserves_saved_size_and_screen_edge(real_box, edge):
    from PySide6.QtTest import QTest

    box, _folder = real_box(mode='drawer', edge=edge)
    box._drawer_animation_enabled = True
    original = box._saved_expanded_size
    box._state_mgr.request_collapse_state(True)
    QTest.qWait(400)
    assert box._saved_expanded_size == original
    assert box._collapsed is True
    assert (box.width() if edge in ('left', 'right') else box.height()) == box._drawer_collapsed_size
    assert box.screen().availableGeometry().contains(box.frameGeometry())
    box._state_mgr.request_collapse_state(False)
    QTest.qWait(400)
    assert (box.width(), box.height()) == original
    assert box.screen().availableGeometry().contains(box.frameGeometry())


def test_auto_fit_watches_external_directory_changes(real_box):
    from PySide6.QtTest import QTest

    box, folder = real_box(count=1)
    box.set_auto_fit_content(True)
    box._ops._auto_fit_content_size()
    previous_height = box._saved_expanded_size[1]
    for index in range(1, 12):
        (folder / f'new-{index}.txt').write_text('content', encoding='utf-8')
    # 等待目录通知、合并刷新和尺寸防抖；不手动调用刷新。
    for _ in range(30):
        QTest.qWait(50)
        if box.file_grid.directory_count == 12 and box._saved_expanded_size[1] > previous_height:
            break
    assert box.file_grid.directory_count == 12
    assert box._saved_expanded_size[1] > previous_height
