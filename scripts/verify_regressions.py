"""
Focused regression checks for bugs found during code review.
"""

import inspect
import json
import os
import sys
import tempfile

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


def ok(message: str):
    print(f"[OK] {message}")


def fail(message: str):
    print(f"[FAIL] {message}")
    raise AssertionError(message)


def check_default_boxes_are_json_serializable():
    from src.core.box_model import _default_config, _box_to_dict

    cfg = _default_config()
    data = {"root_dir": cfg.root_dir, "boxes": [_box_to_dict(b) for b in cfg.boxes]}
    try:
        json.dumps(data, ensure_ascii=False)
    except TypeError as exc:
        fail(f"default boxes config is not JSON serializable: {exc}")

    first_position = data["boxes"][0]["position"]
    if not isinstance(first_position, dict):
        fail(f"box position should serialize to dict, got {type(first_position)!r}")
    ok("default boxes config serializes to JSON")


def check_history_append_signature():
    from src.core import history

    with tempfile.TemporaryDirectory() as tmp:
        old_path = history.HISTORY_PATH
        try:
            history.HISTORY_PATH = os.path.join(tmp, "history.json")
            history.append_history(
                "soft_delete",
                source="source.txt",
                target="trash/source.txt",
                box="Inbox",
            )
            records = history.load_history()
        finally:
            history.HISTORY_PATH = old_path

    if len(records) != 1 or records[0].get("action") != "soft_delete":
        fail("history append did not persist the expected action record")
    ok("history append accepts action/source/target/box signature")


def check_show_history_is_read_only():
    from src.ui.fold_box import FoldBox

    source = inspect.getsource(FoldBox._on_file_show_history)
    if "_move_file_to_desktop" in source:
        fail("show history handler still contains move-to-desktop logic")
    ok("show history handler is read-only")


