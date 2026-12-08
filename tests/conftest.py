"""
pytest 共享 fixtures
"""

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Generator

import pytest

from src.core.box_model import BoxesConfig, BoxConfig, BoxPosition, BoxSize
from src.core.theme_manager import ThemeConfig


@pytest.fixture
def tmp_path() -> Generator[Path, None, None]:
    """安全的临时目录，自动清理"""
    old_cwd = os.getcwd()
    path = Path(tempfile.mkdtemp())
    os.chdir(path)
    yield path
    os.chdir(old_cwd)
    shutil.rmtree(path, ignore_errors=True)


@pytest.fixture
def json_file(tmp_path: Path) -> Path:
    """临时 JSON 文件路径"""
    return tmp_path / "test.json"


@pytest.fixture
def sample_boxes_config() -> BoxesConfig:
    """标准测试配置：2 个盒子"""
    return BoxesConfig(
        root_dir="D:\\桌面折叠盒",
        boxes=[
            BoxConfig(id="work", name="工作材料",
                      position=BoxPosition(100, 100),
                      size=BoxSize(280, 360),
                      color="#4A90D9"),
            BoxConfig(id="tools", name="常用工具",
                      position=BoxPosition(420, 100),
                      size=BoxSize(280, 360),
                      collapsed=False, color="#EB2F96"),
        ],
        schema_version=6,
    )


@pytest.fixture
def sample_settings() -> dict:
    """标准设置数据"""
    return {
        "root_dir": "D:\\桌面折叠盒",
        "icon_size": 48,
        "theme_name": "light_glass",
        "z_order_mode": "smart",
        "config_version": 6,
    }


@pytest.fixture
def sample_data_dir(tmp_path: Path) -> Path:
    """带预设目录结构的临时 data 目录"""
    d = tmp_path / "data"
    d.mkdir()
    (d / "subdir").mkdir()
    (d / "test.txt").write_text("hello", encoding="utf-8")
    return d
