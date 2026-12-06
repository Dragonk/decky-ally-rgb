"""ASUS ROG Ally / Xbox Ally X (0B05:1B4C & 0B05:1ABE) HID RGB protocol."""

from __future__ import annotations

from typing import Iterable

REPORT_SIZE = 64

# The Ally exposes two vendor feature-report pages on the same interface:
# * 0x5D is the LED/effect page (collection 0xFF31:0x0079). The kernel driver
#   and asusctl use it for brightness (0xBA) and Aura effects (0xB3/0xB4/0xB5).
# * 0x5A is the gamepad/xpad page (collection 0xFF31:0x0080). The kernel uses
#   it for set_leds (0xD1 0x08), LED power states (0xD1 0x09) and MCU init.
# The previous code sent every command to 0x5A as an OUTPUT report, but 0x5A
# has no OUTPUT report in the descriptor, so the MCU silently ignored them.
REPORT_ID_LED = 0x5D
REPORT_ID_XPAD = 0x5A
FEATURE_KBD_DRIVER = REPORT_ID_LED

ZONES = ("left_left", "left_right", "right_left", "right_right")

ZONE_CODES: dict[str, int] = {
    "all": 0x00,
    "left_left": 0x01,
    "left_right": 0x02,
    "right_left": 0x03,
    "right_right": 0x04,
}

MODE_CODES: dict[str, int] = {
    "solid": 0x00,
    "breathing": 0x01,
    "color_cycle": 0x02,
    "rainbow": 0x03,
    "strobing": 0x0A,
}

SPEED_CODES: dict[str, int] = {
    "low": 0xE1,
    "medium": 0xEB,
    "high": 0xF5,
}

DIRECTION_CODES: dict[str, int] = {
    "right": 0x00,
    "left": 0x01,
}


def pad_report(data: Iterable[int], size: int = REPORT_SIZE) -> bytes:
    """Pad a HID command payload with trailing zeroes to `size` bytes."""
    raw = bytes(b & 0xFF for b in data)
    if len(raw) >= size:
        return raw[:size]
    return raw + bytes(size - len(raw))


def clamp_byte(value: int) -> int:
    return max(0, min(255, int(value)))


def clamp_percent(value: int) -> int:
    return max(0, min(100, int(value)))


def scale_rgb(r: int, g: int, b: int, brightness_pct: int) -> tuple[int, int, int]:
    """Scale RGB channels by percentage (0-100) for smooth dimming."""
    pct = clamp_percent(brightness_pct)
    if pct == 0:
        return (0, 0, 0)
    if pct == 100:
        return (clamp_byte(r), clamp_byte(g), clamp_byte(b))
    factor = pct / 100.0
    return (
        clamp_byte(round(clamp_byte(r) * factor)),
        clamp_byte(round(clamp_byte(g) * factor)),
        clamp_byte(round(clamp_byte(b) * factor)),
    )


def percent_to_hid_level(brightness_pct: int) -> int:
    """Map 0-100% brightness to ASUS HID brightness levels (0..3)."""
    pct = clamp_percent(brightness_pct)
    if pct <= 0:
        return 0
    if pct <= 33:
        return 1
    if pct <= 66:
        return 2
    return 3


# Static protocol frames
RGB_INIT: bytes = pad_report(
    [
        REPORT_ID_XPAD,
        0x41, 0x53, 0x55, 0x53, 0x20,  # "ASUS "
        0x54, 0x65, 0x63, 0x68, 0x2E,  # "Tech."
        0x49, 0x6E, 0x63, 0x2E,        # "Inc."
    ]
)

# OpenRGB's LED-page initialization. asus_rog_ally switches the MCU to
# software/static mode on suspend (and restores it on reset_resume); 0xB9 plus
# the LED-page identity string puts the 0x5D page back into Aura mode so the
# following effect frames are accepted. Without this the rings can stay at the
# kernel's static colour (e.g. blue) after resume.
LED_ENABLE: bytes = pad_report([REPORT_ID_LED, 0xB9])
LED_INIT: bytes = pad_report(
    [
        REPORT_ID_LED,
        0x41, 0x53, 0x55, 0x53, 0x20,  # "ASUS "
        0x54, 0x65, 0x63, 0x68, 0x2E,  # "Tech."
        0x49, 0x6E, 0x63, 0x2E,        # "Inc."
    ]
)

# Effect staging (0xB3) and brightness (0xBA) live on the LED page 0x5D, but
# SET (0xB5) and APPLY (0xB4) live on the xpad page 0x5A. This is the exact
# sequence used by both hid-asus-ally and OpenRGB (EC_MODE_LED_SET/APPLY);
# 0x5D 0xB5/0xB4 are ignored by the MCU on RC73XA.
RGB_APPLY: bytes = pad_report([REPORT_ID_XPAD, 0xB4])
RGB_SET: bytes = pad_report([REPORT_ID_XPAD, 0xB5])

# Sent to the 0x0059:0x0001 HID collection on Ally X / Xbox Ally X to stop
# Windows Dynamic Lighting firmware takeover.
DYNAMIC_LIGHTING_DISABLE: bytes = bytes([0x06, 0x01])


