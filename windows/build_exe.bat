@echo off
setlocal
cd /d "%~dp0"
py -3 -m pip install --upgrade pip pyinstaller -r requirements.txt
if errorlevel 1 goto :error
py -3 -m PyInstaller --noconfirm --clean --windowed --name OpenCastNative receiver.py
if errorlevel 1 goto :error
echo.
echo Built app: windows\dist\OpenCastNative\OpenCastNative.exe
pause
exit /b 0
:error
echo Build failed. Check Python and pip installation.
pause
exit /b 1
