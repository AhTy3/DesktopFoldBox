"""SettingsSearchController / SettingsResetController — 设置搜索与恢复默认。

从 settings_dialog.py 拆出的独立逻辑（便于离屏测试）。

- 搜索：基于各分页 QFormLayout 行标签的注册表；命中行保留、未命中行隐藏，
  无命中的分页在导航中隐藏；清空恢复全部。子组件页（主题/抽屉/布局/收纳）
  无行标签，仅按分页标题参与匹配。
- 恢复默认：仅覆盖主对话框内可映射控件（见 RESET_MAP），子组件与需
  索引映射的下拉不在此范围（遗留：filename_lines、抽屉参数等）。
"""

from PySide6.QtWidgets import QFormLayout, QLabel

from src.core.box_model import DEFAULT_SETTINGS


class SettingsSearchController:
    """跨分页行级搜索。"""

    def __init__(self, dialog):
        self._dialog = dialog
        # (page_index, form, row_index, label_text)
        self._rows = []
        self._build_registry()

    def _build_registry(self):
        stack = self._dialog._stack
        for page_index in range(stack.count()):
            page = stack.widget(page_index)
            form = page.findChild(QFormLayout)
            if form is None:
                continue
            for row in range(form.rowCount()):
                label_item = form.itemAt(row, QFormLayout.LabelRole)
                label = label_item.widget() if label_item else None
                text = label.text() if isinstance(label, QLabel) else ""
                if not text:
                    # 滑条行（addRow(str, QLayout)）标题在表单标签；纯 widget 行
                    # 的标题在行控件内部（_make_slider_row 等）
                    field_item = form.itemAt(row, QFormLayout.FieldRole)
                    if field_item is not None:
                        inner = self._find_inner_label(field_item)
                        if inner is not None:
                            text = inner.text()
                self._rows.append((page_index, form, row, text))

    @staticmethod
    def _find_inner_label(field_item) -> QLabel | None:
        widget = field_item.widget()
        if widget is not None:
            return widget.findChild(QLabel)
        layout = field_item.layout()
        if layout is not None:
            for i in range(layout.count()):
                it = layout.itemAt(i)
                if it.widget() and isinstance(it.widget(), QLabel):
                    return it.widget()
        return None

    def apply_filter(self, text: str):
        """按关键字过滤行与导航项，返回每页命中行数列表（-1 表示无注册表）。"""
        text = (text or "").strip().lower()
        stack = self._dialog._stack
        counts = []
        for page_index in range(stack.count()):
            page = stack.widget(page_index)
            form = page.findChild(QFormLayout)
            if form is None:
                counts.append(-1)
                continue
            rows = [r for r in self._rows if r[0] == page_index]
            if not text:
                for _pi, f, row, _t in rows:
                    f.setRowVisible(row, True)
                stack.setHidden(False)
                self._set_nav_hidden(page_index, False)
                counts.append(len(rows))
                continue
            visible = 0
            for _pi, f, row, label_text in rows:
                hit = text in label_text.lower()
                f.setRowVisible(row, hit)
                visible += 1 if hit else 0
            title_hit = self._page_matches(page_index, text)
            page_visible = visible > 0 or title_hit
            self._set_nav_hidden(page_index, not page_visible)
            counts.append(visible)
        self._ensure_visible_current_page()
        return counts

    def _ensure_visible_current_page(self) -> None:
        """若当前激活分页被搜索隐藏，自动切换到第一个可见分页，避免右侧显示幽灵页。"""
        nav = getattr(self._dialog, "_nav", None)
        if not nav or nav.count() <= 0:
            return
        cur = nav.currentRow()
        if 0 <= cur < nav.count() and not nav.item(cur).isHidden():
            return
        for idx in range(nav.count()):
            if not nav.item(idx).isHidden():
                nav.setCurrentRow(idx)
                return

    def _page_matches(self, page_index: int, text: str) -> bool:
        info = getattr(self._dialog, "_PAGE_INFO", None)
        if info and 0 <= page_index < len(info):
            title, hint = info[page_index]
            return text in title.lower() or text in (hint or "").lower()
        return False

    def _set_nav_hidden(self, page_index: int, hidden: bool) -> None:
        nav = getattr(self._dialog, "_nav", None)
        if nav and 0 <= page_index < nav.count():
            nav.item(page_index).setHidden(hidden)


class SettingsResetController:
    """把主对话框可映射控件恢复为 DEFAULT_SETTINGS 工厂默认值。"""

    MAP = [
        ("icon_size", "icon_size_slider", lambda w, v: w.setValue(v)),
        ("default_opacity", "default_opacity_slider",
         lambda w, v: w.setValue(int(v * 100))),
        ("auto_collapse_delay_ms", "auto_collapse_spin",
         lambda w, v: w.setValue(v // 1000)),
        ("temp_show_seconds", "temp_show_slider", lambda w, v: w.setValue(v)),
        ("inbox_file_threshold", "inbox_threshold_slider",
         lambda w, v: w.setValue(v)),
        ("icon_follow_opacity", "icon_follow_check", lambda w, v: w.setChecked(v)),
        ("hover_expand_enabled", "hover_expand_check", lambda w, v: w.setChecked(v)),
        ("show_file_count", "show_count_check", lambda w, v: w.setChecked(v)),
        ("show_tray_icon", "show_tray_check", lambda w, v: w.setChecked(v)),
        ("outbox_auto_pending", "auto_pending_check", lambda w, v: w.setChecked(v)),
        ("folder_first", "folder_first_check", lambda w, v: w.setChecked(v)),
        ("recent_first", "recent_first_check", lambda w, v: w.setChecked(v)),
        ("enable_inbox_delete", "enable_delete_check", lambda w, v: w.setChecked(v)),
        ("confirm_before_delete", "confirm_delete_check",
         lambda w, v: w.setChecked(v)),
        ("z_order_mode", "z_order_combo",
         lambda w, v: w.setCurrentIndex({"smart": 0, "desktop": 1, "floating": 2}[v])),
        ("default_delete_mode", "delete_mode_combo",
         lambda w, v: w.setCurrentIndex({"trash": 0, "recycle": 1}[v])),
        ("filename_lines", "filename_lines_combo",
         lambda w, v: w.setCurrentIndex(max(0, min(2, int(v) - 1)))),
        ("desktop_compatibility_mode", "desktop_compatibility_check",
         lambda w, v: w.setChecked(v)),
    ]

    def __init__(self, dialog):
        self._dialog = dialog

    def reset(self):
        """应用工厂默认值，返回被重置的键列表。"""
        changed = []
        for key, attr, apply in self.MAP:
            widget = getattr(self._dialog, attr, None)
            if widget is None or key not in DEFAULT_SETTINGS:
                continue
            apply(widget, DEFAULT_SETTINGS[key])
            changed.append(key)
        for attr in ("theme_widget", "drawer_widget", "layout_widget", "auto_filing_widget"):
            sub = getattr(self._dialog, attr, None)
            if sub is not None and hasattr(sub, "reset_to_defaults"):
                changed.extend(sub.reset_to_defaults())
        return changed
