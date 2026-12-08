"""Win32 desktop-layer helpers for the WorkerW mounting path.

This module is intentionally isolated from Qt widgets.  It owns only Shell
window discovery, WorkerW creation, HWND parenting, and screen/client
coordinate conversion.
"""

from __future__ import annotations

import logging
from typing import Optional

try:
    import win32api
    import win32con
    import win32gui
except ImportError:  # pragma: no cover - exercised only on environments without pywin32
    win32api = None
    win32con = None
    win32gui = None

logger = logging.getLogger(__name__)

# Explorer's undocumented "create WorkerW" message.  It is often mislabeled
# as WM_NULL in snippets; literal WM_NULL (0x0000) does not create a host.
SPAWN_WORKERW_MESSAGE = 0x052C
SMTO_NORMAL = 0x0000
PROGMAN_CLASS = "Progman"
WORKERW_CLASS = "WorkerW"
SHELL_VIEW_CLASS = "SHELLDLL_DefView"


def _require_win32() -> bool:
    return all((win32api, win32con, win32gui))


def find_progman() -> int:
    """Return the Explorer Progman HWND, or 0 when unavailable."""
    if not _require_win32():
        return 0
    return int(win32gui.FindWindow(PROGMAN_CLASS, None) or 0)


def spawn_workerw() -> int:
    """Ask Explorer to materialize the WorkerW desktop host.

    Explorer creates the separate WorkerW when it receives the documented
    Progman ``WM_NULL`` message with ``wParam=0xD``.  The call is bounded so a
    broken/unavailable shell cannot block application startup.
    """
    progman = find_progman()
    if not progman:
        logger.warning("WorkerW: Progman not found")
        return 0
    try:
        win32gui.SendMessageTimeout(
            progman,
            SPAWN_WORKERW_MESSAGE,
            0,
            0,
            SMTO_NORMAL,
            1000,
        )
    except Exception:
        logger.exception("WorkerW: Progman WM_NULL request failed")
    return progman


def find_workerw() -> int:
    """Find the WorkerW that sits below the desktop icon view."""
    if not _require_win32():
        return 0
    progman = spawn_workerw()
    if not progman:
        return 0

    result = 0
    worker_candidates = []

    def enum_child(hwnd, _extra):
        nonlocal result
        class_name = win32gui.GetClassName(hwnd)
        if class_name == WORKERW_CLASS:
            worker_candidates.append(int(hwnd))
        if win32gui.FindWindowEx(hwnd, 0, SHELL_VIEW_CLASS, None):
            candidate = win32gui.FindWindowEx(0, hwnd, WORKERW_CLASS, None)
            if candidate:
                result = int(candidate)
                return False
        return True

    try:
        win32gui.EnumWindows(enum_child, 0)
    except Exception:
        logger.exception("WorkerW: EnumWindows failed")
        return 0
    if not result:
        # Shell window enumeration order differs across Windows builds and
        # multi-monitor configurations. Pick a WorkerW that is not hosting
        # the desktop icon view when the standard sibling lookup fails.
        for candidate in worker_candidates:
            if not win32gui.FindWindowEx(candidate, 0, SHELL_VIEW_CLASS, None):
                result = candidate
                break
    if result:
        logger.info("WorkerW: selected hwnd=%d", result)
    else:
        logger.warning("WorkerW: desktop host not found")
    return result


def set_parent_to_workerw(hwnd: int, workerw: int) -> bool:
    """Parent a Qt window into WorkerW and convert it to a child window."""
    if not _require_win32() or not hwnd or not workerw:
        return False
    try:
        style = win32api.GetWindowLong(hwnd, win32con.GWL_STYLE)
        exstyle = win32api.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        win32gui.SetParent(hwnd, workerw)
        win32api.SetWindowLong(
            hwnd,
            win32con.GWL_STYLE,
            (style | win32con.WS_CHILD) & ~win32con.WS_POPUP,
        )
        win32api.SetWindowLong(
            hwnd,
            win32con.GWL_EXSTYLE,
            (exstyle | win32con.WS_EX_TOOLWINDOW) & ~win32con.WS_EX_APPWINDOW,
        )
        win32gui.SetWindowPos(
            hwnd,
            0,
            0,
            0,
            0,
            0,
            win32con.SWP_NOMOVE
            | win32con.SWP_NOSIZE
            | win32con.SWP_NOACTIVATE
            | win32con.SWP_FRAMECHANGED
            | win32con.SWP_SHOWWINDOW,
        )
        return True
    except Exception:
        logger.exception("WorkerW: SetParent failed hwnd=%d workerw=%d", hwnd, workerw)
        return False


def screen_to_workerw(workerw: int, x: int, y: int) -> tuple[int, int]:
    """Convert virtual-screen coordinates to WorkerW client coordinates."""
    if not _require_win32() or not workerw:
        return x, y
    return tuple(map(int, win32gui.ScreenToClient(workerw, (int(x), int(y)))))


def workerw_to_screen(workerw: int, x: int, y: int) -> tuple[int, int]:
    """Convert WorkerW client coordinates to virtual-screen coordinates."""
    if not _require_win32() or not workerw:
        return x, y
    return tuple(map(int, win32gui.ClientToScreen(workerw, (int(x), int(y)))))


# ---- 窗口覆盖检测（BUG-020 批 2，desktop/ui 共享） ----

import ctypes as _ctypes


class _WRECT(_ctypes.Structure):
    _fields_ = [("left", _ctypes.c_long), ("top", _ctypes.c_long),
                ("right", _ctypes.c_long), ("bottom", _ctypes.c_long)]


class _WPOINT(_ctypes.Structure):
    _fields_ = [("x", _ctypes.c_long), ("y", _ctypes.c_long)]


def _window_class_name(user32, hwnd) -> str:
    try:
        buf = _ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, buf, 64)
        return (buf.value or "").lower()
    except Exception:
        return ""


def window_covering_class(hwnd: int, user32=None) -> str:
    """盒子中心点命中测试的根窗口类名。

    返回 "self"（未被覆盖）、具体类名（被该类窗口覆盖）或 "?"（无法判定，
    调用方必须把 "?" 当作未覆盖处理，避免误触发）。
    """
    if not hwnd:
        return "?"
    if user32 is None:
        user32 = getattr(_ctypes, "windll", None) and _ctypes.windll.user32
    if user32 is None:
        return "?"
    for name in ("GetWindowRect", "WindowFromPoint", "GetAncestor", "GetClassNameW"):
        if not hasattr(user32, name):
            return "?"
    try:
        rect = _WRECT()
        if not user32.GetWindowRect(hwnd, _ctypes.byref(rect)):
            return "?"
        center = _WPOINT((rect.left + rect.right) // 2,
                         (rect.top + rect.bottom) // 2)
        top = user32.WindowFromPoint(center)
        if not top:
            return "?"
        GA_ROOT = 2
        root = user32.GetAncestor(top, GA_ROOT) or top
        if int(root) == int(hwnd):
            return "self"
        return _window_class_name(user32, root) or "unknown"
    except Exception:
        return "?"
