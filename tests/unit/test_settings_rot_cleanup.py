"""批 D：设置腐化清理。

死键/假开关处置：删除的键必须同时从 DEFAULT_SETTINGS、SETTINGS_FIELDS、
verify_basic 断言与 UI 控件消失；旧配置含被删键时加载不受影响。
worker_w_embed 悬置（等驻留路线判决），不在本组断言内。
"""

import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from src.core import box_model
from src.core.box_model import DEFAULT_SETTINGS, SETTINGS_FIELDS, load_app_settings

REPO_ROOT = Path(__file__).resolve().parents[2]

REMOVED_KEYS = [
    "hide_boxes_on_show_desktop",
    "fallback_to_bottom",
    "layout_profile",
    "enable_hot_corners",
    "hot_corner_size",
    "avoid_overlap",
]


def test_removed_keys_absent_from_defaults_and_fields():
    for key in REMOVED_KEYS:
        assert key not in DEFAULT_SETTINGS, f"{key} 仍在 DEFAULT_SETTINGS"
        assert key not in SETTINGS_FIELDS, f"{key} 仍在 SETTINGS_FIELDS"


def test_removed_keys_not_referenced_by_src():
    for key in REMOVED_KEYS:
        hits = [
            str(p.relative_to(REPO_ROOT))
            for p in (REPO_ROOT / "src").rglob("*.py")
            if key in p.read_text(encoding="utf-8")
        ]
        assert not hits, f"{key} 仍被引用: {hits}"


def test_removed_keys_not_referenced_by_verify_basic():
    text = (REPO_ROOT / "scripts" / "verify_basic.py").read_text(encoding="utf-8")
    for key in REMOVED_KEYS:
        assert key not in text, f"verify_basic.py 仍断言已删除的 {key}"


def test_settings_with_removed_keys_are_ignored(tmp_path, monkeypatch):
    old = {
        "icon_size": 40,
        # 被删除的死键/假开关：加载必须忽略且不报错
        "avoid_overlap": True,
        "enable_hot_corners": False,
        "hide_boxes_on_show_desktop": True,
        "fallback_to_bottom": True,
        "layout_profile": "default",
        "hot_corner_size": 40,
    }
    cfg = tmp_path / "settings.json"
    cfg.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(box_model, "get_config_path", lambda name: cfg)

    loaded = load_app_settings()

    assert loaded["icon_size"] == 40
    for key in REMOVED_KEYS:
        assert key not in loaded, f"已删除的 {key} 不应出现在加载结果中"
