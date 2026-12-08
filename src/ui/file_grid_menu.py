"""
FileGridMenu — 文件右键菜单构建

从 file_grid.py 拆出的独立菜单逻辑。
"""

import os
import logging

from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QInputDialog, QStyle
from shiboken6 import isValid

from src.ui.style_helper import StyleHelper

logger = logging.getLogger(__name__)


class FileGridMenu:
    """文件网格右键菜单构建器"""

    def __init__(self, grid):
        self.grid = grid

    @staticmethod
    def _standard_icon(name: str) -> QIcon:
        standard_pixmap = getattr(QStyle.StandardPixmap, name, None)
        if standard_pixmap is None:
            return QIcon()
        return QApplication.style().standardIcon(standard_pixmap)

    def build_menu(self, item_or_items) -> QMenu | None:
        """为指定文件项（或选中集合）构建右键菜单，供显示和测试共用。"""
        items = (list(item_or_items)
                 if isinstance(item_or_items, (list, tuple)) else [item_or_items])
        paths = [it.data(Qt.UserRole) for it in items if it.data(Qt.UserRole)]
        if not paths:
            return None
        single = len(paths) == 1
        item = items[0]
        path = paths[0]

        menu = QMenu(self.grid)
        menu.setStyleSheet(StyleHelper.context_menu_style())

        if not single:
            act_count = QAction(f"已选 {len(paths)} 项", menu)
            act_count.setEnabled(False)
            menu.addAction(act_count)
            menu.addSeparator()

        # 1. 打开（仅单选）
        act_open = QAction("打开", menu)
        act_open.setIcon(self._standard_icon("SP_DialogOpenButton"))
        act_open.setEnabled(single)
        act_open.triggered.connect(lambda: self.grid.on_item_double_clicked(item))
        menu.addAction(act_open)

        # 2. 打开所在目录（仅单选）
        act_open_dir = QAction("打开所在目录", menu)
        act_open_dir.setIcon(self._standard_icon("SP_DirOpenIcon"))
        act_open_dir.setEnabled(single)
        act_open_dir.triggered.connect(
            lambda: self.grid.file_open_location_requested.emit(path)
        )
        menu.addAction(act_open_dir)

        menu.addSeparator()

        # 3. 移回桌面
        act_desktop = QAction("移回桌面", menu)
        act_desktop.setIcon(self._standard_icon("SP_DesktopIcon"))
        act_desktop.triggered.connect(
            lambda: self.grid.file_move_to_desktop_requested.emit(paths)
        )
        menu.addAction(act_desktop)

        # 4. 复制到桌面
        act_copy_desktop = QAction("复制到桌面", menu)
        act_copy_desktop.setIcon(self._standard_icon("SP_FileIcon"))
        act_copy_desktop.triggered.connect(
            lambda: self.grid.file_copy_to_desktop_requested.emit(paths)
        )
        menu.addAction(act_copy_desktop)

        # 5. 移动到其他盒子
        act_move_box = QAction("移动到其他盒子...", menu)
        act_move_box.triggered.connect(
            lambda: self._move_to_other_box(paths)
        )
        menu.addAction(act_move_box)

        # 6. 复制到其他盒子
        act_copy_box = QAction("复制到其他盒子...", menu)
        act_copy_box.triggered.connect(
            lambda: self._copy_to_other_box(paths)
        )
        menu.addAction(act_copy_box)

        menu.addSeparator()

        # 7. 重命名（仅单选）
        act_rename = QAction("重命名", menu)
        act_rename.setEnabled(single)
        act_rename.triggered.connect(
            lambda: self.grid.file_rename_requested.emit(path)
        )
        menu.addAction(act_rename)

        # 8. 复制完整路径（仅单选）
        act_copy_path = QAction("复制完整路径", menu)
        act_copy_path.setEnabled(single)
        act_copy_path.triggered.connect(
            lambda: self.grid.file_copy_path_requested.emit(path)
        )
        menu.addAction(act_copy_path)

        # 9. 使用 Windows 原生属性页，行为与资源管理器右键“属性”一致。（仅单选）
        act_properties = QAction("属性", menu)
        act_properties.setIcon(self._standard_icon("SP_FileDialogDetailedView"))
        act_properties.setEnabled(single)
        act_properties.triggered.connect(lambda: self.show_properties(path))
        menu.addAction(act_properties)

        menu.addSeparator()

        # 10. 清空至回收站
        trash_label = "清空至回收站" if single else f"清空 {len(paths)} 项至回收站"
        act_trash = QAction(trash_label, menu)
        act_trash.setIcon(self._standard_icon("SP_TrashIcon"))
        act_trash.setEnabled(getattr(self.grid, "_delete_enabled", True))
        act_trash.triggered.connect(
            lambda: self.grid.file_delete_to_trash_requested.emit(paths)
        )
        menu.addAction(act_trash)

        # Inbox 快速分发
        if self.grid._inbox_boxes:
            distribute_menu = QMenu("快速分发到...", menu)
            distribute_menu.setStyleSheet(StyleHelper.context_menu_style())
            for box_name in self.grid._inbox_boxes:
                act_dist = QAction(box_name, distribute_menu)
                act_dist.triggered.connect(
                    lambda checked, bn=box_name: self.grid.file_move_to_box_requested.emit(paths, bn)
                )
                distribute_menu.addAction(act_dist)
            distribute_menu.addSeparator()
            act_other = QAction("选择其他盒子...", distribute_menu)
            act_other.triggered.connect(
                lambda: self._move_to_other_box(paths)
            )
            distribute_menu.addAction(act_other)
            menu.addMenu(distribute_menu)

        menu.addSeparator()

        # 位置信息
        parent_name = os.path.basename(os.path.dirname(path))
        act_info = QAction(f"位置: {parent_name}", menu)
        act_info.setEnabled(False)
        menu.addAction(act_info)

        # 操作记录（仅单选）
        act_history = QAction("操作记录", menu)
        act_history.setIcon(self._standard_icon("SP_FileDialogDetailedView"))
        act_history.setEnabled(single)
        act_history.triggered.connect(
            lambda: self.grid.file_show_history_requested.emit(path)
        )
        menu.addAction(act_history)

        return menu

    def show(self, pos: QPoint):
        """在指定位置显示文件右键菜单；右键项不在选区内时先收敛选区为该项。"""
        item = self.grid.list_widget.itemAt(pos)
        if not item:
            self._show_create_menu(pos)
            return
        selected = self.grid.list_widget.selectedItems()
        if item not in selected:
            self.grid.list_widget.clearSelection()
            item.setSelected(True)
            selected = [item]
        menu = self.build_menu(selected)
        if menu is None:
            return

        grid = self.grid
        grid.context_menu_opened.emit()
        try:
            menu.exec(grid.list_widget.viewport().mapToGlobal(pos))
        finally:
            if isValid(grid):
                grid.context_menu_closed.emit()
            if isValid(menu):
                menu.deleteLater()

    def _show_create_menu(self, pos):
        menu = QMenu(self.grid)
        menu.addAction("新建文件夹", lambda: self.grid.interaction.create(folder=True))
        menu.addAction("新建文本文档", lambda: self.grid.interaction.create(folder=False))
        self.grid.context_menu_opened.emit()
        try:
            menu.exec(self.grid.list_widget.viewport().mapToGlobal(pos))
        finally:
            if isValid(self.grid):
                self.grid.context_menu_closed.emit()
            if isValid(menu):
                menu.deleteLater()

    @staticmethod
    def _open_system_properties(path: str) -> bool:
        """调用 Windows Shell 属性页；返回是否成功提交请求。"""
        if os.name != "nt":
            return False
        try:
            import ctypes
            result = ctypes.windll.shell32.ShellExecuteW(
                None, "properties", path, None, None, 1
            )
            return result > 32
        except (AttributeError, OSError) as exc:
            logger.warning("打开系统属性页失败: %s", exc)
            return False

    def show_properties(self, path: str) -> bool:
        """显示文件或文件夹的系统属性页。"""
        if not os.path.exists(path):
            QMessageBox.warning(self.grid, "属性", "文件不存在或已被移除")
            return False
        if self._open_system_properties(path):
            return True
        QMessageBox.warning(self.grid, "属性", "无法打开系统属性页")
        return False

    def _move_to_other_box(self, paths):
        """弹出选择目标盒子 -> 移动（可批量）"""
        self._pick_box_and_act(paths, "移动", self.grid.file_move_to_box_requested)

    def _copy_to_other_box(self, paths):
        """弹出选择目标盒子 -> 复制（可批量）"""
        self._pick_box_and_act(paths, "复制", self.grid.file_copy_to_box_requested)

    def _pick_box_and_act(self, paths, verb: str, signal):
        """使用运行时盒子列表，弹出选择 -> 发射信号（载荷为路径列表）"""
        try:
            names = list(self.grid._available_boxes) if self.grid._available_boxes else []
            current_dir = os.path.basename(os.path.normpath(self.grid._box_dir)) if self.grid._box_dir else ""
            others = [n for n in names if n != current_dir]
            if not others:
                QMessageBox.information(self.grid, "提示", "没有其他盒子可用")
                return
            box_name, ok = QInputDialog.getItem(
                self.grid, f"{verb}到盒子", "选择目标盒子：", others, 0, False
            )
            if ok and box_name:
                signal.emit(list(paths), box_name)
        except Exception as e:
            logger.error(f"选择盒子失败: {e}")
