"""
路径工具
"""

import os
from pathlib import Path


def safe_join(base: str, *parts: str) -> str:
    """Join paths, resolve, and ensure the result doesn't escape base.
    Returns the resolved path, or empty string on traversal attempt."""
    base_resolved = os.path.normcase(str(Path(base).resolve()))
    resolved = str(Path(base, *parts).resolve())
    try:
        common_path = os.path.commonpath((base_resolved, os.path.normcase(resolved)))
    except ValueError:
        return ""
    if common_path != base_resolved:
        return ""
    return resolved

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)



def get_config_path(*parts: str) -> str:
    """获取配置目录下的文件路径"""
    return os.path.join(PROJECT_ROOT, "config", *parts)


def get_data_path(*parts: str) -> str:
    """获取数据目录下的文件路径"""
    return os.path.join(PROJECT_ROOT, "data", *parts)


