import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.core import config_migration, trash_index
from src.ui import storage_migrator


@pytest.fixture
def migration(tmp_path, monkeypatch):
    source = tmp_path / "old"
    target = tmp_path / "new"
    (source / "Work").mkdir(parents=True)
    config = SimpleNamespace(
        root_dir=str(source), boxes=[SimpleNamespace(name="Work")],
    )
    dialog = storage_migrator.QMessageBox
    monkeypatch.setattr(dialog, "question", lambda *args: dialog.Yes)
    monkeypatch.setattr(dialog, "warning", lambda *args: None)
    monkeypatch.setattr(dialog, "information", lambda *args: None)
    return source, target, lambda: storage_migrator.migrate_storage(None, config, str(target))


def test_migration_rebases_trash_index_and_preserves_old_copy(migration):
    source, target, migrate = migration
    old_item = source / ".trash" / "draft.txt"
    old_item.parent.mkdir()
    old_item.write_bytes(b"draft")
    assert trash_index.append_record(str(source), str(source / "Work" / old_item.name),
                                     str(old_item), "Work")
    assert migrate() == []

    new_item = target / ".trash" / old_item.name
    index = json.loads((new_item.parent / trash_index.INDEX_FILE).read_text(encoding="utf-8"))
    assert Path(index[0]["trash_path"]) == new_item
    assert Path(index[0]["original_path"]) == target / "Work" / old_item.name
    assert Path(trash_index.reconcile(str(target))[0]["trash_path"]) == new_item
    assert old_item.read_bytes() == new_item.read_bytes() == b"draft"


def test_migration_resumes_after_partial_nested_copy(migration, monkeypatch):
    source, target, migrate = migration
    project = source / "Work" / "project"
    project.mkdir()
    (project / "a.txt").write_bytes(b"already copied")
    (project / "b.txt").write_bytes(b"retry this")
    copy = storage_migrator._copy_file_exclusive

    def fail_second_file(src, dst):
        if Path(src).name == "b.txt":
            raise OSError("simulated copy failure")
        return copy(src, dst)

    with monkeypatch.context() as m:
        m.setattr(storage_migrator, "_copy_file_exclusive", fail_second_file)
        assert migrate()

    copied = target / "Work" / "project"
    assert (copied / "a.txt").read_bytes() == b"already copied"
    assert not (copied / "b.txt").exists()
    assert migrate() == []
    assert (copied / "b.txt").read_bytes() == b"retry this"


def test_migration_stops_before_copy_when_existing_file_differs(migration):
    source, target, migrate = migration
    (target / "Work").mkdir(parents=True)
    (source / "Work" / "same.txt").write_bytes(b"source")
    (source / "Work" / "new.txt").write_bytes(b"new")
    existing = target / "Work" / "same.txt"
    existing.write_bytes(b"target")
    assert migrate()
    assert existing.read_bytes() == b"target"
    assert not (target / "Work" / "new.txt").exists()


def test_migration_leaves_no_partial_file_when_copy_fails(migration, monkeypatch):
    source, target, migrate = migration
    (source / "Work" / "draft.txt").write_bytes(b"complete file")

    def fail_during_copy(src, dst):
        dst.write(src.read(4))
        raise OSError("simulated disk error")

    with monkeypatch.context() as m:
        m.setattr(storage_migrator.shutil, "copyfileobj", fail_during_copy)
        assert migrate()

    assert list((target / "Work").iterdir()) == []
    assert migrate() == []
    assert (target / "Work" / "draft.txt").read_bytes() == b"complete file"


def test_migration_keeps_existing_target_trash_records(migration):
    source, target, migrate = migration
    for root, name in ((source, "source.txt"), (target, "target.txt")):
        item = root / ".trash" / name
        item.parent.mkdir(parents=True)
        item.write_bytes(name.encode())
        assert trash_index.append_record(str(root), str(root / "Work" / name),
                                         str(item), "Work")
    assert migrate() == []
    records = trash_index.reconcile(str(target))
    assert {Path(record["trash_path"]) for record in records} == {
        target / ".trash" / "source.txt", target / ".trash" / "target.txt",
    }
    assert all(record["original_box"] == "Work" for record in records)


def test_trash_lists_file_when_index_write_failed(tmp_path, monkeypatch):
    root = str(tmp_path)
    item = tmp_path / ".trash" / "lost-index.txt"
    item.parent.mkdir()
    item.write_bytes(b"recoverable")
    monkeypatch.setattr(trash_index, "save_index", lambda *args: False)
    assert not trash_index.append_record(root, str(tmp_path / "lost-index.txt"), str(item), "Work")
    records = trash_index.reconcile(root)
    assert [Path(record["trash_path"]) for record in records] == [item]
    assert not records[0].get("original_box")


def test_unchanged_config_stops_creating_backups(tmp_path, monkeypatch):
    monkeypatch.setattr(config_migration, "get_config_path", lambda name: str(tmp_path / name))
    config_migration.check_and_migrate()
    files = {p.name: p.stat().st_mtime_ns for p in tmp_path.iterdir()}
    assert "settings.json" in files and "boxes.json" in files
    config_migration.check_and_migrate()
    assert {p.name: p.stat().st_mtime_ns for p in tmp_path.iterdir()} == files
