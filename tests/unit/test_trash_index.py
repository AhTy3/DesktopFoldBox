"""
测试 core/trash_index.py — 废纸篓索引管理
"""

from pathlib import Path

import pytest

from src.core.trash_index import save_index, append_record, remove_record


class TestTrashIndex:
    def test_append_and_read(self, tmp_path: Path):
        """添加记录后索引文件存在"""
        append_record(root_dir=str(tmp_path), original_path="a.txt",
                      trash_path=str(tmp_path / ".trash" / "a.txt"),
                      original_box="work")
        index_file = tmp_path / ".trash" / "trash_index.json"
        assert index_file.exists()

    def test_remove_record(self, tmp_path: Path):
        """删除记录后索引减少"""
        append_record(root_dir=str(tmp_path), original_path="a.txt",
                      trash_path=str(tmp_path / ".trash" / "a.txt"),
                      original_box="work")
        append_record(root_dir=str(tmp_path), original_path="b.txt",
                      trash_path=str(tmp_path / ".trash" / "b.txt"),
                      original_box="work")

        remove_record(root_dir=str(tmp_path),
                      trash_path=str(tmp_path / ".trash" / "a.txt"))

        import json
        index = json.loads((tmp_path / ".trash" / "trash_index.json").read_text(encoding="utf-8"))
        assert len(index) == 1
        assert index[0]["original_path"] == "b.txt"

    def test_save_index_empty(self, tmp_path: Path):
        """保存空列表"""
        save_index(str(tmp_path), [])
        import json
        index = json.loads((tmp_path / ".trash" / "trash_index.json").read_text(encoding="utf-8"))
        assert index == []
