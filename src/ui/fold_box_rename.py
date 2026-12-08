import logging
import os
from PySide6.QtWidgets import QInputDialog, QMessageBox
from src.core.safety import _is_valid_filename
from src.utils.paths import safe_join

logger = logging.getLogger(__name__)


def _set_title_bar_name(box, name: str) -> None:
    tb = box.title_bar
    if hasattr(tb, "set_box_name"):
        tb.set_box_name(name)
    else:
        tb.name_label.setText(name)


class FoldBoxRenameMixin:
    def rename_box(self):
        """重命名盒子。

        目标名对应的目录已存在时不搬目录、不覆盖，直接把盒子切到该目录显示；
        目录不存在时沿用「改目录名 / 新建目录」的老逻辑。
        """
        box = self.box
        new_name, ok = QInputDialog.getText(
            box, "重命名", "输入新名称:", text=box.config.name
        )
        if not (ok and new_name.strip()):
            return
        old_name = box.config.name
        new_name = new_name.strip()
        if not _is_valid_filename(new_name):
            QMessageBox.warning(
                box, "重命名失败", "名称必须是合法的单个目录名，不能包含路径或 Windows 保留名称。"
            )
            return
        if new_name.casefold() == old_name.casefold():
            return

        manager = box.manager
        boxes_config = getattr(manager, "boxes_config", None)
        root = getattr(boxes_config, "root_dir", None)
        if not root:
            QMessageBox.warning(box, "重命名失败", "存储目录配置不可用。")
            return
        if any(
            other.id != box.config.id
            and other.name.casefold() == new_name.casefold()
            for other in boxes_config.boxes
        ):
            QMessageBox.warning(box, "重命名失败", "已有同名盒子。")
            return

        if getattr(box.config, "external_dir", None):
            box.config.name = new_name
            if not manager.save_state():
                box.config.name = old_name
                QMessageBox.warning(box, "重命名失败", "盒子名称未能保存。")
                return
            _set_title_bar_name(box, new_name)
            self._sync_all_box_names()
            return

        old_path = os.path.join(root, old_name)
        requested_new_path = os.path.join(root, new_name)
        old_dir = safe_join(root, old_name)
        new_dir = safe_join(root, new_name)
        if not old_dir or not new_dir or os.path.islink(old_path):
            QMessageBox.warning(box, "重命名失败", "盒子路径不安全。")
            return
        if os.path.lexists(requested_new_path):
            # 目标目录已存在：直接显示那个文件夹，不搬、不覆盖、不删原目录。
            if not os.path.isdir(requested_new_path) or os.path.islink(requested_new_path):
                QMessageBox.warning(
                    box, "重命名失败", "目标路径已存在但不是文件夹，未做任何改动。"
                )
                return
            self._switch_to_existing_dir(
                box, old_name, old_path, new_name, requested_new_path
            )
            return

        try:
            if os.path.lexists(old_path):
                if not os.path.isdir(old_path):
                    raise OSError("原盒子路径不是目录。")
                os.rename(old_path, requested_new_path)
            else:
                os.makedirs(requested_new_path, exist_ok=False)
        except OSError as error:
            QMessageBox.warning(box, "重命名失败", str(error))
            return

        box.config.name = new_name
        _set_title_bar_name(box, new_name)
        box.set_box_directory(requested_new_path)
        self._sync_all_box_names()
        if manager and hasattr(manager, "save_state"):
            if not manager.save_state():
                try:
                    os.rename(requested_new_path, old_path)
                except OSError as error:
                    QMessageBox.warning(
                        box, "配置保存失败",
                        f"盒子配置未写入，重命名目录仍保留在：\n{requested_new_path}\n"
                        f"当前会话仍使用该目录；回滚失败：{error}",
                    )
                else:
                    box.config.name = old_name
                    _set_title_bar_name(box, old_name)
                    box.set_box_directory(old_path)
                    self._sync_all_box_names()
                    QMessageBox.warning(
                        box, "配置保存失败",
                        "盒子配置未写入，目录已恢复原名。原配置文件保持不变。",
                    )
                return
        elif manager and hasattr(manager, "request_save"):
            manager.request_save()

    def _switch_to_existing_dir(self, box, old_name, rollback_dir,
                                new_name, target_dir):
        """切到已存在的文件夹：只改配置映射并刷新显示，磁盘内容不动。"""
        manager = box.manager
        box.config.name = new_name
        _set_title_bar_name(box, new_name)
        box.set_box_directory(target_dir)
        self._sync_all_box_names()

        saved = True
        if manager and hasattr(manager, "save_state"):
            saved = bool(manager.save_state())
        elif manager and hasattr(manager, "request_save"):
            manager.request_save()

        if not saved:
            box.config.name = old_name
            _set_title_bar_name(box, old_name)
            box.set_box_directory(rollback_dir)
            self._sync_all_box_names()
            QMessageBox.warning(
                box, "配置保存失败",
                "盒子配置未写入，已恢复原盒子名，文件夹未做任何改动。",
            )
            return
        self._notify_switched_to_existing(box, new_name)

    def _notify_switched_to_existing(self, box, name):
        """轻提示：盒子已显示同名已存在的文件夹。"""
        tray = getattr(box.manager, "_tray_manager", None)
        feedback = getattr(tray, "show_filing_feedback", None)
        if callable(feedback):
            try:
                feedback(f"已显示现有文件夹：{name}（原文件夹保留）")
                return
            except Exception:  # 托盘不可用时静默，不影响切换结果
                logger.debug("切换文件夹提示发送失败", exc_info=True)
        logger.info("盒子已切换到现有文件夹：%s", name)

    def _sync_all_box_names(self):
        """改名后刷新所有盒子的「可拖入盒子」名单。"""
        for other in getattr(self.box.manager, "boxes", None) or []:
            sync = getattr(other, "_sync_available_boxes", None)
            if callable(sync):
                sync()
