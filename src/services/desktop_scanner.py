"""
桌面自动归纳扫描器

- 定时扫描桌面目录（QTimer），或在测试中手动调用 scan_once()
- 枚举文件 → 规则匹配 → 唯一命中盒子安全移动 / 多盒命中入冲突队列
- 仅处理普通文件；跳过目录、系统文件、正在占用（移动失败即跳过并记录）

安全原则：
- 同名自动编号，绝不覆盖
- 移动失败保留源文件
- 多盒冲突绝不自动移动，进入待人工选择队列
"""

import logging
import os
from dataclasses import dataclass, field
from threading import Lock
from typing import Dict, List, Optional, Set, Tuple

from src.core.box_rules import filter_filing_hits, is_filing_excluded, match_rules
from src.core.file_ops import move_to_box
from src.services.scan_scheduler import ScanScheduler
from src.services.filing_feedback import (
    FilingSummary, FilingUndoExclusions, UndoStack, file_fingerprint,
    filing_undo_exclusions,
)

logger = logging.getLogger(__name__)

SYSTEM_DESKTOP_FILES = {"desktop.ini", "thumbs.db", "desktop_1.ini"}

NO_EXTENSION = "<无扩展名>"


def conflict_signature(path: str) -> str:
    """冲突记忆的稳定键：小写扩展名；无扩展名归入同一类。"""
    ext = os.path.splitext(path)[1].lower()
    return ext or NO_EXTENSION


@dataclass
class ConflictEntry:
    """命中多个盒子的冲突文件，等待用户人工选择。"""
    path: str
    box_ids: Set[str]

    def as_dict(self) -> dict:
        return {"path": self.path, "boxes": sorted(self.box_ids)}


@dataclass
class ScanResult:
    """一轮扫描的结果汇总。"""
    scanned: int = 0
    error: str = ""
    moved: List[str] = field(default_factory=list)        # 已自动归纳的文件路径
    conflicts: List[ConflictEntry] = field(default_factory=list)  # 本轮新增冲突
    planned: List[Tuple[str, str]] = field(default_factory=list)
    skipped: List[Tuple[str, str]] = field(default_factory=list)  # (路径, 原因)


