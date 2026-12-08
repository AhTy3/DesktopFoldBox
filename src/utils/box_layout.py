"""
BoxLayout — 盒子几何布局工具函数

从 DesktopManager 提取的纯函数，零 UI 依赖。
"""

import logging

from PySide6.QtCore import QRect

logger = logging.getLogger(__name__)


def arrange_grid(boxes, screen_geometry, start_x=120, start_y=100, gap=16,
                 default_w=360, default_h=240):
    """在 availableGeometry 内按网格排布盒子列表"""
    if not boxes:
        return

    avail_w = screen_geometry.width() - start_x - gap
    if avail_w <= 0:
        avail_w = 800
    cols = max(1, (avail_w + gap) // (default_w + gap))
    cur_x, cur_y = start_x, start_y
    col_idx = 0
    max_h_in_row = 0

    for box in boxes:
        if col_idx >= cols:
            cur_x = start_x
            cur_y += max_h_in_row + gap
            col_idx = 0
            max_h_in_row = 0
        bw = max(box.width(), default_w)
        bh = max(box.height(), default_h)
        if hasattr(box, "move_screen"):
            box.move_screen(cur_x, cur_y)
        else:
            box.move(cur_x, cur_y)
        box.config.position.x = cur_x
        box.config.position.y = cur_y
        max_h_in_row = max(max_h_in_row, bh)
        cur_x += bw + gap
        col_idx += 1


def clamp_boxes(boxes, screen_geometry, margin=40,
                min_box_width=160, min_box_height=100,
                default_reset_width=360, default_reset_height=240):
    """将屏幕外的盒子拉回屏幕，并修正过小/过大的尺寸"""
    for box in boxes:
        if not box.config.visible:
            continue
        if getattr(box, '_display_mode', 'box') == 'drawer':
            if hasattr(box, '_snap_to_edge'):
                box._snap_to_edge()
            elif getattr(box, '_drawer_helper', None):
                box._drawer_helper.snap_to_edge()
            if hasattr(box, "apply_state"):
                box.apply_state()
            continue
        x, y = box.x(), box.y()
        bw, bh = box.width(), box.height()
        clamped = False
        if x > screen_geometry.right() - margin or x + bw < margin:
            x = max(screen_geometry.x() + margin,
                    min(x, screen_geometry.right() - bw - margin))
            clamped = True
        if y > screen_geometry.bottom() - margin or y + bh < margin:
            y = max(screen_geometry.y() + margin,
                    min(y, screen_geometry.bottom() - bh - margin))
            clamped = True
        if clamped:
            if hasattr(box, "move_screen"):
                box.move_screen(x, y)
            else:
                box.move(x, y)
            box.config.position.x = x
            box.config.position.y = y

        # FIX-LOCK（GPT‑6.2 SOL）：保护收起表面与持久化展开尺寸的分离。
        # 普通模型不得改写，除非有明确需求、已复现缺陷或兼容性依据，且复核对应回归。
        if getattr(box, "_collapsed", False) or getattr(box, "_view_state", "") == "capsule":
            continue

        # 尺寸钳位：过小恢复默认，过大缩回屏幕
        max_w = screen_geometry.width() - margin * 2
        max_h = screen_geometry.height() - margin * 2
        new_w, new_h = bw, bh
        if bw < min_box_width or bh < min_box_height:
            new_w = max(bw, default_reset_width)
            new_h = max(bh, default_reset_height)
        if bw > max_w or bh > max_h:
            new_w = min(bw, max_w)
            new_h = min(bh, max_h)
        if (new_w, new_h) != (bw, bh):
            box.resize(new_w, new_h)
            if hasattr(box.config, 'size'):
                box.config.size.width = new_w
                box.config.size.height = new_h


def detect_overlap(boxes, threshold: float = 0.3) -> bool:
    """检测可见非抽屉盒子之间是否有显著重叠（交集/最小面积 > threshold）"""
    vis = [b for b in boxes if b.config.visible
           and getattr(b, '_display_mode', 'box') != 'drawer'
           and not b._locked]
    for i, a in enumerate(vis):
        ra = QRect(a.x(), a.y(), a.width(), a.height())
        for b in vis[i + 1:]:
            rb = QRect(b.x(), b.y(), b.width(), b.height())
            inter = ra.intersected(rb)
            if inter.isValid():
                min_area = min(ra.width() * ra.height(), rb.width() * rb.height())
                if min_area > 0 and (inter.width() * inter.height()) / min_area > threshold:
                    logger.info(f"检测到重叠: {a.config.name} 与 {b.config.name}")
                    return True
    return False


def compute_subgrid_name_height(line_spacing: int, lines: int) -> int:
    """根据真实字体行距和行数计算文件名轨道高度（Subgrid 行对齐）。"""
    lines = max(1, int(lines))
    return max(16, max(1, int(line_spacing)) * lines + 4)


def compute_cell_height(icon_size: int, name_height: int) -> int:
    """单元总高：图标 + 边距/间距/选中框预留 + 文件名轨道高度。"""
    return max(1, int(icon_size)) + 20 + max(16, int(name_height))


def compute_intrinsic_grid(avail_width: int, min_cell_w: int, cell_h: int,
                           spacing: int = 6) -> tuple[int, int, int]:
    """内在网格反算：由可用宽度与最小安全列宽推导列数，并将剩余宽度 1fr 均分给各列。"""
    min_cell_w = max(1, int(min_cell_w))
    cell_h = max(1, int(cell_h))
    spacing = max(0, int(spacing))
    if avail_width < min_cell_w + spacing * 2:
        return 1, min_cell_w, cell_h
    columns = max(1, (avail_width - spacing) // (min_cell_w + spacing))
    cell_w = max(min_cell_w, (avail_width - (columns + 1) * spacing) // columns)
    return columns, cell_w, cell_h
