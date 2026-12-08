# CODE_MAP — DesktopFoldBox

## 项目结构

```
DesktopFoldBox/
├── main.py                          # 主入口：初始化 Qt App、配置迁移、启动 DesktopManager
├── VERSION                          # 构建时从 src/version.py 同步的版本号
├── CHANGELOG.md                     # 版本更新日志
├── RELEASE_NOTE.md                  # 发布说明
├── LICENSE                          # MIT 协议
├── build.bat                        # 构建脚本（PyInstaller）
├── DesktopFoldBox.spec              # PyInstaller 打包配置
├── icon.ico / icon.png              # 应用图标
├── requirements.txt                 # 依赖：PySide6, pywin32
│
├── config/                          # 运行时配置（JSON）
│   ├── settings.json                # 全局设置（60+ 配置项）
│   ├── settings.json.bak            # 自动备份
│   ├── boxes.json                   # 盒子配置（位置、大小、状态）
│   ├── boxes.json.bak               # 自动备份
│   └── rules.json                   # 分类规则
│
├── data/                            # 用户数据
│   └── history.json                 # 操作历史
│
├── logs/                            # 运行日志
│   └── app.log                      # UTF-8, logging → FileHandler + StreamHandler
│
├── log/                             # 项目文档
│   ├── 00_CONTEXT_INDEX.md          # 项目定位、目录职责、命令
│   ├── 02_ARCHITECTURE.md           # 架构分层、数据流、关键决策
│   ├── 03_CODING_STANDARDS.md       # 编码规范
│   ├── 04_ERROR_AND_FIXES.md        # 错题本（Bug 根因+修复方案）
│   ├── CHANGELOG.md                 # 版本发布日志
│   ├── CHANGE_HISTORY.md            # 变更历史（计划书格式）
│   ├── BUG_FIXES.md                 # 错误修复记录
│   ├── AUDIT_计划书.md               # 架构合规审核报告
│   ├── PROJECT_LOG.md               # 项目整体状态
│   ├── CLAUDE.md                    # Agent 会话规则
│   └── DECISIONS.md                 # 技术决策记录
│
├── release/                          # 发布管理
│   └── v*/VERSION                    # 由构建生成的发布版本号
│
├── themes/                          # 主题配置（JSON）
│   ├── light_glass.json             # 浅色玻璃主题
│   ├── dark_glass.json              # 深色玻璃主题
│   ├── blue_gray.json               # 蓝灰主题
│   └── minimalist_white.json        # 极简白主题
│
├── scripts/                         # 测试 & 工具脚本
│   ├── check_structure.py           # 项目结构自动检查
│   ├── check_line_count.py          # 文件行数限制检查
│   ├── check_imports.py             # 模块导入方向检查
│   ├── run_verify.py                # 全量验证套件入口
│   ├── verify_basic.py              # 冒烟测试（22K）
│   ├── verify_ui_construct.py       # UI 构造测试（17K）
│   ├── verify_regressions.py        # 回归测试 23 项（24K）
│   └── generate_icon.py             # 图标生成脚本
│
├── specs/                           # 规格文档
│   └── v1.7_ux_polish.md            # UX 打磨规格
│
├── src/
│   ├── version.py                  # 应用版本唯一来源
│   ├── __init__.py
│   │
│   ├── core/                        # 核心业务逻辑
│   │   ├── animation_guard.py          # AnimationGuard — 动画防重入保护层
│   │   ├── autostart.py                # Windows HKCU Run 开机启动管理
│   │   ├── box_model.py                # 数据模型 + JSON 加载/保存
│   │   ├── box_rules.py             # 自动归纳规则库 + 匹配引擎（类型/关键字 + .lnk 目标解析）
│   │   ├── config_migration.py      # V1.6 配置迁移（备份→补全→保存）
│   │   ├── file_ops.py              # 文件操作：移动/复制/重命名/删除（安全路径）
│   │   ├── history.py               # 操作历史：追加 + 截断
│   │   ├── safe_json.py             # JSON 原子读写（tmp + rename）
│   │   ├── safety.py                # 路径安全：系统目录保护 + 同名自动编号
│   │   ├── shortcut_ops.py          # Windows .lnk 快捷方式创建
│   │   ├── theme_manager.py         # 4 套预设主题（ThemeConfig dataclass）
│   │   └── trash_index.py           # 废纸篓索引管理
│   │
│   ├── desktop/                     # Windows 桌面 API
│   │   ├── desktop_guard.py         # Win+D 检测与盒子隐藏/恢复（DesktopGuard）
│   │   ├── window_embed.py          # WorkerW 嵌入（已弃用，仅保留 find_workerw 引用）
│   │   └── workerw.py               # WorkerW 窗口查找
│   │
│   ├── services/                    # 业务服务层
│   │   ├── config_service.py        # 配置管理服务（ConfigService）
│   │   ├── desktop_scanner.py       # 桌面自动归纳扫描器（定时扫描 + 安全移动 + 冲突队列 + 归纳反馈/撤销栈）
│   │   ├── filing_feedback.py       # 归纳反馈模型（FilingSummary + UndoStack，上限 20）
│   │   └── file_service.py          # 文件操作服务（移动/复制/删除）
│   │
│   ├── ui/                          # 界面层
│   │   ├── style_helper.py          # 集中式主题感知 QSS 与控件状态样式
│   │   ├── style.qss                # 后备全局样式
│   │   ├── base_dialog.py           # 对话框基类
│   │   ├── layout_presets.py        # 布局预设定义（PRESETS dict，避免循环导入）
│   │   ├── desktop_layer.py         # DesktopManager（生命周期/全局设置，委托给各 Manager）
│   │   ├── startup_manager.py       # StartupManager 启动布局/盒子恢复/首次向导
│   │   ├── box_arrange_manager.py   # BoxArrangeManager 自动排布/布局预设
│   │   ├── box_visibility_manager.py# BoxVisibilityManager 显示/隐藏/Z 序/悬停
│   │   ├── dialog_manager.py        # DialogManager 设置/关于/新建盒子（冲突批量对话框已拆至 conflict_batch_dialog.py）
│   │   ├── tray_manager.py          # TrayManager 系统托盘图标与菜单
│   │   ├── setup_wizard.py          # SetupWizard 首次启动向导
│   │   ├── auto_filing_widget.py    # 自动归纳设置面板（类型/关键字勾选 + 总开关）
│   │   ├── settings_dialog.py       # SettingsDialog 设置对话框
│   │   ├── storage_migrator.py      # 存储位置更改/迁移（纯函数）
│   │   ├── emergency_panel.py       # EmergencyPanel 启动救命控制面板
│   │   ├── file_grid.py             # 文件网格（拖拽/图标/状态反馈/右键菜单）
│   │   ├── file_grid_menu.py        # 文件菜单（主题样式/系统图标/动作信号）
│   │   ├── fold_box.py              # FoldBox 独立顶层窗口（组合 7 Helper: Drawer/State/Interaction/Operations/ZOrder/View/WindowHost）
│   │   ├── fold_box_drawer.py       # FoldBoxDrawerHelper — 统一几何动画/显示形态/边缘吸附
│   │   ├── fold_box_state.py        # FoldBoxStateMachine — 状态请求队列/几何管理/自动折叠
│   │   ├── fold_box_interaction.py  # FoldBoxInteractionHelper — 鼠标交互/缩放/拖放/右键菜单
│   │   ├── fold_box_operations.py   # FoldBoxOperationsHelper — 重命名/锁定/透明度/主题刷新
│   │   ├── fold_box_z_order.py      # FoldBoxZOrderHelper — Z序管理/置底定时器/Win32 API
│   │   ├── fold_box_view.py         # FoldBoxViewHelper — UI 构建/纯视觉效果/拖放提示/动画
│   │   ├── fold_box_window_host.py  # FoldBoxWindowHostHelper — 窗口属性/Win32 消息/WorkerW 挂载/屏幕坐标
│   │   ├── folder_drop_dialog.py    # FolderDropDialog 文件夹拖入选择对话框
│   │   ├── fold_box_title_bar.py    # FoldBoxTitleBar 矢量控制图标/名称/数量徽标
│   │   ├── pending_manager.py       # 待确认文件管理器
│   │   ├── recent_ops_dialog.py     # 最近操作对话框
│   │   ├── conflict_batch_dialog.py # ConflictBatchDialog 待分类冲突批量归类对话框
│   │   └── trash_dialog.py          # 废纸篓管理器对话框
│   │
│   └── utils/                       # 通用工具
│       ├── logger.py                # 日志初始化（文件+控制台）
│       ├── paths.py                 # 路径工具（safe_join, get_config_path, get_data_path）
│       └── desktop_utils.py         # Win32 桌面层工具（Progman/WorkerW 查找、SetParent、坐标转换）
│
└── tests/                           # 单元测试（pytest 250 tests）
    ├── conftest.py                  # 共享 fixtures
    ├── __init__.py
    ├── unit/                        # 10 模块测试
    │   ├── test_safe_json.py
    │   ├── test_safety.py
    │   ├── test_box_model.py
    │   ├── test_history.py
    │   ├── test_file_ops.py
    │   ├── test_theme_manager.py
    │   ├── test_trash_index.py
    │   ├── test_animation_guard.py
    │   ├── test_config_migration.py
    │   └── test_config_service.py
    └── integration/                 # （规划中）

docs/
└── index.md                        # 用户手册
```

