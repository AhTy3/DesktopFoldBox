"""
FoldBoxInteractionHelper — 鼠标交互/缩放/拖放/右键菜单

处理 FoldBox 的鼠标事件逻辑、缩放检测与执行、文件拖放、右键菜单构建。
通过 self.box 访问 FoldBox 实例。
"""

from src.ui.fold_box_resize import FoldBoxResizeMixin
import os
import logging

from PySide6.QtCore import QEvent, QObject, Qt, QSize, QTimer
from PySide6.QtGui import (
    QMouseEvent,
    QDragEnterEvent,
    QDropEvent,
    QCursor,
    QFont,
    QPixmap,
    QPainter,
    QColor,
    QIcon,
)
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QMessageBox,
    QLabel,
)

from src.core.file_ops import safe_copy
from src.services.file_service import BATCH_RECORD_FAILURE_PREFIX, BATCH_SKIPPED_PREFIX
from src.ui.constants import _SIZE_MAX, _EXPANDED_MIN_W, _EXPANDED_MIN_H
from src.ui.folder_drop_dialog import FolderDropDialog
from src.ui.status_feedback import show_status

logger = logging.getLogger(__name__)

from src.ui.fold_box_menu import FoldBoxMenuMixin


class FoldBoxInteractionHelper(FoldBoxResizeMixin, FoldBoxMenuMixin):
    """鼠标交互/缩放/拖放/右键菜单"""

    def __init__(self, box):
        self.box = box
        self._snap_animation = None
        self._drag_temp_expanded = False
        self._drag_expand_timer = QTimer(box if isinstance(box, QObject) else None)
        self._drag_expand_timer.setSingleShot(True)
        self._drag_expand_timer.setInterval(220)
        self._drag_expand_timer.timeout.connect(self._expand_on_drag_hover)


    # ---- hover / child-widget event lifecycle ----

    def handle_pointer_enter(self):
        """记录鼠标进入整个盒子，并取消待执行的自动收纳。"""
        box = self.box
        was_hovered = box._hovered
        box._hovered = True
        box._auto_timer.stop()
        box._update_toolbar_visibility()
        if not was_hovered and box._z_order_mode == "smart" and box._smart_temp_show:
            if box.manager and hasattr(box.manager, "_on_box_hovered"):
                box.manager._on_box_hovered()
        if box._display_mode == "drawer" and box._collapsed:
            if box._hover_expand_enabled:
                box._drawer_collapse_timer.stop()
                box._drawer_hover_timer.start(box._drawer_hover_delay)
        elif box._hover_expand_enabled and box._collapsed:
            box._state_mgr.request_collapse_state(False, "HOVER_EXPAND")

    def handle_pointer_leave(self):
        """鼠标确认离开盒子后，按当前显示形态启动自动收纳。"""
        box = self.box
        was_hovered = box._hovered
        box._hovered = False
        box._update_toolbar_visibility()
        if was_hovered and box._z_order_mode == "smart" and box._smart_temp_show:
            if box.manager and hasattr(box.manager, "_on_box_unhovered"):
                box.manager._on_box_unhovered()
        if box._display_mode == "drawer":
            box._drawer_hover_timer.stop()
            if not box._pinned and not box._collapsed:
                box._drawer_collapse_timer.start(box._drawer_collapse_delay)
        elif not box._pinned and not box._dragging:
            box._auto_timer.start(box.AUTO_COLLAPSE_DELAY_MS)

    def sync_hover_from_cursor(self):
        """根据全局鼠标位置避免子控件切换时误收纳。"""
        box = self.box
        local_pos = box.mapFromGlobal(QCursor.pos())
        if box.rect().contains(local_pos):
            self.handle_pointer_enter()
        else:
            self.handle_pointer_leave()

    def handle_event_filter(self, watched, event):
        """处理子控件 Enter/Leave；Qt override 负责调用 super。"""
        box = self.box
        if box._workerw_mounted and event.type() in (QEvent.MouseMove, QEvent.Leave):
            if event.type() == QEvent.Leave:
                QTimer.singleShot(0, box, self.sync_hover_from_cursor)
        if watched in getattr(box, "_hover_watch_widgets", ()):
            if event.type() == QEvent.Enter:
                self.handle_pointer_enter()
            elif event.type() == QEvent.Leave:
                QTimer.singleShot(0, box, self.sync_hover_from_cursor)

    # ---- 鼠标事件处理 ----

    def handle_mouse_press(self, event: QMouseEvent) -> bool:
        """处理鼠标按下。返回 True 表示已消费事件。"""
        box = self.box
        if event.button() == Qt.RightButton:
            if box._display_mode == "drawer" or event.position().y() <= box.TITLE_HEIGHT:
                self.show_context_menu(event.position().toPoint())
                return True

        if event.button() == Qt.LeftButton:
            pos = event.position().toPoint()
            edge = self.detect_resize_edge(pos.x(), pos.y())
            if edge and not box._locked and box._resize_enabled:
                box._state_mgr.dispatch("START_RESIZE")
                box._resizing = True
                box._resize_edge = edge
                box.setMinimumSize(_EXPANDED_MIN_W, _EXPANDED_MIN_H)
                box.setMaximumSize(_SIZE_MAX, _SIZE_MAX)
                box._resize_start_pos = box.mapToGlobal(pos)
                box._resize_start_size = QSize(box.width(), box.height())
                box._resize_start_geo = (box.x(), box.y(), box.width(), box.height())
                return True

            handle = getattr(box, '_resize_handle', None)
            if handle and handle.isVisible():
                handle_rect = handle.geometry()
                if handle_rect.contains(pos.x(), pos.y()):
                    if not box._locked and box._resize_enabled:
                        box._state_mgr.dispatch("START_RESIZE")
                        box._resizing = True
                        box._resize_edge = "bottomright"
                        box.setMinimumSize(_EXPANDED_MIN_W, _EXPANDED_MIN_H)
                        box.setMaximumSize(_SIZE_MAX, _SIZE_MAX)
                        box._resize_start_pos = box.mapToGlobal(pos)
                        box._resize_start_size = QSize(box.width(), box.height())
                        box._resize_start_geo = (box.x(), box.y(), box.width(), box.height())
                        return True

            if event.position().y() <= box.TITLE_HEIGHT:
                if box._display_mode == "drawer":
                    return True
                if not box._locked:
                    box._state_mgr.dispatch("START_MOVE")
                    box._dragging = True
                    box._drag_offset = pos
                    box.setWindowOpacity(0.75)
                    return True

        return False

    def handle_mouse_move(self, event: QMouseEvent) -> bool:
        """处理鼠标移动。返回 True 表示已消费事件。"""
        box = self.box
        if box._resizing and box._resize_edge:
            global_pos = box.mapToGlobal(event.position().toPoint())
            dx = global_pos.x() - box._resize_start_pos.x()
            dy = global_pos.y() - box._resize_start_pos.y()
            sx, sy, sw, sh = box._resize_start_geo
            screen = box.screen() or QApplication.primaryScreen()
            max_w = screen.availableGeometry().width() if screen else 3840
            max_h = screen.availableGeometry().height() if screen else 2160
            MIN_W, MIN_H = 260, 120

            new_x, new_y, new_w, new_h = sx, sy, sw, sh
            edge = box._resize_edge

            if "right" in edge:
                new_w = max(MIN_W, min(max_w, sw + dx))
            if "bottom" in edge:
                new_h = max(MIN_H, min(max_h, sh + dy))
            if "left" in edge:
                proposed_w = sw - dx
                clamped_w = max(MIN_W, min(max_w, proposed_w))
                actual_dx = sw - clamped_w
                new_x = sx + actual_dx
                new_w = clamped_w
            if "top" in edge:
                proposed_h = sh - dy
                clamped_h = max(MIN_H, min(max_h, proposed_h))
                actual_dy = sh - clamped_h
                new_y = sy + actual_dy
                new_h = clamped_h

            if hasattr(box, "move_screen"):
                box.move_screen(new_x, new_y)
            else:
                box.move(new_x, new_y)
            box.resize(new_w, new_h)
            box.config.position.x = new_x
            box.config.position.y = new_y
            return True

        if box._dragging:
            new_pos = box.mapToGlobal(event.position().toPoint() - box._drag_offset)
            screens = QApplication.screens()
            if screens:
                virtual_geo = screens[0].availableGeometry()
                for screen in screens[1:]:
                    virtual_geo = virtual_geo.united(screen.availableGeometry())
                max_x = virtual_geo.right() + 1 - box.width()
                max_y = virtual_geo.bottom() + 1 - box.height()
                new_pos.setX(max(virtual_geo.left(), min(new_pos.x(), max_x)))
                new_pos.setY(max(virtual_geo.top(), min(new_pos.y(), max_y)))
            if hasattr(box, "move_screen"):
                box.move_screen(new_pos.x(), new_pos.y())
            else:
                box.move(new_pos)
            box.config.position.x = new_pos.x()
            box.config.position.y = new_pos.y()
            box.position_changed.emit(box.config.id, new_pos.x(), new_pos.y())
            return True

        pos = event.position().toPoint()
        edge = self.detect_resize_edge(pos.x(), pos.y())
        box.setCursor(self.cursor_for_edge(edge))
        return False

    def handle_mouse_release(self, event: QMouseEvent) -> bool:
        """处理鼠标释放。返回 True 表示已消费事件。"""
        box = self.box
        if event.button() == Qt.LeftButton:
            if box._resizing:
                box._resizing = False
                box._resize_edge = None
                box._state_mgr.dispatch("END_RESIZE")
                box.config.position.x = box.x()
                box.config.position.y = box.y()
                box.config.size.width = box.width()
                box.config.size.height = box.height()
                box._saved_expanded_size = (box.width(), box.height())
                box._apply_surface_visibility()
                self.update_resize_handle_visibility()
                box._state_mgr._save_box_config()
                box.setCursor(Qt.ArrowCursor)
                return True
            if box._dragging:
                box._dragging = False
                box._state_mgr.dispatch("END_MOVE")
                box._state_mgr._save_box_config()
                box._ops.apply_opacity()
                return True
        return False

    # ---- 文件拖放 ----

    def _classify_drop(self, event):
        """验证整组拖入内容，并统一决定文件的移动/复制模式。"""
        mime_data = event.mimeData()
        if not mime_data.hasUrls():
            return None

        items = []
        has_files = False
        has_folders = False
        for url in mime_data.urls():
            if not url.isLocalFile():
                return None
            local_path = url.toLocalFile()
            # ponytail: 拖放拒绝符号链接，避免把链接目标误作普通文件承诺处理。
            if (
                not local_path
                or os.path.islink(local_path)
                or not os.path.exists(local_path)
            ):
                return None
            if os.path.isfile(local_path):
                item_kind = "file"
                has_files = True
            elif os.path.isdir(local_path):
                item_kind = "folder"
                has_folders = True
            else:
                return None
            items.append((local_path, item_kind))

        if not items or not self.box.box_dir or not os.path.isdir(self.box.box_dir):
            return None
        return {
            "items": items,
            "has_files": has_files,
            "has_folders": has_folders,
            "copy_files": bool(event.keyboardModifiers() & Qt.ControlModifier),
        }

    def _show_drop_preview(self, payload):
        box = self.box
        if not box._drag_hovered:
            box._state_mgr.dispatch("FILE_DRAG_ENTER")
        box._drag_hovered = True

        if payload["has_files"] and payload["has_folders"]:
            file_action = "复制" if payload["copy_files"] else "移动"
            hint = f"文件按{file_action}处理；文件夹释放后选择操作"
        elif payload["has_folders"]:
            hint = "放入文件夹（释放后选择操作）"
        elif payload["copy_files"]:
            hint = f"复制到「{box.config.name}」"
        else:
            hint = f"移动到「{box.config.name}」"

        if box._drop_hint.text() != hint:
            box._drop_hint.setText(hint)
        box._set_drop_feedback(True)
        box.update()

    def _expand_on_drag_hover(self):
        """拖拽经过折叠/贴边盒子时临时展开，方便直接放手收纳。"""
        box = self.box
        if not box._drag_hovered or not getattr(box, "_collapsed", False):
            return
        self._drag_temp_expanded = True
        if getattr(box, "_display_mode", "box") == "drawer":
            box._drawer_collapse_timer.stop()
            box._state_mgr.request_collapse_state(False, "DRAWER_HOVER_EXPAND")
        else:
            box._state_mgr.request_collapse_state(False, "HOVER_EXPAND")

    def _finish_drag_temp_expand(self, delay_ms: int = 0):
        self._drag_expand_timer.stop()
        if not self._drag_temp_expanded:
            return
        self._drag_temp_expanded = False

        def _collapse():
            box = self.box
            if box._drag_hovered or getattr(box, "_pinned", False) or getattr(box, "_collapsed", False):
                return
            event = ("DRAWER_AUTO_COLLAPSE"
                     if getattr(box, "_display_mode", "box") == "drawer" else "AUTO_COLLAPSE")
            box._state_mgr.request_collapse_state(True, event)

        if delay_ms > 0:
            if isinstance(self.box, QObject):
                QTimer.singleShot(delay_ms, self.box, _collapse)
            else:
                QTimer.singleShot(delay_ms, _collapse)
        else:
            _collapse()

    def handle_drag_enter(self, event: QDragEnterEvent):
        """仅接受可执行的本地文件或文件夹拖入。"""
        payload = self._classify_drop(event)
        if payload is None:
            if self.box._drag_hovered:
                self.handle_drag_leave()
            event.ignore()
            return
        self._show_drop_preview(payload)
        if getattr(self.box, "_collapsed", False) and not self._drag_expand_timer.isActive():
            self._drag_expand_timer.start()
        event.acceptProposedAction()

    def handle_drag_move(self, event):
        """更新 Ctrl 模式提示，并拒绝无效或已失效的拖入内容。"""
        payload = self._classify_drop(event)
        if payload is None:
            if self.box._drag_hovered:
                self.handle_drag_leave()
            event.ignore()
            return
        self._show_drop_preview(payload)
        event.acceptProposedAction()

    def handle_drag_leave(self):
        """拖离"""
        self.box._state_mgr.dispatch("FILE_DRAG_LEAVE")
        self.box._drag_hovered = False
        self.box._set_drop_feedback(False)
        self._finish_drag_temp_expand(delay_ms=0)
        self.box.update()

    def handle_drop(self, event: QDropEvent):
        """处理文件拖放，并将单次拖放结果汇总反馈。"""
        box = self.box
        was_hovered = box._drag_hovered
        box._drag_hovered = False
        box._set_drop_feedback(False)
        self._finish_drag_temp_expand(delay_ms=350)
        box.update()

        payload = self._classify_drop(event)
        if payload is None:
            if was_hovered:
                box._state_mgr.dispatch("FILE_DRAG_LEAVE")
            event.ignore()
            return
        box._state_mgr.dispatch("FILE_DROP_OK")
        drop_items = payload["items"]
        is_ctrl = payload["copy_files"]
        cancelled = False
        completed = 0
        failures = []
        completed_targets = []
        completed_kinds = []

        for index, (local_path, item_kind) in enumerate(drop_items):
            if item_kind == "file":
                if is_ctrl:
                    success, result = safe_copy(local_path, box.box_dir)
                    if success:
                        completed += 1
                        completed_targets.append(result)
                        completed_kinds.append("copy")
                        is_between = box.box_dir and local_path.startswith(
                            os.path.dirname(box.box_dir))
                        try:
                            history_saved = box.manager.history_service.append(
                                "copy_between_boxes" if is_between else "copy_in",
                                source=local_path, target=result, box=box.config.name,
                            )
                        except Exception:
                            logger.exception("文件已复制，但操作历史保存异常")
                            history_saved = False
                        if history_saved is False:
                            failures.append((
                                local_path,
                                f"{BATCH_RECORD_FAILURE_PREFIX}文件已复制，但操作历史未能保存。",
                            ))
                    else:
                        prefix = (
                            BATCH_SKIPPED_PREFIX
                            if "源文件不存在" in (result or "") else ""
                        )
                        failures.append((local_path, prefix + (result or "复制失败")))
                else:
                    target_path = os.path.join(box.box_dir, os.path.basename(local_path))
                    overwrite = False
                    if os.path.lexists(target_path):
                        reply = QMessageBox.question(
                            box, "文件已存在",
                            f"盒子中已存在「{os.path.basename(local_path)}」\n"
                            "继续后旧文件会保留为同目录 .bak 备份（重名时自动编号），不直接删除。\n"
                            "是否继续？",
                            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
                        )
                        if reply == QMessageBox.No:
                            cancelled = True
                            failures.extend(
                                (
                                    skipped_path,
                                    f"{BATCH_SKIPPED_PREFIX}用户取消冲突操作，未执行此项及后续项目",
                                )
                                for skipped_path, _ in drop_items[index:]
                            )
                            break
                        overwrite = True
                    file_service = getattr(box.manager, "_file_service", None)
                    if file_service is None:
                        success, result = False, "文件服务不可用"
                    else:
                        success, result = file_service.move_into_box(
                            local_path, box, overwrite=overwrite,
                        )
                    if success:
                        completed += 1
                        completed_targets.append(target_path)
                        completed_kinds.append("move")
                        if result:
                            failures.append((
                                local_path, BATCH_RECORD_FAILURE_PREFIX + result,
                            ))
                    else:
                        prefix = (
                            BATCH_SKIPPED_PREFIX
                            if "源文件不存在" in (result or "") else ""
                        )
                        failures.append((
                            local_path, prefix + (result or "文件移动失败"),
                        ))
            elif item_kind == "folder":
                folder_result = self._handle_folder_drop(local_path)
                if folder_result is None:
                    failures.append((
                        local_path, f"{BATCH_SKIPPED_PREFIX}已取消文件夹操作",
                    ))
                    continue
                success, result, target_path, kind = folder_result
                if success:
                    completed += 1
                    completed_targets.append(target_path)
                    completed_kinds.append(kind)
                    if result:
                        failures.append((
                            local_path, BATCH_RECORD_FAILURE_PREFIX + result,
                        ))
                else:
                    failures.append((local_path, result or "文件夹操作失败"))

        if box.manager and hasattr(box.manager, 'refresh_all_boxes'):
            box.manager.refresh_all_boxes()
        else:
            box.refresh_files()

        def success_message(count):
            kinds = set(completed_kinds)
            if kinds == {"copy"}:
                action = f"已复制到「{box.config.name}」"
            elif kinds == {"move"}:
                action = f"已移动到「{box.config.name}」"
            elif kinds == {"shortcut"}:
                action = f"已创建「{box.config.name}」中的快捷入口"
            else:
                action = f"已完成拖入「{box.config.name}」"
            names = [os.path.basename(path) for path in completed_targets[:3]]
            if count > len(names):
                names.append(f"等 {count} 项")
            detail = f"：{'、'.join(names)}" if names else ""
            return f"{action} {count} 项{detail}"

        report = getattr(box.manager, "_report_batch", None)
        if callable(report):
            report(
                completed, failures, "拖入失败", "拖入失败", success_message,
            )
        elif failures:
            details = "\n\n".join(f"{path}\n{message}" for path, message in failures[:5])
            QMessageBox.warning(
                box, "拖入结果", f"成功 {completed} 项；需检查 {len(failures)} 项。\n\n{details}",
            )
        elif completed:
            show_status(success_message(completed))

        if cancelled:
            event.ignore()
            return
        event.acceptProposedAction()

    def _handle_folder_drop(self, folder_path: str):
        """执行选定的文件夹拖入操作，返回结果供整次拖放统一反馈。"""
        box = self.box
        folder_name = os.path.basename(folder_path)
        dialog = FolderDropDialog(folder_name, box)
        choice = dialog.exec()

        if choice == FolderDropDialog.MOVE:
            if not box.box_dir:
                return False, "盒子目录不可用，文件夹未移动。", "", "move"
            source_real = os.path.normcase(os.path.realpath(os.path.abspath(folder_path)))
            target_root = os.path.normcase(
                os.path.realpath(os.path.abspath(box.box_dir))
            )
            try:
                contains_target = os.path.commonpath((source_real, target_root)) == source_real
            except ValueError:
                contains_target = False
            if contains_target:
                return False, "不能将包含目标盒子目录的文件夹移入自身。", "", "move"

            file_service = getattr(box.manager, "_file_service", None)
            if file_service is None:
                return False, "文件服务不可用，文件夹未移动。", "", "move"
            success, result = file_service.move_into_box(folder_path, box)
            target_path = os.path.join(box.box_dir, folder_name)
            return success, result, target_path, "move"
        elif choice == FolderDropDialog.SHORTCUT:
            shortcut_service = getattr(box.manager, "shortcut_service", None)
            if shortcut_service is None:
                return False, "快捷方式服务不可用。", "", "shortcut"
            shortcut_path = shortcut_service.create(folder_path, box.box_dir, folder_name)
            if not shortcut_path:
                return False, "无法创建快捷方式。", "", "shortcut"
            return True, "", shortcut_path, "shortcut"
        return None
