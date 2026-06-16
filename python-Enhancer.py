"""
python-Enhancer.py
Productivity Enhancer — prevents idle detection on Teams, Slack, Google Workspace, etc.

Features:
  - Mouse jiggler         : small random mouse movements
  - Auto-clicker          : optional safe-region clicks
  - Keyboard jiggler      : silent keypresses (Shift) to trip keyboard-based idle checks
  - Schedule mode         : only runs during configured work hours
  - Config file           : saves/loads your preferences automatically
  - Activity logging      : writes a log of every action taken
  - GUI                   : system-tray-style tkinter window with start/stop/status

Requirements:
    pip install pyautogui pystray Pillow

Usage:
    python python-Enhancer.py
"""

# ─────────────────────────────────────────────
#  Standard library
# ─────────────────────────────────────────────
import json
import logging
import os
import random
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

# ─────────────────────────────────────────────
#  Third-party
# ─────────────────────────────────────────────
try:
    import pyautogui
except ImportError:
    print("ERROR: pyautogui is not installed.  Run:  pip install pyautogui")
    sys.exit(1)

# pyautogui safety — move mouse to corner to abort
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05  # tiny global pause between pyautogui calls


# ═══════════════════════════════════════════════
#  PATHS
# ═══════════════════════════════════════════════
APP_DIR   = Path.home() / ".productivity_enhancer"
CONFIG_F  = APP_DIR / "config.json"
LOG_F     = APP_DIR / "activity.log"
APP_DIR.mkdir(parents=True, exist_ok=True)


