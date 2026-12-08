"""
AnimationGuard — 动画防重入保护层

封装三态互锁（_locked / _generation / _pending），防止动画期间状态冲突。
- 使用 generation 令牌屏蔽过期定时器回调
- 支持排队一个待执行状态（动画结束后应用）
- 可独立测试，不依赖 Qt 或 FoldBox
"""

from typing import Optional


class AnimationGuard:
    """动画防重入保护层。

    用法:
        guard = AnimationGuard()
        token = guard.acquire()            # 锁定，返回当前令牌
        ...
        if guard.release(token):           # 令牌匹配则解锁
            if guard.pending is not None:  # 有排队状态
                apply(guard.pop_pending())
    """

    def __init__(self):
        self._locked = False
        self._gen = 0          # 递增令牌计数器
        self._pending = None   # Optional[bool]: 排队的折叠/展开目标

    # ---- 只读属性 ----

    @property
    def is_locked(self) -> bool:
        """是否处于动画锁定中"""
        return self._locked

    @property
    def pending(self) -> Optional[bool]:
        """排队的待执行状态"""
        return self._pending

    @property
    def has_pending(self) -> bool:
        """是否有排队状态"""
        return self._pending is not None

    # ---- 核心操作 ----

    def acquire(self) -> int:
        """锁定并返回当前 generation 令牌。

        每次调用递增计数器，确保新令牌比旧令牌高。
        返回的令牌必须在 release() 时传入，只有最新令牌能解锁。
        """
        self._locked = True
        self._gen += 1
        return self._gen

    def release(self, token: int) -> bool:
        """按令牌解锁。

        参数:
            token: acquire() 返回的令牌值。

        返回:
            True  — 解锁成功（令牌匹配）。
            False — 令牌过时（有更新的 acquire() 之后调用了此 release），不做任何事。
        """
        if not self._locked or token != self._gen:
            return False  # 过期回调，忽略
        self._locked = False
        return True

    # ---- 排队待执行状态 ----

    def set_pending(self, state: Optional[bool]):
        """设置排队状态。None 表示清除。"""
        self._pending = state

    def pop_pending(self) -> Optional[bool]:
        """弹出排队状态并清除。"""
        v = self._pending
        self._pending = None
        return v

    def clear_pending(self):
        """清除排队状态。"""
        self._pending = None

    # ---- 整体重置 ----

    def reset(self):
        """完全重置（用于 re-init）。"""
        self._locked = False
        self._gen += 1
        self._pending = None
