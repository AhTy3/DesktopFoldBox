"""
集成测试 — 核心业务流程：配置加载→保存、文件操作、主题加载

这些测试验证模块间的协作流程，不 mock 中间层。
需要临时文件系统环境，通过 conftest.py 的 tmp_path fixture 提供。
"""

import json
from pathlib import Path

import pytest

from src.core.box_model import (
    BoxesConfig,
    BoxConfig,
    BoxPosition,
    BoxSize,
    load_boxes_config,
    save_boxes_config,
    load_app_settings,
    save_app_settings,
    ensure_box_directories,
)
from src.core.safe_json import load_json, save_json
from src.core.file_ops import move_to_box, safe_copy, move_to_trash
from src.core.history import append_history, load_history
from src.core.theme_manager import ThemeConfig, get_theme, THEMES
from src.core.safety import is_safe_path


# ─────────────────────────────────────────────
# 配置加载→保存集成流程
# ─────────────────────────────────────────────


class TestConfigFlow:
    """验证配置从加载到修改到保存的完整周期"""

    def _mock_config_dir(self, tmp_path: Path, monkeypatch) -> Path:
        """mock get_config_path 指向 tmp_path/config"""
        cfg_dir = tmp_path / "config"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(
            "src.core.box_model.get_config_path",
            lambda *parts: str(cfg_dir / parts[0]) if parts else str(cfg_dir),
        )
        return cfg_dir

    def test_load_save_boxes_config(self, tmp_path: Path, monkeypatch):
        """创建配置 → 写入磁盘 → 重新加载 → 验证一致性"""
        self._mock_config_dir(tmp_path, monkeypatch)

        # 创建并保存配置
        cfg = BoxesConfig(
            root_dir=str(tmp_path),
            boxes=[
                BoxConfig(id="b1", name="Box1",
                          position=BoxPosition(10, 20),
                          size=BoxSize(200, 300), color="#FF0000"),
                BoxConfig(id="b2", name="Box2",
                          position=BoxPosition(400, 50),
                          size=BoxSize(250, 350), collapsed=False, color="#00FF00"),
            ],
            schema_version=6,
        )
        save_boxes_config(cfg)

        loaded = load_boxes_config()
        assert loaded.root_dir == str(tmp_path)
        assert len(loaded.boxes) == 2
        assert loaded.boxes[0].id == "b1"
        assert loaded.boxes[0].position.x == 10

        # 修改后保存
        loaded.boxes[0].position.x = 999
        loaded.boxes.append(BoxConfig(
            id="b3", name="Box3",
            position=BoxPosition(0, 0), color="#0000FF"))
        save_boxes_config(loaded)

        reloaded = load_boxes_config()
        assert reloaded.boxes[0].position.x == 999
        assert len(reloaded.boxes) == 3

    def test_load_save_settings(self, tmp_path: Path, monkeypatch):
        """settings.json 写入 → 重新加载 → 一致性"""
        self._mock_config_dir(tmp_path, monkeypatch)

        settings = {
            "root_dir": str(tmp_path),
            "icon_size": 64,
            "theme_name": "dark_glass",
            "config_version": 6,
        }
        save_app_settings(settings)

        loaded = load_app_settings()
        assert loaded["icon_size"] == 64
        assert loaded["theme_name"] == "dark_glass"

        loaded["icon_size"] = 32
        save_app_settings(loaded)

        reloaded = load_app_settings()
        assert reloaded["icon_size"] == 32

    def test_ensure_box_directories(self, tmp_path: Path):
        """ensure_box_directories 创建盒子目录"""
        cfg = BoxesConfig(
            root_dir=str(tmp_path),
            boxes=[
                BoxConfig(id="a", name="Alpha",
                          position=BoxPosition(0, 0), color="#AAA"),
                BoxConfig(id="b", name="Beta",
                          position=BoxPosition(0, 0), color="#BBB"),
            ],
        )
        ensure_box_directories(cfg)
        assert (tmp_path / "Alpha").is_dir()
        assert (tmp_path / "Beta").is_dir()

    def test_full_roundtrip(self, tmp_path: Path, monkeypatch):
        """完整流程：创建 → 保存 → 加载 → 修改 → 再保存 → 再加载"""
        self._mock_config_dir(tmp_path, monkeypatch)

        boxes = BoxesConfig(
            root_dir=str(tmp_path),
            boxes=[BoxConfig(id="x", name="X",
                             position=BoxPosition(1, 1), color="#111")],
        )
        settings = {"root_dir": str(tmp_path), "icon_size": 48, "config_version": 6}

        save_boxes_config(boxes)
        save_app_settings(settings)

        loaded_boxes = load_boxes_config()
        loaded_settings = load_app_settings()
        assert len(loaded_boxes.boxes) == 1
        assert loaded_settings["icon_size"] == 48

        loaded_boxes.boxes[0].name = "Renamed"
        loaded_settings["icon_size"] = 96
        save_boxes_config(loaded_boxes)
        save_app_settings(loaded_settings)

        final_boxes = load_boxes_config()
        final_settings = load_app_settings()
        assert final_boxes.boxes[0].name == "Renamed"
        assert final_settings["icon_size"] == 96


# ─────────────────────────────────────────────
# 文件操作集成流程
# ─────────────────────────────────────────────


