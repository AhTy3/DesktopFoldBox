"""Preview pending automatic filing rules without changing files."""

import logging
import os

from PySide6.QtCore import QObject, QRunnable, QStandardPaths, Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from src.services.desktop_scanner import DesktopScanner
from src.services.filing_feedback import filing_undo_exclusions
from src.services.scan_scheduler import scan_pool
from src.core.box_model import resolve_box_directory

logger = logging.getLogger(__name__)


class _PreviewSignal(QObject):
    finished = Signal(object)


class _PreviewJob(QRunnable):
    def __init__(self, scanner):
        super().__init__()
        self.scanner = scanner
        self.signal = _PreviewSignal()

    def run(self):
        com = None
        result = None
        try:
            if os.name == "nt":
                import pythoncom

                pythoncom.CoInitialize()
                com = pythoncom
            result = self.scanner.scan_once(preview=True)
        except Exception:
            logger.exception("Automatic filing preview failed")
        finally:
            if com is not None:
                com.CoUninitialize()
            self.signal.finished.emit(result)


def show_filing_preview(parent, root, boxes, remembered, confirm_enable, *, exclusions=()):
    dialog = QDialog(parent)
    dialog.setWindowTitle("自动归纳试运行")
    dialog.resize(630, 380)
    layout = QVBoxLayout(dialog)
    status = QLabel("正在读取桌面…")
    status.setWordWrap(True)
    layout.addWidget(status)
    tree = QTreeWidget()
    tree.setHeaderLabels(["文件", "归纳目标"])
    layout.addWidget(tree)
    buttons = QDialogButtonBox(QDialogButtonBox.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    enable = None
    if confirm_enable:
        enable = buttons.addButton("确认启用", QDialogButtonBox.AcceptRole)
        enable.setEnabled(False)
        enable.clicked.connect(dialog.accept)

    rules = {}
    names = {}
    for box, box_rules in boxes:
        folder = resolve_box_directory(root, box) if root else None
        if folder and box_rules:
            rules[box.id] = (folder, box_rules)
            names[box.id] = box.name
    desktop = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
    scanner = DesktopScanner(desktop, rules, remembered=remembered, exclusions=exclusions)
    scanner._undo_exclusions = filing_undo_exclusions

    active = True

    def show_results(result):
        if not active:
            return
        if result is None or result.error:
            status.setText("无法读取桌面，未执行任何文件操作。")
            return
        for path, box_id in result.planned:
            tree.addTopLevelItem(QTreeWidgetItem([os.path.basename(path), names[box_id]]))
        for conflict in result.conflicts:
            options = ", ".join(names[box_id] for box_id in sorted(conflict.box_ids))
            tree.addTopLevelItem(QTreeWidgetItem([os.path.basename(conflict.path), f"待分类：{options}"]))
        status.setText(f"预计归纳 {len(result.planned)} 个文件，"
                       f"{len(result.conflicts)} 个待分类。试运行未移动任何文件。")
        if enable is not None:
            enable.setEnabled(True)

    job = _PreviewJob(scanner)
    job.signal.finished.connect(show_results, Qt.QueuedConnection)
    scan_pool().start(job)
    try:
        return dialog.exec() == QDialog.Accepted
    finally:
        # Closing the preview must prevent a late job from accessing its widgets.
        active = False
        job.signal.finished.disconnect(show_results)
        dialog.deleteLater()
