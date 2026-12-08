"""Change which directory a box displays."""

import os

from PySide6.QtWidgets import QFileDialog, QMessageBox

from src.core.box_model import resolve_box_directory


def choose_folder(box):
    folder = QFileDialog.getExistingDirectory(box, "选择盒子显示的目录", box.box_dir)
    if not folder:
        return
    folder = os.path.realpath(folder)
    if not os.path.isdir(folder):
        QMessageBox.warning(box, "无法映射目录", "请选择一个可访问的普通目录。")
        return
    response = QMessageBox.question(
        box, "映射已有目录",
        f"盒子将直接显示该目录：\n{folder}\n\n在盒子中进行文件操作会作用于该目录。",
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
    )
    if response == QMessageBox.Yes:
        _apply(box, folder)


def clear_folder(box):
    _apply(box, None)


def _apply(box, folder):
    manager = box.manager
    scanner = getattr(manager, "_scanner", None)
    if scanner is not None and scanner.is_busy():
        QMessageBox.information(box, "正在归纳文件", "请稍后再更改盒子目录。")
        return
    previous = box.config.external_dir
    box.config.external_dir = folder
    target = resolve_box_directory(manager.boxes_config.root_dir, box.config)
    try:
        if target is None:
            raise ValueError("无法使用该目录")
        if folder is None:
            os.makedirs(target, exist_ok=True)
        if not manager.save_state():
            raise OSError("盒子配置未能保存")
    except (ValueError, OSError) as error:
        box.config.external_dir = previous
        QMessageBox.warning(box, "无法更改盒子目录", str(error))
        return
    box.set_box_directory(target)
    manager._sync_scanner()
