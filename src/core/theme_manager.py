"""
主题管理器：ThemeConfig 数据类 + 4 套预设主题 + JSON 文件加载
"""

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Dict

from src.utils.paths import PROJECT_ROOT


@dataclass
class ThemeConfig:
    """单个主题的配色和样式参数"""
    name: str = "light_glass"
    label: str = "浅色玻璃"
    bg_title: str = "rgba(255,255,255,230)"
    bg_content: str = "rgba(255,255,255,210)"
    bg_hover: str = "rgba(255,255,255,245)"
    text_primary: str = "#1a2332"
    text_secondary: str = "#3a4a5a"
    text_muted: str = "#8896a6"
    border_color: str = "rgba(200,210,220,150)"
    shadow_color: str = "rgba(0,0,0,0.08)"
    item_hover: str = "rgba(74,144,217,30)"
    item_selected: str = "rgba(74,144,217,50)"
    tab_bg: str = "rgba(74,144,217,200)"
    tab_text: str = "white"
    warning_bg: str = "rgba(250,173,20,200)"
    dialog_bg: str = "white"
    table_header: str = "#f5f7fa"


THEMES: Dict[str, ThemeConfig] = {
    "light_glass": ThemeConfig(
        name="light_glass",
        label="浅色玻璃",
    ),
    "dark_glass": ThemeConfig(
        name="dark_glass",
        label="深色玻璃",
        bg_title="rgba(30,35,45,235)",
        bg_content="rgba(30,35,45,220)",
        bg_hover="rgba(40,45,55,245)",
        text_primary="#e8eaed",
        text_secondary="#c0c4cc",
        text_muted="#8a8f99",
        border_color="rgba(60,65,75,150)",
        shadow_color="rgba(0,0,0,0.25)",
        item_hover="rgba(74,144,217,40)",
        item_selected="rgba(74,144,217,60)",
        tab_bg="rgba(60,65,75,220)",
        tab_text="#e8eaed",
        warning_bg="rgba(250,173,20,200)",
        dialog_bg="#1e232d",
        table_header="#2a2f3a",
    ),
    "blue_gray": ThemeConfig(
        name="blue_gray",
        label="蓝灰",
        bg_title="rgba(240,244,250,235)",
        bg_content="rgba(240,244,250,220)",
        bg_hover="rgba(245,248,252,245)",
        text_primary="#1a2332",
        text_secondary="#3a4a5a",
        text_muted="#7a8a9a",
        border_color="rgba(180,195,215,150)",
        shadow_color="rgba(60,90,130,0.10)",
        item_hover="rgba(55,110,190,25)",
        item_selected="rgba(55,110,190,40)",
        tab_bg="rgba(55,110,190,200)",
        tab_text="white",
        warning_bg="rgba(230,160,20,200)",
        dialog_bg="#f0f4fa",
        table_header="#e4e9f0",
    ),
    "minimalist_white": ThemeConfig(
        name="minimalist_white",
        label="极简白",
        bg_title="rgba(255,255,255,245)",
        bg_content="rgba(255,255,255,240)",
        bg_hover="rgba(252,252,252,250)",
        text_primary="#222222",
        text_secondary="#444444",
        text_muted="#999999",
        border_color="rgba(210,210,215,180)",
        shadow_color="rgba(0,0,0,0.04)",
        item_hover="rgba(0,0,0,20)",
        item_selected="rgba(0,0,0,35)",
        tab_bg="rgba(80,80,85,200)",
        tab_text="white",
        warning_bg="rgba(220,160,20,200)",
        dialog_bg="#ffffff",
        table_header="#f5f5f5",
    ),
}


def _load_json_themes():
    """从 themes/*.json 加载主题配置，覆盖硬编码的同名主题"""
    themes_dir = os.path.join(PROJECT_ROOT, "themes")
    if not os.path.isdir(themes_dir):
        return
    for fname in os.listdir(themes_dir):
        if not fname.endswith(".json"):
            continue
        fpath = os.path.join(themes_dir, fname)
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
            theme = ThemeConfig(**{k: data[k] for k in ThemeConfig.__dataclass_fields__ if k in data})
            THEMES[theme.name] = theme
        except Exception as exc:
            logging.getLogger(__name__).warning("加载主题文件失败 %s: %s", fname, exc)


_load_json_themes()


def get_theme(theme_name: str) -> ThemeConfig:
    """根据名称获取主题配置"""
    return THEMES.get(theme_name, THEMES["light_glass"])


def apply_theme(base: ThemeConfig, accent_color: str = None,
                corner_radius: int = None) -> ThemeConfig:
    """
    在基础主题上应用自定义覆盖。
    返回新的 ThemeConfig 实例，不修改原对象。
    """
    import copy
    t = copy.deepcopy(base)
    if accent_color:
        t.tab_bg = t.tab_bg.replace("74,144,217", _hex_to_rgb_str(accent_color))
        t.item_hover = _make_rgba(accent_color, 30)
        t.item_selected = _make_rgba(accent_color, 50)
    return t


def _hex_to_rgb_str(hex_color: str) -> str:
    """#4A90D9 -> 74,144,217"""
    h = hex_color.lstrip("#")
    if len(h) == 6:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return f"{r},{g},{b}"
    return "74,144,217"


def _make_rgba(hex_color: str, alpha: int) -> str:
    """#4A90D9 + alpha -> rgba(74,144,217,alpha)"""
    return f"rgba({_hex_to_rgb_str(hex_color)},{alpha})"
