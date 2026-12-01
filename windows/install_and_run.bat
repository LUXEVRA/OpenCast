@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3 was not found. Install Python 3.11 or newer from python.org and enable Add Python to PATH.
  pause
  exit /b 1
)
py -3 -m pip install --upgrade pip
if errorlevel 1 goto :error
py -3 -m pip install -r requirements.txt
if errorlevel 1 goto :error
py -3 receiver.py
if errorlevel 1 goto :error
exit /b 0
:error
echo.
echo OpenCast could not start. Read docs\WINDOWS_SETUP.md for troubleshooting.
pause
exit /b 1
