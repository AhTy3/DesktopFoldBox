from src.core.animation_guard import AnimationGuard
from src.ui.fold_box_drawer import FoldBoxDrawerHelper
from src.ui.fold_box_state import FoldBoxStateMachine


class _Signal:
    def __init__(self):
        self.values = []

    def emit(self, *args):
        self.values.append(args)


class _Config:
    id = "box-1"


class _DrawerHelper:
    def __init__(self, running=False):
        self.running = running

    def is_animation_running(self):
        return self.running

    def update_drawer_tab(self):
        pass


class _Box:
    def __init__(self, collapsed=True, animation_running=False):
        self.config = _Config()
        self._collapsed = collapsed
        self._pinned = False
        self._hovered = False
        self._dragging = False
        self._display_mode = "box"
        self._view_state = "panel"
        self._anim_guard = AnimationGuard()
        self._drawer_helper = _DrawerHelper(animation_running)
        self.state_changed = _Signal()
        self._st_display = "expanded"
        self._st_interaction = "idle"
        self._st_drawer = "expanded" if not collapsed else "collapsed"


def _make_state_machine(collapsed=True, animation_running=False):
    box = _Box(collapsed, animation_running)
    state = FoldBoxStateMachine(box)
    events = []
    state.dispatch = lambda event, payload=None: events.append(event)

    def _lock(duration=None):
        token = box._anim_guard.acquire()
        state._active_animation_token = token
        return token

    state._lock_temporarily = _lock
    return box, state, events


def test_motion_profile_uses_faster_collapse_and_longer_drawer_expand():
    assert FoldBoxDrawerHelper.motion_duration(expanding=False) == 160
    assert FoldBoxDrawerHelper.motion_duration(expanding=True) == 220
    assert FoldBoxDrawerHelper.motion_duration(expanding=True, drawer=True) == 240


def test_state_request_unlocks_immediately_without_geometry_animation():
    box, state, events = _make_state_machine(collapsed=True)

    assert state.request_collapse_state(False, "HOVER_EXPAND") is True

    assert box._collapsed is False
    assert box._anim_guard.is_locked is False
    assert events == ["HOVER_EXPAND"]


def test_animation_queue_applies_last_requested_state_after_finish():
    box, state, events = _make_state_machine(
        collapsed=True,
        animation_running=True,
    )

    assert state.request_collapse_state(False, "HOVER_EXPAND") is True
    assert box._anim_guard.is_locked is True

    assert state.request_collapse_state(True, "AUTO_COLLAPSE") is False
    assert box._anim_guard.pending is True

    box._drawer_helper.running = False
    state.on_geometry_animation_finished()

    assert box._collapsed is True
    assert box._anim_guard.is_locked is False
    assert events == ["HOVER_EXPAND", "TOGGLE_COLLAPSE"]


def test_rapid_toggle_sequence_keeps_only_final_target():
    box, state, events = _make_state_machine(
        collapsed=True,
        animation_running=True,
    )

    assert state.request_collapse_state(False, "HOVER_EXPAND") is True
    assert state.request_collapse_state(True, "AUTO_COLLAPSE") is False
    assert state.request_collapse_state(False, "HOVER_EXPAND") is False

    box._drawer_helper.running = False
    state.on_geometry_animation_finished()

    assert box._collapsed is False
    assert box._anim_guard.is_locked is False
    assert events == ["HOVER_EXPAND"]


def test_animation_finish_has_no_deferred_geometry_sync_hook():
    box, state, _events = _make_state_machine(collapsed=True)

    assert not hasattr(state, "_force_sync_geometry")


def test_auto_collapse_does_not_lock_when_box_is_pinned():
    box, state, events = _make_state_machine(collapsed=False)
    box._pinned = True

    state.check_auto_collapse()

    assert box._anim_guard.is_locked is False
    assert box._collapsed is False
    assert events == []


def test_dispatch_emits_state_changed_only_for_user_toggle():
    """ITER-033：仅用户主动 TOGGLE_COLLAPSE 触发落盘信号；瞬态事件不污染记忆。"""
    box = _Box(collapsed=True)
    state = FoldBoxStateMachine(box)
    state.apply_state = lambda: None  # 只验证 emit 收敛，不跑几何

    state.dispatch("TOGGLE_COLLAPSE")
    assert box.state_changed.values == [("box-1", True)]

    # 瞬态事件一律不触发落盘
    state.dispatch("HOVER_EXPAND")
    state.dispatch("AUTO_COLLAPSE")
    state.dispatch("DRAWER_HOVER_EXPAND")
    state.dispatch("DRAWER_AUTO_COLLAPSE")
    assert box.state_changed.values == [("box-1", True)]