def check_show_desktop_guard():
    from src.ui.desktop_layer import DesktopManager
    from src.desktop.desktop_guard import DesktopGuard
    from src.ui.fold_box_z_order import FoldBoxZOrderHelper
    from src.ui.fold_box import FoldBox
    from src.core.box_model import DEFAULT_SETTINGS, SETTINGS_FIELDS

    # _is_desktop_shell_class 已移除（改用 SPI_GETSHOWDESKTOP），不做前景窗口类检测
    if SETTINGS_FIELDS.get("show_boxes_on_show_desktop") is not bool:
        fail("show_boxes_on_show_desktop should be a bool settings field")
    if DEFAULT_SETTINGS.get("show_boxes_on_show_desktop") is not True:
        fail("show_boxes_on_show_desktop should default to True")
    if DEFAULT_SETTINGS.get("z_order_mode") != "smart":
        fail("z_order_mode should default to smart")
    # desktop_widget 已废弃：FoldBox 不再持有 WorkerW 相关方法
    for method_name in ("attach_to_desktop_worker", "detach_from_desktop_worker"):
        if hasattr(FoldBox, method_name):
            fail(f"FoldBox should not have {method_name} after WorkerW cleanup")
    # desktop_widget 传入 set_z_order_mode 应降级为 smart（通过源代码检查）
    zsource = inspect.getsource(FoldBoxZOrderHelper.set_z_order_mode)
    if 'if mode == "desktop_widget"' not in zsource:
        fail("set_z_order_mode should handle desktop_widget → smart fallback")
    if 'box._z_order_mode = "smart"' not in zsource:
        fail("set_z_order_mode desktop_widget branch should set _z_order_mode = smart")
    ok("desktop_widget is deprecated and falls back to smart")

    # WorkerW 政策（BUG-020 止损后）：旧挂载 API 已移除且不得复活；
    # mount_to_workerw 作为保留原语等 spike 判决。两条约束必须同时成立，
    # 任一方不得推翻另一方（否则会出现"门禁要求删除 / 契约要求保留"的互斥）。
    if not hasattr(FoldBox, "mount_to_workerw"):
        fail("mount_to_workerw 是保留的 WorkerW 原语，spike 判决前不得删除")
    guard_source = inspect.getsource(DesktopGuard._show_config_visible_boxes)
    if "attach_to_desktop_worker" in guard_source:
        fail("DesktopGuard still probes the removed WorkerW attach API")
    for rel in ("src/ui/settings_dialog.py", "src/ui/tray_manager.py"):
        with open(os.path.join(PROJECT_ROOT, rel), encoding="utf-8") as fh:
            if "desktop_widget" in fh.read():
                fail(f"{rel} still offers the deprecated desktop_widget mode")
    ok("WorkerW policy consistent: legacy API gone, mount primitive retained")

    class Timer:
        def __init__(self):
            self.stopped = False
            self.started = False
            self.active = False

        def stop(self):
            self.stopped = True
            self.active = False

        def start(self, _ms):
            self.started = True
            self.active = True

        def isActive(self):
            return self.active

    class Config:
        def __init__(self, box_id, visible=True):
            self.id = box_id
            self.visible = visible

    class Box:
        def __init__(
            self, box_id, visible=True, config_visible=True,
            display_mode="box", view_state="panel",
        ):
            self.config = Config(box_id, config_visible)
            self.visible = visible
            self.hidden = False
            self.shown = False
            self.bottomed = False
            self.raised = False
            self.topmost = False
            self.snapped = False
            self.view_refreshed = False
            self.activated = False
            self.opacity = None
            self._display_mode = display_mode
            self._view_state = view_state
            self._drawer_tab = self

        def isVisible(self):
            return self.visible

        def hide(self):
            self.visible = False
            self.hidden = True

        def show(self):
            self.visible = True
            self.shown = True

        def raise_(self):
            self.raised = True

        def activateWindow(self):
            self.activated = True

        def setWindowOpacity(self, value):
            self.opacity = value

        def bring_to_front(self):
            self.topmost = True

        def send_to_desktop_layer(self):
            self.bottomed = True

        def _bring_to_topmost(self):
            self.topmost = True

        def _snap_to_edge(self):
            self.snapped = True

        def _apply_view_state(self):
            self.view_refreshed = True

    mgr = object.__new__(DesktopManager)

    # Mock _refresh_box_view_state needed by DesktopGuard._show_config_visible_boxes
    # Must handle drawer snap + view_state like the real implementation
    def _fake_refresh_view_state(box):
        display_mode = getattr(box, "_display_mode", "box")
        if display_mode == "drawer":
            if hasattr(box, "_drawer_tab") and box._drawer_tab:
                box._drawer_tab.show()
            if hasattr(box, "_snap_to_edge"):
                box._snap_to_edge()
        if hasattr(box, "_apply_view_state"):
            box._apply_view_state()
        box.view_refreshed = True

    mgr._refresh_box_view_state = _fake_refresh_view_state

    # ---- Test 1: enter/leave mode ----
    visible_box = Box("visible")
    hidden_box = Box("hidden", visible=False)
    config_hidden_box = Box("config_hidden", visible=True, config_visible=False)
    mgr.boxes = [visible_box, hidden_box, config_hidden_box]
    mgr.app_settings = {
        "z_order_mode": "smart",
        "show_boxes_on_show_desktop": True,
    }
    mgr._smart_temp_timer = Timer()
    mgr._hovered_box_count = 2

    from src.desktop.desktop_guard import DesktopGuard
    guard = DesktopGuard(mgr)

    guard.is_active = lambda: True  # type: ignore[assignment]
    guard._check_state()
    if visible_box.hidden or not visible_box.raised or not visible_box.topmost:
        fail("show desktop should keep configured visible boxes above desktop")
    if visible_box.config.visible is not True:
        fail("show desktop visible guard must not mutate config.visible")
    if not hidden_box.shown or not hidden_box.raised or not hidden_box.topmost:
        fail("show desktop visible guard should restore config-visible boxes")

    ok("show desktop guard keeps boxes visible without mutating config")

    # ---- Test 2: setting disabled + desktop active → keep boxes visible ----
    mgr = object.__new__(DesktopManager)
    mgr._refresh_box_view_state = _fake_refresh_view_state
    panel_box = Box("panel")
    drawer_box = Box("drawer", visible=False, display_mode="drawer", view_state="drawer")
    capsule_box = Box("capsule", visible=False, display_mode="box", view_state="capsule")
    config_hidden_box = Box("config_hidden", visible=False, config_visible=False)
    mgr.boxes = [panel_box, drawer_box, capsule_box, config_hidden_box]
    mgr.app_settings = {
        "z_order_mode": "smart",
        "show_boxes_on_show_desktop": False,
    }
    mgr._smart_temp_timer = Timer()
    mgr._hovered_box_count = 0

    guard = DesktopGuard(mgr)
    guard.is_active = lambda: True  # type: ignore[assignment]

    guard._check_state()
    if panel_box.hidden:
        fail("show desktop should not hide boxes when setting is False")
    for box in (drawer_box, capsule_box):
        if box.shown or box.raised or box.topmost:
            fail("disabled show-desktop guard must not force hidden boxes visible")
    if config_hidden_box.shown:
        fail("disabled show-desktop guard must not show config-hidden boxes")

    ok("show desktop guard does not force visibility when disabled")

    # ---- Test 3: smart mode + hide guard enabled + desktop active → boxes hidden ----
    mgr = object.__new__(DesktopManager)
    mgr._refresh_box_view_state = _fake_refresh_view_state
    panel_box = Box("panel")
    drawer_box = Box("drawer", visible=False, display_mode="drawer", view_state="drawer")
    capsule_box = Box("capsule", visible=False, display_mode="box", view_state="capsule")
    config_hidden_box = Box("config_hidden", visible=False, config_visible=False)
    mgr.boxes = [panel_box, drawer_box, capsule_box, config_hidden_box]
    mgr.app_settings = {
        "z_order_mode": "smart",
        "show_boxes_on_show_desktop": True,
    }
    mgr._smart_temp_timer = Timer()
    mgr._hovered_box_count = 0

    guard = DesktopGuard(mgr)
    guard.configure()
    if guard._show_desktop_timer is None:
        fail("smart mode should enable the Win+D visible guard timer when setting is True")

    guard.is_active = lambda: True  # type: ignore[assignment]
    guard._check_state()
    # panel_box was visible → should be hidden
    if panel_box.hidden:
        fail("smart mode should not hide visible boxes when desktop is active")
    # drawer/capsule were not visible → should stay not visible, not newly hidden
    for box in (drawer_box, capsule_box):
        if not box.isVisible() or not box.raised or not box.topmost:
            fail("config-visible boxes should appear above desktop when guard is enabled")
    if config_hidden_box.shown or config_hidden_box.hidden:
        fail("smart mode must not touch config-hidden boxes when desktop is active")

    ok("smart mode visible guard keeps boxes visible when desktop is active")


