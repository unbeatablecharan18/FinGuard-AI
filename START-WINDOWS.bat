@echo off
setlocal
cd /d "%~dp0"
call scripts\setup_windows.bat
if errorlevel 1 goto failed
echo.
echo Starting FinGuard AI. First run generates the fictional dataset and trains the model.
echo Dashboard opens automatically after startup. If not, open http://127.0.0.1:8000/
echo Press Ctrl+C to stop the server.
".venv\Scripts\python.exe" -m finguard --open-browser
if errorlevel 1 goto failed
exit /b 0
:failed
echo FinGuard did not start successfully.
pause
exit /b 1
