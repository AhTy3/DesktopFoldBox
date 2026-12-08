"""
ConflictBatchDialog — 待分类冲突文件的批量归类对话框

从 dialog_manager.py 拆出，与 recent_ops_dialog / trash_dialog 保持一致的一文件一对话框结构。
确认后 collect_choices() 返回 [(文件路径, 盒子名, 是否记住该类型)]；取消时冲突队列不动。
"""

import os

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.ui.base_dialog import BaseManagerDialog


class ConflictBatchDialog(BaseManagerDialog):
    """批量冲突选择对话框：一次列出全部待分类文件，每行一个目标盒子下拉。"""

    def __init__(self, conflicts, box_names, name_by_id=None, parent=None):
        super().__init__("待分类文件 — 批量归类", (560, 420), parent)
        from src.services.desktop_scanner import conflict_signature

        self._rows: list[tuple[str, QComboBox, QCheckBox]] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)
        hint = QLabel(f"共 {len(conflicts)} 个文件命中多个盒子，请为每个文件选择目标盒子：")
        root.addWidget(hint)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        col = QVBoxLayout(content)
        col.setSpacing(6)

        name_by_id = name_by_id or {}
        available_names = set(box_names)
        for conflict in conflicts:
            row = QHBoxLayout()
            name_label = QLabel(os.path.basename(conflict.path))
            name_label.setStyleSheet("font-weight:600;")
            name_label.setToolTip(conflict.path)
            combo = QComboBox()
            hit_names = [
                name_by_id[box_id]
                for box_id in sorted(getattr(conflict, "box_ids", ()))
                if box_id in name_by_id and name_by_id[box_id] in available_names
            ]
            if hit_names:
                combo.addItems(hit_names)
            else:
                combo.addItem("无可用目标")
                combo.setEnabled(False)
            remember_check = QCheckBox("记住该类型")
            remember_check.setEnabled(bool(hit_names))
            remember_check.setToolTip(
                f"勾选后，以后所有 {conflict_signature(conflict.path)} 文件"
                "直接归入本行所选盒子，不再询问")
            row.addWidget(name_label, 1)
            row.addWidget(combo, 0)
            row.addWidget(remember_check, 0)
            col.addLayout(row)
            self._rows.append((conflict.path, combo, remember_check))

        col.addStretch()
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.addStretch()
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("全部确认")
        btn_ok.clicked.connect(self.accept)
        btn_ok.setEnabled(bool(self._rows) and all(
            combo.isEnabled() and combo.count() > 0
            for _, combo, _ in self._rows
        ))
        footer.addWidget(btn_cancel)
        footer.addWidget(btn_ok)
        root.addLayout(footer)

    def collect_choices(self) -> list[tuple[str, str, bool]]:
        """读取每行的最终选择：[(文件路径, 盒子名, 是否记住该类型)]。"""
        return [(path, combo.currentText(), chk.isChecked())
                for path, combo, chk in self._rows]
