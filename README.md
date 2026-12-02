# Decky Ally RGB

Dedicated **Decky Loader** plugin for full hardware RGB control on **ASUS ROG Xbox Ally X (RC73XA)** and the **ROG Ally** family running **Bazzite / SteamOS**.

## Features

- **Zero external Python dependencies:** Uses only Python stdlib (`os`, `glob`, `asyncio`, `json`) and parses `/sys/class/hidraw/*/device/report_descriptor` directly to find `0xFF31:0x0080` (RGB) and `0x0059:0x0001` (Windows Dynamic Lighting). Works reliably on Decky Loader v3.3.1+ frozen Python 3.14/3.15 without `termios` or `hidapi`.
- **All Hardware Modes:** Static, Breathing (2 colors), Color Cycle, Rainbow (Left/Right), Strobing, 4 Independent Zones (2 halves per thumbstick), Battery-reactive mode (red → yellow → green + charging pulse), and Off.
- **Sleep & Power:** Controls `sysfs` `sleep_animation`, hardware `config_rgb` (`boot` / `charging`), and automatically re-disables Windows Dynamic Lighting and re-applies your active profile after system suspend/resume.
- **Bilingual UI (PL / EN):** Automatically follows Steam's UI language with an optional manual override.

## Quick Install

```bash
curl -L https://github.com/Dragonk/decky-ally-rgb/releases/latest/download/Decky-Ally-RGB-v0.1.0.zip -o /tmp/decky-ally-rgb.zip && sudo unzip -o /tmp/decky-ally-rgb.zip -d ~/homebrew/plugins/ && rm -f /tmp/decky-ally-rgb.zip
```
