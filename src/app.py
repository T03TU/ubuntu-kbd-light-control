"""
app.py — ASUS TUF Keyboard Lighting Control Center
Main GUI application built with tkinter.

Design language: dark gaming aesthetic matching TUF branding —
deep charcoal surfaces, amber accent (TUF orange), monospaced
status readouts, subtle separator lines. No unnecessary chrome.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import logging
import threading
import queue
from typing import Optional

from hardware import KeyboardController, EFFECTS, SPEED_LABELS, DIRECTION_LABELS, MAX_BRIGHTNESS

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Palette (TUF dark theme)
# ---------------------------------------------------------------------------
C = {
    "bg":          "#0f0f0f",   # near-black surface
    "panel":       "#1a1a1a",   # card / panel background
    "border":      "#2a2a2a",   # subtle separator
    "amber":       "#f5a623",   # TUF orange / primary accent
    "amber_dim":   "#a06a10",   # muted accent
    "amber_glow":  "#ffbe5c",   # hover / active
    "green":       "#4caf6e",   # success / on state
    "red":         "#e05252",   # error / off state
    "text":        "#e8e8e8",   # primary text
    "text_muted":  "#707070",   # secondary text
    "text_dim":    "#404040",   # disabled / placeholder
    "warn":        "#d4813a",   # warning banner
}

FONT_HEADING = ("JetBrains Mono", 13, "bold")
FONT_BODY    = ("JetBrains Mono", 10)
FONT_SMALL   = ("JetBrains Mono", 8)
FONT_STATUS  = ("JetBrains Mono", 9)
FONT_LARGE   = ("JetBrains Mono", 22, "bold")

FALLBACK_MONO = ("Courier", 10)   # used if JetBrains Mono absent


def _resolve_font(preferred, fallback):
    """Return preferred font tuple if the family is available, else fallback."""
    try:
        import tkinter.font as tkfont
        root_temp = tk.Tk()
        root_temp.withdraw()
        available = tkfont.families()
        root_temp.destroy()
        if preferred[0] in available:
            return preferred
    except Exception:
        pass
    return (fallback[0],) + preferred[1:]


class StatusBar(tk.Frame):
    """One-line status bar at the bottom of the window."""

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=C["panel"], **kw)
        self._var = tk.StringVar(value="Ready.")
        lbl = tk.Label(
            self, textvariable=self._var,
            bg=C["panel"], fg=C["text_muted"],
            font=FONT_STATUS, anchor="w", padx=10,
        )
        lbl.pack(side="left", fill="x", expand=True)

    def set(self, msg: str, level: str = "info"):
        colours = {"info": C["text_muted"], "ok": C["green"],
                   "warn": C["warn"], "error": C["red"]}
        for w in self.winfo_children():
            w.configure(fg=colours.get(level, C["text_muted"]))
        self._var.set(msg)


class SectionLabel(tk.Label):
    """Styled section-heading label."""

    def __init__(self, parent, text, **kw):
        super().__init__(
            parent, text=text.upper(),
            bg=C["bg"], fg=C["amber_dim"],
            font=FONT_SMALL, anchor="w",
            padx=2, pady=6, **kw,
        )


class Divider(tk.Frame):
    """Thin horizontal separator line."""

    def __init__(self, parent, **kw):
        super().__init__(parent, height=1, bg=C["border"], **kw)


class ToggleButton(tk.Button):
    """
    A two-state toggle button: ON (green) / OFF (red).
    Calls command(state: bool) when toggled.
    """

    def __init__(self, parent, initial_state: bool, command, **kw):
        self._state = initial_state
        self._command = command
        super().__init__(
            parent,
            text=self._label(),
            bg=self._bg(), fg=C["bg"],
            activebackground=self._bg(),
            activeforeground=C["bg"],
            font=("JetBrains Mono", 11, "bold"),
            relief="flat", cursor="hand2",
            width=10, pady=8,
            command=self._toggle,
            **kw,
        )

    def _label(self):
        return "◉  ON" if self._state else "○  OFF"

    def _bg(self):
        return C["green"] if self._state else C["red"]

    def _toggle(self):
        self._state = not self._state
        self._refresh()
        self._command(self._state)

    def set_state(self, on: bool):
        self._state = on
        self._refresh()

    def _refresh(self):
        self.configure(
            text=self._label(),
            bg=self._bg(),
            activebackground=self._bg(),
        )


class BrightnessSlider(tk.Frame):
    """Horizontal brightness control (0–3 with labelled stops)."""

    def __init__(self, parent, initial: int, on_change, **kw):
        super().__init__(parent, bg=C["bg"], **kw)
        self._callback = on_change

        tk.Label(self, text="BRIGHTNESS", bg=C["bg"], fg=C["text_muted"],
                 font=FONT_SMALL).grid(row=0, column=0, sticky="w")

        self._var = tk.IntVar(value=initial)
        self._slider = tk.Scale(
            self,
            from_=0, to=MAX_BRIGHTNESS,
            orient="horizontal",
            variable=self._var,
            command=self._on_change,
            bg=C["bg"], fg=C["text"],
            troughcolor=C["border"],
            activebackground=C["amber"],
            highlightthickness=0,
            sliderlength=20,
            showvalue=False,
            length=220,
        )
        self._slider.grid(row=1, column=0, columnspan=5, sticky="ew")

        labels_frame = tk.Frame(self, bg=C["bg"])
        labels_frame.grid(row=2, column=0, columnspan=5, sticky="ew")
        for i, lbl in enumerate(["Off", "Low", "Med", "High"]):
            tk.Label(
                labels_frame, text=lbl, bg=C["bg"],
                fg=C["text_dim"], font=FONT_SMALL,
            ).pack(side="left", expand=True)

        self._val_label = tk.Label(
            self, text=self._level_text(initial),
            bg=C["bg"], fg=C["amber"], font=FONT_STATUS,
        )
        self._val_label.grid(row=0, column=5, padx=(8, 0))

    def _level_text(self, val: int) -> str:
        return ["Off", "Low", "Medium", "High"][val]

    def _on_change(self, val):
        v = int(float(val))
        self._val_label.configure(text=self._level_text(v))
        self._callback(v)

    def set_value(self, val: int):
        self._var.set(val)
        self._val_label.configure(text=self._level_text(val))


class EffectPanel(tk.Frame):
    """Grid of effect selector buttons + per-effect parameter controls."""

    def __init__(self, parent, initial_effect: str, initial_speed: int,
                 initial_dir: int, on_change, **kw):
        super().__init__(parent, bg=C["bg"], **kw)
        self._callback = on_change
        self._current_effect = initial_effect
        self._buttons: dict[str, tk.Button] = {}

        # Effect grid
        effects_frame = tk.Frame(self, bg=C["bg"])
        effects_frame.pack(fill="x")

        for col, (key, meta) in enumerate(EFFECTS.items()):
            btn = tk.Button(
                effects_frame,
                text=meta["label"],
                bg=C["panel"], fg=C["text_muted"],
                activebackground=C["amber_dim"], activeforeground=C["bg"],
                font=FONT_SMALL, relief="flat", cursor="hand2",
                padx=6, pady=6,
                command=lambda k=key: self._select_effect(k),
            )
            btn.grid(row=col // 4, column=col % 4, padx=3, pady=3, sticky="ew")
            effects_frame.columnconfigure(col % 4, weight=1)
            self._buttons[key] = btn

        # Speed control
        Divider(self).pack(fill="x", pady=(10, 6))
        tk.Label(self, text="SPEED", bg=C["bg"], fg=C["text_muted"],
                 font=FONT_SMALL, anchor="w").pack(fill="x")

        self._speed_var = tk.IntVar(value=initial_speed)
        self._speed_slider = tk.Scale(
            self, from_=0, to=4, orient="horizontal",
            variable=self._speed_var, command=self._on_params_change,
            bg=C["bg"], fg=C["text"], troughcolor=C["border"],
            activebackground=C["amber"], highlightthickness=0,
            sliderlength=20, showvalue=False, length=220,
        )
        self._speed_slider.pack(fill="x")

        speed_labels = tk.Frame(self, bg=C["bg"])
        speed_labels.pack(fill="x")
        for lbl in SPEED_LABELS.values():
            tk.Label(speed_labels, text=lbl, bg=C["bg"],
                     fg=C["text_dim"], font=FONT_SMALL).pack(side="left", expand=True)

        # Direction control
        Divider(self).pack(fill="x", pady=(10, 6))
        tk.Label(self, text="DIRECTION", bg=C["bg"], fg=C["text_muted"],
                 font=FONT_SMALL, anchor="w").pack(fill="x")

        self._dir_var = tk.IntVar(value=initial_dir)
        dir_frame = tk.Frame(self, bg=C["bg"])
        dir_frame.pack(fill="x", pady=4)
        for val, label in DIRECTION_LABELS.items():
            tk.Radiobutton(
                dir_frame, text=label, variable=self._dir_var, value=val,
                command=self._on_params_change,
                bg=C["bg"], fg=C["text"], selectcolor=C["panel"],
                activebackground=C["bg"], activeforeground=C["amber"],
                font=FONT_STATUS,
            ).pack(side="left", padx=8)

        self._highlight_effect(initial_effect)

    def _select_effect(self, key: str):
        self._current_effect = key
        self._highlight_effect(key)
        has_speed = EFFECTS[key]["has_speed"]
        has_dir   = EFFECTS[key]["has_direction"]
        state_spd = "normal" if has_speed else "disabled"
        state_dir = "normal" if has_dir  else "disabled"
        self._speed_slider.configure(state=state_spd)
        self._on_params_change()

    def _highlight_effect(self, key: str):
        for k, btn in self._buttons.items():
            if k == key:
                btn.configure(bg=C["amber"], fg=C["bg"],
                               activebackground=C["amber_glow"])
            else:
                btn.configure(bg=C["panel"], fg=C["text_muted"],
                               activebackground=C["amber_dim"])

    def _on_params_change(self, *_):
        self._callback(
            self._current_effect,
            self._speed_var.get(),
            self._dir_var.get(),
        )


class WarningBanner(tk.Frame):
    """Yellow banner shown when hardware paths are unavailable."""

    def __init__(self, parent, messages: list[str], **kw):
        super().__init__(parent, bg=C["warn"], **kw)
        icon = tk.Label(self, text="⚠", bg=C["warn"], fg=C["bg"],
                        font=("JetBrains Mono", 14))
        icon.pack(side="left", padx=(10, 4), pady=6)
        for msg in messages:
            tk.Label(self, text=msg, bg=C["warn"], fg=C["bg"],
                     font=FONT_SMALL, justify="left", wraplength=440).pack(
                anchor="w", padx=4, pady=2,
            )


class HardwareStatus(tk.Frame):
    """Small indicator grid showing driver / path availability."""

    def __init__(self, parent, status: dict, **kw):
        super().__init__(parent, bg=C["panel"], padx=12, pady=8, **kw)

        def row(label: str, ok: bool):
            colour = C["green"] if ok else C["red"]
            dot = "●"
            f = tk.Frame(self, bg=C["panel"])
            f.pack(fill="x", pady=1)
            tk.Label(f, text=dot, fg=colour, bg=C["panel"],
                     font=FONT_STATUS).pack(side="left")
            tk.Label(f, text=f"  {label}", fg=C["text_muted"],
                     bg=C["panel"], font=FONT_STATUS).pack(side="left")

        row("asus-nb-wmi driver",          status["driver_present"])
        row("Brightness node found",       status["brightness_available"])
        row("Brightness node writable",    status["brightness_writable"])
        row("Effect node found",           status["effect_available"])
        row("Effect node writable",        status["effect_writable"])


class App(tk.Tk):
    """Main application window."""

    def __init__(self):
        super().__init__()
        self.title("ASUS TUF Keyboard Control")
        self.configure(bg=C["bg"])
        self.resizable(False, False)
        self.minsize(520, 640)

        # Worker thread queue for non-blocking sysfs writes
        self._queue: queue.Queue = queue.Queue()

        self._hw = KeyboardController()
        self._status_dict = self._hw.get_status()

        # Debounce timers
        self._brightness_after: Optional[str] = None
        self._effect_after: Optional[str] = None

        self._build_ui()
        self._poll_queue()

        # Wire keyboard shortcut: Ctrl-Q to quit
        self.bind("<Control-q>", lambda _: self.destroy())

        logger.info("App initialised. Hardware status: %s", self._status_dict)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        s = self._status_dict

        # Title bar strip
        title_bar = tk.Frame(self, bg=C["amber"], height=4)
        title_bar.pack(fill="x")

        header = tk.Frame(self, bg=C["bg"], padx=20, pady=12)
        header.pack(fill="x")

        tk.Label(
            header, text="TUF KEYBOARD", bg=C["bg"],
            fg=C["amber"], font=FONT_LARGE,
        ).pack(side="left")

        tk.Label(
            header, text=" CONTROL CENTER", bg=C["bg"],
            fg=C["text_muted"], font=("JetBrains Mono", 14),
        ).pack(side="left", pady=(5, 0))

        tk.Label(
            header, text="FX516PE", bg=C["bg"],
            fg=C["text_dim"], font=FONT_SMALL,
        ).pack(side="right", pady=(8, 0))

        # Warning banner (shown only when paths unavailable)
        warnings = s.get("warnings", [])
        if warnings:
            banner = WarningBanner(self, warnings)
            banner.pack(fill="x", padx=0)

        # Main scroll-area (simple frame, window is fixed size)
        main = tk.Frame(self, bg=C["bg"], padx=20)
        main.pack(fill="both", expand=True)

        # ---- POWER section ----
        SectionLabel(main, "Power").pack(fill="x")
        Divider(main).pack(fill="x")

        power_row = tk.Frame(main, bg=C["bg"])
        power_row.pack(fill="x", pady=10)

        self._toggle = ToggleButton(
            power_row,
            initial_state=s["powered"],
            command=self._on_power_toggle,
        )
        self._toggle.pack(side="left")

        self._power_hint = tk.Label(
            power_row,
            text="Keyboard backlight is ON" if s["powered"] else "Keyboard backlight is OFF",
            bg=C["bg"], fg=C["text_muted"], font=FONT_STATUS,
            padx=12,
        )
        self._power_hint.pack(side="left")

        # ---- BRIGHTNESS section ----
        SectionLabel(main, "Brightness").pack(fill="x", pady=(12, 0))
        Divider(main).pack(fill="x")

        brightness_frame = tk.Frame(main, bg=C["bg"], pady=10)
        brightness_frame.pack(fill="x")

        self._brightness = BrightnessSlider(
            brightness_frame,
            initial=s["brightness"],
            on_change=self._on_brightness_change,
        )
        self._brightness.pack(fill="x")

        # ---- EFFECTS section ----
        SectionLabel(main, "Lighting Effects").pack(fill="x", pady=(12, 0))
        Divider(main).pack(fill="x")

        effects_frame = tk.Frame(main, bg=C["bg"], pady=10)
        effects_frame.pack(fill="x")

        self._effects = EffectPanel(
            effects_frame,
            initial_effect=s["effect"],
            initial_speed=s["speed"],
            initial_dir=s["direction"],
            on_change=self._on_effect_change,
        )
        self._effects.pack(fill="x")

        # ---- HARDWARE STATUS section ----
        SectionLabel(main, "Hardware Status").pack(fill="x", pady=(16, 0))
        Divider(main).pack(fill="x")

        hw_frame = tk.Frame(main, bg=C["bg"], pady=8)
        hw_frame.pack(fill="x")
        HardwareStatus(hw_frame, s).pack(fill="x")

        # ---- Status bar ----
        Divider(self).pack(fill="x")
        self._status_bar = StatusBar(self)
        self._status_bar.pack(fill="x", side="bottom")

        if warnings:
            self._status_bar.set(
                "⚠  Hardware paths limited — running in demo mode.", "warn"
            )
        else:
            self._status_bar.set("All hardware paths available.", "ok")

    # ------------------------------------------------------------------
    # Event handlers (run on main thread; dispatch writes to worker)
    # ------------------------------------------------------------------

    def _on_power_toggle(self, state: bool):
        label = "ON" if state else "OFF"
        self._power_hint.configure(
            text=f"Keyboard backlight is {label}",
            fg=C["green"] if state else C["red"],
        )
        self._status_bar.set(f"Turning backlight {label} …", "info")
        self._dispatch(lambda: self._hw.set_power(state), f"Backlight {label}")

    def _on_brightness_change(self, level: int):
        # Debounce: wait 120 ms after last slider move
        if self._brightness_after:
            self.after_cancel(self._brightness_after)
        self._brightness_after = self.after(
            120, lambda: self._dispatch(
                lambda: self._hw.set_brightness(level),
                f"Brightness → {['Off','Low','Medium','High'][level]}",
            )
        )
        # Keep power toggle in sync
        self._toggle.set_state(level > 0)
        hint = "Keyboard backlight is OFF" if level == 0 else "Keyboard backlight is ON"
        self._power_hint.configure(
            text=hint,
            fg=C["red"] if level == 0 else C["text_muted"],
        )

    def _on_effect_change(self, effect: str, speed: int, direction: int):
        if self._effect_after:
            self.after_cancel(self._effect_after)
        self._effect_after = self.after(
            150, lambda: self._dispatch(
                lambda: self._hw.set_effect(effect, speed, direction),
                f"Effect → {EFFECTS[effect]['label']}",
            )
        )

    # ------------------------------------------------------------------
    # Worker thread dispatcher
    # ------------------------------------------------------------------

    def _dispatch(self, fn, label: str):
        """Run a hardware write in a background thread; queue result back."""
        def worker():
            ok, err = fn()
            self._queue.put((ok, err, label))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_queue(self):
        """Process results posted by the worker thread."""
        try:
            while True:
                ok, err, label = self._queue.get_nowait()
                if ok:
                    self._status_bar.set(f"✓  {label}", "ok")
                    logger.info("Hardware write OK: %s", label)
                else:
                    self._status_bar.set(f"✗  {label}: {err}", "error")
                    logger.error("Hardware write FAIL: %s — %s", label, err)
        except queue.Empty:
            pass
        self.after(50, self._poll_queue)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def launch():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    launch()
