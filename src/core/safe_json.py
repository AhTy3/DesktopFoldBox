"""
safe_json — atomic json read/write (temp file + rename).
Ponytail: load_json + save_json 双函数，删除 SafeJSONLoader 类。
"""
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def load_json(path: str | Path, default: Any = None) -> Any:
    """读取 JSON；仅文件缺失时返回默认值，已存在文件出错时向调用方报告。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError as e:
        logger.warning(f"load_json failed {path}: {e}")
        return default if default is not None else {}
    except (json.JSONDecodeError, OSError) as e:
        logger.error(f"load_json failed {path}: {e}")
        raise


def save_json(path: str | Path, data: Any) -> bool:
    """原子写入（tmp + rename），异常吞没返回 bool"""
    temp_path = None
    temp_fd = None
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        temp_fd, temp_path = tempfile.mkstemp(
            prefix=f".{p.name}.", suffix=".tmp", dir=p.parent
        )
        with os.fdopen(temp_fd, "w", encoding="utf-8") as f:
            temp_fd = None
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(temp_path, p)
        temp_path = None
        return True
    except OSError as e:
        logger.error(f"save_json failed {path}: {e}")
        return False
    finally:
        if temp_fd is not None:
            try:
                os.close(temp_fd)
            except OSError:
                pass
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError as e:
                logger.warning("save_json temp cleanup failed %s: %s", temp_path, e)
