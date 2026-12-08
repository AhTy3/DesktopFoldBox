"""
TrayManager — 系统托盘图标与菜单

从 DesktopManager 提取的系统托盘逻辑。
"""

import logging

from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon, QPixmap, QPainter, QColor, QCursor

from src.ui.style_helper import StyleHelper
from src.version import __version__

logger = logging.getLogger(__name__)


class TrayManager:
    """系统托盘图标与菜单管理"""

    def __init__(self, manager):
        self._mgr = manager
        self.tray_icon: QSystemTrayIcon = None
        self.tray_menu: QMenu = None
        self._overview_action: QAction = None

    def _refresh_overview(self):
        """在用户打开菜单前读取最新盒子缓存，避免显示过期数字。"""
        if not self._overview_action:
            return
        self._overview_action.setText(self._overview_text())

    def _overview_text(self) -> str:
        """返回当前显示状态摘要，复用盒子已刷新数量缓存。"""
        visible_boxes = sum(1 for box in self._mgr.boxes if box.config.visible)
        hidden_boxes = max(0, len(self._mgr.boxes) - visible_boxes)
        total_files = sum(
            getattr(getattr(box, "file_grid", None), "directory_count", 0)
            for box in self._mgr.boxes
        )
        return f"状态：{visible_boxes} 个显示 / {hidden_boxes} 个隐藏，{total_files} 个文件"

    def setup_tray(self):
        """创建系统托盘（P0: 使用实例属性防止 GC，连接 activated 信号）"""
        # 清理旧菜单及其所有子 Action，防止重建时内存泄漏
        if self.tray_icon:
            old_menu = self.tray_icon.contextMenu()
            if old_menu:
                old_menu.clear()
                old_menu.deleteLater()

        pix = QPixmap(32, 32)
        pix.fill(QColor(0, 0, 0, 0))
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(StyleHelper.accent()))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(4, 4, 24, 24, 6, 6)
        p.end()

        self.tray_icon = QSystemTrayIcon(QIcon(pix))
        self.tray_icon.setToolTip(f"DesktopFoldBox v{__version__} - 桌面折叠收纳盒\n作者: AhTy")

        self.tray_menu = QMenu()  # P0: 实例属性，防止 GC

        # 所有 QAction 以 self.tray_menu 为父对象（防止 PySide6 信号 GC）

        def _act(text, slot, parent=self.tray_menu):
            """创建 Tray Action 工厂"""
            a = QAction(text, parent)
            a.triggered.connect(slot)
            parent.addAction(a)
            return a

        self._overview_action = overview = QAction(
            self._overview_text(),
            self.tray_menu,
        )
        overview.setEnabled(False)
        self.tray_menu.addAction(overview)
        self.tray_menu.addSeparator()
        self.tray_menu.aboutToShow.connect(self._refresh_overview)

        _act("📋 最近操作", self._mgr._show_recent_ops)

        _act("跨盒搜索", self._mgr.show_box_search)

        pending_count = self._mgr._get_pending_count()
        pending_label = "📦 待确认区"
        if pending_count > 0:
            pending_label += f" ({pending_count})"
        _act(pending_label, self._mgr._show_pending_manager)

        _act("🗑 回收站管理", self._mgr._show_trash_manager)

        self.tray_menu.addSeparator()

        temp_sec = self._mgr.app_settings.get("temp_show_seconds", 5)
        _act(f"🕐 临时显示所有盒子 ({temp_sec}s)", self._mgr.show_all_boxes_temporarily)

        _act("显示所有盒子", self._mgr.show_all_boxes)
        _act("隐藏所有盒子", self._mgr.hide_all_boxes)
        _act("恢复默认布局", lambda: self._mgr.auto_arrange_boxes("default"))

        # 显示层级子菜单
        z_menu = QMenu("📐 显示层级", self.tray_menu)
        current_z = self._mgr.app_settings.get("z_order_mode", "smart")
        for mode_key, mode_label in [("smart", "智能 (smart)"),
                                      ("desktop", "桌面层 (desktop)"),
                                      ("floating", "浮动置顶 (floating)")]:
            marker = "● " if mode_key == current_z else "○ "
            _act(marker + mode_label, lambda mk=mode_key: self._mgr._set_z_order_mode(mk), z_menu)
        self.tray_menu.addMenu(z_menu)

        # 显示已隐藏的盒子
        hidden_boxes = [b for b in self._mgr.boxes if not b.config.visible]
        if hidden_boxes:
            show_hidden_menu = QMenu("👁 显示隐藏的盒子", self.tray_menu)
            for hb in hidden_boxes:
                _act(hb.config.name, lambda bid=hb.config.id: self._mgr._show_hidden_box(bid), show_hidden_menu)
            self.tray_menu.addMenu(show_hidden_menu)

        # V1.6 整理盒子布局子菜单
        arrange_menu = QMenu("🔲 整理盒子布局", self.tray_menu)
        for ak, al in [("grid", "自动网格排布"),
                       ("left", "左侧抽屉布局"),
                       ("right", "右侧抽屉布局"),
                       ("bottom", "底部抽屉布局"),
                       ("default", "恢复默认布局")]:
            _act(al, lambda v=ak: self._mgr.auto_arrange_boxes(v), arrange_menu)
        self.tray_menu.addMenu(arrange_menu)

        # V1.6 布局预设子菜单
        preset_menu = QMenu("🏠 布局预设", self.tray_menu)
        for pk in ["minimal", "work", "photo", "dev"]:
            pl = self._mgr.PRESETS[pk]["label"]
            _act(pl, lambda v=pk: self._mgr.apply_layout_preset(v), preset_menu)
        self.tray_menu.addMenu(preset_menu)

        self.tray_menu.addSeparator()

        _act("📥 待分类文件", self._mgr.show_pending_conflicts)
        _act("↩ 撤销最近归纳", lambda: self._undo_last_filing())
        _act("📋 复制诊断信息", lambda: self._copy_diagnostics())
        _act("⚙ 设置", self._mgr.show_settings)
        _act("ℹ 关于", self._mgr.show_about)

        self.tray_menu.addSeparator()

        _act("✕ 退出", self._mgr.quit_app)

        self.tray_icon.setContextMenu(self.tray_menu)
        # P0: 连接 activated 信号（左键/双击 = 显示盒子，右键 = 菜单由系统自动处理）
        self.tray_icon.activated.connect(self._on_activated)
        self.tray_icon.show()
        logger.info("系统托盘已创建")

    def show_filing_feedback(self, message: str) -> None:
        """托盘气泡展示自动归纳结果反馈（无副作用，失败仅记日志）。"""
        try:
            if self.tray_icon and self.tray_icon.isVisible():
                self.tray_icon.showMessage(
                    "桌面收纳盒 · 自动归纳",
                    message,
                    QSystemTrayIcon.Information,
                    4000,
                )
        except Exception:
            logger.exception("show_filing_feedback: 托盘气泡失败")

    def _undo_last_filing(self) -> None:
        """撤销最近一次自动归纳，结果以托盘气泡反馈。"""
        ok, msg = self._mgr.undo_last_filing()
        self.show_filing_feedback(f"已撤销：文件已移回 {msg}" if ok else f"撤销失败：{msg}")

    def _copy_diagnostics(self) -> None:
        """一键复制脱敏诊断信息到剪贴板（v1.2.0 批 2）。"""
        try:
            from src.utils.diagnostics import collect_diagnostics

            text = collect_diagnostics(self._mgr)
            QApplication.clipboard().setText(text)
            self.show_filing_feedback("诊断信息已复制到剪贴板")
            logger.info("诊断信息已复制（%d 字符）", len(text))
        except Exception:
            logger.exception("复制诊断信息失败")
            self.show_filing_feedback("诊断信息生成失败，详见日志")

    def _on_activated(self, reason):
        """P0: 托盘图标点击处理
        reason: QSystemTrayIcon.ActivationReason
        """
        from PySide6.QtWidgets import QSystemTrayIcon
        if reason == QSystemTrayIcon.Trigger:  # 左键单击
            self._mgr.show_all_boxes()
        elif reason == QSystemTrayIcon.DoubleClick:  # 双击
            self._mgr.show_all_boxes()
        elif reason == QSystemTrayIcon.Context:  # 右键
            if self.tray_menu:
                self.tray_menu.popup(QCursor.pos())
        elif reason == QSystemTrayIcon.MiddleClick:  # 中键
            pass
