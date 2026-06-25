# Installation & Removal Guide

**ASUS TUF Keyboard Lighting Control Center**  
Target: ASUS TUF Dash F15 FX516PE · Ubuntu 26.04 LTS

---

## System Requirements

| Requirement | Minimum | Notes |
|---|---|---|
| OS | Ubuntu 22.04 LTS | Also works on Arch, Fedora, Debian |
| Kernel | 5.4 | 5.17+ required for effect control |
| Python | 3.8 | Ships with Ubuntu 22.04+ |
| tkinter | any | Separate apt package on Ubuntu |
| Driver | `asus-nb-wmi` | Part of mainline kernel |

---

## Prerequisites

### 1. Verify the kernel driver is available

```bash
modinfo asus-nb-wmi 2>/dev/null && echo "Module available" || echo "Module not found"
```

If the module is missing, ensure you are running a standard Ubuntu kernel (not a custom/minimised kernel):

```bash
uname -r
# Example: 6.8.0-xx-generic   ← standard kernel, driver should be available
```

### 2. Load the driver

```bash
sudo modprobe asus-nb-wmi
```

Verify the sysfs node appeared:

```bash
ls /sys/class/leds/ | grep asus
# Expected: asus::kbd_backlight
```

To load the module automatically at boot:

```bash
echo "asus-nb-wmi" | sudo tee /etc/modules-load.d/asus-nb-wmi.conf
```

### 3. Install Python and tkinter

```bash
sudo apt update
sudo apt install python3 python3-tk
```

Verify:

```bash
python3 --version          # should be 3.8 or later
python3 -c "import tkinter; print('tkinter OK')"
```

---

## Installation

### Option A — Run from source directory (recommended for personal use)

```bash
# 1. Download / clone the project
git clone https://github.com/your-username/asus-kb-control.git
cd asus-kb-control

# 2. Install the udev rule (enables non-root sysfs writes)
sudo cp 99-asus-kbd-backlight.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger

# 3. Add your user to the 'input' group
sudo usermod -aG input "$USER"
# You must log out and log back in for the group change to take effect.

# 4. Run the application
python3 main.py
```

### Option B — Install system-wide to /opt

```bash
# 1. Copy project files
sudo cp -r asus-kb-control /opt/asus-kb-control

# 2. Install udev rule
sudo cp /opt/asus-kb-control/99-asus-kbd-backlight.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger

# 3. Add your user to the 'input' group (if not already done)
sudo usermod -aG input "$USER"
# Log out and back in.

# 4. Install desktop launcher (shows app in GNOME app grid)
sudo cp /opt/asus-kb-control/asus-kb-control.desktop /usr/share/applications/
sudo update-desktop-database

# 5. Run
python3 /opt/asus-kb-control/main.py
# or launch from the GNOME app grid: search "ASUS KB Control"
```

---

## udev Rule Setup (Detail)

The udev rule grants the `input` group write access to the sysfs brightness and effect nodes each time the device is detected by the kernel.

**File:** `99-asus-kbd-backlight.rules`

```udev
SUBSYSTEM=="leds", KERNEL=="asus::kbd_backlight", \
    ACTION=="add|change", \
    RUN+="/bin/chgrp input /sys/class/leds/asus::kbd_backlight/brightness", \
    RUN+="/bin/chmod g+w  /sys/class/leds/asus::kbd_backlight/brightness"

SUBSYSTEM=="platform", DRIVER=="asus-nb-wmi", \
    ACTION=="add|change", \
    RUN+="/bin/chgrp input /sys/bus/platform/devices/asus-nb-wmi/kbd_rgb_mode", \
    RUN+="/bin/chmod g+w  /sys/bus/platform/devices/asus-nb-wmi/kbd_rgb_mode"
```

After installing, trigger it without a reboot:

```bash
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Verify permissions:

```bash
ls -la /sys/class/leds/asus::kbd_backlight/brightness
# Expected: -rw-rw-r-- 1 root input ...
```

---

## Running the Application

```bash
# From the project root
python3 main.py

