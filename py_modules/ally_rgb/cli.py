"""Command-line backend shared by the KDE applet and scripts.

Uses the same `ally_rgb` package and `settings.json` as the Decky plugin, so
changes made in Desktop Mode are picked up by the Decky service and vice
versa.
"""

from __future__ import annotations

import argparse
import getpass
import glob
import json
import logging
import os
import shutil
import stat
import subprocess
import sys
import time
from typing import Any

from .controller import AllyRgbController
from .hid_descriptor import ASUS_VID, ROG_ALLY_PIDS, find_hidraw_devices
from .protocol import (
    RGB_APPLY,
    RGB_SET,
    build_brightness,
    build_config_rgb,
    build_mode_command,
    build_xpad_set_leds,
)
from .settings import (
    DEFAULT_SETTINGS,
    VALID_DIRECTIONS,
    VALID_MODES,
    VALID_SPEEDS,
    SettingsStore,
    normalize_settings,
)
from .sysfs import find_ally_led_sysfs_dir, read_battery_info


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


def _read_text(path: str) -> str | None:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return None


def _sysfs_snapshot() -> dict[str, str | None]:
    led_dir = find_ally_led_sysfs_dir()
    if not led_dir:
        return {}
    result: dict[str, str | None] = {"path": led_dir}
    for attr in (
        "brightness",
        "max_brightness",
        "multi_index",
        "multi_intensity",
        "sleep_animation",
    ):
        result[attr] = _read_text(os.path.join(led_dir, attr))
    return result


def _device_snapshot() -> list[dict[str, Any]]:
    devices = find_hidraw_devices(vids=(ASUS_VID,), pids=ROG_ALLY_PIDS)
    result: list[dict[str, Any]] = []
    for dev in devices:
        entry: dict[str, Any] = {
            "path": dev.path,
            "sysfs": dev.sysfs_name,
            "name": dev.name,
            "collections": [
                f"0x{page:04X}:0x{usage:04X}" for page, usage in dev.collections
            ],
            "reports": [
                {"id": f"0x{rid:02X}", "type": rtype, "size": size}
                for rid, rtype, size in dev.reports
            ],
            "writable": os.access(dev.path, os.W_OK),
        }
        try:
            st = os.stat(dev.path)
            entry["mode"] = oct(stat.S_IMODE(st.st_mode))
            entry["uid"] = st.st_uid
            entry["gid"] = st.st_gid
        except OSError:
            entry["mode"] = None
        result.append(entry)
    return result


def _access_snapshot() -> dict[str, Any]:
    rule = "/etc/udev/rules.d/99-rog-ally-rgb.rules"
    return {
        "user": getpass.getuser(),
        "groups": sorted(os.getgroups()),
        "udev_rule": rule,
        "udev_rule_present": os.path.isfile(rule),
        "udev_rule_body": _read_text(rule),
    }


def _plasma_config_path() -> str:
    return os.path.expanduser("~/.config/plasma-org.kde.plasma.desktop-appletsrc")


def _find_systray_containment(path: str) -> int | None:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                stripped = line.strip()
                if stripped.startswith("SystrayContainmentId="):
                    try:
                        return int(stripped.split("=", 1)[1])
                    except ValueError:
                        pass
    except OSError:
        pass
    return None


