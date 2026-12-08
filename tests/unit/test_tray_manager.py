import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from src.ui.tray_manager import TrayManager


def _app():
    return QApplication.instance() or QApplication([])


class _Signal:
    def connect(self, _slot):
        pass


class _TrayIcon:
    Trigger = 3
    DoubleClick = 2
    Context = 1
    MiddleClick = 4

    def __init__(self, _icon):
        self.activated = _Signal()
        self._menu = None

    def setToolTip(self, _text):
        pass

    def setContextMenu(self, menu):
        self._menu = menu

    def contextMenu(self):
        return self._menu

    def show(self):
        pass


class _Config:
    def __init__(self, name, visible):
        self.name = name
        self.visible = visible
        self.id = name


class _Grid:
    def __init__(self, count):
        self.directory_count = count


class _Box:
    def __init__(self, name, visible, count):
        self.config = _Config(name, visible)
        self.file_grid = _Grid(count)


class _Manager:
    PRESETS = {key: {"label": key} for key in ("minimal", "work", "photo", "dev")}

    def __init__(self):
        self.boxes = [_Box("工作", True, 3), _Box("归档", False, 5)]
        self.app_settings = {"temp_show_seconds": 3, "z_order_mode": "smart"}

    def _get_pending_count(self):
        return 2

    def __getattr__(self, _name):
        return lambda *args, **kwargs: None


def test_tray_menu_contains_state_overview(monkeypatch):
    _app()
    monkeypatch.setattr("src.ui.tray_manager.QSystemTrayIcon", _TrayIcon)
    helper = TrayManager(_Manager())
    helper.setup_tray()
    texts = [action.text() for action in helper.tray_menu.actions()]
    assert any("1 个显示 / 1 个隐藏" in text and "8 个文件" in text for text in texts)


def test_show_filing_feedback_uses_tray_message():
    _app()
    helper = TrayManager(_Manager())
    calls = []

    class _VisibleTray:
        def isVisible(self):
            return True

        def showMessage(self, title, message, icon, timeout):
            calls.append((title, message, icon, timeout))

    helper.tray_icon = _VisibleTray()
    helper.show_filing_feedback("已自动归纳 2 个文件")

    assert calls
    assert calls[0][1] == "已自动归纳 2 个文件"
    assert calls[0][3] == 4000


def test_undo_last_filing_reports_actual_destination():
    _app()
    manager = _Manager()
    manager.undo_last_filing = lambda: (True, r"D:\盒子\报表.xlsx")
    helper = TrayManager(manager)
    calls = []
    helper.show_filing_feedback = lambda message: calls.append(message)

    helper._undo_last_filing()

    assert calls == [r"已撤销：文件已移回 D:\盒子\报表.xlsx"]


def test_undo_last_filing_reports_failure_reason():
    _app()
    manager = _Manager()
    manager.undo_last_filing = lambda: (False, "没有可撤销的自动归纳")
    helper = TrayManager(manager)
    calls = []
    helper.show_filing_feedback = lambda message: calls.append(message)

    helper._undo_last_filing()

    assert calls == ["撤销失败：没有可撤销的自动归纳"]