## 模块职责

### main.py
- 职责：Qt App 初始化、配置迁移、StyleHelper 主题设置、DesktopManager 启动
- 调用：`box_model.load_app_settings()` → `config_migration.check_and_migrate()` → `StyleHelper.set_theme()` → `DesktopManager()`
- 关键入口：`main()`

### core/animation_guard.py (~43 行)
- 类：`AnimationGuard`
- 职责：动画防重入保护层（令牌锁 `acquire/release` + 排队状态 `pending/pop_pending`）
- 被调用：fold_box_state.py, fold_box.py, fold_box_drawer.py

### core/autostart.py (~54 行)
- 函数：`build_startup_command()`, `is_autostart_enabled()`, `set_autostart_enabled()`
- 职责：生成当前运行形态的启动命令，并管理当前用户 `HKCU\\...\\Run` 注册表项
- 被调用：settings_layout.py, dialog_manager.py

### src/version.py (~6 行)
- 应用版本以 `src/version.py` 的 `__version__` 为准。构建时同步根目录及发布目录的 `VERSION`。只同步根目录可运行 `python scripts/build_release.py --sync-version`。
- 职责：版本号单源 + PyInstaller 兼容
- 被调用：main.py, config_migration.py, fold_box_operations.py, dialog_manager.py, settings_dialog.py, tray_manager.py, startup_manager.py

