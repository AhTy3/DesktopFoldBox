import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from src.ui.box_visibility_manager import BoxVisibilityManager
from src.ui.desktop_layer import DesktopManager


def _app():
    return QApplication.instance() or QApplication([])


class _StateManager:
    def __init__(self, box):
        self.box = box
        self.events = []

    def request_collapse_state(self, collapsed, event):
        self.events.append((collapsed, event))
        self.box._collapsed = collapsed
        self.box.apply_state()
        return True


class _RefreshBox:
    def __init__(self):
        self._display_mode = "box"
        self._collapsed = False
        self._pinned = False
        self._hovered = False
        self._st_interaction = "idle"
        self._state_mgr = _StateManager(self)
        self.apply_count = 0

    def apply_state(self):
        self.apply_count += 1

    def _apply_view_state(self):
        raise AssertionError("刷新可见性不能绕过折叠状态直接显示内容区")


def test_refresh_view_state_preserves_idle_unpinned_expanded_box():
    box = _RefreshBox()

    DesktopManager._refresh_box_view_state(object(), box)

    assert box._collapsed is False
    assert box._state_mgr.events == []
    assert box.apply_count == 0


def test_refresh_view_state_does_not_reset_hovered_expanded_geometry():
    box = _RefreshBox()
    box._hovered = True

    DesktopManager._refresh_box_view_state(object(), box)

    assert box._collapsed is False
    assert box._state_mgr.events == []
    assert box.apply_count == 0


class _CollapsedBox:
    def __init__(self):
        self.config = SimpleNamespace(
            visible=True,
            position=SimpleNamespace(x=100, y=100),
            size=SimpleNamespace(width=360, height=240),
        )
        self._collapsed = True
        self._display_mode = "box"
        self._view_state = "panel"
        self._st_drawer = "collapsed"
        self._ops = SimpleNamespace(apply_opacity=lambda: None)
        self.resize_calls = []

    def show(self):
        pass

    def setWindowOpacity(self, _value):
        pass

    def isVisible(self):
        return True

    def x(self):
        return 100

    def y(self):
        return 100

    def width(self):
        return 143

    def height(self):
        return 40

    def move(self, _x, _y):
        pass

    def resize(self, width, height):
        self.resize_calls.append((width, height))

    def raise_(self):
        pass

    def bring_to_front(self):
        pass


def test_show_all_boxes_does_not_enlarge_collapsed_capsule():
    _app()
    box = _CollapsedBox()
    manager = SimpleNamespace(
        boxes=[box],
        app_settings={"z_order_mode": "smart"},
        _refresh_box_view_state=lambda _box: None,
        MIN_BOX_WIDTH=160,
        MIN_BOX_HEIGHT=100,
        DEFAULT_RESET_WIDTH=360,
        DEFAULT_RESET_HEIGHT=240,
    )

    BoxVisibilityManager(manager).show_all_boxes(include_hidden=False)

    assert box.resize_calls == []
