"""Decky Ally RGB — full RGB control for ASUS ROG Xbox Ally X & ROG Ally."""

import os
import sys

import decky

sys.path.append(os.path.join(os.path.dirname(__file__), "py_modules"))

from ally_rgb.service import AllyRgbService  # noqa: E402


class Plugin:
    service: AllyRgbService = None

    async def _main(self):
        decky.logger.info("Decky Ally RGB starting")
        self.service = AllyRgbService(
            settings_dir=decky.DECKY_PLUGIN_SETTINGS_DIR,
            home=decky.DECKY_USER_HOME or decky.HOME,
            logger=decky.logger,
        )
        await self.service.start()

    async def _unload(self):
        decky.logger.info("Decky Ally RGB unloading")
        if self.service is not None:
            await self.service.stop()

    async def _uninstall(self):
        decky.logger.info("Decky Ally RGB uninstalled")
        if self.service is not None:
            await self.service.stop()

    async def get_state(self) -> dict:
        return await self.service.get_state()

    async def update_settings(self, patch: dict) -> dict:
        return await self.service.update_settings(patch)

    async def reinit_hardware(self) -> dict:
        return await self.service.reinit_hardware()

    async def get_steam_language(self) -> dict:
        return await self.service.get_steam_language()
