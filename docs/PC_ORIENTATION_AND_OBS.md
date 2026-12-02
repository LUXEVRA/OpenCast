# PC orientation and OBS notes

The preview uses the incoming H.264 frame width and height as its orientation source.
When those dimensions change, the preview window re-sizes itself to a wide layout for
landscape video or a tall layout for portrait video. This does not rotate or stretch
frames; the source aspect ratio is preserved in Fit mode.

Use the toolbar:

- **FIT SCREEN**: show the entire phone frame, with empty bars if aspect ratios differ.
- **FILL WINDOW**: fill every part of the preview window, cropping the source where required.
- **AUTO WINDOW: ON**: resize the preview window when stream orientation/dimensions change.
- **FULLSCREEN**: borderless preview; press F11 or Esc to leave fullscreen.

In OBS, capture the separate window `OpenCast Preview | Android Screen` using Window
Capture. The Control Center is a separate application window and should not be selected
for a clean phone-only scene.

Limit: if the Android sender does not update the outgoing stream dimensions after a
physical rotation, the Windows receiver cannot know the new native aspect ratio. This
patch deliberately leaves the Android APK/source untouched, as requested.
