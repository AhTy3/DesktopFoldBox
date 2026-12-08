"""一键诊断信息收集（脱敏）。

输出仅含窗口/屏幕/守卫状态与最近错误摘要，不含文件名、路径或配置内容，
可安全粘贴给开发者。user32 可注入以便离屏测试。
"""

import ctypes
import platform
from pathlib import Path

from src.version import __version__

_ERROR_SCAN_LIMIT = 4000


def _platform_line() -> str:
    try:
        return f"Windows {platform.win32_ver()}"
    except Exception:
        return f"Python {platform.python_version()}"


def _app_log_path() -> Path:
    from src.utils.logger import PROJECT_ROOT

    return Path(PROJECT_ROOT) / "logs" / "app.log"


def _recent_errors(max_lines: int = 3):
    """从 app.log 尾部取最近 N 条 ERROR；文件缺失返回空表。"""
    path = _app_log_path()
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            tail = fh.readlines()[-_ERROR_SCAN_LIMIT:]
    except OSError:
        return []
    errors = [line.rstrip() for line in tail if " [ERROR] " in line]
    return errors[-max_lines:]


_SHELL_CLASSES = ("progman", "workerw")
_DWMWA_CLOAKED = 14
_GA_ROOT = 2


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def _dwm_cloaked(hwnd):
    """DWMWA_CLOAKED：Win11 可在不改 visible 标志的情况下隐身窗口。"""
    try:
        dwm = ctypes.windll.dwmapi
        value = ctypes.c_int(0)
        if dwm.DwmGetWindowAttribute(
                hwnd, _DWMWA_CLOAKED,
                ctypes.byref(value), ctypes.sizeof(value)) == 0:
            return bool(value.value)
    except Exception:
        pass
    return None


def _window_class(user32, hwnd) -> str:
    try:
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, buf, 64)
        return (buf.value or "").lower()
    except Exception:
        return ""


def _hit_test_cover(user32, hwnd) -> str:
    """盒子中心点命中测试的根窗口类名；根即盒子本身返回 'self'。"""
    try:
        rect = _RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return "?"
        center = _POINT((rect.left + rect.right) // 2,
                        (rect.top + rect.bottom) // 2)
        top = user32.WindowFromPoint(center)
        if not top:
            return "?"
        root = user32.GetAncestor(top, _GA_ROOT) or top
        if int(root) == int(hwnd):
            return "self"
        cls = _window_class(user32, root)
        return cls or "unknown"
    except Exception:
        return "?"


def _window_rect_str(user32, hwnd) -> str:
    try:
        rect = _RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            w = rect.right - rect.left
            h = rect.bottom - rect.top
            return f"{rect.left},{rect.top},{w}x{h}"
    except Exception:
        pass
    return "?"


def collect_diagnostics(manager, user32=None) -> str:
    """组装诊断文本；任何单项失败都降级为占位，不影响整体。"""
    user32 = user32 or getattr(ctypes, "windll", None) and ctypes.windll.user32
    lines = [f"DesktopFoldBox v{__version__}", _platform_line()]

    try:
        from PySide6.QtGui import QGuiApplication

        for screen in QGuiApplication.screens():
            g = screen.geometry()
            lines.append(f"screen: {g.width()}x{g.height()} "
                         f"dpr={screen.devicePixelRatio()}")
    except Exception:
        lines.append("screen: unavailable")

    guard = getattr(manager, "_desktop_guard", None)
    session = getattr(guard, "_show_desktop_active", "?")
    lines.append(f"show_desktop_active={session}")

    for box in getattr(manager, "boxes", []):
        config = getattr(box, "config", None)
        name = getattr(config, "name", "?")
        try:
            hwnd = int(box.winId())
        except Exception:
            hwnd = 0
        win32_visible = iconic = None
        if hwnd and user32 is not None:
            try:
                iconic = bool(user32.IsIconic(hwnd))
                win32_visible = bool(user32.IsWindowVisible(hwnd))
            except Exception:
                pass
        cloak = _dwm_cloaked(hwnd) if hwnd else None
        covered = _hit_test_cover(user32, hwnd) if (hwnd and user32 is not None) else None
        rect_s = _window_rect_str(user32, hwnd) if (hwnd and user32 is not None) else "?"
        lines.append(
            f"box {name}: config_visible={getattr(config, 'visible', '?')} "
            f"hwnd={hwnd} win32_visible={win32_visible} iconic={iconic} "
            f"cloak={cloak} covered_by={covered} rect={rect_s} "
            f"qt_visible={box.isVisible() if hasattr(box, 'isVisible') else '?'} "
            f"z={getattr(box, '_z_order_mode', '?')}"
        )

    errors = _recent_errors()
    lines.append("recent errors:")
    lines.extend(f"  {e}" for e in errors) if errors else lines.append("  (none)")
    return "\n".join(lines)
