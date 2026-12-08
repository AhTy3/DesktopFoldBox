"""
DialogManager — 对话框创建、设置管理和盒子创建

从 DesktopManager 提取的对话框和 UI 交互逻辑。
"""

from src.ui.app_shutdown import quit_app
import logging
import os

from PySide6.QtWidgets import (
    QInputDialog,
    QDialog,
    QMessageBox,
)

from src.core.autostart import is_autostart_enabled, set_autostart_enabled
from src.core.box_model import save_app_settings, ensure_box_directories, SETTINGS_FIELDS, resolve_box_directory
from src.core.safety import _is_valid_filename
from src.services.file_service import (
    BATCH_RECORD_FAILURE_PREFIX,
    BATCH_SKIPPED_PREFIX,
)
from src.ui.conflict_batch_dialog import ConflictBatchDialog as _ConflictBatchDialog
from src.ui.style_helper import StyleHelper
from src.utils.paths import safe_join
from src.version import __version__

logger = logging.getLogger(__name__)


class DialogManager:
    """对话框和设置管理"""

    def __init__(self, manager):
        self._mgr = manager

    @staticmethod
    def _sync_file_service_root(manager, new_root: str):
        """根目录变化后同步文件服务及其所有派生目录。"""
        manager._outbox_pending_dir = None
        manager._file_service.root_dir = new_root
        manager._file_service.outbox_pending_dir = manager.outbox_pending_dir
        manager._file_service.trash_dir = os.path.join(new_root, ".trash")

    # ---- 新建盒子 ----

    def create_new_box(self):
        """新建盒子"""
        mgr = self._mgr
        name, ok = QInputDialog.getText(None, "新建盒子", "输入盒子名称:")
        if not ok or not name:
            return
        name = name.strip()
        if not name:
            return
        if not _is_valid_filename(name):
            QMessageBox.warning(
                None, "创建失败",
                "名称必须是合法的单个目录名，不能包含路径或 Windows 保留名称。",
            )
            return

        if any(box.name.casefold() == name.casefold() for box in mgr.boxes_config.boxes):
            QMessageBox.warning(None, "创建失败", "已有同名盒子。")
            return

        box_dir = safe_join(mgr.boxes_config.root_dir, name)
        if not box_dir:
            QMessageBox.warning(None, "创建失败", "盒子目录路径不安全。")
            return

        try:
            os.makedirs(box_dir, exist_ok=True)
        except OSError as error:
            QMessageBox.warning(None, "创建失败", f"无法创建盒子目录：{error}")
            return

        import uuid
        box_id = f"box_{uuid.uuid4().hex[:8]}"

        # 计算偏移位置
        bx, by = 100, 100
        if mgr.boxes:
            last = mgr.boxes[-1]
            bx = last.x() + 30
            by = last.y() + 30

        from src.core.box_model import BoxConfig, BoxPosition
        new_cfg = BoxConfig(
            id=box_id, name=name,
            position=BoxPosition(bx, by),
            collapsed=True,
        )
        mgr.boxes_config.boxes.append(new_cfg)

        # 创建 FoldBox
        from src.ui.fold_box import FoldBox
        box = FoldBox(new_cfg, box_dir=box_dir, manager=mgr)
        box.state_changed.connect(mgr.on_box_state_changed)
        box.position_changed.connect(mgr.on_box_position_changed)
        box._sync_available_boxes()
        mgr.boxes.append(box)

        # 应用全局设置
        mgr.apply_global_settings()
        box.play_entry_animation()

        # 保存
        mgr.request_save()

        if self._mgr.history_service.append(
            "box_create", source="", target=box_dir, box=name
        ) is False:
            QMessageBox.warning(None, "历史记录保存失败", "盒子已创建，但操作历史未能保存。")

        logger.info(f"新建盒子: {name} (id={box_id})")

    # ---- 最近操作 & 待确认区 ----

    def show_recent_ops(self):
        """打开最近操作中心"""
        from src.ui.recent_ops_dialog import RecentOperationsDialog
        dlg = RecentOperationsDialog(history_service=self._mgr.history_service)
        dlg.exec()

    def get_pending_count(self) -> int:
        """获取待确认区文件数量"""
        pending_dir = self._mgr.outbox_pending_dir
        if not os.path.isdir(pending_dir):
            return 0
        try:
            return len([e for e in os.scandir(pending_dir)])
        except Exception:
            return 0

    def show_pending_manager(self):
        """打开待确认区管理"""
        from src.ui.pending_manager import PendingManagerDialog
        dlg = PendingManagerDialog(self._mgr.outbox_pending_dir,
                                   history_service=self._mgr.history_service)
        dlg.exec()

    def show_trash_manager(self):
        """打开回收站管理"""
        from src.ui.trash_dialog import TrashManagerDialog
        dlg = TrashManagerDialog(self._mgr.boxes_config.root_dir,
                                history_service=self._mgr.history_service)
        dlg.exec()

    # ---- Z 序模式 ----

    def set_z_order_mode(self, mode: str):
        """切换 Z 序模式（即时生效并保存）"""
        mgr = self._mgr
        mgr.app_settings["z_order_mode"] = mode
        if not save_app_settings(mgr.app_settings):
            QMessageBox.warning(mgr, "设置保存失败", "显示层级已在本次运行中应用，但未写入配置文件。")
        mgr.apply_global_settings()

        # 如果在 smart temp state 下切走了，清除定时器
        if mode != "smart":
            mgr._smart_temp_timer.stop()
            mgr.return_boxes_to_desktop_layer()

        # 重建托盘菜单以更新层级子菜单的标记
        mgr._tray_manager.setup_tray()

    # ---- 设置 ----

    def show_settings(self):
        """Pause filing before settings can change storage or box rules."""
        mgr = self._mgr
        scanner = getattr(mgr, "_scanner", None)
        if scanner is not None:
            if scanner.is_busy():
                mgr._show_status_feedback("正在归纳文件，请稍后打开设置。", "warning")
                return
            scanner.stop()
        try:
            self._show_settings()
        finally:
            if scanner is not None:
                mgr._sync_scanner()

    def _show_settings(self):
        mgr = self._mgr
        from src.ui.settings_dialog import SettingsDialog
        old_root = mgr.boxes_config.root_dir
        dialog = SettingsDialog(mgr.boxes_config, mgr.app_settings,
                               history_service=self._mgr.history_service)
        if dialog.exec() == QDialog.Accepted:
            settings = dialog.get_settings()
            old_theme_name = mgr.app_settings.get("theme_name", "light_glass")
            new_root = settings["root_dir"]

            if new_root != old_root:
                mgr.boxes_config.root_dir = new_root
                ensure_box_directories(mgr.boxes_config)
                for box in mgr.boxes:
                    new_dir = resolve_box_directory(new_root, box.config)
                    if new_dir:
                        box.set_box_directory(new_dir)
                self._sync_file_service_root(mgr, new_root)
                logger.info(f"根目录更新: {old_root} -> {new_root}")

            requested_autostart = settings.get("autostart_enabled", False)
            autostart_ok, autostart_error = set_autostart_enabled(requested_autostart)
            if not autostart_ok:
                settings["autostart_enabled"] = is_autostart_enabled()
                QMessageBox.warning(None, "开机启动设置失败", autostart_error)

            # 保存全局设置到 settings.json
            for key in SETTINGS_FIELDS:
                if key in settings:
                    mgr.app_settings[key] = settings[key]
            settings_saved = save_app_settings(mgr.app_settings)
            if not settings_saved:
                QMessageBox.warning(
                    dialog, "设置保存失败",
                    "设置已在本次运行中应用，但未写入配置文件。"
                    + ("根目录已切换，请勿清理新存储位置；重启后配置可能仍指向旧路径。" if new_root != old_root else "")
                    + "请检查配置目录权限后重试。",
                )

            if dialog.boxes_reconfigured:
                if dialog.pending_boxes is not None:
                    mgr.boxes_config.boxes = dialog.pending_boxes
                for box in mgr.boxes:
                    box.hide()
                    box.deleteLater()
                mgr.boxes.clear()
                ensure_box_directories(mgr.boxes_config)
                mgr.create_boxes()

            # V1.5 即时应用主题
            StyleHelper.set_theme(
                theme_name=settings.get("theme_name", "light_glass"),
                accent_color=settings.get("accent_color", "#4A90D9"),
                corner_radius=settings.get("corner_radius", 12),
                shadow_enabled=settings.get("shadow_enabled", True),
                compact_mode=settings.get("compact_mode", False),
            )
            for box in mgr.boxes:
                box.file_grid.refresh_style()

            # 将全局设置应用到所有盒子
            mgr.apply_global_settings()
            if settings.get("theme_name", "light_glass") != old_theme_name:
                for box in mgr.boxes:
                    box.play_theme_transition()

            boxes_saved = mgr.save_state()
            if not boxes_saved:
                detail = (
                    f"新位置：{new_root}\n"
                    "根目录已在本次运行中切换，但盒子配置未写入。请勿清理新旧位置，"
                    "重启后可能仍指向旧路径。"
                    if new_root != old_root else "盒子配置未写入磁盘，原配置文件已保留。"
                )
                QMessageBox.warning(dialog, "盒子配置保存失败", detail)
            if settings_saved and boxes_saved:
                logger.info("设置已保存")
            else:
                logger.warning("设置已应用，但配置文件未完整保存")

    def show_pending_conflicts(self):
        """弹出待分类冲突文件，批量选择归类到哪个盒子（替代逐个弹窗）。"""
        mgr = self._mgr
        conflicts = mgr.get_pending_conflicts()
        if not conflicts:
            QMessageBox.information(None, "待分类文件", "当前没有待分类的文件。")
            return
        box_ids = {b.config.name: b.config.id for b in mgr.boxes}
        if not box_ids:
            QMessageBox.information(None, "待分类文件", "没有可用的盒子，无法归类。")
            return

        names = sorted(box_ids.keys())
        name_by_id = {box_id: name for name, box_id in box_ids.items()}
        dialog = self._build_conflict_dialog(conflicts, names, name_by_id)
        if dialog.exec() != QDialog.Accepted:
            return  # 用户取消 → 冲突队列原样保留

        choices = dialog.collect_choices()
        classified = 0
        record_failures = []
        skipped = []
        failures = []
        for entry_path, box_name, remember in choices:
            target_id = box_ids[box_name]
            ok2, msg = mgr.resolve_conflict(entry_path, target_id, remember=remember)
            if ok2:
                classified += 1
                if msg.startswith(BATCH_RECORD_FAILURE_PREFIX):
                    record_failures.append((
                        entry_path, msg[len(BATCH_RECORD_FAILURE_PREFIX):]
                    ))
            elif msg.startswith(BATCH_SKIPPED_PREFIX):
                skipped.append((
                    entry_path, msg[len(BATCH_SKIPPED_PREFIX):]
                ))
            else:
                failures.append((entry_path, msg))
        if classified:
            mgr.request_save()
            mgr.refresh_all_boxes()
        summary = (
            f"文件操作成功 {classified} 个；跳过 {len(skipped)} 个；"
            f"文件操作失败 {len(failures)} 个；"
            f"附加记录失败 {len(record_failures)} 个。"
        )
        if failures or record_failures:
            details = [
                f"文件操作失败：{path}\n{message}"
                for path, message in failures
            ] + [
                f"附加记录失败：{path}\n{message}"
                for path, message in record_failures
            ]
            details = details[:5]
            issue_count = len(failures) + len(record_failures)
            if issue_count > 5:
                details.append(f"另有 {issue_count - 5} 条失败详情未在此列出。")
            QMessageBox.warning(
                None,
                "待分类处理结果需检查",
                summary + "\n\n" + "\n\n".join(details),
            )
        elif classified or skipped:
            mgr._show_status_feedback(
                summary, "warning" if skipped else "success"
            )

    def _build_conflict_dialog(self, conflicts, names, name_by_id=None) -> "QDialog":
        return _ConflictBatchDialog(conflicts, names, name_by_id)

    def show_about(self):
        """显示关于对话框"""
        QMessageBox.information(
            None,
            "关于 DesktopFoldBox",
            f"DesktopFoldBox v{__version__}\n"
            "桌面折叠收纳盒\n"
            "作者: AhTy\n"
            f"Copyright © 2026 AhTy\n\n"
            "将文件和文件夹从桌面或资源管理器\n"
            "拖入收纳盒，自动归类整理。\n\n"
            "右键盒子标题栏查看更多选项。\n"
            "系统托盘图标可隐藏/显示所有盒子。",
        )

    def quit_app(self):
        quit_app(self._mgr)
