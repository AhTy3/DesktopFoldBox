"""
StorageMigrator - 存储位置管理

负责存储根目录的更改、打开和文件迁移。
使用返回值通知调用方。
"""

from src.ui.storage_compare import _is_directory, _find_copy_conflict, _payload_names, _same_path_contents
import os
import shutil
import tempfile

from PySide6.QtWidgets import QFileDialog, QMessageBox
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from src.core.config_migration import is_path_safe
from src.core.trash_index import TRASH_DIR_NAME, migrate_index
from src.utils.paths import safe_join


def change_storage_root(parent, config) -> str | None:
    """显示目录选择对话框，返回选中的路径或 None。"""
    new_dir = QFileDialog.getExistingDirectory(parent, "选择存储目录", config.root_dir)
    if not new_dir:
        return None
    if not is_path_safe(new_dir):
        QMessageBox.warning(
            parent, "路径不安全",
            "不能将存储位置设为系统敏感目录。\n请重新选择其他路径。"
        )
        return None
    QMessageBox.information(
        parent, "存储位置已选择",
        f"已选择新路径: {new_dir}\n\n"
        "点击设置窗口的“保存”后生效。已有文件不会自动移动；"
        "如需迁移，请选择“保存时执行迁移”。"
    )
    return new_dir


def open_storage_dir(path: str):
    """在资源管理器中打开目录。"""
    if os.path.isdir(path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))


# FIX-LOCK（GPT‑6.2 SOL）：保护先完整复制、再独占发布目标的次序。
# 普通模型仅在明确需求、可复现缺陷或兼容性要求下修改，并复核残件与同名保护。
def _copy_file_exclusive(source: str, destination: str):
    """完整复制后再发布目标文件，避免残件和覆盖同名项目。"""
    temp_path = None
    try:
        with open(source, "rb") as source_file, tempfile.NamedTemporaryFile(
            dir=os.path.dirname(destination), prefix=".foldbox-migrate-", delete=False,
        ) as target_file:
            temp_path = target_file.name
            shutil.copyfileobj(source_file, target_file)
        shutil.copystat(source, temp_path)
        if os.name == "nt":
            os.rename(temp_path, destination)  # Windows 上目标已存在会失败。
            temp_path = None
        else:
            os.link(temp_path, destination)
    finally:
        if temp_path is not None:
            os.unlink(temp_path)
    return destination


def _copy_path(source: str, destination: str):
    """续复制缺失项目，已存在的文件须与源内容一致。"""
    if os.path.lexists(destination):
        if _is_directory(source) and _is_directory(destination):
            for name in sorted(os.listdir(source)):
                _copy_path(os.path.join(source, name), os.path.join(destination, name))
        elif not _same_path_contents(source, destination):
            raise FileExistsError(f"目标已有不同的同名项目：{destination}")
        return
    if os.path.islink(source):
        os.symlink(
            os.readlink(source), destination,
            target_is_directory=os.path.isdir(source),
        )
    elif _is_directory(source):
        shutil.copytree(
            source, destination, symlinks=True,
            copy_function=_copy_file_exclusive,
        )
    else:
        _copy_file_exclusive(source, destination)




