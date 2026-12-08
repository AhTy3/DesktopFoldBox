"""
ConfigService — 配置管理服务

封装 box_model 的配置读写 + 防抖保存逻辑，
集中管理 ConfigService 避免 DesktopManager 直接操作 core 层。
"""

import logging
from typing import Optional, Callable

from PySide6.QtCore import QTimer

from src.core.box_model import (
    load_boxes_config,
    save_boxes_config,
    load_app_settings,
    save_app_settings,
    ensure_box_directories,
    BoxesConfig,
)

logger = logging.getLogger(__name__)

DEBOUNCE_MS = 800


class ConfigService:
    """配置服务 — 加载/保存/防抖"""

    def __init__(self, parent, on_save: Optional[Callable] = None):
        self._parent = parent
        self._on_save = on_save
        self.boxes_config: Optional[BoxesConfig] = None
        self.app_settings: dict = {}

        # 防抖定时器（无 parent，ConfigService 管理生命周期）
        self._save_timer = QTimer()
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._do_save)

    # ---- 加载 ----

    def load_all(self) -> tuple[BoxesConfig, dict]:
        """加载全部配置"""
        self.boxes_config = load_boxes_config()
        self.app_settings = load_app_settings()
        ensure_box_directories(self.boxes_config)
        return self.boxes_config, self.app_settings

    def load_settings(self) -> dict:
        self.app_settings = load_app_settings()
        return self.app_settings

    def load_boxes(self) -> BoxesConfig:
        self.boxes_config = load_boxes_config()
        ensure_box_directories(self.boxes_config)
        return self.boxes_config

    # ---- 防抖保存 ----

    def request_save(self):
        """防抖保存请求（DEBOUNCE_MS 内重复调用只触发一次）"""
        self._save_timer.start(DEBOUNCE_MS)

    def save_immediate(self):
        """立即保存（取消防抖）"""
        self._save_timer.stop()
        return self._do_save()

    def _do_save(self):
        failures = []
        if self.boxes_config:
            if not save_boxes_config(self.boxes_config):
                failures.append("盒子布局")
        if self.app_settings:
            if not save_app_settings(self.app_settings):
                failures.append("全局设置")
        if failures:
            message = f"{', '.join(failures)}保存失败，原配置文件已保留"
            logger.error(message)
            feedback = getattr(self._parent, "_show_status_feedback", None)
            if feedback:
                feedback(message, "error")
            return False
        if self._on_save:
            self._on_save()
        logger.debug("配置已保存")
        return True

    # ---- 快捷更新 ----

    def update_box_position(self, box_id: str, x: int, y: int):
        if not self.boxes_config:
            return
        for cfg in self.boxes_config.boxes:
            if cfg.id == box_id:
                cfg.position.x = x
                cfg.position.y = y
                break

    def update_box_collapsed(self, box_id: str, collapsed: bool):
        if not self.boxes_config:
            return
        for cfg in self.boxes_config.boxes:
            if cfg.id == box_id:
                cfg.collapsed = collapsed
                break

    def update_setting(self, key: str, value):
        if self.app_settings is not None:
            self.app_settings[key] = value
