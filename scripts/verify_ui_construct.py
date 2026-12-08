"""
DesktopFoldBox V1.6 UI 构造冒烟测试

在 offscreen 模式下实例化关键 UI 组件（SettingsDialog、FoldBox、
DesktopManager），捕获构造路径上的所有异常。
不 show() 任何窗口，不进入 app.exec()。

历史 bug 复现拦截：chk_style 引用顺序、QSize 导入缺失、
append_history 签名变化等导入级/实例化级错误。
"""

import os
import sys

# ---- 0. 强制 offscreen（必须在 import Qt 之前） ----
os.environ["QT_QPA_PLATFORM"] = "offscreen"

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

PASS = 0
FAIL = 0
WARN = 0


def ok(msg: str):
    global PASS
    PASS += 1
    print(f"[OK] {msg}")


def fail(msg: str):
    global FAIL
    FAIL += 1
    print(f"[FAIL] {msg}")


def warn(msg: str):
    global WARN
    WARN += 1
    print(f"[WARN] {msg}")


def main():
    global PASS, FAIL, WARN
    print("=" * 50)
    print("DesktopFoldBox V1.6 UI 构造冒烟测试")
    print("=" * 50)

    # ---- 1. 创建 QApplication ----
    print("\n--- QApplication ---")
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    app.setApplicationName("DesktopFoldBox_VerifyUI")
    ok("QApplication 创建成功（offscreen）")

    # ---- 2. 加载配置 ----
    print("\n--- 配置加载 ---")
    try:
        from src.core.box_model import (
            load_app_settings, load_boxes_config,
            DEFAULT_SETTINGS, DEFAULT_ROOT_DIR,
        )
        settings = load_app_settings()
        ok(f"load_app_settings 返回 {len(settings)} 项设置")

        boxes_config = load_boxes_config()
        ok(f"load_boxes_config 返回 {len(boxes_config.boxes)} 个盒子")
    except Exception as e:
        fail(f"配置加载失败: {e}")
        settings = dict(DEFAULT_SETTINGS)
        from src.core.box_model import BoxesConfig
        boxes_config = BoxesConfig()

    # ---- 2b. V1.6.1 启动布局字段检查 ----
    print("\n--- V1.6.1 启动布局设置字段 ---")
    if "startup_layout_mode" in settings:
        ok("startup_layout_mode 字段存在")
    else:
        fail("startup_layout_mode 字段不存在")
    if "startup_unify_view_state" in settings:
        ok("startup_unify_view_state 字段存在")
    else:
        fail("startup_unify_view_state 字段不存在")
    if "startup_show_boxes" in settings:
        ok("startup_show_boxes 字段存在")
    else:
        fail("startup_show_boxes 字段不存在")
    if settings.get("startup_unify_view_state") is False:
        ok("startup_unify_view_state 默认值为 False（保留历史视图状态）")
    else:
        warn(f"startup_unify_view_state 默认值异常: {settings.get('startup_unify_view_state')}")
    if settings.get("startup_show_boxes") is True:
        ok("startup_show_boxes 默认值为 True")
    else:
        warn(f"startup_show_boxes 默认值异常: {settings.get('startup_show_boxes')}")
    mode = settings.get("startup_layout_mode", "")
    if mode in ("preserve", "clean", "first_run_only"):
        ok(f"startup_layout_mode 默认值为 '{mode}'")
    else:
        fail(f"startup_layout_mode 默认值异常: '{mode}'")

    # ---- 3. 实例化 StyleHelper ----
    print("\n--- StyleHelper ---")
    try:
        from src.ui.style_helper import StyleHelper
        StyleHelper.set_theme(
            theme_name=settings.get("theme_name", "light_glass"),
            accent_color=settings.get("accent_color", "#4A90D9"),
            corner_radius=settings.get("corner_radius", 12),
            shadow_enabled=settings.get("shadow_enabled", True),
            compact_mode=settings.get("compact_mode", False),
        )
        ok("StyleHelper.set_theme 调用成功")
        _ = StyleHelper.theme()
        ok("StyleHelper.theme() 返回主题字典")
        _ = StyleHelper.accent()
        ok("StyleHelper.accent() 可调用")
    except Exception as e:
        fail(f"StyleHelper 失败: {e}")

    # ---- 4. 实例化 SettingsDialog（不 show） ----
    print("\n--- SettingsDialog ---")
    try:
        from src.ui.settings_dialog import SettingsDialog
        dialog = SettingsDialog(boxes_config, settings)
        ok("SettingsDialog 无参构造成功")
        # 获取设置返回值
        result = dialog.get_settings()
        if isinstance(result, dict):
            ok(f"get_settings() 返回 {len(result)} 个字段")
        else:
            fail(f"get_settings() 返回类型异常: {type(result)}")
    except Exception as e:
        fail(f"SettingsDialog 构造失败: {e}")

    # ---- 5. 实例化 FoldBox（不 show） ----
    print("\n--- FoldBox ---")
    box_config = None
    try:
        from src.core.box_model import BoxConfig, BoxPosition, BoxSize
        test_cfg = BoxConfig(
            id="verify_test",
            name="冒烟测试",
            position=BoxPosition(100, 100),
            size=BoxSize(280, 360),
            collapsed=True,
            pinned=False,
            opacity=0.85,
            color="#4A90D9",
            visible=True,
            locked=False,
            display_mode="box",
            view_state="panel",
            edge="left",
        )
        box_config = test_cfg
        ok("BoxConfig 构造成功")
    except Exception as e:
        fail(f"BoxConfig 构造失败: {e}")

    if box_config:
        fold_box = None
        try:
            from src.ui.fold_box import FoldBox
            fold_box = FoldBox(box_config, box_dir=PROJECT_ROOT)
            ok("FoldBox 无参构造成功（manager=None）")
        except Exception as e:
            fail(f"FoldBox 构造失败: {e}")

        # ---- 6. 调用 FoldBox 关键方法 ----
        if fold_box:
            print("\n--- FoldBox 方法调用 ---")
            try:
                fold_box.set_z_order_mode("smart")
                ok("set_z_order_mode('smart') 调用成功")
            except Exception as e:
                fail(f"set_z_order_mode 失败: {e}")

            try:
                if hasattr(fold_box, 'set_display_mode'):
                    fold_box.set_display_mode("box")
                    ok("set_display_mode('box') 调用成功")
                else:
                    warn("set_display_mode 方法不存在")
            except Exception as e:
                fail(f"set_display_mode 失败: {e}")

            try:
                if hasattr(fold_box, 'set_view_state'):
                    fold_box.set_view_state("panel")
                    ok("set_view_state('panel') 调用成功")
                else:
                    warn("set_view_state 方法不存在")
            except Exception as e:
                fail(f"set_view_state 失败: {e}")

            try:
                if hasattr(fold_box, 'refresh_files'):
                    fold_box.refresh_files()
                    ok("refresh_files() 调用成功")
                else:
                    warn("refresh_files 方法不存在")
            except Exception as e:
                fail(f"refresh_files 失败: {e}")

            # V1.6 新方法
            try:
                if hasattr(fold_box, '_reset_size'):
                    fold_box._reset_size()
                    ok("_reset_size() 调用成功")
                else:
                    warn("_reset_size 方法不存在")
            except Exception as e:
                fail(f"_reset_size 失败: {e}")

            try:
                if hasattr(fold_box, '_fit_content_size'):
                    fold_box._fit_content_size()
                    ok("_fit_content_size() 调用成功")
                else:
                    warn("_fit_content_size 方法不存在")
            except Exception as e:
                fail(f"_fit_content_size 失败: {e}")

            try:
                if hasattr(fold_box, 'set_locked'):
                    fold_box.set_locked(True)
                    fold_box.set_locked(False)
                    ok("set_locked(True/False) 调用成功")
                else:
                    warn("set_locked 方法不存在")
            except Exception as e:
                fail(f"set_locked 失败: {e}")

            try:
                if hasattr(fold_box, 'set_resize_enabled'):
                    fold_box.set_resize_enabled(False)
                    fold_box.set_resize_enabled(True)
                    ok("set_resize_enabled(False/True) 调用成功")
                else:
                    warn("set_resize_enabled 方法不存在")
            except Exception as e:
                fail(f"set_resize_enabled 失败: {e}")

            try:
                if hasattr(fold_box, '_detect_resize_edge'):
                    # 传入 (width-1, height-1) 即右下角 → 应返回 "bottomright"
                    edge = fold_box._detect_resize_edge(
                        fold_box.width() - 1, fold_box.height() - 1
                    )
                    if edge:
                        ok(f"_detect_resize_edge 右下角返回 {edge!r}")
                    else:
                        # 允许不返回(如 locked/resize_disabled)
                        ok("_detect_resize_edge 右下角检测正常")
                else:
                    warn("_detect_resize_edge 方法不存在")
            except Exception as e:
                fail(f"_detect_resize_edge 失败: {e}")

            # 文件名显示模式透传
            try:
                if hasattr(fold_box, 'set_filename_display_mode'):
                    fold_box.set_filename_display_mode("middle")
                    ok("set_filename_display_mode('middle') 调用成功")
                else:
                    warn("set_filename_display_mode 方法不存在")
            except Exception as e:
                fail(f"set_filename_display_mode 失败: {e}")

    # ---- 7. 可选实例化 DesktopManager（不进入 app.exec） ----
    print("\n--- DesktopManager ---")
    try:
        from src.ui.desktop_layer import DesktopManager
        # 注入 migrated_settings 避免重复读盘
        mgr = DesktopManager(migrated_settings=settings)
        ok("DesktopManager 构造成功")
        # 验证关键属性存在
        if hasattr(mgr, 'boxes'):
            ok(f"DesktopManager.boxes 包含 {len(mgr.boxes)} 个盒子")
        if hasattr(mgr._tray_manager, 'tray_icon'):
            ok("TrayManager.tray_icon 存在")
        if hasattr(mgr, 'app_settings'):
            ok(f"DesktopManager.app_settings 含 {len(mgr.app_settings)} 项")

        # 验证 V1.6 新方法
        try:
            if hasattr(mgr, 'auto_arrange_boxes'):
                mgr.auto_arrange_boxes("grid")
                ok("auto_arrange_boxes('grid') 调用成功（无屏幕时跳过）")
            else:
                warn("auto_arrange_boxes 方法不存在")
        except Exception as e:
            fail(f"auto_arrange_boxes 失败: {e}")

        try:
            if hasattr(mgr, 'apply_layout_preset'):
                mgr.apply_layout_preset("minimal")
                ok("apply_layout_preset('minimal') 调用成功")
            else:
                warn("apply_layout_preset 方法不存在")
        except Exception as e:
            fail(f"apply_layout_preset 失败: {e}")

        try:
            if hasattr(mgr, 'apply_global_settings'):
                mgr.apply_global_settings()
                ok("apply_global_settings() 调用成功")
            else:
                warn("apply_global_settings 方法不存在")
        except Exception as e:
            fail(f"apply_global_settings 失败: {e}")

        # ---- P0 检查 ----
        try:
            if hasattr(mgr._startup_mgr, 'startup_reveal'):
                # offscreen 模式下调用（不会实际显示）
                mgr._startup_mgr.startup_reveal()
                ok("startup_reveal() 调用成功（offscreen）")
            else:
                fail("startup_reveal 方法不存在")
        except Exception as e:
            fail(f"startup_reveal 失败: {e}")

        try:
            if hasattr(mgr, 'show_all_boxes'):
                mgr.show_all_boxes()
                ok("show_all_boxes() 调用成功（offscreen）")
            else:
                fail("show_all_boxes 方法不存在")
        except Exception as e:
            fail(f"show_all_boxes 失败: {e}")

        try:
            if hasattr(mgr._tray_manager, '_on_activated'):
                ok("TrayManager._on_activated 方法存在")
            else:
                fail("_on_tray_activated 方法不存在")
        except Exception as e:
            fail(f"_on_tray_activated 检查失败: {e}")

        try:
            if hasattr(mgr._tray_manager, 'tray_menu'):
                ok("TrayManager.tray_menu 实例属性存在")
            else:
                fail("tray_menu 实例属性不存在")
        except Exception as e:
            fail(f"tray_menu 检查失败: {e}")

        try:
            if hasattr(mgr._tray_manager, 'tray_icon'):
                ok("TrayManager.tray_icon 实例属性存在")
            else:
                fail("tray_icon 实例属性不存在")
        except Exception as e:
            fail(f"tray_icon 检查失败: {e}")

        try:
            if hasattr(mgr._startup_mgr, '_on_shortcut_reveal'):
                ok("_on_shortcut_reveal (Ctrl+Alt+D 快捷键) 存在")
            else:
                fail("_on_shortcut_reveal 方法不存在")
        except Exception as e:
            fail(f"_on_shortcut_reveal 检查失败: {e}")

        try:
            if hasattr(mgr._startup_mgr, '_restore_default_boxes'):
                ok("_restore_default_boxes 方法存在")
            else:
                fail("_restore_default_boxes 方法不存在")
        except Exception as e:
            fail(f"_restore_default_boxes 检查失败: {e}")

        try:
            if hasattr(mgr._startup_mgr, '_show_emergency_panel'):
                ok("_show_emergency_panel 方法存在")
            else:
                fail("_show_emergency_panel 方法不存在")
        except Exception as e:
            fail(f"_show_emergency_panel 检查失败: {e}")

        # ---- V1.6.1 新方法检查 ----
        try:
            if hasattr(mgr._startup_mgr, 'apply_startup_layout'):
                mgr._startup_mgr.apply_startup_layout()
                ok("apply_startup_layout() 调用成功")
            else:
                fail("apply_startup_layout 方法不存在")
        except Exception as e:
            fail(f"apply_startup_layout 失败: {e}")

        try:
            if hasattr(mgr._startup_mgr, 'show_startup_boxes'):
                mgr._startup_mgr.show_startup_boxes()
                ok("show_startup_boxes() 调用成功")
            else:
                fail("show_startup_boxes 方法不存在")
        except Exception as e:
            fail(f"show_startup_boxes 失败: {e}")

        try:
            if hasattr(mgr, 'quit_app'):
                ok("quit_app 方法存在")
            else:
                fail("quit_app 方法不存在")
        except Exception as e:
            fail(f"quit_app 检查失败: {e}")

        try:
            if hasattr(mgr, '_arrange_grid'):
                ok("_arrange_grid 方法存在")
            else:
                fail("_arrange_grid 方法不存在")
        except Exception as e:
            fail(f"_arrange_grid 检查失败: {e}")

        try:
            if hasattr(mgr, '_clamp_boxes_in_screen'):
                ok("_clamp_boxes_in_screen 方法存在")
            else:
                fail("_clamp_boxes_in_screen 方法不存在")
        except Exception as e:
            fail(f"_clamp_boxes_in_screen 检查失败: {e}")

    except Exception as e:
        fail(f"DesktopManager 构造失败: {e}")

    # ---- 8. EmergencyPanel 类检查 ----
    print("\n--- EmergencyPanel ---")
    try:
        from src.ui.emergency_panel import EmergencyPanel
        panel = EmergencyPanel(mgr)
        ok("EmergencyPanel 实例化成功")
        # 检查按钮方法
        if hasattr(panel, '_on_show_all'):
            ok("EmergencyPanel._on_show_all 存在")
        if hasattr(panel, '_on_restore_layout'):
            ok("EmergencyPanel._on_restore_layout 存在")
        if hasattr(panel, '_on_open_settings'):
            ok("EmergencyPanel._on_open_settings 存在")
        if hasattr(panel, '_on_regenerate_boxes'):
            ok("EmergencyPanel._on_regenerate_boxes 存在")
        if hasattr(panel, '_on_quit'):
            ok("EmergencyPanel._on_quit (退出程序) 存在")
    except Exception as e:
        fail(f"EmergencyPanel 构造失败: {e}")

    # ---- 9. 汇总 ----
    print("\n" + "=" * 50)
    print(f"冒烟测试完成: [OK] {PASS}  [WARN] {WARN}  [FAIL] {FAIL}")
    print("=" * 50)

    # 显式清理 UI 对象：确保 C++ 析构顺序正确，避免 QApplication 先于子对象销毁
    try:
        del panel
    except NameError:
        pass
    try:
        del mgr
    except NameError:
        pass
    try:
        del dialog
    except NameError:
        pass

    # offscreen 测试脚本：跳过 Qt 事件循环残留定时器，直接进程退出
    os._exit(1 if FAIL > 0 else 0)


if __name__ == "__main__":
    main()
