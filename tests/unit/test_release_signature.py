from scripts.build_release import copy_portable, ensure_executable_signature
from scripts.generate_signature import calculate_sha256


def test_release_pipeline_generates_executable_sidecar(tmp_path):
    exe = tmp_path / "DesktopFoldBox.exe"
    exe.write_bytes(b"fake executable")

    sidecar = ensure_executable_signature(tmp_path)

    assert sidecar == exe.with_name("DesktopFoldBox.exe.sha256")
    assert sidecar.read_text(encoding="ascii").strip() == calculate_sha256(exe)


def test_portable_copy_preserves_executable_sidecar(tmp_path):
    source = tmp_path / "dist"
    target = tmp_path / "portable" / "DesktopFoldBox"
    source.mkdir()
    exe = source / "DesktopFoldBox.exe"
    exe.write_bytes(b"fake executable")
    ensure_executable_signature(source)

    copy_portable(source, target)

    copied_exe = target / exe.name
    copied_sidecar = target / (exe.name + ".sha256")
    assert copied_exe.is_file()
    assert copied_sidecar.read_text(encoding="ascii").strip() == calculate_sha256(copied_exe)