def _write_tray_extra_items(
    path: str, systray_id: int, widget: str = "org.deck.allyrgb"
) -> bool:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError:
        return False

    target = f"[Containments][{systray_id}][General]"
    current = None
    inserted = False
    changed = False

    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            current = stripped
            continue
        if current != target or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key == "extraItems":
            items = [item.strip() for item in value.strip().split(",") if item.strip()]
            if widget not in items:
                items.append(widget)
                lines[index] = f"extraItems={','.join(items)}\n"
                changed = True
            inserted = True
        elif key == "hiddenItems":
            items = [item.strip() for item in value.strip().split(",") if item.strip()]
            if widget in items:
                items = [item for item in items if item != widget]
                lines[index] = f"hiddenItems={','.join(items)}\n"
                changed = True

    if current == target and not inserted:
        # Insert extraItems right after the section header.
        for index, line in enumerate(lines):
            if line.strip() == target:
                lines.insert(index + 1, f"extraItems={widget}\n")
                changed = True
                break

    if not any(line.strip() == target for line in lines):
        lines.append(f"\n{target}\nextraItems={widget}\n")
        changed = True

    if not changed:
        return True
    tmp = f"{path}.ally-rgb.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.writelines(lines)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def _qdbus_add_to_tray(systray_id: int) -> bool:
    qdbus = shutil.which("qdbus6") or shutil.which("qdbus")
    if not qdbus:
        return False
    script = f"""
var s = desktopById({systray_id});
if (!s) {{ print("no-systray"); }}
else {{
    s.currentConfigGroup = ["General"];
    var extra = s.readConfig("extraItems") || "";
    var items = extra.length ? extra.split(",") : [];
    if (items.indexOf("org.deck.allyrgb") === -1) {{
        items.push("org.deck.allyrgb");
        s.writeConfig("extraItems", items.join(","));
    }}
    var hidden = s.readConfig("hiddenItems") || "";
    var hiddenItems = hidden.length ? hidden.split(",") : [];
    var hiddenIndex = hiddenItems.indexOf("org.deck.allyrgb");
    if (hiddenIndex !== -1) {{
        hiddenItems.splice(hiddenIndex, 1);
        s.writeConfig("hiddenItems", hiddenItems.join(","));
    }}
    s.reloadConfig();
    print("ok");
}}
"""
    try:
        completed = subprocess.run(
            [
                qdbus,
                "org.kde.plasmashell",
                "/PlasmaShell",
                "org.kde.PlasmaShell.evaluateScript",
                script,
            ],
            capture_output=True,
            text=True,
            timeout=8,
        )
        return completed.returncode == 0 and "ok" in completed.stdout
    except (OSError, subprocess.SubprocessError):
        return False


def _qdbus_remove_from_panels() -> bool:
    qdbus = shutil.which("qdbus6") or shutil.which("qdbus")
    if not qdbus:
        return False
    script = """
var removed = false;
for (var i = 0; i < panelIds.length; i++) {
    var p = panelById(panelIds[i]);
    if (!p) continue;
    var ws = p.widgets();
    for (var j = ws.length - 1; j >= 0; j--) {
        if (ws[j].type === "org.deck.allyrgb") {
            ws[j].remove();
            removed = true;
        }
    }
}
print(removed ? "removed" : "absent");
"""
    try:
        completed = subprocess.run(
            [
                qdbus,
                "org.kde.plasmashell",
                "/PlasmaShell",
                "org.kde.PlasmaShell.evaluateScript",
                script,
            ],
            capture_output=True,
            text=True,
            timeout=8,
        )
        return completed.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def plasma_tray_add() -> dict[str, Any]:
    config_path = _plasma_config_path()
    removed_from_panel = _qdbus_remove_from_panels()
    systray_id = _find_systray_containment(config_path)
    if systray_id is None:
        return {
            "ok": False,
            "error": f"SystrayContainmentId not found in {config_path}",
            "removed_from_panel": removed_from_panel,
            "note": "KPlugin.EnabledByDefault=true lets the system tray auto-add it on restart",
        }
    if _qdbus_add_to_tray(systray_id):
        return {
            "ok": True,
            "method": "qdbus",
            "systray_id": systray_id,
            "config": config_path,
            "removed_from_panel": removed_from_panel,
        }
    if _write_tray_extra_items(config_path, systray_id):
        return {
            "ok": True,
            "method": "config",
            "systray_id": systray_id,
            "config": config_path,
            "removed_from_panel": removed_from_panel,
            "note": "restart plasmashell to apply",
        }
    return {
        "ok": False,
        "error": "could not write extraItems",
        "systray_id": systray_id,
        "config": config_path,
        "removed_from_panel": removed_from_panel,
    }



def _tail_lines(path: str, count: int = 160) -> list[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-count:]
    except OSError:
        return []


