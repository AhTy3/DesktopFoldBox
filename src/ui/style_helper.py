"""
StyleHelper — 集中管理 UI 样式的静态工具类
替代所有硬编码颜色字面量
"""

import re
from PySide6.QtWidgets import QApplication
from src.core.theme_manager import ThemeConfig, get_theme


_RGBA_REGEX = re.compile(
    r'rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*[,/]\s*[\d.%]+\s*)?\)'
)


from src.ui.setup_wizard_style import setup_wizard_custom_btn_style, setup_wizard_style


class StyleHelper:
    _theme: ThemeConfig = get_theme("light_glass")

    @classmethod
    def set_theme(cls, theme_name: str, accent_color: str = None,
                  corner_radius: int = None, shadow_enabled: bool = True,
                  compact_mode: bool = False):
        """设置当前主题（在设置保存后调用，即时刷新 QSS）"""
        from src.core.theme_manager import apply_theme
        base = get_theme(theme_name)
        cls._theme = apply_theme(base, accent_color, corner_radius)
        cls._accent_color = accent_color or '#4A90D9'
        cls._corner_radius = corner_radius or 12
        cls._shadow_enabled = shadow_enabled
        cls._compact_mode = compact_mode
        # 全局 QSS 刷新
        qss = cls._build_global_qss()
        app = QApplication.instance()
        if app:
            app.setStyleSheet(qss)

    @classmethod
    def _build_global_qss(cls) -> str:
        """构建全局 QSS 样式表（菜单、提示、滚动条）"""
        t = cls._theme
        return f"""
        QMenu {{
            background: {t.dialog_bg};
            color: {t.text_primary};
            border: 1px solid {t.border_color};
            border-radius: 8px;
            padding: 4px;
        }}
        QMenu::item {{
            padding: 8px 24px;
            border-radius: 4px;
            color: {t.text_primary};
            font-size: 13px;
        }}
        QMenu::item:selected {{
            background: {t.item_hover};
            color: {t.text_primary};
        }}
        QMenu::item:disabled {{
            color: {t.text_muted};
            background: transparent;
        }}
        QToolTip {{
            background: {t.dialog_bg};
            color: {t.text_primary};
            border: 1px solid {t.border_color};
            border-radius: 4px;
            padding: 4px 8px;
            font-size: 12px;
        }}
        QScrollBar:vertical {{
            background: transparent;
            width: 8px;
            margin: 0;
        }}
        QScrollBar::handle:vertical {{
            background: {t.border_color};
            border-radius: 4px;
            min-height: 30px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {t.text_muted};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0;
        }}
        QScrollBar:horizontal {{
            background: transparent;
            height: 8px;
            margin: 0;
        }}
        QScrollBar::handle:horizontal {{
            background: {t.border_color};
            border-radius: 4px;
            min-width: 30px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {t.text_muted};
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
            width: 0;
        }}
        """

    # ---- 颜色/样式快捷方法 ----

    @classmethod
    def theme(cls) -> ThemeConfig:
        return cls._theme

    @classmethod
    def safe_parse_rgb(cls, color_str: str, fallback=(200, 210, 220)) -> tuple:
        """安全解析 rgba/rgb 字符串，失败返回 fallback"""
        if not color_str:
            return fallback
        match = _RGBA_REGEX.search(color_str)
        if match:
            return int(match.group(1)), int(match.group(2)), int(match.group(3))
        return fallback

    @classmethod
    def _adjust_hex(cls, hex_color: str, amount: int = 0) -> str:
        """将 hex 颜色调亮或调暗。
        正数 amount 向白色调亮，负数 amount 向黑色调暗。
        amount=18 ≈ 调亮 18，amount=-18 ≈ 变为 0.82 倍。
        """
        hex_color = hex_color.lstrip("#")
        if len(hex_color) != 6:
            return hex_color
        try:
            r = int(hex_color[0:2], 16)
            g = int(hex_color[2:4], 16)
            b = int(hex_color[4:6], 16)
            if amount >= 0:
                r = min(255, r + amount)
                g = min(255, g + amount)
                b = min(255, b + amount)
            else:
                factor = 1 + amount / 100.0
                r = int(r * factor)
                g = int(g * factor)
                b = int(b * factor)
            return f"#{r:02x}{g:02x}{b:02x}"
        except (ValueError, IndexError):
            return "#4A90D9"

    @classmethod
    def accent(cls) -> str:
        return getattr(cls, '_accent_color', '#4A90D9')

    @classmethod
    def accent_hover(cls) -> str:
        return cls._adjust_hex(cls.accent(), -18)  # 0.82 factor ≈ -18

    @classmethod
    def danger(cls) -> str:
        return "#EB2F96"

    @classmethod
    def danger_hover(cls) -> str:
        return "#c0297a"

    @classmethod
    def corner_radius(cls) -> int:
        return getattr(cls, '_corner_radius', 12)

    @classmethod
    def shadow_enabled(cls) -> bool:
        return getattr(cls, '_shadow_enabled', True)

    @classmethod
    def compact_mode(cls) -> bool:
        return getattr(cls, '_compact_mode', False)

    @classmethod
    def content_margin(cls) -> int:
        return 4 if cls.compact_mode() else 8

    @classmethod
    def grid_spacing(cls) -> int:
        return 2 if cls.compact_mode() else 4

    # ---- 绘制常量（主题可覆盖） ----

    @classmethod
    def _is_dark_theme(cls) -> bool:
        """当前主题是否为深色主题（按名称判定）"""
        name = cls._theme.name if hasattr(cls._theme, 'name') else ''
        return 'dark' in name

    @classmethod
    def shadow_alpha(cls) -> int:
        """阴影透明度（0-255），暗色主题阴影更深"""
        return 35 if cls._is_dark_theme() else 20

    @classmethod
    def border_alpha(cls) -> int:
        """边框透明度（0-255），暗色主题边框更明显"""
        return 90 if cls._is_dark_theme() else 60

    @classmethod
    def active_border_alpha(cls) -> int:
        """拖拽高亮边框透明度（0-255）"""
        return 200

    @classmethod
    def active_fill_alpha(cls) -> int:
        """拖拽高亮填充透明度（0-255）"""
        return 20

    # ---- 完整样式块 ----

    @classmethod
    def title_bar_style(cls) -> str:
        t = cls._theme
        cr = cls.corner_radius()
        return (
            f"FoldBoxTitleBar{{background:{t.bg_title};"
            f"border-top-left-radius:{cr}px;border-top-right-radius:{cr}px;"
            f"border:none;}}"
            f"FoldBoxTitleBar:hover{{background:{t.bg_hover};}}"
        )

    @classmethod
    def title_control_button_style(cls, active: bool = False) -> str:
        """标题栏图标按钮：固定尺寸下提供 hover/pressed/focus 反馈。"""
        t = cls._theme
        background = t.item_selected if active else "transparent"
        return (
            f"QPushButton{{background:{background};border:1px solid transparent;"
            f"border-radius:6px;padding:0;}}"
            f"QPushButton:hover{{background:{t.item_hover};border-color:{t.border_color};}}"
            f"QPushButton:pressed{{background:{t.item_selected};}}"
            f"QPushButton:focus{{border-color:{cls.accent()};}}"
        )

    @classmethod
    def title_count_badge_style(cls) -> str:
        """低强调度文件数量徽标。"""
        t = cls._theme
        return (
            f"background:{t.item_hover};color:{t.text_muted};"
            "border-radius:7px;padding:1px 6px;font-size:10px;"
        )

    @classmethod
    def content_area_style(cls) -> str:
        t = cls._theme
        cr = cls.corner_radius()
        return (
            f"#foldBoxContent{{background:{t.bg_content};"
            f"border-bottom-left-radius:{cr}px;border-bottom-right-radius:{cr}px;"
            f"border:none;}}"
        )

    @classmethod
    def dialog_style(cls) -> str:
        return (
            f"QDialog{{background:{cls._theme.dialog_bg};border-radius:12px;}}"
            f"QLabel{{color:{cls._theme.text_secondary};font-size:13px;}}"
        )

    @classmethod
    def table_style(cls) -> str:
        return (
            "QTableWidget{background:white;border:1px solid #d0d5dd;"
            "border-radius:8px;}"
            "QTableWidget::item{padding:6px 8px;font-size:12px;}"
            "QHeaderView::section{background:#f0f2f5;border:none;"
            "padding:8px;font-weight:600;color:#555;}"
        )

    @classmethod
    def heading_style(cls, size: int = 18) -> str:
        return f"font-size:{size}px;font-weight:700;color:{cls._theme.text_primary};"

    @classmethod
    def primary_button_style(cls) -> str:
        return (
            f"QPushButton{{background:{cls.accent()};color:white;border:none;"
            "border-radius:6px;padding:8px 16px;}"
            f"QPushButton:hover{{background:{cls.accent_hover()};}}"
        )

    @classmethod
    def danger_button_style(cls) -> str:
        return (
            "QPushButton{background:#EB2F96;color:white;border:none;"
            "border-radius:6px;padding:8px 16px;font-weight:600;}"
            "QPushButton:hover{background:#c0297a;}"
        )

    @classmethod
    def list_widget_style(cls) -> str:
        t = cls._theme
        return (
            "QListWidget{background:transparent;border:1px solid transparent;"
            "border-radius:8px;padding:7px;outline:0;}"
            f"QListWidget:focus{{border-color:{cls.accent()};}}"
            "QListWidget::item{border:1px solid transparent;border-radius:8px;"
            "padding:5px 3px;}"
            f"QListWidget::item:hover{{background:{t.item_hover};"
            f"border-color:{t.border_color};}}"
            f"QListWidget::item:selected{{background:{t.item_selected};"
            f"border-color:{cls.accent()};}}"
        )

    @classmethod
    def nav_style(cls) -> str:
        """设置页/左侧分类导航条——主题感知，替代页面内硬编码选中色。"""
        t = cls._theme
        return (
            "QListWidget{background:transparent;border:none;font-size:13px;outline:0;}"
            "QListWidget::item{padding:9px 6px;border-radius:6px;}"
            f"QListWidget::item:hover{{background:{t.item_hover};}}"
            f"QListWidget::item:selected{{background:{t.item_selected};"
            f"color:{t.text_primary};font-weight:600;}}"
        )

    @classmethod
    def context_menu_style(cls) -> str:
        t = cls._theme
        return (
            f"QMenu{{background:{t.dialog_bg};color:{t.text_primary};"
            f"border:1px solid {t.border_color};border-radius:8px;padding:5px;}}"
            "QMenu::item{padding:7px 28px 7px 10px;border-radius:5px;"
            f"color:{t.text_primary};font-size:12px;}}"
            f"QMenu::item:selected{{background:{t.item_hover};color:{t.text_primary};}}"
            f"QMenu::item:disabled{{color:{t.text_muted};background:transparent;}}"
            f"QMenu::separator{{height:1px;background:{t.border_color};"
            "margin:5px 8px;}"
            "QMenu::icon{padding-left:6px;}"
        )

    @classmethod
    def edit_style(cls) -> str:
        t = cls._theme
        return (
            f"QLineEdit{{background:{t.bg_content};border:1px solid {t.border_color};"
            f"border-radius:4px;padding:2px 6px;font-size:11px;color:{t.text_primary};}}"
        )

    @classmethod
    def combo_style(cls) -> str:
        t = cls._theme
        return (
            f"QComboBox{{background:{t.bg_content};border:1px solid {t.border_color};"
            f"border-radius:4px;padding:2px 6px;font-size:11px;color:{t.text_primary};}}"
        )

    @classmethod
    def name_label_style(cls) -> str:
        return f"background:transparent;color:{cls._theme.text_primary};font-size:11px;"

    # ---- 文件类型颜色（主题自适应） ----

    _EXT_COLORS = {
        ".py": "#3572A5", ".js": "#F7DF1E", ".ts": "#3178C6",
        ".jpg": "#E91E63", ".jpeg": "#E91E63", ".png": "#9C27B0",
        ".pdf": "#F44336", ".doc": "#2196F3", ".docx": "#2196F3",
        ".xls": "#4CAF50", ".xlsx": "#4CAF50",
        ".zip": "#FF9800", ".rar": "#FF5722",
        ".txt": "#607D8B", ".md": "#607D8B",
        ".mp4": "#795548", ".mp3": "#9E9E9E",
        ".exe": "#777777",
        ".folder": "#FFD666",
        ".folder_tab": "#E6B800",
    }

    @classmethod
    def get_ext_color(cls, ext: str) -> str:
        """返回文件扩展名的代表色，深色主题下自动调亮。"""
        base = cls._EXT_COLORS.get(ext, "#90A4AE")
        if cls._on_dark_bg():
            return cls._adjust_hex(base, 45)
        return base

    @classmethod
    def _on_dark_bg(cls) -> bool:
        t = cls._theme
        # 提取 bg_content 的 R 值；RGBA/RGB 或 hex 均可
        if t.bg_content.startswith("rgba") or t.bg_content.startswith("rgb"):
            inner = t.bg_content[t.bg_content.index("(")+1:t.bg_content.index(")")]
            r_str = inner.split(",")[0].strip()
        elif t.bg_content.startswith("#"):
            h = t.bg_content.lstrip("#")
            r_str = str(int(h[0:2], 16)) if len(h) >= 6 else "255"
        else:
            return False
        try:
            return int(r_str) < 60  # background R < 60 → 深色背景
        except ValueError:
            return False

    @classmethod
    def empty_state_style(cls) -> str:
        t = cls._theme
        return (
            f"background:transparent;color:{t.text_muted};font-size:12px;"
            "padding:18px;"
        )

    @classmethod
    def drop_hint_style(cls) -> str:
        t = cls._theme
        return (
            f"background:{t.bg_hover};color:{cls.accent()};"
            f"border:1px solid {cls.accent()};border-radius:8px;"
            "font-size:13px;font-weight:600;padding:10px 16px;"
        )

    @classmethod
    def section_title_style(cls) -> str:
        return (
            f"font-size:14px;font-weight:700;color:{cls._theme.text_primary};"
            f"padding:12px 0 4px 0;border-bottom:1px solid {cls._theme.border_color};"
        )

    # ---- 设置对话框样式 ----

    @classmethod
    def checkbox_style(cls) -> str:
        return f"QCheckBox{{color:{cls._theme.text_secondary};font-size:13px;spacing:8px;}}"

    @classmethod
    def settings_slider_value_style(cls) -> str:
        return f"color:{cls.accent()};font-weight:600;"

    @classmethod
    def settings_muted_label_style(cls) -> str:
        return f"color:{cls._theme.text_muted};font-size:12px;"

    @classmethod
    def settings_stats_style(cls) -> str:
        return f"color:{cls._theme.text_muted};font-size:12px;padding:2px 0;"

    @classmethod
    def settings_storage_label_style(cls) -> str:
        return f"color:{cls._theme.text_secondary};font-size:13px;padding:4px 0;"

    @classmethod
    def settings_combo_style(cls) -> str:
        return (
            f"QComboBox{{border:1px solid {cls._theme.border_color};"
            f"border-radius:6px;padding:6px 10px;color:{cls._theme.text_primary};}}"
        )

    @classmethod
    def settings_combo_popup_style(cls) -> str:
        t = cls._theme
        return (
            f"QAbstractItemView{{background-color:{t.dialog_bg};color:{t.text_primary};"
            f"border:1px solid {t.border_color};outline:0;padding:4px;"
            f"selection-background-color:{t.item_selected};"
            f"selection-color:{t.text_primary};}}"
            "QAbstractItemView::item{min-height:28px;padding:4px 8px;}"
            f"QAbstractItemView::item:hover{{background:{t.item_hover};}}"
            f"QAbstractItemView::item:selected{{background:{t.item_selected};"
            f"color:{t.text_primary};}}"
        )

    @classmethod
    def settings_input_style(cls) -> str:
        t = cls._theme
        return (
            f"QLineEdit,QSpinBox,QComboBox{{background:{t.dialog_bg};"
            f"color:{t.text_primary};border:1px solid {t.border_color};"
            "border-radius:6px;padding:6px 10px;}"
            f"QLineEdit:focus,QSpinBox:focus,QComboBox:focus{{border-color:{cls.accent()};}}"
        )

    @classmethod
    def settings_panel_style(cls) -> str:
        """设置页的层级表面、页头和保存状态样式。"""
        t = cls._theme
        return (
            f"QListWidget#settingsNav{{background:{t.bg_content};"
            f"border:1px solid {t.border_color};border-radius:10px;padding:8px;}}"
            f"QListWidget#settingsNav::item{{padding:10px 8px;border-radius:7px;}}"
            f"QStackedWidget#settingsPageStack{{background:{t.bg_content};"
            f"border:1px solid {t.border_color};border-radius:10px;}}"
            f"QLabel#settingsIntro{{color:{t.text_muted};font-size:12px;}}"
            f"QLabel#settingsPageTitle{{color:{t.text_primary};"
            "font-size:16px;font-weight:700;}}"
            f"QLabel#settingsPageHint{{color:{t.text_muted};font-size:12px;}}"
            f"QLabel#settingsSaveState{{color:{t.text_muted};font-size:12px;}}"
            f"QSlider::groove:horizontal{{background:{t.border_color};height:4px;border-radius:2px;}}"
            f"QSlider::sub-page:horizontal{{background:{cls.accent()};height:4px;border-radius:2px;}}"
            f"QSlider::add-page:horizontal{{background:{t.border_color};height:4px;border-radius:2px;}}"
            f"QSlider::handle:horizontal{{background:{t.dialog_bg};border:2px solid {cls.accent()};"
            "width:12px;margin:-5px 0;}}"
        )
    # ---- 通用按钮样式 ----

    @classmethod
    def secondary_button_style(cls) -> str:
        return (
            f"QPushButton{{background:{cls._theme.table_header};"
            f"color:{cls._theme.text_secondary};border:1px solid {cls._theme.border_color};"
            "border-radius:6px;font-size:12px;padding:4px 12px;}"
            f"QPushButton:hover{{background:{cls._theme.bg_hover};}}"
        )
    @classmethod
    def cancel_button_style(cls) -> str:
        return (
            f"QPushButton{{background:{cls._theme.dialog_bg};color:{cls._theme.text_secondary};"
            f"border:1px solid {cls._theme.border_color};border-radius:6px;font-size:13px;}} "
            f"QPushButton:hover{{background:{cls._theme.bg_hover};}}"
        )
    @classmethod
    def save_button_style(cls) -> str:
        return (
            f"QPushButton{{background:{cls.accent()};color:white;border:none;"
            "border-radius:6px;font-size:13px;font-weight:600;}"
            f"QPushButton:hover{{background:{cls.accent_hover()};}}"
        )

    @classmethod
    def migrate_button_style(cls) -> str:
        return (
            "QPushButton{background:#fff3e0;color:#e65100;border:1px solid #ffcc80;"
            "border-radius:6px;font-size:12px;padding:4px 12px;}"
            "QPushButton:hover{background:#ffe0b2;}"
            "QPushButton:pressed{background:#ffcc80;}"
        )

    @classmethod
    def first_run_button_style(cls) -> str:
        return (
            "QPushButton{background:#e8f5e9;color:#2e7d32;border:1px solid #a5d6a7;"
            "border-radius:6px;font-size:12px;padding:4px 12px;}"
            "QPushButton:hover{background:#c8e6c9;}"
            "QPushButton:pressed{background:#a5d6a7;}"
        )

    setup_wizard_style = staticmethod(setup_wizard_style)
    setup_wizard_custom_btn_style = staticmethod(setup_wizard_custom_btn_style)

    # ---- 应急面板样式 ----

    @classmethod
    def emergency_container_style(cls) -> str:
        return """
        QWidget#epContainer {
            background: rgba(255,255,255,0.95);
            border: 1px solid #d0d5dd;
            border-radius: 12px;
        }
        """

    @classmethod
    def emergency_title_style(cls) -> str:
        return "font-size:16px;font-weight:700;color:#1a2332;"

    @classmethod
    def emergency_desc_style(cls) -> str:
        return "font-size:12px;color:#8896a6;padding-bottom:4px;"

    @classmethod
    def emergency_primary_btn_style(cls) -> str:
        return (
            "QPushButton{background:#4A90D9;color:white;border:none;"
            "border-radius:6px;padding:10px 0;font-size:13px;font-weight:600;}"
            "QPushButton:hover{background:#357ABD;}"
        )

    @classmethod
    def emergency_secondary_btn_style(cls) -> str:
        return (
            "QPushButton{background:#f0f2f5;color:#333;border:1px solid #d0d5dd;"
            "border-radius:6px;padding:8px 0;font-size:12px;}"
            "QPushButton:hover{background:#e5e8ed;}"
        )

    @classmethod
    def emergency_danger_btn_style(cls) -> str:
        return (
            "QPushButton{background:#e74c3c;color:white;border:none;"
            "border-radius:6px;padding:8px 0;font-size:12px;font-weight:600;}"
            "QPushButton:hover{background:#c0392b;}"
        )

    @classmethod
    def emergency_close_btn_style(cls) -> str:
        return (
            "QPushButton{background:transparent;color:#8896a6;border:none;"
            "font-size:12px;padding:6px 0;}"
            "QPushButton:hover{color:#e74c3c;}"
        )

    @classmethod
    def donation_placeholder_style(cls) -> str:
        return "font-size:12px;color:#aaa;padding:20px;"

    @classmethod
    def donation_label_style(cls) -> str:
        return "font-size:11px;color:#888;"

    @classmethod
    def donate_button_style(cls) -> str:
        return (
            "QPushButton{background:#fff0e6;color:#c0392b;border:1px solid #f0c0a0;"
            "border-radius:6px;font-size:12px;padding:4px 10px;}"
            "QPushButton:hover{background:#ffe0cc;}"
            "QPushButton:pressed{background:#f0c0a0;}"
        )

    @staticmethod
    def fit_dialog_to_screen(
        dialog,
        ideal_width: int,
        ideal_height: int,
        min_width: int = 320,
        min_height: int = 240,
    ) -> None:
        """按当前屏幕可用区域钳位弹窗尺寸，避免高 DPI 或小屏下挤出按钮。"""
        from PySide6.QtWidgets import QApplication

        screen = dialog.screen() or QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            max_w = max(240, int(avail.width() * 0.92))
            max_h = max(200, int(avail.height() * 0.92))
            w = min(ideal_width, max_w)
            h = min(ideal_height, max_h)
        else:
            w, h = ideal_width, ideal_height
        dialog.setMinimumSize(min(min_width, w), min(min_height, h))
        dialog.resize(w, h)
