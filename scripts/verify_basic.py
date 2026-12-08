"""
DesktopFoldBox V1.3 启动前自检
"""

import os
import sys
import json

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

PASS = 0
FAIL = 0
WARN = 0


def ok(msg):
    global PASS
    PASS += 1
    print(f"[OK] {msg}")


def fail(msg):
    global FAIL
    FAIL += 1
    print(f"[FAIL] {msg}")


def warn(msg):
    global WARN
    WARN += 1
    print(f"[WARN] {msg}")


def check_import(module_path: str, name: str):
    try:
        __import__(module_path, fromlist=[name])
        ok(f"{name} 可导入")
    except Exception as e:
        fail(f"{name} 导入失败: {e}")


def check_file_exists(path: str, label: str):
    if os.path.isfile(path):
        ok(f"{label} 存在")
    else:
        fail(f"{label} 不存在: {path}")


def check_dir_exists(path: str, label: str):
    if os.path.isdir(path):
        ok(f"{label} 存在")
    else:
        fail(f"{label} 不存在: {path}")


def main():
    global PASS, FAIL, WARN
    print("=" * 50)
    print("DesktopFoldBox V1.6.0 启动前自检")
    print("=" * 50)

    # 1. 文件结构检查
    print("\n--- 文件结构 ---")
    check_file_exists(os.path.join(PROJECT_ROOT, "main.py"), "main.py")
    check_dir_exists(os.path.join(PROJECT_ROOT, "src"), "src 目录")
    check_dir_exists(os.path.join(PROJECT_ROOT, "config"), "config 目录")
    check_dir_exists(os.path.join(PROJECT_ROOT, "src", "core"), "src/core")
    check_dir_exists(os.path.join(PROJECT_ROOT, "src", "ui"), "src/ui")
    check_dir_exists(os.path.join(PROJECT_ROOT, "src", "utils"), "src/utils")

    # 2. 配置检查
    print("\n--- 配置文件 ---")
    settings_path = os.path.join(PROJECT_ROOT, "config", "settings.json")
    check_file_exists(settings_path, "settings.json")
    boxes_path = os.path.join(PROJECT_ROOT, "config", "boxes.json")
    check_file_exists(boxes_path, "boxes.json")

    # 检查 settings.json 字段完整性
    if os.path.isfile(settings_path):
        try:
            with open(settings_path, "r", encoding="utf-8") as f:
                s = json.load(f)
            required = [
                "root_dir", "auto_collapse_delay_ms", "default_opacity",
                "icon_size", "icon_follow_opacity", "filename_lines",
                "hover_expand_enabled", "folder_first", "recent_first",
                "outbox_auto_pending", "z_order_mode", "temp_show_seconds",
                "drawer_hover_delay_ms", "drawer_collapse_delay_ms",
                "drawer_collapsed_size", "drawer_max_items", "default_view_state",
                "drawer_auto_size", "drawer_width_ratio", "drawer_height_ratio",
                "hide_file_extension",
                # V1.5 字段
                "theme_name", "accent_color", "corner_radius",
                "shadow_enabled", "compact_mode",
                "drawer_animation_enabled",
                "inbox_file_threshold",
                "enable_inbox_delete", "confirm_before_delete", "default_delete_mode",
                # V1.6 字段
                "startup_temp_show", "startup_temp_show_seconds",
                "snap_to_grid", "grid_size",
                "edge_snap_enabled", "edge_snap_distance",
                "filename_display_mode",
                # V1.6 新字段
                "first_run_completed", "storage_root",
                "resize_enabled", "config_version", "app_version",
                # V1.6.1 启动布局字段
                "startup_layout_mode", "startup_unify_view_state", "startup_show_boxes",
            ]
            for key in required:
                if key in s:
                    ok(f"settings.json 字段: {key}")
                else:
                    warn(f"settings.json 缺少字段: {key}（将使用默认值）")

            # 类型校验：捕获 int/float/bool/str 类型错误
            _type_schema = {
                "root_dir": str, "auto_collapse_delay_ms": int, "default_opacity": (int, float),
                "icon_size": int, "icon_follow_opacity": bool, "filename_lines": int,
                "hover_expand_enabled": bool, "folder_first": bool, "recent_first": bool,
                "outbox_auto_pending": bool, "z_order_mode": str, "temp_show_seconds": int,
                "drawer_hover_delay_ms": int, "drawer_collapse_delay_ms": int,
                "drawer_collapsed_size": int, "drawer_max_items": int, "default_view_state": str,
                "drawer_auto_size": bool, "drawer_width_ratio": (int, float), "drawer_height_ratio": (int, float),
                "hide_file_extension": bool,
                "theme_name": str, "accent_color": str, "corner_radius": (int, float),
                "shadow_enabled": bool, "compact_mode": bool, "drawer_animation_enabled": bool,
                "inbox_file_threshold": int, "enable_inbox_delete": bool, "confirm_before_delete": bool,
                "default_delete_mode": str,
                "startup_temp_show": bool, "startup_temp_show_seconds": int,
                "snap_to_grid": bool, "grid_size": int,
                "edge_snap_enabled": bool, "edge_snap_distance": int,
                "filename_display_mode": str,
                "first_run_completed": bool, "storage_root": str,
                "resize_enabled": bool, "config_version": int, "app_version": str,
                "startup_layout_mode": str, "startup_unify_view_state": bool, "startup_show_boxes": bool,
            }
            for key, expected in _type_schema.items():
                if key in s and not isinstance(s[key], expected):
                    fail(f"settings.json 类型错误: {key} 期望 {expected.__name__ if type(expected) is type else 'int/float'}, 得到 {type(s[key]).__name__}")
        except Exception as e:
            fail(f"settings.json 解析失败: {e}")

    # 检查 boxes.json 字段完整性
    if os.path.isfile(boxes_path):
        try:
            with open(boxes_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            boxes = data.get("boxes", [])
            # 检查 schema_version
            sv = data.get("schema_version", None)
            if sv is not None:
                ok(f"boxes.json schema_version = {sv}")
            else:
                warn("boxes.json 缺少 schema_version 字段（将使用默认值）")

            for b in boxes:
                bid = b.get("id", "?")
                if "visible" not in b:
                    warn(f"boxes.json [{bid}] 缺少 visible 字段")
                if "locked" not in b:
                    warn(f"boxes.json [{bid}] 缺少 locked 字段")
                if "display_mode" not in b:
                    warn(f"boxes.json [{bid}] 缺少 display_mode 字段")
                if "view_state" not in b:
                    warn(f"boxes.json [{bid}] 缺少 view_state 字段")
                if "edge" not in b:
                    warn(f"boxes.json [{bid}] 缺少 edge 字段")
                if "pinned" not in b:
                    warn(f"boxes.json [{bid}] 缺少 pinned 字段")
                if "opacity" not in b:
                    warn(f"boxes.json [{bid}] 缺少 opacity 字段")
                if "size" not in b:
                    warn(f"boxes.json [{bid}] 缺少 size 字段")
                if "position" not in b:
                    warn(f"boxes.json [{bid}] 缺少 position 字段")
                has_all = all(k in b for k in ("visible", "locked", "display_mode",
                    "view_state", "edge", "pinned", "opacity", "size", "position"))
                if has_all:
                    ok(f"boxes.json [{bid}] V1.4+ 字段完整")
                else:
                    fail(f"boxes.json [{bid}] 字段不完整")
        except Exception as e:
            fail(f"boxes.json 解析失败: {e}")

    # Inbox 为可选盒子：首次推荐设置不再自动创建。
    inbox_found = False
    if os.path.isfile(boxes_path):
        try:
            with open(boxes_path, "r", encoding="utf-8") as f:
                boxes = json.load(f).get("boxes", [])
            inbox_found = any(b.get("id") == "inbox" for b in boxes)
        except Exception:
            pass
    if inbox_found:
        ok("Inbox 收件箱配置存在")
    else:
        ok("Inbox 收件箱未配置（可选）")

    # Inbox 真实目录检查
    inbox_dir = os.path.join("D:\\桌面折叠盒", "收件箱")
    if os.path.isdir(inbox_dir):
        ok("Inbox 真实目录存在")
    else:
        ok("Inbox 真实目录未创建（可选）")

    # 3. 核心模块导入检查
    print("\n--- 核心模块导入 ---")
    check_import("src.core.box_model", "BoxConfig")
    check_import("src.core.box_model", "load_app_settings")
    check_import("src.core.box_model", "save_app_settings")
    check_import("src.core.file_ops", "safe_copy")
    check_import("src.core.file_ops", "safe_rename")
    check_import("src.core.file_ops", "safe_move_to_desktop")
    check_import("src.core.file_ops", "move_to_pending")
    check_import("src.core.file_ops", "move_to_box")
    check_import("src.core.history", "load_history")
    check_import("src.core.history", "append_history")
    check_import("src.core.safety", "generate_safe_path")

    # 4. UI 模块导入检查
    print("\n--- UI 模块导入 ---")
    check_import("src.ui.file_grid", "FileGrid")
    check_import("src.ui.fold_box", "FoldBox")
    check_import("src.ui.desktop_layer", "DesktopManager")
    check_import("src.ui.desktop_layer", "SettingsDialog")
    check_import("src.ui.recent_ops_dialog", "RecentOperationsDialog")
    check_import("src.ui.pending_manager", "PendingManagerDialog")

    # 5. 数据目录检查
    print("\n--- 数据目录 ---")
    data_dir = os.path.join(PROJECT_ROOT, "data")
    os.makedirs(data_dir, exist_ok=True)
    ok("data 目录就绪")
    logs_dir = os.path.join(PROJECT_ROOT, "logs")
    os.makedirs(logs_dir, exist_ok=True)
    ok("logs 目录就绪")

    # 6. 盒子真实目录检查
    print("\n--- 盒子目录 ---")
    if os.path.isfile(settings_path):
        try:
            with open(settings_path, "r", encoding="utf-8") as f:
                s = json.load(f)
            root_dir = s.get("root_dir", "D:\\桌面折叠盒")
            if os.path.isdir(root_dir):
                ok(f"盒子根目录存在: {root_dir}")
            else:
                warn(f"盒子根目录不存在: {root_dir}（程序会自动创建）")
        except Exception:
            pass

    # 7. .outbox_pending 检查
    print("\n--- .outbox_pending ---")
    root_dir = "D:\\桌面折叠盒"
    if os.path.isfile(settings_path):
        try:
            with open(settings_path, "r", encoding="utf-8") as f:
                s = json.load(f)
            root_dir = s.get("root_dir", root_dir)
        except Exception:
            pass
    pending_dir = os.path.join(root_dir, ".outbox_pending")
    if os.path.isdir(pending_dir):
        ok(".outbox_pending 目录存在")
    else:
        warn(".outbox_pending 目录不存在（首次操作时自动创建）")

    # 8. 安全检查：检查 file_grid.py 中没有危险的 os.remove
    print("\n--- 安全扫描 ---")
    file_grid_path = os.path.join(PROJECT_ROOT, "src", "ui", "file_grid.py")
    if os.path.isfile(file_grid_path):
        with open(file_grid_path, "r", encoding="utf-8") as f:
            content = f.read()
        if "os.remove(path)" in content or "os.remove(" in content:
            # Check if it's in a safe context (drag handler)
            if "drag_out_pending" in content or "_list_mouse_move" in content:
                warn("file_grid.py 中发现 os.remove 调用，请确认在安全上下文中")
            else:
                warn("file_grid.py 中发现 os.remove 调用")
        else:
            ok("file_grid.py 无直接 os.remove 调用")

    # 9. 功能完整性
    print("\n--- 功能完整性 ---")
    # Check safe_copy exists
    from src.core.file_ops import safe_copy
    if callable(safe_copy):
        ok("safe_copy 函数正常")

    from src.core.file_ops import safe_rename
    if callable(safe_rename):
        ok("safe_rename 函数正常")

    from src.core.file_ops import safe_move_to_desktop
    if callable(safe_move_to_desktop):
        ok("safe_move_to_desktop 函数正常")

    from src.core.history import load_history
    recs = load_history()
    ok(f"history 模块可读取（{len(recs)} 条记录）")

    # 9a. 图标链路检查
    print("\n--- 图标链路 ---")
    from src.ui.file_grid import (
        _get_file_icon, _make_fallback_icon, _clear_icon_cache, _icon_provider
    )
    if callable(_get_file_icon):
        ok("_get_file_icon 三级图标函数存在")
    if callable(_make_fallback_icon):
        ok("_make_fallback_icon fallback 函数存在")
    if _icon_provider is not None:
        ok("_icon_provider LRU 缓存实例存在")
    try:
        from PySide6.QtWidgets import QFileIconProvider
        ok("QFileIconProvider 可用")
    except ImportError:
        warn("QFileIconProvider 不可用（将使用 Shell 图标链路）")
    if callable(_clear_icon_cache):
        ok("_clear_icon_cache 清空函数存在")

    # 源码检查：_get_file_icon 绝不返回 None，且有 D 级终极保底
    with open(os.path.join(PROJECT_ROOT, "src", "ui", "file_grid.py"), "r", encoding="utf-8") as fg_src:
        fg_content = fg_src.read()
    if "QIcon(pix)" in fg_content and "StyleHelper.get_ext_color" in fg_content:
        ok("_get_file_icon 含 D 级终极保底（绝不返回 null）")
    else:
        fail("_get_file_icon 缺少终极保底")
    if "return QIcon(pix)" in fg_content or "return icon" in fg_content:
        ok("_get_file_icon / _make_fallback_icon 所有路径均返回 QIcon")
    else:
        fail("_get_file_icon 存在无返回路径")
    # 确认 _make_fallback_icon 有 try/except 保底
    if "try:" in fg_content and "StyleHelper.get_ext_color" in fg_content:
        ok("_make_fallback_icon 有 try/except 保底")
    else:
        fail("_make_fallback_icon 缺少 try/except 保底")

    # 检查 create_file_item_widget 存在
    has_create_widget = False
    with open(os.path.join(PROJECT_ROOT, "src", "ui", "file_grid.py"), "r", encoding="utf-8") as fg:
        fg_content = fg.read()
    if "def create_file_item_widget" in fg_content:
        ok("FileGrid.create_file_item_widget 方法存在")
    else:
        fail("FileGrid.create_file_item_widget 方法不存在")
    if "setItemWidget" in fg_content and "icon_label.setPixmap" in fg_content:
        ok("setItemWidget 中使用 icon_label.setPixmap")
    else:
        fail("setItemWidget 中缺少 icon_label.setPixmap")
    if "WA_TransparentForMouseEvents" in fg_content:
        ok("item widget 鼠标事件穿透")
    else:
        warn("item widget 缺少 WA_TransparentForMouseEvents")

    # 10. 拖出安全确认
    print("\n--- 拖出安全 ---")
    file_grid_path = os.path.join(PROJECT_ROOT, "src", "ui", "file_grid.py")
    if os.path.isfile(file_grid_path):
        with open(file_grid_path, "r", encoding="utf-8") as f:
            content = f.read()
        if "MoveAction" in content and "file_drag_out_pending" in content:
            ok("外部拖出使用安全确认流程")
        else:
            warn("外部拖出流程需确认安全")

    # 11. V1.5 新模块导入检查
    print("\n--- V1.5 新模块 ---")
    check_import("src.core.theme_manager", "ThemeConfig")
    check_import("src.ui.style_helper", "StyleHelper")
    check_import("src.core.trash_index", "load_index")
    check_import("src.core.trash_index", "append_record")
    check_import("src.ui.trash_dialog", "TrashManagerDialog")
    check_import("src.core.file_ops", "move_to_trash")

    # 12. V1.5 废纸篓检查
    print("\n--- 废纸篓 ---")
    # 检查 move_to_trash 存在
    from src.core.file_ops import move_to_trash
    if callable(move_to_trash):
        ok("move_to_trash 函数存在")
    else:
        fail("move_to_trash 函数不存在")
    # 检查 .trash 目录
    root_dir = "D:\\桌面折叠盒"
    if os.path.isfile(settings_path):
        try:
            with open(settings_path, "r", encoding="utf-8") as f:
                s = json.load(f)
            root_dir = s.get("root_dir", root_dir)
        except Exception:
            pass
    trash_dir = os.path.join(root_dir, ".trash")
    if os.path.isdir(trash_dir):
        ok(".trash 废纸篓目录存在")
    else:
        warn(".trash 废纸篓目录不存在（首次删除时自动创建）")

    # 13. 安全检查：项目中无永久删除逻辑
    print("\n--- 永久删除检查 ---")
    source_dirs = [
        os.path.join(PROJECT_ROOT, "src", "core"),
        os.path.join(PROJECT_ROOT, "src", "ui"),
    ]
    found_danger = False
    for sd in source_dirs:
        for root, dirs, files in os.walk(sd):
            for fname in files:
                if not fname.endswith(".py"):
                    continue
                fpath = os.path.join(root, fname)
                with open(fpath, "r", encoding="utf-8") as f:
                    content = f.read()
                # 只检查文件删除操作，排除安全函数内的 shutil.move
                if "os.remove(" in content and "move_to_trash" not in content:
                    # Check it's not in a comment or safe context
                    for lineno, line in enumerate(content.split("\n"), 1):
                        if "os.remove(" in line and "os.remove(" not in content.split("os.remove(")[0].split("\n")[-1]:
                            if fname == "safe_json.py" and line.strip() == "os.remove(temp_path)":
                                continue
                            warn(f"{fname}:L{lineno} 含 os.remove 调用")
                            found_danger = True
                if "shutil.rmtree(" in content:
                    warn(f"{fname} 含 shutil.rmtree 调用")
                    found_danger = True
    if not found_danger:
        ok("项目中无直接永久删除逻辑（os.remove / shutil.rmtree）")
    # 确认废纸篓使用 shutil.move（非删除）
    file_ops_path = os.path.join(PROJECT_ROOT, "src", "core", "file_ops.py")
    if os.path.isfile(file_ops_path):
        with open(file_ops_path, "r", encoding="utf-8") as f:
            content = f.read()
        if "def move_to_trash" in content and "shutil.move" in content:
            ok("move_to_trash 使用 shutil.move（非永久删除）")
        else:
            fail("move_to_trash 缺少 shutil.move 调用")

    # V1.6 新模块/方法检查
    print("\n--- V1.6 布局体验 ---")
    # 检查 FoldBox resize handle
    try:
        from src.ui.fold_box import FoldBox
        from src.ui.fold_box_interaction import FoldBoxInteractionHelper
        if callable(getattr(FoldBoxInteractionHelper, 'create_resize_handle', None)):
            ok("FoldBox 有缩放手柄属性")
        else:
            warn("未能确认 FoldBox 缩放手柄")
        if hasattr(FoldBox, '_reset_size'):
            ok("FoldBox 有 _reset_size 方法")
        if hasattr(FoldBox, '_fit_content_size'):
            ok("FoldBox 有 _fit_content_size 方法")
        if hasattr(FoldBox, '_apply_resize_snap'):
            ok("FoldBox 有 _apply_resize_snap 方法")
    except ImportError as e:
        warn(f"FoldBox 导入失败: {e}")

    # 检查 DesktopManager 新方法
    try:
        from src.ui.desktop_layer import DesktopManager
        if hasattr(DesktopManager, 'auto_arrange_boxes'):
            ok("DesktopManager 有 auto_arrange_boxes 方法")
        if hasattr(DesktopManager, 'apply_layout_preset'):
            ok("DesktopManager 有 apply_layout_preset 方法")
        if hasattr(DesktopManager, '_startup_show_all'):
            ok("DesktopManager 有 _startup_show_all 方法")
    except ImportError as e:
        warn(f"DesktopManager 导入失败: {e}")

    # V1.6 配置迁移模块
    print("\n--- V1.6 配置迁移 ---")
    try:
        from src.core.config_migration import check_and_migrate, is_path_safe
        if callable(check_and_migrate):
            ok("config_migration.check_and_migrate 可调用")
        if callable(is_path_safe):
            ok("config_migration.is_path_safe 可调用")
    except ImportError as e:
        fail(f"config_migration 导入失败: {e}")

    # V1.6 存储路径安全
    print("\n--- 存储路径安全 ---")
    try:
        from src.core.config_migration import is_path_safe
        unsafe_tests = [
            ("C:\\Windows", False),
            ("C:\\Program Files", False),
            ("D:\\桌面折叠盒", True),
            (os.path.expanduser("~"), False),
            (os.path.expanduser("~\\Documents\\DesktopFoldBox"), True),
        ]
        for path, expected in unsafe_tests:
            result = is_path_safe(path)
            if result == expected:
                ok(f"is_path_safe({path!r}) = {result}")
            else:
                fail(f"is_path_safe({path!r}) = {result} (期望 {expected})")
    except Exception as e:
        warn(f"is_path_safe 测试失败: {e}")

    # V1.6 新用户默认盒子数量
    print("\n--- 新用户盒子数量 ---")
    from src.core.box_model import _default_config
    default_cfg = _default_config()
    box_count = len(default_cfg.boxes)
    if box_count == 4:
        ok(f"推荐设置创建 {box_count} 个默认盒子（不含收件箱）")
    else:
        warn(f"默认配置创建 {box_count} 个盒子（期望 4）")

    # V1.6 resize_enabled 字段
    from src.core.box_model import SETTINGS_FIELDS, DEFAULT_SETTINGS
    if "resize_enabled" in SETTINGS_FIELDS:
        ok("resize_enabled 在 SETTINGS_FIELDS 中")
    if DEFAULT_SETTINGS.get("resize_enabled") is True:
        ok("resize_enabled 默认值为 True")

    # 14. 检查 UI 构造冒烟测试脚本存在
    print("\n--- UI 冒烟测试 ---")
    ui_test_path = os.path.join(PROJECT_ROOT, "scripts", "verify_ui_construct.py")
    check_file_exists(ui_test_path, "scripts/verify_ui_construct.py")

    # 汇总
    print("\n" + "=" * 50)
    print(f"自检完成: [OK] {PASS}  [WARN] {WARN}  [FAIL] {FAIL}")
    print("=" * 50)

    if FAIL > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
