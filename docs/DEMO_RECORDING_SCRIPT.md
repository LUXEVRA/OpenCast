# OBS demo script — showing the AI-assisted rebuild

## Suggested recording order

1. **Show the goal:** explain that the project is an original open-source phone-to-PC mirroring implementation, not a copy of DouWan's private code.
2. **Show the architecture:** open `README.md` and explain the pipeline: Android MediaProjection → MediaCodec H.264 encoder → USB tethered TCP → Windows OpenCV/FFmpeg decoder → OBS Window Capture.
3. **Show the Android implementation:** open `MirrorService.kt`. Point out encoder capability selection, the no-B-frame setting, H.264 output, TCP reconnect loop and bounded frame queue.
4. **Show the Windows receiver:** open `receiver.py`. Point out the TCP listener, low-delay H.264 decoder options, newest-frame-only preview and FPS indicator.
5. **Show the actual wired setup:** connect the phone by USB, enable USB tethering, use the USB/RNDIS IPv4 address and start the screen-capture session.
6. **Show the result in OBS:** capture the OpenCast Native window and demonstrate the phone screen in the OBS preview.
7. **Show testing honestly:** start with FREE Smooth, then try VIP Native. Show OBS Stats and Windows Task Manager. Do not claim zero latency or 24-hour stability unless those tests have actually been measured.

## Suggested voiceover

"I am rebuilding a phone-to-PC screen-mirroring workflow as an independent open-source school project using AI as a coding assistant. I am not using scrcpy or copying DouWan's source code. The phone captures its display using Android's MediaProjection API and encodes H.264 using MediaCodec. The stream travels through a USB cable using USB tethering, and my Windows receiver decodes it for OBS. This first alpha focuses on the wired video path. It still needs real-device performance testing, audio forwarding and touch-control work."
