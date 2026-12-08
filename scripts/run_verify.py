"""
run_verify.py — 运行所有验证脚本并汇总结果。

运行顺序:
  1. check_structure.py  — 项目结构检查
  2. check_line_count.py — 文件行数检查
  3. check_imports.py    — 模块导入检查
  4. verify_basic.py     — 冒烟测试
  5. verify_regressions.py — 回归测试

跳过条件:
  - 缺少依赖时跳过对应验证
  - 不阻塞: 一个失败不影响后续执行
"""

import os
import shutil
import subprocess
import sys
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(PROJECT_ROOT, "scripts")

SCRIPTS = [
    ("check_structure.py", "项目结构检查"),
    ("check_line_count.py", "文件行数检查"),
    ("check_imports.py", "模块导入检查"),
    ("verify_basic.py", "冒烟测试"),
    ("verify_ui_construct.py", "UI 构造测试"),
]

# pytest — 以子进程运行确保隔离
PYTEST_ARGS = ["tests", "-q", "--tb=short"]


def pytest_command() -> list[str]:
    """优先使用 pytest 启动器，规避部分 Windows Python -m 退出码异常。"""
    launcher = shutil.which("pytest")
    if launcher:
        return [launcher] + PYTEST_ARGS
    return [sys.executable, "-m", "pytest"] + PYTEST_ARGS


def run_pytest() -> bool:
    """运行 pytest 并返回是否全部通过"""
    print(f"\n{'=' * 50}")
    print("  [pytest] 开始...")
    print(f"{'=' * 50}")
    start = time.time()
    env = os.environ.copy()
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    result = subprocess.run(
        pytest_command(),
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
        env=env,
    )
    elapsed = time.time() - start
    if result.stdout:
        # 只显示摘要行（passed/failed 行）
        for line in result.stdout.splitlines():
            if "passed" in line or "failed" in line or "error" in line:
                print(f"  {line}")
    if result.stderr:
        # pytest stderr 常含重要信息
        for line in result.stderr.splitlines():
            print(f"  [STDERR] {line}")
    if result.returncode == 0:
        print(f"  [pytest] 通过 ({elapsed:.1f}s)")
        return True
    else:
        print(f"  [pytest] 失败，退出码={result.returncode} ({elapsed:.1f}s)")
        return False


def run_script(script_name: str, label: str) -> bool:
    """运行单个脚本，返回是否成功"""
    fpath = os.path.join(SCRIPTS_DIR, script_name)
    if not os.path.isfile(fpath):
        print(f"  [SKIP] {label}: 文件不存在 ({script_name})")
        return True  # skip is not failure

    print(f"\n{'=' * 50}")
    print(f"  [{label}] 开始...")
    print(f"{'=' * 50}")

    start = time.time()
    result = subprocess.run(
        [sys.executable, fpath],
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
    )
    elapsed = time.time() - start

    # 打印输出
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(f"  [STDERR]\n{result.stderr}")

    if result.returncode == 0:
        print(f"  [{label}] 通过 ({elapsed:.1f}s)")
        return True
    else:
        print(f"  [{label}] 失败 ({elapsed:.1f}s)")
        return False


def main():
    print("=" * 50)
    print("DesktopFoldBox 全量验证套件")
    print(f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 50)

    results = []
    total_start = time.time()

    for script_name, label in SCRIPTS:
        success = run_script(script_name, label)
        results.append((label, success))

    # pytest
    py_ok = run_pytest()
    results.append(("pytest", py_ok))

    # 回归测试
    reg_ok = run_script("verify_regressions.py", "回归测试")
    results.append(("回归测试", reg_ok))

    total_elapsed = time.time() - total_start

    print(f"\n\n{'=' * 50}")
    print("汇总结果")
    print(f"{'=' * 50}")
    passed = sum(1 for _, s in results if s)
    failed = sum(1 for _, s in results if not s)
    for label, success in results:
        status = "PASS" if success else "FAIL"
        print(f"  [{status}] {label}")

    print(f"\n通过: {passed}/{len(results)}, 耗时: {total_elapsed:.1f}s")

    if failed > 0:
        print(f"\n警告: {failed} 个检查项未通过")
        sys.exit(1)
    else:
        print("\n所有检查项通过")


if __name__ == "__main__":
    main()
