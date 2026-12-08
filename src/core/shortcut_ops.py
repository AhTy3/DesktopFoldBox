"""
快捷方式操作模块
使用 pywin32 创建 Windows .lnk 快捷方式
"""

import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)

try:
    from win32com.client import Dispatch
    HAS_PYWIN32 = True
except ImportError:
    HAS_PYWIN32 = False
    logger.warning("pywin32 未安装，无法创建快捷方式")


def create_shortcut(target_path: str, shortcut_dir: str, name: str = None) -> Optional[str]:
    """
    在 shortcut_dir 中创建指向 target_path 的 .lnk 快捷方式。
    返回快捷方式的完整路径，失败返回 None。
    """
    if not HAS_PYWIN32:
        logger.error("pywin32 未安装，无法创建快捷方式")
        return None

    if not os.path.exists(target_path):
        logger.error(f"目标路径不存在: {target_path}")
        return None

    os.makedirs(shortcut_dir, exist_ok=True)

    filename = name or os.path.basename(target_path)
    if not filename.endswith(".lnk"):
        filename += ".lnk"

    shortcut_path = os.path.join(shortcut_dir, filename)

    # 同名处理：目标存在则追加编号
    counter = 1
    base = filename.replace(".lnk", "")
    while os.path.exists(shortcut_path):
        shortcut_path = os.path.join(shortcut_dir, f"{base}_{counter}.lnk")
        counter += 1

    try:
        shell = Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(shortcut_path)
        shortcut.TargetPath = target_path
        shortcut.WorkingDirectory = os.path.dirname(target_path)
        # 如果是文件夹，设置参数让资源管理器打开
        if os.path.isdir(target_path):
            shortcut.Arguments = ""
        shortcut.Save()

        logger.info(f"快捷方式创建成功: {target_path} -> {shortcut_path}")
        return shortcut_path
    except Exception as e:
        logger.error(f"创建快捷方式失败: {e}")
        return None
