import sys

from scripts import run_verify


def test_pytest_command_prefers_installed_launcher(monkeypatch):
    monkeypatch.setattr(run_verify.shutil, "which", lambda _name: r"D:\Python\Scripts\pytest.exe")

    command = run_verify.pytest_command()

    assert command[0].endswith("pytest.exe")
    assert command[1:] == run_verify.PYTEST_ARGS


def test_pytest_command_falls_back_to_current_interpreter(monkeypatch):
    monkeypatch.setattr(run_verify.shutil, "which", lambda _name: None)

    command = run_verify.pytest_command()

    assert command[:3] == [sys.executable, "-m", "pytest"]
