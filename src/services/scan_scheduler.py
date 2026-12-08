"""Watch the desktop and run one filing job at a time."""

import logging
import os
from threading import Event

from PySide6.QtCore import QFileSystemWatcher, QObject, QRunnable, QThreadPool, QTimer, Qt, Signal, Slot

logger = logging.getLogger(__name__)
_pool = None


def scan_pool():
    global _pool
    if _pool is None:
        _pool = QThreadPool()
        _pool.setMaxThreadCount(1)
    return _pool


def shutdown_scan_pool():
    if _pool is not None:
        _pool.clear()
        _pool.waitForDone()


class _ScanJob(QRunnable):
    def __init__(self, scan, cancelled, finished):
        super().__init__()
        self._scan = scan
        self._cancelled = cancelled
        self._finished = finished

    def run(self):
        com = None
        started = False
        try:
            if os.name == "nt":
                import pythoncom

                pythoncom.CoInitialize()
                com = pythoncom
            if not self._cancelled.is_set():
                started = True
                self._scan(cancelled=self._cancelled, notify=False)
        except Exception:
            logger.exception("Desktop filing scan failed")
        finally:
            if com is not None:
                com.CoUninitialize()
            self._finished.emit(started)


class ScanScheduler(QObject):
    _done = Signal(bool)

    def __init__(self, folder, interval_ms, scan, finished):
        super().__init__()
        self._folder = folder
        self._scan = scan
        self._finished = finished
        self._cancelled = None
        self._pending = False
        self._done.connect(self._completed, Qt.QueuedConnection)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(self._schedule)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(500)
        self._debounce.timeout.connect(self._dispatch)
        self._fallback = QTimer(self)
        self._fallback.setInterval(interval_ms)
        self._fallback.timeout.connect(self._dispatch)

    @property
    def busy(self):
        return self._cancelled is not None

    def _watch(self):
        if not self._watcher.directories() and os.path.isdir(self._folder):
            self._watcher.addPath(self._folder)

    def start(self):
        if self.is_running():
            return
        self._watch()
        self._fallback.start()
        self._schedule()

    def is_running(self):
        return self._fallback.isActive()

    def stop(self):
        self._fallback.stop()
        self._debounce.stop()
        if self._cancelled is not None:
            self._cancelled.set()
        self._pending = False
        watched = self._watcher.directories()
        if watched:
            self._watcher.removePaths(watched)

    def reconfigure(self):
        if self._cancelled is not None:
            self._cancelled.set()
        if self.is_running():
            self._schedule()

    def _schedule(self, _folder=None):
        if self.is_running():
            self._debounce.start()

    def _dispatch(self):
        if not self.is_running():
            return
        self._watch()
        if self.busy:
            self._pending = True
            return
        self._cancelled = Event()
        scan_pool().start(_ScanJob(self._scan, self._cancelled, self._done))

    @Slot(bool)
    def _completed(self, started):
        self._cancelled = None
        if self.is_running():
            if started:
                self._finished()
            if self._pending:
                self._pending = False
                self._schedule()
