import inspect
from pathlib import Path
from types import SimpleNamespace

from src.desktop.desktop_guard import DesktopGuard


class _Config:
    id = "box-1"
    visible = True


class _Box:
    def __init__(self):
        self.config = _Config()
        self.visible = False
        self.minimized = False
        self.raised = False
        self.fronted = False
        self.bottomed = False

    def isVisible(self):
        return self.visible

    def isMinimized(self):
        return self.minimized

    def show(self):
        self.visible = True

    def showNormal(self):
        self.minimized = False
        self.visible = True

    def raise_(self):
        self.raised = True

    def bring_to_front(self):
        self.fronted = True

    def send_to_desktop_layer(self):
        self.bottomed = True


class _Manager:
    def __init__(self):
        self.app_settings = {
            "z_order_mode": "smart",
            "show_boxes_on_show_desktop": True,
        }
        self.boxes = [_Box()]
        self.refresh_count = 0

    def _refresh_box_view_state(self, box):
        self.refresh_count += 1


def test_win_d_keeps_config_visible_boxes_above_desktop():
    manager = _Manager()
    guard = DesktopGuard(manager)
    guard.is_active = lambda: True

    guard._check_state()

    box = manager.boxes[0]
    assert box.visible is True
    assert box.raised is True
    assert box.fronted is True
    assert manager.refresh_count == 1


def test_leaving_desktop_returns_smart_box_to_desktop_layer():
    manager = _Manager()
    manager.boxes[0].visible = True
    guard = DesktopGuard(manager)
    guard._show_desktop_active = True
    guard.is_active = lambda: False
    guard._foreground_class_name = lambda: "Chrome_WidgetWin_1"

    guard._check_state()

    assert manager.boxes[0].bottomed is True


def test_win_d_restores_minimized_box():
    """Win+D 会把盒子最小化（isVisible 仍为 True），guard 必须 showNormal 兜底恢复。"""
    manager = _Manager()
    box = manager.boxes[0]
    box.visible = True
    box.minimized = True
    guard = DesktopGuard(manager)
    guard.is_active = lambda: True

    guard._check_state()

    assert box.minimized is False
    assert box.visible is True
    assert box.raised is True


def test_obsolete_hide_mode_is_removed_from_visible_guard():
    assert not hasattr(DesktopGuard, "_enter_mode")


def test_workerw_enum_callback_uses_pointer_sized_win32_types():
    source = Path("src/desktop/workerw.py").read_text(encoding="utf-8")

    assert "wintypes.HWND" in source
    assert "wintypes.LPARAM" in source
    assert "POINTER(ctypes.c_int)" not in source


def test_win_d_explicitly_shows_hidden_top_level_box_and_raises_without_focus(monkeypatch):
    manager = _Manager()
    box = manager.boxes[0]
    box.visible = True
    box.winId = lambda: 123
    calls = []
    user32 = SimpleNamespace(
        IsIconic=lambda _hwnd: 0,
        IsWindowVisible=lambda _hwnd: 0,
        ShowWindow=lambda hwnd, cmd: calls.append(("show", hwnd, cmd)),
        SetWindowPos=lambda *args: calls.append(("pos", args)),
    )
    from src.desktop import desktop_guard
    monkeypatch.setattr(
        desktop_guard.ctypes,
        "windll",
        SimpleNamespace(user32=user32),
    )
    guard = DesktopGuard(manager)
    guard.is_active = lambda: True

    guard._check_state()

    assert ("show", 123, desktop_guard.SW_SHOWNOACTIVATE) in calls
    pos = next(item for item in calls if item[0] == "pos")
    assert pos[1][1] == desktop_guard.HWND_TOPMOST
    assert pos[1][-1] == (
        desktop_guard.SWP_NOMOVE
        | desktop_guard.SWP_NOSIZE
        | desktop_guard.SWP_NOACTIVATE
    )