def _latest_plugin_log() -> dict[str, Any]:
    pattern = os.path.expanduser("~/homebrew/logs/Decky Ally RGB/*.log")
    files = glob.glob(pattern)
    if not files:
        return {"path": None, "tail": []}
    latest = max(files, key=os.path.getmtime)
    return {"path": latest, "tail": _tail_lines(latest)}


def _journal_snapshot() -> dict[str, list[str]]:
    result: dict[str, list[str]] = {"kernel": [], "plugin_loader": []}
    try:
        kernel = subprocess.run(
            ["journalctl", "-b", "-k", "--no-pager"],
            capture_output=True,
            text=True,
            timeout=8,
        ).stdout.splitlines()
        result["kernel"] = [
            line
            for line in kernel
            if any(
                needle in line.lower()
                for needle in (
                    "usb 1-4",
                    "asus_rog",
                    "hidraw",
                    "reset",
                    "error",
                    "fail",
                )
            )
        ][-100:]
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        loader = subprocess.run(
            ["journalctl", "-u", "plugin_loader", "-b", "--no-pager"],
            capture_output=True,
            text=True,
            timeout=8,
        ).stdout.splitlines()
        result["plugin_loader"] = [
            line
            for line in loader
            if any(
                needle in line.lower()
                for needle in (
                    "error",
                    "warning",
                    "traceback",
                    "exception",
                    "failed",
                    "decky ally rgb",
                )
            )
        ][-100:]
    except (OSError, subprocess.SubprocessError):
        pass
    return result


def _plasma_snapshot() -> dict[str, Any]:
    qdbus = shutil.which("qdbus6") or shutil.which("qdbus")
    if not qdbus:
        return {"error": "qdbus6/qdbus not found"}
    script = """
var lines = [];
lines.push("known=" + (knownWidgetTypes.indexOf("org.deck.allyrgb") !== -1));
for (var i = 0; i < panelIds.length; i++) {
    var p = panelById(panelIds[i]);
    if (!p) continue;
    var ws = p.widgets();
    var types = [];
    for (var j = 0; j < ws.length; j++) types.push(ws[j].type);
    lines.push("panel " + panelIds[i] + ": " + types.join(","));
    for (var j = 0; j < ws.length; j++) {
        if (ws[j].type !== "org.kde.plasma.systemtray") continue;
        var sid = ws[j].readConfig("SystrayContainmentId");
        if (!sid || isNaN(parseInt(sid, 10))) {
            var groups = [["Configuration"], ["General"], []];
            for (var gi = 0; gi < groups.length; gi++) {
                ws[j].currentConfigGroup = groups[gi];
                var candidate = ws[j].readConfig("SystrayContainmentId");
                if (candidate && !isNaN(parseInt(candidate, 10))) {
                    sid = candidate;
                    break;
                }
            }
        }
        sid = parseInt(sid, 10);
        lines.push("systray widget=" + ws[j].id + " containment=" + sid);
        if (!sid) continue;
        var s = desktopById(sid);
        if (!s) continue;
        var sw = s.widgets();
        var st = [];
        for (var k = 0; k < sw.length; k++) st.push(sw[k].type);
        s.currentConfigGroup = ["General"];
        lines.push("systray widgets=" + st.join(","));
        lines.push("extraItems=" + (s.readConfig("extraItems") || ""));
        lines.push("hiddenItems=" + (s.readConfig("hiddenItems") || ""));
    }
}
print(lines.join("\\n"));
"""
    try:
        completed = subprocess.run(
            [
                qdbus,
                "org.kde.plasmashell",
                "/PlasmaShell",
                "org.kde.PlasmaShell.evaluateScript",
                script,
            ],
            capture_output=True,
            text=True,
            timeout=8,
        )
        return {
            "returncode": completed.returncode,
            "stdout": completed.stdout.strip(),
            "stderr": completed.stderr.strip(),
        }
    except (OSError, subprocess.SubprocessError) as exc:
        return {"error": str(exc)}


