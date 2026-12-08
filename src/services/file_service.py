"""
FileService — 文件操作服务层

封装 DesktopManager 中的文件操作方法，
实现 UI → Service → Core 分层。

所有方法返回 (success: bool, message: str)，
UI 层根据结果决定是否弹窗。
"""

import os
import logging
from contextlib import contextmanager

from src.core.file_ops import (
    safe_move_to_desktop,
    move_to_pending,
    move_to_box,
    safe_copy,
    move_to_trash,
)
from src.services.history_service import HistoryService
from src.core.trash_index import append_record as append_trash_record
from src.utils.paths import safe_join

logger = logging.getLogger(__name__)

BATCH_SKIPPED_PREFIX = "跳过："
BATCH_RECORD_FAILURE_PREFIX = "附加记录失败："


class FileService:
    """文件操作服务 — 处理文件的移动、复制、删除等操作"""

    def __init__(self, root_dir: str, outbox_pending_dir: str, trash_dir: str,
                 app_settings: dict = None,
                 on_refresh=None,
                 history_service: HistoryService = None, resolve_box=None):
        self.root_dir = root_dir
        self.outbox_pending_dir = outbox_pending_dir
        self.trash_dir = trash_dir
        self.app_settings = app_settings or {}
        self.on_refresh = on_refresh
        self._history = history_service or HistoryService()
        self._defer = False
        self._resolve_box = resolve_box or (lambda name: safe_join(self.root_dir, name))

    def _record_history(self, action: str, source: str, target: str,
                        box: str) -> bool:
        """文件操作已完成后，安全记录历史并返回记录是否成功。"""
        try:
            return self._history.append(
                action, source=source, target=target, box=box
            ) is not False
        except Exception:
            logger.exception("文件操作完成，但操作历史保存异常")
            return False

    def _do_move(self, path: str, box_name: str, mover, action: str,
                 failure_label: str, success_label: str,
                 on_success=None) -> tuple[bool, str]:
        """统一执行移动、历史记录、刷新和结果日志。"""
        if not os.path.exists(path):
            return False, "源文件不存在"

        success, result = mover(path)
        if not success:
            message = f"{failure_label}:\n{result}" if failure_label else result
            return False, message

        warnings = []
        if on_success:
            try:
                if on_success(result) is False:
                    warnings.append("关联索引未能保存")
            except Exception as error:
                logger.exception("文件操作完成，但关联索引保存异常")
                warnings.append(f"关联索引未能保存: {error}")
        if not self._record_history(action, path, result, box_name):
            warnings.append("操作历史未能保存")
        self._refresh()
        logger.info("%s: %s", success_label, result)
        message = f"文件已完成操作，但{'、'.join(warnings)}。" if warnings else ""
        return True, message

    # ---- 移回桌面 ----

    def move_to_desktop(self, path: str, box) -> tuple[bool, str]:
        """将盒子内文件安全移回桌面，返回 (成功, 消息)"""
        return self._do_move(
            path, box.config.name, safe_move_to_desktop,
            "move_to_desktop", "移回桌面失败", "文件已移回桌面",
        )

    def do_pending_move(self, path: str, box) -> tuple[bool, str]:
        """将文件移入待确认区并记录历史，返回 (成功, 消息)"""
        return self._do_move(
            path, box.config.name,
            lambda source: move_to_pending(source, self.outbox_pending_dir),
            "external_drag_out_pending", "移入待确认区失败", "文件已移入待确认区",
        )

    # ---- 复制/删除 ----

    def copy_to_desktop(self, path: str, box) -> tuple[bool, str]:
        """复制文件到桌面，返回 (成功, 消息)"""
        success, result = safe_copy(path, os.path.expanduser("~/Desktop"))
        if success:
            history_saved = self._record_history(
                "copy_out", path, result, box.config.name
            )
            self._refresh()
            logger.info(f"复制到桌面成功: {path}")
            if history_saved is False:
                return True, "文件已复制，但操作历史未能保存。"
            return True, ""
        return False, f"复制到桌面失败:\n{result}"

    def delete_to_trash(self, path: str, box) -> tuple[bool, str]:
        """将文件清空至回收站（软件回收站），返回 (成功, 消息)"""
        def record_trash(result):
            return append_trash_record(
                root_dir=self.root_dir,
                original_path=path,
                trash_path=result,
                original_box=box.config.name,
            )

        return self._do_move(
            path, box.config.name,
            lambda source: move_to_trash(source, self.trash_dir),
            "soft_delete", "清空至回收站失败", "文件已清空至回收站",
            on_success=record_trash,
        )

    # ---- 盒子间操作 ----

    def move_to_other_box(self, path: str, box_name: str, source_box,
                          overwrite: bool = False) -> tuple[bool, str]:
        """移动到其他盒子，返回 (成功, 消息)"""
        target_dir = self._resolve_box(box_name)
        if not target_dir or not os.path.isdir(target_dir):
            return False, f"目标盒子目录不存在或路径不安全: {box_name}"

        return self._do_move(
            path, box_name,
            lambda source: move_to_box(source, target_dir, overwrite=overwrite),
            "move_between_boxes", "", "文件已移动到其他盒子",
        )

    def move_into_box(self, path: str, box, overwrite: bool = False) -> tuple[bool, str]:
        """将外部文件移动到当前盒子，并统一记录 move_in 历史。"""
        box_dir = os.path.normcase(os.path.abspath(box.box_dir))
        source_dir = os.path.normcase(os.path.abspath(os.path.dirname(path)))
        parent_dir = os.path.normcase(os.path.dirname(box_dir))
        try:
            is_between = (
                source_dir != box_dir
                and os.path.commonpath((source_dir, parent_dir)) == parent_dir
            )
        except ValueError:
            is_between = False
        action = "move_between_boxes" if is_between else "move_in"
        return self._do_move(
            path, box.config.name,
            lambda source: move_to_box(source, box_dir, overwrite=overwrite),
            action, "文件移动失败", "文件已移入盒子",
        )

    def copy_to_other_box(self, path: str, box_name: str, source_box) -> tuple[bool, str]:
        """复制到其他盒子，返回 (成功, 消息)"""
        target_dir = self._resolve_box(box_name)
        if not target_dir or not os.path.isdir(target_dir):
            return False, f"目标盒子目录不存在或路径不安全: {box_name}"
        success, result = safe_copy(path, target_dir)
        if success:
            history_saved = self._record_history(
                "copy_between_boxes", path, result, box_name
            )
            self._refresh()
            if history_saved is False:
                return True, "文件已复制，但操作历史未能保存。"
            return True, ""
        return False, result

    @contextmanager
    def _defer_refresh(self):
        """批量操作期间抑制逐次刷新，退出时统一刷新一次。"""
        previous = self._defer
        if not previous:
            self._defer = True
        try:
            yield
        finally:
            self._defer = previous
            if not previous:
                self._refresh()

    def _run_many(self, paths, operation) -> tuple[int, list]:
        """批量执行单文件操作；消息标记跳过项和附加记录失败，且只刷新一次。"""
        succeeded = 0
        failures: list[tuple[str, str]] = []
        with self._defer_refresh():
            for path in paths:
                ok, msg = operation(path)
                if ok:
                    succeeded += 1
                    if msg:
                        failures.append((
                            path, f"{BATCH_RECORD_FAILURE_PREFIX}{msg}"
                        ))
                elif "源文件不存在" in (msg or ""):
                    failures.append((path, f"{BATCH_SKIPPED_PREFIX}{msg}"))
                else:
                    failures.append((path, msg))
        return succeeded, failures

    # ---- 批量聚合（UI 多选） ----

    def move_many_to_desktop(self, paths, box):
        return self._run_many(paths, lambda p: self.move_to_desktop(p, box))

    def copy_many_to_desktop(self, paths, box):
        return self._run_many(paths, lambda p: self.copy_to_desktop(p, box))

    def delete_many_to_trash(self, paths, box):
        return self._run_many(paths, lambda p: self.delete_to_trash(p, box))

    def pending_move_many(self, paths, box):
        return self._run_many(paths, lambda p: self.do_pending_move(p, box))

    def move_many_to_box(self, paths, box_name, source_box, overwrite: bool = False):
        return self._run_many(
            paths,
            lambda p: self.move_to_other_box(p, box_name, source_box, overwrite=overwrite),
        )

    def copy_many_to_box(self, paths, box_name, source_box):
        return self._run_many(
            paths, lambda p: self.copy_to_other_box(p, box_name, source_box)
        )

    def _refresh(self):
        """触发盒子刷新回调；批量操作期间被抑制。"""
        if self._defer:
            return
        if self.on_refresh:
            self.on_refresh()
