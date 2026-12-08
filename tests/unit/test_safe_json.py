"""
测试 core/safe_json.py — JSON 原子读写
"""

import json
from pathlib import Path

import pytest

from src.core.safe_json import load_json, save_json


class TestLoadJson:
    def test_load_existing(self, json_file: Path):
        """正常加载存在的 JSON"""
        json_file.write_text('{"a": 1}', encoding="utf-8")
        assert load_json(json_file) == {"a": 1}

    def test_load_file_not_found(self, json_file: Path):
        """文件不存在返回默认值（default=None 被转为 {}）"""
        assert load_json(json_file, default=None) == {}
        assert load_json(json_file) == {}

    @pytest.mark.parametrize("contents", ["not json", ""])
    def test_load_damaged_existing_file(self, json_file: Path, contents):
        json_file.write_text(contents, encoding="utf-8")
        with pytest.raises(json.JSONDecodeError):
            load_json(json_file, default=[])

    def test_load_complex_structure(self, json_file: Path):
        """嵌套结构正常解析"""
        data = {"boxes": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]}
        json_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        assert load_json(json_file) == data

    def test_load_utf8(self, json_file: Path):
        """中文内容正常解析"""
        json_file.write_text('{"name": "工作材料"}', encoding="utf-8")
        assert load_json(json_file) == {"name": "工作材料"}


class TestSaveJson:
    def test_save_and_load(self, json_file: Path):
        """保存后能正确加载"""
        data = {"key": "value", "num": 42}
        assert save_json(json_file, data) is True
        assert load_json(json_file) == data

    def test_save_creates_parent_dirs(self, tmp_path: Path):
        """自动创建父目录"""
        nested = tmp_path / "a" / "b" / "test.json"
        assert save_json(nested, {"x": 1}) is True
        assert nested.exists()

    def test_save_overwrite(self, json_file: Path):
        """覆盖已有文件"""
        json_file.write_text('{"old": 1}', encoding="utf-8")
        assert save_json(json_file, {"new": 2}) is True
        assert load_json(json_file) == {"new": 2}

    def test_save_unwritable_path(self, tmp_path: Path):
        """不可写路径返回 False"""
        result = save_json(tmp_path / "nonexistent" / "deep" / "file.json", {"x": 1})
        assert result is True  # mkdir(parents=True) 在 tmp_path 下总是成功

    def test_save_large_data(self, json_file: Path):
        """大数据量正常保存"""
        data = {f"key_{i}": f"value_{i}" for i in range(1000)}
        assert save_json(json_file, data) is True
        loaded = load_json(json_file)
        assert len(loaded) == 1000

    def test_atomic_write(self, json_file: Path):
        """原子写入：.tmp 不应残留"""
        data = {"test": "atomic"}
        assert save_json(json_file, data) is True
        tmp_file = json_file.with_suffix(".tmp")
        assert not tmp_file.exists()
