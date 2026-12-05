"""Sysfs LED and power-supply helpers for ASUS ROG Ally."""

from __future__ import annotations

import glob
import os
from dataclasses import dataclass

DEFAULT_SYSFS_LED_DIR = "/sys/class/leds"
DEFAULT_POWER_SUPPLY_DIR = "/sys/class/power_supply"


@dataclass(frozen=True)
class BatteryInfo:
    capacity: int
    status: str
    present: bool


def find_ally_led_sysfs_dir(leds_root: str = DEFAULT_SYSFS_LED_DIR) -> str | None:
    """Locate `/sys/class/leds/ally:rgb:joystick_rings` or a matching Ally LED node."""
    preferred = os.path.join(leds_root, "ally:rgb:joystick_rings")
    if os.path.isdir(preferred):
        return preferred

    if not os.path.isdir(leds_root):
        return None

    for entry in sorted(os.listdir(leds_root)):
        lower = entry.lower()
        if "joystick_rings" in lower or ("ally" in lower and "rgb" in lower):
            candidate = os.path.join(leds_root, entry)
            if os.path.isdir(candidate):
                return candidate
    return None


def read_sleep_animation(led_dir: str | None) -> bool | None:
    """Read `sleep_animation` (0/1) from sysfs if available."""
    if not led_dir:
        return None
    path = os.path.join(led_dir, "sleep_animation")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip() == "1"
    except OSError:
        return None


def write_sleep_animation(led_dir: str | None, enabled: bool) -> bool:
    """Write `sleep_animation` (0/1) to sysfs if available."""
    if not led_dir:
        return False
    path = os.path.join(led_dir, "sleep_animation")
    if not os.path.exists(path):
        return False
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("1" if enabled else "0")
        return True
    except OSError:
        return False


def read_sysfs_brightness(led_dir: str | None) -> int | None:
    """Read `brightness` (0..255) from sysfs if available."""
    if not led_dir:
        return None
    path = os.path.join(led_dir, "brightness")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def write_sysfs_brightness(led_dir: str | None, brightness_pct: int) -> bool:
    """Write 0..255 brightness to sysfs `brightness`."""
    if not led_dir:
        return False
    path = os.path.join(led_dir, "brightness")
    if not os.path.exists(path):
        return False
    pct = max(0, min(100, int(brightness_pct)))
    val = round(pct * 255 / 100)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(str(val))
        return True
    except OSError:
        return False


def read_sysfs_multi_intensity_raw(led_dir: str | None) -> str | None:
    """Read `multi_intensity` as a normalized whitespace-separated string."""
    if not led_dir:
        return None
    path = os.path.join(led_dir, "multi_intensity")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return " ".join(f.read().split())
    except OSError:
        return None


def write_sysfs_zones(led_dir: str | None, zones: list[tuple[int, int, int]]) -> bool:
    """Write 4 RGB zone colors to `multi_intensity` if supported by the driver.

    Two layouts exist in the wild:
    * `multi_index` = 4 x `rgb` (Ally kernel driver): each entry is one packed
      24-bit value such as ``16711680`` (0xFF0000). Hex is rejected with
      ``EINVAL`` by the current kernel driver.
    * `multi_index` = 12 x single channel: values are plain 0..255.
    """
    if not led_dir or len(zones) != 4:
        return False
    multi_index_path = os.path.join(led_dir, "multi_index")
    multi_intensity_path = os.path.join(led_dir, "multi_intensity")
    if not os.path.isfile(multi_index_path) or not os.path.exists(multi_intensity_path):
        return False
    try:
        with open(multi_index_path, "r", encoding="utf-8") as f:
            tokens = f.read().strip().split()
        clamped = [
            (
                max(0, min(255, int(r))),
                max(0, min(255, int(g))),
                max(0, min(255, int(b))),
            )
            for r, g, b in zones
        ]
        if len(tokens) == 12:
            payload = " ".join(f"{r} {g} {b}" for r, g, b in clamped)
        elif len(tokens) == 4:
            payload = " ".join(f"{(r << 16) | (g << 8) | b}" for r, g, b in clamped)
        else:
            return False
        with open(multi_intensity_path, "w", encoding="utf-8") as f:
            f.write(payload)
        return True
    except (OSError, TypeError, ValueError):
        return False


def read_battery_info(power_supply_dir: str = DEFAULT_POWER_SUPPLY_DIR) -> BatteryInfo:
    """Read capacity and charging status from `/sys/class/power_supply/BAT*`."""
    if not os.path.isdir(power_supply_dir):
        return BatteryInfo(capacity=100, status="Unknown", present=False)

    for bat_dir in sorted(glob.glob(os.path.join(power_supply_dir, "BAT*"))):
        cap_path = os.path.join(bat_dir, "capacity")
        status_path = os.path.join(bat_dir, "status")
        if not os.path.isfile(cap_path):
            continue
        try:
            with open(cap_path, "r", encoding="utf-8") as f:
                cap = max(0, min(100, int(f.read().strip())))
        except (OSError, ValueError):
            continue

        status = "Unknown"
        if os.path.isfile(status_path):
            try:
                with open(status_path, "r", encoding="utf-8") as f:
                    status = f.read().strip()
            except OSError:
                pass
        return BatteryInfo(capacity=cap, status=status, present=True)

    return BatteryInfo(capacity=100, status="Unknown", present=False)
