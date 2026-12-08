"""Application hotkeys registered with the Windows message dispatcher."""

import ctypes
from ctypes import wintypes
import logging
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QTimer

logger = logging.getLogger(__name__)
WM_HOTKEY = 0x0312
MOD_CTRL_ALT_NOREPEAT = 0x4003


class GlobalHotkeys(QAbstractNativeEventFilter):
    def __init__(self, app, bindings):
        super().__init__()
        self._app = app
        self._callbacks = {}
        self._user32 = None
        if sys.platform != "win32" or app.platformName() != "windows":
            return

        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.RegisterHotKey.argtypes = (
            wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT,
        )
        self._user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
        for hotkey_id, (key, callback) in enumerate(bindings, start=1):
            if self._user32.RegisterHotKey(None, hotkey_id, MOD_CTRL_ALT_NOREPEAT, ord(key)):
                self._callbacks[hotkey_id] = callback
            else:
                logger.warning("Ctrl+Alt+%s registration failed: %s", key, ctypes.get_last_error())
        if self._callbacks:
            app.installNativeEventFilter(self)
            app.aboutToQuit.connect(self.close)

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and not msg.hWnd:
                callback = self._callbacks.get(msg.wParam)
                if callback:
                    QTimer.singleShot(0, callback)
                    return True, 0
        return False, 0

    def close(self):
        if self._callbacks:
            self._app.removeNativeEventFilter(self)
            for hotkey_id in self._callbacks:
                self._user32.UnregisterHotKey(None, hotkey_id)
            self._callbacks.clear()
