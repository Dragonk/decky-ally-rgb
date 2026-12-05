"""Low-level HID and sysfs controller for ASUS ROG Ally RGB rings."""

from __future__ import annotations

import errno
import fcntl
import logging
import os
import threading
import time
from typing import Any, Protocol

from .battery import battery_effect_for_state
from .hid_descriptor import HidrawDeviceInfo, find_ally_hid_paths
from .protocol import (
    DYNAMIC_LIGHTING_DISABLE,
    build_config_rgb,
    build_sequence_for_state,
)
from .sysfs import (
    find_ally_led_sysfs_dir,
    read_battery_info,
    read_sleep_animation,
    read_sysfs_brightness,
    read_sysfs_multi_intensity_raw,
    write_sleep_animation,
    write_sysfs_brightness,
    write_sysfs_zones,
)

_IOC_WRITE = 1
_IOC_READ = 2


def _hid_iocsfeature(length: int) -> int:
    """Return the Linux `HIDIOCSFEATURE(len)` ioctl request number."""
    return (
        (_IOC_READ | _IOC_WRITE) << 30
        | (length << 16)
        | (ord("H") << 8)
        | 0x06
    )


class HidTransport(Protocol):
    """Abstract HID transport for testing and `/dev/hidraw*` I/O."""

    def write(self, path: str, data: bytes) -> None: ...
    def write_feature(self, path: str, data: bytes) -> None: ...
    def close(self) -> None: ...


class LinuxHidrawTransport:
    """Pure-stdlib `/dev/hidraw*` writer.

    RGB traffic must use FEATURE reports: the 0x5A/0x5D control reports in the
    Ally descriptor have no usable interrupt-OUT endpoint, and the MCU ignores
    `write()` on them after resume. `write()` is kept for the Dynamic Lighting
    collection, whose 0x06 report is an OUTPUT report.
    """

    def __init__(self) -> None:
        self._fds: dict[str, int] = {}

    def _open(self, path: str) -> int:
        fd = self._fds.get(path)
        if fd is not None:
            return fd
        fd = os.open(path, os.O_RDWR)
        self._fds[path] = fd
        return fd

    def write(self, path: str, data: bytes) -> None:
        fd = self._open(path)
        try:
            written = os.write(fd, data)
            if written != len(data):
                raise OSError(f"Short HID write to {path}: {written}/{len(data)}")
        except OSError:
            self.close_path(path)
            raise

    def write_feature(self, path: str, data: bytes) -> None:
        """Send a numbered FEATURE report through `HIDIOCSFEATURE`.

        Falls back to an interrupt-OUT write for descriptors that expose the
        report only as OUTPUT (older keyboards, some Legacy HID stacks).
        """
        fd = self._open(path)
        buf = bytearray(data)
        try:
            fcntl.ioctl(fd, _hid_iocsfeature(len(buf)), buf, True)
            return
        except OSError as exc:
            if exc.errno not in (errno.ENOTTY, errno.EINVAL, errno.EPIPE):
                self.close_path(path)
                raise
            try:
                written = os.write(fd, data)
            except OSError:
                self.close_path(path)
                raise
            if written != len(data):
                self.close_path(path)
                raise OSError(
                    f"Short HID write to {path}: {written}/{len(data)}"
                )

    def close_path(self, path: str) -> None:
        fd = self._fds.pop(path, None)
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass

    def close(self) -> None:
        for path in list(self._fds.keys()):
            self.close_path(path)


