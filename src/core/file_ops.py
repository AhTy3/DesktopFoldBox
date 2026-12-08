"""
文件操作核心模块
- 移动文件/文件夹到盒子目录（安全，不覆盖，自动编号）
- 文件夹拖入时弹出选择框
- 安全移回桌面
- 移入待确认区
- 移动失败保留原文件
"""

import os
import shutil
import logging
from typing import Tuple, Optional

from .safety import generate_safe_path, _is_valid_filename

logger = logging.getLogger(__name__)

DESKTOP_PATH = os.path.join(os.path.expanduser("~"), "Desktop")


def _move_without_replacing(source: str, target: str) -> None:
    """Windows file moves reserve the target even if another process creates it."""
    if os.name == "nt" and os.path.isfile(source) and not os.path.islink(source):
        import win32api
        import win32con

        try:
            win32api.MoveFileEx(source, target, win32con.MOVEFILE_COPY_ALLOWED)
        except win32api.error as error:
            raise OSError(str(error)) from error
        if os.path.lexists(source):
            raise OSError(f"Source retained after copying to {target}")
        return
    shutil.move(source, target)


def move_to_box(source_path: str, box_dir: str, overwrite: bool = False) -> Tuple[bool, str]:
    """
    将文件或文件夹安全移动到盒子目录。
    返回 (成功, 目标路径/错误信息)

    规则：
    - overwrite=False（默认）：同名自动编号（不覆盖）
    - overwrite=True：将已有目标保留为同目录 .bak 文件后再替换
    - 移动失败保留原件
    - 不递归扫描文件夹内容
    """
    if not os.path.exists(source_path):
        return False, "源文件不存在"

    filename = os.path.basename(source_path)
    target_path = os.path.join(box_dir, filename)
    source_key = os.path.normcase(os.path.realpath(os.path.abspath(source_path)))
    target_key = os.path.normcase(os.path.realpath(os.path.abspath(target_path)))
    try:
        same_file = os.path.samefile(source_path, target_path)
    except OSError:
        same_file = False
    if source_key == target_key or same_file:
        return False, "源文件已位于目标位置，未执行移动"

    backup_path = None
    if overwrite and os.path.lexists(target_path):
        # ponytail: 保留已确认替换的旧目标，避免先删除再移动造成不可恢复的数据损失。
        backup_path = generate_safe_path(box_dir, filename + ".bak")
        try:
            shutil.move(target_path, backup_path)
        except (OSError, shutil.Error) as e:
            logger.error(f"保留被替换目标失败: {target_path}: {e}")
            return False, str(e)
    elif not overwrite:
        target_path = generate_safe_path(box_dir, filename)

    try:
        if overwrite:
            shutil.move(source_path, target_path)
        else:
            _move_without_replacing(source_path, target_path)
        if backup_path:
            logger.info("被替换目标保留为备份: %s", backup_path)
        logger.info(f"移动成功: {source_path} -> {target_path}")
        return True, target_path
    except (OSError, shutil.Error) as e:
        error_msg = str(e)
        if backup_path:
            if not os.path.lexists(target_path):
                try:
                    shutil.move(backup_path, target_path)
                except (OSError, shutil.Error) as restore_error:
                    error_msg += f"；旧目标已保留在备份路径 {backup_path}，自动还原失败: {restore_error}"
            else:
                error_msg += f"；旧目标已保留在备份路径 {backup_path}"
        logger.error(f"移动失败: {source_path} -> {box_dir}: {error_msg}")
        return False, error_msg

def safe_move_to_desktop(source_path: str) -> Tuple[bool, str]:
    """
    将文件从盒子安全移回桌面。
    同名自动编号，绝不覆盖。
    返回 (成功, 目标路径/错误信息)
    """
    if not os.path.exists(source_path):
        return False, "源文件不存在"

    filename = os.path.basename(source_path)
    target_path = generate_safe_path(DESKTOP_PATH, filename)

    try:
        shutil.move(source_path, target_path)
        logger.info(f"移回桌面成功: {source_path} -> {target_path}")
        return True, target_path
    except (OSError, shutil.Error) as e:
        error_msg = str(e)
        logger.error(f"移回桌面失败: {source_path} -> {DESKTOP_PATH}: {error_msg}")
        return False, error_msg


