"""批 E：icon_size 逐盒化（schema 7→8）。

BoxConfig 新增可空 icon_size（None=跟随全局），迁移补默认，
应用链用"逐盒值 or 全局"，右键菜单"图标大小"写入逐盒值。
"""

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from src.core import config_migration
from src.core.box_model import BoxConfig, BoxesConfig, _box_from_dict, _box_to_dict
from src.ui.desktop_layer import DesktopManager
from src.ui.fold_box_interaction import FoldBoxInteractionHelper
from src.ui.fold_box_operations import FoldBoxOperationsHelper


# ---- 数据层 ----


def test_box_config_icon_size_defaults_to_none():
    bc = BoxConfig(id="b1", name="x")
    assert bc.icon_size is None
    assert BoxesConfig().schema_version == 8


def test_icon_size_round_trip():
    bc = BoxConfig(id="b1", name="x", icon_size=32)
    d = _box_to_dict(bc)
    assert d["icon_size"] == 32
    bc2 = _box_from_dict(d)
    assert bc2.icon_size == 32


def test_old_schema_without_icon_size_loads_as_none():
    old = {"id": "b1", "name": "x", "rules": []}
    bc = _box_from_dict(old)
    assert bc.icon_size is None


def test_migration_fills_icon_size_none():
    data = {"boxes": [{"id": "b1", "name": "x"}]}
    out = config_migration._migrate_boxes(data)
    assert out["schema_version"] == 8
    assert out["boxes"][0]["icon_size"] is None


# ---- 应用链：逐盒值优先，None 继承全局 ----


class _NoopBox(SimpleNamespace):
    """其余 set_* 一律 no-op（__getattr__ 必须在类上才拦截隐式查找）。"""

    def __getattr__(self, name):
        return lambda *a, **k: None


def _apply_box(icon_size):
    box = _NoopBox()
    box.config = SimpleNamespace(icon_size=icon_size)
    box.applied = []

    def _set_icon_size(v):
        box.applied.append(v)

    box.set_icon_size = _set_icon_size
    return box


def test_apply_global_settings_uses_per_box_override():
    _app = QApplication.instance() or QApplication([])
    mgr = object.__new__(DesktopManager)
    mgr.app_settings = {"icon_size": 48}
    box_a = _apply_box(24)
    box_b = _apply_box(None)
    mgr.boxes = [box_a, box_b]
    # 应用链尾部的托盘/守卫/扫描器在测试中均为桩
    mgr._tray_manager = SimpleNamespace(tray_icon=None)
    mgr._desktop_guard = SimpleNamespace(configure=lambda: None)
    mgr._sync_scanner = lambda: None

    DesktopManager.apply_global_settings(mgr)

    assert box_a.applied == [24]
    assert box_b.applied == [48]


# ---- 操作方法与菜单 ----


def _ops_box(global_icon=40):
    box = SimpleNamespace()
    box.config = SimpleNamespace(icon_size=None)
    box.manager = SimpleNamespace(app_settings={"icon_size": global_icon})
    box.applied = []
    box.saves = 0
    box.set_icon_size = lambda v: box.applied.append(v)

    def _save():
        box.saves += 1

    box._save_box_config = _save
    return box


def test_set_box_icon_size_writes_per_box_value():
    box = _ops_box()
    FoldBoxOperationsHelper(box).set_box_icon_size(32)
    assert box.config.icon_size == 32
    assert box.applied == [32]
    assert box.saves == 1


def test_set_box_icon_size_none_follows_global():
    box = _ops_box(global_icon=40)
    FoldBoxOperationsHelper(box).set_box_icon_size(None)
    assert box.config.icon_size is None
    assert box.applied == [40]


def test_set_box_icon_size_zero_means_follow_global():
    box = _ops_box(global_icon=48)
    FoldBoxOperationsHelper(box).set_box_icon_size(0)
    assert box.config.icon_size is None
    assert box.applied == [48]


def test_menu_has_icon_size_submenu():
    helper = FoldBoxInteractionHelper(_form_fake_box())
    items = helper.menu_items()
    sub = next(it for it in items
               if isinstance(it, tuple) and it[0] == "submenu" and it[1] == "图标大小")
    labels = [text for text, _slot in sub[2]]
    assert labels == ["○ 24", "○ 32", "○ 40", "○ 48", "○ 64", "○ 96", "● 跟随全局"]


def test_menu_icon_size_marker_reflects_config():
    box = _form_fake_box()
    box.config.icon_size = 64
    helper = FoldBoxInteractionHelper(box)
    items = helper.menu_items()
    sub = next(it for it in items
               if isinstance(it, tuple) and it[0] == "submenu" and it[1] == "图标大小")
    labels = [text for text, _slot in sub[2]]
    assert labels[4] == "● 64"
    assert labels[-1] == "○ 跟随全局"


def _form_fake_box():
    """menu_items 急切取用大量属性，未关注的一律 no-op。"""
    box = _NoopBox()
    box._display_mode = "box"
    box._view_state = "panel"
    box._collapsed = False
    box._pinned = False
    box._edge = "left"
    box.config = SimpleNamespace(color="#4A90D9", opacity=0.85, icon_size=None)
    box.manager = SimpleNamespace(
        app_settings={"icon_size": 48},
        show_settings=lambda: None,
        auto_arrange_boxes=lambda *a: None,
    )
    box._drawer_helper = SimpleNamespace(
        set_display_mode=lambda m: None,
        set_view_state=lambda s: None,
        set_edge=lambda e: None,
    )
    return box
