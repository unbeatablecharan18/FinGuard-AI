@echo off
setlocal
cd /d "%~dp0"
call scripts\setup_windows.bat
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\browser_test.py
pause
