"""desktop_widget Z 序模式弃用一致性（BUG-020 止损后的遗留清理）。

背景：`z_order_mode="desktop_widget"` 已弃用，UI 只提供 smart/desktop/floating，
但扫描器仍在两处把 desktop_widget 当作默认值，并读取已改名的属性，
导致默认路径误入弃用分支、诊断日志永远报错。

这些测试钉住三件事：
1. 未配置 z_order_mode 时必须落到 smart，不得进入弃用分支；
2. 弃用分支的挂载状态日志必须读真实属性名（_workerw_mounted/_workerw_hwnd）；
3. 已删除的 attach_to_desktop_worker 调用不得复活。
"""

import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

from src.ui.box_visibility_manager import BoxVisibilityManager

REPO_ROOT = Path(__file__).resolve().parents[2]


def _app():
    return QApplication.instance() or QApplication([])


class _Box(QObject):
    """最小盒子替身：只暴露 apply_z_order_mode 会碰到的成员。"""

    def __init__(self, mounted: bool = False, hwnd: int = 0):
        super().__init__()
        self.config = SimpleNamespace(id="box-1", visible=True)
        self._workerw_mounted = mounted
        self._workerw_hwnd = hwnd
        self.shown = 0
        self.modes = []

    def set_z_order_mode(self, mode):
        self.modes.append(mode)

    def show(self):
        self.shown += 1

    def winId(self):
        return 4321


class _Manager:
    def __init__(self, settings, boxes):
        self.app_settings = settings
        self.boxes = boxes
        self.refreshed = []

    def _refresh_box_view_state(self, box):
        self.refreshed.append(box)


def test_apply_z_order_mode_defaults_to_smart_when_unset(caplog):
    """未配置 z_order_mode 时不得进入 desktop_widget 弃用分支。"""
    _app()
    mgr = _Manager({}, [_Box()])

    with caplog.at_level("INFO"):
        BoxVisibilityManager(mgr).apply_z_order_mode()

    assert "desktop_widget" not in caplog.text, (
        "未配置 z_order_mode 却进入了 desktop_widget 弃用分支，"
        "默认值应与 DEFAULT_SETTINGS 一致为 smart"
    )


def test_apply_z_order_mode_logs_real_mount_state(monkeypatch, caplog):
    """弃用分支的挂载状态日志必须读真实属性，不能恒报未挂载。"""
    _app()
    monkeypatch.setattr("src.desktop.workerw.find_workerw", lambda: 4242)
    box = _Box(mounted=True, hwnd=999)
    mgr = _Manager({"z_order_mode": "desktop_widget"}, [box])

    with caplog.at_level("INFO"):
        BoxVisibilityManager(mgr).apply_z_order_mode()

    assert "attached=True" in caplog.text, (
        "盒子已挂载 WorkerW，日志却报未挂载：属性名可能仍是 _desktop_worker_attached"
    )
    assert "workerw=999" in caplog.text, (
        "WorkerW 句柄丢失：属性名可能仍是 _desktop_worker_hwnd"
    )


def test_desktop_guard_does_not_call_removed_worker_attach_api():
    """attach_to_desktop_worker 已被门禁禁止存在于 FoldBox，调用它永远是死分支。"""
    source = (REPO_ROOT / "src" / "desktop" / "desktop_guard.py").read_text(encoding="utf-8")
    assert "attach_to_desktop_worker" not in source, (
        "desktop_guard 仍在探测已被移除的 attach_to_desktop_worker，"
        "该分支永远为假，应改为直接走 send_to_desktop_layer"
    )


def test_z_order_mode_menu_never_offers_desktop_widget():
    """弃用模式不得出现在任何设置入口，否则用户能把配置写回弃用值。"""
    for rel in ("src/ui/settings_dialog.py", "src/ui/tray_manager.py"):
        source = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "desktop_widget" not in source, f"{rel} 仍在向用户提供已弃用的 desktop_widget 模式"
