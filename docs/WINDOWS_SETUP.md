# Windows receiver setup

## Requirements

- Windows 10 or Windows 11, 64-bit.
- Python 3.11 or newer.
- A USB network adapter created by Android USB tethering.
- A data-capable USB cable.

## Install and launch

1. Extract the full OpenCast project.
2. Double-click `windows/install_and_run.bat`.
3. The first run installs `opencv-python` and `Pillow` into the Python environment.
4. The receiver opens and listens on TCP `27183`.
5. If Windows Defender Firewall prompts, allow access on Private networks only. Do not create a public Internet port-forward.

## Find the correct IP address

Open Command Prompt and run:

```bat
ipconfig
```

Find the adapter that appears when USB tethering is enabled. It may be named something like `Remote NDIS Compatible Device` or `USB Ethernet/RNDIS`. Use its IPv4 address in the Android app. Do not use the PC's Wi-Fi address and do not enter `127.0.0.1`.

## If the receiver cannot listen

The receiver uses OpenCV's FFmpeg-backed TCP listener. Check that the `opencv-python` package installed correctly and that port 27183 is not already in use. Close other test receivers before opening another instance.
