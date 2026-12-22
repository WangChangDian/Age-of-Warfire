#!/usr/bin/env python3
"""Build alpha-cleaned P0 runtime sprites, villager atlases and preview sheets from Blender raw renders.

Requires Pillow (use /usr/bin/python3 on the project workstation).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
try:
    import numpy as np
except ImportError:  # pragma: no cover - workstation dependency
    np = None

DEFAULT_RENDER_DIR = Path.home() / ".warfire" / "smoke" / "m1b-r4a-villager-20261222"
DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "p0_egypt_age1.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def bleed_transparent_rgb(img: Image.Image, radius: float = 2.2) -> Image.Image:
    """Extrapolate interior RGB into fully transparent pixels to prevent dark/white filtering fringes.

    Alpha remains untouched; opaque/semi-opaque pixels keep their original straight RGB.
    Uses Pillow for filtering and NumPy for the channel-wise divide on the workstation.
    """

    rgba = img.convert("RGBA")
    alpha_img = rgba.getchannel("A")
    if alpha_img.getextrema()[1] == 0:
        return rgba
    if np is None:
        return rgba
    arr = np.asarray(rgba, dtype=np.float32)
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]
    premult = np.clip(np.rint(rgb * (alpha[:, :, None] / 255.0)), 0, 255).astype(np.uint8)
    blur_premult = np.asarray(
        Image.fromarray(premult).filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32
    )
    blur_alpha = np.asarray(
        alpha_img.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32
    )[:, :, None]
    bleed = np.clip(blur_premult * 255.0 / np.maximum(blur_alpha, 1.0), 0, 255)
    final_rgb = np.where(alpha[:, :, None] > 0, rgb, bleed).astype(np.uint8)
    out = np.dstack([final_rgb, alpha.astype(np.uint8)])
    return Image.fromarray(out)


def clean_and_copy(raw_path: Path, runtime_path: Path) -> dict:
    ensure_parent(runtime_path)
    with Image.open(raw_path) as src:
        cleaned = bleed_transparent_rgb(src)
        cleaned.save(runtime_path, format="PNG", optimize=False)
    return {
        "source_raw": raw_path.name,
        "sha256": sha256_file(runtime_path),
        "bytes": runtime_path.stat().st_size,
    }


def resize_cell(img: Image.Image, cell: int) -> Image.Image:
    return img.resize((cell, cell), Image.Resampling.LANCZOS)


def build_atlas(cells: list[list[Image.Image]], cell: int, columns: int, rows: int, out_path: Path) -> Image.Image:
    atlas = Image.new("RGBA", (columns * cell, rows * cell), (0, 0, 0, 0))
    for row in range(rows):
        for col in range(columns):
            atlas.alpha_composite(cells[row][col], (col * cell, row * cell))
    atlas = bleed_transparent_rgb(atlas, radius=1.6)
    ensure_parent(out_path)
    atlas.save(out_path, format="PNG", optimize=False)
    return atlas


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


def make_sheet(atlas: Image.Image, cell: int, columns: int, rows: int, directions: list[str], action: str, out_path: Path) -> None:
    scale = 128
    left = 58
    top = 32
    gap = 4
    sheet_w = left + columns * (scale + gap) + gap
    sheet_h = top + rows * (scale + gap) + gap
    sheet = Image.new("RGB", (sheet_w, sheet_h), (39, 46, 49))
    draw = ImageDraw.Draw(sheet)
    font = load_font(16)
    small = load_font(12)
    draw.text(
        (10, 7),
        f"Egypt Age I villager | {action.upper()} | 8 directions x {columns} frames | order: N, NE, E, SE, S, SW, W, NW",
        fill=(243, 224, 180),
        font=font,
    )
    for row, direction in enumerate(directions):
        y = top + gap + row * (scale + gap)
        draw.text((16, y + scale // 2 - 8), direction, fill=(245, 231, 200), font=font)
        for col in range(columns):
            x = left + gap + col * (scale + gap)
            frame = atlas.crop((col * cell, row * cell, (col + 1) * cell, (row + 1) * cell)).resize((scale, scale), Image.Resampling.LANCZOS)
            sheet.paste(frame, (x, y), frame)
            draw.rectangle((x, y, x + scale - 1, y + scale - 1), outline=(67, 78, 80))
            draw.text((x + 4, y + 3), f"f{col}", fill=(200, 201, 185), font=small)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")


def make_contact_sheet(runtime_dir: Path, out_path: Path) -> None:
    sheet = Image.new("RGB", (1500, 1120), (39, 46, 49))
    draw = ImageDraw.Draw(sheet)
    font = load_font(18)
    small = load_font(13)
    def place(rel: str, xy: tuple[int, int], label: str, scale: float = 1.0) -> None:
        path = runtime_dir / rel
        if not path.is_file():
            return
        im = Image.open(path).convert("RGBA")
        if scale != 1.0:
            im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.Resampling.LANCZOS)
        sheet.paste(im, xy, im)
        draw.rectangle((xy[0], xy[1], xy[0] + im.width - 1, xy[1] + im.height - 1), outline=(66, 77, 80))
        draw.text((xy[0] + 6, xy[1] + 5), label, fill=(246, 224, 168), font=small)
        draw.rectangle((xy[0], xy[1], xy[0] + max(120, len(label) * 8), xy[1] + 22), fill=(39, 46, 49))
        draw.text((xy[0] + 6, xy[1] + 5), label, fill=(246, 224, 168), font=small)

    place("buildings/egypt/age_01/town_center/town_center_game.png", (14, 14), "Town Center - game view 45/30 (5x5 visual footprint)", 0.55)
    place("buildings/egypt/age_01/town_center/town_center_mask.png", (460, 14), "Town Center - local team mask", 0.42)
    place("environment/palm_tree/palm_tree_full_preview.png", (1020, 14), "Nile Palm - full preview", 0.80)
    place("buildings/egypt/age_01/town_center/town_center_front_orthographic.png", (14, 505), "Town Center - front ortho (local +Y)", 0.38)
    place("buildings/egypt/age_01/town_center/town_center_plan.png", (230, 505), "Town Center - plan", 0.38)
    place("environment/palm_tree/palm_tree_trunk.png", (610, 495), "Palm - trunk layer", 0.68)
    place("environment/palm_tree/palm_tree_canopy.png", (875, 495), "Palm - canopy layer", 0.68)
    place("environment/desert_shrub/desert_shrub.png", (1130, 505), "Desert shrub", 0.95)
    place("environment/rock/rock.png", (1295, 505), "Rock", 0.72)
    place("environment/berry_bush/berry_bush.png", (18, 825), "Berry bush - food visual", 0.78)
    place("environment/gold_mine/gold_mine.png", (230, 825), "Gold mine - gold visual", 0.78)
    terrain_order = ["sand_00", "sand_04", "grass_00", "grass_05", "shallow_water_00", "sand_grass_transition", "sand_water_transition", "grass_sand_conn_07", "sand_water_conn_15", "grass_water_conn_01"]
    x = 455
    for idx, key in enumerate(terrain_order):
        p = runtime_dir / "terrain" / f"{key}.png"
        if not p.is_file():
            continue
        im = Image.open(p).convert("RGBA").resize((192, 96), Image.Resampling.NEAREST)
        y = 850 + (idx % 2) * 120
        x = 455 + (idx // 2) * 196
        sheet.paste(im, (x, y), im)
        draw.text((x + 4, y + 2), key, fill=(244, 230, 196), font=small)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")


def make_terrain_preview_sheet(runtime_dir: Path, out_path: Path, order: list[str]) -> None:
    tile_w, tile_h = 128, 64
    scale = 2
    cols = 8
    rows = math.ceil(len(order) / cols)
    margin = 12
    sheet = Image.new("RGB", (cols * (tile_w * scale + margin) + margin, rows * (tile_h * scale + 38) + margin), (36, 42, 45))
    draw = ImageDraw.Draw(sheet)
    font = load_font(14)
    for idx, key in enumerate(order):
        im = Image.open(runtime_dir / "terrain" / f"{key}.png").convert("RGBA").resize((tile_w * scale, tile_h * scale), Image.Resampling.NEAREST)
        x = margin + (idx % cols) * (tile_w * scale + margin)
        y = margin + (idx // cols) * (tile_h * scale + 38)
        sheet.paste(im, (x, y), im)
        draw.text((x + 2, y + tile_h * scale + 4), key, fill=(245, 228, 185), font=font)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")


def _terrain_type(i: int, j: int) -> str:
    """Mirror of Godot prototype _terrain_type: axis-aligned diagonal water/sand bands + grass."""
    if j <= -6 or j >= 9:
        return "water"
    if j <= -3:
        return "sand"
    return "grass"


def _terrain_tile_name(i: int, j: int) -> str:
    center = _terrain_type(i, j)
    if center == "water":
        variant = (((i % 4) + 4) % 4) * 4 + (((j % 4) + 4) % 4)
        return f"shallow_water_{variant:02d}"
    neighbor_offsets = [(-1, 0), (0, -1), (1, 0), (0, 1)]
    neighbor_types = [_terrain_type(i + di, j + dj) for di, dj in neighbor_offsets]
    if center == "sand":
        mask = 0
        for bit, ntype in enumerate(neighbor_types):
            if ntype == "water" and bit in (0, 1, 2, 3):
                # priority order: grass < sand < water; sand only blends toward water
                mask |= 1 << bit
        if mask:
            return f"sand_water_conn_{mask:02d}"
        variant = (((i % 4) + 4) % 4) * 4 + (((j % 4) + 4) % 4)
        return f"sand_{variant:02d}"
    # grass: blends toward water (higher) or sand (higher); generator field prevents both at once.
    water_mask = 0
    sand_mask = 0
    for bit, ntype in enumerate(neighbor_types):
        if ntype == "water":
            water_mask |= 1 << bit
        elif ntype == "sand":
            sand_mask |= 1 << bit
    if water_mask:
        return f"grass_water_conn_{water_mask:02d}"
    if sand_mask:
        return f"grass_sand_conn_{sand_mask:02d}"
    variant = (((i % 4) + 4) % 4) * 4 + (((j % 4) + 4) % 4)
    return f"grass_{variant:02d}"


def make_terrain_mosaic_check(runtime_dir: Path, out_path: Path) -> None:
    """Large-range stitched terrain inspection image using the same connection mapping as Godot."""
    tile_cache: dict[str, Image.Image] = {}
    radius = 10
    positions: list[tuple[int, int, int, str]] = []
    min_x = min_y = 10**9
    max_x = max_y = -10**9
    for i in range(-radius, radius + 1):
        for j in range(-radius, radius + 1):
            key = _terrain_tile_name(i, j)
            if key not in tile_cache:
                tile_cache[key] = Image.open(runtime_dir / "terrain" / f"{key}.png").convert("RGBA")
            cx = (i - j) * 64
            cy = (i + j) * 32
            x = cx - 64
            y = cy - 32
            min_x = min(min_x, x)
            min_y = min(min_y, y)
            max_x = max(max_x, x + 128)
            max_y = max(max_y, y + 64)
            positions.append((i + j, i, j, key))
    margin = 32
    header_h = 58
    width = max_x - min_x + margin * 2
    height = max_y - min_y + margin * 2 + header_h
    sheet = Image.new("RGB", (width, height), (31, 38, 41))
    draw = ImageDraw.Draw(sheet)
    font = load_font(17)
    small = load_font(12)
    draw.text((margin, 10), "REVIEW PREVIEW ONLY - terrain large-range stitch check (not runtime asset) | 21x21 cells | seamless topdown masters -> 2:1 tiles -> one-sided connection blending", fill=(246, 224, 168), font=font)
    draw.text((margin, 34), "Regions: top-right water band -> sand shore -> central grass -> bottom-left water band. Tiles selected by the same rule as Godot main.gd _terrain_tile_name().", fill=(196, 204, 194), font=small)
    offset_x = margin - min_x
    offset_y = header_h + margin - min_y
    for _, i, j, key in sorted(positions, key=lambda item: (item[0], item[1], item[2])):
        tile = tile_cache[key]
        x = offset_x + (i - j) * 64 - 64
        y = offset_y + (i + j) * 32 - 32
        sheet.paste(tile, (x, y), tile)
    draw.text((margin, height - 20), "Generated by tools/art_pipeline/atlas_builder/build_atlases.py from runtime/terrain tiles; not referenced by runtime_manifest.json.", fill=(190, 196, 184), font=small)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")


def make_terrain_topdown_masters_sheet(runtime_dir: Path, runtime_manifest: dict, out_path: Path) -> None:
    terrain = runtime_manifest["terrain"]
    masters = terrain.get("topdown_masters", {})
    width, height = 1440, 1020
    sheet = Image.new("RGB", (width, height), (36, 43, 47))
    draw = ImageDraw.Draw(sheet)
    font_title = load_font(21)
    font_h = load_font(16)
    font_s = load_font(12)
    draw.text((22, 12), "TERRAIN TOPDOWN MASTERS | seamless 512x512 procedural sources -> 2:1 isometric 128x64 tiles", fill=(246, 224, 168), font=font_title)
    draw.text((22, 42), "Each master is periodic (integer-frequency fields) so opposite edges wrap continuously; 4x4-cell macro samples provide 16 base variants per terrain.", fill=(196, 204, 194), font=font_s)
    cols_x = [24, 492, 960]
    for idx, (key, title) in enumerate((("sand", "SAND master (512x512)"), ("grass", "GRASS master (512x512)"), ("shallow_water", "SHALLOW WATER master (512x512)"))):
        x = cols_x[idx]
        draw.text((x, 68), title, fill=(243, 224, 180), font=font_h)
        entry = masters.get(key, {})
        rel = entry.get("path")
        src = runtime_dir / rel if rel else None
        if src and src.is_file():
            master = Image.open(src).convert("RGB")
            thumb = master.resize((420, 420), Image.Resampling.LANCZOS)
            sheet.paste(thumb, (x, 96))
            draw.rectangle((x, 96, x + 419, 96 + 419), outline=(96, 110, 112))
            # 2x2 tiled preview demonstrating wrap continuity
            draw.text((x, 528), "2x2 tiled wrap preview:", fill=(206, 214, 202), font=font_s)
            tile2 = master.resize((210, 210), Image.Resampling.LANCZOS)
            for ty in range(2):
                for tx in range(2):
                    sheet.paste(tile2, (x + tx * 210, 548 + ty * 210))
            draw.rectangle((x, 548, x + 419, 548 + 419), outline=(96, 110, 112))
        else:
            draw.text((x + 10, 110), f"MISSING: {rel}", fill=(255, 120, 110), font=font_h)
    draw.text((24, height - 18), "Review sheet only (not referenced by runtime_manifest.json). Runtime masters live under runtime/terrain_topdown/.", fill=(168, 178, 170), font=font_s)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")


def make_terrain_triple_junction_sample(runtime_dir: Path, runtime_manifest: dict, out_path: Path) -> None:
    terrain = runtime_manifest["terrain"]
    triple_key = terrain.get("triple_junction_tile", "triple_junction_sand_grass_water")
    triple_rel = terrain.get("tiles", {}).get(triple_key, {}).get("path")
    width, height = 900, 520
    sheet = Image.new("RGB", (width, height), (36, 43, 47))
    draw = ImageDraw.Draw(sheet)
    font_title = load_font(21)
    font_h = load_font(16)
    font_s = load_font(12)
    draw.text((22, 12), "THREE-TERRAIN JUNCTION SAMPLE | sand + grass + shallow water continuous blend", fill=(246, 224, 168), font=font_title)
    draw.text((22, 42), "Review sample: dedicated 128x64 triple-junction tile generated from the same seamless topdown masters with continuous sector masks (no hard outline).", fill=(196, 204, 194), font=font_s)
    if triple_rel and (runtime_dir / triple_rel).is_file():
        tile = Image.open(runtime_dir / triple_rel).convert("RGBA")
        big = tile.resize((512, 256), Image.Resampling.LANCZOS)
        sheet.paste(big, (30, 100), big)
        draw.text((30, 78), "triple_junction_sand_grass_water (128x64 shown at 4x)", fill=(243, 224, 180), font=font_h)
        # 3x3 junction context: surround the triple tile with base terrain samples in three directions.
        base_names = ["sand_00", "grass_00", "shallow_water_00"]
        for idx, key in enumerate(base_names):
            entry = terrain.get("tiles", {}).get(key, {})
            rel = entry.get("path")
            if not rel or not (runtime_dir / rel).is_file():
                continue
            t = Image.open(runtime_dir / rel).convert("RGBA").resize((128, 64), Image.Resampling.LANCZOS)
            x = 590 + (idx - 1) * 90
            y = 120 + idx * 80
            sheet.paste(t, (x, y), t)
            draw.text((x - 20, y + 70), key, fill=(210, 218, 206), font=font_s)
        draw.text((590, 90), "Base terrain masters for context:", fill=(243, 224, 180), font=font_h)
        # legend
        draw.line([(30, 390), (30, 410)], fill=(200, 180, 120), width=6)
        draw.text((46, 392), "sand sector", fill=(220, 220, 206), font=font_s)
        draw.line([(170, 390), (170, 410)], fill=(104, 140, 76), width=6)
        draw.text((186, 392), "grass sector", fill=(220, 220, 206), font=font_s)
        draw.line([(320, 390), (320, 410)], fill=(84, 150, 150), width=6)
        draw.text((336, 392), "shallow water sector", fill=(220, 220, 206), font=font_s)
    else:
        draw.text((30, 110), f"MISSING: {triple_rel}", fill=(255, 120, 110), font=font_h)
    draw.text((24, height - 20), "Review sheet only; runtime tile is included in terrain_atlas strip and tile_order.", fill=(168, 178, 170), font=font_s)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")


def make_environment_views_sheet(runtime_dir: Path, runtime_manifest: dict, out_path: Path) -> None:
    assets = runtime_manifest["assets"]
    asset_order = ["palm_tree", "desert_shrub", "rock", "berry_bush", "gold_mine"]
    titles = {
        "palm_tree": "NILE DATE PALM (2 variants) | trunk/canopy/shadow same anchor (192,392)",
        "desert_shrub": "DESERT SHRUB | natural stems + shaped leaves",
        "rock": "ROCK CLUSTER | weathered sandstone (natural obstacle)",
        "berry_bush": "BERRY BUSH | food visual (red/orange berries)",
        "gold_mine": "GOLD MINE | dark rock + quartz + gold nuggets/veins",
    }
    view_keys = ["front_orthographic", "side_orthographic", "top_plan", "material_detail"]
    row_h = 320
    width = 1780
    height = 90 + row_h * len(asset_order) + 30
    sheet = Image.new("RGB", (width, height), (36, 43, 47))
    draw = ImageDraw.Draw(sheet)
    font_title = load_font(23)
    font_h = load_font(16)
    font_s = load_font(12)
    draw.text((24, 14), "ENVIRONMENT / RESOURCE VIEWS | P06/P07/P08/P11 | M1B-R3-C | front / side / top + material detail", fill=(246, 224, 168), font=font_title)
    draw.text((24, 46), "Same original procedural models/materials as runtime sprites; 384x384 orthographic views; shadows separate; no external photos or textures embedded.", fill=(196, 204, 194), font=font_s)
    for row_idx, asset_name in enumerate(asset_order):
        y0 = 84 + row_idx * row_h
        asset = assets.get(asset_name, {})
        draw.rectangle((24, y0, width - 24, y0 + row_h - 14), fill=(43, 52, 56), outline=(82, 96, 98))
        draw.text((38, y0 + 8), titles.get(asset_name, asset_name), fill=(243, 224, 180), font=font_h)
        # left: hero sprite or variant previews
        if asset_name == "palm_tree":
            variants = asset.get("variants", {})
            for vi, (vk, box_x) in enumerate((("variant_a", 42), ("variant_b", 190))):
                entry = variants.get(vk, {})
                rel = entry.get("path")
                if rel and (runtime_dir / rel).is_file():
                    im = Image.open(runtime_dir / rel).convert("RGBA")
                    im.thumbnail((142, 210), Image.Resampling.LANCZOS)
                    sheet.paste(im, (box_x, y0 + 44), im)
                    draw.text((box_x + 6, y0 + 258), vk, fill=(206, 214, 202), font=font_s)
        else:
            entry = asset.get("sprite", {})
            rel = entry.get("path")
            if rel and (runtime_dir / rel).is_file():
                im = Image.open(runtime_dir / rel).convert("RGBA")
                im.thumbnail((190, 210), Image.Resampling.LANCZOS)
                px = 86 + (190 - im.width) // 2
                sheet.paste(im, (px, y0 + 42), im)
                draw.text((86, y0 + 258), "runtime sprite", fill=(206, 214, 202), font=font_s)
        # right: four views
        views = asset.get("views", {})
        for col, key in enumerate(view_keys):
            x0 = 350 + col * 352
            y0v = y0 + 38
            draw.rectangle((x0, y0v, x0 + 340, y0v + 244), fill=(36, 43, 47), outline=(84, 96, 98))
            draw.text((x0 + 6, y0v + 4), key, fill=(230, 230, 214), font=font_s)
            entry = views.get(key, {})
            rel = entry.get("path")
            if rel and (runtime_dir / rel).is_file():
                im = Image.open(runtime_dir / rel).convert("RGBA")
                im.thumbnail((330, 214), Image.Resampling.LANCZOS)
                px = x0 + (340 - im.width) // 2
                py = y0v + 24 + (214 - im.height) // 2
                sheet.paste(im, (px, py), im)
            if key == "material_detail":
                order = entry.get("material_order", [])
                if order:
                    draw.text((x0 + 6, y0v + 248), " / ".join(order[:5]), fill=(190, 200, 188), font=load_font(10))
                    if len(order) > 5:
                        draw.text((x0 + 6, y0v + 262), " / ".join(order[5:]), fill=(190, 200, 188), font=load_font(10))
    draw.text((24, height - 22), "Review sheet only; runtime references live under runtime/environment/. 4-8 full palm variants, roads/bridges/swamp are BACKLOG.", fill=(168, 178, 170), font=font_s)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")


def make_m1b_comparison_preview(
    render_dir: Path,
    m1b_reference_dir: Path,
    m1b_r_reference_dir: Path,
    out_path: Path,
) -> bool:
    """Compose M1B initial vs M1B-R review comparison; review-only, not a runtime asset."""
    m1b_files = {
        "idle": m1b_reference_dir / "villager_idle_NE_000.png",
        "walk": m1b_reference_dir / "villager_walk_NE_000.png",
        "town": m1b_reference_dir / "town_center_game.png",
    }
    m1b_r_files = {
        "idle": m1b_r_reference_dir / "units" / "egypt" / "age_01" / "villager" / "idle" / "idle_NE_000.png",
        "walk": m1b_r_reference_dir / "units" / "egypt" / "age_01" / "villager" / "walk" / "walk_NE_000.png",
        "town": m1b_r_reference_dir / "buildings" / "egypt" / "age_01" / "town_center" / "town_center_game.png",
    }
    missing = [str(p) for p in [*m1b_files.values(), *m1b_r_files.values()] if not p.is_file()]
    if missing:
        print("ATLAS_COMPARISON_SKIPPED missing=" + ",".join(missing), file=sys.stderr)
        return False
    font_title = load_font(20)
    font_label = load_font(15)
    font_small = load_font(12)
    width, height = 1040, 1220
    sheet = Image.new("RGB", (width, height), (39, 46, 49))
    draw = ImageDraw.Draw(sheet)
    draw.text((28, 16), "REVIEW ONLY - NOT RUNTIME ASSET | M1B initial vs M1B-R", fill=(246, 224, 168), font=font_title)
    draw.text((28, 44), "M1B initial: re-rendered from git 0f3d8d3 scripts for comparison (original M1B binaries overwritten/unrecoverable)", fill=(205, 208, 196), font=font_small)
    draw.text((28, 60), "M1B-R: from read-only m1-p0-egypt-art-20261221 runtime", fill=(205, 208, 196), font=font_small)
    columns = [("M1B initial (reconstructed reference)", m1b_files, 28), ("M1B-R (read-only prior evidence)", m1b_r_files, 536)]
    row_specs = [("idle", "Villager | NE Idle f0", 112, 256), ("walk", "Villager | NE Walk f0", 414, 256), ("town", "Town Center | game view 45/30", 716, 400)]
    for col_title, files, col_x in columns:
        draw.text((col_x, 78), col_title, fill=(243, 224, 180), font=font_label)
        for key, label, y, size in row_specs:
            im = Image.open(files[key]).convert("RGBA")
            im = im.resize((size, size), Image.Resampling.LANCZOS)
            box = (col_x, y + 22, col_x + size, y + 22 + size)
            draw.rectangle((box[0] - 2, box[1] - 2, box[2] + 1, box[3] + 1), fill=(49, 58, 61), outline=(88, 100, 102))
            sheet.paste(im, (box[0], box[1]), im)
            draw.text((col_x, y), label, fill=(230, 232, 220), font=font_small)
    draw.text((28, height - 34), "Review artifact only; not referenced by runtime_manifest.json and not part of M1B/M1B-R runtime assets.", fill=(190, 196, 184), font=font_small)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")
    return True


def make_team_mask_regions(runtime_dir: Path, runtime_manifest: dict, out_path: Path) -> dict:
    """Compose the local Team Color Mask silhouette from runtime idle front (S) and back (N) frames."""
    frames = runtime_manifest["assets"]["villager"]["runtime_frames"]["idle"]
    panels = []
    for direction in ("S", "N"):
        mask_rel = frames[direction][2]["mask_texture"]
        img = Image.open(runtime_dir / mask_rel).convert("RGBA").resize((512, 512), Image.Resampling.LANCZOS)
        tinted = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        source = img.getdata()
        out_pixels = []
        for r, g, b, a in source:
            if a <= 4:
                out_pixels.append((0, 0, 0, 0))
            else:
                # Soft red team-cloth tint preserving the mask silhouette alpha.
                out_pixels.append((214, 74, 68, a))
        tinted.putdata(out_pixels)
        panels.append(tinted)
    canvas = Image.new("RGBA", (1024, 512), (0, 0, 0, 0))
    canvas.alpha_composite(panels[0], (0, 0))
    canvas.alpha_composite(panels[1], (512, 0))
    ensure_parent(out_path)
    canvas.save(out_path, format="PNG", optimize=False)
    return {
        "path": out_path.relative_to(runtime_dir).as_posix(),
        "sha256": sha256_file(out_path),
        "bytes": out_path.stat().st_size,
        "canvas": [1024, 512],
        "generated_by": "atlas_builder",
        "description": "Local Team Color Mask regions: left = front (S), right = back (N), idle frame 2. Only narrow fitted cloth bands are masked.",
    }


def make_orientation_reference(runtime_dir: Path, runtime_manifest: dict, config: dict, out_path: Path) -> None:
    """Review-only visual proof of logical i/j axes, screen compass, 8 arrow directions and 8-dir renders."""
    width, height = 1600, 1120
    sheet = Image.new("RGB", (width, height), (36, 43, 47))
    draw = ImageDraw.Draw(sheet)
    font_title = load_font(26)
    font_h = load_font(19)
    font_m = load_font(15)
    font_s = load_font(12)
    font_tiny = load_font(11)
    draw.text((32, 18), "ORIENTATION REFERENCE | M1B-R3-A | logical grid -> Blender world -> screen (y down)", fill=(246, 224, 168), font=font_title)
    draw.text(
        (32, 56),
        "world_mapping: blender_x = grid_j, blender_y = grid_i | screen_x = origin_x + (di-dj)*64, screen_y = origin_y + (di+dj)*32 | model forward = local +Y",
        fill=(203, 210, 200),
        font=font_m,
    )
    draw.text(
        (32, 78),
        "Verified by real orthographic Yaw 45 / Elev 30 camera projection (world_to_camera_view, tolerance <= 0.5 deg). N sees back, S sees front, E faces right, W faces left.",
        fill=(203, 210, 200),
        font=font_s,
    )

    # Panel 1: logical grid axes i/j projected through the 2:1 isometric formula.
    draw.rectangle((32, 112, 392, 492), fill=(43, 52, 56), outline=(82, 96, 98))
    draw.text((46, 122), "1) LOGICAL GRID AXES (i, j)", fill=(243, 224, 180), font=font_h)
    origin_axis = (150, 380)
    for i in range(-2, 3):
        for j in range(-2, 3):
            cx = origin_axis[0] + (i - j) * 38
            cy = origin_axis[1] + (i + j) * 19
            pts = [(cx, cy - 19), (cx + 38, cy), (cx, cy + 19), (cx - 38, cy), (cx, cy - 19)]
            draw.line(pts, fill=(74, 90, 94), width=1)
    tip_i = (origin_axis[0] + 2 * 38, origin_axis[1] + 2 * 19)
    tip_j = (origin_axis[0] - 2 * 38, origin_axis[1] + 2 * 19)
    draw.line([origin_axis, tip_i], fill=(255, 196, 84), width=4)
    draw.line([origin_axis, tip_j], fill=(108, 196, 255), width=4)
    draw.ellipse((origin_axis[0] - 5, origin_axis[1] - 5, origin_axis[0] + 5, origin_axis[1] + 5), fill=(255, 90, 180))
    draw.text((tip_i[0] - 66, tip_i[1] + 4), "+i  grid (+1, 0)\n     screen (+64, +32)\n     toward S / front-right", fill=(255, 214, 130), font=font_tiny)
    draw.text((46, 300), "origin (0,0)", fill=(255, 130, 200), font=font_tiny)
    draw.line([(46, 320), (origin_axis[0] - 6, origin_axis[1] - 4)], fill=(255, 130, 200), width=1)
    draw.text((46, 404), "+j  grid (0, +1) -> screen (-64, +32)", fill=(150, 214, 255), font=font_s)
    draw.text((46, 446), "N = (-1,-1) -> world (-1,-1) -> screen (0,-1) up", fill=(200, 206, 196), font=font_s)
    draw.text((46, 466), "S = (+1,+1) -> world (+1,+1) -> screen (0,+1) down", fill=(200, 206, 196), font=font_s)

    # Panel 2: standard screen compass + 8 projected direction arrows.
    draw.rectangle((410, 112, 770, 492), fill=(43, 52, 56), outline=(82, 96, 98))
    draw.text((424, 122), "2) SCREEN COMPASS + 8 PROJECTED DIRECTIONS", fill=(243, 224, 180), font=font_h)
    center = (590, 310)
    radius = 118
    draw.ellipse((center[0] - radius, center[1] - radius, center[0] + radius, center[1] + radius), outline=(92, 106, 108), width=2)
    draw.line([(center[0] - radius, center[1]), (center[0] + radius, center[1])], fill=(70, 84, 88), width=1)
    draw.line([(center[0], center[1] - radius), (center[0], center[1] + radius)], fill=(70, 84, 88), width=1)
    draw.text((424, 462), "screen compass: up = N, right = E, down = S, left = W", fill=(190, 200, 186), font=font_s)
    table = config["direction_table"]
    for direction in config["directions"]:
        sx, sy = table[direction]["screen_unit_vector"]
        tip = (center[0] + sx * (radius - 18), center[1] + sy * (radius - 18))
        draw.line([center, tip], fill=(255, 196, 84), width=3)
        draw.ellipse((tip[0] - 4, tip[1] - 4, tip[0] + 4, tip[1] + 4), fill=(255, 224, 150))
        lx = center[0] + sx * (radius + 8)
        ly = center[1] + sy * (radius + 8)
        anchor_shift = -12 if direction in ("E", "NE", "SE") else (-30 if direction == "W" else -12)
        if direction in ("NW", "SW"):
            anchor_shift = -26
        draw.text((lx + anchor_shift, ly - 7), direction, fill=(245, 231, 200), font=font_m)

    # Panel 3: structured direction table (grid -> world -> screen).
    draw.rectangle((788, 112, 1568, 492), fill=(43, 52, 56), outline=(82, 96, 98))
    draw.text((802, 122), "3) SINGLE-SOURCE DIRECTION TABLE (config v2)", fill=(243, 224, 180), font=font_h)
    xcols = [802, 868, 1000, 1140, 1240]
    headers = ["dir", "grid (di,dj)", "world (dx,dy)", "screen unit", "pose seen"]
    for x, h in zip(xcols, headers):
        draw.text((x, 154), h, fill=(210, 216, 202), font=font_m)
    pose_hint = {"N": "back", "NE": "back-right", "E": "right side", "SE": "front-right", "S": "front", "SW": "front-left", "W": "left side", "NW": "back-left"}
    for idx, direction in enumerate(config["directions"]):
        entry = table[direction]
        y = 184 + idx * 34
        draw.line([(802, y - 4), (1554, y - 4)], fill=(60, 72, 76), width=1)
        draw.text((802, y), direction, fill=(246, 224, 168), font=font_m)
        draw.text((868, y), f"({entry['grid_vector'][0]:+d},{entry['grid_vector'][1]:+d})", fill=(230, 232, 220), font=font_m)
        draw.text((1000, y), f"({entry['blender_world_vector'][0]:+.0f},{entry['blender_world_vector'][1]:+.0f})", fill=(230, 232, 220), font=font_m)
        draw.text((1140, y), f"({entry['screen_unit_vector'][0]:+.4f}, {entry['screen_unit_vector'][1]:+.4f})", fill=(230, 232, 220), font=font_m)
        draw.text((1284, y), pose_hint[direction], fill=(190, 200, 186), font=font_m)
    validation = runtime_manifest.get("direction_validation", {})
    draw.text(
        (802, 462),
        f"projection: max angle error = {validation.get('max_angle_error_deg', 'n/a')} deg | tolerance = {validation.get('tolerance_deg', 'n/a')} deg | pass = {validation.get('pass', 'n/a')}",
        fill=(160, 214, 170),
        font=font_s,
    )

    # Panel 4: eight rendered idle frames in the exact N..NW order.
    draw.text((32, 512), "4) RENDERED IDLE FRAMES | exact order N, NE, E, SE, S, SW, W, NW | same model / camera / anchor (128, 208)", fill=(243, 224, 180), font=font_h)
    frames = runtime_manifest["assets"]["villager"]["runtime_frames"]["idle"]
    cell = 172
    gap = 12
    start_x = 32
    card_y = 548
    for idx, direction in enumerate(config["directions"]):
        x = start_x + idx * (cell + gap)
        draw.rectangle((x, card_y, x + cell, card_y + cell + 46), fill=(45, 55, 59), outline=(86, 100, 102))
        frame_rel = frames[direction][2]["texture"]
        im = Image.open(runtime_dir / frame_rel).convert("RGBA").resize((cell - 8, cell - 8), Image.Resampling.LANCZOS)
        sheet.paste(im, (x + 4, card_y + 4), im)
        draw.text((x + 8, card_y + cell - 2), direction, fill=(246, 224, 168), font=font_h)
        draw.text((x + 54, card_y + cell + 3), pose_hint[direction], fill=(200, 206, 196), font=font_s)
    draw.text((32, 796), "Visual checks: N row = back of headcloth / back of kilt / basket on visible side; S row = face, usekh collar and blue front panel; E faces screen right; W faces screen left.", fill=(210, 216, 202), font=font_m)
    draw.text((32, 824), "Reference images (Egypt atlas PNGs, image2.jpg) informed palette and Age I linen/sandals/collar/tool identity only; no image pixels are loaded, copied or embedded in any generated frame.", fill=(170, 180, 172), font=font_s)
    draw.text((32, 846), "Review artifact only. Runtime frames live under runtime/units/egypt/age_01/villager/ and runtime/atlases/; this sheet is not referenced by runtime_manifest.json.", fill=(170, 180, 172), font=font_s)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")


def make_villager_views_sheet(runtime_dir: Path, runtime_manifest: dict, out_path: Path) -> None:
    """Compose M1B-R4-A P01/P14/P15 delivery and diagnostic views into one review sheet."""
    views = runtime_manifest["assets"]["villager"].get("views", {})
    width, height = 1760, 1880
    sheet = Image.new("RGB", (width, height), (36, 43, 47))
    draw = ImageDraw.Draw(sheet)
    font_title = load_font(25)
    font_h = load_font(18)
    font_m = load_font(14)
    font_s = load_font(12)
    draw.text((24, 16), "EGYPT AGE I VILLAGER | P01 / P14 / P15 DELIVERY VIEWS | M1B-R4-A HIGH-DETAIL SAMPLE", fill=(246, 224, 168), font=font_title)
    draw.text((24, 52), "Original A-Pose model: Subdivision/Bevel/Solidify/Cloth/Curve workflow, 28-bone rig, UVMap, 22 image-textured PBR materials; runtime frames use the exact same model and materials.", fill=(205, 212, 200), font=font_m)

    def place_view(key: str, box: tuple[int, int, int, int], label: str, bg=(44, 54, 58)) -> None:
        x0, y0, w, h = box
        draw.rectangle((x0, y0, x0 + w, y0 + h), fill=bg, outline=(84, 96, 98))
        entry = views.get(key, {})
        rel = entry.get("path") if isinstance(entry, dict) else None
        if rel and (runtime_dir / rel).is_file():
            im = Image.open(runtime_dir / rel).convert("RGBA")
            im.thumbnail((w - 8, h - 28), Image.Resampling.LANCZOS)
            px = x0 + (w - im.width) // 2
            py = y0 + 26 + (h - 28 - im.height) // 2
            sheet.paste(im, (px, py), im)
        else:
            draw.text((x0 + 10, y0 + 30), f"MISSING: {rel}", fill=(255, 120, 110), font=font_m)
        draw.rectangle((x0, y0, x0 + w, y0 + 24), fill=(36, 43, 47))
        draw.text((x0 + 6, y0 + 4), label, fill=(240, 228, 190), font=font_s)

    row1 = [
        ("front_orthographic", "A-Pose FRONT (local +Y)"),
        ("back_orthographic", "A-Pose BACK"),
        ("left_orthographic", "A-Pose LEFT (character +X)"),
        ("right_orthographic", "A-Pose RIGHT (character -X)"),
    ]
    for idx, (key, label) in enumerate(row1):
        place_view(key, (24 + idx * 424, 86, 410, 412), label)

    row2 = [
        ("head_face_detail", "Head / face detail"),
        ("hand_detail", "Right hand + folk grip detail"),
        ("collar_detail", "Four-layer usekh collar + beads"),
        ("tool_basket_detail", "Isolated hoe + woven basket"),
    ]
    for idx, (key, label) in enumerate(row2):
        place_view(key, (24 + idx * 424, 514, 410, 386), label)

    row3 = [
        ("wireframe_front", "UV-carrying source-part clay + wireframe | front"),
        ("wireframe_game", "Wireframe | fixed game camera"),
        ("game_view_pose", "Fixed game view | Yaw45/Elev30 | idle NE f0"),
        ("team_mask_regions", "Local Team Color Mask | front (S) / back (N)"),
    ]
    for idx, (key, label) in enumerate(row3):
        place_view(key, (24 + idx * 424, 916, 410, 386), label, bg=(52, 42, 42) if key == "team_mask_regions" else (44, 54, 58))

    row4_y = 1318
    place_view("material_palette", (24, row4_y, 500, 510), "Material palette | 16 textured materials")
    notes_x, notes_w = 548, 1188
    draw.rectangle((notes_x, row4_y, notes_x + notes_w, row4_y + 510), fill=(43, 52, 56), outline=(82, 96, 98))
    draw.text((notes_x + 18, row4_y + 14), "DELIVERY NOTES (P0 PROVISIONAL / IN_REVIEW)", fill=(243, 224, 180), font=font_h)
    geom = runtime_manifest["assets"]["villager"].get("geometry_summary", {})
    notes = [
        "Workflow: high-detail Subdivision Surface + Bevel + Solidify + folded cloth grids + Blender Curve ropes/lashings.",
        f"Geometry: {geom.get('total_final_vertices', '?')} final vertices / {geom.get('total_final_triangles', '?')} triangles; {geom.get('source_part_count', '?')} tracked source/template parts.",
        "Rig: 28 bones = 16 core locomotion/arm/hand/leg bones + 10 individual finger bones + 2 cloth helper bones.",
        "UV: every rendered mesh has UVMap; reported body/team loop coverage is 100%.",
        "Materials: 22 original Style Kit material recipes; each uses BaseColor + Roughness + Normal + AO Image Texture nodes.",
        "Clothing & props: fitted striped headcloth (cap, drape, lappets, knot/tails), four usekh bands + amber/blue/red beads,",
        "pleated linen kilt with wrap/front and decorated front panel, strapped sandals, woven basket with real warp/weft and hoe.",
        "Team Color Mask: headband, waist sash, hanging side sash/tail, left upper arm band and right wrist band only.",
        "Mask budget: 3%-10% per frame (not relaxed); skin, linen, metal, wood and eyes retain natural colors.",
        "Animations (P0 PROVISIONAL): Idle 8f @8 FPS, Walk 10f @10 FPS, Gather 8f @8 FPS, Build 8f @8 FPS; all 8 directions.",
        "Canvas 256x256, anchor (128, 208), visible height 128-160 px, transparent RGBA, no crop.",
        "Backlog / not delivered: final art sign-off, production texture compression, Attack/Hurt/Death action set, final frame rates.",
    ]
    for idx, line in enumerate(notes):
        draw.text((notes_x + 18, row4_y + 58 + idx * 35), line, fill=(206, 214, 202), font=font_s)
    draw.text((24, height - 28), "Review sheet only; generated from the same exported runtime model/materials. No reference-image or AI pixels are embedded.", fill=(170, 180, 172), font=font_s)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")


def make_material_texture_board(render_dir: Path, draft: dict, out_path: Path) -> dict:
    """Render a labelled BaseColor/Roughness/Normal/AO contact sheet from the Texture Manifest."""
    style = draft.get("assets", {}).get("villager", {}).get("style_kit", {})
    manifest_rel = style.get("texture_manifest", {}).get("path", "textures/texture_manifest.json")
    manifest_path = render_dir / manifest_rel
    if not manifest_path.is_file():
        print(f"MATERIAL_BOARD_SKIPPED missing={manifest_path}", file=sys.stderr)
        return {"written": False, "missing": str(manifest_path)}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    materials = manifest.get("materials", {})
    keys = list(materials.keys())
    cell = 128
    cell_gap = 6
    label_h = 26
    row_h = cell + label_h + 20
    margin = 18
    two_materials_w = 8 * (cell + cell_gap)
    width = margin * 2 + two_materials_w
    header_h = 96
    height = header_h + math.ceil(len(keys) / 2.0) * row_h + 54
    sheet = Image.new("RGB", (width, height), (35, 42, 46))
    draw = ImageDraw.Draw(sheet)
    draw.text((margin, 16), "M1B-R4-A STYLE KIT | ORIGINAL PROCEDURAL PBR TEXTURE BOARD", fill=(246, 224, 168), font=load_font(24))
    draw.text((margin, 50), f"{len(keys)} materials × 4 maps = {len(keys) * 4} textures | {manifest.get('texture_size_px', '?')}×{manifest.get('texture_size_px', '?')} px | BaseColor / Roughness / Normal / AO", fill=(205, 212, 200), font=load_font(14))
    draw.text((margin, 72), "Original project-authored deterministic procedural synthesis. No external, downloaded, AI-generated, or reference-image pixels used.", fill=(205, 212, 200), font=load_font(13))
    map_names = ["basecolor", "roughness", "normal", "ao"]
    map_titles = ["BaseColor", "Roughness", "Normal", "AO"]
    for mat_idx, key in enumerate(keys):
        row = mat_idx // 2
        pair = mat_idx % 2
        x0 = margin + pair * 4 * (cell + cell_gap)
        y0 = header_h + row * row_h
        entry = materials[key]
        draw.text((x0, y0), f"{key} | {entry.get('display_name', key)} | image nodes={entry.get('image_texture_node_count', 4)}", fill=(240, 228, 190), font=load_font(12))
        for j, map_name in enumerate(map_names):
            map_info = entry.get(map_name, {})
            map_rel = map_info.get("path", "")
            map_path = render_dir / map_rel
            x = x0 + j * (cell + cell_gap)
            y = y0 + label_h
            draw.rectangle((x - 1, y - 1, x + cell, y + cell), fill=(46, 55, 59), outline=(86, 98, 101))
            if map_path.is_file():
                with Image.open(map_path) as tex:
                    sheet.paste(tex.convert("RGB").resize((cell, cell), Image.Resampling.LANCZOS), (x, y))
            draw.text((x + 3, y + cell + 3), map_titles[j], fill=(190, 201, 194), font=load_font(10))
    draw.text((margin, height - 34), "All maps are generated into the external evidence directory only; repository contains text generators/configuration, not binary textures.", fill=(170, 180, 172), font=load_font(12))
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")
    return {"written": True, "path": out_path.relative_to(render_dir).as_posix(), "size": [width, height], "materials": len(keys)}


def make_uv_wireframe_sheet(render_dir: Path, runtime_dir: Path, runtime_manifest: dict, out_path: Path) -> dict:
    """Compose wireframe diagnostic renders and the exported UV layout."""
    views = runtime_manifest["assets"]["villager"].get("views", {})
    uv_json_path = render_dir / "sources" / "villager_uv_layout.json"
    width, height = 1340, 1760
    sheet = Image.new("RGB", (width, height), (35, 42, 46))
    draw = ImageDraw.Draw(sheet)
    draw.text((20, 14), "M1B-R4-A VILLAGER | WIREFRAME + UV LAYOUT DIAGNOSTIC", fill=(246, 224, 168), font=load_font(22))
    draw.text((20, 44), "Top: source-part clay + wireframe (front / game camera). Bottom: every rendered mesh carries UVMap; tiled raw-UV view (u,v mod 1).", fill=(205, 212, 200), font=load_font(13))
    panel = 620
    top_y = 78
    for idx, key in enumerate(("wireframe_front", "wireframe_game")):
        rel = views.get(key, {}).get("path")
        x = 30 + idx * 650
        draw.rectangle((x, top_y, x + panel, top_y + panel), fill=(25, 31, 34), outline=(86, 98, 101))
        if rel and (runtime_dir / rel).is_file():
            im = Image.open(runtime_dir / rel).convert("RGBA")
            im.thumbnail((panel - 8, panel - 8), Image.Resampling.LANCZOS)
            sheet.paste(im, (x + (panel - im.width) // 2, top_y + (panel - im.height) // 2), im)
        else:
            draw.text((x + 12, top_y + 12), f"MISSING {rel}", fill=(255, 120, 110), font=load_font(14))
        draw.rectangle((x, top_y, x + 260, top_y + 24), fill=(35, 42, 46))
        draw.text((x + 6, top_y + 4), key, fill=(240, 228, 190), font=load_font(12))

    uv_x, uv_y, uv_size = 170, 720, 1000
    draw.rectangle((uv_x, uv_y, uv_x + uv_size, uv_y + uv_size), fill=(23, 29, 32), outline=(92, 105, 108))
    draw.text((uv_x + 10, uv_y + 8), "UVMap layout | body (warm) / team cloth (red) | raw UV wrapped into [0,1)", fill=(235, 226, 190), font=load_font(13))
    uv_summary = {"available": False, "components": {}}
    if uv_json_path.is_file():
        uv_data = json.loads(uv_json_path.read_text(encoding="utf-8"))
        uv_summary["available"] = True
        for comp, color in (("body", (225, 203, 156)), ("team", (225, 92, 78))):
            edges = uv_data.get("components", {}).get(comp, {}).get("exported_edges", [])
            uv_summary["components"][comp] = len(edges)
            for edge in edges:
                try:
                    (u0, v0), (u1, v1) = edge
                    p0 = (uv_x + int((float(u0) % 1.0) * (uv_size - 1)), uv_y + int((1.0 - (float(v0) % 1.0)) * (uv_size - 1)))
                    p1 = (uv_x + int((float(u1) % 1.0) * (uv_size - 1)), uv_y + int((1.0 - (float(v1) % 1.0)) * (uv_size - 1)))
                    draw.line((p0[0], p0[1], p1[0], p1[1]), fill=color, width=1)
                except (TypeError, ValueError):
                    continue
    else:
        draw.text((uv_x + 12, uv_y + 46), "MISSING sources/villager_uv_layout.json", fill=(255, 120, 110), font=load_font(14))
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")
    return {"written": uv_json_path.is_file(), "size": [width, height], "uv_edges": uv_summary}


def _composite_team_mask_rgba(base_path: Path, mask_path: Path, team_rgb: tuple[int, int, int]) -> Image.Image:
    base = Image.open(base_path).convert("RGBA")
    mask = Image.open(mask_path).convert("RGBA")
    if mask.size != base.size:
        mask = mask.resize(base.size, Image.Resampling.LANCZOS)
    bp = list(base.getdata())
    mp = list(mask.getdata())
    out = []
    tr, tg, tb = team_rgb
    for (r, g, b, a), (_mr, _mg, _mb, ma) in zip(bp, mp):
        if ma <= 4:
            out.append((r, g, b, a))
            continue
        lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
        factor = 0.50 + max(0.0, min(0.58, lum)) * 1.02
        nr = max(0, min(255, int(round(tr * factor))))
        ng = max(0, min(255, int(round(tg * factor))))
        nb = max(0, min(255, int(round(tb * factor))))
        mf = ma / 255.0
        out.append((int(r * (1.0 - mf) + nr * mf), int(g * (1.0 - mf) + ng * mf), int(b * (1.0 - mf) + nb * mf), a))
    result = Image.new("RGBA", base.size, (0, 0, 0, 0))
    result.putdata(out)
    return result


def make_game_closeup_2x(render_dir: Path, runtime_dir: Path, runtime_manifest: dict, config: dict, out_path: Path) -> dict:
    """Compose a 2x review close-up from an actual runtime idle frame + local Team mask."""
    frames = runtime_manifest["assets"]["villager"].get("runtime_frames", {}).get("idle", {}).get("NE", [])
    if not frames:
        print("CLOSEUP_2X_SKIPPED missing idle NE frame", file=sys.stderr)
        return {"written": False}
    frame = frames[0]
    beauty_path = runtime_dir / frame["texture"]
    mask_path = runtime_dir / frame["mask_texture"]
    blue_hex = str(config.get("team_colors", {}).get("blue", "#3F8CFF")).lstrip("#")
    blue_rgb = tuple(int(blue_hex[i:i + 2], 16) for i in (0, 2, 4))
    sprite = _composite_team_mask_rgba(beauty_path, mask_path, blue_rgb).resize((512, 512), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (900, 760), (33, 40, 44))
    draw = ImageDraw.Draw(canvas)
    draw.text((28, 18), "M1B-R4-A | 2× GAME CLOSE-UP | IDLE NE f0 (blue team mask)", fill=(246, 224, 168), font=load_font(22))
    draw.text((28, 50), "Runtime frame from the same 256×256 sprite atlas, shown at 2× on a neutral review plate. Review only, not runtime asset.", fill=(205, 212, 200), font=load_font(13))
    shadow = Image.new("RGBA", (560, 170), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.ellipse((42, 34, 518, 142), fill=(8, 10, 12, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    canvas_rgba = canvas.convert("RGBA")
    canvas_rgba.alpha_composite(shadow, (170, 545))
    canvas_rgba.alpha_composite(sprite, (194, 130))
    canvas = canvas_rgba.convert("RGB")
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((194, 130, 706, 642), outline=(92, 105, 108), width=2)
    draw.text((28, 704), "Local mask: headband + waist sash + hanging sash + left arm band + right wrist band. Skin/linen/metal/wood stay natural.", fill=(190, 201, 194), font=load_font(13))
    ensure_parent(out_path)
    canvas.save(out_path, format="PNG")
    return {"written": True, "size": [900, 760], "source_frame": frame["texture"]}


def make_m1b_r3e_vs_r4a_comparison(render_dir: Path, reference_runtime_dir: Path, out_path: Path) -> dict:
    """Compose REVIEW-ONLY same-angle comparison against the read-only M1B-R3-E runtime."""
    runtime_dir = render_dir / "runtime"
    pairs = [
        ("R3-E A-Pose front", reference_runtime_dir / "villager_views" / "front_orthographic.png", runtime_dir / "villager_views" / "front_orthographic.png"),
        ("R3-E game NE idle f0", reference_runtime_dir / "units" / "egypt" / "age_01" / "villager" / "idle" / "idle_NE_000.png", runtime_dir / "units" / "egypt" / "age_01" / "villager" / "idle" / "idle_NE_000.png"),
    ]
    missing = [str(p) for _, old, new in pairs for p in (old, new) if not p.is_file()]
    if missing:
        print("R3E_VS_R4A_SKIPPED missing=" + ",".join(missing[:4]), file=sys.stderr)
        return {"written": False, "missing": missing}
    width, height = 1640, 1580
    sheet = Image.new("RGB", (width, height), (35, 42, 46))
    draw = ImageDraw.Draw(sheet)
    draw.text((24, 16), "REVIEW ONLY — NOT RUNTIME ASSET | M1B-R3-E vs M1B-R4-A (same camera angles)", fill=(246, 224, 168), font=load_font(23))
    draw.text((24, 50), "Read-only prior runtime vs current runtime. Comparison is manual review aid; it is never referenced by runtime_manifest.json.", fill=(205, 212, 200), font=load_font(13))
    positions = [(24, 92), (832, 92), (24, 842), (832, 842)]
    sizes = [(760, 710), (760, 710), (760, 700), (760, 700)]
    for idx, ((label, old_path, new_path), (x, y), (w, h)) in enumerate(zip(pairs * 2, positions, sizes)):
        # First two panels: top row old/new front; last two: bottom row old/new game.
        pair_idx = idx // 2
        use_new = idx % 2 == 1
        _, old_p, new_p = pairs[pair_idx]
        img_path = new_p if use_new else old_p
        tag = "M1B-R4-A (current)" if use_new else "M1B-R3-E (read-only prior)"
        draw.rectangle((x, y, x + w, y + h), fill=(44, 54, 58), outline=(86, 98, 101))
        im = Image.open(img_path).convert("RGBA")
        im.thumbnail((w - 12, h - 34), Image.Resampling.LANCZOS)
        sheet.paste(im, (x + (w - im.width) // 2, y + 28 + (h - 34 - im.height) // 2), im)
        draw.rectangle((x, y, x + w, y + 26), fill=(35, 42, 46))
        draw.text((x + 6, y + 5), f"{pairs[pair_idx][0]} | {tag}", fill=(240, 228, 190), font=load_font(13))
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")
    return {"written": True, "size": [width, height], "reference_runtime": str(reference_runtime_dir)}


def _tint_mask_panel(mask_img: Image.Image, size: tuple[int, int], color: tuple[int, int, int]) -> Image.Image:
    panel = Image.new("RGBA", size, (0, 0, 0, 0))
    img = mask_img.convert("RGBA").resize(size, Image.Resampling.LANCZOS)
    pixels = []
    for _r, _g, _b, a in img.getdata():
        pixels.append((0, 0, 0, 0) if a <= 4 else (color[0], color[1], color[2], a))
    panel.putdata(pixels)
    return panel


def make_town_breakdown_sheet(runtime_dir: Path, runtime_manifest: dict, out_path: Path) -> dict:
    """Compose the six subsystem breakdown renders into one labelled review sheet."""
    town_views = runtime_manifest["assets"]["town_center"]["views"]
    breakdown = town_views["breakdown"]
    groups = breakdown.get("groups", [])
    labels = {
        "walls": "1) WALLS + CORNER TOWERS + COURTYARD FLOOR",
        "gate": "2) GATE + DOORS + STEPS + FLAGPOLES",
        "main_hall": "3) MAIN HALL + UPPER ROOF ROOM",
        "roof_beams": "4) PALM ROOF BEAMS / BEAM ENDS",
        "awning": "5) PORCH POSTS + STRIPED AWNING",
        "props": "6) COURTYARD PROPS (JARS / BASKETS / SACKS / CRATE)",
    }
    panel = 640
    width, height = 1920, 1360
    sheet = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    font_title = load_font(22)
    font_label = load_font(16)
    font_small = load_font(12)
    draw.text((20, 12), "TOWN CENTER STRUCTURE BREAKDOWN | P03 | M1B-R3-B | review-only, same model/materials, each subsystem rendered independently", fill=(246, 224, 168), font=font_title)
    raw_panels = breakdown.get("raw_panels", {})
    for idx, group in enumerate(groups[:6]):
        col = idx % 3
        row = idx // 3
        x0 = col * panel
        y0 = 44 + row * (panel + 14)
        draw.rectangle((x0, y0, x0 + panel - 1, y0 + panel + 12), fill=(45, 55, 59), outline=(84, 96, 98))
        draw.text((x0 + 10, y0 + 6), labels.get(group, group).upper(), fill=(243, 224, 180), font=font_label)
        entry = raw_panels.get(group, {})
        rel = entry.get("path")
        img_path = runtime_dir / rel if rel else None
        if img_path and img_path.is_file():
            im = Image.open(img_path).convert("RGBA")
            im.thumbnail((panel - 12, panel - 32), Image.Resampling.LANCZOS)
            px = x0 + (panel - im.width) // 2
            py = y0 + 28 + (panel - 28 - im.height) // 2
            sheet.paste(im, (px, py), im)
        else:
            draw.text((x0 + 16, y0 + 80), f"MISSING PANEL: {rel}", fill=(255, 120, 110), font=font_label)
    draw.text((20, height - 20), "Breakdown is a review artifact only; runtime game sprite remains a single normal-state sprite. Logic footprint UNSET.", fill=(190, 196, 184), font=font_small)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")
    return {"path": out_path.relative_to(runtime_dir).as_posix(), "sha256": sha256_file(out_path), "bytes": out_path.stat().st_size}


def make_town_team_mask_regions(runtime_dir: Path, render_dir: Path, runtime_manifest: dict, out_path: Path) -> dict:
    """Compose game-view + front-elevation mask-only panels (gate banners only)."""
    town = runtime_manifest["assets"]["town_center"]
    game_mask_rel = town["mask"]["path"]
    game_mask = Image.open(runtime_dir / game_mask_rel).convert("RGBA")
    front_mask_path = render_dir / "raw" / "buildings" / "egypt" / "age_01" / "town_center" / "town_center_mask_front_orthographic.png"
    front_mask = Image.open(front_mask_path).convert("RGBA") if front_mask_path.is_file() else Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    canvas = Image.new("RGBA", (1024, 512), (0, 0, 0, 0))
    canvas.alpha_composite(_tint_mask_panel(game_mask, (512, 512), (214, 74, 68)), (0, 0))
    canvas.alpha_composite(_tint_mask_panel(front_mask, (512, 512), (214, 74, 68)), (512, 0))
    ensure_parent(out_path)
    canvas.save(out_path, format="PNG", optimize=False)
    return {
        "path": out_path.relative_to(runtime_dir).as_posix(),
        "sha256": sha256_file(out_path),
        "bytes": out_path.stat().st_size,
        "canvas": [1024, 512],
        "generated_by": "atlas_builder",
        "description": "Local Team Color Mask regions: left = game view (45/30), right = local +Y front elevation. Only the two gate flag banners are masked.",
    }


def make_town_materials_preview(runtime_dir: Path, runtime_manifest: dict, out_path: Path) -> None:
    materials_entry = runtime_manifest["assets"]["town_center"]["views"]["materials"]
    rel = materials_entry.get("path")
    order = materials_entry.get("material_order", [])
    src = runtime_dir / rel if rel else None
    width, height = 1200, 760
    sheet = Image.new("RGB", (width, height), (36, 43, 47))
    draw = ImageDraw.Draw(sheet)
    font_title = load_font(22)
    font_label = load_font(13)
    font_small = load_font(11)
    draw.text((24, 14), "TOWN CENTER MATERIAL DETAIL BOARD | P03 | original procedural Blender materials", fill=(246, 224, 168), font=font_title)
    ox, oy = 216, 72
    if src and src.is_file():
        im = Image.open(src).convert("RGBA")
        sheet.paste(im, (ox, oy), im)
    centers = [(108, 117), (292, 117), (476, 117), (660, 117), (108, 251), (292, 251), (476, 251), (660, 251), (108, 384), (292, 384), (476, 384), (660, 384)]
    for idx, label in enumerate(order[:12]):
        cx, cy = centers[idx]
        x = ox + cx
        y = oy + cy + 50
        draw.rectangle((x - 58, y - 2, x + 58, y + 17), fill=(36, 43, 47))
        draw.text((x - 52, y), label, fill=(236, 226, 190), font=font_label)
    draw.text((24, height - 66), "Rows: mudbrick / mudbrick light / mudbrick dark / weathered mud  |  plaster repair / courtyard earth / palm wood / palm wood dark", fill=(196, 204, 194), font=font_label)
    draw.text((24, height - 42), "Bottom: lapis cloth / turquoise cloth / terracotta jar / painted lapis-cream-terracotta frieze. Same material library as the town center model.", fill=(196, 204, 194), font=font_label)
    draw.text((24, height - 20), "Review board only, not referenced by runtime_manifest.json; runtime material swatch render lives under runtime/buildings/egypt/age_01/town_center/town_center_materials.png.", fill=(168, 178, 170), font=font_small)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")


def make_town_views_sheet(runtime_dir: Path, render_dir: Path, runtime_manifest: dict, out_path: Path, missing_out: list[str] | None = None) -> list[str]:
    town = runtime_manifest["assets"]["town_center"]
    views = town["views"]
    missing: list[str] = []
    width, height = 1800, 1900
    sheet = Image.new("RGB", (width, height), (36, 43, 47))
    draw = ImageDraw.Draw(sheet)
    font_title = load_font(25)
    font_h = load_font(18)
    font_m = load_font(14)
    font_s = load_font(12)
    draw.text((32, 16), "EGYPT AGE I TOWN CENTER | P03 DELIVERY VIEWS | M1B-R3-B | IN_REVIEW", fill=(246, 224, 168), font=font_title)
    draw.text((32, 52), "Mudbrick administrative compound (walls / corner towers / gate / stepped hall / palm beams / striped awning / courtyard props) | front axis = local +Y | logical footprint UNSET | 5x5 visual footprint baseline (640x320 px diamond) | normal static state only", fill=(205, 212, 200), font=font_m)

    def place(entry_or_rel, box: tuple[int, int, int, int], label: str) -> None:
        x0, y0, w, h = box
        draw.rectangle((x0, y0, x0 + w, y0 + h), fill=(45, 55, 59), outline=(84, 96, 98))
        draw.rectangle((x0, y0, x0 + w, y0 + 24), fill=(36, 43, 47))
        draw.text((x0 + 6, y0 + 4), label, fill=(240, 228, 190), font=font_s)
        rel = entry_or_rel.get("path") if isinstance(entry_or_rel, dict) else entry_or_rel
        src = (runtime_dir / rel) if rel and not rel.startswith("previews/") else (render_dir / rel)
        if src and src.is_file():
            im = Image.open(src).convert("RGBA")
            im.thumbnail((w - 8, h - 28), Image.Resampling.LANCZOS)
            px = x0 + (w - im.width) // 2
            py = y0 + 26 + (h - 28 - im.height) // 2
            sheet.paste(im, (px, py), im)
        else:
            missing.append(str(rel))
            draw.text((x0 + 10, y0 + 40), f"MISSING: {rel}", fill=(255, 120, 110), font=font_m)

    place(town["sprite"], (32, 90, 520, 520), "GAME VIEW | Yaw 45 / Elev 30 | 768x768 | anchor (384, 560)")
    place(views["front_orthographic"], (572, 90, 340, 340), "FRONT ORTHOGRAPHIC (local +Y entrance facade)")
    place(views["back_orthographic"], (928, 90, 340, 340), "BACK ORTHOGRAPHIC")
    place(views["left_orthographic"], (1284, 90, 340, 340), "LEFT ORTHOGRAPHIC (character +X side)")
    place(views["right_orthographic"], (572, 450, 340, 340), "RIGHT ORTHOGRAPHIC (character -X side)")
    place(views["plan"], (928, 450, 340, 340), "PLAN (top-down)")
    place(views["team_mask_regions"], (1284, 450, 460, 230), "LOCAL TEAM COLOR MASK REGIONS | left game mask / right front mask (gate banners only)")
    place(views["materials"], (1284, 696, 460, 290), "MATERIAL DETAIL SWATCHES (labelled preview: previews/town_center_materials.png)")
    # M1B-R3-E: read the runtime breakdown entry (not the copied preview) AND copy the preview first.
    place(views["breakdown"], (32, 1000, 1180, 840), "STRUCTURE BREAKDOWN (walls / gate / main hall / roof beams / awning / props) | previews/town_center_breakdown.png")
    notes_x = 1228
    draw.rectangle((notes_x, 1000, 1768, 1840), fill=(43, 52, 56), outline=(82, 96, 98))
    draw.text((notes_x + 16, 1014), "P03 DELIVERY NOTES (P0 PROVISIONAL)", fill=(243, 224, 180), font=font_h)
    notes = [
        "• Age I identity: thick battered mudbrick enclosure walls,",
        "  corner towers/crenels, central gate with deep recessed doorway,",
        "  timber doors, entry steps, stepped main hall + upper roof room,",
        "  palm log roof beams, timber porch, lapis/turquoise/terracotta",
        "  striped awning + valance, two gate banners, courtyard props.",
        "",
        "• Removed from M1B-R3-A: brown display plinth/base slab and the",
        "  solar-disc gate emblem (later-era imagery). Courtyard floor is",
        "  ground-flush, same material, enclosed by walls; shadow is a",
        "  separate soft contact-shadow sprite (town_center_shadow.png).",
        "",
        "• Visual footprint: 5x5 cells (640x320 px diamond) at 768x768",
        "  canvas / anchor (384,560). Logic footprint remains UNSET.",
        "",
        "• Team Color Mask: only the two gate flag banners; measured",
        "  coverage is validated against 0.002-0.05; no building tint.",
        "",
        "• Views: game, front/back/left/right orthographic, plan,",
        "  breakdown, materials, team_mask_regions. Materials board uses",
        "  the same procedural material library as the building.",
        "",
        "• Not delivered (BACKLOG): normal/damaged/constructing states,",
        "  era upgrades, construction animation, production topology/UV.",
        "",
        "• Reference: art_assets/480p/.../egypt_town_center_a1_",
        "  concept_game_0001.png (SHA-256 f18b8edc...5887) viewed for",
        "  massing only; no pixels copied/embedded; output is original",
        "  procedural Blender geometry/materials.",
    ]
    for idx, line in enumerate(notes):
        draw.text((notes_x + 16, 1054 + idx * 26), line, fill=(206, 214, 202), font=font_s)
    draw.text((32, height - 20), "Review sheets only; runtime references live under runtime/buildings/egypt/age_01/town_center/ and previews are not referenced by runtime_manifest.json.", fill=(168, 178, 170), font=font_s)
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")
    if missing_out is not None:
        missing_out.extend(missing)
    return missing


def make_m1b_r2_vs_m1b_r3_comparison(render_dir: Path, r2_runtime_dir: Path, out_path: Path) -> bool:
    """Compose the M1B-R2 vs M1B-R3 review comparison (never referenced by runtime_manifest.json)."""
    r3_runtime = render_dir / "runtime"
    rows = [
        ("villager_idle_NE_f0", "villager | IDLE NE f0", "units/egypt/age_01/villager/idle/idle_NE_000.png", "units/egypt/age_01/villager/idle/idle_NE_000.png", 256, 256),
        ("villager_walk_NE_f0", "villager | WALK NE f0", "units/egypt/age_01/villager/walk/walk_NE_000.png", "units/egypt/age_01/villager/walk/walk_NE_000.png", 256, 256),
        ("villager_gather_NE_f0", "villager | GATHER NE f0 (new in R3)", "units/egypt/age_01/villager/gather/gather_NE_000.png", "units/egypt/age_01/villager/gather/gather_NE_000.png", 256, 256),
        ("villager_build_NE_f0", "villager | BUILD NE f0 (new in R3)", "units/egypt/age_01/villager/build/build_NE_000.png", "units/egypt/age_01/villager/build/build_NE_000.png", 256, 256),
        ("town_center_game", "town center | game view 45/30", "buildings/egypt/age_01/town_center/town_center_game.png", "buildings/egypt/age_01/town_center/town_center_game.png", 300, 300),
        ("palm_full_preview", "palm tree | full preview", "environment/palm_tree/palm_tree_full_preview.png", "environment/palm_tree/palm_tree_full_preview.png", 220, 260),
        ("terrain_sand_tile", "terrain | sand tile (128x64, shown 2x)", "terrain/sand_00.png", "terrain/sand_00.png", 256, 128),
    ]
    font_title = load_font(22)
    font_label = load_font(14)
    font_small = load_font(11)
    col_x = [34, 670]
    row_h = 310
    width, height = 1330, 110 + len(rows) * row_h + 30
    sheet = Image.new("RGB", (width, height), (35, 43, 47))
    draw = ImageDraw.Draw(sheet)
    draw.text((24, 14), "REVIEW ONLY - NOT RUNTIME ASSET | M1B-R2 vs current runtime (historical R2 regression reference)", fill=(246, 224, 168), font=font_title)
    draw.text((24, 46), "M1B-R2: read-only prior evidence runtime (~/.warfire/smoke/m1b-r2-egypt-art-20261222/runtime); M1B-R3: fresh runtime built from current scripts.", fill=(200, 208, 198), font=font_small)
    draw.text((24, 62), "Left column = M1B-R2 (old direction mapping / old town & terrain / 2 actions) | Right column = M1B-R3 (corrected mapping / 4 actions / P03 town / 96-tile terrain / 2-variant palm).", fill=(200, 208, 198), font=font_small)
    draw.text((col_x[0], 86), "M1B-R2 (read-only prior evidence)", fill=(243, 224, 180), font=font_label)
    draw.text((col_x[1], 86), "M1B-R3 (this evidence directory)", fill=(243, 224, 180), font=font_label)
    missing = []
    for ridx, (key, label, rel_r2, rel_r3, max_w, max_h) in enumerate(rows):
        y = 110 + ridx * row_h
        for col, (base, rel, title) in enumerate(((r2_runtime_dir, rel_r2, "R2"), (r3_runtime, rel_r3, "R3"))):
            x0 = col_x[col]
            draw.rectangle((x0, y, x0 + 600, y + row_h - 14), fill=(43, 52, 56), outline=(82, 96, 98))
            draw.text((x0 + 8, y + 6), f"{label}  [{title}]", fill=(232, 228, 202), font=font_label)
            p = base / rel
            if p.is_file():
                with Image.open(p) as im:
                    rgba = im.convert("RGBA")
                scale = min((580.0 / max(1, rgba.width)), ((row_h - 76.0) / max(1, rgba.height)), 1.35 if max_w <= 256 else 1.0)
                nw, nh = max(1, int(rgba.width * scale)), max(1, int(rgba.height * scale))
                thumb = rgba.resize((nw, nh), Image.Resampling.LANCZOS)
                px = x0 + (600 - nw) // 2
                py = y + 32 + (row_h - 58 - nh) // 2
                sheet.paste(thumb, (px, py), thumb)
            else:
                draw.text((x0 + 16, y + 100), "not present in M1B-R2 (added in M1B-R3)" if col == 0 else "MISSING IN R3", fill=(230, 160, 130) if col == 0 else (255, 110, 100), font=font_label)
                if col == 1:
                    missing.append(str(p))
    draw.text((24, height - 24), "Review artifact only; not referenced by runtime_manifest.json and not part of runtime assets. Terrain shown as 2x enlarged sand tile.", fill=(176, 184, 176), font=font_small)
    if missing:
        print("ATLAS_R2_R3_COMPARISON_SKIPPED missing=" + ",".join(missing[:6]), file=sys.stderr)
        return False
    ensure_parent(out_path)
    sheet.save(out_path, format="PNG")
    return True


def _runtime_rel(raw_rel: str) -> str:
    raw_path = raw_rel[4:] if raw_rel.startswith("raw/") else raw_rel
    return raw_path


def mirror_referenced_images(manifest: dict, render_dir: Path, runtime_dir: Path) -> dict[str, dict]:
    mapping: dict[str, dict] = {}

    def visit(node, key_name: str = "") -> None:
        if isinstance(node, list):
            for item in node:
                visit(item, key_name)
            return
        if isinstance(node, dict):
            if isinstance(node.get("path"), str) and isinstance(node.get("sha256"), str):
                raw_rel = node["path"]
                if raw_rel.startswith("raw/"):
                    runtime_rel = _runtime_rel(raw_rel)
                    raw_path = render_dir / raw_rel
                    runtime_path = runtime_dir / runtime_rel
                    if raw_rel not in mapping:
                        mapping[raw_rel] = {
                            "runtime_rel": runtime_rel,
                            "raw_sha256": node["sha256"],
                            **clean_and_copy(raw_path, runtime_path),
                        }
                    node["runtime_path"] = runtime_rel
                    node["runtime_sha256"] = mapping[raw_rel]["sha256"]
            for value in node.values():
                visit(value, key_name)

    visit(manifest)
    return mapping


def build_villager_runtime(villager: dict, render_dir: Path, runtime_dir: Path, atlas_dir: Path, directions: list[str], high_cell: int, low_cell: int, mapping: dict[str, dict]) -> dict:
    atlas_specs: dict[str, dict] = {}
    runtime_frames: dict[str, dict] = {}
    for action, action_data in villager["animations"].items():
        frame_count = int(action_data["frame_count"])
        runtime_dirs: dict[str, list[dict]] = {}
        high_images: list[list[Image.Image]] = []
        high_masks: list[list[Image.Image]] = []
        for direction in directions:
            entries = action_data["directions"][direction]
            if len(entries) != frame_count:
                raise ValueError(f"villager {action} {direction}: expected {frame_count} frames, found {len(entries)}")
            row_beauty: list[Image.Image] = []
            row_mask: list[Image.Image] = []
            runtime_dir_list: list[dict] = []
            for frame_idx, frame in enumerate(entries):
                raw_beauty = frame["image"]["path"]
                raw_mask = frame["mask"]["path"]
                rt_beauty = mapping[raw_beauty]["runtime_rel"]
                rt_mask = mapping[raw_mask]["runtime_rel"]
                beauty_img = Image.open(runtime_dir / rt_beauty).convert("RGBA")
                mask_img = Image.open(runtime_dir / rt_mask).convert("RGBA")
                if beauty_img.size != (256, 256) or mask_img.size != (256, 256):
                    raise ValueError(f"unexpected villager frame size: {rt_beauty} {beauty_img.size}, {rt_mask} {mask_img.size}")
                row_beauty.append(beauty_img)
                row_mask.append(mask_img)
                runtime_dir_list.append(
                    {
                        "frame": frame_idx,
                        "texture": rt_beauty,
                        "mask_texture": rt_mask,
                        "texture_sha256": sha256_file(runtime_dir / rt_beauty),
                        "mask_texture_sha256": sha256_file(runtime_dir / rt_mask),
                    }
                )
            high_images.append(row_beauty)
            high_masks.append(row_mask)
            runtime_dirs[direction] = runtime_dir_list
        runtime_frames[action] = runtime_dirs

        high_write = build_atlas(
            high_images,
            high_cell,
            frame_count,
            len(directions),
            atlas_dir / f"villager_{action}_high.png",
        )
        high_mask = build_atlas(
            high_masks,
            high_cell,
            frame_count,
            len(directions),
            atlas_dir / f"villager_{action}_mask_high.png",
        )
        low_images = [[resize_cell(cell, low_cell) for cell in row] for row in high_images]
        low_masks = [[resize_cell(cell, low_cell) for cell in row] for row in high_masks]
        low_write = build_atlas(
            low_images,
            low_cell,
            frame_count,
            len(directions),
            atlas_dir / f"villager_{action}_low.png",
        )
        low_mask = build_atlas(
            low_masks,
            low_cell,
            frame_count,
            len(directions),
            atlas_dir / f"villager_{action}_mask_low.png",
        )
        make_sheet(high_write, high_cell, frame_count, len(directions), directions, action, render_dir / "previews" / f"villager_{action}_8dirs.png")
        atlas_specs[action] = {
            "columns": frame_count,
            "rows": len(directions),
            "direction_order": directions,
            "frame_duration_ms": action_data["frame_duration_ms"],
            "loop": action_data.get("loop", True),
            "high": {
                "cell_px": high_cell,
                "display_scale": 1.0,
                "filter": "linear",
                "beauty": f"atlases/villager_{action}_high.png",
                "mask": f"atlases/villager_{action}_mask_high.png",
                "beauty_sha256": sha256_file(atlas_dir / f"villager_{action}_high.png"),
                "mask_sha256": sha256_file(atlas_dir / f"villager_{action}_mask_high.png"),
                "size_px": list(high_write.size),
            },
            "low": {
                "cell_px": low_cell,
                "beauty": f"atlases/villager_{action}_low.png",
                "mask": f"atlases/villager_{action}_mask_low.png",
                "beauty_sha256": sha256_file(atlas_dir / f"villager_{action}_low.png"),
                "mask_sha256": sha256_file(atlas_dir / f"villager_{action}_mask_low.png"),
                "size_px": list(low_write.size),
                "display_scale": 2.0,
                "filter": "nearest",
            },
        }
    return {
        "runtime_frames": runtime_frames,
        "atlases": atlas_specs,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Warfire P0 villager atlases, runtime copies and previews")
    parser.add_argument("--render-dir", type=Path, default=DEFAULT_RENDER_DIR)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--m1b-reference-dir", type=Path, default=None, help="optional review-only M1B initial reference images for comparison preview")
    parser.add_argument("--m1b-r-reference-dir", type=Path, default=Path.home() / ".warfire" / "smoke" / "m1-p0-egypt-art-20261221" / "runtime")
    parser.add_argument("--m1b-r2-reference-dir", type=Path, default=None, help="optional read-only M1B-R2 runtime for m1b_r2_vs_m1b_r3_comparison.png")
    parser.add_argument("--m1b-r3e-reference-dir", type=Path, default=None, help="optional read-only M1B-R3-E runtime for m1b_r3e_vs_r4a_comparison.png")
    args = parser.parse_args()
    render_dir = args.render_dir.resolve()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    draft_path = render_dir / "manifest_draft.json"
    if not draft_path.is_file():
        print(f"ATLAS_FAILED missing {draft_path}", file=sys.stderr)
        return 1
    draft = json.loads(draft_path.read_text(encoding="utf-8"))
    runtime_dir = render_dir / "runtime"
    atlas_dir = runtime_dir / "atlases"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    atlas_dir.mkdir(parents=True, exist_ok=True)

    mapping = mirror_referenced_images(draft, render_dir, runtime_dir)
    directions = config.get("directions", ["N", "NE", "E", "SE", "S", "SW", "W", "NW"])
    high_cell = int(config["atlas_builder"]["villager_cell_high_px"])
    low_cell = int(config["atlas_builder"]["villager_cell_low_px"])
    villager_runtime = build_villager_runtime(
        draft["assets"]["villager"], render_dir, runtime_dir, atlas_dir, directions, high_cell, low_cell, mapping
    )

    # Terrain atlas: one horizontal strip of 128x64 tiles for TileSetAtlasSource.
    terrain_order = config["expected_assets"]["terrain"]["tile_order"]
    terrain_images = [Image.open(runtime_dir / "terrain" / f"{key}.png").convert("RGBA") for key in terrain_order]
    terrain_atlas = Image.new("RGBA", (128 * len(terrain_images), 64), (0, 0, 0, 0))
    for idx, img in enumerate(terrain_images):
        terrain_atlas.alpha_composite(img, (idx * 128, 0))
    terrain_atlas_path = atlas_dir / "terrain_atlas.png"
    terrain_atlas.save(terrain_atlas_path, optimize=False)

    # Preview sheets for direct visual inspection (not runtime references).
    make_contact_sheet(runtime_dir, render_dir / "previews" / "asset_contact_sheet.png")
    make_terrain_preview_sheet(runtime_dir, render_dir / "previews" / "terrain_tile_samples.png", terrain_order)
    make_terrain_mosaic_check(runtime_dir, render_dir / "previews" / "terrain_mosaic_check.png")
    if args.m1b_reference_dir is not None:
        make_m1b_comparison_preview(
            render_dir,
            args.m1b_reference_dir.resolve(),
            args.m1b_r_reference_dir.resolve(),
            render_dir / "previews" / "m1b_vs_m1b_r_comparison.png",
        )
    if args.m1b_r2_reference_dir is not None:
        make_m1b_r2_vs_m1b_r3_comparison(
            render_dir,
            args.m1b_r2_reference_dir.resolve(),
            render_dir / "previews" / "m1b_r2_vs_m1b_r3_comparison.png",
        )

    runtime_manifest = {
        "schema_version": "m1b-p0-runtime-manifest-v2",
        "status": draft["status"],
        "not_content_package": True,
        "generated_from": "manifest_draft.json",
        "blender_version": draft.get("blender_version"),
        "camera": draft.get("camera", config.get("camera")),
        "directions": directions,
        "direction_table": draft.get("direction_table", config.get("direction_table")),
        "direction_projection_tolerance_deg": draft.get("direction_projection_tolerance_deg", config.get("direction_projection_tolerance_deg")),
        "direction_validation": draft.get("direction_validation", {}),
        "team_colors": config.get("team_colors", {}),
        "assets": {
            "villager": {
                "draft_id": draft["assets"]["villager"]["draft_id"],
                "canvas": draft["assets"]["villager"]["canvas"],
                "anchor_px": draft["assets"]["villager"]["anchor_px"],
                "front_axis": draft["assets"]["villager"].get("front_axis", "local_+Y"),
                "reference_height_px_range": draft["assets"]["villager"].get("reference_height_px_range", [128, 160]),
                "model_height_world": draft["assets"]["villager"].get("model_height_world"),
                "rig": draft["assets"]["villager"].get("rig"),
                "directions": directions,
                "team_mask": draft["assets"]["villager"]["team_mask"],
                "views": draft["assets"]["villager"].get("views", {}),
                "runtime_frames": villager_runtime["runtime_frames"],
                "atlases": villager_runtime["atlases"],
            },
            "town_center": {
                "draft_id": draft["assets"]["town_center"]["draft_id"],
                "canvas": draft["assets"]["town_center"]["canvas"],
                "anchor_px": draft["assets"]["town_center"]["anchor_px"],
                "front_axis": draft["assets"]["town_center"].get("front_axis", "local_+Y"),
                "model_height_world": draft["assets"]["town_center"].get("model_height_world"),
                "logical_footprint": draft["assets"]["town_center"]["logical_footprint"],
                "visual_footprint_cells": draft["assets"]["town_center"].get("visual_footprint_cells"),
                "visual_footprint_status": draft["assets"]["town_center"].get("visual_footprint_status"),
                "visual_footprint_diamond_px": draft["assets"]["town_center"].get("visual_footprint_diamond_px"),
                "visual_world_scale": draft["assets"]["town_center"].get("visual_world_scale"),
                "occlusion": draft["assets"]["town_center"].get("occlusion"),
                "team_mask": draft["assets"]["town_center"]["team_mask"],
                "sprite": draft["assets"]["town_center"]["sprite"],
                "mask": draft["assets"]["town_center"]["mask"],
                "shadow": draft["assets"]["town_center"].get("shadow"),
                "views": draft["assets"]["town_center"].get("views", {}),
                "preview_sheets": draft["assets"]["town_center"].get("preview_sheets", {}),
            },
            "palm_tree": {
                "draft_id": draft["assets"]["palm_tree"]["draft_id"],
                "canvas": draft["assets"]["palm_tree"]["canvas"],
                "anchor_px": draft["assets"]["palm_tree"]["anchor_px"],
                "front_axis": draft["assets"]["palm_tree"].get("front_axis", "local_+Y"),
                "model_height_world": draft["assets"]["palm_tree"].get("model_height_world"),
                "layers": draft["assets"]["palm_tree"]["layers"],
                "variants": draft["assets"]["palm_tree"].get("variants", {}),
                "views": draft["assets"]["palm_tree"].get("views", {}),
                "occlusion": draft["assets"]["palm_tree"]["occlusion"],
            },
        },
        "terrain": {
            "canvas": [128, 64],
            "anchor_px": [64, 32],
            "tile_order": terrain_order,
            "base_tiles": draft["assets"]["terrain"].get("base_tiles", {}),
            "legacy_transition_tiles": draft["assets"]["terrain"].get("legacy_transition_tiles", []),
            "connection_pairs": draft["assets"]["terrain"].get("connection_pairs", {}),
            "connection_shapes": draft["assets"]["terrain"].get("connection_shapes", {}),
            "triple_junction_tile": draft["assets"]["terrain"].get("triple_junction_tile"),
            "topdown_masters": draft["assets"]["terrain"].get("topdown_masters", {}),
            "tiles": draft["assets"]["terrain"]["tiles"],
            "atlas": {
                "path": "atlases/terrain_atlas.png",
                "size_px": [terrain_atlas.width, terrain_atlas.height],
                "tile_size_px": [128, 64],
                "columns": len(terrain_images),
                "sha256": sha256_file(terrain_atlas_path),
            },
        },
        "raw_to_runtime": {
            raw_rel: {
                "runtime_path": info["runtime_rel"],
                "raw_sha256": info["raw_sha256"],
                "runtime_sha256": info["sha256"],
                "runtime_bytes": info["bytes"],
            }
            for raw_rel, info in sorted(mapping.items())
        },
    }
    for asset_name in ("desert_shrub", "rock", "berry_bush", "gold_mine"):
        draft_asset = draft["assets"][asset_name]
        runtime_manifest["assets"][asset_name] = {
            "draft_id": draft_asset["draft_id"],
            "category": draft_asset.get("category"),
            "canvas": draft_asset["canvas"],
            "anchor_px": draft_asset["anchor_px"],
            "front_axis": draft_asset.get("front_axis", "local_+Y"),
            "model_height_world": draft_asset.get("model_height_world"),
            "sprite": draft_asset["sprite"],
            "shadow": draft_asset["shadow"],
            "views": draft_asset.get("views", {}),
            "logic_footprint": draft_asset.get("logic_footprint", "UNSET"),
            "resource_visual_only": draft_asset.get("resource_visual_only"),
        }
    # replace raw paths in nested sprite/mask records with runtime paths + runtime sha
    def rewrite_paths(node) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("path"), str) and node["path"].startswith("raw/"):
                info = mapping[node["path"]]
                node["raw_path"] = node["path"]
                node["raw_sha256"] = node.get("sha256")
                node["path"] = info["runtime_rel"]
                node["sha256"] = info["sha256"]
                node["bytes"] = info["bytes"]
            for value in node.values():
                rewrite_paths(value)
        elif isinstance(node, list):
            for item in node:
                rewrite_paths(item)

    # Rewrite every runtime reference to cleaned files, keeping raw hashes alongside.
    runtime_manifest = json.loads(json.dumps(runtime_manifest))
    rewrite_paths(runtime_manifest)

    r4a_geometry = draft.get("assets", {}).get("villager", {}).get("geometry_audit", {})
    runtime_manifest["assets"]["villager"]["geometry_summary"] = {
        key: r4a_geometry.get(key)
        for key in ("total_final_vertices", "total_final_triangles", "source_part_count", "bone_count", "no_voxel_remesh_final_surface")
    }

    # Compose the review team-mask region diagram from runtime idle front/back masks.
    mask_regions_path = runtime_dir / "villager_views" / "team_mask_regions.png"
    mask_region_entry = make_team_mask_regions(runtime_dir, runtime_manifest, mask_regions_path)
    runtime_manifest["assets"]["villager"]["views"]["team_mask_regions"] = mask_region_entry

    # Town center generated P03 views: structure breakdown sheet and team-mask region diagram.
    town_base_runtime = runtime_dir / "buildings" / "egypt" / "age_01" / "town_center"
    town_breakdown_path = town_base_runtime / "town_center_breakdown.png"
    town_breakdown_entry = make_town_breakdown_sheet(runtime_dir, runtime_manifest, town_breakdown_path)
    town_views = runtime_manifest["assets"]["town_center"]["views"]
    town_views["breakdown"] = {
        **town_views.get("breakdown", {}),
        **town_breakdown_entry,
        "canvas": [1920, 1360],
        "generated_by": "atlas_builder",
    }
    town_mask_regions_path = town_base_runtime / "town_center_mask_regions.png"
    town_views["team_mask_regions"] = make_town_team_mask_regions(runtime_dir, render_dir, runtime_manifest, town_mask_regions_path)
    # M1B-R3-E fix: publish results of the town views sheet so stale/MISSING panels are caught.
    # Copy the breakdown preview BEFORE composing the views sheet, and make the sheet read the runtime entry path.
    town_breakdown_preview = render_dir / "previews" / "town_center_breakdown.png"
    ensure_parent(town_breakdown_preview)
    shutil.copy2(town_breakdown_path, town_breakdown_preview)

    # Review-only preview sheets built from the runtime manifest (never referenced by it).
    make_villager_views_sheet(runtime_dir, runtime_manifest, render_dir / "previews" / "villager_views_sheet.png")
    make_orientation_reference(runtime_dir, runtime_manifest, config, render_dir / "previews" / "villager_orientation_reference.png")
    town_views_missing: list[str] = []
    make_town_views_sheet(runtime_dir, render_dir, runtime_manifest, render_dir / "previews" / "town_center_views_sheet.png", town_views_missing)
    make_town_materials_preview(runtime_dir, runtime_manifest, render_dir / "previews" / "town_center_materials.png")
    make_environment_views_sheet(runtime_dir, runtime_manifest, render_dir / "previews" / "environment_views_sheet.png")
    make_terrain_topdown_masters_sheet(runtime_dir, runtime_manifest, render_dir / "previews" / "terrain_topdown_masters.png")
    make_terrain_triple_junction_sample(runtime_dir, runtime_manifest, render_dir / "previews" / "terrain_triple_junction_sample.png")

    material_board_info = make_material_texture_board(render_dir, draft, render_dir / "previews" / "villager_material_texture_board.png")
    uv_wire_info = make_uv_wireframe_sheet(render_dir, runtime_dir, runtime_manifest, render_dir / "previews" / "villager_uv_wireframe_sheet.png")
    closeup_info = make_game_closeup_2x(render_dir, runtime_dir, runtime_manifest, config, render_dir / "previews" / "villager_game_closeup_2x.png")
    comparison_info = {"written": False, "missing": ["argument_not_supplied"]}
    if args.m1b_r3e_reference_dir is not None:
        comparison_info = make_m1b_r3e_vs_r4a_comparison(
            render_dir,
            args.m1b_r3e_reference_dir.resolve(),
            render_dir / "previews" / "m1b_r3e_vs_r4a_comparison.png",
        )

    preview_missing = sorted(set(town_views_missing))
    if not material_board_info.get("written"):
        preview_missing.append("villager_material_texture_board.png")
    if not uv_wire_info.get("written"):
        preview_missing.append("villager_uv_wireframe_sheet.png")
    if not closeup_info.get("written"):
        preview_missing.append("villager_game_closeup_2x.png")
    if args.m1b_r3e_reference_dir is not None and not comparison_info.get("written"):
        preview_missing.append("m1b_r3e_vs_r4a_comparison.png")

    preview_report = {
        "schema_version": "m1b-preview-generation-report-v1",
        "generated_by": "tools/art_pipeline/atlas_builder/build_atlases.py",
        "missing": preview_missing,
        "villager_r4a": {
            "material_texture_board": material_board_info,
            "uv_wireframe_sheet": uv_wire_info,
            "game_closeup_2x": closeup_info,
            "m1b_r3e_vs_r4a_comparison": comparison_info,
        },
        "town_views_sheet": {
            "path": "previews/town_center_views_sheet.png",
            "breakdown_source": town_views.get("breakdown", {}).get("path"),
            "breakdown_preview": "previews/town_center_breakdown.png",
            "breakdown_preview_exists": town_breakdown_preview.is_file(),
            "missing_panels": sorted(set(town_views_missing)),
        },
        "required_previews_present": {
            name: (render_dir / "previews" / name).is_file()
            for name in (
                "villager_idle_8dirs.png",
                "villager_walk_8dirs.png",
                "villager_gather_8dirs.png",
                "villager_build_8dirs.png",
                "villager_views_sheet.png",
                "villager_material_texture_board.png",
                "villager_uv_wireframe_sheet.png",
                "villager_game_closeup_2x.png",
                "m1b_r3e_vs_r4a_comparison.png",
                "town_center_views_sheet.png",
                "town_center_breakdown.png",
                "town_center_materials.png",
                "environment_views_sheet.png",
                "terrain_topdown_masters.png",
                "terrain_tile_samples.png",
                "terrain_mosaic_check.png",
                "terrain_triple_junction_sample.png",
            )
        },
    }
    preview_report_path = render_dir / "previews" / "preview_generation_report.json"
    preview_report_path.write_text(json.dumps(preview_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    runtime_manifest_path = render_dir / "runtime_manifest.json"
    runtime_manifest_path.write_text(json.dumps(runtime_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        "ATLAS_BUILD_OK "
        f"runtime_files={len(mapping)} "
        f"atlases={len(list(atlas_dir.glob('*.png')))} "
        f"manifest={runtime_manifest_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
