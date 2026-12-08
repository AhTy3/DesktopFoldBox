"""
测试 services/config_service.py — 配置管理服务
"""

from pathlib import Path

import pytest

from src.services.config_service import DEBOUNCE_MS


class TestConfigService:
    """ConfigService 轻量测试（Qt 相关需 GUI 环境）"""

    def test_debounce_constant(self):
        assert DEBOUNCE_MS == 800

    def test_import(self):
        from src.services.config_service import ConfigService
        assert ConfigService is not None
