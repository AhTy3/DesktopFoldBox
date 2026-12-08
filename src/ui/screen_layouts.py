"""Store box geometry independently for each Windows monitor topology."""

import hashlib
import logging

from PySide6.QtCore import QPoint, QRect, QTimer

from src.core.safe_json import load_json, save_json
from src.utils.paths import get_config_path

logger = logging.getLogger(__name__)


def topology_key(app):
    primary = app.primaryScreen()
    screens = []
    for screen in app.screens():
        geo = screen.geometry()
        screens.append((screen.serialNumber() or screen.name(), geo.x(), geo.y(),
                        geo.width(), geo.height(), round(screen.devicePixelRatio(), 3),
                        screen is primary))
    digest = hashlib.sha256(repr(sorted(screens)).encode("utf-8"))
    return digest.hexdigest()


class ScreenLayouts:
    def __init__(self, manager, app):
        self.manager = manager
        self.app = app
        self.path = get_config_path("screen_layouts.json")
        self.current_key = topology_key(app)
        self._setting_layout = False
        self._dirty = False
        self._last_geometry = self._geometry()
        self._restore = QTimer(app)
        self._restore.setSingleShot(True)
        self._restore.setInterval(350)
        self._restore.timeout.connect(self._switch)
        self._save = QTimer(app)
        self._save.setSingleShot(True)
        self._save.setInterval(500)
        self._save.timeout.connect(self.flush)
        try:
            self.snapshots = load_json(self.path, {})
            if not isinstance(self.snapshots, dict):
                raise ValueError("Invalid screen layout store")
        except (OSError, ValueError):
            logger.exception("Screen layout store is unreadable")
            self.snapshots = None
        for screen in app.screens():
            self._watch(screen)
        app.screenAdded.connect(self._screen_added)
        app.screenRemoved.connect(self._changed)
        app.primaryScreenChanged.connect(self._changed)

    def _watch(self, screen):
        screen.geometryChanged.connect(self._changed)
        screen.logicalDotsPerInchChanged.connect(self._changed)

    def _screen_added(self, screen):
        self._watch(screen)
        self._changed()

    def _changed(self, *_args):
        self._restore.start()

    def _geometry(self):
        return {
            box.config.id: [box.config.position.x, box.config.position.y, *box._saved_expanded_size]
            for box in self.manager.boxes
        }

    def note_change(self):
        if self._setting_layout or self._restore.isActive() or topology_key(self.app) != self.current_key:
            return
        self._last_geometry = self._geometry()
        self._save.start()

    def flush(self):
        if self.snapshots is None:
            return
        if topology_key(self.app) == self.current_key and not self._restore.isActive():
            self._last_geometry = self._geometry()
        if self.snapshots.get(self.current_key) != self._last_geometry:
            self._dirty = True
            self.snapshots.pop(self.current_key, None)
            self.snapshots[self.current_key] = self._last_geometry
            if len(self.snapshots) > 24:
                self.snapshots.pop(next(iter(self.snapshots)))
        if self._dirty:
            self._dirty = not save_json(self.path, self.snapshots)

    def restore_startup(self):
        self._apply(self.snapshots.get(self.current_key, {}) if self.snapshots is not None else {})
        self.note_change()

    def _switch(self):
        key = topology_key(self.app)
        if key == self.current_key or not self.app.screens():
            return
        self.flush()
        self.current_key = key
        snapshot = self.snapshots.get(key, {}) if self.snapshots is not None else {}
        self._apply(snapshot)
        self.note_change()
        self.manager.request_save()

    def _apply(self, snapshot):
        if not isinstance(snapshot, dict):
            snapshot = {}
        primary = self.app.primaryScreen()
        if primary is None:
            return
        self._setting_layout = True
        try:
            for box in self.manager.boxes:
                cfg = box.config
                stored = snapshot.get(cfg.id)
                if not (isinstance(stored, list) and len(stored) == 4
                        and all(type(value) is int and abs(value) < 1_000_000 for value in stored)
                        and stored[2] > 0 and stored[3] > 0):
                    stored = [cfg.position.x, cfg.position.y, *box._saved_expanded_size]
                x, y, w, h = stored
                point = QPoint(x, y)
                screen = self.app.screenAt(point)
                if screen is None:
                    rect = QRect(x, y, min(w, 32767), min(h, 32767))
                    screen = next((screen for screen in self.app.screens()
                                   if screen.availableGeometry().intersects(rect)), primary)
                area = screen.availableGeometry()
                w, h = min(w, area.width()), min(h, area.height())
                x = max(area.left(), min(x, area.right() + 1 - w))
                y = max(area.top(), min(y, area.bottom() + 1 - h))
                cfg.position.x, cfg.position.y = x, y
                cfg.size.width, cfg.size.height = w, h
                box._saved_expanded_size = (w, h)
                box.move_screen(x, y)
                if box._display_mode == "drawer":
                    box._drawer_helper.snap_to_edge()
                box.apply_state()
        finally:
            self._setting_layout = False
