# OpenCast 0.3 — EXE, OBS preview and input setup

## No-terminal Windows app

Use the GitHub Actions workflow `Build OpenCast Windows EXE and Android APK`. Download the `OpenCast-Windows-EXE` artifact and run `OpenCastNative.exe` by double-clicking. The EXE is built with PyInstaller `--onefile --windowed`; it does not open a terminal window.

## OBS preview window

OpenCast creates two independent top-level windows:

- `OpenCast Native | Control Center`
- `OpenCast Preview | Android Screen`

In OBS, add Window Capture and choose `OpenCast Preview | Android Screen`.

## Remote touch

Install the updated APK. Enter the Windows USB/RNDIS IPv4 address and tap **Enable Mouse & Touch Control**. Android opens Accessibility settings. Enable **OpenCast Native Input**, then return to OpenCast and start screen mirroring. The PC app listens for touch commands on TCP port 27184 while H.264 video arrives on port 27183.

Left click = tap; drag = swipe; wheel = scroll; right-click/Escape = Back; Home = Home; typing and Backspace work in accessible text fields. Arbitrary gameplay keys (WASD, spacebar mapped to game controls, etc.) are not supported by this Accessibility-only input path.
