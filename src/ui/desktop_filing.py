import logging
import os
from PySide6.QtCore import QStandardPaths
from src.services.file_service import BATCH_RECORD_FAILURE_PREFIX, BATCH_SKIPPED_PREFIX
from src.core.box_model import resolve_box_directory

logger = logging.getLogger(__name__)


class DesktopFilingMixin:
    def _build_scanner_boxes(self) -> dict:
        """构建扫描器盒子映射：{box_id: (box_dir, set(rules))}，仅含启用规则的盒子。"""
        boxes_map: dict = {}
        cfg_s = getattr(self, "boxes_config", None)
        if not cfg_s:
            return boxes_map
        for cfg in cfg_s.boxes:
            rules = getattr(cfg, "rules", None) or []
            if not rules:
                continue
            box_dir = resolve_box_directory(cfg_s.root_dir, cfg)
            if not box_dir:
                continue
            boxes_map[cfg.id] = (box_dir, set(rules))
        return boxes_map

    def _on_scanner_scan_finished(self, scanner) -> None:
        """扫描完成后：若有归纳/冲突，托盘气泡反馈给用户。"""
        summary = getattr(scanner, "last_summary", None)
        if not summary or summary.is_empty():
            return
        try:
            if summary.moved_count():
                self.refresh_all_boxes()
            msgs = []
            if summary.moved_count():
                msgs.append(f"已自动归纳 {summary.moved_count()} 个文件")
            if summary.conflicts:
                msgs.append(f"{summary.conflicts} 个文件待分类")
            if summary.skipped:
                msgs.append(f"{summary.skipped} 个文件归纳失败，已保留原位置")
            if summary.history_failures:
                msgs.append(f"{len(summary.history_failures)} 个文件已归纳，但历史记录未保存")
            if not msgs:
                return
            self._tray_manager.show_filing_feedback("；".join(msgs))
        except Exception:
            logger.exception("scanner feedback: 托盘反馈失败(不影响扫描)")

    def _sync_scanner(self):
        """按总控开关同步自动归纳扫描器启停（总控默认关）。"""
        from src.services.desktop_scanner import DesktopScanner
        enable = self._app_setting("enable_auto_filing", False)
        boxes_map = self._build_scanner_boxes()
        scanner = getattr(self, "_scanner", None)
        if getattr(self, "_workers_stopped", False):
            return
        if not enable or not boxes_map:
            if scanner:
                scanner.stop()
                self._scanner = None
            return
        exclusions = getattr(self.boxes_config, "filing_exclusions", ())
        if scanner is None:
            self._scanner = DesktopScanner(
                QStandardPaths.writableLocation(QStandardPaths.DesktopLocation), boxes_map,
                remembered=self._remembered_map(),
                history_service=self.history_service, exclusions=exclusions,
            )
            self._scanner._scan_finished_cb = self._on_scanner_scan_finished
        else:
            self._scanner.update_rules(boxes_map, self._remembered_map(), exclusions)
        self._scanner.start()

    def _remembered_map(self) -> dict:
        """当前已记住的冲突归属（扩展名 → box_id）。"""
        return dict(getattr(self.boxes_config, "remembered", {}) or {})

    def get_pending_conflicts(self):
        """返回当前自动归纳冲突队列（命中多盒、等待人工选择的文件）。"""
        scanner = getattr(self, "_scanner", None)
        return list(scanner.conflicts) if scanner else []

    def resolve_conflict(self, path: str, target_box_id: str,
                         remember: bool = False) -> tuple[bool, str]:
        """人工将冲突文件移动到指定盒子；成功后从冲突队列移除。

        remember=True 时按扩展名记住归属，后续同类文件直接归入该盒子。
        """
        scanner = getattr(self, "_scanner", None)
        if not scanner:
            return False, "没有活动的扫描器"
        if getattr(scanner, "is_busy", lambda: False)():
            return False, "正在归纳，请稍后重试"
        box = next((b for b in self.boxes if b.config.id == target_box_id), None)
        if not box:
            return False, "目标盒子不存在"
        ok, msg = self._file_service.move_into_box(path, box)
        if not ok:
            if "源文件不存在" in (msg or ""):
                return False, f"{BATCH_SKIPPED_PREFIX}{msg or '源文件不存在'}"
            return False, msg
        scanner.remove_conflict(path)
        if remember:
            from src.services.desktop_scanner import conflict_signature

            remembered = getattr(self.boxes_config, "remembered", None)
            if remembered is None:
                self.boxes_config.remembered = {}
                remembered = self.boxes_config.remembered
            remembered[conflict_signature(path)] = target_box_id
            scanner.remembered = self._remembered_map()
            self.request_save()
            logger.info("已记住冲突归属: %s → %s", conflict_signature(path), target_box_id)
        if msg:
            return True, f"{BATCH_RECORD_FAILURE_PREFIX}{msg}"
        return True, "文件已归纳到目标盒子"

    def undo_last_filing(self) -> tuple[bool, str]:
        """撤销最近一次自动归纳（委托扫描器），成功后刷新盒子。"""
        scanner = getattr(self, "_scanner", None)
        if not scanner:
            return False, "自动归纳未启用"
        ok, msg = scanner.undo_last_filing()
        if ok:
            self.refresh_all_boxes()
        return ok, msg
