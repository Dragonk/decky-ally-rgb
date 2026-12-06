# Changelog

## 0.1.32

- **Stop the repeated post-boot/post-resume blinks.** Every effect apply ends
  with `SET 0xB5` / `APPLY 0xB4`, and the MCU visibly blinks when those are
  sent. The startup and resume recovery loops used to re-apply 9-10 times
  (up to five minutes after wake), so the rings blinked every 1-2 minutes.
  They now stop after **two successful applies**, which still covers the USB
  reset but leaves only the initial blinks.
- Failures still use the full widening backoff, so a slow MCU after deep sleep
  is still handled.
- No protocol/settings changes.

## 0.1.31

- **Use the OpenRGB/kernel report layout for Aura effects.** Brightness
  (`0xBA`), effect staging (`0xB3`), `SET` (`0xB5`) and `APPLY` (`0xB4`) are
  now all sent on the xpad page `0x5A`, exactly like `hid-asus-ally` and
  OpenRGB. The previous code sent brightness/effects on `0x5D` and
  `SET`/`APPLY` on `0x5D`; on RC73XA the MCU can ignore those, leaving the
  rings at the last static colour (observed as solid blue).
- Only `LED_ENABLE`/`LED_INIT` (`0x5D 0xB9` and the `0x5D` identity string)
  stay on `0x5D`.
- No settings changes; install and restart the plugin (or run
  `ally-rgb resume`) to re-send the profile with the corrected frames.

## 0.1.30

- **Fix the static blue/other static colour after resume.** `asus_rog_ally`
  keeps a cached static colour and restores it on `reset_resume` when
  `led_rgb_data.initialized` is set. The old CLI wrote sysfs before the
  permission fix, which armed that cache. The plugin now sends OpenRGB's
  LED-page initialization (`0x5D 0xB9` + the `0x5D` "ASUS Tech.Inc." string)
  before the effect on every real re-init, so the MCU leaves static/software
  mode and accepts the Aura frames again.
- Reboot once after installing this version if the rings are currently stuck
  on a static colour. A reboot starts `led_rgb_data.initialized` as false and
  clears the driver's in-memory blue/static colour; the plugin then uses only
  HID and never re-arms it.
- The sysfs `multi_intensity` value is a packed 24-bit colour in the 4-token
  layout; e.g. `79 79 79 79` is `0x00004F` = blue at 31% brightness.

## 0.1.29

- **A clean Decky install now configures Desktop Mode by itself.** On first
  start the plugin installs the udev rule, the `ally-rgb` CLI and — only when
  Plasma is actually present — the KDE applet and tray registration. Running
  `install-kde.sh` separately is no longer needed.
- **No KDE assets on other desktops.** `install-kde.sh` detects Plasma first;
  on GNOME, headless or other environments it installs only the udev rule, the
  CLI and the resume unit, and skips the applet, tray registration and Plasma
  restart.
- The system resume unit and sleep hook from 0.1.28 are installed by the plugin
  as well.
- Uninstalling the Decky plugin removes the desktop integration it installed.
- `install-kde.sh` falls back to `sudo -u` when `runuser` is unavailable.

## 0.1.28

- **Fix the resume unit not being triggered.** A user manager has no
  `suspend.target`, `hibernate.target`, `hybrid-sleep.target` or
  `suspend-then-hibernate.target`; enabling a unit with `WantedBy=` those
  targets only produced "added as a dependency to a non-existent unit"
  warnings. Resume is now handled by a **system** unit
  (`/etc/systemd/system/ally-rgb-resume.service`), started with
  `systemctl start --no-block` from the root
  `/etc/systemd/system-sleep/90-ally-rgb` hook after `post` resume. The unit
  runs the CLI as the desktop user via `runuser`, so it works even while the
  user manager/session is still frozen.
- `install-kde.sh` installs the sleep hook and system unit, removes the stale
  user unit and `*.target.wants` symlinks from 0.1.27, and no longer enables
  anything against non-existent user targets.
- No plugin/runtime changes on top of 0.1.26/0.1.27.

## 0.1.27

