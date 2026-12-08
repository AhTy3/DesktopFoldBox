import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from src.ui import fold_box_z_order as z_order


class _Timer:
    def __init__(self):
        self.stopped = 0
        self.started = 0

    def stop(self):
        self.stopped += 1

    def start(self, _ms):
        self.started += 1


class _Box:
    REBOTTOM_INTERVAL_MS = 5000

    def __init__(self):
        self.calls = []
        self._z_order_mode = "smart"
        self._smart_temp_show = False
        self._bottom_timer = _Timer()

    def winId(self):
        return 123

    def isVisible(self):
        return True


class _User32:
    def __init__(self, ex_style):
        self.ex_style = ex_style
        self.set_style_calls = []
        self.set_pos_calls = []

    def GetWindowLongW(self, _hwnd, _index):
        return self.ex_style

    def SetWindowLongW(self, _hwnd, _index, value):
        self.set_style_calls.append(value)
        self.ex_style = value
        return value

    def SetWindowPos(self, *args):
        self.set_pos_calls.append(args)
        return 1


def test_toolwindow_guard_removes_appwindow_and_refreshes_shell_style(monkeypatch):
    initial = z_order.WS_EX_APPWINDOW | z_order.WS_EX_NOACTIVATE
    user32 = _User32(initial)
    monkeypatch.setattr(z_order, "user32", user32)
    box = _Box()

    z_order.FoldBoxZOrderHelper(box)._ensure_toolwindow_style()

    assert user32.set_style_calls == [z_order.WS_EX_TOOLWINDOW | z_order.WS_EX_NOACTIVATE]
    flags = user32.set_pos_calls[-1][-1]
    assert flags & z_order.SWP_FRAMECHANGED
    assert flags & z_order.SWP_NOACTIVATE
    assert not (user32.ex_style & z_order.WS_EX_APPWINDOW)
    assert user32.ex_style & z_order.WS_EX_TOOLWINDOW


def test_show_event_style_clears_appwindow_for_bottom_window(monkeypatch):
    initial = z_order.WS_EX_APPWINDOW | z_order.WS_EX_NOACTIVATE
    user32 = _User32(initial)
    monkeypatch.setattr(z_order, "user32", user32)
    box = _Box()

    z_order.FoldBoxZOrderHelper(box).apply_show_event_zorder()

    assert not (user32.ex_style & z_order.WS_EX_APPWINDOW)
    assert user32.ex_style & z_order.WS_EX_TOOLWINDOW
    assert user32.set_pos_calls[-1][1] == z_order.HWND_BOTTOM
    assert user32.set_pos_calls[-1][-1] & z_order.SWP_FRAMECHANGED


def test_guard_session_pauses_patrol_for_desktop_mode_boxes(monkeypatch):
    """BUG-020：desktop 模式守卫会话期内，巡检不得把盒子沉回桌面后面。"""
    user32 = _User32(0)
    monkeypatch.setattr(z_order, "user32", user32)
    box = _Box()
    box._z_order_mode = "desktop"
    helper = z_order.FoldBoxZOrderHelper(box)

    helper.bring_to_front()
    assert user32.set_pos_calls[-1][1] == z_order.HWND_TOPMOST

    helper._ensure_bottom()

    assert user32.set_pos_calls[-1][1] == z_order.HWND_TOPMOST
    assert box._smart_temp_show is True


def test_guard_session_exit_restores_bottom_and_patrol_for_desktop_mode(monkeypatch):
    """守卫退出后 desktop 模式恢复置底并重启巡检，而非依赖偶然。"""
    user32 = _User32(0)
    monkeypatch.setattr(z_order, "user32", user32)
    box = _Box()
    box._z_order_mode = "desktop"
    helper = z_order.FoldBoxZOrderHelper(box)

    helper.bring_to_front()
    helper.send_to_desktop_layer()

    assert user32.set_pos_calls[-1][1] == z_order.HWND_BOTTOM
    assert box._bottom_timer.started >= 1
    assert box._smart_temp_show is False


def test_smart_mode_guard_session_pauses_and_resumes_patrol(monkeypatch):
    """smart 模式既有语义锁定：会话期暂停巡检，退出恢复置底并重启巡检。"""
    user32 = _User32(0)
    monkeypatch.setattr(z_order, "user32", user32)
    box = _Box()
    box._z_order_mode = "smart"
    helper = z_order.FoldBoxZOrderHelper(box)

    helper.bring_to_front()
    assert box._smart_temp_show is True
    assert box._bottom_timer.stopped >= 1

    helper._ensure_bottom()
    assert user32.set_pos_calls[-1][1] == z_order.HWND_TOPMOST

    helper.send_to_desktop_layer()
    assert user32.set_pos_calls[-1][1] == z_order.HWND_BOTTOM
    assert box._bottom_timer.started >= 1
    assert box._smart_temp_show is False
