"""
测试 core/history.py — 操作历史
"""

import json
from pathlib import Path

import pytest

from src.core.history import load_history, append_history, MAX_HISTORY


class TestHistory:
    def test_load_empty(self, tmp_path: Path, monkeypatch):
        """无历史文件返回空列表"""
        def fake_path():
            return str(tmp_path / "history.json")
        monkeypatch.setattr("src.core.history._get_path", fake_path)

        assert load_history() == []

    def test_append_and_load(self, tmp_path: Path, monkeypatch):
        """追加后能正确加载"""
        def fake_path():
            return str(tmp_path / "history.json")
        monkeypatch.setattr("src.core.history._get_path", fake_path)
        monkeypatch.setattr("src.core.history.MAX_HISTORY", 200)

        append_history("move_in", source="a.txt", target="b.txt", box="work")
        records = load_history()
        assert len(records) == 1
        assert records[0]["action"] == "move_in"
        assert records[0]["box"] == "work"

    def test_multiple_records(self, tmp_path: Path, monkeypatch):
        """多条记录按添加顺序返回"""
        def fake_path():
            return str(tmp_path / "history.json")
        monkeypatch.setattr("src.core.history._get_path", fake_path)
        monkeypatch.setattr("src.core.history.MAX_HISTORY", 200)

        for i in range(5):
            append_history("move_in", source=f"f{i}.txt", box="test")
        records = load_history()
        assert len(records) == 5
        assert records[0]["source"] == "f0.txt"
        assert records[-1]["source"] == "f4.txt"

    def test_truncation(self, tmp_path: Path, monkeypatch):
        """超出 MAX_HISTORY 截断"""
        max_n = 10
        def fake_path():
            return str(tmp_path / "history.json")
        monkeypatch.setattr("src.core.history._get_path", fake_path)
        monkeypatch.setattr("src.core.history.MAX_HISTORY", max_n)

        for i in range(15):
            append_history("move_in", source=f"f{i}.txt")
        records = load_history()
        assert len(records) == max_n

    def test_append_invalid_data(self, tmp_path: Path, monkeypatch):
        """A failed append preserves the damaged history."""
        def fake_path():
            return str(tmp_path / "history.json")
        monkeypatch.setattr("src.core.history._get_path", fake_path)

        # 写入非法 JSON
        (tmp_path / "history.json").write_text("not json", encoding="utf-8")
        assert not append_history("move_in", source="a.txt")
        assert (tmp_path / "history.json").read_text(encoding="utf-8") == "not json"
        with pytest.raises(json.JSONDecodeError):
            load_history()
