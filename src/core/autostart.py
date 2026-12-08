"""Windows 当前用户开机启动管理。"""

import os
import subprocess
import sys
from pathlib import Path

try:
    import winreg
except ImportError:  # pragma: no cover - 非 Windows 平台
    winreg = None


APP_NAME = "DesktopFoldBox"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def build_startup_command() -> str:
    """返回适用于当前运行形态的开机启动命令。"""
    if getattr(sys, "frozen", False):
        return subprocess.list2cmdline([os.path.abspath(sys.executable)])

    project_root = Path(__file__).resolve().parents[2]
    main_path = project_root / "main.py"
    executable = Path(sys.executable)
    if executable.name.lower() == "python.exe":
        pythonw = executable.with_name("pythonw.exe")
        if pythonw.exists():
            executable = pythonw
    return subprocess.list2cmdline([str(executable), str(main_path)])


def is_autostart_enabled() -> bool:
    """检查当前用户注册表中是否已启用开机启动。"""
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, APP_NAME)
        return str(value).strip().casefold() == build_startup_command().strip().casefold()
    except OSError:
        return False


def set_autostart_enabled(enabled: bool) -> tuple[bool, str]:
    """启用或关闭开机启动，返回 (成功, 错误信息)。"""
    if winreg is None:
        return False, "当前系统不支持 Windows 开机启动设置"
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(
                    key, APP_NAME, 0, winreg.REG_SZ, build_startup_command()
                )
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True, ""
    except OSError as exc:
        action = "启用" if enabled else "关闭"
        return False, f"{action}开机启动失败：{exc}"
