"""
自动归纳设置面板 — 桌面文件自动归纳规则配置

- 总开关 enable_auto_filing（默认关）
- 每个盒子：预置类型规则勾选 + 自定义关键字（逗号分隔）+ 目标程序名（逗号分隔）
- apply_to_config() 将 UI 状态写回共享 BoxesConfig（持久化经既有保存链路）
"""

import logging

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QCheckBox, QLineEdit, QLabel, QPushButton, QSpinBox,
    QGraphicsOpacityEffect,
)
from shiboken6 import isValid

from src.ui.style_helper import StyleHelper

from src.core.box_rules import (
    TYPE_RULES,
    TYPE_RULE_IDS,
    KEYWORD_PREFIX,
    PROG_PREFIX,
    EXTENSION_PREFIX, EXCLUDE_NAME_PREFIX, EXCLUDE_START_PREFIX, MIN_AGE_PREFIX,
    is_keyword_rule,
    is_prog_rule,
)

logger = logging.getLogger(__name__)

_TYPE_COLUMNS = 3


def _rule_field(layout, rules, prefix, title, example):
    layout.addWidget(QLabel(title + "（逗号分隔）"))
    field = QLineEdit(", ".join(rule[len(prefix):] for rule in rules if rule.startswith(prefix)))
    field.setPlaceholderText(example)
    layout.addWidget(field)
    return field


def _field_rules(prefix, field):
    values = field.text().replace("，", ",").split(",")
    return [prefix + value.strip() for value in values if value.strip()]


class _BoxFilingPanel(QGroupBox):
    """单个盒子的规则勾选区。"""

    def __init__(self, box, parent=None):
        super().__init__(box.name, parent)
        self._box = box
        self.type_checks: list[tuple[str, QCheckBox]] = []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(4)

        type_label = QLabel("类型规则（勾选启用，命中即收）")
        type_label.setStyleSheet("font-weight:600;")
        layout.addWidget(type_label)

        grid = QGridLayout()
        grid.setSpacing(4)
        for idx, rule_id in enumerate(TYPE_RULE_IDS):
            label = TYPE_RULES[rule_id][0]
            chk = QCheckBox(label)
            chk.setChecked(rule_id in self._box.rules)
            self.type_checks.append((rule_id, chk))
            row, col = divmod(idx, _TYPE_COLUMNS)
            grid.addWidget(chk, row, col)
        layout.addLayout(grid)

        kw_label = QLabel("文件名含关键字（逗号分隔，命中即收）")
        layout.addWidget(kw_label)
        self.kw_edit = QLineEdit()
        kws = [r[len(KEYWORD_PREFIX):] for r in self._box.rules
               if is_keyword_rule(r)]
        self.kw_edit.setText(", ".join(kws))
        self.kw_edit.setPlaceholderText("例如: 报告, 合同")
        layout.addWidget(self.kw_edit)

        prog_label = QLabel("目标程序名含（快捷方式指向的程序，逗号分隔）")
        layout.addWidget(prog_label)
        self.prog_edit = QLineEdit()
        progs = [r[len(PROG_PREFIX):] for r in self._box.rules
                 if is_prog_rule(r)]
        self.prog_edit.setText(", ".join(progs))
        self.prog_edit.setPlaceholderText("例如: cc-switch, codex （识别工具/游戏）")
        layout.addWidget(self.prog_edit)

        self.extensions = _rule_field(layout, self._box.rules, EXTENSION_PREFIX,
                                      "自定义扩展名", ".md, .psd")

        layout.addWidget(QLabel("仅归纳至少 N 天未修改的文件（其他归纳条件为空时，匹配所有旧文件）"))
        self.age_spin = QSpinBox()
        self.age_spin.setRange(0, 3650)
        self.age_spin.setSpecialValueText("不限")
        age = next((rule[len(MIN_AGE_PREFIX):] for rule in self._box.rules
                    if rule.startswith(MIN_AGE_PREFIX)), "")
        if age.isdecimal():
            self.age_spin.setValue(int(age[:4]))
        layout.addWidget(self.age_spin)

    def collect_rules(self) -> list[str]:
        """读取当前 UI 状态，返回该盒子的规则 ID 列表。"""
        rules: list[str] = []
        for rule_id, chk in self.type_checks:
            if chk.isChecked():
                rules.append(rule_id)
        for kw in self.kw_edit.text().replace("，", ",").split(","):
            kw = kw.strip()
            if kw:
                rules.append(KEYWORD_PREFIX + kw)
        for prog in self.prog_edit.text().replace("，", ",").split(","):
            prog = prog.strip()
            if prog:
                rules.append(PROG_PREFIX + prog)
        rules.extend(_field_rules(EXTENSION_PREFIX, self.extensions))
        if self.age_spin.value():
            rules.append(f"{MIN_AGE_PREFIX}{self.age_spin.value()}")
        return rules


