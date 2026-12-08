import logging
from PySide6.QtWidgets import QApplication

logger = logging.getLogger(__name__)


def shutdown_workers(mgr):
    if getattr(mgr, "_workers_stopped", False):
        return
    mgr._workers_stopped = True

    from src.services.scan_scheduler import shutdown_scan_pool
    from src.ui.thumbnail_cache import shutdown_thumbnail_cache

    scanner = getattr(mgr, "_scanner", None)
    if scanner is not None:
        scanner.stop()
    search = getattr(mgr, "_search_dialog", None)
    if search is not None:
        search.shutdown()
    shutdown_scan_pool()
    shutdown_thumbnail_cache()


def quit_app(mgr):
    """统一退出 — 保存状态、停止定时器、隐藏托盘、退出程序"""
    if getattr(mgr, "_quit_started", False):
        logger.warning("quit: 忽略重复退出请求")
        return
    mgr._quit_started = True
    shutdown_workers(mgr)
    stage = "开始"
    logger.info("=" * 40)
    logger.info("用户请求退出程序")

    try:
        # 1. 保存所有盒子位置/大小/状态
        stage = "保存盒子状态"
        saved_count = 0
        for box in mgr.boxes:
            if hasattr(box.config, 'size') and hasattr(box, 'width') and hasattr(box, 'height'):
                expanded_width, expanded_height = getattr(
                    box, '_saved_expanded_size', (box.width(), box.height())
                )
                box.config.size.width = expanded_width
                box.config.size.height = expanded_height
            saved_count += 1
        if mgr.save_state():
            logger.info(f"quit: saved {saved_count} boxes")
        else:
            logger.error("quit: 盒子配置保存失败，原配置文件已保留")

        # 2. 停止所有 QTimer
        stage = "停止定时器"
        timers_stopped = 0
        for timer_name in ('_save_timer', '_smart_temp_timer', '_startup_timer'):
            t = getattr(mgr, timer_name, None)
            if t and t.isActive():
                t.stop()
                timers_stopped += 1
        logger.info(f"quit: stopped {timers_stopped} timers")

        # 3. 隐藏所有 FoldBox
        stage = "隐藏盒子"
        for box in mgr.boxes:
            try:
                box.hide()
            except Exception as e:
                logger.warning("quit: hide box failed: %s", e)
        logger.info(f"quit: hidden {len(mgr.boxes)} boxes")

        # 4. 隐藏托盘
        stage = "隐藏托盘"
        if mgr._tray_manager.tray_icon:
            try:
                mgr._tray_manager.tray_icon.hide()
                logger.info("quit: tray hidden")
            except Exception as e:
                logger.warning(f"quit: tray hide failed: {e}")

        # 5. 退出
        stage = "请求应用退出"
        logger.info("quit: app quit requested")
        QApplication.instance().quit()
    except Exception:
        logger.exception("quit: 退出流程失败 stage=%s", stage)
        raise
    finally:
        logger.info("quit: 流程结束 stage=%s", stage)
