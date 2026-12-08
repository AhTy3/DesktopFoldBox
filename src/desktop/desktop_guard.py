"""
DesktopGuard — Win+D 桌面检测与盒子隐藏/恢复

从 DesktopManager 提取的平台特定逻辑。
"""

import ctypes
import logging

from PySide6.QtCore import QTimer

logger = logging.getLogger(__name__)

SW_SHOWNOACTIVATE = 4
SW_RESTORE = 9
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010


class DesktopGuard:
    """Win+D 检测：显示桌面时保持配置为可见的盒子显示。"""

    SPI_GETSHOWDESKTOP = 0x1002
    MAX_RECOVERY_ATTEMPTS = 3

    def __init__(self, manager):
        self._mgr = manager
        self._show_desktop_active = False
        self._show_desktop_timer: QTimer | None = None
        # 效果检测基线：上一轮询周期内 Win32 可见的配置可见盒子数
        self._prev_visible_count = 0
        self._recovery_attempts: dict[int, int] = {}
        self._recovery_exhausted: set[int] = set()

    def _setting(self, key: str, default):
        """集中读取运行时设置，保留设置即时生效。"""
        return self._mgr.app_settings.get(key, default)

    # ---- 检测 ----

    def is_active(self) -> bool:
        """检查 Win+D 是否激活。使用 SPI_GETSHOWDESKTOP 正确检测（点击桌面不触发隐藏）。"""
        if self._setting("desktop_compatibility_mode", False):
            return False
        try:
            value = ctypes.c_int(0)
            ret = ctypes.windll.user32.SystemParametersInfoW(
                self.SPI_GETSHOWDESKTOP, 0, ctypes.byref(value), 0,
            )
            if ret and value.value:
                return True
        except Exception as e:
            logger.warning("SPI_GETSHOWDESKTOP failed: %s", e)
        return False

    # ---- 配置 ----

    def configure(self):
        """根据当前设置启用/禁用 Win+D 检测定时器"""
        desktop_widget = self._setting("z_order_mode", "smart") == "desktop_widget"
        enabled = self._setting("show_boxes_on_show_desktop", True) and not desktop_widget
        if enabled:
            if self._show_desktop_timer is None:
                self._show_desktop_timer = QTimer()
                self._show_desktop_timer.timeout.connect(self._check_state)
            if not self._show_desktop_timer.isActive():
                self._show_desktop_timer.start(300)
        else:
            if self._show_desktop_timer and self._show_desktop_timer.isActive():
                self._show_desktop_timer.stop()
            self._show_desktop_active = False
            self._reset_recovery_attempts()
        logger.info("Win+D visible guard enabled=%s", enabled)

    # ---- 轮询 ----

    def _check_state(self):
        """定时器回调：检测 Win+D 状态变化并响应"""
        boxes = self._mgr.boxes

        if self._setting("z_order_mode", "smart") == "desktop_widget":
            self._show_desktop_active = False
            self._reset_recovery_attempts()
            self._show_config_visible_boxes(boxes, over_desktop=False)
            return

        if not self._setting("show_boxes_on_show_desktop", True):
            self._show_desktop_active = False
            self._prev_visible_count = 0
            self._reset_recovery_attempts()
            return

        self._check_state_effect(boxes)

    # ---- 效果检测（v1.2.0 批 1）----
    # SPI_GETSHOWDESKTOP 为未文档化值，在 Win11 24H1 真实 Win+D 按压时不触发
    # （真机证据 2026-09-13，run=7a17dc4d）。改用效果特征触发：上一轮询周期
    # 仍有配置可见盒子、本轮全部 Win32 消失——300ms 内的批量消失只会是 Shell
    # 行为；SPI 保留为 OR 兜底信号。前台仅用于会话退出判定（不作为进入信号，
    # 避免用户点一下桌面就强制显示其手动隐藏的盒子）。

    def _visible_box_count(self, boxes) -> int:
        """配置可见且用户实际可见（未隐藏、未被覆盖）的盒子数。"""
        count = 0
        for box in boxes:
            if getattr(box, "config", None) and box.config.visible:
                if self._box_effectively_visible(box):
                    count += 1
        return count

    def _foreground_class_name(self) -> str:
        """前台窗口类名；取不到返回空串。"""
        try:
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            if not hwnd:
                return ""
            buf = ctypes.create_unicode_buffer(64)
            ctypes.windll.user32.GetClassNameW(hwnd, buf, 64)
            return buf.value or ""
        except Exception:
            return ""

    def _foreground_is_desktop(self) -> bool:
        return self._foreground_class_name().lower() in ("progman", "workerw")

    def _foreground_is_box(self) -> bool:
        """前台是否为本应用盒子（会话期用户点击盒子时不退出）。"""
        try:
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            if not hwnd:
                return False
            for box in self._mgr.boxes:
                if getattr(box, "winId", None):
                    if int(box.winId()) == int(hwnd):
                        return True
        except Exception:
            pass
        return False

    def _check_state_effect(self, boxes):
        """效果检测状态机：进入/保持/退出会话。"""
        visible_count = self._visible_box_count(boxes)
        spi_active = self.is_active()

        if self._show_desktop_active:
            fg_normal = (not self._foreground_is_desktop()
                         and not self._foreground_is_box())
            if not spi_active and fg_normal and visible_count >= 1:
                self._show_desktop_active = False
                self._reset_recovery_attempts()
                self._show_config_visible_boxes(boxes, over_desktop=False)
            else:
                self._recover_hidden_boxes_over_desktop(boxes)
        else:
            triggered = (
                spi_active
                or (self._prev_visible_count >= 1 and visible_count == 0)
            )
            if triggered:
                self._show_desktop_active = True
                self._reset_recovery_attempts()
                self._restore_visible_boxes_over_desktop(boxes)
                # 效果触发时 SPI 多半为 False，_restore_* 内部会早退；
                # 进入当拍立即按需恢复，不等下一个 300ms 周期
                self._recover_hidden_boxes_over_desktop(boxes)
                retry_ms = getattr(self._mgr, "DESKTOP_CHECK_RETRY_MS", 150)
                QTimer.singleShot(retry_ms, self._restore_visible_boxes_over_desktop)
                QTimer.singleShot(750, self._restore_visible_boxes_over_desktop)
        self._prev_visible_count = visible_count

    def _box_is_hidden(self, box) -> bool:
        """读取 Qt 与 Win32 顶层状态，避免只依赖 Qt 可见性。"""
        try:
            if getattr(box, "isMinimized", None) and box.isMinimized():
                return True
        except Exception:
            pass
        try:
            if getattr(box, "isVisible", None) and not box.isVisible():
                return True
        except Exception:
            pass
        try:
            hwnd = int(box.winId())
            if hwnd:
                user32 = ctypes.windll.user32
                return bool(user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd))
        except Exception:
            pass
        return False

    def _box_covered(self, box) -> bool:
        """盒子被其他窗口（含桌面）覆盖：中心点命中测试根 ≠ 盒子自身。"""
        try:
            hwnd = int(box.winId())
        except Exception:
            return False
        if not hwnd:
            return False
        from src.utils.desktop_utils import window_covering_class

        cls = window_covering_class(hwnd, ctypes.windll.user32)
        return cls not in ("self", "", "?")

    def _box_effectively_visible(self, box) -> bool:
        """未被隐藏且未被覆盖才算用户实际可见。"""
        return not self._box_is_hidden(box) and not self._box_covered(box)

    def _recover_hidden_boxes_over_desktop(self, boxes):
        """Win+D 会话内最多尝试三次恢复；仍失败时停止循环并只告警一次。"""
        for box in boxes:
            if not getattr(box, "config", None) or not box.config.visible:
                continue
            if not (self._box_is_hidden(box) or self._box_covered(box)):
                key = self._recovery_key(box)
                self._recovery_attempts.pop(key, None)
                self._recovery_exhausted.discard(key)
                continue
            if not self._begin_recovery_attempt(box):
                continue
            self._show_config_visible_boxes([box], over_desktop=True)

    def _recovery_key(self, box) -> int:
        try:
            hwnd = int(box.winId())
            return hwnd or id(box)
        except Exception:
            return id(box)

    def _begin_recovery_attempt(self, box) -> bool:
        key = self._recovery_key(box)
        attempts = self._recovery_attempts.get(key, 0)
        if attempts >= self.MAX_RECOVERY_ATTEMPTS:
            if key not in self._recovery_exhausted:
                logger.warning(
                    "Win+D 守卫已停止恢复盒子「%s」：连续 %d 次仍不可见",
                    getattr(box.config, "name", "?"), self.MAX_RECOVERY_ATTEMPTS,
                )
                self._recovery_exhausted.add(key)
            return False
        self._recovery_attempts[key] = attempts + 1
        return True

    def _reset_recovery_attempts(self) -> None:
        self._recovery_attempts.clear()
        self._recovery_exhausted.clear()

    def _restore_visible_boxes_over_desktop(self, boxes=None):
        """在 Shell 完成 Win+D 切换后再次确保盒子可见。"""
        if not self._setting("show_boxes_on_show_desktop", True):
            return
        if not self.is_active():
            return
        permitted = []
        for box in boxes or self._mgr.boxes:
            if getattr(box, "config", None) and box.config.visible:
                if not self._begin_recovery_attempt(box):
                    continue
                permitted.append(box)
                hwnd = 0
                iconic = -1
                visible = False
                try:
                    hwnd = int(box.winId())
                    iconic = ctypes.windll.user32.IsIconic(hwnd)
                    visible = bool(ctypes.windll.user32.IsWindowVisible(hwnd))
                except Exception:
                    pass
                logger.info(
                    "[diag] Win+D restore box=%s hwnd=%d iconic=%d visible=%s",
                    getattr(box.config, "name", "?"), hwnd, iconic, visible,
                )
        self._show_config_visible_boxes(permitted, over_desktop=True)

    # ---- 可见性管理 ----

    def _show_config_visible_boxes(self, boxes, over_desktop: bool = False):
        """根据当前 Z 序模式调整所有可见盒子的层次"""
        z_mode = self._setting("z_order_mode", "smart")
        for box in boxes:
            if not getattr(box, "config", None) or not box.config.visible:
                continue
            # 兜底1：Win32 原生检测最小化（Qt isMinimized 可能与真机状态不同步）
            if getattr(box, "winId", None):
                try:
                    hwnd = int(box.winId())
                    if hwnd:
                        user32 = ctypes.windll.user32
                        if user32.IsIconic(hwnd):
                            user32.ShowWindow(hwnd, SW_RESTORE)
                        elif not user32.IsWindowVisible(hwnd):
                            # Shell can hide a top-level tool window without
                            # Qt observing a minimize transition. Explicitly
                            # show without stealing focus before raising it.
                            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
                except Exception:
                    pass
            # 兜底2：Qt 侧最小化状态
            if getattr(box, "isMinimized", None) and box.isMinimized():
                box.showNormal()
            if not box.isVisible():
                box.show()
            self._mgr._refresh_box_view_state(box)
            if z_mode == "desktop_widget":
                # 弃用模式的残留配置一律按桌面层处理。已移除的 WorkerW 挂载 API
                # 不再探测（见 verify_regressions 门禁）。
                if hasattr(box, "send_to_desktop_layer"):
                    box.send_to_desktop_layer()
                continue
            if over_desktop:
                try:
                    hwnd = int(box.winId())
                    ctypes.windll.user32.SetWindowPos(
                        hwnd,
                        HWND_TOPMOST,
                        0,
                        0,
                        0,
                        0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
                    )
                except Exception:
                    pass
                box.raise_()
                if hasattr(box, "bring_to_front"):
                    box.bring_to_front()
                continue
            if z_mode == "floating":
                if hasattr(box, "bring_to_front"):
                    box.bring_to_front()
            else:
                if hasattr(box, "send_to_desktop_layer"):
                    box.send_to_desktop_layer()
