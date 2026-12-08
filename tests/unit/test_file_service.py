import shutil
from types import SimpleNamespace

from src.services import file_service
from src.services.file_service import FileService


class _History:
    def __init__(self):
        self.records = []

    def append(self, action, **payload):
        self.records.append((action, payload))


def test_move_operations_share_history_and_refresh_contract(tmp_path, monkeypatch):
    source = tmp_path / "sample.txt"
    source.write_text("sample", encoding="utf-8")
    root = tmp_path / "boxes"
    target_box = root / "Tools"
    target_box.mkdir(parents=True)
    history = _History()
    refreshed = []
    service = FileService(
        str(root),
        str(tmp_path / "pending"),
        str(tmp_path / "trash"),
        on_refresh=lambda: refreshed.append(True),
        history_service=history,
    )
    box = SimpleNamespace(config=SimpleNamespace(name="Tools"))

    assert hasattr(service, "_do_move")
    monkeypatch.setattr(
        file_service,
        "safe_move_to_desktop",
        lambda path: (True, "desktop/sample.txt"),
    )
    monkeypatch.setattr(
        file_service,
        "move_to_pending",
        lambda path, target: (True, str(tmp_path / "pending" / "sample.txt")),
    )
    monkeypatch.setattr(
        file_service,
        "move_to_trash",
        lambda path, target: (True, str(tmp_path / "trash" / "sample.txt")),
    )
    monkeypatch.setattr(
        file_service,
        "move_to_box",
        lambda path, target, overwrite=False: (True, str(target_box / "sample.txt")),
    )
    monkeypatch.setattr(file_service, "append_trash_record", lambda **kwargs: None)

    assert service.move_to_desktop(str(source), box) == (True, "")
    assert service.do_pending_move(str(source), box) == (True, "")
    assert service.delete_to_trash(str(source), box) == (True, "")
    assert service.move_to_other_box(str(source), "Tools", box) == (True, "")

    assert [action for action, _ in history.records] == [
        "move_to_desktop",
        "external_drag_out_pending",
        "soft_delete",
        "move_between_boxes",
    ]
    assert len(refreshed) == 4


def test_move_into_box_uses_shared_move_lifecycle(tmp_path, monkeypatch):
    source = tmp_path / "incoming.txt"
    source.write_text("incoming", encoding="utf-8")
    box_dir = tmp_path / "boxes" / "Tools"
    box_dir.mkdir(parents=True)
    history = _History()
    service = FileService(
        str(tmp_path / "boxes"),
        str(tmp_path / "pending"),
        str(tmp_path / "trash"),
        history_service=history,
    )
    box = SimpleNamespace(
        box_dir=str(box_dir),
        config=SimpleNamespace(name="Tools"),
    )
    monkeypatch.setattr(
        file_service,
        "move_to_box",
        lambda path, target, overwrite=False: (True, str(box_dir / "incoming.txt")),
    )

    assert service.move_into_box(str(source), box) == (True, "")
    assert history.records[-1][0] == "move_in"


def test_four_move_paths_reach_their_real_target_directories(tmp_path, monkeypatch):
    root = tmp_path / "boxes"
    box_dir = root / "Tools"
    box_dir.mkdir(parents=True)
    pending_dir = tmp_path / "pending"
    trash_dir = tmp_path / "trash"
    desktop_dir = tmp_path / "desktop"
    history = _History()
    service = FileService(
        str(root), str(pending_dir), str(trash_dir),
        history_service=history,
    )
    box = SimpleNamespace(
        box_dir=str(box_dir),
        config=SimpleNamespace(name="Tools"),
    )

    def move_to(directory):
        def operation(path, *args, **kwargs):
            directory.mkdir(parents=True, exist_ok=True)
            destination = directory / source_name(path)
            shutil.move(path, destination)
            return True, str(destination)
        return operation

    def source_name(path):
        return path.split("\\")[-1].split("/")[-1]

    desktop_source = tmp_path / "desktop.txt"
    pending_source = tmp_path / "pending.txt"
    trash_source = tmp_path / "trash.txt"
    box_source = tmp_path / "box.txt"
    for source in (desktop_source, pending_source, trash_source, box_source):
        source.write_text(source.stem, encoding="utf-8")

    monkeypatch.setattr(file_service, "safe_move_to_desktop", move_to(desktop_dir))
    monkeypatch.setattr(file_service, "move_to_pending", move_to(pending_dir))
    monkeypatch.setattr(file_service, "move_to_trash", move_to(trash_dir))
    monkeypatch.setattr(file_service, "move_to_box", move_to(box_dir))
    monkeypatch.setattr(file_service, "append_trash_record", lambda **kwargs: None)

    assert service.move_to_desktop(str(desktop_source), box)[0]
    assert service.do_pending_move(str(pending_source), box)[0]
    assert service.delete_to_trash(str(trash_source), box)[0]
    assert service.move_into_box(str(box_source), box)[0]

    assert (desktop_dir / "desktop.txt").is_file()
    assert (pending_dir / "pending.txt").is_file()
    assert (trash_dir / "trash.txt").is_file()
    assert (box_dir / "box.txt").is_file()


def test_cross_box_operations_reject_path_traversal(tmp_path):
    root = tmp_path / "boxes"
    root.mkdir()
    history = _History()
    refreshed = []
    service = FileService(
        str(root), str(tmp_path / "pending"), str(tmp_path / "trash"),
        on_refresh=lambda: refreshed.append(True), history_service=history,
    )
    box = SimpleNamespace(config=SimpleNamespace(name="Tools"))
    source = tmp_path / "source.txt"
    source.write_text("source", encoding="utf-8")

    moved = service.move_to_other_box(str(source), "../outside", box)
    copied = service.copy_to_other_box(str(source), "../outside", box)

    assert moved[0] is False
    assert copied[0] is False
    assert history.records == []
    assert refreshed == []
