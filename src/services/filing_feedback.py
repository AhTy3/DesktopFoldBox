"""自动归纳结果反馈模型与文件状态指纹。"""

from collections import deque
from dataclasses import dataclass, field
import logging
import os
from threading import RLock
from typing import List, Optional, Tuple

from src.core.history import load_history
from src.core.safe_json import load_json, save_json
from src.utils.paths import get_data_path

UNDO_STACK_LIMIT = 20
logger = logging.getLogger(__name__)


def file_fingerprint(path: str) -> Optional[dict]:
    """返回轻量文件指纹，用于判断被撤销的文件内容是否仍未修改。"""
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return {"size": int(stat.st_size), "mtime_ns": int(stat.st_mtime_ns)}


@dataclass
class FilingSummary:
    """一轮自动归纳的结果摘要。"""

    moved: List[Tuple[str, str]] = field(default_factory=list)  # [(source, target)]
    conflicts: int = 0        # 本轮新增冲突文件数
    skipped: int = 0          # 本轮跳过（移动失败等）文件数
    history_failures: List[str] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not (self.moved or self.conflicts or self.skipped or self.history_failures)

    def moved_count(self) -> int:
        return len(self.moved)


class UndoStack:
    """最近归纳撤销栈（source→target 映射）。

    - append: 每次自动归纳移动成功后入栈，超限裁剪最旧
    - pop: 取最近一条待撤销记录
    """

    def __init__(self, limit: int = UNDO_STACK_LIMIT):
        self._limit = limit
        self._lock = RLock()
        self._items: deque[Tuple[str, str]] = deque(maxlen=limit)

    def push(self, source: str, target: str) -> None:
        with self._lock:
            self._items.append((source, target))

    def pop(self) -> Optional[Tuple[str, str]]:
        with self._lock:
            if not self._items:
                return None
            return self._items.pop()

    def peek(self) -> Optional[Tuple[str, str]]:
        with self._lock:
            if not self._items:
                return None
            return self._items[-1]

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
# FIX-LOCK（GPT‑6.2 SOL）：保护排除记录独立持久化，以及写盘失败时保留会话排除。
# 普通模型不得改写，除非有明确需求、已复现缺陷或兼容性依据，且复核对应回归。
class FilingUndoExclusions:
    """独立保存撤回文件的排除状态，写盘失败时保留会话状态。"""

    def __init__(self, persistent=False):
        self._lock = RLock()
        self._persistent = persistent
        self._loaded = not persistent
        self._entries = {}
        self._dirty = False

    @staticmethod
    def _key(path):
        return os.path.normcase(os.path.abspath(path))

    def _load(self):
        if self._loaded:
            return True
        path = get_data_path("filing_undo_exclusions.json")
        if os.path.lexists(path):
            try:
                entries = load_json(path)
            except (OSError, ValueError):
                return False
            if not isinstance(entries, dict):
                logger.error("自动归纳排除记录格式无效，保留原文件：%s", path)
                return False
        else:
            entries = {}
            try:
                records = load_history()
            except (OSError, ValueError) as error:
                logger.warning("未能导入旧版自动归纳排除记录：%s", error)
                records = []
            for record in records:
                action = record.get("action")
                target = record.get("target")
                if action == "auto_filing":
                    source = record.get("source")
                    if isinstance(source, str) and source:
                        entries.pop(self._key(source), None)
                elif isinstance(target, str) and target:
                    key = self._key(target)
                    fingerprint = record.get("undo_fingerprint")
                    if (action == "rollback"
                            and record.get("reverted_action") == "auto_filing"
                            and isinstance(fingerprint, dict)):
                        entries[key] = fingerprint
                    else:
                        entries.pop(key, None)
            self._dirty = True
        entries.update(self._entries)
        self._entries = entries
        self._loaded = True
        return True

    def flush(self):
        with self._lock:
            if not self._persistent:
                return True
            if not self._load():
                return False
            if self._dirty:
                self._dirty = not save_json(
                    get_data_path("filing_undo_exclusions.json"), self._entries,
                )
            return not self._dirty

    def remember(self, path, fingerprint):
        with self._lock:
            self._load()
            self._entries[self._key(path)] = fingerprint
            self._dirty = True
            return self.flush()

    def load_for_preview(self):
        with self._lock:
            self._load()

    def is_excluded(self, path):
        with self._lock:
            expected = self._entries.get(self._key(path))
            return expected is not None and file_fingerprint(path) == expected

    def prune_changed(self):
        with self._lock:
            self._load()
            stale = [path for path, expected in self._entries.items()
                     if file_fingerprint(path) != expected]
            for path in stale:
                del self._entries[path]
            self._dirty = self._dirty or bool(stale)
            self.flush()


filing_undo_exclusions = FilingUndoExclusions(persistent=True)
