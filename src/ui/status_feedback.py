"""轻量、非阻塞的用户状态反馈。"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import QApplication, QLabel
from shiboken6 import isValid

_active_status_label: QLabel | None = None


def _fade_and_close(label: QLabel) -> None:
    if not isValid(label):
        return
    anim = QPropertyAnimation(label, b"windowOpacity", label)
    anim.setDuration(150)
    anim.setStartValue(label.windowOpacity())
    anim.setEndValue(0.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.finished.connect(lambda: isValid(label) and label.close())
    label._fade_anim = anim
    anim.start()


def show_status(message: str, level: str = "success", timeout_ms: int = 2200):
    """显示短暂状态提示；没有 QApplication 时安全跳过。"""
    global _active_status_label
    app = QApplication.instance()
    if not app or not message:
        return None

    if _active_status_label is not None and isValid(_active_status_label):
        _active_status_label.close()
    _active_status_label = None

    host = app.activeWindow()
    label = QLabel()
    label.setWindowFlag(Qt.ToolTip)
    label.setAttribute(Qt.WA_DeleteOnClose)
    colors = {
        "success": ("#1f7a4d", "#e8f7ef"),
        "warning": ("#8a5a00", "#fff6db"),
        "error": ("#a12622", "#fdeceb"),
    }
    foreground, background = colors.get(level, colors["success"])
    label.setStyleSheet(
        f"QLabel{{color:{foreground};background:{background};"
        "border:1px solid rgba(0,0,0,35);border-radius:8px;"
        "padding:7px 12px;font-size:12px;}}"
    )
    label.setText(message)
    label.adjustSize()

    if host:
        rect = host.rect()
        point = host.mapToGlobal(rect.bottomRight())
        label.move(point.x() - label.width() - 16, point.y() - label.height() - 16)
    else:
        screen = app.primaryScreen()
        if screen:
            rect = screen.availableGeometry()
            label.move(
                rect.right() - label.width() - 16,
                rect.bottom() - label.height() - 16,
            )

    label.show()
    _active_status_label = label
    timer = QTimer(label)
    timer.setSingleShot(True)
    timer.timeout.connect(lambda: _fade_and_close(label))
    timer.start(timeout_ms)
    return label