# ═══════════════════════════════════════════════
#  LOGGING SETUP
# ═══════════════════════════════════════════════
logging.basicConfig(
    filename=str(LOG_F),
    level=logging.INFO,
    format="%(asctime)s  [%(levelname)s]  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("enhancer")


# ═══════════════════════════════════════════════
#  CONFIG  (load / save / defaults)
# ═══════════════════════════════════════════════
DEFAULT_CONFIG = {
    "interval":          60,     # seconds between actions
    "pixels":            30,     # max mouse movement in px
    "duration":          480,    # total run time in minutes (8 h)
    "mouse_jiggle":      True,
    "auto_click":        False,
    "keyboard_jiggle":   False,
    "schedule_enabled":  False,
    "schedule_start":    "09:00",
    "schedule_end":      "17:00",
    "schedule_days":     [0, 1, 2, 3, 4],   # Mon–Fri (0=Mon … 6=Sun)
}


def load_config() -> dict:
    if CONFIG_F.exists():
        try:
            with open(CONFIG_F) as f:
                saved = json.load(f)
            cfg = {**DEFAULT_CONFIG, **saved}   # merge; new defaults win for missing keys
            log.info("Config loaded from %s", CONFIG_F)
            return cfg
        except Exception as e:
            log.warning("Could not read config (%s); using defaults.", e)
    return dict(DEFAULT_CONFIG)


def save_config(cfg: dict) -> None:
    try:
        with open(CONFIG_F, "w") as f:
            json.dump(cfg, f, indent=2)
        log.info("Config saved to %s", CONFIG_F)
    except Exception as e:
        log.error("Could not save config: %s", e)


# ═══════════════════════════════════════════════
#  ACTIONS
# ═══════════════════════════════════════════════

def jiggle_mouse(pixels: int) -> str:
    """Move mouse randomly then return to origin."""
    dx = random.choice([-1, 1]) * random.randint(10, pixels)
    dy = random.choice([-1, 1]) * random.randint(10, pixels)
    pyautogui.moveRel(dx, dy, duration=0.25)
    time.sleep(0.15)
    pyautogui.moveRel(-dx, -dy, duration=0.25)
    return f"Mouse jiggled ±({abs(dx)}, {abs(dy)})px"


def auto_click() -> str:
    """Left-click at the current cursor position (safe — no target needed)."""
    x, y = pyautogui.position()
    pyautogui.click(x, y)
    return f"Auto-clicked at ({x}, {y})"


def jiggle_keyboard() -> str:
    """Press and release Shift — invisible to the active window but resets idle timers."""
    pyautogui.press("shift")
    return "Keyboard jiggle (Shift)"


def within_schedule(cfg: dict) -> bool:
    """Return True if current time falls within the configured schedule."""
    if not cfg["schedule_enabled"]:
        return True
    now = datetime.now()
    if now.weekday() not in cfg["schedule_days"]:
        return False
    try:
        start_h, start_m = map(int, cfg["schedule_start"].split(":"))
        end_h,   end_m   = map(int, cfg["schedule_end"].split(":"))
    except ValueError:
        return True
    start = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
    end   = now.replace(hour=end_h,   minute=end_m,   second=0, microsecond=0)
    return start <= now <= end


# ═══════════════════════════════════════════════
#  WORKER THREAD
# ═══════════════════════════════════════════════

class EnhancerWorker(threading.Thread):
    """Background thread that runs all actions on a timer."""

    def __init__(self, cfg: dict, status_cb, stop_cb):
        super().__init__(daemon=True)
        self.cfg       = cfg
        self.status_cb = status_cb   # callable(str) → update GUI label
        self.stop_cb   = stop_cb     # called when duration expires
        self._stop     = threading.Event()
        self.count     = 0

    def stop(self):
        self._stop.set()

    def run(self):
        cfg          = self.cfg
        end_time     = time.time() + cfg["duration"] * 60
        interval     = cfg["interval"]
        log.info(
            "Session started | duration=%dm interval=%ds mouse=%s click=%s keyboard=%s schedule=%s",
            cfg["duration"], interval,
            cfg["mouse_jiggle"], cfg["auto_click"],
            cfg["keyboard_jiggle"], cfg["schedule_enabled"],
        )

        try:
            while not self._stop.is_set() and time.time() < end_time:
                remaining_s = int(end_time - time.time())
                hrs, rem    = divmod(remaining_s, 3600)
                mins, secs  = divmod(rem, 60)
                self.status_cb(f"Running — {hrs:02d}:{mins:02d}:{secs:02d} left")

                if within_schedule(cfg):
                    actions_taken = []
                    try:
                        if cfg["mouse_jiggle"]:
                            actions_taken.append(jiggle_mouse(cfg["pixels"]))
                        if cfg["auto_click"]:
                            actions_taken.append(auto_click())
                        if cfg["keyboard_jiggle"]:
                            actions_taken.append(jiggle_keyboard())
                    except pyautogui.FailSafeException:
                        log.warning("Failsafe triggered — mouse moved to corner.")
                        self.status_cb("Stopped (failsafe)")
                        break

                    if actions_taken:
                        self.count += 1
                        msg = " | ".join(actions_taken)
                        log.info("Action #%d: %s", self.count, msg)
                else:
                    self.status_cb("Waiting (outside schedule)…")

                # Interruptible sleep
                deadline = time.time() + interval
                while not self._stop.is_set() and time.time() < deadline:
                    time.sleep(0.5)

        except Exception as e:
            log.error("Unexpected error in worker: %s", e)
            self.status_cb(f"Error: {e}")
            return

        log.info("Session ended | total actions: %d", self.count)
        self.stop_cb()


# ═══════════════════════════════════════════════
#  GUI
# ═══════════════════════════════════════════════

class App(tk.Tk):
    DARK_BG   = "#1e1e2e"
    PANEL_BG  = "#2a2a3e"
    ACCENT    = "#7c6af7"        # purple
    TEXT      = "#cdd6f4"
    MUTED     = "#6c7086"
    GREEN     = "#a6e3a1"
    RED       = "#f38ba8"
    FONT_HEAD = ("Segoe UI", 13, "bold")
    FONT_BODY = ("Segoe UI", 10)
    FONT_MONO = ("Consolas", 9)

    def __init__(self):
        super().__init__()
        self.cfg    = load_config()
        self.worker = None

        self.title("Productivity Enhancer")
        self.resizable(False, False)
        self.configure(bg=self.DARK_BG)
        self._apply_theme()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── Theme ──────────────────────────────────
    def _apply_theme(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame",       background=self.DARK_BG)
        style.configure("Panel.TFrame", background=self.PANEL_BG)
        style.configure("TLabel",       background=self.DARK_BG,  foreground=self.TEXT,   font=self.FONT_BODY)
        style.configure("Head.TLabel",  background=self.DARK_BG,  foreground=self.ACCENT, font=self.FONT_HEAD)
        style.configure("Muted.TLabel", background=self.PANEL_BG, foreground=self.MUTED,  font=self.FONT_MONO)
        style.configure("Status.TLabel",background=self.PANEL_BG, foreground=self.TEXT,   font=self.FONT_BODY)
        style.configure("TCheckbutton", background=self.DARK_BG,  foreground=self.TEXT,   font=self.FONT_BODY,
                        indicatorcolor=self.ACCENT)
        style.map("TCheckbutton", background=[("active", self.DARK_BG)])
        style.configure("TEntry",       fieldbackground=self.PANEL_BG, foreground=self.TEXT,
                        insertcolor=self.TEXT, font=self.FONT_BODY)
        style.configure("TSpinbox",     fieldbackground=self.PANEL_BG, foreground=self.TEXT,
                        arrowcolor=self.TEXT, font=self.FONT_BODY)
        style.configure("Start.TButton", background=self.ACCENT, foreground="#ffffff",
                        font=("Segoe UI", 11, "bold"), padding=8)
        style.map("Start.TButton",
                  background=[("active", "#6a59e0"), ("disabled", self.MUTED)])
        style.configure("Stop.TButton",  background=self.RED, foreground="#1e1e2e",
                        font=("Segoe UI", 11, "bold"), padding=8)
        style.map("Stop.TButton",
                  background=[("active", "#e07080"), ("disabled", self.MUTED)])

    # ── UI layout ──────────────────────────────
    def _build_ui(self):
        PAD = dict(padx=16, pady=6)

        # Header
        ttk.Label(self, text="⚡ Productivity Enhancer", style="Head.TLabel").pack(pady=(18, 4))
        ttk.Label(self, text="Keeps you active on Teams, Slack & Google Workspace",
                  style="Muted.TLabel", background=self.DARK_BG).pack(pady=(0, 10))

        ttk.Separator(self).pack(fill="x", padx=16)

        # ── Settings panel ──
        panel = ttk.Frame(self, style="Panel.TFrame", padding=14)
        panel.pack(fill="x", padx=16, pady=10)

        def row(parent, label, widget_fn, r):
            ttk.Label(parent, text=label, background=self.PANEL_BG,
                      foreground=self.TEXT, font=self.FONT_BODY).grid(
                row=r, column=0, sticky="w", pady=4, padx=(0, 12))
            widget_fn(parent, r)

        # Duration
        self._duration = tk.IntVar(value=self.cfg["duration"])
        def make_duration(p, r):
            f = ttk.Frame(p, style="Panel.TFrame")
            f.grid(row=r, column=1, sticky="w")
            ttk.Spinbox(f, from_=1, to=1440, textvariable=self._duration,
                        width=6).pack(side="left")
            ttk.Label(f, text=" minutes", background=self.PANEL_BG,
                      foreground=self.MUTED, font=self.FONT_BODY).pack(side="left")
        row(panel, "Duration", make_duration, 0)

        # Interval
        self._interval = tk.IntVar(value=self.cfg["interval"])
        def make_interval(p, r):
            f = ttk.Frame(p, style="Panel.TFrame")
            f.grid(row=r, column=1, sticky="w")
            ttk.Spinbox(f, from_=5, to=3600, textvariable=self._interval,
                        width=6).pack(side="left")
            ttk.Label(f, text=" seconds", background=self.PANEL_BG,
                      foreground=self.MUTED, font=self.FONT_BODY).pack(side="left")
        row(panel, "Interval", make_interval, 1)

        # Pixels
        self._pixels = tk.IntVar(value=self.cfg["pixels"])
        def make_pixels(p, r):
            f = ttk.Frame(p, style="Panel.TFrame")
            f.grid(row=r, column=1, sticky="w")
            ttk.Spinbox(f, from_=5, to=200, textvariable=self._pixels,
                        width=6).pack(side="left")
            ttk.Label(f, text=" px", background=self.PANEL_BG,
                      foreground=self.MUTED, font=self.FONT_BODY).pack(side="left")
        row(panel, "Mouse distance", make_pixels, 2)

        ttk.Separator(panel).grid(row=3, column=0, columnspan=2, sticky="ew", pady=8)

        # Feature checkboxes
        self._mouse_jiggle    = tk.BooleanVar(value=self.cfg["mouse_jiggle"])
        self._auto_click      = tk.BooleanVar(value=self.cfg["auto_click"])
        self._keyboard_jiggle = tk.BooleanVar(value=self.cfg["keyboard_jiggle"])

        for r, (label, var) in enumerate([
            ("🖱  Mouse jiggle",     self._mouse_jiggle),
            ("🖱  Auto-click",       self._auto_click),
            ("⌨  Keyboard jiggle",  self._keyboard_jiggle),
        ], start=4):
            cb = tk.Checkbutton(
                panel, text=label, variable=var,
                bg=self.PANEL_BG, fg=self.TEXT,
                activebackground=self.PANEL_BG, activeforeground=self.TEXT,
                selectcolor=self.ACCENT, font=self.FONT_BODY,
                relief="flat", bd=0,
            )
            cb.grid(row=r, column=0, columnspan=2, sticky="w", pady=2)

        ttk.Separator(panel).grid(row=7, column=0, columnspan=2, sticky="ew", pady=8)

        # Schedule
        self._sched_enabled = tk.BooleanVar(value=self.cfg["schedule_enabled"])
        self._sched_start   = tk.StringVar(value=self.cfg["schedule_start"])
        self._sched_end     = tk.StringVar(value=self.cfg["schedule_end"])

        tk.Checkbutton(
            panel, text="📅  Schedule mode", variable=self._sched_enabled,
            bg=self.PANEL_BG, fg=self.TEXT,
            activebackground=self.PANEL_BG, activeforeground=self.TEXT,
            selectcolor=self.ACCENT, font=self.FONT_BODY,
            relief="flat", bd=0, command=self._toggle_schedule,
        ).grid(row=8, column=0, columnspan=2, sticky="w", pady=2)

        self._sched_frame = ttk.Frame(panel, style="Panel.TFrame")
        self._sched_frame.grid(row=9, column=0, columnspan=2, sticky="w", padx=20)
        ttk.Label(self._sched_frame, text="Start:", background=self.PANEL_BG,
                  foreground=self.TEXT, font=self.FONT_BODY).pack(side="left")
        ttk.Entry(self._sched_frame, textvariable=self._sched_start, width=6).pack(side="left", padx=(4, 12))
        ttk.Label(self._sched_frame, text="End:", background=self.PANEL_BG,
                  foreground=self.TEXT, font=self.FONT_BODY).pack(side="left")
        ttk.Entry(self._sched_frame, textvariable=self._sched_end, width=6).pack(side="left", padx=4)
        self._toggle_schedule()

        # ── Status bar ──
        status_panel = ttk.Frame(self, style="Panel.TFrame", padding=(14, 8))
        status_panel.pack(fill="x", padx=16, pady=(0, 6))
        ttk.Label(status_panel, text="Status:", background=self.PANEL_BG,
                  foreground=self.MUTED, font=self.FONT_BODY).pack(side="left")
        self._status_label = ttk.Label(status_panel, text="Idle", style="Status.TLabel")
        self._status_label.pack(side="left", padx=8)

        # ── Buttons ──
        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=(4, 16))
        self._start_btn = ttk.Button(btn_frame, text="▶  Start",
                                     style="Start.TButton", command=self._start)
        self._start_btn.pack(side="left", padx=8)
        self._stop_btn  = ttk.Button(btn_frame, text="■  Stop",
                                     style="Stop.TButton", command=self._stop, state="disabled")
        self._stop_btn.pack(side="left", padx=8)

        # Log path hint
        ttk.Label(self, text=f"Log → {LOG_F}", style="Muted.TLabel",
                  background=self.DARK_BG).pack(pady=(0, 10))

    def _toggle_schedule(self):
        state = "normal" if self._sched_enabled.get() else "disabled"
        for child in self._sched_frame.winfo_children():
            try:
                if isinstance(child, (ttk.Entry, ttk.Spinbox, ttk.Button, ttk.Checkbutton, ttk.Combobox)):
                    child.configure(state=state)
            except tk.TclError:
                pass

    # ── Control ────────────────────────────────
    def _collect_cfg(self) -> dict:
        return {
            **self.cfg,
            "duration":          self._duration.get(),
            "interval":          self._interval.get(),
            "pixels":            self._pixels.get(),
            "mouse_jiggle":      self._mouse_jiggle.get(),
            "auto_click":        self._auto_click.get(),
            "keyboard_jiggle":   self._keyboard_jiggle.get(),
            "schedule_enabled":  self._sched_enabled.get(),
            "schedule_start":    self._sched_start.get(),
            "schedule_end":      self._sched_end.get(),
        }

    def _start(self):
        cfg = self._collect_cfg()
        if not any([cfg["mouse_jiggle"], cfg["auto_click"], cfg["keyboard_jiggle"]]):
            messagebox.showwarning("Nothing to do",
                                   "Enable at least one action (mouse, click, or keyboard).")
            return
        save_config(cfg)
        self.cfg = cfg
        self._start_btn.configure(state="disabled")
        self._stop_btn.configure(state="normal")
        self.worker = EnhancerWorker(cfg, self._set_status, self._on_done)
        self.worker.start()
        self._set_status("Starting…")

    def _stop(self):
        if self.worker:
            self.worker.stop()
        self._on_done()

    def _on_done(self):
        """Called from worker thread or Stop button — always run on main thread."""
        self.after(0, self._reset_ui)

    def _reset_ui(self):
        self._start_btn.configure(state="normal")
        self._stop_btn.configure(state="disabled")
        count = self.worker.count if self.worker else 0
        self._set_status(f"Idle — last session: {count} action(s)")
        self.worker = None

    def _set_status(self, msg: str):
        self.after(0, lambda: self._status_label.configure(text=msg))

    def _on_close(self):
        if self.worker and self.worker.is_alive():
            if messagebox.askyesno("Quit", "Enhancer is running. Stop and quit?"):
                self.worker.stop()
                self.destroy()
        else:
            self.destroy()


# ═══════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════
def new_func(App):
    app = App()

if __name__ == "__main__":
    new_func(App)