@echo off
setlocal
cd /d "%~dp0"
if exist "OpenCastNative.exe" (
  start "" "%~dp0OpenCastNative.exe"
  exit /b 0
)
if exist "dist\OpenCastNative.exe" (
  start "" "%~dp0dist\OpenCastNative.exe"
  exit /b 0
)
echo OpenCastNative.exe is not built yet.
echo Use GitHub Actions: Build OpenCast Windows EXE, then download the OpenCast-Windows-EXE artifact.
pause
