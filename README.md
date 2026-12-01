# OpenCast Native — independent USB mirroring prototype

**Version:** 0.2-native-alpha  
**License:** MIT for the original OpenCast code in this repository  
**Platforms:** Android 10+ sender, Windows 10/11 receiver

OpenCast Native is a new, independent screen-mirroring implementation. It does **not** launch, bundle, call, or depend on `scrcpy.exe`, ADB, or DouWan. It uses Android's public screen-capture and hardware video-encoder APIs, a small TCP transport written for this project, and OpenCV's FFmpeg-backed H.264 decoder on Windows.

## What is implemented

- Native Android sender using `MediaProjection` and a hardware `MediaCodec` H.264 surface encoder.
- USB cable connection through Android **USB tethering** (RNDIS/local IP). No Wi-Fi is required for the stream.
- Custom sender-to-receiver TCP connection on port `27183`, with TCP no-delay enabled.
- Receiver-side raw Annex-B H.264 decoding using OpenCV's bundled FFmpeg backend.
- Bounded frame queue and keyframe recovery. Old queued frames are discarded rather than allowed to build up into increasing delay.
- Automatic sender reconnection when the Windows receiver restarts.
- Two free profiles: **FREE Smooth** (up to 1280 pixels on the long edge, target 60 FPS) and **VIP Native** (native FHD+ attempt, target up to 60 FPS, falls back if the phone encoder cannot support that mode). VIP is a label only; there is no paywall, account, subscription, or license gate.
- Windows preview window can be captured by OBS Studio.

## Important limitations — read before recording

1. **Zero latency is not physically achievable.** Capturing, encoding, transferring, decoding, rendering, and the monitor scanout all take time. This project is designed to keep latency low and prevent growing queues; it does not promise 0 ms or guarantee a specific latency on every device.
2. **2K output is an upscale, not native phone detail.** Samsung specifies the Galaxy M17 5G display as 1080 × 2340 (FHD+) with a 90 Hz maximum refresh rate. OpenCast captures the phone's available screen detail. OBS can use a 2560 × 1440 canvas/output and upscale the source, but that cannot create new detail beyond the phone capture.
3. **The first alpha is video-only.** Game audio forwarding, PC-to-phone touch/mouse control, dynamic rotation/reconfiguration during an active stream, and multi-device sessions are not implemented yet.
4. **24-hour stability is a test target, not a verified claim.** The stream reconnects after a receiver disconnect, but no 24-hour soak test has been run on the user's hardware.
5. **Performance depends on the whole pipeline.** The receiver PC in the current test target is an i3-9100F, 8 GB RAM, and GT 710. Start with FREE Smooth. Use VIP Native only if OBS recording and preview remain stable.
6. The Android app must be manually authorized through Android's system screen-capture dialog every time a new capture session starts. This is required by Android's security model.

## Architecture

```text
Samsung Galaxy M17 5G
  Android OpenCast app
    MediaProjection screen capture
      -> MediaCodec H.264 hardware encoder
        -> raw Annex-B H.264 access units
          -> TCP socket, port 27183
             (USB tethering local network over the cable)

Windows OpenCast Native receiver
  TCP listen socket (OpenCV FFmpeg backend)
    -> H.264 decode
      -> latest-frame-only preview
        -> Window Capture in OBS
```

The OpenCV Python package includes its FFmpeg-backed video I/O implementation. It is used as a codec/transport backend, not as another phone-mirroring program. There is no standalone `ffmpeg.exe` command in the capture path, and no scrcpy component.

## Quick start

### A. Windows PC

1. Install Python 3.11 or newer from the official Python website. During setup, enable **Add Python to PATH**.
2. Extract this repository.
3. Open `windows` and double-click `install_and_run.bat`.
4. Windows Firewall may ask about incoming connections. Allow OpenCast on **Private networks only**.
5. Keep the receiver window open. It listens on TCP port `27183` and shows detected IPv4 addresses.

### B. Android phone

