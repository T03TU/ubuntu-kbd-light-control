# ASUS TUF Keyboard Lighting Control Center

> **Target hardware:** ASUS TUF Dash F15 FX516PE  
> **Target OS:** Ubuntu 26.04 LTS (any Linux with `asus-nb-wmi` driver)  
> **Language:** Python 3.8+ / tkinter

---

## Project Overview

A desktop application that exposes full control over the per-key (single-colour) backlight of the ASUS TUF Dash F15 FX516PE keyboard. It provides an accessible, real-time GUI for:

- Turning the backlight **on / off**
- Setting backlight **brightness** (four levels: off, low, medium, high)
- Selecting a **lighting effect** (static, breathing, colour cycle, wave, reactive, ripple, starry, rain)
- Adjusting effect **speed** and **direction**

Hardware interaction is achieved entirely through the Linux kernel's `asus-nb-wmi` platform driver — no third-party daemons or binary SDKs are required.

---

## System Architecture

```
┌─────────────────────────────────────────────┐
│                   app.py                   │  ← Tkinter GUI layer
│  PowerToggle │ BrightnessSlider │ EffectPanel │
│  WarningBanner │ HardwareStatus │ StatusBar   │
└────────────────────┬────────────────────────┘
                     │ calls
┌────────────────────▼────────────────────────┐
│                hardware.py                  │  ← Hardware abstraction layer
│  KeyboardController                         │
│    set_brightness()  set_power()            │
│    set_effect()      get_status()           │
│    _probe()  _sysfs_read()  _sysfs_write()  │
└────────────────────┬────────────────────────┘
                     │ reads/writes
┌────────────────────▼────────────────────────┐
│              Linux sysfs (kernel)           │
│  /sys/class/leds/asus::kbd_backlight/       │
│    brightness                               │
│  /sys/bus/platform/devices/asus-nb-wmi/     │
│    kbd_rgb_mode                             │
└─────────────────────────────────────────────┘
```

### Key design decisions

| Decision | Rationale |
|---|---|
| Pure stdlib (no third-party packages) | Minimises install friction; tkinter ships with CPython |
| Sysfs abstraction in a dedicated module | Allows UI to be tested/mocked independently of hardware |
| Background thread for sysfs writes | Prevents GUI freezes on slow or absent hardware |
| Queue-based result return | Keeps Tkinter single-thread constraint; thread-safe |
| Debounced slider callbacks (120 ms) | Prevents flooding sysfs with rapid slider drags |
| Graceful degradation with warnings | Works in "demo mode" when sysfs paths are absent |

---

## Technology Stack

| Component | Technology |
|---|---|
| Language | Python 3.8+ |
| GUI framework | tkinter (stdlib) |
| Hardware interface | Linux sysfs via built-in `open()` |
| Logging | Python `logging` module (file + console) |
| Concurrency | `threading` + `queue` (stdlib) |

---

## Hardware Communication

### Driver

The `asus-nb-wmi` kernel module (part of mainline Linux since 5.x) registers the keyboard as a platform device and exposes sysfs nodes for:

| Sysfs path | Read/Write | Description |
|---|---|---|
| `/sys/class/leds/asus::kbd_backlight/brightness` | R/W | Integer 0–3 (off → high) |
| `/sys/devices/platform/asus-nb-wmi/kbd_rgb_mode` | R/W | `"<mode> <speed> <dir>"` string |

#### Effect mode string format

Written to `kbd_rgb_mode`:

```
<mode_id> <speed> <direction>
```

| Field | Type | Range |
|---|---|---|
| `mode_id` | int | 0–7 (see table below) |
| `speed` | int | 0–4 (slowest → fastest) |
| `direction` | int | 0 = right→left, 1 = left→right |

#### Mode IDs

| ID | Effect |
|---|---|
| 0 | Static |
| 1 | Breathing |
| 2 | Colour Cycle |
| 3 | Wave |
| 4 | Reactive |
| 5 | Ripple |
| 6 | Starry |
| 7 | Rain |

### Probing order

`hardware.py` tries multiple candidate paths in order and uses the first one that exists. This makes the code forward-compatible with kernel layout changes:

```python
BRIGHTNESS_PATHS = [
    "/sys/class/leds/asus::kbd_backlight/brightness",
    "/sys/devices/platform/asus-nb-wmi/leds/asus::kbd_backlight/brightness",
    "/sys/class/leds/asus-kbd-backlight/brightness",
]
```

### Permissions

By default, sysfs nodes owned by `root` are not writable by regular users. Two options:

1. **udev rule** (recommended) — installs once; no ongoing privilege required.
2. **Run as root** — not recommended for a desktop GUI.

See `INSTALLATION.md → udev rule setup`.

---

## Feature Descriptions

### Power Control

A two-state toggle button labelled **ON** (green) / **OFF** (red). Toggling writes brightness `0` (off) or restores the last non-zero brightness level (on).

### Brightness

A four-stop horizontal slider mapping to kernel values 0–3 with human labels: Off / Low / Medium / High. Changes are debounced and applied 120 ms after the last drag position.

### Lighting Effects

A 4-column button grid. Selecting an effect:

- Highlights the active button in amber
- Enables/disables speed and direction controls according to whether the effect supports them
- Writes the appropriate `kbd_rgb_mode` string after a 150 ms debounce

