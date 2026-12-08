"""
DesktopFoldBox - 主入口

桌面折叠收纳盒系统。
每个盒子是独立顶层窗口，不拦截桌面鼠标事件。
"""

import sys
import os
import time

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# 确保配置和数据目录存在（首次启动或绿色版解压后）
os.makedirs(os.path.join(PROJECT_ROOT, "config"), exist_ok=True)
os.makedirs(os.path.join(PROJECT_ROOT, "data"), exist_ok=True)

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox
from src.core.box_model import load_app_settings
from src.core.config_migration import check_and_migrate
from src.ui.style_helper import StyleHelper
from src.ui.desktop_layer import DesktopManager
from src.utils.logger import setup_logging
from src.version import __version__

logger = setup_logging(__name__)


def main():
    t_start = time.perf_counter()
    logger.info("=" * 40)
    logger.info(f"DesktopFoldBox v{__version__} 启动")
    logger.info(f"项目路径: {PROJECT_ROOT}")

    # ---- 程序保护检查（QApplication 创建前执行） ----
    from src.core.protection import single_instance_check, integrity_check

    if not single_instance_check():
        sys.exit(0)

    if not integrity_check(PROJECT_ROOT):
        sys.exit(0)
    t_protection = time.perf_counter()
    # -------------------------------------------------

    app = QApplication(sys.argv)
    app.setApplicationName("DesktopFoldBox")
    app.setOrganizationName("DesktopFoldBox")

    # 设置应用图标
    icon_path = os.path.join(PROJECT_ROOT, "icon.png")
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    from src.core.config_bundle import RestoreFailed, apply_pending_restore
    from src.core.theme_manager import _load_json_themes

    try:
        if apply_pending_restore():
            _load_json_themes()
    except RestoreFailed as error:
        logger.exception("Configuration restore failed")
        QMessageBox.warning(None, "配置恢复失败", f"原配置将继续使用。\n{error}")

    # V1.6 配置迁移：备份 → 版本升级 → 字段补全
    try:
        migrate_result = check_and_migrate()
    except (OSError, ValueError) as error:
        logger.exception("配置迁移失败，停止启动")
        QMessageBox.critical(
            None, "配置迁移失败",
            "配置未完成迁移，应用将停止启动，以免继续改写异常配置。\n"
            "原文件和已有备份已保留；请检查配置目录中的原件与备份后重试。\n\n"
            f"详情：{error}",
        )
        sys.exit(1)
    is_first_run = migrate_result["is_first_run"]
    migrated_settings = migrate_result["settings"]
    t_migrate = time.perf_counter()

    # 加载主题设置（优先于 style.qss）
    settings = migrated_settings
    StyleHelper.set_theme(
        theme_name=settings.get("theme_name", "light_glass"),
        accent_color=settings.get("accent_color", "#4A90D9"),
        corner_radius=settings.get("corner_radius", 12),
        shadow_enabled=settings.get("shadow_enabled", True),
        compact_mode=settings.get("compact_mode", False),
    )

    # 加载备用样式
    qss_path = os.path.join(PROJECT_ROOT, "src", "ui", "style.qss")
    if os.path.isfile(qss_path):
        with open(qss_path, "r", encoding="utf-8") as f:
            app.setStyleSheet(app.styleSheet() + f.read())
    t_theme = time.perf_counter()

    # 启动管理器（创建盒子 + 托盘）
    manager = DesktopManager(migrated_settings=migrated_settings,
                              is_first_run=is_first_run)
    from src.ui.app_shutdown import shutdown_workers

    app.aboutToQuit.connect(lambda: shutdown_workers(manager))
    app.aboutToQuit.connect(manager.flush_layout)
    app.commitDataRequest.connect(lambda _session: manager.flush_layout())
    t_manager = time.perf_counter()

    logger.info(
        "启动耗时基线 protection=%.1fms migrate=%.1fms theme=%.1fms manager=%.1fms total=%.1fms",
        (t_protection - t_start) * 1000,
        (t_migrate - t_protection) * 1000,
        (t_theme - t_migrate) * 1000,
        (t_manager - t_theme) * 1000,
        (t_manager - t_start) * 1000,
    )
    logger.info(f"DesktopFoldBox v{__version__} 运行中...")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
