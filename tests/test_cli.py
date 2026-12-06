"""Unit tests for the shared ally-rgb CLI."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))

from ally_rgb.cli import (  # noqa: E402
    _find_systray_containment,
    _set_key,
    _set_zone,
    _write_tray_extra_items,
    color_to_hex,
    main,
    parse_bool,
    parse_color,
)
from ally_rgb.controller import AllyRgbController  # noqa: E402
from ally_rgb.settings import DEFAULT_SETTINGS, normalize_settings  # noqa: E402


class TestCliParsing(unittest.TestCase):
    def test_parse_colors(self) -> None:
        self.assertEqual(parse_color("#00AEFF"), [0, 174, 255])
        self.assertEqual(parse_color("00aeff"), [0, 174, 255])
        self.assertEqual(parse_color("255,0,128"), [255, 0, 128])
        self.assertEqual(parse_color("0x00 0x10 0x20"), [0, 16, 32])
        with self.assertRaises(ValueError):
            parse_color("nope")

    def test_color_to_hex_and_bool(self) -> None:
        self.assertEqual(color_to_hex((0, 174, 255)), "#00AEFF")
        self.assertTrue(parse_bool("on"))
        self.assertTrue(parse_bool("TRUE"))
        self.assertFalse(parse_bool("off"))

    def test_set_key_and_zone(self) -> None:
        settings = normalize_settings(DEFAULT_SETTINGS)
        settings = _set_key(settings, "mode", "color_cycle")
        self.assertEqual(settings["mode"], "color_cycle")
        settings = _set_key(settings, "brightness", "150")
        self.assertEqual(settings["brightness"], 100)
        settings = _set_key(settings, "color", "#010203")
        self.assertEqual(settings["color"], [1, 2, 3])
        settings = _set_key(settings, "sleep_animation", "on")
        self.assertTrue(settings["sleep_animation"])
        settings = _set_zone(settings, "2", "#FF0000")
        self.assertEqual(settings["zones"][1], [255, 0, 0])

    def test_cli_persists_settings_without_hardware(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dev").mkdir()
            controller = AllyRgbController(
                sysfs_hidraw_dir=str(root / "hidraw"),
                dev_dir=str(root / "dev"),
                sysfs_leds_dir=str(root / "leds"),
                power_supply_dir=str(root / "power_supply"),
            )
            out = io.StringIO()
            with (
                patch("ally_rgb.cli._controller", return_value=controller),
                redirect_stdout(out),
            ):
                code = main(["--settings-dir", tmp, "set", "mode", "rainbow"])
            self.assertEqual(code, 1)  # no ASUS HID in the isolated fixture
            payload = json.loads(out.getvalue())
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["settings"]["mode"], "rainbow")
            saved = json.loads((Path(tmp) / "settings.json").read_text())
            self.assertEqual(saved["mode"], "rainbow")

    def test_plasma_tray_config_edit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plasma-org.kde.plasma.desktop-appletsrc"
            path.write_text(
                "[Containments][23][Applets][28][Configuration]\n"
                "SystrayContainmentId=29\n"
                "\n"
                "[Containments][29][General]\n"
                "extraItems=org.kde.plasma.volume\n"
                "hiddenItems=org.deck.allyrgb\n"
            )
            self.assertEqual(_find_systray_containment(str(path)), 29)
            self.assertTrue(_write_tray_extra_items(str(path), 29))
            text = path.read_text()
            self.assertIn("extraItems=org.kde.plasma.volume,org.deck.allyrgb", text)
            self.assertIn("hiddenItems=\n", text)


if __name__ == "__main__":
    unittest.main()
