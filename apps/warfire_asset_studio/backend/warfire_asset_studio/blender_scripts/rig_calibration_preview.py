"""Blender 5.x read-only pre-bind calibration preview adapter.

Imports a temporary GLB copy, measures mesh bounds/normalisation and runs the
existing ``rig_fit`` anatomical landmark fit.  It never creates an armature,
weights, export or published artifact; the source file is verified unchanged.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

SCRIPT_DIR = str(Path(__file__).resolve().parent)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
BACKEND_DIR = str(Path(__file__).resolve().parents[2])
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from bind_template import apply_transforms, build_rest_bvh, mesh_bounds, mesh_inside_parity, transform_meshes  # noqa: E402
from rig_fit import FIT_RULE_VERSION, evaluate_anatomical_fit, fit_humanoid_anatomy  # noqa: E402
from warfire_asset_studio.rig_calibration import (  # noqa: E402
    CALIBRATION_RULE_VERSION,
    annotate_markers,
    markers_from_fit,
)


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python rig_calibration_preview.py -- --config <json>")
    return Path(args[1]).resolve()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def target_mesh_objects() -> list[bpy.types.Object]:
    scene = bpy.context.scene
    meshes = [obj for obj in scene.objects if obj.type == "MESH"]
    armatures = [obj for obj in scene.objects if obj.type == "ARMATURE"]
    if armatures:
        skinned = [
            obj for obj in meshes
            if any(mod.type == "ARMATURE" and mod.object is not None for mod in obj.modifiers)
        ]
        if skinned:
            return skinned
    # Blender's glTF importer creates a hidden bone display Icosphere for
    # armature-bearing files; it is not part of the authored character mesh.
    return [
        obj for obj in meshes
        if not (obj.name == "Icosphere" and obj.parent is None and len(obj.data.vertices) == 42)
    ]


def mesh_stats(meshes: list[bpy.types.Object]) -> dict[str, object]:
    vertices = sum(len(obj.data.vertices) for obj in meshes)
    polygons = sum(len(obj.data.polygons) for obj in meshes)
    materials = {mat.name for obj in meshes for mat in obj.data.materials if mat is not None}
    uv_layers = {uv.name for obj in meshes for uv in obj.data.uv_layers}
    return {
        "mesh_count": len(meshes),
        "vertex_count": vertices,
        "polygon_count": polygons,
        "material_count": len(materials),
        "uv_layer_count": len(uv_layers),
    }


def mesh_silhouette(
    meshes: list[bpy.types.Object],
    mn: Vector,
    mx: Vector,
    height: float,
    *,
    cols: int = 64,
    rows: int = 64,
) -> dict[str, object]:
    """Project evaluated mesh triangles into compact front/side occupancy runs.

    This is a reproducible geometric guide for the annotation views, not a
    beauty render: front uses x/z, side uses y/z, both normalized by height in
    the grounded preview frame.  The SVG/UI draws these runs behind markers so
    a reviewer can see whether a joint sits inside the limb silhouette.
    """
    cx = (float(mn.x) + float(mx.x)) * 0.5
    cy = (float(mn.y) + float(mx.y)) * 0.5
    h = max(float(height), 1e-6)
    result: dict[str, object] = {}
    for view in ("front", "side"):
        occupied: set[tuple[int, int]] = set()

        def uv(point: Vector) -> tuple[float, float]:
            horizontal = float(point.x) if view == "front" else float(point.y)
            return 0.5 + (horizontal - (cx if view == "front" else cy)) / h, (float(point.z) - float(mn.z)) / h

        for obj in meshes:
            matrix = obj.matrix_world
            world = [matrix @ vertex.co for vertex in obj.data.vertices]
            for point in world:
                u, v = uv(point)
                gx, gy = int(math.floor(u * cols)), int(math.floor(v * rows))
                if 0 <= gx < cols and 0 <= gy < rows:
                    occupied.add((gx, gy))
            for polygon in obj.data.polygons:
                indices = list(polygon.vertices)
                if len(indices) < 3:
                    continue
                projected = [uv(world[int(index)]) for index in indices]
                for tri in range(1, len(projected) - 1):
                    a, b, c = projected[0], projected[tri], projected[tri + 1]
                    min_x = max(0, int(math.floor(min(a[0], b[0], c[0]) * cols)))
                    max_x = min(cols - 1, int(math.floor(max(a[0], b[0], c[0]) * cols)))
                    min_y = max(0, int(math.floor(min(a[1], b[1], c[1]) * rows)))
                    max_y = min(rows - 1, int(math.floor(max(a[1], b[1], c[1]) * rows)))
                    v0x, v0y = b[0] - a[0], b[1] - a[1]
                    v1x, v1y = c[0] - a[0], c[1] - a[1]
                    denom = v0x * v1y - v1x * v0y
                    if abs(denom) < 1e-12:
                        continue
                    for gy in range(min_y, max_y + 1):
                        py = (gy + 0.5) / rows
                        for gx in range(min_x, max_x + 1):
                            px = (gx + 0.5) / cols
                            v2x, v2y = px - a[0], py - a[1]
                            alpha = (v2x * v1y - v1x * v2y) / denom
                            beta = (v0x * v2y - v2x * v0y) / denom
                            if alpha >= -1e-6 and beta >= -1e-6 and alpha + beta <= 1.0 + 1e-6:
                                occupied.add((gx, gy))
        runs: list[list[int]] = []
        for gy in range(rows):
            xs = sorted(gx for gx, y in occupied if y == gy)
            if not xs:
                continue
            start = previous = xs[0]
            for gx in xs[1:]:
                if gx == previous + 1:
                    previous = gx
                    continue
                runs.append([gy, start, previous])
                start = previous = gx
            runs.append([gy, start, previous])
        result[view] = {
            "cols": cols,
            "rows": rows,
            "runs": runs,
            "occupied_cells": len(occupied),
            "method": "triangle_raster_projection_v1",
            "horizontal_basis": "x" if view == "front" else "y",
        }
    return result


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict[str, object] = {
        "ok": False,
        "tool": "was_rig_calibration_preview",
        "rule_version": CALIBRATION_RULE_VERSION,
        "fit_rule_version": FIT_RULE_VERSION,
        "blender_version": str(bpy.app.version_string),
        "asset_id": cfg.get("asset_id"),
        "asset_version": cfg.get("asset_version"),
        "template_id": cfg.get("template_id"),
        "facing": cfg.get("facing") or "front",
    }
    try:
        input_glb = Path(cfg["input_glb"]).resolve()
        if not input_glb.is_file():
            raise RuntimeError(f"校准输入 GLB 不存在: {input_glb}")
        report_path.parent.mkdir(parents=True, exist_ok=True)
        input_sha_before = file_sha256(input_glb)
        expected_sha = str(cfg.get("source_sha256") or "").strip().lower()
        if expected_sha and input_sha_before != expected_sha:
            raise RuntimeError("校准输入 GLB SHA-256 与任务配置不一致")
        report["input_sha256_before"] = input_sha_before
        report["source_sha256"] = input_sha_before

        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(input_glb))
        meshes = target_mesh_objects()
        if not meshes:
            raise RuntimeError("校准输入不含目标网格对象")
        apply_transforms(meshes)
        bpy.context.view_layer.update()
        mn, mx = mesh_bounds(meshes)
        raw_min_z = float(mn.z)
        auto_ground = bool(cfg.get("auto_ground", True))
        ground_shift = 0.0
        if auto_ground:
            ground_shift = -float(mn.z)
            transform_meshes(meshes, dz=ground_shift)
        target_height = cfg.get("target_height")
        scale = 1.0
        if target_height:
            target_height = float(target_height)
            if not math.isfinite(target_height) or target_height <= 0.05 or target_height > 10.0:
                raise ValueError("target_height 必须在 0.05–10 m 之间")
            mn, mx = mesh_bounds(meshes)
            current_h = float(mx.z - mn.z)
            scale = target_height / current_h
            cx, cy = (mn.x + mx.x) * 0.5, (mn.y + mx.y) * 0.5
            transform_meshes(meshes, scale=scale, pivot_xy=(cx, cy))
        bpy.context.view_layer.update()
        mn, mx = mesh_bounds(meshes)
        height = float(mx.z - mn.z)
        bounds = {
            "min": [round(float(mn.x), 6), round(float(mn.y), 6), round(float(mn.z), 6)],
            "max": [round(float(mx.x), 6), round(float(mx.y), 6), round(float(mx.z), 6)],
            "height": round(height, 6),
        }
        points = [obj.matrix_world @ vertex.co for obj in meshes for vertex in obj.data.vertices]
        template = cfg["template"]
        fit = fit_humanoid_anatomy(points, (mn, mx), template)
        silhouette = mesh_silhouette(meshes, mn, mx, height)
        auto_markers = markers_from_fit(fit)
        anatomical: dict[str, object] = {}
        if fit.get("status") == "measured" and fit.get("world_bones"):
            bvh = build_rest_bvh(meshes)
            anatomical = evaluate_anatomical_fit(
                fit,
                height,
                inside_point=lambda p: mesh_inside_parity(bvh, Vector(p), height),
                nearest_distance=lambda p: float(bvh.find_nearest(Vector(p))[3]),
            )
        target_bounds = (mn.copy(), mx.copy())
        report.update({
            "height": round(height, 6),
            "bounds": bounds,
            "normalization": {
                "auto_ground": auto_ground,
                "raw_min_z": round(raw_min_z, 6),
                "ground_shift_z": round(ground_shift, 6),
                "target_height": target_height,
                "scale": round(scale, 8),
                "coordinate_space": "Blender Z-up world after in-memory normalization",
            },
            "mesh_stats": mesh_stats(meshes),
            "fit_status": fit.get("status"),
            "fit_errors": list(fit.get("errors") or []),
            "confidence": anatomical.get("confidence") if anatomical else fit.get("confidence"),
            "anatomical_errors": list(anatomical.get("errors") or []),
            "max_terminal_outside_m": anatomical.get("max_terminal_outside_m"),
            "min_segment_inside_ratio": anatomical.get("min_segment_inside_ratio"),
            "max_joint_centerline_deviation_m": anatomical.get("max_joint_centerline_deviation_m"),
            "max_symmetry_length_error": anatomical.get("max_symmetry_length_error"),
            "max_mirror_position_error_m": anatomical.get("max_mirror_position_error_m"),
            "auto_markers": auto_markers,
            "mesh_silhouette": silhouette,
            "annotations": annotate_markers(auto_markers, height=height, bounds=bounds),
            "fit_evidence": {
                side: {
                    "arm": (fit.get("arms") or {}).get(side, {}).get("evidence"),
                    "arm_confidence": (fit.get("arms") or {}).get(side, {}).get("confidence"),
                    "leg": (fit.get("legs") or {}).get(side, {}).get("evidence"),
                    "leg_confidence": (fit.get("legs") or {}).get(side, {}).get("confidence"),
                }
                for side in ("L", "R")
            } if fit.get("status") == "measured" else {},
        })

        reference_glb = Path(str(cfg.get("reference_glb") or "")).resolve() if cfg.get("reference_glb") else None
        if reference_glb is not None and reference_glb.is_file():
            joint_map = cfg.get("reference_joint_map") if isinstance(cfg.get("reference_joint_map"), dict) else {}
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.import_scene.gltf(filepath=str(reference_glb))
            ref_meshes = target_mesh_objects()
            if not ref_meshes:
                raise RuntimeError("参考骨架 GLB 不含可测量网格")
            ref_armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
            if not ref_armatures:
                raise RuntimeError("参考 GLB 不含 armature")
            rmn, rmx = mesh_bounds(ref_meshes)
            ref_height = float(rmx.z - rmn.z)
            ref_cx = (float(rmn.x) + float(rmx.x)) * 0.5
            ref_cy = (float(rmn.y) + float(rmx.y)) * 0.5
            tmn, tmx = target_bounds
            target_height_actual = float(tmx.z - tmn.z)
            target_cx = (float(tmn.x) + float(tmx.x)) * 0.5
            target_cy = (float(tmn.y) + float(tmx.y)) * 0.5
            arm = ref_armatures[0]
            ref_markers: dict[str, dict[str, list[float]]] = {"L": {}, "R": {}}
            reference_errors: list[str] = []
            for side in ("L", "R"):
                for joint, bone_name in ((joint_map.get(side) or {}).items()):
                    bone = arm.data.bones.get(str(bone_name))
                    if bone is None:
                        reference_errors.append(f"missing_reference_bone:{side}.{joint}:{bone_name}")
                        continue
                    world = arm.matrix_world @ bone.head_local
                    nx = (float(world.x) - ref_cx) / max(ref_height, 1e-6)
                    ny = (float(world.y) - ref_cy) / max(ref_height, 1e-6)
                    nz = (float(world.z) - float(rmn.z)) / max(ref_height, 1e-6)
                    ref_markers[side][str(joint)] = [
                        round(target_cx + nx * target_height_actual, 6),
                        round(target_cy + ny * target_height_actual, 6),
                        round(float(tmn.z) + nz * target_height_actual, 6),
                    ]
            report["reference_markers"] = ref_markers
            report["reference_errors"] = reference_errors
            report["reference_armature"] = arm.name
            report["reference_bounds"] = {
                "min": [round(float(rmn.x), 6), round(float(rmn.y), 6), round(float(rmn.z), 6)],
                "max": [round(float(rmx.x), 6), round(float(rmx.y), 6), round(float(rmx.z), 6)],
                "height": round(ref_height, 6),
            }
        elif cfg.get("reference_glb"):
            report["reference_errors"] = [f"reference_glb_missing:{cfg.get('reference_glb')}"]
        input_sha_after = file_sha256(input_glb)
        report["input_sha256_after"] = input_sha_after
        if input_sha_after != input_sha_before:
            raise RuntimeError("校准预览过程改写了输入 GLB")
        report["ok"] = True
    except Exception as exc:  # noqa: BLE001
        report.update({
            "ok": False,
            "error": str(exc),
            "traceback": traceback.format_exc()[-4000:],
        })
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_RIG_CALIBRATION_PREVIEW_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
