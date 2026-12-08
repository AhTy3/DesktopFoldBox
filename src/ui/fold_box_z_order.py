"""
FoldBoxZOrderHelper — Z序管理（置底/置顶/智能模式）

管理 FoldBox 的窗口 Z 序、置底定时器、Win32 API 调用。
通过 self.box 访问 FoldBox 实例。
"""

import ctypes
import logging

from PySide6.QtCore import QTimer

logger = logging.getLogger(__name__)

# Windows API 常量
HWND_BOTTOM = 1
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
user32 = ctypes.windll.user32


class FoldBoxZOrderHelper:
    """Z序管理 — 置底/置顶/智能模式/置底定时器"""

    def __init__(self, box):
        self.box = box

    def setup_rebottom_timer(self):
        """初始化置底定时器"""
        box = self.box
        box._bottom_timer = QTimer(box)
        box._bottom_timer.timeout.connect(self._ensure_bottom)
        box._bottom_timer.start(box.REBOTTOM_INTERVAL_MS)

    def _ensure_bottom(self):
        """定时置底"""
        box = self.box
        if not box.isVisible():
            return
        if box._z_order_mode == "floating":
            return
        # 临时置顶（用户交互 / Win+D 守卫会话）期间不与置顶打架
        if box._smart_temp_show:
            return
        self._ensure_toolwindow_style()
        self._set_win32_z_order(HWND_BOTTOM)

    def _ensure_toolwindow_style(self):
        """确保窗口只保留 TOOLWINDOW 身份，清除普通应用窗口身份。

        apply_show_event_zorder 只在 showEvent 时设置一次，运行中可能被覆盖；
        置底定时器每 5 秒巡检，作为持续守卫。
        """
        box = self.box
        try:
            hwnd = int(box.winId())
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            desired = (ex | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
            if desired != ex:
                user32.SetWindowLongW(hwnd, GWL_EXSTYLE, desired)
                user32.SetWindowPos(
                    hwnd, 0, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED,
                )
        except Exception:
            pass

    def set_z_order_mode(self, mode: str):
        """设置 Z 序模式"""
        box = self.box
        box._z_order_mode = mode
        box._smart_temp_show = False
        if mode == "desktop_widget":
            box._z_order_mode = "smart"
            box._bottom_timer.stop()
            self._send_to_bottom()
            if not box._bottom_timer.isActive():
                box._bottom_timer.start(box.REBOTTOM_INTERVAL_MS)
            logger.warning("z_order_mode=desktop_widget is deprecated, falling back to smart")
        elif mode == "floating":
            self._bring_to_topmost()
            box._bottom_timer.stop()
        elif mode == "desktop":
            box._smart_temp_show = False
            self._send_to_bottom()
            if not box._bottom_timer.isActive():
                box._bottom_timer.start(box.REBOTTOM_INTERVAL_MS)
        elif mode == "smart":
            box._smart_temp_show = False
            self._send_to_bottom()
            if not box._bottom_timer.isActive():
                box._bottom_timer.start(box.REBOTTOM_INTERVAL_MS)

    def bring_to_front(self):
        """用户交互或 Win+D 守卫恢复时临时置顶；暂停巡检避免会话期内被沉底。"""
        box = self.box
        box._smart_temp_show = True
        box._bottom_timer.stop()
        self._bring_to_topmost()

    def send_to_desktop_layer(self):
        """守卫/临时置顶结束后恢复底层并重启巡检；floating 不适用。"""
        box = self.box
        if box._z_order_mode == "floating":
            return
        box._smart_temp_show = False
        self._send_to_bottom()
        box._bottom_timer.start(box.REBOTTOM_INTERVAL_MS)

    def apply_show_event_zorder(self):
        """showEvent 时应用 Win32 Z 序"""
        box = self.box
        try:
            hwnd = int(box.winId())
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            active_style = (ex & ~WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, active_style)
            if box._z_order_mode == "floating":
                user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED)
            else:
                user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0,
                                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED)
        except Exception:
            pass

    def _bring_to_topmost(self):
        """置顶"""
        box = self.box
        if box.isVisible():
            self._set_win32_z_order(HWND_TOPMOST)

    def _send_to_bottom(self):
        """置底"""
        box = self.box
        if box.isVisible():
            self._set_win32_z_order(HWND_BOTTOM)

    def _set_win32_z_order(self, hwnd_pos: int) -> bool:
        """Win32 SetWindowPos 调用"""
        box = self.box
        try:
            hwnd = int(box.winId())
            user32.SetWindowPos(hwnd, hwnd_pos, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            return True
        except Exception as e:
            logger.warning("SetWindowPos failed: %s", e)
            return False
