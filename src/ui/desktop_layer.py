"""
DesktopManager - 桌面收纳盒管理器（非视觉组件）

管理 FoldBox 生命周期、系统托盘、配置保存。
不再使用全屏容器窗口，每个 FoldBox 是独立的顶层窗口。
"""

from src.ui.desktop_filing import DesktopFilingMixin
import os
import logging
from typing import List

from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import QTimer
from src.desktop.global_hotkeys import GlobalHotkeys

from src.core.box_model import (
    DEFAULT_ROOT_DIR,
    BoxesConfig,
    save_boxes_config,
    resolve_box_directory,
    resolve_named_box_directory,
)
from src.ui.fold_box import FoldBox
from src.utils.paths import get_config_path
from src.ui.layout_presets import PRESETS as _LAYOUT_PRESETS
from src.services.file_service import (
    BATCH_RECORD_FAILURE_PREFIX,
    BATCH_SKIPPED_PREFIX,
    FileService,
)
from src.services.config_service import ConfigService
from src.services.history_service import HistoryService
from src.services.shortcut_service import ShortcutService
from src.desktop.desktop_guard import DesktopGuard
from src.ui.tray_manager import TrayManager
from src.ui.startup_manager import StartupManager
from src.ui.box_arrange_manager import BoxArrangeManager
from src.ui.box_visibility_manager import BoxVisibilityManager
from src.ui.dialog_manager import DialogManager
from src.ui.status_feedback import show_status
from src.ui.screen_layouts import ScreenLayouts
from src.utils import box_layout


logger = logging.getLogger(__name__)


from src.ui.desktop_view_state import DesktopViewStateMixin


