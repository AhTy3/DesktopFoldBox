"""WIN+D 最小化拦截：收纳盒永久驻留桌面。

Win+D 会让 Explorer 向所有顶层窗口广播 WM_SYSCOMMAND/SC_MINIMIZE。
FoldBox.nativeEvent 必须拦截该消息，否则盒子会被最小化并从桌面消失。
"""

import ctypes
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ctypes import wintypes

from PySide6.QtWidgets import QApplication, QWidget

from src.core.box_model import BoxConfig
from src.ui.fold_box import FoldBox, _WINDOWPOS


def _app():
    return QApplication.instance() or QApplication([])


def _make_msg(message: int, wparam: int) -> wintypes.MSG:
    msg = wintypes.MSG()
    msg.hwnd = 0
    msg.message = message
    msg.wParam = wparam
    msg.lParam = 0
    msg.time = 0
    msg.pt = wintypes.POINT(0, 0)
    return msg


def _make_box() -> FoldBox:
    _app()
    return FoldBox(BoxConfig(id="box-1", name="测试盒"))


def test_native_event_blocks_win_d_minimize_broadcast():
    box = _make_box()
    msg = _make_msg(box._WM_SYSCOMMAND, box._SC_MINIMIZE)

    result, _ = box.nativeEvent(b"windows_generic_MSG", ctypes.addressof(msg))

    assert result is True


def test_native_event_passes_other_syscommands_through(monkeypatch):
    box = _make_box()
    forwarded = []

    def fake_super(instance, event_type, message):
        forwarded.append((event_type, message))
        return False, 0

    monkeypatch.setattr(QWidget, "nativeEvent", fake_super)
    # SC_MAXIMIZE 等其它系统命令必须放行
    msg = _make_msg(box._WM_SYSCOMMAND, 0xF030)

    result, _ = box.nativeEvent(b"windows_generic_MSG", ctypes.addressof(msg))

    assert result is False
    assert len(forwarded) == 1


def test_native_event_passes_non_windows_events_through(monkeypatch):
    box = _make_box()
    forwarded = []

    def fake_super(instance, event_type, message):
        forwarded.append((event_type, message))
        return False, 0

    monkeypatch.setattr(QWidget, "nativeEvent", fake_super)

    result, _ = box.nativeEvent(b"other_event", 0)

    assert result is False
    assert len(forwarded) == 1


def test_native_event_clears_hide_flag_on_windowpos_changing():
    """Win+D 的 ShowWindow 隐藏路径：WM_WINDOWPOSCHANGING 带 SWP_HIDEWINDOW 时清除标志。"""
    box = _make_box()
    msg = wintypes.MSG()
    msg.message = box._WM_WINDOWPOSCHANGING
    wp = _WINDOWPOS()
    wp.flags = box._SWP_HIDEWINDOW
    msg.lParam = ctypes.addressof(wp)

    result, _ = box.nativeEvent(b"windows_generic_MSG", ctypes.addressof(msg))

    assert result is False
    assert wp.flags & box._SWP_HIDEWINDOW == 0


def test_native_event_passes_windowpos_changing_without_hide(monkeypatch):
    box = _make_box()
    forwarded = []

    def fake_super(instance, event_type, message):
        forwarded.append((event_type, message))
        return False, 0

    monkeypatch.setattr(QWidget, "nativeEvent", fake_super)
    msg = wintypes.MSG()
    msg.message = box._WM_WINDOWPOSCHANGING
    wp = _WINDOWPOS()
    wp.flags = 0
    msg.lParam = ctypes.addressof(wp)

    result, _ = box.nativeEvent(b"windows_generic_MSG", ctypes.addressof(msg))

    assert result is False
    assert len(forwarded) == 1


def test_native_event_restores_box_on_minimize_size():
    """Win+D 最小化路径：WM_SIZE(SIZE_MINIMIZED) 时立即 showNormal 恢复。"""
    box = _make_box()
    restores = []
    box.showNormal = lambda: restores.append("restore")
    msg = _make_msg(box._WM_SIZE, box._SIZE_MINIMIZED)

    result, _ = box.nativeEvent(b"windows_generic_MSG", ctypes.addressof(msg))
    _app().processEvents()

    assert result is True
    assert restores == ["restore"]
