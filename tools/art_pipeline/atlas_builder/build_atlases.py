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

DEFAULT_RENDER_DIR = Path.home() / ".warfire" / "smoke" / "m1-p0-egypt-art-20261221"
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
    draw.text((10, 7), f"Egypt Age I villager | {action.upper()} | 8 directions x {columns} frames", fill=(243, 224, 180), font=font)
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

    place("buildings/egypt/age_01/town_center/town_center_game.png", (14, 14), "Town Center - game view 45/30", 0.95)
    place("buildings/egypt/age_01/town_center/town_center_mask.png", (510, 14), "Town Center - local team mask", 0.72)
    place("environment/palm_tree/palm_tree_full_preview.png", (1020, 14), "Nile Palm - full preview", 0.80)
    place("buildings/egypt/age_01/town_center/town_center_front_orthographic.png", (14, 505), "Town Center - front ortho", 0.55)
    place("buildings/egypt/age_01/town_center/town_center_plan.png", (305, 505), "Town Center - plan", 0.55)
    place("environment/palm_tree/palm_tree_trunk.png", (610, 495), "Palm - trunk layer", 0.68)
    place("environment/palm_tree/palm_tree_canopy.png", (875, 495), "Palm - canopy layer", 0.68)
    place("environment/desert_shrub/desert_shrub.png", (1130, 505), "Desert shrub", 0.95)
    place("environment/rock/rock.png", (1295, 505), "Rock", 0.72)
    place("environment/berry_bush/berry_bush.png", (18, 825), "Berry bush - food visual", 0.78)
    place("environment/gold_mine/gold_mine.png", (230, 825), "Gold mine - gold visual", 0.78)
    terrain_order = ["sand_00", "sand_01", "grass_00", "grass_02", "shallow_water_00", "sand_grass_transition", "sand_water_transition"]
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
    cols = 5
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

    runtime_manifest = {
        "schema_version": "m1b-p0-runtime-manifest-v1",
        "status": draft["status"],
        "not_content_package": True,
        "generated_from": "manifest_draft.json",
        "blender_version": draft.get("blender_version"),
        "camera": draft.get("camera", config.get("camera")),
        "directions": directions,
        "direction_vectors": draft.get("direction_vectors", config.get("direction_vectors")),
        "team_colors": config.get("team_colors", {}),
        "assets": {
            "villager": {
                "draft_id": draft["assets"]["villager"]["draft_id"],
                "canvas": draft["assets"]["villager"]["canvas"],
                "anchor_px": draft["assets"]["villager"]["anchor_px"],
                "directions": directions,
                "team_mask": draft["assets"]["villager"]["team_mask"],
                "runtime_frames": villager_runtime["runtime_frames"],
                "atlases": villager_runtime["atlases"],
            },
            "town_center": {
                "draft_id": draft["assets"]["town_center"]["draft_id"],
                "canvas": draft["assets"]["town_center"]["canvas"],
                "anchor_px": draft["assets"]["town_center"]["anchor_px"],
                "team_mask": draft["assets"]["town_center"]["team_mask"],
                "sprite": draft["assets"]["town_center"]["sprite"],
                "mask": draft["assets"]["town_center"]["mask"],
                "control_views": draft["assets"]["town_center"]["control_views"],
                "logical_footprint": draft["assets"]["town_center"]["logical_footprint"],
            },
            "palm_tree": {
                "draft_id": draft["assets"]["palm_tree"]["draft_id"],
                "canvas": draft["assets"]["palm_tree"]["canvas"],
                "anchor_px": draft["assets"]["palm_tree"]["anchor_px"],
                "layers": draft["assets"]["palm_tree"]["layers"],
                "occlusion": draft["assets"]["palm_tree"]["occlusion"],
            },
        },
        "terrain": {
            "canvas": [128, 64],
            "anchor_px": [64, 32],
            "tile_order": terrain_order,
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
            "sprite": draft_asset["sprite"],
            "shadow": draft_asset["shadow"],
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
