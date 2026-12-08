import os
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QColor
from PySide6.QtWidgets import QLabel, QWidget, QVBoxLayout
from src.ui.style_helper import StyleHelper
from src.ui.thumbnail_cache import request_thumbnail
from src.utils.box_layout import compute_subgrid_name_height


def build_file_item(grid, real_path: str, get_icon_pixmap) -> (QWidget, QPixmap):
    """
    为单个文件创建含 icon_label + name_label 的 widget。
    所有信息从 real_path 派生，禁止猜测路径。
    """
    is_dir = os.path.isdir(real_path)
    display_name = grid._get_display_name(os.path.basename(real_path), is_dir)
    if not display_name:
        display_name = os.path.basename(real_path)

    widget = QWidget()
    widget.setObjectName("fileItem")
    widget.setProperty("real_path", real_path)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(4, 4, 4, 4)
    layout.setSpacing(4)
    layout.setAlignment(Qt.AlignTop)

    # 图标 label — 固定尺寸
    icon_label = QLabel()
    icon_label.setObjectName("fileIcon")
    icon_label.setFixedSize(grid.ICON_SIZE, grid.ICON_SIZE)
    icon_label.setAlignment(Qt.AlignCenter)
    icon_label.setStyleSheet("background:transparent;")

    # 获取图标（绝不返回 null）；走栅格缓存，避免每次刷新重新 pixmap()
    pixmap = get_icon_pixmap(real_path, is_dir, grid.ICON_SIZE)

    # 终极保底 pixmap
    if pixmap.isNull():
        pix = QPixmap(grid.ICON_SIZE, grid.ICON_SIZE)
        pix.fill(QColor(StyleHelper.get_ext_color("")))
        pixmap = pix

    icon_label.setPixmap(pixmap)
    if not is_dir:
        request_thumbnail(real_path, grid.ICON_SIZE, icon_label)
    layout.addWidget(icon_label, 0, Qt.AlignHCenter)

    # 文件名 label：固定子网格行高，水平占满可用列宽避免居中裁剪
    name_label = QLabel()
    name_label.setObjectName("fileName")
    name_label.setAccessibleName(display_name)
    name_label.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
    name_label.setWordWrap(grid._filename_display_mode == "wrap")
    name_label.setStyleSheet(StyleHelper.name_label_style())
    name_label.ensurePolished()
    fm = name_label.fontMetrics()
    name_h = compute_subgrid_name_height(fm.lineSpacing(), grid._filename_lines)
    name_label.setFixedHeight(name_h)
    cell_w = max(grid.ICON_SIZE + 24, grid.list_widget.gridSize().width())
    max_text_w = max(grid.ICON_SIZE + 8, cell_w - 16)
    name_label.setMaximumWidth(max_text_w)

    # 文件名截断
    if grid._filename_display_mode in ("tail", "middle"):
        elide_mode = (Qt.TextElideMode.ElideMiddle
                      if grid._filename_display_mode == "middle"
                      else Qt.TextElideMode.ElideRight)
        name_label.setText(fm.elidedText(display_name, elide_mode, max_text_w - 2))
    else:
        name_label.setText(display_name)
    layout.addWidget(name_label)

    widget.setLayout(layout)
    # 让鼠标事件穿透到 QListWidget
    widget.setAttribute(Qt.WA_TransparentForMouseEvents)
    return widget, pixmap
