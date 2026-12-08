"""
最近操作中心 - 显示最近 20 条操作历史，支持撤回
"""

import os
import logging
from datetime import datetime
from typing import Optional

from PySide6.QtWidgets import (
    QApplication, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QColor

from src.services.history_service import HistoryService
from src.ui.base_dialog import BaseManagerDialog
from src.ui.status_feedback import show_status
from src.ui.style_helper import StyleHelper

logger = logging.getLogger(__name__)

COL_TIME = 0
COL_ACTION = 1
COL_FILE = 2
COL_BOX = 3
COL_STATUS = 4
COL_COUNT = 5

ACTION_LABELS = {
    "move_in": "移入", "move_out": "移出", "move_to_desktop": "移到桌面",
    "auto_filing": "自动归纳",
    "move_between_boxes": "盒间移动", "copy_between_boxes": "盒间复制",
    "rename": "重命名", "box_create": "新建盒子",
    "external_drag_out_pending": "拖出待确认",
    "rollback": "撤回", "copy_in": "复制入", "copy_out": "复制出",
    "shortcut_in": "快捷方式",
}


class RecentOperationsDialog(BaseManagerDialog):
    """最近操作中心"""

    def __init__(self, parent=None, history_service: HistoryService = None):
        super().__init__("最近操作中心", (800, 500), parent)
        self._records = []
        self._history = history_service or HistoryService()
        self.setup_ui()
        self.refresh()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)

        layout.addWidget(self._build_header("最近操作中心", 18))

        self.table = QTableWidget(0, COL_COUNT)
        self.table.setHorizontalHeaderLabels(["时间", "操作", "文件", "来源", "状态", ""])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(COL_TIME, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(COL_ACTION, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(COL_FILE, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(COL_BOX, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(COL_STATUS, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setStyleSheet(StyleHelper.table_style())
        layout.addWidget(self.table)

        extra_btns = [
            self._make_btn("打开目标位置", self._open_target),
            self._make_btn("打开来源位置", self._open_source),
            self._make_btn("复制路径", self._copy_path),
            self._make_btn("撤回此操作", self._revert_action, danger=True),
        ]
        layout.addLayout(self._build_footer(extra_btns))

    def _make_btn(self, text: str, slot, danger: bool = False) -> QPushButton:
        btn = QPushButton(text)
        if danger:
            btn.setStyleSheet(StyleHelper.danger_button_style())
        btn.clicked.connect(slot)
        return btn

    def refresh(self):
        try:
            self._records = self._history.load()
        except (OSError, ValueError, TypeError) as error:
            logger.exception("读取操作历史失败，原文件已保留")
            self._records = []
            self.table.setRowCount(0)
            QMessageBox.warning(
                self, "历史记录读取失败",
                f"操作历史无法读取，原文件已保留。\n\n详情：{error}",
            )
            return
        recent = self._records[-20:]
        self.table.setRowCount(len(recent))
        for row, rec in enumerate(recent):
            timestamp = rec.get("timestamp", "")
            display_time = str(timestamp or "")
            try:
                if isinstance(timestamp, (int, float)) and not isinstance(timestamp, bool):
                    display_time = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
                elif isinstance(timestamp, str) and timestamp:
                    parsed = datetime.fromisoformat(timestamp)
                    if parsed.tzinfo:
                        parsed = parsed.astimezone()
                    display_time = parsed.strftime("%Y-%m-%d %H:%M:%S")
            except (OSError, OverflowError, ValueError):
                pass
            ts_item = QTableWidgetItem(display_time)
            ts_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, COL_TIME, ts_item)

            action = rec.get("action", "")
            self.table.setItem(row, COL_ACTION,
                               QTableWidgetItem(ACTION_LABELS.get(action, action)))

            fname = os.path.basename(rec.get("source", rec.get("target", "")))
            self.table.setItem(row, COL_FILE, QTableWidgetItem(fname))

            self.table.setItem(row, COL_BOX, QTableWidgetItem(rec.get("box", "")))

            status = rec.get("status", "ok")
            st_item = QTableWidgetItem(status)
            st_item.setTextAlignment(Qt.AlignCenter)
            if status != "ok":
                st_item.setForeground(QColor("#F44336"))
            self.table.setItem(row, COL_STATUS, st_item)

            # Store record reference in first column's data
            ts_item.setData(Qt.UserRole, row)

    def _get_selected(self) -> Optional[dict]:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "提示", "请先选择一条记录")
            return None
        idx_item = self.table.item(row, COL_TIME)
        if not idx_item:
            return None
        rec_idx = idx_item.data(Qt.UserRole)
        if rec_idx is None:
            return None
        offset = len(self._records) - self.table.rowCount()
        return self._records[offset + rec_idx]

    def _open_target(self):
        rec = self._get_selected()
        if not rec:
            return
        target = rec.get("target", "")
        if os.path.exists(target):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(target)))
        else:
            QMessageBox.information(self, "提示", "目标文件已不存在")

    def _open_source(self):
        rec = self._get_selected()
        if not rec:
            return
        source = rec.get("source", "")
        if os.path.exists(source):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(source)))
        elif source:
            parent = os.path.dirname(source)
            if os.path.isdir(parent):
                QDesktopServices.openUrl(QUrl.fromLocalFile(parent))
            else:
                QMessageBox.information(self, "提示", "来源位置已不存在")
        else:
            QMessageBox.information(self, "提示", "无来源位置信息")

    def _copy_path(self):
        rec = self._get_selected()
        if not rec:
            return
        path = rec.get("target", rec.get("source", ""))
        if path:
            QApplication.clipboard().setText(path)
            logger.info(f"路径已复制: {path}")

    # ponytail: 固定撤回动作直接分支，避免临时 lambda 分发表。

    def _revert_action(self):
        """尝试撤回选中的操作（策略模式：按操作类型分发）"""
        rec = self._get_selected()
        if not rec:
            return
        action = rec.get("action", "")
        target = rec.get("target", "")
        if not os.path.exists(target):
            QMessageBox.warning(self, "撤回失败", "目标文件已不存在，无法撤回")
            return

        if action in ("move_in", "move_out", "auto_filing"):
            self._revert_to_source_parent(rec, target)
        elif action in ("move_to_desktop", "external_drag_out_pending"):
            self._revert_to_box(rec, target)
        elif action == "rename":
            self._revert_rename(rec, target)
        elif action in ("copy_in", "copy_out"):
            QMessageBox.information(self, "撤回提示", "复制操作不会自动删除副本，可手动处理")
        elif action == "shortcut_in":
            QMessageBox.information(self, "撤回提示", "快捷方式可手动移除")
        else:
            QMessageBox.information(self, "撤回提示", f"操作「{action}」暂不支持撤回")

    def _revert_to_source_parent(self, rec, target):
        """撤回：移回 source 的父目录"""
        parent_dir = os.path.dirname(rec.get("source", ""))
        if not parent_dir or not os.path.isdir(parent_dir):
            QMessageBox.warning(self, "撤回失败", "原始目录已不存在，无法撤回")
            return
        self._do_revert(target, parent_dir, rec)

    def _revert_to_box(self, rec, target):
        """撤回：移回原盒子目录"""
        from src.core.box_model import load_boxes_config
        config = load_boxes_config()
        box_name = rec.get("box", "")
        from src.core.box_model import resolve_named_box_directory

        box_dir = resolve_named_box_directory(config, box_name)
        if not box_dir or not os.path.isdir(box_dir):
            QMessageBox.warning(self, "撤回失败", "原盒子目录已不存在")
            return
        self._do_revert(target, box_dir, rec)

    def _revert_rename(self, rec, target):
        """撤回重命名：改回原名"""
        from src.core.file_ops import safe_rename
        old_name = os.path.basename(rec.get("source", ""))
        success, result = safe_rename(target, old_name)
        if success:
            history_saved = self._history.append(
                "rollback", source=target, target=result,
                box=rec.get("box", ""), reverted_action=rec.get("action", ""),
            )
            self.refresh()
            if history_saved is False:
                QMessageBox.warning(self, "撤回完成但历史未保存", f"文件已撤回至: {result}\n操作历史未能保存。")
            else:
                show_status(f"文件已撤回至: {result}")
        else:
            QMessageBox.warning(self, "撤回失败", result)

    def _do_revert(self, target, dest_dir, rec):
        """执行撤回移动，统一处理结果"""
        from src.core.file_ops import move_to_box
        success, result = move_to_box(target, dest_dir)
        if success:
            status = f"文件已撤回至: {result}"
            if rec.get("action") == "auto_filing":
                from src.services.filing_feedback import file_fingerprint, filing_undo_exclusions

                fingerprint = file_fingerprint(result)
                if fingerprint is None:
                    status += "；无法读取文件状态，可能再次自动归纳"
                elif filing_undo_exclusions.remember(result, fingerprint):
                    status += "；该文件未修改前暂停自动归纳"
                else:
                    status += "；本次运行已暂停归纳，排除记录未能保存，重启后可能重新归纳"
            history_saved = self._history.append(
                "rollback", source=target, target=result,
                box=rec.get("box", ""), reverted_action=rec.get("action", ""),
            )
            self.refresh()
            if history_saved is False:
                QMessageBox.warning(self, "撤回完成但历史未保存", f"{status}\n操作历史未能保存。")
            else:
                show_status(status)
        else:
            QMessageBox.warning(self, "撤回失败", result)