class AutoFilingSettingsWidget(QWidget):
    """自动归纳设置区块：总开关 + 每盒规则。"""

    def __init__(self, boxes_config, app_settings=None, parent=None):
        super().__init__(parent)
        self._config = boxes_config
        self._settings = app_settings or {}
        self.enable_check: QCheckBox | None = None
        self._box_widgets: dict[str, _BoxFilingPanel] = {}
        self._build_ui()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)

        self.enable_check = QCheckBox("启用桌面文件自动归纳（监听桌面变化，按规则收进对应盒子）")
        self.enable_check.setChecked(bool(self._settings.get("enable_auto_filing", False)))
        outer.addWidget(self.enable_check)
        self.preview_button = QPushButton("试运行预览")
        self.preview_button.clicked.connect(lambda: self.preview(self._config.root_dir))
        outer.addWidget(self.preview_button)

        hint = QLabel(
            "勾选类型或填关键字 / 程序名作为某个盒子的归纳规则。"
            "排除项对所有盒子生效。其他同时命中多个盒子的文件会进入托盘「待分类」。"
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(StyleHelper.settings_muted_label_style())
        outer.addWidget(hint)

        exclusions = QGroupBox("全局排除", self)
        exclusion_layout = QVBoxLayout(exclusions)
        legacy = (rule for box in self._config.boxes for rule in box.rules)
        rules = list(dict.fromkeys([*getattr(self._config, "filing_exclusions", ()), *legacy]))
        self._exclusion_fields = {
            EXCLUDE_NAME_PREFIX: _rule_field(exclusion_layout, rules, EXCLUDE_NAME_PREFIX,
                                            "排除文件名", "保留.txt"),
            EXCLUDE_START_PREFIX: _rule_field(exclusion_layout, rules, EXCLUDE_START_PREFIX,
                                             "排除文件名前缀", "临时_"),
        }
        outer.addWidget(exclusions)

        for box in self._config.boxes:
            panel = _BoxFilingPanel(box, self)
            self._box_widgets[box.id] = panel
            outer.addWidget(panel)

        self._remembered_working: dict[str, str] = dict(
            getattr(self._config, "remembered", {}) or {}
        )
        self._remembered_box = QGroupBox("已记住的归属（在冲突对话框勾选“记住该类型”生成）")
        self._remembered_layout = QVBoxLayout(self._remembered_box)
        self._remembered_layout.setSpacing(4)
        outer.addWidget(self._remembered_box)
        self._rebuild_remembered_rows()

    def _rebuild_remembered_rows(self) -> None:
        """重建“已记住的归属”行；无记录时显示说明。"""
        while self._remembered_layout.count():
            item = self._remembered_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        if not self._remembered_working:
            empty = QLabel("暂无记录。")
            empty.setStyleSheet(StyleHelper.settings_muted_label_style())
            self._remembered_layout.addWidget(empty)
            return

        name_by_id = {b.id: b.name for b in self._config.boxes}
        for ext in sorted(self._remembered_working):
            box_id = self._remembered_working[ext]
            row = _HoverRevealRow(f"{ext} → {name_by_id.get(box_id, box_id)}",
                                  lambda _=False, e=ext: self._forget(e))
            self._remembered_layout.addWidget(row)

    def _forget(self, ext: str) -> None:
        self._remembered_working.pop(ext, None)
        self._rebuild_remembered_rows()

    def _collect_exclusions(self):
        return [rule for prefix, field in self._exclusion_fields.items()
                for rule in _field_rules(prefix, field)]

    def preview(self, root, confirm_enable=False):
        from src.ui.filing_preview import show_filing_preview

        boxes = [(box, set(self._box_widgets[box.id].collect_rules()))
                 for box in self._config.boxes if box.id in self._box_widgets]
        return show_filing_preview(self, root, boxes, self._remembered_working, confirm_enable,
                                   exclusions=self._collect_exclusions())

    def confirm_enable(self, root):
        enabling = self.enable_check.isChecked() and not self._settings.get("enable_auto_filing")
        return not enabling or self.preview(root, confirm_enable=True)

    def get_values(self) -> dict:
        """写回规则到共享 config，并返回可持久化的设置项。"""
        self.apply_to_config()
        return {"enable_auto_filing": self.enable_check.isChecked()}

    def apply_to_config(self) -> None:
        """将每个盒子的勾选/关键字与已记住的归属写回共享 BoxesConfig。"""
        for box in self._config.boxes:
            panel = self._box_widgets.get(box.id)
            if panel:
                box.rules = panel.collect_rules()
        self._config.filing_exclusions = self._collect_exclusions()
        self._config.remembered = dict(self._remembered_working)

    def reset_to_defaults(self) -> list[str]:
        """关闭自动归纳开关（保留用户自定义规则，避免误清空规则）。"""
        from src.core.box_model import DEFAULT_SETTINGS

        self.enable_check.setChecked(DEFAULT_SETTINGS["enable_auto_filing"])
        return ["enable_auto_filing"]


class _HoverRevealRow(QWidget):
    """平时隐藏次级操作按钮、悬停时 120ms 柔和浮现的列表行。"""

    def __init__(self, text: str, on_clear, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_Hover, True)
        row_layout = QHBoxLayout(self)
        row_layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel(text)
        row_layout.addWidget(label, 1)

        self.clear_btn = QPushButton("清除")
        self.clear_btn.setFixedWidth(60)
        self.clear_btn.setAutoDefault(False)
        self.clear_btn.clicked.connect(on_clear)
        self._effect = QGraphicsOpacityEffect(self.clear_btn)
        self._effect.setOpacity(0.0)
        self.clear_btn.setGraphicsEffect(self._effect)
        self._anim: QPropertyAnimation | None = None
        row_layout.addWidget(self.clear_btn, 0)

    def _animate_opacity(self, target: float) -> None:
        if not isValid(self._effect):
            return
        if self._anim is not None:
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        anim = QPropertyAnimation(self._effect, b"opacity", self)
        anim.setDuration(120)
        anim.setStartValue(self._effect.opacity())
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(lambda a=anim: self._clear_anim(a))
        self._anim = anim
        anim.start()

    def _clear_anim(self, anim: QPropertyAnimation) -> None:
        if self._anim is anim:
            self._anim = None
        if isValid(anim):
            anim.deleteLater()

    def enterEvent(self, event):
        super().enterEvent(event)
        self._animate_opacity(1.0)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._animate_opacity(0.0)

    def hideEvent(self, event):
        if self._anim is not None and isValid(self._anim):
            self._anim.stop()
        super().hideEvent(event)