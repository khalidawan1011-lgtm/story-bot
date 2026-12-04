@echo off
setlocal
title Bot Hub
cd /d "%~dp0"
echo ================================================
echo   Bot Hub: every bot's dashboard in one page.
echo   http://127.0.0.1:8100   (opens by itself)
echo   Close this window to stop the hub and the bots it started.
echo ================================================
echo.
if not exist ".venv\Scripts\python.exe" (
    echo First time on this PC: setting up Python packages. Please wait...
    powershell.exe -ExecutionPolicy Bypass -File ".\scripts\setup_new_pc.ps1"
)
if not exist ".venv\Scripts\python.exe" (
    echo Setup did not finish. Run START_DASHBOARD.bat once, then this file again.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" hub.py %*
echo.
echo The Bot Hub stopped. Press any key to close.
pause >nul