### core/box_model.py (333 行)
- 类：`BoxPosition`, `BoxSize`, `BoxConfig`, `BoxesConfig`
- 函数：`load_boxes_config()`, `save_boxes_config()`, `ensure_box_directories()`, `build_initial_box_configs()`, `load_app_settings()`, `save_app_settings()`
- 约束：缺失配置保持为空，首次向导或用户显式恢复时才生成四个推荐盒子，不隐式创建收件箱。
- 职责：数据模型定义 + JSON 序列化/反序列化；BoxConfig.icon_size（可空=继承全局）逐盒图标密度；全局键含 title_opacity_ratio（标题透明度独立系数），死键/假开关已于 2026-09-16 清除
- 被调用：desktop_layer.py, fold_box.py, config_migration.py

### core/config_migration.py (115 行)
- 函数：`check_and_migrate()` — 备份→补齐缺失字段→保存，保留历史盒子目录、尺寸、位置和视图状态
- 内部函数：`_backup()`, `_migrate_settings()`, `_migrate_boxes()`（boxes schema 8：逐盒补 icon_size=None）
- 被调用：main.py

### core/file_ops.py (162 行)
- 函数：`move_to_box()`, `safe_move_to_desktop()`, `move_to_pending()`, `safe_copy()`, `move_to_trash()`, `safe_rename()`
- 所有函数返回 `(bool, str)` 元组
- 依赖：`safety.generate_safe_path()`
- 被调用：fold_box.py, desktop_layer.py

