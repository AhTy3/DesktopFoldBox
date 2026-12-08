"""嵌入宿主 spike：验证 SetParent 到桌面宿主的窗口能否躲过 Win+D。

背景（已实测，build 26100 / Win11 24H2+）：
- `SHELLDLL_DefView` 由 Progman 承载，全机 10 个 WorkerW **无一可见**（rect 136x39）；
- 向 Progman 发 0x052C（wParam 试过 0xD 与 0）**不会**产生可见 WorkerW；
- 挂载到 find_workerw() 选中的 WorkerW → 子窗口 IsWindowVisible=0（永不显示）；
- 挂载到 Progman → 子窗口 IsWindowVisible=1。

因此本 spike 按"优先可见 WorkerW，否则 Progman"选宿主，并把产品实现的
find_workerw() 结果一并打印作对照（它当前会选中不可见 WorkerW）。

运行：python scripts/spike_workerw_desktop.py
结束后把控制台输出整段发回。

判定标准（全部通过 = 该宿主可行，产品化立项）：
1. 控制台打印 host 且 SetParent 成功、父窗口校验一致、visible=1
2. 桌面上出现深蓝探针窗口（先按 Win+D 露出桌面再找），点击它打印 click
3. 反复按 Win+D，探针始终可见，状态时间线不出现 visible=0 / iconic=1（关键）
4. 回终端按 Esc（或 Ctrl+C）退出，桌面无残留窗口
"""
import ctypes
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QLabel

from src.utils import desktop_utils as du

PROBE_W, PROBE_H = 220, 80
VK_ESCAPE = 0x1B
GA_PARENT = 1
user32 = ctypes.windll.user32


class _Probe(QLabel):
    """探针窗口：与真实盒子一致的窗口属性，用于确认交互是否可用。"""

    def __init__(self):
        super().__init__("Embed spike\n点击测试 / Esc 或 Ctrl+C 退出")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(
            "background:rgba(32,64,96,235);color:white;font-size:14px;"
            "border:2px solid #7fb2e5;"
        )
        self.resize(PROBE_W, PROBE_H)

    def mousePressEvent(self, event):
        print("click: 探针收到鼠标事件 ✓", flush=True)
        super().mousePressEvent(event)


class _WRECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _find_host():
    """优先可见 WorkerW（老系统），否则 Progman（Win11 24H2+ 桌面视图宿主）。"""
    workers = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _l):
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, buf, 64)
        if buf.value == du.WORKERW_CLASS and user32.IsWindowVisible(hwnd):
            workers.append(int(hwnd))
        return True

    user32.EnumWindows(cb, 0)
    if workers:
        return workers[0], f"visible WorkerW ({len(workers)} 个可见候选)"
    progman = du.find_progman()
    if progman and user32.IsWindowVisible(progman):
        return progman, "Progman（无可 见 WorkerW，桌面视图宿主）"
    return 0, "未找到可用宿主"


def _snapshot(hwnd, host):
    rect = _WRECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    fg = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(fg, buf, 64)
    return (
        f"visible={int(bool(user32.IsWindowVisible(hwnd)))} "
        f"iconic={int(bool(user32.IsIconic(hwnd)))} "
        f"host_visible={int(bool(user32.IsWindowVisible(host)))} "
        f"covered_by={du.window_covering_class(hwnd)} "
        f"rect={rect.left},{rect.top},{rect.right - rect.left}x{rect.bottom - rect.top} "
        f"foreground={(buf.value or '').lower()}"
    )


def main():
    app = QApplication(sys.argv)

    print(f"产品 find_workerw() = {du.find_workerw()}"
          f"  ← 当前实现选中的句柄（已知为不可见 WorkerW）", flush=True)
    host, why = _find_host()
    print(f"spike host={host} 依据: {why}", flush=True)
    if not host:
        print("SPIKE FAIL: 无可用嵌入宿主", flush=True)
        return 1

    # 顺序对齐产品实现：winId() 创建原生窗口 → 挂载 → 换算坐标移动 → 再 show。
    probe = _Probe()
    hwnd = int(probe.winId())
    ok = du.set_parent_to_workerw(hwnd, host)
    parent = user32.GetAncestor(hwnd, GA_PARENT)
    x, y = du.screen_to_workerw(host, 200, 200)
    probe.move(x, y)
    probe.show()
    app.processEvents()

    print(f"set_parent_to_workerw={ok}", flush=True)
    print(f"parent={parent} (expect {host}) match={parent == host}", flush=True)
    print(f"host_client_xy={x},{y}", flush=True)
    print(f"baseline: {_snapshot(hwnd, host)}", flush=True)
    if not ok or parent != host:
        print("SPIKE FAIL: 挂载未生效，后续观察无意义", flush=True)

    started = time.monotonic()
    ticks = [0]

    def tick():
        ticks[0] += 1
        if user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000:
            print("Esc: 退出", flush=True)
            app.quit()
            return
        if ticks[0] % 2 == 0:
            print(f"[t={time.monotonic() - started:5.1f}s] {_snapshot(hwnd, host)}",
                  flush=True)

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(500)

    print("=== 请先按 Win+D 露出桌面，找深蓝探针（约左上角 200,200），点它确认有 click，", flush=True)
    print("    再反复按 Win+D 几次观察是否始终可见，最后回终端按 Esc（或 Ctrl+C）===",
          flush=True)
    try:
        app.exec()
    except KeyboardInterrupt:
        print("Ctrl+C: 退出", flush=True)
    print("SPIKE END", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
