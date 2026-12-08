"""
待确认区管理 - 查看和恢复 .outbox_pending 中的文件
"""

import os
import logging
from typing import Optional

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QMessageBox, QInputDialog,
)
from PySide6.QtCore import Qt

from src.core.file_ops import move_to_box, safe_move_to_desktop
from src.core.box_model import load_boxes_config
from src.services.history_service import HistoryService
from src.ui.base_dialog import BaseManagerDialog
from src.ui.status_feedback import show_status
from src.ui.style_helper import StyleHelper

logger = logging.getLogger(__name__)


class PendingManagerDialog(BaseManagerDialog):
    """待确认区管理"""

    def __init__(self, pending_dir: str, parent=None, history_service: HistoryService = None):
        super().__init__("待确认区管理", (500, 400), parent)
        self.pending_dir = pending_dir
        self._history = history_service or HistoryService()
        self.setup_ui()
        self.refresh()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)

        layout.addWidget(self._build_header("待确认区 - .outbox_pending", 16))

        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet(
            "QListWidget{background:white;border:1px solid #e0e4ea;border-radius:8px;}"
            "QListWidget::item{padding:8px 12px;border-bottom:1px solid #f0f2f5;}"
        )
        layout.addWidget(self.list_widget)

        btn_layout = QHBoxLayout()

        self.btn_restore = QPushButton("恢复到原盒子")
        self.btn_restore.setStyleSheet(StyleHelper.primary_button_style())
        self.btn_restore.clicked.connect(self._restore_to_box)
        btn_layout.addWidget(self.btn_restore)

        self.btn_desktop = QPushButton("移回桌面")
        self.btn_desktop.clicked.connect(self._move_to_desktop)
        btn_layout.addWidget(self.btn_desktop)

        self.btn_open = QPushButton("打开所在目录")
        self.btn_open.clicked.connect(self._on_open_location)
        btn_layout.addWidget(self.btn_open)

        self.btn_copy = QPushButton("复制路径")
        self.btn_copy.clicked.connect(self._on_copy_path)
        btn_layout.addWidget(self.btn_copy)

        layout.addLayout(btn_layout)
        layout.addLayout(self._build_footer())

    def refresh(self):
        self.list_widget.clear()
        if not os.path.isdir(self.pending_dir):
            self.list_widget.addItem("（待确认区目录不存在）")
            return

        entries = sorted(os.scandir(self.pending_dir), key=lambda e: e.name)
        if not entries:
            self.list_widget.addItem("（待确认区为空）")
            return

        for entry in entries:
            item = QListWidgetItem(entry.name)
            item.setData(Qt.UserRole, entry.path)
            item.setToolTip(entry.path)
            self.list_widget.addItem(item)

    def _on_open_location(self):
        path = self._get_selected()
        if path:
            self._open_location(path)

    def _on_copy_path(self):
        path = self._get_selected()
        if path:
            self._copy_path(path)

    def _get_selected(self) -> Optional[str]:
        item = self.list_widget.currentItem()
        if not item:
            QMessageBox.information(self, "提示", "请先选择一个文件")
            return None
        return item.data(Qt.UserRole)

    def _restore_to_box(self):
        path = self._get_selected()
        if not path:
            return

        config = load_boxes_config()
        if not config.boxes:
            QMessageBox.warning(self, "恢复失败", "没有可用的盒子")
            return

        # If only one box, use it
        if len(config.boxes) == 1:
            box_name = config.boxes[0].name
        else:
            names = [b.name for b in config.boxes]
            box_name, ok = QInputDialog.getItem(
                self, "选择目标盒子", "恢复到哪个盒子？", names, 0, False
            )
            if not ok or not box_name:
                return

        from src.core.box_model import resolve_named_box_directory

        box_dir = resolve_named_box_directory(config, box_name)

        if not box_dir or not os.path.isdir(box_dir):
            QMessageBox.warning(self, "恢复失败", f"盒子目录不存在: {box_dir}")
            return

        success, result = move_to_box(path, box_dir)
        if success:
            history_saved = self._history.append(
                "move_in", source=path, target=result,
                box=box_name, status="restored_from_pending",
            )
            self.refresh()
            if history_saved is False:
                QMessageBox.warning(self, "历史记录保存失败", f"文件已恢复到: {result}\n操作历史未能保存。")
            else:
                show_status(f"文件已恢复到: {result}")
        else:
            QMessageBox.warning(self, "恢复失败", result)

    def _move_to_desktop(self):
        path = self._get_selected()
        if not path:
            return

        success, result = safe_move_to_desktop(path)
        if success:
            history_saved = self._history.append(
                "move_to_desktop", source=path, target=result,
                box=".outbox_pending", status="restored",
            )
            self.refresh()
            if history_saved is False:
                QMessageBox.warning(self, "历史记录保存失败", f"文件已移回桌面: {result}\n操作历史未能保存。")
            else:
                show_status(f"文件已移回桌面: {result}")
        else:
            QMessageBox.warning(self, "移回失败", result)
