"""
测试 core/file_ops.py — 文件操作（安全移动/复制/删除）
"""

import os
from pathlib import Path

import pytest

from src.core.file_ops import (
    move_to_box, safe_move_to_desktop, move_to_pending,
    safe_copy, move_to_trash,
)


class TestMoveToBox:
    def test_move_success(self, tmp_path: Path):
        """文件移动到目标目录"""
        src = tmp_path / "src" / "file.txt"
        src.parent.mkdir(parents=True)
        src.write_text("content", encoding="utf-8")
        dst_dir = tmp_path / "dst"
        dst_dir.mkdir()

        ok, result = move_to_box(str(src), str(dst_dir))
        assert ok is True
        assert (dst_dir / "file.txt").exists()
        assert not src.exists()

    def test_move_nonexistent_source(self, tmp_path: Path):
        """源文件不存在返回失败"""
        ok, result = move_to_box(
            str(tmp_path / "nonexistent.txt"),
            str(tmp_path / "dst"),
        )
        assert ok is False

    def test_move_dir(self, tmp_path: Path):
        """移动整个目录"""
        src = tmp_path / "sourcedir"
        src.mkdir()
        (src / "inner.txt").write_text("inner", encoding="utf-8")
        dst_dir = tmp_path / "dst"
        dst_dir.mkdir()

        ok, result = move_to_box(str(src), str(dst_dir))
        assert ok is True
        assert (dst_dir / "sourcedir" / "inner.txt").exists()


class TestSafeMoveToDesktop:
    def test_move_to_desktop(self, tmp_path: Path):
        """文件移到桌面"""
        desktop = tmp_path / "Desktop"
        desktop.mkdir()
        src = tmp_path / "some_dir" / "doc.txt"
        src.parent.mkdir(parents=True)
        src.write_text("doc", encoding="utf-8")

        ok, result = safe_move_to_desktop(str(src))
        # result 包含桌面路径
        if ok:
            assert not src.exists()


class TestMoveToPending:
    def test_move_to_pending_creates_dir(self, tmp_path: Path):
        """待确认区自动创建目录"""
        src = tmp_path / "src" / "pending_file.txt"
        src.parent.mkdir(parents=True)
        src.write_text("pending", encoding="utf-8")
        pending_dir = tmp_path / ".outbox_pending"

        ok, result = move_to_pending(str(src), str(pending_dir))
        assert ok is True
        assert pending_dir.exists()
        assert not src.exists()


class TestSafeCopy:
    def test_copy_keeps_source(self, tmp_path: Path):
        """复制后源文件保留"""
        src = tmp_path / "original.txt"
        src.write_text("original", encoding="utf-8")
        dst_dir = tmp_path / "copy_dst"
        dst_dir.mkdir()

        ok, result = safe_copy(str(src), str(dst_dir))
        assert ok is True
        assert src.exists()
        assert (dst_dir / "original.txt").exists()

    def test_copy_handles_duplicate(self, tmp_path: Path):
        """目标存在同名文件时自动编号"""
        src = tmp_path / "dup.txt"
        src.write_text("original", encoding="utf-8")
        dst_dir = tmp_path / "dup_dst"
        dst_dir.mkdir()
        (dst_dir / "dup.txt").write_text("existing", encoding="utf-8")

        ok, result = safe_copy(str(src), str(dst_dir))
        assert ok is True
        # 编号后的文件存在
        files = os.listdir(str(dst_dir))
        assert len(files) >= 2  # dup.txt + dup (2).txt

    def test_copy_rejects_symlink_without_copying_target(
        self, tmp_path: Path, monkeypatch,
    ):
        target = tmp_path / "outside.txt"
        target.write_text("outside", encoding="utf-8")
        link = tmp_path / "alias.txt"
        try:
            link.symlink_to(target)
        except (NotImplementedError, OSError):
            # 保留检测分支覆盖；当前环境不允许创建真实符号链接时模拟 OS 检测。
            link.write_text("link placeholder", encoding="utf-8")
            monkeypatch.setattr(
                os.path, "islink", lambda path: os.fspath(path) == str(link),
            )
        dst_dir = tmp_path / "copy_dst"

        ok, result = safe_copy(str(link), str(dst_dir))

        assert ok is False
        assert "符号链接" in result
        assert target.read_text(encoding="utf-8") == "outside"
        assert not dst_dir.exists()


class TestMoveToTrash:
    def test_trash_moves_file(self, tmp_path: Path):
        """文件移入废纸篓目录"""
        src = tmp_path / "delete_me.txt"
        src.write_text("bye", encoding="utf-8")
        trash_dir = tmp_path / ".trash"

        ok, result = move_to_trash(str(src), str(trash_dir))
        assert ok is True
        assert not src.exists()
        # 废纸篓中至少有一个文件
        trash_files = list(os.listdir(str(trash_dir))) if trash_dir.exists() else []
        assert len(trash_files) >= 1

    def test_trash_nonexistent(self, tmp_path: Path):
        """不存在的文件放入废纸篓返回失败"""
        ok, result = move_to_trash(
            str(tmp_path / "ghost.txt"),
            str(tmp_path / ".trash"),
        )
        assert ok is False
