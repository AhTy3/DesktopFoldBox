"""
回收站管理器 — 浏览回收站、恢复到原盒子、恢复到桌面
"""

import os
import logging

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QMessageBox,
)
from PySide6.QtCore import Qt

from src.core.trash_index import reconcile, remove_record, append_record
from src.core.file_ops import move_to_box, safe_move_to_desktop
from src.core.box_model import load_boxes_config
from src.services.history_service import HistoryService
from src.ui.base_dialog import BaseManagerDialog
from src.ui.status_feedback import show_status
from src.ui.style_helper import StyleHelper

logger = logging.getLogger(__name__)


class TrashManagerDialog(BaseManagerDialog):
    """回收站管理器"""

    def __init__(self, root_dir: str, parent=None, history_service: HistoryService = None):
        super().__init__("回收站管理", (600, 450), parent)
        self.root_dir = root_dir
        self.trash_dir = os.path.join(root_dir, ".trash")
        self._records = []
        self._history = history_service or HistoryService()
        self.setup_ui()
        self.refresh()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)

        layout.addWidget(self._build_header("回收站管理", 16))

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

        self.btn_desktop = QPushButton("恢复到桌面")
        self.btn_desktop.setStyleSheet(StyleHelper.primary_button_style())
        self.btn_desktop.clicked.connect(self._restore_to_desktop)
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
        if not os.path.isdir(self.trash_dir):
            self.list_widget.addItem("（回收站目录不存在）")
            return

        # reconcile：移除失效索引
        try:
            self._records = reconcile(self.root_dir)
        except (OSError, ValueError, TypeError, AttributeError) as error:
            logger.exception("读取废纸篓索引失败，原索引已保留")
            self._records = []
            self.list_widget.addItem("（废纸篓索引无法读取或更新）")
            QMessageBox.warning(
                self, "废纸篓索引读取或更新失败",
                f"索引无法读取或更新，原文件已保留。\n\n详情：{error}",
            )
            return

        if not self._records:
            self.list_widget.addItem("（回收站为空）")
            return

        for rec in self._records:
            trash_path = rec.get("trash_path", "")
            original_box = rec.get("original_box", "?")
            fname = os.path.basename(trash_path) if trash_path else "?"
            display = f"[{original_box}] {fname}"
            item = QListWidgetItem(display)
            item.setData(Qt.UserRole, trash_path)
            item.setToolTip(f"原位置: {rec.get('original_path', '')}")
            self.list_widget.addItem(item)

    def _get_selected_record(self) -> (str, dict):
        """返回 (trash_path, record) 或 (None, None)"""
        item = self.list_widget.currentItem()
        if not item:
            QMessageBox.information(self, "提示", "请先选择一个文件")
            return None, None
        trash_path = item.data(Qt.UserRole)
        if not trash_path:
            return None, None
        # 从 _records 查找
        for rec in self._records:
            if rec.get("trash_path") == trash_path:
                return trash_path, rec
        return trash_path, None

    def _do_restore(self, trash_path: str, rec: dict, target_dir: str,
                    box_name: str) -> bool:
        """执行恢复到指定目录"""
        if not os.path.exists(trash_path):
            QMessageBox.warning(self, "恢复失败", "回收站中的文件已不存在")
            self.refresh()
            return False

        success, result = move_to_box(trash_path, target_dir)
        if success:
            warnings = []
            try:
                if not remove_record(self.root_dir, trash_path):
                    warnings.append("废纸篓索引未能更新")
            except (OSError, ValueError, TypeError, AttributeError) as error:
                logger.exception("文件已恢复，但废纸篓索引更新失败")
                warnings.append(f"废纸篓索引未能更新: {error}")
            if self._history.append(
                "restore_from_trash", source=trash_path, target=result, box=box_name
            ) is False:
                warnings.append("操作历史未能保存")
            self.refresh()
            if warnings:
                QMessageBox.warning(
                    self, "恢复完成但记录未保存",
                    f"文件已恢复至: {result}\n" + "；".join(warnings),
                )
            else:
                show_status(f"文件已恢复至: {result}")
            return True
        else:
            QMessageBox.warning(self, "恢复失败", result)
            return False

    def _restore_to_box(self):
        trash_path, rec = self._get_selected_record()
        if not trash_path:
            return

        if rec and rec.get("original_box"):
            box_name = rec["original_box"]
            config = load_boxes_config()
            target_dir = None
            for bc in config.boxes:
                if bc.name == box_name:
                    target_dir = os.path.join(config.root_dir, bc.name)
                    break
            if target_dir and os.path.isdir(target_dir):
                self._do_restore(trash_path, rec, target_dir, box_name)
                return

        # Fallback: 让用户选择盒子
        config = load_boxes_config()
        if not config.boxes:
            QMessageBox.warning(self, "恢复失败", "没有可用的盒子")
            return

        if len(config.boxes) == 1:
            box_name = config.boxes[0].name
        else:
            from PySide6.QtWidgets import QInputDialog
            names = [b.name for b in config.boxes]
            box_name, ok = QInputDialog.getItem(
                self, "选择目标盒子", "恢复到哪个盒子？", names, 0, False
            )
            if not ok or not box_name:
                return

        target_dir = None
        for bc in config.boxes:
            if bc.name == box_name:
                target_dir = os.path.join(config.root_dir, bc.name)
                break

        if not target_dir or not os.path.isdir(target_dir):
            QMessageBox.warning(self, "恢复失败", f"盒子目录不存在: {target_dir}")
            return

        self._do_restore(trash_path, rec, target_dir, box_name)

    def _restore_to_desktop(self):
        trash_path, rec = self._get_selected_record()
        if not trash_path:
            return

        if not os.path.exists(trash_path):
            QMessageBox.warning(self, "恢复失败", "回收站中的文件已不存在")
            self.refresh()
            return

        success, result = safe_move_to_desktop(trash_path)
        if success:
            warnings = []
            try:
                if not remove_record(self.root_dir, trash_path):
                    warnings.append("废纸篓索引未能更新")
            except (OSError, ValueError, TypeError, AttributeError) as error:
                logger.exception("文件已恢复，但废纸篓索引更新失败")
                warnings.append(f"废纸篓索引未能更新: {error}")
            box_name = rec.get("original_box", "?") if rec else "?"
            if self._history.append(
                "restore_from_trash", source=trash_path, target=result, box=box_name
            ) is False:
                warnings.append("操作历史未能保存")
            self.refresh()
            if warnings:
                QMessageBox.warning(
                    self, "恢复完成但记录未保存",
                    f"文件已恢复至桌面: {result}\n" + "；".join(warnings),
                )
            else:
                show_status(f"文件已恢复至桌面: {result}")
        else:
            QMessageBox.warning(self, "恢复失败", result)

    def _on_open_location(self):
        item = self.list_widget.currentItem()
        if not item:
            QMessageBox.information(self, "提示", "请先选择一个文件")
            return
        self._open_location(item.data(Qt.UserRole))

    def _on_copy_path(self):
        item = self.list_widget.currentItem()
        if not item:
            QMessageBox.information(self, "提示", "请先选择一个文件")
            return
        self._copy_path(item.data(Qt.UserRole))
