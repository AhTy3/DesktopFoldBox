"""
ShortcutService — 快捷方式服务

封装 src/core/shortcut_ops.py 的模块级函数为服务类，
供 UI 组件调用。
"""

from src.core.shortcut_ops import create_shortcut as _create_shortcut


class ShortcutService:
    """快捷方式服务 — 创建 Windows .lnk 快捷方式"""

    def create(self, target_path: str, shortcut_dir: str, name: str = None) -> str:
        """创建快捷方式，返回路径；失败返回 None"""
        return _create_shortcut(target_path, shortcut_dir, name)