1. Open the folder `android/OpenCastPhone` in Android Studio.
2. Allow Gradle sync to download the Android Gradle Plugin and Android SDK components if Android Studio requests them.
3. Build and install the `app` debug variant on the Samsung phone.
4. Connect the phone to the PC with a data-capable USB cable.
5. On Samsung, open **Settings → Connections → Mobile Hotspot and Tethering → USB tethering**. The exact wording can vary by One UI version. Enable USB tethering.
6. On Windows, open Command Prompt and run `ipconfig`. Find the IPv4 address for the USB/RNDIS network adapter. Do not use `127.0.0.1`.
7. Enter that Windows USB-adapter IP in OpenCast on the phone.
8. Select **FREE Smooth** first. Tap **START SCREEN MIRROR** and approve Android's screen-capture prompt.
9. The Windows preview should change from “waiting” to the phone display. Add the OpenCast Native window to OBS with **Window Capture**.

### C. OBS setup

For best stability on the listed PC:

- Start OBS at 1280 × 720, 60 FPS.
- Add **Window Capture** and select `OpenCast Native`.
- Do not add unnecessary scaling filters or multiple preview copies.
- If the PC remains stable, try recording at 1920 × 1080.
- For a 2560 × 1440 output file, set the OBS base/output canvas to 2560 × 1440 and scale the OpenCast source to fit. This creates a QHD-sized output file by upscaling; it is not native 2K detail.
- Disable the OBS preview while testing if GPU/CPU usage is high.

## Build the Windows standalone executable (optional)

Run `windows/build_exe.bat`. It installs PyInstaller and dependencies, then creates `windows/dist/OpenCastNative/`. The generated executable has not been built or tested in this development environment.

## Protocol

The initial protocol is deliberately lean: the Android sender writes H.264 Annex-B byte-stream data directly to the TCP connection. The receiver opens one TCP listener using FFmpeg's TCP listen mode. MediaCodec codec-specific data (SPS/PPS) is emitted before keyframes so the decoder can initialize or recover after a reconnect. The receiver keeps only the newest decoded frame for display.

## Troubleshooting

- **No picture:** Confirm the Windows receiver was started first; verify the USB/RNDIS IP from `ipconfig`; confirm Windows Firewall allows the private-network connection.
- **Connection retries:** USB tethering may not have created a Windows network adapter. Reconnect the data cable, enable USB tethering again, and re-check `ipconfig`.
- **Black screen after Android permission:** Stop the service and start a fresh capture session. Android issues one-time MediaProjection consent tokens.
- **Stutter:** Select FREE Smooth, lower the OBS canvas to 1280 × 720 at 60 FPS, close browser tabs and other CPU-heavy tasks, and avoid previewing/recording multiple copies.
- **Phone encoder rejects native mode:** VIP Native probes the codec's reported size/rate support and falls back to a smaller supported mode. The notification reports the selected resolution and frame rate.
- **USB connection drops:** The phone sender retries the TCP connection. Keep the Windows receiver running so it can accept the reconnect.

## Project files

- `windows/receiver.py` — Windows receiver UI, TCP listener, decoder and preview.
- `android/OpenCastPhone/` — Android sender source project.
- `docs/WINDOWS_SETUP.md` — detailed Windows setup.
- `docs/ANDROID_BUILD.md` — Android Studio build and permission notes.
- `docs/OBS_AND_TESTING.md` — OBS setup and performance test plan.
- `docs/AI_REBUILD_LOG.md` — school-project explanation of the engineering process.

## Third-party components

- Android platform APIs (`MediaProjection`, `MediaCodec`, `VirtualDisplay`) are provided by Android.
- OpenCV-Python is distributed under its package license and includes FFmpeg-backed video I/O. Review the dependency licenses for your exact distribution before redistributing a packaged binary.
- OpenCast's own source files are MIT-licensed. This does not relicense Android, OpenCV, or FFmpeg.

### Build Android APK from Windows command line

After installing Android Studio and SDK Platform 35, you can run `android/build_android.bat`. It downloads the Gradle 8.9 distribution if needed, invokes `assembleDebug`, and writes `app-debug.apk` into the Android project's build output directory. The first Gradle build also downloads Android build plugins/dependencies.
