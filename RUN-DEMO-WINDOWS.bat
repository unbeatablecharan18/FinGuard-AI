@echo off
setlocal
cd /d "%~dp0"
call scripts\setup_windows.bat
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m finguard.demo --json artifacts\latest-demo.json
if errorlevel 1 goto failed
echo Demo complete. Evidence and traces are in artifacts\latest-demo.json.
pause
exit /b 0
:failed
echo Demo failed. Check the message above.
pause
exit /b 1
