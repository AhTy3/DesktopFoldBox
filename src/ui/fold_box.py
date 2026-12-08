"""
FoldBox - 独立顶层窗口收纳盒组件

作为独立窗口（无父窗口），不会拦截桌面鼠标事件。
通过 Windows API 保持置底、隐藏任务栏和 Alt+Tab。
通过 Helper 组合管理抽屉/状态/交互/操作。
"""

import logging

from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QTimer, QPoint, Signal, QSize, QUrl, QEvent
from PySide6.QtGui import (
    QPaintEvent,
    QMouseEvent,
    QEnterEvent,
    QDragEnterEvent,
    QDropEvent,
    QDesktopServices,
    QKeySequence,
    QShortcut,
)

from src.core.box_model import BoxConfig
from src.ui.constants import _SIZE_MAX, _EXPANDED_MIN_W, _EXPANDED_MIN_H
from src.ui.style_helper import StyleHelper
from src.ui.fold_box_title_bar import FoldBoxTitleBar
from src.ui.fold_box_drawer import FoldBoxDrawerHelper
from src.ui.fold_box_state import FoldBoxStateMachine
from src.ui.fold_box_interaction import FoldBoxInteractionHelper
from src.ui.fold_box_operations import FoldBoxOperationsHelper
from src.ui.fold_box_z_order import FoldBoxZOrderHelper
from src.ui.fold_box_view import FoldBoxViewHelper
from src.ui.fold_box_window_host import FoldBoxWindowHostHelper, _WINDOWPOS
from src.core.animation_guard import AnimationGuard

logger = logging.getLogger(__name__)

# 模块级常量（从 constants.py 导入）


