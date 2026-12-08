"""
BoxArrangeManager — 盒子布局排布与预设管理

从 DesktopManager 提取的自动排布和布局预设逻辑。
"""

import logging

from PySide6.QtWidgets import QApplication

logger = logging.getLogger(__name__)


class BoxArrangeManager:
    """盒子布局排布与预设管理"""

    def __init__(self, manager):
        self._mgr = manager
        self.PRESETS = getattr(manager, 'PRESETS', None)

    # ---- 自动排布 ----

    def auto_arrange_boxes(self, layout_type="grid", force_all=False):
        """自动排布盒子"""
        mgr = self._mgr
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()

        if layout_type == "grid":
            # 只排布非 drawer 模式的可见盒子
            arrange_boxes = [
                box for box in mgr.boxes
                if box.isVisible()
                and getattr(box, '_display_mode', 'box') != 'drawer'
                and (force_all or not box._locked)
            ]

            if not arrange_boxes:
                return

            # 计算网格排列
            start_x = 120  # 避免覆盖桌面左侧图标
            gap = 16
            avail_w = geo.width() - start_x - gap
            if avail_w <= 0:
                return
            # 取第一个盒子宽度作为列宽参考
            ref_w = arrange_boxes[0].width()
            cols = max(1, (avail_w + gap) // (ref_w + gap))
            cur_x, cur_y = start_x, gap
            col_idx = 0
            max_h_in_row = 0

            for box in arrange_boxes:
                bw = box.width()
                bh = box.height()
                if col_idx >= cols:
                    cur_x = start_x
                    cur_y += max_h_in_row + gap
                    col_idx = 0
                    max_h_in_row = 0
                if hasattr(box, "move_screen"):
                    box.move_screen(cur_x, cur_y)
                else:
                    box.move(cur_x, cur_y)
                box.config.position.x = cur_x
                box.config.position.y = cur_y
                max_h_in_row = max(max_h_in_row, bh)
                cur_x += bw + gap
                col_idx += 1
        elif layout_type in ("left", "right", "bottom"):
            # drawer 排布：将所有 drawer 盒子按 edge 吸附
            for box in mgr.boxes:
                if getattr(box, '_display_mode', 'box') != 'drawer':
                    continue
                if layout_type == "left" and box._edge != "left":
                    continue
                if layout_type == "right" and box._edge != "right":
                    continue
                if layout_type == "bottom" and box._edge != "bottom":
                    continue
                box._drawer_helper.snap_to_edge()
                box.apply_state()
        elif layout_type == "default":
            # 恢复布局：使用当前 boxes.json 中记录的 position。
            from src.core.box_model import load_boxes_config
            default_cfg = load_boxes_config()
            for box in mgr.boxes:
                for def_box in default_cfg.boxes:
                    if box.config.id == def_box.id:
                        if hasattr(box, "move_screen"):
                            box.move_screen(def_box.position.x, def_box.position.y)
                        else:
                            box.move(def_box.position.x, def_box.position.y)
                        box.config.position.x = def_box.position.x
                        box.config.position.y = def_box.position.y
                        break

        mgr.request_save()

    # ---- 布局预设 ----

    def apply_layout_preset(self, preset_name: str):
        """应用布局预设（仅调整 visible/position，不移动文件）"""
        mgr = self._mgr
        if not self.PRESETS or preset_name not in self.PRESETS:
            return
        preset = self.PRESETS[preset_name]

        # 先隐藏所有盒子
        visible_in_preset = set(preset["boxes"].keys())

        for box_cfg in mgr.boxes_config.boxes:
            if box_cfg.name in visible_in_preset:  # 按 name 匹配
                box_cfg.visible = True
                box_info = preset["boxes"][box_cfg.name]
                if "position" in box_info:
                    box_cfg.position.x, box_cfg.position.y = box_info["position"]
            else:
                box_cfg.visible = False

        mgr.request_save()

        # 重新创建/隐藏盒子
        for box in mgr.boxes:
            if box.config.visible:
                box.show()
            else:
                box.hide()

        logger.info(f"布局预设 [{preset['label']}] 已应用")