def move_to_pending(source_path: str, pending_dir: str) -> Tuple[bool, str]:
    """
    将文件移入待确认区 .outbox_pending/。
    同名自动编号，绝不覆盖。
    返回 (成功, 目标路径/错误信息)
    """
    if not os.path.exists(source_path):
        return False, "源文件不存在"

    filename = os.path.basename(source_path)
    target_path = generate_safe_path(pending_dir, filename)

    try:
        os.makedirs(pending_dir, exist_ok=True)
        shutil.move(source_path, target_path)
        logger.info(f"移入待确认区: {source_path} -> {target_path}")
        return True, target_path
    except (OSError, shutil.Error) as e:
        error_msg = str(e)
        logger.error(f"移入待确认区失败: {source_path} -> {pending_dir}: {error_msg}")
        return False, error_msg


def safe_copy(source_path: str, target_dir: str) -> Tuple[bool, str]:
    """
    安全复制文件到目标目录。
    同名自动编号，绝不覆盖。
    返回 (成功, 目标路径/错误信息)
    """
    # ponytail: 拒绝解引用复制符号链接，避免把用户选中的链接误作外部目标文件。
    if os.path.islink(source_path):
        return False, "不支持复制符号链接，未读取其指向目标"
    if not os.path.exists(source_path):
        return False, "源文件不存在"

    filename = os.path.basename(source_path)
    target_path = generate_safe_path(target_dir, filename)
    if os.path.isdir(source_path):
        source_root = os.path.normcase(os.path.realpath(os.path.abspath(source_path)))
        target_path_real = os.path.normcase(os.path.realpath(os.path.abspath(target_path)))
        try:
            if os.path.commonpath((source_root, target_path_real)) == source_root:
                return False, "不能将文件夹复制到自身或其子目录"
        except ValueError:
            pass

    try:
        os.makedirs(target_dir, exist_ok=True)
        if os.path.isdir(source_path):
            shutil.copytree(source_path, target_path)
        else:
            shutil.copy2(source_path, target_path)
        logger.info(f"复制成功: {source_path} -> {target_path}")
        return True, target_path
    except (OSError, shutil.Error) as e:
        error_msg = str(e)
        if os.path.lexists(target_path):
            error_msg += f"（目标可能有部分副本，未自动删除: {target_path}）"
        logger.error(f"复制失败: {source_path} -> {target_dir}: {error_msg}")
        return False, error_msg


def move_to_trash(source_path: str, trash_dir: str) -> Tuple[bool, str]:
    """
    将文件安全移入废纸篓（软件回收站）。
    同名自动编号，绝不覆盖。
    返回 (成功, 目标路径/错误信息)
    """
    if not os.path.exists(source_path):
        return False, "源文件不存在"

    filename = os.path.basename(source_path)
    target_path = generate_safe_path(trash_dir, filename)

    try:
        os.makedirs(trash_dir, exist_ok=True)
        shutil.move(source_path, target_path)
        logger.info(f"移入废纸篓: {source_path} -> {target_path}")
        return True, target_path
    except (OSError, shutil.Error) as e:
        error_msg = str(e)
        logger.error(f"移入废纸篓失败: {source_path} -> {trash_dir}: {error_msg}")
        return False, error_msg


def safe_rename(source_path: str, new_name: str) -> Tuple[bool, str]:
    """
    安全重命名文件/文件夹。
    同名自动编号，绝不覆盖。
    返回 (成功, 新路径/错误信息)
    """
    if not os.path.exists(source_path):
        return False, "源文件不存在"
    if not _is_valid_filename(new_name):
        return False, "文件名无效：请使用单段合法文件名，不能包含路径或 Windows 保留名称"

    parent = os.path.dirname(source_path)
    target_path = generate_safe_path(parent, new_name)

    try:
        os.rename(source_path, target_path)
        logger.info(f"重命名成功: {source_path} -> {target_path}")
        return True, target_path
    except (OSError, shutil.Error) as e:
        error_msg = str(e)
        logger.error(f"重命名失败: {source_path} -> {target_path}: {error_msg}")
        return False, error_msg