### core/history.py (38 行)
- 函数：`load_history()`, `append_history()`
- 常量：`MAX_HISTORY = 200`
- 数据：`data/history.json`
- 被调用：desktop_layer.py

### core/safe_json.py (35 行)
- 函数：`load_json()`, `save_json()` — 原子写入（tmp + rename）
- 被调用：全项目 JSON 读写皆通过此处

### core/safety.py (37 行)
- 函数：`generate_safe_path()`, `is_safe_path()`
- 常量：`_PROTECTED_DIRS`（系统目录黑名单）
- 被调用：file_ops.py, config_migration.py

### core/theme_manager.py (127 行)
- 类：`ThemeConfig`（dataclass，含 17 个样式参数）
- 函数：`get_theme()`, `apply_theme()` — 深拷贝覆盖强调色
- 常量：`THEMES`（4 套预设）
- 被调用：style_helper.py

### core/box_rules.py (189 行)
- 常量：`TYPE_RULES`/`TYPE_RULE_IDS`（word/pdf/image/game/tool 等 11 类），`KEYWORD_PREFIX("kw:")`、`PROG_PREFIX("prog:")`
- 函数：`match_rules(path, rule_ids) -> Set[str]`（OR 语义，.lnk 解析目标）
- 被调用：desktop_scanner.py

### core/protection.py (160 行)
- 函数：`single_instance_check()`, `machine_binding_check()`, `integrity_check()`（main.py 启动前置；Qt 不可用时不弹窗）
- 被调用：main.py

### core/trash_index.py (62 行)、core/shortcut_ops.py (62 行)
- trash_index：软件回收站索引追加；shortcut_ops：pywin32 快捷方式创建
- 被调用：file_service.py / fold_box_interaction.py

### services/config_service.py (100 行)
- 类：`ConfigService` — `request_save()` 800ms 防抖、`save_immediate()`、`update_box_position/setting`
- 被调用：desktop_layer.py（各处状态变更统一走防抖保存）

### services/file_service.py (213 行)
- 类：`FileService` — 单文件 `(ok,msg)` 操作 + `_run_many` 批量聚合（`_defer_refresh` 抑制逐次刷新）；move/copy/delete/pending 各含 many 变体
- 被调用：desktop_layer.py、fold_box_operations.py

### services/desktop_scanner.py (250 行)
- 类：`DesktopScanner`、`ConflictEntry`、`ScanResult`；`conflict_signature()`（扩展名稳定键）
- 职责：定时扫描桌面 → 规则匹配 → 唯一命中安全移动 / 多盒命中冲突队列（按路径去重）/ 已记住归属（`remembered`）直接路由
- 被调用：desktop_layer.py（`_sync_scanner` 装配）

### services/filing_feedback.py (57 行)
- 类：`FilingSummary`（moved/conflicts/skipped）、`UndoStack`（deque 上限 20）
- 被调用：desktop_scanner.py

### services/history_service.py (21 行)、services/shortcut_service.py (16 行)
- 薄封装：history.append / shortcut 创建委托 core
- 被调用：file_service.py、fold_box_operations.py

### desktop/desktop_guard.py (214 行)
- 类：`DesktopGuard` — Win+D 检测（`is_active()` SPI_GETSHOWDESKTOP 0x1002，未文档化）+ 会话期 watchdog（`_box_is_hidden` 三重判断 + `_recover_hidden_boxes_over_desktop`）
- 被调用：desktop_layer.py

