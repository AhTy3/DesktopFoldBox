import hashlib
from pathlib import Path

from src.core import protection


def _write_signature(exe, digest):
    exe.with_name(exe.name + ".sha256").write_text(digest, encoding="utf-8")


def test_integrity_check_accepts_matching_sidecar(tmp_path, monkeypatch):
    exe = tmp_path / "DesktopFoldBox.exe"
    exe.write_bytes(b"valid executable")
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    _write_signature(exe, digest)
    monkeypatch.setattr(protection.sys, "executable", str(exe))
    monkeypatch.setattr(protection.sys, "frozen", True, raising=False)

    assert protection.integrity_check(str(tmp_path)) is True


def test_integrity_check_rejects_tampered_executable(tmp_path, monkeypatch):
    exe = tmp_path / "DesktopFoldBox.exe"
    exe.write_bytes(b"original executable")
    _write_signature(exe, hashlib.sha256(exe.read_bytes()).hexdigest())
    exe.write_bytes(b"tampered executable")
    monkeypatch.setattr(protection.sys, "executable", str(exe))
    monkeypatch.setattr(protection.sys, "frozen", True, raising=False)
    monkeypatch.setattr(protection, "_win32_message_box", lambda *args: 0)

    assert protection.integrity_check(str(tmp_path)) is False


def test_integrity_check_rejects_missing_sidecar_in_frozen_runtime(tmp_path, monkeypatch):
    exe = tmp_path / "DesktopFoldBox.exe"
    exe.write_bytes(b"unsigned executable")
    monkeypatch.setattr(protection.sys, "executable", str(exe))
    monkeypatch.setattr(protection.sys, "frozen", True, raising=False)
    monkeypatch.setattr(protection, "_win32_message_box", lambda *args: 0)

    assert protection.integrity_check(str(tmp_path)) is False


def test_integrity_check_skips_missing_sidecar_in_source_runtime(tmp_path, monkeypatch):
    exe = tmp_path / "python.exe"
    exe.write_bytes(b"source runtime")
    monkeypatch.setattr(protection.sys, "executable", str(exe))
    monkeypatch.setattr(protection.sys, "frozen", False, raising=False)

    assert protection.integrity_check(str(tmp_path)) is True


def test_machine_binding_is_removed_from_startup_contract():
    root = Path(__file__).resolve().parents[2]
    main_source = (root / "main.py").read_text(encoding="utf-8")
    protection_source = (root / "src/core/protection.py").read_text(encoding="utf-8")

    assert "machine_binding_check" not in main_source
    assert "machine_binding_check" not in protection_source
    assert "Get-CimInstance Win32_ComputerSystemProduct" not in protection_source
