from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_pyinstaller_spec_uses_supported_optimization_without_legacy_key():
    spec = (ROOT / "DesktopFoldBox.spec").read_text(encoding="utf-8")

    assert "optimize=2" in spec
    assert "pyz = PYZ(a.pure)" in spec
    assert "key=" not in spec


def test_release_pipeline_rejects_development_assets_and_supports_signing():
    source = (ROOT / "scripts/build_release.py").read_text(encoding="utf-8")

    assert "validate_no_development_assets" in source
    assert "DESKTOPFOLDBOX_CERTIFICATE" in source
    assert "signtool.exe" in source
