"""
BoxVisibilityManager — 盒子可见性、Z 序与悬停管理

从 DesktopManager 提取的显示/隐藏/层级逻辑。
"""

import logging

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

logger = logging.getLogger(__name__)


class BoxVisibilityManager:
    """盒子可见性、Z 序与悬停管理"""

    def __init__(self, manager):
        self._mgr = manager

    def show_all_boxes(self, include_hidden: bool = True):
        """P0: 强制显示所有盒子（带几何钳位和 Z 序提升）"""
        mgr = self._mgr
        if include_hidden:
            mgr._smart_temp_hidden_box_ids = None
        screens = QApplication.screens()
        screen_geometries = [screen.availableGeometry() for screen in screens]
        z_mode = mgr.app_settings.get("z_order_mode", "smart")
        for box in mgr.boxes:
            if not include_hidden and not box.config.visible:
                continue
            # 1. 可见性强制
            if include_hidden:
                box.config.visible = True
            box.show()
            # 2. 恢复当前透明度模式与用户配置
            box._ops.apply_opacity()
            mgr._refresh_box_view_state(box)
            # 3. 几何钳位：如果不在屏幕内，拉回主屏幕
            if screen_geometries:
                bx, by = box.x(), box.y()
                bw, bh = box.width(), box.height()
                intersects_screen = any(
                    bx <= geo.right() and bx + bw - 1 >= geo.left()
                    and by <= geo.bottom() and by + bh - 1 >= geo.top()
                    for geo in screen_geometries
                )
                if not intersects_screen:
                    screen = box.screen() or QApplication.primaryScreen()
                    screen_geo = screen.availableGeometry() if screen else None
                    if screen_geo:
                        if bx > screen_geo.right() - 40 or bx + bw < screen_geo.left() + 40:
                            bx = max(screen_geo.x() + 40,
                                     min(bx, screen_geo.right() - bw - 40))
                        if by > screen_geo.bottom() - 40 or by + bh < screen_geo.top() + 40:
                            by = max(screen_geo.y() + 40,
                                     min(by, screen_geo.bottom() - bh - 40))
                        if (bx, by) != (box.x(), box.y()):
                            if hasattr(box, "move_screen"):
                                box.move_screen(bx, by)
                            else:
                                box.move(bx, by)
                            box.config.position.x = bx
                            box.config.position.y = by
                # 4. 如果 width/height 太小，重置为默认
                min_w = getattr(mgr, 'MIN_BOX_WIDTH', 160)
                min_h = getattr(mgr, 'MIN_BOX_HEIGHT', 100)
                default_w = getattr(mgr, 'DEFAULT_RESET_WIDTH', 360)
                default_h = getattr(mgr, 'DEFAULT_RESET_HEIGHT', 240)
                collapsed_surface = (
                    getattr(box, "_collapsed", False)
                    or getattr(box, "_view_state", "panel") == "capsule"
                    or (
                        getattr(box, "_display_mode", "box") == "drawer"
                        and getattr(box, "_st_drawer", "collapsed") == "collapsed"
                    )
                )
                if not collapsed_surface and (bw < min_w or bh < min_h):
                    new_w = max(bw, default_w)
                    new_h = max(bh, default_h)
                    box.resize(new_w, new_h)
                    if hasattr(box.config, 'size'):
                        box.config.size.width = new_w
                        box.config.size.height = new_h
                # 6. drawer 模式确保标签可见
                if getattr(box, '_display_mode', 'box') == 'drawer':
                    if hasattr(box, '_drawer_tab') and box._drawer_tab:
                        box._drawer_tab.show()
                        box._drawer_helper.snap_to_edge()
                        box.apply_state()
            # 7. raise/bring_to_front per z-order mode
            if z_mode in ("smart", "floating"):
                box.raise_()
                if hasattr(box, 'bring_to_front'):
                    box.bring_to_front()
            elif z_mode == "desktop":
                box.raise_()

        logger.info(f"show_all_boxes: {len(mgr.boxes)} 个盒子")

    def hide_all_boxes(self):
        """隐藏所有盒子"""
        for box in self._mgr.boxes:
            box.hide()

    def show_hidden_box(self, box_id: str):
        """重新显示已隐藏的盒子"""
        mgr = self._mgr
        for box in mgr.boxes:
            if box.config.id == box_id:
                hidden_ids = getattr(mgr, "_smart_temp_hidden_box_ids", None)
                if hidden_ids is not None:
                    hidden_ids.discard(box_id)
                box.config.visible = True
                box.show()
                box.send_to_desktop_layer()
                break
        if mgr.boxes_config:
            for bc in mgr.boxes_config.boxes:
                if bc.id == box_id:
                    bc.visible = True
                    break
            mgr.request_save()

    def apply_z_order_mode(self):
        """将所有盒子的 Z 序模式应用到每个盒子"""
        mgr = self._mgr
        mode = mgr.app_settings.get("z_order_mode", "smart")
        workerw = 0
        if mode == "desktop_widget":
            try:
                from src.desktop.workerw import find_workerw
                workerw = find_workerw()
            except Exception as exc:
                logger.warning("desktop_widget WorkerW lookup failed: %s", exc)
        logger.info("apply_z_order_mode: mode=%s workerw=%s", mode, workerw)
        for box in mgr.boxes:
            box.set_z_order_mode(mode)
            if mode == "desktop_widget" and box.config.visible:
                mgr._refresh_box_view_state(box)
                box.show()
            if mode == "desktop_widget":
                logger.info(
                    "desktop_widget box: id=%s hwnd=%s attached=%s workerw=%s",
                    box.config.id,
                    int(box.winId()),
                    getattr(box, "_workerw_mounted", False),
                    getattr(box, "_workerw_hwnd", 0),
                )
        if mode == "desktop_widget":
            if mgr.boxes:
                QTimer.singleShot(
                    150, mgr.boxes[0],
                    lambda: self.show_all_boxes(include_hidden=False),
                )

    def show_all_boxes_temporarily(self):
        """临时置顶所有盒子（smart 模式），temp_show_seconds 秒后自动回底"""
        mgr = self._mgr
        z_mode = mgr.app_settings.get("z_order_mode", "smart")
        if z_mode != "smart":
            return
        # 重置悬停计数
        mgr._hovered_box_count = 0
        if getattr(mgr, "_smart_temp_hidden_box_ids", None) is None:
            mgr._smart_temp_hidden_box_ids = {
                box.config.id for box in mgr.boxes if not box.isVisible()
            }
        # 确保所有盒子可见
        for box in mgr.boxes:
            if not box.isVisible():
                box.show()
            box.bring_to_front()
        seconds = mgr.app_settings.get("temp_show_seconds", 5)
        mgr._smart_temp_timer.start(seconds * 1000)

    def return_boxes_to_desktop_layer(self):
        """恢复临时展示前的可见状态，并在 smart 模式下将未固定盒子回底。"""
        mgr = self._mgr
        z_mode = mgr.app_settings.get("z_order_mode", "smart")
        mgr._hovered_box_count = 0
        mgr._smart_temp_timer.stop()
        hidden_box_ids = getattr(mgr, "_smart_temp_hidden_box_ids", None) or set()
        for box in mgr.boxes:
            if z_mode == "smart" and not box._pinned:  # 固定展开的盒子不回底
                box.send_to_desktop_layer()
            if box.config.id in hidden_box_ids:
                box.hide()
        mgr._smart_temp_hidden_box_ids = None

    def on_box_hovered(self):
        """smart 模式下鼠标进入盒子：重置回底倒计时"""
        mgr = self._mgr
        if mgr.app_settings.get("z_order_mode", "smart") != "smart":
            return
        was_zero = (mgr._hovered_box_count == 0)
        mgr._hovered_box_count += 1
        if was_zero and mgr._smart_temp_timer.isActive():
            mgr._smart_temp_timer.stop()

    def on_box_unhovered(self):
        """smart 模式下鼠标离开盒子：无盒子悬停时启动回底倒计时"""
        mgr = self._mgr
        if mgr.app_settings.get("z_order_mode", "smart") != "smart":
            return
        mgr._hovered_box_count = max(0, mgr._hovered_box_count - 1)
        if mgr._hovered_box_count == 0 and not mgr._smart_temp_timer.isActive():
            seconds = mgr.app_settings.get("temp_show_seconds", 5)
            mgr._smart_temp_timer.start(seconds * 1000)
