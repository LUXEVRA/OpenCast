# Android sender build

## Build environment

- Android Studio with a Java 17 Gradle JDK.
- Android SDK Platform 35 (the project uses `compileSdk 35`).
- A physical Android 10+ device for screen capture testing.

Open `android/OpenCastPhone` as an existing Android Studio project. Let Android Studio sync Gradle. Build and run the `app` debug variant.

## Permissions and operating system rules

The app declares Internet access and the media-projection foreground-service permissions. When the user taps Start, it requests Android's system screen-capture consent. After consent, the `MirrorService` starts as a media-projection foreground service and creates a virtual display backed by a hardware H.264 encoder surface.

This consent is intentionally not bypassed. Android requires user approval and restricts reuse of MediaProjection sessions. The app must request a fresh capture approval when starting a new session.

## USB connection

This version uses Android USB tethering to create an IP network over the USB cable. It does not use ADB, developer options, or Wi-Fi for the video stream. The Android app opens a TCP client connection to the PC's USB/RNDIS IPv4 address on port 27183.

## Known alpha limitations

- Video only; no game/system audio forwarding yet.
- No PC-to-phone control yet.
- The first capture session assumes the display orientation and dimensions reported at startup. Dynamic orientation changes need a capture resize/reconfigure pass.
- The Android MediaCodec encoder and the phone's thermal/power behavior vary by chipset and firmware.
- No 24-hour soak test has been completed.
