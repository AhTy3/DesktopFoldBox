"""
FoldBoxOperationsHelper — 盒子操作/设置/显示

处理 FoldBox 的重命名、锁定、隐藏、透明度、颜色等操作。
通过 self.box 访问 FoldBox 实例。
"""

from src.ui.fold_box_rename import FoldBoxRenameMixin
from src.ui.fold_box_file_actions import FoldBoxFileActionsMixin
import os
import logging

from PySide6.QtCore import QUrl, QTimer, QFileSystemWatcher
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox

from src.ui.style_helper import StyleHelper
from src.ui.fold_box_state import compute_fit_size, compute_auto_fit_size
from src.ui.constants import _EXPANDED_MIN_W, _EXPANDED_MIN_H
from src.version import __version__

logger = logging.getLogger(__name__)

# 非激活窗口的标题/内容 alpha 衰减系数
INACTIVE_DIM_FACTOR = 0.85


class FoldBoxOperationsHelper(FoldBoxRenameMixin, FoldBoxFileActionsMixin):
    """盒子操作/设置/显示"""

    def __init__(self, box):
        self.box = box

    # ---- 重命名 ----


    def open_box_directory(self):
        """在资源管理器中打开盒子目录"""
        box = self.box
        if box.box_dir and os.path.isdir(box.box_dir):
            QDesktopServices.openUrl(QUrl.fromLocalFile(box.box_dir))

    # ---- 新建/锁定/隐藏 ----

    def new_box(self):
        """新建盒子"""
        box = self.box
        if box.manager and hasattr(box.manager, '_create_new_box'):
            box.manager._create_new_box()

    def toggle_lock(self):
        """切换锁定状态"""
        box = self.box
        box.set_locked(not box._locked)
        bc = self._find_box_config()
        if bc is not None:
            bc.locked = box._locked
            self._save()

    def hide_self(self):
        """隐藏此盒子"""
        box = self.box
        box.config.visible = False
        box.hide()
        bc = self._find_box_config()
        if bc is not None:
            bc.visible = False
            self._save()

    def show_recent_ops(self):
        """打开最近操作中心"""
        from src.ui.recent_ops_dialog import RecentOperationsDialog
        dlg = RecentOperationsDialog(self.box)
        dlg.exec()

    # ---- 透明度 ----

    def set_opacity_mode(self, mode: int):
        """设置透明度模式: 0=背景透明，1=全局透明"""
        box = self.box
        box._opacity_mode = mode
        self.apply_opacity()

    def apply_opacity(self):
        """根据透明度和模式应用视觉效果"""
        box = self.box
        t = StyleHelper.theme()
        cr = StyleHelper.corner_radius()
        if box._opacity_mode == 1:
            box.setWindowOpacity(box.config.opacity)
            box.title_bar.setStyleSheet(StyleHelper.title_bar_style())
            box.content_area.setStyleSheet(StyleHelper.content_area_style())
        else:
            box.setWindowOpacity(1.0)
            settings = getattr(getattr(box, "manager", None), "app_settings", None) or {}
            try:
                ratio = max(0.3, min(1.0, float(settings.get("title_opacity_ratio", 1.0))))
            except (TypeError, ValueError):
                ratio = 1.0
            inactive = 1.0 if getattr(box, "_window_active", True) else INACTIVE_DIM_FACTOR
            alpha_t = int(255 * box.config.opacity * ratio * inactive)
            alpha_c = int(235 * box.config.opacity * inactive)
            alpha_t_hover = min(255, int(alpha_t * 1.04))
            title_rgb = StyleHelper.safe_parse_rgb(t.bg_title, (255, 255, 255))
            content_rgb = StyleHelper.safe_parse_rgb(t.bg_content, (255, 255, 255))
            title_bg = ",".join(str(channel) for channel in title_rgb)
            content_bg = ",".join(str(channel) for channel in content_rgb)
            box.title_bar.setStyleSheet(
                f"FoldBoxTitleBar{{background:rgba({title_bg},{alpha_t});"
                f"border-top-left-radius:{cr}px;border-top-right-radius:{cr}px;"
                f"border:1px solid {t.border_color};border-bottom:none;}}"
                f"FoldBoxTitleBar:hover{{background:rgba({title_bg},{alpha_t_hover});}}"
            )
            box.content_area.setStyleSheet(
                f"#foldBoxContent{{background:rgba({content_bg},{alpha_c});"
                f"border-bottom-left-radius:{cr}px;border-bottom-right-radius:{cr}px;"
                f"border:1px solid {t.border_color};border-top:none;}}"
            )
        box.title_bar.refresh_content_style()

    def set_opacity(self, percent: int):
        """设置盒子透明度"""
        box = self.box
        value = max(10, min(100, percent)) / 100.0
        box.config.opacity = value
        self.apply_opacity()
        bc = self._find_box_config()
        if bc is not None:
            bc.opacity = value
            self._save()

    def set_window_active(self, active: bool):
        """窗口激活态变化：非激活时标题/内容降存在感（模式 0）。"""
        box = self.box
        if getattr(box, "_window_active", True) == active:
            return
        box._window_active = active
        self.apply_opacity()

    def show_about(self):
        """显示关于对话框"""
        QMessageBox.information(
            self.box, "关于",
        f"DesktopFoldBox v{__version__}\n桌面折叠收纳盒\n\n"
            "作者: AhTy\n"
            f"Copyright © 2026 AhTy\n\n"
            "将文件拖入盒子自动整理。\n右键标题栏查看更多选项。"
        )

    def quit_app(self):
        """退出应用"""
        if self.box.manager:
            self.box.manager.quit_app()

    # ---- 颜色 ----

    def set_box_color(self, hex_color: str):
        """设置盒子主题色"""
        box = self.box
        if not hex_color or hex_color.startswith("#") is False:
            return
        box.config.color = hex_color
        box.title_bar._color = hex_color
        box.title_bar.update()
        box._save_box_config()

    # ---- 配置查找 / 保存辅助方法 ----

    def _find_box_config(self):
        """查找当前盒子对应的配置条目"""
        box = self.box
        if box.manager and hasattr(box.manager, 'boxes_config'):
            for bc in box.manager.boxes_config.boxes:
                if bc.id == box.config.id:
                    return bc
        return None

    def _save(self):
        """请求保存配置"""
        box = self.box
        if box.manager and hasattr(box.manager, 'request_save'):
            box.manager.request_save()

    # ---- 尺寸 ----

    def set_auto_fit_content(self, enabled: bool):
        box = self.box
        changed = box._auto_fit_content != bool(enabled)
        box._auto_fit_content = bool(enabled)
        if enabled and not hasattr(self, '_content_watcher'):
            self._fit_timer = QTimer(box)
            self._fit_timer.setSingleShot(True)
            self._fit_timer.timeout.connect(self._auto_fit_content_size)
            self._content_refresh_timer = QTimer(box)
            self._content_refresh_timer.setSingleShot(True)
            self._content_refresh_timer.setInterval(120)
            self._content_refresh_timer.timeout.connect(box.refresh_files)
            self._content_watcher = QFileSystemWatcher(box)
            self._content_watcher.directoryChanged.connect(
                lambda _path: self._content_refresh_timer.start()
            )
        self.watch_content_directory()
        if changed:
            box.file_grid.MAX_VISIBLE = (
                max(0, box._drawer_max_items)
                if not enabled and box._view_state == 'drawer' else box.MAX_VISIBLE_ITEMS
            )
            box.refresh_files()
        if enabled:
            self.schedule_auto_fit()
        elif hasattr(self, '_fit_timer'):
            self._fit_timer.stop()
            self._content_refresh_timer.stop()

    def watch_content_directory(self):
        if not hasattr(self, '_content_watcher'):
            return
        paths = self._content_watcher.directories()
        target = self.box.box_dir if self.box._auto_fit_content else ''
        if paths == [target]:
            return
        if paths:
            self._content_watcher.removePaths(paths)
        if target and os.path.isdir(target):
            self._content_watcher.addPath(target)

    def schedule_auto_fit(self, *_args):
        if self.box._auto_fit_content and hasattr(self, '_fit_timer'):
            self._fit_timer.start(80)

    def _auto_fit_content_size(self):
        """只调整展开尺寸；过滤、悬停和折叠不改变持久化显示状态。"""
        box = self.box
        if not box._auto_fit_content or getattr(box.manager, '_quit_started', False):
            return
        if (box._resizing or box._dragging or box._anim_guard.is_locked
                or box._drawer_helper.is_animation_running()):
            self.schedule_auto_fit()
            return
        screen = box.screen() or QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        grid = box.file_grid
        lw = grid.list_widget
        cell = lw.gridSize()
        margins = box.content_area.layout().contentsMargins()
        chrome_w = margins.left() + margins.right() + lw.frameWidth() * 2
        chrome_h = (box.TITLE_HEIGHT + margins.top() + margins.bottom()
                    + grid.count_status_label.sizeHint().height() + lw.frameWidth() * 2)
        # 始终为 panel 工具栏留位，避免鼠标进出引起尺寸反复变化。
        if box._display_mode == 'box' and box._view_state == 'panel':
            chrome_h += box._toolbar.sizeHint().height() + box.content_area.layout().spacing()
        settings = getattr(box.manager, 'app_settings', {}) or {}
        width, height = compute_auto_fit_size(
            grid.directory_count, cell.width() + 2 * lw.spacing(),
            cell.height() + 2 * lw.spacing(), settings.get('grid_columns', 4),
            chrome_w, chrome_h, geo.width(), geo.height(),
        )
        minimum_width = _EXPANDED_MIN_W
        if box._display_mode == 'box' and box._view_state == 'panel':
            minimum_width = max(minimum_width, box._toolbar.minimumSizeHint().width() + chrome_w)
        width = min(geo.width(), max(width, minimum_width))
        size_changed = (width, height) != box._saved_expanded_size
        box._saved_expanded_size = (width, height)
        box.config.size.width, box.config.size.height = width, height
        if not box._state_mgr.is_effectively_collapsed():
            if box._display_mode == 'drawer':
                box._drawer_helper.snap_to_edge()
            else:
                box.setMinimumSize(min(_EXPANDED_MIN_W, geo.width()),
                                   min(_EXPANDED_MIN_H, geo.height()))
                box.resize(width, height)
                x = max(geo.left(), min(box.config.position.x, geo.right() + 1 - box.width()))
                y = max(geo.top(), min(box.config.position.y, geo.bottom() + 1 - box.height()))
                box.move_screen(x, y)
                box.config.position.x, box.config.position.y = x, y
        if size_changed:
            box._save_box_config()

    def reset_size(self):
        """重置为默认大小 280x360"""
        box = self.box
        new_w, new_h = 280, 360
        box._saved_expanded_size = (new_w, new_h)
        box.resize(new_w, new_h)
        box.config.size.width = new_w
        box.config.size.height = new_h
        box._save_box_config()

    def set_box_icon_size(self, size):
        """设置本盒图标大小；None/0 = 跟随全局 icon_size 设置。"""
        box = self.box
        box.config.icon_size = int(size) if size else None
        effective = box.config.icon_size
        if not effective:
            settings = getattr(getattr(box, "manager", None), "app_settings", None) or {}
            effective = settings.get("icon_size", 48)
        box.set_icon_size(effective)
        box._save_box_config()

    def fit_content_size(self):
        """按内容推导宽高：列数读 grid_columns 设置，折叠态不适用。"""
        box = self.box
        if not hasattr(box.file_grid, 'list_widget'):
            return
        if box._state_mgr.is_effectively_collapsed():
            return
        lw = box.file_grid.list_widget
        gs = lw.gridSize()
        settings = getattr(getattr(box, "manager", None), "app_settings", None) or {}
        cols = settings.get("grid_columns", 4)
        toolbar_h = box._toolbar.height() if box._toolbar.isVisible() else 0
        fit_w, fit_h = compute_fit_size(
            count=lw.count(),
            grid_w=gs.width(),
            grid_h=gs.height(),
            cols=cols,
            title_h=box.TITLE_HEIGHT,
            toolbar_h=toolbar_h,
        )
        screen = getattr(box, "screen", None)
        screen = screen() if callable(screen) else None
        screen = screen or QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            fit_w = min(max(fit_w, 160), geo.width())
            fit_h = min(max(fit_h, 120), geo.height())
        box._saved_expanded_size = (fit_w, fit_h)
        box.resize(fit_w, fit_h)
        box.config.size.width = fit_w
        box.config.size.height = fit_h
        box._save_box_config()

    # ---- FileGrid signal adapters ----
