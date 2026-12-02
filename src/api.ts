import { callable } from "@decky/api";
import type { HardwareStatus, PluginState, RgbSettings, UpdateResult } from "./types";

export const getState = callable<[], PluginState>("get_state");

export const updateSettings = callable<[patch: Partial<RgbSettings>], UpdateResult>(
  "update_settings"
);

export const reinitHardware = callable<[], { ok: boolean; hardware: HardwareStatus }>(
  "reinit_hardware"
);

export const getSteamLanguage = callable<[], { language: string }>("get_steam_language");
