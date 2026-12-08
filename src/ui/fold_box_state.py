"""
FoldBoxStateMachine — 统一状态机 + 几何管理 + 自动折叠

管理 FoldBox 状态迁移 (dispatch/apply_state)、动画锁、自动折叠、
折叠态/展开态几何压缩、防抖保存。
通过 self.box 访问 FoldBox 实例。
"""

import logging
from typing import Optional

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QLayout, QSizePolicy

logger = logging.getLogger(__name__)

from src.ui.constants import _SIZE_MAX, _EXPANDED_MIN_W, _EXPANDED_MIN_H

# 栅格单元间距，与 file_grid.list_widget.setSpacing(6) 同源
FIT_CELL_SPACING = 6


def compute_fit_size(count, grid_w, grid_h, cols, title_h, toolbar_h,
                     spacing: int = FIT_CELL_SPACING):
    """按内容推导盒子宽高（纯函数）。

    grid_w/grid_h 与 file_grid._update_grid_size 的 gridSize 同源，不另设常数；
    cols 钳位 1..8（上限覆盖"适应内容列数"设置的合理范围）；
    count<=0 时保持最小高（标题+工具栏+60），宽度取单列。
    """
    cols = max(1, min(8, int(cols)))
    if count <= 0:
        return grid_w + spacing, title_h + toolbar_h + 60
    rows = (count + cols - 1) // cols
    width = cols * grid_w + spacing
    height = title_h + toolbar_h + rows * grid_h + spacing
    return width, height


def toolbar_should_show(st_display, display_mode, hovered, search_text, has_focus):
    """工具栏显隐判定（纯函数）。

    panel 展开态下：悬停或搜索活跃（有文本/有焦点）时显示，其余时候把
    空间还给网格；折叠/胶囊/抽屉形态由状态机统一管理，恒为 False。
    """
    if display_mode == "drawer":
        return False
    if st_display in ("collapsed", "capsule"):
        return False
    return bool(hovered or (search_text or "").strip() or has_focus)


