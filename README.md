# Decky Ally RGB

Dedicated **Decky Loader** plugin for full hardware RGB control on **ASUS ROG Xbox Ally X (RC73XA)** and the **ROG Ally** family running **Bazzite / SteamOS / CachyOS**.

## Features

- **Zero external Python dependencies:** Uses only Python stdlib (`os`, `fcntl`, `glob`, `asyncio`, `json`) and parses `/sys/class/hidraw/*/device/report_descriptor` directly to find `0xFF31:0x0079` (LED/effect collection, report `0x5D`) and `0x0059:0x0001` (Windows Dynamic Lighting). RGB commands are sent as **FEATURE** reports via `HIDIOCSFEATURE`, the same path `asus_rog_ally` and asusctl use. Works reliably on Decky Loader v3.3.1+ frozen Python 3.14/3.15 without `termios` or `hidapi`.
- **All Hardware Modes:** Static, Breathing (2 colors), Color Cycle, Rainbow (Left/Right), Strobing, 4 Independent Zones (2 halves per thumbstick), Battery-reactive mode (red → yellow → green + charging pulse), and Off.
- **Sleep & Power:** Controls `sysfs` `sleep_animation`, hardware `config_rgb` (`boot` / `charging`), re-applies the saved profile for the first minute after boot, and recovers from suspend/resume for up to ~5 minutes with a widening backoff (`0.5 … 120 s`).
- **KDE Plasma applet + CLI:** Desktop Mode tray applet and `ally-rgb` CLI share the same settings and backend, with a system resume unit started by a sleep hook.
- **Bilingual UI (PL / EN):** Automatically follows Steam's UI language with an optional manual override.

## Install the Decky plugin

```bash
curl -fsSL https://raw.githubusercontent.com/Dragonk/decky-ally-rgb/main/install.sh | bash
```

The installer downloads the newest `v*` release from the [release page](https://github.com/Dragonk/decky-ally-rgb/releases) and restarts Decky Loader.

You can also use Decky Loader → gear icon → **Developer mode** → **Install Plugin from URL** with the ZIP link from the latest release.

## Desktop Mode (KDE applet, CLI and resume service)

The Decky plugin installs the udev rule, the `ally-rgb` CLI and — only when
Plasma is detected — the KDE applet and tray registration on its first start.
A clean Decky install therefore needs no terminal. The manual script below
remains for CLI-only installs; it detects Plasma first and skips the applet,
tray registration and Plasma restart on GNOME, headless and other desktops.

```bash
curl -fsSL https://raw.githubusercontent.com/Dragonk/decky-ally-rgb/main/install-kde.sh -o install-kde.sh
bash install-kde.sh
```

This installs:

| Component | Path |
| --- | --- |
| `ally-rgb` CLI | `~/.local/bin/ally-rgb` |
| Shared backend | `~/.local/share/ally-rgb/py_modules/ally_rgb/` |
| Plasma applet (only when Plasma is detected) | `~/.local/share/plasma/plasmoids/org.deck.allyrgb/` |
| udev rule | `/etc/udev/rules.d/99-rog-ally-rgb.rules` |
| Resume trigger | `/etc/systemd/system-sleep/90-ally-rgb` |
| Resume service | `/etc/systemd/system/ally-rgb-resume.service` |

The applet is marked `EnabledByDefault`. If it does not appear, open the tray settings and enable **Ally RGB** under **Application Status**, then restart Plasma.

Useful commands:

```bash
ally-rgb json                     # settings + hardware state
ally-rgb set mode color_cycle
ally-rgb set brightness 40
ally-rgb resume                   # manual post-resume re-apply
ally-rgb diagnose                 # HID, udev, logs and Plasma diagnostics
```

## Why deep sleep used to lose the RGB profile

After every suspend/resume the USB device is reset, and two things happen:

1. `asus_rog_ally` programs a **static black Aura frame** on suspend (`ally_rgb_store_settings()` → `ally_rgb_set_static_from_multi()`). On a normal s2idle resume it only restores the gamepad settings; the animated effect is not restored by the driver.
2. InputPlumber re-runs its late hide rules for `hidraw4` (`MODE:="0000"`, `chmod 000`, `setfacl -b`). The old `MODE="0666"` rule could not override the final mode, so the CLI/KDE backend, running as the desktop user, could not reopen the LED node. It then wrote `brightness`/`multi_intensity` as a fallback, which made `asus_rog_ally` restore a static colour and dismiss the Aura effect.

Fixed in `0.1.26`–`0.1.32`:

- a late udev `RUN+="chmod 0666"` rule for the N-KEY LED interface, executed after InputPlumber's `96-*-late.rules`;
- `ally-rgb resume` and a system `ally-rgb-resume.service`, which retry for up to ~5 minutes after wake; a root `system-sleep` hook starts the unit, because user managers do not provide `suspend.target`/`hibernate.target` and may still be frozen at that point;
- no sysfs fallback when a HID node exists but a write fails;
- the Decky backend retries resume recovery on failure, but stops after two successful applies so the `0xB5`/`0xB4` commit does not blink the rings every few minutes;
- OpenRGB-style LED-page re-initialization (`0x5D 0xB9` + the `0x5D` identity string) on every real re-init, so the MCU leaves the kernel's static/software mode and accepts Aura effects again;
- effect/brightness/`SET`/`APPLY` frames on the xpad page `0x5A`, matching `hid-asus-ally` and OpenRGB (the old `0x5D` `SET`/`APPLY` can be ignored by the MCU).

`asus_rog_ally` also keeps an in-memory static colour. Once sysfs
`brightness`/`multi_intensity` has been written, `led_rgb_data.initialized`
stays true until reboot and the driver restores that static colour on
`reset_resume`. If the rings are stuck on a static colour after installing
`0.1.30`, **reboot once**. In the 4-token `multi_intensity` layout the value is
a packed 24-bit colour: `79 79 79 79` is `0x00004F` = blue at 31% brightness.

## Troubleshooting

```bash
# Is the LED node writable by the desktop user?
ls -l /dev/hidraw*
udevadm info /dev/hidraw4 | grep -E 'ID_USB_INTERFACE_NUM|TAGS'
ally-rgb diagnose | python3 -m json.tool

# After a manual test suspend:
ally-rgb resume

# Resume wiring (the system unit is started by the sleep hook)
ls -l /etc/systemd/system-sleep/90-ally-rgb
systemctl status ally-rgb-resume.service
journalctl -u ally-rgb-resume.service -b
```

If **HHD** or another daemon also manages `/sys/class/leds/ally:rgb:joystick_rings`, disable its RGB/LED management. Only one component should own the rings.

## Development

```bash
pnpm install
pnpm build
python3 -m unittest discover -s tests -v
python3 scripts/package.py
```

The release workflow builds `Decky-Ally-RGB-v<version>.zip` for tags `v*`.

## License

MIT. See [LICENSE](LICENSE).
