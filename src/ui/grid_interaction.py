"""Keyboard shortcuts and creation commands for a file grid."""

from datetime import datetime
import os

from PySide6.QtCore import QEvent, QObject, QRect, QSize, QTimer, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage, QImageReader, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QApplication, QDialog, QInputDialog, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QVBoxLayout,
)

from src.core.file_ops import safe_copy
from src.core.safety import _is_valid_filename, generate_safe_path
from src.ui.status_feedback import show_status
from src.utils.paths import safe_join


class _FilenameEditor(QLineEdit):
    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.close()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)


class GridInteraction(QObject):
    def __init__(self, grid):
        super().__init__(grid)
        self.grid = grid
        self._editor = None
        self._peek_card = None
        self._peek_target = None
        self._peek_timer = QTimer(self)
        self._peek_timer.setSingleShot(True)
        self._peek_timer.setInterval(350)
        self._peek_timer.timeout.connect(self._show_peek)
        listing = grid.list_widget
        listing.setMouseTracking(True)
        listing.viewport().setMouseTracking(True)
        listing.installEventFilter(self)
        listing.viewport().installEventFilter(self)
        listing.verticalScrollBar().valueChanged.connect(self._close_editor)
        listing.horizontalScrollBar().valueChanged.connect(self._close_editor)
        if hasattr(grid, "context_menu_opened"):
            grid.context_menu_opened.connect(self._hide_peek)

    def _hide_peek(self):
        self._peek_timer.stop()
        self._peek_target = None
        if self._peek_card is not None:
            self._peek_card.hide()

    def _show_peek(self):
        if not self._peek_target or self._editor is not None:
            return
        path, rect = self._peek_target
        if self._peek_card is None:
            from src.ui.file_peek_card import FilePeekCard

            self._peek_card = FilePeekCard()
        self._peek_card.show_for(path, rect)

    def eventFilter(self, watched, event):
        etype = event.type()
        if etype in (QEvent.Wheel, QEvent.Resize, QEvent.Hide):
            self._close_editor()
            self._hide_peek()
        elif etype in (QEvent.Leave, QEvent.MouseButtonPress, QEvent.FocusOut):
            self._hide_peek()
        elif etype == QEvent.MouseMove and watched is self.grid.list_widget.viewport():
            if self._editor is not None or event.buttons() != Qt.NoButton:
                self._hide_peek()
            else:
                listing = self.grid.list_widget
                item = listing.itemAt(event.position().toPoint())
                path = item.data(Qt.UserRole) if item is not None else None
                if not path:
                    self._hide_peek()
                elif not self._peek_target or self._peek_target[0] != path:
                    self._hide_peek()
                    vp_rect = listing.visualItemRect(item)
                    top_left = listing.viewport().mapToGlobal(vp_rect.topLeft())
                    self._peek_target = (path, QRect(top_left, vp_rect.size()))
                    self._peek_timer.start()

        if etype == QEvent.KeyPress:
            self._hide_peek()
            if event.matches(QKeySequence.Paste) or (
                event.modifiers() & Qt.ControlModifier and event.key() == Qt.Key_V
            ):
                if self.paste_from_clipboard():
                    return True
            if event.key() in (Qt.Key_F2, Qt.Key_Space):
                paths = self.grid.list_widget.selected_paths()
                if len(paths) == 1:
                    if event.key() == Qt.Key_F2:
                        self._inline_rename(paths[0])
                    else:
                        show_preview(self.grid, paths[0])
                    return True
        return False

    def paste_from_clipboard(self) -> bool:
        directory = self.grid._box_dir
        if not directory or not os.path.isdir(directory):
            return False
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return False
        mime = clipboard.mimeData()
        if mime is None:
            return False
        image = clipboard.image() if mime.hasImage() else None
        saved = paste_clipboard_to_dir(directory, mime, image=image)
        if not saved:
            return False
        self.grid.refresh()
        win = self.grid.window()
        mgr = getattr(win, "manager", None) if win is not None else None
        show_status(mgr, f"已从剪贴板存入 {len(saved)} 项")
        return True

    def _inline_rename(self, path):
        listing = self.grid.list_widget
        item = next((it for it in listing.selectedItems() if it.data(Qt.UserRole) == path),
                    listing.currentItem())
        if item is None:
            return
        self._close_editor()
        listing.scrollToItem(item)
        editor = _FilenameEditor(listing.viewport())
        editor.setAttribute(Qt.WA_DeleteOnClose)
        self._editor = editor
        editor.destroyed.connect(lambda: self._editor_closed(editor))
        editor.setText(os.path.basename(path))
        rect = listing.visualItemRect(item)
        width = min(260, listing.viewport().width())
        editor.setGeometry(max(0, min(rect.left(), listing.viewport().width() - width)),
                           max(0, rect.bottom() - 24), width, 25)
        editor.returnPressed.connect(lambda: self._confirm(path, editor))
        editor.show()
        editor.setFocus()
        stem = os.path.splitext(editor.text())[0]
        editor.setSelection(0, len(stem))

    def _close_editor(self):
        editor, self._editor = self._editor, None
        if editor is not None:
            editor.close()

    def _editor_closed(self, editor):
        if self._editor is editor:
            self._editor = None

    def _confirm(self, path, editor):
        name = editor.text().strip()
        self._close_editor()
        if not _is_valid_filename(name):
            QMessageBox.warning(self.grid, "重命名失败", "请输入有效的文件名。")
            return
        if name != os.path.basename(path):
            self.grid.file_inline_rename_requested.emit(path, name)

    def create(self, folder):
        directory = self.grid._box_dir
        if not os.path.isdir(directory):
            return
        title = "新建文件夹" if folder else "新建文本文档"
        suggested = "新建文件夹" if folder else "新建文本文档.txt"
        name, ok = QInputDialog.getText(self.grid, title, "名称", text=suggested)
        if not ok:
            return
        name = name.strip()
        if name and not folder and not os.path.splitext(name)[1]:
            name += ".txt"
        if not _is_valid_filename(name):
            QMessageBox.warning(self.grid, title, "请输入有效的名称。")
            return
        target = safe_join(directory, name)
        if not target:
            QMessageBox.warning(self.grid, title, "目标路径不安全。")
            return
        try:
            if folder:
                os.mkdir(target)
            else:
                with open(target, "x", encoding="utf-8"):
                    pass
        except OSError as error:
            QMessageBox.warning(self.grid, title, str(error))
            return
        self.grid.refresh()


