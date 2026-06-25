"""
hardware.py — ASUS WMI sysfs keyboard lighting backend
Target: ASUS TUF Dash F15 FX516PE (asus-nb-wmi driver)

Sysfs paths (written as root or via udev rule for user access):
  /sys/class/leds/asus::kbd_backlight/brightness      (0–3)
  /sys/bus/platform/drivers/asus-nb-wmi/              (driver presence)

For effect / speed / direction the asus-wmi platform exposes:
  /sys/devices/platform/asus-nb-wmi/leds/asus::kbd_backlight/
    brightness
  OR (on some kernels):
  /sys/class/leds/asus::kbd_backlight/brightness

Effect-level control (rainbow, breathing, etc.) is exposed through
the WMI ASUS_WMI_DEVID_KBD_BACKLIGHT device OR via the
'kbd_rgb_mode' sysfs attribute depending on kernel / firmware version.
We probe all known paths and fall back gracefully.
"""

import os
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Sysfs path candidates — tried in order, first existing path wins
# ---------------------------------------------------------------------------
BRIGHTNESS_PATHS = [
    "/sys/class/leds/asus::kbd_backlight/brightness",
    "/sys/devices/platform/asus-nb-wmi/leds/asus::kbd_backlight/brightness",
    "/sys/class/leds/asus-kbd-backlight/brightness",
]

# Effect mode paths (kernel ≥ 5.17 with asus-wmi-laptop or asusd support)
KBD_RGB_MODE_PATHS = [
    "/sys/devices/platform/asus-nb-wmi/kbd_rgb_mode",
    "/sys/bus/platform/devices/asus-nb-wmi/kbd_rgb_mode",
]

# Some systems expose a combined "mode speed" write via:
KBD_RGB_STATE_PATHS = [
    "/sys/devices/platform/asus-nb-wmi/kbd_rgb_state",
]

MAX_BRIGHTNESS = 3  # hardware supports 0-3

# ---------------------------------------------------------------------------
# Effect definitions
# ---------------------------------------------------------------------------
# Format expected by kbd_rgb_mode: "<mode> <speed> <direction>"
# mode ids sourced from kernel/drivers/platform/x86/asus-wmi.c
EFFECTS = {
    "static":   {"id": 0, "label": "Static",   "has_speed": False, "has_direction": False},
    "breathing": {"id": 1, "label": "Breathing", "has_speed": True,  "has_direction": False},
    "colorycle": {"id": 2, "label": "Color Cycle","has_speed": True,  "has_direction": False},
    "wave":     {"id": 3, "label": "Wave",      "has_speed": True,  "has_direction": True},
    "reactive": {"id": 4, "label": "Reactive",  "has_speed": True,  "has_direction": False},
    "ripple":   {"id": 5, "label": "Ripple",    "has_speed": True,  "has_direction": False},
    "starry":   {"id": 6, "label": "Starry",    "has_speed": True,  "has_direction": False},
    "rain":     {"id": 7, "label": "Rain",      "has_speed": True,  "has_direction": False},
}

SPEED_LABELS = {0: "Slowest", 1: "Slow", 2: "Medium", 3: "Fast", 4: "Fastest"}
DIRECTION_LABELS = {0: "Right→Left", 1: "Left→Right"}


@dataclass
class HardwareState:
    """Snapshot of the keyboard lighting hardware state."""
    brightness: int = 2
    effect: str = "static"
    speed: int = 2
    direction: int = 0
    powered: bool = True
    brightness_path: Optional[str] = None
    effect_path: Optional[str] = None
    brightness_writable: bool = False
    effect_writable: bool = False
    driver_present: bool = False
    warnings: list = field(default_factory=list)


