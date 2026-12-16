#!/usr/bin/env python3
"""Generate or verify the Warfire Chinese UI font subset.

The committed TTF is the reproducible build artifact. Regeneration is an
explicit maintenance action that requires network access and is pinned to a
known Google Fonts upstream version. CI can verify the committed files without
network access via --check.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT / "game/godot/assets/fonts"
FONT_PATH = FONT_DIR / "WarfireUI-Regular.ttf"
CHARS_PATH = FONT_DIR / "UI_FONT_CHARS.txt"
MANIFEST_PATH = FONT_DIR / "FONT_MANIFEST.json"
SOURCE_ROOTS = (
    ROOT / "game/godot/scripts",
    ROOT / "game/godot/scenes",
    ROOT / "game/godot/data/content_packs/core.base/content/localization",
)
SOURCE_SUFFIXES = {".gd", ".json", ".tscn"}
FONT_FAMILY = "Noto Sans SC"
FONT_STYLE = "normal"
FONT_WEIGHT = 400
PINNED_FONT_VERSION = "v41"
PINNED_FONT_SKEY = "cf0bb10b5602fdc3"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def collect_chars() -> str:
    chars = {chr(code) for code in range(32, 127)}
    for source_root in SOURCE_ROOTS:
        for path in source_root.rglob("*"):
            if not path.is_file() or path.suffix not in SOURCE_SUFFIXES:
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


def fetch_font_for_text(text: str) -> tuple[bytes, str]:
    encoded = urllib.parse.quote(text, safe="")
    css_url = (
        "https://fonts.googleapis.com/css2"
        f"?family={urllib.parse.quote(FONT_FAMILY)}:wght@{FONT_WEIGHT}"
        f"&display=swap&text={encoded}"
    )
    css = fetch(css_url, "text/css").decode("utf-8")
    match = re.search(r"src:\s*url\(([^)]+)\)", css)
    if match is None:
        raise SystemExit("Google Fonts response did not contain a font URL")
    font_url = match.group(1)
    query = urllib.parse.parse_qs(urllib.parse.urlparse(font_url).query)
    font_version = query.get("v", [""])[0]
    font_skey = query.get("skey", [""])[0]
    if font_version != PINNED_FONT_VERSION:
        raise SystemExit(
            "Google Fonts upstream version changed: "
            f"expected {PINNED_FONT_VERSION}, got {font_version or '<missing>'}. "
            "Review the upstream font update before changing the pin."
        )
    if font_skey != PINNED_FONT_SKEY:
        raise SystemExit(
            "Google Fonts upstream skey changed: "
            f"expected {PINNED_FONT_SKEY}, got {font_skey or '<missing>'}. "
            "Review the upstream font update before changing the pin."
        )
    font_bytes = fetch(font_url, "font/ttf,*/*")
    if len(font_bytes) < 4096:
        raise SystemExit(f"downloaded font is unexpectedly small: {len(font_bytes)} bytes")
    return font_bytes, font_url


def read_manifest() -> dict:
    if not MANIFEST_PATH.is_file():
        return {}
    try:
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SystemExit(f"invalid font manifest: {error}") from error


def verify_committed(text: str) -> None:
    if not FONT_PATH.is_file():
        raise SystemExit(f"missing committed font: {FONT_PATH}")
    if not CHARS_PATH.is_file():
        raise SystemExit(f"missing committed character set: {CHARS_PATH}")
    committed_text = CHARS_PATH.read_text(encoding="utf-8").rstrip("\n")
    if committed_text != text:
        raise SystemExit(
            "visible UI text changed; regenerate the font subset with "
            "`.venv/bin/python tools/build_ui_font_subset.py`"
        )
    font_bytes = FONT_PATH.read_bytes()
    font_hash = sha256_bytes(font_bytes)
    text_hash = sha256_bytes(text.encode("utf-8"))
    manifest = read_manifest()
    expected = {
        "family": FONT_FAMILY,
        "style": FONT_STYLE,
        "weight": FONT_WEIGHT,
        "upstream_version": PINNED_FONT_VERSION,
        "upstream_skey": PINNED_FONT_SKEY,
        "chars_sha256": text_hash,
        "font_sha256": font_hash,
        "font_bytes": len(font_bytes),
    }
    for key, value in expected.items():
        if manifest.get(key) != value:
            raise SystemExit(
                f"font manifest mismatch for {key}: expected {value!r}, "
                f"got {manifest.get(key)!r}"
            )
    print(f"FONT CHECK PASSED: {len(text)} chars, {len(font_bytes)} bytes, sha256={font_hash}")


def write_manifest(text: str, font_bytes: bytes) -> None:
    manifest = {
        "family": FONT_FAMILY,
        "style": FONT_STYLE,
        "weight": FONT_WEIGHT,
        "upstream_version": PINNED_FONT_VERSION,
        "upstream_skey": PINNED_FONT_SKEY,
        "chars_sha256": sha256_bytes(text.encode("utf-8")),
        "font_sha256": sha256_bytes(font_bytes),
        "font_bytes": len(font_bytes),
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify committed files without network access",
    )
    args = parser.parse_args()
    text = collect_chars()
    if args.check:
        verify_committed(text)
        return

    normalized_text = text + "\n"
    old_text = CHARS_PATH.read_text(encoding="utf-8") if CHARS_PATH.is_file() else ""
    old_manifest = read_manifest()
    font_bytes, _font_url = fetch_font_for_text(text)
    font_hash = sha256_bytes(font_bytes)
    if (
        old_text == normalized_text
        and old_manifest.get("font_sha256")
        and old_manifest.get("font_sha256") != font_hash
    ):
        raise SystemExit(
            "upstream subset bytes drifted for an unchanged character set: "
            f"committed={old_manifest.get('font_sha256')}, generated={font_hash}. "
            "Review the change instead of silently replacing the committed font."
        )

    FONT_DIR.mkdir(parents=True, exist_ok=True)
    FONT_PATH.write_bytes(font_bytes)
    CHARS_PATH.write_text(normalized_text, encoding="utf-8")
    write_manifest(text, font_bytes)
    print(f"font_chars={len(text)}")
    print(f"font_bytes={len(font_bytes)}")
    print(f"font_sha256={font_hash}")
    print(f"font_manifest={MANIFEST_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.URLError as error:
        print(f"font regeneration requires network access: {error}", file=sys.stderr)
        raise SystemExit(2) from error