# Or if installed to /opt
python3 /opt/asus-kb-control/main.py
```

Log output is written to `logs/asus_kb_control.log` within the project directory.

To view live log output:

```bash
tail -f logs/asus_kb_control.log
```

---

## Verification

After installation, confirm everything works:

```bash
# 1. Module loaded
lsmod | grep asus_nb_wmi

# 2. sysfs node writable by your user (after logging back in)
echo 2 > /sys/class/leds/asus::kbd_backlight/brightness && echo "Write OK"

# 3. Effect node present (kernel ≥ 5.17)
cat /sys/devices/platform/asus-nb-wmi/kbd_rgb_mode 2>/dev/null \
  && echo "Effect control available" \
  || echo "Effect control not available on this kernel"

# 4. Launch app and confirm Hardware Status panel shows all green indicators
python3 main.py
```

---

## Build Instructions

This project has no build step — it is pure Python and runs directly from source.

If you wish to create a standalone executable (optional):

```bash
pip3 install pyinstaller
pyinstaller --onefile --windowed main.py \
  --add-data "src:src" \
  --name asus-kb-control
# Output: dist/asus-kb-control
```

---

## Update Procedures

### From source

```bash
cd asus-kb-control
git pull origin main
# No rebuild needed — restart the application.
```

### System-wide (/opt) install

```bash
sudo rm -rf /opt/asus-kb-control
sudo cp -r asus-kb-control /opt/asus-kb-control
# The udev rule does not need reinstalling unless changed.
```

---

## Uninstallation

### Source-directory installation

```bash
# Remove the project directory
rm -rf /path/to/asus-kb-control

# Remove udev rule
sudo rm /etc/udev/rules.d/99-asus-kbd-backlight.rules
sudo udevadm control --reload-rules

# Remove user from input group (optional — only do this if no other tool needs it)
sudo gpasswd -d "$USER" input
```

### System-wide (/opt) installation

```bash
# Remove application files
sudo rm -rf /opt/asus-kb-control

# Remove desktop launcher
sudo rm /usr/share/applications/asus-kb-control.desktop
sudo update-desktop-database

# Remove udev rule
sudo rm /etc/udev/rules.d/99-asus-kbd-backlight.rules
sudo udevadm control --reload-rules

# Remove user from input group (optional)
sudo gpasswd -d "$USER" input
```

### Cleanup: remove module autoload (if configured)

```bash
sudo rm /etc/modules-load.d/asus-nb-wmi.conf
```

---

## Known Issues and Resolutions

| Issue | Symptom | Resolution |
|---|---|---|
| **No sysfs node** | "Brightness sysfs node not found" in Warning Banner | Run `sudo modprobe asus-nb-wmi`; add to modules-load.d |
| **Permission denied on sysfs write** | "Brightness path is read-only" | Install udev rule; add user to `input` group; re-login |
| **Effect control unavailable** | Effect node missing | Kernel < 5.17 or missing update. Upgrade kernel or install asusd |
| **tkinter missing** | `ImportError: No module named '_tkinter'` | `sudo apt install python3-tk` |
| **Group change not effective** | sysfs still read-only despite udev rule | Must fully log out and back in (not just lock screen) |
| **Brightness resets after suspend** | Effect and brightness revert on wake | Install `asus-kbd-restore.service` (future feature; use systemd `ExecStartPost`) |
| **Module unloaded after reboot** | App says driver not present after restart | Confirm `/etc/modules-load.d/asus-nb-wmi.conf` contains `asus-nb-wmi` |

---

## Additional Resources

- [ASUS Linux project (asusd / asusctl)](https://asus-linux.org)
- [asus-nb-wmi kernel driver source](https://github.com/torvalds/linux/blob/master/drivers/platform/x86/asus-wmi.c)
- [Ubuntu kernel module documentation](https://help.ubuntu.com/community/Kernel/Modules)
