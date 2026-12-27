@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONUTF8=1"
if exist ".venv\Scripts\python.exe" goto dependencies
echo Creating project Python environment...
where py >nul 2>nul
if errorlevel 1 goto usepython
py -3.12 -m venv .venv
if not errorlevel 1 goto dependencies
py -3.13 -m venv .venv
if not errorlevel 1 goto dependencies
py -3.11 -m venv .venv
if not errorlevel 1 goto dependencies
goto failed
:usepython
python -m venv .venv
if errorlevel 1 goto failed
:dependencies
".venv\Scripts\python.exe" --version
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import fastapi,uvicorn,pydantic,numpy,sklearn,joblib,httpx,reportlab" >nul 2>nul
if not errorlevel 1 goto ready
echo Installing required packages. Internet is needed for first setup.
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:ready
echo FinGuard environment is ready.
exit /b 0
:failed
echo Setup failed. Install Python 3.12 and check network access, then retry.
exit /b 1
