"""
日志工具
"""

import os
import sys
import logging
import uuid
from logging.handlers import RotatingFileHandler

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

_CONFIGURED_ATTR = "_desktop_fold_box_logging_configured"
_RUN_ID_ATTR = "_desktop_fold_box_run_id"
_MAX_BYTES = 5 * 1024 * 1024
_BACKUP_COUNT = 3
_HANDLER_ATTR = "_desktop_fold_box_handler"


class RunContextFilter(logging.Filter):
    """Add a stable identifier so records can be grouped by process run."""

    def __init__(self, run_id: str):
        super().__init__()
        self.run_id = run_id

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = self.run_id
        return True


def setup_logging(name: str = None) -> logging.Logger:
    """配置日志系统，返回 logger"""
    log_dir = os.path.join(PROJECT_ROOT, "logs")
    os.makedirs(log_dir, exist_ok=True)

    log_file = os.path.join(log_dir, "app.log")

    root_logger = logging.getLogger()
    if not getattr(root_logger, _CONFIGURED_ATTR, False):
        run_id = uuid.uuid4().hex[:8]
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] [run=%(run_id)s] "
            "%(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=_MAX_BYTES,
            backupCount=_BACKUP_COUNT,
            encoding="utf-8",
        )
        console_handler = logging.StreamHandler(sys.stdout)
        context_filter = RunContextFilter(run_id)
        for handler in (file_handler, console_handler):
            handler.setFormatter(formatter)
            handler.addFilter(context_filter)
            setattr(handler, _HANDLER_ATTR, True)
        root_logger.setLevel(logging.INFO)
        root_logger.addHandler(file_handler)
        root_logger.addHandler(console_handler)
        setattr(root_logger, _CONFIGURED_ATTR, True)
        setattr(root_logger, _RUN_ID_ATTR, run_id)

    return logging.getLogger(name or __name__)
