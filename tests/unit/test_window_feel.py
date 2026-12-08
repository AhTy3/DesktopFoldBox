"""批 F：窗口感——标题透明度独立系数 / 非激活降存在感 / 工具栏悬停显隐。

事实基础：apply_opacity 模式 0（背景透明）已实现分区 alpha
（标题 255×opacity、内容 235×opacity）。本批把标题系数独立为全局
title_opacity_ratio，并叠加激活态衰减；工具栏显隐抽为纯函数。
"""

import os
import re
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from src.ui.fold_box_operations import FoldBoxOperationsHelper
from src.ui.fold_box_state import toolbar_should_show
from src.ui.style_helper import StyleHelper


def _alpha_of(qss: str) -> int:
    m = re.search(r"rgba\(\d+,\d+,\d+,(\d+)\)", qss or "")
    assert m, f"样式里没有 rgba alpha: {qss!r}"
    return int(m.group(1))


class _StyleRecorder:
    def __init__(self):
        self.qss = None

    def setStyleSheet(self, qss):
        self.qss = qss

    def refresh_content_style(self):
        pass


class _FileGridStub:
    def refresh_style(self):
        pass


def _opacity_box(mode=0, opacity=0.85, settings=None, active=True):
    _app = QApplication.instance() or QApplication([])
    box = SimpleNamespace()
    box._opacity_mode = mode
    box.config = SimpleNamespace(opacity=opacity)
    box.manager = SimpleNamespace(app_settings=settings or {})
    box.title_bar = _StyleRecorder()
    box.content_area = _StyleRecorder()
    box.file_grid = _FileGridStub()
    box._window_active = active
    box.window_opacity = None
    box.setWindowOpacity = lambda v: setattr(box, "window_opacity", v)
    return box


# ---- 标题透明度独立系数（模式 0）----


def test_title_ratio_halves_title_alpha_only():
    box = _opacity_box(settings={"title_opacity_ratio": 0.5})
    FoldBoxOperationsHelper(box).apply_opacity()
    assert _alpha_of(box.title_bar.qss) == int(255 * 0.85 * 0.5)
    assert _alpha_of(box.content_area.qss) == int(235 * 0.85)


def test_default_ratio_keeps_current_alpha():
    box = _opacity_box(settings={})
    FoldBoxOperationsHelper(box).apply_opacity()
    assert _alpha_of(box.title_bar.qss) == int(255 * 0.85)
    assert _alpha_of(box.content_area.qss) == int(235 * 0.85)


def test_inactive_dims_both_surfaces():
    box = _opacity_box(settings={}, active=False)
    FoldBoxOperationsHelper(box).apply_opacity()
    assert _alpha_of(box.title_bar.qss) == int(255 * 0.85 * 0.85)
    assert _alpha_of(box.content_area.qss) == int(235 * 0.85 * 0.85)


def test_mode1_window_opacity_unaffected():
    box = _opacity_box(mode=1, settings={"title_opacity_ratio": 0.5}, active=False)
    FoldBoxOperationsHelper(box).apply_opacity()
    assert box.window_opacity == 0.85
    assert box.title_bar.qss == StyleHelper.title_bar_style()


# ---- 激活态跟踪 ----


def test_set_window_active_flips_flag_and_refreshes():
    box = _opacity_box(settings={})
    helper = FoldBoxOperationsHelper(box)
    helper.apply_opacity()
    active_qss = box.title_bar.qss

    helper.set_window_active(False)

    assert box._window_active is False
    assert _alpha_of(box.title_bar.qss) < _alpha_of(active_qss)

    helper.set_window_active(True)
    assert _alpha_of(box.title_bar.qss) == _alpha_of(active_qss)


def test_set_window_active_noop_when_unchanged():
    box = _opacity_box(settings={})
    helper = FoldBoxOperationsHelper(box)
    box.title_bar.qss = None
    helper.set_window_active(True)
    assert box.title_bar.qss is None


# ---- 工具栏悬停显隐（纯函数）----


def test_toolbar_shows_on_hover_in_panel():
    assert toolbar_should_show("expanded", "box", True, "", False) is True


def test_toolbar_shows_while_search_active():
    assert toolbar_should_show("expanded", "box", False, "ab", False) is True
    assert toolbar_should_show("expanded", "box", False, "", True) is True


def test_toolbar_hides_when_idle_in_panel():
    assert toolbar_should_show("expanded", "box", False, "  ", False) is False


def test_toolbar_state_machine_owns_other_forms():
    assert toolbar_should_show("collapsed", "box", True, "", False) is False
    assert toolbar_should_show("capsule", "box", True, "", False) is False
    assert toolbar_should_show("expanded", "drawer", True, "", False) is False
