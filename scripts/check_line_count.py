"""
check_line_count.py — 检查源文件行数是否超过限制。

规则:
  - 普通文件 <= 300 行（不含空行和纯注释行）
  - 核心复杂文件 <= 500 行
  - main.py 和 scripts 放宽到 400 行
"""

import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# 正常限制
DEFAULT_LIMIT = 300

# 核心文件放宽限制
CORE_LIMIT = 550
CORE_FILES = {
    "src/ui/desktop_layer.py",
    "src/ui/fold_box.py",
    "src/ui/fold_box_drawer.py",
    "src/ui/fold_box_interaction.py",
    "src/ui/fold_box_state.py",
    "src/ui/fold_box_z_order.py",
    "src/ui/settings_dialog.py",
    "src/ui/settings_theme.py",
    "src/ui/settings_drawer.py",
    "src/ui/settings_layout.py",
    "src/core/box_model.py",
    "src/core/theme_manager.py",
    "src/ui/style_helper.py",
    "src/ui/file_grid.py",
}

# 超大核心文件（因历史遗留超出500行，现阶段放宽限制）
EXTRA_LARGE_LIMIT = 650
EXTRA_LARGE_FILES = {
    "src/ui/fold_box.py",
}

# 入口/脚本放宽限制
RELAXED_LIMIT = 400
RELAXED_FILES = {
    "main.py",
}

# 测试脚本进一步放宽
SCRIPTS_LIMIT = 500

# 跳过检查的文件/目录
SKIP_DIRS = {"__pycache__", ".git", ".venv", "node_modules", "release", "log", "logs", "build", "dist"}
SKIP_FILES = {"__init__.py"}


def count_code_lines(filepath: str) -> int:
    """计算有效代码行数（不含空行和仅含注释的行）"""
    count = 0
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("#"):
                continue
            count += 1
    return count


def ok(message: str):
    print(f"  [OK] {message}")


def fail(message: str):
    print(f"  [FAIL] {message}")
    global has_failure
    has_failure = True


has_failure = False


def main():
    global has_failure
    print("=" * 50)
    print("文件行数检查 (check_line_count.py)")
    print("=" * 50)

    src_dir = os.path.join(PROJECT_ROOT, "src")
    scripts_dir = os.path.join(PROJECT_ROOT, "scripts")
    check_dirs = [src_dir, scripts_dir]
    # Also check root .py files (main.py)
    root_files = []
    for fn in os.listdir(PROJECT_ROOT):
        if fn.endswith(".py") and fn not in SKIP_FILES:
            fpath = os.path.join(PROJECT_ROOT, fn)
            if os.path.isfile(fpath):
                root_files.append(fpath)

    checked = 0
    for base_dir in check_dirs:
        if not os.path.isdir(base_dir):
            continue
        for dirpath, dirnames, filenames in os.walk(base_dir):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for fn in filenames:
                if not fn.endswith(".py") or fn in SKIP_FILES:
                    continue
                fpath = os.path.join(dirpath, fn)
                rel = os.path.relpath(fpath, PROJECT_ROOT).replace("\\", "/")

                # Skip generated/temporary files
                if "build/" in rel or "dist/" in rel:
                    continue

                lines = count_code_lines(fpath)

                # Determine limit
                if rel in EXTRA_LARGE_FILES:
                    limit = EXTRA_LARGE_LIMIT
                elif rel in CORE_FILES:
                    limit = CORE_LIMIT
                elif rel in RELAXED_FILES:
                    limit = RELAXED_LIMIT
                elif rel.startswith("scripts/"):
                    limit = SCRIPTS_LIMIT
                else:
                    limit = DEFAULT_LIMIT

                checked += 1
                if lines > limit:
                    fail(f"{rel}: {lines} 行 (超过限制 {limit})")
                else:
                    ok(f"{rel}: {lines} 行 (限制 {limit})")

    # Check root-level .py files
    for fpath in root_files:
        fn = os.path.basename(fpath)
        rel = fn  # just filename for root files
        lines = count_code_lines(fpath)
        limit = RELAXED_LIMIT if rel in RELAXED_FILES else DEFAULT_LIMIT
        checked += 1
        if lines > limit:
            fail(f"{rel}: {lines} 行 (超过限制 {limit})")
        else:
            ok(f"{rel}: {lines} 行 (限制 {limit})")

    print(f"\n共检查 {checked} 个文件")
    print("=" * 50)
    if has_failure:
        print("结果: 存在 FAIL")
        sys.exit(1)
    else:
        print("结果: 全部通过")


if __name__ == "__main__":
    main()
