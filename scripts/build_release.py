"""构建版本隔离的绿色版、压缩包和 Windows 安装包。"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.generate_signature import generate_signature


def find_iscc() -> Path | None:
    candidates = [
        shutil.which("ISCC.exe"),
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ]
    return next((Path(p) for p in candidates if p and Path(p).is_file()), None)


def find_signtool() -> Path | None:
    """Find an explicitly configured or PATH-provided Authenticode signer."""
    configured = os.environ.get("DESKTOPFOLDBOX_SIGNTOOL", "").strip()
    if configured and Path(configured).is_file():
        return Path(configured)
    path = shutil.which("signtool.exe")
    return Path(path) if path else None


def sign_windows_binary(path: Path, *, required: bool = False) -> bool:
    """Sign a release binary when certificate settings are provided.

    The private certificate and password stay outside the repository. Local
    development remains usable when signing tools are not installed.
    """
    certificate = os.environ.get("DESKTOPFOLDBOX_CERTIFICATE", "").strip()
    if not certificate:
        if required:
            raise SystemExit("已要求签名，但未设置 DESKTOPFOLDBOX_CERTIFICATE")
        return False

    signtool = find_signtool()
    if not signtool:
        if required:
            raise SystemExit("已要求签名，但未找到 signtool.exe")
        print("警告: 未找到 signtool.exe，跳过 Authenticode 签名")
        return False

    timestamp = os.environ.get(
        "DESKTOPFOLDBOX_TIMESTAMP_URL",
        "http://timestamp.digicert.com",
    )
    command = [
        str(signtool),
        "sign",
        "/fd", "SHA256",
        "/td", "SHA256",
        "/tr", timestamp,
        "/f", certificate,
    ]
    password = os.environ.get("DESKTOPFOLDBOX_CERTIFICATE_PASSWORD")
    if password:
        command.extend(["/p", password])
    command.append(str(path))
    subprocess.run(command, cwd=ROOT, check=True)
    print(f"Authenticode 签名已生成: {path.name}")
    return True


def copy_portable(source: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)


def ensure_executable_signature(dist_dir: Path) -> Path:
    """Generate and return the sidecar signature for a packaged executable."""
    exe_path = dist_dir / "DesktopFoldBox.exe"
    if not exe_path.is_file():
        raise FileNotFoundError(f"缺少可执行文件: {exe_path}")
    signature_path, _ = generate_signature(exe_path)
    return signature_path


def write_release_docs(release_dir: Path, version: str) -> None:
    release_dir.mkdir(parents=True, exist_ok=True)
    (release_dir / "README.md").write_text(
        f"# DesktopFoldBox {version}\n\n"
        "Windows 桌面绿色版与安装包。\n\n"
        "卸载程序不会删除用户配置、盒子目录或历史记录。\n",
        encoding="utf-8",
    )
    (release_dir / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    for name in ("LICENSE", "CHANGELOG.md"):
        source = ROOT / name
        if source.is_file():
            shutil.copy2(source, release_dir / name)
    (release_dir / "RELEASE_NOTE.md").write_text(
        f"# DesktopFoldBox {version}\n\n"
        "- 提供绿色版目录和 ZIP。\n"
        "- 提供当前用户安装模式，默认无需管理员权限。\n"
        "- 卸载不删除用户数据。\n",
        encoding="utf-8",
    )


def write_checksums(release_dir: Path, assets: list[Path]) -> None:
    """为本次发布资产写入可复验的 SHA-256 清单。"""
    lines = []
    for asset in assets:
        if not asset.is_file():
            continue
        digest = hashlib.sha256(asset.read_bytes()).hexdigest()
        try:
            display_name = asset.relative_to(release_dir)
        except ValueError:
            display_name = Path(asset.name)
        lines.append(f"{digest}  {display_name.as_posix()}")
    (release_dir / "checksum.txt").write_text(
        "\n".join(lines) + ("\n" if lines else ""),
        encoding="utf-8",
    )


def verify_checksum_manifest(release_dir: Path) -> None:
    """Verify every asset listed in checksum.txt against the current bytes."""
    manifest = release_dir / "checksum.txt"
    if not manifest.is_file():
        raise FileNotFoundError(f"缺少 checksum 清单: {manifest}")

    lines = [line.strip() for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        raise ValueError("checksum 清单为空")

    for line in lines:
        try:
            expected, display_name = line.split(maxsplit=1)
        except ValueError as exc:
            raise ValueError(f"checksum 清单格式错误: {line}") from exc
        relative_asset = Path(display_name)
        if relative_asset.is_absolute() or ".." in relative_asset.parts:
            raise ValueError(f"checksum 路径越界: {display_name}")
        asset = release_dir / relative_asset
        if not asset.is_file():
            raise FileNotFoundError(f"checksum 对应资产不存在: {asset}")
        actual = hashlib.sha256(asset.read_bytes()).hexdigest()
        if not hmac.compare_digest(actual, expected.lower()):
            raise ValueError(f"校验失败: {asset}")


def validate_release_assets(
    release_dir: Path,
    version: str,
    *,
    require_installer: bool = True,
) -> None:
    """Validate the minimum user-facing release asset contract."""
    for name in (
        "README.md",
        "VERSION",
        "LICENSE",
        "CHANGELOG.md",
        "RELEASE_NOTE.md",
        "checksum.txt",
    ):
        path = release_dir / name
        if not path.is_file():
            raise FileNotFoundError(f"缺少发布文档: {path}")

    version_text = (release_dir / "VERSION").read_text(encoding="utf-8").strip()
    if version_text != version:
        raise ValueError(f"VERSION 不一致: {version_text} != {version}")

    portable_dir = release_dir / "portable" / "DesktopFoldBox"
    portable_exe = portable_dir / "DesktopFoldBox.exe"
    portable_sidecar = portable_dir / "DesktopFoldBox.exe.sha256"
    if not portable_exe.is_file() or not portable_sidecar.is_file():
        raise FileNotFoundError("绿色版缺少 exe 或完整性 sidecar")

    installer = release_dir / "installer" / f"DesktopFoldBox_Setup_v{version}.exe"
    if require_installer and not installer.is_file():
        raise FileNotFoundError(f"缺少安装包: {installer}")

    verify_checksum_manifest(release_dir)


def validate_no_development_assets(portable_dir: Path) -> None:
    """Reject source and internal development files in a user-facing build."""
    forbidden_names = {"tests", "log", "logs", "skills", ".git", ".codex"}
    for path in portable_dir.rglob("*"):
        if path.is_dir() and path.name.lower() in forbidden_names:
            raise ValueError(f"发布包包含开发目录: {path}")
        if path.is_file() and path.suffix.lower() in {".py", ".pyi", ".pyc"}:
            raise ValueError(f"发布包包含 Python 源码或字节码: {path}")


def make_zip(source: Path, output: Path) -> None:
    if output.exists():
        output.unlink()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in source.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(source.parent))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-pyinstaller", action="store_true")
    parser.add_argument(
        "--portable-only",
        action="store_true",
        help="明确允许只生成绿色版；正式发布默认要求安装包",
    )
    parser.add_argument("--source-dir", type=Path, help="使用已有绿色版目录，跳过默认 dist 路径")
    parser.add_argument("--sync-version", action="store_true", help="Update root VERSION and exit")
    args = parser.parse_args()

    from src.version import __version__

    version_path = ROOT / "VERSION"
    version_text = f"{__version__}\n"
    if not version_path.is_file() or version_path.read_text(encoding="utf-8") != version_text:
        version_path.write_text(version_text, encoding="utf-8")
    if args.sync_version:
        return 0

    dist_dir = (args.source_dir or (ROOT / "dist" / "DesktopFoldBox"))
    if not dist_dir.is_absolute():
        dist_dir = ROOT / dist_dir
    release_dir = ROOT / "release" / f"v{__version__}"
    portable_dir = release_dir / "portable" / "DesktopFoldBox"
    installer_dir = release_dir / "installer"

    if not args.skip_pyinstaller:
        subprocess.run(
            [sys.executable, "-m", "PyInstaller", "-y", "DesktopFoldBox.spec"],
            cwd=ROOT,
            check=True,
        )
    if not dist_dir.is_dir():
        raise SystemExit(f"缺少绿色版构建目录: {dist_dir}")

    sign_requested = bool(os.environ.get("DESKTOPFOLDBOX_CERTIFICATE", "").strip())
    sign_windows_binary(dist_dir / "DesktopFoldBox.exe", required=sign_requested)
    ensure_executable_signature(dist_dir)
    installer_dir.mkdir(parents=True, exist_ok=True)
    copy_portable(dist_dir, portable_dir)
    validate_no_development_assets(portable_dir)
    write_release_docs(release_dir, __version__)
    portable_zip = release_dir / f"DesktopFoldBox_{__version__}_Windows_x64_Portable.zip"
    make_zip(portable_dir, portable_zip)
    release_assets = [portable_zip]

    iscc = find_iscc()
    if iscc:
        subprocess.run(
            [
                str(iscc),
                f"/DAppVersion={__version__}",
                f"/DSourceDir={dist_dir}",
                f"/DOutputDir={installer_dir}",
                str(ROOT / "installer" / "DesktopFoldBox.iss"),
            ],
            cwd=ROOT,
            check=True,
        )
        setup_path = installer_dir / f"DesktopFoldBox_Setup_v{__version__}.exe"
        if setup_path.is_file():
            sign_windows_binary(setup_path, required=sign_requested)
            release_assets.append(setup_path)
        print(f"安装包已生成: {installer_dir}")
    else:
        if not args.portable_only:
            raise SystemExit(
                "未找到 Inno Setup ISCC.exe；正式发布需要安装包，"
                "如仅需绿色版请显式使用 --portable-only。"
            )
        print("警告: 未找到 Inno Setup ISCC.exe，按 --portable-only 仅生成绿色版资产。")

    write_checksums(release_dir, release_assets)
    validate_release_assets(
        release_dir,
        __version__,
        require_installer=not args.portable_only,
    )
    print(f"发布目录: {release_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
