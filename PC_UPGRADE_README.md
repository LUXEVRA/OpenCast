# OpenCast PC-only Orientation Upgrade (v0.3.1)

This is a **Windows-only patch** for the existing `LUXEVRA/OpenCast` project.
The Android app folder, Android APK, MediaProjection sender, H.264 stream format,
TCP ports, and mobile-side settings are intentionally not included or changed.

## What this PC update changes

- Reworks the Windows control center into a responsive three-column desktop layout inspired by the supplied wide-screen reference.
- Adds a central live-screen area and a right-hand connection/OBS panel.
- Keeps the OBS capture in its own top-level window named exactly:
  `OpenCast Preview | Android Screen`
- The separate preview window follows the dimensions reported by the incoming video stream. When the stream changes from portrait dimensions to landscape dimensions, the preview window automatically changes to a wide landscape shape; when it changes back, it changes to portrait.
- Adds `FIT SCREEN`, `FILL WINDOW`, `AUTO WINDOW`, and `FULLSCREEN` controls in the preview window.
- `FIT SCREEN` preserves the whole phone image without distortion. `FILL WINDOW` scales to cover the whole preview area and crops the edges if aspect ratios differ. `AUTO WINDOW` sizes the preview window to the source orientation when the stream dimensions change.
- Keeps mouse click/tap, drag/swipe, wheel/scroll, right-click/Back, Home, and text-entry forwarding on the existing control socket.
- Adds a **Windows-only** GitHub Actions workflow that builds a click-to-run `OpenCastNative.exe`; it does not build or replace the Android APK.

## Apply this PC-only patch to GitHub

1. Open `LUXEVRA/OpenCast` on GitHub.
2. Replace the repository's existing `windows` folder with this package's `windows` folder (upload the files inside it, preserving the `windows/` path).
3. Upload `.github/workflows/build-windows-exe.yml` to the same path in the repository.
4. Do **not** upload or replace anything under `android/`.
5. Commit the changes.
6. Open the repository's **Actions** tab.
7. Select **Build OpenCast Windows EXE** → **Run workflow**.
8. When the run succeeds, open it and download the `OpenCast-Windows-EXE` artifact. Extract it and double-click `OpenCastNative.exe`.

The linked GitHub app in the ChatGPT session currently has read-only repository permission, so this ZIP is provided for you to upload; no repository files have been changed remotely by this assistant.

## OBS

1. Start `OpenCastNative.exe`.
2. Open the separate preview window with **Open OBS Preview** if it is hidden.
3. In OBS, add **Window Capture**.
4. Select `OpenCast Preview | Android Screen`.
5. Do not capture the Control Center window if you want only the phone image.

The separate preview title is stable for OBS. The preview window is independent of the Control Center and can be moved, resized, maximized, or set to fullscreen.

## Important orientation boundary

The PC can only react to the frame dimensions actually received from the phone. This PC-only patch automatically changes the preview layout **when the incoming stream dimensions change**. If the current Android capture service continues sending a portrait-sized stream after the phone rotates, the PC cannot reconstruct a true native landscape capture from that fixed-size stream without a change to the Android sender. Since this is explicitly a PC-only update, the Android project is left untouched. In that case, `FILL WINDOW` can enlarge/crop the image, but it cannot recover pixels that the phone sender did not transmit.

## Performance

The Windows dashboard shows a lower-rate thumbnail while the separate OBS preview gets the main render path. This reduces redundant resizing work. Performance still depends on the phone encoder, USB link, Windows decoder, GPU/CPU load, and OBS settings; zero latency is not guaranteed.
