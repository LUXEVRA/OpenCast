"""OpenCast Native Windows receiver and separate OBS preview window.

Independent TCP/H.264 receiver. No scrcpy, ADB, or terminal required in the
packaged Windows build. Mouse click/drag and basic Android accessibility
shortcuts are sent over a second USB-tethered TCP channel.
"""
from __future__ import annotations

import json
import os
import platform
import re
import socket
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "flags;low_delay|probesize;64|analyzeduration;0")
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

import cv2
from PIL import Image, ImageTk

APP_NAME = "OpenCast Native"
VIDEO_PORT = 27183
CONTROL_PORT = 27184
STREAM_URL = f"tcp://0.0.0.0:{VIDEO_PORT}?listen=1&tcp_nodelay=1"
BG = "#080D18"
PANEL = "#111A2B"
PANEL_2 = "#17243A"
BORDER = "#263852"
TEXT = "#EDF4FF"
MUTED = "#91A2BA"
BLUE = "#75B8FF"
GREEN = "#5DE0B0"
AMBER = "#F4C96A"
RED = "#FF777D"


class PreviewWindow:
    """A dedicated top-level video window that OBS can select separately."""
    def __init__(self, app: "OpenCastReceiver") -> None:
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("OpenCast Preview | Android Screen")
        self.win.geometry("1040x760+120+80")
        self.win.minsize(520, 360)
        self.win.configure(bg="#03060C")
        self.win.protocol("WM_DELETE_WINDOW", self.hide)
        self.canvas = tk.Canvas(self.win, bg="#03060C", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_text(520, 360, text="OPENCAST PREVIEW\n\nWaiting for your Android screen…",
                                fill="#71839F", font=("Segoe UI", 18, "bold"), justify="center", tags="placeholder")
        self.image_ref = None
        self.source_size = (1080, 2340)
        self._press = None
        self._last_frame_stamp = 0.0
        self.canvas.bind("<ButtonPress-1>", self._on_down)
        self.canvas.bind("<ButtonRelease-1>", self._on_up)
        self.canvas.bind("<Button-3>", lambda _e: self.app.send_control({"action": "back"}))
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<KeyPress>", self._on_key)
        self.canvas.bind("<Button-1>", lambda _e: self.canvas.focus_set(), add="+")
        self.win.bind("<F11>", self.toggle_fullscreen)
        self.win.bind("<Escape>", self.leave_fullscreen)
        self.fullscreen = False
        self.win.lift()

    def show(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.canvas.focus_set()

    def hide(self) -> None:
        self.win.withdraw()

    def toggle_fullscreen(self, _event=None) -> None:
        self.fullscreen = not self.fullscreen
        self.win.attributes("-fullscreen", self.fullscreen)

    def leave_fullscreen(self, _event=None) -> None:
        if self.fullscreen:
            self.fullscreen = False
            self.win.attributes("-fullscreen", False)
        else:
            self.app.send_control({"action": "back"})

    def _content_rect(self):
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        sw, sh = self.source_size
        scale = min(cw / sw, ch / sh)
        dw, dh = sw * scale, sh * scale
        return (cw - dw) / 2, (ch - dh) / 2, dw, dh

    def _normalise(self, x: float, y: float):
        ox, oy, dw, dh = self._content_rect()
        if dw <= 0 or dh <= 0 or not (ox <= x <= ox + dw and oy <= y <= oy + dh):
            return None
        return max(0.0, min(1.0, (x - ox) / dw)), max(0.0, min(1.0, (y - oy) / dh))

    def _on_down(self, event):
        self.canvas.focus_set()
        self._press = (event.x, event.y, time.perf_counter())

    def _on_up(self, event):
        if not self._press:
            return
        sx, sy, started = self._press
        self._press = None
        a = self._normalise(sx, sy)
        b = self._normalise(event.x, event.y)
        if not a or not b:
            return
        distance = ((event.x - sx) ** 2 + (event.y - sy) ** 2) ** 0.5
        if distance < 9:
            self.app.send_control({"action": "tap", "x": a[0], "y": a[1]})
        else:
            duration = int(max(120, min(900, (time.perf_counter() - started) * 1000)))
            self.app.send_control({"action": "swipe", "x1": a[0], "y1": a[1], "x2": b[0], "y2": b[1], "duration": duration})

    def _on_wheel(self, event):
        pt = self._normalise(event.x, event.y)
        if not pt:
            return
        direction = -1 if event.delta > 0 else 1
        self.app.send_control({"action": "scroll", "x": pt[0], "y": pt[1], "direction": direction})

    def _on_key(self, event):
        key = event.keysym
        if key == "Escape":
            self.app.send_control({"action": "back"})
        elif key == "BackSpace":
            self.app.send_control({"action": "delete"})
        elif key == "Home":
            self.app.send_control({"action": "home"})
        elif key == "Return":
            self.app.send_control({"action": "enter"})
        elif key == "space":
            self.app.send_control({"action": "text", "value": " "})
        elif event.char and event.char.isprintable() and not (event.state & 0x4):
            self.app.send_control({"action": "text", "value": event.char})

    def draw(self, frame):
        if not self.win.winfo_exists() or not self.win.winfo_viewable():
            return
        h, w = frame.shape[:2]
        self.source_size = (w, h)
        cw = max(2, self.canvas.winfo_width())
        ch = max(2, self.canvas.winfo_height())
        scale = min(cw / w, ch / h)
        out_w, out_h = max(2, int(w * scale)), max(2, int(h * scale))
        resized = cv2.resize(frame, (out_w, out_h), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, ch // 2, image=photo, anchor="center")
        self.image_ref = photo


class OpenCastReceiver:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("OpenCast Native | Control Center")
        self.root.geometry("1180x760")
        self.root.minsize(980, 650)
        self.root.configure(bg=BG)
        self.stop_event = threading.Event()
        self.frame_lock = threading.Lock()
        self.latest_frame = None
        self.frame_counter = 0
        self.last_frame_time = 0.0
        self.capture = None
        self.video_thread = None
        self.control_thread = None
        self.control_client = None
        self.control_lock = threading.Lock()
        self.control_connected = False
        self.video_connected = False
        self.preview = None
        self._fps_sample_time = time.perf_counter()
        self._fps_sample_count = 0
        self._fps_value = 0.0
        self.status_var = tk.StringVar(value="STARTING RECEIVER")
        self.video_var = tk.StringVar(value="Waiting for phone")
        self.control_var = tk.StringVar(value="Control service not connected")
        self.fps_var = tk.StringVar(value="—")
        self.res_var = tk.StringVar(value="No video signal")
        self.ip_var = tk.StringVar(value=self._get_ipv4_text())
        self._style()
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.preview = PreviewWindow(self)
        self.video_thread = threading.Thread(target=self._video_loop, daemon=True, name="OpenCastVideo")
        self.video_thread.start()
        self.control_thread = threading.Thread(target=self._control_server, daemon=True, name="OpenCastControl")
        self.control_thread.start()
        self.root.after(100, self._ui_tick)
        self.root.after(5000, self._refresh_ips)

    def _style(self):
        style = ttk.Style()
        try: style.theme_use("clam")
        except tk.TclError: pass
        style.configure("OC.TButton", font=("Segoe UI", 10, "bold"), padding=(15, 10),
                        background="#203B5F", foreground=TEXT, borderwidth=0)
        style.map("OC.TButton", background=[("active", "#2D527F")])

    def _card(self, parent, **kwargs):
        return tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, **kwargs)

    def _build_ui(self):
        header = tk.Frame(self.root, bg="#0D1626", padx=26, pady=18)
        header.pack(fill="x")
        logo = tk.Frame(header, bg="#1D4169", width=44, height=44)
        logo.pack(side="left")
        logo.pack_propagate(False)
        tk.Label(logo, text="OC", bg="#1D4169", fg="#9BCBFF", font=("Segoe UI", 15, "bold")).pack(expand=True)
        brand = tk.Frame(header, bg="#0D1626")
        brand.pack(side="left", padx=13)
        tk.Label(brand, text="OPENCAST", bg="#0D1626", fg=TEXT, font=("Segoe UI", 19, "bold")).pack(anchor="w")
        tk.Label(brand, text="NATIVE SCREEN LINK  ·  USB EDITION", bg="#0D1626", fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(2, 0))
        tk.Label(header, text="FREE  •  OPEN SOURCE  •  NO SUBSCRIPTION", bg="#0D1626", fg=GREEN,
                 font=("Segoe UI", 9, "bold")).pack(side="right", pady=12)

        content = tk.Frame(self.root, bg=BG, padx=24, pady=22)
        content.pack(fill="both", expand=True)
        top = tk.Frame(content, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="Control center", bg=BG, fg=TEXT, font=("Segoe UI", 22, "bold")).pack(side="left")
        self.status_badge = tk.Label(top, textvariable=self.status_var, bg="#3A2F19", fg=AMBER,
                                     padx=12, pady=7, font=("Segoe UI", 9, "bold"))
        self.status_badge.pack(side="right")
        tk.Label(content, text="Connect your phone once. OpenCast Preview is a separate window designed for OBS Window Capture.",
                 bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(6, 18))

        cards = tk.Frame(content, bg=BG)
        cards.pack(fill="x")
        for i in range(3): cards.grid_columnconfigure(i, weight=1)
        self._metric_card(cards, 0, "VIDEO LINK", self.video_var, BLUE)
        self._metric_card(cards, 1, "INPUT CONTROL", self.control_var, GREEN)
        self._metric_card(cards, 2, "LIVE FRAME RATE", self.fps_var, AMBER, suffix="FPS")

        lower = tk.Frame(content, bg=BG)
        lower.pack(fill="both", expand=True, pady=(18, 0))
        lower.grid_columnconfigure(0, weight=3)
        lower.grid_columnconfigure(1, weight=2)
        left = self._card(lower, padx=20, pady=19)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        right = self._card(lower, padx=20, pady=19)
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        tk.Label(left, text="LIVE PREVIEW", bg=PANEL, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(left, textvariable=self.res_var, bg=PANEL, fg=TEXT, font=("Segoe UI", 20, "bold")).pack(anchor="w", pady=(7, 4))
        tk.Label(left, text="Video appears in its own movable window. OBS can select that window directly.",
                 bg=PANEL, fg=MUTED, wraplength=500, justify="left", font=("Segoe UI", 10)).pack(anchor="w", pady=(0, 14))
        ttk.Button(left, text="OPEN SEPARATE PREVIEW WINDOW", style="OC.TButton",
                   command=self.open_preview).pack(anchor="w")
        tk.Label(left, text="Preview controls: left click = tap · drag = swipe · wheel = scroll · right click / Esc = Back · Home = Home · type = text input",
                 bg=PANEL, fg="#AFC1D9", wraplength=520, justify="left", font=("Segoe UI", 9)).pack(anchor="w", pady=(16, 0))

        tk.Label(right, text="USB CONNECTION", bg=PANEL, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(right, text="PC IPv4 addresses", bg=PANEL, fg=TEXT, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(12, 4))
        tk.Label(right, textvariable=self.ip_var, bg=PANEL_2, fg="#CFE2FA", padx=12, pady=12,
                 wraplength=360, justify="left", font=("Consolas", 10)).pack(fill="x")
        tk.Label(right, text=f"Video TCP  {VIDEO_PORT}     Control TCP  {CONTROL_PORT}", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(10, 16))
        self._small_heading(right, "ONE-TIME SETUP")
        steps = ("1  Connect the phone with a USB data cable.\n"
                 "2  Enable Samsung USB tethering.\n"
                 "3  Enter the USB/RNDIS IPv4 address in the phone app.\n"
                 "4  Enable OpenCast Accessibility on the phone for mouse/touch control.\n"
                 "5  Start mirroring. Allow OpenCast through Windows Firewall on Private networks.")
        tk.Label(right, text=steps, bg=PANEL, fg="#BCCBE0", justify="left", wraplength=360,
                 font=("Segoe UI", 9), anchor="w").pack(anchor="w", pady=(7, 0))

        footer = tk.Frame(self.root, bg="#0D1626", padx=24, pady=10)
        footer.pack(fill="x")
        tk.Label(footer, text="VIDEO PREVIEW WINDOW TITLE: OpenCast Preview | Android Screen  ·  Choose this in OBS → Window Capture",
                 bg="#0D1626", fg="#7D91AE", font=("Segoe UI", 8)).pack(anchor="w")

    def _metric_card(self, parent, col, label, variable, accent, suffix=None):
        card = self._card(parent, padx=16, pady=13)
        card.grid(row=0, column=col, sticky="nsew", padx=6)
        tk.Label(card, text=label, bg=PANEL, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        sub = tk.Frame(card, bg=PANEL); sub.pack(anchor="w", pady=(5, 0))
        tk.Label(sub, textvariable=variable, bg=PANEL, fg=accent, font=("Segoe UI", 16, "bold")).pack(side="left")
        if suffix: tk.Label(sub, text=f" {suffix}", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", pady=(5, 0))

    @staticmethod
    def _small_heading(parent, value):
        tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", pady=(0, 9))
        tk.Label(parent, text=value, bg=PANEL, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")

    def _get_ipv4_text(self):
        found = []
        if platform.system() == "Windows":
            try:
                output = subprocess.check_output(["ipconfig"], text=True, errors="ignore", timeout=4)
                blocks = re.split(r"\r?\n\r?\n", output)
                for block in blocks:
                    if any(tag in block.lower() for tag in ("rndis", "usb", "ethernet")):
                        for line in block.splitlines():
                            if "IPv4" in line or "IP Address" in line:
                                match = re.search(r"(?:\d{1,3}\.){3}\d{1,3}", line)
                                if match and not match.group().startswith("127."):
                                    found.append(match.group())
                if not found:
                    for line in output.splitlines():
                        if "IPv4" in line:
                            match = re.search(r"(?:\d{1,3}\.){3}\d{1,3}", line)
                            if match and not match.group().startswith("127."):
                                found.append(match.group())
            except Exception:
                pass
        return "   •   ".join(dict.fromkeys(found)) or "Run ipconfig and use the USB/RNDIS adapter IPv4 address."

    def _refresh_ips(self):
        if self.stop_event.is_set(): return
        self.ip_var.set(self._get_ipv4_text())
        self.root.after(7000, self._refresh_ips)

    def open_preview(self):
        if self.preview:
            self.preview.show()

    def _video_loop(self):
        while not self.stop_event.is_set():
            cap = None
            try:
                cap = cv2.VideoCapture(STREAM_URL, cv2.CAP_FFMPEG)
                self.capture = cap
                if not cap.isOpened():
                    self._safe_ui(self.video_var.set, "Listener unavailable")
                    time.sleep(1.5)
                    continue
                while not self.stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        break
                    with self.frame_lock:
                        self.latest_frame = frame
                        self.frame_counter += 1
                        self.last_frame_time = time.perf_counter()
                cap.release(); self.capture = None
            except Exception as exc:
                self._safe_ui(self.video_var.set, f"Receiver error: {exc}")
                if cap: cap.release()
                self.capture = None
                time.sleep(1.0)
            if not self.stop_event.is_set():
                self._safe_ui(self.video_var.set, "Waiting for phone")
                time.sleep(0.6)

    def _control_server(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind(("0.0.0.0", CONTROL_PORT))
            server.listen(1)
            server.settimeout(1.0)
            self.control_listener = server
            while not self.stop_event.is_set():
                try: client, _addr = server.accept()
                except socket.timeout: continue
                except OSError: break
                client.settimeout(None)
                with self.control_lock:
                    old = self.control_client
                    self.control_client = client
                    self.control_connected = True
                if old:
                    try: old.close()
                    except OSError: pass
                self._safe_ui(self.control_var.set, "Phone input service connected")
                threading.Thread(target=self._watch_control_client, args=(client,), daemon=True).start()
        except OSError as exc:
            self._safe_ui(self.control_var.set, f"Control port error: {exc}")
        finally:
            try: server.close()
            except OSError: pass

    def _watch_control_client(self, client):
        try:
            reader = client.makefile("rb")
            while not self.stop_event.is_set():
                line = reader.readline()
                if not line:
                    break
                if line.strip() == b"READY":
                    self._safe_ui(self.control_var.set, "Phone input service connected")
        except OSError:
            pass
        finally:
            with self.control_lock:
                if self.control_client is client:
                    self.control_client = None
                    self.control_connected = False
                    self._safe_ui(self.control_var.set, "Control service not connected")
            try: client.close()
            except OSError: pass

    def send_control(self, command):
        payload = (json.dumps(command, separators=(",", ":")) + "\n").encode("utf-8")
        with self.control_lock:
            client = self.control_client
            if not client:
                return False
            try:
                client.sendall(payload)
                return True
            except OSError:
                self.control_client = None
                self.control_connected = False
                return False

    def _safe_ui(self, callback, *args):
        try: self.root.after(0, callback, *args)
        except tk.TclError: pass

    def _ui_tick(self):
        if self.stop_event.is_set(): return
        now = time.perf_counter()
        if now - self._fps_sample_time >= 1.0:
            self._fps_value = (self.frame_counter - self._fps_sample_count) / max(0.001, now - self._fps_sample_time)
            self._fps_sample_time = now
            self._fps_sample_count = self.frame_counter
        with self.frame_lock:
            frame = self.latest_frame
            stamp = self.last_frame_time
        active = frame is not None and now - stamp < 1.5
        self.video_var.set("Video connected" if active else "Waiting for phone")
        self.fps_var.set(f"{self._fps_value:.0f}")
        self.status_var.set("LIVE STREAM" if active else "WAITING FOR PHONE")
        self.status_badge.configure(bg="#153C32" if active else "#3A2F19", fg=GREEN if active else AMBER)
        if active and frame is not None:
            h, w = frame.shape[:2]
            self.res_var.set(f"{w} × {h}")
            if self.preview:
                try: self.preview.draw(frame)
                except tk.TclError: pass
        self.root.after(16, self._ui_tick)

    def close(self):
        self.stop_event.set()
        try:
            if getattr(self, "control_listener", None): self.control_listener.close()
        except OSError: pass
        with self.control_lock:
            try:
                if self.control_client: self.control_client.close()
            except OSError: pass
            self.control_client = None
        try:
            if self.capture: self.capture.release()
        except Exception: pass
        try:
            if self.preview and self.preview.win.winfo_exists(): self.preview.win.destroy()
        except tk.TclError: pass
        self.root.destroy()


def main():
    root = tk.Tk()
    OpenCastReceiver(root)
    root.mainloop()


if __name__ == "__main__":
    main()
