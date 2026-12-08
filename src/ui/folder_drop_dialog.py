"""
FolderDropDialog - 文件夹拖入选择对话框

从 fold_box.py 提取的独立 QDialog。
"""

from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Qt

from src.ui.style_helper import StyleHelper


class FolderDropDialog(QDialog):
    """文件夹拖入选择对话框"""

    MOVE = 1
    SHORTCUT = 2

    def __init__(self, folder_name: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("拖入文件夹")
        StyleHelper.fit_dialog_to_screen(self, 400, 210, min_width=320, min_height=180)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 20)

        title = QLabel(f'文件夹 "{folder_name}" 已拖入')
        title.setWordWrap(True)
        title.setStyleSheet(f"font-size: 15px; font-weight: 600; color: {StyleHelper.theme().text_primary};")
        layout.addWidget(title)

        desc = QLabel("请选择操作方式：")
        desc.setStyleSheet(f"color: {StyleHelper.theme().text_muted}; font-size: 13px; margin: 4px 0 12px;")
        layout.addWidget(desc)

        btn_move = QPushButton("移动文件夹到盒子")
        btn_move.setAutoDefault(False)
        btn_move.setDefault(False)
        btn_move.setMinimumHeight(42)
        btn_move.setStyleSheet(StyleHelper.primary_button_style().replace(
            "padding:8px 16px", "padding:8px 24px;font-size:14px;font-weight:600"
        ).replace("border-radius:6px", "border-radius:8px"))
        btn_move.clicked.connect(lambda: self.done(self.MOVE))
        layout.addWidget(btn_move)

        btn_shortcut = QPushButton("创建快捷入口（保留原文件夹）")
        btn_shortcut.setAutoDefault(False)
        btn_shortcut.setDefault(False)
        btn_shortcut.setMinimumHeight(42)
        btn_shortcut.setStyleSheet(
            f"QPushButton{{background:white;color:{StyleHelper.accent()};"
            f"border:1.5px solid {StyleHelper.accent()};"
            f"border-radius:8px;font-size:14px;}} "
            f"QPushButton:hover{{background:#f0f6ff;}}"
        )
        btn_shortcut.clicked.connect(lambda: self.done(self.SHORTCUT))
        layout.addWidget(btn_shortcut)

        t = StyleHelper.theme()
        self.setStyleSheet(f"QDialog{{background:{t.dialog_bg};border-radius:12px;border:1px solid {t.border_color};}}")
