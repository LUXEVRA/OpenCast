@echo off
setlocal
cd /d "%~dp0"
echo Building OpenCast Native for Windows...
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3.11+ is needed only for a local developer build.
  echo For a no-install build, upload the project and use GitHub Actions.
  pause
  exit /b 1
)
py -3 -m pip install --upgrade pip
py -3 -m pip install -r requirements.txt pyinstaller
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --name OpenCastNative --collect-all cv2 --collect-all PIL receiver.py
if errorlevel 1 goto fail
echo.
echo Built: windows\dist\OpenCastNative.exe
echo Double-click the EXE. No terminal window is required.
pause
exit /b 0
:fail
echo Build failed. See the error above.
pause
exit /b 1
