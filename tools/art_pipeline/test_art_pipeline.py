#!/usr/bin/env python3
"""Static self-test and validator negative-fixture guards for the Warfire M1B P0 art pipeline."""

from __future__ import annotations

import hashlib
import json
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PIPE = Path(__file__).resolve().parent


def require(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_rgba(path: Path, size: tuple[int, int], draw_fn) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw_fn(draw, img)
    img.save(path, format="PNG", optimize=False)
    return sha256_file(path)


def _write_rgb(path: Path, size: tuple[int, int], draw_fn) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, (32, 42, 48))
    draw = ImageDraw.Draw(img)
    draw_fn(draw, img)
    img.save(path, format="PNG", optimize=False)
    return sha256_file(path)


def _direction_validation_fixture(config: dict) -> dict:
    entries = {}
    for direction in config["directions"]:
        entry = config["direction_table"][direction]
        entries[direction] = {
            "grid_vector": list(entry["grid_vector"]),
            "blender_world_vector": list(entry["blender_world_vector"]),
            "expected_screen_unit_vector": list(entry["screen_unit_vector"]),
            "observed_screen_unit_vector": list(entry["screen_unit_vector"]),
            "angle_error_deg": 0.0,
            "pass": True,
        }
    return {
        "schema_version": "m1b-direction-validation-v1",
        "projection_method": "fixture",
        "rig_forward_local": [0.0, 1.0, 0.0],
        "screen_y_axis": "down",
        "tolerance_deg": config["direction_projection_tolerance_deg"],
        "directions": entries,
        "max_angle_error_deg": 0.0,
        "pass": True,
    }


