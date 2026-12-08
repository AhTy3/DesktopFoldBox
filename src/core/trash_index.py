"""
废纸篓索引管理 — .trash/trash_index.json 的加载/保存/追加/删除
Ponytail: 复用 safe_json，删除 TrashIndex 类/过期清理/统计。
"""
import os
import logging

from src.core.safe_json import load_json, save_json

logger = logging.getLogger(__name__)

TRASH_DIR_NAME = ".trash"
INDEX_FILE = "trash_index.json"


def _get_trash_dir(root_dir: str) -> str:
    return os.path.join(root_dir, TRASH_DIR_NAME)


def _get_index_path(root_dir: str) -> str:
    return os.path.join(_get_trash_dir(root_dir), INDEX_FILE)


def _read_index(root_dir: str) -> list:
    path = _get_index_path(root_dir)
    if not os.path.lexists(path):
        return []
    if os.path.islink(path):
        raise ValueError(f"废纸篓索引不能是链接：{path}")
    records = load_json(path, [])
    if not isinstance(records, list) or any(not isinstance(record, dict) for record in records):
        raise ValueError(f"废纸篓索引格式无效：{path}")
    return records


def _path_key(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def _trash_item_name(path, trash_dir: str) -> str | None:
    if not isinstance(path, str) or not os.path.isabs(path):
        return None
    parent, name = os.path.split(os.path.normpath(path))
    if _path_key(parent) != _path_key(trash_dir):
        return None
    if name and os.path.normcase(name) != os.path.normcase(INDEX_FILE):
        return name
    return None


def save_index(root_dir: str, records: list) -> bool:
    """保存废纸篓索引到 trash_index.json"""
    path = _get_index_path(root_dir)
    return save_json(path, records)


def append_record(root_dir: str, original_path: str, trash_path: str,
                   original_box: str) -> bool:
    """追加一条废纸篓记录（含时间戳）"""
    import datetime
    records = load_json(_get_index_path(root_dir), [])
    records.append({
        "original_path": original_path,
        "trash_path": trash_path,
        "original_box": original_box,
        "action": "soft_delete",
        "deleted_at": datetime.datetime.now().isoformat(),
    })
    return save_index(root_dir, records)


def remove_record(root_dir: str, trash_path: str) -> bool:
    """从索引中移除指定废纸篓路径的记录"""
    records = load_json(_get_index_path(root_dir), [])
    records = [r for r in records if r.get("trash_path") != trash_path]
    return save_index(root_dir, records)


def reconcile(root_dir: str) -> list:
    """返回当前废纸篓里的文件，包括索引未落盘的可恢复项目。"""
    trash_dir = _get_trash_dir(root_dir)
    if not os.path.isdir(trash_dir):
        return []
    try:
        records = _read_index(root_dir)
    except (OSError, ValueError) as error:
        logger.warning("读取废纸篓索引失败，仅按实际文件显示：%s", error)
        records = None
    valid = []
    indexed = set()
    for record in records or []:
        name = _trash_item_name(record.get("trash_path"), trash_dir)
        if name is None:
            continue
        path = os.path.join(trash_dir, name)
        key = os.path.normcase(name)
        if os.path.lexists(path) and key not in indexed:
            valid.append({**record, "trash_path": path})
            indexed.add(key)
    if records is not None and len(valid) != len(records) and not save_index(root_dir, valid):
        logger.error("废纸篓索引更新失败，继续显示可恢复项目：%s", trash_dir)
    for name in sorted(os.listdir(trash_dir)):
        key = os.path.normcase(name)
        # 原子写入的暂存文件属于索引，不作为可恢复项目显示。
        is_index_temp = key.startswith(f".{os.path.normcase(INDEX_FILE)}.") and key.endswith(".tmp")
        if key != os.path.normcase(INDEX_FILE) and not is_index_temp and key not in indexed:
            valid.append({"trash_path": os.path.join(trash_dir, name)})
    return valid


# FIX-LOCK（GPT‑6.2 SOL）：保护目标索引只引用当前废纸篓，并保留目标已有记录。
# 普通模型仅在明确需求、可复现缺陷或兼容性要求下修改，并复核迁移与恢复路径。
def migrate_index(source_root: str, target_root: str) -> None:
    """在迁移成功后合并废纸篓索引，并把源记录定位到目标目录。"""
    source_dir = _get_trash_dir(source_root)
    target_dir = _get_trash_dir(target_root)
    source_records = _read_index(source_root)
    target_records = _read_index(target_root)
    merged = {}
    for record in source_records:
        name = _trash_item_name(record.get("trash_path"), source_dir)
        if name is None:
            continue
        path = os.path.join(target_dir, name)
        if not os.path.lexists(path):
            continue
        migrated = {**record, "trash_path": path}
        original = record.get("original_path")
        if isinstance(original, str) and os.path.isabs(original):
            try:
                relative = os.path.relpath(_path_key(original), _path_key(source_root))
            except ValueError:
                relative = os.pardir
            if relative != os.pardir and not relative.startswith(os.pardir + os.sep):
                migrated["original_path"] = os.path.join(target_root, relative)
        merged[os.path.normcase(name)] = migrated
    for record in target_records:
        name = _trash_item_name(record.get("trash_path"), target_dir)
        if name is not None:
            merged[os.path.normcase(name)] = record
    result = list(merged.values())
    if result != target_records and not save_index(target_root, result):
        raise OSError(f"目标废纸篓索引保存失败：{target_dir}")
