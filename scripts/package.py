#!/usr/bin/env python3
"""Package Decky Ally RGB into a Decky-installable zip."""

from __future__ import annotations

import json
import stat
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "out"

INCLUDE_FILES = ["plugin.json", "package.json", "main.py", "README.md", "LICENSE", "install-kde.sh"]
INCLUDE_DIRS = ["dist", "py_modules", "defaults", "bin", "plasma", "systemd", "udev"]

EXCLUDE_NAMES = {"__pycache__", ".DS_Store", "node_modules", ".git"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".map", ".tmp"}


def keep(path: Path) -> bool:
    if any(part in EXCLUDE_NAMES for part in path.parts):
        return False
    return path.suffix not in EXCLUDE_SUFFIXES


def collect() -> list[tuple[Path, Path]]:
    entries: list[tuple[Path, Path]] = []
    for name in INCLUDE_FILES:
        path = ROOT / name
        if path.is_file():
            entries.append((path, Path(name)))
    for name in INCLUDE_DIRS:
        base = ROOT / name
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file() and keep(path.relative_to(ROOT)):
                entries.append((path, path.relative_to(ROOT)))
    return entries


def main() -> Path:
    plugin = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    name = plugin["name"]
    version = package.get("version", "0.1.0")

    if not (ROOT / "dist" / "index.js").is_file():
        sys.exit("dist/index.js is missing — run `pnpm build` first.")

    OUT_DIR.mkdir(exist_ok=True)
    archive = OUT_DIR / f"Decky-Ally-RGB-v{version}.zip"
    if archive.exists():
        archive.unlink()

    entries = collect()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for source, relative in entries:
            arcname = Path(name) / relative
            info = zipfile.ZipInfo(str(arcname))
            info.date_time = (2026, 1, 1, 0, 0, 0)
            executable = source.stat().st_mode & stat.S_IXUSR
            info.external_attr = (0o755 if executable else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, source.read_bytes())

    print(f"Built {archive} ({len(entries)} files, {archive.stat().st_size / 1024:.1f} KB)")
    return archive


if __name__ == "__main__":
    main()
