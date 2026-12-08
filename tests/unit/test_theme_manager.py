"""
测试 core/theme_manager.py — 主题管理
"""

import pytest

from src.core.theme_manager import ThemeConfig, get_theme, apply_theme


class TestThemeConfig:
    def test_default_values(self):
        """ThemeConfig 默认值"""
        t = ThemeConfig()
        assert t.name == "light_glass"
        assert t.bg_title == "rgba(255,255,255,230)"
        assert t.text_primary == "#1a2332"

    def test_custom_values(self):
        t = ThemeConfig(name="custom", bg_title="#fff", text_primary="#000")
        assert t.bg_title == "#fff"
        assert t.text_primary == "#000"


class TestGetTheme:
    def test_existing_theme(self):
        theme = get_theme("light_glass")
        assert theme is not None
        assert theme.name == "light_glass"
        assert theme.bg_title is not None

    def test_dark_theme(self):
        theme = get_theme("dark_glass")
        assert theme is not None
        assert theme.name == "dark_glass"

    def test_nonexistent_theme_fallsback(self):
        """不存在的主题返回 light_glass 作为默认"""
        theme = get_theme("nonexistent")
        assert theme is not None
        assert theme.name == "light_glass"


class TestApplyTheme:
    def test_apply_with_accent(self):
        """应用强调色后基础字段不变"""
        theme = get_theme("light_glass")
        assert theme is not None
        result = apply_theme(theme, accent_color="#ff0000")
        assert result.bg_title == theme.bg_title
        assert result.text_primary == theme.text_primary

    def test_all_themes_loaded(self):
        """至少加载了 4 套预设主题"""
        names = ["light_glass", "dark_glass", "blue_gray", "minimalist_white"]
        for name in names:
            t = get_theme(name)
            assert t is not None
            assert t.name == name
