import os
import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from src.ui.style_helper import StyleHelper


def show_donation(parent):
    """显示赞助二维码"""
    from src.utils.paths import PROJECT_ROOT

    dlg = QDialog(parent)
    dlg.setWindowTitle("赞助作者")
    dlg.setFixedSize(360, 300)
    dlg.setStyleSheet("QDialog{background:white;border-radius:8px;}")

    layout = QVBoxLayout(dlg)
    layout.setSpacing(12)
    layout.setContentsMargins(20, 16, 20, 16)

    title = QLabel("☕ 如果这个软件对你有帮助\n欢迎自愿赞助，支持持续开发")
    title.setAlignment(Qt.AlignCenter)
    title.setStyleSheet(StyleHelper.heading_style(14))
    layout.addWidget(title)

    # PyInstaller 6 的 onedir 资源位于 _internal；开发运行仍从项目根目录读取。
    resource_root = getattr(sys, "_MEIPASS", PROJECT_ROOT)
    alipay_path = os.path.join(resource_root, "donation_alipay.png")
    wechat_path = os.path.join(resource_root, "donation_wechat.png")

    img_row = QHBoxLayout()
    img_row.setSpacing(16)

    has_qr = False
    for path, label_text in [(alipay_path, "支付宝"), (wechat_path, "微信")]:
        if os.path.isfile(path):
            pix = QPixmap(path)
            if not pix.isNull():
                pix = pix.scaled(120, 120, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                container = QWidget()
                container.setFixedWidth(120)
                col = QVBoxLayout(container)
                col.setSpacing(4)
                col.setContentsMargins(0, 0, 0, 0)
                lbl_img = QLabel()
                lbl_img.setPixmap(pix)
                lbl_img.setAlignment(Qt.AlignCenter)
                col.addWidget(lbl_img)
                lbl_text = QLabel(label_text)
                lbl_text.setAlignment(Qt.AlignCenter)
                lbl_text.setStyleSheet(StyleHelper.donation_label_style())
                col.addWidget(lbl_text)
                img_row.addWidget(container)
                has_qr = True

    if has_qr:
        img_row.insertStretch(0)  # 左侧弹性间距
        img_row.addStretch()       # 右侧弹性间距
        layout.addLayout(img_row)
    else:
        placeholder = QLabel("请将收款二维码图片放置于程序目录：\ndonation_alipay.png / donation_wechat.png")
        placeholder.setAlignment(Qt.AlignCenter)
        placeholder.setWordWrap(True)
        placeholder.setStyleSheet(StyleHelper.donation_placeholder_style())
        layout.addWidget(placeholder)

    btn_close = QPushButton("关闭")
    btn_close.setFixedSize(100, 32)
    btn_close.setStyleSheet(StyleHelper.primary_button_style())
    btn_close.clicked.connect(dlg.accept)
    btn_row = QHBoxLayout()
    btn_row.addStretch()
    btn_row.addWidget(btn_close)
    btn_row.addStretch()
    layout.addLayout(btn_row)

    dlg.exec()
