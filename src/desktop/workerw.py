"""WorkerW 窗口查找"""
import ctypes
import logging
from ctypes import wintypes

logger = logging.getLogger(__name__)

user32 = ctypes.windll.user32
EnumWindows = user32.EnumWindows
GetClassNameW = user32.GetClassNameW
FindWindowExW = user32.FindWindowExW

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def find_workerw() -> int:
    """返回 Explorer 桌面宿主 WorkerW 的 HWND，0 表示未找到"""
    result = {"hwnd": 0}

    def enum_callback(hwnd, _):
        cls = ctypes.create_unicode_buffer(256)
        GetClassNameW(hwnd, cls, 256)
        if cls.value == "WorkerW" and FindWindowExW(hwnd, 0, "SHELLDLL_DefView", None):
            result["hwnd"] = hwnd
            return False
        return True

    EnumWindows(WNDENUMPROC(enum_callback), 0)
    if result["hwnd"]:
        logger.debug(f"Found WorkerW: {result['hwnd']:#x}")
    else:
        logger.warning("WorkerW not found")
    return result["hwnd"]
