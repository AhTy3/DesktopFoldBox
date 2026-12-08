from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu
from shiboken6 import isValid
from src.ui.style_helper import StyleHelper
from src.ui.box_portal import choose_folder, clear_folder


# 盒子颜色预设
BOX_COLORS = [
    ("默认蓝", "#4A90D9"), ("活力橙", "#E8A838"),
    ("清新绿", "#52B788"), ("青色", "#13C2C2"),
    ("玫红", "#EB2F96"), ("紫色", "#9B59B6"),
]

# 右键菜单图标映射
_MENU_ICONS = {
    "取消固定": "📌", "固定展开": "📌",
    "重命名": "✏", "新建盒子": "＋", "打开文件夹": "📂",
    "最近操作": "📋", "重置大小": "↻", "适应内容大小": "⤡",
    "整理布局": "⊞", "锁定位置和大小": "🔒", "解锁": "🔓",
    "隐藏此盒子": "👁", "设置": "⚙", "关于": "ℹ", "退出": "✕",
    "盒子颜色": "🎨", "透明度": "🔆",
    "切换显示形态": "🖵", "切换视图状态": "◫", "贴边位置": "⬄",
    "展开": "▼", "折叠": "▲",
}


class FoldBoxMenuMixin:
    # ---- 右键菜单 ----

    # 用户可感知的四种形态，映射到既有 display_mode/view_state/collapsed 原语
    FORM_STATES = [("panel", "面板"), ("capsule", "胶囊"),
                   ("title_only", "仅标题"), ("drawer", "贴边抽屉")]

    def _current_form_state(self) -> str:
        box = self.box
        if box._display_mode == "drawer":
            return "drawer"
        if box._view_state == "capsule":
            return "capsule"
        if box._collapsed:
            return "title_only"
        return "panel"

    def _apply_form_state(self, form: str) -> None:
        """切换到目标形态。顺序固定：先 display_mode 后 view_state
        （set_view_state 内部依赖 _display_mode 决定显示态）。"""
        box = self.box
        if form == "drawer":
            box._drawer_helper.set_display_mode("drawer")
            return
        drawer_helper = box._drawer_helper
        drawer_helper._defer_file_refresh = True
        try:
            drawer_helper.set_display_mode("box")
            drawer_helper.set_view_state(
                "capsule" if form == "capsule" else "panel"
            )
        finally:
            drawer_helper._defer_file_refresh = False
            box.refresh_files()
        if form == "capsule":
            return
        if form == "title_only" and not box._collapsed:
            box.toggle_collapse()
        elif form == "panel" and box._collapsed:
            box.toggle_collapse()

    def menu_items(self):
        """返回菜单项定义: (text, slot, condition) 或 'separator' 或 ('submenu', title, items)"""
        box = self.box
        is_normal = box._display_mode != "drawer"
        settings_callback = getattr(box.manager, "show_settings", None)
        settings_available = callable(settings_callback)
        if not settings_available:
            settings_callback = lambda: None
        return [
            ("▼ 展开" if box._collapsed else "▲ 折叠", box.toggle_collapse, True),
            ("取消固定" if box._pinned else "固定展开", box.toggle_pin, True),
            "separator",
            ("重命名", box.rename_box, True),
            ("新建盒子", box._new_box, True),
            ("打开文件夹", box.open_box_directory, True),
            ("映射已有文件夹", lambda: choose_folder(box), bool(box.manager)),
            ("恢复盒子默认目录", lambda: clear_folder(box), bool(getattr(box.config, "external_dir", None))),
            ("最近操作", box._show_recent_ops, True),
            ("submenu", "盒子颜色",
             [(f"{'✓ ' if box.config.color.upper() == h.upper() else '  '}{n}",
               lambda checked=False, c=h: box._set_box_color(c))
              for n, h in BOX_COLORS]),
            ("submenu", "透明度",
             [(f"{'● ' if int(box.config.opacity * 100) == p else '○ '}{p}%",
               lambda checked=False, v=p: box.set_opacity(v))
              for p in [50, 60, 70, 80, 85, 90, 100]]),
            "separator",
            ("submenu", "盒子形态",
             [(f"{'● ' if self._current_form_state() == fk else '○ '}{fl}",
               lambda checked=False, v=fk: self._apply_form_state(v))
              for fk, fl in self.FORM_STATES]),
            ("submenu", "图标大小",
             [(f"{'● ' if box.config.icon_size == v else '○ '}{v}"
               if v else f"{'● ' if not box.config.icon_size else '○ '}跟随全局",
                lambda checked=False, val=v: box._set_box_icon_size(val))
              for v in [24, 32, 40, 48, 64, 96, None]]),
            ("submenu", "贴边位置",
             [(f"{'● ' if box._edge == ek else '○ '}{el}",
               lambda checked=False, v=ek: box._drawer_helper.set_edge(v))
              for ek, el in [("left", "左侧"), ("right", "右侧"), ("top", "顶部"), ("bottom", "底部")]],
             is_normal),
            "separator",
            ("锁定位置和大小" if not box._locked else "解锁", box._toggle_lock, True),
            ("隐藏此盒子", box._hide_self, True),
            "separator",
            ("重置大小", box._reset_size, is_normal),
            ("适应内容大小", box._fit_content_size, is_normal),
            ("整理布局", lambda: box.manager.auto_arrange_boxes("grid"),
             bool(box.manager and hasattr(box.manager, 'auto_arrange_boxes'))),
            "separator",
            ("设置", settings_callback, settings_available),
            ("关于", box.show_about, True),
            "separator",
            ("退出", box.quit_app, True),
        ]

    @staticmethod
    def _menu_icon(text: str, size: int = 16) -> QIcon:
        """根据菜单文字查找图标字符，生成简易 QIcon"""
        for key, char in _MENU_ICONS.items():
            if key in text:
                pm = QPixmap(size, size)
                pm.fill(Qt.transparent)
                p = QPainter(pm)
                p.setFont(QFont("Segoe UI Emoji", 10))
                p.setPen(QColor("#556"))
                p.drawText(pm.rect(), Qt.AlignCenter, char)
                p.end()
                return QIcon(pm)
        return QIcon()

    def show_context_menu(self, pos: QPoint):
        """数据驱动构建右键菜单（含图标 + 锁定禁用）"""
        box = self.box
        menu = QMenu(box)
        menu.setStyleSheet(StyleHelper.context_menu_style())
        for item in self.menu_items():
            if item == "separator":
                menu.addSeparator()
            elif isinstance(item, tuple) and item[0] == "submenu":
                _, title, sub_items = item[:3]
                cond = item[3] if len(item) > 3 else True
                if box._locked and title not in ("盒子颜色", "透明度", "盒子形态", "贴边位置"):
                    cond = False
                sub = menu.addMenu(title)
                sub.setIcon(self._menu_icon(title))
                sub.setEnabled(cond)
                for text, slot in sub_items:
                    act = sub.addAction(self._menu_icon(text), text, slot)
                    if not cond:
                        act.setEnabled(False)
            else:
                text, slot, cond = item
                if box._locked:
                    locked_exempt = {"锁定位置和大小", "解锁", "隐藏此盒子",
                                     "新建盒子", "打开文件夹", "整理布局",
                                     "设置", "关于", "退出"}
                    if text not in locked_exempt and "展开" not in text and "折叠" not in text:
                        cond = False
                act = menu.addAction(self._menu_icon(text), text, slot)
                act.setEnabled(cond)
        box._state_mgr._suspend_auto_collapse()
        try:
            menu.exec(box.mapToGlobal(pos))
        finally:
            if isValid(box):
                box._state_mgr._resume_auto_collapse()
            if isValid(menu):
                menu.deleteLater()
