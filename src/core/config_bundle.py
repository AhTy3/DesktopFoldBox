"""Portable backup and startup restore for known configuration files."""

from datetime import datetime
import json
import os
from pathlib import Path, PurePosixPath
import tempfile
import zipfile

from src.core.box_model import _box_from_dict, resolve_box_directory
from src.core.config_migration import _migrate_boxes, _migrate_settings, is_path_safe
from src.core.safety import _is_valid_filename
from src.utils.paths import PROJECT_ROOT

_REQUIRED = {"config/settings.json", "config/boxes.json"}
_LAYOUT = "config/screen_layouts.json"
_LIMIT = 16 * 1024 * 1024
_MAX_ENTRIES = 128


class RestoreFailed(ValueError):
    """A queued restore could not be applied."""


class UnavailableStorage(ValueError):
    pass


def _paths(root):
    themes = sorted((root / "themes").glob("*.json"))
    candidates = [root / name for name in sorted(_REQUIRED | {_LAYOUT})] + themes
    return {path.relative_to(root).as_posix(): path for path in candidates if path.is_file()}


def _known_name(name):
    if name in _REQUIRED or name == _LAYOUT:
        return True
    parts = PurePosixPath(name).parts
    return (len(parts) == 2 and parts[0] == "themes" and name == "/".join(parts)
            and parts[1].endswith(".json") and _is_valid_filename(parts[1]))


def read_bundle(zip_path, storage_override=None):
    values = {}
    with zipfile.ZipFile(zip_path) as archive:
        entries = archive.infolist()
        if len(entries) > _MAX_ENTRIES or sum(entry.file_size for entry in entries) > _LIMIT:
            raise ValueError("备份包超出配置大小限制")
        seen = set()
        for entry in entries:
            name = entry.filename
            if not _known_name(name) or name.casefold() in seen:
                raise ValueError(f"备份包含无效或重复的文件名：{name}")
            seen.add(name.casefold())
            data = json.loads(archive.read(entry).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError(f"配置内容必须是对象：{name}")
            values[name] = data
    if not _REQUIRED.issubset(values):
        raise ValueError("备份缺少 settings.json 或 boxes.json")

    settings = _migrate_settings(values["config/settings.json"])
    boxes = _migrate_boxes(values["config/boxes.json"])
    root = storage_override or boxes.get("root_dir")
    if (not isinstance(root, str) or not os.path.isabs(root)
            or not is_path_safe(root) or not Path(Path(root).anchor).is_dir()):
        raise UnavailableStorage(f"存储位置在当前电脑不可用：{root}")
    boxes["root_dir"] = root
    for record in boxes["boxes"]:
        box = _box_from_dict(record)
        if box.external_dir and resolve_box_directory(root, box) is None:
            raise ValueError(f"盒子映射使用了受保护的系统目录：{box.name}")
    settings["enable_auto_filing"] = False
    settings["root_dir"] = settings["storage_root"] = root
    for name, value in values.items():
        if name.startswith("themes/"):
            from src.core.theme_manager import ThemeConfig

            fields = ThemeConfig.__dataclass_fields__
            ThemeConfig(**{key: item for key, item in value.items() if key in fields})
    return values


def _temporary_path(target):
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    os.close(fd)
    return Path(name)


def _write_atomic(target, data):
    temporary = _temporary_path(target)
    try:
        temporary.write_bytes(data)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def export_bundle(destination, root=PROJECT_ROOT):
    root = Path(root)
    target = Path(destination)
    files = _paths(root)
    if not _REQUIRED.issubset(files):
        raise ValueError("找不到完整的设置与盒子配置")
    temporary = _temporary_path(target)
    try:
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, path in files.items():
                if path.is_symlink():
                    raise ValueError(f"配置文件不能是符号链接：{name}")
                archive.write(path, name)
        read_bundle(temporary)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def queue_restore(source, root=PROJECT_ROOT, *, storage_override=None):
    source = Path(source)
    if source.stat().st_size > _LIMIT:
        raise ValueError("备份包超出配置大小限制")
    data = source.read_bytes()
    from io import BytesIO

    values = read_bundle(BytesIO(data), storage_override=storage_override)
    sanitized = BytesIO()
    with zipfile.ZipFile(sanitized, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, value in values.items():
            archive.writestr(name, json.dumps(value, ensure_ascii=False))
    _write_atomic(Path(root, "config", "pending_restore.zip"), sanitized.getvalue())


def apply_pending_restore(root=PROJECT_ROOT):
    root = Path(root)
    pending = root / "config" / "pending_restore.zip"
    if not pending.is_file():
        return False

    try:
        _apply_restore(root, pending)
    except Exception as error:
        failed = pending.with_name(f"pending_restore.failed-{_timestamp()}.zip")
        try:
            pending.rename(failed)
        except OSError as quarantine_error:
            raise RestoreFailed(
                f"{error}\n无法隔离恢复包：{quarantine_error}"
            ) from error
        raise RestoreFailed(f"{error}\n已隔离恢复包：{failed.name}") from error
    return True


def _timestamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def _apply_restore(root, pending):
    values = read_bundle(pending)
    targets = {name: root / name for name in values}
    original = {}
    for name, target in targets.items():
        if not target.resolve().is_relative_to(root.resolve()) or target.is_symlink():
            raise ValueError(f"配置目标路径不安全：{name}")
        original[name] = target.read_bytes() if target.exists() else None

    # Keep a separate original bundle after successful import.
    backup = root / "config" / f"before_restore-{_timestamp()}.zip"
    if _REQUIRED.issubset(_paths(root)):
        temporary = _temporary_path(backup)
        try:
            with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, file in _paths(root).items():
                    archive.write(file, name)
            temporary.replace(backup)
        finally:
            temporary.unlink(missing_ok=True)

    written = []
    try:
        for name, data in values.items():
            target = targets[name]
            encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            _write_atomic(target, encoded)
            written.append(name)
        pending.unlink()
    except OSError:
        for name in reversed(written):
            previous = original[name]
            if previous is None:
                targets[name].unlink(missing_ok=True)
            else:
                _write_atomic(targets[name], previous)
        raise