def build_config_rgb(boot: bool = False, charging: bool = False) -> bytes:
    """Build `[0x5A, 0xD1, 0x09, 0x01, val]` to enable RGB hardware states.

    This is the xpad LED-power command used by the `asus_rog_ally` driver.
    """
    val = 0x02  # Always enabled while awake
    if boot:
        val += 0x09  # Boot / shutdown
    if charging:
        val += 0x04  # Charging while asleep
    return pad_report([REPORT_ID_XPAD, 0xD1, 0x09, 0x01, val])


def build_xpad_set_leds(zones: list[tuple[int, int, int]]) -> bytes:
    """Build the kernel `set_leds` command for four independent zones.

    `[0x5A, 0xD1, 0x08, 0x0C, R0, G0, B0, ... R3, G3, B3]` is the exact
    frame `ally_rgb_do_work()` in `hid-asus-ally` sends, so it provides a
    dependable static fallback even when an Aura effect is unsupported.
    """
    padded = list(zones[:4]) + [(0, 0, 0)] * max(0, 4 - len(zones))
    data: list[int] = [REPORT_ID_XPAD, 0xD1, 0x08, 0x0C]
    for r, g, b in padded:
        data.extend([clamp_byte(r), clamp_byte(g), clamp_byte(b)])
    return pad_report(data)


def build_brightness(level: int) -> bytes:
    """Build `[0x5A, 0xBA, 0xC5, 0xC4, level]` where `level` is 0..3."""
    clamped = max(0, min(3, int(level)))
    return pad_report([REPORT_ID_XPAD, 0xBA, 0xC5, 0xC4, clamped])


def build_mode_command(
    zone: str,
    mode: str,
    r: int,
    g: int,
    b: int,
    r2: int = 0,
    g2: int = 0,
    b2: int = 0,
    speed: str = "medium",
    direction: str = "right",
) -> bytes:
    """Build a 64-byte `[0x5A, 0xB3, ...]` RGB mode/color frame."""
    c_zone = ZONE_CODES.get(zone, 0x00)
    c_mode = MODE_CODES.get(mode, 0x00)
    c_speed = 0x00 if mode == "solid" else SPEED_CODES.get(speed, 0xEB)
    c_direction = DIRECTION_CODES.get(direction, 0x00) if mode == "rainbow" else 0x00

    if mode == "rainbow":
        red = green = blue = 0
        o_red = o_green = o_blue = 0
    elif mode == "breathing":
        red, green, blue = clamp_byte(r), clamp_byte(g), clamp_byte(b)
        o_red, o_green, o_blue = clamp_byte(r2), clamp_byte(g2), clamp_byte(b2)
    else:
        red, green, blue = clamp_byte(r), clamp_byte(g), clamp_byte(b)
        o_red = o_green = o_blue = 0

    return pad_report(
        [
            REPORT_ID_XPAD,
            0xB3,
            c_zone,
            c_mode,
            red,
            green,
            blue,
            c_speed,
            c_direction,
            0x00,
            o_red,
            o_green,
            o_blue,
        ]
    )


def build_sequence_for_state(
    mode: str,
    brightness_pct: int,
    color: tuple[int, int, int],
    color2: tuple[int, int, int],
    zones: list[tuple[int, int, int]],
    speed: str = "medium",
    direction: str = "right",
    include_init: bool = True,
) -> list[bytes]:
    """Build the ordered list of HID frames to apply a full RGB state."""
    pct = clamp_percent(brightness_pct)
    cmds: list[bytes] = []

    if include_init:
        # Only send these handshakes on a real re-initialization (plugin
        # start, resume, USB re-enumeration). Sending them on every mode
        # change makes the MCU reset its Aura effect and briefly flash the
        # factory colour. LED_ENABLE/LED_INIT are required after the kernel
        # driver's static-mode restore on reset_resume; otherwise effect
        # frames on 0x5D are ignored and the rings stay at the static colour.
        cmds.append(LED_ENABLE)
        cmds.append(LED_INIT)
        cmds.append(RGB_INIT)

    if mode == "disabled" or pct == 0:
        cmds.append(build_brightness(0))
        cmds.append(build_mode_command("all", "solid", 0, 0, 0))
        cmds.extend([RGB_SET, RGB_APPLY])
        return cmds

    if mode in ("rainbow", "color_cycle"):
        # Hardware-generated colors: use discrete HID brightness levels (1..3).
        cmds.append(build_brightness(percent_to_hid_level(pct)))
        cmds.append(
            build_mode_command(
                "all",
                mode,
                0,
                0,
                0,
                speed=speed,
                direction=direction,
            )
        )
    elif mode == "zones":
        cmds.append(build_brightness(3))
        padded_zones = list(zones[:4]) + [(0, 0, 0)] * max(0, 4 - len(zones))
        scaled = [scale_rgb(zr, zg, zb, pct) for zr, zg, zb in padded_zones]
        for zone_name, (sr, sg, sb) in zip(ZONES, scaled):
            cmds.append(build_mode_command(zone_name, "solid", sr, sg, sb))
    else:
        # solid, breathing, strobing
        cmds.append(build_brightness(3))
        sr, sg, sb = scale_rgb(color[0], color[1], color[2], pct)
        sr2, sg2, sb2 = scale_rgb(color2[0], color2[1], color2[2], pct)
        cmds.append(
            build_mode_command(
                "all",
                mode,
                sr,
                sg,
                sb,
                r2=sr2,
                g2=sg2,
                b2=sb2,
                speed=speed,
                direction=direction,
            )
        )

    cmds.extend([RGB_SET, RGB_APPLY])
    return cmds
