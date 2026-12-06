"""Decky Ally RGB — full RGB control for ASUS ROG Xbox Ally X & ROG Ally."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import decky

sys.path.append(os.path.join(os.path.dirname(__file__), "py_modules"))

from ally_rgb.service import AllyRgbService  # noqa: E402

PLUGIN_DIR = Path(__file__).resolve().parent
DESKTOP_SCRIPT = PLUGIN_DIR / "install-kde.sh"
TARGET_USER = os.environ.get("DECKY_USER") or "deck"
TARGET_HOME = Path(
    os.environ.get("DECKY_USER_HOME")
    or getattr(decky, "DECKY_USER_HOME", None)
    or getattr(decky, "HOME", None)
    or f"/home/{TARGET_USER}"
)


def _run(cmd: list[str], timeout: int = 180, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    except Exception as exc:  # noqa: BLE001
        return subprocess.CompletedProcess(cmd, 1, "", str(exc))


def _kde_present() -> bool:
    """Whether Plasma is installed or running for the target user."""
    if Path("/usr/bin/plasmashell").exists() or Path("/usr/bin/startplasma-wayland").exists():
        return True
    return _run(["pgrep", "-u", TARGET_USER, "-x", "plasmashell"], timeout=5).returncode == 0


def _desktop_ready() -> bool:
    udev = Path("/etc/udev/rules.d/99-rog-ally-rgb.rules").is_file()
    cli = (TARGET_HOME / ".local/bin/ally-rgb").is_file()
    resume = (
        Path("/etc/systemd/system/ally-rgb-resume.service").is_file()
        and Path("/etc/systemd/system-sleep/90-ally-rgb").is_file()
    )
    if not (udev and cli and resume):
        return False
    if not _kde_present():
        # On a non-KDE system only the udev rule, CLI and resume wiring are expected.
        return True
    applet = (TARGET_HOME / ".local/share/plasma/plasmoids/org.deck.allyrgb").is_dir()
    return applet


def _desktop_env() -> dict[str, str]:
    env = dict(os.environ)
    env["SUDO_USER"] = TARGET_USER
    env["HOME"] = str(TARGET_HOME)
    return env


class Plugin:
    service: AllyRgbService = None
    _desktop_task: asyncio.Task | None = None

    async def _main(self):
        decky.logger.info("Decky Ally RGB starting")
        self.service = AllyRgbService(
            settings_dir=decky.DECKY_PLUGIN_SETTINGS_DIR,
            home=decky.DECKY_USER_HOME or decky.HOME,
            logger=decky.logger,
        )
        await self.service.start()
        if DESKTOP_SCRIPT.is_file() and not _desktop_ready():
            self._desktop_task = asyncio.create_task(
                self._install_desktop_integration(), name="ally_rgb_desktop_setup"
            )

    async def _install_desktop_integration(self) -> None:
        """Install the udev rule, CLI and — only on Plasma — the applet/service."""
        try:
            proc = await asyncio.create_subprocess_exec(
                "bash",
                str(DESKTOP_SCRIPT),
                "install",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=_desktop_env(),
            )
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=180)
            text = out.decode("utf-8", errors="replace").strip()
            if proc.returncode != 0:
                decky.logger.warning("Ally RGB desktop setup failed: %s", text[-2000:])
            else:
                decky.logger.info("Ally RGB desktop setup: %s", text[-1200:])
        except Exception as exc:  # noqa: BLE001
            decky.logger.warning("Ally RGB desktop setup failed: %s", exc)

    async def _unload(self):
        decky.logger.info("Decky Ally RGB unloading")
        if self._desktop_task and not self._desktop_task.done():
            self._desktop_task.cancel()
        if self.service is not None:
            await self.service.stop()

    async def _uninstall(self):
        decky.logger.info("Decky Ally RGB uninstalled")
        if self._desktop_task and not self._desktop_task.done():
            self._desktop_task.cancel()
        if self.service is not None:
            await self.service.stop()
        if DESKTOP_SCRIPT.is_file():
            try:
                await asyncio.to_thread(
                    _run, ["bash", str(DESKTOP_SCRIPT), "uninstall"], 120, _desktop_env()
                )
            except Exception as exc:  # noqa: BLE001
                decky.logger.warning("Ally RGB desktop cleanup failed: %s", exc)

    async def get_state(self) -> dict:
        return await self.service.get_state()

    async def update_settings(self, patch: dict) -> dict:
        return await self.service.update_settings(patch)

    async def reinit_hardware(self) -> dict:
        return await self.service.reinit_hardware()

    async def get_steam_language(self) -> dict:
        return await self.service.get_steam_language()