- **Fix `install.sh` extracting an invalid URL** from the GitHub releases API.
  The old regex could match the install/Decky links inside a release body and
  run them together with the ZIP URL, producing
  `curl: (3) URL rejected: Bad path`. The installer now parses only
  `browser_download_url` fields and then filters for
  `Decky-Ally-RGB-v*.zip`.
- No plugin/runtime changes; this is an installer-only fix on top of 0.1.26.

## 0.1.26

- **Fix the RGB profile being lost after deep sleep / resume.** `asus_rog_ally`
  programs a static black Aura frame on suspend and does not restore the
  animation on a normal s2idle resume, so userspace must re-apply it.
- **Fix the post-resume permission loss.** InputPlumber's late hide rules use
  `MODE:="0000"` plus `chmod 000` / `setfacl -b` on `hidraw4`, which runs after
  the old `MODE="0666"` rule. The new `udev/99-rog-ally-rgb.rules` restores
  `0666` with a `RUN` command after those rules, and `install-kde.sh` applies
  it to the current nodes immediately.
- **No more sysfs fallback when HID is present but a write fails.** The old
  fallback wrote `brightness`/`multi_intensity`, which makes `asus_rog_ally`
  remember a static colour and dismiss the Aura animation. A failed write now
  closes the stale descriptor and lets the retry path run instead.
- **New `ally-rgb resume` command** with a `0.5 … 120 s` widening backoff and
  `systemd/user/ally-rgb-resume.service`, bound to `suspend.target`,
  `hibernate.target`, `hybrid-sleep.target` and `suspend-then-hibernate.target`.
- **Decky resume recovery extended to ~5 minutes** so a slow MCU after a long
  s2idle window is still handled.
- `install-kde.sh` now works from the split repository layout (the old script
  looked for `decky-plugin/`, which no longer exists here), installs the udev
  rule and resume unit in one step, and supports `uninstall`.

## 0.1.25

- Move the plugin, the `ally-rgb` CLI and the KDE Plasma applet into the
  dedicated `Dragonk/decky-ally-rgb` repository.
- `package.json` now declares that repository, so DeckyHub can verify an
  installed copy and offer updates.
- No functional changes.

## 0.1.24

- Replace the custom `QQC2.Popup` with `PlasmaCore.AppletPopup`. The Qt popup was clipped to the panel height; `AppletPopup` is the Plasma-native popup window used by applets and is not clipped to the panel.
- The panel is opened by setting `controlPopup.visible = true` from the tray icon and from the **Control panel** context action.
- The popup content is the same `ControlPanel.qml` with a scroll view, fixed 20×32 grid-unit size.
- No protocol/lighting changes.

## 0.1.23

- Stop depending on Plasma's system-tray popup entirely. The panel is now a **custom `QQC2.Popup`** opened directly by the tray icon's click and by the **Control panel** context-menu action.
- Extract the whole control UI into `ControlPanel.qml`, used by both the popup and the standard full representation. It contains the mode grid, brightness, speed/direction, Colour 1/2 tabs with R/G/B sliders and sleep/power switches.
- This bypasses the case where `fullRepresentation loaded` was logged but Plasma never displayed the tray popup.
- No protocol/lighting changes.

## 0.1.22

- The tray icon no longer intercepts mouse clicks with its own `MouseArea`. Plasma's system tray (`AbstractItem`) must receive the click to mark the applet active and open its popup. The compact representation is now a plain `Item` with a `HoverHandler` (visual hover only).
- This fixes the case where diagnostics showed `AllyRGB compact clicked` and `AllyRGB fullRepresentation loaded`, but no popup appeared: the panel existed, but the tray never switched to it.
- Context menu and `Control panel` action remain.
- No protocol/lighting changes.

## 0.1.21

- Remove the explicit `Layout.preferredHeight`/`minimumHeight` from the full panel so it sizes like the working audio applet (implicit height from content).
- Add diagnostic `console.log` lines: `AllyRGB compact clicked`, `AllyRGB control panel action`, `AllyRGB fullRepresentation loaded`. They tell us whether the click reaches the applet and whether Plasma instantiates the panel.
- No protocol/lighting changes.

## 0.1.20