### desktop/desktop_utils.py (160 行)
- 函数：Progman/WorkerW 查找、SetParent、screen_to_workerw / workerw_to_screen 坐标转换
- 被调用：fold_box_window_host.py、box_visibility_manager.py

### ui/style_helper.py (~636 行)
- 类：`StyleHelper`（静态方法）
- 职责：集中管理主题感知 QSS、标题栏控制状态、空状态、拖放提示和菜单状态样式
- 方法：`set_theme()`, `title_bar_style()`, `title_control_button_style()`, `title_count_badge_style()`, `content_area_style()`, `list_widget_style()` 等
- 被调用：desktop_layer.py, fold_box.py, file_grid.py 等

### ui/desktop_layer.py (~674 行)
- 类：`DesktopManager`
- 职责：管理器（生命周期/系统托盘/配置保存/Z序/全局设置）
- 调用：box_model, file_ops, history, config_migration, fold_box, style_helper, paths, setup_wizard, settings_dialog, emergency_panel, layout_presets

### ui/setup_wizard.py (~234 行)
- 类：`SetupWizard(QDialog)`
- 职责：首次启动设置向导（存储、推荐/自定义盒子、显示、Z序、主题）；推荐设置生成四个默认盒子且不创建收件箱。

### installer/DesktopFoldBox.iss
- 职责：Inno Setup 当前用户安装器；安装程序文件、创建快捷方式并注册卸载入口，不删除用户配置和盒子数据。

### scripts/build_release.py
- 职责：读取集中版本号，构建绿色版、版本隔离发布目录、Portable ZIP，并在检测到 `ISCC.exe` 时生成安装包。
- 调用：style_helper

### ui/settings_dialog.py (~575 行)
- 类：`SettingsDialog(QDialog)` — 左导航 5 分页（显示/交互/收纳/存储/高级）+ 未保存提示 + 分页头说明 + 设置搜索（settings_search.py）+ 恢复默认
- 类：`SettingsDialog(QDialog)`
- 职责：完整设置对话框（60+ 配置项：主题/透明度/图标/抽屉/收件箱/废纸篓）
- 调用：style_helper, box_model, config_migration, setup_wizard, layout_presets

### ui/emergency_panel.py (~108 行)
- 类：`EmergencyPanel(QDialog)`
- 职责：启动救命控制面板（托盘不可用时恢复）
- 调用：style_helper

### ui/fold_box.py (~590 行)
- 类：`FoldBox(QWidget)`
- 职责：独立顶层窗口盒子（组合 7 Helper，保留公开转发 façade），协调拖放提示、新建淡入和主题过渡
- 调用：box_model, file_ops, shortcut_ops, style_helper, folder_drop_dialog, fold_box_title_bar, fold_box_drawer, fold_box_state, fold_box_interaction, fold_box_operations, fold_box_z_order, fold_box_view, fold_box_window_host

### ui/fold_box_drawer.py (~398 行)
- 类：`FoldBoxDrawerHelper`
- 职责：统一展开/收起几何动画的时长、缓动、中断与完成回调；处理显示形态切换（box/drawer）、视图状态（capsule/drawer/panel）和边缘吸附
- 调用：style_helper

### ui/fold_box_state.py (~459 行)
- 类：`FoldBoxStateMachine`
- 纯函数：`compute_fit_size()`（按内容推导盒子宽高，与 file_grid 栅格算式同源）、`toolbar_should_show()`（工具栏悬停显隐判定）
- 职责：统一状态机（dispatch/apply_state）、最终意图状态队列、折叠/展开几何管理、自动折叠定时器、完成驱动的动画锁、防抖保存
- 调用：style_helper

### ui/fold_box_interaction.py (~618 行)
- 类：`FoldBoxInteractionHelper`
- 职责：鼠标事件处理、缩放边缘检测、文件拖放与反馈、右键菜单构建（含"盒子形态"四项与"图标大小"逐盒子菜单）、吸附逻辑
- 调用：file_ops, shortcut_ops, style_helper, folder_drop_dialog

