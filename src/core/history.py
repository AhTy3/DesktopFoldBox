"""
操作历史模块 - 独立管理 data/history.json
Ponytail: 追加+截断一步完成，删除 HistoryManager 类/去重/索引。
"""
import logging
from threading import Lock
from src.core.safe_json import load_json, save_json

logger = logging.getLogger(__name__)

MAX_HISTORY = 200
HISTORY_PATH = None
_append_lock = Lock()


def _get_path():
    global HISTORY_PATH
    if HISTORY_PATH is None:
        from src.utils.paths import get_data_path
        HISTORY_PATH = get_data_path("history.json")
    return HISTORY_PATH


def load_history() -> list:
    """从 history.json 加载操作历史"""
    entries = load_json(_get_path(), [])
    if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
        raise ValueError("history.json 结构无效，原文件已保留")
    return entries


def append_history(action: str, source: str = "", target: str = "",
                   box: str = "", status: str = "ok", **extra) -> bool:
    """追加一条操作记录（含自动截断）；读取或保存失败时保留旧文件。"""
    with _append_lock:
        import time
        try:
            entries = load_json(_get_path(), [])
            if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
                raise ValueError("history.json 结构无效")
        except (OSError, ValueError, TypeError) as error:
            logger.error("读取操作历史失败，未写入新记录: %s", error)
            return False

        entry = {"timestamp": time.time(), "action": action,
                 "source": source, "target": target, "box": box, "status": status}
        entry.update(extra)
        entries.append(entry)
        if len(entries) > MAX_HISTORY:
            entries = entries[-MAX_HISTORY:]
        return save_json(_get_path(), entries)
