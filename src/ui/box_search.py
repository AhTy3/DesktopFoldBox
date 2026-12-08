"""Search the file and folder names displayed in all boxes."""

import logging
import os
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QMimeData, QObject, QPoint, QRunnable, QThreadPool, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QCursor, QDesktopServices, QDrag
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QVBoxLayout,
)


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SearchEntry:
    box_id: str
    box_name: str
    path: str
    name: str
    keys: tuple[str, ...]


def index_boxes(boxes):
    from pypinyin import Style, lazy_pinyin

    rows = []
    unreadable = 0
    for box_id, box_name, folder in boxes:
        try:
            with os.scandir(folder) as items:
                for item in items:
                    name = item.name
                    rows.append(SearchEntry(box_id, box_name, item.path, name, (
                        name.casefold(),
                        "".join(lazy_pinyin(name)).casefold(),
                        "".join(lazy_pinyin(name, style=Style.FIRST_LETTER)).casefold(),
                    )))
        except OSError:
            unreadable += 1
    rows.sort(key=lambda entry: (entry.name.casefold(), entry.box_name.casefold()))
    return rows, unreadable


class _IndexSignal(QObject):
    finished = Signal(object)


class _IndexJob(QRunnable):
    def __init__(self, boxes):
        super().__init__()
        self.boxes = boxes
        self.signal = _IndexSignal()

    def run(self):
        try:
            self.signal.finished.emit(index_boxes(self.boxes))
        except Exception:
            logger.exception("Unable to build box search index")
            self.signal.finished.emit(None)


class _DraggableMatchList(QListWidget):
    """Allow dragging matched files directly out of the search popup."""

    def startDrag(self, _supportedActions):
        item = self.currentItem()
        if item is None:
            return
        entry = item.data(Qt.UserRole)
        if entry is None or not os.path.exists(entry.path):
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(entry.path)])
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction)


class BoxSearchDialog(QDialog):
    def __init__(self, manager):
        super().__init__(None, Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.manager = manager
        self.setWindowTitle("跨盒搜索")
        self.resize(580, 360)
        self._entries = []
        self._unreadable = 0
        self._indexing = False
        self._failed = False
        self._job = None
        self._pool = QThreadPool(self)
        self._closing = False
        self._refresh_pending = False

        layout = QVBoxLayout(self)
        self.query = QLineEdit(placeholderText="输入文件名、拼音或首字母")
        self.matches = _DraggableMatchList()
        self.matches.setDragEnabled(True)
        self.matches.setDragDropMode(QAbstractItemView.DragOnly)
        self.detail = QLabel()
        layout.addWidget(self.query)
        layout.addWidget(self.matches)
        layout.addWidget(self.detail)
        self.query.installEventFilter(self)
        self.query.textChanged.connect(self._filter)
        self.query.returnPressed.connect(self._open_current)
        self.matches.itemActivated.connect(self._open)
        self.matches.setContextMenuPolicy(Qt.CustomContextMenu)
        self.matches.customContextMenuRequested.connect(self._context_menu)

    def eventFilter(self, watched, event):
        if (watched is self.query and event.type() == QEvent.KeyPress
                and event.key() in (Qt.Key_Up, Qt.Key_Down) and self.matches.count()):
            step = 1 if event.key() == Qt.Key_Down else -1
            row = max(0, min(self.matches.count() - 1, self.matches.currentRow() + step))
            self.matches.setCurrentRow(row)
            self.matches.scrollToItem(self.matches.currentItem())
            return True
        return super().eventFilter(watched, event)

    def shutdown(self):
        self._closing = True
        self._pool.clear()
        self._pool.waitForDone()

    def open_search(self):
        if self._closing:
            return
        if not self.isVisible():
            self._start_index()
            screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
            if screen:
                self.move(screen.availableGeometry().center() - QPoint(self.width() // 2, self.height() // 2))
        self.show()
        self.raise_()
        self.activateWindow()
        self.query.setFocus()
        self.query.selectAll()

    def _start_index(self):
        if self._indexing:
            self._refresh_pending = True
            return
        self._entries = []
        self._failed = False
        self._indexing = True
        self._filter()
        boxes = tuple((box.config.id, box.config.name, box.box_dir)
                      for box in self.manager.boxes if box.box_dir)
        self._job = _IndexJob(boxes)
        self._job.signal.finished.connect(self._indexed, Qt.QueuedConnection)
        self._pool.start(self._job)

    @Slot(object)
    def _indexed(self, payload):
        self._job = None
        self._indexing = False
        if self._closing:
            return
        if self._refresh_pending:
            self._refresh_pending = False
            self._start_index()
            return
        if payload is None:
            self._failed = True
        else:
            self._entries, self._unreadable = payload
        self._filter()

    def _filter(self):
        self.matches.clear()
        if self._indexing or self._failed:
            self.detail.setText("正在读取盒子…" if self._indexing else "无法读取搜索索引")
            return
        tokens = self.query.text().casefold().split()
        count = 0
        if tokens:
            for entry in self._entries:
                if all(any(token in key for key in entry.keys) for token in tokens):
                    count += 1
                    if count <= 100:
                        item = QListWidgetItem(f"{entry.name}    ·    {entry.box_name}", self.matches)
                        item.setData(Qt.UserRole, entry)
                        item.setToolTip(entry.path)
        if count:
            self.matches.setCurrentRow(0)
        status = f"{count} 个结果" if tokens else "输入关键词开始搜索"
        if count > 100:
            status += "，显示前 100 项"
        if self._unreadable:
            status += f"（{self._unreadable} 个盒子无法读取）"
        self.detail.setText(status)

    def _open_current(self):
        self._open(self.matches.currentItem())

    def _open(self, item):
        if item is None:
            return
        entry = item.data(Qt.UserRole)
        if os.path.exists(entry.path) and QDesktopServices.openUrl(QUrl.fromLocalFile(entry.path)):
            self.close()
        else:
            self.detail.setText("无法打开该文件或文件夹")

    def _context_menu(self, point):
        item = self.matches.itemAt(point)
        if item is None:
            return
        menu = QMenu(self)
        locate = menu.addAction("定位到所在盒子")
        if menu.exec(self.matches.viewport().mapToGlobal(point)) == locate:
            self._locate(item.data(Qt.UserRole))

    def _locate(self, entry):
        box = next((box for box in self.manager.boxes if box.config.id == entry.box_id), None)
        if (box is None or os.path.normcase(box.box_dir) != os.path.normcase(os.path.dirname(entry.path))
                or not os.path.exists(entry.path)):
            self.detail.setText("文件或盒子已移走")
            return
        if not box.config.visible:
            self.manager._show_hidden_box(box.config.id)
        box.show()
        if box._collapsed:
            box.toggle_collapse()
        box.file_grid.set_filter("")
        box.refresh_files()
        items = box.file_grid.list_widget
        for row in range(items.count()):
            item = items.item(row)
            if item.data(Qt.UserRole) == entry.path:
                items.setCurrentItem(item)
                items.scrollToItem(item)
                break
        self.close()
        box.bring_to_front()
