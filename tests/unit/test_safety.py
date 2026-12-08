"""
测试 core/safety.py — 路径安全保护
"""

import os
from pathlib import Path

import pytest

from src.core.safety import generate_safe_path, is_safe_path


class TestGenerateSafePath:
    def test_normal_path(self, tmp_path: Path):
        """目标不存在时不加编号"""
        result = generate_safe_path(str(tmp_path), "test.txt")
        assert result == str(tmp_path / "test.txt")

    def test_duplicate_adds_number(self, tmp_path: Path):
        """存在同名文件时添加 _n 编号"""
        (tmp_path / "file.txt").write_text("original", encoding="utf-8")
        result = generate_safe_path(str(tmp_path), "file.txt")
        assert result == str(tmp_path / "file_1.txt")

    def test_multiple_duplicates(self, tmp_path: Path):
        """连续创建多个副本递增编号"""
        (tmp_path / "doc.txt").write_text("v1", encoding="utf-8")
        (tmp_path / "doc_1.txt").write_text("v2", encoding="utf-8")
        result = generate_safe_path(str(tmp_path), "doc.txt")
        assert result == str(tmp_path / "doc_2.txt")

    def test_path_with_spaces(self, tmp_path: Path):
        """带空格的路径正常处理"""
        (tmp_path / "my file.txt").write_text("hello", encoding="utf-8")
        result = generate_safe_path(str(tmp_path), "my file.txt")
        assert result == str(tmp_path / "my file_1.txt")

    def test_no_extension_file(self, tmp_path: Path):
        """无扩展名的文件"""
        (tmp_path / "README").write_text("hello", encoding="utf-8")
        result = generate_safe_path(str(tmp_path), "README")
        assert result == str(tmp_path / "README_1")


class TestIsSafePath:
    def test_safe_path(self, tmp_path: Path):
        """普通路径是安全的"""
        drive = Path(tmp_path.anchor or "D:\\")
        assert is_safe_path(str(drive / "DesktopFoldBoxSafeTest")) is True

    def test_windows_dir(self):
        """C:\\Windows 应被拦截（在黑名单中）"""
        if os.name == "nt":
            assert is_safe_path("c:\\windows\\System32") is False

    def test_similar_directory_name_is_not_blocked(self):
        """目录名仅与系统目录同前缀时不应被误伤。"""
        if os.name == "nt":
            assert is_safe_path("C:\\WindowsBackup") is True

    def test_home_root_is_protected_but_user_subdirectories_are_allowed(self):
        home = os.path.expanduser("~")
        assert is_safe_path(home) is False
        assert is_safe_path(os.path.join(home, "DesktopFoldBoxSafeTest")) is True
