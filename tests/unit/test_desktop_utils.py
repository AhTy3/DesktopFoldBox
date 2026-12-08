from types import SimpleNamespace

from src.utils import desktop_utils as desktop


class _Win32Gui:
    def __init__(self):
        self.sent = []
        self.parent_calls = []
        self.pos_calls = []
        self.enum_callback = None

    def FindWindow(self, class_name, _title):
        assert class_name == "Progman"
        return 10

    def GetClassName(self, hwnd):
        return "WorkerW" if hwnd == 30 else "Other"

    def SendMessageTimeout(self, *args):
        self.sent.append(args)
        return (1, 0)

    def FindWindowEx(self, parent, after, class_name, _title):
        if class_name == "SHELLDLL_DefView":
            return 20 if parent == 30 else 0
        if class_name == "WorkerW":
            return 40 if after == 30 else 0
        return 0

    def EnumWindows(self, callback, extra):
        callback(30, extra)

    def SetParent(self, hwnd, parent):
        self.parent_calls.append((hwnd, parent))
        return 99

    def SetWindowPos(self, *args):
        self.pos_calls.append(args)
        return 1

    def ScreenToClient(self, _hwnd, point):
        return (point[0] - 100, point[1] - 200)

    def ClientToScreen(self, _hwnd, point):
        return (point[0] + 100, point[1] + 200)


class _Win32Api:
    def __init__(self):
        self.styles = {(-20): 0x00040000, (-16): 0x80000000}
        self.set_style_calls = []

    def GetWindowLong(self, _hwnd, index):
        return self.styles[index]

    def SetWindowLong(self, _hwnd, index, value):
        self.styles[index] = value
        self.set_style_calls.append((index, value))
        return value


def _patch_win32(monkeypatch):
    gui = _Win32Gui()
    api = _Win32Api()
    monkeypatch.setattr(desktop, "win32gui", gui)
    monkeypatch.setattr(desktop, "win32api", api)
    monkeypatch.setattr(desktop, "win32con", SimpleNamespace(
        GWL_STYLE=-16,
        GWL_EXSTYLE=-20,
        WS_CHILD=0x40000000,
        WS_POPUP=0x80000000,
        WS_EX_TOOLWINDOW=0x80,
        WS_EX_APPWINDOW=0x40000,
        SWP_NOMOVE=0x2,
        SWP_NOSIZE=0x1,
        SWP_NOACTIVATE=0x10,
        SWP_FRAMECHANGED=0x20,
        SWP_SHOWWINDOW=0x40,
    ))
    return gui, api


def test_spawn_workerw_uses_explorer_creation_message(monkeypatch):
    gui, _api = _patch_win32(monkeypatch)

    assert desktop.spawn_workerw() == 10
    assert gui.sent == [(10, 0x052C, 0, 0, 0, 1000)]


def test_find_workerw_selects_host_below_shell_view(monkeypatch):
    _patch_win32(monkeypatch)

    assert desktop.find_workerw() == 40


def test_set_parent_to_workerw_converts_window_to_child(monkeypatch):
    gui, api = _patch_win32(monkeypatch)

    assert desktop.set_parent_to_workerw(123, 40) is True
    assert gui.parent_calls == [(123, 40)]
    style = dict(api.set_style_calls)
    assert style[-16] & 0x40000000
    assert not (style[-16] & 0x80000000)
    assert style[-20] & 0x80
    assert not (style[-20] & 0x40000)
    assert gui.pos_calls[-1][-1] & 0x20


def test_screen_client_coordinate_conversion_is_reversible(monkeypatch):
    _patch_win32(monkeypatch)

    child = desktop.screen_to_workerw(40, 125, 260)
    screen = desktop.workerw_to_screen(40, *child)

    assert child == (25, 60)
    assert screen == (125, 260)