class DesktopScanner:
    """
    桌面定时扫描器。

    用法：
        scanner = DesktopScanner(desktop_path, boxes)
        scanner.start()          # 启动定时轮询（P2 生命周期接入）
        scanner.stop()
        result = scanner.scan_once()   # 手动执行一轮（测试 / UI 按钮）
        scanner.conflicts               # 累积的冲突队列

    boxes: {box_id: (box_dir, set(rule_id))}
    """

    def __init__(
        self,
        desktop_path: str,
        boxes: Dict[str, Tuple[str, Set[str]]],
        scan_interval_ms: int = 60_000,
        remembered: Optional[Dict[str, str]] = None,
        history_service=None,
        exclusions=(),
    ):
        self.desktop_path = desktop_path
        # box_id -> (box_dir, rule_ids)；仅含启用了归纳规则的盒子
        self.boxes: Dict[str, Tuple[str, Set[str]]] = boxes
        self.scan_interval_ms = scan_interval_ms
        # {扩展名: box_id}：用户已记住的冲突归属，优先于冲突判定
        self.remembered: Dict[str, str] = dict(remembered or {})
        self._exclusions = frozenset(exclusions)
        self._history = history_service
        self._undo_exclusions = (
            filing_undo_exclusions if history_service is not None else FilingUndoExclusions()
        )
        self._state_lock = Lock()
        self._conflicts: List[ConflictEntry] = []
        self.last_result: Optional[ScanResult] = None
        self.last_summary: Optional[FilingSummary] = None
        self.undo_stack = UndoStack()
        self._scan_finished_cb = None

        self._scheduler = ScanScheduler(
            desktop_path, scan_interval_ms, self.scan_once, self._notify_finished,
        )

    def start(self) -> None:
        self._scheduler.start()

    def stop(self) -> None:
        self._scheduler.stop()

    def is_running(self) -> bool:
        return self._scheduler.is_running()

    def is_busy(self) -> bool:
        return self._scheduler.busy

    def update_rules(self, boxes, remembered, exclusions=()):
        with self._state_lock:
            self.boxes = boxes
            self.remembered = remembered
            self._exclusions = frozenset(exclusions)
        self._scheduler.reconfigure()

    # ---- 核心扫描 ----

    def scan_once(self, *, cancelled=None, notify=True, preview=False) -> ScanResult:
        """执行一轮扫描。返回结果并更新 last_result 与 last_summary。"""
        result = ScanResult()
        summary = FilingSummary()
        self._scan(result, summary, cancelled, preview)
        if not preview:
            with self._state_lock:
                self.last_result = result
                self.last_summary = summary
            if notify:
                self._notify_finished()
        return result

    def _scan(self, result, summary, cancelled, preview):
        if not os.path.isdir(self.desktop_path):
            result.error = "Desktop is unavailable"
            logger.warning("DesktopScanner: 桌面路径不存在 %s", self.desktop_path)
            return

        with self._state_lock:
            boxes, remembered, exclusions = self.boxes, self.remembered, self._exclusions
        if preview:
            self._undo_exclusions.load_for_preview()
        else:
            self._undo_exclusions.prune_changed()
        desktop_key = os.path.normcase(os.path.realpath(self.desktop_path))
        active_boxes = [
            (box_id, box_dir, rule_ids)
            for box_id, (box_dir, rule_ids) in boxes.items()
            if rule_ids and os.path.normcase(os.path.realpath(box_dir)) != desktop_key
        ]
        all_rule_ids = set(exclusions).union(*(rules for _, rules in boxes.values()))

        try:
            entries = os.listdir(self.desktop_path)
        except OSError as exc:
            result.error = str(exc)
            logger.error("DesktopScanner: 读取桌面失败 %s: %s", self.desktop_path, exc)
            return

        for name in entries:
            if cancelled is not None and cancelled.is_set():
                break
            path = os.path.join(self.desktop_path, name)

            if os.path.islink(path) or not os.path.isfile(path):
                continue  # 目录/符号链接暂不自动收纳（安全）
            if name.lower() in SYSTEM_DESKTOP_FILES:
                continue

            if is_filing_excluded(path, all_rule_ids) or self._undo_exclusions.is_excluded(path):
                continue

            result.scanned += 1
            box_hits: List[Tuple[str, Set[str]]] = []

            # 每个文件只解析一次快捷方式目标，再按盒子规则集合分配命中结果。
            matched_rule_ids = match_rules(path, all_rule_ids) if all_rule_ids else set()
            for box_id, _box_dir, rule_ids in active_boxes:
                hit = filter_filing_hits(path, rule_ids, matched_rule_ids)
                if hit:
                    box_hits.append((box_id, hit))

            if cancelled is not None and cancelled.is_set():
                break
            if not box_hits:
                continue

            if len(box_hits) == 1:
                box_id = box_hits[0][0]
            else:
                hit_ids = {bid for bid, _ in box_hits}
                box_id = remembered.get(conflict_signature(path))
                if box_id not in hit_ids:
                    conflict = ConflictEntry(path, hit_ids)
                    if preview:
                        result.conflicts.append(conflict)
                        continue
                    with self._state_lock:
                        for index, existing in enumerate(self._conflicts):
                            if existing.path == path:
                                self._conflicts[index] = conflict
                                break
                        else:
                            self._conflicts.append(conflict)
                            result.conflicts.append(conflict)
                            summary.conflicts += 1
                    continue

            if preview:
                result.planned.append((path, box_id))
                continue
            box_dir = boxes[box_id][0]
            ok, target = move_to_box(path, box_dir, overwrite=False)
            if ok:
                result.moved.append(path)
                summary.moved.append((path, target))
                self.undo_stack.push(path, target)
                self._record_filing(path, target, box_dir, summary)
                logger.info("DesktopScanner 已归纳: %s → box=%s", path, box_id)
            else:
                result.skipped.append((path, f"移动失败(保留原件): {target}"))
                summary.skipped += 1
                logger.warning("DesktopScanner 移动失败(保留): %s → %s: %s",
                               path, box_id, target)

    def _notify_finished(self):
        cb = self._scan_finished_cb
        if cb is not None:
            try:
                cb(self)
            except Exception:
                logger.exception("DesktopScanner: 扫描完成回调异常(不影响本轮扫描)")

    def _record_filing(self, source: str, target: str, box_dir: str,
                       summary: FilingSummary) -> None:
        if self._history is None:
            return
        try:
            saved = self._history.append(
                "auto_filing", source=source, target=target,
                box=os.path.basename(os.path.normpath(box_dir)),
            )
        except Exception:
            logger.exception("自动归纳完成，但操作历史写入异常: %s", source)
            saved = False
        if saved is False:
            summary.history_failures.append(source)
            logger.warning("自动归纳完成，但操作历史未保存: %s", source)

    # ---- 撤销最近归纳 ----

    def undo_last_filing(self) -> Tuple[bool, str]:
        """撤销最近一次自动归纳：把文件从盒子移回桌面。

        同名自动编号（overwrite=False），绝不覆盖桌面已有文件。
        成功返回 (True, 目标路径)，失败返回 (False, 原因)。
        """
        if self.is_busy():
            return False, "正在归纳，请稍后重试"
        entry = self.undo_stack.pop()
        if not entry:
            return False, "没有可撤销的自动归纳"
        source, target = entry
        if not os.path.exists(target):
            self.undo_stack.push(*entry)  # 目标缺失属暂态，回填保留撤销机会
            return False, f"目标文件不存在（可能已被手动移动）: {target}"
        # 移回原位置（source 的目录），而非写死用户桌面；同名自动编号不覆盖
        dest_dir = os.path.dirname(source) or "."
        ok, dest = move_to_box(target, dest_dir, overwrite=False)
        if ok:
            fingerprint = file_fingerprint(dest)
            exclusion_saved = fingerprint is not None and self._undo_exclusions.remember(dest, fingerprint)
            target_dir = os.path.normcase(os.path.abspath(os.path.dirname(target)))
            box_name = next(
                (os.path.basename(os.path.normpath(box_dir))
                 for box_dir, _rules in self.boxes.values()
                 if os.path.normcase(os.path.abspath(box_dir)) == target_dir),
                "",
            )
            history_saved = True
            if self._history is not None:
                try:
                    history_saved = self._history.append(
                        "rollback", source=target, target=dest, box=box_name,
                        reverted_action="auto_filing", undo_fingerprint=fingerprint,
                    ) is not False
                except Exception:
                    logger.exception("自动归纳已撤回，但操作历史写入异常: %s", dest)
                    history_saved = False
            if not history_saved:
                logger.warning("自动归纳已撤回，但操作历史未保存: %s", dest)
            logger.info("DesktopScanner 撤销归纳: %s → %s", target, dest)
            message = dest
            if exclusion_saved:
                message += "（该文件未修改前暂停自动归纳）"
            elif fingerprint is not None:
                message += "；本次运行已暂停归纳，排除记录未能保存，重启后可能重新归纳"
            else:
                message += "；无法读取文件状态，可能再次自动归纳"
            if not history_saved:
                message += "；操作历史未能保存"
            return True, message
        self.undo_stack.push(*entry)  # 失败时回填，避免丢失撤销机会
        logger.warning("DesktopScanner 撤销失败(保留): %s: %s", target, dest)
        return False, dest

    # ---- 冲突队列管理 ----

    @property
    def conflicts(self) -> List[ConflictEntry]:
        with self._state_lock:
            return [ConflictEntry(entry.path, set(entry.box_ids)) for entry in self._conflicts]

    def clear_conflicts(self) -> None:
        """清空冲突队列（用户处理后调用）。"""
        with self._state_lock:
            self._conflicts.clear()

    def remove_conflict(self, path: str) -> Optional[ConflictEntry]:
        """移除指定冲突条目，返回被移除的条目。"""
        with self._state_lock:
            for i, entry in enumerate(self._conflicts):
                if entry.path == path:
                    return self._conflicts.pop(i)
        return None

    def take_conflicts(self) -> List[ConflictEntry]:
        """取出并清空冲突队列。"""
        with self._state_lock:
            entries = self._conflicts
            self._conflicts = []
            return entries
