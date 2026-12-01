@echo off
setlocal
set "ANDROID_PROJECT=%~dp0OpenCastPhone"
set "GRADLE_VERSION=8.9"
set "TOOLS_DIR=%LOCALAPPDATA%\OpenCastBuildTools"
set "GRADLE_HOME=%TOOLS_DIR%\gradle-%GRADLE_VERSION%"
set "GRADLE_EXE=%GRADLE_HOME%\bin\gradle.bat"

if not defined ANDROID_HOME set "ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk"
if not exist "%ANDROID_HOME%\platform-tools" (
  echo Android SDK was not found at "%ANDROID_HOME%".
  echo Install Android Studio and Android SDK Platform 35, then run this file again.
  pause
  exit /b 1
)

if not exist "%GRADLE_EXE%" (
  echo Downloading Gradle %GRADLE_VERSION%...
  if not exist "%TOOLS_DIR%" mkdir "%TOOLS_DIR%"
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri 'https://services.gradle.org/distributions/gradle-%GRADLE_VERSION%-bin.zip' -OutFile '%TOOLS_DIR%\gradle-%GRADLE_VERSION%-bin.zip'"
  if errorlevel 1 goto :error
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -Force '%TOOLS_DIR%\gradle-%GRADLE_VERSION%-bin.zip' '%TOOLS_DIR%'"
  if errorlevel 1 goto :error
)

call "%GRADLE_EXE%" --no-daemon -p "%ANDROID_PROJECT%" assembleDebug
if errorlevel 1 goto :error

echo.
echo APK created at:
echo %ANDROID_PROJECT%\app\build\outputs\apk\debug\app-debug.apk
pause
exit /b 0

:error
echo.
echo Android build failed. Open the project in Android Studio and check the Build output.
pause
exit /b 1
