@echo off
setlocal
cd /d "%~dp0"
call scripts\setup_windows.bat
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo Setup or tests failed. See output above.
pause
exit /b 1
