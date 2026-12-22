#!/usr/bin/env python3
"""Blender 5.3.1 batch renderer for Warfire M1B P0 Egyptian prototype validation.

Run with:
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
    --python tools/art_pipeline/blender_batch_render/render_p0.py -- --mode all --output <dir>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import subprocess
import sys
import time
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from assets_egypt import (  # noqa: E402
    create_berry_bush,
    create_desert_shrub,
    create_gold_mine,
    create_palm_tree,
    create_rock_cluster,
    create_town_center,
    create_town_center_materials,
    restore_materials,
    set_mask_materials,
)
from camera_rig import (  # noqa: E402
    PX_PER_WORLD_UNIT,
    TILE_HEIGHT_PX,
    TILE_WIDTH_PX,
    configure_render_scene,
    create_control_orthographic_camera,
    create_standard_camera,
    create_standard_lighting,
    remove_all_objects,
    srgb_to_linear,
)
from character_egypt import (  # noqa: E402
    create_villager,
    create_villager_palette_entries,
    create_villager_props_preview,
    load_animation_spec,
    load_direction_table,
    set_villager_action_frame,
    set_villager_direction,
)
from mesh_helpers import create_box, create_cone, create_plane, create_uv_sphere  # noqa: E402
from style_kit.modeling import ellipsoid, triangle_count, uv_coverage_audit  # noqa: E402
from style_kit.textures import generate_texture_library  # noqa: E402

DEFAULT_CONFIG = SCRIPT_DIR.parent / "config" / "p0_egypt_age1.json"
DEFAULT_OUTPUT = Path.home() / ".warfire" / "smoke" / "m1b-r4a-villager-20261222"
ORIGIN = (640.0, 360.0)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def write_manifest_entry(out_dir: Path, file_path: Path, **extra) -> dict:
    rel = file_path.resolve().relative_to(out_dir.resolve()).as_posix()
    data = {"path": rel, "sha256": sha256_file(file_path), "bytes": file_path.stat().st_size}
    data.update(extra)
    return data


def render_to(scene: bpy.types.Scene, path: Path) -> float:
    ensure_parent(path)
    scene.render.filepath = str(path)
    start = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    elapsed = time.perf_counter() - start
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError(f"render failed to create non-empty file: {path}")
    return elapsed


def save_source(out_dir: Path, name: str) -> Path:
    path = out_dir / "sources" / name
    ensure_parent(path)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False)
    return path


def setup_scene(width: int, height: int, anchor_x: float, anchor_y: float, samples: int = 32, transparent: bool = True) -> tuple[bpy.types.Scene, bpy.types.Object]:
    remove_all_objects()
    scene = bpy.context.scene
    configure_render_scene(scene, width, height, "BLENDER_EEVEE", samples=samples, transparent=transparent)
    camera = create_standard_camera(scene, width, height, anchor_x, anchor_y)
    create_standard_lighting(scene, camera)
    return scene, camera


def _load_config(path: Path) -> dict:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Warfire P0 Egyptian Blender prototype renderer")
    parser.add_argument("--mode", choices=["all", "calibrate", "assets", "benchmark"], default="all")
    parser.add_argument("--asset", default="all", help="all | villager | town_center | palm_tree | desert_shrub | rock | berry_bush | gold_mine | terrain")
    parser.add_argument("--action", default="all", help="all | idle | walk | gather | build")
    parser.add_argument("--direction", default="all", help="all | N | NE | E | SE | S | SW | W | NW")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--samples", type=int, default=24)
    return parser.parse_args(argv)


def run_calibration(out_dir: Path, samples: int) -> dict:
    print("[P0] calibration: setting up scene")
    scene, camera = setup_scene(1280, 720, ORIGIN[0], ORIGIN[1], samples=samples, transparent=False)

    checker_a = bpy.data.materials.new("Calib_BaseA")
    checker_a.diffuse_color = (*srgb_to_linear((0.25, 0.31, 0.35)), 1.0)
    checker_a.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*srgb_to_linear((0.25, 0.31, 0.35)), 1.0)
    checker_a.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.88
    checker_b = bpy.data.materials.new("Calib_BaseB")
    checker_b.diffuse_color = (*srgb_to_linear((0.29, 0.36, 0.40)), 1.0)
    checker_b.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*srgb_to_linear((0.29, 0.36, 0.40)), 1.0)
    checker_b.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.88
    line_mat = bpy.data.materials.new("Calib_GridLine")
    line_mat.diffuse_color = (*srgb_to_linear((0.08, 0.11, 0.13)), 1.0)
    line_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*srgb_to_linear((0.08, 0.11, 0.13)), 1.0)
    line_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.7

    # Cell centers map to world (j, i, 0); one world unit cell projects to a 128x64 diamond.
    for i in range(-6, 7):
        for j in range(-6, 7):
            mat = checker_a if (i + j) % 2 == 0 else checker_b
            create_plane(f"CalibCell_{i}_{j}", (float(j), float(i), 0.0), 1.0, mat)

    # Grid lines lie on world-axis-aligned cell boundaries at half-integer coordinates.
    for k in range(-6, 6):
        boundary = k + 0.5
        create_box(f"CalibLine_X_{k}", (0.0, boundary, 0.022), (13.0, 0.030, 0.018), line_mat, bevel=0.0)
        create_box(f"CalibLine_Y_{k}", (boundary, 0.0, 0.022), (0.030, 13.0, 0.018), line_mat, bevel=0.0)

    # Origin marker (magenta ring) and anchor cross at grid (0, 0).
    magenta = bpy.data.materials.new("Calib_OriginMagenta")
    magenta.diffuse_color = (*srgb_to_linear((1.0, 0.15, 0.55)), 1.0)
    magenta.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*srgb_to_linear((1.0, 0.15, 0.55)), 1.0)
    magenta.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (*srgb_to_linear((1.0, 0.15, 0.55)), 1.0)
    magenta.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0.35
    create_cone("CalibOriginDisc", (0.0, 0.0, 0.045), 0.085, 0.085, 0.04, magenta, vertices=20, smooth=True)
    create_box("CalibOriginCrossX", (0.0, 0.0, 0.06), (0.55, 0.025, 0.025), magenta, bevel=0.0)
    create_box("CalibOriginCrossY", (0.0, 0.0, 0.06), (0.025, 0.55, 0.025), magenta, bevel=0.0)

    # 1 world-unit tall cyan reference column at grid (i=2, j=0) => world (0,2).
    cyan = bpy.data.materials.new("Calib_UnitCyan")
    cyan.diffuse_color = (*srgb_to_linear((0.12, 0.72, 0.95)), 1.0)
    cyan.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*srgb_to_linear((0.12, 0.72, 0.95)), 1.0)
    cyan.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.55
    create_box("CalibUnitOneHigh", (0.0, 2.0, 0.55), (0.42, 0.42, 1.0), cyan, bevel=0.035)
    create_box("CalibUnitCap", (0.0, 2.0, 1.08), (0.52, 0.52, 0.08), cyan, bevel=0.02)

    # 2x2-cell footprint reference centered at grid (i=-2, j=-2) => world (-2,-2).
    orange = bpy.data.materials.new("Calib_FootprintOrange")
    orange.diffuse_color = (*srgb_to_linear((0.95, 0.48, 0.14)), 1.0)
    orange.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*srgb_to_linear((0.95, 0.48, 0.14)), 1.0)
    orange.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.68
    create_box("CalibFootprintSlab", (-2.0, -2.0, 0.11), (2.0, 2.0, 0.18), orange, bevel=0.025)
    create_box("CalibFootprintTower", (-2.0, -2.0, 0.60), (0.38, 0.38, 0.80), orange, bevel=0.03)
    for corner_idx, (di, dj) in enumerate([(-1, -1), (-1, 1), (1, 1), (1, -1)]):
        fx = -2.0 + dj
        fy = -2.0 + di
        create_cone(f"CalibFootprintCorner_{corner_idx}", (fx, fy, 0.26), 0.06, 0.06, 0.12, magenta, vertices=12, smooth=True)

    # Blue marker at grid (i=-3, j=2) and yellow marker at (i=2, j=-3) for visual direction cues.
    yellow = bpy.data.materials.new("Calib_Yellow")
    yellow.diffuse_color = (*srgb_to_linear((1.0, 0.82, 0.15)), 1.0)
    yellow.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*srgb_to_linear((1.0, 0.82, 0.15)), 1.0)
    create_cone("CalibMarkerYellow", (2.0, 2.0, 0.11), 0.14, 0.04, 0.22, yellow, vertices=14, smooth=True)
    create_cone("CalibMarkerMagentaB", (-3.0, 2.0, 0.11), 0.13, 0.13, 0.08, magenta, vertices=16, smooth=True)

    bpy.context.view_layer.update()
    camera_calibration = {
        "schema_version": "m1b-camera-calibration-v1",
        "blender_version": bpy.app.version_string,
        "resolution": [1280, 720],
        "origin_px": list(ORIGIN),
        "camera": {
            "projection": "ORTHOGRAPHIC",
            "azimuth_yaw_deg": 45.0,
            "elevation_deg": 30.0,
            "sensor_fit": camera.data.sensor_fit,
            "ortho_scale": camera.data.ortho_scale,
            "px_per_world_unit": PX_PER_WORLD_UNIT,
            "tile_width_px": TILE_WIDTH_PX,
            "tile_height_px": TILE_HEIGHT_PX,
            "world_mapping": "blender_x = grid_j; blender_y = grid_i",
            "projection_formula": "screen_x = origin_x + (i-j)*64; screen_y = origin_y + (i+j)*32",
            "vertical_px_per_world_unit": math.cos(math.radians(30.0)) * PX_PER_WORLD_UNIT,
        },
        "checks": {},
        "thresholds_px": {"max_ground_error": 0.05, "max_anchor_error": 0.05, "max_footprint_error": 0.05, "max_height_scale_error": 0.05},
        "pass": False,
    }

    def project(i: float, j: float, z: float = 0.0) -> tuple[float, float]:
        ndc = world_to_camera_view(scene, camera, Vector((j, i, z)))
        return (ndc.x * 1280.0, (1.0 - ndc.y) * 720.0)

    def expected(i: float, j: float) -> tuple[float, float]:
        return (ORIGIN[0] + (i - j) * 64.0, ORIGIN[1] + (i + j) * 32.0)

    ground_errors: list[float] = []
    for i in range(-5, 6):
        for j in range(-5, 6):
            px, py = project(float(i), float(j))
            ex, ey = expected(float(i), float(j))
            ground_errors.append(max(abs(px - ex), abs(py - ey)))
    anchor_error = max(abs(project(0, 0)[0] - ORIGIN[0]), abs(project(0, 0)[1] - ORIGIN[1]))
    footprint_center = (-2.0, -2.0)
    footprint_errors: list[float] = []
    for di, dj in [(-1, -1), (-1, 1), (1, 1), (1, -1)]:
        i = footprint_center[0] + di
        j = footprint_center[1] + dj
        p = project(i, j)
        e = expected(i, j)
        footprint_errors.append(max(abs(p[0] - e[0]), abs(p[1] - e[1])))
    ground_origin = project(0.0, 0.0, 0.0)
    ground_height = project(0.0, 0.0, 1.0)
    vertical_delta = (ground_height[0] - ground_origin[0], ground_height[1] - ground_origin[1])
    expected_vertical = (0.0, -math.cos(math.radians(30.0)) * PX_PER_WORLD_UNIT)
    height_scale_error = max(abs(vertical_delta[0] - expected_vertical[0]), abs(vertical_delta[1] - expected_vertical[1]))
    max_ground = max(ground_errors)
    max_footprint = max(footprint_errors)
    passed = (
        max_ground <= 0.05
        and anchor_error <= 0.05
        and max_footprint <= 0.05
        and height_scale_error <= 0.05
    )
    camera_calibration["checks"] = {
        "sample_grid_range": [-5, 5],
        "max_ground_projection_error_px": round(max_ground, 6),
        "anchor_projection_error_px": round(anchor_error, 6),
        "max_footprint_corner_error_px": round(max_footprint, 6),
        "vertical_unit_projection_delta_px": [round(vertical_delta[0], 6), round(vertical_delta[1], 6)],
        "expected_vertical_unit_projection_delta_px": [round(expected_vertical[0], 6), round(expected_vertical[1], 6)],
        "height_scale_error_px": round(height_scale_error, 6),
        "footprint_center_grid": list(footprint_center),
        "footprint_size_cells": [2, 2],
        "orthographic_camera": camera.data.type == "ORTHO",
    }
    camera_calibration["pass"] = bool(passed)
    ensure_parent(out_dir / "camera_calibration.json")
    (out_dir / "camera_calibration.json").write_text(json.dumps(camera_calibration, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    save_source(out_dir, "calibration_scene.blend")
    elapsed = render_to(scene, out_dir / "raw" / "calibration" / "calibration_scene.png")
    camera_calibration["render_seconds"] = round(elapsed, 4)
    camera_calibration["render_path"] = "raw/calibration/calibration_scene.png"
    camera_calibration["render_sha256"] = sha256_file(out_dir / "raw" / "calibration" / "calibration_scene.png")
    (out_dir / "camera_calibration.json").write_text(json.dumps(camera_calibration, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[P0] calibration pass={passed} max_ground_error_px={max_ground:.6f} anchor_error_px={anchor_error:.6f}")
    if not passed:
        raise RuntimeError("camera calibration failed")
    return camera_calibration


def _reset_villager_rest_pose(rig: bpy.types.Object) -> None:
    if rig.animation_data is not None:
        rig.animation_data.action = None
    for pose_bone in rig.pose.bones:
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler = (0.0, 0.0, 0.0)
        pose_bone.location = (0.0, 0.0, 0.0)
        pose_bone.scale = (1.0, 1.0, 1.0)
    rig.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()


def validate_villager_direction_projection(
    scene: bpy.types.Scene,
    camera: bpy.types.Object,
    rig: bpy.types.Object,
    direction_table: dict[str, dict],
    directions: list[str],
    tolerance_deg: float,
    width: int = 256,
    height: int = 256,
) -> dict:
    """Project each direction's rig forward (+Y local) through the real ortho camera and compare."""
    entries: dict[str, dict] = {}
    max_error = 0.0
    for direction in directions:
        set_villager_direction(rig, direction, direction_table)
        bpy.context.view_layer.update()
        base_world = rig.matrix_world.translation + Vector((0.0, 0.0, 0.95))
        forward_world = rig.matrix_world.to_3x3() @ Vector((0.0, 1.0, 0.0))
        ndc0 = world_to_camera_view(scene, camera, base_world)
        ndc1 = world_to_camera_view(scene, camera, base_world + forward_world * 0.5)
        screen_dx = (ndc1.x - ndc0.x) * float(width)
        screen_dy = -(ndc1.y - ndc0.y) * float(height)
        length = math.hypot(screen_dx, screen_dy)
        if length <= 1e-9:
            raise RuntimeError(f"direction projection collapsed for {direction}")
        observed = [screen_dx / length, screen_dy / length]
        expected = [float(v) for v in direction_table[direction]["screen_unit_vector"]]
        dot = max(-1.0, min(1.0, observed[0] * expected[0] + observed[1] * expected[1]))
        angle = math.degrees(math.acos(dot))
        max_error = max(max_error, angle)
        entries[direction] = {
            "grid_vector": list(direction_table[direction]["grid_vector"]),
            "blender_world_vector": list(direction_table[direction]["blender_world_vector"]),
            "expected_screen_unit_vector": expected,
            "observed_screen_unit_vector": [round(observed[0], 6), round(observed[1], 6)],
            "angle_error_deg": round(angle, 6),
            "pass": angle <= tolerance_deg,
        }
    validation = {
        "schema_version": "m1b-direction-validation-v1",
        "projection_method": "bpy_extras.object_utils.world_to_camera_view with standard orthographic Yaw45/Elev30 camera",
        "rig_forward_local": [0.0, 1.0, 0.0],
        "screen_y_axis": "down",
        "tolerance_deg": tolerance_deg,
        "directions": entries,
        "max_angle_error_deg": round(max_error, 6),
        "pass": all(bool(entry["pass"]) for entry in entries.values()),
    }
    if not validation["pass"]:
        raise RuntimeError(f"direction projection validation failed: max_angle_error_deg={max_error}")
    return validation


