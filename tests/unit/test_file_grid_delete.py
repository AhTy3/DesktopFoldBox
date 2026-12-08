import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QAbstractItemView, QApplication, QListWidgetItem

from src.ui.file_grid import DraggableListWidget


def test_delete_key_emits_selected_paths():
    app = QApplication.instance() or QApplication([])
    widget = DraggableListWidget()
    for name in ("demo.txt", "other.txt"):
        item = QListWidgetItem(name)
        item.setData(Qt.UserRole, rf"D:\box\{name}")
        widget.addItem(item)
    widget.setCurrentItem(widget.item(0))
    spy = QSignalSpy(widget.file_delete_key)

    event = QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Delete, Qt.NoModifier)
    widget.keyPressEvent(event)

    assert spy.count() == 1
    assert spy.at(0)[0] == [r"D:\box\demo.txt"]
    widget.close()
    app.processEvents()


def test_delete_key_collects_all_selected_paths():
    app = QApplication.instance() or QApplication([])
    widget = DraggableListWidget()
    widget.setSelectionMode(QAbstractItemView.ExtendedSelection)
    items = []
    for name in ("a.txt", "b.txt", "c.txt"):
        item = QListWidgetItem(name)
        item.setData(Qt.UserRole, rf"D:\box\{name}")
        widget.addItem(item)
        items.append(item)
    items[0].setSelected(True)
    items[2].setSelected(True)
    spy = QSignalSpy(widget.file_delete_key)

    event = QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Delete, Qt.NoModifier)
    widget.keyPressEvent(event)

    assert spy.count() == 1
    assert set(spy.at(0)[0]) == {r"D:\box\a.txt", r"D:\box\c.txt"}
    widget.close()
    app.processEvents()
