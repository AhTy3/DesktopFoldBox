"""
check_structure.py — 验证项目结构是否符合模块职责分离规则。

检查项:
  1. 必须存在的目录是否存在
  2. UI 文件是否包含禁止的业务逻辑（core 模块导入检查）
  3. 核心模块是否错误导入了 UI 模块
"""

import ast
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

REQUIRED_DIRS = [
    "src/core",
    "src/desktop",
    "src/services",
    "src/ui",
    "src/utils",
    "config",
    "data",
    "logs",
    "scripts",
]

# UI 文件禁止直接导入的模块（业务层不应被 UI 直接调用）
UI_FORBIDDEN_IMPORTS = {"sqlite3", "subprocess"}

# 业务/核心模块禁止反向导入 UI
CORE_MODULES = {"src.core", "src.desktop", "src.services", "src.utils"}
UI_MODULES = {"src.ui"}


def ok(message: str):
    print(f"  [OK] {message}")


def fail(message: str):
    print(f"  [FAIL] {message}")
    global has_failure
    has_failure = True


has_failure = False


def check_required_dirs():
    print("\n=== 目录结构检查 ===")
    all_ok = True
    for d in REQUIRED_DIRS:
        path = os.path.join(PROJECT_ROOT, d)
        if os.path.isdir(path):
            ok(f"目录存在: {d}")
        else:
            fail(f"缺少目录: {d}")
            all_ok = False
    return all_ok


def _get_module_name(filepath: str) -> str:
    rel = os.path.relpath(filepath, PROJECT_ROOT)
    parts = rel.replace(os.sep, ".").split(".")
    # Remove file extension, keep only package parts
    mod_parts = [p for p in parts if p and p != "py"]
    return ".".join(mod_parts[:-1]) if len(mod_parts) > 1 else mod_parts[0]


def check_ui_imports():
    """检查 UI 文件不包含禁止的业务逻辑"""
    print("\n=== UI 导入检查 ===")
    ui_dir = os.path.join(PROJECT_ROOT, "src", "ui")
    if not os.path.isdir(ui_dir):
        fail("src/ui 目录不存在，跳过检查")
        return

    for fn in sorted(os.listdir(ui_dir)):
        if not fn.endswith(".py"):
            continue
        fpath = os.path.join(ui_dir, fn)
        with open(fpath, "r", encoding="utf-8") as f:
            try:
                tree = ast.parse(f.read(), filename=fpath)
            except SyntaxError as e:
                fail(f"{fn}: 语法错误 {e}")
                continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top in UI_FORBIDDEN_IMPORTS:
                        fail(f"{fn}: 禁止导入 '{alias.name}'")
                        break
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    top = node.module.split(".")[0]
                    if top in UI_FORBIDDEN_IMPORTS:
                        fail(f"{fn}: 禁止导入 '{node.module}'")
                        break

    # Check for hardcoded color/style strings (heuristic)
    for fn in sorted(os.listdir(ui_dir)):
        if not fn.endswith(".py"):
            continue
        fpath = os.path.join(ui_dir, fn)
        with open(fpath, "r", encoding="utf-8") as f:
            content = f.read()
        lines = content.split("\n")
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            # Skip comment-only lines
            if stripped.startswith("#"):
                continue
            # Flag hardcoded QSS colors outside StyleHelper
            if "setStyleSheet" in stripped and ("#" in stripped or "rgba" in stripped):
                # Allow StyleHelper calls
                if "StyleHelper." not in stripped:
                    fail(f"{fn}:{i} 疑似硬编码样式 (setStyleSheet 中直接使用颜色值)")
                    break  # one warning per file is enough


def check_core_reverse_imports():
    """检查核心模块不反向导入 UI 模块"""
    print("\n=== 核心模块反向导入检查 ===")
    src_dir = os.path.join(PROJECT_ROOT, "src")
    for dirpath, _, filenames in os.walk(src_dir):
        if "__pycache__" in dirpath:
            continue

        # 判断当前目录归属哪个模块
        rel = os.path.relpath(dirpath, src_dir).replace(os.sep, ".")
        current_mod = f"src.{rel}" if rel != "." else "src"

        is_core = any(current_mod.startswith(c) for c in CORE_MODULES)
        if not is_core:
            continue

        for fn in filenames:
            if not fn.endswith(".py"):
                continue
            fpath = os.path.join(dirpath, fn)
            with open(fpath, "r", encoding="utf-8") as f:
                try:
                    tree = ast.parse(f.read(), filename=fpath)
                except SyntaxError:
                    continue

            for node in ast.walk(tree):
                target = None
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        target = alias.name
                elif isinstance(node, ast.ImportFrom) and node.module:
                    target = node.module

                if target:
                    if any(target.startswith(u) for u in UI_MODULES):
                        fail(f"{os.path.join(rel, fn)}: 核心模块反向导入了 UI '{target}'")


def main():
    print("=" * 50)
    print("项目结构检查 (check_structure.py)")
    print("=" * 50)

    check_required_dirs()
    check_ui_imports()
    check_core_reverse_imports()

    print("\n" + "=" * 50)
    if has_failure:
        print("结果: 存在 FAIL")
        sys.exit(1)
    else:
        print("结果: 全部通过")


if __name__ == "__main__":
    main()