def test_win_d_rechecks_and_recovers_box_hidden_after_transition(monkeypatch):
    manager = _Manager()
    box = manager.boxes[0]
    box.visible = True
    box.winId = lambda: 123
    calls = []
    user32 = SimpleNamespace(
        IsIconic=lambda _hwnd: 0,
        IsWindowVisible=lambda _hwnd: 0,
        ShowWindow=lambda hwnd, cmd: calls.append(("show", hwnd, cmd)),
        SetWindowPos=lambda *args: calls.append(("pos", args)),
    )
    from src.desktop import desktop_guard
    monkeypatch.setattr(
        desktop_guard.ctypes,
        "windll",
        SimpleNamespace(user32=user32),
    )
    guard = DesktopGuard(manager)
    guard.is_active = lambda: True

    guard._check_state()
    guard._check_state()

    # 不变量：隐藏盒子被恢复显示（进入当拍即时恢复 + 后续周期复查）
    assert calls.count(("show", 123, desktop_guard.SW_SHOWNOACTIVATE)) >= 2
    assert box.raised is True
    assert box.fronted is True


# ---- 效果检测（v1.2.0 批 1）：SPI 失效时的可靠触发 ----

def _tick_all_visible(guard):
    """首轮：让 prev_visible_count 建立基线。"""
    guard._check_state()


def test_effect_detection_triggers_session_when_all_boxes_vanish(monkeypatch):
    manager = _Manager()
    manager.boxes.append(_Box())
    for box in manager.boxes:
        box.visible = True
    guard = DesktopGuard(manager)
    monkeypatch.setattr(guard, "is_active", lambda: False)
    monkeypatch.setattr(guard, "_foreground_class_name", lambda: "Progman")
    guard._prev_visible_count = len(manager.boxes)

    # 模拟 Win+D：单轮询周期内全部消失（Shell 批量行为）
    manager.boxes[0].visible = False
    manager.boxes[1].minimized = True
    guard._check_state()

    assert guard._show_desktop_active is True
    assert manager.boxes[0].visible is True   # watchdog 强制恢复
    assert manager.boxes[1].minimized is False


def test_partial_disappearance_does_not_trigger_session(monkeypatch):
    manager = _Manager()
    manager.boxes.append(_Box())
    for box in manager.boxes:
        box.visible = True
    guard = DesktopGuard(manager)
    monkeypatch.setattr(guard, "is_active", lambda: False)
    monkeypatch.setattr(guard, "_foreground_class_name", lambda: "Chrome_WidgetWin_1")
    guard._prev_visible_count = len(manager.boxes)

    manager.boxes[0].visible = False   # 仅一盒消失（用户手动收起）
    guard._check_state()

    assert guard._show_desktop_active is False


def test_session_exits_when_foreground_returns_to_normal_app(monkeypatch):
    manager = _Manager()
    manager.boxes[0].visible = True
    guard = DesktopGuard(manager)
    monkeypatch.setattr(guard, "is_active", lambda: False)
    monkeypatch.setattr(guard, "_foreground_class_name", lambda: "Chrome_WidgetWin_1")
    guard._prev_visible_count = 1

    # 效果触发：全部盒子消失进入会话，watchdog 当拍恢复
    manager.boxes[0].visible = False
    guard._check_state()
    assert guard._show_desktop_active is True
    assert manager.boxes[0].visible is True

    # 用户回到浏览器：前台普通窗口、盒子已可见 → 退出并恢复 smart 置底
    guard._check_state()

    assert guard._show_desktop_active is False
    assert manager.boxes[0].bottomed is True


def test_session_held_while_desktop_in_foreground(monkeypatch):
    manager = _Manager()
    manager.boxes[0].visible = True
    guard = DesktopGuard(manager)
    monkeypatch.setattr(guard, "is_active", lambda: False)
    monkeypatch.setattr(guard, "_foreground_class_name", lambda: "Progman")
    guard._prev_visible_count = 1

    manager.boxes[0].visible = False
    guard._check_state()
    guard._check_state()

    assert guard._show_desktop_active is True


