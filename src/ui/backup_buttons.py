"""Settings controls for exporting and restoring a configuration bundle."""

import os
from zipfile import BadZipFile

from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMessageBox, QPushButton

from src.core.config_bundle import UnavailableStorage, export_bundle, queue_restore
from src.ui.status_feedback import show_status


def backup_buttons(parent):
    row = QHBoxLayout()
    export = QPushButton("导出配置备份", parent)
    restore = QPushButton("导入配置备份", parent)
    row.addWidget(export)
    row.addWidget(restore)
    export.clicked.connect(lambda: _export(parent))
    restore.clicked.connect(lambda: _restore(parent))
    return row


def _export(parent):
    target, _ = QFileDialog.getSaveFileName(
        parent, "导出已保存的配置", "DesktopFoldBox-backup.zip", "配置备份 (*.zip)",
    )
    if target:
        try:
            export_bundle(target)
        except (OSError, ValueError, TypeError, BadZipFile) as error:
            QMessageBox.warning(parent, "配置导出失败", str(error))
        else:
            msg = f"配置已导出：{os.path.basename(target)}"
            if hasattr(parent, "_show_status"):
                parent._show_status(msg)
            show_status(msg)


def _restore(parent):
    source, _ = QFileDialog.getOpenFileName(parent, "选择配置备份", "", "配置备份 (*.zip)")
    if not source:
        return
    response = QMessageBox.question(
        parent, "恢复配置",
        "下次启动将恢复布局、设置和主题，自动归纳将保持关闭。"
        "应用会保留恢复前的配置备份。继续吗？",
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
    )
    if response != QMessageBox.Yes:
        return
    try:
        try:
            queue_restore(source)
        except UnavailableStorage:
            replacement = QFileDialog.getExistingDirectory(parent, "选择这台电脑上的盒子存储位置")
            if not replacement:
                return
            queue_restore(source, storage_override=replacement)
    except (OSError, ValueError, TypeError, BadZipFile) as error:
        QMessageBox.warning(parent, "配置导入失败", str(error))
    else:
        msg = "配置已准备好，重启 DesktopFoldBox 后生效"
        if hasattr(parent, "_show_status"):
            parent._show_status(msg)
        show_status(msg, timeout_ms=3200)
