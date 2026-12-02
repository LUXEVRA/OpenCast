"""OpenCast Native Windows PC receiver — responsive desktop + OBS preview.

PC-only upgrade. The Android sender/protocol is intentionally unchanged.
Video: H.264 over the existing USB-tethered TCP link (27183).
Input: JSON touch commands over the existing control TCP link (27184).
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
BG = "#090D17"
PANEL = "#111A2A"
PANEL_ALT = "#17243A"
BORDER = "#293A54"
TEXT = "#EEF4FF"
MUTED = "#91A2BA"
BLUE = "#79B9FF"
GREEN = "#62DDB2"
AMBER = "#F2C96B"
RED = "#FF777D"


class PreviewWindow:
    """Separate, OBS-selectable preview that auto-resizes on orientation changes."""
    def __init__(self, app: "OpenCastReceiver") -> None:
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("OpenCast Preview | Android Screen")
        self.win.geometry("1180x760+80+70")
        self.win.minsize(460, 360)
        self.win.configure(bg="#03060C")
        self.win.protocol("WM_DELETE_WINDOW", self.hide)

        self.toolbar = tk.Frame(self.win, bg="#111A2A", padx=12, pady=8)
        self.toolbar.pack(fill="x")
        tk.Label(self.toolbar, text="OPENCAST PREVIEW", bg="#111A2A", fg=TEXT,
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        self.orientation_var = tk.StringVar(value="WAITING FOR PHONE")
        tk.Label(self.toolbar, textvariable=self.orientation_var, bg="#111A2A", fg=GREEN,
                 font=("Segoe UI", 8, "bold")).pack(side="left", padx=(14, 0))
        self.fit_button = tk.Button(self.toolbar, text="FIT SCREEN", command=self.set_fit,
                                    bg="#24466D", fg=TEXT, activebackground="#315B8A",
                                    activeforeground=TEXT, relief="flat", padx=11, pady=6,
                                    font=("Segoe UI", 8, "bold"), cursor="hand2")
        self.fit_button.pack(side="right", padx=(6, 0))
        self.fill_button = tk.Button(self.toolbar, text="FILL WINDOW", command=self.set_fill,
                                     bg="#1B293D", fg=TEXT, activebackground="#315B8A",
                                     activeforeground=TEXT, relief="flat", padx=11, pady=6,
                                     font=("Segoe UI", 8, "bold"), cursor="hand2")
        self.fill_button.pack(side="right", padx=(6, 0))
        self.auto_button = tk.Button(self.toolbar, text="AUTO WINDOW: ON", command=self.toggle_auto_window,
                                     bg="#1E483D", fg=TEXT, activebackground="#28644F",
                                     activeforeground=TEXT, relief="flat", padx=11, pady=6,
                                     font=("Segoe UI", 8, "bold"), cursor="hand2")
        self.auto_button.pack(side="right", padx=(6, 0))
        self.full_button = tk.Button(self.toolbar, text="FULLSCREEN", command=self.toggle_fullscreen,
                                     bg="#1B293D", fg=TEXT, activebackground="#315B8A",
                                     activeforeground=TEXT, relief="flat", padx=11, pady=6,
                                     font=("Segoe UI", 8, "bold"), cursor="hand2")
        self.full_button.pack(side="right", padx=(6, 0))

        self.canvas = tk.Canvas(self.win, bg="#03060C", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_text(600, 330, text="OPENCAST PREVIEW\n\nWaiting for your Android screen…",
                                fill="#71839F", font=("Segoe UI", 18, "bold"), justify="center", tags="placeholder")
        self.footer = tk.Label(self.win, text="Mouse: click = tap  ·  drag = swipe  ·  wheel = scroll  ·  right-click = Back  ·  F11 = Fullscreen",
                               bg="#111A2A", fg=MUTED, anchor="w", padx=12, pady=7,
                               font=("Segoe UI", 8))
        self.footer.pack(fill="x")

        self.image_ref = None
        self.source_size = (1080, 2340)
        self.mode = "fit"  # fit preserves every pixel; fill is an optional crop-to-window mode.
        self.auto_window = True
        self._last_orientation = None
        self._last_geometry_change = 0.0
        self._press = None
        self.fullscreen = False
        self._last_drawn_frame = 0.0

        self.canvas.bind("<ButtonPress-1>", self._on_down)
        self.canvas.bind("<ButtonRelease-1>", self._on_up)
        self.canvas.bind("<Button-3>", lambda _e: self.app.send_control({"action": "back"}))
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self._on_wheel_delta(e, 120))
        self.canvas.bind("<Button-5>", lambda e: self._on_wheel_delta(e, -120))
        self.canvas.bind("<KeyPress>", self._on_key)
        self.canvas.bind("<Button-1>", lambda _e: self.canvas.focus_set(), add="+")
        self.win.bind("<F11>", self.toggle_fullscreen)
        self.win.bind("<Escape>", self.leave_fullscreen)
        self.win.bind("<Configure>", self._on_window_resize)
        self.win.lift()

    def show(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.canvas.focus_set()

    def hide(self) -> None:
        self.win.withdraw()

    def set_fit(self) -> None:
        self.mode = "fit"
        self._style_mode_buttons()

    def set_fill(self) -> None:
        self.mode = "fill"
        self._style_mode_buttons()

    def _style_mode_buttons(self) -> None:
        fit_on = self.mode == "fit"
        self.fit_button.configure(bg="#24466D" if fit_on else "#1B293D")
        self.fill_button.configure(bg="#24466D" if not fit_on else "#1B293D")

    def toggle_auto_window(self) -> None:
        self.auto_window = not self.auto_window
        self.auto_button.configure(text=f"AUTO WINDOW: {'ON' if self.auto_window else 'OFF'}",
                                   bg="#1E483D" if self.auto_window else "#4A3440")
        if self.auto_window and self.source_size:
            self._resize_for_orientation(*self.source_size, force=True)

    def toggle_fullscreen(self, _event=None) -> None:
        self.fullscreen = not self.fullscreen
        self.win.attributes("-fullscreen", self.fullscreen)
        self.full_button.configure(text="EXIT FULLSCREEN" if self.fullscreen else "FULLSCREEN")

    def leave_fullscreen(self, _event=None) -> None:
        if self.fullscreen:
            self.fullscreen = False
            self.win.attributes("-fullscreen", False)
            self.full_button.configure(text="FULLSCREEN")
        else:
            self.app.send_control({"action": "back"})

    def _on_window_resize(self, _event=None) -> None:
        # Repainting is driven by the receiver's frame timer; no work is done here.
        pass

    def _resize_for_orientation(self, source_w: int, source_h: int, force: bool = False) -> None:
        if not self.auto_window or self.fullscreen:
            return
        try:
            if self.win.state() == "zoomed":
                return
        except tk.TclError:
            pass
        orientation = "LANDSCAPE" if source_w >= source_h else "PORTRAIT"
        now = time.monotonic()
        if not force and orientation == self._last_orientation:
            return
        if not force and now - self._last_geometry_change < 0.7:
            return

        screen_w = self.win.winfo_screenwidth()
        screen_h = self.win.winfo_screenheight()
        max_w = max(560, min(screen_w - 90, 1600))
        max_h = max(480, min(screen_h - 130, 1050))
        ratio = source_w / max(1, source_h)
        toolbar_h = 42
        footer_h = 28
        frame_h_available = max_h - toolbar_h - footer_h

        if orientation == "LANDSCAPE":
            win_w = max_w
            frame_h = win_w / ratio
            if frame_h > frame_h_available:
                frame_h = frame_h_available
                win_w = int(frame_h * ratio)
            win_h = int(frame_h + toolbar_h + footer_h)
        else:
            frame_h = frame_h_available
            frame_w = frame_h * ratio
            win_w = int(max(460, min(max_w, frame_w)))
            if frame_w > max_w:
                frame_w = max_w
                frame_h = frame_w / ratio
            win_h = int(min(max_h, frame_h + toolbar_h + footer_h))

        win_w = max(460, min(screen_w - 60, int(win_w)))
        win_h = max(360, min(screen_h - 80, int(win_h)))
        x = max(10, (screen_w - win_w) // 2)
        y = max(10, (screen_h - win_h) // 2)
        try:
            self.win.geometry(f"{win_w}x{win_h}+{x}+{y}")
            self._last_orientation = orientation
            self._last_geometry_change = now
        except tk.TclError:
            pass

    def _content_rect(self):
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        sw, sh = self.source_size
        scale = min(cw / max(1, sw), ch / max(1, sh)) if self.mode == "fit" else max(cw / max(1, sw), ch / max(1, sh))
        dw, dh = sw * scale, sh * scale
        return (cw - dw) / 2, (ch - dh) / 2, dw, dh

    def _normalise(self, x: float, y: float):
        ox, oy, dw, dh = self._content_rect()
        if dw <= 0 or dh <= 0:
            return None
        nx, ny = (x - ox) / dw, (y - oy) / dh
        if not (0.0 <= nx <= 1.0 and 0.0 <= ny <= 1.0):
            return None
        return max(0.0, min(1.0, nx)), max(0.0, min(1.0, ny))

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
            duration = int(max(80, min(900, (time.perf_counter() - started) * 1000)))
            self.app.send_control({"action": "swipe", "x1": a[0], "y1": a[1],
                                   "x2": b[0], "y2": b[1], "duration": duration})

    def _on_wheel_delta(self, event, delta):
        event.delta = delta
        self._on_wheel(event)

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

    def draw(self, frame) -> None:
        if not self.win.winfo_exists() or not self.win.winfo_viewable():
            return
        h, w = frame.shape[:2]
        if (w, h) != self.source_size or self._last_orientation is None:
            self.source_size = (w, h)
            self.orientation_var.set(f"{w} × {h}  ·  {'LANDSCAPE' if w >= h else 'PORTRAIT'}")
            self._resize_for_orientation(w, h)
        cw = max(2, self.canvas.winfo_width())
        ch = max(2, self.canvas.winfo_height())
        ox, oy, dw, dh = self._content_rect()
        out_w, out_h = max(2, int(dw)), max(2, int(dh))
        interpolation = cv2.INTER_AREA if out_w < w or out_h < h else cv2.INTER_LINEAR
        resized = cv2.resize(frame, (out_w, out_h), interpolation=interpolation)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.canvas.delete("all")
        self.canvas.create_image(cw / 2, ch / 2, image=photo, anchor="center")
        self.image_ref = photo


class OpenCastReceiver:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("OpenCast Native | PC Control Center")
        self.root.geometry("1440x900")
        self.root.minsize(1040, 660)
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
        self.main_image_ref = None
        self._last_main_preview = 0.0
        self._fps_sample_time = time.perf_counter()
        self._fps_sample_count = 0
        self._fps_value = 0.0
        self.status_var = tk.StringVar(value="STARTING RECEIVER")
        self.video_var = tk.StringVar(value="Waiting for phone")
        self.control_var = tk.StringVar(value="Waiting for phone input service")
        self.fps_var = tk.StringVar(value="—")
        self.res_var = tk.StringVar(value="No video signal")
        self.ip_var = tk.StringVar(value=self._get_ipv4_text())
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.preview = PreviewWindow(self)
        self.video_thread = threading.Thread(target=self._video_loop, daemon=True, name="OpenCastVideo")
        self.video_thread.start()
        self.control_thread = threading.Thread(target=self._control_server, daemon=True, name="OpenCastControl")
        self.control_thread.start()
        self.root.after(50, self._ui_tick)
        self.root.after(6000, self._refresh_ips)

    def _card(self, parent, **kwargs):
        return tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, **kwargs)

    def _button(self, parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command,
                         bg="#24466D" if primary else PANEL_ALT, fg=TEXT,
                         activebackground="#315B8A", activeforeground=TEXT,
                         relief="flat", bd=0, padx=14, pady=10,
                         font=("Segoe UI", 9, "bold"), cursor="hand2")

    def _build_ui(self):
        # Top bar
        header = tk.Frame(self.root, bg="#0D1626", padx=22, pady=13)
        header.pack(fill="x")
        logo = tk.Frame(header, bg="#1E426C", width=42, height=42)
        logo.pack(side="left")
        logo.pack_propagate(False)
        tk.Label(logo, text="OC", bg="#1E426C", fg="#B8D9FF",
                 font=("Segoe UI", 14, "bold")).pack(expand=True)
        brand = tk.Frame(header, bg="#0D1626")
        brand.pack(side="left", padx=12)
        tk.Label(brand, text="OPENCAST", bg="#0D1626", fg=TEXT,
                 font=("Segoe UI", 17, "bold")).pack(anchor="w")
        tk.Label(brand, text="NATIVE SCREEN LINK  ·  PC EDITION", bg="#0D1626", fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.status_badge = tk.Label(header, textvariable=self.status_var, bg="#3A2F19", fg=AMBER,
                                     padx=12, pady=8, font=("Segoe UI", 8, "bold"))
        self.status_badge.pack(side="right", padx=(12, 0))
        tk.Label(header, text="FREE  ·  OPEN SOURCE  ·  NO SUBSCRIPTION", bg="#0D1626", fg=GREEN,
                 font=("Segoe UI", 8, "bold")).pack(side="right", padx=10)

        # Three-column desktop layout inspired by the user's widescreen reference.
        body = tk.Frame(self.root, bg=BG, padx=14, pady=14)
        body.pack(fill="both", expand=True)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, minsize=178, weight=0)
        body.grid_columnconfigure(1, minsize=420, weight=1)
        body.grid_columnconfigure(2, minsize=270, weight=0)

        nav = self._card(body, padx=13, pady=15)
        nav.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(nav, text="WORKSPACE", bg=PANEL, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self._nav_item(nav, "▣", "Live preview", True)
        self._nav_item(nav, "⌁", "USB connection", False)
        self._nav_item(nav, "◉", "Mouse & touch", False)
        self._nav_item(nav, "▤", "OBS output", False)
        tk.Frame(nav, bg=BORDER, height=1).pack(fill="x", pady=15)
        tk.Label(nav, text="QUICK ACTIONS", bg=PANEL, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self._button(nav, "Open OBS Preview", self.open_preview, primary=True).pack(fill="x", pady=(12, 7))
        self._button(nav, "Fullscreen Preview", self.toggle_preview_fullscreen).pack(fill="x", pady=4)
        self._button(nav, "Refresh IP Addresses", self._refresh_ips).pack(fill="x", pady=4)
        tk.Frame(nav, bg=BORDER, height=1).pack(fill="x", pady=15)
        tk.Label(nav, text="INPUT SHORTCUTS", bg=PANEL, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Label(nav, text="Click  ·  Tap\nDrag  ·  Swipe\nWheel  ·  Scroll\nRight-click  ·  Back\nHome  ·  Home\nType  ·  Text field",
                 bg=PANEL, fg="#B7C8DE", justify="left", font=("Segoe UI", 9),
                 anchor="w").pack(fill="x", pady=(9, 0))

        center = self._card(body, padx=14, pady=13)
        center.grid(row=0, column=1, sticky="nsew", padx=4)
        center.grid_rowconfigure(2, weight=1)
        center.grid_columnconfigure(0, weight=1)
        stage_head = tk.Frame(center, bg=PANEL)
        stage_head.grid(row=0, column=0, sticky="ew")
        tk.Label(stage_head, text="LIVE SCREEN", bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 14, "bold")).pack(side="left")
        tk.Label(stage_head, textvariable=self.res_var, bg=PANEL, fg=BLUE,
                 font=("Segoe UI", 9, "bold")).pack(side="right")
        tk.Label(center, text="The separate preview window is the OBS capture source. This view follows the incoming orientation.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=1, column=0, sticky="ew", pady=(5, 10))
        self.main_canvas = tk.Canvas(center, bg="#03060C", highlightthickness=0)
        self.main_canvas.grid(row=2, column=0, sticky="nsew")
        self.main_canvas.create_text(380, 250, text="WAITING FOR ANDROID SCREEN\n\nConnect USB · Start mirror on your phone",
                                     fill="#71839F", font=("Segoe UI", 14, "bold"), justify="center", tags="placeholder")
        bottom = tk.Frame(center, bg=PANEL)
        bottom.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self._metric(bottom, "VIDEO", self.video_var, BLUE).pack(side="left", fill="x", expand=True)
        self._metric(bottom, "INPUT", self.control_var, GREEN).pack(side="left", fill="x", expand=True, padx=(8, 0))
        self._metric(bottom, "FPS", self.fps_var, AMBER).pack(side="left", fill="x", expand=True, padx=(8, 0))

        side = self._card(body, padx=14, pady=15)
        side.grid(row=0, column=2, sticky="nsew", padx=(8, 0))
        tk.Label(side, text="DEVICE CONNECTION", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Label(side, text="USB / RNDIS IPv4", bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(13, 5))
        tk.Label(side, textvariable=self.ip_var, bg=PANEL_ALT, fg="#CFE2FA", padx=10, pady=12,
                 wraplength=235, justify="left", font=("Consolas", 9)).pack(fill="x")
        tk.Label(side, text=f"VIDEO TCP  {VIDEO_PORT}\nINPUT TCP  {CONTROL_PORT}", bg=PANEL, fg=MUTED,
                 justify="left", font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(11, 18))
        tk.Frame(side, bg=BORDER, height=1).pack(fill="x", pady=(0, 12))
        tk.Label(side, text="ONE-TIME PHONE SETUP", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        setup_text = (
            "1  Connect the USB data cable.\n\n"
            "2  Enable Samsung USB tethering.\n\n"
            "3  Enter this PC's USB/RNDIS IPv4 in the phone app.\n\n"
            "4  Enable OpenCast accessibility input on Android.\n\n"
            "5  Start mirroring and allow OpenCast through Windows Firewall on Private networks."
        )
        tk.Label(side, text=setup_text, bg=PANEL, fg="#B9C9DE", justify="left",
                 wraplength=235, font=("Segoe UI", 9)).pack(anchor="w", pady=(9, 0))
        tk.Frame(side, bg=BORDER, height=1).pack(fill="x", pady=14)
        tk.Label(side, text="OBS STUDIO", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Label(side, text="Window Capture → OpenCast Preview | Android Screen. The preview is a separate resizable window.",
                 bg=PANEL, fg="#B9C9DE", justify="left", wraplength=235,
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))

        footer = tk.Frame(self.root, bg="#0D1626", padx=20, pady=8)
        footer.pack(fill="x")
        tk.Label(footer, text="PC-ONLY ORIENTATION UPDATE  ·  ANDROID APP / STREAM PROTOCOL UNCHANGED  ·  OBS: CAPTURE THE SEPARATE PREVIEW WINDOW",
                 bg="#0D1626", fg="#7D91AE", font=("Segoe UI", 8)).pack(anchor="w")

    def _nav_item(self, parent, symbol, label, selected):
        bg = "#1B3554" if selected else PANEL
        fg = BLUE if selected else "#B8C7DA"
        row = tk.Frame(parent, bg=bg, padx=9, pady=10)
        row.pack(fill="x", pady=3)
        tk.Label(row, text=symbol, bg=bg, fg=fg, font=("Segoe UI Symbol", 12, "bold")).pack(side="left")
        tk.Label(row, text=label, bg=bg, fg=fg, font=("Segoe UI", 9, "bold" if selected else "normal")).pack(side="left", padx=9)

    def _metric(self, parent, label, variable, accent):
        box = tk.Frame(parent, bg=PANEL_ALT, padx=10, pady=8)
        tk.Label(box, text=label, bg=PANEL_ALT, fg=MUTED,
                 font=("Segoe UI", 7, "bold")).pack(anchor="w")
        tk.Label(box, textvariable=variable, bg=PANEL_ALT, fg=accent,
                 font=("Segoe UI", 9, "bold"), wraplength=180, justify="left").pack(anchor="w", pady=(4, 0))
        return box

    def open_preview(self):
        if self.preview:
            self.preview.show()

    def toggle_preview_fullscreen(self):
        if self.preview:
            self.preview.show()
            self.preview.toggle_fullscreen()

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
        if self.stop_event.is_set():
            return
        self.ip_var.set(self._get_ipv4_text())
        self.root.after(7000, self._refresh_ips)

    def _video_loop(self):
        while not self.stop_event.is_set():
            cap = None
            try:
                cap = cv2.VideoCapture(STREAM_URL, cv2.CAP_FFMPEG)
                self.capture = cap
                if not cap.isOpened():
                    self._safe_ui(self.video_var.set, "Listener unavailable")
                    time.sleep(1.2)
                    continue
                self.video_connected = True
                while not self.stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        break
                    with self.frame_lock:
                        self.latest_frame = frame
                        self.frame_counter += 1
                        self.last_frame_time = time.perf_counter()
                cap.release()
                self.capture = None
            except Exception as exc:
                self._safe_ui(self.video_var.set, f"Receiver error: {exc}")
                if cap:
                    cap.release()
                self.capture = None
                time.sleep(1.0)
            self.video_connected = False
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
                try:
                    client, _addr = server.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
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
                    self._safe_ui(self.control_var.set, "Waiting for phone input service")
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

    def _draw_main_preview(self, frame):
        if not self.main_canvas.winfo_exists():
            return
        h, w = frame.shape[:2]
        cw = max(2, self.main_canvas.winfo_width())
        ch = max(2, self.main_canvas.winfo_height())
        scale = min(cw / w, ch / h)
        out_w, out_h = max(2, int(w * scale)), max(2, int(h * scale))
        resized = cv2.resize(frame, (out_w, out_h), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.main_canvas.delete("all")
        self.main_canvas.create_image(cw // 2, ch // 2, image=photo, anchor="center")
        self.main_image_ref = photo

    def _ui_tick(self):
        if self.stop_event.is_set():
            return
        now = time.perf_counter()
        if now - self._fps_sample_time >= 1.0:
            self._fps_value = (self.frame_counter - self._fps_sample_count) / max(0.001, now - self._fps_sample_time)
            self._fps_sample_time = now
            self._fps_sample_count = self.frame_counter
        with self.frame_lock:
            frame = self.latest_frame
            stamp = self.last_frame_time
        active = frame is not None and now - stamp < 1.5
        self.video_var.set("LIVE" if active else "Waiting for phone")
        self.fps_var.set(f"{self._fps_value:.0f} FPS")
        self.status_var.set("LIVE STREAM" if active else "WAITING FOR PHONE")
        self.status_badge.configure(bg="#153C32" if active else "#3A2F19", fg=GREEN if active else AMBER)
        if active and frame is not None:
            h, w = frame.shape[:2]
            self.res_var.set(f"{w} × {h}  ·  {'LANDSCAPE' if w >= h else 'PORTRAIT'}")
            if self.preview:
                try: self.preview.draw(frame)
                except tk.TclError: pass
            # Lower-rate dashboard preview keeps extra scaling work off the video hot path.
            if now - self._last_main_preview >= 0.10:
                self._last_main_preview = now
                try: self._draw_main_preview(frame)
                except tk.TclError: pass
        else:
            if self.preview:
                self.preview.orientation_var.set("WAITING FOR PHONE")
        self.root.after(33, self._ui_tick)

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
