"""
StartupManager — 启动生命周期管理

从 DesktopManager 提取的启动流程逻辑。
"""

import logging
import os
import time

from PySide6.QtWidgets import QApplication, QMessageBox

from src.ui.emergency_panel import EmergencyPanel
from src.ui.setup_wizard import SetupWizard
from src.version import __version__

logger = logging.getLogger(__name__)


class StartupManager:
    """启动布局与盒子恢复管理"""

    def __init__(self, manager):
        self._mgr = manager

    # ---- 启动入口 ----

    def startup_reveal(self):
        """V1.6.1 启动入口: apply_startup_layout → show_startup_boxes"""
        started_at = time.perf_counter()
        logger.info("startup_reveal: 开始启动布局")
        layout_ms = 0.0
        show_ms = 0.0
        try:
            layout_started = time.perf_counter()
            self.apply_startup_layout()
            layouts = getattr(self._mgr, "_screen_layouts", None)
            if layouts is not None:
                layouts.restore_startup()
            layout_ms = (time.perf_counter() - layout_started) * 1000
            show_started = time.perf_counter()
            self.show_startup_boxes()
            show_ms = (time.perf_counter() - show_started) * 1000
        except Exception:
            logger.exception("startup_reveal: 启动布局失败")
            raise
        finally:
            mgr = self._mgr
            visible = sum(1 for box in getattr(mgr, "boxes", [])
                          if box.isVisible())
            elapsed_ms = (time.perf_counter() - started_at) * 1000
            logger.info(
                "startup_reveal: 完成 total=%d visible=%d layout_ms=%.1f show_ms=%.1f elapsed_ms=%.1f",
                len(getattr(mgr, "boxes", [])),
                visible,
                layout_ms,
                show_ms,
                elapsed_ms,
            )

    def apply_startup_layout(self):
        """V1.6.1: 统一启动布局 — 按 startup_layout_mode 执行排布和状态统一"""
        mgr = self._mgr
        layout_mode = mgr.app_settings.get("startup_layout_mode", "first_run_only")
        unify_view = mgr.app_settings.get("startup_unify_view_state", True)
        is_first = mgr._is_first_run

        logger.info(f"apply_startup_layout: mode={layout_mode}, is_first_run={is_first}")

        # 旧版 clean 也只在首次启动排布，后续始终保留各盒子的历史布局。
        needs_arrange = is_first and layout_mode != "preserve"
        if not needs_arrange and getattr(mgr, "_screen_layouts", None) is None:
            # 普通启动只修正屏幕外位置，不覆盖用户保存的布局。
            mgr._clamp_boxes_in_screen()

        if needs_arrange:
            screen = QApplication.primaryScreen()
            if screen:
                # 只排布 visible=true 的盒子
                arrange_list = [b for b in mgr.boxes if b.config.visible
                                and getattr(b, '_display_mode', 'box') != 'drawer'
                                and not b._locked]
                if arrange_list:
                    mgr._arrange_grid(arrange_list)
                    logger.info(f"apply_startup_layout: auto-arranged {len(arrange_list)} boxes")
                # drawer 盒子吸附到边缘
                for box in mgr.boxes:
                    if getattr(box, '_display_mode', 'box') == 'drawer' and box.config.visible:
                        if hasattr(box, '_snap_to_edge'):
                            box._snap_to_edge()
                        elif getattr(box, '_drawer_helper', None):
                            box._drawer_helper.snap_to_edge()

        # 盒子自身的 view_state 是用户历史配置，启动时不再被全局默认值覆盖。
        if unify_view and is_first:
            default_vs = mgr.app_settings.get("default_view_state", "drawer")
            if default_vs not in ("capsule", "drawer", "panel"):
                default_vs = "drawer"
            for box in mgr.boxes:
                box.config.view_state = default_vs
                dm = getattr(box, '_display_mode', box.config.display_mode)
                if dm not in ("box", "drawer"):
                    box.config.display_mode = "box"
                drawer_helper = box._drawer_helper
                drawer_helper._defer_file_refresh = True
                try:
                    if hasattr(box, 'set_view_state'):
                        box.set_view_state(default_vs)
                    if hasattr(box, 'set_display_mode'):
                        box.set_display_mode(box.config.display_mode)
                finally:
                    drawer_helper._defer_file_refresh = False
                    box.refresh_files()

        # 确保所有盒子应用当前设置
        mgr.apply_global_settings()

        logger.info(f"apply_startup_layout: 完成 (mode={layout_mode}, is_first={is_first})")

    # ---- 启动显示 ----

    def show_startup_boxes(self):
        """V1.6.1: 启动后显示盒子 — EmergencyPanel 兜底"""
        mgr = self._mgr
        visible_count = sum(1 for b in mgr.boxes if b.config.visible)
        logger.info(f"show_startup_boxes: visible in config = {visible_count}")

        if visible_count > 0:
            mgr.show_all_boxes(include_hidden=False)
        else:
            logger.info("show_startup_boxes: 无可见盒子，保留用户配置")

        shown = sum(1 for b in mgr.boxes if b.isVisible())
        logger.info(f"show_startup_boxes: shown = {shown}")
        if shown == 0:
            logger.warning("show_startup_boxes: 仍无可见盒子，显示 EmergencyPanel")
            self._show_emergency_panel()
            feedback = getattr(mgr, "_show_status_feedback", None)
            if feedback:
                feedback("当前没有显示中的盒子，可从托盘恢复", "warning")
        else:
            logger.info("show_startup_boxes: 盒子已成功显示")

    # ---- 默认盒子恢复 ----

    def _restore_default_boxes(self):
        """恢复默认 4 个盒子（不删除真实文件）"""
        mgr = self._mgr
        from src.core.box_model import build_initial_box_configs, ensure_box_directories
        mgr.boxes_config.boxes = build_initial_box_configs()
        ensure_box_directories(mgr.boxes_config)
        mgr.request_save()
        for box in mgr.boxes:
            box.hide()
            box.deleteLater()
        mgr.boxes.clear()
        mgr.create_boxes()
        mgr.apply_global_settings()
        mgr.show_all_boxes()

    @staticmethod
    def _restore_default_boxes_order():
        from src.core.box_model import RECOMMENDED_BOXES
        return list(RECOMMENDED_BOXES)

    # ---- Emergency ----

    def _show_emergency_panel(self):
        """显示救命控制面板"""
        mgr = self._mgr
        mgr._emergency_panel = EmergencyPanel(mgr)
        mgr._emergency_panel.show()
        logger.info(f"emergency panel 已显示 = {mgr._emergency_panel.isVisible()}")

    def _on_shortcut_reveal(self):
        """Ctrl+Alt+D 快捷键: 显示所有盒子或 EmergencyPanel"""
        mgr = self._mgr
        if not mgr.boxes:
            self._show_emergency_panel()
        elif mgr._app_setting("z_order_mode", "smart") == "smart":
            if getattr(mgr, "_smart_temp_hidden_box_ids", None) is None:
                mgr.show_all_boxes_temporarily()
            else:
                mgr.return_boxes_to_desktop_layer()
        elif any(box.isVisible() for box in mgr.boxes):
            mgr.hide_all_boxes()
        else:
            mgr.show_all_boxes(include_hidden=False)

    # ---- 首次启动向导 ----

    def show_first_run_wizard(self):
        """V1.6 首次启动设置向导"""
        mgr = self._mgr
        wizard = SetupWizard()
        result = wizard.exec()
        if result == 1:
            choices = wizard.get_choices()
            from src.core.config_migration import is_path_safe
            if not is_path_safe(choices["storage_root"]):
                logger.warning("向导选择了不安全的 storage_root: %s", choices["storage_root"])
                QMessageBox.warning(mgr, "路径不安全", "已选择的存储位置不安全，已跳过应用。")
                return
            # 应用选择
            mgr.app_settings["storage_root"] = choices["storage_root"]
            mgr.app_settings["root_dir"] = choices["storage_root"]
            mgr.boxes_config.root_dir = choices["storage_root"]
            mgr._outbox_pending_dir = None
            mgr.app_settings["z_order_mode"] = choices["z_order"]
            mgr.app_settings["theme_name"] = choices["theme"]
            mgr.app_settings["first_run_completed"] = True
            mgr.app_settings["config_version"] = 6
            mgr.app_settings["app_version"] = __version__

            from src.core.box_model import build_initial_box_configs, ensure_box_directories
            names = None if choices["box_mode"] == "recommended" else choices["box_names"]
            mgr.boxes_config.boxes = build_initial_box_configs(names)
            ensure_box_directories(mgr.boxes_config)
            mgr.create_boxes()

            for box in mgr.boxes:
                if hasattr(box, "set_display_mode"):
                    box._drawer_helper._defer_file_refresh = True
                    try:
                        box.set_display_mode(choices["display_mode"])
                    finally:
                        box._drawer_helper._defer_file_refresh = False

            mgr._is_first_run = False

            # 创建存储目录
            import os
            os.makedirs(choices["storage_root"], exist_ok=True)
            mgr._file_service.root_dir = choices["storage_root"]
            mgr._file_service.outbox_pending_dir = mgr.outbox_pending_dir
            mgr._file_service.trash_dir = os.path.join(choices["storage_root"], ".trash")

            from src.ui.style_helper import StyleHelper
            StyleHelper.set_theme(choices["theme"])
            for box in mgr.boxes:
                box.file_grid.refresh_style()
            mgr.apply_global_settings()
            mgr._config_service.save_immediate()
            mgr._ensure_outbox_pending_dir()
            logger.info(f"首次设置完成: root={choices['storage_root']}, "
                        f"box_mode={choices['box_mode']}, theme={choices['theme']}")
        else:
            logger.info("首次设置向导已取消，保留空配置等待下次设置")
