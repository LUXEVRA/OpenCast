# OpenCast Native 0.3 — Separate OBS Preview + Remote Touch

OpenCast Native is an independent Android-to-Windows mirroring prototype. It does not launch, bundle, call, or depend on `scrcpy.exe`, ADB, or DouWan.

## What's new in 0.3

- A redesigned Windows control-center window.
- A **separate native window** titled `OpenCast Preview | Android Screen`. Select this exact window in OBS Studio → Window Capture.
- The Windows desktop can be distributed as a **single-click, windowed EXE** built by GitHub Actions. The packaged EXE opens without a terminal window and includes Python/OpenCV/Pillow dependencies.
- A second TCP control channel (port `27184`) sends mouse clicks, swipes, scroll gestures, Back/Home and text-entry commands to the phone.
- Android AccessibilityService support. The user must explicitly enable `OpenCast Native Input` in Android Accessibility settings.
- Video remains on TCP port `27183` over USB tethering.

## Build the EXE and APK without installing developer tools locally

1. Upload the complete contents of this repository to your GitHub repository, including the hidden `.github` folder.
2. Open **Actions** → **Build OpenCast Windows EXE and Android APK** → **Run workflow**.
3. When the workflow succeeds, download both artifacts:
   - `OpenCast-Windows-EXE` contains `OpenCastNative.exe`.
   - `OpenCast-Android-APK` contains the updated `app-debug.apk`.
4. Extract the EXE artifact and double-click `OpenCastNative.exe`. No terminal is shown.
5. Install the new APK over the previous OpenCast installation on the phone.

The EXE must be built on a Windows GitHub runner; this source package is not itself a precompiled Windows executable.

## Connect the devices

1. Start `OpenCastNative.exe` on Windows. It opens the control center and a second `OpenCast Preview | Android Screen` window.
2. Connect the Samsung phone with a data-capable USB cable and enable **USB tethering**.
3. On Windows, use `ipconfig` to identify the USB/RNDIS adapter IPv4 address.
4. On the phone, enter that IP in OpenCast.
5. Tap **Enable Mouse & Touch Control**. In Android Accessibility settings, turn on **OpenCast Native Input**. This is an intentionally explicit permission because it enables remote touch actions.
6. Return to OpenCast, select FREE Smooth, tap Start Screen Mirror and approve the Android screen-capture dialog.
7. Use the separate preview window for mouse input. The control-center window can remain minimized.

Allow OpenCast on Windows Firewall for **Private networks** when prompted. The video and control ports are 27183 and 27184.

## OBS

In OBS Studio, add **Window Capture** and select `OpenCast Preview | Android Screen`. This is a distinct top-level Windows window, not the control-center window. If it does not appear immediately, open the preview window from the control center and reopen the Window Capture source's window list.

## Input support and limitations

- Left click in the preview sends an Android tap.
- Drag sends a swipe; mouse wheel sends a scroll gesture.
- Right-click or Escape sends Android Back; the Home key sends Android Home.
- Typing and Backspace are forwarded to an accessible focused text field.
- This does **not** provide arbitrary hardware-key injection into games. Normal Android Accessibility APIs do not let an ordinary app inject unrestricted WASD/game key events. Full game keymapping needs a different trusted input path and is not claimed here.
- Touch commands are dispatched as Android accessibility gestures. Some games or secure screens may ignore them. Test with ordinary Android UI first.

## Performance and honest limits

The app keeps the newest decoded frame and uses Android hardware H.264 encoding when available. There is no physically zero-latency video path: capture, encode, transport, decode, render and monitor scanout each take time. This release has not been verified on the user's exact PC/phone combination or through a 24-hour soak test.

The Samsung phone display is FHD+. A 2560×1440 OBS output is an upscale, not genuine 2K source detail. Start with the 1280px Smooth profile, then try native FHD+ only if the receiver and OBS remain stable.

## Developer notes

- `windows/receiver.py` — control center, separate OBS preview, video decoder, mouse/keyboard-to-accessibility TCP bridge.
- `android/OpenCastPhone/app/src/main/java/com/opencast/phone/MirrorService.kt` — MediaProjection + MediaCodec H.264 sender.
- `android/OpenCastPhone/app/src/main/java/com/opencast/phone/MirrorControlAccessibilityService.kt` — user-authorized remote touch/accessibility input service.
- `.github/workflows/build-opencast-release.yml` — Windows EXE and Android APK cloud builds.