class DesktopManager(DesktopViewStateMixin, DesktopFilingMixin):
    """桌面收纳盒管理器（非视觉组件）"""

    STARTUP_REVEAL_DELAY_MS = 500

    MIN_BOX_WIDTH = 160
    MIN_BOX_HEIGHT = 100
    DEFAULT_RESET_WIDTH = 360
    DEFAULT_RESET_HEIGHT = 240
    PRESETS = _LAYOUT_PRESETS

    def __init__(self, migrated_settings: dict = None, is_first_run: bool = False):
        self.boxes_config: BoxesConfig = None
        self.boxes: List[FoldBox] = []
        self.app_settings: dict = {}
        self._is_first_run = is_first_run
        self._outbox_pending_dir = None
        self._refresh_timer = None

        # v1.2.0 批 3：manager 阶段内部子埋点（3320ms 占启动大头，先定位后优化）
        import time as _time

        _manager_t0 = _time.perf_counter()

        # 使用迁移后的设置（避免重复读盘）
        if migrated_settings is not None:
            self.app_settings = migrated_settings
            self._settings_loaded = True
        else:
            self._settings_loaded = False

        # ---- 配置服务（含防抖保存）：需在 load_config 前初始化 ----
        self._config_service = ConfigService(self)

        # ---- 历史操作 + 快捷方式服务 ----
        self.history_service = HistoryService()
        self.shortcut_service = ShortcutService()

        self.load_config()
        if not self._settings_loaded:
            self.load_global_settings()
        self._ensure_outbox_pending_dir()

        # ---- 文件操作服务 ----
        self._file_service = FileService(
            root_dir=self.boxes_config.root_dir,
            outbox_pending_dir=self.outbox_pending_dir,
            trash_dir=os.path.join(self.boxes_config.root_dir, ".trash"),
            app_settings=self.app_settings,
            on_refresh=self.refresh_all_boxes,
            history_service=self.history_service,
            resolve_box=lambda name: resolve_named_box_directory(self.boxes_config, name),
        )

        self._tray_manager = TrayManager(self)
        self._dialog_mgr = DialogManager(self)
        _services_done = _time.perf_counter()
        self._tray_manager.setup_tray()
        self._startup_mgr = StartupManager(self)
        self._arrange_mgr = BoxArrangeManager(self)
        self._visibility_mgr = BoxVisibilityManager(self)
        self.create_boxes()
        _boxes_done = _time.perf_counter()

        # Win+D / Show Desktop guard（必须在 apply_global_settings 之前初始化）
        self._desktop_guard = DesktopGuard(self)

        self.apply_global_settings()
        _guard_done = _time.perf_counter()
        logger.info(
            "manager 阶段分解 services=%.1fms tray_and_boxes=%.1fms "
            "guard_and_apply=%.1fms total=%.1fms",
            (_services_done - _manager_t0) * 1000,
            (_boxes_done - _services_done) * 1000,
            (_guard_done - _boxes_done) * 1000,
            (_guard_done - _manager_t0) * 1000,
        )

        # V1.6 首次启动向导
        if self._is_first_run:
            self._startup_mgr.show_first_run_wizard()

        # ---- 定时器: 必需在 __init__ 中初始化（非首次运行也需要） ----

        # 智能模式临时置顶定时器
        self._smart_temp_timer = QTimer()
        self._smart_temp_timer.setSingleShot(True)
        self._smart_temp_timer.timeout.connect(self.return_boxes_to_desktop_layer)

        # smart 模式下跟踪鼠标悬停的盒子数量
        self._hovered_box_count = 0

        # ---- P0: 启动救命控制面板引用 ----
        self._emergency_panel = None

        # ---- P0: 启动日志 ----
        try:
            cp = get_config_path()
            logger.info(f"config_path = {cp}")
            logger.info(f"boxes_path = {os.path.join(cp, 'boxes.json')}")
            logger.info(f"settings_path = {os.path.join(cp, 'settings.json')}")
        except Exception:
            logger.info("config_path = (unavailable)")

        logger.info(f"boxes_config count = {len(self.boxes_config.boxes) if self.boxes_config else 0}")
        visible_count = sum(1 for b in self.boxes if b.config.visible)
        logger.info(f"visible boxes count = {visible_count}")
        logger.info(f"created boxes count = {len(self.boxes)}")
        shown_count = sum(1 for b in self.boxes if b.isVisible())
        logger.info(f"shown boxes count = {shown_count}")
        logger.info(f"startup_layout_mode = {self.app_settings.get('startup_layout_mode', 'first_run_only')}")
        logger.info(f"startup_show_boxes = {self.app_settings.get('startup_show_boxes', True)}")
        logger.info(f"startup_unify_view_state = {self.app_settings.get('startup_unify_view_state', True)}")
        if self._tray_manager.tray_icon:
            logger.info(f"tray_icon.isVisible() = {self._tray_manager.tray_icon.isVisible()}")
        else:
            logger.info("tray_icon = None")

        # ---- P0: 启动强制显示定时器 ----
        self._screen_layouts = ScreenLayouts(self, QApplication.instance())
        QTimer.singleShot(DesktopManager.STARTUP_REVEAL_DELAY_MS, self._startup_mgr.startup_reveal)

        # ---- P0: Ctrl+Alt+D 快捷键 ----
        self._search_dialog = None
        self._global_hotkeys = GlobalHotkeys(QApplication.instance(), (
            ("D", self._startup_mgr._on_shortcut_reveal),
            ("F", self.show_box_search),
        ))

    def show_box_search(self):
        from src.ui.box_search import BoxSearchDialog

        if self._search_dialog is None:
            self._search_dialog = BoxSearchDialog(self)
        self._search_dialog.open_search()

    @property
    def outbox_pending_dir(self):
        if self._outbox_pending_dir is None:
            root = DEFAULT_ROOT_DIR
            if self.boxes_config:
                root = self.boxes_config.root_dir
            elif self.app_settings:
                root = self.app_settings.get("storage_root",
                        self.app_settings.get("root_dir", DEFAULT_ROOT_DIR))
            self._outbox_pending_dir = os.path.join(root, ".outbox_pending")
        return self._outbox_pending_dir


    def _ensure_outbox_pending_dir(self):
        """确保 .outbox_pending 目录存在"""
        os.makedirs(self.outbox_pending_dir, exist_ok=True)

    def _app_setting(self, key, default=None):
        return self.app_settings.get(key, default)

    def load_global_settings(self):
        """加载全局设置 settings.json（由 ConfigService 代理）"""
        self.app_settings = self._config_service.load_settings()

    def apply_global_settings(self):
        """将全局设置应用到所有盒子"""
        icon_size = self._app_setting("icon_size", 48)
        # 兼容旧版 opacity_mode 字段和新版 icon_follow_opacity
        old_mode = self._app_setting("opacity_mode", "background")
        icon_follow = self._app_setting("icon_follow_opacity", False)
        if not icon_follow and isinstance(old_mode, str):
            icon_follow = (old_mode == "window")
        opacity_mode = 1 if icon_follow else 0

        collapse_ms = self._app_setting("auto_collapse_delay_ms", 1000)
        hover_enabled = self._app_setting("hover_expand_enabled", True)
        show_count = self._app_setting("show_file_count", True)
        show_tray = self._app_setting("show_tray_icon", True)

        filename_lines = self._app_setting("filename_lines", 1)
        folder_first = self._app_setting("folder_first", True)
        recent_first = self._app_setting("recent_first", False)
        filename_display_mode = self._app_setting("filename_display_mode", "middle")

        # Z 序模式
        z_order_mode = self._app_setting("z_order_mode", "smart")

        # 抽屉参数
        dh = self._app_setting("drawer_hover_delay_ms", 200)
        dc = self._app_setting("drawer_collapse_delay_ms", 2000)
        ds = self._app_setting("drawer_collapsed_size", 36)
        dm = self._app_setting("drawer_max_items", 99)

        # V1.4.3 抽屉自适应尺寸 + 隐藏后缀
        das = self._app_setting("drawer_auto_size", True)
        dwr = self._app_setting("drawer_width_ratio", 0.55)
        dhr = self._app_setting("drawer_height_ratio", 0.24)
        hide_ext = self._app_setting("hide_file_extension", True)

        debug_log = self._app_setting("debug_logging", False)

        # V1.5 新设置
        drawer_anim = self._app_setting("drawer_animation_enabled", True)
        inbox_threshold = self._app_setting("inbox_file_threshold", 20)
        enable_delete = self._app_setting("enable_inbox_delete", True)
        confirm_delete = self._app_setting("confirm_before_delete", True)
        delete_mode = self._app_setting("default_delete_mode", "trash")

        for box in self.boxes:
            set_grid_preferences = getattr(type(box), "set_grid_display_preferences", None)
            if callable(set_grid_preferences):
                set_grid_preferences(
                    box,
                    getattr(box.config, "icon_size", None) or icon_size,
                    filename_lines,
                    folder_first,
                    recent_first,
                    filename_display_mode,
                    hide_ext,
                )
            else:
                box.set_icon_size(getattr(box.config, "icon_size", None) or icon_size)
                box.set_filename_lines(filename_lines)
                box.set_sort_prefs(folder_first, recent_first)
                box.set_filename_display_mode(filename_display_mode)
            box.set_opacity_mode(opacity_mode)
            box.set_auto_collapse_delay(collapse_ms)
            box.set_hover_expand_enabled(hover_enabled)
            box.set_show_file_count(show_count)
            box.set_z_order_mode(z_order_mode)
            box.set_drawer_prefs(dh, dc, ds, dm)
            box.set_drawer_adaptive_prefs(das, dwr, dhr)
            box.set_hide_extension(hide_ext)
            box.set_debug_logging(debug_log)
            # V1.5 设置
            box.set_drawer_animation_enabled(drawer_anim)
            box.set_inbox_threshold(inbox_threshold)
            box.set_trash_prefs(enable_delete, confirm_delete, delete_mode)
            # V1.6 排布增强
            box.set_snap_to_grid(self._app_setting("snap_to_grid", True))
            box.set_grid_size(self._app_setting("grid_size", 12))
            box.set_edge_snap_prefs(self._app_setting("edge_snap_enabled", True),
                                    self._app_setting("edge_snap_distance", 20))
            # V1.6 缩放
            box.set_resize_enabled(self._app_setting("resize_enabled", True))
            box.set_auto_fit_content(self._app_setting("auto_fit_content", False))

        # 托盘是应急恢复入口，始终显示
        if self._tray_manager.tray_icon:
            self._tray_manager.tray_icon.show()
        self._desktop_guard.configure()

        logger.info(
            f"全局设置应用: icon_size={icon_size}, "
            f"icon_follow_opacity={icon_follow}, "
            f"collapse_delay={collapse_ms}ms, "
            f"hover={hover_enabled}, show_count={show_count}, tray={show_tray}, "
            f"folder_first={folder_first}, recent_first={recent_first}, "
            f"z_order_mode={z_order_mode}, "
            f"show_boxes_on_show_desktop={self._app_setting('show_boxes_on_show_desktop', True)}"
        )
        # 自动归纳扫描器随全局设置启停（总控默认关）
        self._sync_scanner()

    def load_config(self):
        """加载用户历史盒子配置，不在启动阶段创建或替换盒子。"""
        self.boxes_config, self.app_settings = self._config_service.load_all()
        logger.info(f"配置加载: {len(self.boxes_config.boxes)} 个盒子")

    def _ensure_inbox_exists(self):
        """兼容旧调用；收件箱仅由用户现有配置或主动创建决定。"""
        return

    def _restore_default_boxes(self):
        """用户显式恢复时委托 StartupManager 创建推荐的四个默认盒子。"""
        self._startup_mgr._restore_default_boxes()

    def create_boxes(self):
        """创建所有 FoldBox 实例（visible=false 的盒子不显示）"""
        for cfg in self.boxes_config.boxes:
            box_dir = resolve_box_directory(self.boxes_config.root_dir, cfg)
            if not box_dir:
                logger.error(
                    "跳过目录越界的盒子配置: root=%s name=%s",
                    self.boxes_config.root_dir,
                    cfg.name,
                )
                continue
            box = FoldBox(cfg, box_dir=box_dir, manager=self)
            box.state_changed.connect(self.on_box_state_changed)
            box.position_changed.connect(self.on_box_position_changed)
            box._sync_available_boxes()
            if cfg.visible:
                box.show()
            self.boxes.append(box)

        # 同步执行 _post_init_layout，确保排布前尺寸已正确
        for box in self.boxes:
            box._post_init_layout()

        # 应用显示形态（drawer 模式吸附边缘）
        for box in self.boxes:
            if box._display_mode == "drawer":
                box._drawer_helper._defer_file_refresh = True
                try:
                    box._apply_display_mode()
                finally:
                    box._drawer_helper._defer_file_refresh = False

        self._clamp_boxes_in_screen()
        visible_count = sum(1 for b in self.boxes if b.config.visible)
        logger.info(f"已创建 {len(self.boxes)} 个盒子（显示 {visible_count} 个）")

    # ---- V1.6.1 启动统一布局（委托 StartupManager） ----

    def _arrange_grid(self, boxes):
        """委托 box_layout.arrange_grid"""
        screen = QApplication.primaryScreen()
        if not screen or not boxes:
            return
        box_layout.arrange_grid(boxes, screen.availableGeometry())

    def _clamp_boxes_in_screen(self):
        """委托 box_layout.clamp_boxes"""
        screen = QApplication.primaryScreen()
        if not screen:
            return
        box_layout.clamp_boxes(
            self.boxes, screen.availableGeometry(),
            min_box_width=self.MIN_BOX_WIDTH,
            min_box_height=self.MIN_BOX_HEIGHT,
            default_reset_width=self.DEFAULT_RESET_WIDTH,
            default_reset_height=self.DEFAULT_RESET_HEIGHT,
        )

    def _detect_visible_overlap(self, threshold: float = 0.3) -> bool:
        """委托 box_layout.detect_overlap"""
        return box_layout.detect_overlap(self.boxes, threshold)

    # ---- V1.6 自动排布（委托 BoxArrangeManager） ----

    def auto_arrange_boxes(self, layout_type="grid", force_all=False):
        """委托 BoxArrangeManager.auto_arrange_boxes"""
        self._arrange_mgr.auto_arrange_boxes(layout_type, force_all)

    def apply_layout_preset(self, preset_name: str):
        """委托 BoxArrangeManager.apply_layout_preset"""
        self._arrange_mgr.apply_layout_preset(preset_name)

    def setup_tray(self):
        """创建系统托盘（委托 TrayManager）"""
        self._tray_manager.setup_tray()
    def on_box_state_changed(self, box_id: str, collapsed: bool):
            for cfg in self.boxes_config.boxes:
                if cfg.id == box_id:
                    cfg.collapsed = collapsed
                    break
            # 用户主动切换后立即落盘，避免折叠后不再移动/缩放退出时丢失记忆
            self.request_save()

    def on_box_position_changed(self, box_id: str, x: int, y: int):
        self._config_service.update_box_position(box_id, x, y)
        self.request_save()

    def request_save(self):
        """防抖保存请求（委托 ConfigService）"""
        layouts = getattr(self, "_screen_layouts", None)
        if layouts is not None:
            layouts.note_change()
        self._config_service.request_save()

    def save_state(self):
        """立即保存盒子配置到磁盘。"""
        if self.boxes_config:
            if not save_boxes_config(self.boxes_config):
                logger.error("盒子布局保存失败，原配置文件已保留")
                return False
        return True

    def flush_layout(self):
        """退出或系统注销前同步展开尺寸，并立即写入待保存配置。"""
        for box in self.boxes:
            box._state_mgr.save_expanded_size()
        layouts = getattr(self, "_screen_layouts", None)
        if layouts is not None:
            layouts.flush()
        return self._config_service.save_immediate()

    # ---- 可见性和 Z 序（委托 BoxVisibilityManager） ----

    def _show_hidden_box(self, box_id: str):
        """委托 BoxVisibilityManager.show_hidden_box"""
        self._visibility_mgr.show_hidden_box(box_id)

    def show_all_boxes(self, include_hidden: bool = True):
        """委托 BoxVisibilityManager.show_all_boxes"""
        self._visibility_mgr.show_all_boxes(include_hidden)

    def hide_all_boxes(self):
        """委托 BoxVisibilityManager.hide_all_boxes"""
        self._visibility_mgr.hide_all_boxes()

    def apply_z_order_mode(self):
        """委托 BoxVisibilityManager.apply_z_order_mode"""
        self._visibility_mgr.apply_z_order_mode()

    def show_all_boxes_temporarily(self):
        """委托 BoxVisibilityManager.show_all_boxes_temporarily"""
        self._visibility_mgr.show_all_boxes_temporarily()

    def return_boxes_to_desktop_layer(self):
        """委托 BoxVisibilityManager.return_boxes_to_desktop_layer"""
        self._visibility_mgr.return_boxes_to_desktop_layer()

    def _on_box_hovered(self):
        """委托 BoxVisibilityManager.on_box_hovered"""
        self._visibility_mgr.on_box_hovered()

    def _on_box_unhovered(self):
        """委托 BoxVisibilityManager.on_box_unhovered"""
        self._visibility_mgr.on_box_unhovered()

    def refresh_all_boxes(self):
        """合并同一事件循环内的重复刷新，避免全盒重绘抖动。"""
        if getattr(self, "_refresh_timer", None) is None:
            self._refresh_timer = QTimer(QApplication.instance())
            self._refresh_timer.setSingleShot(True)
            self._refresh_timer.setInterval(40)
            self._refresh_timer.timeout.connect(self._refresh_all_boxes_now)
        self._refresh_timer.start()


    def _refresh_all_boxes_now(self):
        for box in self.boxes:
            box.refresh_files()

    # ---- 文件操作转发（委托给 FileService，UI 弹窗在转发层处理） ----

    def _show_status_feedback(self, message: str, level: str = "success"):
        """显示非阻塞状态反馈；不影响无 QApplication 的测试路径。"""
        return show_status(message, level=level)

    def _report_batch(self, count, failures, fail_title: str, fail_suffix: str, ok_message):
        """区分操作失败、跳过项和附加记录失败；普通成功仅显示轻量提示。"""
        record_failures = []
        skipped = []
        operation_failures = []
        for path, message in failures:
            if message.startswith(BATCH_RECORD_FAILURE_PREFIX):
                record_failures.append((
                    path, message[len(BATCH_RECORD_FAILURE_PREFIX):]
                ))
            elif message.startswith(BATCH_SKIPPED_PREFIX):
                skipped.append((path, message[len(BATCH_SKIPPED_PREFIX):]))
            else:
                operation_failures.append((path, message))

        skip_details = [
            f"跳过：{os.path.basename(path) or path}（{message}）"
            for path, message in skipped[:5]
        ]
        skip_status_details = skip_details[:3]
        if len(skipped) > 3:
            skip_status_details.append(
                f"另有 {len(skipped) - 3} 项跳过详情未在此列出。"
            )
        if not failures:
            if count:
                self._show_status_feedback(ok_message(count))
            return

        success_summary = ok_message(count) if count else "文件操作成功 0 项"
        summary = (
            f"{success_summary}；跳过 {len(skipped)} 项；"
            f"文件操作失败 {len(operation_failures)} 项；"
            f"附加记录失败 {len(record_failures)} 项。"
        )
        if operation_failures or record_failures:
            details = [
                f"{fail_suffix}：{path}\n{message}"
                for path, message in operation_failures
            ] + [
                f"附加记录失败：{path}\n{message}"
                for path, message in record_failures
            ] + skip_details
            details = details[:5]
            issue_count = len(operation_failures) + len(record_failures)
            if issue_count + len(skipped) > len(details):
                details.append(
                    f"另有 {issue_count + len(skipped) - len(details)} 条结果详情未在此列出。"
                )
            title = (
                "批量操作结果需检查"
                if operation_failures and record_failures
                else fail_title if operation_failures else "附加记录失败"
            )
            QMessageBox.warning(
                None, title,
                f"{summary}\n\n" + "\n\n".join(details),
            )
        else:
            self._show_status_feedback(
                summary + (
                    "\n" + "\n".join(skip_status_details)
                    if skip_status_details else ""
                ),
                "warning",
            )

    def _move_file_to_desktop(self, paths, box: "FoldBox"):
        self._report_batch(*self._file_service.move_many_to_desktop(paths, box),
                           "移动失败", "移回桌面失败", lambda n: f"已移回桌面 {n} 个文件")

    def _handle_drag_out_pending(self, paths, box: "FoldBox"):
        if self.app_settings.get("outbox_auto_pending", False):
            self._do_pending_move(paths, box)
            return
        reply = QMessageBox.question(
            None, "拖出确认",
            f"{len(paths)} 个文件已拖出到外部。\n是否从盒子中移除原文件？\n\n"
            "选择「是」：文件移入待确认区 (.outbox_pending)\n选择「否」：保留文件在盒子中",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            self._do_pending_move(paths, box)

    def _do_pending_move(self, paths, box: "FoldBox"):
        self._report_batch(*self._file_service.pending_move_many(paths, box),
                           "移出失败", "移出失败", lambda n: f"已移入待确认区 {n} 个文件")

    def _copy_file_to_desktop(self, paths, box: "FoldBox"):
        self._report_batch(*self._file_service.copy_many_to_desktop(paths, box),
                           "复制失败", "复制到桌面失败", lambda n: f"已复制到桌面 {n} 个文件")

    def _delete_file_to_trash(self, paths, box: "FoldBox"):
        self._report_batch(*self._file_service.delete_many_to_trash(paths, box),
                           "删除失败", "清空至回收站失败", lambda n: f"已清空至回收站 {n} 个文件")

    def _move_file_to_other_box(self, paths, box_name: str, source_box: "FoldBox"):
        target_dir = resolve_named_box_directory(self.boxes_config, box_name)
        if not target_dir or not os.path.isdir(target_dir):
            QMessageBox.warning(None, "目标不可用", f"无法打开盒子目录：{box_name}")
            return
        conflicts = [os.path.basename(p) for p in paths
                     if os.path.lexists(os.path.join(target_dir, os.path.basename(p)))]
        overwrite = False
        if conflicts:
            detail = (f"「{conflicts[0]}」" if len(conflicts) == 1
                      else f"{len(conflicts)} 个同名文件（如「{conflicts[0]}」）")
            reply = QMessageBox.question(
                None, "文件已存在",
                f"目标盒子中已存在 {detail}\n"
                "继续后旧文件会保留为同目录 .bak 备份（重名时自动编号），不直接删除。\n"
                "是否继续？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply == QMessageBox.No:
                return
            overwrite = True
        self._report_batch(
            *self._file_service.move_many_to_box(
                paths, box_name, source_box, overwrite=overwrite),
            "移动失败", "移动失败", lambda n: f"已移动到「{box_name}」{n} 个文件")

    def _copy_file_to_other_box(self, paths, box_name: str, source_box: "FoldBox"):
        target_dir = resolve_named_box_directory(self.boxes_config, box_name)
        if not target_dir or not os.path.isdir(target_dir):
            QMessageBox.warning(None, "目标不可用", f"无法打开盒子目录：{box_name}")
            return
        self._report_batch(
            *self._file_service.copy_many_to_box(paths, box_name, source_box),
            "复制失败", "复制失败", lambda n: f"已复制到「{box_name}」{n} 个文件")

    # ---- 对话框和设置（委托 DialogManager） ----

    def _create_new_box(self):
        """委托 DialogManager.create_new_box"""
        self._dialog_mgr.create_new_box()

    def _show_recent_ops(self):
        """委托 DialogManager.show_recent_ops"""
        self._dialog_mgr.show_recent_ops()

    def _get_pending_count(self) -> int:
        """委托 DialogManager.get_pending_count"""
        return self._dialog_mgr.get_pending_count()

    def _show_pending_manager(self):
        """委托 DialogManager.show_pending_manager"""
        self._dialog_mgr.show_pending_manager()

    def _show_trash_manager(self):
        """委托 DialogManager.show_trash_manager"""
        self._dialog_mgr.show_trash_manager()

    def _set_z_order_mode(self, mode: str):
        """委托 DialogManager.set_z_order_mode"""
        self._dialog_mgr.set_z_order_mode(mode)

    def show_pending_conflicts(self):
        """委托 DialogManager.show_pending_conflicts"""
        self._dialog_mgr.show_pending_conflicts()

    def show_settings(self):
        """委托 DialogManager.show_settings"""
        self._dialog_mgr.show_settings()

    def show_about(self):
        """委托 DialogManager.show_about"""
        self._dialog_mgr.show_about()

    # ---- 自动归纳扫描器 ----


    def quit_app(self):
        """停止自动归纳扫描器后退出。"""
        scanner = getattr(self, "_scanner", None)
        if scanner:
            scanner.stop()
        self._dialog_mgr.quit_app()
