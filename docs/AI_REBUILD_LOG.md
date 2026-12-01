# School project: rebuilding a phone-to-PC mirroring workflow with AI

## Project objective

Create an original, open-source phone-to-PC screen mirroring prototype with a wired USB workflow, a Windows receiver and OBS capture. The aim is to reproduce the user-visible workflow of a phone casting product while writing a new implementation rather than copying private source code or relying on a pre-existing mirroring executable.

## What AI helped design and implement

1. **Requirements breakdown:** separate Android screen capture, hardware encoding, transport, Windows decoding, preview and OBS capture.
2. **Android sender:** use Android's documented MediaProjection API for user-authorized screen capture and MediaCodec for H.264 hardware encoding.
3. **Wired transport:** use USB tethering to create a local RNDIS network, then send H.264 over a low-delay TCP connection. This avoids ADB and Wi-Fi.
4. **Windows receiver:** create a new receiver UI and listener. Decode the incoming H.264 stream with OpenCV's FFmpeg-backed decoder. Keep the newest frame instead of building a long preview queue.
5. **Recovery logic:** use keyframes and SPS/PPS codec configuration; reconnect after a receiver disconnect; discard stale queued packets if the sender falls behind.
6. **OBS workflow:** use Window Capture and an optional 2560 × 1440 output canvas for upscaled QHD recording.

## Why not promise zero latency

A digital video path cannot have literally zero delay. The image must be captured, encoded, transported, decoded and displayed. The engineering objective is low and stable latency, with no steadily growing queue. Actual results must be measured on the target phone, PC, cable and OBS configuration.

## What is original in this prototype

- Android app and capture-session flow.
- Encoder selection and quality profiles.
- TCP sender/reconnect logic.
- Windows listener, preview UI and latest-frame display loop.
- OpenCast project structure and integration instructions.

The project uses standard platform APIs and an established video-decoding library. It does not copy DouWan's source code or use scrcpy.

## Current prototype status

- Windows receiver source: created and Python syntax checked.
- Android sender source: created; must be built with Android Studio and tested on the Samsung phone.
- USB tethering and Android-to-Windows connection: not yet verified on the user's actual devices.
- OBS capture: setup documented; must be tested on the user's Windows PC.
- Audio forwarding, touch control, rotation changes and 24-hour soak testing: future work.

## Version 0.3: separate preview and remote input

- Replaced the single basic receiver layout with a desktop control center and a separate top-level `OpenCast Preview | Android Screen` video window for OBS Window Capture.
- Added a second TCP control channel on port 27184. The video channel remains port 27183.
- Added an Android AccessibilityService that the phone owner must explicitly enable. It accepts taps, swipes, scrolls, Back/Home, Enter and accessible text-entry commands from the PC preview.
- Added a GitHub Actions workflow that builds a Windows one-file, no-console EXE on `windows-latest` and builds the updated Android debug APK in the cloud.
- General gameplay keyboard injection is not included: an ordinary Android AccessibilityService cannot inject arbitrary system key events into every game. The project does not claim this.
