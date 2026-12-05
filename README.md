# Decky Ally RGB

Dedicated **Decky Loader** plugin for full hardware RGB control on **ASUS ROG Xbox Ally X (RC73XA)** and the **ROG Ally** family running **Bazzite / SteamOS**.

## Features

- **Zero external Python dependencies:** Uses only Python stdlib (`os`, `fcntl`, `glob`, `asyncio`, `json`) and parses `/sys/class/hidraw/*/device/report_descriptor` directly to find `0xFF31:0x0079` (LED/effect collection, report `0x5D`) and `0x0059:0x0001` (Windows Dynamic Lighting). RGB commands are sent as **FEATURE** reports via `HIDIOCSFEATURE`, the same path `asus_rog_ally` and asusctl use. Works reliably on Decky Loader v3.3.1+ frozen Python 3.14/3.15 without `termios` or `hidapi`.
- **All Hardware Modes:** Static, Breathing (2 colors), Color Cycle, Rainbow (Left/Right), Strobing, 4 Independent Zones (2 halves per thumbstick), Battery-reactive mode (red → yellow → green + charging pulse), and Off.
- **Sleep & Power:** Controls `sysfs` `sleep_animation`, hardware `config_rgb` (`boot` / `charging`), re-applies the saved profile for the first minute after boot, and retries with a widening backoff (`0.5 … 30 s`) after system suspend/resume.
- **KDE Plasma applet:** Desktop Mode tray applet and `ally-rgb` CLI share the same settings and backend. See [`../README.md`](../README.md#kde-plasma-applet-desktop-mode).
- **Bilingual UI (PL / EN):** Automatically follows Steam's UI language with an optional manual override.

## Quick Install

```bash
curl -fsSL https://raw.githubusercontent.com/Dragonk/rog-xbox-ally-x-steamos/main/decky-ally-rgb/install.sh | bash
```

The installer downloads the newest `rgb-v*` release from the [xax fixes repository](https://github.com/Dragonk/rog-xbox-ally-x-steamos/releases) and restarts Decky Loader.
