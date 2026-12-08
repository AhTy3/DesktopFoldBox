from types import SimpleNamespace

from src.ui.dialog_manager import DialogManager


def test_sync_file_service_root_updates_all_derived_directories(tmp_path):
    new_root = str(tmp_path / "new-root")
    manager = SimpleNamespace(
        _outbox_pending_dir="stale",
        _file_service=SimpleNamespace(
            root_dir="old-root",
            outbox_pending_dir="old-pending",
            trash_dir="old-trash",
        ),
    )
    manager.outbox_pending_dir = str(tmp_path / "new-root" / ".outbox_pending")

    DialogManager._sync_file_service_root(manager, new_root)

    assert manager._outbox_pending_dir is None
    assert manager._file_service.root_dir == new_root
    assert manager._file_service.outbox_pending_dir == manager.outbox_pending_dir
    assert manager._file_service.trash_dir == str(tmp_path / "new-root" / ".trash")


def test_quit_app_ignores_duplicate_request():
    manager = SimpleNamespace(_quit_started=True)

    DialogManager(manager).quit_app()

    assert manager._quit_started is True


# ---- 批量冲突选择对话框 ----


def _make_app():
    """离屏 QApplication 供 QWidget 构造（无实例时创建）。"""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_conflict_batch_dialog_collect_choices():
    _make_app()
    from src.ui.dialog_manager import _ConflictBatchDialog

    conflicts = [
        SimpleNamespace(path=r"C:\Desktop\a.png", box_ids={"a", "b"}),
        SimpleNamespace(path=r"C:\Desktop\b.pdf", box_ids={"a", "b"}),
    ]
    dlg = _ConflictBatchDialog(conflicts, ["图片盒", "文档盒"], {"a": "图片盒", "b": "文档盒"})

    choices = dlg.collect_choices()
    assert len(choices) == 2
    assert choices[0][0].endswith("a.png")
    assert choices[0][1] == "图片盒"  # 默认选中第一项
    assert choices[0][2] is False     # 默认不记住
    assert choices[1][0].endswith("b.pdf")
    assert choices[1][1] == "图片盒"


def test_conflict_batch_dialog_rows_match_conflicts():
    _make_app()
    from src.ui.dialog_manager import _ConflictBatchDialog

    conflicts = [
        SimpleNamespace(path=r"C:\Desktop\a.png"),
        SimpleNamespace(path=r"C:\Desktop\b.png"),
        SimpleNamespace(path=r"C:\Desktop\c.png"),
    ]
    dlg = _ConflictBatchDialog(conflicts, ["盒A", "盒B"])

    assert len(dlg._rows) == 3
    assert [r[0] for r in dlg.collect_choices()] == [
        r"C:\Desktop\a.png",
        r"C:\Desktop\b.png",
        r"C:\Desktop\c.png",
    ]


def test_show_pending_conflicts_resolves_all_selected_rows(monkeypatch):
    _make_app()
    from PySide6.QtWidgets import QDialog

    conflicts = [
        SimpleNamespace(path=r"C:\Desktop\a.png"),
        SimpleNamespace(path=r"C:\Desktop\b.pdf"),
    ]
    resolved = []
    refreshed = []
    feedback = []

    class _Manager:
        boxes = [
            SimpleNamespace(config=SimpleNamespace(name="图片盒", id="img")),
            SimpleNamespace(config=SimpleNamespace(name="文档盒", id="doc")),
        ]

        def get_pending_conflicts(self):
            return conflicts

        def resolve_conflict(self, path, target_id, remember=False):
            resolved.append((path, target_id, remember))
            return True, "ok"

        def request_save(self):
            refreshed.append("save")

        def refresh_all_boxes(self):
            refreshed.append("refresh")

        def _show_status_feedback(self, message, level="success"):
            feedback.append(message)

    class _Dialog:
        def exec(self):
            return QDialog.Accepted

        def collect_choices(self):
            return [(conflicts[0].path, "图片盒", True), (conflicts[1].path, "文档盒", False)]

    manager = _Manager()
    dialog_manager = DialogManager(manager)
    monkeypatch.setattr(dialog_manager, "_build_conflict_dialog", lambda *_args: _Dialog())
    monkeypatch.setattr("src.ui.dialog_manager.QMessageBox.information", lambda *args: None)

    dialog_manager.show_pending_conflicts()

    assert resolved == [(r"C:\Desktop\a.png", "img", True), (r"C:\Desktop\b.pdf", "doc", False)]
    assert refreshed == ["save", "refresh"]
    assert len(feedback) == 1


def test_conflict_batch_dialog_limits_each_row_to_hit_boxes():
    _make_app()
    from src.ui.dialog_manager import _ConflictBatchDialog

    conflict = SimpleNamespace(path=r"C:\Desktop\a.png", box_ids={"img"})
    dlg = _ConflictBatchDialog(
        [conflict],
        ["图片盒", "文档盒"],
        {"img": "图片盒", "doc": "文档盒"},
    )

    combo = dlg._rows[0][1]
    assert combo.count() == 1
    assert combo.currentText() == "图片盒"


def test_conflict_batch_dialog_remember_checkbox_explains_granularity():
    _make_app()
    from src.ui.dialog_manager import _ConflictBatchDialog

    conflict = SimpleNamespace(path=r"C:\Desktop\a.PNG", box_ids={"img"})
    dlg = _ConflictBatchDialog([conflict], ["图片盒"], {"img": "图片盒"})

    check = dlg._rows[0][2]
    assert check.isChecked() is False
    assert ".png" in check.toolTip()  # 大小写归一到小写扩展名


def test_conflict_batch_dialog_collects_remember_flag():
    _make_app()
    from src.ui.dialog_manager import _ConflictBatchDialog

    dlg = _ConflictBatchDialog([SimpleNamespace(path=r"C:\Desktop\a.png", box_ids={"img"})], ["图片盒"], {"img": "图片盒"})
    dlg._rows[0][2].setChecked(True)

    assert dlg.collect_choices() == [(r"C:\Desktop\a.png", "图片盒", True)]
