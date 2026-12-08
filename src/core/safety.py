"""
安全检查模块：文件可操作验证 + 系统路径保护
Ponytail: 硬编码黑名单，删除可配置/正则/动态加载等过度设计
"""
import os
import ntpath
import ctypes
import logging

logger = logging.getLogger(__name__)

_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
    "COM¹", "COM²", "COM³", "LPT¹", "LPT²", "LPT³",
}

# 系统敏感目录（硬编码黑名单）
_PROTECTED_DIRS = {
    "C:/Windows", "C:/Program Files", "C:/Program Files (x86)",
    os.path.expanduser("~"), os.path.expandvars("%SYSTEMROOT%"),
    "::{20D04FE0-3AEA-1069-A2D8-08002B30309D}",  # 回收站 CLSID
}


def generate_safe_path(target_dir: str, filename: str) -> str:
    """生成安全路径：目标存在同名文件时自动追加编号。"""
    name, ext = os.path.splitext(filename)
    dest = os.path.join(target_dir, filename)
    counter = 1
    while os.path.lexists(dest):
        dest = os.path.join(target_dir, f"{name}_{counter}{ext}")
        counter += 1
    return dest


def _is_valid_filename(filename: str) -> bool:
    """接受单段、可在 Windows 文件系统中使用的普通名称。"""
    if not isinstance(filename, str) or not filename.strip():
        return False
    if filename in (".", "..") or filename.rstrip(" .") != filename:
        return False
    if os.path.isabs(filename) or ntpath.isabs(filename) or ntpath.splitdrive(filename)[0]:
        return False
    if any(ord(char) < 32 or char in '<>:"/\\|?*' for char in filename):
        return False
    device_name = filename.split(".", 1)[0].rstrip(" .").upper()
    return device_name not in _WINDOWS_RESERVED_NAMES


def is_safe_path(path: str) -> bool:
    """检查路径是否为系统敏感目录（前缀匹配）。"""
    try:
        if not isinstance(path, (str, os.PathLike)) or not str(path).strip():
            return False
        resolved = os.path.normcase(os.path.realpath(os.path.abspath(path)))
        home_path = os.path.normcase(
            os.path.realpath(os.path.abspath(os.path.expanduser("~")))
        )
        for protected in _PROTECTED_DIRS:
            if protected.startswith("::{"):
                if str(path).strip().casefold() == protected.casefold():
                    return False
                continue
            expanded = os.path.expandvars(os.path.expanduser(protected))
            if "%" in expanded:
                continue
            protected_path = os.path.normcase(
                os.path.realpath(os.path.abspath(expanded))
            )
            if protected_path == home_path:
                if resolved == home_path:
                    return False
                continue
            try:
                if os.path.commonpath((resolved, protected_path)) == protected_path:
                    return False
            except ValueError:
                continue
        return True
    except (OSError, TypeError, ValueError):
        return False