def paste_clipboard_to_dir(directory: str, mime, image: QImage | None = None) -> list[str]:
    """Persist clipboard files, image, URL, or text into *directory* safely."""
    if not directory or not os.path.isdir(directory) or mime is None:
        return []
    created: list[str] = []
    if mime.hasUrls():
        dir_key = os.path.normcase(os.path.realpath(directory))
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            src = url.toLocalFile()
            if not os.path.isfile(src):
                continue
            if os.path.normcase(os.path.realpath(os.path.dirname(src))) == dir_key:
                continue
            ok, target = safe_copy(src, directory)
            if ok and target:
                created.append(target)
        return created

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if mime.hasImage() and image is not None and not image.isNull():
        target = generate_safe_path(directory, f"截图_{stamp}.png")
        if image.save(target, "PNG"):
            created.append(target)
        return created

    if mime.hasText():
        raw = mime.text()
        stripped = raw.strip()
        if not stripped:
            return created
        is_single_url = (
            "\n" not in stripped and "\r" not in stripped
            and stripped.lower().startswith(("http://", "https://"))
        )
        if is_single_url:
            target = generate_safe_path(directory, f"链接_{stamp}.url")
            content = f"[InternetShortcut]\nURL={stripped}\n"
        else:
            target = generate_safe_path(directory, f"剪贴板_{stamp}.txt")
            content = raw
        with open(target, "w", encoding="utf-8") as stream:
            stream.write(content)
        created.append(target)
    return created


def show_preview(grid, path):
    dialog = QDialog(grid.window())
    dialog.setWindowTitle(os.path.basename(path))
    dialog.resize(530, 420)
    layout = QVBoxLayout(dialog)
    label = QLabel()
    label.setAlignment(Qt.AlignCenter)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    layout.addWidget(label, 1)
    if not os.path.isfile(path):
        label.setText("可用系统应用打开该项目。")
    else:
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        size = reader.size()
        if reader.canRead() and size.isValid():
            reader.setScaledSize(size.scaled(QSize(500, 350), Qt.KeepAspectRatio))
            image = reader.read()
            if not image.isNull():
                label.setPixmap(QPixmap.fromImage(image))
        pixmap = label.pixmap()
        if pixmap is None or pixmap.isNull():
            text = _read_preview_text(path)
            if text is None:
                label.setText("此格式可用系统应用打开。")
            else:
                editor = QPlainTextEdit(text)
                editor.setReadOnly(True)
                layout.replaceWidget(label, editor)
                label.hide()
                label.deleteLater()
    open_button = QPushButton("在系统应用中打开")
    open_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(path)))
    layout.addWidget(open_button)
    dialog.exec()
    dialog.deleteLater()


def _read_preview_text(path):
    if os.path.splitext(path)[1].casefold() in {".txt", ".md", ".log", ".csv", ".json"}:
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as stream:
                text = stream.read(3001)
            return text if len(text) <= 3000 else text[:3000] + "\n…（预览到此为止）"
        except OSError:
            return None
    return None
