"""Async Decky service: settings, battery loop, and suspend/resume recovery."""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import time
from typing import Any

from .battery import battery_effect_for_state
from .controller import AllyRgbController
from .settings import SettingsStore, normalize_settings
from .steam import get_steam_language
from .sysfs import read_battery_info


class AllyRgbService:
    """High-level async service coordinating hardware, battery mode, and sleep recovery."""

    def __init__(
        self,
        settings_dir: str,
        home: str,
        logger: logging.Logger | None = None,
        controller: AllyRgbController | None = None,
    ) -> None:
        self.logger = logger or logging.getLogger("ally_rgb")
        self.home = home
        self.store = SettingsStore(settings_dir)
        self.controller = controller or AllyRgbController(logger=self.logger)
        self.settings: dict[str, Any] = self.store.load()

        self._lock = asyncio.Lock()
        self._running = False
        self._tasks: list[asyncio.Task[Any]] = []
        self._resume_task: asyncio.Task[Any] | None = None
        self._startup_task: asyncio.Task[Any] | None = None
        self._dbus_proc: asyncio.subprocess.Process | None = None
        self._last_battery_signature: tuple[str, tuple[int, int, int], tuple[int, int, int]] | None = None
        self._last_resume_mono: float = 0.0
        self._settings_mtime: float = 0.0

    def _settings_file_mtime(self) -> float:
        try:
            return os.path.getmtime(self.store.path)
        except OSError:
            return 0.0

    async def start(self) -> None:
        """Apply initial settings and start background monitors."""
        self._running = True
        async with self._lock:
            try:
                self.controller.discover(force=True)
                self.controller.apply(self.settings, force_reinit=True)
            except Exception as exc:  # never let an early boot race kill the plugin
                self.logger.warning("Initial RGB apply failed: %s", exc)
            self._settings_mtime = self._settings_file_mtime()

        self._startup_task = asyncio.create_task(
            self._startup_recovery(), name="ally_rgb_startup_recovery"
        )
        self._tasks = [
            asyncio.create_task(self._suspend_watch_loop(), name="ally_rgb_suspend_watch"),
            asyncio.create_task(self._verify_watch_loop(), name="ally_rgb_verify_watch"),
            asyncio.create_task(self._battery_watch_loop(), name="ally_rgb_battery_watch"),
            asyncio.create_task(self._dbus_sleep_listener(), name="ally_rgb_dbus_sleep"),
            asyncio.create_task(self._settings_watch_loop(), name="ally_rgb_settings_watch"),
        ]

    async def stop(self) -> None:
        """Stop background tasks and release HID file descriptors."""
        self._running = False
        if self._dbus_proc and self._dbus_proc.returncode is None:
            try:
                self._dbus_proc.terminate()
            except ProcessLookupError:
                pass
        for task in (self._resume_task, self._startup_task):
            if task and not task.done():
                task.cancel()
        pending = [t for t in (self._resume_task, self._startup_task) if t]
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self._resume_task = None
        self._startup_task = None
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        self.controller.reset_connection()

    async def get_state(self) -> dict[str, Any]:
        """Return full state snapshot for the frontend."""
        async with self._lock:
            hw = self.controller.discover(force=False)
            bat = read_battery_info(self.controller.power_supply_dir)
            return {
                "settings": dict(self.settings),
                "hardware": hw,
                "battery": {
                    "capacity": bat.capacity,
                    "status": bat.status,
                    "present": bat.present,
                },
            }

    async def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Merge `patch` into settings, persist, and apply to hardware."""
        async with self._lock:
            merged = dict(self.settings)
            if isinstance(patch, dict):
                merged.update(patch)
            self.settings = self.store.save(normalize_settings(merged))
            self._settings_mtime = self._settings_file_mtime()
            self._last_battery_signature = None
            ok = self.controller.apply(self.settings, force_reinit=False)
            hw = self.controller.discover(force=False)
            return {
                "ok": ok,
                "settings": dict(self.settings),
                "hardware": hw,
            }

    async def reinit_hardware(self) -> dict[str, Any]:
        """Force full HID re-discovery, dynamic lighting disable, and re-apply."""
        async with self._lock:
            self.controller.reset_connection()
            hw = self.controller.discover(force=True)
            ok = self.controller.apply(self.settings, force_reinit=True)
            return {"ok": ok, "hardware": hw}

    async def get_steam_language(self) -> dict[str, str]:
        return {"language": get_steam_language(self.home)}

    async def _trigger_resume(self, source: str) -> None:
        now = time.monotonic()
        if (now - self._last_resume_mono) < 3.0:
            return
        self._last_resume_mono = now

        if self._resume_task and not self._resume_task.done():
            self._resume_task.cancel()
        self._resume_task = asyncio.create_task(
            self._handle_resume(source), name="ally_rgb_resume_recovery"
        )

    async def _handle_resume(self, source: str) -> None:
        self.logger.info("System resume detected (%s); scheduling multi-stage RGB recovery", source)
        # After a long s2idle the ASUS MCU can take tens of seconds to accept
        # FEATURE reports again, and the kernel driver re-probes late. Use a
        # widening backoff instead of giving up after five seconds.
        successes = 0
        for index, delay in enumerate(
            (0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 60.0, 90.0, 120.0)
        ):
            await asyncio.sleep(delay)
            if not self._running:
                return
            async with self._lock:
                self.controller.reset_connection(
                    preserve_dynamic_lighting=index > 0
                )
                self.controller.discover(force=True)
                ok = self.controller.apply(
                    self.settings,
                    force_reinit=True,
                    preserve_dynamic_lighting=index > 0,
                )
                if ok:
                    successes += 1
                    # B4/B5 blinks the rings on every apply. Two successful
                    # applies are enough to cover the USB reset; do not keep
                    # blinking for five minutes when the MCU is already ready.
                    if successes >= 2:
                        return
                else:
                    successes = 0
                    self.logger.warning(
                        "RGB recovery attempt %d failed: %s",
                        index + 1,
                        self.controller.last_error,
                    )

    async def _startup_recovery(self) -> None:
        """Re-apply after boot once the MCU/Steam session is really ready.

        The Decky backend starts very early; the EC, `asus_rog_ally` and the
        Steam session can still reset the rings after the first apply. Keep
        re-asserting the saved profile for the first minute.
        """
        successes = 0
        for delay in (2.0, 5.0, 10.0, 20.0, 30.0, 45.0, 60.0, 90.0, 120.0):
            await asyncio.sleep(delay)
            if not self._running:
                return
            async with self._lock:
                self.controller.reset_connection(preserve_dynamic_lighting=True)
                self.controller.discover(force=True)
                ok = self.controller.apply(
                    self.settings,
                    force_reinit=True,
                    preserve_dynamic_lighting=True,
                )
                if ok:
                    successes += 1
                    if successes >= 2:
                        return
                else:
                    successes = 0
                    self.logger.warning(
                        "Startup RGB apply failed: %s",
                        self.controller.last_error,
                    )

    async def _settings_watch_loop(self) -> None:
        """Reload settings written by the KDE applet/CLI and apply them."""
        while self._running:
            await asyncio.sleep(2.0)
            if not self._running:
                break
            mtime = self._settings_file_mtime()
            if mtime == self._settings_mtime:
                continue
            async with self._lock:
                mtime = self._settings_file_mtime()
                if mtime == self._settings_mtime:
                    continue
                loaded = self.store.load()
                self._settings_mtime = mtime
                if loaded == self.settings:
                    continue
                self.logger.info("Settings changed externally; reloading RGB profile")
                self.settings = loaded
                self._last_battery_signature = None
                self.controller.apply(self.settings, force_reinit=False)

    async def _suspend_watch_loop(self) -> None:
        """Detect system resume via wall-clock vs monotonic drift."""
        last_wall = time.time()
        last_mono = time.monotonic()
        while self._running:
            await asyncio.sleep(1.0)
            now_wall = time.time()
            now_mono = time.monotonic()
            wall_delta = now_wall - last_wall
            mono_delta = now_mono - last_mono
            last_wall = now_wall
            last_mono = now_mono

            # `time.monotonic()` does not advance across s2idle, so a wall
            # clock jump much larger than the monotonic delta means resume.
            # Use a generous threshold so NTP steps do not trigger a re-init.
            if (wall_delta - mono_delta) > 10.0:
                await self._trigger_resume("clock-jump")

    async def _verify_watch_loop(self) -> None:
        """Re-init only when the USB hidraw node actually re-enumerated."""
        while self._running:
            await asyncio.sleep(10.0)
            if not self._running:
                break
            async with self._lock:
                reason = self.controller.needs_reinit(self.settings)
                if reason:
                    self.logger.info(
                        "USB HID re-enumeration detected (%s); re-applying active RGB profile",
                        reason,
                    )
                    self.controller.reset_connection()
                    self.controller.discover(force=True)
                    self.controller.apply(self.settings, force_reinit=True)

    async def _dbus_sleep_listener(self) -> None:
        """Listen for logind `PrepareForSleep(false)` via `busctl` or `gdbus` if available."""
        cmd: list[str] | None = None
        if shutil.which("busctl"):
            cmd = [
                "busctl",
                "--system",
                "monitor",
                "--match",
                "type='signal',interface='org.freedesktop.login1.Manager',member='PrepareForSleep'",
            ]
        elif shutil.which("gdbus"):
            cmd = [
                "gdbus",
                "monitor",
                "--system",
                "--dest",
                "org.freedesktop.login1",
                "--object-path",
                "/org/freedesktop/login1",
            ]

        if not cmd:
            return

        # Wrap with `stdbuf -oL` so glibc stdio does not block-buffer `busctl`
        # or `gdbus` stdout into 4 KB chunks when piped.
        if shutil.which("stdbuf"):
            cmd = ["stdbuf", "-oL", *cmd]

        while self._running:
            try:
                self._dbus_proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                assert self._dbus_proc.stdout is not None
                saw_prepare = False
                while self._running:
                    line_bytes = await self._dbus_proc.stdout.readline()
                    if not line_bytes:
                        break
                    line = line_bytes.decode("utf-8", errors="replace").strip()
                    lower = line.lower()
                    if "prepareforsleep" in lower:
                        saw_prepare = True
                        if "boolean false" in lower or lower.endswith("false,)"):
                            await self._trigger_resume("dbus-PrepareForSleep")
                            saw_prepare = False
                    elif saw_prepare:
                        if "boolean false" in lower or lower == "false":
                            await self._trigger_resume("dbus-PrepareForSleep")
                            saw_prepare = False
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.logger.debug("D-Bus sleep monitor exited: %s", exc)
            await asyncio.sleep(5.0)

    async def _battery_watch_loop(self) -> None:
        """Update LEDs periodically when `mode == 'battery'` is active."""
        while self._running:
            await asyncio.sleep(15.0)
            if not self._running:
                break
            async with self._lock:
                if (
                    not self.settings.get("enabled", True)
                    or self.settings.get("mode") != "battery"
                ):
                    self._last_battery_signature = None
                    continue

                bat = read_battery_info(self.controller.power_supply_dir)
                sig = battery_effect_for_state(
                    bat.capacity,
                    bat.status,
                    charging_pulse=bool(self.settings.get("battery_charging_pulse", True)),
                )
                if sig != self._last_battery_signature:
                    self._last_battery_signature = sig
                    self.controller.apply(self.settings, force_reinit=False)
