"""
文件网格组件：显示盒子目录中的文件和文件夹
支持 Windows 系统图标、双击打开、拖出到桌面/资源管理器
"""

from src.ui.file_grid_item import build_file_item
import os
import logging
import functools
from typing import List

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QListWidget,
    QListWidgetItem,
    QAbstractItemView,
    QFileIconProvider,
    QLabel,
)
from PySide6.QtCore import Qt, QSize, QMimeData, Signal, QPoint, QFileInfo, QUrl, QTimer
from PySide6.QtGui import (
    QIcon,
    QPixmap,
    QPainter,
    QColor,
    QDrag,
)

logger = logging.getLogger(__name__)

from src.ui.style_helper import StyleHelper
from src.ui.file_grid_menu import FileGridMenu
from src.ui.grid_interaction import GridInteraction
from src.utils.box_layout import (
    compute_cell_height, compute_intrinsic_grid, compute_subgrid_name_height,
)

# ---- 图标缓存（模块级，不缓存 None） ----
_icon_provider = QFileIconProvider()
_debug_icon = False


# Keep icon memory bounded while retaining enough entries for a normal box.
ICON_CACHE_MAXSIZE = 500
# 栅格化位图缓存：每次刷新对每个 item 重新 pixmap() 才是真正的热路径
ICON_PIXMAP_CACHE_MAXSIZE = 500


@functools.lru_cache(maxsize=ICON_CACHE_MAXSIZE)
def _get_file_icon(path: str, is_dir: bool, icon_size: int = 48) -> QIcon:
    """两级获取：QFileIconProvider -> fallback。lru_cache 自动处理缓存命中。"""
    try:
        fi = QFileInfo(path)
        if fi.exists():
            qfi = _icon_provider.icon(fi)
            if qfi and not qfi.isNull():
                return qfi
    except Exception as e:
        if _debug_icon:
            logger.debug(f"A级图标失败: {e}")

    return _make_fallback_icon(path, is_dir, icon_size)


@functools.lru_cache(maxsize=ICON_PIXMAP_CACHE_MAXSIZE)
def _get_file_icon_pixmap(path: str, is_dir: bool, icon_size: int = 48) -> QPixmap:
    """缓存栅格化后的图标位图；尺寸在 key 内，尺寸变化自动失效。"""
    return _get_file_icon(path, is_dir, icon_size).pixmap(icon_size, icon_size)


def _clear_icon_cache():
    _get_file_icon.cache_clear()
    _get_file_icon_pixmap.cache_clear()