class FoldBox(QWidget):
    """独立顶层窗口收纳盒"""

    position_changed = Signal(str, int, int)
    state_changed = Signal(str, bool)

    TITLE_HEIGHT = 40
    AUTO_COLLAPSE_DELAY_MS = 2000
    REBOTTOM_INTERVAL_MS = 5000
    # Win32：Win+D 防隐藏拦截（Explorer 直接 ShowWindow 最小化，不走 WM_SYSCOMMAND）
    _WM_SYSCOMMAND = 0x0112
    _SC_MINIMIZE = 0xF020
    _WM_WINDOWPOSCHANGING = 0x0046
    _SWP_HIDEWINDOW = 0x0080
    _WM_SIZE = 0x0005
    _SIZE_MINIMIZED = 1
    _WM_SHOWWINDOW = 0x0018
    # panel 模式完整展示目录内容；抽屉模式使用独立的 drawer_max_items。
    MAX_VISIBLE_ITEMS = 0

    def __init__(self, config: BoxConfig, box_dir: str = "", manager=None):
        super().__init__()
        self.config = config
        self.box_dir = box_dir
        self.manager = manager
        self._collapsed = config.collapsed
        self._pinned = config.pinned
        self._dragging = False
        self._drag_offset = QPoint()
        self._hovered = False
        self._hover_expand_enabled = True
        self._locked = config.locked
        self._z_order_mode = "smart"
        self._workerw_hwnd = 0
        self._workerw_mounted = False
        self._smart_temp_show = False
        self._display_mode = getattr(config, 'display_mode', 'box')
        self._view_state = getattr(config, 'view_state', 'panel')
        self._edge = getattr(config, 'edge', 'left')
        self._drawer_hover_delay = 200
        self._drawer_collapse_delay = 2000
        self._drawer_collapsed_size = 36
        self._drawer_max_items = 99
        self._drawer_hover_timer = None
        self._drawer_collapse_timer = None
        drawer_settings = getattr(manager, 'app_settings', {}) or {}
        self._drawer_auto_size = drawer_settings.get('drawer_auto_size', True)
        self._auto_fit_content = False
        self._drawer_width_ratio = drawer_settings.get('drawer_width_ratio', 0.55)
        self._drawer_height_ratio = drawer_settings.get('drawer_height_ratio', 0.24)
        self._drawer_animation_enabled = True
        self._inbox_file_threshold = 20
        self._enable_inbox_delete = True
        self._confirm_before_delete = True
        self._resizing = False
        self._resize_start_pos = QPoint()
        self._resize_start_size = QSize()
        self._resize_start_geo = (0, 0, 0, 0)
        self._resize_edge = None
        self._resize_margin = 6
        self._resize_enabled = True
        self._resize_handle = None
        self._snap_to_grid = True
        self._grid_size = 12
        self._edge_snap_enabled = True
        self._edge_snap_distance = 20
        self._drag_hovered = False
        self._opacity_animation = None
        self._collapsed_width = self.config.size.width
        self._saved_expanded_size = (self.config.size.width, self.config.size.height)
        # 透明度模式
        self._opacity_mode = 0
        # 动画保护层
        self._anim_guard = AnimationGuard()
        # 状态机字段（由 state_mgr.init_state 初始化）
        self._state_timer = None
        self._st_display = "expanded"
        self._st_interaction = "idle"
        self._st_drawer = "collapsed"

        # 创建 Helper 组合
        self._drawer_helper = FoldBoxDrawerHelper(self)
        self._state_mgr = FoldBoxStateMachine(self)
        self._interaction = FoldBoxInteractionHelper(self)
        self._ops = FoldBoxOperationsHelper(self)
        self._z_helper = FoldBoxZOrderHelper(self)
        self._view = FoldBoxViewHelper(self)
        self._window_host = FoldBoxWindowHostHelper(self)

        self._state_mgr.init_state()
        self.setup_window()
        self.setup_ui()
        self.file_grid.file_count_changed.connect(self._ops.schedule_auto_fit)
        self._search_shortcut = QShortcut(
            QKeySequence(QKeySequence.StandardKey.Find), self,
        )
        self._search_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._search_shortcut.activated.connect(self._focus_search)
        self.search_input.installEventFilter(self)
        self.apply_position()
        self._state_mgr.setup_auto_collapse()
        self._drawer_helper.setup_drawer_timers()
        self._z_helper.setup_rebottom_timer()
        self._interaction.create_resize_handle()
        self._ops.apply_opacity()
        # 初始化收尾：由 create_boxes 同步调用 _post_init_layout

    # ---- 窗口设置 ----

    def setup_window(self):
        """窗口属性：独立顶层窗口（委托 WindowHostHelper）"""
        self._window_host.setup_window()

    def nativeEvent(self, eventType, message):
        """Win+D 窗口消息入口（委托 WindowHostHelper）。"""
        return self._window_host.native_event(eventType, message)

    def _diag_native_message(self, message: int, msg) -> None:
        """限流记录关键窗口消息（委托 WindowHostHelper）。"""
        self._window_host.diag_native_message(message, msg)

    def setup_ui(self):
        """构建 UI 布局（委托 ViewHelper）"""
        self._view.setup_ui()

    def apply_position(self):
        """移动到配置位置（委托 WindowHostHelper）。"""
        self._window_host.apply_position()

    def mount_to_workerw(self, workerw_hwnd: int) -> bool:
        """Attach this window to WorkerW before show."""
        return self._window_host.mount_to_workerw(workerw_hwnd)

    def move_screen(self, x: int, y: int):
        """Move using virtual-screen coordinates in both window modes."""
        self._window_host.move_screen(x, y)

    # ---- 目录管理 ----

    def set_box_directory(self, directory: str):
        """设置盒子目录并同步 FileGrid"""
        self.box_dir = directory
        self.file_grid.set_directory(directory)
        self._ops.watch_content_directory()
        self._sync_available_boxes()

    def _sync_available_boxes(self):
        """将运行中所有可见盒子名注入 FileGrid"""
        if not self.manager or not hasattr(self.manager, 'boxes_config'):
            return
        names = [b.name for b in self.manager.boxes_config.boxes if b.visible]
        if hasattr(self.file_grid, 'set_available_boxes'):
            self.file_grid.set_available_boxes(names)

    # ---- 文件操作透传 ----

    def refresh_files(self):
        """刷新文件网格"""
        self.file_grid.refresh()

    def set_auto_fit_content(self, enabled: bool):
        self._ops.set_auto_fit_content(enabled)

    def set_icon_size(self, size: int):
        self.file_grid.set_icon_size(size)

    def set_grid_display_preferences(self, icon_size: int, filename_lines: int,
                                     folder_first: bool, recent_first: bool,
                                     filename_display_mode: str,
                                     hide_extension: bool):
        self.file_grid.set_display_preferences(
            icon_size, filename_lines, folder_first, recent_first,
            filename_display_mode, hide_extension,
        )

    def set_filename_lines(self, lines: int):
        self.file_grid.set_filename_lines(lines)

    def set_sort_prefs(self, folder_first: bool, recent_first: bool):
        self.file_grid.set_sort_prefs(folder_first, recent_first)

    def set_auto_collapse_delay(self, ms: int):
        self.AUTO_COLLAPSE_DELAY_MS = max(0, ms)

    def set_hover_expand_enabled(self, enabled: bool):
        self._hover_expand_enabled = enabled

    def set_show_file_count(self, show: bool):
        self.title_bar.set_count_visible(show)

    def set_locked(self, locked: bool):
        self._locked = locked
        self.config.locked = locked
        if hasattr(self, 'title_bar') and hasattr(self.title_bar, 'set_locked'):
            self.title_bar.set_locked(locked)
        self._interaction.update_resize_handle_visibility()

    def set_filename_display_mode(self, mode: str):
        if hasattr(self.file_grid, 'set_filename_display_mode'):
            self.file_grid.set_filename_display_mode(mode)

    # ---- 折叠/固定（信号入口） ----

    def toggle_collapse(self):
        """80ms 去抖后统一执行"""
        current_target = self._anim_guard.pending if self._anim_guard.has_pending else self._collapsed
        self._anim_guard.set_pending(not current_target)
        self._state_timer.start(80)

    def toggle_pin(self):
        self._pinned = not self._pinned
        self.config.pinned = self._pinned
        self.title_bar.set_pinned(self._pinned)
        if self._pinned:
            self._auto_timer.stop()
        self._state_mgr._save_box_config()

    # ---- 搜索 & 排序 ----

    def _focus_search(self):
        """在当前盒子窗口内聚焦搜索框，并选中现有查询。"""
        if (
            self._display_mode == "drawer"
            or self._st_display in ("collapsed", "capsule")
        ):
            return
        self._toolbar.show()
        self.search_input.setFocus()
        self.search_input.selectAll()

    def _on_search_changed(self, text: str):
        self.file_grid.set_filter(text)
        self._update_toolbar_visibility()
        # FileGrid refresh is debounced; keep the title count stable until the
        # filtered result is actually rendered.

    def _update_toolbar_visibility(self):
        """悬停/搜索活跃才显示工具栏，其余时候把空间还给网格。

        状态机和交互事件共用同一显隐判定，避免展开状态覆盖悬停策略。
        """
        from src.ui.fold_box_state import toolbar_should_show

        show = toolbar_should_show(
            getattr(self, "_st_display", "expanded"),
            self._display_mode,
            getattr(self, "_hovered", False),
            self.search_input.text(),
            self.search_input.hasFocus(),
        )
        if show and not self._toolbar.isVisible():
            self._toolbar.show()
        elif not show and self._toolbar.isVisible():
            self._toolbar.hide()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.ActivationChange:
            self._ops.set_window_active(self.isActiveWindow())
        super().changeEvent(event)

    def eventFilter(self, obj, event):
        """合并搜索焦点与子控件悬停事件处理。"""
        if (obj is self.search_input
                and event.type() == QEvent.Type.KeyPress
                and event.key() == Qt.Key_Escape
                and self.search_input.text()):
            self.search_input.clear()
            event.accept()
            return True
        if obj is self.search_input and event.type() in (
                QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self._update_toolbar_visibility()
        self._interaction.handle_event_filter(obj, event)
        return super().eventFilter(obj, event)

    def _on_sort_changed(self, idx: int):
        keys = ["name", "mtime", "type", "size"]
        self.file_grid._sort_key = keys[idx] if 0 <= idx < len(keys) else "name"
        self._apply_search_sort()

    def _apply_search_sort(self):
        self.file_grid.refresh()

    def _on_file_count_changed(self, count: int):
        """信号入口：委托 _update_title_count 统一处理"""
        self._update_title_count()

    def _update_title_count(self):
        total = self.file_grid.directory_count
        search_text = getattr(self.file_grid, '_filter_text', '')
        if search_text:
            matched = self.file_grid._matched_count
            self.title_bar.set_file_count_text(f"{matched}/{total}", total > 0)
        else:
            self.title_bar.set_file_count(total)

    # ---- 文件操作信号处理 ----

    def _on_file_move_to_desktop(self, paths):
        self._ops.on_file_move_to_desktop(paths)

    def _on_file_copy_to_desktop(self, paths):
        self._ops.on_file_copy_to_desktop(paths)

    def _on_file_move_to_box(self, paths, box_name: str):
        self._ops.on_file_move_to_box(paths, box_name)

    def _on_file_copy_to_box(self, paths, box_name: str):
        self._ops.on_file_copy_to_box(paths, box_name)

    def _on_file_rename(self, path: str):
        self._ops.on_file_rename(path)

    def _on_file_open_location(self, path: str):
        self._ops.on_file_open_location(path)

    def _on_file_copy_path(self, path: str):
        self._ops.on_file_copy_path(path)

    def _on_file_show_history(self, path: str):
        self._ops.on_file_show_history(path)

    def _on_file_drag_out_pending(self, paths):
        self._ops.on_file_drag_out_pending(paths)

    def _on_file_delete_to_trash(self, paths):
        self._ops.on_file_delete_to_trash(paths)

    def _get_file_count(self) -> int:
        if hasattr(self, 'file_grid'):
            return self.file_grid.directory_count
        return 0

    # ---- 事件覆盖（委托 Helper） ----

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._view.layout_overlays()
        if self._anim_guard.is_locked or self._drawer_helper.is_animation_running():
            return
        self._state_mgr.schedule_geometry_save()

    def _set_drop_feedback(self, active: bool):
        """显示或隐藏文件拖入提示，不改变拖放处理。"""
        self._view.set_drop_feedback(active)

    def moveEvent(self, event):
        super().moveEvent(event)
        self._window_host.sync_screen_position_after_move()
        if self._anim_guard.is_locked or self._drawer_helper.is_animation_running():
            return
        self._state_mgr.schedule_geometry_save()

    def mousePressEvent(self, event: QMouseEvent):
        if self._interaction.handle_mouse_press(event):
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._interaction.handle_mouse_move(event):
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._interaction.handle_mouse_release(event):
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):
        if event.pos().y() <= self.TITLE_HEIGHT:
            self._interaction.show_context_menu(event.pos())

    def dragEnterEvent(self, event: QDragEnterEvent):
        self._interaction.handle_drag_enter(event)

    def dragMoveEvent(self, event):
        self._interaction.handle_drag_move(event)

    def dragLeaveEvent(self, event):
        self._interaction.handle_drag_leave()

    def dropEvent(self, event: QDropEvent):
        self._interaction.handle_drop(event)

    # ---- 鼠标悬停 ----

    def enterEvent(self, event: QEnterEvent):
        self._on_pointer_enter()
        super().enterEvent(event)

    def _on_pointer_enter(self):
        """记录鼠标进入整个盒子（委托 InteractionHelper）。"""
        self._interaction.handle_pointer_enter()

    def leaveEvent(self, event):
        self._on_pointer_leave()
        super().leaveEvent(event)

    def _on_pointer_leave(self):
        """确认鼠标离开盒子（委托 InteractionHelper）。"""
        self._interaction.handle_pointer_leave()

    def _sync_hover_from_cursor(self):
        """根据全局鼠标位置避免子控件切换时误收纳。"""
        self._interaction.sync_hover_from_cursor()

    # ---- 显示/绘制 ----

    def showEvent(self, event):
        super().showEvent(event)
        self._z_helper.apply_show_event_zorder()
        if self._state_mgr.is_effectively_collapsed():
            QTimer.singleShot(
                0, self, self.apply_state,
            )

    def _start_opacity_animation(self, start: float, target: float,
                                 duration: int, show_first: bool = False):
        """启动唯一窗口透明度动画，保持用户配置的目标透明度。"""
        self._view.start_opacity_animation(start, target, duration, show_first)

    def _finish_opacity_animation(self, animation, target: float):
        self._view.finish_opacity_animation(animation, target)

    def play_entry_animation(self):
        """仅用于用户新建盒子的短淡入。"""
        self._view.play_entry_animation()

    def play_theme_transition(self):
        """主题应用后的轻量恢复动画。"""
        self._view.play_theme_transition()

    def paintEvent(self, event: QPaintEvent):
        self._view.paint(event)

    # ---- Z 序模式（委托 ZOrderHelper） ----

    def set_z_order_mode(self, mode: str):
        self._z_helper.set_z_order_mode(mode)

    def bring_to_front(self):
        self._z_helper.bring_to_front()

    def send_to_desktop_layer(self):
        self._z_helper.send_to_desktop_layer()

    # ---- 配置保存 ----

    def _save_box_config(self):
        self._state_mgr._save_box_config()

    # ---- 文件打开 ----

    def open_file(self, path: str):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # ---- 公开方法（供 Helper/外部调用） ----

    def apply_state(self):
        """统一状态应用（委托 StateMachine）"""
        self._state_mgr.apply_state()

    def dispatch(self, event: str, payload: dict | None = None):
        """统一事件入口（委托 StateMachine）"""
        self._state_mgr.dispatch(event, payload)

    def set_display_mode(self, mode: str):
        """切换显示形态（委托 DrawerHelper）。"""
        self._drawer_helper.set_display_mode(mode)

    def set_view_state(self, state: str):
        """切换视图状态（委托 DrawerHelper）。"""
        self._drawer_helper.set_view_state(state)

    def _post_init_layout(self):
        """初始化收尾（委托 StateMachine）"""
        self._state_mgr.post_init_layout()

    def _apply_view_state(self):
        """应用视图状态（委托 DrawerHelper）"""
        self._drawer_helper.apply_view_state()

    def _apply_surface_visibility(self):
        """应用子组件可见性（委托 StateMachine）"""
        self._state_mgr._apply_surface_visibility()

    def _is_effectively_collapsed(self) -> bool:
        """检查是否处于折叠态（委托 StateMachine）"""
        return self._state_mgr.is_effectively_collapsed()

    def _get_expanded_size(self):
        """获取展开态尺寸（委托 StateMachine）"""
        return self._state_mgr.get_expanded_size()

    def _save_expanded_size(self):
        """保存展开态尺寸（委托 StateMachine）"""
        self._state_mgr.save_expanded_size()

    def _force_collapsed_window_geometry(self, reason: str):
        """强制折叠几何（委托 StateMachine）"""
        self._state_mgr._force_collapsed_window_geometry(reason)

    def _apply_resize_snap(self):
        """应用吸附（委托 InteractionHelper）"""
        self._interaction.apply_resize_snap()

    def _update_resize_handle_visibility(self):
        """更新缩放手柄（委托 InteractionHelper）"""
        self._interaction.update_resize_handle_visibility()

    # ---- 测试兼容的转发方法 ----

    def _detect_resize_edge(self, pos_x: int, pos_y: int):
        """检测缩放边缘（委托 InteractionHelper）"""
        return self._interaction.detect_resize_edge(pos_x, pos_y)

    def _apply_collapsed_geometry(self):
        """应用折叠几何（委托 StateMachine）"""
        self._state_mgr._apply_collapsed_geometry()

    def _compute_collapsed_width(self) -> int:
        """计算折叠宽度（委托 StateMachine）"""
        return self._state_mgr.compute_collapsed_width()

    def _on_animation_finished(self, anim=None):
        """动画完成回调（委托 DrawerHelper）"""
        self._drawer_helper._on_animation_finished(anim)

    def _apply_display_mode(self):
        """应用显示形态（委托 DrawerHelper）"""
        self._drawer_helper.apply_display_mode()

    def _schedule_geometry_save(self):
        """防抖调度几何保存（委托 StateMachine）"""
        self._state_mgr.schedule_geometry_save()

    def _apply_pending_state(self):
        """应用去抖状态（委托 StateMachine）"""
        self._state_mgr._apply_pending_state()

    def _lock_temporarily(self, duration: int = 240):
        """短时间锁（委托 StateMachine）"""
        self._state_mgr._lock_temporarily(duration)

    # ---- 菜单调用的方法（委托 OperationsHelper） ----

    def rename_box(self):
        self._ops.rename_box()

    def open_box_directory(self):
        self._ops.open_box_directory()

    def _new_box(self):
        self._ops.new_box()

    def _toggle_lock(self):
        self._ops.toggle_lock()

    def _hide_self(self):
        self._ops.hide_self()

    def _show_recent_ops(self):
        self._ops.show_recent_ops()

    def set_opacity_mode(self, mode: int):
        self._ops.set_opacity_mode(mode)

    def set_opacity(self, percent: int):
        self._ops.set_opacity(percent)

    def show_about(self):
        self._ops.show_about()

    def quit_app(self):
        self._ops.quit_app()

    def _set_box_color(self, hex_color: str):
        self._ops.set_box_color(hex_color)

    def _set_box_icon_size(self, size):
        self._ops.set_box_icon_size(size)

    def _reset_size(self):
        self._ops.reset_size()

    def _fit_content_size(self):
        self._ops.fit_content_size()

    # ---- 外部设置透传 ----

    def set_trash_prefs(self, enable_delete: bool, confirm: bool, delete_mode: str):
        self._enable_inbox_delete = bool(enable_delete)
        self._confirm_before_delete = confirm
        if hasattr(self, "file_grid"):
            self.file_grid.set_delete_enabled(self._enable_inbox_delete)

    def set_inbox_threshold(self, threshold: int):
        self._inbox_file_threshold = max(5, min(100, threshold))

    def set_hide_extension(self, hide: bool):
        if hasattr(self, 'file_grid'):
            self.file_grid.set_hide_extension(hide)

    def set_debug_logging(self, enabled: bool):
        if hasattr(self, 'file_grid'):
            self.file_grid.set_debug_logging(enabled)

    # ---- 抽屉设置（委托 DrawerHelper） ----

    def set_drawer_prefs(self, hover_delay: int, collapse_delay: int,
                         collapsed_size: int, max_items: int):
        self._drawer_helper.set_drawer_prefs(hover_delay, collapse_delay,
                                             collapsed_size, max_items)

    def set_drawer_adaptive_prefs(self, auto_size: bool,
                                  width_ratio: float, height_ratio: float):
        self._drawer_helper.set_drawer_adaptive_prefs(auto_size, width_ratio, height_ratio)

    def set_drawer_animation_enabled(self, enabled: bool):
        self._drawer_helper.set_drawer_animation_enabled(enabled)

    # ---- 排布设置（直接属性） ----

    def set_edge_snap_prefs(self, enabled: bool, distance: int):
        self._edge_snap_enabled = enabled
        self._edge_snap_distance = distance

    def set_snap_to_grid(self, enabled: bool):
        self._snap_to_grid = enabled

    def set_grid_size(self, size: int):
        self._grid_size = size

    def set_resize_enabled(self, enabled: bool):
        self._resize_enabled = enabled
