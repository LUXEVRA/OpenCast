@echo off
setlocal
cd /d "%~dp0"
echo Building OpenCast Native PC edition...
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3.11+ is required only for a local developer build.
  echo For a no-terminal install, use the GitHub Actions workflow in this package.
  pause
  exit /b 1
)
py -3 -m pip install --upgrade pip
if errorlevel 1 goto fail
py -3 -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --name OpenCastNative --collect-all cv2 --collect-all PIL receiver.py
if errorlevel 1 goto fail
echo.
echo SUCCESS: %CD%\dist\OpenCastNative.exe
echo Double-click the EXE to start. No terminal window is opened by the app.
pause
exit /b 0
:fail
echo.
echo Build failed. Check the error above.
pause
exit /b 1
