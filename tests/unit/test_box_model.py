"""
测试 core/box_model.py — 数据模型 + JSON 序列化
"""

import json
from pathlib import Path

import pytest

from src.core.box_model import (
    BoxPosition, BoxSize, BoxConfig, BoxesConfig,
    load_boxes_config, save_boxes_config, ensure_box_directories,
    load_app_settings, save_app_settings,
    _box_to_dict, _box_from_dict, _default_config, build_initial_box_configs,
)


class TestModelConstruction:
    def test_box_position_defaults(self):
        pos = BoxPosition()
        assert pos.x == 100
        assert pos.y == 100

    def test_box_size_defaults(self):
        sz = BoxSize()
        assert sz.width == 280
        assert sz.height == 360

    def test_box_config_minimal(self):
        box = BoxConfig(id="test", name="测试")
        assert box.id == "test"
        assert box.collapsed is True
        assert box.color == "#4A90D9"

    def test_box_config_full(self):
        box = BoxConfig(
            id="full", name="完整配置",
            position=BoxPosition(50, 60),
            size=BoxSize(400, 500),
            collapsed=False, pinned=True, opacity=0.9,
            color="#ff6600", visible=True, locked=True,
            display_mode="drawer", view_state="drawer", edge="bottom",
        )
        assert box.position.x == 50
        assert box.size.width == 400
        assert box.visible is True
        assert box.locked is True

    def test_boxes_config_default(self):
        cfg = BoxesConfig()
        assert cfg.root_dir == "D:\\桌面折叠盒"
        assert cfg.boxes == []
        assert cfg.schema_version == 8
        assert cfg.remembered == {}


class TestSerialization:
    def test_box_to_dict(self):
        box = BoxConfig(id="x", name="X",
                        position=BoxPosition(10, 20),
                        size=BoxSize(300, 400))
        d = _box_to_dict(box)
        assert d["id"] == "x"
        assert d["position"]["x"] == 10
        assert d["size"]["width"] == 300
        assert d["collapsed"] is True

    def test_box_from_dict(self):
        d = {
            "id": "y", "name": "Y",
            "position": {"x": 30, "y": 40},
            "size": {"width": 500, "height": 600},
            "collapsed": False, "pinned": True,
            "opacity": 0.5, "color": "#abc",
            "visible": False, "locked": True,
        }
        box = _box_from_dict(d)
        assert box.id == "y"
        assert box.position.x == 30
        assert box.size.width == 500
        assert box.collapsed is False
        assert box.pinned is True
        assert box.visible is False

    def test_box_from_dict_partial(self):
        """部分字段的 dict 使用默认值"""
        d = {"id": "min", "name": "最小"}
        box = _box_from_dict(d)
        assert box.position.x == 100
        assert box.size.width == 280
        assert box.opacity == 0.85

    def test_roundtrip(self):
        """_box_to_dict → _box_from_dict 往返一致"""
        original = BoxConfig(
            id="rt", name="往返测试",
            position=BoxPosition(77, 88),
            size=BoxSize(333, 444),
            collapsed=False, pinned=True, color="#123456",
            visible=True, locked=False,
        )
        d = _box_to_dict(original)
        restored = _box_from_dict(d)
        assert restored.id == original.id
        assert restored.position.x == original.position.x
        assert restored.position.y == original.position.y
        assert restored.size.width == original.size.width


