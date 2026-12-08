"""FoldBoxWindowHostHelper — 窗口宿主、Win32 消息和屏幕坐标。"""

import ctypes
import ctypes.wintypes
import logging

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QWidget

from src.ui.constants import _EXPANDED_MIN_H, _EXPANDED_MIN_W
from src.utils.desktop_utils import (
    screen_to_workerw,
    set_parent_to_workerw,
    workerw_to_screen,
)

logger = logging.getLogger(__name__)


class _WINDOWPOS(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.wintypes.HWND),
        ("hwndInsertAfter", ctypes.wintypes.HWND),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("cx", ctypes.c_int),
        ("cy", ctypes.c_int),
        ("flags", ctypes.wintypes.UINT),
    ]


class FoldBoxWindowHostHelper:
    """管理 FoldBox 的窗口属性、平台宿主和虚拟屏幕坐标。"""

    def __init__(self, box):
        self.box = box

    def setup_window(self):
        box = self.box
        box.setWindowTitle(f"FoldBox - {box.config.name}")
        box.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Window | Qt.WindowStaysOnBottomHint
        )
        box.setAttribute(Qt.WA_TranslucentBackground)
        box.setAttribute(Qt.WA_ShowWithoutActivating)
        box.setAttribute(Qt.WA_StyledBackground, True)
        box.setMouseTracking(True)
        box.setAcceptDrops(True)
        box.setMinimumSize(_EXPANDED_MIN_W, _EXPANDED_MIN_H)
        if box._collapsed:
            box.resize(min(max(140, 180), 260), box.TITLE_HEIGHT)
        else:
            box.resize(box.config.size.width, box.config.size.height)

    def native_event(self, event_type, message):
        box = self.box
        if event_type == b"windows_generic_MSG":
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                native_message = msg.message
                self.diag_native_message(native_message, msg)
                if native_message == box._WM_SYSCOMMAND and (
                    msg.wParam & 0xFFF0
                ) == box._SC_MINIMIZE:
                    return True, 0
                if native_message == box._WM_WINDOWPOSCHANGING:
                    window_pos = _WINDOWPOS.from_address(msg.lParam)
                    if window_pos.flags & box._SWP_HIDEWINDOW:
                        window_pos.flags &= ~box._SWP_HIDEWINDOW
                        return False, 0
                if native_message == box._WM_SIZE and msg.wParam == box._SIZE_MINIMIZED:
                    QTimer.singleShot(0, box.showNormal)
                    return True, 0
            except Exception:
                pass
        return QWidget.nativeEvent(box, event_type, message)

    def diag_native_message(self, message: int, msg) -> None:
        box = self.box
        key = (
            box._WM_SHOWWINDOW,
            box._WM_WINDOWPOSCHANGING,
            box._WM_SIZE,
            box._WM_SYSCOMMAND,
        )
        if message not in key:
            return
        logged = getattr(box, "_diag_msgs_logged", set())
        if message in logged:
            return
        logged.add(message)
        box._diag_msgs_logged = logged
        logger.info(
            "[diag] box=%s nativeEvent msg=0x%04X wParam=%d hWnd=%d",
            getattr(box.config, "name", "?"),
            message,
            msg.wParam,
            msg.hWnd,
        )

    def apply_position(self):
        box = self.box
        box.move(box.config.position.x, box.config.position.y)

    def mount_to_workerw(self, workerw_hwnd: int) -> bool:
        box = self.box
        hwnd = int(box.winId())
        if not set_parent_to_workerw(hwnd, int(workerw_hwnd)):
            return False
        box._workerw_hwnd = int(workerw_hwnd)
        box._workerw_mounted = True
        x, y = screen_to_workerw(
            box._workerw_hwnd,
            box.config.position.x,
            box.config.position.y,
        )
        QWidget.move(box, x, y)
        return True

    def move_screen(self, x: int, y: int):
        box = self.box
        if box._workerw_mounted:
            x, y = screen_to_workerw(box._workerw_hwnd, x, y)
        QWidget.move(box, int(x), int(y))

    def sync_screen_position_after_move(self):
        box = self.box
        if not box._workerw_mounted:
            return
        sx, sy = workerw_to_screen(box._workerw_hwnd, box.x(), box.y())
        box.config.position.x = sx
        box.config.position.y = sy
