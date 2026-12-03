# Changelog

## 0.1.4

- Send ASUS Aura reset/unstick (`0x5A 0xC0 0x00 0x01`) and Aura on (`0x5A 0xBC`) before `RGB_INIT` whenever initializing or resuming from sleep — verified on ROG Xbox Ally X (RC73XA) to wake LEDs after overnight suspend.
- Stop writing `sysfs` `brightness` / `multi_intensity` when HID `/dev/hidraw*` is active, as `asus_rog_ally` `sysfs` writes with `multi_intensity=0 0 0 0` extinguish the LEDs.

## 0.1.3

- Fix `busctl monitor` / `gdbus monitor` 4 KB pipe block-buffering by wrapping with `stdbuf -oL`, ensuring instant `PrepareForSleep(false)` wakeup events.
- Restore `sysfs` `brightness` when stuck at `0` after overnight suspend *before* sending HID mode frames, and stop writing `multi_intensity` after HID commands.
- Open `/dev/hidraw*` blocking (`os.O_RDWR`) with a 5 ms inter-frame delay so the ASUS MCU does not drop reports on resume.

## 0.1.2

- Multi-stage suspend/resume recovery (`+0.5s`, `+2.0s`, `+5.0s`) via non-blocking async task triggered by D-Bus `PrepareForSleep(false)` and clock-jump detection (`wall_delta - mono_delta > 2.5s`).
- Periodic 10s hardware drift verification (`needs_reinit`) detecting USB `/dev/hidraw*` re-enumeration and `sysfs` `brightness` / `sleep_animation` resets.
- Unit tests for drift detection and 3-stage resume recovery.

## 0.1.1

- Two-stage suspend/resume RGB recovery (+1.0s and +3.0s) so late `asus_rog_ally` / `InputPlumber` / `sysfs` resume resets do not leave rings stuck in static blue when `sleep_animation` or animated modes are enabled.
- Deduplicated D-Bus `PrepareForSleep` and clock-jump resume triggers.

## 0.1.0

- Initial release for ASUS ROG Xbox Ally X (`0B05:1B4C`, RC73XA) and ROG Ally family (`0B05:1ABE`, `0B05:1B4C`).
- Pure-stdlib HID descriptor parser (`0xFF31:0x0080` & `0x0059:0x0001`) + `/dev/hidraw*` and `sysfs` backend compatible with Decky Loader v3.3.1 frozen Python 3.14/3.15 (no `termios` or external packages).
- Hardware modes: Static, Breathing (dual color), Color Cycle, Rainbow (Left/Right), Strobing, 4-Zone Direct, Battery-reactive mode, and Off.
- Sleep & Power controls (`sleep_animation` sysfs + `config_rgb` boot/charging) and automatic suspend/resume HID re-initialization.
- Bilingual UI (Polish / English) following Steam client language with manual override.