class AllyRgbController:
    """Coordinates HID `0xFF31:0x0079` (LED page 0x5D), dynamic lighting, and `sysfs`."""

    def __init__(
        self,
        logger: logging.Logger | None = None,
        transport: HidTransport | None = None,
        sysfs_hidraw_dir: str = "/sys/class/hidraw",
        dev_dir: str = "/dev",
        sysfs_leds_dir: str = "/sys/class/leds",
        power_supply_dir: str = "/sys/class/power_supply",
    ) -> None:
        self.logger = logger or logging.getLogger("ally_rgb")
        self.transport: HidTransport = transport or LinuxHidrawTransport()
        self.sysfs_hidraw_dir = sysfs_hidraw_dir
        self.dev_dir = dev_dir
        self.sysfs_leds_dir = sysfs_leds_dir
        self.power_supply_dir = power_supply_dir

        self._lock = threading.Lock()
        self._rgb_dev: HidrawDeviceInfo | None = None
        self._dynlight_dev: HidrawDeviceInfo | None = None
        self._sysfs_led_dir: str | None = None

        self._dynamic_lighting_disabled = False
        self._last_config_rgb: tuple[bool, bool] | None = None
        self._last_sleep_anim: bool | None = None
        self._last_mode: str | None = None
        self._expected_sysfs_brightness: int | None = None
        self._expected_sysfs_multi: str | None = None
        self._last_apply_ok: bool | None = None

    def _write_feature(self, path: str, data: bytes) -> None:
        """Write an RGB frame as a FEATURE report (with test-double fallback)."""
        writer = getattr(self.transport, "write_feature", None)
        if writer is not None:
            writer(path, data)
        else:
            self.transport.write(path, data)

    def discover(self, force: bool = False) -> dict[str, Any]:
        """Discover HID nodes and sysfs LED path."""
        with self._lock:
            if force or self._rgb_dev is None:
                self._rgb_dev, self._dynlight_dev = find_ally_hid_paths(
                    sysfs_hidraw_dir=self.sysfs_hidraw_dir,
                    dev_dir=self.dev_dir,
                )
            if force or self._sysfs_led_dir is None:
                self._sysfs_led_dir = find_ally_led_sysfs_dir(self.sysfs_leds_dir)

            return {
                "hid_ready": self._rgb_dev is not None,
                "hid_path": self._rgb_dev.path if self._rgb_dev else None,
                "hid_name": self._rgb_dev.name if self._rgb_dev else None,
                "vid": f"0x{self._rgb_dev.vid:04X}" if self._rgb_dev else None,
                "pid": f"0x{self._rgb_dev.pid:04X}" if self._rgb_dev else None,
                "dynlight_path": self._dynlight_dev.path if self._dynlight_dev else None,
                "sysfs_ready": self._sysfs_led_dir is not None,
                "sysfs_path": self._sysfs_led_dir,
            }

    def reset_connection(self) -> None:
        """Close cached HID descriptors and force full re-initialization."""
        with self._lock:
            self.transport.close()
            self._rgb_dev = None
            self._dynlight_dev = None
            self._dynamic_lighting_disabled = False
            self._last_config_rgb = None
            self._last_mode = None
            self._last_sleep_anim = None

    def needs_reinit(self, settings: dict[str, Any]) -> str | None:
        """Check if USB hidraw nodes changed or sysfs state drifted from `settings`."""
        with self._lock:
            rgb_dev, _ = find_ally_hid_paths(
                sysfs_hidraw_dir=self.sysfs_hidraw_dir,
                dev_dir=self.dev_dir,
            )
            if self._rgb_dev is None and rgb_dev is not None:
                return "hid-reappeared"
            if (
                self._rgb_dev is not None
                and rgb_dev is not None
                and (
                    rgb_dev.path != self._rgb_dev.path
                    or rgb_dev.sysfs_name != self._rgb_dev.sysfs_name
                )
            ):
                return "hidraw-changed"

            if self._sysfs_led_dir is None:
                self._sysfs_led_dir = find_ally_led_sysfs_dir(self.sysfs_leds_dir)

            if self._sysfs_led_dir:
                expected_sleep = bool(settings.get("sleep_animation", False))
                actual_sleep = read_sleep_animation(self._sysfs_led_dir)
                if actual_sleep is not None and actual_sleep != expected_sleep:
                    return "sysfs-sleep-anim-drift"

                if self._expected_sysfs_brightness is not None:
                    actual_brightness = read_sysfs_brightness(self._sysfs_led_dir)
                    if (
                        actual_brightness is not None
                        and actual_brightness != self._expected_sysfs_brightness
                    ):
                        return "sysfs-brightness-drift"

                if self._expected_sysfs_multi is not None:
                    actual_multi = read_sysfs_multi_intensity_raw(self._sysfs_led_dir)
                    if (
                        actual_multi is not None
                        and actual_multi != self._expected_sysfs_multi
                    ):
                        return "sysfs-intensity-drift"

            return None

    def _disable_dynamic_lighting_locked(self) -> bool:
        if self._dynamic_lighting_disabled:
            return True
        if self._dynlight_dev is None:
            return False
        try:
            self.transport.write(self._dynlight_dev.path, DYNAMIC_LIGHTING_DISABLE)
            self._dynamic_lighting_disabled = True
            self.logger.info(
                "Disabled Windows Dynamic Lighting on %s", self._dynlight_dev.path
            )
            return True
        except OSError as exc:
            self.logger.warning(
                "Failed to disable Dynamic Lighting on %s: %s",
                self._dynlight_dev.path,
                exc,
            )
            return False

    def _resolve_effective_mode(
        self, settings: dict[str, Any]
    ) -> tuple[str, tuple[int, int, int], tuple[int, int, int]]:
        if not settings.get("enabled", True) or settings.get("mode") == "disabled":
            return ("disabled", (0, 0, 0), (0, 0, 0))

        mode = settings.get("mode", "solid")
        if mode == "battery":
            bat = read_battery_info(self.power_supply_dir)
            hw_mode, c1, c2 = battery_effect_for_state(
                bat.capacity,
                bat.status,
                charging_pulse=bool(settings.get("battery_charging_pulse", True)),
            )
            return (hw_mode, c1, c2)

        c1 = tuple(settings.get("color", [0, 174, 255]))
        c2 = tuple(settings.get("color2", [255, 0, 128]))
        return (mode, (c1[0], c1[1], c1[2]), (c2[0], c2[1], c2[2]))

    def _restore_colors(
        self,
        hw_mode: str,
        color1: tuple[int, int, int],
        zones: list[tuple[int, int, int]],
        brightness: int,
    ) -> tuple[list[tuple[int, int, int]], int]:
        """Return a representative static colour for kernel suspend/resume.

        `led_rgb_data.initialized` in `asus_rog_ally` is only set when
        userspace writes the LED class. Arming it with the user's own colour
        and brightness makes the driver restore something usable after resume
        even before the plugin gets a chance to re-apply its animation.
        """
        if hw_mode == "disabled":
            return [(0, 0, 0)] * 4, 0
        pct = max(0, min(100, int(brightness)))
        if hw_mode == "zones" and len(zones) == 4:
            return list(zones), pct
        return [color1] * 4, pct

    def _arm_sysfs_restore_locked(
        self,
        hw_mode: str,
        color1: tuple[int, int, int],
        zones: list[tuple[int, int, int]],
        brightness: int,
    ) -> None:
        if not self._sysfs_led_dir:
            return
        colors, pct = self._restore_colors(hw_mode, color1, zones, brightness)
        if write_sysfs_brightness(self._sysfs_led_dir, pct):
            self._expected_sysfs_brightness = read_sysfs_brightness(
                self._sysfs_led_dir
            )
        if write_sysfs_zones(self._sysfs_led_dir, colors):
            self._expected_sysfs_multi = read_sysfs_multi_intensity_raw(
                self._sysfs_led_dir
            )
            # The driver applies this through a workqueue. Give it time to
            # finish before staging an Aura effect, or it would overwrite it.
            if hw_mode != "disabled":
                time.sleep(0.15)

    def _apply_sysfs_only_locked(
        self,
        hw_mode: str,
        color1: tuple[int, int, int],
        zones: list[tuple[int, int, int]],
        brightness: int,
    ) -> bool:
        if not self._sysfs_led_dir:
            return False
        if hw_mode == "disabled":
            colors, pct = [(0, 0, 0)] * 4, 0
        elif hw_mode == "zones" and len(zones) == 4:
            colors, pct = list(zones), max(0, min(100, brightness))
        else:
            colors, pct = [color1] * 4, max(0, min(100, brightness))

        ok_brightness = write_sysfs_brightness(self._sysfs_led_dir, pct)
        ok_zones = write_sysfs_zones(self._sysfs_led_dir, colors)
        if ok_brightness:
            self._expected_sysfs_brightness = read_sysfs_brightness(
                self._sysfs_led_dir
            )
        if ok_zones:
            self._expected_sysfs_multi = read_sysfs_multi_intensity_raw(
                self._sysfs_led_dir
            )
        return ok_brightness and ok_zones

    def apply(self, settings: dict[str, Any], force_reinit: bool = False) -> bool:
        """Apply settings to HID hardware (and sysfs where supported)."""
        with self._lock:
            if force_reinit:
                self.transport.close()
                self._rgb_dev = None
                self._dynlight_dev = None
                self._dynamic_lighting_disabled = False
                self._last_config_rgb = None
                self._last_mode = None

            if self._rgb_dev is None:
                self._rgb_dev, self._dynlight_dev = find_ally_hid_paths(
                    sysfs_hidraw_dir=self.sysfs_hidraw_dir,
                    dev_dir=self.dev_dir,
                )
            if self._sysfs_led_dir is None:
                self._sysfs_led_dir = find_ally_led_sysfs_dir(self.sysfs_leds_dir)

            # Update sysfs sleep_animation if changed
            sleep_anim = bool(settings.get("sleep_animation", False))
            if self._sysfs_led_dir and self._last_sleep_anim != sleep_anim:
                if write_sleep_animation(self._sysfs_led_dir, sleep_anim):
                    self._last_sleep_anim = sleep_anim

            hw_mode, color1, color2 = self._resolve_effective_mode(settings)
            brightness = int(settings.get("brightness", 80))
            speed = str(settings.get("speed", "medium"))
            direction = str(settings.get("direction", "right"))
            raw_zones = settings.get("zones", [])
            zones = [(int(z[0]), int(z[1]), int(z[2])) for z in raw_zones[:4]]

            if self._rgb_dev is None:
                ok = self._apply_sysfs_only_locked(
                    hw_mode, color1, zones, brightness
                )
                self._last_apply_ok = ok
                return ok

            # Ensure Windows Dynamic Lighting is disabled first
            self._disable_dynamic_lighting_locked()

            # Arm the kernel LED state before sending HID frames, so
            # `asus_rog_ally` can restore a visible colour on its own.
            self._arm_sysfs_restore_locked(hw_mode, color1, zones, brightness)

            # Ensure config_rgb (awake + optional boot/charging) is active
            boot = bool(settings.get("boot_animation", False))
            charging = bool(settings.get("charging_animation", False)) or bool(
                settings.get("sleep_animation", False)
            )
            cfg_key = (boot, charging)
            need_init = force_reinit or (self._last_mode != hw_mode)

            try:
                if self._last_config_rgb != cfg_key:
                    self._write_feature(
                        self._rgb_dev.path,
                        build_config_rgb(boot=boot, charging=charging),
                    )
                    self._last_config_rgb = cfg_key
                    need_init = True
                    time.sleep(0.01)

                frames = build_sequence_for_state(
                    mode=hw_mode,
                    brightness_pct=brightness,
                    color=color1,
                    color2=color2,
                    zones=zones,
                    speed=speed,
                    direction=direction,
                    include_init=need_init,
                )
                for frame in frames:
                    self._write_feature(self._rgb_dev.path, frame)
                    time.sleep(0.01)

                # Re-assert LED power after the init sequence in case the MCU
                # reset clears the awake bit while handling Aura reset/init.
                if need_init:
                    self._write_feature(
                        self._rgb_dev.path,
                        build_config_rgb(boot=boot, charging=charging),
                    )

                self._last_mode = hw_mode
                self._last_apply_ok = True
                return True
            except OSError as exc:
                self.logger.warning(
                    "HID FEATURE write error on %s, trying sysfs fallback: %s",
                    self._rgb_dev.path,
                    exc,
                )
                self.transport.close()
                self._rgb_dev = None
                self._dynlight_dev = None
                self._dynamic_lighting_disabled = False
                self._last_config_rgb = None
                self._last_mode = None
                ok = self._apply_sysfs_only_locked(
                    hw_mode, color1, zones, brightness
                )
                self._last_apply_ok = ok
                return ok
