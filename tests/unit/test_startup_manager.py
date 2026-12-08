from src.ui.startup_manager import StartupManager


class _Manager:
    def __init__(self):
        self.app_settings = {
            "startup_layout_mode": "first_run_only",
            "startup_unify_view_state": False,
        }
        self._is_first_run = False
        self.boxes = []
        self.clamp_calls = 0
        self.arrange_calls = 0
        self.apply_calls = 0

    def _clamp_boxes_in_screen(self):
        self.clamp_calls += 1

    def _detect_visible_overlap(self):
        raise AssertionError("普通启动不应检测重叠并覆盖用户布局")

    def _arrange_grid(self, boxes):
        self.arrange_calls += 1

    def apply_global_settings(self):
        self.apply_calls += 1


class _Config:
    visible = True
    view_state = "capsule"
    display_mode = "box"


class _Box:
    def __init__(self):
        self.config = _Config()
        self._display_mode = "box"
        self.view_calls = []
        self.display_calls = []

    def set_view_state(self, state):
        self.view_calls.append(state)

    def set_display_mode(self, mode):
        self.display_calls.append(mode)

    def isVisible(self):
        return self.config.visible


def test_normal_startup_preserves_user_layout():
    manager = _Manager()

    StartupManager(manager).apply_startup_layout()

    assert manager.clamp_calls == 1
    assert manager.arrange_calls == 0
    assert manager.apply_calls == 1


def test_legacy_clean_mode_preserves_layout_on_subsequent_startup():
    manager = _Manager()
    manager.app_settings['startup_layout_mode'] = 'clean'

    StartupManager(manager).apply_startup_layout()

    assert manager.clamp_calls == 1
    assert manager.arrange_calls == 0


def test_startup_preserves_saved_view_state_even_with_legacy_global_flag():
    manager = _Manager()
    manager.app_settings["startup_unify_view_state"] = True
    manager.app_settings["default_view_state"] = "panel"
    box = _Box()
    manager.boxes = [box]

    StartupManager(manager).apply_startup_layout()

    assert box.config.view_state == "capsule"
    assert box.view_calls == []
    assert box.display_calls == []


def test_startup_show_does_not_unhide_boxes_disabled_in_config():
    manager = _Manager()
    visible = _Box()
    hidden = _Box()
    hidden.config = type(
        "HiddenConfig",
        (),
        {"visible": False, "view_state": "panel", "display_mode": "box"},
    )()
    manager.boxes = [visible, hidden]
    manager.app_settings.update({
        "z_order_mode": "desktop",
        "startup_temp_show": False,
    })
    calls = []
    manager.show_all_boxes = lambda include_hidden=True: calls.append(include_hidden)

    StartupManager(manager).show_startup_boxes()

    assert calls == [False]
    assert hidden.config.visible is False


def test_startup_show_reports_visible_box_count():
    manager = _Manager()
    manager.boxes = [_Box()]
    manager.app_settings["z_order_mode"] = "desktop"
    manager.show_all_boxes = lambda include_hidden=True: None
    feedback = []
    manager._show_status_feedback = lambda message, level="success": feedback.append((message, level))

    StartupManager(manager).show_startup_boxes()

    assert feedback == []


def test_startup_show_is_silent_and_does_not_raise_boxes():
    manager = _Manager()
    manager.boxes = [_Box()]
    manager.app_settings["z_order_mode"] = "smart"
    calls = []
    box = manager.boxes[0]
    box.raise_ = lambda: calls.append("raise")
    box.bring_to_front = lambda: calls.append("front")
    manager.return_boxes_to_desktop_layer = lambda: calls.append("rebelow")
    manager.show_all_boxes = lambda include_hidden=True: calls.append(("show", include_hidden))

    StartupManager(manager).show_startup_boxes()

    assert calls == [("show", False)]


def test_startup_reveal_logs_final_visibility_summary(monkeypatch, caplog):
    manager = _Manager()
    manager.boxes = [_Box()]
    startup = StartupManager(manager)
    monkeypatch.setattr(startup, "apply_startup_layout", lambda: None)
    monkeypatch.setattr(startup, "show_startup_boxes", lambda: None)

    with caplog.at_level("INFO"):
        startup.startup_reveal()

    completion = next(
        record.message for record in caplog.records
        if "startup_reveal: 完成" in record.message
    )
    assert "total=1 visible=1" in completion
    assert "layout_ms=" in completion
    assert "show_ms=" in completion
    assert "elapsed_ms=" in completion
