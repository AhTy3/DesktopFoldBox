"""
generate_signature — PyInstaller 构建后处理

计算 DesktopFoldBox.exe 的 SHA256，写入 {exe}.sha256 校验值文件（不是发布者数字签名）。
用于 integrity_check 在启动时验证 exe 完整性。

用法:
    python scripts/generate_signature.py [exe路径]

默认路径: dist/DesktopFoldBox/DesktopFoldBox.exe
"""

import hashlib
import os
import sys
from pathlib import Path


def calculate_sha256(file_path: str | os.PathLike[str]) -> str:
    """Calculate the SHA-256 digest of a file."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(path)

    sha = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha.update(chunk)
    return sha.hexdigest()


def generate_signature(exe_path: str | os.PathLike[str]) -> tuple[Path, str]:
    """在可执行文件旁写入 SHA-256 校验值 sidecar。"""
    path = Path(exe_path)
    digest = calculate_sha256(path)
    sig_path = path.with_name(path.name + ".sha256")
    sig_path.write_text(digest + "\n", encoding="ascii")
    return sig_path, digest


def main() -> None:
    if len(sys.argv) > 1:
        exe_path = sys.argv[1]
    else:
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        exe_path = os.path.join(project_root, "dist", "DesktopFoldBox", "DesktopFoldBox.exe")

    if not os.path.isfile(exe_path):
        print(f"[ERROR] 找不到文件: {exe_path}")
        sys.exit(1)

    sig_path, digest = generate_signature(exe_path)

    print(f"[OK] SHA256 校验值已生成: {sig_path}")
    print(f"     {digest}")


if __name__ == "__main__":
    main()
