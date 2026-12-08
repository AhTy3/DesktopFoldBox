"""
protection — 程序保护模块

防多开 / 完整性校验。
所有检查独立于 Qt，在 QApplication 创建前执行。
"""

import ctypes
import hashlib
import logging
import os
import sys

logger = logging.getLogger(__name__)

_MUTEX_NAME = "DesktopFoldBox_SingleInstance_{5E7B8C9A-1D2F-4A3B-8C6D-9E0F1A2B3C4D}"


def _win32_message_box(title: str, text: str, flags: int = 0) -> int:
    """使用 Win32 MessageBoxW 弹窗（不依赖 Qt）"""
    return ctypes.windll.user32.MessageBoxW(0, text, title, flags)


def single_instance_check() -> bool:
    """检查是否已有实例在运行。

    使用 CreateMutexW + ERROR_ALREADY_EXISTS 检测。
    返回 True = 唯一实例（继续运行），False = 已有实例或无法验证（调用方应退出）。
    """
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_mutex = kernel32.CreateMutexW
        create_mutex.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        create_mutex.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int
        ctypes.set_last_error(0)
        mutex = create_mutex(None, False, _MUTEX_NAME)
        error_code = ctypes.get_last_error()
    except Exception as error:
        logger.exception("无法初始化单实例互斥体 API")
        _win32_message_box(
            "DesktopFoldBox",
            f"无法确认程序是否已运行，出于数据保护将停止启动。\n\n详情：{error}",
        )
        return False

    if not mutex:
        logger.error("CreateMutexW failed: error=%s", error_code)
        _win32_message_box(
            "DesktopFoldBox",
            f"无法创建单实例互斥体（错误代码 {error_code}），程序将停止启动。",
        )
        return False
    if error_code == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(mutex)
        _win32_message_box(
            "DesktopFoldBox",
            "程序已在运行中。\n\n请检查系统托盘或任务管理器。",
        )
        return False
    # 持有 mutex；进程退出时自动释放
    return True


def integrity_check(exe_dir: str) -> bool:
    """验证 exe 文件完整性。

    读取 {exe_path}.sha256 校验值文件，比对当前 exe 的 SHA256；这不是发布者数字签名。
    签名文件不存在时仅在源码运行环境跳过；冻结发布环境视为发布资产不完整。
    返回 True = 通过/开发环境跳过，False = 校验失败（调用方应退出）。
    """
    exe_path = sys.executable
    if not exe_path or not os.path.isfile(exe_path):
        return True  # 非 PyInstaller 环境

    sidecar_path = exe_path + ".sha256"
    if not os.path.isfile(sidecar_path):
        logger.error("缺少 exe 完整性校验 sidecar: %s", sidecar_path)
        if getattr(sys, "frozen", False):
            _win32_message_box(
                "DesktopFoldBox",
                "程序完整性校验文件缺失，无法运行。\n\n"
                "请重新获取可信安装包或联系软件提供方。",
            )
            return False
        return True  # 源码开发环境允许没有 sidecar

    try:
        with open(sidecar_path, "r", encoding="ascii") as f:
            expected = f.read().strip()
    except Exception as e:
        logger.error("读取 SHA256 校验值失败: %s", e)
        return not getattr(sys, "frozen", False)

    actual = hashlib.sha256()
    try:
        with open(exe_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                actual.update(chunk)
    except Exception as e:
        logger.error("计算 exe SHA256 失败: %s", e)
        return not getattr(sys, "frozen", False)

    if actual.hexdigest() != expected:
        _win32_message_box(
            "DesktopFoldBox",
            "程序文件与 SHA256 校验值不匹配，文件可能已损坏或不对应此校验值。\n\n"
            "请重新获取可信安装包或联系软件提供方。",
        )
        return False

    return True
