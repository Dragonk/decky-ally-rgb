"""Pure-Python Steam client language detection from VDF files."""

from __future__ import annotations

import os
from pathlib import Path


def _steam_roots(home: str) -> list[Path]:
    base = Path(home)
    candidates = [
        base / ".local" / "share" / "Steam",
        base / ".steam" / "steam",
        base / ".steam" / "root",
    ]
    seen: set[Path] = set()
    roots: list[Path] = []
    for c in candidates:
        try:
            resolved = c.resolve()
        except OSError:
            resolved = c
        if resolved not in seen and resolved.is_dir():
            seen.add(resolved)
            roots.append(resolved)
    return roots


def _extract_vdf_language(text: str) -> str | None:
    """Find `"language" "<val>"` inside a Steam VDF file."""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line.startswith('"'):
            continue
        parts = [p for p in line.split('"') if p != ""]
        # Expect key, whitespace, value -> non-empty tokens: [key, value] or [key, ws, value]
        tokens = [p for p in parts if p.strip()]
        if len(tokens) >= 2 and tokens[0].lower() == "language":
            val = tokens[1].strip().lower()
            if val:
                return val
    return None


def get_steam_language(home: str | None = None) -> str:
    """Return Steam's configured UI language (e.g. 'polish', 'english')."""
    if not home:
        home = os.environ.get("DECKY_USER_HOME") or os.path.expanduser("~")

    for root in _steam_roots(home):
        registry = root / "registry.vdf"
        if registry.is_file():
            try:
                text = registry.read_text(encoding="utf-8", errors="replace")
                lang = _extract_vdf_language(text)
                if lang:
                    return lang
            except OSError:
                pass

        userdata = root / "userdata"
        if userdata.is_dir():
            configs = sorted(
                userdata.glob("*/config/localconfig.vdf"),
                key=lambda p: p.stat().st_mtime if p.exists() else 0,
                reverse=True,
            )
            for cfg in configs:
                try:
                    text = cfg.read_text(encoding="utf-8", errors="replace")
                    lang = _extract_vdf_language(text)
                    if lang:
                        return lang
                except OSError:
                    pass

    lang_env = (os.environ.get("LANG") or "").lower()
    if lang_env.startswith("pl"):
        return "polish"
    return "english"
