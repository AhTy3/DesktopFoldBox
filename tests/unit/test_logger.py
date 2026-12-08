from __future__ import annotations

import logging
from pathlib import Path

from src.utils import logger as logger_module


def _reset_logging() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, logger_module._HANDLER_ATTR, False):
            root.removeHandler(handler)
            handler.close()
    for attr in (logger_module._CONFIGURED_ATTR, logger_module._RUN_ID_ATTR):
        if hasattr(root, attr):
            delattr(root, attr)


def test_setup_logging_is_idempotent_and_adds_run_id(tmp_path, monkeypatch):
    _reset_logging()
    monkeypatch.setattr(logger_module, "PROJECT_ROOT", str(tmp_path))

    first = logger_module.setup_logging("test.first")
    second = logger_module.setup_logging("test.second")

    root = logging.getLogger()
    assert first is logging.getLogger("test.first")
    assert second is logging.getLogger("test.second")
    managed_handlers = [
        handler
        for handler in root.handlers
        if getattr(handler, logger_module._HANDLER_ATTR, False)
    ]
    assert len(managed_handlers) == 2
    assert len({handler.filters[0].run_id for handler in managed_handlers}) == 1

    first.info("diagnostic message")
    for handler in root.handlers:
        handler.flush()
    content = (tmp_path / "logs" / "app.log").read_text(encoding="utf-8")
    assert "[run=" in content
    assert "diagnostic message" in content
    _reset_logging()


def test_rotating_handler_is_used(tmp_path, monkeypatch):
    _reset_logging()
    monkeypatch.setattr(logger_module, "PROJECT_ROOT", str(tmp_path))
    logger_module._MAX_BYTES = 100
    logger_module._BACKUP_COUNT = 1

    log = logger_module.setup_logging("test.rotate")
    for _ in range(20):
        log.info("x" * 30)
    for handler in logging.getLogger().handlers:
        handler.flush()

    assert (tmp_path / "logs" / "app.log").exists()
    assert (tmp_path / "logs" / "app.log.1").exists()
    _reset_logging()
    logger_module._MAX_BYTES = 5 * 1024 * 1024
    logger_module._BACKUP_COUNT = 3


def test_log_summary_supports_legacy_and_run_records(tmp_path):
    from scripts.summarize_logs import summarize

    path = Path(tmp_path) / "app.log"
    path.write_text(
        "2026-07-25 10:00:00 [INFO] [run=abc12345] __main__: DesktopFoldBox v1.1.2 启动\n"
        "2026-07-25 10:00:01 [WARNING] [run=abc12345] x: warning\n"
        "2026-07-25 10:00:02 [ERROR] old: legacy error\n"
        "2026-07-25 10:00:03 [INFO] [run=abc12345] x: app quit requested\n",
        encoding="utf-8",
    )
    result = summarize(path)
    assert result["runs"] == {"abc12345": 3, "legacy": 1}
    assert result["levels"] == {"INFO": 2, "WARNING": 1, "ERROR": 1}
    assert result["malformed"] == 0
    assert result["last_start"] == "2026-07-25 10:00:00"
    assert result["last_exit"] == "2026-07-25 10:00:03"