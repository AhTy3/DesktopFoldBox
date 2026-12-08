@echo off
chcp 65001 >nul
setlocal

echo ==========================
echo DesktopFoldBox Build
echo ==========================

cd /d %~dp0

python -m pip install -r requirements.txt
if errorlevel 1 exit /b 1

python -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo Installing PyInstaller...
    pip install pyinstaller
)

if not exist DesktopFoldBox.spec (
    echo ERROR: missing spec file
    pause
    exit /b 1
)

if exist dist rmdir /s /q dist
if exist build rmdir /s /q build

rem Delegate the complete build and release flow to the single release entrypoint.
python scripts/build_release.py

if errorlevel 1 (
    echo BUILD FAILED
    pause
    exit /b 1
)

echo BUILD SUCCESS
pause