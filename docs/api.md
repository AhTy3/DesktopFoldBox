# API 参考 — DesktopFoldBox 核心模块接口

> 本文档记录核心模块的公开接口，供开发者和 Agent 快速查询。

---

## ConfigService — 配置管理服务

**文件**: `src/services/config_service.py`

配置读写统一入口，封装 box_model + 800ms 防抖保存。

| 方法 | 签名 | 说明 |
|------|------|------|
| `load_all` | `() -> tuple[BoxesConfig, dict]` | 加载全部配置（boxes + settings） |
| `load_settings` | `() -> dict` | 仅加载 settings.json |
| `load_boxes` | `() -> BoxesConfig` | 仅加载 boxes.json |
| `request_save` | `() -> None` | 防抖保存请求（800ms） |
| `save_immediate` | `() -> None` | 立即保存至磁盘 |
| `update_box_position` | `(box_id: str, x: int, y: int) -> None` | 更新盒子位置 |
| `update_box_collapsed` | `(box_id: str, collapsed: bool) -> None` | 更新折叠状态 |
| `update_setting` | `(key: str, value) -> None` | 更新单条设置 |

**依赖**: `src.core.box_model`（load_boxes_config, save_boxes_config, load_app_settings, save_app_settings, ensure_box_directories）

---

## FileService — 文件操作服务

**文件**: `src/services/file_service.py`

封装文件的移动、复制、删除、跨盒子操作。

| 方法 | 签名 | 说明 |
|------|------|------|
| `move_to_desktop` | `(path: str, box: FoldBox) -> None` | 安全移回桌面 |
| `handle_drag_out_pending` | `(path: str, box: FoldBox) -> None` | 拖出待确认 |
| `do_pending_move` | `(path: str, box: FoldBox) -> None` | 执行待定移动 |
| `copy_to_desktop` | `(path: str, box: FoldBox) -> None` | 复制到桌面 |
| `delete_to_trash` | `(path: str, box: FoldBox) -> None` | 删除到回收站 |
| `move_to_other_box` | `(path, box_name, source_box) -> None` | 移到其他盒子 |
| `copy_to_other_box` | `(path, box_name, source_box) -> None` | 复制到其他盒子 |

**依赖**: `src.core.file_ops`, `src.core.history`, `src.core.trash_index`

---

## box_model — 数据模型

**文件**: `src/core/box_model.py`

### 数据类

| 类 | 字段 | 说明 |
|----|------|------|
| `BoxPosition` | `x: int, y: int` | 盒子屏幕坐标 |
| `BoxSize` | `w: int, h: int` | 盒子宽高 |
| `BoxConfig` | `id, name, position, size, color, visible, collapsed, pinned, locked, display_mode, view_state, edge` | 单盒子配置 |
| `BoxesConfig` | `root_dir: str, boxes: list[BoxConfig], schema_version: int` | 全量盒子配置 |
| `ThemeConfig` | `name, bg_primary, bg_secondary, text_color, border_color, accent_color` | 主题定义 |

### 函数

| 函数 | 签名 | 说明 |
|------|------|------|
| `load_boxes_config` | `() -> BoxesConfig` | 从 JSON 读取盒子配置 |
| `save_boxes_config` | `(cfg: BoxesConfig) -> None` | 写入盒子配置到 JSON |
| `load_app_settings` | `() -> dict` | 读取 settings.json |
| `save_app_settings` | `(settings: dict) -> None` | 写入 settings.json |
| `ensure_box_directories` | `(cfg: BoxesConfig) -> None` | 确保所有盒子目录存在 |

### 常量和路径

| 符号 | 值 |
|------|-----|
| `DEFAULT_ROOT_DIR` | `os.path.expanduser("~/DesktopFoldBox")` |
| `BOXES_PATH` | `<config_dir>/boxes.json` |
| `SETTINGS_PATH` | `<config_dir>/settings.json` |
| `SCHEMA_VERSION` | `6` |

---

## safe_json — JSON 原子读写

**文件**: `src/core/safe_json.py`

| 函数 | 签名 | 说明 |
|------|------|------|
| `safe_read` | `(path: str) -> dict` | 安全读取 JSON，失败返回 `{}` |
| `safe_write` | `(path: str, data: dict) -> bool` | 原子写入（先写 `.tmp` 再 rename） |