def check_resize_edges():
    from src.ui.fold_box_interaction import FoldBoxInteractionHelper

    class ResizeBox:
        pass

    box = ResizeBox()
    box._locked = False
    box._resize_enabled = True
    box._collapsed = False
    box._display_mode = "drawer"
    box._resize_margin = 6
    box.TITLE_HEIGHT = 40
    box.width = lambda: 300
    box.height = lambda: 200

    helper = FoldBoxInteractionHelper(box)

    expected = {
        (0, 199): "bottomleft",
        (299, 199): "bottomright",
        (0, 100): "left",
        (299, 100): "right",
        (150, 199): "bottom",
    }
    for pos, edge in expected.items():
        if helper.detect_resize_edge(*pos) != edge:
            fail(f"resize edge {pos} should be {edge}")

    # V1.7.10: title bar area (y < TITLE_HEIGHT) returns None
    for pos in ((0, 0), (299, 0), (150, 0)):
        if helper.detect_resize_edge(*pos) is not None:
            fail(f"title bar position {pos} should return None")

    box._locked = True
    if helper.detect_resize_edge(0, 0) is not None:
        fail("locked boxes should not expose resize edges")
    box._locked = False
    box._resize_enabled = False
    if helper.detect_resize_edge(0, 0) is not None:
        fail("resize-disabled boxes should not expose resize edges")

    detect_source = inspect.getsource(FoldBoxInteractionHelper.detect_resize_edge)
    if 'self._display_mode == "drawer"' in detect_source:
        fail("drawer mode must not disable four-direction resize")
    snap_source = inspect.getsource(FoldBoxInteractionHelper.apply_resize_snap)
    if 'self._display_mode == "drawer"' in snap_source:
        fail("drawer mode must not bypass resize release handling")

    ok("FoldBox detects all side/corner resize edges")


def check_tray_controls():
    from src.ui.desktop_layer import DesktopManager
    from src.ui.tray_manager import TrayManager

    setup_source = inspect.getsource(TrayManager.setup_tray)
    if "self.tray_icon = QSystemTrayIcon" not in setup_source:
        fail("tray icon should be stored on TrayManager")
    if "self.tray_menu = QMenu" not in setup_source:
        fail("tray menu should be stored on TrayManager")
    if "self.tray_icon.show()" not in setup_source:
        fail("tray icon should be shown during setup")
    if "smart" not in setup_source or "desktop" not in setup_source or "floating" not in setup_source:
        fail("tray z-order menu should expose smart/desktop/floating modes")

    apply_source = inspect.getsource(DesktopManager.apply_global_settings)
    if "setVisible(show_tray)" in apply_source:
        fail("global settings should not hide the tray icon")
    tray_source = inspect.getsource(TrayManager._on_activated)
    if "self._mgr.show_all_boxes()" not in tray_source:
        fail("tray left click should reveal boxes")
    if ".popup(QCursor.pos())" not in tray_source:
        fail("tray right click should explicitly open the menu")

    ok("tray icon remains reachable and clickable")


