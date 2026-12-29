@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0\.."
where uv >nul 2>&1
if errorlevel 1 (
    echo 请先安装 uv，重开终端后再运行。详见 docs\getting-started.md
    pause
    exit /b 1
)
uv run --locked python scripts/start.py
if errorlevel 1 (
    echo 启动失败。请查看上方信息和 docs\troubleshooting.md
    pause
    exit /b 1
)
endlocal
