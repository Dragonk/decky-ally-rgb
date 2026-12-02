"""Persistent settings store with validation and atomic saves."""

from __future__ import annotations

import copy
import json
import os
from typing import Any

VALID_MODES = (
    "disabled",
    "solid",
    "breathing",
    "color_cycle",
    "rainbow",
    "strobing",
    "zones",
    "battery",
)
VALID_SPEEDS = ("low", "medium", "high")
VALID_DIRECTIONS = ("left", "right")
VALID_LANGUAGES = ("auto", "pl", "en")

DEFAULT_SETTINGS: dict[str, Any] = {
    "enabled": True,
    "mode": "solid",
    "brightness": 80,
    "speed": "medium",
    "direction": "right",
    "color": [0, 174, 255],
    "color2": [255, 0, 128],
    "zones": [
        [0, 174, 255],
        [0, 174, 255],
        [255, 0, 128],
        [255, 0, 128],
    ],
    "boot_animation": False,
    "charging_animation": False,
    "sleep_animation": False,
    "battery_charging_pulse": True,
    "language": "auto",
}


def _normalize_rgb(value: Any, fallback: list[int]) -> list[int]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return list(fallback)
    out: list[int] = []
    for ch in value:
        try:
            out.append(max(0, min(255, int(ch))))
        except (TypeError, ValueError):
            return list(fallback)
    return out


def normalize_settings(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Merge partial/untrusted settings onto defaults and clamp all values."""
    data = copy.deepcopy(DEFAULT_SETTINGS)
    if not isinstance(raw, dict):
        return data

    if "enabled" in raw:
        data["enabled"] = bool(raw["enabled"])

    if raw.get("mode") in VALID_MODES:
        data["mode"] = raw["mode"]

    if "brightness" in raw:
        try:
            data["brightness"] = max(0, min(100, int(raw["brightness"])))
        except (TypeError, ValueError):
            pass

    if raw.get("speed") in VALID_SPEEDS:
        data["speed"] = raw["speed"]

    if raw.get("direction") in VALID_DIRECTIONS:
        data["direction"] = raw["direction"]

    data["color"] = _normalize_rgb(raw.get("color"), DEFAULT_SETTINGS["color"])
    data["color2"] = _normalize_rgb(raw.get("color2"), DEFAULT_SETTINGS["color2"])

    raw_zones = raw.get("zones")
    if isinstance(raw_zones, (list, tuple)) and len(raw_zones) == 4:
        data["zones"] = [
            _normalize_rgb(raw_zones[i], DEFAULT_SETTINGS["zones"][i])
            for i in range(4)
        ]

    for bool_key in (
        "boot_animation",
        "charging_animation",
        "sleep_animation",
        "battery_charging_pulse",
    ):
        if bool_key in raw:
            data[bool_key] = bool(raw[bool_key])

    if raw.get("language") in VALID_LANGUAGES:
        data["language"] = raw["language"]

    return data


class SettingsStore:
    """Load and atomically persist plugin settings in `settings.json`."""

    def __init__(self, settings_dir: str) -> None:
        self.settings_dir = settings_dir
        self.path = os.path.join(settings_dir, "settings.json")

    def load(self) -> dict[str, Any]:
        if not os.path.isfile(self.path):
            return copy.deepcopy(DEFAULT_SETTINGS)
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            return normalize_settings(raw)
        except (OSError, json.JSONDecodeError):
            return copy.deepcopy(DEFAULT_SETTINGS)

    def save(self, settings: dict[str, Any]) -> dict[str, Any]:
        normalized = normalize_settings(settings)
        os.makedirs(self.settings_dir, exist_ok=True)
        tmp_path = f"{self.path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(normalized, f, indent=2)
        os.replace(tmp_path, self.path)
        return normalized