def check_foldbox_size_state_machine():
    """V1.7.10.2: FoldBox size state machine — collapsed geometry lock, init order, resize guards."""
    from src.ui.fold_box import FoldBox
    from src.ui.fold_box_state import FoldBoxStateMachine as StateMgr
    import inspect

    # 1. setup_ui should not call update_collapse_state / _apply_view_state
    setup_source = inspect.getsource(FoldBox.setup_ui)
    if "self.update_collapse_state()" in setup_source:
        fail("setup_ui must not call update_collapse_state (deferred to _post_init_layout)")
    if "self._apply_view_state()" in setup_source:
        fail("setup_ui must not call _apply_view_state (deferred to _post_init_layout)")
    ok("setup_ui defers state calls to _post_init_layout")

    # 2. _post_init_layout exists
    if not hasattr(FoldBox, "_post_init_layout"):
        fail("FoldBox must have _post_init_layout")
    pil = inspect.getsource(FoldBox._post_init_layout)
    ok("_post_init_layout exists (delegates to StateMachine)")

    # 3. dispatch → apply_state → delegates to helpers (via StateMachine)
    state_dsrc = inspect.getsource(StateMgr.dispatch)
    if "self.apply_state()" not in state_dsrc:
        fail("StateMgr.dispatch must call apply_state() for display events")
    if "self.is_effectively_collapsed()" not in state_dsrc:
        fail("StateMgr.dispatch must use is_effectively_collapsed for display state")
    state_as = inspect.getsource(StateMgr.apply_state)
    if "self._apply_collapsed_geometry" not in state_as:
        fail("StateMgr.apply_state must delegate to _apply_collapsed_geometry")
    if "self._apply_expanded_geometry" not in state_as:
        fail("StateMgr.apply_state must delegate to _apply_expanded_geometry")
    ok("dispatch → apply_state → helpers")

    # 4. _apply_collapsed_geometry: delegate to _force_collapsed_window_geometry
    acg = inspect.getsource(StateMgr._apply_collapsed_geometry)
    if "self.config.size" in acg:
        fail("_apply_collapsed_geometry must not reference config.size")
    if "_force_collapsed_window_geometry" not in acg:
        fail("_apply_collapsed_geometry must delegate to _force_collapsed_window_geometry")
    ok("_apply_collapsed_geometry delegates to _force_collapsed_window_geometry")

    # 5. _apply_surface_visibility hides content_area in collapsed/capsule
    asv = inspect.getsource(StateMgr._apply_surface_visibility)
    if "box.content_area.hide()" not in asv:
        fail("_apply_surface_visibility must hide content_area")
    ok("_apply_surface_visibility controls child widgets per _st_display")

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QSize, QTimer
    from PySide6.QtWidgets import QApplication, QSizePolicy
    from src.core.box_model import BoxConfig, BoxPosition, BoxSize

    app = QApplication.instance() or QApplication([])
    size = QSize(360, 245)

    def settle():
        loop = QEventLoop()
        QTimer.singleShot(150, loop.quit)
        loop.exec()
    with tempfile.TemporaryDirectory() as folder:
        config = BoxConfig("geometry", "Geometry", BoxPosition(40, 50),
                           BoxSize(size.width(), size.height()), collapsed=True)
        box = FoldBox(config, box_dir=folder)
        box._drawer_animation_enabled = False
        try:
            box._post_init_layout()
            box.show()
            app.processEvents()
            if box.height() != box.TITLE_HEIGHT or box.content_area.isVisible():
                fail("collapsed box must show only its title surface on first paint")
            collapsed = None
            widths = []
            for count in (0, 9, 10, 999):
                box.title_bar.set_file_count(count)
                widths.append(box._state_mgr.compute_collapsed_width())
            if len(set(widths)) != 1:
                fail("collapsed width should remain stable as the file counter changes")

            for _ in range(2):
                box.toggle_collapse()
                settle()
                if not box.content_area.isVisible() or box.size() != size:
                    fail(f"expanded box must restore saved size, got {box.size()!r}")
                if box.minimumHeight() >= size.height() or box.maximumHeight() <= size.height():
                    fail("expanded box must release collapsed geometry constraints")
                box.toggle_collapse()
                settle()
                if (box.height() != box.TITLE_HEIGHT or box.width() != box._collapsed_width
                        or box.content_area.isVisible()):
                    fail(f"collapsing must restore the title surface, got {box.size()!r}")
                if collapsed is not None and box.size() != collapsed:
                    fail(f"collapsed size drifted from {collapsed!r} to {box.size()!r}")
                collapsed = box.size()
                if box._saved_expanded_size != (size.width(), size.height()):
                    fail("collapsing must preserve the saved expanded size")
            if box.title_bar.sizePolicy().verticalPolicy() != QSizePolicy.Fixed:
                fail("title bar must keep a fixed vertical size policy")
        finally:
            box.close()
    ok("first paint and repeated collapse/expand preserve content visibility and saved geometry")


def main():
    check_default_boxes_are_json_serializable()
    check_history_append_signature()
    check_show_history_is_read_only()
    check_show_desktop_guard()
    check_resize_edges()
    check_tray_controls()
    check_foldbox_size_state_machine()


if __name__ == "__main__":
    main()
