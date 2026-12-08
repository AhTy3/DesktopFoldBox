"""FoldBox 公共接口契约测试。

防回归目标：Helper/Manager 提取或拆分后，FoldBox 作为对外 façade
不得丢失公开转发方法与信号（历史问题 MIST-008 / MIST-010）。

只做类级契约检查，不构造窗口，避免依赖 Qt 运行时与窗口句柄。
"""

import inspect
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from src.ui.fold_box import FoldBox


# DesktopManager / StartupManager / Helper / 测试实际调用的公开接口。
# 新增外部调用时同步补充此清单；清单内方法缺失即为破坏性变更。
REQUIRED_METHODS = [
    # 配置转发（apply_global_settings 调用链）
    "set_icon_size",
    "set_filename_lines",
    "set_opacity_mode",
    "set_auto_collapse_delay",
    "set_hover_expand_enabled",
    "set_show_file_count",
    "set_sort_prefs",
    "set_z_order_mode",
    "set_drawer_prefs",
    "set_drawer_adaptive_prefs",
    "set_drawer_animation_enabled",
    "set_edge_snap_prefs",
    "set_snap_to_grid",
    "set_grid_size",
    "set_resize_enabled",
    "set_hide_extension",
    "set_debug_logging",
    "set_inbox_threshold",
    "set_trash_prefs",
    "set_filename_display_mode",
    # 目录与视图状态
    "set_box_directory",
    "set_display_mode",
    "set_view_state",
    "apply_state",
    "refresh_files",
    # 生命周期与窗口宿主
    "setup_window",
    "setup_ui",
    "apply_position",
    "move_screen",
    "mount_to_workerw",
    "nativeEvent",
    # 用户操作与托盘/管理器转发
    "toggle_collapse",
    "toggle_pin",
    "set_locked",
    "set_opacity",
    "rename_box",
    "open_box_directory",
    "open_file",
    "send_to_desktop_layer",
    "quit_app",
    "show_about",
    "dispatch",
    "bring_to_front",
    "play_entry_animation",
    "play_theme_transition",
]

# 外部 connect 的信号契约
REQUIRED_SIGNALS = ["state_changed", "position_changed"]

# 必须保留参数的转发方法：防止退化为无参占位实现
PARAMETERIZED_METHODS = [
    "set_drawer_prefs",
    "set_edge_snap_prefs",
    "set_trash_prefs",
    "set_sort_prefs",
    "set_resize_enabled",
    "set_box_directory",
    "set_display_mode",
    "set_view_state",
]


def _missing_methods(cls, names):
    return [name for name in names if not callable(getattr(cls, name, None))]


def test_fold_box_keeps_public_methods():
    missing = _missing_methods(FoldBox, REQUIRED_METHODS)
    assert missing == [], f"FoldBox 丢失公开接口: {missing}"


def test_contract_checker_detects_missing_method():
    # 反向对照：确认契约检查不是恒真，否则守卫无效
    assert _missing_methods(FoldBox, ["definitely_not_a_fold_box_method"]) == [
        "definitely_not_a_fold_box_method"
    ]


def test_fold_box_keeps_signals():
    missing = [name for name in REQUIRED_SIGNALS if not hasattr(FoldBox, name)]
    assert missing == [], f"FoldBox 丢失信号: {missing}"


def test_forwarders_keep_parameters():
    flat = []
    for name in PARAMETERIZED_METHODS:
        method = getattr(FoldBox, name, None)
        if method is None:
            flat.append(name)
            continue
        params = [
            p for p in inspect.signature(method).parameters.values()
            if p.name != "self"
        ]
        if not params:
            flat.append(name)
    assert flat == [], f"公开转发退化为无参占位: {flat}"
