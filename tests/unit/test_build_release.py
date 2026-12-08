import subprocess
import sys
from pathlib import Path

import hashlib

import pytest

from scripts.build_release import (
    validate_release_assets,
    verify_checksum_manifest,
    write_release_docs,
    write_checksums,
)


ROOT = Path(__file__).resolve().parents[2]


def test_build_release_script_can_start_as_direct_cli():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_release.py"), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert "--skip-pyinstaller" in result.stdout
    assert "--portable-only" in result.stdout


def test_release_docs_and_checksums_include_required_assets(tmp_path):
    portable_zip = tmp_path / "DesktopFoldBox_Portable.zip"
    installer = tmp_path / "DesktopFoldBox_Setup.exe"
    portable_zip.write_bytes(b"portable")
    installer.write_bytes(b"installer")

    write_release_docs(tmp_path, "1.2.3")
    write_checksums(tmp_path, [portable_zip, installer])

    assert (tmp_path / "LICENSE").is_file()
    assert (tmp_path / "CHANGELOG.md").is_file()
    assert (tmp_path / "VERSION").read_text(encoding="utf-8").strip() == "1.2.3"
    checksum = (tmp_path / "checksum.txt").read_text(encoding="utf-8")
    assert "DesktopFoldBox_Portable.zip" in checksum
    assert "DesktopFoldBox_Setup.exe" in checksum


def _make_valid_release(tmp_path):
    write_release_docs(tmp_path, "1.2.3")
    portable_dir = tmp_path / "portable" / "DesktopFoldBox"
    installer_dir = tmp_path / "installer"
    portable_dir.mkdir(parents=True)
    installer_dir.mkdir()
    exe = portable_dir / "DesktopFoldBox.exe"
    exe.write_bytes(b"portable executable")
    exe.with_name(exe.name + ".sha256").write_text(
        hashlib.sha256(exe.read_bytes()).hexdigest(), encoding="ascii"
    )
    portable_zip = tmp_path / "DesktopFoldBox_1.2.3_Windows_x64_Portable.zip"
    installer = installer_dir / "DesktopFoldBox_Setup_v1.2.3.exe"
    portable_zip.write_bytes(b"portable archive")
    installer.write_bytes(b"installer")
    write_checksums(tmp_path, [portable_zip, installer])


def test_release_asset_contract_is_re_verifiable(tmp_path):
    _make_valid_release(tmp_path)

    validate_release_assets(tmp_path, "1.2.3")
    verify_checksum_manifest(tmp_path)


def test_checksum_manifest_rejects_tampered_asset(tmp_path):
    _make_valid_release(tmp_path)
    (tmp_path / "installer" / "DesktopFoldBox_Setup_v1.2.3.exe").write_bytes(
        b"tampered installer"
    )

    with pytest.raises(ValueError, match="校验失败"):
        verify_checksum_manifest(tmp_path)


def test_checksum_manifest_rejects_path_escape(tmp_path):
    (tmp_path / "checksum.txt").write_text(
        "0" * 64 + "  ../outside.exe\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="路径越界"):
        verify_checksum_manifest(tmp_path)


def test_release_asset_contract_requires_installer_by_default(tmp_path):
    _make_valid_release(tmp_path)
    (tmp_path / "installer" / "DesktopFoldBox_Setup_v1.2.3.exe").unlink()

    with pytest.raises(FileNotFoundError, match="安装包"):
        validate_release_assets(tmp_path, "1.2.3")


def test_installer_source_recursively_copies_executable_sidecar():
    script = (ROOT / "installer" / "DesktopFoldBox.iss").read_text(encoding="utf-8")

    assert 'Source: "{#SourceDir}\\*"' in script
    assert "recursesubdirs" in script
