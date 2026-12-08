"""
HistoryService — 操作历史服务

封装 src/core/history.py 的模块级函数为服务类，
供 FileService 和各 UI 组件调用。
"""

from src.core.history import load_history, append_history


class HistoryService:
    """操作历史服务 — 记录文件移动/复制/删除等操作轨迹"""

    def load(self) -> list:
        """加载全部操作历史"""
        return load_history()

    def append(self, action: str, source: str = "", target: str = "",
               box: str = "", status: str = "ok", **extra) -> bool:
        """追加操作记录（自动截断至 MAX_HISTORY 条）"""
        return append_history(action, source, target, box, status, **extra)
