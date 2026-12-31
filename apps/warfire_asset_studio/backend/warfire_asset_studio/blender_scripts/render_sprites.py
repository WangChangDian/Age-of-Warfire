"""Blender 5.x background sprite renderer: 8-direction orthographic beauty + team mask.

Reuses the existing Warfire camera/lighting rig from tools/art_pipeline so the
project's Yaw 45 / Elevation 30 / AgX / transparent conventions stay identical.
Raw frames are later normalized, anchor-aligned and packed with Pillow.
"""
from __future__ import annotations

import importlib.util
import json
import math
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True

import bpy
from mathutils import Matrix, Vector

DIRECTIONS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python render_sprites.py -- --config <json>")
    return Path(args[1]).resolve()


def load_camera_rig(repo_root: Path):
    path = repo_root / "tools" / "art_pipeline" / "blender_batch_render" / "camera_rig.py"
    if not path.is_file():
        raise RuntimeError(f"缺少现有相机/灯光模块: {path}")
    spec = importlib.util.spec_from_file_location("warfire_camera_rig", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载 camera_rig.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def mesh_world_bounds(meshes: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    pts: list[Vector] = []
    for obj in meshes:
        if obj.type != "MESH" or obj.data is None:
            continue
        mat = obj.matrix_world
        pts.extend(mat @ v.co for v in obj.data.vertices)
    if not pts:
        raise RuntimeError("输入 GLB 不含可用网格")
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def choose_armature(scene: bpy.types.Scene) -> bpy.types.Object | None:
    arms = [obj for obj in scene.objects if obj.type == "ARMATURE"]
    return max(arms, key=lambda obj: len(obj.data.bones)) if arms else None


def assign_action(arm: bpy.types.Object, action: bpy.types.Action) -> None:
    if arm.animation_data is None:
        arm.animation_data_create()
    arm.animation_data.action = action
    try:
        if hasattr(arm.animation_data, "action_slot") and arm.animation_data.action_slot is None and len(action.slots):
            arm.animation_data.action_slot = action.slots[0]
    except Exception:  # noqa: BLE001
        pass


def make_emission_material(name: str, value: float) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    emission.inputs["Strength"].default_value = 1.0
    # Multiply emission by the requested scalar using a monochrome value node.
    if abs(value - 1.0) > 1e-6:
        value_node = nodes.new("ShaderNodeRGB")
        value_node.outputs[0].default_value = (value, value, value, 1.0)
        links.new(value_node.outputs[0], emission.inputs["Color"])
    links.new(emission.outputs[0], out.inputs["Surface"])
    return mat


def snapshot_materials(meshes: list[bpy.types.Object]) -> dict[str, dict]:
    snapshots = {}
    for obj in meshes:
        if obj.type != "MESH" or obj.data is None:
            continue
        snapshots[obj.name] = {
            "materials": list(obj.data.materials),
            "poly_indices": [int(poly.material_index) for poly in obj.data.polygons],
        }
    return snapshots


def restore_materials(meshes: list[bpy.types.Object], snapshots: dict[str, dict]) -> None:
    for obj in meshes:
        snap = snapshots.get(obj.name)
        if not obj.data or snap is None:
            continue
        obj.data.materials.clear()
        for mat in snap["materials"]:
            if mat is not None:
                obj.data.materials.append(mat)
        for poly, index in zip(obj.data.polygons, snap["poly_indices"]):
            poly.material_index = int(index)
        obj.data.update()


def polygon_center_world(obj: bpy.types.Object, poly: bpy.types.MeshPolygon) -> Vector:
    verts = obj.data.vertices
    total = Vector((0.0, 0.0, 0.0))
    for index in poly.vertices:
        total += obj.matrix_world @ verts[index].co
    return total / max(1, len(poly.vertices))


def apply_mask_materials(
    meshes: list[bpy.types.Object],
    snapshots: dict[str, dict],
    *,
    white_mat: bpy.types.Material,
    black_mat: bpy.types.Material,
    mask_mode: str,
    material_indices: set[int],
    material_names: set[str],
    z_min: float,
    z_max: float,
    model_min_z: float,
    model_height: float,
    include_equipment: bool,
) -> None:
    inv_height = 1.0 / max(1e-6, model_height)
    for obj in meshes:
        if obj.type != "MESH" or obj.data is None:
            continue
        snap = snapshots.get(obj.name)
        if snap is None:
            continue
        is_equipment = bool(obj.get("was_equipment_slot")) or obj.name.startswith("WAS_Equip_")
        if is_equipment and not include_equipment:
            team_all = True
            for poly in obj.data.polygons:
                poly.material_index = 0 if team_all else 1
            obj.data.materials.clear()
            obj.data.materials.append(white_mat)
            obj.data.materials.append(black_mat)
            obj.data.update()
            continue
        obj.data.materials.clear()
        obj.data.materials.append(white_mat)
        obj.data.materials.append(black_mat)
        original_mats = snap["materials"]
        for poly_index, poly in enumerate(obj.data.polygons):
            orig_slot = snap["poly_indices"][poly_index] if poly_index < len(snap["poly_indices"]) else 0
            orig_mat = original_mats[orig_slot] if 0 <= orig_slot < len(original_mats) else None
            by_material = mask_mode in {"material", "combined"} and (
                orig_slot in material_indices or (orig_mat is not None and orig_mat.name in material_names)
            )
            center = polygon_center_world(obj, poly)
            fraction = (center.z - model_min_z) * inv_height
            by_band = mask_mode in {"z_band", "combined"} and z_min <= fraction <= z_max and not is_equipment
            team = bool(by_material or by_band)
            poly.material_index = 0 if team else 1
        obj.data.update()


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict = {"ok": False, "tool": "blender_render_sprites", "blender_version": bpy.app.version_string}
    try:
        repo_root = Path(cfg["repo_root"]).resolve()
        input_glb = Path(cfg["input_glb"]).resolve()
        output_dir = Path(cfg["output_dir"]).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)
        fps = int(cfg.get("fps") or 12)
        frame_count_cfg = int(cfg.get("frame_count") or 12)
        frame_size = int(cfg.get("frame_size") or 128)
        render_size = int(cfg.get("render_size") or frame_size)
        supersample = float(cfg.get("supersample") or (render_size / frame_size))
        directions = [str(d).upper() for d in (cfg.get("directions") or DIRECTIONS)]
        for direction in directions:
            if direction not in DIRECTIONS:
                raise ValueError(f"未知方向: {direction}")
        action_name = str(cfg.get("action") or "")
        loop = bool(cfg.get("loop", True))
        is_static = bool(cfg.get("static", False)) or not action_name
        if is_static:
            directions = [str(cfg.get("static_direction") or directions[0] or "S").upper()]
            frame_count = 1
        else:
            frame_count = frame_count_cfg
        camera = load_camera_rig(repo_root)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.render.fps = fps
        camera.configure_render_scene(scene, render_size, render_size, engine="BLENDER_EEVEE", samples=int(cfg.get("samples") or 8), transparent=True)
        bpy.ops.import_scene.gltf(filepath=str(input_glb))
        meshes = [obj for obj in scene.objects if obj.type == "MESH"]
        arm = choose_armature(scene)
        if not meshes:
            raise RuntimeError("输入 GLB 不含网格")
        # Normalize ground/center for every render so all views share one baseline.
        roots = [obj for obj in scene.objects if obj.parent is None]
        mn, mx = mesh_world_bounds(meshes)
        shift = Vector((-(mn.x + mx.x) * 0.5, -(mn.y + mx.y) * 0.5, -mn.z))
        for root in roots:
            root.location += shift
        bpy.context.view_layer.update()
        mn, mx = mesh_world_bounds(meshes)
        center = Vector(((mn.x + mx.x) * 0.5, (mn.y + mx.y) * 0.5, (mn.z + mx.z) * 0.5))
        height = max(1e-4, mx.z - mn.z)
        radial = max(math.hypot(v.x - center.x, v.y - center.y) for obj in meshes for v in (obj.matrix_world @ vertex.co for vertex in obj.data.vertices))
        ortho_scale = max(height * 1.22, radial * 2.05)
        azimuth_deg = float(cfg.get("camera_yaw_deg") or 45.0)
        elevation_deg = float(cfg.get("camera_elevation_deg") or 30.0)
        cam = camera.create_standard_camera(
            scene, render_size, render_size, render_size * 0.5, render_size * 0.5,
            yaw_deg=azimuth_deg, elevation_deg=elevation_deg, distance=24.0, name="WAS_SpriteCamera",
        )
        az = math.radians(azimuth_deg)
        el = math.radians(elevation_deg)
        direction_vec = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
        cam.location = center + direction_vec * 24.0
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.data.ortho_scale = ortho_scale
        bpy.context.view_layer.update()
        camera.create_standard_lighting(scene, cam)
        # Pivot around model center so direction rotation never introduces foot drift.
        pivot = bpy.data.objects.new("WAS_DirectionPivot", None)
        scene.collection.objects.link(pivot)
        pivot.location = center
        bpy.context.view_layer.update()
        for root in roots:
            if root.name == pivot.name:
                continue
            root.parent = pivot
            root.matrix_parent_inverse = pivot.matrix_world.inverted()
        bpy.context.view_layer.update()
        action = None
        duration = 0.0
        if not is_static:
            if arm is None:
                raise RuntimeError("动态动作渲染需要骨架")
            action = bpy.data.actions.get(action_name)
            if action is None:
                raise RuntimeError(f"GLB 缺少动作: {action_name}")
            assign_action(arm, action)
            frame_start, frame_end = float(action.frame_range[0]), float(action.frame_range[1])
            duration = max(1.0 / fps, (frame_end - frame_start) / fps)
        elif arm is not None and arm.animation_data is not None:
            arm.animation_data.action = None
        white_mat = make_emission_material("WAS_MaskWhite", 1.0)
        black_mat = make_emission_material("WAS_MaskBlack", 0.0)
        snapshots = snapshot_materials(meshes)
        mask_mode = str(cfg.get("mask_mode") or "combined")
        material_indices = {int(x) for x in (cfg.get("mask_material_indices") or [])}
        material_names = {str(x) for x in (cfg.get("mask_material_names") or [])}
        z_min = float(cfg.get("mask_z_min_frac", 0.34))
        z_max = float(cfg.get("mask_z_max_frac", 0.68))
        include_equipment = bool(cfg.get("include_equipment_in_mask", False))
        frames_meta: dict[str, list[dict]] = {direction: [] for direction in directions}
        base_rotation = math.radians(float(cfg.get("model_base_rotation_deg") or 0.0))
        direction_step = float(cfg.get("direction_step_deg") or 45.0)
        for direction in directions:
            direction_index = DIRECTIONS.index(direction)
            pivot.rotation_euler[2] = base_rotation + math.radians(direction_index * direction_step)
            bpy.context.view_layer.update()
            direction_dir = output_dir / direction
            direction_dir.mkdir(parents=True, exist_ok=True)
            for frame_index in range(frame_count):
                if is_static:
                    scene.frame_set(0)
                else:
                    if loop:
                        seconds = frame_index * duration / max(1, frame_count)
                    else:
                        seconds = frame_index * duration / max(1, frame_count - 1)
                    frame_number = int(round(seconds * fps))
                    scene.frame_set(frame_number)
                bpy.context.view_layer.update()
                beauty_rel = f"{direction}/beauty_{frame_index:02d}.png"
                mask_rel = f"{direction}/mask_{frame_index:02d}.png"
                beauty_path = output_dir / beauty_rel
                mask_path = output_dir / mask_rel
                scene.render.filepath = str(beauty_path)
                scene.view_settings.view_transform = "AgX"
                scene.view_settings.look = "AgX - Medium High Contrast"
                scene.render.film_transparent = True
                bpy.ops.render.render(write_still=True)
                # Mask pass: standard view transform + emission override gives
                # grayscale tint factor in RGB and geometry coverage in alpha.
                apply_mask_materials(
                    meshes, snapshots, white_mat=white_mat, black_mat=black_mat, mask_mode=mask_mode,
                    material_indices=material_indices, material_names=material_names,
                    z_min=z_min, z_max=z_max, model_min_z=mn.z, model_height=height,
                    include_equipment=include_equipment,
                )
                scene.view_settings.view_transform = "Standard"
                try:
                    scene.view_settings.look = "None"
                except Exception:  # noqa: BLE001
                    try:
                        scene.view_settings.look = "Medium High Contrast"
                    except Exception:  # noqa: BLE001
                        pass
                scene.render.filepath = str(mask_path)
                bpy.ops.render.render(write_still=True)
                restore_materials(meshes, snapshots)
                if not beauty_path.is_file() or beauty_path.stat().st_size == 0:
                    raise RuntimeError(f"未生成基础帧: {beauty_rel}")
                if not mask_path.is_file() or mask_path.stat().st_size == 0:
                    raise RuntimeError(f"未生成遮罩帧: {mask_rel}")
                frames_meta[direction].append({
                    "frame": frame_index,
                    "time_seconds": 0.0 if is_static else (frame_index * duration / max(1, frame_count if loop else max(1, frame_count - 1))),
                    "beauty": beauty_rel,
                    "mask": mask_rel,
                })
        report.update({
            "ok": True,
            "input_glb": str(input_glb),
            "output_dir": str(output_dir),
            "action": action_name if not is_static else None,
            "static": is_static,
            "fps": fps,
            "loop": loop,
            "duration_seconds": duration,
            "frame_count": frame_count,
            "frame_size": frame_size,
            "render_size": render_size,
            "supersample": supersample,
            "directions": directions,
            "direction_step_deg": direction_step,
            "camera": {
                "projection": "ORTHO",
                "yaw_deg": azimuth_deg,
                "elevation_deg": elevation_deg,
                "ortho_scale": round(ortho_scale, 6),
                "transparent": True,
                "color_management": "AgX / Medium High Contrast (beauty), Standard (mask)",
            },
            "model_bounds_normalized": {"min": [round(v, 6) for v in mn], "max": [round(v, 6) for v in mx], "height": round(height, 6)},
            "mask": {
                "mode": mask_mode,
                "material_indices": sorted(material_indices),
                "material_names": sorted(material_names),
                "z_band_fraction": [z_min, z_max],
                "include_equipment": include_equipment,
                "semantics": "RGB grayscale mask factor (white=tint, black=forbidden, gray=soft); A=geometry coverage",
            },
            "frames": frames_meta,
        })
    except Exception as exc:  # noqa: BLE001
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-4000:]})
        print("WAS_BLENDER_RENDER_ERROR", str(exc), flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BLENDER_RENDER_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
