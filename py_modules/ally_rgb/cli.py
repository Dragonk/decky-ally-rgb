"""Command-line backend shared by the KDE applet and scripts.

Uses the same `ally_rgb` package and `settings.json` as the Decky plugin, so
changes made in Desktop Mode are picked up by the Decky service and vice
versa.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from typing import Any

from .controller import AllyRgbController
from .settings import (
    DEFAULT_SETTINGS,
    VALID_DIRECTIONS,
    VALID_MODES,
    VALID_SPEEDS,
    SettingsStore,
    normalize_settings,
)
from .sysfs import read_battery_info


def default_settings_dir() -> str:
    explicit = os.environ.get("ALLY_RGB_SETTINGS_DIR")
    if explicit:
        return explicit
    home = os.path.expanduser("~")
    decky = os.path.join(home, "homebrew", "settings", "Decky Ally RGB")
    if os.path.isdir(decky) or os.path.isdir(os.path.join(home, "homebrew", "plugins")):
        return decky
    return os.path.join(home, ".config", "ally-rgb")


def parse_color(value: str) -> list[int]:
    """Parse `#RRGGBB`, `RRGGBB` or `r,g,b` into three 0..255 channels."""
    text = value.strip().lstrip("#")
    if "," in text or " " in text:
        parts = text.replace(",", " ").split()
        if len(parts) != 3:
            raise ValueError(f"invalid colour: {value!r}")
        channels = [int(part, 0) for part in parts]
    else:
        if len(text) != 6:
            raise ValueError(f"invalid colour: {value!r}")
        channels = [int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)]
    if any(channel < 0 or channel > 255 for channel in channels):
        raise ValueError(f"colour out of range: {value!r}")
    return channels


def color_to_hex(color: list[int] | tuple[int, int, int]) -> str:
    return f"#{color[0]:02X}{color[1]:02X}{color[2]:02X}"


def parse_bool(value: str) -> bool:
    return value.strip().lower() in ("1", "true", "yes", "on", "enabled")


def _controller() -> AllyRgbController:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    return AllyRgbController(logging.getLogger("ally_rgb.cli"))


def _state(controller: AllyRgbController, settings: dict[str, Any]) -> dict[str, Any]:
    hardware = controller.discover(force=False)
    bat = read_battery_info(controller.power_supply_dir)
    return {
        "ok": True,
        "settings": settings,
        "hardware": hardware,
        "battery": {
            "capacity": bat.capacity,
            "status": bat.status,
            "present": bat.present,
        },
    }


def _apply_and_report(
    store: SettingsStore,
    controller: AllyRgbController,
    settings: dict[str, Any],
    *,
    force_reinit: bool = True,
) -> dict[str, Any]:
    saved = store.save(settings)
    ok = controller.apply(saved, force_reinit=force_reinit)
    result = _state(controller, saved)
    result["ok"] = ok
    return result


def _set_key(
    settings: dict[str, Any], key: str, value: str
) -> dict[str, Any]:
    data = dict(settings)
    if key == "enabled":
        data["enabled"] = parse_bool(value)
    elif key == "mode":
        if value not in VALID_MODES:
            raise ValueError(f"mode must be one of: {', '.join(VALID_MODES)}")
        data["mode"] = value
        data["enabled"] = value != "disabled"
    elif key == "brightness":
        data["brightness"] = max(0, min(100, int(value)))
    elif key == "speed":
        if value not in VALID_SPEEDS:
            raise ValueError(f"speed must be one of: {', '.join(VALID_SPEEDS)}")
        data["speed"] = value
    elif key == "direction":
        if value not in VALID_DIRECTIONS:
            raise ValueError(
                f"direction must be one of: {', '.join(VALID_DIRECTIONS)}"
            )
        data["direction"] = value
    elif key == "color":
        data["color"] = parse_color(value)
    elif key == "color2":
        data["color2"] = parse_color(value)
    elif key == "sleep_animation":
        data["sleep_animation"] = parse_bool(value)
    elif key == "boot_animation":
        data["boot_animation"] = parse_bool(value)
    elif key == "charging_animation":
        data["charging_animation"] = parse_bool(value)
    elif key == "battery_charging_pulse":
        data["battery_charging_pulse"] = parse_bool(value)
    else:
        raise ValueError(f"unknown setting: {key}")
    return normalize_settings(data)


def _set_zone(settings: dict[str, Any], index: str, value: str) -> dict[str, Any]:
    zone = int(index)
    if zone < 1 or zone > 4:
        raise ValueError("zone must be 1..4")
    data = dict(settings)
    zones = [list(zone_color) for zone_color in data.get("zones", DEFAULT_SETTINGS["zones"])]
    while len(zones) < 4:
        zones.append(list(DEFAULT_SETTINGS["zones"][len(zones)]))
    zones[zone - 1] = parse_color(value)
    data["zones"] = zones
    return normalize_settings(data)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ally-rgb", description="Control ASUS ROG Ally RGB rings"
    )
    parser.add_argument(
        "--settings-dir",
        default=default_settings_dir(),
        help="directory containing settings.json",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("json", help="print settings and hardware state as JSON")
    sub.add_parser("apply", help="re-apply the saved profile")
    sub.add_parser("reinit", help="close/reopen HID and re-apply")

    set_parser = sub.add_parser("set", help="change one setting")
    set_parser.add_argument(
        "key",
        choices=[
            "enabled",
            "mode",
            "brightness",
            "speed",
            "direction",
            "color",
            "color2",
            "sleep_animation",
            "boot_animation",
            "charging_animation",
            "battery_charging_pulse",
        ],
    )
    set_parser.add_argument("value")

    zone_parser = sub.add_parser("zone", help="set one of the four zones")
    zone_parser.add_argument("index", choices=["1", "2", "3", "4"])
    zone_parser.add_argument("color")

    sub.add_parser("on", help="enable lighting")
    sub.add_parser("off", help="disable lighting")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    store = SettingsStore(args.settings_dir)
    settings = store.load()
    controller = _controller()

    try:
        if args.command == "json":
            result = _state(controller, settings)
        elif args.command == "apply":
            result = _apply_and_report(store, controller, settings)
        elif args.command == "reinit":
            controller.reset_connection()
            controller.discover(force=True)
            result = _apply_and_report(store, controller, settings)
        elif args.command == "set":
            settings = _set_key(settings, args.key, args.value)
            result = _apply_and_report(store, controller, settings)
        elif args.command == "zone":
            settings = _set_zone(settings, args.index, args.color)
            result = _apply_and_report(store, controller, settings)
        elif args.command == "on":
            settings = normalize_settings({**settings, "enabled": True})
            result = _apply_and_report(store, controller, settings)
        elif args.command == "off":
            settings = normalize_settings({**settings, "enabled": False})
            result = _apply_and_report(store, controller, settings)
        else:  # pragma: no cover - argparse enforces the choices
            parser.error(f"unknown command: {args.command}")
            return 2
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    finally:
        controller.reset_connection()

    print(json.dumps(result, separators=(",", ":")))
    return 0 if result.get("ok", False) else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