### ui/fold_box_operations.py (~558 行)
- 类：`FoldBoxOperationsHelper`
- 职责：盒子重命名（目标文件夹已存在时直接切换显示该文件夹，不搬目录、不覆盖、不删原目录；目录不存在时才改名或新建）、锁定、隐藏、主题感知透明度（title_opacity_ratio 独立系数 + 激活态衰减）、图标大小逐盒设置、适应内容大小（宽高联算）、颜色设置、尺寸重置和主题内容刷新
- 调用：style_helper, fold_box_state

### ui/fold_box_z_order.py (~155 行)
- 类：`FoldBoxZOrderHelper`
- 职责：Z序管理（smart/floating/desktop）、置底定时器、Win32 SetWindowPos 调用
- 调用：ctypes.windll, QTimer

### ui/fold_box_view.py (~289 行)
- 类：`FoldBoxViewHelper`
- 职责：盒子 UI 构建、纯视觉效果、拖放提示、透明度与主题过渡动画；唯一圆角轮廓（`frame_rect`/`frame_path`）与预乘离屏背景合成
- 调用：fold_box_title_bar, style_helper

### ui/fold_box_window_host.py (~132 行)
- 类：`FoldBoxWindowHostHelper`
- 职责：窗口属性、Win32 消息转发、WorkerW 挂载、屏幕坐标转换
- 调用：constants, desktop_utils, ctypes

### ui/folder_drop_dialog.py (~44 行)
- 类：`FolderDropDialog(QDialog)`
- 职责：文件夹拖入选择对话框（移动/创建快捷方式）
- 调用：style_helper

### ui/fold_box_title_bar.py (~255 行)
- 类：`FoldBoxTitleBar(QWidget)`
- 职责：盒子标题栏（矢量折叠/固定图标、名称、数量徽标、主题刷新）；自绘装饰经 `_clip_path()` 裁在整盒圆角内
- 调用：style_helper

### ui/file_grid.py (~609 行)
- 类：`DraggableListWidget(QListWidget)`, `FileGrid(QWidget)`
- 职责：确定性目录渲染、显示上限与计数、空状态、多选（ExtendedSelection）与批量信号、图标 LRU 与栅格缓存、主题刷新和拖拽交互

### ui/file_grid_menu.py (~239 行)
- 类：`FileGridMenu`
- 职责：文件右键菜单动作（多选时禁用单目标项、批量动作发路径列表）、主题感知样式和 Qt 标准系统图标
- 调用：style_helper

### ui/conflict_batch_dialog.py (~82 行)
- 类：`ConflictBatchDialog(BaseManagerDialog)`
- 职责：待分类冲突文件批量归类；每行可选“记住该类型”，collect_choices 返回 (路径, 盒子名, 是否记住)
- 调用：base_dialog, desktop_scanner.conflict_signature

### ui/dialog_manager.py (~314 行)
- 类：`DialogManager` — 设置保存链路、关于、新建盒子、批量冲突分发、统一退出流程
- 调用：box_model, conflict_batch_dialog, auto_filing_widget（经 settings_dialog）

### ui/tray_manager.py (~187 行)
- 类：`TrayManager` — 托盘图标/菜单/气泡反馈、撤销最近归纳入口、状态总览复用盒子缓存
- 调用：style_helper, version

### ui/startup_manager.py (~232 行)
- 类：`StartupManager` — startup_reveal（layout_ms/show_ms 分段计时）、启动布局（普通启动只纠偏不重排）、首启向导、EmergencyPanel 兜底
- 调用：emergency_panel, setup_wizard, box_model

### ui/box_arrange_manager.py (~137 行)
- 类：`BoxArrangeManager` — 自动排布/布局预设
- 被调用：desktop_layer.py

### ui/box_visibility_manager.py (~187 行)
- 类：`BoxVisibilityManager` — 显示/隐藏/临时显示/Z 序联动、隐藏盒子子菜单
- 调用：desktop_utils（find_workerw）
- 被调用：desktop_layer.py

