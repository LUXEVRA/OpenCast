# OBS configuration and performance test plan

## Recommended first run

On the i3-9100F / 8 GB RAM / GT 710 PC, begin with the phone's **FREE Smooth** profile:

- Up to 1280 pixels on the long edge.
- Target 60 FPS.
- OBS canvas: 1280 × 720 at 60 FPS.
- Add the OpenCast Native receiver window with Window Capture.
- Keep the preview simple and close CPU-heavy applications.

Then test **VIP Native**. It requests the phone's current FHD+ dimensions at up to 60 FPS, but the sender checks the phone encoder's capability table and falls back if the requested mode is not supported.

## QHD output

The Galaxy M17 5G display is specified by Samsung as 1080 × 2340 (FHD+), with 90 Hz maximum display refresh. A 2560 × 1440 OBS output is possible as an upscale, but the input does not contain true 2560 × 1440 pixels of detail. Preserve aspect ratio; do not stretch the portrait/ultrawide source into 16:9.

## How to evaluate smoothness

Record a 5-minute baseline clip at 720p60 and inspect:

1. Whether the receiver reports a steady input frame rate.
2. Whether the picture pauses or visibly drops frames during gameplay.
3. CPU and memory usage in Windows Task Manager.
4. Whether OBS reports rendering or encoding lag.
5. Whether the stream reconnects after unplugging and reconnecting the USB cable.

Only after a stable short test should you try a 30-minute test, then a multi-hour soak test. A 24-hour stability claim requires a real 24-hour run on the actual phone, cable, PC, OBS settings, room temperature and power conditions.

## Latency

A useful end-to-end latency measurement requires a timestamp or a high-speed-camera comparison of a physical event and its displayed copy. The current alpha does not include a calibrated latency meter. TCP, encoder queues, decoder scheduling and display scanout all add some delay. The bounded queue and keyframe recovery are designed to stop delay from accumulating when the PC cannot keep up.
