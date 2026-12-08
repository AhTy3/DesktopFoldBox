"""
BaseManagerDialog — 管理器对话框基类
减少 TrashManagerDialog / PendingManagerDialog / RecentOperationsDialog 重复代码
"""

import os
from typing import Optional

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QMessageBox, QApplication,
)
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from shiboken6 import isValid

from src.ui.status_feedback import show_status
from src.ui.style_helper import StyleHelper


class BaseManagerDialog(QDialog):
    """管理器对话框基类"""

    def __init__(self, title: str, size: tuple = (600, 450), parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(*size)
        self.setMinimumSize(400, 300)
        self.setStyleSheet(StyleHelper.dialog_style())

    def _build_header(self, text: str, size: int = 16) -> QLabel:
        """构建标准标题标签"""
        title = QLabel(text)
        title.setStyleSheet(StyleHelper.heading_style(size))
        return title

    def _build_footer(self, extra_buttons: Optional[list] = None) -> QHBoxLayout:
        """构建标准底部按钮栏"""
        layout = QHBoxLayout()

        if extra_buttons:
            for btn in extra_buttons:
                layout.addWidget(btn)

        layout.addStretch()

        btn_refresh = QPushButton("刷新")
        btn_refresh.clicked.connect(self.refresh)
        layout.addWidget(btn_refresh)

        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

        return layout

    def _open_location(self, path: str):
        """打开文件所在目录"""
        if not path:
            QMessageBox.information(self, "提示", "请先选择一个文件")
            return
        if os.path.exists(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
        else:
            QMessageBox.information(self, "提示", "文件已不存在")

    def _copy_path(self, path: str, trigger_btn: Optional[QPushButton] = None):
        """复制路径到剪贴板，并用原地按钮变态 + 轻量提示替代打断式弹窗。"""
        if not path:
            show_status("请先选择一个文件", "warning")
            return
        QApplication.clipboard().setText(path)
        btn = trigger_btn or (
            self.sender() if isinstance(self.sender(), QPushButton) else None
        )
        if btn is not None and isValid(btn):
            self._flash_button(btn, "✓ 已复制")
        else:
            show_status("路径已复制到剪贴板")

    @staticmethod
    def _flash_button(btn: QPushButton, temp_text: str, duration_ms: int = 1200) -> None:
        """按钮原地变态反馈，带令牌防重入与销毁守卫。"""
        orig_text = getattr(btn, "_flash_orig_text", None)
        if orig_text is None:
            orig_text = btn.text()
            btn._flash_orig_text = orig_text
        token = getattr(btn, "_flash_token", 0) + 1
        btn._flash_token = token
        btn.setText(temp_text)

        def _restore():
            if isValid(btn) and getattr(btn, "_flash_token", 0) == token:
                btn.setText(orig_text)

        timer = getattr(btn, "_flash_timer", None)
        if timer is None or not isValid(timer):
            timer = QTimer(btn)
            timer.setSingleShot(True)
            btn._flash_timer = timer
        else:
            timer.stop()
            try:
                timer.timeout.disconnect()
            except RuntimeError:
                pass
        timer.timeout.connect(_restore)
        timer.start(duration_ms)

    def refresh(self):
        """子类必须实现"""
        raise NotImplementedError("子类必须实现 refresh 方法")
