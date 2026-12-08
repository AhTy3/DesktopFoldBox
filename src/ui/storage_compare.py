import os
from src.core.trash_index import INDEX_FILE, TRASH_DIR_NAME


def _is_directory(path: str) -> bool:
    return (
        os.path.isdir(path)
        and not os.path.islink(path)
        and not getattr(os.path, "isjunction", lambda _path: False)(path)
    )


def _find_copy_conflict(source: str, destination: str) -> str | None:
    if not os.path.lexists(destination):
        return None
    if _is_directory(source) and _is_directory(destination):
        for name in sorted(os.listdir(source)):
            conflict = _find_copy_conflict(
                os.path.join(source, name), os.path.join(destination, name),
            )
            if conflict:
                return conflict
        return None
    return None if _same_path_contents(source, destination) else destination


def _payload_names(label: str, folder: str) -> list[str]:
    return sorted(
        name for name in os.listdir(folder)
        if label != TRASH_DIR_NAME or os.path.normcase(name) != os.path.normcase(INDEX_FILE)
    )


def _same_path_contents(source: str, destination: str) -> bool:
    """递归核对目录项与文件内容，供迁移完成确认使用。"""
    if os.path.islink(source):
        return (
            os.path.islink(destination)
            and os.readlink(source) == os.readlink(destination)
        )
    if _is_directory(source):
        if not _is_directory(destination):
            return False
        source_names = sorted(os.listdir(source))
        destination_names = set(os.listdir(destination))
        if not set(source_names).issubset(destination_names):
            return False
        return all(
            _same_path_contents(
                os.path.join(source, name), os.path.join(destination, name)
            )
            for name in source_names
        )
    if not os.path.isfile(source) or not os.path.isfile(destination) or os.path.islink(destination):
        return False
    with open(source, "rb") as source_file, open(destination, "rb") as target_file:
        while True:
            source_chunk = source_file.read(1024 * 1024)
            if source_chunk != target_file.read(1024 * 1024):
                return False
            if not source_chunk:
                return True
