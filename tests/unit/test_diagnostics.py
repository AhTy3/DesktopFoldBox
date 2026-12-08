"""一键诊断信息收集（脱敏）：不含文件名与路径内容。"""
from types import SimpleNamespace

from src.utils import diagnostics


def _fake_user32(iconic=0, visible=1, classes=None, rect=(0, 0, 280, 360),
                 hit_root=None):
    """classes: {hwnd: 类名}；rect: (x,y,w,h)；hit_root: 命中测试根窗口。"""
    classes = classes or {}

    def get_class_name(hwnd, buf, _max):
        buf.value = classes.get(hwnd, "NormalClass")
        return len(buf.value)

    def get_window_rect(hwnd, rect_ref):
        x, y, w, h = rect
        r = rect_ref._obj
        r.left, r.top, r.right, r.bottom = x, y, x + w, y + h
        return 1

    return SimpleNamespace(
        IsIconic=lambda _hwnd: iconic,
        IsWindowVisible=lambda _hwnd: visible,
        GetForegroundWindow=lambda: 0,
        GetClassNameW=get_class_name,
        GetWindowRect=get_window_rect,
        WindowFromPoint=lambda pt: hit_root or 0,
        GetAncestor=lambda hwnd, flag: hit_root or 0,
    )


class _Box:
    def __init__(self, name):
        self.config = SimpleNamespace(name=name, visible=True)
        self._z_order_mode = "smart"
        self.winId = lambda: 4321

    def isVisible(self):
        return True


def test_collect_contains_window_guard_screen_state_and_no_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "_app_log_path",
                        lambda: tmp_path / "app.log")
    monkeypatch.setattr(diagnostics, "_platform_line", lambda: "Windows 11 24H1")
    manager = SimpleNamespace(
        boxes=[_Box("软件工具")],
        app_settings={"show_boxes_on_show_desktop": True},
        _desktop_guard=SimpleNamespace(_show_desktop_active=False),
    )

    text = diagnostics.collect_diagnostics(
        manager, user32=_fake_user32(iconic=0, visible=1))

    assert "DesktopFoldBox" in text
    assert "Windows 11 24H1" in text
    assert "软件工具" in text
    assert "win32_visible=True" in text
    assert "iconic=False" in text
    assert "show_desktop_active=False" in text
    # 脱敏：不含存储路径与盒子目录内容
    assert "D:\\" not in text
    assert "桌面折叠盒" not in text


def test_recent_errors_read_from_tail_with_limit(tmp_path, monkeypatch):
    log = tmp_path / "app.log"
    lines = [f"2026-09-13 0{i}:00:00 [ERROR] [run=x] m: boom{i}" for i in range(5)]
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    monkeypatch.setattr(diagnostics, "_app_log_path", lambda: log)

    errors = diagnostics._recent_errors(max_lines=3)

    assert len(errors) == 3
    assert all("boom" in e for e in errors)
    assert "boom4" in errors[-1]  # 取的是最近的


def test_missing_log_and_no_user32_degrade_gracefully(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "_app_log_path", lambda: tmp_path / "none.log")
    manager = SimpleNamespace(boxes=[], app_settings={},
                              _desktop_guard=SimpleNamespace(_show_desktop_active=False))

    text = diagnostics.collect_diagnostics(manager, user32=None)

    assert "DesktopFoldBox" in text
    assert "(none)" in text


def test_covered_by_desktop_reported_when_shell_above_box(tmp_path, monkeypatch):
    """盒子中心命中测试的根窗口非盒子本身 → covered_by=该窗口类名。"""
    monkeypatch.setattr(diagnostics, "_app_log_path", lambda: tmp_path / "app.log")
    monkeypatch.setattr(diagnostics, "_dwm_cloaked", lambda _hwnd: None)
    manager = SimpleNamespace(
        boxes=[_Box("软件工具")],
        app_settings={},
        _desktop_guard=SimpleNamespace(_show_desktop_active=False),
    )
    u32 = _fake_user32(
        rect=(100, 100, 380, 460),
        hit_root=555,
        classes={4321: "Qt5QWindowIcon", 555: "WorkerW"},
    )

    text = diagnostics.collect_diagnostics(manager, user32=u32)

    assert "covered_by=workerw" in text


def test_not_covered_when_hit_root_is_the_box_itself(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "_app_log_path", lambda: tmp_path / "app.log")
    monkeypatch.setattr(diagnostics, "_dwm_cloaked", lambda _hwnd: False)
    manager = SimpleNamespace(
        boxes=[_Box("软件工具")],
        app_settings={},
        _desktop_guard=SimpleNamespace(_show_desktop_active=False),
    )
    u32 = _fake_user32(
        rect=(100, 100, 380, 460),
        hit_root=4321,
        classes={4321: "Qt5QWindowIcon"},
    )

    text = diagnostics.collect_diagnostics(manager, user32=u32)

    assert "covered_by=self" in text
    assert "cloak=False" in text
    assert "rect=100,100,380x460" in text
