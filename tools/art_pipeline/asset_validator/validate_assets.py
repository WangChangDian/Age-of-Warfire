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

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

DEFAULT_RENDER_DIR = Path.home() / ".warfire" / "smoke" / "m1b-r4a-villager-20261222"
DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "p0_egypt_age1.json"

CANONICAL_DIRECTIONS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
# Logical grid (di, dj) per A v1.5 §12.4 / user decision U-D1=A direction table.
CANONICAL_GRID = {
    "N": (-1, -1),
    "NE": (0, -1),
    "E": (1, -1),
    "SE": (1, 0),
    "S": (1, 1),
    "SW": (0, 1),
    "W": (-1, 1),
    "NW": (-1, 0),
}
EXPECTED_CONFIG_SCHEMA = "m1b-p0-egypt-age1-config-v3"
EXPECTED_DRAFT_SCHEMA = "m1b-p0-prototype-manifest-v3"
EXPECTED_RUNTIME_SCHEMA = "m1b-p0-runtime-manifest-v2"
DIRECTION_VECTOR_TOL = 1e-5


def canonical_direction_entry(direction: str, tile_w: float, tile_h: float) -> dict[str, object]:
    di, dj = CANONICAL_GRID[direction]
    vx = (di - dj) * tile_w * 0.5
    vy = (di + dj) * tile_h * 0.5
    length = math.hypot(vx, vy)
    return {
        "grid_vector": [di, dj],
        "blender_world_vector": [float(dj), float(di)],
        "screen_unit_vector": [vx / length, vy / length],
    }


def _vec_close(a: Any, b: Any, tol: float) -> bool:
    if not isinstance(a, (list, tuple)) or not isinstance(b, (list, tuple)) or len(a) != len(b):
        return False
    try:
        return all(abs(float(x) - float(y)) <= tol for x, y in zip(a, b))
    except (TypeError, ValueError):
        return False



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


def parse_key_values(line: str) -> dict[str, str]:
    tokens: dict[str, str] = {}
    for token in line.strip().split():
        if "=" in token:
            key, value = token.split("=", 1)
            tokens[key] = value
    return tokens


