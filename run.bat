@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Interview-Agent

rem ---- Use project-local pip config (avoid a broken global pip.conf) ----
set "PIP_CONFIG_FILE=%~dp0pip-clean.ini"
set "PIP_INDEX_URL=https://mirrors.ustc.edu.cn/pypi/simple/"
set "PIP_TRUSTED_HOST=mirrors.ustc.edu.cn"
set "PY=venv\Scripts\python.exe"

rem ---- 1. Create the virtual environment if it is missing ----
if exist "%PY%" goto :deps
echo [1/3] Creating virtual environment "venv" ...
py -3.14 -m venv --system-site-packages venv
if not errorlevel 1 goto :venv_ok
echo py -3.14 is not available, trying "python" ...
python -m venv --system-site-packages venv
:venv_ok
if exist "%PY%" goto :deps
echo.
echo [ERROR] Failed to create the virtual environment.
echo Please install Python 3.10 - 3.14 from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH", then run run.bat again.
echo.
pause
exit /b 1

rem ---- 2. Check and install dependencies ----
:deps
echo [2/3] Checking dependencies ...
"%PY%" -c "import torch, flask" 2>nul
if not errorlevel 1 goto :pip
echo Installing CPU PyTorch, about 200 MB, please wait ...
"%PY%" -m pip install torch --index-url https://download.pytorch.org/whl/cpu
:pip
"%PY%" -m pip install -r requirements.txt
if not errorlevel 1 goto :start
echo.
echo [ERROR] Dependency installation failed. Check your network and retry.
echo You can also run manually:
echo     "%PY%" -m pip install -r requirements.txt
echo.
pause
exit /b 1

rem ---- 3. Start the server ----
:start
echo.
echo [3/3] Starting Interview-Agent ...
echo The browser will open automatically at http://127.0.0.1:5000
echo Close this window or press Ctrl+C to stop the server.
echo.
"%PY%" run.py

echo.
echo Server has stopped. Press any key to close this window ...
pause >nul
endlocal
