"""
盒子数据模型：纯数据容器 + 加载/保存函数
Ponytail: 删 to_dict/from_dict 方法，序列化收敛到 safe_json。
"""
import os
import logging
import math
from typing import List, Optional, Dict
from dataclasses import dataclass, field

from src.utils.paths import get_config_path, safe_join
from src.core.safe_json import load_json, save_json
from src.core.safety import _is_valid_filename, is_safe_path
from src.version import __version__

logger = logging.getLogger(__name__)

DEFAULT_ROOT_DIR = "D:\\桌面折叠盒"


@dataclass
class BoxPosition:
    x: int = 100
    y: int = 100


@dataclass
class BoxSize:
    width: int = 280
    height: int = 360


@dataclass
class BoxConfig:
    """单个盒子的配置（纯数据容器）"""
    id: str
    name: str
    position: BoxPosition = field(default_factory=BoxPosition)
    size: BoxSize = field(default_factory=BoxSize)
    collapsed: bool = True
    pinned: bool = False
    opacity: float = 0.85
    color: str = "#4A90D9"
    visible: bool = True
    locked: bool = False
    display_mode: str = "box"
    view_state: str = "panel"
    edge: str = "left"
    rules: List[str] = field(default_factory=list)  # 自动归纳规则 ID（可勾选多条）
    # 本盒图标大小；None = 跟随全局 icon_size 设置
    icon_size: Optional[int] = None
    external_dir: Optional[str] = None


@dataclass
class BoxesConfig:
    """全部盒子配置"""
    root_dir: str = DEFAULT_ROOT_DIR
    boxes: List[BoxConfig] = field(default_factory=list)
    schema_version: int = 8
    # 已记住的冲突归属：{扩展名小写: box_id}，扫描时优先于冲突判定
    remembered: Dict[str, str] = field(default_factory=dict)
    filing_exclusions: List[str] = field(default_factory=list)


RECOMMENDED_BOXES = [
    ("软件工具", "#4A90D9"),
    ("视频娱乐", "#E8A838"),
    ("临时存放", "#52B788"),
    ("聊天应用", "#13C2C2"),
]


