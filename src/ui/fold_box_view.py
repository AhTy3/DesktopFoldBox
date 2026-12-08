"""FoldBoxViewHelper — UI 构建与视觉效果。"""

from PySide6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QRect
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtCore import QRectF
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QLineEdit,
    QComboBox,
    QSizePolicy,
)

from src.ui.fold_box_title_bar import FoldBoxTitleBar
from src.ui.style_helper import StyleHelper


class FoldBoxViewHelper:
    """构建 FoldBox 视图并维护纯视觉效果。"""

    def __init__(self, box):
        self.box = box

    def setup_ui(self):
        box = self.box
        box.main_layout = QVBoxLayout(box)
        # 与 paint() 的圆角描边同心：外圈留出透明缓冲，子控件不越过圆角。
        inset = FoldBoxViewHelper.FRAME_INSET
        box.main_layout.setContentsMargins(inset, inset, inset, inset)
        box.main_layout.setSpacing(0)

        box.title_bar = FoldBoxTitleBar(box.config.name, box.config.color, box)
        box.title_bar.setFixedHeight(box.TITLE_HEIGHT)
        box.title_bar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        box.title_bar.collapse_clicked.connect(box.toggle_collapse)
        box.title_bar.pin_clicked.connect(box.toggle_pin)
        box.main_layout.addWidget(box.title_bar)

        box.content_area = QWidget()
        box.content_area.setObjectName("foldBoxContent")
        box.content_area.setStyleSheet(StyleHelper.content_area_style())
        cm = StyleHelper.content_margin()
        content_layout = QVBoxLayout(box.content_area)
        content_layout.setContentsMargins(cm, max(2, cm - 2), cm, cm)
        content_layout.setSpacing(StyleHelper.grid_spacing())

        box._toolbar = QWidget()
        box._toolbar.setStyleSheet("background:transparent;")
        tb_layout = QHBoxLayout(box._toolbar)
        tb_layout.setContentsMargins(4, 2, 4, 2)
        tb_layout.setSpacing(4)

        box.search_input = QLineEdit()
        box.search_input.setPlaceholderText("搜索...")
        box.search_input.setClearButtonEnabled(True)
        box.search_input.setMinimumHeight(24)
        box.search_input.setStyleSheet(StyleHelper.edit_style())
        box.search_input.textChanged.connect(box._on_search_changed)
        tb_layout.addWidget(box.search_input)

        box.sort_combo = QComboBox()
        box.sort_combo.addItems(["名称", "修改时间", "类型", "大小"])
        box.sort_combo.setMinimumHeight(24)
        box.sort_combo.setStyleSheet(StyleHelper.combo_style())
        box.sort_combo.currentIndexChanged.connect(box._on_sort_changed)
        tb_layout.addWidget(box.sort_combo)

        box.btn_refresh_tb = QPushButton("↻")
        box.btn_refresh_tb.setFixedSize(24, 24)
        box.btn_refresh_tb.setStyleSheet(
            f"QPushButton{{background:transparent;border:none;font-size:13px;"
            f"color:{StyleHelper.theme().text_muted};}}"
            f"QPushButton:hover{{color:{StyleHelper.accent()};}}"
        )
        box.btn_refresh_tb.clicked.connect(box.refresh_files)
        tb_layout.addWidget(box.btn_refresh_tb)
        content_layout.addWidget(box._toolbar)

        from src.ui.file_grid import FileGrid

        box.file_grid = FileGrid()
        if box.box_dir:
            box.file_grid.set_directory(box.box_dir)
        box.file_grid.file_double_clicked.connect(box.open_file)
        box.file_grid.file_move_to_desktop_requested.connect(box._on_file_move_to_desktop)
        box.file_grid.file_copy_to_desktop_requested.connect(box._on_file_copy_to_desktop)
        box.file_grid.file_move_to_box_requested.connect(box._on_file_move_to_box)
        box.file_grid.file_copy_to_box_requested.connect(box._on_file_copy_to_box)
        box.file_grid.file_rename_requested.connect(box._on_file_rename)
        box.file_grid.file_inline_rename_requested.connect(box._ops.on_file_rename)
        box.file_grid.file_open_location_requested.connect(box._on_file_open_location)
        box.file_grid.file_copy_path_requested.connect(box._on_file_copy_path)
        box.file_grid.file_show_history_requested.connect(box._on_file_show_history)
        box.file_grid.file_drag_out_pending.connect(box._on_file_drag_out_pending)
        box.file_grid.file_delete_to_trash_requested.connect(box._on_file_delete_to_trash)
        box.file_grid.file_count_changed.connect(box._on_file_count_changed)
        box.file_grid.context_menu_opened.connect(box._state_mgr._suspend_auto_collapse)
        box.file_grid.context_menu_closed.connect(box._state_mgr._resume_auto_collapse)
        content_layout.addWidget(box.file_grid)

        box._drop_hint = QLabel("释放以放入盒子", box.content_area)
        box._drop_hint.setObjectName("dropHint")
        box._drop_hint.setAlignment(Qt.AlignCenter)
        box._drop_hint.setAttribute(Qt.WA_TransparentForMouseEvents)
        box._drop_hint.setStyleSheet(StyleHelper.drop_hint_style())
        box._drop_hint.hide()
        box.main_layout.addWidget(box.content_area)

        box._drawer_tab = QWidget()
        box._drawer_tab.setStyleSheet(
            f"QWidget{{background:{StyleHelper.theme().tab_bg};"
            f"border-radius:4px;font-size:11px;font-weight:600;padding:2px 6px;}}"
        )
        dt_layout = QHBoxLayout(box._drawer_tab)
        dt_layout.setContentsMargins(6, 2, 6, 2)
        dt_layout.setSpacing(4)
        box._dt_pin = QLabel("")
        box._dt_pin.setStyleSheet("background:transparent;color:white;font-size:10px;")
        dt_layout.addWidget(box._dt_pin)
        dt_layout.addStretch()
        box._dt_info = QLabel(box.config.name)
        box._dt_info.setAlignment(Qt.AlignCenter)
        box._dt_info.setStyleSheet(
            "background:transparent;color:white;font-size:11px;font-weight:600;"
        )
        dt_layout.addWidget(box._dt_info)
        dt_layout.addStretch()
        box._dt_lock = QLabel("")
        box._dt_lock.setStyleSheet("background:transparent;color:white;font-size:10px;")
        dt_layout.addWidget(box._dt_lock)
        box._drawer_tab.hide()
        box.main_layout.addWidget(box._drawer_tab)

        if box.config.id == "inbox":
            box._drawer_helper.setup_inbox_distribute()

        box._hover_watch_widgets = (
            box.title_bar,
            box.content_area,
            box.file_grid,
            box.file_grid.list_widget,
            box.search_input,
            box.sort_combo,
        )
        for widget in box._hover_watch_widgets:
            widget.installEventFilter(box)

    def layout_overlays(self):
        """Layout the resize handle and drag hint after a window resize."""
        box = self.box
        if box._resize_handle:
            box._resize_handle.move(box.width() - 16, box.height() - 16)
        if hasattr(box, "_drop_hint"):
            hint_width = min(190, max(120, box.content_area.width() - 40))
            box._drop_hint.adjustSize()
            box._drop_hint.resize(hint_width, max(42, box._drop_hint.height()))
            box._drop_hint.move(
                max(0, (box.content_area.width() - box._drop_hint.width()) // 2),
                max(0, (box.content_area.height() - box._drop_hint.height()) // 2),
            )

    def set_drop_feedback(self, active: bool):
        box = self.box
        box.file_grid.set_empty_state_suppressed(active)
        box._drop_hint.setVisible(bool(active) and box.content_area.isVisible())
        if active:
            box._drop_hint.raise_()

    def start_opacity_animation(
        self, start: float, target: float, duration: int, show_first: bool = False
    ):
        box = self.box
        if box._opacity_animation:
            old_animation = box._opacity_animation
            box._opacity_animation = None
            old_animation.stop()
            old_animation.deleteLater()
        if not box._drawer_animation_enabled:
            box.setWindowOpacity(target)
            if show_first:
                box.show()
            return

        box.setWindowOpacity(start)
        if show_first:
            box.show()
        animation = QPropertyAnimation(box, b"windowOpacity", box)
        animation.setDuration(duration)
        animation.setEasingCurve(QEasingCurve.OutCubic)
        animation.setStartValue(start)
        animation.setEndValue(target)
        animation.finished.connect(
            lambda a=animation, value=target: self.finish_opacity_animation(a, value)
        )
        box._opacity_animation = animation
        animation.start()

    def finish_opacity_animation(self, animation, target: float):
        box = self.box
        if animation is not box._opacity_animation:
            return
        box.setWindowOpacity(target)
        box._opacity_animation = None
        animation.deleteLater()

    def play_entry_animation(self):
        box = self.box
        target = box.windowOpacity()
        self.start_opacity_animation(0.0, target, 180, show_first=True)

    def play_theme_transition(self):
        box = self.box
        target = box.windowOpacity()
        self.start_opacity_animation(target * 0.82, target, 140)

    # 圆角描边距窗口边缘的透明缓冲（逻辑像素）。
    FRAME_INSET = 2

    def frame_rect(self) -> QRect:
        """描边所在的矩形：向内收 FRAME_INSET，并做设备像素对齐。"""
        box = self.box
        m = self.FRAME_INSET
        return QRect(
            m, m,
            max(1, box.width() - 2 * m),
            max(1, box.height() - 2 * m),
        )

    def frame_path(self, rect: QRect = None, radius: int = None):
        """圆角外轮廓路径；子控件与装饰共用这一条，保证只裁在圆角内。"""
        r = self.frame_rect() if rect is None else rect
        cr = StyleHelper.corner_radius() if radius is None else radius
        path = QPainterPath()
        path.addRoundedRect(QRectF(r), float(cr), float(cr))
        return path

    def paint(self, event=None):
        """背景绘制：先在预乘 ARGB 离屏画布上合成，再整张贴到窗口。

        离屏合成让抗锯齿边缘的 alpha 在写入窗口前就已预乘，避免半透明圆角
        在 125%/150% 缩放下被反复混合出黑边或半像素毛刺。
        """
        box = self.box
        dpr = max(1.0, float(box.devicePixelRatioF()))
        w = max(1, int(round(box.width() * dpr)))
        h = max(1, int(round(box.height() * dpr)))
        canvas = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        canvas.setDevicePixelRatio(dpr)
        canvas.fill(Qt.transparent)

        painter = QPainter(canvas)
        try:
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
            self._paint_frame(painter)
        finally:
            painter.end()

        window_painter = QPainter(box)
        try:
            window_painter.drawImage(0, 0, canvas)
        finally:
            window_painter.end()

    def _paint_frame(self, painter):
        """在离屏画布上画阴影 / 描边 / 拖拽高亮。"""
        box = self.box
        cr = StyleHelper.corner_radius()
        r = self.frame_rect()
        if StyleHelper.shadow_enabled():
            sr = QRect(r.x() + 3, r.y() + 3, r.width(), r.height())
            painter.setBrush(QColor(0, 0, 0, StyleHelper.shadow_alpha()))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(sr, cr, cr)
        t = StyleHelper.theme()
        br, bg, bb = StyleHelper.safe_parse_rgb(t.border_color)
        painter.setBrush(QColor(br, bg, bb, 3))
        # 1 逻辑像素描边居中在路径上；边缘由抗锯齿处理，预乘画布避免发灰或黑边。
        painter.setPen(QPen(QColor(br, bg, bb, StyleHelper.border_alpha()), 1))
        painter.drawPath(self.frame_path(r, cr))
        if box._drag_hovered:
            ac = StyleHelper.accent()
            ar, ag, ab = StyleHelper.safe_parse_rgb(ac)
            painter.setPen(QPen(QColor(ar, ag, ab, StyleHelper.active_border_alpha()), 3))
            painter.setBrush(QColor(ar, ag, ab, StyleHelper.active_fill_alpha()))
            painter.drawPath(self.frame_path(r, cr))