def _lines_with_prefix(lines: list[str], prefix: str) -> list[str]:
    return [line.strip() for line in lines if line.strip().startswith(prefix)]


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
        report = {"schema_version": "m1b-asset-validator-v3", "summary": {"passed": False, "total_checks": len(checks), "passed_checks": 0, "failed_checks": len(checks), "failed_ids": [c["id"] for c in checks], "runtime_files_checked": 0}, "checks": checks}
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

    # 2b. Direction contract: config v2 single source + manifest projection validation.
    config_dir_errors: list[str] = []
    if config.get("schema_version") != EXPECTED_CONFIG_SCHEMA:
        config_dir_errors.append(f"config schema_version={config.get('schema_version')} expected={EXPECTED_CONFIG_SCHEMA}")
    if "direction_vectors" in config:
        config_dir_errors.append("legacy direction_vectors key still present in config")
    if config.get("directions") != CANONICAL_DIRECTIONS:
        config_dir_errors.append(f"directions order={config.get('directions')} expected={CANONICAL_DIRECTIONS}")
    if config.get("direction_projection_tolerance_deg") != 0.5:
        config_dir_errors.append(f"direction_projection_tolerance_deg={config.get('direction_projection_tolerance_deg')} expected=0.5")
    check("direction_config_schema", not config_dir_errors, {"errors": config_dir_errors})

    cam_cfg = config.get("camera", {})
    tile_w = float(cam_cfg.get("tile_width_px", 128))
    tile_h = float(cam_cfg.get("tile_height_px", 64))
    table = config.get("direction_table", {})
    contract_errors: list[str] = []
    if set(table.keys()) != set(CANONICAL_DIRECTIONS):
        contract_errors.append(f"direction_table keys={sorted(table.keys())} expected={CANONICAL_DIRECTIONS}")
    for direction in CANONICAL_DIRECTIONS:
        expected_entry = canonical_direction_entry(direction, tile_w, tile_h)
        entry = table.get(direction, {})
        if not isinstance(entry, dict):
            contract_errors.append(f"{direction}: not a dict")
            continue
        if entry.get("grid_vector") != expected_entry["grid_vector"]:
            contract_errors.append(f"{direction}: grid_vector={entry.get('grid_vector')} expected={expected_entry['grid_vector']}")
        if not _vec_close(entry.get("blender_world_vector"), expected_entry["blender_world_vector"], 1e-9):
            contract_errors.append(f"{direction}: blender_world_vector={entry.get('blender_world_vector')} expected={expected_entry['blender_world_vector']}")
        screen = entry.get("screen_unit_vector")
        if not _vec_close(screen, expected_entry["screen_unit_vector"], DIRECTION_VECTOR_TOL):
            contract_errors.append(f"{direction}: screen_unit_vector={screen} expected={[round(v, 6) for v in expected_entry['screen_unit_vector']]}")
        if isinstance(screen, (list, tuple)) and len(screen) == 2:
            norm = math.hypot(float(screen[0]), float(screen[1]))
            if abs(norm - 1.0) > 1e-4:
                contract_errors.append(f"{direction}: screen_unit_vector norm={norm:.6f}")
    check("direction_config_contract", not contract_errors, {"tile_px": [tile_w, tile_h], "errors": contract_errors})

    manifest_dir_errors: list[str] = []
    for label, doc in (("runtime", runtime), ("draft", draft)):
        doc_table = doc.get("direction_table", {})
        if set(doc_table.keys()) != set(CANONICAL_DIRECTIONS):
            manifest_dir_errors.append(f"{label}: direction_table keys incomplete")
        for direction in CANONICAL_DIRECTIONS:
            if not isinstance(doc_table.get(direction), dict) or not _vec_close(
                doc_table.get(direction, {}).get("screen_unit_vector"),
                table.get(direction, {}).get("screen_unit_vector"),
                DIRECTION_VECTOR_TOL,
            ):
                manifest_dir_errors.append(f"{label}: direction_table mismatch for {direction}")
        if doc.get("directions") != CANONICAL_DIRECTIONS:
            manifest_dir_errors.append(f"{label}: directions order mismatch")
        if doc.get("direction_projection_tolerance_deg") != 0.5:
            manifest_dir_errors.append(f"{label}: tolerance={doc.get('direction_projection_tolerance_deg')} expected=0.5")
    check("direction_manifest_table_consistency", not manifest_dir_errors, {"errors": manifest_dir_errors[:20]})

    tolerance_deg = float(config.get("direction_projection_tolerance_deg", 0.5))
    validation_errors: list[str] = []
    per_direction_errors: dict[str, list[str]] = {direction: [] for direction in CANONICAL_DIRECTIONS}
    for label, doc in (("runtime", runtime), ("draft", draft)):
        validation = doc.get("direction_validation", {})
        if not isinstance(validation, dict) or not validation:
            validation_errors.append(f"{label}: missing direction_validation")
            continue
        if abs(float(validation.get("tolerance_deg", -1.0)) - tolerance_deg) > 1e-9:
            validation_errors.append(f"{label}: tolerance_deg={validation.get('tolerance_deg')} expected={tolerance_deg}")
        if validation.get("pass") is not True:
            validation_errors.append(f"{label}: pass={validation.get('pass')}")
        try:
            max_err = float(validation.get("max_angle_error_deg", 999.0))
        except (TypeError, ValueError):
            max_err = 999.0
        if not math.isfinite(max_err) or max_err > tolerance_deg:
            validation_errors.append(f"{label}: max_angle_error_deg={validation.get('max_angle_error_deg')} > {tolerance_deg}")
        v_dirs = validation.get("directions", {})
        if set(v_dirs.keys()) != set(CANONICAL_DIRECTIONS):
            validation_errors.append(f"{label}: validation directions keys incomplete")
        for direction in CANONICAL_DIRECTIONS:
            entry = v_dirs.get(direction, {})
            errs = per_direction_errors[direction]
            exp_entry = canonical_direction_entry(direction, tile_w, tile_h)
            if not isinstance(entry, dict) or not entry:
                errs.append(f"{label}: missing entry")
                continue
            if entry.get("grid_vector") != exp_entry["grid_vector"]:
                errs.append(f"{label}: grid_vector={entry.get('grid_vector')}")
            if not _vec_close(entry.get("blender_world_vector"), exp_entry["blender_world_vector"], 1e-9):
                errs.append(f"{label}: blender_world_vector={entry.get('blender_world_vector')}")
            if not _vec_close(entry.get("expected_screen_unit_vector"), exp_entry["screen_unit_vector"], DIRECTION_VECTOR_TOL):
                errs.append(f"{label}: expected_screen_unit_vector={entry.get('expected_screen_unit_vector')}")
            observed = entry.get("observed_screen_unit_vector")
            if not isinstance(observed, (list, tuple)) or len(observed) != 2:
                errs.append(f"{label}: observed_screen_unit_vector invalid")
                continue
            try:
                ox, oy = float(observed[0]), float(observed[1])
            except (TypeError, ValueError):
                errs.append(f"{label}: observed_screen_unit_vector not numeric")
                continue
            onorm = math.hypot(ox, oy)
            if abs(onorm - 1.0) > 1e-3:
                errs.append(f"{label}: observed norm={onorm:.6f}")
                continue
            ex, ey = exp_entry["screen_unit_vector"]
            dot = max(-1.0, min(1.0, (ox * ex + oy * ey) / onorm))
            recomputed_angle = math.degrees(math.acos(dot))
            if recomputed_angle > tolerance_deg:
                errs.append(f"{label}: observed vs canonical angle={recomputed_angle:.6f} deg > {tolerance_deg}")
            try:
                reported_angle = float(entry.get("angle_error_deg", 999.0))
            except (TypeError, ValueError):
                reported_angle = 999.0
            if not math.isfinite(reported_angle) or reported_angle > tolerance_deg:
                errs.append(f"{label}: reported angle_error_deg={entry.get('angle_error_deg')} > {tolerance_deg}")
            if entry.get("pass") is not True:
                errs.append(f"{label}: entry pass={entry.get('pass')}")
    check(
        "direction_projection_validation",
        not validation_errors,
        {"tolerance_deg": tolerance_deg, "errors": validation_errors[:20]},
    )
    for direction in CANONICAL_DIRECTIONS:
        check(
            f"direction_projection_{direction}",
            not per_direction_errors[direction],
            {"tolerance_deg": tolerance_deg, "errors": per_direction_errors[direction][:20]},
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

    # 3a. M1B-R4-A style kit, image-texture materials, UV, high-detail geometry and bake contracts.
    draft_villager = draft.get("assets", {}).get("villager", {}) if isinstance(draft.get("assets"), dict) else {}
    if not isinstance(draft_villager, dict):
        draft_villager = {}
    style_cfg = config.get("style_kit", {}) if isinstance(config.get("style_kit"), dict) else {}
    style_asset = draft_villager.get("style_kit", {}) if isinstance(draft_villager.get("style_kit"), dict) else {}
    geometry_cfg = config.get("villager_geometry_contract", {}) if isinstance(config.get("villager_geometry_contract"), dict) else {}
    geom = draft_villager.get("geometry_audit", {}) if isinstance(draft_villager.get("geometry_audit"), dict) else {}
    required_materials = list(style_cfg.get("materials_required", []))
    min_image_nodes = int(style_cfg.get("minimum_image_texture_nodes_per_material", 4))
    texture_size = int(style_cfg.get("texture_size_px", 1024))
    texture_manifest_ref = style_asset.get("texture_manifest", {}) if isinstance(style_asset.get("texture_manifest"), dict) else {}
    texture_manifest_rel = texture_manifest_ref.get("path")
    texture_manifest_path = root / texture_manifest_rel if isinstance(texture_manifest_rel, str) else None
    texture_manifest_errors: list[str] = []
    texture_manifest_data: dict[str, Any] = {}
    if not isinstance(texture_manifest_rel, str) or not texture_manifest_path or not texture_manifest_path.is_file():
        texture_manifest_errors.append(f"texture_manifest_path={texture_manifest_rel!r} missing")
    else:
        if sha256_file(texture_manifest_path) != texture_manifest_ref.get("sha256"):
            texture_manifest_errors.append("texture_manifest_sha_mismatch")
        try:
            texture_manifest_data = json.loads(texture_manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            texture_manifest_errors.append(f"texture_manifest_unreadable:{exc}")
    if texture_manifest_data:
        if not str(texture_manifest_data.get("schema_version", "")).startswith("m1b-r4a-style-kit-textures-"):
            texture_manifest_errors.append(f"unexpected texture schema={texture_manifest_data.get('schema_version')}")
        if int(texture_manifest_data.get("texture_size_px", 0)) != texture_size:
            texture_manifest_errors.append(f"texture_size_px={texture_manifest_data.get('texture_size_px')} expected={texture_size}")

    texture_originality_errors: list[str] = []
    if texture_manifest_data:
        if texture_manifest_data.get("original_work") is not True:
            texture_originality_errors.append("original_work must be true")
        for key in ("external_pixels_used", "ai_generated_images_used", "reference_images_sampled"):
            if texture_manifest_data.get(key) is not False:
                texture_originality_errors.append(f"{key} must be false")
        if not str(texture_manifest_data.get("generated_by", "")).startswith("tools/art_pipeline/style_kit/"):
            texture_originality_errors.append(f"unexpected generated_by={texture_manifest_data.get('generated_by')}")
    else:
        texture_originality_errors.append("texture manifest unavailable")
    check("villager_texture_originality", not texture_originality_errors, {"errors": texture_originality_errors})

    tex_materials = texture_manifest_data.get("materials", {}) if isinstance(texture_manifest_data.get("materials"), dict) else {}
    material_required_errors = list(texture_manifest_errors)
    texture_file_errors: list[str] = []
    for key in required_materials:
        entry = tex_materials.get(key)
        if not isinstance(entry, dict):
            material_required_errors.append(f"missing material={key}")
            continue
        if int(entry.get("image_texture_node_count", 0)) < min_image_nodes:
            material_required_errors.append(f"{key}: image_texture_node_count={entry.get('image_texture_node_count')} < {min_image_nodes}")
        if entry.get("uv_map") != "UVMap":
            material_required_errors.append(f"{key}: uv_map={entry.get('uv_map')} expected=UVMap")
        for map_name in ("basecolor", "roughness", "normal", "ao"):
            info = entry.get(map_name)
            if not isinstance(info, dict):
                material_required_errors.append(f"{key}: missing map {map_name}")
                continue
            rel = info.get("path")
            p = root / rel if isinstance(rel, str) else None
            if not p or not p.is_file():
                texture_file_errors.append(f"{key}.{map_name}: missing file {rel!r}")
                continue
            try:
                with Image.open(p) as im:
                    if im.format != "PNG":
                        texture_file_errors.append(f"{key}.{map_name}: format={im.format}")
                    if list(im.size) != [texture_size, texture_size]:
                        texture_file_errors.append(f"{key}.{map_name}: size={im.size} expected={[texture_size, texture_size]}")
            except Exception as exc:
                texture_file_errors.append(f"{key}.{map_name}: unreadable:{exc}")
            if info.get("sha256") != sha256_file(p):
                texture_file_errors.append(f"{key}.{map_name}: sha_mismatch")
            if info.get("bytes") != p.stat().st_size:
                texture_file_errors.append(f"{key}.{map_name}: bytes_mismatch")
            expected_cs = "sRGB" if map_name == "basecolor" else "Non-Color"
            if info.get("colorspace") != expected_cs:
                texture_file_errors.append(f"{key}.{map_name}: colorspace={info.get('colorspace')} expected={expected_cs}")
            if list(info.get("size_px", [])) != [texture_size, texture_size]:
                texture_file_errors.append(f"{key}.{map_name}: declared size_px={info.get('size_px')}")
    check("villager_texture_material_complete", not material_required_errors, {"required": required_materials, "errors": material_required_errors[:30], "error_count": len(material_required_errors)})
    check("villager_texture_files_and_hashes", not texture_file_errors, {"texture_size_px": texture_size, "errors": texture_file_errors[:30], "error_count": len(texture_file_errors)})

    material_audit_entries = style_asset.get("material_audit", []) if isinstance(style_asset.get("material_audit"), list) else []
    audit_by_key = {str(item.get("style_kit_key")): item for item in material_audit_entries if isinstance(item, dict)}
    material_node_errors: list[str] = []
    for key in required_materials:
        item = audit_by_key.get(key)
        if not isinstance(item, dict):
            material_node_errors.append(f"missing actual material audit for {key}")
            continue
        node_count = int(item.get("image_texture_node_count", 0))
        if node_count < min_image_nodes:
            material_node_errors.append(f"{key}: actual image nodes={node_count} < {min_image_nodes}")
        textures_used = item.get("image_textures", [])
        if not isinstance(textures_used, list) or len(textures_used) < min_image_nodes:
            material_node_errors.append(f"{key}: image_textures list incomplete")
        else:
            for rel in textures_used:
                if not isinstance(rel, str) or not (root / rel).is_file():
                    material_node_errors.append(f"{key}: missing actual image texture {rel!r}")
    check("villager_material_image_texture_nodes", not material_node_errors, {"minimum_image_texture_nodes": min_image_nodes, "errors": material_node_errors[:30], "error_count": len(material_node_errors)})

    # Geometry/topology/bone/source work-pipeline contract.
    topology_errors: list[str] = []
    required_vertices = int(geometry_cfg.get("minimum_final_vertices", 0))
    required_triangles = int(geometry_cfg.get("minimum_final_triangles", 0))
    required_parts = int(geometry_cfg.get("minimum_source_parts", 0))
    required_bones = int(geometry_cfg.get("minimum_bones", 0))
    try:
        final_vertices = int(geom.get("final_body_vertices", 0))
        final_triangles = int(geom.get("final_body_triangles", 0))
        body_plus_team_triangles = int(geom.get("total_final_triangles", 0))
        source_part_count = int(geom.get("source_part_count", 0))
    except (TypeError, ValueError):
        final_vertices = final_triangles = body_plus_team_triangles = source_part_count = 0
    if final_vertices < required_vertices:
        topology_errors.append(f"final_body_vertices={final_vertices} < {required_vertices}")
    if final_triangles < required_triangles:
        topology_errors.append(f"final_body_triangles={final_triangles} < {required_triangles}")
    if body_plus_team_triangles < required_triangles:
        topology_errors.append(f"total_final_triangles={body_plus_team_triangles} < {required_triangles}")
    if source_part_count < required_parts:
        topology_errors.append(f"source_part_count={source_part_count} < {required_parts}")
    check("villager_geometry_topology_thresholds", not topology_errors, {"observed": {"vertices": final_vertices, "triangles": final_triangles, "total_triangles": body_plus_team_triangles, "source_parts": source_part_count}, "required": {"vertices": required_vertices, "triangles": required_triangles, "source_parts": required_parts}, "errors": topology_errors})

    part_errors: list[str] = []
    if geom.get("no_voxel_remesh_final_surface") is not True:
        part_errors.append("no_voxel_remesh_final_surface must be true")
    source_parts = geom.get("source_parts", []) if isinstance(geom.get("source_parts"), list) else []
    roles = {str(item.get("role")) for item in source_parts if isinstance(item, dict) and item.get("role") is not None}
    required_roles = [str(role) for role in geometry_cfg.get("required_part_roles", [])]
    missing_roles = sorted(set(required_roles) - roles)
    if missing_roles:
        part_errors.append(f"missing_required_part_roles={missing_roles}")
    ops_text = " ".join(str(x) for x in geom.get("applied_modeling_operations", [])).lower()
    for token in ("subdivision surface", "bevel", "solidify", "cloth grid", "curve tube"):
        if token not in ops_text:
            part_errors.append(f"missing modeling operation token={token}")
    check("villager_geometry_parts_contract", not part_errors, {"source_part_count": len(source_parts), "required_roles": required_roles, "errors": part_errors})

    bone_errors: list[str] = []
    try:
        bone_count = int(geom.get("bone_count", 0))
    except (TypeError, ValueError):
        bone_count = 0
    bone_names = geom.get("bones", []) if isinstance(geom.get("bones"), list) else []
    if bone_count < required_bones:
        bone_errors.append(f"bone_count={bone_count} < {required_bones}")
    if len(bone_names) != bone_count:
        bone_errors.append(f"bone list length={len(bone_names)} != bone_count={bone_count}")
    bone_set = set(str(x) for x in bone_names)
    for name in ("root", "pelvis", "spine", "head", "cloth_sash", "cloth_back"):
        if name not in bone_set:
            bone_errors.append(f"missing bone {name}")
    for digit in ("thumb", "index", "middle", "ring", "pinky"):
        for side in ("L", "R"):
            if f"{digit}_{side}" not in bone_set:
                bone_errors.append(f"missing finger bone {digit}_{side}")
    if bone_count < 28:
        bone_errors.append(f"finger/cloth helper bones missing; expected >=28, got {bone_count}")
    check("villager_geometry_bone_contract", not bone_errors, {"bone_count": bone_count, "required_minimum": required_bones, "errors": bone_errors})

    uv_errors: list[str] = []
    min_uv_coverage = float(geometry_cfg.get("minimum_uv_coverage_ratio", 0.999))
    for mesh_key in ("body_uv", "team_uv"):
        audit = geom.get(mesh_key, {})
        if not isinstance(audit, dict):
            uv_errors.append(f"{mesh_key}: missing audit")
            continue
        coverage = float(audit.get("coverage", 0.0))
        if coverage < min_uv_coverage:
            uv_errors.append(f"{mesh_key}: coverage={coverage} < {min_uv_coverage}")
        layers = audit.get("layer_names", [])
        if not isinstance(layers, list) or "UVMap" not in layers:
            uv_errors.append(f"{mesh_key}: missing UVMap layer")
        if int(audit.get("nondegenerate_faces", 0)) <= 0:
            uv_errors.append(f"{mesh_key}: no nondegenerate UV faces")
    check("villager_geometry_uv_coverage", not uv_errors, {"minimum_coverage": min_uv_coverage, "body_uv": geom.get("body_uv"), "team_uv": geom.get("team_uv"), "errors": uv_errors})

    anchor_audit = draft_villager.get("anchor_projection_audit", {}) if isinstance(draft_villager.get("anchor_projection_audit"), dict) else {}
    anchor_errors: list[str] = []
    if anchor_audit.get("pass") is not True:
        anchor_errors.append("anchor audit did not pass")
    try:
        anchor_err = float(anchor_audit.get("max_error_px", 999.0))
        anchor_tol = float(anchor_audit.get("tolerance_px", 0.05))
        if not math.isfinite(anchor_err) or anchor_err > anchor_tol:
            anchor_errors.append(f"max_error_px={anchor_err} > tolerance={anchor_tol}")
    except (TypeError, ValueError):
        anchor_errors.append("anchor audit numeric fields invalid")
    check("villager_anchor_projection_audit", not anchor_errors, {"audit": anchor_audit, "errors": anchor_errors})

    grounding = draft_villager.get("grounding_audit", {}) if isinstance(draft_villager.get("grounding_audit"), dict) else {}
    ground_errors: list[str] = []
    if grounding.get("pass") is not True:
        ground_errors.append("grounding audit did not pass")
    try:
        if float(grounding.get("max_penetration_px", 999.0)) > float(grounding.get("tolerance_px", 0.5)):
            ground_errors.append(f"max_penetration_px={grounding.get('max_penetration_px')} > tolerance={grounding.get('tolerance_px')}")
    except (TypeError, ValueError):
        ground_errors.append("grounding numeric fields invalid")
    g_actions = grounding.get("actions", {}) if isinstance(grounding.get("actions"), dict) else {}
    expected_action_counts = {name: int(v_exp["actions"][name]) for name in v_exp["actions"]}
    if set(g_actions.keys()) != set(expected_action_counts.keys()):
        ground_errors.append(f"grounding actions={sorted(g_actions.keys())} expected={sorted(expected_action_counts.keys())}")
    for action, count in expected_action_counts.items():
        if int(g_actions.get(action, {}).get("frames", -1)) != count:
            ground_errors.append(f"{action}: grounding frames={g_actions.get(action, {}).get('frames')} expected={count}")
    check("villager_grounding_audit", not ground_errors, {"audit": grounding, "errors": ground_errors})

    cycles_bake = draft_villager.get("cycles_ao_bake", {}) if isinstance(draft_villager.get("cycles_ao_bake"), dict) else {}
    bake_errors: list[str] = []
    if cycles_bake.get("ok") is not True:
        bake_errors.append(f"cycles_ao_bake failed: {cycles_bake.get('error', cycles_bake)}")
    if cycles_bake.get("bake_type") != "AO" or cycles_bake.get("engine") != "CYCLES":
        bake_errors.append(f"unexpected bake contract type={cycles_bake.get('bake_type')} engine={cycles_bake.get('engine')}")
    if list(cycles_bake.get("resolution_px", [])) != [texture_size, texture_size]:
        bake_errors.append(f"bake resolution={cycles_bake.get('resolution_px')} expected={[texture_size, texture_size]}")
    bake_rel = cycles_bake.get("path")
    bake_path = root / bake_rel if isinstance(bake_rel, str) else None
    if not bake_path or not bake_path.is_file():
        bake_errors.append(f"bake path missing={bake_rel!r}")
    else:
        try:
            with Image.open(bake_path) as bim:
                if bim.format != "PNG" or list(bim.size) != [texture_size, texture_size]:
                    bake_errors.append(f"bake PNG invalid format={bim.format} size={bim.size}")
        except Exception as exc:
            bake_errors.append(f"bake PNG unreadable:{exc}")
        if cycles_bake.get("sha256") != sha256_file(bake_path):
            bake_errors.append("bake sha mismatch")
    check("villager_cycles_ao_bake", not bake_errors, {"bake": cycles_bake, "errors": bake_errors})

    source_blend_entry = draft_villager.get("source_blend_entry", {}) if isinstance(draft_villager.get("source_blend_entry"), dict) else {}
    source_blend_rel = source_blend_entry.get("path", draft_villager.get("source_blend"))
    source_blend_path = root / source_blend_rel if isinstance(source_blend_rel, str) else None
    source_blend_errors: list[str] = []
    if not source_blend_path or not source_blend_path.is_file():
        source_blend_errors.append(f"missing source_blend={source_blend_rel!r}")
    elif source_blend_entry.get("sha256") != sha256_file(source_blend_path):
        source_blend_errors.append("source_blend sha mismatch")
    if draft_villager.get("source_blend_sha256") != (source_blend_entry.get("sha256") if source_blend_entry else draft_villager.get("source_blend_sha256")):
        if source_blend_entry and draft_villager.get("source_blend_sha256") != source_blend_entry.get("sha256"):
            source_blend_errors.append("source_blend_sha256 field mismatch")
    check("villager_source_blend", not source_blend_errors, {"path": source_blend_rel, "errors": source_blend_errors})

    uv_layout_source = draft_villager.get("uv_layout_source", {}) if isinstance(draft_villager.get("uv_layout_source"), dict) else {}
    uv_layout_rel = uv_layout_source.get("path")
    uv_layout_path = root / uv_layout_rel if isinstance(uv_layout_rel, str) else None
    uv_layout_errors: list[str] = []
    uv_layout_edges = 0
    if not uv_layout_path or not uv_layout_path.is_file():
        uv_layout_errors.append(f"missing uv_layout_source={uv_layout_rel!r}")
    else:
        if uv_layout_source.get("sha256") != sha256_file(uv_layout_path):
            uv_layout_errors.append("uv_layout_source sha mismatch")
        try:
            uv_data = json.loads(uv_layout_path.read_text(encoding="utf-8"))
            if uv_data.get("schema_version") != "m1b-r4a-uv-layout-v1":
                uv_layout_errors.append(f"unexpected uv schema={uv_data.get('schema_version')}")
            for comp in ("body", "team"):
                edge_list = uv_data.get("components", {}).get(comp, {}).get("exported_edges", [])
                uv_layout_edges += len(edge_list)
                if not isinstance(edge_list, list) or len(edge_list) == 0:
                    uv_layout_errors.append(f"{comp}: exported_edges missing")
        except Exception as exc:
            uv_layout_errors.append(f"uv layout unreadable:{exc}")
    check("villager_uv_layout_source", not uv_layout_errors, {"path": uv_layout_rel, "exported_edges": uv_layout_edges, "errors": uv_layout_errors})

    expected_actions = {name: int(count) for name, count in v_exp["actions"].items()}
    runtime_actions = sorted(villager.get("runtime_frames", {}).keys())
    atlas_actions = sorted(villager.get("atlases", {}).keys())
    check(
        "villager_actions_complete",
        runtime_actions == sorted(expected_actions.keys()) and atlas_actions == sorted(expected_actions.keys()),
        {"expected_actions": sorted(expected_actions.keys()), "runtime_actions": runtime_actions, "atlas_actions": atlas_actions},
    )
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
                    height_px = y1 - y0
                    height_range = v_exp.get("visible_height_px_range", [128, 160])
                    if not (int(height_range[0]) <= height_px <= int(height_range[1])):
                        group_errors.append(f"f{frame_idx}:height_px={height_px} outside={height_range}")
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
        atlas_cfg = config["atlas_builder"]
        high_cell = int(atlas_cfg["villager_cell_high_px"])
        low_cell = int(atlas_cfg["villager_cell_low_px"])
        tier_contracts = {
            "high": {
                "cell": high_cell,
                "display_scale": float(atlas_cfg.get("villager_high_display_scale", 1.0)),
                "filter": str(atlas_cfg.get("villager_high_filter", "linear")),
            },
            "low": {
                "cell": low_cell,
                "display_scale": float(atlas_cfg.get("villager_low_display_scale", 2.0)),
                "filter": str(atlas_cfg.get("villager_low_filter", "nearest")),
            },
        }
        check(f"villager_{action}_atlas_layout", spec.get("columns") == frame_count and spec.get("rows") == len(directions), {"columns": spec.get("columns"), "rows": spec.get("rows")})
        for tier, contract in tier_contracts.items():
            cell = contract["cell"]
            tier_data = spec.get(tier, {})
            expected_size = [frame_count * cell, len(directions) * cell]
            contract_errors = []
            if tier_data.get("cell_px") != cell:
                contract_errors.append(f"cell_px={tier_data.get('cell_px')} expected={cell}")
            try:
                scale_ok = abs(float(tier_data.get("display_scale", -1.0)) - contract["display_scale"]) < 1e-6
            except (TypeError, ValueError):
                scale_ok = False
            if not scale_ok:
                contract_errors.append(f"display_scale={tier_data.get('display_scale')} expected={contract['display_scale']}")
            if tier_data.get("filter") != contract["filter"]:
                contract_errors.append(f"filter={tier_data.get('filter')} expected={contract['filter']}")
            if tier_data.get("size_px") != expected_size:
                contract_errors.append(f"size_px={tier_data.get('size_px')} expected={expected_size}")
            check(f"villager_{action}_{tier}_tier_contract", not contract_errors, {"cell": cell, "display_scale": contract["display_scale"], "filter": contract["filter"], "errors": contract_errors})
            for kind in ("beauty", "mask"):
                rel = tier_data.get(kind)
                expected_sha = tier_data.get(f"{kind}_sha256")
                p = root / "runtime" / rel if rel else root / "__missing__"
                ok, stats, _ = check_png(p, (frame_count * cell, len(directions) * cell), True)
                hash_ok = p.is_file() and sha256_file(p) == expected_sha
                check(f"villager_{action}_{tier}_{kind}_atlas", ok and hash_ok, {"path": rel, "size": stats.get("size"), "hash_ok": hash_ok, "problems": stats.get("problems") or stats.get("error")})

    # 3b. P01/P14/P15 delivery views (same model, same materials; runtime copies + hashes).
    expected_views = v_exp.get("views", {})
    views = villager.get("views", {})
    view_keys = set(views.keys()) if isinstance(views, dict) else set()
    check(
        "villager_views_complete",
        view_keys == set(expected_views.keys()),
        {"expected": sorted(expected_views.keys()), "actual": sorted(view_keys)},
    )
    for view_name, view_size in expected_views.items():
        entry = views.get(view_name, {}) if isinstance(views, dict) else {}
        rel = entry.get("path") if isinstance(entry, dict) else None
        expected_sha = entry.get("sha256") if isinstance(entry, dict) else None
        view_path = root / "runtime" / rel if rel else root / "__missing__"
        ok, stats, _ = check_png(view_path, (int(view_size[0]), int(view_size[1])), True)
        hash_ok = view_path.is_file() and sha256_file(view_path) == expected_sha
        check(
            f"villager_view_{view_name}",
            ok and hash_ok,
            {"path": rel, "size": stats.get("size"), "hash_ok": hash_ok, "problems": stats.get("problems") or stats.get("error")},
        )

    # 4. Town center: 768x768 / anchor (384,560) / 5x5 visual footprint (logic UNSET), P03 views, mask, shadow.
    town = assets.get("town_center", {})
    t_exp = expected_assets["town_center"]
    draft_town = draft.get("assets", {}).get("town_center", {}) if isinstance(draft.get("assets"), dict) else {}
    town_canvas = list(t_exp["canvas"])
    town_anchor = list(t_exp["anchor_px"])
    check("town_center_present", bool(town), {"draft_id": town.get("draft_id")})
    metadata_errors: list[str] = []
    if town.get("canvas") != town_canvas:
        metadata_errors.append(f"canvas={town.get('canvas')} expected={town_canvas}")
    if town.get("anchor_px") != town_anchor:
        metadata_errors.append(f"anchor_px={town.get('anchor_px')} expected={town_anchor}")
    if town.get("front_axis") != t_exp.get("front_axis", "local_+Y"):
        metadata_errors.append(f"front_axis={town.get('front_axis')} expected={t_exp.get('front_axis', 'local_+Y')}")
    if town.get("logical_footprint") != "UNSET":
        metadata_errors.append(f"logical_footprint={town.get('logical_footprint')} expected=UNSET")
    if town.get("visual_footprint_cells") != t_exp.get("visual_footprint_cells", [5, 5]):
        metadata_errors.append(f"visual_footprint_cells={town.get('visual_footprint_cells')} expected={t_exp.get('visual_footprint_cells', [5, 5])}")
    status_value = str(town.get("visual_footprint_status", ""))
    if "PROVISIONAL" not in status_value or "VISUAL" not in status_value or "NOT_LOGIC" not in status_value:
        metadata_errors.append(f"visual_footprint_status={status_value!r} must be provisional visual-only not logic data")
    if town.get("visual_footprint_diamond_px") != t_exp.get("visual_footprint_diamond_px", {"width": 640, "height": 320}):
        metadata_errors.append(f"visual_footprint_diamond_px={town.get('visual_footprint_diamond_px')}")
    for key in ("canvas", "anchor_px", "front_axis", "logical_footprint", "visual_footprint_cells"):
        if draft_town.get(key) != town.get(key):
            metadata_errors.append(f"draft {key}={draft_town.get(key)} != runtime {town.get(key)}")
    check("town_center_metadata", not metadata_errors, {"errors": metadata_errors, "canvas": town.get("canvas"), "anchor_px": town.get("anchor_px"), "footprint": town.get("visual_footprint_cells")})

    sprite_entry = town.get("sprite", {}) if isinstance(town.get("sprite"), dict) else {}
    sprite_rel = sprite_entry.get("path")
    sprite_sha = sprite_entry.get("sha256")
    sprite_p = root / "runtime" / sprite_rel if sprite_rel else root / "__missing__"
    ok_s, stats_s, img_s = check_png(sprite_p, tuple(town_canvas), True)
    sprite_errors: list[str] = []
    if not ok_s:
        sprite_errors.append(f"png:{stats_s.get('problems') or stats_s.get('error')}")
    if not (sprite_p.is_file() and sha256_file(sprite_p) == sprite_sha):
        sprite_errors.append("sprite_sha256_mismatch")
    bbox = stats_s.get("bbox") if ok_s else None
    tm = int(t_exp.get("no_crop_margin_px", 4))
    if not bbox:
        sprite_errors.append("missing_alpha_bbox")
    else:
        x0, y0, x1, y1 = bbox
        w, h = img_s.size
        if x0 < tm or y0 < tm or x1 > w - tm or y1 > h - tm:
            sprite_errors.append(f"crop_touches_margin bbox={bbox}")
        diamond = t_exp.get("visual_footprint_diamond_px", {"width": 640, "height": 320})
        half_w = int(diamond["width"]) // 2
        half_h = int(diamond["height"]) // 2
        ax, ay = town_anchor
        if x0 < ax - half_w - 8 or x1 > ax + half_w + 8:
            sprite_errors.append(f"footprint_x_outside_5x5 bbox=({x0},{x1}) allowed=[{ax - half_w - 8},{ax + half_w + 8}]")
        if y1 > ay + half_h + 8:
            sprite_errors.append(f"ground_contact_y1={y1} exceeds_5x5_bottom={ay + half_h + 8}")
        min_width = int(t_exp.get("visual_min_sprite_width_px", 520))
        if (x1 - x0) < min_width:
            sprite_errors.append(f"sprite_width={x1 - x0} below_5x5_visual_min={min_width}")
    check("town_center_game_sprite", not sprite_errors, {"bbox": bbox, "crop_margin_px": tm, "errors": sprite_errors, "size": stats_s.get("size")})

    mask_entry = town.get("mask", {}) if isinstance(town.get("mask"), dict) else {}
    mask_rel = mask_entry.get("path")
    mask_sha = mask_entry.get("sha256")
    mask_p = root / "runtime" / mask_rel if mask_rel else root / "__missing__"
    ok_m, stats_m, img_m = check_png(mask_p, tuple(town_canvas), True)
    mask_hash_ok = mask_p.is_file() and sha256_file(mask_p) == mask_sha
    check("town_center_mask_png", ok_m and mask_hash_ok, {"path": mask_rel, "size": stats_m.get("size"), "hash_ok": mask_hash_ok, "problems": stats_m.get("problems") or stats_m.get("error")})
    frac, masked_count, beauty_count = team_fraction(sprite_p, mask_p) if sprite_p.is_file() and mask_p.is_file() else (0.0, 0, 0)
    frac_ok = t_exp["team_mask"]["min_fraction_of_opaque_bbox"] <= frac <= t_exp["team_mask"]["max_fraction_of_opaque_bbox"]
    check("town_center_local_team_mask", ok_m and ok_s and frac_ok, {"fraction": round(frac, 5), "masked_pixels": masked_count, "opaque_pixels": beauty_count, "range": [t_exp["team_mask"]["min_fraction_of_opaque_bbox"], t_exp["team_mask"]["max_fraction_of_opaque_bbox"]]})

    shadow_entry = town.get("shadow", {}) if isinstance(town.get("shadow"), dict) else {}
    shadow_rel = shadow_entry.get("path")
    shadow_sha = shadow_entry.get("sha256")
    shadow_p = root / "runtime" / shadow_rel if shadow_rel else root / "__missing__"
    ok_sh, stats_sh, _ = check_png(shadow_p, tuple(town_canvas), True)
    shadow_hash_ok = shadow_p.is_file() and sha256_file(shadow_p) == shadow_sha
    soft_shadow = stats_sh.get("alpha_min") == 0 and stats_sh.get("alpha_max", 0) > 0 and stats_sh.get("partial_pixels", 0) > 0
    check("town_center_shadow_separate", ok_sh and shadow_hash_ok and soft_shadow, {"path": shadow_rel, "size": stats_sh.get("size"), "alpha_range": [stats_sh.get("alpha_min"), stats_sh.get("alpha_max")], "partial_pixels": stats_sh.get("partial_pixels"), "hash_ok": shadow_hash_ok})

    expected_town_views = t_exp.get("views", {})
    town_views = town.get("views", {}) if isinstance(town.get("views"), dict) else {}
    check(
        "town_views_complete",
        set(town_views.keys()) == set(expected_town_views.keys()),
        {"expected": sorted(expected_town_views.keys()), "actual": sorted(town_views.keys())},
    )
    for view_name, view_size in expected_town_views.items():
        entry = town_views.get(view_name, {}) if isinstance(town_views.get(view_name), dict) else {}
        rel = entry.get("path")
        expected_sha = entry.get("sha256")
        p = root / "runtime" / rel if rel else root / "__missing__"
        ok, stats, _ = check_png(p, (int(view_size[0]), int(view_size[1])), True)
        hash_ok = p.is_file() and sha256_file(p) == expected_sha
        check_id = f"town_center_control_view_{view_name}" if view_name in ("front_orthographic", "back_orthographic", "left_orthographic", "right_orthographic", "plan") else f"town_center_view_{view_name}"
        check(check_id, ok and hash_ok, {"path": rel, "size": stats.get("size"), "hash_ok": hash_ok, "problems": stats.get("problems") or stats.get("error")})
    breakdown_entry = town_views.get("breakdown", {}) if isinstance(town_views.get("breakdown"), dict) else {}
    raw_panels = breakdown_entry.get("raw_panels", {}) if isinstance(breakdown_entry.get("raw_panels"), dict) else {}
    expected_groups = list(t_exp.get("breakdown_groups", []))
    check("town_center_view_breakdown_groups", set(raw_panels.keys()) == set(expected_groups), {"expected": expected_groups, "actual": sorted(raw_panels.keys())})

    preview_errors: list[str] = []
    preview_sheets = town.get("preview_sheets", {}) if isinstance(town.get("preview_sheets"), dict) else {}
    for key, rel in t_exp.get("preview_sheets", {}).items():
        if preview_sheets.get(key) != rel:
            preview_errors.append(f"preview_sheets.{key}={preview_sheets.get(key)} expected={rel}")
        if draft_town.get("preview_sheets", {}).get(key) != preview_sheets.get(key):
            preview_errors.append(f"draft preview_sheets.{key} mismatch")
        p = root / rel
        if not p.is_file():
            preview_errors.append(f"missing:{rel}")
            continue
        try:
            with Image.open(p) as im:
                if im.format != "PNG" or im.width < 200 or im.height < 200:
                    preview_errors.append(f"invalid:{rel} format={im.format} size={im.size}")
        except Exception as exc:  # pragma: no cover - corrupted fixture
            preview_errors.append(f"unreadable:{rel}:{exc}")
    check("town_preview_sheets", not preview_errors, {"errors": preview_errors})

    # 5. Palm layers, variants, P06 views, crown edge hygiene, and separate shadow.
    palm = assets.get("palm_tree", {})
    p_exp = expected_assets["palm_tree"]
    check("palm_tree_present", bool(palm), {"draft_id": palm.get("draft_id")})
    check("palm_tree_metadata", palm.get("canvas") == p_exp["canvas"] and palm.get("anchor_px") == p_exp["anchor_px"], {"canvas": palm.get("canvas"), "anchor_px": palm.get("anchor_px")})
    layers = palm.get("layers", {})
    palm_layer_bbox_errors: list[str] = []
    for role in p_exp["layer_roles"]:
        rel = layers.get(role, {}).get("path")
        p = root / "runtime" / rel if rel else root / "__missing__"
        ok, stats, img = check_png(p, tuple(p_exp["canvas"]), True)
        check(f"palm_tree_layer_{role}", ok, {"path": rel, "size": stats.get("size"), "alpha_range": [stats.get("alpha_min"), stats.get("alpha_max")], "problems": stats.get("problems") or stats.get("error")})
        if role in ("trunk", "canopy", "full_preview") and stats.get("bbox"):
            x0, y0, x1, y1 = stats["bbox"]
            w, h = p_exp["canvas"]
            if x0 < 4 or y0 < 4 or x1 > w - 4 or y1 > h - 4:
                palm_layer_bbox_errors.append(f"{role}:crop_touches_margin bbox={stats['bbox']}")
        if role == "shadow" and img is not None:
            check("palm_tree_shadow_separate_soft_alpha", stats.get("alpha_min") == 0 and stats.get("alpha_max", 0) > 0 and stats.get("partial_pixels", 0) > 0, {"alpha_range": [stats.get("alpha_min"), stats.get("alpha_max")], "partial_pixels": stats.get("partial_pixels")})
        if role == "canopy" and img is not None:
            rgba = img.convert("RGB")
            a = img.getchannel("A")
            lumas = []
            for (r, g, b), alpha in zip(rgba.getdata(), a.getdata()):
                if 8 <= alpha <= 220:
                    luma = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
                    lumas.append(luma)
            total = len(lumas)
            mean_luma = sum(lumas) / total if total else 0.0
            extreme = sum(1 for v in lumas if v < 0.02 or v > 0.98) / total if total else 1.0
            check("palm_canopy_transparent_edge_no_white_black_fringe", total > 100 and 0.04 <= mean_luma <= 0.92 and extreme <= 0.15, {"semi_transparent_pixels": total, "mean_edge_luma": round(mean_luma, 5), "extreme_white_black_fraction": round(extreme, 5)})
    check("palm_tree_layers_no_crop", not palm_layer_bbox_errors, {"errors": palm_layer_bbox_errors})
    trunk_layer = layers.get("trunk", {}).get("path")
    canopy_layer = layers.get("canopy", {}).get("path")
    check("palm_trunk_canopy_layer_paths_separate", bool(trunk_layer) and bool(canopy_layer) and trunk_layer != canopy_layer, {"trunk": trunk_layer, "canopy": canopy_layer})
    expected_palm_variants = list(p_exp.get("variants_required", []))
    palm_variants = palm.get("variants", {}) if isinstance(palm.get("variants"), dict) else {}
    variant_errors: list[str] = []
    variant_hashes: set[str] = set()
    for vname in expected_palm_variants:
        entry = palm_variants.get(vname, {})
        rel = entry.get("path") if isinstance(entry, dict) else None
        expected_sha = entry.get("sha256") if isinstance(entry, dict) else None
        vp = root / "runtime" / rel if rel else root / "__missing__"
        ok, stats, _ = check_png(vp, tuple(p_exp["canvas"]), True)
        hash_ok = vp.is_file() and sha256_file(vp) == expected_sha
        if not ok or not hash_ok:
            variant_errors.append(f"{vname}: ok={ok} hash_ok={hash_ok} path={rel}")
        if stats.get("bbox"):
            x0, y0, x1, y1 = stats["bbox"]
            w, h = p_exp["canvas"]
            if x0 < 4 or y0 < 4 or x1 > w - 4 or y1 > h - 4:
                variant_errors.append(f"{vname}:crop_touches_margin bbox={stats['bbox']}")
        if expected_sha:
            variant_hashes.add(expected_sha)
    if len(expected_palm_variants) >= 2 and len(variant_hashes) < 2:
        variant_errors.append("palm variants are not visually distinct (identical hashes)")
    check("palm_tree_variants", set(palm_variants.keys()) >= set(expected_palm_variants) and not variant_errors, {"expected": expected_palm_variants, "actual": sorted(palm_variants.keys()), "errors": variant_errors})

    def check_env_views(asset_name: str, asset: dict) -> None:
        expected_views = expected_assets[asset_name].get("views", {})
        views = asset.get("views", {}) if isinstance(asset.get("views"), dict) else {}
        check(
            f"environment_views_{asset_name}",
            set(views.keys()) == set(expected_views.keys()),
            {"expected": sorted(expected_views.keys()), "actual": sorted(views.keys())},
        )
        for view_name, view_size in expected_views.items():
            entry = views.get(view_name, {}) if isinstance(views.get(view_name), dict) else {}
            rel = entry.get("path")
            expected_sha = entry.get("sha256")
            vp = root / "runtime" / rel if rel else root / "__missing__"
            ok, stats, _ = check_png(vp, (int(view_size[0]), int(view_size[1])), True)
            hash_ok = vp.is_file() and sha256_file(vp) == expected_sha
            label_info = entry.get("material_order") if view_name == "material_detail" else None
            check(
                f"environment_view_{asset_name}_{view_name}",
                ok and hash_ok,
                {"path": rel, "size": stats.get("size"), "hash_ok": hash_ok, "problems": stats.get("problems") or stats.get("error"), "material_order": label_info},
            )

    check_env_views("palm_tree", palm)

    # 6. Environment / resource samples, shadows, P07/P08/P11 views.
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
        check_env_views(asset_name, asset)

    # 7. Terrain: seamless topdown masters, 96-tile connection coverage, edge semantics, legacy contrast, atlas strip.
    terrain = runtime.get("terrain", {})
    t_terrain = expected_assets["terrain"]
    tile_order = list(t_terrain["tile_order"])
    check("terrain_present", bool(terrain), {"tile_count": len(terrain.get("tiles", {}))})
    check("terrain_tile_order_complete", terrain.get("tile_order") == tile_order and len(terrain.get("tiles", {})) == len(tile_order), {"actual_count": len(terrain.get("tile_order", [])), "expected_count": len(tile_order)})

    config_terrain_errors: list[str] = []
    pairs_cfg = t_terrain.get("connection_pairs", {})
    if set(pairs_cfg.keys()) != {"grass_sand", "sand_water", "grass_water"}:
        config_terrain_errors.append(f"connection_pairs keys={sorted(pairs_cfg.keys())}")
    union_masks: set[int] = set()
    for pair_name, pdef in pairs_cfg.items():
        masks = sorted(int(name.rsplit("_", 1)[1]) for name in pdef.get("tiles", []))
        if masks != list(range(1, 16)):
            config_terrain_errors.append(f"{pair_name}: masks={masks}")
        union_masks.update(masks)
        if pdef.get("center") not in ("grass", "sand", "water") or pdef.get("overlay") not in ("grass", "sand", "water"):
            config_terrain_errors.append(f"{pair_name}: invalid center/overlay")
    shapes_cfg = t_terrain.get("connection_shapes", {})
    expected_shape_names = {"straight_edge", "outer_corner", "inner_corner", "t_junction", "cross"}
    if set(shapes_cfg.keys()) != expected_shape_names:
        config_terrain_errors.append(f"connection_shapes keys={sorted(shapes_cfg.keys())}")
    shape_masks: set[int] = set()
    for shape_name, sdef in shapes_cfg.items():
        masks = [int(v) for v in sdef.get("masks", [])]
        if not masks:
            config_terrain_errors.append(f"shape {shape_name} has no masks")
        shape_masks.update(masks)
    if shape_masks != set(range(1, 16)):
        config_terrain_errors.append(f"shape mask union={sorted(shape_masks)}")
    triple_key = t_terrain.get("triple_junction_tile", "")
    if triple_key not in tile_order:
        config_terrain_errors.append(f"triple junction tile {triple_key!r} missing from tile_order")
    for base_kind, names in t_terrain.get("base_tiles", {}).items():
        if len(names) != 16:
            config_terrain_errors.append(f"base {base_kind} variant count={len(names)} expected=16")
        for name in names:
            if name not in tile_order:
                config_terrain_errors.append(f"base tile {name} missing from tile_order")
    check("terrain_connection_contract", not config_terrain_errors, {"errors": config_terrain_errors})

    runtime_terrain_errors: list[str] = []
    runtime_tiles = terrain.get("tiles", {})
    if set(runtime_tiles.keys()) != set(tile_order):
        runtime_terrain_errors.append(f"runtime tiles keys mismatch: missing={sorted(set(tile_order) - set(runtime_tiles.keys()))[:6]} extra={sorted(set(runtime_tiles.keys()) - set(tile_order))[:6]}")
    rt_pairs = terrain.get("connection_pairs", {})
    for pair_name, pdef in pairs_cfg.items():
        for name in pdef.get("tiles", []):
            if name not in runtime_tiles:
                runtime_terrain_errors.append(f"missing connection tile {name}")
        if set(rt_pairs.get(pair_name, {}).get("tiles", [])) != set(pdef.get("tiles", [])):
            runtime_terrain_errors.append(f"runtime connection_pair {pair_name} tiles mismatch")
    if terrain.get("triple_junction_tile") != triple_key:
        runtime_terrain_errors.append("runtime triple_junction_tile mismatch")
    check("terrain_connection_coverage", not runtime_terrain_errors, {"errors": runtime_terrain_errors[:20]})

    topdown_errors: list[str] = []
    master_means: dict[str, tuple[float, float, float]] = {}
    expected_masters = {"sand": "sand", "grass": "grass", "shallow_water": "shallow_water"}
    masters_manifest = terrain.get("topdown_masters", {})
    for key, filename in expected_masters.items():
        entry = masters_manifest.get(key, {}) if isinstance(masters_manifest.get(key), dict) else {}
        rel = entry.get("path")
        mp = root / "runtime" / rel if rel else root / "__missing__"
        if not mp.is_file():
            topdown_errors.append(f"{key}: missing file {rel}")
            continue
        if sha256_file(mp) != entry.get("sha256"):
            topdown_errors.append(f"{key}: sha mismatch")
        with Image.open(mp) as raw_img:
            if raw_img.format != "PNG" or raw_img.size != (512, 512):
                topdown_errors.append(f"{key}: format/size {raw_img.format}/{raw_img.size}")
            if np is not None:
                arr = np.asarray(raw_img.convert("RGB"), dtype=np.float64)
                seam_h = float(np.abs(arr[:, 0, :] - arr[:, -1, :]).mean())
                inner_h = float(np.abs(arr[:, 1:, :] - arr[:, :-1, :]).mean())
                seam_v = float(np.abs(arr[0, :, :] - arr[-1, :, :]).mean())
                inner_v = float(np.abs(arr[1:, :, :] - arr[:-1, :, :]).mean())
                if seam_h > inner_h * 2.2 + 1.0 or seam_v > inner_v * 2.2 + 1.0:
                    topdown_errors.append(f"{key}: seam discontinuity h={seam_h:.3f}/{inner_h:.3f} v={seam_v:.3f}/{inner_v:.3f}")
                master_means[key] = tuple(float(v) for v in arr.mean(axis=(0, 1)))
            else:
                topdown_errors.append("numpy unavailable for seam check")
    check("terrain_topdown_masters", not topdown_errors, {"errors": topdown_errors, "masters": sorted(masters_manifest.keys())})

    for key in tile_order:
        entry = runtime_tiles.get(key, {})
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

    # Substantive connection edge semantics: masked edges must match the overlay terrain master colour,
    # unmasked edges and the tile center must match the center terrain master colour.
    semantics_errors: list[str] = []
    if master_means and np is not None:
        edge_points = {1: (32, 16), 2: (96, 16), 4: (96, 48), 8: (32, 48)}
        for pair_name, pdef in pairs_cfg.items():
            center = str(pdef.get("center"))
            overlay = str(pdef.get("overlay"))
            center_key = "shallow_water" if center == "water" else center
            overlay_key = "shallow_water" if overlay == "water" else overlay
            if center_key not in master_means or overlay_key not in master_means:
                continue
            center_mean = np.array(master_means[center_key])
            overlay_mean = np.array(master_means[overlay_key])
            for name in pdef.get("tiles", []):
                mask = int(name.rsplit("_", 1)[1])
                rel = runtime_tiles.get(name, {}).get("path")
                tp = root / "runtime" / rel if rel else root / "__missing__"
                if not tp.is_file():
                    semantics_errors.append(f"{name}: missing")
                    continue
                with Image.open(tp) as timg:
                    arr = np.asarray(timg.convert("RGBA"), dtype=np.float64)
                for bit, (px, py) in edge_points.items():
                    pixel = arr[py, px, :3]
                    d_center = float(np.linalg.norm(pixel - center_mean))
                    d_overlay = float(np.linalg.norm(pixel - overlay_mean))
                    if np.abs(d_center - d_overlay) < 4.0:
                        semantics_errors.append(f"{name}: edge bit {bit} ambiguous center={d_center:.1f} overlay={d_overlay:.1f}")
                    elif mask & bit:
                        if not (d_overlay < d_center):
                            semantics_errors.append(f"{name}: masked edge bit {bit} looks like center ({d_center:.1f} vs {d_overlay:.1f})")
                    else:
                        if not (d_center < d_overlay):
                            semantics_errors.append(f"{name}: unmasked edge bit {bit} looks like overlay ({d_center:.1f} vs {d_overlay:.1f})")
                center_px = arr[32, 64, :3]
                if mask == 15:
                    dc = float(np.linalg.norm(center_px - center_mean))
                    do = float(np.linalg.norm(center_px - overlay_mean))
                    if not (dc < do):
                        semantics_errors.append(f"{name}: cross center does not preserve center terrain ({dc:.1f} vs {do:.1f})")
    else:
        semantics_errors.append("master mean colours unavailable")
    check("terrain_connection_edge_semantics", not semantics_errors, {"errors": semantics_errors[:20], "error_count": len(semantics_errors)})

    # Quantitative boundary continuity / seam smoothness (M1B-R3-E):
    # 1) broad soft transition band (not a 1-pixel hard step); 2) bounded local weight gradient;
    # 3) masked edges remain overlay-consistent; 4) opposite parallel unmasked edges must carry
    #    the same periodic tangential profile so repeated shoreline tiles meet without a seam.
    smoothness_errors: list[str] = []
    smoothness_metrics: list[dict[str, Any]] = []
    if master_means and np is not None:
        def _edge_profile(weight_map: np.ndarray, along_di: bool, side: float, samples: int = 41) -> np.ndarray:
            t = np.linspace(-0.42, 0.42, samples, dtype=np.float64)
            if along_di:
                dj = np.full_like(t, side * 0.5)
                di = t
            else:
                di = np.full_like(t, side * 0.5)
                dj = t
            # inverse of build_terrain_tiles._tile_geometry: dx=64*(di-dj), dy=32*(di+dj)
            px = np.clip(np.rint(64.0 * (di - dj) + 63.5).astype(np.int64), 0, 127)
            py = np.clip(np.rint(32.0 * (di + dj) + 31.5).astype(np.int64), 0, 63)
            return weight_map[py, px]

        for pair_name, pdef in pairs_cfg.items():
            center = str(pdef.get("center"))
            overlay = str(pdef.get("overlay"))
            center_key = "shallow_water" if center == "water" else center
            overlay_key = "shallow_water" if overlay == "water" else overlay
            if center_key not in master_means or overlay_key not in master_means:
                smoothness_errors.append(f"{pair_name}: master means unavailable")
                continue
            c_mean = np.asarray(master_means[center_key], dtype=np.float64)
            o_mean = np.asarray(master_means[overlay_key], dtype=np.float64)
            vec = o_mean - c_mean
            denom = float(np.dot(vec, vec))
            if denom < 1e-6:
                smoothness_errors.append(f"{pair_name}: center/overlay colours indistinguishable")
                continue
            for name in pdef.get("tiles", []):
                mask = int(name.rsplit("_", 1)[1])
                rel = runtime_tiles.get(name, {}).get("path")
                tp = root / "runtime" / rel if rel else root / "__missing__"
                if not tp.is_file():
                    smoothness_errors.append(f"{name}: missing")
                    continue
                arr = np.asarray(Image.open(tp).convert("RGBA"), dtype=np.float64)
                opaque = arr[..., 3] > 200
                if not opaque.any():
                    smoothness_errors.append(f"{name}: no opaque pixels")
                    continue
                weight = np.clip(((arr[..., :3] - c_mean) @ vec) / denom, 0.0, 1.0)
                soft = float((((weight > 0.15) & (weight < 0.85)) & opaque).sum() / opaque.sum())
                gx = np.abs(weight[:, 1:] - weight[:, :-1])
                vx = opaque[:, 1:] & opaque[:, :-1]
                gy = np.abs(weight[1:, :] - weight[:-1, :])
                vy = opaque[1:, :] & opaque[:-1, :]
                grads = np.concatenate([gx[vx], gy[vy]]) if (vx.any() or vy.any()) else np.array([0.0])
                max_grad = float(grads.max())
                masked_means = []
                for bit, along_di, side in ((1, False, -1.0), (2, True, -1.0), (4, False, 1.0), (8, True, 1.0)):
                    # bit1=west(edge di=-.5 -> sample along dj); bit2=north(edge dj=-.5 -> along di);
                    # bit4=east(di=+.5); bit8=south(dj=+.5).
                    if mask & bit:
                        prof = _edge_profile(weight, along_di, side)
                        masked_means.append(float(prof.mean()))
                min_masked = min(masked_means) if masked_means else 0.0
                seam_diffs = []
                if not (mask & 1) and not (mask & 4):
                    seam_diffs.append(float(np.abs(_edge_profile(weight, False, -1.0) - _edge_profile(weight, False, 1.0)).mean()))
                if not (mask & 2) and not (mask & 8):
                    seam_diffs.append(float(np.abs(_edge_profile(weight, True, -1.0) - _edge_profile(weight, True, 1.0)).mean()))
                max_seam = max(seam_diffs) if seam_diffs else 0.0
                smoothness_metrics.append({
                    "tile": name,
                    "soft_fraction": round(soft, 4),
                    "max_gradient": round(max_grad, 4),
                    "min_masked_edge_weight": round(min_masked, 4),
                    "max_parallel_edge_seam": round(max_seam, 4),
                })
                if soft < 0.18:
                    smoothness_errors.append(f"{name}: hard/tiny transition soft_fraction={soft:.3f} (<0.18)")
                if max_grad > 0.34:
                    smoothness_errors.append(f"{name}: abrupt boundary gradient={max_grad:.3f} (>0.34)")
                if min_masked < 0.80:
                    smoothness_errors.append(f"{name}: masked edge not overlay-consistent mean={min_masked:.3f} (<0.80)")
                if max_seam > 0.065:
                    smoothness_errors.append(f"{name}: opposite edge seam profile mismatch={max_seam:.3f} (>0.065)")
    else:
        smoothness_errors.append("master mean colours / numpy unavailable")
    smooth_summary = {
        "tiles_checked": len(smoothness_metrics),
        "min_soft_fraction": round(min((m["soft_fraction"] for m in smoothness_metrics), default=0.0), 4),
        "max_gradient": round(max((m["max_gradient"] for m in smoothness_metrics), default=0.0), 4),
        "min_masked_edge_weight": round(min((m["min_masked_edge_weight"] for m in smoothness_metrics), default=0.0), 4),
        "max_parallel_edge_seam": round(max((m["max_parallel_edge_seam"] for m in smoothness_metrics), default=0.0), 4),
    }
    check(
        "terrain_connection_smoothness",
        not smoothness_errors,
        {"errors": smoothness_errors[:30], "error_count": len(smoothness_errors), "summary": smooth_summary},
    )

    triple_errors: list[str] = []
    triple_entry = runtime_tiles.get(triple_key, {})
    triple_rel = triple_entry.get("path")
    triple_p = root / "runtime" / triple_rel if triple_rel else root / "__missing__"
    ok_tri, stats_tri, img_tri = check_png(triple_p, (128, 64), True)
    if not ok_tri:
        triple_errors.append(f"triple tile invalid: {stats_tri.get('problems') or stats_tri.get('error')}")
    if img_tri is not None:
        base_hash = sha256_file(triple_p)
        for base_names in t_terrain.get("base_tiles", {}).values():
            for bn in base_names[:1]:
                brel = runtime_tiles.get(bn, {}).get("path")
                bp = root / "runtime" / brel if brel else None
                if bp and bp.is_file() and sha256_file(bp) == base_hash and triple_rel != brel:
                    triple_errors.append(f"triple tile identical to base {bn}")
    check("terrain_triple_junction_tile", not triple_errors, {"path": triple_rel, "errors": triple_errors})

    # Legacy left-right transition samples (kept for continuity with earlier validator IDs).
    for key in t_terrain.get("legacy_transition_tiles", ["sand_grass_transition", "sand_water_transition"]):
        rel = runtime_tiles.get(key, {}).get("path")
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

    # 9. Optional Godot 4.8 runtime evidence checks (clean vs annotated screenshot groups + real-computed log markers).
    if args.require_godot_evidence:
        expected_clean = {
            "01_standard_1280x720.png": (1280, 720),
            "01b_standard_960x540.png": (960, 540),
            "02_tree_occlusion_closeup_1280x720.png": (1280, 720),
            "03_building_occlusion_closeup_1280x720.png": (1280, 720),
            "04_directions_idle_walk_1280x720.png": (1280, 720),
            "05_teamcolor_quality_tiers_1280x720.png": (1280, 720),
        }
        expected_annotated = {
            "02_tree_occlusion_annotated_1280x720.png": (1280, 720),
            "03_building_occlusion_annotated_1280x720.png": (1280, 720),
            "04_directions_idle_walk_annotated_1280x720.png": (1280, 720),
            "05_teamcolor_quality_tiers_annotated_1280x720.png": (1280, 720),
            "06_grid_calibration_annotated_1280x720.png": (1280, 720),
            "07_orientation_compass_annotated_1280x720.png": (1280, 720),
        }
        screenshot_shas: dict[str, str] = {}
        for group_label, folder, expected in (("clean", "screenshots", expected_clean), ("annotated", "annotated", expected_annotated)):
            group_dir = root / folder
            actual_names = sorted(p.name for p in group_dir.glob("*.png")) if group_dir.is_dir() else []
            check(f"godot_{group_label}_group_files", actual_names == sorted(expected), {"folder": folder, "actual": actual_names, "expected": sorted(expected)})
            for name, (ew, eh) in expected.items():
                shot_path = group_dir / name
                if not shot_path.is_file():
                    check(f"godot_{group_label}_screenshot_{name}", False, {"error": "missing_file", "path": str(shot_path)})
                    continue
                with Image.open(shot_path) as shot:
                    rgb = shot.convert("RGB")
                    stats = {"size": list(shot.size), "mode": shot.mode, "sha256": sha256_file(shot_path), "bytes": shot_path.stat().st_size}
                    stat = ImageStat.Stat(rgb)
                    variance_ok = max(stat.stddev) > 0.5
                    size_ok = shot.size == (ew, eh)
                    check(f"godot_{group_label}_screenshot_{name}", size_ok and variance_ok, {**stats, "expected_size": [ew, eh], "stddev": [round(v, 3) for v in stat.stddev]})
                    screenshot_shas[f"{group_label}:{name}"] = stats["sha256"]
        for clean_name, annotated_name in (
            ("02_tree_occlusion_closeup_1280x720.png", "02_tree_occlusion_annotated_1280x720.png"),
            ("03_building_occlusion_closeup_1280x720.png", "03_building_occlusion_annotated_1280x720.png"),
            ("04_directions_idle_walk_1280x720.png", "04_directions_idle_walk_annotated_1280x720.png"),
            ("05_teamcolor_quality_tiers_1280x720.png", "05_teamcolor_quality_tiers_annotated_1280x720.png"),
        ):
            clean_sha = screenshot_shas.get(f"clean:{clean_name}")
            annotated_sha = screenshot_shas.get(f"annotated:{annotated_name}")
            check(
                f"godot_clean_vs_annotated_{clean_name[:2]}",
                bool(clean_sha and annotated_sha and clean_sha != annotated_sha),
                {"clean_sha256": clean_sha, "annotated_sha256": annotated_sha},
            )
        # Verify 05 lower half actually contains local team-coloured pixels (high=blue, low=red).
        shot_05 = root / "screenshots" / "05_teamcolor_quality_tiers_1280x720.png"
        if shot_05.is_file():
            with Image.open(shot_05) as shot:
                rgb = shot.convert("RGB")
                lower = rgb.crop((0, rgb.height // 2, rgb.width, rgb.height))
                blue_pixels = 0
                red_pixels = 0
                for r, g, b in lower.getdata():
                    if b > 90 and b > r * 1.35 and b > g * 1.10:
                        blue_pixels += 1
                    if r > 90 and r > b * 1.35 and r > g * 1.20:
                        red_pixels += 1
                check(
                    "godot_screenshot_05_lower_team_colors",
                    blue_pixels >= 50 and red_pixels >= 50,
                    {"lower_half_blue_pixels": blue_pixels, "lower_half_red_pixels": red_pixels, "min_required_each": 50},
                )

        log_path = root / "godot_prototype.log"
        if not log_path.is_file():
            check("godot_prototype_log_markers", False, {"error": "missing_file"})
            check("godot_quality_tier_marker", False, {"error": "missing_file"})
            check("godot_screenshot_log_groups", False, {"error": "missing_file"})
        else:
            log_text = log_path.read_text(encoding="utf-8", errors="replace")
            log_lines = log_text.splitlines()
            marker_checks: dict[str, bool] = {}
            ok_lines = _lines_with_prefix(log_lines, "GODOT_PROTOTYPE_OK")
            ok_tokens = parse_key_values(ok_lines[0]) if len(ok_lines) == 1 else {}
            marker_checks["GODOT_PROTOTYPE_OK"] = (
                len(ok_lines) == 1
                and ok_tokens.get("clean_screenshots") == str(len(expected_clean))
                and ok_tokens.get("annotated_screenshots") == str(len(expected_annotated))
                and ok_tokens.get("failures") == "0"
            )
            import_lines = _lines_with_prefix(log_lines, "ASSET_IMPORT_LOAD_CHECK")
            import_tokens = parse_key_values(import_lines[0]) if len(import_lines) == 1 else {}
            marker_checks["ASSET_IMPORT_LOAD_CHECK"] = len(import_lines) == 1 and import_tokens.get("ok") == "true" and import_tokens.get("failures") == "0"
            direction_lines = _lines_with_prefix(log_lines, "DIRECTION_ANIMATION_SWITCH")
            direction_tokens = parse_key_values(direction_lines[0]) if len(direction_lines) == 1 else {}
            expected_switch = {
                "idle": str(len(directions) * int(expected_actions.get("idle", 0))),
                "walk": str(len(directions) * int(expected_actions.get("walk", 0))),
                "gather": str(len(directions) * int(expected_actions.get("gather", 0))),
                "build": str(len(directions) * int(expected_actions.get("build", 0))),
            }
            switch_ok = len(direction_lines) == 1 and direction_tokens.get("ok") == "true"
            for action_name, expected_value in expected_switch.items():
                switch_ok = switch_ok and direction_tokens.get(f"{action_name}_changes") == expected_value
                switch_ok = switch_ok and direction_tokens.get(f"{action_name}_expected") == expected_value
            marker_checks["DIRECTION_ANIMATION_SWITCH"] = switch_ok
            iso_lines = _lines_with_prefix(log_lines, "GODOT_ISO_CALIBRATION")
            iso_tokens = parse_key_values(iso_lines[0]) if len(iso_lines) == 1 else {}
            try:
                iso_delta = float(iso_tokens.get("map_to_local_max_delta_px", "nan"))
                iso_roundtrip = float(iso_tokens.get("roundtrip_max_cells", "nan"))
            except ValueError:
                iso_delta = float("nan")
                iso_roundtrip = float("nan")
            marker_checks["GODOT_ISO_CALIBRATION"] = (
                len(iso_lines) == 1
                and math.isfinite(iso_delta)
                and math.isfinite(iso_roundtrip)
                and iso_delta <= 0.001
                and iso_roundtrip <= 0.000001
                and iso_tokens.get("used_cells") == "529"
                and iso_tokens.get("pass") == "true"
            )
            tree_lines = _lines_with_prefix(log_lines, "TREE_SORT_KEY_POSITION_CHECK")
            tree_tokens = parse_key_values(tree_lines[0]) if len(tree_lines) == 1 else {}
            marker_checks["TREE_SORT_KEY_POSITION_CHECK"] = (
                len(tree_lines) == 1
                and tree_tokens.get("behind_before_tree") == "true"
                and tree_tokens.get("front_after_tree") == "true"
                and tree_tokens.get("note") == "sort_key_position_only_not_pixel_occlusion_assertion"
            )
            building_lines = _lines_with_prefix(log_lines, "BUILDING_SORT_KEY_POSITION_CHECK")
            building_tokens = parse_key_values(building_lines[0]) if len(building_lines) == 1 else {}
            marker_checks["BUILDING_SORT_KEY_POSITION_CHECK"] = (
                len(building_lines) == 1
                and building_tokens.get("behind_before_building") == "true"
                and building_tokens.get("front_after_building") == "true"
                and building_tokens.get("note") == "sort_key_position_only_not_pixel_occlusion_assertion"
            )
            auto_lines = _lines_with_prefix(log_lines, "TERRAIN_AUTOTILE_CHECK")
            auto_ok = len(auto_lines) >= 1
            for auto_line in auto_lines:
                auto_tokens = parse_key_values(auto_line)
                try:
                    auto_ok = auto_ok and (
                        auto_tokens.get("ok") == "true"
                        and int(auto_tokens.get("base_cells", "0")) > 0
                        and int(auto_tokens.get("grass_sand_edges", "0")) > 0
                        and int(auto_tokens.get("sand_water_edges", "0")) > 0
                        and int(auto_tokens.get("grass_water_edges", "0")) > 0
                        and auto_tokens.get("used_cells") == "529"
                    )
                except ValueError:
                    auto_ok = False
            marker_checks["TERRAIN_AUTOTILE_CHECK"] = auto_ok
            orient_lines = _lines_with_prefix(log_lines, "ORIENTATION_COMPASS_CHECK")
            orient_tokens = parse_key_values(orient_lines[0]) if len(orient_lines) == 1 else {}
            marker_checks["ORIENTATION_COMPASS_CHECK"] = (
                len(orient_lines) == 1
                and orient_tokens.get("order") == ",".join(CANONICAL_DIRECTIONS)
                and orient_tokens.get("n_up") == "true"
                and orient_tokens.get("s_down") == "true"
                and orient_tokens.get("e_right") == "true"
                and orient_tokens.get("w_left") == "true"
                and orient_tokens.get("ok") == "true"
            )
            zoom_lines = _lines_with_prefix(log_lines, "SCALE_ZOOM_CHECK")
            zoom_tokens = parse_key_values(zoom_lines[0]) if len(zoom_lines) == 1 else {}
            marker_checks["SCALE_ZOOM_CHECK"] = (
                len(zoom_lines) == 1
                and zoom_tokens.get("near") == "1.50"
                and zoom_tokens.get("standard") == "1.00"
                and zoom_tokens.get("far") == "0.65"
                and zoom_tokens.get("captures") == "3"
                and zoom_tokens.get("ok") == "true"
            )
            marker_checks["NO_FAILURE_MARKERS"] = "GODOT_PROTOTYPE_FAIL" not in log_text
            marker_checks["LEGACY_OCCLUSION_MARKERS_ABSENT"] = (
                not _lines_with_prefix(log_lines, "TREE_OCCLUSION_SORT")
                and not _lines_with_prefix(log_lines, "BUILDING_OCCLUSION_SORT")
            )
            check("godot_prototype_log_markers", all(marker_checks.values()), {"path": str(log_path), "sha256": sha256_file(log_path), "markers": marker_checks})

            quality_lines = _lines_with_prefix(log_lines, "QUALITY_TIER_CHECK")
            quality_tokens = parse_key_values(quality_lines[0]) if len(quality_lines) == 1 else {}
            quality_required = {
                "high_atlas_loaded": "true",
                "low_atlas_loaded": "true",
                "high_mask_loaded": "true",
                "low_mask_loaded": "true",
                "high_cell": str(config["atlas_builder"]["villager_cell_high_px"]),
                "low_cell": str(config["atlas_builder"]["villager_cell_low_px"]),
                "high_display_scale": "1.0",
                "low_display_scale": "2.0",
                "high_filter": str(config["atlas_builder"].get("villager_high_filter", "linear")),
                "low_filter": str(config["atlas_builder"].get("villager_low_filter", "nearest")),
                "high_team": "blue",
                "low_team": "red",
                "pass": "true",
            }
            quality_mismatches = {key: {"actual": quality_tokens.get(key), "expected": expected} for key, expected in quality_required.items() if quality_tokens.get(key) != expected}
            check(
                "godot_quality_tier_marker",
                len(quality_lines) == 1 and not quality_mismatches,
                {"line_count": len(quality_lines), "mismatches": quality_mismatches, "line": quality_lines[0] if len(quality_lines) == 1 else quality_lines},
            )

            shot_lines = _lines_with_prefix(log_lines, "SCREENSHOT ")
            logged_groups: dict[str, list[str]] = {"screenshots": [], "annotated": []}
            for line in shot_lines:
                tokens = parse_key_values(line)
                group = tokens.get("group", "")
                name = tokens.get("name", "")
                if group in logged_groups and name:
                    logged_groups[group].append(name)
            group_ok = (
                sorted(logged_groups["screenshots"]) == sorted(expected_clean)
                and sorted(logged_groups["annotated"]) == sorted(expected_annotated)
                and len(shot_lines) == len(expected_clean) + len(expected_annotated)
            )
            check("godot_screenshot_log_groups", group_ok, {"logged_groups": logged_groups, "expected_clean": sorted(expected_clean), "expected_annotated": sorted(expected_annotated), "screenshot_log_line_count": len(shot_lines)})

        required_previews = [
            "asset_contact_sheet.png",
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
            "scale_zoom_check.png",
            "m1b_r2_vs_m1b_r3_comparison.png",
        ]
        preview_errors: list[str] = []
        preview_info: dict[str, Any] = {}
        for name in required_previews:
            pp = root / "previews" / name
            if not pp.is_file():
                preview_errors.append(f"missing:{name}")
                continue
            try:
                with Image.open(pp) as pim:
                    if pim.format != "PNG" or pim.width < 200 or pim.height < 100:
                        preview_errors.append(f"invalid:{name} format={pim.format} size={pim.size}")
                    preview_info[name] = {"size": list(pim.size), "sha256": sha256_file(pp)}
            except Exception as exc:  # pragma: no cover
                preview_errors.append(f"unreadable:{name}:{exc}")
        runtime_text = manifest_path.read_text(encoding="utf-8", errors="replace")
        for unreferenced_name in (
            "m1b_r2_vs_m1b_r3_comparison",
            "m1b_r3e_vs_r4a_comparison",
            "villager_material_texture_board",
            "villager_uv_wireframe_sheet",
            "villager_game_closeup_2x",
        ):
            if unreferenced_name in runtime_text:
                preview_errors.append(f"{unreferenced_name} preview must not be referenced by runtime_manifest.json")
        if "scale_zoom_check" in runtime_text:
            preview_errors.append("scale_zoom_check preview must not be referenced by runtime_manifest.json")
        check("previews_required_and_unreferenced", not preview_errors, {"errors": preview_errors, "previews": preview_info})

        report_errors: list[str] = []
        report_path = root / "previews" / "preview_generation_report.json"
        report_info: dict[str, Any] = {}
        if not report_path.is_file():
            report_errors.append("missing:previews/preview_generation_report.json")
        else:
            try:
                preport = json.loads(report_path.read_text(encoding="utf-8"))
                report_info = preport
                if preport.get("schema_version") != "m1b-preview-generation-report-v1":
                    report_errors.append(f"unexpected schema_version={preport.get('schema_version')}")
                missing_list = preport.get("missing")
                if not isinstance(missing_list, list) or missing_list:
                    report_errors.append(f"generator missing panels={missing_list}")
                tvs = preport.get("town_views_sheet", {}) if isinstance(preport.get("town_views_sheet"), dict) else {}
                if tvs.get("missing_panels"):
                    report_errors.append(f"town views sheet missing panels={tvs.get('missing_panels')}")
                if not tvs.get("breakdown_preview_exists", False):
                    report_errors.append("town views sheet breakdown preview not present at generation")
                if tvs.get("breakdown_source") != "buildings/egypt/age_01/town_center/town_center_breakdown.png":
                    report_errors.append(f"unexpected breakdown source={tvs.get('breakdown_source')}")
                src_path = root / "runtime" / str(tvs.get("breakdown_source", ""))
                if not src_path.is_file():
                    report_errors.append("runtime breakdown source file missing")
                present = preport.get("required_previews_present", {}) if isinstance(preport.get("required_previews_present"), dict) else {}
                for req_name in ("town_center_views_sheet.png", "town_center_breakdown.png", "terrain_mosaic_check.png"):
                    if not present.get(req_name, False):
                        report_errors.append(f"required preview not reported present:{req_name}")
            except Exception as exc:
                report_errors.append(f"unreadable:{exc}")
        check("preview_generation_report", not report_errors, {"errors": report_errors, "report": report_info})

    failed = [c for c in checks if not c["passed"]]
    report = {
        "schema_version": "m1b-asset-validator-v3",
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
