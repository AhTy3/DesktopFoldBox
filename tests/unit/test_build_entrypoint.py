from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_windows_build_entrypoint_delegates_to_release_pipeline():
    content = (ROOT / "build.bat").read_text(encoding="utf-8")

    assert "python scripts/build_release.py" in content
    assert "python -m PyInstaller --noconfirm --clean DesktopFoldBox.spec" not in content
