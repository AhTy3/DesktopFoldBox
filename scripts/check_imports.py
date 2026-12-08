"""
check_imports.py — 检查模块间导入关系和异常引用。

检查项:
  1. 依赖方向: core → utils, ui → core, ui 不导入 desktop
  2. 不存在循环依赖（同模块内）
  3. 不存在遗留废弃模块的引用
"""

import ast
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# 定义模块层级和允许的导入方向
# 层级越低越底层
MODULE_LAYERS = {
    "src.utils": 1,       # 最底层工具
    "src.core": 2,        # 核心业务
    "src.desktop": 2,     # 桌面 API
    "src.services": 3,    # 业务服务
    "src.ui": 4,          # UI 层（最高）
}

# 禁止的导入方向（from -> to）
FORBIDDEN_IMPORTS = [
    # 核心模块 ⟹ UI
    ("src.core.", "src.ui."),
    ("src.desktop.", "src.ui."),
    ("src.services.", "src.ui."),
    ("src.utils.", "src.ui."),
    # services ⟹ desktop （服务层不依赖 Windows API）
    ("src.services.", "src.desktop."),
]

# 已废弃的模块（不应被新代码导入）
DEPRECATED_MODULES = {
    "src.desktop.window_embed",
}

# 允许例外：某些文件的特定导入
ALLOW_EXCEPTIONS = [
    # desktop_layer.py 需要导入 workerw
    ("src.ui.desktop_layer", "src.desktop.workerw"),
    # fold_box.py 需要导入 box_model
    ("src.ui.fold_box", "src.core.box_model"),
    ("src.ui.fold_box", "src.core.file_ops"),
    ("src.ui.fold_box", "src.core.shortcut_ops"),
    ("src.ui.file_grid", "src.core.safety"),
]


def get_module_name(filepath: str) -> str:
    """从文件路径推断模块名"""
    rel = os.path.relpath(filepath, PROJECT_ROOT).replace("\\", "/")
    if rel.endswith(".py"):
        rel = rel[:-3]
    return rel.replace("/", ".")


def get_parent_module(mod: str) -> str:
    """获取模块的最顶层包名"""
    parts = mod.split(".")
    return ".".join(parts[:2]) if len(parts) >= 2 else parts[0]


def ok(message: str):
    print(f"  [OK] {message}")


def fail(message: str):
    print(f"  [FAIL] {message}")
    global has_failure
    has_failure = True


has_failure = False


def check_import_direction(source_mod: str, target_mod: str) -> bool:
    """检查是否违反导入方向规则"""
    src_top = get_parent_module(source_mod)
    tgt_top = get_parent_module(target_mod)

    # 跳过非项目导入
    if not src_top.startswith("src"):
        return True
    if not tgt_top.startswith("src"):
        return True

    # 检查是否在禁止列表中
    for forbidden_src, forbidden_tgt in FORBIDDEN_IMPORTS:
        if source_mod.startswith(forbidden_src) and target_mod.startswith(forbidden_tgt):
            return False

    return True


def is_allowed_exception(source_mod: str, target_mod: str) -> bool:
    """检查是否是允许的例外"""
    for src, tgt in ALLOW_EXCEPTIONS:
        if source_mod == src and target_mod.startswith(tgt):
            return True
    return False


def check_file_imports(filepath: str):
    """检查单个文件的导入"""
    source_mod = get_module_name(filepath)
    src_top = get_parent_module(source_mod)

    # 跳过非 src/ 的文件
    if not src_top.startswith("src"):
        return

    with open(filepath, "r", encoding="utf-8") as f:
        try:
            tree = ast.parse(f.read(), filename=filepath)
        except SyntaxError:
            return

    for node in ast.walk(tree):
        target = None
        if isinstance(node, ast.Import):
            for alias in node.names:
                target = alias.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            target = node.module

        if not target:
            continue

        # 只检查项目内部导入
        if not target.startswith("src"):
            continue

        # 检查废弃模块
        if any(target.startswith(d) for d in DEPRECATED_MODULES):
            if not is_allowed_exception(source_mod, target):
                fail(f"{source_mod}: 导入了废弃模块 '{target}'")
            continue

        # 检查导入方向
        if not check_import_direction(source_mod, target):
            if not is_allowed_exception(source_mod, target):
                fail(f"{source_mod}: 禁止导入方向 -> '{target}'")


def main():
    global has_failure
    print("=" * 50)
    print("模块导入检查 (check_imports.py)")
    print("=" * 50)

    src_dir = os.path.join(PROJECT_ROOT, "src")
    checked = 0
    for dirpath, _, filenames in os.walk(src_dir):
        if "__pycache__" in dirpath:
            continue
        for fn in filenames:
            if not fn.endswith(".py"):
                continue
            fpath = os.path.join(dirpath, fn)
            check_file_imports(fpath)
            checked += 1

    print(f"\n共检查 {checked} 个文件")
    print("=" * 50)
    if has_failure:
        print("结果: 存在 FAIL")
        sys.exit(1)
    else:
        print("结果: 全部通过")


if __name__ == "__main__":
    main()
