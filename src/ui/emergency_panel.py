"""
EmergencyPanel - 启动救命控制面板

从 desktop_layer.py 提取的独立 QDialog。
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QDialog, QApplication, QMessageBox,
)
from PySide6.QtCore import Qt

from src.ui.style_helper import StyleHelper


class EmergencyPanel(QDialog):
    """启动救命控制面板 — 不依赖托盘的可点击面板"""

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self._manager = manager
        self.setWindowTitle("DesktopFoldBox 控制面板")
        StyleHelper.fit_dialog_to_screen(self, 320, 340, min_width=280, min_height=300)
        self.setWindowFlags(
            Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        self._build_ui()
        self._position_bottom_right()

    def _build_ui(self):
        container = QWidget()
        container.setObjectName("epContainer")
        container.setStyleSheet(StyleHelper.emergency_container_style())
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)

        title = QLabel("🆘 控制面板")
        title.setStyleSheet(StyleHelper.emergency_title_style())
        layout.addWidget(title)

        desc = QLabel("托盘不可用时，通过此面板恢复盒子。")
        desc.setStyleSheet(StyleHelper.emergency_desc_style())
        desc.setWordWrap(True)
        layout.addWidget(desc)

        btn_style = StyleHelper.emergency_primary_btn_style()
        btn_sec_style = StyleHelper.emergency_secondary_btn_style()

        btn_show = QPushButton("显示所有盒子")
        btn_show.setStyleSheet(btn_style)
        btn_show.clicked.connect(self._on_show_all)
        layout.addWidget(btn_show)

        btn_restore = QPushButton("恢复默认布局")
        btn_restore.setStyleSheet(btn_sec_style)
        btn_restore.clicked.connect(self._on_restore_layout)
        layout.addWidget(btn_restore)

        btn_settings = QPushButton("打开设置")
        btn_settings.setStyleSheet(btn_sec_style)
        btn_settings.clicked.connect(self._on_open_settings)
        layout.addWidget(btn_settings)

        btn_regenerate = QPushButton("重新生成默认 4 个盒子")
        btn_regenerate.setStyleSheet(btn_sec_style)
        btn_regenerate.clicked.connect(self._on_regenerate_boxes)
        layout.addWidget(btn_regenerate)

        layout.addSpacing(4)

        btn_quit = QPushButton("退出程序")
        btn_quit.setStyleSheet(StyleHelper.emergency_danger_btn_style())
        btn_quit.clicked.connect(self._on_quit)
        layout.addWidget(btn_quit)

        btn_close = QPushButton("关闭")
        btn_close.setStyleSheet(StyleHelper.emergency_close_btn_style())
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.addWidget(container)

    def _position_bottom_right(self):
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = max(geo.left(), geo.right() - self.width() - 20)
            y = max(geo.top(), geo.bottom() - self.height() - 20)
            self.move(x, y)

    def _on_show_all(self):
        if self._manager:
            self._manager.show_all_boxes()
            # 检查是否有盒子可见
            visible = sum(1 for b in self._manager.boxes if b.isVisible())
            if visible > 0:
                self.accept()  # 自动关闭

    def _on_restore_layout(self):
        if self._manager:
            self._manager.auto_arrange_boxes("default")
            self._manager.show_all_boxes()

    def _on_open_settings(self):
        if self._manager:
            self._manager.show_settings()

    def _on_quit(self):
        """退出程序"""
        if self._manager:
            self._manager.quit_app()

    def _on_regenerate_boxes(self):
        if not self._manager:
            return
        if self._manager.boxes:
            reply = QMessageBox.question(
                self, "确认重新生成",
                "将还原默认的 4 个盒子（不删除已有文件）。\n"
                "已存在的盒子名称将被重新创建。\n继续吗？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
        self._manager._restore_default_boxes()
        self.accept()
