import os
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox


class FoldBoxFileActionsMixin:
    def on_file_move_to_desktop(self, paths):
        box = self.box
        if box.manager and hasattr(box.manager, "_move_file_to_desktop"):
            box.manager._move_file_to_desktop(paths, box)

    def on_file_copy_to_desktop(self, paths):
        box = self.box
        if box.manager and hasattr(box.manager, "_copy_file_to_desktop"):
            box.manager._copy_file_to_desktop(paths, box)

    def on_file_move_to_box(self, paths, box_name: str):
        box = self.box
        if box.manager and hasattr(box.manager, "_move_file_to_other_box"):
            box.manager._move_file_to_other_box(paths, box_name, box)

    def on_file_copy_to_box(self, paths, box_name: str):
        box = self.box
        if box.manager and hasattr(box.manager, "_copy_file_to_other_box"):
            box.manager._copy_file_to_other_box(paths, box_name, box)

    def on_file_rename(self, path: str, new_name=None):
        from src.core.file_ops import safe_rename

        box = self.box
        ok = True
        if new_name is None:
            name = os.path.basename(path)
            new_name, ok = QInputDialog.getText(box, "重命名", "输入新文件名:", text=name)
        if ok and new_name.strip():
            new_name = new_name.strip()
            success, result = safe_rename(path, new_name)
            if success:
                history_saved = box.manager.history_service.append(
                    "rename", source=path, target=result, box=box.config.name
                )
                box.refresh_files()
                if history_saved is False:
                    QMessageBox.warning(
                        box, "历史记录保存失败", "文件已重命名，但操作历史未能保存。"
                    )
            else:
                QMessageBox.warning(box, "重命名失败", result)

    def on_file_open_location(self, path: str):
        parent = os.path.dirname(path)
        if os.path.isdir(parent):
            QDesktopServices.openUrl(QUrl.fromLocalFile(parent))

    def on_file_copy_path(self, path: str):
        QApplication.clipboard().setText(path)

    def on_file_show_history(self, path: str):
        from src.ui.recent_ops_dialog import RecentOperationsDialog

        dlg = RecentOperationsDialog(self.box)
        dlg.exec()

    def on_file_drag_out_pending(self, paths):
        box = self.box
        if box.manager and hasattr(box.manager, "_handle_drag_out_pending"):
            box.manager._handle_drag_out_pending(paths, box)

    def on_file_delete_to_trash(self, paths):
        box = self.box
        if not getattr(box, "_enable_inbox_delete", True):
            QMessageBox.information(box, "盒内删除已禁用", "可在设置中重新启用盒内删除。")
            return
        if not box.manager or not hasattr(box.manager, "_delete_file_to_trash"):
            return
        paths = list(paths)
        if not paths:
            return
        if box._confirm_before_delete:
            detail = (os.path.basename(paths[0]) if len(paths) == 1
                      else f"共 {len(paths)} 个文件")
            reply = QMessageBox.question(
                box,
                "确认删除",
                f"确定要将文件清空至回收站吗？\n{detail}",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
        box.manager._delete_file_to_trash(paths, box)