def diagnose(controller: AllyRgbController, settings: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": True,
        "settings": settings,
        "hardware": controller.discover(force=True),
        "access": _access_snapshot(),
        "devices": _device_snapshot(),
        "sysfs": _sysfs_snapshot(),
        "plugin_log": _latest_plugin_log(),
        "journal": _journal_snapshot(),
        "plasma": _plasma_snapshot(),
        "last_error": controller.last_error,
    }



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
        "last_error": controller.last_error,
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


def _resume_and_report(
    controller: AllyRgbController,
    settings: dict[str, Any],
    delays: tuple[float, ...] = (0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 60.0, 90.0, 120.0),
) -> dict[str, Any]:
    """Re-apply the saved profile after resume, tolerating a slow MCU.

    The kernel's asus_rog_ally driver programs a static black Aura frame on
    suspend and does not restore the animated effect on normal s2idle resume.
    The USB device is also reset, and InputPlumber re-runs its hide rules, so
    the first attempts can fail or be ignored while the MCU is still booting.
    """
    ok = False
    for index, delay in enumerate(delays):
        time.sleep(delay)
        controller.reset_connection(preserve_dynamic_lighting=index > 0)
        controller.discover(force=True)
        ok = controller.apply(
            settings,
            force_reinit=True,
            preserve_dynamic_lighting=index > 0,
        )
        if ok:
            break
        print(
            f"ally-rgb resume: attempt {index + 1} failed: "
            f"{controller.last_error or 'HID device not ready'}",
            file=sys.stderr,
        )
    result = _state(controller, settings)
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
    sub.add_parser("diagnose", help="print HID, sysfs and plugin logs for troubleshooting")
    sub.add_parser("plasma-tray-add", help="register Ally RGB in the Plasma system tray")
    sub.add_parser("apply", help="re-apply the saved profile")
    sub.add_parser("reinit", help="close/reopen HID and re-apply")
    sub.add_parser("resume", help="re-apply after resume with a widening retry backoff")

    debug_parser = sub.add_parser("debug", help="send a raw test frame")
    debug_parser.add_argument(
        "kind",
        choices=["status", "xpad-red", "aura-red", "aura-cycle", "off"],
    )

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
        elif args.command == "diagnose":
            result = diagnose(controller, settings)
        elif args.command == "plasma-tray-add":
            result = plasma_tray_add()
        elif args.command == "debug":
            if args.kind == "status":
                result = {
                    "ok": True,
                    "hardware": controller.discover(force=True),
                    "devices": _device_snapshot(),
                    "sysfs": _sysfs_snapshot(),
                }
            else:
                if args.kind == "xpad-red":
                    frames = [
                        build_config_rgb(),
                        build_xpad_set_leds([(255, 0, 0)] * 4),
                    ]
                elif args.kind == "aura-red":
                    frames = [
                        build_config_rgb(),
                        build_brightness(3),
                        build_mode_command("all", "solid", 255, 0, 0),
                        RGB_SET,
                        RGB_APPLY,
                    ]
                elif args.kind == "aura-cycle":
                    frames = [
                        build_config_rgb(),
                        build_brightness(3),
                        build_mode_command(
                            "all",
                            "color_cycle",
                            0,
                            0,
                            0,
                            speed="medium",
                            direction="right",
                        ),
                        RGB_SET,
                        RGB_APPLY,
                    ]
                else:  # off
                    frames = [
                        build_brightness(0),
                        build_mode_command("all", "solid", 0, 0, 0),
                        RGB_SET,
                        RGB_APPLY,
                        build_xpad_set_leds([(0, 0, 0)] * 4),
                    ]
                ok = controller.send_frames(frames, force_reinit=True)
                result = {
                    "ok": ok,
                    "debug": args.kind,
                    "hardware": controller.discover(force=False),
                    "last_error": controller.last_error,
                }
        elif args.command == "apply":
            result = _apply_and_report(store, controller, settings)
        elif args.command == "reinit":
            controller.reset_connection()
            controller.discover(force=True)
            result = _apply_and_report(store, controller, settings)
        elif args.command == "resume":
            result = _resume_and_report(controller, settings)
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