class KeyboardController:
    """
    Thin wrapper around the asus-nb-wmi sysfs interface.

    All write operations are non-fatal: failures are logged and surfaced
    as return values so the UI can display appropriate error messages.
    """

    def __init__(self):
        self.state = HardwareState()
        self._probe()

    # ------------------------------------------------------------------
    # Probing
    # ------------------------------------------------------------------

    def _probe(self):
        """Detect available sysfs paths and populate HardwareState."""
        logger.info("Probing ASUS keyboard hardware …")

        # 1. Brightness path
        for p in BRIGHTNESS_PATHS:
            if os.path.exists(p):
                self.state.brightness_path = p
                self.state.brightness_writable = os.access(p, os.W_OK)
                logger.info("Found brightness path: %s (writable=%s)", p, self.state.brightness_writable)
                break

        # 2. Effect (RGB mode) path
        for p in KBD_RGB_MODE_PATHS:
            if os.path.exists(p):
                self.state.effect_path = p
                self.state.effect_writable = os.access(p, os.W_OK)
                logger.info("Found effect path: %s (writable=%s)", p, self.state.effect_writable)
                break

        # 3. Driver presence
        driver_paths = [
            "/sys/bus/platform/drivers/asus-nb-wmi",
            "/sys/bus/platform/drivers/asus-wmi",
        ]
        self.state.driver_present = any(os.path.isdir(d) for d in driver_paths)
        logger.info("Driver present: %s", self.state.driver_present)

        # 4. Read current brightness
        if self.state.brightness_path:
            val = self._sysfs_read(self.state.brightness_path)
            if val is not None:
                try:
                    self.state.brightness = int(val.strip())
                    self.state.powered = self.state.brightness > 0
                except ValueError:
                    pass

        # 5. Warnings for missing access
        if not self.state.brightness_path:
            msg = (
                "Brightness sysfs node not found. "
                "Ensure the asus-nb-wmi kernel module is loaded "
                "(sudo modprobe asus-nb-wmi)."
            )
            self.state.warnings.append(msg)
            logger.warning(msg)

        elif not self.state.brightness_writable:
            msg = (
                "Brightness sysfs node found but not writable. "
                "Install the udev rule (see INSTALLATION.md) or run as root."
            )
            self.state.warnings.append(msg)
            logger.warning(msg)

        if not self.state.effect_path:
            msg = (
                "Effect (kbd_rgb_mode) sysfs node not found. "
                "Effect control requires kernel ≥ 5.17 with asus-nb-wmi "
                "or the asusd daemon from asus-linux.org."
            )
            self.state.warnings.append(msg)
            logger.warning(msg)

    # ------------------------------------------------------------------
    # Low-level sysfs helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _sysfs_read(path: str) -> Optional[str]:
        try:
            with open(path, "r") as fh:
                return fh.read()
        except OSError as exc:
            logger.error("sysfs read %s: %s", path, exc)
            return None

    @staticmethod
    def _sysfs_write(path: str, value: str) -> tuple[bool, str]:
        """Return (success, error_message)."""
        try:
            with open(path, "w") as fh:
                fh.write(value)
            logger.debug("sysfs write %s = %r", path, value)
            return True, ""
        except PermissionError:
            msg = (
                f"Permission denied writing to {path}.\n"
                "Install the udev rule or run with elevated privileges."
            )
            logger.error(msg)
            return False, msg
        except OSError as exc:
            msg = f"Failed to write {path}: {exc}"
            logger.error(msg)
            return False, msg

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_brightness(self, level: int) -> tuple[bool, str]:
        """Set brightness 0–3. 0 = off."""
        level = max(0, min(MAX_BRIGHTNESS, level))

        if not self.state.brightness_path:
            return False, "Brightness sysfs path not available on this system."

        if not self.state.brightness_writable:
            return False, (
                "Brightness path is read-only. "
                "See INSTALLATION.md → udev rule setup."
            )

        ok, err = self._sysfs_write(self.state.brightness_path, str(level))
        if ok:
            self.state.brightness = level
            self.state.powered = level > 0
        return ok, err

    def set_power(self, on: bool) -> tuple[bool, str]:
        """Turn keyboard lighting on (max brightness) or off."""
        target = self.state.brightness if on else 0
        # If turning on and currently 0, restore to a sensible default
        if on and self.state.brightness == 0:
            target = 2
        return self.set_brightness(target)

    def set_effect(self, effect_key: str, speed: int = 2, direction: int = 0) -> tuple[bool, str]:
        """
        Write effect mode to kbd_rgb_mode sysfs node.
        Format: "<mode_id> <speed> <direction>"
        """
        if effect_key not in EFFECTS:
            return False, f"Unknown effect: {effect_key}"

        if not self.state.effect_path:
            return False, (
                "Effect sysfs path not available. "
                "Requires kernel ≥ 5.17 asus-nb-wmi or asusd daemon."
            )

        if not self.state.effect_writable:
            return False, "Effect path is read-only. See INSTALLATION.md."

        mode_id = EFFECTS[effect_key]["id"]
        payload = f"{mode_id} {speed} {direction}"
        ok, err = self._sysfs_write(self.state.effect_path, payload)
        if ok:
            self.state.effect = effect_key
            self.state.speed = speed
            self.state.direction = direction
        return ok, err

    def get_status(self) -> dict:
        """Return a serialisable snapshot of current state."""
        return {
            "powered": self.state.powered,
            "brightness": self.state.brightness,
            "effect": self.state.effect,
            "speed": self.state.speed,
            "direction": self.state.direction,
            "driver_present": self.state.driver_present,
            "brightness_available": self.state.brightness_path is not None,
            "brightness_writable": self.state.brightness_writable,
            "effect_available": self.state.effect_path is not None,
            "effect_writable": self.state.effect_writable,
            "warnings": self.state.warnings,
        }