def test_disabled_setting_never_enters_session(monkeypatch):
    manager = _Manager()
    manager.app_settings["show_boxes_on_show_desktop"] = False
    manager.boxes[0].visible = True
    guard = DesktopGuard(manager)
    monkeypatch.setattr(guard, "is_active", lambda: False)
    guard._prev_visible_count = 1

    manager.boxes[0].visible = False   # 全部消失
    guard._check_state()

    assert guard._show_desktop_active is False
    assert manager.boxes[0].fronted is False


def test_spi_signal_still_triggers_session(monkeypatch):
    manager = _Manager()
    manager.boxes[0].visible = True
    guard = DesktopGuard(manager)
    monkeypatch.setattr(guard, "is_active", lambda: True)
    monkeypatch.setattr(guard, "_foreground_class_name", lambda: "Chrome_WidgetWin_1")
    guard._prev_visible_count = 1

    guard._check_state()

    assert guard._show_desktop_active is True


# ---- 批 2：covered（可见但被桌面覆盖）判据 ----

def test_covered_boxes_count_as_gone_and_trigger_session(monkeypatch):
    """盒子被 Progman 覆盖（命中测试根≠盒子）→ 计入消失，效果触发成立。"""
    manager = _Manager()
    manager.boxes[0].visible = True
    guard = DesktopGuard(manager)
    monkeypatch.setattr(guard, "is_active", lambda: False)
    monkeypatch.setattr(guard, "_box_covered", lambda box: True)
    guard._prev_visible_count = 1

    guard._check_state()

    assert guard._show_desktop_active is True
    assert manager.boxes[0].fronted is True   # 当拍恢复（TOPMOST）


def test_uncovered_box_still_counts_visible(monkeypatch):
    """命中根=盒子自身 → 不判 covered，不触发。"""
    manager = _Manager()
    manager.boxes[0].visible = True
    guard = DesktopGuard(manager)
    monkeypatch.setattr(guard, "is_active", lambda: False)
    monkeypatch.setattr(guard, "_box_covered", lambda box: False)
    guard._prev_visible_count = 1

    guard._check_state()

    assert guard._show_desktop_active is False


def test_session_reapplies_topmost_to_covered_boxes(monkeypatch):
    """会话保持期每 tick 对 covered 盒子重打 TOPMOST（跟随 Shell 抬升）。"""
    from src.desktop import desktop_guard as dg
    calls = []
    user32 = SimpleNamespace(
        IsIconic=lambda _h: 0,
        IsWindowVisible=lambda _h: 1,
        ShowWindow=lambda h, c: calls.append(("show", c)),
        SetWindowPos=lambda h, after, *a: calls.append(("pos", after)),
        WindowFromPoint=lambda pt: 999,
        GetAncestor=lambda h, f: 999,
        GetClassNameW=lambda h, buf, m: (setattr(buf, "value", "progman"), 7)[1],
        GetWindowRect=lambda h, ref: (
            setattr(ref._obj, "left", 100),
            setattr(ref._obj, "top", 100),
            setattr(ref._obj, "right", 380),
            setattr(ref._obj, "bottom", 460),
            1)[4],
    )
    monkeypatch.setattr(dg.ctypes, "windll", SimpleNamespace(user32=user32))
    manager = _Manager()
    manager.boxes[0].visible = True
    manager.boxes[0].winId = lambda: 123
    guard = DesktopGuard(manager)
    monkeypatch.setattr(guard, "is_active", lambda: False)
    monkeypatch.setattr(guard, "_foreground_class_name", lambda: "Progman")
    guard._show_desktop_active = True   # 已在会话中

    guard._check_state()

    assert calls.count(("pos", dg.HWND_TOPMOST)) >= 1
    assert guard._show_desktop_active is True
