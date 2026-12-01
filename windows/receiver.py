"""OpenCast Native Windows receiver.

Own TCP listener + OpenCV/FFmpeg H.264 decoder. No ADB and no scrcpy.
The Android sender streams Annex-B H.264 over a USB-tethered TCP link.
"""
from __future__ import annotations

import os
# These are read by OpenCV's FFmpeg backend when VideoCapture is created.
# Low-buffer settings reduce decode latency; the receiver also keeps only the
# newest decoded frame so a slow UI never builds a display queue.
os.environ.setdefault(
    "OPENCV_FFMPEG_CAPTURE_OPTIONS",
    "flags;low_delay|probesize;64|analyzeduration;0",
)
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

import platform
import re
import socket
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk

import cv2
from PIL import Image, ImageTk

APP_NAME = "OpenCast Native"
PORT = 27183
STREAM_URL = f"tcp://0.0.0.0:{PORT}?listen=1&tcp_nodelay=1"


class OpenCastReceiver:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"{APP_NAME} · USB Screen Receiver")
        self.root.geometry("1180x760")
        self.root.minsize(880, 560)
        self.root.configure(bg="#0c111b")

        self.stop_event = threading.Event()
        self.frame_lock = threading.Lock()
        self.latest_frame = None
        self.latest_frame_time = 0.0
        self.frame_counter = 0
        self.capture = None
        self.listener_thread: threading.Thread | None = None
        self.connected = False
        self.status_text = tk.StringVar(value="Starting USB receiver…")
        self.fps_text = tk.StringVar(value="— FPS")
        self.size_text = tk.StringVar(value="No video yet")
        self.ip_text = tk.StringVar(value=self._get_ipv4_text())

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.listener_thread = threading.Thread(target=self._listener_loop, daemon=True)
        self.listener_thread.start()
        self.root.after(30, self._paint_latest_frame)
        self.root.after(500, self._refresh_ip_list)

    def _get_ipv4_text(self) -> str:
        found: list[str] = []
        if platform.system() == "Windows":
            try:
                output = subprocess.check_output(
                    ["ipconfig"], text=True, errors="ignore", timeout=3
                )
                for line in output.splitlines():
                    if "IPv4" in line or "IP Address" in line:
                        match = re.search(r"(?:\d{1,3}\.){3}\d{1,3}", line)
                        if match:
                            ip = match.group(0)
                            if not ip.startswith("127.") and ip not in found:
                                found.append(ip)
            except Exception:
                pass
        if not found:
            try:
                for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                    ip = item[4][0]
                    if not ip.startswith("127.") and ip not in found:
                        found.append(ip)
            except Exception:
                pass
        if not found:
            return "Open Command Prompt → ipconfig → find the USB/RNDIS adapter IPv4 address"
        return "   •   ".join(found)

    def _refresh_ip_list(self) -> None:
        if self.stop_event.is_set():
            return
        self.ip_text.set(self._get_ipv4_text())
        self.root.after(5000, self._refresh_ip_list)

    def _build_ui(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TButton", font=("Segoe UI", 10), padding=(12, 8))
        style.configure("TLabel", background="#0c111b", foreground="#dce6f5", font=("Segoe UI", 10))

        header = tk.Frame(self.root, bg="#111a2a", padx=22, pady=16)
        header.pack(fill="x")
        tk.Label(header, text="OPENCAST", bg="#111a2a", fg="#74b5ff",
                 font=("Segoe UI", 20, "bold")).pack(side="left")
        tk.Label(header, text="NATIVE USB MIRROR", bg="#111a2a", fg="#8e9bb0",
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(14, 0), pady=(7, 0))
        tk.Label(header, text="OPEN SOURCE  ·  NO SUBSCRIPTION", bg="#111a2a", fg="#77d7ae",
                 font=("Segoe UI", 9, "bold")).pack(side="right", pady=(7, 0))

        body = tk.Frame(self.root, bg="#0c111b", padx=18, pady=18)
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=4)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        preview_wrap = tk.Frame(body, bg="#05080d", highlightbackground="#24354e", highlightthickness=1)
        preview_wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.canvas = tk.Canvas(preview_wrap, bg="#05080d", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_text(500, 300, text="WAITING FOR ANDROID DEVICE",
                                fill="#62738b", font=("Segoe UI", 16, "bold"), tags="placeholder")
        self.canvas.create_text(500, 335, text="Connect USB · Enable USB tethering · Start the phone app",
                                fill="#46556b", font=("Segoe UI", 10), tags="placeholder2")

        side = tk.Frame(body, bg="#111a2a", padx=17, pady=17, width=270)
        side.grid(row=0, column=1, sticky="nsew")
        side.grid_propagate(False)
        tk.Label(side, text="CONNECTION", bg="#111a2a", fg="#7f91aa",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.status_label = tk.Label(side, textvariable=self.status_text, bg="#111a2a", fg="#f4c96a",
                                     justify="left", wraplength=230, font=("Segoe UI", 11, "bold"))
        self.status_label.pack(anchor="w", pady=(8, 18))

        tk.Label(side, text="PC IPv4 ADDRESSES", bg="#111a2a", fg="#7f91aa",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(side, textvariable=self.ip_text, bg="#111a2a", fg="#dce6f5",
                 justify="left", wraplength=235, font=("Consolas", 9)).pack(anchor="w", pady=(7, 17))

        tk.Label(side, text="STREAM", bg="#111a2a", fg="#7f91aa",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(side, textvariable=self.fps_text, bg="#111a2a", fg="#77d7ae",
                 font=("Segoe UI", 25, "bold")).pack(anchor="w", pady=(3, 0))
        tk.Label(side, textvariable=self.size_text, bg="#111a2a", fg="#8e9bb0",
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 18))

        self._section(side, "USB SETUP")
        setup = (
            "1. Connect the phone with a USB data cable.\n"
            "2. On Samsung: Settings → Connections → Mobile Hotspot and Tethering → USB tethering.\n"
            "3. On Windows, run ipconfig. Find the USB/RNDIS adapter IPv4 address.\n"
            "4. Enter that IP in the OpenCast phone app and tap Start.\n"
            f"5. Allow OpenCast on Windows Firewall for Private networks.\n\n"
            f"TCP port: {PORT}"
        )
        tk.Label(side, text=setup, bg="#111a2a", fg="#b8c5d8", justify="left",
                 wraplength=235, font=("Segoe UI", 9), anchor="w").pack(fill="x", pady=(7, 16))
        self._section(side, "OBS STUDIO")
        tk.Label(side, text="Add Window Capture → OpenCast Native. For a 1440p recording, set OBS canvas/output to 2560×1440 and scale the source to fit. This is an upscale, not extra phone detail.",
                 bg="#111a2a", fg="#b8c5d8", justify="left", wraplength=235,
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(7, 0))

        footer = tk.Frame(self.root, bg="#111a2a", padx=18, pady=9)
        footer.pack(fill="x")
        tk.Label(footer, text="VIDEO-ONLY ALPHA  ·  H.264 hardware encode on phone  ·  TCP over USB tethering  ·  No ADB / no scrcpy",
                 bg="#111a2a", fg="#718199", font=("Segoe UI", 8)).pack(anchor="w")

    @staticmethod
    def _section(parent: tk.Widget, text: str) -> None:
        tk.Frame(parent, bg="#2a3a51", height=1).pack(fill="x", pady=(0, 10))
        tk.Label(parent, text=text, bg="#111a2a", fg="#7f91aa",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")

    def _set_status(self, text: str, color: str = "#f4c96a") -> None:
        self.root.after(0, lambda: (self.status_text.set(text), self.status_label.configure(fg=color)))

    def _listener_loop(self) -> None:
        # VideoCapture's FFmpeg backend accepts the Android TCP client and decodes
        # the incoming raw Annex-B H.264 stream. It is not a phone-mirroring app.
        while not self.stop_event.is_set():
            cap = None
            try:
                self._set_status(f"Listening on TCP {PORT} · waiting for phone…")
                cap = cv2.VideoCapture(STREAM_URL, cv2.CAP_FFMPEG)
                self.capture = cap
                if not cap.isOpened():
                    self._set_status("Could not open TCP listener. Check the OpenCV install.", "#ff8b8b")
                    time.sleep(1.5)
                    continue
                try:
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                except Exception:
                    pass
                first_frame = True
                while not self.stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        break
                    now = time.perf_counter()
                    with self.frame_lock:
                        self.latest_frame = frame
                        self.latest_frame_time = now
                        self.frame_counter += 1
                    if first_frame:
                        first_frame = False
                        self._set_status("Phone connected · receiving H.264", "#77d7ae")
                        height, width = frame.shape[:2]
                        self.root.after(0, lambda w=width, h=height: self.size_text.set(f"{w} × {h} input"))
                cap.release()
                self.capture = None
                if not self.stop_event.is_set():
                    self._set_status("Phone disconnected · waiting for reconnect…")
                    time.sleep(0.8)
            except Exception as exc:
                self._set_status(f"Receiver error: {exc}", "#ff8b8b")
                if cap is not None:
                    cap.release()
                self.capture = None
                time.sleep(1.5)

    def _paint_latest_frame(self) -> None:
        if self.stop_event.is_set():
            return
        frame = None
        frame_time = 0.0
        with self.frame_lock:
            if self.latest_frame is not None:
                frame = self.latest_frame
                frame_time = self.latest_frame_time
        if frame is not None:
            try:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                image = Image.fromarray(rgb)
                width = max(2, self.canvas.winfo_width())
                height = max(2, self.canvas.winfo_height())
                image.thumbnail((width, height), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(image)
                self.canvas.delete("all")
                self.canvas.create_image(width // 2, height // 2, image=photo, anchor="center")
                self.canvas.image = photo  # keep a reference alive
                age = max(0.0, time.perf_counter() - frame_time)
                self.fps_text.set(f"{self._get_fps():.0f} FPS")
                if age > 1.5:
                    self._set_status("Stream paused · waiting for frames…")
            except Exception:
                pass
        self.root.after(16, self._paint_latest_frame)

    def _get_fps(self) -> float:
        # Count frames over a rolling one-second sample.
        now = time.perf_counter()
        if not hasattr(self, "_fps_sample_time"):
            self._fps_sample_time = now
            self._fps_sample_count = self.frame_counter
            self._fps_value = 0.0
        if now - self._fps_sample_time >= 1.0:
            delta = self.frame_counter - self._fps_sample_count
            elapsed = now - self._fps_sample_time
            self._fps_value = delta / max(elapsed, 0.001)
            self._fps_sample_time = now
            self._fps_sample_count = self.frame_counter
        return getattr(self, "_fps_value", 0.0)

    def close(self) -> None:
        self.stop_event.set()
        try:
            if self.capture is not None:
                self.capture.release()
        except Exception:
            pass
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    OpenCastReceiver(root)
    root.mainloop()


if __name__ == "__main__":
    main()