def _render_control_view(
    scene: bpy.types.Scene,
    view: str,
    width: int,
    height: int,
    center: Vector,
    ortho_scale: float,
    path: Path,
    samples: int,
) -> None:
    configure_render_scene(scene, width, height, "BLENDER_EEVEE", samples=samples, transparent=True)
    cam = create_control_orthographic_camera(
        scene,
        width,
        height,
        view,
        center=center,
        ortho_scale=ortho_scale,
        name=f"P0_VillagerControl_{view}",
    )
    create_standard_lighting(scene, cam)
    bpy.context.view_layer.update()
    render_to(scene, path)
    bpy.data.objects.remove(cam, do_unlink=True)


def _run_villager_cycles_ao_bake(out_dir: Path, villager: dict, size: int = 1024, bake_samples: int = 16) -> dict:
    """Bake a real Cycles AO map from the high-detail skin source onto a clean non-overlapping UV layout."""
    scene = bpy.context.scene
    source = bpy.data.objects.get("SRC_Villager_SkinCore")
    if source is None:
        return {"ok": False, "error": "SRC_Villager_SkinCore source object missing"}
    old_engine = scene.render.engine
    old_samples = scene.cycles.samples if hasattr(scene, "cycles") else None
    bake_obj = source.copy()
    bake_obj.data = source.data.copy()
    bake_obj.name = "R4A_CyclesAOBake_Object"
    bpy.context.scene.collection.objects.link(bake_obj)
    bake_obj.parent = None
    bake_obj.location = (0.0, 0.0, 0.0)
    bake_obj.rotation_euler = (0.0, 0.0, 0.0)
    bake_obj.scale = (1.0, 1.0, 1.0)
    bake_obj.hide_render = False
    bake_obj.hide_viewport = False
    try:
        bake_obj.hide_set(False)
    except RuntimeError:
        pass
    for modifier in list(bake_obj.modifiers):
        bake_obj.modifiers.remove(modifier)
    bpy.ops.object.select_all(action="DESELECT")
    bake_obj.select_set(True)
    bpy.context.view_layer.objects.active = bake_obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    try:
        bpy.ops.uv.smart_project(
            angle_limit=math.radians(66.0),
            island_margin=0.006,
            area_weight=0.0,
            correct_aspect=True,
            scale_to_bounds=False,
        )
    except TypeError:
        bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.006)
    bpy.ops.object.mode_set(mode="OBJECT")

    image = bpy.data.images.new("R4A_CyclesAO_BakeImage", width=size, height=size, alpha=False, float_buffer=False)
    try:
        image.colorspace_settings.name = "Non-Color"
    except Exception:
        pass
    mat = bpy.data.materials.new("R4A_CyclesAO_BakeMaterial")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.55, 0.50, 0.43, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.select = True
    nt.nodes.active = tex
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bake_obj.data.materials.clear()
    bake_obj.data.materials.append(mat)

    report: dict = {
        "ok": False,
        "bake_type": "AO",
        "engine": "CYCLES",
        "device": "CPU",
        "samples": int(bake_samples),
        "resolution_px": [size, size],
        "source_object": "R4A_SOURCE_PARTS/SRC_Villager_SkinCore",
        "uv_unwrap": "smart_project non-overlapping bake copy; original runtime UVMap untouched",
    }
    try:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = int(bake_samples)
        scene.cycles.use_denoising = False
        scene.render.bake.margin = 12
        scene.render.bake.use_clear = True
        scene.render.bake.use_selected_to_active = False
        bpy.ops.object.select_all(action="DESELECT")
        bake_obj.select_set(True)
        bpy.context.view_layer.objects.active = bake_obj
        start = time.perf_counter()
        bpy.ops.object.bake(type="AO")
        report["bake_seconds"] = round(time.perf_counter() - start, 4)
        rel = f"textures/bakes/villager_cycles_ao_{size}.png"
        path = out_dir / rel
        ensure_parent(path)
        image.filepath_raw = str(path)
        image.file_format = "PNG"
        image.save()
        report.update(write_manifest_entry(out_dir, path, generated_by="Blender Cycles AO bake", canvas=[size, size]))
        report["ok"] = True
    except Exception as exc:  # record honestly, do not fabricate bake success
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            scene.render.engine = old_engine
            if old_samples is not None:
                scene.cycles.samples = old_samples
        except Exception:
            pass
        if bake_obj.name in bpy.data.objects:
            bpy.data.objects.remove(bake_obj, do_unlink=True)
        if mat.name in bpy.data.materials:
            bpy.data.materials.remove(mat)
        if image.name in bpy.data.images:
            bpy.data.images.remove(image)
    return report


