"""
测试 core/config_migration.py — 配置迁移
"""

import json
from pathlib import Path

import pytest

from src.core.config_migration import check_and_migrate, is_path_safe


class TestConfigMigration:
    def test_no_existing_config(self, tmp_path: Path, monkeypatch):
        """无现有配置时使用默认"""
        def fake_path(name=""):
            return str(tmp_path / name)
        monkeypatch.setattr("src.core.config_migration.get_config_path", fake_path)

        result = check_and_migrate()
        assert result is not None
        assert "settings" in result
        assert "boxes" in result
        assert "is_first_run" in result
        # 无现有配置时 first_run_completed=False → is_first_run=True
        assert result["is_first_run"] is True
        assert result["boxes"]["boxes"] == []

    def test_existing_config_no_migration_needed(self, tmp_path: Path, monkeypatch):
        """已有完整配置，迁移不改变内容"""
        config_dir = tmp_path / "config"
        config_dir.mkdir()
        settings = {"root_dir": "D:\\test", "first_run_completed": True,
                     "config_version": 6, "app_version": "1.6"}
        (config_dir / "settings.json").write_text(
            json.dumps(settings, ensure_ascii=False), encoding="utf-8")
        (config_dir / "boxes.json").write_text(
            json.dumps({"root_dir": "D:\\test", "boxes": []}, ensure_ascii=False),
            encoding="utf-8")

        def fake_path(name=""):
            return str(config_dir / name)
        monkeypatch.setattr("src.core.config_migration.get_config_path", fake_path)

        result = check_and_migrate()
        assert result["is_first_run"] is False
        assert result["settings"]["root_dir"] == "D:\\test"

    def test_existing_boxes_are_preserved(self, tmp_path: Path, monkeypatch):
        config_dir = tmp_path / "config"
        config_dir.mkdir()
        settings = {"first_run_completed": True}
        boxes = {"root_dir": "D:\\history", "boxes": [{
            "id": "saved", "name": "历史盒子",
            "position": {"x": 321, "y": 654},
            "size": {"width": 480, "height": 260},
            "collapsed": False, "view_state": "capsule",
        }]}
        (config_dir / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
        (config_dir / "boxes.json").write_text(json.dumps(boxes, ensure_ascii=False), encoding="utf-8")
        monkeypatch.setattr("src.core.config_migration.get_config_path", lambda name="": str(config_dir / name))

        result = check_and_migrate()

        saved = result["boxes"]["boxes"][0]
        assert result["is_first_run"] is False
        assert result["boxes"]["root_dir"] == "D:\\history"
        assert saved["position"] == {"x": 321, "y": 654}
        assert saved["size"] == {"width": 480, "height": 260}
        assert saved["view_state"] == "capsule"

    def test_migration_creates_backup(self, tmp_path: Path, monkeypatch):
        """迁移创建 .bak 备份"""
        config_dir = tmp_path / "config"
        config_dir.mkdir()
        (config_dir / "settings.json").write_text(
            json.dumps({"root_dir": "D:\\test"}, ensure_ascii=False),
            encoding="utf-8")
        (config_dir / "boxes.json").write_text(
            json.dumps({"root_dir": "D:\\test", "boxes": []}, ensure_ascii=False),
            encoding="utf-8")

        def fake_path(name=""):
            return str(config_dir / name)
        monkeypatch.setattr("src.core.config_migration.get_config_path", fake_path)

        check_and_migrate()
        assert (config_dir / "settings.json.bak").exists()
        assert (config_dir / "boxes.json.bak").exists()


class TestIsPathSafe:
    def test_safe_paths(self):
        assert is_path_safe("D:\\projects\\test") is True

    def test_unsafe_paths(self):
        assert is_path_safe(None) is False
