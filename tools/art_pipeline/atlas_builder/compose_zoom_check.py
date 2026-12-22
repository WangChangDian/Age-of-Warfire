#!/usr/bin/env python3
"""Compose the near/standard/far scale readability preview from real Godot zoom captures."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def load_font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
    ):
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def main() -> int:
    parser = argparse.ArgumentParser(description="Compose scale_zoom_check.png from Godot zoom captures")
    parser.add_argument("render_dir", type=Path)
    args = parser.parse_args()
    render_dir = args.render_dir.resolve()
    specs = [("near", "NEAR | 1.50x", 1.50), ("standard", "STANDARD | 1.00x", 1.00), ("far", "FAR | 0.65x", 0.65)]
    panels = []
    for key, label, zoom in specs:
        p = render_dir / "raw" / "zoom_check" / f"{key}_1280x720.png"
        if not p.is_file():
            print(f"SCALE_ZOOM_PREVIEW_FAILED missing {p}", file=sys.stderr)
            return 1
        with Image.open(p) as im:
            panels.append((label, zoom, im.convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)))
    width, height = 1960, 470
    sheet = Image.new("RGB", (width, height), (31, 38, 41))
    draw = ImageDraw.Draw(sheet)
    title_font = load_font(23)
    label_font = load_font(17)
    small_font = load_font(12)
    draw.text((24, 14), "SCALE / READABILITY CHECK | M1B-R3 | real Godot 4.8 viewport captures (1280x720 -> 640x360)", fill=(246, 224, 168), font=title_font)
    draw.text((24, 44), "5x5 visual-footprint town center + 4-direction villager readability at near / standard / far zoom; review preview only (not referenced by runtime_manifest.json).", fill=(196, 204, 194), font=small_font)
    for idx, (label, zoom, panel) in enumerate(panels):
        x = 24 + idx * 648
        y = 74
        sheet.paste(panel, (x, y))
        draw.rectangle((x, y, x + 639, y + 359), outline=(86, 100, 102))
        draw.rectangle((x, y, x + 639, y + 24), fill=(36, 43, 47))
        draw.text((x + 8, y + 4), label, fill=(240, 228, 190), font=label_font)
    draw.text((24, height - 20), "Captured by godot_prototype/main.gd _capture_scale_zoom(); composed by tools/art_pipeline/atlas_builder/compose_zoom_check.py.", fill=(168, 178, 170), font=small_font)
    out_path = render_dir / "previews" / "scale_zoom_check.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    print(f"SCALE_ZOOM_PREVIEW_OK path={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
