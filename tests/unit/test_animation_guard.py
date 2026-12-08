"""
测试 core/animation_guard.py — 动画防重入保护
"""

import pytest

from src.core.animation_guard import AnimationGuard


class TestAnimationGuard:
    def test_acquire_release(self):
        """正常 acquire/release 流程"""
        g = AnimationGuard()
        token = g.acquire()
        assert g.is_locked is True
        assert g.release(token) is True
        assert g.is_locked is False

    def test_acquire_returns_token(self):
        """acquire 返回递增令牌"""
        g = AnimationGuard()
        t1 = g.acquire()
        t2 = g.acquire()
        assert t2 > t1

    def test_release_wrong_token(self):
        """过期令牌 release 返回 False"""
        g = AnimationGuard()
        t1 = g.acquire()
        g.acquire()  # 新令牌
        assert g.release(t1) is False  # t1 过期
        assert g.is_locked is True

    def test_pending_state(self):
        """排队状态管理"""
        g = AnimationGuard()
        assert g.pop_pending() is None
        g.set_pending(True)
        assert g.pending is True
        assert g.has_pending is True
        assert g.pop_pending() is True
        assert g.pop_pending() is None
        assert g.has_pending is False

    def test_clear_pending(self):
        g = AnimationGuard()
        g.set_pending(False)
        g.clear_pending()
        assert g.pending is None

    def test_reset(self):
        g = AnimationGuard()
        g.acquire()
        g.set_pending(True)
        g.reset()
        assert g.is_locked is False
        assert g.pending is None
        assert g.has_pending is False