class TestFileOpsFlow:
    """验证文件操作的完整链：移动、复制、删除"""

    def test_move_file(self, tmp_path: Path):
        """跨目录文件移动到盒子"""
        src_dir = tmp_path / "src"
        box_dir = tmp_path / "box"
        src_dir.mkdir()
        box_dir.mkdir()
        src_file = src_dir / "test.txt"
        src_file.write_text("hello", encoding="utf-8")

        ok, result = move_to_box(str(src_file), str(box_dir))
        assert ok is True
        assert not src_file.exists()
        assert (box_dir / "test.txt").exists()
        assert (box_dir / "test.txt").read_text(encoding="utf-8") == "hello"

    def test_copy_file(self, tmp_path: Path):
        """跨目录文件复制"""
        src_dir = tmp_path / "src"
        dst_dir = tmp_path / "dst"
        src_dir.mkdir()
        dst_dir.mkdir()
        src_file = src_dir / "test.txt"
        src_file.write_text("data", encoding="utf-8")

        ok, result = safe_copy(str(src_file), str(dst_dir))
        assert ok is True
        assert src_file.exists()
        assert (dst_dir / "test.txt").exists()

    def test_move_to_trash(self, tmp_path: Path):
        """文件移到回收站目录"""
        data_dir = tmp_path / "data"
        trash_dir = tmp_path / ".trash"
        data_dir.mkdir()
        test_file = data_dir / "delete_me.txt"
        test_file.write_text("delete", encoding="utf-8")

        ok, result = move_to_trash(str(test_file), str(trash_dir))
        assert ok is True
        assert not test_file.exists()
        # 回收站里应有文件
        trash_items = list(trash_dir.iterdir())
        assert len(trash_items) >= 1

    def test_move_nonexistent_file(self, tmp_path: Path):
        """移动不存在的文件应优雅失败"""
        ok, result = move_to_box(
            str(tmp_path / "nonexistent.txt"),
            str(tmp_path / "dest"),
        )
        assert ok is False


# ─────────────────────────────────────────────
# 历史记录集成流程
# ─────────────────────────────────────────────


class TestHistoryFlow:
    """验证操作历史记录链"""

    def test_append_and_load_history(self, tmp_path: Path, monkeypatch):
        """写入历史 → 加载 → 验证内容"""
        from src.core import history as h_mod
        monkeypatch.setattr(h_mod, "_get_path", lambda: str(tmp_path / "history.json"))
        monkeypatch.setattr(h_mod, "MAX_HISTORY", 100)

        append_history("move_to_desktop", source="/a/b.txt", target="/c/b.txt",
                       box="Work")
        append_history("delete", source="/a/c.txt", target="trash", box="Tools")

        records = load_history()
        assert len(records) == 2
        assert records[0]["action"] == "move_to_desktop"
        assert records[0]["box"] == "Work"
        assert records[1]["action"] == "delete"

    def test_empty_history(self, tmp_path: Path, monkeypatch):
        """空历史应返回空列表"""
        from src.core import history as h_mod
        monkeypatch.setattr(h_mod, "_get_path", lambda: str(tmp_path / "history.json"))
        assert load_history() == []


# ─────────────────────────────────────────────
# 主题加载集成流程
# ─────────────────────────────────────────────


class TestThemeFlow:
    """验证主题加载链"""

    def test_builtin_themes_have_required_keys(self):
        """内置主题包含所有必需字段"""
        required_keys = {"name", "bg_title", "text_primary", "border_color"}
        assert len(THEMES) > 0
        for name, theme in THEMES.items():
            tc = ThemeConfig(**theme.__dict__) if hasattr(theme, "__dict__") else theme
            for key in required_keys:
                assert hasattr(tc, key), f"{name} 缺少 {key}"

    def test_get_theme_by_name(self):
        """按名称获取主题"""
        theme = get_theme("light_glass")
        assert theme is not None
        assert theme.name == "light_glass"

    def test_get_theme_nonexistent(self):
        """不存在的主题返回 light_glass"""
        theme = get_theme("nonexistent")
        assert theme is not None
        assert theme.name == "light_glass"

    def test_theme_config_creation(self):
        """ThemeConfig 数据类正常工作"""
        tc = ThemeConfig(
            name="test",
            bg_title="#111",
            bg_content="#222",
            text_primary="#fff",
            border_color="#333",
        )
        assert tc.name == "test"
        assert tc.bg_title == "#111"
        assert tc.text_primary == "#fff"


# ─────────────────────────────────────────────
# safe_json 读写集成流程
# ─────────────────────────────────────────────


class TestSafeJsonFlow:
    """验证 JSON 原子读写"""

    def test_write_and_read(self, tmp_path: Path):
        f = tmp_path / "data.json"
        data = {"key": "value", "num": 42}
        assert save_json(str(f), data) is True
        loaded = load_json(str(f))
        assert loaded["key"] == "value"
        assert loaded["num"] == 42

    def test_read_nonexistent(self, tmp_path: Path):
        result = load_json(str(tmp_path / "nonexistent.json"))
        assert result == {}

    def test_write_empty_dict(self, tmp_path: Path):
        f = tmp_path / "empty.json"
        assert save_json(str(f), {}) is True
        assert load_json(str(f)) == {}

    def test_corrupted_json(self, tmp_path: Path):
        f = tmp_path / "bad.json"
        f.write_text("{invalid json", encoding="utf-8")
        with pytest.raises(json.JSONDecodeError):
            load_json(str(f))
        assert f.read_text(encoding="utf-8") == "{invalid json"


# ─────────────────────────────────────────────
# 安全模块集成流程
# ─────────────────────────────────────────────


class TestSafetyFlow:
    """验证路径安全检查"""

    def test_safe_path_allowed(self, tmp_path: Path):
        drive = Path(tmp_path.anchor or "D:\\")
        assert is_safe_path(str(drive / "DesktopFoldBoxSafeTest" / "normal.txt")) is True

    def test_safe_path_blocked(self):
        assert is_safe_path("C:\\Windows\\System32") is False
        assert is_safe_path("C:\\Program Files") is False