def _make_fallback_icon(path: str, is_dir: bool, size: int = 48) -> QIcon:
    """生成备用彩色方块图标，绝不返回 null"""
    try:
        pixmap = QPixmap(size, size)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)

        if is_dir:
            painter.setBrush(QColor(StyleHelper.get_ext_color(".folder")))
            painter.drawRoundedRect(4, 8, size - 8, size - 10, 4, 4)
            painter.setBrush(QColor(StyleHelper.get_ext_color(".folder_tab")))
            painter.drawRect(size // 2 - 6, 4, 12, 6)
        else:
            ext = os.path.splitext(path)[1].lower()
            painter.setBrush(QColor(StyleHelper.get_ext_color(ext)))
            painter.drawRoundedRect(6, 2, size - 12, size - 4, 4, 4)

        painter.end()
        icon = QIcon(pixmap)
        if not icon.isNull():
            return icon
    except Exception as e:
        if _debug_icon:
            logger.debug(f"fallback 图标绘制异常: {e}")

    # 终极保底：无法绘制时返回主题自适应色块
    pix = QPixmap(size, size)
    pix.fill(QColor(StyleHelper.get_ext_color("")))
    return QIcon(pix)


class DraggableListWidget(QListWidget):
    """支持拖拽文件到桌面 + Delete 键回收站的列表组件"""

    file_drag_out = Signal(list)
    file_delete_key = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._drag_start_pos = None
        self._drag_item = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start_pos = event.position().toPoint()
            self._drag_item = self.itemAt(self._drag_start_pos)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton) or not self._drag_item:
            super().mouseMoveEvent(event)
            return

        if self._drag_start_pos:
            delta = (event.position().toPoint() - self._drag_start_pos).manhattanLength()
            if delta < 10:
                super().mouseMoveEvent(event)
                return

        paths = [p for p in self.selected_paths() if os.path.exists(p)]
        if not paths:
            return

        drag = QDrag(self)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in paths])

        pix = self._drag_preview(paths[0])
        drag.setPixmap(pix)
        drag.setHotSpot(QPoint(24, 2))
        drag.setMimeData(mime)

        result = drag.exec(Qt.CopyAction | Qt.MoveAction)
        if result == Qt.MoveAction:
            self.file_drag_out.emit(paths)

    @staticmethod
    def _drag_preview(path: str) -> QPixmap:
        """返回真实文件图标作为拖拽预览，失败时使用透明保底图。"""
        is_dir = os.path.isdir(path)
        icon = _get_file_icon(path, is_dir, 48)
        pix = icon.pixmap(48, 48)
        if not pix.isNull():
            return pix
        fallback = QPixmap(48, 48)
        fallback.fill(QColor(0, 0, 0, 0))
        return fallback

    def mouseReleaseEvent(self, event):
        self._drag_start_pos = None
        self._drag_item = None
        super().mouseReleaseEvent(event)

    def selected_paths(self) -> list:
        """当前选中项的绝对路径；无选中时回退到光标项。"""
        items = self.selectedItems()
        if not items and self.currentItem():
            items = [self.currentItem()]
        paths = []
        for item in items:
            path = item.data(Qt.UserRole)
            if path:
                paths.append(path)
        return paths

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Delete:
            paths = self.selected_paths()
            if paths:
                self.file_delete_key.emit(paths)
                event.accept()
                return
        super().keyPressEvent(event)