- Remove the `Member enabled ... overrides` warning by renaming the applet's `enabled` property to `lightingEnabled`; it no longer shadows `PlasmoidItem.enabled`.
- Full panel is a plain `ColumnLayout` with explicit preferred/minimum height, not a `ScrollView` root. This matches the working audio applet layout and gives Plasma a real popup size.
- Keep the inline Colour 1 / Colour 2 tabs with R/G/B sliders and live swatches.
- Installer no longer prints the long `SystrayContainmentId` JSON when the fallback command fails; `EnabledByDefault` handles tray registration.
- No protocol/lighting changes.

## 0.1.19

- Fix the KDE popup not opening. The full representation no longer relies on `QtQuick.Dialogs.ColorDialog` (which could fail to load in Plasma's QML environment) and no longer uses a bare `ScrollView` as the popup root.
- Colour is now inline: tabs **Colour 1 / Colour 2** with R/G/B sliders and a live swatch — no extra QML module, no separate dialog.
- Full panel is a normal `ColumnLayout` root with a scrollable inner area, so Plasma gets a real preferred size and can open it.
- Context menu remains short: toggle, Static, Color Cycle, Rainbow, Off, Control panel, Reinitialize.
- No protocol/lighting changes.

## 0.1.18

- KDE tray context menu is short again: toggle, Static, Color Cycle, Rainbow, Off, **Control panel**, Reinitialize. The 30-item flat list is gone.
- The full popup is now a scrollable, sectioned panel. It keeps the mode grid, brightness slider, speed/direction and sleep/power switches, and replaces the six R/G/B sliders with two colour swatches + a proper **ColorDialog** (hue/saturation/value picker) for Colour 1 and Colour 2.
- “Control panel” in the context menu opens the full popup directly.
- No protocol/lighting changes.

## 0.1.17

- Expand the KDE tray context menu to match the audio applet's level of control: all modes (Static, Breathing, Color Cycle, Rainbow, Strobing, 4 Zones, Battery, Off), brightness presets (25/50/75/100%), speed (Low/Medium/High), direction (Left/Right), sleep animation, boot/shutdown animation and charging animation, plus Reinitialize.
- The full popup still has the continuous sliders and RGB channel controls; the context menu now exposes the common actions directly.
- No protocol/lighting changes.

## 0.1.16

- **Fix the actual System Tray registration mechanism.** Plasma's system tray (`plasmoidregistry.cpp`) only auto-adds applets that expose `X-Plasma-NotificationAreaCategory` **and** are `KPlugin.EnabledByDefault: true`. Our metadata had the category but not `EnabledByDefault`, so Plasma registered the type (`known=true`) but never enabled it.
- `metadata.json` now sets `"EnabledByDefault": true` and `"Category": "System Information"`, matching the KDE documented system-tray applet metadata.
- The installer no longer depends on `SystrayContainmentId` being present in `plasma-org.kde.plasma.desktop-appletsrc`; that key is absent on Plasma 6.8. It still runs `ally-rgb plasma-tray-add` as a fallback to remove any accidental panel widget, but the tray entry itself is created by Plasma on the plasmashell restart.
- This is the same mechanism the audio applet should use; the missing `EnabledByDefault` is why audio appeared and RGB did not.

## 0.1.15

- Add `ally-rgb plasma-tray-add`: reads `SystrayContainmentId` directly from `~/.config/plasma-org.kde.plasma.desktop-appletsrc` (Plasma 6.8 does not expose it through `readConfig()`), then adds `org.deck.allyrgb` to that containment's `extraItems` via `qdbus6` and removes it from `hiddenItems`.
- If `qdbus` is unavailable, it edits the `[Containments][<id>][General]` section of the Plasma config directly; the installer restarts plasmashell afterwards, so the change takes effect.
- The KDE installer now calls this command instead of the inline `readConfig("SystrayContainmentId")` script that returned `NaN` on Plasma 6.8.
- No lighting/protocol changes.

## 0.1.14

- Fix system-tray registration on Plasma 6: `SystrayContainmentId` is stored in the systemtray applet's `Configuration` group. The installer and `ally-rgb diagnose` now try `Configuration`, `General`, the default group and the applet's global config before giving up.
- This fixes `systray widget=28 containment=NaN` seen in diagnostics, which was why the installer reported success but never reached the tray containment.
- No lighting/protocol changes.

## 0.1.13

- KDE installer now also calls `systray.addWidget("org.deck.allyrgb")` inside the system-tray containment, not only writes `extraItems`. This is for Plasma 6 setups where `extraItems` alone does not instantiate the applet.
- `ally-rgb diagnose` now includes a `plasma` section (via `qdbus6`/`qdbus`): whether the widget type is known, panel widget types, system-tray containment id, tray widget list, `extraItems` and `hiddenItems`. This shows exactly why the tray icon is missing.
- No lighting/protocol changes.

## 0.1.12

- **KDE applet is now registered in the system tray**, next to Ally DSP, not as a panel widget. The installer removes the accidental `org.deck.allyrgb` panel widget from 0.1.11, writes the plugin into the tray containment's `extraItems`, and restarts plasmashell.
- **Fix `Permission denied` for the Desktop Mode applet/CLI.** The KDE installer installs `/etc/udev/rules.d/99-rog-ally-rgb.rules` with `MODE="0666"` for `0b05:1b4c` hidraw nodes and immediately chmods existing `/dev/hidraw*`, so `deck` can write without waiting for a reboot. The Decky plugin already ran as root.
- Open failures now say explicitly that the udev rule is missing and how to fix it, instead of a raw `Errno 13`.
- `ally-rgb diagnose` now includes user/groups, udev-rule presence/body, per-device `writable`/`mode`/`uid`/`gid`, and `last_error`; `plugin_loader` output is filtered to errors/warnings instead of game-scanner noise.
- Startup/resume retries no longer re-send "Dynamic Lighting disabled" on every stage. The flag is preserved between retries, so the plugin log has one line per real session/resume instead of six or seven identical ones.
- No protocol/effect changes: 0.1.11 remains the working lighting behaviour.

## 0.1.11

- **Fix installer version selection.** GitHub returns releases in creation order, not semver order, so `install.sh`/`install-kde.sh` could pick 0.1.9 even when 0.1.10 existed. Both now sort `rgb-v*` tags with `sort -V` and install the highest version.
- **Select the HID interface by report IDs, not only by collection.** The parser now reads Input/Output/Feature report IDs. The controller prefers the interface that exposes FEATURE reports `0x5D` and `0x5A` (the same reports `asus_rog_ally` uses), with `0xFF31:0x0079`/`0x0080` as tie-breakers. This handles the case where the gamepad/config interface is the one the kernel drives.
- Added `ally-rgb diagnose` (settings, all ASUS hidraw devices, report IDs/sizes, sysfs, latest Decky log, kernel/plugin_loader journal) and `ally-rgb debug xpad-red|aura-red|aura-cycle|off|status` for on-device protocol testing.
- KDE installer now adds `Ally RGB` to the first Plasma panel automatically when `qdbus`/`qdbus6` is available; falls back to the manual Add Widgets instruction.

## 0.1.10

- Removed the static `set_leds` base frame from every mode. It was sent before the Aura effect and showed the primary colour (blue in the default profile) for a moment at boot, on resume and on each of the startup recovery retries. All modes now use only the `0x5D` Aura frames, so switching modes no longer flashes blue before the animation starts.
- Zone mode still uses four Aura static frames (zones 1–4), so it does not fall back to the gamepad `set_leds` page.
- Startup recovery remains at `+2 … +120 s`; the KDE applet and CLI are unchanged.

## 0.1.9

- Startup recovery now continues at `+90 s` and `+120 s`, covering slow Steam/EC initialisation after a cold boot.
- KDE applet colour controls are labelled `(R/G/B)` for clarity.
- No protocol changes; 0.1.8 behaviour and the no-runtime-sysfs rule are unchanged.

## 0.1.8

- **Fix lights not coming back after a full reboot.** The Decky backend starts before the EC/`asus_rog_ally`/Steam session is ready. It now re-applies the saved profile at `+2, 5, 10, 20, 30, 45, 60, 90, 120 s` after startup, so a late firmware/kernel reset cannot leave the rings dark.
- **KDE Plasma applet (`org.deck.allyrgb`) and `ally-rgb` CLI.** Desktop Mode can now change mode, brightness, colours, speed, direction, zones and sleep/boot/charging animations without opening Decky. Both use the same `settings.json`; the Decky service watches that file and re-applies external changes within ~2 s.
- Install the applet with `decky-ally-rgb/install-kde.sh`; it installs `~/.local/bin/ally-rgb`, the shared Python package and the Plasma 6 widget.
- The plugin still never writes `brightness`/`multi_intensity` while HID is available (0.1.7 behaviour preserved).

## 0.1.7

- **Do not write `brightness`/`multi_intensity` at all while the HID device is available.** Those writes set `led_rgb_data.initialized` in `asus_rog_ally`, which then restores a static colour (observed as `255 255 255 255` / brightness 76 = pure blue) and overrides the Aura animation. The plugin now sends only HID FEATURE frames; sysfs is used only as a fallback when `/dev/hidraw*` is absent.
- Removed suspend-time sysfs arming as well. Resume recovery relies on the FEATURE path, which is now verified to work on RC73XA. This also removes the blue flash after resume caused by the driver restoring an old static colour.
- **Reboot once after installing this version** so `asus_rog_ally` starts with `led_rgb_data.initialized = false` and any stale blue static state from 0.1.5 is cleared.

## 0.1.6

- **Stop fighting the MCU/kernel driver during normal use.** The plugin no longer rewrites `brightness`/`multi_intensity` on every settings change. That write made `asus_rog_ally` schedule its own static `set_leds` work, which could overwrite a running Aura effect and cause random off/blue flashes.
- The kernel LED class is now armed only once on `PrepareForSleep(true)`, so the driver can restore the current colour across s2idle without touching sysfs at runtime.
- Removed the experimental Aura reset/on frames (`0x5A 0xC0`, `0x5A 0xBC`). They are not part of the validated Ally protocol and reset the MCU effect, causing the factory colour to flash.
- Send the MCU identity handshake only on real re-initialization (start, resume, USB re-enumeration), not on every mode change. Changing Static → Color Cycle → Breathing no longer resets the effect.
- Periodic drift checking now only looks for USB hidraw re-enumeration. Writes to `brightness`/`multi_intensity` by HHD/InputPlumber/asus_rog_ally no longer trigger a re-init every 10 seconds.
- Removed the `monotonic > 8 s` false-resume fallback and raised the clock-jump threshold to 10 s. A delayed event loop or NTP step no longer looks like a system resume.
- The reinit button now performs a clean close/reopen + MCU handshake + effect apply without the harmful Aura reset sequence.

## 0.1.5

- Source moved into [`Dragonk/rog-xbox-ally-x-steamos`](https://github.com/Dragonk/rog-xbox-ally-x-steamos) under `decky-ally-rgb/decky-plugin/`; releases now use `rgb-v*` tags.
- **Fix silent RGB writes after resume on CachyOS/`asus_rog_ally`:** RGB frames are now sent as numbered **FEATURE** reports through `HIDIOCSFEATURE`, not as interrupt-OUT `os.write()` reports. Report `0x5A` has no OUTPUT report in the Ally descriptor, so the MCU silently ignored every write even though `write()` returned success.
- **Use the correct HID pages:** Aura effects and brightness go to report `0x5D` (collection `0xFF31:0x0079`); xpad power/set_leds commands stay on `0x5A`. Device discovery now prefers `0x0079` and keeps `0x0080` as a legacy fallback.
- Send the kernel-proven static `set_leds` frame (`0x5A 0xD1 0x08 0x0C` + four RGB zones) as a visible base before staging an Aura effect, so a rejected effect cannot leave the rings black.
- Arm the kernel LED class before each apply (`brightness` + `multi_intensity`), setting `asus_rog_ally`'s `led_rgb_data.initialized` so the driver restores a visible colour on resume.
- Fix the 4-token `multi_intensity` layout: write decimal packed 24-bit values (`0xFF0000` → `16711680`). The kernel rejects the old hexadecimal payload with `EINVAL`.
- Widen resume recovery to a `0.5, 1, 2, 5, 10, 20, 30 s` backoff and log failed attempts.
- Drift detection now also compares `brightness` and `multi_intensity`, and HID write failures fall back to sysfs instead of reporting success.
- Add unit tests for FEATURE transport, report IDs, xpad set_leds, sysfs layouts, drift detection and the new resume schedule.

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