---

## safety — 路径安全保护

**文件**: `src/core/safety.py`

| 函数 | 签名 | 说明 |
|------|------|------|
| `is_path_safe` | `(path: str) -> bool` | 检查路径是否在安全范围 |
| `is_hidden` | `(path: str) -> bool` | 是否为隐藏文件 |
| `is_system` | `(path: str) -> bool` | 是否为系统路径 |
| `is_locked` | `(path: str) -> bool` | 是否为锁定路径 |
| `is_recent` | `(path: str, days: int) -> bool` | 是否在 N 天内修改过 |

---

## animation_guard — 动画防重入

**文件**: `src/core/animation_guard.py`

| 类 | 方法 | 说明 |
|----|------|------|
| `AnimationGuard` | `try_acquire(box_id: str) -> bool` | 尝试获取动画锁 |
| `AnimationGuard` | `release(box_id: str) -> None` | 释放动画锁 |
| `AnimationGuard` | `is_animating(box_id: str) -> bool` | 查询动画状态 |

---

## theme_manager — 主题管理

**文件**: `src/core/theme_manager.py`

| 函数 | 签名 | 说明 |
|------|------|------|
| `get_builtin_themes` | `() -> list[dict]` | 获取内置主题列表 |
| `load_theme` | `(name: str) -> ThemeConfig` | 按名称加载主题 |
| `apply_theme` | `(theme: ThemeConfig, target) -> None` | 应用主题到 Widget |

---

## file_ops — 文件操作核心

**文件**: `src/core/file_ops.py`

| 函数 | 签名 | 说明 |
|------|------|------|
| `safe_move` | `(src: str, dst: str) -> bool` | 安全移动文件 |
| `safe_move_to_desktop` | `(path: str) -> tuple[bool, str]` | 移回桌面 |
| `safe_copy` | `(src: str, dst: str) -> bool` | 安全复制文件 |
| `move_to_trash` | `(path: str, trash_dir: str) -> bool` | 移到回收站 |
| `move_to_pending` | `(path: str, pending_dir: str) -> bool` | 移到待定目录 |
| `move_to_box` | `(path: str, box_dir: str) -> bool` | 移到盒子目录 |

---

## history — 操作历史

**文件**: `src/core/history.py`

| 函数 | 签名 | 说明 |
|------|------|------|
| `append_history` | `(action, **kwargs) -> None` | 追加操作记录 |
| `load_history` | `() -> list[dict]` | 加载历史列表 |
| `clear_history` | `() -> None` | 清空历史 |

---

## trash_index — 废纸篓索引

**文件**: `src/core/trash_index.py`

| 函数 | 签名 | 说明 |
|------|------|------|
| `append_record` | `(path, trash_path, box_name, timestamp) -> None` | 记录删除操作 |
| `load_index` | `() -> list[dict]` | 加载废纸篓索引 |
| `remove_record` | `(trash_path: str) -> bool` | 移除记录 |
| `find_by_trash_path` | `(path: str) -> dict or None` | 按回收站路径查找 |
| `ensure_trash_dir` | `(trash_dir: str) -> None` | 确保废纸篓目录存在 |

---

## config_migration — 配置迁移

**文件**: `src/core/config_migration.py`

| 函数 | 签名 | 说明 |
|------|------|------|
| `check_and_migrate` | `() -> None` | 检查并执行配置迁移 |

---

## paths — 路径工具

**文件**: `src/utils/paths.py`

| 函数 | 签名 | 说明 |
|------|------|------|
| `get_config_path` | `() -> str` | 获取配置目录路径 |
| `get_project_root` | `() -> str` | 获取项目根目录 |
| `get_logs_path` | `() -> str` | 获取日志目录 |
| `resolve_desktop_path` | `(path: str) -> str` | 解析桌面路径 |

---

## box_layout — 排布工具

**文件**: `src/utils/box_layout.py`

| 函数 | 签名 | 说明 |
|------|------|------|
| `arrange_grid` | `(boxes, geometry) -> None` | 网格排布盒子 |
| `clamp_boxes` | `(boxes, geometry, ...) -> None` | 约束盒子在屏幕内 |
| `detect_overlap` | `(boxes, threshold) -> bool` | 检测重叠 |
