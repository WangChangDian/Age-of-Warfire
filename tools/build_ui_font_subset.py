#!/usr/bin/env python3
"""Regenerate the deterministic Chinese UI font subset from visible UI text."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT / "game/godot/assets/fonts"
FONT_PATH = FONT_DIR / "WarfireUI-Regular.ttf"
CHARS_PATH = FONT_DIR / "UI_FONT_CHARS.txt"
SOURCE_ROOTS = (
    ROOT / "game/godot/scripts",
    ROOT / "game/godot/data/content_packs/core.base/content/localization",
)


def collect_chars() -> str:
    chars = {chr(code) for code in range(32, 127)}
    for source_root in SOURCE_ROOTS:
        for path in source_root.rglob("*"):
            if not path.is_file() or path.suffix not in {".gd", ".json"}:
                continue
            for char in path.read_text(encoding="utf-8"):
                if ord(char) > 127 and not char.isspace():
                    chars.add(char)
    return "".join(sorted(chars))


def fetch(url: str, accept: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": accept,
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def main() -> None:
    text = collect_chars()
    encoded = urllib.parse.quote(text, safe="")
    css_url = f"https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400&display=swap&text={encoded}"
    css = fetch(css_url, "text/css").decode("utf-8")
    match = re.search(r"src:\s*url\(([^)]+)\)", css)
    if match is None:
        raise SystemExit("Google Fonts response did not contain a font URL")
    font_bytes = fetch(match.group(1), "font/ttf,*/*")
    if len(font_bytes) < 4096:
        raise SystemExit(f"downloaded font is unexpectedly small: {len(font_bytes)} bytes")
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    FONT_PATH.write_bytes(font_bytes)
    CHARS_PATH.write_text(text + "\n", encoding="utf-8")
    print(f"font_chars={len(text)}")
    print(f"font_bytes={len(font_bytes)}")
    print(f"font_sha256={hashlib.sha256(font_bytes).hexdigest()}")


if __name__ == "__main__":
    main()