class TestLoadSaveBoxes:
    def test_save_and_load(self, sample_boxes_config: BoxesConfig, monkeypatch):
        """保存再加载，配置一致"""
        saved = {}
        def fake_save_json(path, data):
            saved["data"] = data
            return True
        def fake_load_json(path, default=None):
            return saved.get("data")
        def fake_get_config_path(name="boxes.json"):
            return "boxes.json"

        monkeypatch.setattr("src.core.box_model.save_json", fake_save_json)
        monkeypatch.setattr("src.core.box_model.load_json", fake_load_json)
        monkeypatch.setattr("src.core.box_model.get_config_path", fake_get_config_path)

        save_boxes_config(sample_boxes_config)
        loaded = load_boxes_config()
        assert len(loaded.boxes) == 2
        assert loaded.boxes[0].id == "work"
        assert loaded.boxes[1].id == "tools"

    def test_load_fallback(self, monkeypatch, tmp_path):
        """配置不存在时等待首次配置向导，不擅自创建盒子。"""
        def fake_load_json(path, default=None):
            return None
        monkeypatch.setattr("src.core.box_model.load_json", fake_load_json)
        monkeypatch.setattr("src.core.box_model.get_config_path", lambda name: str(tmp_path / name))

        cfg = load_boxes_config()
        assert cfg.boxes == []

    def test_remembered_roundtrip_and_legacy_tolerance(self, monkeypatch):
        """remembered 往返一致；旧 schema 无该字段时按空字典兜底。"""
        saved = {}

        def fake_save_json(path, data):
            saved["data"] = data
            return True

        def fake_load_json(path, default=None):
            return saved.get("data")

        def fake_get_config_path(name="boxes.json"):
            return "boxes.json"

        monkeypatch.setattr("src.core.box_model.save_json", fake_save_json)
        monkeypatch.setattr("src.core.box_model.load_json", fake_load_json)
        monkeypatch.setattr("src.core.box_model.get_config_path", fake_get_config_path)

        cfg = BoxesConfig(root_dir="D:/x", boxes=[BoxConfig(id="b1", name="图片盒")])
        cfg.remembered[".png"] = "b1"
        save_boxes_config(cfg)

        assert saved["data"]["remembered"] == {".png": "b1"}
        assert load_boxes_config().remembered == {".png": "b1"}

        del saved["data"]["remembered"]  # 模拟旧 schema（6）无该字段
        assert load_boxes_config().remembered == {}

    def test_recommended_initial_boxes_exclude_inbox(self):
        cfg = _default_config()
        assert len(cfg.boxes) == 4
        assert all(box.id != "inbox" for box in cfg.boxes)
        assert all(box.name != "收件箱" for box in cfg.boxes)

    def test_custom_initial_boxes_keep_user_names(self):
        boxes = build_initial_box_configs(["项目资料", "待处理"])
        assert [box.name for box in boxes] == ["项目资料", "待处理"]

    def test_ensure_directories_creates(self, sample_boxes_config: BoxesConfig, tmp_path: Path):
        """ensure_box_directories 创建真实目录"""
        sample_boxes_config.root_dir = str(tmp_path)
        ensure_box_directories(sample_boxes_config)
        assert (tmp_path / "工作材料").is_dir()
        assert (tmp_path / "常用工具").is_dir()


class TestAppSettings:
    def test_load_settings(self, monkeypatch):
        """加载 settings，缺失字段使用默认值"""
        def fake_load_json(path, default=None):
            return {"theme_name": "dark_glass", "icon_size": 64}
        monkeypatch.setattr("src.core.box_model.load_json", fake_load_json)

        settings = load_app_settings()
        assert settings["theme_name"] == "dark_glass"
        assert settings["icon_size"] == 64
        assert settings["config_version"] == 6  # 默认值

    def test_save_settings(self, monkeypatch):
        """保存 settings 包含所有定义字段"""
        saved = {}
        def fake_save_json(path, data):
            saved.update(data)
        monkeypatch.setattr("src.core.box_model.save_json", fake_save_json)
        monkeypatch.setattr("src.core.box_model.get_config_path", lambda n="": "")

        settings = {"theme_name": "blue_gray", "icon_size": 32}
        save_app_settings(settings)
        assert saved.get("theme_name") == "blue_gray"
        assert saved.get("icon_size") == 32

    def test_load_empty_settings(self, monkeypatch, tmp_path):
        """settings.json 缺失时使用完整默认值"""
        def fake_load_json(path, default=None):
            return None
        monkeypatch.setattr("src.core.box_model.load_json", fake_load_json)
        monkeypatch.setattr("src.core.box_model.get_config_path", lambda name: str(tmp_path / name))

        settings = load_app_settings()
        assert settings["theme_name"] == "light_glass"
        assert settings["z_order_mode"] == "smart"
        assert settings["icon_size"] == 48
        assert settings["drawer_max_items"] == 99
        assert settings["show_boxes_on_show_desktop"] is True

    def test_settings_type_coercion(self, monkeypatch):
        """字段类型转换正常"""
        def fake_load_json(path, default=None):
            return {"icon_size": "64"}  # str → int
        monkeypatch.setattr("src.core.box_model.load_json", fake_load_json)

        settings = load_app_settings()
        assert settings["icon_size"] == 64