def migrate_storage(parent, config, new_storage_root) -> list[str] | None:
    """迁移文件到新存储位置；返回错误列表，空列表表示完整成功，None 表示取消。"""
    if not new_storage_root:
        QMessageBox.information(parent, "提示", "请先点击“更改存储位置”选择新路径。")
        return None

    if not is_path_safe(new_storage_root):
        error = f"目标路径不安全，未执行迁移: {new_storage_root}"
        QMessageBox.warning(parent, "迁移失败", error)
        return [error]

    source_root = os.path.normcase(os.path.realpath(os.path.abspath(config.root_dir)))
    target_root = os.path.normcase(os.path.realpath(os.path.abspath(new_storage_root)))
    if target_root == source_root:
        QMessageBox.information(parent, "提示", "新旧路径相同，无需迁移。")
        return []

    try:
        common_root = os.path.commonpath((source_root, target_root))
    except ValueError:
        common_root = ""
    if common_root in (source_root, target_root):
        error = "源目录与目标目录不能互相包含，未执行迁移。"
        QMessageBox.warning(parent, "路径冲突", error)
        return [error]

    if os.path.lexists(new_storage_root) and not os.path.isdir(new_storage_root):
        error = f"目标路径不是目录: {new_storage_root}"
        QMessageBox.warning(parent, "迁移失败", error)
        return [error]

    target_missing = not os.path.isdir(new_storage_root)
    if target_missing:
        reply = QMessageBox.question(
            parent, "创建目录",
            f"目标目录不存在:\n{new_storage_root}\n\n是否创建？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
        )
        if reply != QMessageBox.Yes:
            return None

    migration_plan = []
    preflight_errors: list[str] = []
    destination_paths = set()
    for box_cfg in config.boxes:
        if getattr(box_cfg, "external_dir", None):
            continue
        src_dir = safe_join(config.root_dir, box_cfg.name)
        dst_dir = safe_join(new_storage_root, box_cfg.name)
        if not src_dir or not dst_dir:
            preflight_errors.append(f"{box_cfg.name}: 盒子目录路径不安全")
            continue
        migration_plan.append((box_cfg.name, src_dir, dst_dir, True))

    for sub in (".outbox_pending", TRASH_DIR_NAME):
        src_dir = safe_join(config.root_dir, sub)
        dst_dir = safe_join(new_storage_root, sub)
        if not src_dir or not dst_dir:
            preflight_errors.append(f"{sub}: 目录路径不安全")
            continue
        migration_plan.append((sub, src_dir, dst_dir, False))

    source_items: dict[str, list[str] | None] = {}
    for label, src_dir, dst_dir, create_if_missing in migration_plan:
        destination_key = os.path.normcase(os.path.abspath(dst_dir))
        if destination_key in destination_paths:
            preflight_errors.append(f"{label}: 多个迁移项目指向同一目标目录 {dst_dir}")
        destination_paths.add(destination_key)

        if not os.path.lexists(src_dir):
            source_items[src_dir] = None
            if os.path.lexists(dst_dir) and not os.path.isdir(dst_dir):
                preflight_errors.append(f"{label}: 目标路径不是目录 {dst_dir}")
            continue
        if not os.path.isdir(src_dir):
            preflight_errors.append(f"{label}: 源路径不是目录 {src_dir}")
            source_items[src_dir] = None
            continue

        try:
            names = _payload_names(label, src_dir)
        except OSError as error:
            preflight_errors.append(f"{label}: 无法读取源目录 {src_dir}: {error}")
            source_items[src_dir] = None
            continue
        source_items[src_dir] = names

        if os.path.lexists(dst_dir) and not os.path.isdir(dst_dir):
            preflight_errors.append(f"{label}: 目标路径不是目录 {dst_dir}")
            continue
        if os.path.isdir(dst_dir):
            for name in names:
                try:
                    conflict = _find_copy_conflict(
                        os.path.join(src_dir, name), os.path.join(dst_dir, name),
                    )
                except OSError as error:
                    preflight_errors.append(f"{label}/{name}: 无法核对现有副本：{error}")
                else:
                    if conflict:
                        preflight_errors.append(f"{label}/{name}: 目标存在不同的同名项目 {conflict}")

    if preflight_errors:
        QMessageBox.warning(
            parent, "迁移未开始",
            "检测到路径错误或内容不同的同名项目，本次未复制任何文件。\n\n"
            "请检查并手动处理以下项目后重试：\n" + "\n".join(preflight_errors),
        )
        return preflight_errors

    reply = QMessageBox.question(
        parent, "确认迁移",
        f"将把盒子、待确认区和回收站数据从:\n{config.root_dir}\n\n"
        f"迁移到:\n{new_storage_root}\n\n"
        "迁移会重用内容已核对的副本，并补齐缺失文件。旧位置会保留为备份。"
        "若迁移未完整完成，设置将保留原路径；"
        "请检查新旧两个位置。\n继续吗？",
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
    )
    if reply != QMessageBox.Yes:
        return None

    errors: list[str] = []
    completed_items = 0
    if target_missing:
        try:
            os.makedirs(new_storage_root, exist_ok=True)
        except OSError as error:
            errors.append(f"创建目标目录失败 {new_storage_root}: {error}")

    if not errors and not os.path.isdir(new_storage_root):
        errors.append(f"目标目录创建后仍不可用: {new_storage_root}")

    if not errors:
        for label, src_dir, dst_dir, create_if_missing in migration_plan:
            expected_names = source_items[src_dir]
            if expected_names is None:
                if create_if_missing:
                    try:
                        os.makedirs(dst_dir, exist_ok=True)
                    except OSError as error:
                        errors.append(f"{label}: 创建目标目录失败 {dst_dir}: {error}")
                continue

            if not os.path.isdir(src_dir):
                errors.append(f"{label}: 源目录迁移期间不可用 {src_dir}")
                continue
            try:
                os.makedirs(dst_dir, exist_ok=True)
            except OSError as error:
                errors.append(f"{label}: 创建目标目录失败 {dst_dir}: {error}")
                continue

            for name in expected_names:
                item_src = os.path.join(src_dir, name)
                item_dst = os.path.join(dst_dir, name)
                if not os.path.lexists(item_src):
                    errors.append(f"{label}/{name}: 源项目在迁移期间消失")
                    continue
                try:
                    _copy_path(item_src, item_dst)
                except (OSError, shutil.Error) as error:
                    errors.append(f"{label}/{name}: 复制失败: {error}")
                else:
                    try:
                        verified = _same_path_contents(item_src, item_dst)
                    except OSError as error:
                        errors.append(f"{label}/{name}: 复制后核对失败: {error}")
                    else:
                        if verified:
                            completed_items += 1
                        else:
                            errors.append(f"{label}/{name}: 复制后源与目标内容不一致")

    for label, src_dir, dst_dir, create_if_missing in migration_plan:
        expected_names = source_items[src_dir]
        if expected_names is None:
            if create_if_missing and not os.path.isdir(dst_dir):
                errors.append(f"{label}: 目标目录未创建或不可用 {dst_dir}")
            continue
        if not os.path.isdir(dst_dir):
            errors.append(f"{label}: 目标目录缺失 {dst_dir}")
        else:
            try:
                verified = expected_names == _payload_names(label, src_dir) and all(
                    _same_path_contents(os.path.join(src_dir, name), os.path.join(dst_dir, name))
                    for name in expected_names
                )
            except OSError as error:
                errors.append(f"{label}: 最终核对失败: {error}")
            else:
                if not verified:
                    errors.append(f"{label}: 最终源与目标内容不一致")

    if not errors and os.path.isdir(os.path.join(config.root_dir, TRASH_DIR_NAME)):
        try:
            migrate_index(config.root_dir, new_storage_root)
        except (OSError, ValueError) as error:
            errors.append(f"废纸篓索引迁移失败：{error}")

    if errors:
        progress = (
            f"已复制并核对 {completed_items} 个项目，但未完成全部迁移。"
            if completed_items else "迁移未完成，尚无项目通过核对。"
        )
        QMessageBox.warning(
            parent, "迁移未完整完成",
            progress + "设置不会切换到新位置；旧位置原件仍保留。"
            "目标位置可能留有未完成的副本，本程序不会自动删除。\n\n未完成项目：\n"
            + "\n".join(errors)
        )
    else:
        QMessageBox.information(
            parent, "迁移完成",
            "所有目标目录和项目均已复制并核对。旧位置数据保留为备份。"
        )

    return errors
