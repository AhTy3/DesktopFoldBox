"""
FoldBoxTitleBar - 盒子标题栏

从 fold_box.py 提取的独立 QWidget。
"""

from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton, QSizePolicy
from PySide6.QtCore import (
    Qt, QRect, QSize, QPoint, Signal, Property, QPropertyAnimation, QEasingCurve,
)
from PySide6.QtGui import QPainter, QColor, QIcon, QPen, QPixmap, QFontMetrics

from src.ui.style_helper import StyleHelper


def _make_control_icon(kind: str, color: str, size: int = 14) -> QIcon:
    """绘制小尺寸标题栏图标，避免平台 emoji 字形差异。"""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)

    if kind == "collapse":
        painter.drawLine(4, 5, 7, 8)
        painter.drawLine(7, 8, 10, 5)
    elif kind == "expand":
        painter.drawLine(4, 8, 7, 5)
        painter.drawLine(7, 5, 10, 8)
    else:
        painter.drawLine(4, 3, 10, 3)
        painter.drawLine(5, 3, 5, 7)
        painter.drawLine(9, 3, 9, 7)
        painter.drawLine(4, 7, 10, 7)
        painter.drawLine(7, 7, 7, 12)

    painter.end()
    return QIcon(pixmap)


class FoldBoxTitleBar(QWidget):
    """盒子标题栏"""

    collapse_clicked = Signal()
    pin_clicked = Signal()
    rename_requested = Signal()

    def __init__(self, name: str, color: str, parent=None):
        super().__init__(parent)
        self._name = name
        self._color = color
        self._pinned = False
        self._expanded = False
        self._file_count = 0
        self._count_enabled = True
        self._count_has_data = False
        self._count_label_visible = False
        self._mode_progress = 0.0
        self._mode_animation = None
        self.setup_ui()

    def setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 8, 0)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignVCenter)

        self.btn_collapse = QPushButton()
        self.btn_collapse.setObjectName("collapseButton")
        self.btn_collapse.setFixedSize(24, 24)
        self.btn_collapse.setIconSize(QSize(14, 14))
        self.btn_collapse.setIcon(_make_control_icon("collapse", StyleHelper.theme().text_muted))
        self.btn_collapse.setToolTip("展开盒子")
        self.btn_collapse.setAccessibleName("展开盒子")
        self.btn_collapse.setStyleSheet(StyleHelper.title_control_button_style())
        self.btn_collapse.clicked.connect(self.collapse_clicked.emit)
        layout.addWidget(self.btn_collapse)

        self.name_label = QLabel(self._name)
        self.name_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.name_label.setMinimumWidth(0)
        self.name_label.setToolTip(self._name)
        self.name_label.setStyleSheet(
            f"font-size:13px;font-weight:600;color:{StyleHelper.theme().text_primary};"
        )
        layout.addWidget(self.name_label, 1)

        self.count_label = QLabel("")
        self.count_label.setStyleSheet(StyleHelper.title_count_badge_style())
        self.count_label.hide()
        layout.addWidget(self.count_label)

        self.btn_pin = QPushButton()
        self.btn_pin.setObjectName("pinButton")
        self.btn_pin.setFixedSize(24, 24)
        self.btn_pin.setIconSize(QSize(14, 14))
        self.btn_pin.setIcon(_make_control_icon("pin", StyleHelper.theme().text_muted))
        self.btn_pin.setToolTip("固定盒子")
        self.btn_pin.setAccessibleName("固定盒子")
        self.btn_pin.setStyleSheet(StyleHelper.title_control_button_style())
        self.btn_pin.clicked.connect(self.pin_clicked.emit)
        layout.addWidget(self.btn_pin)

        self.setStyleSheet(StyleHelper.title_bar_style())

    def set_expanded(self, expanded: bool):
        self._expanded = bool(expanded)
        icon_kind = "expand" if expanded else "collapse"
        self.btn_collapse.setIcon(
            _make_control_icon(icon_kind, StyleHelper.theme().text_muted)
        )
        tooltip = "收起盒子" if expanded else "展开盒子"
        self.btn_collapse.setToolTip(tooltip)
        self.btn_collapse.setAccessibleName(tooltip)

    def set_pinned(self, pinned: bool):
        self._pinned = pinned
        if pinned:
            self.btn_pin.setIcon(_make_control_icon("pin", StyleHelper.danger()))
            self.btn_pin.setStyleSheet(StyleHelper.title_control_button_style(active=True))
            tooltip = "取消固定"
        else:
            self.btn_pin.setIcon(
                _make_control_icon("pin", StyleHelper.theme().text_muted)
            )
            self.btn_pin.setStyleSheet(StyleHelper.title_control_button_style())
            tooltip = "固定盒子"
        self.btn_pin.setToolTip(tooltip)
        self.btn_pin.setAccessibleName(tooltip)

    def set_file_count(self, count: int):
        count = max(0, int(count))
        text = f"{count} 项" if count > 0 else ""
        self._count_has_data = bool(count)
        visible = self._count_enabled and self._count_has_data
        self._file_count = count
        if self.count_label.text() != text:
            self.count_label.setText(text)
        if self._count_label_visible != visible:
            self.count_label.setVisible(visible)
            self._count_label_visible = visible
        self._update_elided_name()

    def set_file_count_text(self, text: str, visible: bool):
        """更新搜索态计数；状态不变时不触发布局重算。"""
        text = str(text or "")
        self._count_has_data = bool(visible)
        visible = self._count_enabled and self._count_has_data
        if self.count_label.text() != text:
            self.count_label.setText(text)
        if self._count_label_visible != visible:
            self.count_label.setVisible(visible)
            self._count_label_visible = visible
        self._update_elided_name()

    def set_count_visible(self, visible: bool):
        """按用户设置显示/隐藏数量徽标，并同步幂等状态。"""
        visible = bool(visible)
        self._count_enabled = visible
        label_visible = visible and self._count_has_data
        if self._count_label_visible != label_visible:
            self.count_label.setVisible(label_visible)
            self._count_label_visible = label_visible
        self._update_elided_name()

    def set_box_name(self, name: str):
        """更新盒子名称并按当前可用宽度省略显示。"""
        self._name = str(name or "")
        self.name_label.setToolTip(self._name)
        self._update_elided_name()

    def _update_elided_name(self):
        avail = self.name_label.width()
        if avail <= 0:
            self.name_label.setText(self._name)
            return
        metrics = QFontMetrics(self.name_label.font())
        elided = metrics.elidedText(self._name, Qt.ElideRight, avail)
        if self.name_label.text() != elided:
            self.name_label.setText(elided)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided_name()

    def refresh_content_style(self):
        """主题切换后刷新标题内容，不覆盖外层透明度样式。"""
        theme = StyleHelper.theme()
        self.name_label.setStyleSheet(
            f"font-size:13px;font-weight:600;color:{theme.text_primary};"
        )
        self.count_label.setStyleSheet(StyleHelper.title_count_badge_style())
        self.set_expanded(self._expanded)
        self.set_pinned(self._pinned)
        self.update()

    def _get_mode_progress(self) -> float:
        return self._mode_progress

    def _set_mode_progress(self, value: float):
        self._mode_progress = max(0.0, min(1.0, float(value)))
        self.update()

    modeProgress = Property(float, _get_mode_progress, _set_mode_progress)

    def animate_mode(self, expanded: bool, animated: bool = True, duration: int = 280):
        """在独角兽态和毁灭态之间平滑过渡标题栏能量结构。"""
        target = 1.0 if expanded else 0.0
        if self._mode_animation is not None:
            self._mode_animation.stop()
            self._mode_animation.deleteLater()
            self._mode_animation = None
        if not animated:
            self._set_mode_progress(target)
            return
        animation = QPropertyAnimation(self, b"modeProgress", self)
        animation.setDuration(max(120, int(duration)))
        animation.setStartValue(self._mode_progress)
        animation.setEndValue(target)
        animation.setEasingCurve(QEasingCurve.InOutCubic)
        animation.finished.connect(lambda a=animation: self._finish_mode_animation(a))
        self._mode_animation = animation
        animation.start()

    def _finish_mode_animation(self, animation):
        if animation is not self._mode_animation:
            return
        self._mode_animation = None
        animation.deleteLater()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        # 装饰只画在盒子圆角轮廓以内，避免顶部左右角露出直角。
        clip = self._clip_path()
        if clip is not None:
            painter.setClipPath(clip)
        painter.setBrush(QColor(self._color))
        painter.setPen(Qt.NoPen)
        r = self.rect()
        painter.drawRoundedRect(QRect(r.x(), r.y(), 4, r.height()), 2, 2)

        # 机械装甲式能量轨：展开时由冷白/蓝灰过渡到红色毁灭模式。
        progress = self._mode_progress
        rail = QColor(95, 177, 224).lighter(112)
        red = QColor(242, 78, 78)
        rail.setRedF(rail.redF() * (1.0 - progress) + red.redF() * progress)
        rail.setGreenF(rail.greenF() * (1.0 - progress) + red.greenF() * progress)
        rail.setBlueF(rail.blueF() * (1.0 - progress) + red.blueF() * progress)
        painter.setPen(QPen(rail, 1.4))
        y = r.bottom() - 2
        painter.drawLine(12, y, r.right() - 12, y)
        if progress > 0.01:
            painter.setPen(QPen(QColor(255, 126, 92, int(190 * progress)), 1.0))
            painter.drawLine(18, 2, 30, 2)
            painter.drawLine(r.right() - 30, 2, r.right() - 18, 2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, int(35 + 45 * progress)))
        painter.drawPolygon(
            [
                QPoint(r.right() - 58, 0),
                QPoint(r.right() - 42, 0),
                QPoint(r.right() - 50, 3),
            ]
        )

    def _clip_path(self):
        """整盒圆角轮廓（含 FRAME_INSET 内缩），与本控件坐标对齐。"""
        box = self.window()
        view = getattr(box, "_view", None)
        if view is None or not hasattr(view, "frame_path"):
            return None
        path = view.frame_path()
        offset = self.mapFrom(box, QPoint(0, 0))
        return path.translated(-offset.x(), -offset.y())

    def mouseDoubleClickEvent(self, event):
        self.parent().toggle_collapse()
