"""Unit tests for Decky Ally RGB Python backend (stdlib unittest)."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))

from ally_rgb.battery import battery_effect_for_state, battery_gradient_color
from ally_rgb.cli import _resume_and_report
from ally_rgb.controller import (
    AllyRgbController,
    LinuxHidrawTransport,
    _hid_iocsfeature,
)
from ally_rgb.hid_descriptor import (
    find_ally_hid_paths,
    parse_reports,
    parse_top_level_collections,
)
from ally_rgb.protocol import (
    DYNAMIC_LIGHTING_DISABLE,
    REPORT_ID_LED,
    REPORT_ID_XPAD,
    REPORT_SIZE,
    RGB_APPLY,
    RGB_INIT,
    RGB_SET,
    LED_ENABLE,
    LED_INIT,
    build_brightness,
    build_config_rgb,
    build_mode_command,
    build_sequence_for_state,
    build_xpad_set_leds,
    percent_to_hid_level,
    scale_rgb,
)
from ally_rgb.service import AllyRgbService
from ally_rgb.settings import DEFAULT_SETTINGS, SettingsStore, normalize_settings
from ally_rgb.sysfs import write_sysfs_zones


class MockTransport:
    def __init__(self) -> None:
        self.writes: list[tuple[str, bytes]] = []
        self.feature_writes: list[tuple[str, bytes]] = []
        self.closed = False

    def write(self, path: str, data: bytes) -> None:
        self.writes.append((path, data))

    def write_feature(self, path: str, data: bytes) -> None:
        self.feature_writes.append((path, data))

    def close(self) -> None:
        self.closed = True


class FailingTransport(MockTransport):
    """Transport whose FEATURE writes fail like a stale/denied hidraw node."""

    def write_feature(self, path: str, data: bytes) -> None:
        raise OSError(f"Permission denied opening {path}")


def _make_vendor_descriptor(usage_page: int, usage: int) -> bytes:
    """Build a minimal valid USB HID Report Descriptor for a vendor collection."""
    # Global Usage Page (2 bytes): 0x06, lo, hi
    # Local Usage (2 bytes): 0x0A, lo, hi
    # Main Collection (Application): 0xA1, 0x01
    # Main End Collection: 0xC0
    return bytes(
        [
            0x06,
            usage_page & 0xFF,
            (usage_page >> 8) & 0xFF,
            0x0A,
            usage & 0xFF,
            (usage >> 8) & 0xFF,
            0xA1,
            0x01,
            0xC0,
        ]
    )


class TestHidDescriptor(unittest.TestCase):
    def test_parse_vendor_collections(self) -> None:
        desc = _make_vendor_descriptor(0xFF31, 0x0080)
        self.assertEqual(parse_top_level_collections(desc), [(0xFF31, 0x0080)])

    def test_parse_extended_32bit_usage_and_nested_collection(self) -> None:
        # 4-byte Usage (0x0B): (0x0059 << 16) | 0x0001
        ext = (0x0059 << 16) | 0x0001
        desc = bytes(
            [
                0x0B,
                ext & 0xFF,
                (ext >> 8) & 0xFF,
                (ext >> 16) & 0xFF,
                (ext >> 24) & 0xFF,
                0xA1,
                0x01,  # Application
                0x09,
                0x99,  # nested usage should be ignored as non-top-level
                0xA1,
                0x02,  # Logical
                0xC0,
                0xC0,
            ]
        )
        self.assertEqual(parse_top_level_collections(desc), [(0x0059, 0x0001)])

    def test_parse_reports(self) -> None:
        desc = bytes(
            [
                0x06, 0x31, 0xFF,  # Usage Page 0xFF31
                0x0A, 0x79, 0x00,  # Usage 0x0079
                0xA1, 0x01,        # Collection Application
                0x85, 0x5D,        # Report ID 0x5D
                0x75, 0x08,        # Report Size 8
                0x95, 0x3F,        # Report Count 63
                0x09, 0x01,        # Usage
                0xB1, 0x02,        # Feature (data,var,abs)
                0xC0,              # End Collection
            ]
        )
        self.assertIn((0x5D, "feature", 63), parse_reports(desc))

    def test_find_ally_hid_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sysfs_hidraw = Path(tmp) / "hidraw"
            dev_dir = Path(tmp) / "dev"
            dev_dir.mkdir()

            # hidraw0: unrelated device
            h0 = sysfs_hidraw / "hidraw0" / "device"
            h0.mkdir(parents=True)
            (h0 / "uevent").write_text("HID_ID=0003:00001234:00005678\nHID_NAME=Other\n")
            (h0 / "report_descriptor").write_bytes(_make_vendor_descriptor(0x0001, 0x0006))

            # hidraw3: legacy ASUS RGB collection (0xFF31:0x0080)
            h3 = sysfs_hidraw / "hidraw3" / "device"
            h3.mkdir(parents=True)
            (h3 / "uevent").write_text(
                "HID_ID=0003:00000B05:00001B4C\nHID_NAME=ASUSTeK Computer Inc. N-KEY Device\n"
            )
            (h3 / "report_descriptor").write_bytes(_make_vendor_descriptor(0xFF31, 0x0080))

            # hidraw4: ASUS LED collection (0xFF31:0x0079) must win
            h4 = sysfs_hidraw / "hidraw4" / "device"
            h4.mkdir(parents=True)
            (h4 / "uevent").write_text(
                "HID_ID=0003:00000B05:00001B4C\nHID_NAME=ASUSTeK Computer Inc. N-KEY Device\n"
            )
            (h4 / "report_descriptor").write_bytes(_make_vendor_descriptor(0xFF31, 0x0079))

            # hidraw5: ASUS Dynamic Lighting (0x0059:0x0001)
            h5 = sysfs_hidraw / "hidraw5" / "device"
            h5.mkdir(parents=True)
            (h5 / "uevent").write_text(
                "HID_ID=0003:00000B05:00001B4C\nHID_NAME=ASUSTeK Computer Inc. N-KEY Device\n"
            )
            (h5 / "report_descriptor").write_bytes(_make_vendor_descriptor(0x0059, 0x0001))

            rgb, dyn = find_ally_hid_paths(str(sysfs_hidraw), str(dev_dir))
            self.assertIsNotNone(rgb)
            self.assertIsNotNone(dyn)
            assert rgb is not None and dyn is not None
            self.assertEqual(rgb.path, str(dev_dir / "hidraw4"))
            self.assertEqual(dyn.path, str(dev_dir / "hidraw5"))


class TestTransportAndSysfs(unittest.TestCase):
    def test_linux_transport_sends_feature_ioctl(self) -> None:
        payload = bytes([0x5D, 0xB4, 0, 0, 0])
        with (
            patch("ally_rgb.controller.os.open", return_value=42),
            patch("ally_rgb.controller.os.close"),
            patch("ally_rgb.controller.fcntl.ioctl") as ioctl,
        ):
            transport = LinuxHidrawTransport()
            transport.write_feature("/dev/hidraw4", payload)
        ioctl.assert_called_once()
        fd, request, buffer, mutate = ioctl.call_args.args
        self.assertEqual(fd, 42)
        self.assertEqual(request, _hid_iocsfeature(len(payload)))
        self.assertEqual(bytes(buffer), payload)
        self.assertTrue(mutate)

    def test_sysfs_four_token_layout_uses_decimal_packed_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            led = Path(tmp)
            (led / "multi_index").write_text("rgb rgb rgb rgb\n")
            (led / "multi_intensity").write_text("0 0 0 0\n")
            self.assertTrue(
                write_sysfs_zones(
                    str(led),
                    [(255, 0, 0), (0, 255, 0), (0, 0, 255), (1, 2, 3)],
                )
            )
            self.assertEqual(
                (led / "multi_intensity").read_text().strip(),
                "16711680 65280 255 66051",
            )

    def test_sysfs_twelve_token_layout_uses_plain_channels(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            led = Path(tmp)
            (led / "multi_index").write_text("red green blue red green blue red green blue red green blue\n")
            (led / "multi_intensity").write_text("0 " * 11 + "0\n")
            self.assertTrue(
                write_sysfs_zones(
                    str(led),
                    [(255, 0, 0), (0, 255, 0), (0, 0, 255), (1, 2, 3)],
                )
            )
            self.assertEqual(
                (led / "multi_intensity").read_text().strip(),
                "255 0 0 0 255 0 0 0 255 1 2 3",
            )


class TestProtocol(unittest.TestCase):
    def test_config_rgb_flags(self) -> None:
        self.assertEqual(build_config_rgb(False, False)[:5], bytes([0x5A, 0xD1, 0x09, 0x01, 0x02]))
        self.assertEqual(build_config_rgb(True, False)[:5], bytes([0x5A, 0xD1, 0x09, 0x01, 0x0B]))
        self.assertEqual(build_config_rgb(False, True)[:5], bytes([0x5A, 0xD1, 0x09, 0x01, 0x06]))
        self.assertEqual(build_config_rgb(True, True)[:5], bytes([0x5A, 0xD1, 0x09, 0x01, 0x0F]))
        self.assertEqual(len(build_config_rgb(True, True)), REPORT_SIZE)

    def test_brightness_mapping(self) -> None:
        self.assertEqual(percent_to_hid_level(0), 0)
        self.assertEqual(percent_to_hid_level(20), 1)
        self.assertEqual(percent_to_hid_level(50), 2)
        self.assertEqual(percent_to_hid_level(100), 3)
        self.assertEqual(
            build_brightness(3)[:5], bytes([REPORT_ID_XPAD, 0xBA, 0xC5, 0xC4, 0x03])
        )

    def test_mode_commands(self) -> None:
        solid = build_mode_command("all", "solid", 10, 20, 30)
        self.assertEqual(len(solid), REPORT_SIZE)
        self.assertEqual(
            solid[:8], bytes([REPORT_ID_XPAD, 0xB3, 0x00, 0x00, 10, 20, 30, 0x00])
        )

        breathing = build_mode_command(
            "all", "breathing", 255, 0, 0, r2=0, g2=0, b2=255, speed="high"
        )
        self.assertEqual(
            breathing[:13],
            bytes([REPORT_ID_XPAD, 0xB3, 0x00, 0x01, 255, 0, 0, 0xF5, 0x00, 0x00, 0, 0, 255]),
        )

        rainbow_left = build_mode_command(
            "all", "rainbow", 255, 255, 255, speed="low", direction="left"
        )
        self.assertEqual(
            rainbow_left[:9],
            bytes([REPORT_ID_XPAD, 0xB3, 0x00, 0x03, 0, 0, 0, 0xE1, 0x01]),
        )

        strobing = build_mode_command("left_right", "strobing", 100, 150, 200, speed="medium")
        self.assertEqual(
            strobing[:8],
            bytes([REPORT_ID_XPAD, 0xB3, 0x02, 0x0A, 100, 150, 200, 0xEB]),
        )

    def test_xpad_set_leds_is_kernel_frame(self) -> None:
        frame = build_xpad_set_leds(
            [(255, 0, 0), (0, 255, 0), (0, 0, 255), (1, 2, 3)]
        )
        self.assertEqual(len(frame), REPORT_SIZE)
        self.assertEqual(
            frame[:16],
            bytes(
                [
                    REPORT_ID_XPAD,
                    0xD1,
                    0x08,
                    0x0C,
                    255,
                    0,
                    0,
                    0,
                    255,
                    0,
                    0,
                    0,
                    255,
                    1,
                    2,
                    3,
                ]
            ),
        )

    def test_sequence_zones_and_scaling(self) -> None:
        self.assertEqual(scale_rgb(200, 100, 50, 50), (100, 50, 25))
        seq = build_sequence_for_state(
            mode="zones",
            brightness_pct=50,
            color=(0, 0, 0),
            color2=(0, 0, 0),
            zones=[(200, 0, 0), (0, 200, 0), (0, 0, 200), (200, 200, 0)],
            include_init=True,
        )
        self.assertEqual(seq[0], LED_ENABLE)
        self.assertEqual(seq[1], LED_INIT)
        self.assertEqual(seq[2], RGB_INIT)
        self.assertEqual(seq[3], build_brightness(3))
        self.assertEqual(seq[4][:7], bytes([REPORT_ID_XPAD, 0xB3, 0x01, 0x00, 100, 0, 0]))
        self.assertEqual(seq[5][:7], bytes([REPORT_ID_XPAD, 0xB3, 0x02, 0x00, 0, 100, 0]))
        self.assertEqual(seq[6][:7], bytes([REPORT_ID_XPAD, 0xB3, 0x03, 0x00, 0, 0, 100]))
        self.assertEqual(seq[7][:7], bytes([REPORT_ID_XPAD, 0xB3, 0x04, 0x00, 100, 100, 0]))
        self.assertEqual(seq[8], RGB_SET)
        self.assertEqual(seq[9], RGB_APPLY)
        # SET/APPLY belong to the xpad page 0x5A, like hid-asus-ally/OpenRGB.
        self.assertEqual(seq[8][:2], bytes([REPORT_ID_XPAD, 0xB5]))
        self.assertEqual(seq[9][:2], bytes([REPORT_ID_XPAD, 0xB4]))


class TestBatteryAndSettings(unittest.TestCase):
    def test_battery_gradient_and_charging(self) -> None:
        self.assertEqual(battery_gradient_color(0), (255, 0, 0))
        self.assertEqual(battery_gradient_color(50), (255, 255, 0))
        self.assertEqual(battery_gradient_color(100), (0, 255, 0))

        self.assertEqual(
            battery_effect_for_state(40, "Charging", charging_pulse=True)[0],
            "breathing",
        )
        self.assertEqual(
            battery_effect_for_state(40, "Discharging", charging_pulse=True)[0],
            "solid",
        )
        self.assertEqual(
            battery_effect_for_state(100, "Full", charging_pulse=True),
            ("solid", (0, 255, 0), (0, 0, 0)),
        )

    def test_settings_normalization_and_persistence(self) -> None:
        norm = normalize_settings(
            {
                "mode": "invalid_mode",
                "brightness": 150,
                "color": [300, -5, 128],
                "language": "pl",
            }
        )
        self.assertEqual(norm["mode"], DEFAULT_SETTINGS["mode"])
        self.assertEqual(norm["brightness"], 100)
        self.assertEqual(norm["color"], [255, 0, 128])
        self.assertEqual(norm["language"], "pl")

        with tempfile.TemporaryDirectory() as tmp:
            store = SettingsStore(tmp)
            saved = store.save({"mode": "rainbow", "brightness": 45, "direction": "left"})
            reloaded = store.load()
            self.assertEqual(saved, reloaded)
            self.assertEqual(reloaded["mode"], "rainbow")
            self.assertEqual(reloaded["brightness"], 45)
            self.assertEqual(reloaded["direction"], "left")


class TestControllerIntegration(unittest.TestCase):
    def test_controller_applies_dynlight_config_and_sleep_anim(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sysfs_hidraw = root / "hidraw"
            dev_dir = root / "dev"
            leds_dir = root / "leds" / "ally:rgb:joystick_rings"
            ps_dir = root / "power_supply" / "BAT0"
            dev_dir.mkdir(parents=True)
            leds_dir.mkdir(parents=True)
            ps_dir.mkdir(parents=True)

            # Setup fake sysfs LED & battery
            (leds_dir / "sleep_animation").write_text("0\n")
            (leds_dir / "brightness").write_text("0\n")
            (leds_dir / "multi_index").write_text("rgb rgb rgb rgb\n")
            (leds_dir / "multi_intensity").write_text("0 0 0 0\n")
            (ps_dir / "capacity").write_text("75\n")
            (ps_dir / "status").write_text("Charging\n")

            # Setup fake hidraw3 (RGB) and hidraw5 (DynLight)
            h3 = sysfs_hidraw / "hidraw3" / "device"
            h3.mkdir(parents=True)
            (h3 / "uevent").write_text("HID_ID=0003:00000B05:00001B4C\nHID_NAME=Ally\n")
            (h3 / "report_descriptor").write_bytes(_make_vendor_descriptor(0xFF31, 0x0080))

            h5 = sysfs_hidraw / "hidraw5" / "device"
            h5.mkdir(parents=True)
            (h5 / "uevent").write_text("HID_ID=0003:00000B05:00001B4C\nHID_NAME=Ally\n")
            (h5 / "report_descriptor").write_bytes(_make_vendor_descriptor(0x0059, 0x0001))

            transport = MockTransport()
            ctrl = AllyRgbController(
                transport=transport,
                sysfs_hidraw_dir=str(sysfs_hidraw),
                dev_dir=str(dev_dir),
                sysfs_leds_dir=str(root / "leds"),
                power_supply_dir=str(root / "power_supply"),
            )

            settings = normalize_settings(
                {
                    "mode": "solid",
                    "brightness": 100,
                    "color": [255, 64, 0],
                    "sleep_animation": True,
                    "boot_animation": True,
                }
            )
            ok = ctrl.apply(settings, force_reinit=True)
            self.assertTrue(ok)
            self.assertEqual((leds_dir / "sleep_animation").read_text(), "1")
            # Runtime applies no longer touch the kernel LED class, so the
            # MCU effect is not overwritten by asus_rog_ally's workqueue.
            self.assertEqual((leds_dir / "brightness").read_text().strip(), "0")
            self.assertEqual(
                (leds_dir / "multi_intensity").read_text().strip(), "0 0 0 0"
            )
            self.assertEqual(
                transport.writes[0],
                (str(dev_dir / "hidraw5"), DYNAMIC_LIGHTING_DISABLE),
            )
            self.assertEqual(
                transport.feature_writes[0],
                (str(dev_dir / "hidraw3"), build_config_rgb(True, True)),
            )
            self.assertEqual(
                transport.feature_writes[1], (str(dev_dir / "hidraw3"), LED_ENABLE)
            )
            self.assertEqual(
                transport.feature_writes[2], (str(dev_dir / "hidraw3"), LED_INIT)
            )
            self.assertEqual(
                transport.feature_writes[3], (str(dev_dir / "hidraw3"), RGB_INIT)
            )
            # LED traffic must never go through the OUTPUT path.
            self.assertNotIn(str(dev_dir / "hidraw3"), [p for p, _ in transport.writes])

    def test_needs_reinit_detects_only_usb_reenumeration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sysfs_hidraw = root / "hidraw"
            dev_dir = root / "dev"
            leds_dir = root / "leds" / "ally:rgb:joystick_rings"
            dev_dir.mkdir(parents=True)
            leds_dir.mkdir(parents=True)

            (leds_dir / "sleep_animation").write_text("0\n")
            (leds_dir / "brightness").write_text("128\n")
            (leds_dir / "multi_index").write_text("rgb rgb rgb rgb\n")
            (leds_dir / "multi_intensity").write_text("0 0 0 0\n")

            h3 = sysfs_hidraw / "hidraw3" / "device"
            h3.mkdir(parents=True)
            (h3 / "uevent").write_text("HID_ID=0003:00000B05:00001B4C\nHID_NAME=Ally\n")
            (h3 / "report_descriptor").write_bytes(_make_vendor_descriptor(0xFF31, 0x0080))

            transport = MockTransport()
            ctrl = AllyRgbController(
                transport=transport,
                sysfs_hidraw_dir=str(sysfs_hidraw),
                dev_dir=str(dev_dir),
                sysfs_leds_dir=str(root / "leds"),
            )
            settings = normalize_settings({"mode": "color_cycle", "brightness": 80, "sleep_animation": False})
            self.assertTrue(ctrl.apply(settings, force_reinit=True))
            self.assertIsNone(ctrl.needs_reinit(settings))
            # Runtime apply must not touch the kernel LED class.
            self.assertEqual((leds_dir / "brightness").read_text().strip(), "128")
            self.assertEqual(
                (leds_dir / "multi_intensity").read_text().strip(), "0 0 0 0"
            )

            # Another daemon (HHD/InputPlumber) may write sysfs. That must not
            # make the plugin re-send Aura init frames every 10 seconds.
            (leds_dir / "brightness").write_text("0\n")
            self.assertIsNone(ctrl.needs_reinit(settings))
            (leds_dir / "multi_intensity").write_text("123 123 123 123\n")
            self.assertIsNone(ctrl.needs_reinit(settings))

            # Simulate USB re-enumeration moving hidraw3 -> hidraw2
            h2 = sysfs_hidraw / "hidraw2" / "device"
            h2.mkdir(parents=True)
            (h2 / "uevent").write_text("HID_ID=0003:00000B05:00001B4C\nHID_NAME=Ally\n")
            (h2 / "report_descriptor").write_bytes(_make_vendor_descriptor(0xFF31, 0x0080))
            self.assertEqual(ctrl.needs_reinit(settings), "hidraw-changed")

    def test_service_startup_recovery_reapplies_for_one_minute(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sysfs_hidraw = root / "hidraw"
            dev_dir = root / "dev"
            settings_dir = root / "settings"
            dev_dir.mkdir(parents=True)

            h3 = sysfs_hidraw / "hidraw3" / "device"
            h3.mkdir(parents=True)
            (h3 / "uevent").write_text("HID_ID=0003:00000B05:00001B4C\nHID_NAME=Ally\n")
            (h3 / "report_descriptor").write_bytes(_make_vendor_descriptor(0xFF31, 0x0080))

            transport = MockTransport()
            ctrl = AllyRgbController(
                transport=transport,
                sysfs_hidraw_dir=str(sysfs_hidraw),
                dev_dir=str(dev_dir),
                sysfs_leds_dir=str(root / "leds"),
            )
            svc = AllyRgbService(settings_dir=str(settings_dir), home=tmp, controller=ctrl)
            svc.settings = normalize_settings({"mode": "color_cycle", "brightness": 30})
            svc._running = True

            sleep_calls: list[float] = []

            async def fake_sleep(delay: float) -> None:
                sleep_calls.append(delay)

            async def run_test() -> None:
                with patch("ally_rgb.service.asyncio.sleep", side_effect=fake_sleep):
                    await svc._startup_recovery()

            asyncio.run(run_test())

            # Two successful applies cover the boot USB reset; the old
            # nine re-applies caused visible B4/B5 blinks for two minutes.
            self.assertEqual(sleep_calls, [2.0, 5.0])
            init_writes = [w for w in transport.feature_writes if w[1] == RGB_INIT]
            self.assertEqual(len(init_writes), 2)

    def test_settings_watch_reloads_kde_cli_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sysfs_hidraw = root / "hidraw"
            dev_dir = root / "dev"
            settings_dir = root / "settings"
            settings_dir.mkdir()
            dev_dir.mkdir(parents=True)
            (settings_dir / "settings.json").write_text(
                '{"mode": "solid", "brightness": 80}\n'
            )

            h3 = sysfs_hidraw / "hidraw3" / "device"
            h3.mkdir(parents=True)
            (h3 / "uevent").write_text("HID_ID=0003:00000B05:00001B4C\nHID_NAME=Ally\n")
            (h3 / "report_descriptor").write_bytes(_make_vendor_descriptor(0xFF31, 0x0080))

            transport = MockTransport()
            ctrl = AllyRgbController(
                transport=transport,
                sysfs_hidraw_dir=str(sysfs_hidraw),
                dev_dir=str(dev_dir),
                sysfs_leds_dir=str(root / "leds"),
            )
            svc = AllyRgbService(settings_dir=str(settings_dir), home=tmp, controller=ctrl)
            svc._running = True
            svc._settings_mtime = svc._settings_file_mtime()

            calls = 0

            async def fake_sleep(delay: float) -> None:
                nonlocal calls
                calls += 1
                if calls == 1:
                    (settings_dir / "settings.json").write_text(
                        '{"mode": "rainbow", "brightness": 55}\n'
                    )
                    return
                raise asyncio.CancelledError

            async def run_test() -> None:
                with patch("ally_rgb.service.asyncio.sleep", side_effect=fake_sleep):
                    try:
                        await svc._settings_watch_loop()
                    except asyncio.CancelledError:
                        pass

            asyncio.run(run_test())
            self.assertEqual(svc.settings["mode"], "rainbow")
            self.assertEqual(svc.settings["brightness"], 55)
            self.assertTrue(transport.feature_writes)

    def test_reset_connection_can_preserve_dynamic_lighting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            transport = MockTransport()
            ctrl = AllyRgbController(
                transport=transport,
                sysfs_hidraw_dir=str(root / "hidraw"),
                dev_dir=str(root / "dev"),
                sysfs_leds_dir=str(root / "leds"),
            )
            ctrl._dynamic_lighting_disabled = True
            ctrl.reset_connection(preserve_dynamic_lighting=True)
            self.assertTrue(ctrl._dynamic_lighting_disabled)
            ctrl.reset_connection()
            self.assertFalse(ctrl._dynamic_lighting_disabled)

    def test_hid_write_error_does_not_write_kernel_led_class(self) -> None:
        """A failed/denied hidraw open must not arm asus_rog_ally via sysfs.

        After resume InputPlumber hides hidraw4 (`MODE:=0000`). Writing
        brightness/multi_intensity as a fallback makes the kernel restore a
        static colour and dismisses the Aura effect.
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sysfs_hidraw = root / "hidraw"
            dev_dir = root / "dev"
            leds_dir = root / "leds" / "ally:rgb:joystick_rings"
            dev_dir.mkdir(parents=True)
            leds_dir.mkdir(parents=True)

            (leds_dir / "brightness").write_text("128\n")
            (leds_dir / "multi_index").write_text("rgb rgb rgb rgb\n")
            (leds_dir / "multi_intensity").write_text("0 0 0 0\n")

            h4 = sysfs_hidraw / "hidraw4" / "device"
            h4.mkdir(parents=True)
            (h4 / "uevent").write_text("HID_ID=0003:00000B05:00001B4C\nHID_NAME=Ally\n")
            (h4 / "report_descriptor").write_bytes(_make_vendor_descriptor(0xFF31, 0x0079))

            ctrl = AllyRgbController(
                transport=FailingTransport(),
                sysfs_hidraw_dir=str(sysfs_hidraw),
                dev_dir=str(dev_dir),
                sysfs_leds_dir=str(root / "leds"),
            )
            settings = normalize_settings({"mode": "solid", "brightness": 80})
            self.assertFalse(ctrl.apply(settings, force_reinit=True))
            self.assertIn("Permission denied", ctrl.last_error or "")
            self.assertEqual((leds_dir / "brightness").read_text().strip(), "128")
            self.assertEqual(
                (leds_dir / "multi_intensity").read_text().strip(), "0 0 0 0"
            )

    def test_cli_resume_stops_at_first_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sysfs_hidraw = root / "hidraw"
            dev_dir = root / "dev"
            dev_dir.mkdir(parents=True)

            h4 = sysfs_hidraw / "hidraw4" / "device"
            h4.mkdir(parents=True)
            (h4 / "uevent").write_text("HID_ID=0003:00000B05:00001B4C\nHID_NAME=Ally\n")
            (h4 / "report_descriptor").write_bytes(_make_vendor_descriptor(0xFF31, 0x0079))

            transport = MockTransport()
            ctrl = AllyRgbController(
                transport=transport,
                sysfs_hidraw_dir=str(sysfs_hidraw),
                dev_dir=str(dev_dir),
                sysfs_leds_dir=str(root / "leds"),
                power_supply_dir=str(root / "power_supply"),
            )
            settings = normalize_settings({"mode": "color_cycle", "brightness": 80})
            sleeps: list[float] = []

            with patch("ally_rgb.cli.time.sleep", side_effect=sleeps.append):
                result = _resume_and_report(ctrl, settings, delays=(0.5, 1.0, 2.0))

            self.assertTrue(result["ok"])
            # 0.5 s is the resume delay; 0.01 s entries come from the
            # controller's inter-frame pacing.
            self.assertEqual([delay for delay in sleeps if delay >= 0.1], [0.5])
            self.assertIn(RGB_INIT, [frame for _, frame in transport.feature_writes])

    def test_service_multistage_resume_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sysfs_hidraw = root / "hidraw"
            dev_dir = root / "dev"
            settings_dir = root / "settings"
            dev_dir.mkdir(parents=True)

            h3 = sysfs_hidraw / "hidraw3" / "device"
            h3.mkdir(parents=True)
            (h3 / "uevent").write_text("HID_ID=0003:00000B05:00001B4C\nHID_NAME=Ally\n")
            (h3 / "report_descriptor").write_bytes(_make_vendor_descriptor(0xFF31, 0x0080))

            h5 = sysfs_hidraw / "hidraw5" / "device"
            h5.mkdir(parents=True)
            (h5 / "uevent").write_text("HID_ID=0003:00000B05:00001B4C\nHID_NAME=Ally\n")
            (h5 / "report_descriptor").write_bytes(_make_vendor_descriptor(0x0059, 0x0001))

            transport = MockTransport()
            ctrl = AllyRgbController(
                transport=transport,
                sysfs_hidraw_dir=str(sysfs_hidraw),
                dev_dir=str(dev_dir),
                sysfs_leds_dir=str(root / "leds"),
            )
            svc = AllyRgbService(settings_dir=str(settings_dir), home=tmp, controller=ctrl)
            svc.settings = normalize_settings({"mode": "color_cycle", "brightness": 80})
            svc._running = True

            sleep_calls: list[float] = []

            async def fake_sleep(delay: float) -> None:
                sleep_calls.append(delay)

            async def run_test() -> None:
                with patch("ally_rgb.service.asyncio.sleep", side_effect=fake_sleep):
                    await svc._handle_resume("test-resume")

            asyncio.run(run_test())

            # Stop after two successful applies; later retries caused a
            # B4/B5 blink every 1-2 minutes after resume.
            self.assertEqual(sleep_calls, [0.5, 1.0])
            dyn_writes = [w for w in transport.writes if w[1] == DYNAMIC_LIGHTING_DISABLE]
            self.assertEqual(len(dyn_writes), 1)
            init_writes = [w for w in transport.feature_writes if w[1] == RGB_INIT]
            self.assertEqual(len(init_writes), 2)


if __name__ == "__main__":
    unittest.main()