def build_initial_box_configs(names: Optional[List[str]] = None) -> List[BoxConfig]:
    """生成首次配置的推荐盒子或用户命名盒子，不包含收件箱。"""
    if names is None:
        entries = RECOMMENDED_BOXES
    else:
        palette = [color for _, color in RECOMMENDED_BOXES]
        entries = [(name, palette[index % len(palette)]) for index, name in enumerate(names)]

    boxes = []
    for index, (name, color) in enumerate(entries):
        boxes.append(BoxConfig(
            id=f"box_p0_{index}",
            name=name,
            position=BoxPosition(120 + (index % 4) * 320, 100 + (index // 4) * 280),
            color=color,
        ))
    return boxes


def _box_to_dict(b: BoxConfig) -> dict:
    return {
        "id": b.id, "name": b.name,
        "position": {"x": b.position.x, "y": b.position.y},
        "size": {"width": b.size.width, "height": b.size.height},
        "collapsed": b.collapsed, "pinned": b.pinned,
        "opacity": b.opacity, "color": b.color,
        "visible": b.visible, "locked": b.locked,
        "display_mode": b.display_mode, "view_state": b.view_state,
        "edge": b.edge,
        "rules": list(b.rules),
        "icon_size": b.icon_size,
        "external_dir": b.external_dir,
    }


def _box_from_dict(d: dict) -> BoxConfig:
    if not isinstance(d, dict):
        raise ValueError("盒子配置项必须是对象")
    if not isinstance(d.get("id"), str) or not d["id"].strip():
        raise ValueError("盒子配置缺少有效 id")
    if not _is_valid_filename(d.get("name")):
        raise ValueError("盒子名称无效")
    rules = d.get("rules", [])
    if rules is None:
        rules = []
    if not isinstance(rules, list) or any(not isinstance(rule, str) for rule in rules):
        raise ValueError("盒子规则必须是字符串列表")
    external_dir = d.get("external_dir")
    if external_dir is not None and (not isinstance(external_dir, str) or not os.path.isabs(external_dir)):
        raise ValueError("External box paths must be absolute")
    pos = d.get("position", {})
    sz = d.get("size", {})
    return BoxConfig(
        id=d["id"], name=d["name"],
        position=BoxPosition(pos.get("x", 100), pos.get("y", 100)),
        size=BoxSize(sz.get("width", 280), sz.get("height", 360)),
        collapsed=d.get("collapsed", True),
        pinned=d.get("pinned", False),
        opacity=d.get("opacity", 0.85),
        color=d.get("color", "#4A90D9"),
        visible=d.get("visible", True),
        locked=d.get("locked", False),
        display_mode=d.get("display_mode", "box"),
        view_state=d.get("view_state", "panel"),
        edge=d.get("edge", "left"),
        rules=list(rules),
        icon_size=d.get("icon_size"),
        external_dir=external_dir,
    )


def read_filing_exclusions(data):
    from src.core.box_rules import EXCLUDE_NAME_PREFIX, EXCLUDE_START_PREFIX

    rules = data.get("filing_exclusions", [])
    prefixes = (EXCLUDE_NAME_PREFIX, EXCLUDE_START_PREFIX)
    if not isinstance(rules, list) or any(
        not isinstance(rule, str) or not rule.startswith(prefixes) for rule in rules
    ):
        raise ValueError("boxes.json 的 filing_exclusions 结构无效")
    return list(rules)


def load_boxes_config() -> BoxesConfig:
    """从 boxes.json 加载盒子配置"""
    path = get_config_path("boxes.json")
    data = load_json(path, None)
    if data is None:
        if os.path.lexists(path):
            raise ValueError(f"boxes.json 不是有效配置对象，原文件已保留: {path}")
        logger.warning(f"配置文件不存在，等待首次配置向导: {path}")
        return BoxesConfig()
    if not isinstance(data, dict):
        raise ValueError(f"boxes.json 顶层必须是对象，原文件已保留: {path}")
    root_dir = data.get("root_dir", DEFAULT_ROOT_DIR)
    if not isinstance(root_dir, str) or not root_dir.strip():
        raise ValueError(f"boxes.json 的 root_dir 无效，原文件已保留: {path}")
    boxes_data = data.get("boxes", [])
    if not isinstance(boxes_data, list):
        raise ValueError(f"boxes.json 的 boxes 必须是列表，原文件已保留: {path}")
    remembered = data.get("remembered", {})
    if remembered is None:
        remembered = {}
    if not isinstance(remembered, dict) or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in remembered.items()
    ):
        raise ValueError(f"boxes.json 的 remembered 结构无效，原文件已保留: {path}")

    try:
        config = BoxesConfig(
            root_dir=root_dir,
            boxes=[_box_from_dict(b) for b in boxes_data],
            schema_version=data.get("schema_version", 1),
            remembered=dict(remembered),
            filing_exclusions=read_filing_exclusions(data),
        )
        logger.info(f"已加载 {len(config.boxes)} 个盒子配置")
        return config
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        logger.error(f"加载配置失败: {e}")
        raise ValueError(f"boxes.json 结构无效，原文件已保留: {path}") from e


def save_boxes_config(config: BoxesConfig) -> bool:
    """保存盒子配置到 boxes.json"""
    d = {
        "root_dir": config.root_dir,
        "boxes": [_box_to_dict(b) for b in config.boxes],
        "schema_version": config.schema_version,
        "remembered": dict(getattr(config, "remembered", {}) or {}),
        "filing_exclusions": list(config.filing_exclusions),
    }
    path = get_config_path("boxes.json")
    saved = save_json(path, d)
    if saved:
        logger.info("盒子配置已保存")
    return saved


def resolve_box_directory(root_dir: str, box) -> str | None:
    external = getattr(box, "external_dir", None)
    if external is not None:
        if os.path.isabs(external) and is_safe_path(external):
            folder = os.path.realpath(external)
            if os.path.dirname(folder) == folder:
                return None
            protected = {safe_join(root_dir, name) for name in (".trash", ".outbox_pending")}
            from pathlib import Path

            if not any(path and Path(folder).is_relative_to(path) for path in protected):
                return folder
        return None
    return safe_join(root_dir, box.name)


def resolve_named_box_directory(config: BoxesConfig, name: str) -> str | None:
    box = next((box for box in config.boxes if box.name == name), None)
    return resolve_box_directory(config.root_dir, box) if box else None


def ensure_box_directories(config: BoxesConfig):
    """确保盒子对应的真实目录存在"""
    for box in config.boxes:
        if getattr(box, "external_dir", None):
            continue
        box_dir = resolve_box_directory(config.root_dir, box)
        if not box_dir:
            logger.warning("跳过不安全的盒子路径: root=%s name=%s", config.root_dir, box.name)
            continue
        os.makedirs(box_dir, exist_ok=True)
        logger.debug(f"确保目录存在: {box_dir}")


def _default_config() -> BoxesConfig:
    """返回用户明确选择推荐设置时使用的四个默认盒子。"""
    return BoxesConfig(root_dir=DEFAULT_ROOT_DIR, boxes=build_initial_box_configs())


# ---- 全局设置加载/保存 ----

SETTINGS_FIELDS = {
    "root_dir": str,
    "auto_collapse_delay_ms": int,
    "default_opacity": float,
    "icon_size": int,
    "title_opacity_ratio": float,
    "grid_columns": int,
    "auto_fit_content": bool,
    "icon_follow_opacity": bool,
    "filename_lines": int,
    "hover_expand_enabled": bool,
    "show_file_count": bool,
    "show_tray_icon": bool,
    "outbox_auto_pending": bool,
    "folder_first": bool,
    "recent_first": bool,
    "debug_logging": bool,
    "confirm_move_between_boxes": bool,
    "enable_history": bool,
    "auto_create_dirs": bool,
    "worker_w_embed": bool,
    "z_order_mode": str,
    "temp_show_seconds": int,
    "drawer_hover_delay_ms": int,
    "drawer_collapse_delay_ms": int,
    "drawer_collapsed_size": int,
    "drawer_max_items": int,
    "default_view_state": str,
    "drawer_auto_size": bool,
    "drawer_width_ratio": float,
    "drawer_height_ratio": float,
    "hide_file_extension": bool,
    "filename_display_mode": str,
    "show_boxes_on_show_desktop": bool,
    "desktop_compatibility_mode": bool,
    "theme_name": str,
    "accent_color": str,
    "corner_radius": int,
    "shadow_enabled": bool,
    "compact_mode": bool,
    "drawer_animation_enabled": bool,
    "inbox_file_threshold": int,
    "enable_inbox_delete": bool,
    "confirm_before_delete": bool,
    "default_delete_mode": str,
    "startup_temp_show": bool,
    "startup_temp_show_seconds": int,
    "snap_to_grid": bool,
    "grid_size": int,
    "edge_snap_enabled": bool,
    "edge_snap_distance": int,
    "first_run_completed": bool,
    "storage_root": str,
    "resize_enabled": bool,
    "config_version": int,
    "app_version": str,
    "startup_layout_mode": str,
    "startup_unify_view_state": bool,
    "startup_show_boxes": bool,
    "autostart_enabled": bool,
    "enable_auto_filing": bool,
}

DEFAULT_SETTINGS = {
    "root_dir": DEFAULT_ROOT_DIR,
    "auto_collapse_delay_ms": 1000,
    "default_opacity": 0.85,
    "title_opacity_ratio": 1.0,
    "icon_size": 48,
    "grid_columns": 4,
    "auto_fit_content": False,
    "icon_follow_opacity": False,
    "filename_lines": 2,
    "hover_expand_enabled": True,
    "show_file_count": True,
    "show_tray_icon": True,
    "outbox_auto_pending": False,
    "folder_first": True,
    "recent_first": False,
    "debug_logging": False,
    "confirm_move_between_boxes": False,
    "enable_history": True,
    "auto_create_dirs": True,
    "worker_w_embed": True,
    "z_order_mode": "smart",
    "temp_show_seconds": 5,
    "drawer_hover_delay_ms": 200,
    "drawer_collapse_delay_ms": 2000,
    "drawer_collapsed_size": 36,
    # 0 代表不限制；99 是手动限制时足够覆盖日常使用的最大值。
    "drawer_max_items": 99,
    "default_view_state": "drawer",
    "drawer_auto_size": True,
    "drawer_width_ratio": 0.55,
    "drawer_height_ratio": 0.24,
    "hide_file_extension": True,
    "filename_display_mode": "middle",
    "show_boxes_on_show_desktop": True,
    "desktop_compatibility_mode": False,
    "theme_name": "light_glass",
    "accent_color": "#4A90D9",
    "corner_radius": 12,
    "shadow_enabled": True,
    "compact_mode": False,
    "drawer_animation_enabled": True,
    "inbox_file_threshold": 20,
    "enable_inbox_delete": True,
    "confirm_before_delete": True,
    "default_delete_mode": "trash",
    "startup_temp_show": True,
    "startup_temp_show_seconds": 2,
    "snap_to_grid": True,
    "grid_size": 12,
    "edge_snap_enabled": True,
    "edge_snap_distance": 20,
    "first_run_completed": False,
    "storage_root": DEFAULT_ROOT_DIR,
    "resize_enabled": True,
    "config_version": 6,
    "app_version": __version__,
    "startup_layout_mode": "first_run_only",
    "startup_unify_view_state": False,
    "startup_show_boxes": True,
    "autostart_enabled": False,
    "enable_auto_filing": False,
}

_SETTING_CHOICES = {
    "z_order_mode": {"smart", "desktop", "floating", "desktop_widget"},
    "default_view_state": {"capsule", "drawer", "panel"},
    "filename_display_mode": {"wrap", "tail", "middle"},
    "default_delete_mode": {"trash", "recycle"},
    "startup_layout_mode": {"preserve", "clean", "first_run_only"},
}

_SETTING_RANGES = {
    "auto_collapse_delay_ms": (0, 10_000),
    "default_opacity": (0.3, 1.0),
    "title_opacity_ratio": (0.4, 1.0),
    "icon_size": (24, 96),
    "grid_columns": (1, 8),
    "filename_lines": (1, 3),
    "temp_show_seconds": (3, 15),
    "drawer_hover_delay_ms": (50, 2_000),
    "drawer_collapse_delay_ms": (200, 10_000),
    "drawer_collapsed_size": (20, 80),
    "drawer_max_items": (0, 99),
    "drawer_width_ratio": (0.1, 0.9),
    "drawer_height_ratio": (0.05, 0.7),
    "corner_radius": (4, 20),
    "inbox_file_threshold": (5, 100),
    "startup_temp_show_seconds": (0, 60),
    "grid_size": (4, 40),
    "edge_snap_distance": (5, 50),
}


def load_app_settings() -> dict:
    """从 settings.json 加载全局设置"""
    path = get_config_path("settings.json")
    data = load_json(path, None)
    if data is None:
        if os.path.lexists(path):
            raise ValueError(f"settings.json 不是有效配置对象，原文件已保留: {path}")
        logger.warning("settings.json 不存在，使用默认设置")
        return dict(DEFAULT_SETTINGS)
    if not isinstance(data, dict):
        raise ValueError(f"settings.json 顶层必须是对象，原文件已保留: {path}")

    settings = dict(DEFAULT_SETTINGS)
    for key in SETTINGS_FIELDS:
        if key in data:
            cast = SETTINGS_FIELDS[key]
            value = data[key]
            try:
                if cast is bool:
                    if isinstance(value, bool):
                        parsed = value
                    elif isinstance(value, str) and value.casefold() in ("true", "false"):
                        parsed = value.casefold() == "true"
                    else:
                        continue
                elif cast is int:
                    if isinstance(value, bool):
                        continue
                    parsed = int(value)
                    if isinstance(value, float) and value != parsed:
                        continue
                elif cast is float:
                    if isinstance(value, bool):
                        continue
                    parsed = float(value)
                    if not math.isfinite(parsed):
                        continue
                elif cast is str:
                    if not isinstance(value, str):
                        continue
                    parsed = value
                else:
                    parsed = cast(value)
            except (ValueError, TypeError, OverflowError):
                pass
                continue

            choices = _SETTING_CHOICES.get(key)
            bounds = _SETTING_RANGES.get(key)
            if choices is not None and parsed not in choices:
                logger.warning("设置枚举值无效，使用默认值: %s", key)
                continue
            if bounds is not None and not bounds[0] <= parsed <= bounds[1]:
                logger.warning("设置值超出允许范围，使用默认值: %s", key)
                continue
            settings[key] = parsed
    return settings


def save_app_settings(settings: dict) -> bool:
    """保存全局设置到 settings.json"""
    path = get_config_path("settings.json")
    out = {}
    for key in SETTINGS_FIELDS:
        if key in settings:
            out[key] = settings[key]
        elif key in DEFAULT_SETTINGS:
            out[key] = DEFAULT_SETTINGS[key]
    saved = save_json(path, out)
    if saved:
        logger.info("全局设置已保存")
    return saved
