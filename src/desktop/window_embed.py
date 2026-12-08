"""Windows WorkerW 桌面嵌入。查找逻辑委托给 workerw.py。"""
import ctypes
import logging
from typing import Optional

from src.desktop.workerw import find_workerw

logger = logging.getLogger(__name__)

user32 = ctypes.windll.user32
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CHILD = 0x40000000
WS_POPUP = 0x80000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000


def embed_hwnd_in_desktop(hwnd: int) -> tuple[bool, int, Optional[int]]:
    """将 hwnd 设为 WorkerW 的子窗口。返回 (成功, workerw, old_parent)。"""
    workerw = find_workerw()
    if not workerw:
        return False, 0, None

    try:
        old_parent = user32.SetParent(hwnd, workerw)
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        user32.SetWindowLongW(hwnd, GWL_STYLE, (style | WS_CHILD) & ~WS_POPUP)
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, (ex | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW)
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
        logger.info("WorkerW: SetParent hwnd=%s workerw=%s old_parent=%s",
                    hwnd, workerw, int(old_parent or 0))
        return True, workerw, int(old_parent or 0)
    except Exception as exc:
        logger.warning("WorkerW: SetParent failed hwnd=%s workerw=%s error=%s",
                       hwnd, workerw, exc)
        return False, workerw, None
