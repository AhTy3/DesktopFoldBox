from typing import Optional
from PySide6.QtCore import QPoint, QPropertyAnimation, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QLabel
from src.ui.style_helper import StyleHelper


class FoldBoxResizeMixin:
    def _finish_snap_animation(self, animation):
        if animation is not self._snap_animation:
            animation.deleteLater()
            return
        self._snap_animation = None
        animation.deleteLater()

    # ---- 缩放边缘检测 ----

    def detect_resize_edge(self, pos_x: int, pos_y: int) -> Optional[str]:
        """检测鼠标位置所在的缩放边缘/角"""
        box = self.box
        if box._locked or not box._resize_enabled or box._collapsed:
            return None
        if pos_y < box.TITLE_HEIGHT:
            return None
        w, h = box.width(), box.height()
        m = box._resize_margin
        on_left = pos_x <= m
        on_right = pos_x >= w - m
        on_top = pos_y <= m
        on_bottom = pos_y >= h - m

        if on_left and on_top:
            return "topleft"
        if on_right and on_top:
            return "topright"
        if on_left and on_bottom:
            return "bottomleft"
        if on_right and on_bottom:
            return "bottomright"
        if on_left:
            return "left"
        if on_right:
            return "right"
        if on_top:
            return "top"
        if on_bottom:
            return "bottom"
        return None

    def cursor_for_edge(self, edge: str):
        """返回边缘对应的光标"""
        if not edge:
            return Qt.ArrowCursor
        cursors = {
            "left": Qt.SizeHorCursor, "right": Qt.SizeHorCursor,
            "top": Qt.SizeVerCursor, "bottom": Qt.SizeVerCursor,
            "topleft": Qt.SizeFDiagCursor, "bottomright": Qt.SizeFDiagCursor,
            "topright": Qt.SizeBDiagCursor, "bottomleft": Qt.SizeBDiagCursor,
        }
        return cursors.get(edge, Qt.ArrowCursor)

    def apply_resize_snap(self):
        """拖动/缩放释放后，应用网格吸附 + 边缘吸附 + 防重叠"""
        box = self.box
        if box._locked or not box._resize_enabled:
            return
        x, y = box.x(), box.y()
        w, h = box.width(), box.height()

        if box._snap_to_grid:
            gs = box._grid_size
            x = round(x / gs) * gs
            y = round(y / gs) * gs

        if box._edge_snap_enabled:
            screen = box.screen() or QApplication.primaryScreen()
            if screen:
                geo = screen.availableGeometry()
                dist = box._edge_snap_distance
                if x <= geo.left() + dist:
                    x = geo.left()
                elif x + w >= geo.right() + 1 - dist:
                    x = geo.right() + 1 - w
                if y <= geo.top() + dist:
                    y = geo.top()
                elif y + h >= geo.bottom() + 1 - dist:
                    y = geo.bottom() + 1 - h

        if box.manager and hasattr(box.manager, 'boxes'):
            for other in box.manager.boxes:
                if other is box or not other.isVisible() or other._locked:
                    continue
                ox, oy = other.x(), other.y()
                ow, oh = other.width(), other.height()
                if x < ox + ow and x + w > ox and y < oy + oh and y + h > oy:
                    x = ox + ow + 16
                    break

        # 平滑动画吸附到目标位置
        new_pos = QPoint(x, y)
        if box.pos() != new_pos:
            old_animation = self._snap_animation
            self._snap_animation = None
            if old_animation is not None:
                old_animation.stop()
                old_animation.deleteLater()
            anim = QPropertyAnimation(box, b"pos", box)
            anim.setDuration(100)
            anim.setStartValue(box.pos())
            anim.setEndValue(new_pos)
            anim.finished.connect(lambda current=anim: self._finish_snap_animation(current))
            self._snap_animation = anim
            anim.start()
        box.config.position.x = x
        box.config.position.y = y

    # ---- 缩放手柄 ----

    def create_resize_handle(self):
        """创建右下角缩放手柄"""
        box = self.box
        handle = QLabel(box)
        handle.setText("◢")
        handle.setFixedSize(16, 16)
        handle.setAlignment(Qt.AlignCenter)
        handle.setStyleSheet(
            f"QLabel{{background:transparent;color:{StyleHelper.theme().text_muted};font-size:12px;}}"
            f"QLabel:hover{{color:{StyleHelper.accent()};}}"
        )
        handle.setCursor(QCursor(Qt.SizeFDiagCursor))
        handle.move(box.width() - 16, box.height() - 16)
        handle.raise_()
        box._resize_handle = handle
        self.update_resize_handle_visibility()

    def update_resize_handle_visibility(self):
        """根据状态显示/隐藏缩放手柄"""
        box = self.box
        handle = getattr(box, '_resize_handle', None)
        if not handle:
            return
        if box._locked or not box._resize_enabled or box._collapsed:
            handle.hide()
        else:
            handle.show()
