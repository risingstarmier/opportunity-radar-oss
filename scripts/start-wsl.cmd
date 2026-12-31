@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
rem Opportunity Radar - WSL one-click launcher (Windows side).
rem Double-click in Explorer, or run it from a terminal.

set "ROOT_WIN=%~dp0.."
for %%I in ("%ROOT_WIN%") do set "ROOT_WIN=%%~fI"
set "DISTRO="
set "ROOT_LINUX="

if /i "!ROOT_WIN:~0,16!"=="\\wsl.localhost\" (
  for /f "tokens=1,2,* delims=\" %%a in ("!ROOT_WIN!") do (
    set "DISTRO=%%b"
    set "ROOT_LINUX=/%%c"
  )
)
if not defined DISTRO if /i "!ROOT_WIN:~0,7!"=="\\wsl$\" (
  for /f "tokens=1,2,* delims=\" %%a in ("!ROOT_WIN!") do (
    set "DISTRO=%%b"
    set "ROOT_LINUX=/%%c"
  )
)
if defined DISTRO set "ROOT_LINUX=!ROOT_LINUX:\=/!"

if defined DISTRO (
  wsl.exe -d !DISTRO! --cd "!ROOT_LINUX!" -- bash scripts/start-wsl.sh
) else (
  for /f "usebackq delims=" %%i in (`wsl.exe wslpath -a "!ROOT_WIN!"`) do set "ROOT_LINUX=%%i"
  if not defined ROOT_LINUX (
    echo WSL is not available. Install WSL 2 with at least one distribution.
    pause
    exit /b 1
  )
  wsl.exe --cd "!ROOT_LINUX!" -- bash scripts/start-wsl.sh
)
if errorlevel 1 (
  echo.
  echo Startup failed. See the messages above or docs\troubleshooting.md
  pause
  exit /b 1
)
endlocal
