"""Refresh box surfaces while preserving their collapsed state."""


class DesktopViewStateMixin:
    def _refresh_box_view_state(self, box):
        """刷新盒子的显示状态，并始终尊重折叠状态。"""
        display_mode = getattr(box, "_display_mode", "box")
        if display_mode == "drawer":
            if hasattr(box, "_drawer_tab") and box._drawer_tab:
                box._drawer_tab.show()
            if hasattr(box, "_snap_to_edge"):
                box._snap_to_edge()
            elif getattr(box, "_drawer_helper", None):
                box._drawer_helper.snap_to_edge()

        collapsed_surface = (
            getattr(box, "_collapsed", False)
            or getattr(box, "_view_state", "panel") == "capsule"
            or (
                display_mode == "drawer"
                and getattr(box, "_st_drawer", "collapsed") == "collapsed"
            )
        )
        # 展开态由用户尺寸控制；这里只校准已经折叠的表面。
        if collapsed_surface:
            if hasattr(box, "apply_state"):
                box.apply_state()
            elif hasattr(box, "_apply_view_state"):
                box._apply_view_state()