### Speed

A 5-stop slider (Slowest → Fastest). Only active when the selected effect supports variable speed.

### Direction

Radio buttons for Right→Left / Left→Right. Only relevant for Wave effect (and any future directional effects).

### Hardware Status Panel

Live read-only indicators showing:

- Driver presence (`asus-nb-wmi` in `/sys/bus/platform/drivers`)
- Brightness node found / writable
- Effect node found / writable

### Warning Banner

Shown at startup if any hardware path is missing or unwritable, with a plain-English explanation and a pointer to `INSTALLATION.md`.

---

## Application Workflow

```
Launch main.py
  └─ setup_logging()
  └─ App.__init__()
       └─ KeyboardController.__init__()
            └─ _probe()          # detect sysfs paths
            └─ read brightness   # populate initial state
       └─ _build_ui()            # construct all widgets
       └─ _poll_queue() loop     # 50 ms background task

User action (e.g. drag brightness slider)
  └─ _on_brightness_change(level)
       └─ after(120ms, dispatch)
            └─ _dispatch(hw.set_brightness, label)
                 └─ Thread → hw.set_brightness()
                      └─ _sysfs_write(path, str(level))
                 └─ queue.put(ok, err, label)
  └─ _poll_queue picks up result
       └─ status_bar.set(message)
```

---

## Configuration Options

All configuration is in `src/hardware.py` as module-level constants:

| Constant | Default | Purpose |
|---|---|---|
| `BRIGHTNESS_PATHS` | (list) | Sysfs path candidates for brightness node |
| `KBD_RGB_MODE_PATHS` | (list) | Sysfs path candidates for effect node |
| `MAX_BRIGHTNESS` | `3` | Kernel maximum brightness level |
| `EFFECTS` | (dict) | Effect IDs, labels, and capability flags |
| `SPEED_LABELS` | (dict) | Human-readable speed labels |
| `DIRECTION_LABELS` | (dict) | Human-readable direction labels |

Log level and log file path can be adjusted in `main.py → setup_logging()`.

---

## Troubleshooting Guide

### "Brightness sysfs node not found"

The `asus-nb-wmi` module is not loaded.

```bash
# Load manually
sudo modprobe asus-nb-wmi

# Verify
ls /sys/class/leds/ | grep asus
```

If the module is not present, your kernel may need the `asus-wmi` or `asus-nb-wmi` module compiled in. Check:

```bash
zcat /proc/config.gz | grep ASUS
```

### "Brightness path is read-only"

The sysfs node exists but the current user cannot write to it. Install the udev rule:

```bash
sudo cp 99-asus-kbd-backlight.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
sudo usermod -aG input $USER
# Log out and back in
```

### "Effect sysfs path not available"

The `kbd_rgb_mode` attribute requires kernel ≥ 5.17 with the updated `asus-nb-wmi`. If your kernel is older:

```bash
uname -r   # check kernel version
```

As an alternative, install the `asusd` daemon from [asus-linux.org](https://asus-linux.org) and use `asusctl` to set effects, then use this app only for brightness/power control.

### App opens but effect buttons have no effect

Confirm the effect sysfs path is present and writable (check Hardware Status panel). Also test manually:

```bash
# Test: set breathing effect, speed 2, direction 0
echo "1 2 0" | sudo tee /sys/devices/platform/asus-nb-wmi/kbd_rgb_mode
```

### Logs location

```
logs/asus_kb_control.log
```

---

## Development Notes

### Project structure

```
asus-kb-control/
├── main.py                        Entry point
├── src/
│   ├── app.py                     Tkinter GUI
│   └── hardware.py                Sysfs abstraction layer
├── logs/
│   └── asus_kb_control.log        Runtime log (auto-created)
├── 99-asus-kbd-backlight.rules    udev rule
├── asus-kb-control.desktop        GNOME launcher
├── requirements.txt
├── README.md
└── INSTALLATION.md
```

### Extending effects

Add a new entry to `EFFECTS` in `hardware.py`:

```python
EFFECTS["flash"] = {
    "id": 8,          # confirm the kernel mode ID first
    "label": "Flash",
    "has_speed": True,
    "has_direction": False,
}
```

The UI will automatically add a button and wire up the controls.

### Adding asusd / D-Bus support

Replace the `_sysfs_write` calls in `KeyboardController` with D-Bus method calls to `org.asuslinux.daemon` using `dbus-python` or `dasbus`. The `hardware.py` interface (`set_brightness`, `set_effect`, `get_status`) stays identical — only the transport changes.

---

## Future Enhancement Recommendations

| Enhancement | Notes |
|---|---|
| System tray icon | `pystray` library; shows current effect, power toggle from tray |
| Persist last-used settings | JSON file in `~/.config/asus-kb-control/`; restore on login |
| Startup autorun | Systemd user service or `~/.config/autostart/` desktop entry |
| asusd D-Bus backend | Richer per-key control if kernel driver adds support |
| Hotkey binding | Map Fn+F4 (native key) to toggle power via `/dev/input` evdev |
| Profile switching | Named presets (Gaming, Work, Night) with one-click switch |
| CLI mode | `main.py --brightness 2 --effect breathing` for scripting |
# ubuntu-kbd-light-control
# ubuntu-kbd-light-control
# ubuntu-kbd-light-control