def _export_villager_uv_layout(out_dir: Path, villager: dict) -> dict:
    components: dict[str, dict] = {}
    for component, obj in (("body", villager["body"]), ("team", villager["team"])):
        mesh = obj.data
        if not mesh.uv_layers:
            continue
        uv_layer = mesh.uv_layers.active or mesh.uv_layers[0]
        edge_set: set[tuple[tuple[float, float], tuple[float, float]]] = set()
        total_edges = 0
        for poly in mesh.polygons:
            loop_ids = list(poly.loop_indices)
            for idx in range(len(loop_ids)):
                uva = uv_layer.data[loop_ids[idx]].uv
                uvb = uv_layer.data[loop_ids[(idx + 1) % len(loop_ids)]].uv
                a = (round(float(uva.x), 5), round(float(uva.y), 5))
                b = (round(float(uvb.x), 5), round(float(uvb.y), 5))
                if a == b:
                    continue
                total_edges += 1
                if a > b:
                    a, b = b, a
                edge_set.add((a, b))
        edges = sorted(edge_set)
        if len(edges) > 14000:
            stride = max(1, len(edges) // 14000)
            edges = edges[::stride]
        components[component] = {
            "uv_layer": uv_layer.name,
            "total_edge_instances": total_edges,
            "unique_edges_total": len(edge_set),
            "exported_edges": edges,
        }
    payload = {
        "schema_version": "m1b-r4a-uv-layout-v1",
        "status": "P0_PROVISIONAL_REVIEW_PREVIEW_ONLY",
        "components": components,
    }
    path = out_dir / "sources" / "villager_uv_layout.json"
    ensure_parent(path)
    path.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
    return write_manifest_entry(out_dir, path, canvas=None, generated_by="render_p0.py")


def _villager_anchor_audit(scene: bpy.types.Scene, camera: bpy.types.Object, rig: bpy.types.Object, direction_table: dict[str, dict], config: dict) -> dict:
    max_error = 0.0
    width, height = 256, 256
    expected = config["expected_assets"]["villager"]["anchor_px"]
    for direction in config["directions"]:
        set_villager_direction(rig, direction, direction_table)
        bpy.context.view_layer.update()
        ndc = world_to_camera_view(scene, camera, Vector((0.0, 0.0, 0.0)))
        observed = [ndc.x * width, (1.0 - ndc.y) * height]
        err = math.hypot(observed[0] - expected[0], observed[1] - expected[1])
        max_error = max(max_error, err)
    tolerance = float(config["camera"].get("anchor_alignment_tolerance_px", 0.05))
    return {
        "schema_version": "m1b-r4a-anchor-projection-v1",
        "expected_anchor_px": list(expected),
        "canvas": [width, height],
        "max_error_px": round(max_error, 6),
        "tolerance_px": tolerance,
        "pass": max_error <= tolerance,
    }


def _villager_grounding_audit(villager: dict, direction_table: dict[str, dict], animation_spec: dict[str, dict]) -> dict:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    rig = villager["rig"]
    mesh_obj = villager["body"]
    set_villager_direction(rig, "NE", direction_table)
    action_audit: dict[str, dict] = {}
    worst_z = 0.0
    for action_name, spec in animation_spec.items():
        count = int(spec["frames"])
        mins: list[float] = []
        for frame in range(count):
            set_villager_action_frame(rig, villager["actions"], action_name, frame)
            depsgraph.update()
            eval_obj = mesh_obj.evaluated_get(depsgraph)
            mesh = eval_obj.to_mesh()
            if mesh.vertices:
                min_z = min((eval_obj.matrix_world @ vert.co).z for vert in mesh.vertices)
                mins.append(round(float(min_z), 6))
                worst_z = min(worst_z, float(min_z))
            eval_obj.to_mesh_clear()
        action_audit[action_name] = {
            "frames": count,
            "min_z_per_frame": mins,
            "min_z": min(mins) if mins else 0.0,
        }
    rig.animation_data.action = villager["actions"]["idle"]
    bpy.context.scene.frame_set(0)
    bpy.context.view_layer.update()
    penetration_px = max(0.0, -worst_z) * math.cos(math.radians(30.0)) * PX_PER_WORLD_UNIT
    return {
        "schema_version": "m1b-r4a-grounding-audit-v1",
        "method": "Blender evaluated body mesh min-Z per action frame after automatic root grounding; intended animation authoring audit only",
        "worst_min_z_world": round(worst_z, 6),
        "max_penetration_px": round(penetration_px, 6),
        "tolerance_px": 0.5,
        "pass": penetration_px <= 0.5,
        "actions": action_audit,
    }


def _render_wireframe_views(
    out_dir: Path,
    scene: bpy.types.Scene,
    villager: dict,
    samples: int,
) -> dict:
    """Render topology-focused clay + wireframe previews from the hidden unjoined source parts."""
    entries: dict[str, dict] = {}

    def simple_material(name: str, color: tuple[float, float, float], *, emission: bool = False) -> bpy.types.Material:
        existing = bpy.data.materials.get(name)
        if existing is not None:
            return existing
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        if emission:
            node = nt.nodes.new("ShaderNodeEmission")
            node.inputs["Color"].default_value = (*color, 1.0)
            node.inputs["Strength"].default_value = 0.8
            nt.links.new(node.outputs[0], out.inputs["Surface"])
        else:
            node = nt.nodes.new("ShaderNodeBsdfPrincipled")
            node.inputs["Base Color"].default_value = (*color, 1.0)
            node.inputs["Roughness"].default_value = 0.82
            nt.links.new(node.outputs["BSDF"], out.inputs["Surface"])
        return mat

    clay_mat = simple_material("R4A_Wire_Clay_Preview", (0.44, 0.39, 0.31))
    wire_mat = simple_material("R4A_Wire_Line_Preview", (0.025, 0.038, 0.045), emission=True)
    source_coll = bpy.data.collections.get("R4A_SOURCE_PARTS")
    source_objects = [obj for obj in source_coll.objects if obj.type == "MESH"] if source_coll is not None else []
    if not source_objects:
        source_objects = [villager["body"], villager["team"]]

    preview_objects: list[bpy.types.Object] = []
    for source in source_objects:
        for kind, material, is_wire in (("Clay", clay_mat, False), ("Wire", wire_mat, True)):
            copied = source.copy()
            copied.data = source.data.copy()
            copied.name = f"R4A_WirePreview_{kind}_{source.name.replace('SRC_', '')}"
            bpy.context.collection.objects.link(copied)
            copied.parent = None
            copied.matrix_world = source.matrix_world.copy()
            copied.hide_render = False
            copied.hide_viewport = False
            copied.data.materials.clear()
            copied.data.materials.append(material)
            if is_wire:
                mod = copied.modifiers.new("R4A_WireOverlay", "WIREFRAME")
                mod.thickness = 0.00135
                mod.use_replace = True
                mod.use_even_offset = True
                mod.offset = 1.0
            preview_objects.append(copied)

    villager["body"].hide_render = True
    villager["team"].hide_render = True
    try:
        for old in [obj for obj in bpy.data.objects if obj.type in {"CAMERA", "LIGHT"}]:
            bpy.data.objects.remove(old, do_unlink=True)
        front_path = out_dir / "raw" / "villager_views" / "wireframe_front.png"
        _render_control_view(scene, "front", 1024, 1024, Vector((0.0, 0.0, 0.90)), 2.02, front_path, min(samples, 12))
        entries["wireframe_front"] = write_manifest_entry(out_dir, front_path, canvas=[1024, 1024], view="front", scale="orthographic_control", generated_by="wireframe_preview_source_parts")

        for old in [obj for obj in bpy.data.objects if obj.type in {"CAMERA", "LIGHT"}]:
            bpy.data.objects.remove(old, do_unlink=True)
        configure_render_scene(scene, 1024, 1024, "BLENDER_EEVEE", samples=min(samples, 12), transparent=True)
        # Same world framing as the 256x256 standard unit camera, rendered at 4x pixel resolution.
        cam = create_standard_camera(scene, 256, 256, 128, 208)
        create_standard_lighting(scene, cam)
        scene.camera = cam
        game_path = out_dir / "raw" / "villager_views" / "wireframe_game.png"
        render_to(scene, game_path)
        entries["wireframe_game"] = write_manifest_entry(out_dir, game_path, canvas=[1024, 1024], view="standard_yaw45_elev30", scale="game_view", generated_by="wireframe_preview_source_parts")
        bpy.data.objects.remove(cam, do_unlink=True)
    finally:
        for obj in preview_objects:
            if obj.name in bpy.data.objects:
                bpy.data.objects.remove(obj, do_unlink=True)
        villager["body"].hide_render = False
        villager["team"].hide_render = False
    return entries


def render_villager_views(
    out_dir: Path,
    scene: bpy.types.Scene,
    standard_camera: bpy.types.Object,
    villager: dict,
    direction_table: dict[str, dict],
    samples: int,
) -> dict:
    """Render P01/P14/P15 + M1B-R4-A delivery views from the exact runtime model."""
    views_dir = out_dir / "raw" / "villager_views"
    rig = villager["rig"]
    mats = villager["materials"]
    entries: dict[str, dict] = {}
    _reset_villager_rest_pose(rig)

    ortho_views = {
        "front_orthographic": ("front", Vector((0.0, 0.0, 0.90)), 2.02),
        "back_orthographic": ("back", Vector((0.0, 0.0, 0.90)), 2.02),
        "left_orthographic": ("left", Vector((0.0, 0.0, 0.90)), 2.02),
        "right_orthographic": ("right", Vector((0.0, 0.0, 0.90)), 2.02),
        "head_face_detail": ("front", Vector((0.0, 0.0, 1.58)), 0.70),
        "hand_detail": ("front", Vector((-0.525, 0.0, 0.845)), 0.56),
        "collar_detail": ("front", Vector((0.0, 0.0, 1.285)), 0.92),
    }
    for key, (view, center, ortho_scale) in ortho_views.items():
        path = views_dir / f"{key}.png"
        _render_control_view(scene, view, 512, 512, center, ortho_scale, path, samples)
        entries[key] = write_manifest_entry(out_dir, path, canvas=[512, 512], view=view, scale="orthographic_control")

    # Fixed 45/30 game-view pose (idle frame 0 at NE) on the standard 256x256 unit canvas.
    configure_render_scene(scene, 256, 256, "BLENDER_EEVEE", samples=samples, transparent=True)
    scene.camera = standard_camera
    create_standard_lighting(scene, standard_camera)
    set_villager_direction(rig, "NE", direction_table)
    rig.animation_data.action = villager["actions"]["idle"]
    scene.frame_set(0)
    bpy.context.view_layer.update()
    game_path = views_dir / "game_view_pose.png"
    render_to(scene, game_path)
    entries["game_view_pose"] = write_manifest_entry(out_dir, game_path, canvas=[256, 256], view="standard_yaw45_elev30", scale="game_view")

    # Wireframe diagnostics use temporary copies with the final UVMap intact.
    _reset_villager_rest_pose(rig)
    entries.update(_render_wireframe_views(out_dir, scene, villager, samples))

    # Isolated hoe + woven basket (same builders/materials/UV as the character).
    remove_all_objects()
    configure_render_scene(scene, 512, 512, "BLENDER_EEVEE", samples=samples, transparent=True)
    create_villager_props_preview(materials=mats)
    props_cam = create_control_orthographic_camera(
        scene,
        512,
        512,
        "front",
        center=Vector((-0.060, 0.0, 0.735)),
        ortho_scale=1.22,
        name="P0_VillagerPropsCamera",
    )
    create_standard_lighting(scene, props_cam)
    bpy.context.view_layer.update()
    props_path = views_dir / "tool_basket_detail.png"
    render_to(scene, props_path)
    entries["tool_basket_detail"] = write_manifest_entry(out_dir, props_path, canvas=[512, 512], view="front", scale="orthographic_control")

    # Material palette spheres from the exact image-textured material library.
    remove_all_objects()
    configure_render_scene(scene, 512, 512, "BLENDER_EEVEE", samples=samples, transparent=True)
    palette_entries = create_villager_palette_entries(materials=mats)
    for idx, (label, material) in enumerate(palette_entries):
        col = idx % 4
        row = idx // 4
        ellipsoid(
            f"Palette_{idx}_{label.replace(' ', '_')}",
            ((col - 1.5) * 0.72, 0.0, 1.15 - row * 0.62),
            (0.27, 0.27, 0.27),
            material,
            segments=24,
            rings=14,
        )
    palette_cam = create_control_orthographic_camera(
        scene,
        512,
        512,
        "front",
        center=Vector((0.0, 0.0, 0.220)),
        ortho_scale=3.05,
        name="P0_VillagerPaletteCamera",
    )
    create_standard_lighting(scene, palette_cam)
    bpy.context.view_layer.update()
    palette_path = views_dir / "material_palette.png"
    render_to(scene, palette_path)
    entries["material_palette"] = write_manifest_entry(
        out_dir,
        palette_path,
        canvas=[512, 512],
        view="front",
        scale="orthographic_control",
        material_order=[label for label, _ in palette_entries],
    )
    entries["team_mask_regions"] = {
        "generated_by": "atlas_builder",
        "canvas": [1024, 512],
        "description": "Local Team Color Mask silhouette composition from runtime idle front (S) and back (N) frames; only headband, waist sash, hanging sash and arm/wrist bands.",
    }
    return entries


def run_villager(out_dir: Path, scenes: list[str], actions_filter: str, direction_filter: str, samples: int, config: dict, config_path: Path) -> dict:
    print("[P0] villager: high-detail M1B-R4-A build + 8 directions Idle8/Walk10/Gather8/Build8")
    style_cfg = config.get("style_kit", {})
    texture_size = int(style_cfg.get("texture_size_px", 1024))
    texture_manifest = generate_texture_library(out_dir, size=texture_size, force=False)
    texture_manifest_path = out_dir / "textures" / "texture_manifest.json"
    texture_manifest_entry = write_manifest_entry(
        out_dir,
        texture_manifest_path,
        generated_by="tools/art_pipeline/style_kit/textures.py",
        material_count=len(texture_manifest.get("materials", {})),
        texture_size_px=texture_size,
    )
    print(f"[P0] style_kit textures={len(texture_manifest.get('materials', {}))} size={texture_size} manifest={texture_manifest_path}")

    scene, camera = setup_scene(256, 256, 128, 208, samples=samples, transparent=True)
    direction_table = load_direction_table(config_path)
    animation_spec = load_animation_spec(config_path)
    all_directions = list(config["directions"])
    tolerance_deg = float(config["direction_projection_tolerance_deg"])
    villager = create_villager(config_path, texture_root=out_dir, texture_manifest=texture_manifest)
    source_blend_entry = write_manifest_entry(out_dir, save_source(out_dir, "egypt_villager.blend"), source_kind="blender_high_detail_r4a")
    cycles_ao_bake = _run_villager_cycles_ao_bake(out_dir, villager, size=texture_size, bake_samples=16)
    print(f"[P0] cycles_ao_bake ok={cycles_ao_bake.get('ok')} seconds={cycles_ao_bake.get('bake_seconds')} path={cycles_ao_bake.get('path')}")
    armature = villager["rig"]
    body_obj = villager["body"]
    team_obj = villager["team"]
    geom = villager["geometry_audit"]

    validation = validate_villager_direction_projection(
        scene, camera, armature, direction_table, all_directions, tolerance_deg
    )
    anchor_audit = _villager_anchor_audit(scene, camera, armature, direction_table, config)
    if not anchor_audit.get("pass"):
        raise RuntimeError(f"villager anchor projection audit failed: {anchor_audit}")
    grounding_audit = _villager_grounding_audit(villager, direction_table, animation_spec)
    if not grounding_audit.get("pass"):
        raise RuntimeError(f"villager grounding audit failed: {grounding_audit}")
    uv_layout_entry = _export_villager_uv_layout(out_dir, villager)
    print(
        f"[P0] direction_validation pass={validation['pass']} "
        f"max_angle_error_deg={validation['max_angle_error_deg']} tolerance_deg={tolerance_deg}; "
        f"anchor_max_error_px={anchor_audit['max_error_px']}; "
        f"ground_penetration_px={grounding_audit['max_penetration_px']}"
    )

    actions = list(animation_spec.keys()) if actions_filter == "all" else [actions_filter]
    for action in actions:
        if action not in animation_spec:
            raise ValueError(f"unknown action {action}; expected one of {list(animation_spec)}")
    directions = all_directions if direction_filter == "all" else [direction_filter]
    for direction in directions:
        if direction not in all_directions:
            raise ValueError(f"unknown direction {direction}; expected one of {all_directions}")

    frame_records: dict[str, dict[str, list[dict]]] = {action: {direction: [] for direction in directions} for action in actions}
    event_frames = {
        "idle": {},
        "walk": {"contact_frames": [0, 5], "passing_frames": [2, 7]},
        "gather": {"dig_hit_frames": [0], "lift_peak_frames": [4]},
        "build": {"strike_frames": [0], "lift_peak_frames": [4]},
    }
    render_count = 0
    start_time = time.perf_counter()

    for action in actions:
        action_dir = out_dir / "raw" / "units" / "egypt" / "age_01" / "villager" / action
        mask_dir = action_dir / "mask"
        frame_count = int(animation_spec[action]["frames"])
        for direction in directions:
            set_villager_direction(armature, direction, direction_table)
            for frame in range(frame_count):
                set_villager_action_frame(armature, villager["actions"], action, frame)
                beauty_path = action_dir / f"{action}_{direction}_{frame:03d}.png"
                mask_path = mask_dir / f"mask_{action}_{direction}_{frame:03d}.png"
                render_to(scene, beauty_path)
                original_mats = set_mask_materials(team_obj)
                body_obj.hide_render = True
                old_mask_samples = scene.eevee.taa_render_samples
                scene.eevee.taa_render_samples = max(4, min(8, int(samples)))
                render_to(scene, mask_path)
                scene.eevee.taa_render_samples = old_mask_samples
                body_obj.hide_render = False
                restore_materials(team_obj, original_mats)
                frame_records[action][direction].append(
                    {
                        "frame": frame,
                        "image": write_manifest_entry(out_dir, beauty_path),
                        "mask": write_manifest_entry(out_dir, mask_path),
                    }
                )
                render_count += 2
        if direction_filter == "all" or len(directions) >= 4:
            print(f"[P0] villager {action}: {len(directions)} directions x {frame_count} frames complete ({render_count} images total)")

    views = render_villager_views(out_dir, scene, camera, villager, direction_table, samples)
    asset = {
        "draft_id": "p0.egypt.age1.villager",
        "category": "unit",
        "status": "PROVISIONAL_P0_PROTOTYPE_NOT_CONTENT_PACK",
        "content_package": None,
        "canvas": [256, 256],
        "anchor_px": [128, 208],
        "front_axis": "local_+Y",
        "reference_height_px_range": list(config["expected_assets"]["villager"].get("visible_height_px_range", [128, 160])),
        "model_height_world": villager["height_world"],
        "reference_height_px": round(villager["height_world"] * math.cos(math.radians(30.0)) * PX_PER_WORLD_UNIT, 2),
        "rig": (
            f"EgyptVillagerRig ({geom['bone_count']} bones: 16 core + 10 individual finger bones + 2 cloth helpers; "
            "Subdivision/Bevel/Solidify/Cloth-grid/Curve high-detail geometry; smooth bind + rigid finger/cloth groups)"
        ),
        "directions": directions,
        "animations": {
            action: {
                "frame_count": int(animation_spec[action]["frames"]),
                "fps": float(animation_spec[action].get("fps", 1000.0 / float(animation_spec[action]["frame_duration_ms"]))),
                "loop": bool(animation_spec[action].get("loop", True)),
                "frame_duration_ms": float(animation_spec[action]["frame_duration_ms"]),
                "provisional_timing": True,
                "provisional_event_frames": event_frames.get(action, {}),
                "directions": frame_records[action],
            }
            for action in actions
        },
        "team_mask": {
            "enabled": True,
            "scope": "local_only",
            "description": "Headband, waist sash, hanging side sash/tail, left upper arm band and right wrist band only; skin, linen base, tool, bronze and eyes remain untinted.",
        },
        "style_kit": {
            "schema_version": texture_manifest.get("schema_version"),
            "texture_size_px": texture_size,
            "original_work": bool(texture_manifest.get("original_work")),
            "external_pixels_used": bool(texture_manifest.get("external_pixels_used")),
            "ai_generated_images_used": bool(texture_manifest.get("ai_generated_images_used")),
            "reference_images_sampled": bool(texture_manifest.get("reference_images_sampled")),
            "texture_manifest": texture_manifest_entry,
            "material_audit": geom.get("materials", []),
        },
        "geometry_audit": geom,
        "anchor_projection_audit": anchor_audit,
        "grounding_audit": grounding_audit,
        "uv_layout_source": uv_layout_entry,
        "cycles_ao_bake": cycles_ao_bake,
        "views": views,
        "direction_validation": validation,
        "source_blend_entry": source_blend_entry,
        "source_blend": "sources/egypt_villager.blend",
        "source_blend_sha256": source_blend_entry["sha256"],
    }
    print(f"[P0] villager done images={render_count} elapsed_s={time.perf_counter()-start_time:.2f}")
    return asset


def _render_town_center_materials(out_dir: Path, base: Path, samples: int) -> tuple[Path, list[str]]:
    """Render a material detail board from the shared town-center material library."""
    remove_all_objects()
    scene = bpy.context.scene
    configure_render_scene(scene, 768, 512, "BLENDER_EEVEE", samples=20, transparent=True)
    cam = create_control_orthographic_camera(
        scene, 768, 512, "front", center=Vector((0.0, 0.0, 1.12)), ortho_scale=4.60, name="P0_TownMaterialsCamera"
    )
    create_standard_lighting(scene, cam)
    mats = create_town_center_materials()
    xs = [-1.65, -0.55, 0.55, 1.65]
    rows = [1.95, 1.15, 0.35]

    def box(name: str, x: float, z: float, dims: tuple[float, float, float], mat, bevel: float = 0.035, rot=(0.0, 0.0, 0.0)) -> None:
        create_box(name, (x, 0.0, z), dims, mat, rotation=rot, bevel=bevel)

    specs = [
        ("mudbrick", "box", mats["mudbrick"]),
        ("mudbrick_light", "box", mats["mudbrick_light"]),
        ("mudbrick_dark", "box", mats["mudbrick_dark"]),
        ("mud_weather", "box", mats["mud_weather"]),
        ("plaster_repair", "slab", mats["plaster_light"]),
        ("courtyard_earth", "tile", mats["courtyard"]),
        ("palm_wood", "log", mats["wood"]),
        ("palm_wood_dark", "log", mats["wood_dark"]),
        ("lapis_cloth", "cloth", mats["lapis"]),
        ("turquoise_cloth", "cloth", mats["turquoise"]),
        ("terracotta", "pot", mats["terracotta"]),
        ("painted_frieze", "frieze", mats["lapis"]),
    ]
    material_order = [label for label, _, _ in specs]
    for idx, (label, kind, mat) in enumerate(specs):
        x = xs[idx % 4]
        z = rows[idx // 4]
        name = f"TownMat_{idx}_{label}"
        if kind == "box":
            box(name, x, z, (0.56, 0.56, 0.56), mat)
        elif kind == "slab":
            box(name, x, z, (0.62, 0.20, 0.42), mat, bevel=0.055)
        elif kind == "tile":
            box(name, x, z - 0.10, (0.66, 0.60, 0.18), mat, bevel=0.03)
        elif kind == "log":
            create_cone(name, (x, 0.0, z), 0.16, 0.16, 0.58, mat, vertices=16, smooth=True)
        elif kind == "cloth":
            box(name, x, z, (0.62, 0.06, 0.48), mat, bevel=0.012, rot=(math.radians(16.0), 0.0, 0.0))
        elif kind == "pot":
            create_uv_sphere(name, (x, 0.0, z), (0.25, 0.21, 0.27), mat, segments=18, rings=11)
            create_cone(name + "_neck", (x, 0.0, z + 0.27), 0.105, 0.085, 0.11, mat, vertices=16, smooth=True)
        elif kind == "frieze":
            box(name + "_lapis", x, z + 0.14, (0.64, 0.12, 0.13), mats["lapis"], bevel=0.012)
            box(name + "_cream", x, z + 0.04, (0.64, 0.12, 0.07), mats["cream_band"], bevel=0.010)
            box(name + "_terracotta", x, z - 0.075, (0.64, 0.12, 0.11), mats["terracotta"], bevel=0.012)
    bpy.context.view_layer.update()
    path = base / "town_center_materials.png"
    render_to(scene, path)
    bpy.data.objects.remove(cam, do_unlink=True)
    return path, material_order


def run_town_center(out_dir: Path, samples: int, config: dict | None = None) -> dict:
    print("[P0] town_center: build and render (5x5 visual footprint baseline, no display plinth)")
    samples = int(samples or 24)
    scene, camera = setup_scene(768, 768, 384, 560, samples=samples, transparent=True)
    town = create_town_center()
    save_source(out_dir, "egypt_town_center.blend")
    base = out_dir / "raw" / "buildings" / "egypt" / "age_01" / "town_center"
    game_path = base / "town_center_game.png"
    mask_path = base / "town_center_mask.png"
    shadow_path = base / "town_center_shadow.png"

    # Game-view sprite: building body + team cloth only; contact shadow is rendered separately.
    town["shadow"].hide_render = True
    render_to(scene, game_path)
    original_mats = set_mask_materials(town["team"])
    town["body"].hide_render = True
    render_to(scene, mask_path)
    town["team"].hide_render = True
    town["shadow"].hide_render = False
    render_to(scene, shadow_path)
    town["shadow"].hide_render = True
    town["body"].hide_render = False
    town["team"].hide_render = False
    restore_materials(town["team"], original_mats)

    # P03 control views: local +Y front, back, left, right and top-down plan.
    view_specs = {
        "front_orthographic": ("front", Vector((0.0, 0.0, 1.86)), 5.75, "town_center_front_orthographic.png"),
        "back_orthographic": ("back", Vector((0.0, 0.0, 1.86)), 5.75, "town_center_back_orthographic.png"),
        "left_orthographic": ("left", Vector((0.0, 0.0, 1.86)), 5.75, "town_center_left_orthographic.png"),
        "right_orthographic": ("right", Vector((0.0, 0.0, 1.86)), 5.75, "town_center_right_orthographic.png"),
        "plan": ("plan", Vector((0.0, 0.0, 0.0)), 5.75, "town_center_plan.png"),
    }
    view_entries: dict[str, dict] = {}
    for key, (view, center, ortho_scale, filename) in view_specs.items():
        path = base / filename
        _render_control_view(scene, view, 512, 512, center, ortho_scale, path, samples)
        view_entries[key] = write_manifest_entry(out_dir, path, canvas=[512, 512], view=view, front_axis="local_+Y")

    # Front mask-only view (used by the team-mask region diagram and views sheet; not a runtime sprite reference).
    town["shadow"].hide_render = True
    town["body"].hide_render = True
    town["team"].hide_render = False
    configure_render_scene(scene, 512, 512, "BLENDER_EEVEE", samples=16, transparent=True)
    mask_cam = create_control_orthographic_camera(
        scene, 512, 512, "front", center=Vector((0.0, 0.0, 1.86)), ortho_scale=5.75, name="P0_TownMaskFrontCamera"
    )
    create_standard_lighting(scene, mask_cam)
    bpy.context.view_layer.update()
    mask_front_path = base / "town_center_mask_front_orthographic.png"
    render_to(scene, mask_front_path)
    bpy.data.objects.remove(mask_cam, do_unlink=True)
    town["body"].hide_render = False

    # Structural breakdown panels (walls / gate / main hall / roof beams / awning / props).
    breakdown_groups = list((config or {}).get("expected_assets", {}).get("town_center", {}).get("breakdown_groups", ["walls", "gate", "main_hall", "roof_beams", "awning", "props"]))
    panel_size = 640
    raw_panels: dict[str, dict] = {}
    for group in breakdown_groups:
        setup_scene(panel_size, panel_size, 320, 430, samples=16, transparent=True)
        part = create_town_center(include_groups={group})
        if part.get("shadow") is not None:
            part["shadow"].hide_render = True
        panel_path = base / "breakdown" / f"{group}.png"
        render_to(scene, panel_path)
        raw_panels[group] = write_manifest_entry(out_dir, panel_path, canvas=[panel_size, panel_size], group=group)

    # Material detail board from the shared material library.
    materials_path, material_order = _render_town_center_materials(out_dir, base, samples)

    views = {
        **view_entries,
        "breakdown": {
            "generated_by": "atlas_builder",
            "canvas": [1920, 1360],
            "groups": breakdown_groups,
            "panel_size": [panel_size, panel_size],
            "raw_panels": raw_panels,
        },
        "materials": write_manifest_entry(
            out_dir,
            materials_path,
            canvas=[768, 512],
            view="front",
            material_order=material_order,
        ),
        "team_mask_regions": {
            "generated_by": "atlas_builder",
            "canvas": [1024, 512],
            "description": "Local Team Color Mask silhouette: left = game-view mask, right = local +Y front elevation mask (gate banners only).",
        },
    }
    return {
        "draft_id": "p0.egypt.age1.town_center",
        "category": "building",
        "status": "PROVISIONAL_P0_PROTOTYPE_NOT_CONTENT_PACK",
        "content_package": None,
        "canvas": [768, 768],
        "anchor_px": [384, 560],
        "front_axis": "local_+Y",
        "model_height_world": town["height_world"],
        "logical_footprint": "UNSET",
        "visual_footprint_cells": [5, 5],
        "visual_footprint_status": "PROVISIONAL_VISUAL_REFERENCE_ONLY_NOT_LOGIC_DATA",
        "visual_footprint_diamond_px": {"width": 640, "height": 320},
        "visual_world_scale": town.get("visual_world_scale"),
        "occlusion": {
            "sort_anchor": "ground_contact_center",
            "layer_model": "single game-view sprite for P0 occlusion test; build-level splitting remains required before production",
        },
        "team_mask": {
            "enabled": True,
            "scope": "local_only",
            "description": "Two gate flag banners only; architecture, linen awning, wood, pottery and metals keep their own colors.",
        },
        "sprite": write_manifest_entry(out_dir, game_path, canvas=[768, 768], anchor_px=[384, 560]),
        "mask": write_manifest_entry(out_dir, mask_path, canvas=[768, 768]),
        "shadow": write_manifest_entry(out_dir, shadow_path, canvas=[768, 768]),
        "views": views,
        "preview_sheets": {
            "views_sheet": "previews/town_center_views_sheet.png",
            "breakdown": "previews/town_center_breakdown.png",
            "materials": "previews/town_center_materials.png",
        },
        "source_blend": "sources/egypt_town_center.blend",
        "source_blend_sha256": sha256_file(out_dir / "sources" / "egypt_town_center.blend"),
    }


ENV_VIEW_SPECS = {
    "palm_tree": {"center_z": 1.82, "ortho_scale": 4.45},
    "desert_shrub": {"center_z": 0.64, "ortho_scale": 1.90},
    "rock": {"center_z": 0.46, "ortho_scale": 1.90},
    "berry_bush": {"center_z": 0.53, "ortho_scale": 1.95},
    "gold_mine": {"center_z": 0.52, "ortho_scale": 1.95},
}


def _render_env_material_detail(asset_name: str, palette: list[tuple[str, bpy.types.Material]], path: Path, samples: int) -> list[str]:
    remove_all_objects()
    scene = bpy.context.scene
    configure_render_scene(scene, 384, 384, "BLENDER_EEVEE", samples=16, transparent=True)
    cam = create_control_orthographic_camera(
        scene, 384, 384, "front", center=Vector((0.0, 0.0, 0.62)), ortho_scale=2.15, name=f"P0_{asset_name}_MaterialCamera"
    )
    create_standard_lighting(scene, cam)
    items = palette[:8]
    cols = min(4, len(items))
    rows = int(math.ceil(len(items) / float(cols)))
    spacing = 0.46
    labels: list[str] = []
    for idx, (label, mat) in enumerate(items):
        col = idx % cols
        row = idx // cols
        x = (col - (cols - 1) * 0.5) * spacing
        z = 0.62 + ((rows - 1) * 0.5 - row) * spacing
        create_uv_sphere(f"EnvMat_{asset_name}_{idx}", (x, 0.0, z), (0.18, 0.18, 0.18), mat, segments=20, rings=12)
        labels.append(label)
    bpy.context.view_layer.update()
    render_to(scene, path)
    bpy.data.objects.remove(cam, do_unlink=True)
    return labels


def render_env_views(out_dir: Path, base: Path, asset_name: str, palette: list[tuple[str, bpy.types.Material]], samples: int) -> dict:
    """Render P06-P11 front / side / top orthographic views and a material detail board for one asset."""
    spec = ENV_VIEW_SPECS.get(asset_name, {"center_z": 0.6, "ortho_scale": 2.0})
    views_dir = base / "views"
    entries: dict[str, dict] = {}
    view_defs = {
        "front_orthographic": ("front", Vector((0.0, 0.0, spec["center_z"])), spec["ortho_scale"]),
        "side_orthographic": ("right", Vector((0.0, 0.0, spec["center_z"])), spec["ortho_scale"]),
        "top_plan": ("plan", Vector((0.0, 0.0, 0.0)), spec["ortho_scale"]),
    }
    scene = bpy.context.scene
    for key, (view, center, ortho_scale) in view_defs.items():
        path = views_dir / f"{key}.png"
        _render_control_view(scene, view, 384, 384, center, ortho_scale, path, samples)
        entries[key] = write_manifest_entry(out_dir, path, canvas=[384, 384], view=view)
    mat_path = views_dir / "material_detail.png"
    material_order = _render_env_material_detail(asset_name, palette, mat_path, samples)
    entries["material_detail"] = write_manifest_entry(out_dir, mat_path, canvas=[384, 384], view="front", material_order=material_order)
    return entries


def run_palm(out_dir: Path, samples: int) -> dict:
    print("[P0] palm_tree: build and render layers + variant B + views")
    scene, camera = setup_scene(384, 448, 192, 392, samples=20, transparent=True)
    palm = create_palm_tree(variant=0)
    save_source(out_dir, "egypt_palm_tree.blend")
    base = out_dir / "raw" / "environment" / "palm_tree"
    full_path = base / "palm_tree_full_preview.png"
    trunk_path = base / "palm_tree_trunk.png"
    canopy_path = base / "palm_tree_canopy.png"
    shadow_path = base / "palm_tree_shadow.png"

    palm["shadow"].hide_render = True
    render_to(scene, full_path)
    palm["canopy"].hide_render = True
    render_to(scene, trunk_path)
    palm["trunk"].hide_render = True
    palm["canopy"].hide_render = False
    render_to(scene, canopy_path)
    palm["trunk"].hide_render = True
    palm["canopy"].hide_render = True
    palm["shadow"].hide_render = False
    render_to(scene, shadow_path)

    # Restore full palm for front/side/top/material views.
    palm["trunk"].hide_render = False
    palm["canopy"].hide_render = False
    palm["shadow"].hide_render = True
    views = render_env_views(out_dir, base, "palm_tree", palm["palette"], samples)

    # Second slight appearance variant (full preview; 4-8 full variants are BACKLOG).
    setup_scene(384, 448, 192, 392, samples=20, transparent=True)
    palm_b = create_palm_tree(variant=1)
    palm_b["shadow"].hide_render = True
    variant_b_path = base / "palm_tree_variant_b_full_preview.png"
    render_to(scene, variant_b_path)
    variant_b_entry = write_manifest_entry(out_dir, variant_b_path, canvas=[384, 448], variant=1)
    full_entry = write_manifest_entry(out_dir, full_path)

    return {
        "draft_id": "p0.environment.nile_palm",
        "category": "tree",
        "status": "PROVISIONAL_P0_PROTOTYPE_NOT_CONTENT_PACK",
        "content_package": None,
        "canvas": [384, 448],
        "anchor_px": [192, 392],
        "front_axis": "local_+Y",
        "model_height_world": palm["height_world"],
        "layers": {
            "trunk": write_manifest_entry(out_dir, trunk_path),
            "canopy": write_manifest_entry(out_dir, canopy_path),
            "shadow": write_manifest_entry(out_dir, shadow_path),
            "full_preview": full_entry,
        },
        "variants": {
            "variant_a": full_entry,
            "variant_b": variant_b_entry,
        },
        "views": views,
        "occlusion": {
            "layer_strategy": "trunk_and_canopy_share_same_anchor_and_sort_y; shadow is separate below-object decal; crown is a separate overlay layer",
            "sort_anchor": "ground_contact_center",
            "unit_behind_rule": "unit_sort_y < tree_sort_y => tree trunk+canopy draws after unit",
            "unit_in_front_rule": "unit_sort_y > tree_sort_y => unit draws after tree trunk+canopy",
            "logic_footprint": "UNSET",
        },
        "source_blend": "sources/egypt_palm_tree.blend",
        "source_blend_sha256": sha256_file(out_dir / "sources" / "egypt_palm_tree.blend"),
    }


def run_environment_asset(out_dir: Path, asset_name: str, samples: int = 20) -> dict:
    builders = {
        "desert_shrub": create_desert_shrub,
        "rock": create_rock_cluster,
        "berry_bush": create_berry_bush,
        "gold_mine": create_gold_mine,
    }
    categories = {"desert_shrub": "vegetation", "rock": "natural_obstacle", "berry_bush": "resource_visual", "gold_mine": "resource_visual"}
    res_visual = {"berry_bush": "food", "gold_mine": "gold"}
    print(f"[P0] {asset_name}: build and render")
    scene, camera = setup_scene(256, 256, 128, 192, samples=samples, transparent=True)
    asset = builders[asset_name]()
    save_source(out_dir, f"egypt_{asset_name}.blend")
    base = out_dir / "raw" / "environment" / asset_name
    beauty_path = base / f"{asset_name}.png"
    shadow_path = base / f"{asset_name}_shadow.png"
    asset["shadow"].hide_render = True
    render_to(scene, beauty_path)
    asset["body"].hide_render = True
    asset["shadow"].hide_render = False
    render_to(scene, shadow_path)
    asset["body"].hide_render = False
    asset["shadow"].hide_render = True
    views = render_env_views(out_dir, base, asset_name, asset.get("palette", []), samples)
    entry = {
        "draft_id": f"p0.environment.{asset_name}",
        "category": categories[asset_name],
        "status": "PROVISIONAL_P0_PROTOTYPE_NOT_CONTENT_PACK",
        "content_package": None,
        "canvas": [256, 256],
        "anchor_px": [128, 192],
        "front_axis": "local_+Y",
        "model_height_world": asset["height_world"],
        "sprite": write_manifest_entry(out_dir, beauty_path),
        "shadow": write_manifest_entry(out_dir, shadow_path),
        "views": views,
        "logic_footprint": "UNSET",
        "source_blend": f"sources/egypt_{asset_name}.blend",
        "source_blend_sha256": sha256_file(out_dir / "sources" / f"egypt_{asset_name}.blend"),
    }
    if asset_name in res_visual:
        entry["resource_visual_only"] = res_visual[asset_name]
        entry["gameplay_values"] = "UNSET_NOT_MODIFIED"
    return entry


def _shape_for_mask(mask: int, shapes: dict) -> str:
    for name, spec in shapes.items():
        if int(mask) in [int(v) for v in spec.get("masks", [])]:
            return name
    return "unknown"


def run_terrain(out_dir: Path, samples: int = 32, config: dict | None = None, config_path: Path | None = None) -> dict:
    print("[P0] terrain: seamless topdown masters -> 2:1 isometric 128x64 tiles (M1B-R3-C)")
    config_path = Path(config_path) if config_path is not None else DEFAULT_CONFIG
    builder = SCRIPT_DIR.parent / "terrain_builder" / "build_terrain_tiles.py"
    if not builder.is_file():
        raise RuntimeError(f"missing terrain builder: {builder}")
    proc = subprocess.run(
        ["/usr/bin/python3", str(builder), "--render-dir", str(out_dir), "--config", str(config_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.stdout:
        print(proc.stdout.strip())
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        raise RuntimeError(f"terrain builder failed rc={proc.returncode}")

    # Save a minimal editable Blender source scene referencing a representative terrain tile image.
    scene, camera = setup_scene(128, 64, 64, 32, samples=16, transparent=True)
    tile_path = out_dir / "raw" / "terrain" / "sand_00.png"
    mat = bpy.data.materials.new("Terrain_Sample_TexturedDiamond")
    mat.use_nodes = True
    nt = mat.node_tree
    principled = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(tile_path), check_existing=True)
    if principled is not None:
        nt.links.new(tex.outputs["Color"], principled.inputs["Base Color"])
        nt.links.new(tex.outputs["Alpha"], principled.inputs["Alpha"])
    create_plane("Terrain_SampleTilePlane", (0.0, 0.0, 0.0), 1.0, mat)
    save_source(out_dir, "egypt_terrain_tiles.blend")

    terrain_cfg = (config or json.loads(config_path.read_text(encoding="utf-8")))["expected_assets"]["terrain"]
    tile_order = list(terrain_cfg["tile_order"])
    base_lookup: dict[str, tuple[str, int]] = {}
    for kind, names in terrain_cfg["base_tiles"].items():
        for idx, name in enumerate(names):
            base_lookup[name] = (kind, idx)
    pair_lookup: dict[str, tuple[str, int]] = {}
    for pair_name, pdef in terrain_cfg["connection_pairs"].items():
        for name in pdef["tiles"]:
            pair_lookup[name] = (pair_name, int(name.rsplit("_", 1)[1]))
    legacy_keys = set(terrain_cfg.get("legacy_transition_tiles", []))
    triple_key = terrain_cfg.get("triple_junction_tile", "triple_junction_sand_grass_water")
    shapes = terrain_cfg.get("connection_shapes", {})

    tiles: dict[str, dict] = {}
    for key in tile_order:
        path = out_dir / "raw" / "terrain" / f"{key}.png"
        if not path.is_file():
            raise RuntimeError(f"terrain builder did not produce {path}")
        entry: dict[str, object] = {
            "canvas": [128, 64],
            "anchor_px": [64, 32],
        }
        if key in base_lookup:
            kind, variant = base_lookup[key]
            entry.update({"kind": kind, "variant": variant})
        elif key in legacy_keys:
            entry.update({"kind": "legacy_transition", "variant": 0})
        elif key in pair_lookup:
            pair_name, mask = pair_lookup[key]
            entry.update({"kind": "connection", "pair": pair_name, "mask": mask, "shape": _shape_for_mask(mask, shapes)})
        elif key == triple_key:
            entry.update({"kind": "triple_junction", "variant": 0})
        entry.update(write_manifest_entry(out_dir, path))
        tiles[key] = entry

    topdown_masters: dict[str, dict] = {}
    for key, rel in terrain_cfg.get("topdown_masters", {}).items():
        path = out_dir / rel
        if not path.is_file():
            raise RuntimeError(f"terrain builder did not produce topdown master {path}")
        topdown_masters[key] = write_manifest_entry(
            out_dir,
            path,
            canvas=list(terrain_cfg.get("topdown_master_size", [512, 512])),
            seamless=True,
            source="periodic integer-frequency procedural field",
        )

    return {
        "draft_id": "p0.terrain.egypt_age1_samples",
        "category": "terrain_tiles",
        "status": "PROVISIONAL_P0_PROTOTYPE_NOT_CONTENT_PACK",
        "content_package": None,
        "canvas": [128, 64],
        "anchor_px": [64, 32],
        "tile_order": tile_order,
        "base_tiles": terrain_cfg["base_tiles"],
        "legacy_transition_tiles": terrain_cfg.get("legacy_transition_tiles", []),
        "connection_pairs": terrain_cfg["connection_pairs"],
        "connection_shapes": shapes,
        "triple_junction_tile": triple_key,
        "topdown_masters": topdown_masters,
        "tiles": tiles,
        "logic_terrain_mapping": "UNSET_NOT_MODIFIED",
        "source_blend": "sources/egypt_terrain_tiles.blend",
        "source_blend_sha256": sha256_file(out_dir / "sources" / "egypt_terrain_tiles.blend"),
    }


def _translations_from_manifest() -> dict[str, dict]:
    return {}


def run_benchmark(out_dir: Path, samples: int, config: dict | None = None, config_path: Path | None = None) -> dict:
    print("[P0] benchmark: build representative 1280x720 scene")
    scene, camera = setup_scene(1280, 720, ORIGIN[0], ORIGIN[1], samples=samples, transparent=False)

    # Neutral ground so the benchmark is a representative lit 3D scene rather than an empty viewport.
    ground_mat = bpy.data.materials.new("Benchmark_SandGround")
    ground_mat.diffuse_color = (*srgb_to_linear((0.62, 0.50, 0.32)), 1.0)
    bsdf = ground_mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*srgb_to_linear((0.62, 0.50, 0.32)), 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    create_plane("BenchmarkGround", (0.0, 0.0, -0.03), 13.0, ground_mat)

    town = create_town_center()
    town["body"].location.x += -0.9
    town["body"].location.y += -0.4
    town["team"].location.x += -0.9
    town["team"].location.y += -0.4

    palm = create_palm_tree()
    for obj in (palm["trunk"], palm["canopy"], palm["shadow"]):
        obj.location.x += 2.2
        obj.location.y += -0.9

    rock = create_rock_cluster()
    for obj in (rock["body"], rock["shadow"]):
        obj.location.x += 1.2
        obj.location.y += 1.7

    berries = create_berry_bush()
    for obj in (berries["body"], berries["shadow"]):
        obj.location.x += -2.3
        obj.location.y += 1.5

    gold = create_gold_mine()
    for obj in (gold["body"], gold["shadow"]):
        obj.location.x += 2.35
        obj.location.y += 1.4

    benchmark_textures = generate_texture_library(out_dir, size=int((config or {}).get("style_kit", {}).get("texture_size_px", 1024)), force=False)
    villager = create_villager(config_path, texture_root=out_dir, texture_manifest=benchmark_textures)
    villager["rig"].location = (0.4, 1.15, 0.0)
    direction_table = load_direction_table(config_path)
    set_villager_direction(villager["rig"], "NE", direction_table)
    set_villager_action_frame(villager["rig"], villager["actions"], "walk", 2)

    bpy.context.view_layer.update()
    save_source(out_dir, "p0_representative_benchmark_scene.blend")

    results: dict[str, object] = {
        "schema_version": "m1b-render-benchmark-v1",
        "scene": {
            "description": "1280x720 representative lit P0 scene: town center, palm tree, rock, berry bush, gold mine, rigged villager, ground plane, standard 3-light rig.",
            "resolution": [1280, 720],
            "world_px_per_unit": PX_PER_WORLD_UNIT,
        },
        "engines": {},
    }

    # Eevee stable timing: one warm-up excluded, then measured samples.
    configure_render_scene(scene, 1280, 720, "BLENDER_EEVEE", samples=32, transparent=False)
    eevee_warm = time.perf_counter()
    bpy.ops.render.render(write_still=False)
    warmup_seconds = time.perf_counter() - eevee_warm
    eevee_times: list[float] = []
    for _ in range(5):
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=False)
        eevee_times.append(time.perf_counter() - t0)
    final_path = out_dir / "raw" / "benchmark" / "benchmark_eevee.png"
    ensure_parent(final_path)
    scene.render.filepath = str(final_path)
    bpy.ops.render.render(write_still=True)
    results["engines"]["eevee"] = {
        "engine_identifier": "BLENDER_EEVEE",
        "device": "Apple M5 GPU default Eevee",
        "resolution": [1280, 720],
        "samples": 32,
        "warmup_seconds_excluded": round(warmup_seconds, 4),
        "measured_samples": len(eevee_times),
        "timings_seconds": [round(v, 4) for v in eevee_times],
        "mean_seconds": round(statistics.mean(eevee_times), 4),
        "median_seconds": round(statistics.median(eevee_times), 4),
        "min_seconds": round(min(eevee_times), 4),
        "max_seconds": round(max(eevee_times), 4),
        "output": write_manifest_entry(out_dir, final_path),
    }

    # Cycles Metal GPU: one warm-up excludes Metal/kernel initialization; 3 measured samples.
    try:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "GPU"
        scene.cycles.samples = 32
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 2
        scene.cycles.transparent_max_bounces = 8
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        metal_devices = []
        for device in prefs.devices:
            device.use = device.type == "METAL"
            if device.type == "METAL":
                metal_devices.append(device.name)
        if not metal_devices:
            raise RuntimeError("no enabled METAL Cycles device found")
        cycles_warm = time.perf_counter()
        bpy.ops.render.render(write_still=False)
        cycles_warmup_seconds = time.perf_counter() - cycles_warm
        cycles_times: list[float] = []
        for _ in range(3):
            t0 = time.perf_counter()
            bpy.ops.render.render(write_still=False)
            cycles_times.append(time.perf_counter() - t0)
        cycles_final = out_dir / "raw" / "benchmark" / "benchmark_cycles_metal.png"
        ensure_parent(cycles_final)
        scene.render.filepath = str(cycles_final)
        bpy.ops.render.render(write_still=True)
        results["engines"]["cycles_metal"] = {
            "engine_identifier": "CYCLES",
            "device": metal_devices[0],
            "device_type": "METAL",
            "devices": metal_devices,
            "resolution": [1280, 720],
            "samples": 32,
            "denoising": True,
            "warmup_seconds_excluded": round(cycles_warmup_seconds, 4),
            "measured_samples": len(cycles_times),
            "timings_seconds": [round(v, 4) for v in cycles_times],
            "mean_seconds": round(statistics.mean(cycles_times), 4),
            "median_seconds": round(statistics.median(cycles_times), 4),
            "min_seconds": round(min(cycles_times), 4),
            "max_seconds": round(max(cycles_times), 4),
            "output": write_manifest_entry(out_dir, cycles_final),
        }
    except Exception as exc:  # recorded honestly instead of faking success
        results["engines"]["cycles_metal"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        print(f"[P0] WARNING Cycles benchmark failed: {exc}")
    results["recommendation"] = (
        "Use BLENDER_EEVEE as the default for P0 iteration and batch frame rendering; "
        "use CYCLES Metal selectively for hero/quality reference renders after timeline layout is locked."
    )
    ensure_parent(out_dir / "benchmark.json")
    (out_dir / "benchmark.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[P0] benchmark eevee median={results['engines']['eevee']['median_seconds']}s")
    if results["engines"].get("cycles_metal", {}).get("ok", True):
        print(f"[P0] benchmark cycles_metal median={results['engines']['cycles_metal']['median_seconds']}s")
    return results


def run_assets(out_dir: Path, asset_filter: str, action_filter: str, direction_filter: str, samples: int, config: dict | None = None, config_path: Path | None = None) -> dict:
    manifest_path = out_dir / "manifest_draft.json"
    if asset_filter == "all" or not manifest_path.is_file():
        manifest = {
            "schema_version": "m1b-p0-prototype-manifest-v3",
            "status": "P0_TECHNICAL_PROTOTYPE_PROVISIONAL_PENDING_PROJECT_LEAD_VISUAL_APPROVAL",
            "not_content_package": True,
            "licensing": "Project-original procedural Blender/Blender-Python geometry and shaders; no external meshes, photos, AI generated images, or third-party textures are loaded or embedded.",
            "blender_version": bpy.app.version_string,
            "camera": {
                "projection": "ORTHOGRAPHIC",
                "azimuth_yaw_deg": 45.0,
                "elevation_deg": 30.0,
                "tile_width_px": 128,
                "tile_height_px": 64,
                "px_per_world_unit": PX_PER_WORLD_UNIT,
                "world_mapping": "blender_x = grid_j; blender_y = grid_i",
                "projection_formula": "screen_x = origin_x + (di-dj)*64; screen_y = origin_y + (di+dj)*32 (screen y down)",
                "lighting": "warm key image upper-left, cool fill right, soft cool rim, AgX Medium High Contrast",
                "color_management": {"view_transform": "AgX", "look": "AgX - Medium High Contrast", "exposure": 0.0, "gamma": 1.0},
                "shadow": "separate radial shadow sprites in P0 prototype; shadows are not embedded in beauty renders",
            },
            "directions": list(config["directions"]) if config else [],
            "direction_table": config["direction_table"] if config else {},
            "direction_projection_tolerance_deg": config["direction_projection_tolerance_deg"] if config else 0.5,
            "direction_validation": {},
            "assets": {},
        }
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    targets = (
        ["villager", "town_center", "palm_tree", "desert_shrub", "rock", "berry_bush", "gold_mine", "terrain"]
        if asset_filter == "all"
        else [asset_filter]
    )
    for asset in targets:
        if asset == "villager":
            manifest["assets"]["villager"] = run_villager(out_dir, targets, action_filter, direction_filter, samples, config, config_path)
            manifest["direction_validation"] = manifest["assets"]["villager"]["direction_validation"]
            manifest["direction_table"] = config["direction_table"]
            manifest["direction_projection_tolerance_deg"] = config["direction_projection_tolerance_deg"]
            manifest["directions"] = list(config["directions"])
        elif asset == "town_center":
            manifest["assets"]["town_center"] = run_town_center(out_dir, samples, config)
        elif asset == "palm_tree":
            manifest["assets"]["palm_tree"] = run_palm(out_dir, samples)
        elif asset in ("desert_shrub", "rock", "berry_bush", "gold_mine"):
            manifest["assets"][asset] = run_environment_asset(out_dir, asset, samples)
        elif asset == "terrain":
            manifest["assets"]["terrain"] = run_terrain(out_dir, samples, config, config_path)
        else:
            raise ValueError(f"unknown asset {asset}")

    ensure_parent(manifest_path)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    args = _parse_args()
    out_dir = args.output.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    config = _load_config(args.config)
    print(f"[P0] output={out_dir}")
    print(f"[P0] config={args.config} config_schema={config.get('schema_version')} blender={bpy.app.version_string}")
    if args.mode in ("all", "calibrate"):
        run_calibration(out_dir, args.samples)
    if args.mode in ("all", "assets"):
        run_assets(out_dir, args.asset, args.action, args.direction, args.samples, config, args.config)
    if args.mode in ("all", "benchmark"):
        run_benchmark(out_dir, args.samples, config, args.config)


if __name__ == "__main__":
    main()
