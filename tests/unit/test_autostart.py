import subprocess

from src.core import autostart
from src.core.box_model import DEFAULT_SETTINGS


class _FakeKey:
    def __init__(self, registry):
        self.registry = registry

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeWinreg:
    HKEY_CURRENT_USER = object()
    KEY_SET_VALUE = 1
    REG_SZ = 1

    def __init__(self):
        self.values = {}

    def OpenKey(self, root, key):
        if autostart.APP_NAME not in self.values:
            raise FileNotFoundError
        return _FakeKey(self)

    def CreateKeyEx(self, root, key, reserved, access):
        return _FakeKey(self)

    def QueryValueEx(self, key, name):
        return self.values[name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, kind, value):
        self.values[name] = value

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise FileNotFoundError
        del self.values[name]


def test_autostart_setting_has_default():
    assert DEFAULT_SETTINGS["autostart_enabled"] is False


def test_enable_and_disable_autostart(monkeypatch):
    fake = _FakeWinreg()
    monkeypatch.setattr(autostart, "winreg", fake)
    monkeypatch.setattr(autostart, "build_startup_command", lambda: '"app.exe"')

    assert autostart.set_autostart_enabled(True) == (True, "")
    assert fake.values[autostart.APP_NAME] == '"app.exe"'
    assert autostart.is_autostart_enabled() is True

    assert autostart.set_autostart_enabled(False) == (True, "")
    assert autostart.is_autostart_enabled() is False


def test_frozen_startup_command(monkeypatch):
    monkeypatch.setattr(autostart.sys, "frozen", True, raising=False)
    monkeypatch.setattr(autostart.sys, "executable", r"C:\Apps\DesktopFoldBox.exe")

    assert autostart.build_startup_command() == subprocess.list2cmdline(
        [r"C:\Apps\DesktopFoldBox.exe"]
    )
