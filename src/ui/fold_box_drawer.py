"""
FoldBoxDrawerHelper — 抽屉模式/动画/显示形态管理

FoldBox 的抽屉组成部件，通过 self.box 访问 FoldBox 实例。
"""

import os
import logging

from PySide6.QtCore import QPropertyAnimation, QEasingCurve, QRect, QTimer
from PySide6.QtWidgets import QApplication

from src.ui.constants import _SIZE_MAX, _EXPANDED_MIN_W, _EXPANDED_MIN_H
from src.ui.style_helper import StyleHelper

logger = logging.getLogger(__name__)

# 抽屉最大尺寸（从 constants.py 导入）


class FoldBoxDrawerHelper:
    """抽屉模式/动画/显示形态管理"""

    EXPAND_DURATION_MS = 220
    COLLAPSE_DURATION_MS = 160
    DRAWER_EXPAND_DURATION_MS = 240
    ANIMATION_SAFETY_MS = 360

    def __init__(self, box):
        self.box = box
        self._drawer_animation = None
        self._defer_file_refresh = False

    # ---- 抽屉动画 ----

    @classmethod
    def motion_duration(cls, expanding: bool, drawer: bool = False) -> int:
        """返回统一动效时长。"""
        if expanding and drawer:
            return cls.DRAWER_EXPAND_DURATION_MS
        return cls.EXPAND_DURATION_MS if expanding else cls.COLLAPSE_DURATION_MS

    @staticmethod
    def motion_easing(expanding: bool):
        """展开柔和减速，收起快速且保持连续。"""
        return QEasingCurve.OutCubic if expanding else QEasingCurve.InOutCubic

    def animate_to_geometry(self, target_width: int = None,
                            target_height: int = None, duration: int = None,
                            expanding: bool = None, drawer: bool = False,
                            target_x: int = None, target_y: int = None) -> bool:
        """从当前几何继续动画，并保证只有最新动画负责收尾。"""
        if self._drawer_animation and self._drawer_animation.state() == QPropertyAnimation.Running:
            old_anim = self._drawer_animation
            self._drawer_animation = None
            old_anim.stop()
            old_anim.deleteLater()
        start_geo = self.box.geometry()
        end_geo = QRect(start_geo)
        if target_width is not None:
            end_geo.setWidth(target_width)
        if target_height is not None:
            end_geo.setHeight(target_height)
        if target_x is not None:
            end_geo.moveLeft(target_x)
        if target_y is not None:
            end_geo.moveTop(target_y)
        if expanding is None:
            expanding = end_geo.width() * end_geo.height() >= start_geo.width() * start_geo.height()
        if duration is None:
            duration = self.motion_duration(expanding, drawer)
        if start_geo == end_geo:
            self._drawer_animation = None
            self._on_animation_finished()
            return False

        anim = QPropertyAnimation(self.box, b"geometry", self.box)
        anim.setDuration(duration)
        anim.setEasingCurve(self.motion_easing(expanding))
        anim.setStartValue(start_geo)
        anim.setEndValue(end_geo)
        anim.finished.connect(lambda a=anim: self._on_animation_finished(a))
        self._drawer_animation = anim
        anim.start()
        return True

    def is_animation_running(self) -> bool:
        """检查抽屉动画是否正在运行"""
        return bool(
            self._drawer_animation
            and self._drawer_animation.state() == QPropertyAnimation.Running
        )

    def _on_animation_finished(self, anim=None):
        """动画完成后的收尾工作"""
        if anim is not None and anim is not self._drawer_animation:
            anim.deleteLater()
            return
        self._drawer_animation = None
        box = self.box
        if box._display_mode == "drawer":
            self._apply_saved_drawer_geometry(animated=False)
        elif box._collapsed:
            box._force_collapsed_window_geometry("anim_finished")
            box._update_resize_handle_visibility()
        else:
            box._update_resize_handle_visibility()
            box._save_expanded_size()
            box._save_box_config()
        if hasattr(box, "_state_mgr"):
            box._state_mgr.on_geometry_animation_finished()
        if anim is not None:
            anim.deleteLater()

    # ---- 抽屉模式定时器 ----

    def setup_drawer_timers(self):
        """初始化抽屉悬停/收起定时器"""
        box = self.box
        box._drawer_hover_timer = QTimer(box)
        box._drawer_hover_timer.setSingleShot(True)
        box._drawer_hover_timer.timeout.connect(self._drawer_hover_expand)
        box._drawer_collapse_timer = QTimer(box)
        box._drawer_collapse_timer.setSingleShot(True)
        box._drawer_collapse_timer.timeout.connect(self._drawer_auto_collapse)

    def _drawer_hover_expand(self):
        """抽屉模式：悬停展开"""
        box = self.box
        if box._display_mode != "drawer":
            return
        if box._collapsed:
            box._state_mgr.request_collapse_state(False, "DRAWER_HOVER_EXPAND")

    def _drawer_auto_collapse(self):
        """抽屉模式：离开自动收起"""
        box = self.box
        if box._display_mode != "drawer":
            return
        if box._pinned:
            return
        if box._hovered:
            return
        if not box._collapsed:
            box._state_mgr.request_collapse_state(True, "DRAWER_AUTO_COLLAPSE")

    # ---- 抽屉几何 ----

    def apply_drawer_geometry(self):
        """沿屏幕边缘过渡到保存的尺寸，保留当前展开状态。"""
        box = self.box
        self._apply_saved_drawer_geometry(
            animated=box.isVisible() and box._drawer_animation_enabled,
        )

    def _get_expanded_drawer_size(self):
        """保存尺寸为唯一端点，仅在屏幕缩小时限制到可用区域。"""
        box = self.box
        # 展开端点以保存尺寸为准；屏幕比例仅在用户修改相关设置时应用一次。
        width, height = box._saved_expanded_size

        screen = box.screen() or QApplication.primaryScreen()
        if not screen:
            return width, height
        geo = screen.availableGeometry()
        return min(width, geo.width()), min(height, geo.height())

    def _apply_saved_drawer_geometry(self, animated=False):
        """抽屉保留用户宽高，并沿所在屏幕边缘展开/收起。"""
        box = self.box
        screen = box.screen() or QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        width, height = self._get_expanded_drawer_size()
        collapsed = box._st_drawer == 'collapsed'
        if collapsed:
            if box._edge in ('left', 'right'):
                width = min(box._drawer_collapsed_size, geo.width())
            else:
                height = min(box._drawer_collapsed_size, geo.height())
        x = max(geo.left(), min(box.config.position.x, geo.right() + 1 - width))
        y = max(geo.top(), min(box.config.position.y, geo.bottom() + 1 - height))
        if box._edge in ('left', 'right'):
            x = geo.left() if box._edge == 'left' else geo.right() + 1 - width
        else:
            y = geo.top() if box._edge == 'top' else geo.bottom() + 1 - height
        origin = box.mapToGlobal(box.rect().topLeft())
        local_x, local_y = box.x() + x - origin.x(), box.y() + y - origin.y()
        box.setMinimumSize(1, 1)
        box.setMaximumSize(_SIZE_MAX, _SIZE_MAX)
        if animated:
            self.animate_to_geometry(width, height, expanding=not collapsed, drawer=True,
                                     target_x=local_x, target_y=local_y)
        else:
            box.setMinimumSize(width, height)
            box.setMaximumSize(width, height)
            box.setGeometry(local_x, local_y, width, height)
            box.config.position.x, box.config.position.y = x, y

    def apply_drawer_adaptive_size(self) -> (int, int):
        """根据屏幕 availableGeometry 计算自适应抽屉尺寸（多屏感知）"""
        box = self.box
        screen = box.screen()
        if not screen:
            screen = QApplication.primaryScreen()
        if not screen:
            return box.config.size.width, box.config.size.height
        geo = screen.availableGeometry()
        sw, sh = geo.width(), geo.height()

        if box._edge in ("left", "right"):
            w = int(sw * box._drawer_height_ratio)
            h = int(sh * box._drawer_width_ratio)
        else:
            w = int(sw * box._drawer_width_ratio)
            h = int(sh * box._drawer_height_ratio)

        w = max(320, min(w, int(sw * 0.7)))
        h = max(160, min(h, int(sh * 0.7)))
        return w, h

    def snap_to_edge(self):
        """吸附时只调整位置和当前收起表面，不覆盖保存的展开尺寸。"""
        self._apply_saved_drawer_geometry(animated=False)

    # ---- 抽屉标签更新 ----

    def update_drawer_tab(self):
        """纯标签更新，不碰状态"""
        box = self.box
        fcount = box._get_file_count()
        box._dt_info.setText(f"{box.config.name} · {fcount}项")
        box._dt_pin.setText("📌" if box._pinned else "")
        box._dt_lock.setText("🔒" if box._locked else "")
        if box.config.id == "inbox" and fcount >= box._inbox_file_threshold:
            box._drawer_tab.setStyleSheet(
                f"QWidget{{background:{StyleHelper.theme().warning_bg};"
                f"border-radius:4px;font-size:11px;font-weight:600;padding:2px 6px;}}"
            )
        else:
            box._drawer_tab.setStyleSheet(
                f"QWidget{{background:{StyleHelper.theme().tab_bg};"
                f"border-radius:4px;font-size:11px;font-weight:600;padding:2px 6px;}}"
            )

    def sync_surface_visibility(self):
        """委托 box._apply_surface_visibility 处理可见性"""
        self.box._apply_surface_visibility()

    # ---- 显示形态控制 ----

    def set_display_mode(self, mode: str):
        """切换显示形态：box / drawer"""
        box = self.box
        box._display_mode = mode
        box.config.display_mode = mode
        display = ("drawer" if mode == "drawer" else
                   "capsule" if box._view_state == "capsule" else
                   "collapsed" if box._collapsed else "expanded")
        box.dispatch("SET_DISPLAY_MODE", {"display": display})
        self.apply_display_mode()
        box._update_resize_handle_visibility()
        box._save_box_config()

    def apply_display_mode(self):
        """应用显示形态设置"""
        box = self.box
        if box._display_mode == "drawer":
            self.snap_to_edge()
            box._drawer_tab.show()
            box.dispatch("SET_DRAWER_STATE", {
                "state": "collapsed" if box._collapsed else "expanded",
            })
        else:
            box._drawer_tab.hide()
            box.setMinimumSize(_EXPANDED_MIN_W, _EXPANDED_MIN_H)
            box.setMaximumSize(_SIZE_MAX, _SIZE_MAX)
            ew, eh = box._get_expanded_size()
            box.resize(ew, eh)
            box.apply_state()
        self.sync_surface_visibility()
        # ponytail: 组合切换延后到最终形态只重建一次，单独切换仍刷新目录项。
        if not self._defer_file_refresh:
            box.refresh_files()

    def set_edge(self, edge: str):
        """设置贴边位置"""
        box = self.box
        box._edge = edge
        box.config.edge = edge
        if box._display_mode == "drawer":
            self.snap_to_edge()
            box.apply_state()
        box._save_box_config()

    def set_view_state(self, state: str):
        """设置视图状态：capsule / drawer / panel"""
        box = self.box
        if box._view_state == state and box.config.view_state == state:
            return
        box._view_state = state
        box.config.view_state = state
        if box._display_mode == "drawer":
            display = "drawer"
        elif state == "capsule" or box._collapsed:
            display = "capsule" if state == "capsule" else "collapsed"
        else:
            display = "expanded"
        box.dispatch("SET_VIEW_STATE", {"display": display})
        self.apply_view_state()
        box.apply_state()
        box._update_resize_handle_visibility()
        box._save_box_config()

    def apply_view_state(self):
        """应用视图状态（可见性 + 文件数限制，由 set_view_state / apply_state 接管表面可见性）"""
        box = self.box
        box.content_area.show()
        ca_style = StyleHelper.content_area_style()
        if box._view_state == "capsule":
            box._toolbar.hide()
            box.file_grid.hide()
            box.content_area.setStyleSheet(ca_style)
        elif box._view_state == "drawer":
            box._toolbar.hide()
            box.file_grid.show()
            # 0 表示不限制；每次切换视图都重置，避免沿用旧抽屉上限。
            box.file_grid.MAX_VISIBLE = (0 if getattr(box, '_auto_fit_content', False)
                                         else max(0, box._drawer_max_items))
            box.content_area.setStyleSheet(ca_style)
        else:  # panel
            box._update_toolbar_visibility()
            box.file_grid.show()
            box.file_grid.MAX_VISIBLE = box.MAX_VISIBLE_ITEMS
            box.content_area.setStyleSheet(ca_style)
        if not self._defer_file_refresh:
            box.refresh_files()

    # ---- 偏好设置 ----

    def set_drawer_prefs(self, hover_delay: int, collapse_delay: int,
                         collapsed_size: int, max_items: int):
        """设置抽屉偏好参数"""
        box = self.box
        box._drawer_hover_delay = max(50, hover_delay)
        box._drawer_collapse_delay = max(200, collapse_delay)
        box._drawer_collapsed_size = max(20, min(80, collapsed_size))
        box._drawer_max_items = max(0, min(99, max_items))

    def set_drawer_adaptive_prefs(self, auto_size: bool,
                                  width_ratio: float, height_ratio: float):
        """设置抽屉自适应尺寸参数"""
        box = self.box
        changed = (box._drawer_auto_size, box._drawer_width_ratio, box._drawer_height_ratio) != (
            auto_size, max(0.10, min(0.90, width_ratio)), max(0.05, min(0.70, height_ratio)),
        )
        box._drawer_auto_size = auto_size
        box._drawer_width_ratio = max(0.10, min(0.90, width_ratio))
        box._drawer_height_ratio = max(0.05, min(0.70, height_ratio))
        if box._display_mode == "drawer":
            if changed and auto_size and not getattr(box, '_auto_fit_content', False):
                box._saved_expanded_size = self.apply_drawer_adaptive_size()
                box.config.size.width, box.config.size.height = box._saved_expanded_size
                box._save_box_config()
            self.snap_to_edge()
            box.apply_state()

    def set_drawer_animation_enabled(self, enabled: bool):
        """设置抽屉动画开关"""
        self.box._drawer_animation_enabled = enabled

    # ---- Inbox 配置 ----

    def setup_inbox_distribute(self):
        """配置 Inbox 快速分发目标盒子列表"""
        box = self.box
        box._sync_available_boxes()
        if not box.manager or not hasattr(box.manager, 'boxes_config'):
            return
        others = []
        for b in box.manager.boxes_config.boxes:
            if b.id != "inbox" and b.visible:
                d = os.path.join(box.manager.boxes_config.root_dir, b.name)
                if os.path.isdir(d):
                    others.append(b.name)
        if hasattr(box.file_grid, 'set_inbox_boxes'):
            box.file_grid.set_inbox_boxes(others)
