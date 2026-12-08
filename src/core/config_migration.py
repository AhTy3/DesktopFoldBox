"""
配置迁移模块 V1.6
Ponytail: 扁平化迁移函数 + setdefault + 私有内部函数。
"""
import os
import shutil
import filecmp
import logging
from copy import deepcopy
from typing import Optional

from src.utils.paths import get_config_path
from src.core.safe_json import load_json, save_json
from src.core.box_model import (
    SETTINGS_FIELDS, DEFAULT_SETTINGS, DEFAULT_ROOT_DIR,
)
from src.core.safety import is_safe_path, _is_valid_filename

from src.version import __version__

logger = logging.getLogger(__name__)

CURRENT_CONFIG_VERSION = 6
CURRENT_SCHEMA_VERSION = 8
CURRENT_APP_VERSION = __version__


# ---- 路径安全（委托 safety） ----

def is_path_safe(path: str) -> bool:
    """检查路径是否为系统敏感目录（委托 safety.is_safe_path）。"""
    return is_safe_path(path)


# ---- 备份（仅 check_and_migrate 内部使用） ----

def _backup(filepath: str):
    """创建不覆盖已有备份的校验副本，返回 (成功, 路径或错误)。"""
    if not os.path.isfile(filepath):
        return True, ""

    base_path = filepath + ".bak"
    suffix = 0
    while True:
        backup_path = base_path if suffix == 0 else f"{base_path}.{suffix}"
        try:
            with open(filepath, "rb") as source, open(backup_path, "xb") as backup:
                shutil.copyfileobj(source, backup)
            shutil.copystat(filepath, backup_path)
            if not filecmp.cmp(filepath, backup_path, shallow=False):
                return False, f"备份校验失败: {backup_path}"
            return True, backup_path
        except FileExistsError:
            suffix += 1
        except OSError as error:
            return False, f"创建备份失败 {backup_path}: {error}"


# ---- 迁移函数 ----

def _migrate_settings(data: dict) -> dict:
    """扁平化字段补充。"""
    if not isinstance(data, dict):
        raise ValueError("settings.json 顶层必须是对象")
    for key in ("root_dir", "storage_root"):
        if key in data and (
            not isinstance(data[key], str) or not data[key].strip()
        ):
            raise ValueError(f"settings.json 的 {key} 必须是非空路径字符串")
    data["config_version"] = CURRENT_CONFIG_VERSION
    data["app_version"] = CURRENT_APP_VERSION
    data.setdefault("storage_root", data.get("root_dir", DEFAULT_ROOT_DIR))
    data.setdefault("first_run_completed", True)
    data.setdefault("resize_enabled", True)
    for key in SETTINGS_FIELDS:
        data.setdefault(key, DEFAULT_SETTINGS.get(key))
    return data


