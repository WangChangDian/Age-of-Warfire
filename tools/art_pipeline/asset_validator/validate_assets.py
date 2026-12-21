#!/usr/bin/env python3
"""Machine-readable validator for M1B P0 Egyptian art prototype outputs.

Checks file existence, frame/direction completeness, dimensions, RGBA/non-empty alpha,
anchor metadata, local Team Color Mask coverage, transparent-edge hygiene, transition
contrast, hashes/references, and Blender camera calibration assertions.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageStat

DEFAULT_RENDER_DIR = Path.home() / ".warfire" / "smoke" / "m1-p0-egypt-art-20261221"
DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "p0_egypt_age1.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def alpha_bbox(img: Image.Image, threshold: int = 4) -> tuple[int, int, int, int] | None:
    alpha = img.getchannel("A")
    mask = alpha.point(lambda v: 255 if v > threshold else 0)
    return mask.getbbox()


def alpha_stats(img: Image.Image) -> dict[str, Any]:
    alpha = img.getchannel("A")
    extrema = alpha.getextrema()
    hist = alpha.histogram()
    transparent = hist[0]
    opaque = hist[255]
    partial = sum(hist[1:255])
    return {
        "mode": img.mode,
        "size": list(img.size),
        "alpha_min": extrema[0],
        "alpha_max": extrema[1],
        "transparent_pixels": transparent,
        "opaque_pixels": opaque,
        "partial_pixels": partial,
        "alpha_nonzero_pixels": img.width * img.height - transparent,
        "bbox": alpha_bbox(img),
    }


def check_png(path: Path, expected_size: tuple[int, int] | None = None, require_alpha_bg: bool = True) -> tuple[bool, dict[str, Any], Image.Image | None]:
    if not path.is_file():
        return False, {"error": "missing_file"}, None
    with Image.open(path) as raw:
        img = raw.convert("RGBA")
        stats = alpha_stats(img)
        problems = []
        if raw.format != "PNG":
            problems.append(f"format={raw.format}")
        if img.mode != "RGBA":
            problems.append(f"mode={img.mode}")
        if expected_size is not None and img.size != expected_size:
            problems.append(f"size={img.size} expected={expected_size}")
        if stats["alpha_nonzero_pixels"] <= 0:
            problems.append("empty_alpha")
        if require_alpha_bg and stats["alpha_min"] != 0:
            problems.append(f"alpha_min={stats['alpha_min']} expected transparent background")
        stats["path"] = str(path)
        stats["sha256"] = sha256_file(path)
        stats["problems"] = problems
        return not problems, stats, img.copy()


def team_fraction(beauty_path: Path, mask_path: Path, threshold: int = 12) -> tuple[float, int, int]:
    with Image.open(beauty_path) as b_img, Image.open(mask_path) as m_img:
        b = b_img.convert("RGBA").getchannel("A").point(lambda v: 255 if v > threshold else 0)
        m = m_img.convert("RGBA").getchannel("A").point(lambda v: 255 if v > threshold else 0)
        overlap = ImageChops.multiply(b, m)
        beauty_count = b.histogram()[255]
        masked_count = overlap.histogram()[255]
        return (masked_count / beauty_count if beauty_count else 0.0), masked_count, beauty_count


def _walk_manifest_paths(node: Any, out: list[tuple[str, str]]) -> None:
    if isinstance(node, list):
        for item in node:
            _walk_manifest_paths(item, out)
        return
    if isinstance(node, dict):
        if isinstance(node.get("path"), str) and isinstance(node.get("sha256"), str):
            out.append((node["path"], node["sha256"]))
        for value in node.values():
            _walk_manifest_paths(value, out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Warfire M1B P0 Egyptian art outputs")
    parser.add_argument("--render-dir", type=Path, default=DEFAULT_RENDER_DIR)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--require-godot-evidence", action="store_true", help="also require the 7 Godot 4.8 runtime screenshots and pass log markers")
    args = parser.parse_args()
    root = args.render_dir.resolve()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    manifest_path = root / "runtime_manifest.json"
    draft_path = root / "manifest_draft.json"

    checks: list[dict[str, Any]] = []
    def check(check_id: str, passed: bool, details: Any = None) -> bool:
        checks.append({"id": check_id, "passed": bool(passed), "details": details})
        if not passed:
            print(f"VALIDATOR_FAIL {check_id}: {details}", file=sys.stderr)
        return bool(passed)

    if not manifest_path.is_file() or not draft_path.is_file():
        check("manifest_files_exist", False, {"runtime_manifest": manifest_path.is_file(), "manifest_draft": draft_path.is_file()})
        report = {"schema_version": "m1b-asset-validator-v1", "summary": {"passed": False, "total_checks": len(checks), "failed_checks": 1}, "checks": checks}
        (root / "validator_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return 1
    runtime = json.loads(manifest_path.read_text(encoding="utf-8"))
    draft = json.loads(draft_path.read_text(encoding="utf-8"))

    # 1. Raw draft references and runtime mapping hashes.
    raw_entries: list[tuple[str, str]] = []
    _walk_manifest_paths(draft, raw_entries)
    raw_errors = []
    for rel, expected in raw_entries:
        p = root / rel
        if not p.is_file():
            raw_errors.append(f"missing:{rel}")
        elif sha256_file(p) != expected:
            raw_errors.append(f"sha_mismatch:{rel}")
    check("manifest_draft_raw_references", not raw_errors, {"checked": len(raw_entries), "errors": raw_errors[:20], "error_count": len(raw_errors)})

    mapping = runtime.get("raw_to_runtime", {})
    map_errors = []
    for raw_rel, info in mapping.items():
        rp = root / "runtime" / info["runtime_path"]
        if not rp.is_file():
            map_errors.append(f"missing:{info['runtime_path']}")
        elif sha256_file(rp) != info["runtime_sha256"]:
            map_errors.append(f"sha_mismatch:{info['runtime_path']}")
    check("runtime_mirrored_files_and_hashes", not map_errors, {"checked": len(mapping), "errors": map_errors[:20], "error_count": len(map_errors)})

    # 2. Camera calibration report.
    calib_path = root / "camera_calibration.json"
    calibration = json.loads(calib_path.read_text(encoding="utf-8")) if calib_path.is_file() else {}
    check("camera_calibration_pass", bool(calibration.get("pass")), calibration.get("checks"))
    if calibration:
        thresholds = calibration.get("thresholds_px", {})
        c = calibration.get("checks", {})
        check(
            "camera_calibration_errors_within_threshold",
            c.get("max_ground_projection_error_px", 999) <= thresholds.get("max_ground_error", 0.05)
            and c.get("anchor_projection_error_px", 999) <= thresholds.get("max_anchor_error", 0.05)
            and c.get("max_footprint_corner_error_px", 999) <= thresholds.get("max_footprint_error", 0.05)
            and c.get("height_scale_error_px", 999) <= thresholds.get("max_height_scale_error", 0.05),
            {"thresholds": thresholds, "observed": c},
        )

    expected_assets = config["expected_assets"]
    assets = runtime.get("assets", {})
    directions = config["directions"]

    # 3. Villager: 8 directions, 6 idle + 8 walk frames, alpha, anchor/no-crop, local masks, atlases.
    villager = assets.get("villager", {})
    check("villager_present", bool(villager), {"draft_id": villager.get("draft_id")})
    v_exp = expected_assets["villager"]
    check("villager_canvas_and_anchor_metadata", villager.get("canvas") == v_exp["canvas"] and villager.get("anchor_px") == v_exp["anchor_px"], {"canvas": villager.get("canvas"), "anchor_px": villager.get("anchor_px")})
    check("villager_directions_complete", villager.get("directions") == directions, villager.get("directions"))
    v_min_frac = v_exp["team_mask"]["min_fraction_of_opaque_bbox"]
    v_max_frac = v_exp["team_mask"]["max_fraction_of_opaque_bbox"]
    crop_margin = int(v_exp.get("no_crop_margin_px", 2))
    for action, frame_count in v_exp["actions"].items():
        for direction in directions:
            frames = villager.get("runtime_frames", {}).get(action, {}).get(direction, [])
            group_errors: list[str] = []
            if len(frames) != frame_count:
                group_errors.append(f"frame_count={len(frames)} expected={frame_count}")
            frame_hashes = set()
            fracs = []
            for item in frames:
                frame_idx = item.get("frame")
                tex_rel = item.get("texture")
                mask_rel = item.get("mask_texture")
                tex_path = root / "runtime" / tex_rel if tex_rel else root / "__missing__"
                mask_path = root / "runtime" / mask_rel if mask_rel else root / "__missing__"
                if not tex_path.is_file():
                    group_errors.append(f"f{frame_idx}:beauty_missing")
                    continue
                if not mask_path.is_file():
                    group_errors.append(f"f{frame_idx}:mask_missing")
                    continue
                if sha256_file(tex_path) != item.get("texture_sha256"):
                    group_errors.append(f"f{frame_idx}:beauty_sha_mismatch")
                if sha256_file(mask_path) != item.get("mask_texture_sha256"):
                    group_errors.append(f"f{frame_idx}:mask_sha_mismatch")
                ok_b, stats_b, img_b = check_png(tex_path, tuple(v_exp["canvas"]), True)
                ok_m, stats_m, img_m = check_png(mask_path, tuple(v_exp["canvas"]), True)
                if not ok_b:
                    group_errors.append(f"f{frame_idx}:beauty:{stats_b.get('problems') or stats_b.get('error')}")
                if not ok_m:
                    group_errors.append(f"f{frame_idx}:mask:{stats_m.get('problems') or stats_m.get('error')}")
                if img_b is not None and stats_b.get("bbox"):
                    x0, y0, x1, y1 = stats_b["bbox"]
                    w, h = img_b.size
                    if x0 < crop_margin or y0 < crop_margin or x1 > w - crop_margin or y1 > h - crop_margin:
                        group_errors.append(f"f{frame_idx}:crop_touches_margin bbox={stats_b['bbox']}")
                if img_b is not None and img_m is not None:
                    frac, masked_count, beauty_count = team_fraction(tex_path, mask_path)
                    fracs.append(frac)
                    if frac <= 0.0:
                        group_errors.append(f"f{frame_idx}:empty_team_mask")
                    elif not (v_min_frac <= frac <= v_max_frac):
                        group_errors.append(f"f{frame_idx}:team_mask_fraction={frac:.4f} outside=[{v_min_frac},{v_max_frac}]")
                frame_hashes.add(item.get("texture_sha256"))
            if len(frame_hashes) < 2:
                group_errors.append("animation_frames_not_distinct")
            check(
                f"villager_{action}_{direction}_frames",
                not group_errors,
                {
                    "frames": len(frames),
                    "expected_frames": frame_count,
                    "bbox_margin_required_px": crop_margin,
                    "team_mask_fraction_range": [round(min(fracs), 5), round(max(fracs), 5)] if fracs else None,
                    "errors": group_errors[:20],
                    "error_count": len(group_errors),
                },
            )

    atlases = villager.get("atlases", {})
    for action, frame_count in v_exp["actions"].items():
        spec = atlases.get(action)
        if not spec:
            check(f"villager_{action}_atlas_present", False, "missing atlas spec")
            continue
        high_cell = int(config["atlas_builder"]["villager_cell_high_px"])
        low_cell = int(config["atlas_builder"]["villager_cell_low_px"])
        check(f"villager_{action}_atlas_layout", spec.get("columns") == frame_count and spec.get("rows") == len(directions), {"columns": spec.get("columns"), "rows": spec.get("rows")})
        for tier, cell in (("high", high_cell), ("low", low_cell)):
            for kind in ("beauty", "mask"):
                rel = spec.get(tier, {}).get(kind)
                expected_sha = spec.get(tier, {}).get(f"{kind}_sha256")
                p = root / "runtime" / rel if rel else root / "__missing__"
                ok, stats, _ = check_png(p, (frame_count * cell, len(directions) * cell), True)
                hash_ok = p.is_file() and sha256_file(p) == expected_sha
                check(f"villager_{action}_{tier}_{kind}_atlas", ok and hash_ok, {"path": rel, "size": stats.get("size"), "hash_ok": hash_ok, "problems": stats.get("problems") or stats.get("error")})

    # 4. Town center sample, control views, local team mask, no-crop.
    town = assets.get("town_center", {})
    t_exp = expected_assets["town_center"]
    check("town_center_present", bool(town), {"draft_id": town.get("draft_id")})
    check("town_center_metadata", town.get("canvas") == t_exp["canvas"] and town.get("anchor_px") == t_exp["anchor_px"], {"canvas": town.get("canvas"), "anchor_px": town.get("anchor_px")})
    town_sprite_rel = town.get("sprite", {}).get("path")
    town_mask_rel = town.get("mask", {}).get("path")
    if town_sprite_rel and town_mask_rel:
        sprite_p = root / "runtime" / town_sprite_rel
        mask_p = root / "runtime" / town_mask_rel
        ok_s, stats_s, img_s = check_png(sprite_p, tuple(t_exp["canvas"]), True)
        ok_m, stats_m, img_m = check_png(mask_p, tuple(t_exp["canvas"]), True)
        tm = int(t_exp.get("no_crop_margin_px", 4))
        crop_ok = bool(stats_s.get("bbox")) and stats_s["bbox"][0] >= tm and stats_s["bbox"][1] >= tm and stats_s["bbox"][2] <= t_exp["canvas"][0] - tm and stats_s["bbox"][3] <= t_exp["canvas"][1] - tm
        frac, masked_count, beauty_count = team_fraction(sprite_p, mask_p) if sprite_p.is_file() and mask_p.is_file() else (0.0, 0, 0)
        frac_ok = t_exp["team_mask"]["min_fraction_of_opaque_bbox"] <= frac <= t_exp["team_mask"]["max_fraction_of_opaque_bbox"]
        check("town_center_game_sprite", ok_s and crop_ok, {"stats": stats_s, "crop_margin_px": tm})
        check("town_center_local_team_mask", ok_m and frac_ok, {"mask_stats": stats_m, "fraction": round(frac, 5), "masked_pixels": masked_count, "opaque_pixels": beauty_count, "range": [t_exp["team_mask"]["min_fraction_of_opaque_bbox"], t_exp["team_mask"]["max_fraction_of_opaque_bbox"]]})
    else:
        check("town_center_game_sprite", False, "missing sprite/mask paths")
    for view_name, view_entry in town.get("control_views", {}).items():
        rel = view_entry.get("path") if isinstance(view_entry, dict) else None
        p = root / "runtime" / rel if rel else root / "__missing__"
        ok, stats, _ = check_png(p, (512, 512), True)
        check(f"town_center_control_view_{view_name}", ok, {"path": rel, "size": stats.get("size"), "problems": stats.get("problems") or stats.get("error")})

    # 5. Palm layers, crown edge hygiene, and separate shadow.
    palm = assets.get("palm_tree", {})
    p_exp = expected_assets["palm_tree"]
    check("palm_tree_present", bool(palm), {"draft_id": palm.get("draft_id")})
    check("palm_tree_metadata", palm.get("canvas") == p_exp["canvas"] and palm.get("anchor_px") == p_exp["anchor_px"], {"canvas": palm.get("canvas"), "anchor_px": palm.get("anchor_px")})
    layers = palm.get("layers", {})
    for role in p_exp["layer_roles"]:
        rel = layers.get(role, {}).get("path")
        p = root / "runtime" / rel if rel else root / "__missing__"
        ok, stats, img = check_png(p, tuple(p_exp["canvas"]), True)
        check(f"palm_tree_layer_{role}", ok, {"path": rel, "size": stats.get("size"), "alpha_range": [stats.get("alpha_min"), stats.get("alpha_max")], "problems": stats.get("problems") or stats.get("error")})
        if role == "shadow" and img is not None:
            check("palm_tree_shadow_separate_soft_alpha", stats.get("alpha_min") == 0 and stats.get("alpha_max", 0) > 0 and stats.get("partial_pixels", 0) > 0, {"alpha_range": [stats.get("alpha_min"), stats.get("alpha_max")], "partial_pixels": stats.get("partial_pixels")})
        if role == "canopy" and img is not None:
            rgba = img.convert("RGB")
            a = img.getchannel("A")
            lumas = []
            total = 0
            for (r, g, b), alpha in zip(rgba.getdata(), a.getdata()):
                if 8 <= alpha <= 220:
                    luma = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
                    lumas.append(luma)
            total = len(lumas)
            mean_luma = sum(lumas) / total if total else 0.0
            extreme = sum(1 for v in lumas if v < 0.02 or v > 0.98) / total if total else 1.0
            check("palm_canopy_transparent_edge_no_white_black_fringe", total > 100 and 0.04 <= mean_luma <= 0.92 and extreme <= 0.15, {"semi_transparent_pixels": total, "mean_edge_luma": round(mean_luma, 5), "extreme_white_black_fraction": round(extreme, 5)})
    trunk_layer = layers.get("trunk", {}).get("path")
    canopy_layer = layers.get("canopy", {}).get("path")
    check("palm_trunk_canopy_layer_paths_separate", bool(trunk_layer) and bool(canopy_layer) and trunk_layer != canopy_layer, {"trunk": trunk_layer, "canopy": canopy_layer})

    # 6. Environment / resource samples and shadows.
    for asset_name in ("desert_shrub", "rock", "berry_bush", "gold_mine"):
        exp = expected_assets[asset_name]
        asset = assets.get(asset_name, {})
        check(f"{asset_name}_present", bool(asset), {"draft_id": asset.get("draft_id")})
        check(f"{asset_name}_metadata", asset.get("canvas") == exp["canvas"] and asset.get("anchor_px") == exp["anchor_px"], {"canvas": asset.get("canvas"), "anchor_px": asset.get("anchor_px")})
        sprite_rel = asset.get("sprite", {}).get("path")
        shadow_rel = asset.get("shadow", {}).get("path")
        sprite_p = root / "runtime" / sprite_rel if sprite_rel else root / "__missing__"
        shadow_p = root / "runtime" / shadow_rel if shadow_rel else root / "__missing__"
        ok_s, stats_s, _ = check_png(sprite_p, tuple(exp["canvas"]), True)
        tm = int(exp.get("no_crop_margin_px", 4))
        crop_ok = bool(stats_s.get("bbox")) and stats_s["bbox"][0] >= tm and stats_s["bbox"][1] >= tm and stats_s["bbox"][2] <= exp["canvas"][0] - tm and stats_s["bbox"][3] <= exp["canvas"][1] - tm
        check(f"{asset_name}_sprite", ok_s and crop_ok, {"path": sprite_rel, "stats": stats_s, "crop_margin_px": tm})
        ok_sh, stats_sh, _ = check_png(shadow_p, tuple(exp["canvas"]), True)
        soft_shadow = stats_sh.get("alpha_min") == 0 and stats_sh.get("alpha_max", 0) > 0 and stats_sh.get("partial_pixels", 0) > 0
        check(f"{asset_name}_shadow_separate", ok_sh and soft_shadow, {"path": shadow_rel, "stats": stats_sh})

    # 7. Terrain tiles and atlas checks.
    terrain = runtime.get("terrain", {})
    t_terrain = expected_assets["terrain"]
    check("terrain_present", bool(terrain), {"tile_count": len(terrain.get("tiles", {}))})
    tile_order = t_terrain["tile_order"]
    check("terrain_tile_order_complete", terrain.get("tile_order") == tile_order and len(terrain.get("tiles", {})) == len(tile_order), {"actual_order": terrain.get("tile_order"), "expected_count": len(tile_order)})
    for key in tile_order:
        entry = terrain.get("tiles", {}).get(key, {})
        rel = entry.get("path")
        p = root / "runtime" / rel if rel else root / "__missing__"
        ok, stats, img = check_png(p, tuple(t_terrain["canvas"]), True)
        errors = []
        if not ok:
            errors.extend(stats.get("problems") or [stats.get("error")])
        if img is not None:
            a = img.getchannel("A")
            corners = [a.getpixel((0, 0)), a.getpixel((img.width - 1, 0)), a.getpixel((0, img.height - 1)), a.getpixel((img.width - 1, img.height - 1))]
            if any(v > 8 for v in corners):
                errors.append(f"corners_not_transparent:{corners}")
            if a.getpixel((img.width // 2, img.height // 2)) < 240:
                errors.append("center_not_opaque")
            stat = ImageStat.Stat(img.convert("RGB"))
            if max(stat.stddev) < 0.5:
                errors.append("flat_tile_without_texture_variation")
        check(f"terrain_tile_{key}", not errors, {"path": rel, "size": stats.get("size"), "errors": errors})
    # Transition tiles must actually differ left/right.
    for key in ("sand_grass_transition", "sand_water_transition"):
        rel = terrain.get("tiles", {}).get(key, {}).get("path")
        if rel and (root / "runtime" / rel).is_file():
            img = Image.open(root / "runtime" / rel).convert("RGB")
            w, h = img.size
            left = img.crop((w // 5, h // 3, 2 * w // 5, 2 * h // 3))
            right = img.crop((3 * w // 5, h // 3, 4 * w // 5, 2 * h // 3))
            lm = ImageStat.Stat(left).mean
            rm = ImageStat.Stat(right).mean
            distance = math.sqrt(sum((a - b) ** 2 for a, b in zip(lm, rm)))
            check(f"terrain_transition_contrast_{key}", distance >= 16.0, {"left_mean_rgb": [round(v, 2) for v in lm], "right_mean_rgb": [round(v, 2) for v in rm], "rgb_distance": round(distance, 3)})
    atlas = terrain.get("atlas", {})
    atlas_rel = atlas.get("path")
    atlas_p = root / "runtime" / atlas_rel if atlas_rel else root / "__missing__"
    ok_at, stats_at, _ = check_png(atlas_p, (128 * len(tile_order), 64), True)
    hash_ok = atlas_p.is_file() and sha256_file(atlas_p) == atlas.get("sha256")
    check("terrain_atlas_strip", ok_at and hash_ok, {"path": atlas_rel, "size": stats_at.get("size"), "hash_ok": hash_ok, "problems": stats_at.get("problems") or stats_at.get("error")})

    # 8. Verify every explicit runtime reference with paired hash fields.
    runtime_refs: list[tuple[str, str]] = []
    _walk_manifest_paths(runtime, runtime_refs)
    ref_errors = []
    for rel, expected in runtime_refs:
        if rel.startswith("raw/"):
            continue
        p = root / "runtime" / rel
        if not p.is_file():
            ref_errors.append(f"missing:{rel}")
        elif sha256_file(p) != expected:
            ref_errors.append(f"sha_mismatch:{rel}")
    check("runtime_manifest_references_and_hashes", not ref_errors, {"checked": len(runtime_refs), "errors": ref_errors[:20], "error_count": len(ref_errors)})

    # 9. Optional Godot 4.8 runtime evidence checks (screenshots + logs).
    if args.require_godot_evidence:
        expected_screenshots = {
            "01_standard_1280x720.png": (1280, 720),
            "01b_standard_960x540.png": (960, 540),
            "02_tree_occlusion_closeup_1280x720.png": (1280, 720),
            "03_building_occlusion_closeup_1280x720.png": (1280, 720),
            "04_directions_idle_walk_1280x720.png": (1280, 720),
            "05_teamcolor_quality_tiers_1280x720.png": (1280, 720),
            "06_grid_calibration_1280x720.png": (1280, 720),
        }
        shots_dir = root / "screenshots"
        for name, (ew, eh) in expected_screenshots.items():
            shot_path = shots_dir / name
            if not shot_path.is_file():
                check(f"godot_screenshot_{name}", False, {"error": "missing_file", "path": str(shot_path)})
                continue
            with Image.open(shot_path) as shot:
                rgb = shot.convert("RGB")
                stats = {"size": list(shot.size), "mode": shot.mode, "sha256": sha256_file(shot_path), "bytes": shot_path.stat().st_size}
                stat = ImageStat.Stat(rgb)
                variance_ok = max(stat.stddev) > 0.5
                size_ok = shot.size == (ew, eh)
                check(f"godot_screenshot_{name}", size_ok and variance_ok, {**stats, "expected_size": [ew, eh], "stddev": [round(v, 3) for v in stat.stddev]})
        log_path = root / "godot_prototype.log"
        if not log_path.is_file():
            check("godot_prototype_log_markers", False, {"error": "missing_file"})
        else:
            log_text = log_path.read_text(encoding="utf-8", errors="replace")
            marker_checks = {
                "GODOT_PROTOTYPE_OK screenshots=7 failures=0": "GODOT_PROTOTYPE_OK screenshots=7 failures=0" in log_text,
                "DIRECTION_ANIMATION_SWITCH": "idle_changes=64 expected=64 walk_changes=64 expected=64 ok=true" in log_text,
                "GODOT_ISO_CALIBRATION": "map_to_local_max_delta_px=0.000000000 roundtrip_max_cells=0.000000000000 used_cells=529 pass=true" in log_text,
                "TREE_OCCLUSION_SORT": "behind_before_tree=true front_after_tree=true" in log_text,
                "BUILDING_OCCLUSION_SORT": "behind_before_building=true front_after_building=true" in log_text,
                "QUALITY_TIER_CHECK": "high_atlas_loaded=true low_atlas_loaded=true high_cell=256 low_cell=128 low_display_scale=2.0" in log_text,
                "NO_FAILURE_MARKERS": "GODOT_PROTOTYPE_FAIL" not in log_text,
            }
            check("godot_prototype_log_markers", all(marker_checks.values()), {"path": str(log_path), "sha256": sha256_file(log_path), "markers": marker_checks})

    failed = [c for c in checks if not c["passed"]]
    report = {
        "schema_version": "m1b-asset-validator-v1",
        "summary": {
            "passed": len(failed) == 0,
            "total_checks": len(checks),
            "passed_checks": len(checks) - len(failed),
            "failed_checks": len(failed),
            "failed_ids": [c["id"] for c in failed],
            "runtime_files_checked": len(mapping),
        },
        "checks": checks,
    }
    report_path = root / "validator_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"VALIDATOR_{'PASS' if not failed else 'FAIL'} checks={len(checks)} failed={len(failed)} report={report_path}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