def compute_auto_fit_size(count, cell_w, cell_h, cols, chrome_w, chrome_h,
                          max_w, max_h):
    """按全部内容和可用屏幕计算尺寸；高度不足时优先增加列数。"""
    count = max(1, int(count))
    cell_w, cell_h = max(1, cell_w), max(1, cell_h)
    max_cols = max(1, (max_w - chrome_w) // cell_w)
    max_rows = max(1, (max_h - chrome_h) // cell_h)
    preferred = min(count, max_cols, max(1, min(8, int(cols))))
    needed = (count + max_rows - 1) // max_rows
    columns = max(preferred, min(needed, max_cols))
    rows = (count + columns - 1) // columns
    return (min(max_w, max(160, columns * cell_w + chrome_w)),
            min(max_h, max(120, rows * cell_h + chrome_h)))


class FoldBoxStateMachine:
    """统一状态机 — dispatch/apply_state/anim_lock/auto_collapse"""

    def __init__(self, box):
        self.box = box
        self._active_animation_token = None

    def init_state(self):
        """初始化统一状态源"""
        box = self.box
        box._state_timer = QTimer(box)
        box._state_timer.setSingleShot(True)
        box._state_timer.timeout.connect(self._apply_pending_state)
        if box._display_mode == "drawer":
            box._st_display = "drawer"
        elif box._view_state == "capsule":
            box._st_display = "capsule"
        else:
            box._st_display = "collapsed" if box._collapsed else "expanded"
        box._st_interaction = "idle"
        box._st_drawer = "collapsed" if box._collapsed else "expanded"

    # ---- 统一事件入口 ----

    def dispatch(self, event: str, payload: dict | None = None):
        """统一事件入口 — 全周期：状态 → apply_state → 信号"""
        box = self.box
        logger.debug(f"[STATE] event={event} ds={box._st_display} is={box._st_interaction}")

        if event == "START_MOVE":
            box._st_interaction = "moving"
        elif event == "END_MOVE":
            box._st_interaction = "idle"
            box._apply_resize_snap()
        elif event == "START_RESIZE":
            box._st_interaction = "resizing"
        elif event == "END_RESIZE":
            box._st_interaction = "idle"
        elif event == "OPEN_MENU":
            box._st_interaction = "menu_open"
            self._suspend_auto_collapse()
        elif event == "CLOSE_MENU":
            box._st_interaction = "idle"
            self._resume_auto_collapse()
        elif event == "FILE_DRAG_ENTER":
            box._st_interaction = "dragover"
        elif event in ("FILE_DRAG_LEAVE", "FILE_DROP_OK"):
            box._st_interaction = "idle"

        if event in ("TOGGLE_COLLAPSE", "HOVER_EXPAND", "AUTO_COLLAPSE"):
            if box._display_mode == "drawer":
                box._st_display = "drawer"
                box._st_drawer = "collapsed" if box._collapsed else "expanded"
                box._drawer_helper.update_drawer_tab()
            elif self.is_effectively_collapsed():
                box._st_display = "capsule" if box._view_state == "capsule" else "collapsed"
            else:
                box._st_display = "expanded"
        elif event == "SET_DISPLAY_STATE":
            box._st_display = (payload or {}).get("mode", box._st_display)
        elif event == "SET_VIEW_STATE":
            box._st_display = (payload or {}).get("display", box._st_display)
        elif event == "SET_DISPLAY_MODE":
            box._st_display = (payload or {}).get("display", box._st_display)
        elif event == "DRAWER_HOVER_EXPAND":
            box._st_display = "drawer"
            box._st_drawer = "expanded"
            box._drawer_helper.update_drawer_tab()
        elif event == "DRAWER_AUTO_COLLAPSE":
            box._st_display = "drawer"
            box._st_drawer = "collapsed"
            box._drawer_helper.update_drawer_tab()
        elif event == "SET_DRAWER_STATE":
            box._st_drawer = (payload or {}).get("state", box._st_drawer)

        if event in ("TOGGLE_COLLAPSE", "HOVER_EXPAND", "AUTO_COLLAPSE",
                     "DRAWER_HOVER_EXPAND", "DRAWER_AUTO_COLLAPSE",
                     "SET_DISPLAY_STATE", "SET_VIEW_STATE", "SET_DRAWER_STATE"):
            self.apply_state()
        # 仅用户主动切换（TOGGLE_COLLAPSE）触发状态落盘；悬停/自动等瞬态事件
        # 不 emit，避免把用户偏好记忆污染成瞬态值。唯一消费者 on_box_state_changed
        # 据此更新 config.collapsed 并落盘。
        if event == "TOGGLE_COLLAPSE":
            box.state_changed.emit(box.config.id, box._collapsed)

    def apply_state(self):
        """统一状态应用 — geometry → visibility → guard → persistence"""
        box = self.box
        ds = box._st_display
        if ds == "drawer":
            box._drawer_helper.apply_drawer_geometry()
        elif ds in ("collapsed", "capsule"):
            self._apply_collapsed_geometry()
        else:
            self._apply_expanded_geometry()
        self._apply_surface_visibility()
        box._update_resize_handle_visibility()
        if ds == "expanded":
            self.save_expanded_size()

    def _apply_surface_visibility(self):
        """基于 _st_display 的子组件可见性"""
        box = self.box
        ds = box._st_display
        if ds == "drawer":
            if box._st_drawer == "collapsed":
                box.content_area.hide()
                box.title_bar.hide()
                box._drawer_tab.show()
                box._toolbar.hide()
            else:
                box._drawer_tab.hide()
                box.title_bar.show()
                box.content_area.show()
                if box._view_state == "panel":
                    box._update_toolbar_visibility()
                else:
                    box._toolbar.hide()
            return
        box._drawer_tab.hide()
        box.title_bar.show()
        if ds in ("collapsed", "capsule"):
            box.content_area.hide()
            box._toolbar.hide()
        else:
            box.content_area.show()
            if box._view_state == "capsule":
                box._toolbar.hide()
                box.file_grid.hide()
            elif box._view_state == "drawer":
                box._toolbar.hide()
                box.file_grid.show()
            else:
                box._update_toolbar_visibility()
                box.file_grid.show()

    # ---- 动画保护层（委托 AnimationGuard） ----

    def _unlock_anim_token(self, token: int):
        """令牌匹配则解锁，应用排队状态"""
        box = self.box
        if not box._anim_guard.release(token):
            return
        if self._active_animation_token == token:
            self._active_animation_token = None
        if box._anim_guard.has_pending:
            self._apply_pending_state()
        # The current animation already committed its target geometry. A
        # deferred resize here can briefly override the last user target and
        # creates a visible second jump after rapid clicks.

    def on_geometry_animation_finished(self):
        """由最新几何动画完成回调释放状态锁。"""
        if self._active_animation_token is not None:
            self._unlock_anim_token(self._active_animation_token)


    def _lock_temporarily(self, duration: int = None):
        """锁定到动画完成；定时器仅作为异常保险。"""
        box = self.box
        token = box._anim_guard.acquire()
        self._active_animation_token = token
        if duration is None:
            duration = box._drawer_helper.ANIMATION_SAFETY_MS
        QTimer.singleShot(duration, box, lambda: self._unlock_anim_token(token))
        return token

    def request_collapse_state(self, collapsed: bool,
                               event: str = "TOGGLE_COLLAPSE") -> bool:
        """统一接收折叠请求；动画中只保留最后一个目标。"""
        box = self.box
        collapsed = bool(collapsed)
        if box._anim_guard.is_locked:
            box._anim_guard.set_pending(collapsed)
            return False
        if box._collapsed == collapsed:
            return False
        box._collapsed = collapsed
        token = self._lock_temporarily()
        self.dispatch(event)
        if not box._drawer_helper.is_animation_running():
            self._unlock_anim_token(token)
        return True

    # ---- 状态缓冲 ----

    def _apply_pending_state(self):
        """去抖结束，应用最终状态"""
        box = self.box
        if not box._anim_guard.has_pending:
            return
        if box._anim_guard.is_locked:
            return
        target_state = box._anim_guard.pop_pending()
        if box._view_state == "capsule" and not target_state:
            box._collapsed = target_state
            if box._view_state == "capsule" and not box._collapsed:
                box._drawer_helper.set_view_state("panel")
                return
        self.request_collapse_state(target_state)

    def _start_animation_safe(self):
        """统一动画入口：锁中跳过"""
        box = self.box
        if box._anim_guard.is_locked:
            return
        self._lock_temporarily()
        self.dispatch("TOGGLE_COLLAPSE")

    # ---- 折叠态几何 ----

    def compute_collapsed_width(self) -> int:
        """计算折叠态宽度 = 标题栏内容宽度 + 边距"""
        from PySide6.QtGui import QFontMetrics
        box = self.box
        try:
            fm = QFontMetrics(box.title_bar.name_label.font())
            name_w = fm.horizontalAdvance(box.config.name)
            count_w = fm.horizontalAdvance("88 项")
            cw = (12 + 20 + 6 + name_w + 6 + count_w + 6 + 20 + 8 + 24)
            return min(max(cw, 140), 260)
        except Exception:
            return 180

    def _force_collapsed_window_geometry(self, reason: str):
        """强制压缩顶层窗口到标题胶囊尺寸"""
        box = self.box
        cw = box._collapsed_width
        box.content_area.setVisible(False)
        box.file_grid.setVisible(False)
        box.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        if box.layout():
            # The explicit window bounds own the collapsed size.
            box.layout().setSizeConstraint(QLayout.SetNoConstraint)
            box.layout().invalidate()
        box.setMinimumSize(cw, box.TITLE_HEIGHT)
        box.setMaximumSize(cw, box.TITLE_HEIGHT)
        box.resize(cw, box.TITLE_HEIGHT)
        box.setGeometry(box.x(), box.y(), cw, box.TITLE_HEIGHT)
        box.updateGeometry()
        logger.debug(
            "collapsed clamp reason=%s expected=%sx%s actual=%sx%s min=%s max=%s",
            reason, cw, box.TITLE_HEIGHT,
            box.width(), box.height(),
            box.minimumSize(), box.maximumSize(),
        )

    def _apply_collapsed_geometry(self):
        """收起时先平滑缩放，完成后再应用固定尺寸约束。"""
        box = self.box
        box.title_bar.set_expanded(False)
        box.title_bar.animate_mode(
            False,
            animated=box.isVisible() and box._drawer_animation_enabled,
            duration=280,
        )
        cw = box._collapsed_width
        if (box.isVisible() and box._drawer_animation_enabled
                and (box.width() != cw or box.height() != box.TITLE_HEIGHT)):
            self._prepare_collapsed_animation(cw)
            box._drawer_helper.animate_to_geometry(
                target_width=cw,
                target_height=box.TITLE_HEIGHT,
                expanding=False,
            )
        else:
            self._force_collapsed_window_geometry("apply_collapsed")

    def _prepare_collapsed_animation(self, collapsed_width: int):
        """临时释放展开态约束，允许窗口平滑缩到标题栏尺寸。"""
        box = self.box
        if box.layout():
            box.layout().setSizeConstraint(QLayout.SetDefaultConstraint)
        box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        box.setMinimumSize(collapsed_width, box.TITLE_HEIGHT)
        box.setMaximumSize(_SIZE_MAX, _SIZE_MAX)

    # FIX-LOCK（GPT‑6.2 SOL）：保护展开时位置和宽高共同校正并提交到同一动画终点。
    # 普通模型不得改写，除非有明确需求、已复现缺陷或兼容性依据，且复核对应回归。
    def _apply_expanded_geometry(self):
        """展开态：释放尺寸锁定，恢复内容区"""
        box = self.box
        box.title_bar.animate_mode(
            True,
            animated=box.isVisible() and box._drawer_animation_enabled,
            duration=320,
        )
        ew, eh = box._get_expanded_size()
        ew, eh = max(_EXPANDED_MIN_W, ew), max(_EXPANDED_MIN_H, eh)
        screen = box.screen() or QApplication.primaryScreen()
        x, y = box.x(), box.y()
        if screen:
            area = screen.availableGeometry()
            ew = min(ew, area.width())
            eh = min(eh, area.height())
            origin = box.mapToGlobal(box.rect().topLeft())
            sx = max(area.left(), min(origin.x(), area.right() + 1 - ew))
            sy = max(area.top(), min(origin.y(), area.bottom() + 1 - eh))
            x += sx - origin.x()
            y += sy - origin.y()
            if (x, y) != (box.x(), box.y()):
                box.config.position.x, box.config.position.y = sx, sy
        if (box.x(), box.y(), box.width(), box.height()) == (x, y, ew, eh):
            box.title_bar.set_expanded(True)
            return
        if box.layout():
            box.layout().setSizeConstraint(QLayout.SetDefaultConstraint)
        box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        box.setMinimumSize(min(_EXPANDED_MIN_W, ew), min(_EXPANDED_MIN_H, eh))
        box.setMaximumSize(_SIZE_MAX, _SIZE_MAX)
        if box.isVisible() and box._drawer_animation_enabled:
            box._drawer_helper.animate_to_geometry(
                target_width=ew,
                target_height=eh,
                expanding=True,
                target_x=x,
                target_y=y,
            )
        else:
            box.setGeometry(x, y, ew, eh)
        box.title_bar.set_expanded(True)

    def is_effectively_collapsed(self) -> bool:
        """检查是否处于折叠态"""
        box = self.box
        return box._collapsed or box._view_state == "capsule"

    def get_expanded_size(self):
        """返回缓存的展开态尺寸"""
        return self.box._saved_expanded_size

    def save_expanded_size(self):
        """展开态时缓存当前尺寸到 _saved_expanded_size"""
        box = self.box
        if box._anim_guard.is_locked or box._drawer_helper.is_animation_running():
            return
        if self.is_effectively_collapsed():
            return
        if box.width() < _EXPANDED_MIN_W or box.height() < _EXPANDED_MIN_H:
            logger.warning(f"Ignored invalid expanded size save: {box.width()}x{box.height()}")
            return
        box._saved_expanded_size = (box.width(), box.height())
        box.config.size.width, box.config.size.height = box._saved_expanded_size

    # ---- 防抖保存 ----

    def _geometry_save_timeout(self):
        """防抖保存几何尺寸超时回调"""
        self.save_expanded_size()
        self._save_box_config()

    def schedule_geometry_save(self):
        """防抖调度几何保存"""
        box = self.box
        if self.is_effectively_collapsed() or box._drawer_helper.is_animation_running():
            return
        if not hasattr(box, '_geo_save_timer'):
            box._geo_save_timer = QTimer(box)
            box._geo_save_timer.setSingleShot(True)
            box._geo_save_timer.timeout.connect(self._geometry_save_timeout)
        box._geo_save_timer.start(500)

    # ---- 自动折叠 ----

    def setup_auto_collapse(self):
        """初始化自动折叠定时器"""
        box = self.box
        box._auto_timer = QTimer(box)
        box._auto_timer.setSingleShot(True)
        box._auto_timer.timeout.connect(self.check_auto_collapse)

    def check_auto_collapse(self):
        """检查并执行自动折叠"""
        box = self.box
        if box._pinned:
            return
        if not box._hovered and not box._collapsed:
            self.request_collapse_state(True, "AUTO_COLLAPSE")

    def _suspend_auto_collapse(self):
        """暂停所有自动收起定时器"""
        box = self.box
        box._auto_timer.stop()
        if hasattr(box, '_drawer_collapse_timer') and box._drawer_collapse_timer:
            box._drawer_collapse_timer.stop()
        if hasattr(box, '_drawer_hover_timer') and box._drawer_hover_timer:
            box._drawer_hover_timer.stop()

    def _resume_auto_collapse(self):
        """恢复自动收起定时器"""
        box = self.box
        if box._hovered:
            return
        if box._display_mode == "drawer":
            if not box._pinned and not box._collapsed:
                box._drawer_collapse_timer.start(box._drawer_collapse_delay)
        elif not box._pinned and not box._dragging:
            box._auto_timer.start(box.AUTO_COLLAPSE_DELAY_MS)

    # ---- 配置持久化 ----

    def _save_box_config(self):
        """同步当前状态到 config 模型，通过管理器防抖写入"""
        box = self.box
        if box.manager and hasattr(box.manager, 'boxes_config'):
            for bc in box.manager.boxes_config.boxes:
                if bc.id == box.config.id:
                    bc.display_mode = box._display_mode
                    bc.view_state = box._view_state
                    bc.edge = box._edge
                    bc.pinned = box._pinned
                    if self.is_effectively_collapsed():
                        bc.size.width, bc.size.height = box._saved_expanded_size
                    break
            box.manager.request_save()

    # ---- 初始排布 ----

    def post_init_layout(self):
        """初始化收尾：在 setup_ui/widget 就绪后执行"""
        box = self.box
        box._collapsed_width = self.compute_collapsed_width()
        self.apply_state()
        box._apply_view_state()
        box.refresh_files()
        if self.is_effectively_collapsed():
            self._force_collapsed_window_geometry("post_init")
