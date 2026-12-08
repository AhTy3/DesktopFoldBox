"""批 C：盒子形态四项单入口。

现状：右键菜单里"切换显示形态"（box/drawer）与"切换视图状态"
（capsule/drawer/panel）两个子菜单概念重叠，drawer 出现在两处。
合并为单一"盒子形态"子菜单（面板/胶囊/仅标题/贴边抽屉），映射到
既有原语，不改状态机。
"""

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from src.ui.fold_box_interaction import FoldBoxInteractionHelper


class _FakeDrawerHelper:
    def __init__(self):
        self.display_calls = []
        self.view_calls = []

    def set_display_mode(self, mode):
        self.display_calls.append(mode)

    def set_view_state(self, state):
        self.view_calls.append(state)


class _FakeBox:
    def __init__(self, display_mode="box", view_state="panel", collapsed=False):
        self._display_mode = display_mode
        self._view_state = view_state
        self._collapsed = collapsed
        self._pinned = False
        self._edge = "left"
        self.config = SimpleNamespace(color="#4A90D9", opacity=0.85, icon_size=None)
        self.manager = SimpleNamespace(
            show_settings=lambda: None,
            auto_arrange_boxes=lambda *a: None,
        )
        self._drawer_helper = _FakeDrawerHelper()
        self.toggles = 0

    def __getattr__(self, name):
        # menu_items 构建时会急切取用大量与本测试无关的方法引用，一律 no-op
        return lambda *a, **k: None

    def toggle_collapse(self):
        self.toggles += 1
        self._collapsed = not self._collapsed


def _helper(box):
    return FoldBoxInteractionHelper(box)


# ---- 当前形态判定 ----


def test_current_form_state_matrix():
    assert _helper(_FakeBox())._current_form_state() == "panel"
    assert _helper(_FakeBox(collapsed=True))._current_form_state() == "title_only"
    assert _helper(_FakeBox(view_state="capsule"))._current_form_state() == "capsule"
    assert _helper(_FakeBox(display_mode="drawer"))._current_form_state() == "drawer"


# ---- 形态切换映射 ----


def test_apply_panel_from_drawer_expands():
    box = _FakeBox(display_mode="drawer", collapsed=True)
    _helper(box)._apply_form_state("panel")
    assert box._drawer_helper.display_calls == ["box"]
    assert box._drawer_helper.view_calls == ["panel"]
    assert box.toggles == 1


def test_apply_capsule_does_not_toggle_collapse():
    box = _FakeBox(collapsed=True)
    _helper(box)._apply_form_state("capsule")
    assert box._drawer_helper.display_calls == ["box"]
    assert box._drawer_helper.view_calls == ["capsule"]
    assert box.toggles == 0


def test_apply_title_only_collapses_only_when_expanded():
    box = _FakeBox()
    _helper(box)._apply_form_state("title_only")
    assert box.toggles == 1

    box2 = _FakeBox(collapsed=True)
    _helper(box2)._apply_form_state("title_only")
    assert box2.toggles == 0


def test_apply_drawer_only_switches_display_mode():
    box = _FakeBox()
    _helper(box)._apply_form_state("drawer")
    assert box._drawer_helper.display_calls == ["drawer"]
    assert box._drawer_helper.view_calls == []
    assert box.toggles == 0


# ---- 菜单结构 ----


def test_menu_items_has_single_form_submenu():
    items = _helper(_FakeBox()).menu_items()
    submenu_titles = [it[1] for it in items
                      if isinstance(it, tuple) and it[0] == "submenu"]
    assert "盒子形态" in submenu_titles
    assert "切换显示形态" not in submenu_titles
    assert "切换视图状态" not in submenu_titles


def test_form_submenu_contains_four_states_with_marker():
    items = _helper(_FakeBox(collapsed=True)).menu_items()
    sub = next(it for it in items
               if isinstance(it, tuple) and it[0] == "submenu" and it[1] == "盒子形态")
    labels = [text for text, _slot in sub[2]]
    assert labels == ["○ 面板", "○ 胶囊", "● 仅标题", "○ 贴边抽屉"]
