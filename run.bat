@echo off
chcp 65001 >nul
title DesktopFoldBox - 桌面折叠收纳盒

set "PROJ_DIR=%~dp0"
cd /d "%PROJ_DIR%"

echo ============================================
echo   DesktopFoldBox
echo   桌面折叠收纳盒
echo ============================================
echo.

:: 检查 Python
where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [错误] 请先安装 Python 3.11+
    pause
    exit /b 1
)

:: 检查依赖
python -c "import PySide6" >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [安装] 安装 PySide6 ...
    pip install -r "%PROJ_DIR%requirements.txt" -i https://pypi.tuna.tsinghua.edu.cn/simple
    if %ERRORLEVEL% neq 0 (
        echo [错误] 依赖安装失败
        pause
        exit /b 1
    )
)

echo [启动] DesktopFoldBox ...
python "%PROJ_DIR%main.py"
if %ERRORLEVEL% neq 0 (
    echo [错误] 退出码: %ERRORLEVEL%
    pause
)