### ui/auto_filing_widget.py (~179 行)
- 类：`AutoFilingSettingsWidget`/`_BoxFilingPanel` — 总开关 + 每盒规则（类型/关键字/程序名）+ 已记住归属查看与清除
- 调用：box_rules, style_helper

### utils/paths.py (31 行)
- 函数：`safe_join()`, `get_config_path()`, `get_data_path()`
- 常量：`PROJECT_ROOT`

### utils/logger.py (31 行)
- 函数：`setup_logging()` — 文件+控制台，UTF-8

## 调用关系图

```
main.py
  └── config_migration.check_and_migrate()
  └── StyleHelper.set_theme()
  └── DesktopManager (desktop_layer.py)
        ├── load_boxes_config() / load_app_settings()
        ├── SetupWizard / SettingsDialog / EmergencyPanel
        │     └── PRESETS [from layout_presets.py]
        ├── FoldBox × N (fold_box.py)
        │     ├── FoldBoxDrawerHelper (fold_box_drawer.py)
        │     ├── FoldBoxStateMachine (fold_box_state.py)
        │     ├── FoldBoxInteractionHelper (fold_box_interaction.py)
        │     ├── FoldBoxOperationsHelper (fold_box_operations.py)
        │     ├── FoldBoxZOrderHelper (fold_box_z_order.py)
        │     ├── FoldBoxViewHelper (fold_box_view.py)
        │     ├── FoldBoxWindowHostHelper (fold_box_window_host.py)
        │     ├── FoldBoxTitleBar [from fold_box_title_bar.py]
        │     ├── FolderDropDialog [from folder_drop_dialog.py]
        │     ├── move_to_box() [file_ops → safety.generate_safe_path]
        │     ├── create_shortcut() [shortcut_ops → pywin32]
        │     └── save_boxes_config() [box_model → safe_json]
        ├── safe_move_to_desktop() / move_to_pending()
        ├── append_history()
        └── save_app_settings()
```

## 关键数据流

1. **启动**: main.py → check_and_migrate() → StyleHelper.set_theme() → DesktopManager()
2. **配置**: config/settings.json ⇄ box_model.load/save_app_settings()
3. **文件**: 用户拖入 → FoldBox.dropEvent → file_ops.move_to_box → 更新 FileGrid
4. **历史**: 操作 → history.append_history → data/history.json
5. **废纸篓**: 删除 → trash_index.append_record → JSON

## 高风险区域

- `fold_box_state.py` 动画状态机（`AnimationGuard` 已封装三锁互锁，`src/core/animation_guard.py`）
- `fold_box_interaction.py` 右键菜单/拖放/缩放（桌面多盒子碰撞）
- `desktop/desktop_guard.py` Win+D 检测（`SPI_GETSHOWDESKTOP`）
- `window_embed.py` WorkerW 嵌入（Qt 渲染不兼容，已弃用）


## 桌面工作台

| 模块 | 职责 |
| --- | --- |
| `src/desktop/global_hotkeys.py` | 注册 Windows 全局快捷键 |
| `src/services/desktop_scanner.py`、`scan_scheduler.py` | 扫描与归纳、监听与防抖、后台任务与取消 |
| `src/ui/app_shutdown.py` | 停止提交任务，等待后台任务完成并保存退出状态 |
| `src/ui/auto_filing_widget.py`、`filing_preview.py` | 编辑全局排除和盒子规则、后台试运行 |
| `src/ui/box_search.py`、`box_portal.py` | 跨盒拼音搜索、配置外部目录映射 |
| `src/ui/grid_interaction.py`、`thumbnail_cache.py` | 文件预览、内联重命名、异步缩略图 |
| `src/ui/screen_layouts.py`、`desktop_view_state.py` | 按显示器拓扑保存布局、刷新并保留折叠状态 |
| `src/ui/setup_wizard_style.py` | 首次启动向导样式 |
| `src/core/config_bundle.py` | 导出配置、启动时恢复、隔离失败的恢复包 |