def build_validator_fixture(root: Path, config: dict, config_path: Path) -> None:
    """Create a compact complete valid render directory for validator positive/negative tests."""
    directions = config["directions"]
    v_exp = config["expected_assets"]["villager"]
    t_exp = config["expected_assets"]["town_center"]
    runtime_dir = root / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    (root / "manifest_draft.json").write_text(json.dumps({"schema_version": "fixture-draft"}, indent=2) + "\n", encoding="utf-8")

    calibration = {
        "pass": True,
        "thresholds_px": {
            "max_ground_error": 0.05,
            "max_anchor_error": 0.05,
            "max_footprint_error": 0.05,
            "max_height_scale_error": 0.05,
        },
        "checks": {
            "max_ground_projection_error_px": 0.0,
            "anchor_projection_error_px": 0.0,
            "max_footprint_corner_error_px": 0.0,
            "height_scale_error_px": 0.0,
        },
    }
    (root / "camera_calibration.json").write_text(json.dumps(calibration, indent=2) + "\n", encoding="utf-8")

    # Villager: 112 beauty frames + one shared local mask; every frame differs by one pixel.
    mask_rel = "units/egypt/age_01/villager/fixture_mask.png"
    mask_sha = _write_rgba(root / "runtime" / mask_rel, (256, 256), lambda d, im: d.rectangle((120, 70, 123, 199), fill=(255, 255, 255, 255)))
    runtime_frames: dict[str, dict[str, list[dict]]] = {}
    for action, frame_count in v_exp["actions"].items():
        runtime_frames[action] = {}
        for direction in directions:
            frames = []
            for frame in range(frame_count):
                rel = f"units/egypt/age_01/villager/{action}/{action}_{direction}_{frame:03d}.png"
                color = (170, 110 + (frame * 7) % 50, 70, 255)
                beauty_sha = _write_rgba(
                    root / "runtime" / rel,
                    (256, 256),
                    lambda d, im, c=color, f=frame: (
                        d.rectangle((100, 70, 155, 199), fill=c),
                        d.rectangle((102 + f, 80, 103 + f, 81), fill=(20 + f, 40, 60, 255)),
                    ),
                )
                frames.append(
                    {
                        "frame": frame,
                        "texture": rel,
                        "mask_texture": mask_rel,
                        "texture_sha256": beauty_sha,
                        "mask_texture_sha256": mask_sha,
                    }
                )
            runtime_frames[action][direction] = frames

    atlas_cfg = config["atlas_builder"]
    high_cell = int(atlas_cfg["villager_cell_high_px"])
    low_cell = int(atlas_cfg["villager_cell_low_px"])
    atlases: dict[str, dict] = {}
    for action, frame_count in v_exp["actions"].items():
        columns, rows = frame_count, len(directions)
        atlases[action] = {"columns": columns, "rows": rows}
        for tier, cell, scale, filter_name in (
            ("high", high_cell, float(atlas_cfg["villager_high_display_scale"]), atlas_cfg["villager_high_filter"]),
            ("low", low_cell, float(atlas_cfg["villager_low_display_scale"]), atlas_cfg["villager_low_filter"]),
        ):
            size = (columns * cell, rows * cell)
            beauty_rel = f"atlases/villager_{action}_{tier}.png"
            mask_atlas_rel = f"atlases/villager_{action}_mask_{tier}.png"
            beauty_sha = _write_rgba(root / "runtime" / beauty_rel, size, lambda d, im: d.rectangle((0, 0, 8, 8), fill=(200, 150, 90, 255)))
            mask_atlas_sha = _write_rgba(root / "runtime" / mask_atlas_rel, size, lambda d, im: d.rectangle((0, 0, 4, 4), fill=(255, 255, 255, 255)))
            atlases[action][tier] = {
                "cell_px": cell,
                "display_scale": scale,
                "filter": filter_name,
                "beauty": beauty_rel,
                "mask": mask_atlas_rel,
                "beauty_sha256": beauty_sha,
                "mask_sha256": mask_atlas_sha,
                "size_px": list(size),
            }

    # Town center: 768x768 / anchor (384,560), 5x5 visual footprint fields, shadow, P03 views, previews.
    town_base = "buildings/egypt/age_01/town_center"
    town_sprite_rel = f"{town_base}/town_center_game.png"
    town_mask_rel = f"{town_base}/town_center_mask.png"
    town_shadow_rel = f"{town_base}/town_center_shadow.png"
    town_sprite_sha = _write_rgba(
        root / "runtime" / town_sprite_rel,
        tuple(t_exp["canvas"]),
        lambda d, im: d.rectangle((100, 160, 660, 600), fill=(190, 150, 95, 255)),
    )
    town_mask_sha = _write_rgba(
        root / "runtime" / town_mask_rel,
        tuple(t_exp["canvas"]),
        lambda d, im: d.rectangle((300, 250, 319, 399), fill=(255, 255, 255, 255)),
    )
    town_shadow_sha = _write_rgba(
        root / "runtime" / town_shadow_rel,
        tuple(t_exp["canvas"]),
        lambda d, im: d.rectangle((120, 360, 660, 660), fill=(32, 24, 18, 128)),
    )
    town_views = {}
    for view_name, view_size in t_exp.get("views", {}).items():
        rel = f"{town_base}/town_center_{view_name}.png"
        sha = _write_rgba(
            root / "runtime" / rel,
            (int(view_size[0]), int(view_size[1])),
            lambda d, im: d.rectangle((20, 20, 140, 120), fill=(170, 130, 85, 255)),
        )
        town_views[view_name] = {"path": rel, "sha256": sha, "bytes": (root / "runtime" / rel).stat().st_size, "canvas": list(view_size)}
    # Raw breakdown panels are referenced by views.breakdown.raw_panels.
    for group in t_exp.get("breakdown_groups", []):
        rel = f"{town_base}/breakdown/{group}.png"
        sha = _write_rgba(root / "runtime" / rel, (640, 640), lambda d, im: d.rectangle((40, 40, 220, 200), fill=(150, 120, 80, 255)))
        town_views["breakdown"].setdefault("raw_panels", {})[group] = {"path": rel, "sha256": sha, "bytes": (root / "runtime" / rel).stat().st_size}
    town_preview_sizes = {"views_sheet": (1200, 900), "breakdown": (1920, 1360), "materials": (1200, 760)}
    for key, rel in t_exp.get("preview_sheets", {}).items():
        _write_rgb(root / rel, town_preview_sizes.get(key, (600, 400)), lambda d, im, k=key: d.rectangle((30, 30, 300 + len(k) * 8, 240), fill=(150, 120, 85)))

    def write_env_views(asset_name: str) -> dict:
        entries = {}
        for view_name, view_size in config["expected_assets"][asset_name].get("views", {}).items():
            rel = f"environment/{asset_name}/views/{view_name}.png"
            sha = _write_rgba(
                root / "runtime" / rel,
                (int(view_size[0]), int(view_size[1])),
                lambda d, im: d.rectangle((20, 20, 120, 120), fill=(140, 150, 95, 255)),
            )
            entry = {"path": rel, "sha256": sha, "bytes": (root / "runtime" / rel).stat().st_size}
            if view_name == "material_detail":
                entry["material_order"] = ["fixture material"]
            entries[view_name] = entry
        return entries

    # Palm layers + variant B + views.
    palm_layers = {}
    for role, size in (("trunk", (384, 448)), ("canopy", (384, 448)), ("shadow", (384, 448)), ("full_preview", (384, 448))):
        rel = f"environment/palm_tree/palm_tree_{role}.png"
        if role == "shadow":
            sha = _write_rgba(root / "runtime" / rel, size, lambda d, im: d.rectangle((100, 200, 280, 260), fill=(30, 25, 20, 128)))
        elif role == "canopy":
            sha = _write_rgba(root / "runtime" / rel, size, lambda d, im: d.rectangle((90, 60, 290, 260), fill=(80, 125, 60, 128)))
        else:
            sha = _write_rgba(root / "runtime" / rel, size, lambda d, im: d.rectangle((150, 80, 230, 360), fill=(120, 90, 55, 255)))
        palm_layers[role] = {"path": rel, "sha256": sha}
    variant_b_rel = "environment/palm_tree/palm_tree_variant_b_full_preview.png"
    variant_b_sha = _write_rgba(root / "runtime" / variant_b_rel, (384, 448), lambda d, im: d.rectangle((140, 90, 240, 350), fill=(135, 105, 70, 255)))
    palm_variants = {
        "variant_a": {"path": palm_layers["full_preview"]["path"], "sha256": palm_layers["full_preview"]["sha256"], "canvas": [384, 448]},
        "variant_b": {"path": variant_b_rel, "sha256": variant_b_sha, "canvas": [384, 448]},
    }
    palm_views = write_env_views("palm_tree")

    # Environment / resource assets.
    env_assets = {}
    for asset_name in ("desert_shrub", "rock", "berry_bush", "gold_mine"):
        sprite_rel = f"environment/{asset_name}/{asset_name}.png"
        shadow_rel = f"environment/{asset_name}/{asset_name}_shadow.png"
        sprite_sha = _write_rgba(root / "runtime" / sprite_rel, (256, 256), lambda d, im: d.rectangle((100, 100, 155, 180), fill=(120, 140, 80, 255)))
        shadow_sha = _write_rgba(root / "runtime" / shadow_rel, (256, 256), lambda d, im: d.rectangle((90, 170, 165, 205), fill=(20, 18, 15, 128)))
        env_assets[asset_name] = {
            "draft_id": f"fixture.{asset_name}",
            "canvas": [256, 256],
            "anchor_px": [128, 192],
            "sprite": {"path": sprite_rel, "sha256": sprite_sha},
            "shadow": {"path": shadow_rel, "sha256": shadow_sha},
            "views": write_env_views(asset_name),
            "front_axis": "local_+Y",
        }

    # Terrain: invoke the real terrain builder (topdown masters + 96 tiles), then mirror into runtime/.
    terrain_cfg = config["expected_assets"]["terrain"]
    terrain_build = subprocess.run(
        [sys.executable, str(PIPE / "terrain_builder" / "build_terrain_tiles.py"), "--render-dir", str(root), "--config", str(config_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if terrain_build.returncode != 0:
        raise RuntimeError(f"fixture terrain builder failed: {terrain_build.stderr[-800:]}")
    tile_order = list(terrain_cfg["tile_order"])
    runtime_tiles_dir = runtime_dir / "terrain"
    runtime_masters_dir = runtime_dir / "terrain_topdown"
    runtime_tiles_dir.mkdir(parents=True, exist_ok=True)
    runtime_masters_dir.mkdir(parents=True, exist_ok=True)
    for key in tile_order:
        shutil.copy2(root / "raw" / "terrain" / f"{key}.png", runtime_tiles_dir / f"{key}.png")
    tiles = {}
    for key in tile_order:
        rel = f"terrain/{key}.png"
        path = runtime_dir / rel
        tiles[key] = {"path": rel, "sha256": sha256_file(path), "bytes": path.stat().st_size}
    topdown_masters = {}
    for key, raw_rel in terrain_cfg.get("topdown_masters", {}).items():
        src = root / raw_rel
        dst_rel = raw_rel[4:] if raw_rel.startswith("raw/") else raw_rel  # terrain_topdown/<name>.png
        dst = runtime_dir / dst_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        topdown_masters[key] = {"path": dst_rel, "sha256": sha256_file(dst), "bytes": dst.stat().st_size, "canvas": [512, 512]}
    atlas_path = runtime_dir / "atlases" / "terrain_atlas.png"
    atlas_path.parent.mkdir(parents=True, exist_ok=True)
    terrain_atlas = Image.new("RGBA", (128 * len(tile_order), 64), (0, 0, 0, 0))
    for idx, key in enumerate(tile_order):
        with Image.open(runtime_tiles_dir / f"{key}.png") as tile_img:
            terrain_atlas.alpha_composite(tile_img.convert("RGBA"), (idx * 128, 0))
    terrain_atlas.save(atlas_path, format="PNG", optimize=False)

    validation = _direction_validation_fixture(config)
    views = {}
    for view_name, view_size in v_exp.get("views", {}).items():
        rel = f"villager_views/{view_name}.png"
        sha = _write_rgba(
            root / "runtime" / rel,
            (int(view_size[0]), int(view_size[1])),
            lambda d, im: d.rectangle((20, 20, 110, 110), fill=(190, 150, 95, 255)),
        )
        views[view_name] = {"path": rel, "sha256": sha, "bytes": (root / "runtime" / rel).stat().st_size, "canvas": list(view_size)}

    # M1B-R4-A fixture metadata: original Style Kit maps, image-node audit, high-detail geometry, bake and UV source.
    style_cfg = config.get("style_kit", {})
    geom_cfg = config.get("villager_geometry_contract", {})
    required_material_keys = list(style_cfg.get("materials_required", []))
    texture_size = int(style_cfg.get("texture_size_px", 1024))
    fixture_textures: dict[str, dict] = {}
    fixture_maps = {
        "basecolor": (144, 112, 79),
        "roughness": (168, 168, 168),
        "normal": (128, 128, 255),
        "ao": (225, 225, 225),
    }
    for map_name, rgb in fixture_maps.items():
        rel = f"textures/fixture_{map_name}.png"
        sha = _write_rgb(root / rel, (texture_size, texture_size), lambda d, im, c=rgb: d.rectangle((0, 0, texture_size - 1, texture_size - 1), fill=c))
        path = root / rel
        fixture_textures[map_name] = {
            "path": rel,
            "sha256": sha,
            "bytes": path.stat().st_size,
            "size_px": [texture_size, texture_size],
            "colorspace": "sRGB" if map_name == "basecolor" else "Non-Color",
        }
    tex_materials = {}
    for key in required_material_keys:
        tex_materials[key] = {
            "display_name": f"Fixture {key}",
            "pattern": "fixture",
            "roughness_base": 0.7,
            "metallic": 0.0,
            "image_texture_node_count": 4,
            "uv_map": "UVMap",
            "basecolor": dict(fixture_textures["basecolor"]),
            "roughness": dict(fixture_textures["roughness"]),
            "normal": dict(fixture_textures["normal"]),
            "ao": dict(fixture_textures["ao"]),
        }
    texture_manifest_rel = "textures/texture_manifest.json"
    texture_manifest = {
        "schema_version": "m1b-r4a-style-kit-textures-v2",
        "generated_by": "tools/art_pipeline/style_kit/textures.py",
        "texture_size_px": texture_size,
        "maps_per_material": ["basecolor", "roughness", "normal", "ao"],
        "original_work": True,
        "external_pixels_used": False,
        "ai_generated_images_used": False,
        "reference_images_sampled": False,
        "materials": tex_materials,
    }
    (root / texture_manifest_rel).write_text(json.dumps(texture_manifest, indent=2) + "\n", encoding="utf-8")
    texture_manifest_sha = sha256_file(root / texture_manifest_rel)
    material_audit = [
        {
            "name": f"Egypt_Fixture_{key}",
            "style_kit_key": key,
            "image_texture_node_count": 4,
            "image_textures": [fixture_textures[m]["path"] for m in ("basecolor", "roughness", "normal", "ao")],
        }
        for key in required_material_keys
    ]
    required_roles = list(geom_cfg.get("required_part_roles", []))
    fixture_bones = [
        "root", "pelvis", "spine", "head",
        "upper_arm_L", "lower_arm_L", "hand_L", "upper_arm_R", "lower_arm_R", "hand_R",
        "thigh_L", "shin_L", "foot_L", "thigh_R", "shin_R", "foot_R",
        "cloth_sash", "cloth_back",
        "thumb_L", "index_L", "middle_L", "ring_L", "pinky_L",
        "thumb_R", "index_R", "middle_R", "ring_R", "pinky_R",
    ]
    source_parts = [
        {"name": f"fixture_part_{idx}", "role": role, "vertices": 64, "triangles": 96, "modifier_stack": "Subdivision Surface", "material_slots": ["Egypt_Fixture_skin"]}
        for idx, role in enumerate(required_roles)
    ]
    geometry_audit = {
        "schema_version": "m1b-r4a-geometry-audit-v1",
        "source_mode": "fixture high-detail Subdivision/Bevel/Solidify/Cloth-grid/Curve workflow; no Voxel Remesh final surface",
        "source_part_count": max(int(geom_cfg.get("minimum_source_parts", 120)) + 5, len(source_parts)),
        "source_parts": source_parts,
        "final_body_vertices": max(int(geom_cfg.get("minimum_final_vertices", 24000)) + 100, 24100),
        "final_body_polygons": 30000,
        "final_body_triangles": max(int(geom_cfg.get("minimum_final_triangles", 40000)) + 100, 40100),
        "final_team_vertices": 100,
        "final_team_triangles": 150,
        "total_final_vertices": 24200,
        "total_final_triangles": 41000,
        "bone_count": len(fixture_bones),
        "bones": fixture_bones,
        "bone_contract": "16 core + 10 finger + 2 cloth helpers",
        "no_voxel_remesh_final_surface": True,
        "applied_modeling_operations": ["Subdivision Surface", "Bevel", "Solidify", "Parametric cloth grid", "Blender Curve tubes"],
        "body_uv": {"layer_names": ["UVMap"], "loop_count": 100, "mapped_loops": 100, "coverage": 1.0, "uv_min": [0.0, 0.0], "uv_max": [1.0, 1.0], "nondegenerate_faces": 60},
        "team_uv": {"layer_names": ["UVMap"], "loop_count": 40, "mapped_loops": 40, "coverage": 1.0, "uv_min": [0.0, 0.0], "uv_max": [1.0, 1.0], "nondegenerate_faces": 20},
        "materials": material_audit,
    }
    bake_rel = f"textures/bakes/villager_cycles_ao_{texture_size}.png"
    bake_sha = _write_rgb(root / bake_rel, (texture_size, texture_size), lambda d, im: d.rectangle((0, 0, texture_size - 1, texture_size - 1), fill=(210, 210, 210)))
    bake_entry = {"ok": True, "bake_type": "AO", "engine": "CYCLES", "device": "CPU", "samples": 16, "resolution_px": [texture_size, texture_size], "path": bake_rel, "sha256": bake_sha, "bytes": (root / bake_rel).stat().st_size}
    source_blend_rel = "sources/egypt_villager.blend"
    source_blend_path = root / source_blend_rel
    source_blend_path.parent.mkdir(parents=True, exist_ok=True)
    source_blend_path.write_bytes(b"fixture blender source placeholder")
    source_blend_sha = sha256_file(source_blend_path)
    uv_layout_rel = "sources/villager_uv_layout.json"
    uv_layout_path = root / uv_layout_rel
    uv_layout_path.write_text(json.dumps({"schema_version": "m1b-r4a-uv-layout-v1", "components": {"body": {"exported_edges": [[[0.0, 0.0], [1.0, 1.0]]]}, "team": {"exported_edges": [[[0.0, 0.0], [1.0, 1.0]]]}}}) + "\n", encoding="utf-8")
    uv_layout_sha = sha256_file(uv_layout_path)
    fixture_action_counts = {name: int(count) for name, count in v_exp["actions"].items()}
    fixture_villager_draft = {
        "draft_id": "fixture.villager",
        "style_kit": {
            "schema_version": texture_manifest["schema_version"],
            "texture_size_px": texture_size,
            "original_work": True,
            "external_pixels_used": False,
            "ai_generated_images_used": False,
            "reference_images_sampled": False,
            "texture_manifest": {"path": texture_manifest_rel, "sha256": texture_manifest_sha, "bytes": (root / texture_manifest_rel).stat().st_size},
            "material_audit": material_audit,
        },
        "geometry_audit": geometry_audit,
        "anchor_projection_audit": {"schema_version": "m1b-r4a-anchor-projection-v1", "expected_anchor_px": v_exp["anchor_px"], "canvas": [256, 256], "max_error_px": 0.0, "tolerance_px": 0.05, "pass": True},
        "grounding_audit": {
            "schema_version": "m1b-r4a-grounding-audit-v1",
            "max_penetration_px": 0.0,
            "tolerance_px": 0.5,
            "pass": True,
            "actions": {name: {"frames": count, "min_z_per_frame": [0.0] * count, "min_z": 0.0} for name, count in fixture_action_counts.items()},
        },
        "cycles_ao_bake": bake_entry,
        "source_blend_entry": {"path": source_blend_rel, "sha256": source_blend_sha, "bytes": source_blend_path.stat().st_size},
        "source_blend": source_blend_rel,
        "source_blend_sha256": source_blend_sha,
        "uv_layout_source": {"path": uv_layout_rel, "sha256": uv_layout_sha, "bytes": uv_layout_path.stat().st_size},
    }

    runtime_manifest = {
        "schema_version": "m1b-p0-runtime-manifest-v2",
        "status": "P0_FIXTURE",
        "not_content_package": True,
        "directions": directions,
        "direction_table": config["direction_table"],
        "direction_projection_tolerance_deg": config["direction_projection_tolerance_deg"],
        "direction_validation": validation,
        "team_colors": config.get("team_colors", {}),
        "assets": {
            "villager": {
                "draft_id": "fixture.villager",
                "canvas": v_exp["canvas"],
                "anchor_px": v_exp["anchor_px"],
                "directions": directions,
                "views": views,
                "runtime_frames": runtime_frames,
                "atlases": atlases,
            },
            "town_center": {
                "draft_id": "fixture.town_center",
                "canvas": t_exp["canvas"],
                "anchor_px": t_exp["anchor_px"],
                "front_axis": "local_+Y",
                "model_height_world": 3.7,
                "logical_footprint": "UNSET",
                "visual_footprint_cells": [5, 5],
                "visual_footprint_status": "PROVISIONAL_VISUAL_REFERENCE_ONLY_NOT_LOGIC_DATA",
                "visual_footprint_diamond_px": {"width": 640, "height": 320},
                "occlusion": {"sort_anchor": "ground_contact_center"},
                "team_mask": t_exp["team_mask"],
                "sprite": {"path": town_sprite_rel, "sha256": town_sprite_sha, "canvas": [768, 768]},
                "mask": {"path": town_mask_rel, "sha256": town_mask_sha, "canvas": [768, 768]},
                "shadow": {"path": town_shadow_rel, "sha256": town_shadow_sha, "canvas": [768, 768]},
                "views": town_views,
                "preview_sheets": dict(t_exp.get("preview_sheets", {})),
            },
            "palm_tree": {
                "draft_id": "fixture.palm",
                "canvas": [384, 448],
                "anchor_px": [192, 392],
                "front_axis": "local_+Y",
                "model_height_world": 3.65,
                "layers": palm_layers,
                "variants": palm_variants,
                "views": palm_views,
            },
            **env_assets,
        },
        "terrain": {
            "tile_order": tile_order,
            "base_tiles": terrain_cfg.get("base_tiles", {}),
            "legacy_transition_tiles": terrain_cfg.get("legacy_transition_tiles", []),
            "connection_pairs": terrain_cfg.get("connection_pairs", {}),
            "connection_shapes": terrain_cfg.get("connection_shapes", {}),
            "triple_junction_tile": terrain_cfg.get("triple_junction_tile"),
            "topdown_masters": topdown_masters,
            "tiles": tiles,
            "atlas": {"path": "atlases/terrain_atlas.png", "sha256": sha256_file(atlas_path)},
        },
        "raw_to_runtime": {},
    }
    (root / "runtime_manifest.json").write_text(json.dumps(runtime_manifest, indent=2) + "\n", encoding="utf-8")
    draft_fixture = {
        "schema_version": "m1b-p0-prototype-manifest-v2",
        "status": "P0_FIXTURE",
        "not_content_package": True,
        "directions": directions,
        "direction_table": config["direction_table"],
        "direction_projection_tolerance_deg": config["direction_projection_tolerance_deg"],
        "direction_validation": validation,
        "assets": {
            "villager": fixture_villager_draft,
            "town_center": {
                "canvas": t_exp["canvas"],
                "anchor_px": t_exp["anchor_px"],
                "front_axis": "local_+Y",
                "logical_footprint": "UNSET",
                "visual_footprint_cells": [5, 5],
                "preview_sheets": dict(t_exp.get("preview_sheets", {})),
            },
        },
    }
    (root / "manifest_draft.json").write_text(json.dumps(draft_fixture, indent=2) + "\n", encoding="utf-8")

    # Godot evidence: clean screenshots/ + annotated/, log with computed markers.
    clean = {
        "01_standard_1280x720.png": (1280, 720),
        "01b_standard_960x540.png": (960, 540),
        "02_tree_occlusion_closeup_1280x720.png": (1280, 720),
        "03_building_occlusion_closeup_1280x720.png": (1280, 720),
        "04_directions_idle_walk_1280x720.png": (1280, 720),
        "05_teamcolor_quality_tiers_1280x720.png": (1280, 720),
    }
    annotated = {
        "02_tree_occlusion_annotated_1280x720.png": (1280, 720),
        "03_building_occlusion_annotated_1280x720.png": (1280, 720),
        "04_directions_idle_walk_annotated_1280x720.png": (1280, 720),
        "05_teamcolor_quality_tiers_annotated_1280x720.png": (1280, 720),
        "06_grid_calibration_annotated_1280x720.png": (1280, 720),
        "07_orientation_compass_annotated_1280x720.png": (1280, 720),
    }
    preview_specs = {
        "asset_contact_sheet.png": (1500, 1120),
        "villager_idle_8dirs.png": (900, 1100),
        "villager_walk_8dirs.png": (1100, 1100),
        "villager_gather_8dirs.png": (900, 1100),
        "villager_build_8dirs.png": (900, 1100),
        "villager_views_sheet.png": (1600, 1220),
        "town_center_views_sheet.png": (1800, 1900),
        "town_center_breakdown.png": (1920, 1360),
        "town_center_materials.png": (1200, 760),
        "environment_views_sheet.png": (1780, 1690),
        "terrain_topdown_masters.png": (1440, 1020),
        "terrain_tile_samples.png": (2138, 1954),
        "terrain_mosaic_check.png": (2752, 1456),
        "terrain_triple_junction_sample.png": (900, 520),
        "scale_zoom_check.png": (1960, 470),
        "m1b_r2_vs_m1b_r3_comparison.png": (1330, 2300),
        "villager_material_texture_board.png": (1088, 1762),
        "villager_uv_wireframe_sheet.png": (1340, 1760),
        "villager_game_closeup_2x.png": (900, 760),
        "m1b_r3e_vs_r4a_comparison.png": (1640, 1580),
    }
    for pname, psize in preview_specs.items():
        pp = root / "previews" / pname
        if not pp.is_file():
            _write_rgb(pp, psize, lambda d, im, n=pname: d.rectangle((20, 20, 200, 160), fill=(150, 120, 85)))
    preview_report = {
        "schema_version": "m1b-preview-generation-report-v1",
        "generated_by": "fixture",
        "missing": [],
        "town_views_sheet": {
            "path": "previews/town_center_views_sheet.png",
            "breakdown_source": "buildings/egypt/age_01/town_center/town_center_breakdown.png",
            "breakdown_preview": "previews/town_center_breakdown.png",
            "breakdown_preview_exists": (root / "previews" / "town_center_breakdown.png").is_file(),
            "missing_panels": [],
        },
        "required_previews_present": {n: (root / "previews" / n).is_file() for n in ("town_center_views_sheet.png", "town_center_breakdown.png", "town_center_materials.png", "environment_views_sheet.png", "terrain_topdown_masters.png", "terrain_tile_samples.png", "terrain_mosaic_check.png", "terrain_triple_junction_sample.png", "villager_idle_8dirs.png", "villager_walk_8dirs.png", "villager_gather_8dirs.png", "villager_build_8dirs.png", "villager_views_sheet.png", "villager_material_texture_board.png", "villager_uv_wireframe_sheet.png", "villager_game_closeup_2x.png", "m1b_r3e_vs_r4a_comparison.png")},
    }
    (root / "previews" / "preview_generation_report.json").write_text(json.dumps(preview_report, indent=2) + "\n", encoding="utf-8")
    for folder, shots in (("screenshots", clean), ("annotated", annotated)):
        for name, size in shots.items():
            if name == "05_teamcolor_quality_tiers_1280x720.png":
                _write_rgb(
                    root / folder / name,
                    size,
                    lambda d, im: (
                        d.rectangle((80, 100, 300, 300), fill=(210, 160, 80)),
                        d.rectangle((180, 430, 300, 650), fill=(61, 115, 217)),
                        d.rectangle((700, 430, 820, 650), fill=(214, 74, 68)),
                    ),
                )
            else:
                _write_rgb(root / folder / name, size, lambda d, im, n=name: d.rectangle((60, 60, 60 + (len(n) % 80) * 4, 60 + (len(n) % 80) * 4), fill=(180, 130, 70)))
    log_lines = [
        "ASSET_IMPORT_LOAD_CHECK ok=true checked=21 failures=0",
        "DIRECTION_ANIMATION_SWITCH idle_changes=64 idle_expected=64 walk_changes=80 walk_expected=80 gather_changes=64 gather_expected=64 build_changes=64 build_expected=64 ok=true",
        "TERRAIN_AUTOTILE_CHECK base_cells=460 grass_sand_edges=23 sand_water_edges=23 grass_water_edges=23 used_cells=529 ok=true",
        "ORIENTATION_COMPASS_CHECK order=N,NE,E,SE,S,SW,W,NW n_up=true s_down=true e_right=true w_left=true ok=true",
        "SCALE_ZOOM_CHECK near=1.50 standard=1.00 far=0.65 captures=3 ok=true",
        "GODOT_ISO_CALIBRATION tilemap_shape=ISOMETRIC layout=DIAMOND_DOWN tile_size=128x64 map_to_local_max_delta_px=0.000000000 roundtrip_max_cells=0.000000000000 used_cells=529 pass=true",
        "TREE_SORT_KEY_POSITION_CHECK behind_y=40.00 tree_y=64.00 front_y=110.00 behind_before_tree=true front_after_tree=true note=sort_key_position_only_not_pixel_occlusion_assertion",
        "BUILDING_SORT_KEY_POSITION_CHECK behind_y=-28.00 building_y=0.00 front_y=54.00 behind_before_building=true front_after_building=true note=sort_key_position_only_not_pixel_occlusion_assertion",
        "QUALITY_TIER_CHECK high_atlas_loaded=true low_atlas_loaded=true high_mask_loaded=true low_mask_loaded=true high_cell=256 low_cell=128 high_display_scale=1.0 low_display_scale=2.0 high_filter=linear low_filter=nearest high_team=blue low_team=red pass=true",
    ]
    for name in clean:
        log_lines.append(f"SCREENSHOT group=screenshots name={name} size=fixture path=fixture")
    for name in annotated:
        log_lines.append(f"SCREENSHOT group=annotated name={name} size=fixture path=fixture")
    log_lines.append("GODOT_PROTOTYPE_OK clean_screenshots=6 annotated_screenshots=6 failures=0")
    (root / "godot_prototype.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")


def run_validator(fixture: Path, config_path: Path) -> tuple[int, dict, str]:
    proc = subprocess.run(
        [
            sys.executable,
            str(PIPE / "asset_validator" / "validate_assets.py"),
            "--render-dir",
            str(fixture),
            "--config",
            str(config_path),
            "--require-godot-evidence",
        ],
        capture_output=True,
        text=True,
    )
    report_path = fixture / "validator_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    return proc.returncode, report, proc.stdout + proc.stderr


def run_negative_fixture_tests(config_path: Path, config: dict, errors: list[str]) -> None:
    with tempfile.TemporaryDirectory(prefix="warfire-art-validator-neg-") as tmp:
        base = Path(tmp) / "base"
        build_validator_fixture(base, config, config_path)
        rc, report, output = run_validator(base, config_path)
        if rc != 0 or not report.get("summary", {}).get("passed"):
            errors.append(f"validator fixture baseline should pass rc={rc} output={output[-800:]}")
            return

        def scenario(name: str, mutate, expected_failed_id: str, case_config_path: Path | None = None) -> None:
            case_dir = Path(tmp) / name
            shutil.copytree(base, case_dir)
            mutate(case_dir)
            case_rc, case_report, case_output = run_validator(case_dir, case_config_path or config_path)
            failed_ids = case_report.get("summary", {}).get("failed_ids", [])
            if case_rc == 0 or expected_failed_id not in failed_ids:
                errors.append(f"negative scenario {name} expected failure {expected_failed_id}, got rc={case_rc} failed_ids={failed_ids} output={case_output[-600:]}")

        def remove_high_atlas(case: Path) -> None:
            (case / "runtime" / "atlases" / "villager_idle_high.png").unlink()

        def remove_low_atlas(case: Path) -> None:
            (case / "runtime" / "atlases" / "villager_walk_low.png").unlink()

        def wrong_high_cell(case: Path) -> None:
            manifest_path = case / "runtime_manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["assets"]["villager"]["atlases"]["idle"]["high"]["cell_px"] = 128
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        def remove_high_mask(case: Path) -> None:
            (case / "runtime" / "atlases" / "villager_idle_mask_high.png").unlink()

        def forge_quality_marker(case: Path) -> None:
            log_path = case / "godot_prototype.log"
            lines = log_path.read_text(encoding="utf-8").splitlines()
            lines = [
                "QUALITY_TIER_CHECK high_atlas_loaded=true low_atlas_loaded=true high_cell=256 low_cell=128 low_display_scale=2.0"
                if line.startswith("QUALITY_TIER_CHECK ") else line
                for line in lines
            ]
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        def wrong_direction_manifest(case: Path) -> None:
            # 180-degree wrong table: N observed pointing straight down (toward camera/front).
            for name in ("runtime_manifest.json", "manifest_draft.json"):
                mp = case / name
                doc = json.loads(mp.read_text(encoding="utf-8"))
                doc["direction_validation"]["directions"]["N"]["observed_screen_unit_vector"] = [0.0, 1.0]
                doc["direction_validation"]["directions"]["N"]["angle_error_deg"] = 180.0
                doc["direction_validation"]["directions"]["N"]["pass"] = False
                doc["direction_validation"]["pass"] = False
                doc["direction_validation"]["max_angle_error_deg"] = 180.0
                mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def wrong_frame_count(case: Path) -> None:
            mp = case / "runtime_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            doc["assets"]["villager"]["runtime_frames"]["walk"]["N"] = doc["assets"]["villager"]["runtime_frames"]["walk"]["N"][:-1]
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def missing_action(case: Path) -> None:
            mp = case / "runtime_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            doc["assets"]["villager"]["runtime_frames"].pop("gather", None)
            doc["assets"]["villager"]["atlases"].pop("gather", None)
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def missing_view(case: Path) -> None:
            mp = case / "runtime_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            doc["assets"]["villager"]["views"].pop("back_orthographic", None)
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
            (case / "runtime" / "villager_views" / "back_orthographic.png").unlink()

        # Old/180-degree direction table supplied as a negative config fixture.
        old_config_path = Path(tmp) / "old_direction_config.json"
        old_config = json.loads(config_path.read_text(encoding="utf-8"))
        old_config["direction_table"]["N"] = {
            "grid_vector": [0, 1],
            "blender_world_vector": [0.0, 1.0],
            "screen_unit_vector": [0.8944, 0.4472],
        }
        old_config_path.write_text(json.dumps(old_config, indent=2) + "\n", encoding="utf-8")

        def missing_town_view(case: Path) -> None:
            mp = case / "runtime_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            entry = doc["assets"]["town_center"]["views"].pop("back_orthographic")
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
            (case / "runtime" / entry["path"]).unlink()

        def old_town_canvas(case: Path) -> None:
            mp = case / "runtime_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            doc["assets"]["town_center"]["canvas"] = [512, 512]
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def missing_town_mask(case: Path) -> None:
            (case / "runtime" / "buildings" / "egypt" / "age_01" / "town_center" / "town_center_mask.png").unlink()

        def wrong_town_footprint(case: Path) -> None:
            mp = case / "runtime_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            doc["assets"]["town_center"]["visual_footprint_cells"] = [3, 3]
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        scenario("missing_high_atlas", remove_high_atlas, "villager_idle_high_beauty_atlas")
        scenario("missing_low_atlas", remove_low_atlas, "villager_walk_low_beauty_atlas")
        scenario("wrong_high_cell", wrong_high_cell, "villager_idle_high_tier_contract")
        scenario("missing_high_mask", remove_high_mask, "villager_idle_high_mask_atlas")
        scenario("forged_quality_marker", forge_quality_marker, "godot_quality_tier_marker")
        scenario("old_direction_table", lambda case: None, "direction_config_contract", old_config_path)
        scenario("wrong_180_direction_validation", wrong_direction_manifest, "direction_projection_N")
        scenario("wrong_frame_count", wrong_frame_count, "villager_walk_N_frames")
        scenario("missing_action", missing_action, "villager_actions_complete")
        scenario("missing_view", missing_view, "villager_views_complete")
        scenario("missing_town_view", missing_town_view, "town_views_complete")
        scenario("old_town_canvas", old_town_canvas, "town_center_metadata")
        scenario("missing_town_mask", missing_town_mask, "town_center_mask_png")
        scenario("wrong_town_footprint", wrong_town_footprint, "town_center_metadata")

        def missing_connection_tile(case: Path) -> None:
            mp = case / "runtime_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            entry = doc["terrain"]["tiles"].pop("grass_sand_conn_07")
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
            (case / "runtime" / entry["path"]).unlink()

        def missing_env_view(case: Path) -> None:
            mp = case / "runtime_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            entry = doc["assets"]["rock"]["views"].pop("top_plan")
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
            (case / "runtime" / entry["path"]).unlink()

        scenario("missing_connection_tile", missing_connection_tile, "terrain_connection_coverage")
        scenario("missing_env_view", missing_env_view, "environment_views_rock")

        def hard_step_connection_tile(case: Path) -> None:
            # Degrade one connection tile to a binary stair-step overlay (no soft gradient) -> smoothness check must fail.
            tile_path = case / "runtime" / "terrain" / "grass_sand_conn_07.png"
            arr = np.asarray(Image.open(tile_path).convert("RGBA"), dtype=np.float64)
            grass_mean = np.asarray(Image.open(case / "raw" / "terrain_topdown" / "grass.png").convert("RGB"), dtype=np.float64).mean(axis=(0, 1))
            sand_mean = np.asarray(Image.open(case / "raw" / "terrain_topdown" / "sand.png").convert("RGB"), dtype=np.float64).mean(axis=(0, 1))
            vec = sand_mean - grass_mean
            w = np.clip(((arr[..., :3] - grass_mean) @ vec) / float(np.dot(vec, vec)), 0.0, 1.0)
            hard_rgb = np.where((w > 0.5)[..., None], sand_mean, grass_mean)
            hard = np.dstack([np.clip(np.rint(hard_rgb), 0, 255).astype(np.uint8), arr[..., 3].astype(np.uint8)])
            Image.fromarray(hard, "RGBA").save(tile_path, format="PNG")
            mp = case / "runtime_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            entry = doc["terrain"]["tiles"]["grass_sand_conn_07"]
            entry["sha256"] = sha256_file(tile_path)
            entry["bytes"] = tile_path.stat().st_size
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        scenario("hard_step_connection_tile", hard_step_connection_tile, "terrain_connection_smoothness")

        def stale_preview_report(case: Path) -> None:
            rp = case / "previews" / "preview_generation_report.json"
            rep = json.loads(rp.read_text(encoding="utf-8"))
            rep["missing"] = ["previews/town_center_breakdown.png"]
            rep["town_views_sheet"]["missing_panels"] = ["previews/town_center_breakdown.png"]
            rep["town_views_sheet"]["breakdown_preview_exists"] = False
            rp.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")

        scenario("stale_preview_report", stale_preview_report, "preview_generation_report")

        def missing_annotated_07(case: Path) -> None:
            (case / "annotated" / "07_orientation_compass_annotated_1280x720.png").unlink()

        scenario("missing_annotated_07", missing_annotated_07, "godot_annotated_group_files")

        def missing_texture_map(case: Path) -> None:
            mp = case / "textures" / "texture_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            doc["materials"]["skin"].pop("basecolor", None)
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def missing_texture_file(case: Path) -> None:
            (case / "textures" / "fixture_basecolor.png").unlink()

        def zero_image_texture_nodes(case: Path) -> None:
            mp = case / "manifest_draft.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            doc["assets"]["villager"]["style_kit"]["material_audit"][0]["image_texture_node_count"] = 0
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def bad_uv_coverage(case: Path) -> None:
            mp = case / "manifest_draft.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            doc["assets"]["villager"]["geometry_audit"]["body_uv"]["coverage"] = 0.5
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def low_topology(case: Path) -> None:
            mp = case / "manifest_draft.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            doc["assets"]["villager"]["geometry_audit"]["final_body_vertices"] = 100
            doc["assets"]["villager"]["geometry_audit"]["final_body_triangles"] = 100
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def missing_finger_bones(case: Path) -> None:
            mp = case / "manifest_draft.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            ga = doc["assets"]["villager"]["geometry_audit"]
            ga["bones"].remove("thumb_L")
            ga["bone_count"] = len(ga["bones"])
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def missing_required_role(case: Path) -> None:
            mp = case / "manifest_draft.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            parts = doc["assets"]["villager"]["geometry_audit"]["source_parts"]
            doc["assets"]["villager"]["geometry_audit"]["source_parts"] = [p for p in parts if p.get("role") != "headcloth_hood"]
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def external_texture_claim(case: Path) -> None:
            mp = case / "textures" / "texture_manifest.json"
            doc = json.loads(mp.read_text(encoding="utf-8"))
            doc["external_pixels_used"] = True
            mp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

        def missing_bake_file(case: Path) -> None:
            (case / "textures" / "bakes" / "villager_cycles_ao_1024.png").unlink()

        scenario("missing_texture_map", missing_texture_map, "villager_texture_material_complete")
        scenario("missing_texture_file", missing_texture_file, "villager_texture_files_and_hashes")
        scenario("zero_image_texture_nodes", zero_image_texture_nodes, "villager_material_image_texture_nodes")
        scenario("bad_uv_coverage", bad_uv_coverage, "villager_geometry_uv_coverage")
        scenario("low_topology", low_topology, "villager_geometry_topology_thresholds")
        scenario("missing_finger_bones", missing_finger_bones, "villager_geometry_bone_contract")
        scenario("missing_required_role", missing_required_role, "villager_geometry_parts_contract")
        scenario("external_texture_claim", external_texture_claim, "villager_texture_originality")
        scenario("missing_bake_file", missing_bake_file, "villager_cycles_ao_bake")


def main() -> int:
    errors: list[str] = []
    config_path = PIPE / "config" / "p0_egypt_age1.json"
    require(config_path.is_file(), "missing p0_egypt_age1.json", errors)
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    require(config.get("schema_version") == "m1b-p0-egypt-age1-config-v3", "unexpected config schema", errors)
    require(config.get("status") == "PROVISIONAL_P0_PROTOTYPE_NOT_CONTENT_PACK", "config must remain P0 provisional", errors)
    require(config.get("not_content_package") is True, "config must not be a content package", errors)
    cam = config.get("camera", {})
    require(cam.get("projection") == "ORTHOGRAPHIC", "camera projection must be orthographic", errors)
    require(cam.get("azimuth_yaw_deg") == 45.0, "yaw must be 45", errors)
    require(cam.get("elevation_deg") == 30.0, "elevation must be 30", errors)
    require(cam.get("tile_width_px") == 128 and cam.get("tile_height_px") == 64, "tile must be 128x64", errors)
    require(config.get("directions") == ["N", "NE", "E", "SE", "S", "SW", "W", "NW"], "direction order changed", errors)
    require(config.get("animations", {}).get("idle", {}).get("frames") == 8, "idle frame count must be 8", errors)
    require(config.get("animations", {}).get("walk", {}).get("frames") == 10, "walk frame count must be 10", errors)
    require(config.get("animations", {}).get("gather", {}).get("frames") == 8, "gather frame count must be 8", errors)
    require(config.get("animations", {}).get("build", {}).get("frames") == 8, "build frame count must be 8", errors)
    require(config.get("direction_projection_tolerance_deg") == 0.5, "direction projection tolerance must be 0.5 deg", errors)
    require("direction_vectors" not in config, "legacy direction_vectors must be removed from config", errors)
    canonical_grid = {"N": (-1, -1), "NE": (0, -1), "E": (1, -1), "SE": (1, 0), "S": (1, 1), "SW": (0, 1), "W": (-1, 1), "NW": (-1, 0)}
    table = config.get("direction_table", {})
    require(set(table.keys()) == set(canonical_grid.keys()), "direction_table must cover all 8 directions", errors)
    for dname, (di, dj) in canonical_grid.items():
        entry = table.get(dname, {})
        require(entry.get("grid_vector") == [di, dj], f"direction {dname} grid_vector mismatch", errors)
        require(entry.get("blender_world_vector") == [float(dj), float(di)], f"direction {dname} blender_world_vector mismatch", errors)
        vx, vy = (di - dj) * 64.0, (di + dj) * 32.0
        norm = (vx * vx + vy * vy) ** 0.5
        exp = [vx / norm, vy / norm]
        scr = entry.get("screen_unit_vector", [9.0, 9.0])
        require(all(abs(float(a) - b) < 1e-5 for a, b in zip(scr, exp)), f"direction {dname} screen_unit_vector mismatch", errors)
    v_exp_cfg = config.get("expected_assets", {}).get("villager", {})
    town_exp_cfg = config.get("expected_assets", {}).get("town_center", {})
    require(town_exp_cfg.get("canvas") == [768, 768] and town_exp_cfg.get("anchor_px") == [384, 560], "town center canvas/anchor must be 768x768 / (384,560)", errors)
    require(town_exp_cfg.get("front_axis") == "local_+Y", "town center front axis must be local_+Y", errors)
    require(town_exp_cfg.get("logical_footprint") == "UNSET" and town_exp_cfg.get("visual_footprint_cells") == [5, 5], "town center visual footprint must be 5x5 with logic footprint UNSET", errors)
    require("PROVISIONAL" in str(town_exp_cfg.get("visual_footprint_status", "")) and "NOT_LOGIC" in str(town_exp_cfg.get("visual_footprint_status", "")), "town visual footprint status must be provisional not logic data", errors)
    require(town_exp_cfg.get("team_mask", {}).get("min_fraction_of_opaque_bbox") == 0.002 and town_exp_cfg.get("team_mask", {}).get("max_fraction_of_opaque_bbox") == 0.05, "town center team mask threshold must stay 0.002-0.05", errors)
    require(set(town_exp_cfg.get("views", {}).keys()) == {"front_orthographic", "back_orthographic", "left_orthographic", "right_orthographic", "plan", "breakdown", "materials", "team_mask_regions"}, "town center P03 views contract mismatch", errors)
    require(town_exp_cfg.get("breakdown_groups") == ["walls", "gate", "main_hall", "roof_beams", "awning", "props"], "town breakdown groups mismatch", errors)
    require(town_exp_cfg.get("preview_sheets", {}) == {"views_sheet": "previews/town_center_views_sheet.png", "breakdown": "previews/town_center_breakdown.png", "materials": "previews/town_center_materials.png"}, "town preview sheets contract mismatch", errors)
    require(v_exp_cfg.get("views", {}) == {
        "front_orthographic": [512, 512],
        "back_orthographic": [512, 512],
        "left_orthographic": [512, 512],
        "right_orthographic": [512, 512],
        "head_face_detail": [512, 512],
        "hand_detail": [512, 512],
        "collar_detail": [512, 512],
        "tool_basket_detail": [512, 512],
        "material_palette": [512, 512],
        "team_mask_regions": [1024, 512],
        "game_view_pose": [256, 256],
        "wireframe_front": [1024, 1024],
        "wireframe_game": [1024, 1024],
    }, "villager P01/P14/P15 view contract mismatch", errors)
    style_cfg_test = config.get("style_kit", {})
    require(style_cfg_test.get("texture_size_px") == 1024, "Style Kit texture size must be 1024", errors)
    require(style_cfg_test.get("minimum_image_texture_nodes_per_material") == 4, "Style Kit must require 4 image nodes per material", errors)
    require(style_cfg_test.get("original_work_required") is True and style_cfg_test.get("external_or_ai_pixels_allowed") is False, "Style Kit originality contract mismatch", errors)
    require(len(style_cfg_test.get("materials_required", [])) == 22, "Style Kit must cover 22 material recipes", errors)
    geom_cfg_test = config.get("villager_geometry_contract", {})
    require(geom_cfg_test.get("no_voxel_remesh_final_surface") is True, "geometry contract must forbid voxel remesh final surface", errors)
    require(geom_cfg_test.get("minimum_bones", 0) >= 28, "geometry contract must require 28+ bones", errors)
    require((PIPE / "p0_specs" / "PROMPT_COMPLIANCE_M1B-R3.md").is_file(), "missing PROMPT_COMPLIANCE_M1B-R3.md", errors)
    terrain_cfg = config.get("expected_assets", {}).get("terrain", {})
    require(len(terrain_cfg.get("tile_order", [])) == 96, "terrain tile_order must contain 96 tiles (48 base variants + 2 legacy + 45 connections + triple)", errors)
    require(terrain_cfg.get("topdown_master_size") == [512, 512], "terrain topdown master size must be 512x512", errors)
    require(set(terrain_cfg.get("topdown_masters", {}).keys()) == {"sand", "grass", "shallow_water"}, "terrain topdown masters contract mismatch", errors)
    pairs_cfg = terrain_cfg.get("connection_pairs", {})
    require(set(pairs_cfg.keys()) == {"grass_sand", "sand_water", "grass_water"}, "terrain connection pairs mismatch", errors)
    for pair_name, pdef in pairs_cfg.items():
        masks = sorted(int(n.rsplit("_", 1)[1]) for n in pdef.get("tiles", []))
        require(masks == list(range(1, 16)), f"terrain pair {pair_name} must cover masks 1..15", errors)
    shapes_cfg = terrain_cfg.get("connection_shapes", {})
    require(set(shapes_cfg.keys()) == {"straight_edge", "outer_corner", "inner_corner", "t_junction", "cross"}, "terrain connection shapes must cover straight/outer/inner/T/cross", errors)
    shape_masks = set()
    for sdef in shapes_cfg.values():
        shape_masks.update(int(m) for m in sdef.get("masks", []))
    require(shape_masks == set(range(1, 16)), "terrain connection shape masks must cover 1..15", errors)
    require(terrain_cfg.get("triple_junction_tile") in terrain_cfg.get("tile_order", []), "terrain triple junction tile must be in tile_order", errors)
    for base_kind, names in terrain_cfg.get("base_tiles", {}).items():
        require(len(names) == 16, f"terrain base {base_kind} must have 16 macro variants", errors)
    for asset_name in ("palm_tree", "desert_shrub", "rock", "berry_bush", "gold_mine"):
        views_cfg = config.get("expected_assets", {}).get(asset_name, {}).get("views", {})
        require(set(views_cfg.keys()) == {"front_orthographic", "side_orthographic", "top_plan", "material_detail"}, f"{asset_name} environment views contract mismatch", errors)
        require(all(v == [384, 384] for v in views_cfg.values()), f"{asset_name} views must be 384x384", errors)
    require(config.get("expected_assets", {}).get("palm_tree", {}).get("variants_required") == ["variant_a", "variant_b"], "palm tree must require 2 variants", errors)
    require(set(config.get("expected_assets", {})) == {"villager", "town_center", "palm_tree", "desert_shrub", "rock", "berry_bush", "gold_mine", "terrain"}, "expected asset set mismatch", errors)
    v_mask = config.get("expected_assets", {}).get("villager", {}).get("team_mask", {})
    t_mask = config.get("expected_assets", {}).get("town_center", {}).get("team_mask", {})
    require(v_mask.get("min_fraction_of_opaque_bbox") == 0.03 and v_mask.get("max_fraction_of_opaque_bbox") == 0.10, "villager team mask threshold must stay 0.03-0.10", errors)
    require(t_mask.get("min_fraction_of_opaque_bbox") == 0.002 and t_mask.get("max_fraction_of_opaque_bbox") == 0.05, "town center team mask threshold must stay 0.002-0.05", errors)
    atlas_cfg = config.get("atlas_builder", {})
    require(atlas_cfg.get("villager_cell_high_px") == 256 and atlas_cfg.get("villager_cell_low_px") == 128, "atlas cell sizes must be 256/128", errors)
    require(atlas_cfg.get("villager_high_display_scale") == 1.0 and atlas_cfg.get("villager_low_display_scale") == 2.0, "atlas display scales must be 1.0/2.0", errors)
    require(atlas_cfg.get("villager_high_filter") == "linear" and atlas_cfg.get("villager_low_filter") == "nearest", "atlas filter declarations must be linear/nearest", errors)

    spec_names = ["villager", "town_center", "palm_tree", "desert_shrub", "rock", "berry_bush", "gold_mine", "terrain_samples"]
    for name in spec_names:
        path = PIPE / "p0_specs" / name / "asset_spec.md"
        require(path.is_file(), f"missing spec {name}", errors)
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            for heading in ("## 01 基础信息", "## 02 视觉设计", "## 03 建模要求", "## 04 动画要求", "## 05 渲染要求", "## 06 交付要求", "## 07 约束", "## 08 验收状态"):
                require(heading in text, f"{name}/asset_spec.md missing heading {heading}", errors)
            require("P0 PROVISIONAL" in text, f"{name}/asset_spec.md missing provisional marker", errors)
            require("原创" in text or "无外部" in text, f"{name}/asset_spec.md missing originality statement", errors)

    python_scripts = [
        PIPE / "blender_batch_render" / "camera_rig.py",
        PIPE / "blender_batch_render" / "mesh_helpers.py",
        PIPE / "blender_batch_render" / "character_egypt.py",
        PIPE / "blender_batch_render" / "assets_egypt.py",
        PIPE / "blender_batch_render" / "render_p0.py",
        PIPE / "terrain_builder" / "build_terrain_tiles.py",
        PIPE / "atlas_builder" / "build_atlases.py",
        PIPE / "atlas_builder" / "compose_zoom_check.py",
        PIPE / "asset_validator" / "validate_assets.py",
        PIPE / "test_art_pipeline.py",
    ]
    for script in python_scripts:
        require(script.is_file(), f"missing script {script.relative_to(ROOT)}", errors)
        if script.is_file():
            try:
                py_compile.compile(str(script), doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"python syntax error {script.relative_to(ROOT)}: {exc}")
    for rel in (
        "godot_prototype/project.godot",
        "godot_prototype/main.tscn",
        "godot_prototype/main.gd",
        "godot_prototype/team_tint.gdshader",
        "run_godot_prototype.sh",
        "README.md",
    ):
        require((PIPE / rel).is_file(), f"missing {rel}", errors)
    shell = PIPE / "run_godot_prototype.sh"
    if shell.is_file() and subprocess.run(["zsh", "-n", str(shell)], capture_output=True).returncode != 0:
        errors.append("run_godot_prototype.sh zsh syntax error")

    # D-002 static guard: no hardcoded atlas_loaded=true literal in main.gd.
    main_gd_path = PIPE / "godot_prototype" / "main.gd"
    if main_gd_path.is_file():
        main_gd = main_gd_path.read_text(encoding="utf-8")
        require(re.search(r"(?:high|low)_atlas_loaded\s*=\s*true\b", main_gd) is None, "main.gd must not hardcode atlas_loaded=true", errors)
        require("high_atlas_loaded=true" not in main_gd and "low_atlas_loaded=true" not in main_gd, "main.gd contains hardcoded atlas_loaded=true literal", errors)
        require("TREE_SORT_KEY_POSITION_CHECK" in main_gd and "BUILDING_SORT_KEY_POSITION_CHECK" in main_gd, "main.gd missing sort-key position check markers", errors)
        require("TREE_OCCLUSION_SORT" not in main_gd and "BUILDING_OCCLUSION_SORT" not in main_gd, "main.gd still uses legacy occlusion assertion marker names", errors)
        require("ANNOTATED_SCREENSHOT_DIR" in main_gd and "CLEAN_SCREENSHOT_DIR" in main_gd, "main.gd must separate clean and annotated screenshot groups", errors)
        require("gather_changes" in main_gd and "build_changes" in main_gd, "main.gd must verify all four villager actions at runtime", errors)
        require("3x3 visual footprint" not in main_gd and "3×3" not in main_gd, "main.gd must not keep legacy 3x3 town footprint text", errors)
        require("5x5 visual footprint" in main_gd, "main.gd must use the 5x5 town visual footprint placeholder", errors)
        require("TERRAIN_AUTOTILE_CHECK" in main_gd and "_terrain_type" in main_gd, "main.gd must implement and log terrain autotile connection mapping", errors)
        require("ORIENTATION_COMPASS_CHECK" in main_gd and "07_orientation_compass_annotated_1280x720.png" in main_gd, "main.gd must capture 07 orientation compass", errors)
        require("SCALE_ZOOM_CHECK" in main_gd and "_capture_scale_zoom" in main_gd, "main.gd must capture near/standard/far scale zoom evidence", errors)
        require("sand_water_conn_" in main_gd and "grass_sand_conn_" in main_gd and "grass_water_conn_" in main_gd, "main.gd must map all three terrain connection pairs", errors)
        require("if j <= -6 or j >= 9" in main_gd and "if j <= -3" in main_gd, "main.gd must use axis-aligned diagonal terrain bands (M1B-R3-E)", errors)
        require("di * di + dj * dj" not in main_gd and "0.55 * float(j)" not in main_gd, "main.gd must not keep legacy stair-step/pond terrain rules", errors)
        require('pass=true' not in main_gd.replace('pass=%s', ''), "main.gd must not hardcode pass=true", errors)
    for style_rel in ("style_kit/__init__.py", "style_kit/textures.py", "style_kit/materials.py", "style_kit/modeling.py"):
        require((PIPE / style_rel).is_file(), f"missing Style Kit module {style_rel}", errors)
    char_path = PIPE / "blender_batch_render" / "character_egypt.py"
    render_path = PIPE / "blender_batch_render" / "render_p0.py"
    if char_path.is_file():
        char_text = char_path.read_text(encoding="utf-8")
        require("DIRECTION_VECTORS" not in char_text, "character_egypt.py must not keep a duplicate direction table", errors)
        require("load_direction_table" in char_text and "direction_table" in char_text, "character_egypt.py must read direction data from config", errors)
        require("ANIMATION_FRAME_COUNTS" not in char_text, "character_egypt.py must not hardcode frame counts", errors)
        require("load_animation_spec" in char_text, "character_egypt.py must read animation spec from config", errors)
        require("generate_texture_library" in char_text and "make_material_library" in char_text, "character_egypt.py must use the image-textured Style Kit", errors)
        require("no_voxel_remesh_final_surface" in char_text and "Subdivision Surface" in char_text, "character_egypt.py must implement high-detail non-voxel workflow", errors)
        require("bone_count" in char_text and "uv_coverage_audit" in char_text, "character_egypt.py must export geometry/UV audit", errors)
    assets_path = PIPE / "blender_batch_render" / "assets_egypt.py"
    if assets_path.is_file():
        assets_text = assets_path.read_text(encoding="utf-8")
        for forbidden in ("Gate_SolarDisc", "Gate_SolarRay", "Plinth_Lower", "Plinth_Upper"):
            require(forbidden not in assets_text, f"assets_egypt.py must not contain legacy/forbidden town element {forbidden}", errors)
        require("Base_CourtyardFloor" in assets_text, "town center must use a ground-flush enclosed courtyard floor, not a display plinth", errors)
        require("create_town_center_materials" in assets_text and "include_groups" in assets_text, "town center must share materials and support breakdown groups", errors)
        require("visual_footprint_cells" in assets_text and "[5, 5]" in assets_text.replace("[5,5]", "[5, 5]"), "town center must declare 5x5 visual footprint baseline", errors)
    if assets_path.is_file():
        assets_text = assets_path.read_text(encoding="utf-8")
        require("def create_palm_tree(variant: int = 0)" in assets_text, "palm tree must support deterministic variants", errors)
        for fn_name in ("create_desert_shrub", "create_rock_cluster", "create_berry_bush", "create_gold_mine"):
            require(f"def {fn_name}" in assets_text, f"missing environment builder {fn_name}", errors)
        require(assets_text.count("\"palette\"") >= 5, "all environment builders must return material palettes for detail views", errors)
    if render_path.is_file():
        render_text = render_path.read_text(encoding="utf-8")
        require("DIRECTION_VECTORS" not in render_text, "render_p0.py must not import legacy direction vectors", errors)
        require("direction_validation" in render_text and "world_to_camera_view" in render_text, "render_p0.py must implement real direction projection validation", errors)
        require("gather" in render_text and "build" in render_text, "render_p0.py must render gather and build actions", errors)
        require("terrain_builder" in render_text and "build_terrain_tiles.py" in render_text, "render_p0.py must call the topdown terrain builder for terrain assets", errors)
        require("render_env_views" in render_text and "variant=1" in render_text, "render_p0.py must render environment views and palm variant B", errors)
        require("generate_texture_library" in render_text and "cycles_ao_bake" in render_text, "render_p0.py must generate Style Kit maps and run the Cycles AO bake", errors)
        require("wireframe_front" in render_text and "villager_uv_layout.json" in render_text, "render_p0.py must render wireframe previews and export UV layout", errors)
    atlas_path = PIPE / "atlas_builder" / "build_atlases.py"
    if atlas_path.is_file():
        atlas_text = atlas_path.read_text(encoding="utf-8")
        require("m1b_r2_vs_m1b_r3_comparison" in atlas_text and "--m1b-r2-reference-dir" in atlas_text, "atlas_builder must support M1B-R2 vs M1B-R3 comparison preview", errors)
        require("REVIEW ONLY - NOT RUNTIME ASSET" in atlas_text, "comparison preview must be clearly marked REVIEW ONLY - NOT RUNTIME ASSET", errors)
        require("preview_generation_report.json" in atlas_text and "town_views_missing" in atlas_text, "atlas_builder must write preview generation report with missing-panel collection", errors)
        copy_idx = atlas_text.find("shutil.copy2(town_breakdown_path, town_breakdown_preview)")
        sheet_idx = atlas_text.find("make_town_views_sheet(runtime_dir, render_dir, runtime_manifest, render_dir / \"previews\" / \"town_center_views_sheet.png\"")
        require(copy_idx != -1 and sheet_idx != -1 and copy_idx < sheet_idx, "atlas_builder must copy town breakdown preview before composing views sheet", errors)
        require('place(views["breakdown"]' in atlas_text, "town views sheet must read the runtime breakdown entry", errors)
        require("if j <= -6 or j >= 9" in atlas_text and "if j <= -3" in atlas_text, "atlas_builder terrain mirror must use axis-aligned diagonal bands (M1B-R3-E)", errors)
        require("0.55 * float(j)" not in atlas_text and "di * di" not in atlas_text, "atlas_builder must not keep legacy stair-step/pond terrain mirror", errors)
    shell_text = (PIPE / "run_godot_prototype.sh").read_text(encoding="utf-8") if (PIPE / "run_godot_prototype.sh").is_file() else ""
    require("compose_zoom_check.py" in shell_text, "run_godot_prototype.sh must compose scale_zoom_check.png after Godot capture", errors)

    # Validator negative fixtures (temporary directories; validator must reject each mutation).
    if config and config_path.is_file():
        run_negative_fixture_tests(config_path, config, errors)

    # Guard: no large binary sources/renders accidentally placed inside tracked tools directory.
    for path in PIPE.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".blend", ".blend1", ".png", ".jpg", ".jpeg", ".mp4", ".wav"}:
            errors.append(f"unexpected binary asset in tools/art_pipeline: {path.relative_to(ROOT)}")

    if errors:
        for err in errors:
            print(f"ART_PIPELINE_SELFTEST_ERROR {err}", file=sys.stderr)
        print(f"ART_PIPELINE_SELFTEST_FAILED errors={len(errors)}", file=sys.stderr)
        return 1
    print("ART_PIPELINE_SELFTEST_OK checks=passed negative_fixtures=28")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