class FileGrid(QWidget):
    """文件图标网格（使用 setItemWidget 确保每个 item 都有 icon_label + name_label）"""

    file_double_clicked = Signal(str)
    file_count_changed = Signal(int)
    # 可批量操作：载荷为路径列表
    file_move_to_desktop_requested = Signal(list)
    file_copy_to_desktop_requested = Signal(list)
    file_move_to_box_requested = Signal(list, str)
    file_copy_to_box_requested = Signal(list, str)
    file_drag_out_pending = Signal(list)
    file_delete_to_trash_requested = Signal(list)
    # 单目标操作：载荷为单个路径
    file_rename_requested = Signal(str)
    file_inline_rename_requested = Signal(str, str)
    file_open_location_requested = Signal(str)
    file_copy_path_requested = Signal(str)
    file_show_history_requested = Signal(str)
    context_menu_opened = Signal()
    context_menu_closed = Signal()

    ICON_SIZE = 48
    # 0 表示不限制；只有抽屉视图会临时设置自己的显示上限。
    MAX_VISIBLE = 0

    def __init__(self, parent=None):
        super().__init__(parent)
        self._box_dir = ""
        self._items: List[dict] = []
        self._directory_count = 0
        self._matched_count = 0
        self._rendered_count = 0
        self._filter_restore_scroll = None
        self._filter_restore_selection = None
        self._filter_text = ""
        self._sort_key = "name"
        self._folder_first = True
        self._recent_first = False
        self._inbox_boxes = []
        self._available_boxes = []   # 运行时盒子名列表，替代 load_boxes_config()
        self._hide_extension = True
        self._delete_enabled = True
        self._filename_lines = 2
        self._filename_display_mode = "middle"
        self._debug_mode = False
        self._empty_state_suppressed = False
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(120)
        self._refresh_timer.timeout.connect(self.refresh)
        self._menu_helper = FileGridMenu(self)
        self.setup_ui()
        self.interaction = GridInteraction(self)

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.list_widget = DraggableListWidget()
        self.list_widget.setObjectName("fileGridList")
        self.list_widget.setAccessibleName("盒子文件列表")
        self.list_widget.setViewMode(QListWidget.IconMode)
        self.list_widget.setIconSize(QSize(self.ICON_SIZE, self.ICON_SIZE))
        self.list_widget.setWordWrap(True)
        self.list_widget.setSpacing(6)
        self.list_widget.setResizeMode(QListWidget.Adjust)
        self.list_widget.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_widget.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.list_widget.setStyleSheet(StyleHelper.list_widget_style())
        self.list_widget.itemDoubleClicked.connect(self.on_item_double_clicked)
        self.list_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._show_file_context_menu)
        self.list_widget.file_drag_out.connect(self.file_drag_out_pending.emit)
        self.list_widget.file_delete_key.connect(self.file_delete_to_trash_requested.emit)

        self.empty_label = QLabel("", self)
        self.empty_label.setObjectName("fileGridEmptyState")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setWordWrap(True)
        self.empty_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.empty_label.setStyleSheet(StyleHelper.empty_state_style())
        self.empty_label.hide()

        self.count_status_label = QLabel("共 0 项", self)
        self.count_status_label.setObjectName("fileGridCountStatus")
        self.count_status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.count_status_label.setStyleSheet(
            f"color:{StyleHelper.theme().text_muted};font-size:11px;padding:2px 8px;"
        )

        self._update_grid_size()
        # 仅给 Qt 的等尺寸布局提示；目录扫描、图标与控件创建瓶颈仍待测量。
        self.list_widget.setUniformItemSizes(True)
        layout.addWidget(self.count_status_label)
        layout.addWidget(self.list_widget)

    def _update_grid_size(self):
        """根据真实字体行高和当前可用宽度，按内在网格反算单元尺寸。"""
        name_h = compute_subgrid_name_height(
            self.list_widget.fontMetrics().lineSpacing(), self._filename_lines,
        )
        min_w = self.ICON_SIZE + 24
        grid_h = compute_cell_height(self.ICON_SIZE, name_h)
        avail_w = self.list_widget.viewport().width()
        _, grid_w, grid_h = compute_intrinsic_grid(avail_w, min_w, grid_h, self.list_widget.spacing())
        size = QSize(grid_w, grid_h)
        if size != self.list_widget.gridSize():
            self.list_widget.setGridSize(size)
            if self.list_widget.count() > 0:
                self._refresh_timer.start()

    def refresh_style(self):
        """主题切换后刷新网格、已渲染文件名与图标，不重建文件项。"""
        # 主题换色会改变 fallback 图标配色：先失效缓存，再重设已渲染图标
        _clear_icon_cache()
        self.list_widget.setStyleSheet(StyleHelper.list_widget_style())
        self.empty_label.setStyleSheet(StyleHelper.empty_state_style())
        self.count_status_label.setStyleSheet(
            f"color:{StyleHelper.theme().text_muted};font-size:11px;padding:2px 8px;"
        )
        for index in range(self.list_widget.count()):
            item = self.list_widget.item(index)
            widget = self.list_widget.itemWidget(item)
            if not widget:
                continue
            name_label = widget.findChild(QLabel, "fileName")
            if name_label:
                name_label.setStyleSheet(StyleHelper.name_label_style())
            real_path = item.data(Qt.UserRole)
            icon_label = widget.findChild(QLabel, "fileIcon")
            if icon_label and real_path:
                icon_label.setPixmap(
                    _get_file_icon_pixmap(real_path, os.path.isdir(real_path), self.ICON_SIZE)
                )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_grid_size()
        self.empty_label.setGeometry(self.list_widget.geometry())

    def _set_empty_message(self, message: str):
        self.empty_label.setText(message)
        self.empty_label.setVisible(bool(message) and not self._empty_state_suppressed)
        if message:
            self.empty_label.setGeometry(self.list_widget.geometry())
            self.empty_label.raise_()

    def _update_count_status(self):
        if self.MAX_VISIBLE and self._matched_count > self.MAX_VISIBLE:
            text = (
                f"显示 {self._rendered_count} / 匹配 {self._matched_count} / "
                f"总计 {self._directory_count}"
            )
        else:
            text = f"匹配 {self._matched_count} / 共 {self._directory_count}"
        self.count_status_label.setText(text)

    def set_empty_state_suppressed(self, suppressed: bool):
        self._empty_state_suppressed = bool(suppressed)
        self.empty_label.setVisible(
            bool(self.empty_label.text()) and not self._empty_state_suppressed
        )

    # ---- 创建 item widget ----

    def create_file_item_widget(self, real_path: str):
        return build_file_item(self, real_path, _get_file_icon_pixmap)

    # ---- 显示名计算 ----

    def _get_display_name(self, entry_name: str, is_dir: bool) -> str:
        """根据 _hide_extension 返回显示名"""
        if not self._hide_extension or is_dir:
            return entry_name
        base, ext = os.path.splitext(entry_name)
        if ext.lower() == ".lnk":
            return base
        return base if base else entry_name

    # ---- 确定性刷新 ----

    def set_directory(self, directory: str):
        self._box_dir = directory
        self._filter_restore_scroll = None
        self._filter_restore_selection = None
        self.refresh()

    @property
    def directory_count(self) -> int:
        """真实目录项总数，不受搜索和抽屉显示上限影响。"""
        return self._directory_count

    def refresh(self):
        """
        确定性渲染：读目录 → 过滤排序 → 重建 item，并保留当前选择和滚动位置。
        """
        if self._refresh_timer.isActive():
            self._refresh_timer.stop()
        selected_paths = {
            item.data(Qt.UserRole) for item in self.list_widget.selectedItems()
            if item.data(Qt.UserRole)
        }
        if self._filter_restore_selection is not None:
            selected_paths.update(self._filter_restore_selection)
        current_item = self.list_widget.currentItem()
        current_path = current_item.data(Qt.UserRole) if current_item else None
        vertical_scroll = (
            self._filter_restore_scroll
            if self._filter_restore_scroll is not None
            else self.list_widget.verticalScrollBar().value()
        )
        horizontal_scroll = self.list_widget.horizontalScrollBar().value()
        self.list_widget.clear()
        self._items.clear()
        self._matched_count = 0
        self._rendered_count = 0
        self._set_empty_message("")

        if not self._box_dir or not os.path.isdir(self._box_dir):
            if self._debug_mode:
                logger.debug(f"FileGrid.refresh: 目录不存在 '{self._box_dir}'")
            self._directory_count = 0
            self._set_empty_message("文件夹不存在或不可用")
            self._update_count_status()
            self.file_count_changed.emit(0)
            return

        try:
            entries = list(os.scandir(self._box_dir))
        except (PermissionError, OSError) as e:
            logger.warning("FileGrid.refresh: 无法读取目录 %s: %s", self._box_dir, e)
            self._set_empty_message("无法读取文件夹，请检查访问权限")
            self.count_status_label.setText("读取失败")
            return

        read_count = len(entries)
        self._directory_count = read_count
        if self._debug_mode:
            logger.debug(f"FileGrid.refresh: folder='{self._box_dir}' 读取到 {read_count} 个文件")

        # 搜索过滤
        filter_text = self._filter_text.lower().strip() if self._filter_text else ""
        if filter_text:
            entries = [e for e in entries if filter_text in e.name.lower()]
        self._matched_count = len(entries)

        if not entries:
            message = ("没有匹配的文件" if filter_text
                       else "拖入文件到这里\n开始整理")
            self._set_empty_message(message)
            self._update_count_status()
            self.file_count_changed.emit(self._directory_count)
            if not self._filter_text:
                self._filter_restore_scroll = None
                self._filter_restore_selection = None
            return

        # 排序
        sort_key = self._sort_key or "name"
        try:
            if sort_key == "name":
                entries.sort(key=lambda e: (0 if e.is_dir() else 1, e.name.lower())
                             if self._folder_first else (e.name.lower()))
            elif sort_key == "mtime":
                entries.sort(key=lambda e: (0 if e.is_dir() else 1, e.stat().st_mtime)
                             if self._folder_first else (e.stat().st_mtime),
                             reverse=self._recent_first)
            elif sort_key == "type":
                entries.sort(key=lambda e: (
                    0 if e.is_dir() else 1,
                    os.path.splitext(e.name)[1].lower(),
                    e.name.lower()
                ))
            elif sort_key == "size":
                entries.sort(key=lambda e: (
                    0 if e.is_dir() else 1,
                    e.stat().st_size if not e.is_dir() else 0
                ))
        except OSError:
            pass

        rendered = 0
        render_failures = 0
        restored_current_item = None
        for entry in entries:
            if self.MAX_VISIBLE and rendered >= self.MAX_VISIBLE:
                break
            try:
                # ---- 保留目录项路径，仅转换为绝对路径，不解引用链接 ----
                item_path = os.path.abspath(entry.path)

                # ---- 创建 item ----
                item = QListWidgetItem()
                item.setData(Qt.UserRole, item_path)
                item.setToolTip(f"{os.path.basename(item_path)}\n{item_path}")

                # ---- 创建 widget（内部从路径派生图标+文件名） ----
                widget, pixmap = self.create_file_item_widget(item_path)
                item.setSizeHint(self.list_widget.gridSize())  # 与 grid 对齐防溢出

                # ---- 加入 list_widget ----
                self.list_widget.addItem(item)
                self.list_widget.setItemWidget(item, widget)
                if item_path in selected_paths:
                    item.setSelected(True)
                if item_path == current_path:
                    restored_current_item = item

                # ---- 保留 _items 用于文件数查询 ----
                self._items.append({"path": item_path, "name": os.path.basename(item_path)})

                # ---- 调试日志 ----
                if self._debug_mode:
                    key = (item_path, entry.is_dir(), self.ICON_SIZE)
                    icon_null = "null" if _get_file_icon(item_path, entry.is_dir(), self.ICON_SIZE).isNull() else "ok"
                    pm_null = "null" if pixmap.isNull() else "ok"
                    logger.debug(
                        f"  文件: display={os.path.basename(item_path)} "
                        f"item_path={item_path} "
                        f"cache_key={key} "
                        f"icon={icon_null} pixmap={pm_null}"
                    )

                rendered += 1
            except (OSError, Exception) as e:
                if self._debug_mode:
                    logger.debug(f"  跳过 {entry.name}: {e}")
                render_failures += 1
                continue

        if restored_current_item is not None:
            self.list_widget.setCurrentItem(restored_current_item)
        self.list_widget.verticalScrollBar().setValue(vertical_scroll)
        self.list_widget.horizontalScrollBar().setValue(horizontal_scroll)
        if self._debug_mode:
            logger.debug(f"FileGrid.refresh: 渲染 {rendered}/{read_count} 个 item")
        if rendered == 0:
            self._set_empty_message("文件存在，但暂时无法显示")
        if render_failures:
            self._rendered_count = rendered
            self._update_count_status()
            self.count_status_label.setText(
                f"{self.count_status_label.text()}，{render_failures} 项无法显示"
            )
        else:
            self._rendered_count = rendered
            self._update_count_status()
        self.file_count_changed.emit(self._directory_count)
        if not self._filter_text:
            self._filter_restore_scroll = None
            self._filter_restore_selection = None

    # ---- 右键文件菜单（委托给 FileGridMenu） ----

    def _show_file_context_menu(self, pos: QPoint):
        """委托 FileGridMenu 显示右键菜单"""
        self._menu_helper.show(pos)

    # ---- 双击 ----

    def set_sort_prefs(self, folder_first: bool = True, recent_first: bool = False):
        if (self._folder_first, self._recent_first) == (folder_first, recent_first):
            return
        self._folder_first = folder_first
        self._recent_first = recent_first
        self.refresh()

    def set_filter(self, text: str):
        text = text or ""
        if text == self._filter_text:
            return
        if not self._filter_text and text:
            self._filter_restore_scroll = self.list_widget.verticalScrollBar().value()
            self._filter_restore_selection = {
                item.data(Qt.UserRole) for item in self.list_widget.selectedItems()
                if item.data(Qt.UserRole)
            }
        self._filter_text = text
        self.count_status_label.setText("正在搜索...")
        self._set_empty_message("")
        self._refresh_timer.start()

    def set_inbox_boxes(self, box_names: list):
        self._inbox_boxes = list(box_names)

    def set_available_boxes(self, box_names: list):
        """设置运行时可用的盒子名列表，供「移动到其他盒子」等使用"""
        self._available_boxes = list(box_names)

    def set_display_preferences(self, icon_size: int, filename_lines: int,
                                folder_first: bool, recent_first: bool,
                                filename_display_mode: str, hide_extension: bool):
        """批量应用网格显示设置，并在需要时只刷新一次。"""
        icon_size = max(24, min(96, icon_size))
        filename_lines = max(1, min(3, filename_lines))
        if filename_display_mode not in ("wrap", "tail", "middle"):
            filename_display_mode = self._filename_display_mode

        icon_changed = icon_size != self.ICON_SIZE
        lines_changed = filename_lines != self._filename_lines
        changed = (
            icon_changed or lines_changed
            or (self._folder_first, self._recent_first) != (folder_first, recent_first)
            or filename_display_mode != self._filename_display_mode
            or hide_extension != self._hide_extension
        )
        if not changed:
            return

        self.ICON_SIZE = icon_size
        self._filename_lines = filename_lines
        self._folder_first = folder_first
        self._recent_first = recent_first
        self._filename_display_mode = filename_display_mode
        self._hide_extension = hide_extension
        if icon_changed:
            self.list_widget.setIconSize(QSize(icon_size, icon_size))
            _clear_icon_cache()
        if icon_changed or lines_changed:
            self._update_grid_size()
        self.refresh()

    def set_filename_lines(self, lines: int):
        lines = max(1, min(3, lines))
        if lines == self._filename_lines:
            return
        self._filename_lines = lines
        self._update_grid_size()
        self.refresh()

    def set_filename_display_mode(self, mode: str):
        """设置文件名显示模式: wrap / tail / middle"""
        if mode not in ("wrap", "tail", "middle") or mode == self._filename_display_mode:
            return
        self._filename_display_mode = mode
        self.refresh()

    def set_icon_size(self, size: int):
        size = max(24, min(96, size))
        if size == self.ICON_SIZE:
            return
        self.ICON_SIZE = size
        self.list_widget.setIconSize(QSize(self.ICON_SIZE, self.ICON_SIZE))
        self._update_grid_size()
        _clear_icon_cache()
        self.refresh()

    def set_hide_extension(self, hide: bool):
        if hide == self._hide_extension:
            return
        self._hide_extension = hide
        self.refresh()

    def set_delete_enabled(self, enabled: bool):
        self._delete_enabled = bool(enabled)

    def set_debug_logging(self, enabled: bool):
        """设置是否输出图标/渲染调试日志"""
        self._debug_mode = enabled
        global _debug_icon
        _debug_icon = enabled

    def on_item_double_clicked(self, item: QListWidgetItem):
        path = item.data(Qt.UserRole)
        if path:
            self.file_double_clicked.emit(path)