def _migrate_boxes(data: dict) -> dict:
    """扁平化字段补充。"""
    if not isinstance(data, dict):
        raise ValueError("boxes.json 顶层必须是对象")
    boxes = data.get("boxes", [])
    if not isinstance(boxes, list):
        raise ValueError("boxes.json 的 boxes 必须是列表")
    from src.core.box_model import read_filing_exclusions

    read_filing_exclusions(data)
    remembered = data.get("remembered", {})
    if remembered is None:
        data["remembered"] = {}
    elif not isinstance(remembered, dict):
        raise ValueError("boxes.json 的 remembered 必须是对象")
    elif any(not isinstance(key, str) or not isinstance(value, str)
             for key, value in remembered.items()):
        raise ValueError("boxes.json 的 remembered 键值必须是字符串")
    if "root_dir" in data and (
        not isinstance(data["root_dir"], str) or not data["root_dir"].strip()
    ):
        raise ValueError("boxes.json 的 root_dir 必须是非空路径字符串")

    data["schema_version"] = CURRENT_SCHEMA_VERSION
    data.setdefault("remembered", {})
    defaults = [("visible", True), ("locked", False), ("display_mode", "box"),
                ("view_state", "panel"), ("edge", "left"), ("pinned", False),
                ("opacity", 0.85), ("size", {"width": 280, "height": 360}),
                ("position", {"x": 100, "y": 100}), ("icon_size", None)]
    for index, b in enumerate(boxes):
        if not isinstance(b, dict):
            raise ValueError(f"boxes.json 的 boxes[{index}] 必须是对象")
        if (
            not isinstance(b.get("id"), str) or not b["id"].strip()
            or not _is_valid_filename(b.get("name"))
        ):
            raise ValueError(f"boxes.json 的 boxes[{index}] 缺少有效 id/name")
        for key in ("size", "position"):
            if key in b and not isinstance(b[key], dict):
                raise ValueError(f"boxes.json 的 boxes[{index}].{key} 必须是对象")
        position = b.get("position", {})
        size = b.get("size", {})
        if any(
            isinstance(position.get(axis, default), bool)
            or not isinstance(position.get(axis, default), int)
            for axis, default in (("x", 100), ("y", 100))
        ):
            raise ValueError(f"boxes.json 的 boxes[{index}].position 坐标必须是整数")
        if any(
            isinstance(size.get(axis, default), bool)
            or not isinstance(size.get(axis, default), int)
            or size.get(axis, default) <= 0
            for axis, default in (("width", 280), ("height", 360))
        ):
            raise ValueError(f"boxes.json 的 boxes[{index}].size 尺寸必须是正整数")
        if b.get("rules") is None:
            b["rules"] = []
        elif not isinstance(b["rules"], list):
            raise ValueError(f"boxes.json 的 boxes[{index}].rules 必须是列表")
        elif any(not isinstance(rule, str) for rule in b["rules"]):
            raise ValueError(f"boxes.json 的 boxes[{index}].rules 项必须是字符串")
        for k, v in defaults:
            b.setdefault(k, v)
    return data


def check_and_migrate() -> dict:
    """备份 → 迁移 settings → 迁移 boxes → 保存

    返回: {"settings": dict, "boxes": dict, "is_first_run": bool}
    """
    settings_path = get_config_path("settings.json")
    boxes_path = get_config_path("boxes.json")
    settings_exists = os.path.lexists(settings_path)
    boxes_exists = os.path.lexists(boxes_path)

    defaults = {
        "root_dir": DEFAULT_ROOT_DIR,
        "boxes": [],
    }
    settings_data = load_json(settings_path, dict(DEFAULT_SETTINGS))
    boxes_data = load_json(boxes_path, defaults)
    if not isinstance(settings_data, dict):
        raise ValueError(f"settings.json 结构无效，原文件已保留: {settings_path}")
    if not isinstance(boxes_data, dict):
        raise ValueError(f"boxes.json 结构无效，原文件已保留: {boxes_path}")

    migrated_settings = _migrate_settings(deepcopy(settings_data))
    migrated_boxes = _migrate_boxes(deepcopy(boxes_data))
    changes = (
        (settings_path, settings_exists, settings_data, migrated_settings),
        (boxes_path, boxes_exists, boxes_data, migrated_boxes),
    )

    for filepath, exists, before, after in changes:
        if exists:
            if not os.path.isfile(filepath):
                raise ValueError(f"配置路径不是普通文件，原件未修改: {filepath}")
            if before == after:
                continue
            backed_up, backup_result = _backup(filepath)
            if not backed_up:
                raise OSError(f"{backup_result}；迁移已停止，原配置未修改")

    is_first_run = (
        not settings_exists
        or not boxes_exists
        or (
            migrated_settings.get("first_run_completed") is not True
            and not (
                isinstance(migrated_settings.get("first_run_completed"), str)
                and migrated_settings["first_run_completed"].casefold() == "true"
            )
        )
    )

    for filepath, exists, before, after in changes:
        if (not exists or before != after) and not save_json(filepath, after):
            raise OSError(f"配置保存失败；已有配置备份已保留: {filepath}")

    logger.info(f"配置迁移完成: config_v={migrated_settings.get('config_version')}, "
                f"schema_v={migrated_boxes.get('schema_version')}, "
                f"first_run={is_first_run}")

    return {
        "settings": migrated_settings,
        "boxes": migrated_boxes,
        "is_first_run": is_first_run,
    }
