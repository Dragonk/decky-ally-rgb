export type RgbMode =
  | "disabled"
  | "solid"
  | "breathing"
  | "color_cycle"
  | "rainbow"
  | "strobing"
  | "zones"
  | "battery";

export type Speed = "low" | "medium" | "high";
export type Direction = "left" | "right";
export type LanguagePref = "auto" | "pl" | "en";

export type RgbColor = [number, number, number];

export interface RgbSettings {
  enabled: boolean;
  mode: RgbMode;
  brightness: number;
  speed: Speed;
  direction: Direction;
  color: RgbColor;
  color2: RgbColor;
  zones: [RgbColor, RgbColor, RgbColor, RgbColor];
  boot_animation: boolean;
  charging_animation: boolean;
  sleep_animation: boolean;
  battery_charging_pulse: boolean;
  language: LanguagePref;
}

export interface HardwareStatus {
  hid_ready: boolean;
  hid_path: string | null;
  hid_name: string | null;
  vid: string | null;
  pid: string | null;
  dynlight_path: string | null;
  sysfs_ready: boolean;
  sysfs_path: string | null;
}

export interface BatteryStatus {
  capacity: number;
  status: string;
  present: boolean;
}

export interface PluginState {
  settings: RgbSettings;
  hardware: HardwareStatus;
  battery: BatteryStatus;
}

export interface UpdateResult {
  ok: boolean;
  settings: RgbSettings;
  hardware: HardwareStatus;
}
