"""Generate image thumbnails off the UI thread and reuse them across boxes."""

from collections import OrderedDict
import hashlib
import os
from pathlib import Path
import weakref

from PySide6.QtCore import QObject, QRunnable, QSaveFile, QSize, QStandardPaths, QThreadPool, Qt, Signal, Slot
from PySide6.QtGui import QImage, QImageReader, QPixmap
from shiboken6 import isValid

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico"}
_CACHE_LIMIT = 400
_DISK_LIMIT = 128 * 1024 * 1024
_cache = None


def request_thumbnail(path, size, label):
    if Path(path).suffix.lower() not in _IMAGE_EXTENSIONS:
        return
    global _cache
    if _cache is None:
        _cache = _ThumbnailCache()
    _cache.request(path, size, label)


def shutdown_thumbnail_cache():
    global _cache
    if _cache is not None:
        _cache._pool.clear()
        _cache._pool.waitForDone()
        _cache = None


class _ThumbnailCache(QObject):
    finished = Signal(str, QImage)

    def __init__(self):
        super().__init__()
        self._memory = OrderedDict()
        self._pending = {}
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        base = QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation)
        self._dir = Path(base, "DesktopFoldBox", "thumbnails") if base else None
        self.finished.connect(self._receive, Qt.QueuedConnection)

    def request(self, path, size, label):
        try:
            stat = os.stat(path)
        except OSError:
            return
        identity = f"{os.path.abspath(path)}:{stat.st_mtime_ns}:{stat.st_size}:{size}"
        key = hashlib.sha256(identity.encode("utf-8", "surrogatepass")).hexdigest()
        if key in self._memory:
            pixmap = self._memory[key]
            self._memory.move_to_end(key)
            if not pixmap.isNull():
                label.setPixmap(pixmap)
            return
        if key in self._pending:
            self._pending[key] = [ref for ref in self._pending[key] if ref() is not None]
            self._pending[key].append(weakref.ref(label))
            return
        self._pending[key] = [weakref.ref(label)]
        file = self._dir / f"{key}.png" if self._dir is not None else None
        self._pool.start(_ThumbnailJob(path, size, key, file, self.finished))

    @Slot(str, QImage)
    def _receive(self, key, image):
        labels = self._pending.pop(key, ())
        pixmap = QPixmap.fromImage(image) if not image.isNull() else QPixmap()
        self._memory[key] = pixmap
        if len(self._memory) > _CACHE_LIMIT:
            self._memory.popitem(last=False)
        if not pixmap.isNull():
            for ref in labels:
                label = ref()
                if label is not None and isValid(label):
                    label.setPixmap(pixmap)


class _ThumbnailJob(QRunnable):
    def __init__(self, source, size, key, file, finished):
        super().__init__()
        self._source = source
        self._size = size
        self._key = key
        self._file = file
        self._finished = finished

    def run(self):
        image = QImage()
        try:
            if self._file is not None and self._file.is_file():
                image = QImage(str(self._file))
            if image.isNull():
                reader = QImageReader(self._source)
                reader.setAutoTransform(True)
                original = reader.size()
                if original.isValid():
                    limit = QSize(self._size, self._size)
                    reader.setScaledSize(original.scaled(limit, Qt.KeepAspectRatio))
                    image = reader.read()
                    if not image.isNull():
                        image = image.scaled(limit, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                        self._save(image)
        except (OSError, RuntimeError):
            pass
        finally:
            self._finished.emit(self._key, image)

    def _save(self, image):
        if self._file is None:
            return
        self._file.parent.mkdir(parents=True, exist_ok=True)
        output = QSaveFile(str(self._file))
        if output.open(QSaveFile.WriteOnly):
            if image.save(output, "PNG"):
                output.commit()
                if int(self._key[:2], 16) < 8:
                    _prune(self._file.parent)
            else:
                output.cancelWriting()


def _prune(folder):
    entries = []
    for path in folder.glob("*.png"):
        try:
            stat = path.stat()
            entries.append((stat.st_mtime_ns, stat.st_size, path))
        except OSError:
            continue
    total = sum(size for _, size, _ in entries)
    for _, size, path in sorted(entries):
        if total <= _DISK_LIMIT:
            break
        try:
            path.unlink()
        except OSError:
            continue
        total -= size
