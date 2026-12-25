"""Blender 5.x background adapter: bind a static humanoid mesh to the WAS 18-bone template.

Invoked only through the local API job runner with an explicit JSON config file.
The original GLB is never opened for writing.
"""
from __future__ import annotations

import json
import math
import sys
import traceback
from collections import defaultdict
from pathlib import Path

import bpy
from mathutils import Vector


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python bind_template.py -- --config <json>")
    return Path(args[1]).resolve()


def apply_transforms(objects: list[bpy.types.Object]) -> None:
    bpy.ops.object.mode_set(mode="OBJECT") if bpy.context.object and bpy.context.object.mode != "OBJECT" else None
    for obj in objects:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def mesh_bounds(objects: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    pts = [obj.matrix_world @ v.co for obj in objects for v in obj.data.vertices]
    if not pts:
        raise RuntimeError("模型不含任何顶点")
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def transform_meshes(objects: list[bpy.types.Object], *, dz: float = 0.0, scale: float = 1.0, pivot_xy: tuple[float, float] = (0.0, 0.0)) -> None:
    px, py = pivot_xy
    for obj in objects:
        if scale != 1.0:
            for v in obj.data.vertices:
                v.co.x = px + (v.co.x - px) * scale
                v.co.y = py + (v.co.y - py) * scale
                v.co.z *= scale
        if dz:
            for v in obj.data.vertices:
                v.co.z += dz
        obj.data.update()


def map_marker(marker: list[float], bounds: tuple[Vector, Vector]) -> Vector:
    mn, mx = bounds
    cx = (mn.x + mx.x) * 0.5
    cy = (mn.y + mx.y) * 0.5
    hx = (mx.x - mn.x) * 0.5
    hy = (mx.y - mn.y) * 0.5
    h = mx.z - mn.z
    x, y, z = float(marker[0]), float(marker[1]), float(marker[2])
    return Vector((cx + x * hx, cy + y * hy, mn.z + z * h))


def create_armature(template: dict, bounds: tuple[Vector, Vector]) -> tuple[bpy.types.Object, dict[str, dict[str, list[float]]]]:
    mn, mx = bounds
    height = mx.z - mn.z
    if height <= 1e-6:
        raise RuntimeError("模型高度为 0，无法绑定")
    arm_data = bpy.data.armatures.new("WAS_TemplateArmature")
    arm = bpy.data.objects.new("WAS_TemplateArmature", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    coordinates: dict[str, dict[str, list[float]]] = {}
    edit_bones: dict[str, bpy.types.EditBone] = {}
    for spec in template["bones"]:
        name = str(spec["name"])
        head = map_marker(spec["head"], bounds)
        tail = map_marker(spec["tail"], bounds)
        if (tail - head).length < 1e-4:
            raise RuntimeError(f"模板骨骼长度过短: {name}")
        eb = arm_data.edit_bones.new(name)
        eb.head = head
        eb.tail = tail
        eb.use_connect = False
        edit_bones[name] = eb
        coordinates[name] = {"head": [round(head.x, 6), round(head.y, 6), round(head.z, 6)], "tail": [round(tail.x, 6), round(tail.y, 6), round(tail.z, 6)]}
    for spec in template["bones"]:
        parent = spec.get("parent")
        if parent:
            if parent not in edit_bones:
                raise RuntimeError(f"模板父骨骼不存在: {parent}")
            edit_bones[str(spec["name"])].parent = edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm, coordinates


def weight_stats(obj: bpy.types.Object) -> tuple[int, int, float]:
    unweighted = 0
    mixed = 0
    max_err = 0.0
    for v in obj.data.vertices:
        weights = [g.weight for g in v.groups if g.weight > 1e-8]
        if not weights:
            unweighted += 1
        else:
            if len(weights) > 1:
                mixed += 1
            max_err = max(max_err, abs(sum(weights) - 1.0))
    return unweighted, mixed, max_err


def normalize_weights(obj: bpy.types.Object, max_influences: int = 4) -> dict[str, float | int]:
    mesh = obj.data
    all_indices = list(range(len(mesh.vertices)))
    per_vertex: list[list[tuple[int, float]]] = []
    unweighted = 0
    for v in mesh.vertices:
        pairs = [(g.group, float(g.weight)) for g in v.groups if g.weight > 1e-8]
        if not pairs:
            unweighted += 1
            per_vertex.append([])
            continue
        pairs.sort(key=lambda item: item[1], reverse=True)
        pairs = pairs[:max_influences]
        total = sum(w for _, w in pairs)
        per_vertex.append([(idx, w / total) for idx, w in pairs])
    if unweighted:
        raise RuntimeError(f"自动权重失败：存在 {unweighted} 个未绑定顶点；原网格未被改动")
    for vg in obj.vertex_groups:
        vg.remove(all_indices)
    adds: dict[int, list[tuple[int, float]]] = defaultdict(list)
    for vidx, pairs in enumerate(per_vertex):
        for gidx, weight in pairs:
            adds[gidx].append((vidx, weight))
    for gidx, items in adds.items():
        vg = obj.vertex_groups[gidx]
        for vidx, weight in items:
            vg.add([vidx], weight, "REPLACE")
    unweighted2, mixed, max_err = weight_stats(obj)
    return {"vertices": len(mesh.vertices), "unweighted": unweighted2, "mixed": mixed, "max_weight_error": max_err, "max_influences": max_influences}


def evaluated_coords(obj: bpy.types.Object) -> list[Vector]:
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    return [ev.matrix_world @ v.co for v in ev.data.vertices]


def create_elbow_action(arm: bpy.types.Object, scene: bpy.types.Scene) -> dict[str, object]:
    scene.render.fps = 12
    scene.frame_start = 0
    scene.frame_end = 12
    if arm.animation_data is None:
        arm.animation_data_create()
    action = bpy.data.actions.new("elbow_test")
    arm.animation_data.action = action
    bone = arm.pose.bones.get("forearm.R")
    if bone is None:
        raise RuntimeError("模板缺少右前臂骨骼 forearm.R")
    bone.rotation_mode = "XYZ"
    for frame, deg in ((0, 0.0), (6, 65.0), (12, 0.0)):
        bone.rotation_euler = (math.radians(deg), 0.0, 0.0)
        bone.keyframe_insert(data_path="rotation_euler", frame=frame)
    # Blender 4.4+ slotted actions: make sure the new slot is shown as elbow_test.
    if getattr(arm.animation_data, "action_slot", None) is None and len(action.slots):
        arm.animation_data.action_slot = action.slots[0]
    return {
        "name": "elbow_test",
        "fps": scene.render.fps,
        "frame_start": scene.frame_start,
        "frame_end": scene.frame_end,
        "duration_seconds": (scene.frame_end - scene.frame_start) / scene.render.fps,
        "rotation_bone": "forearm.R",
        "peak_deg": 65.0,
    }


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict[str, object] = {"ok": False, "tool": "blender_bind_template", "blender_version": bpy.app.version_string}
    try:
        input_glb = Path(cfg["input_glb"]).resolve()
        output_glb = Path(cfg["output_glb"]).resolve()
        source_blend = Path(cfg["source_blend"]).resolve() if cfg.get("source_blend") else None
        output_glb.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        if source_blend:
            source_blend.parent.mkdir(parents=True, exist_ok=True)

        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(input_glb))
        scene = bpy.context.scene
        mesh_objects = [obj for obj in scene.objects if obj.type == "MESH"]
        armatures = [obj for obj in scene.objects if obj.type == "ARMATURE"]
        if not mesh_objects:
            raise RuntimeError("输入 GLB 不含网格对象")
        if armatures or any(any(mod.type == "ARMATURE" for mod in obj.modifiers) for obj in mesh_objects):
            raise RuntimeError("输入 GLB 已包含骨架/蒙皮；应走复用已有绑定分支")

        apply_transforms(mesh_objects)
        bpy.context.view_layer.update()
        mn, mx = mesh_bounds(mesh_objects)
        original_height = mx.z - mn.z
        original_min = mn.z

        # Safe P1 normalization: ground to Z=0; optional uniform target height.
        auto_ground = bool(cfg.get("auto_ground", True))
        if auto_ground:
            transform_meshes(mesh_objects, dz=-mn.z)
        target_height = cfg.get("target_height")
        if target_height:
            target_height = float(target_height)
            if not math.isfinite(target_height) or target_height <= 0.05 or target_height > 10.0:
                raise ValueError("target_height 必须在 0.05–10.0 m 之间")
            mn, mx = mesh_bounds(mesh_objects)
            current_height = mx.z - mn.z
            scale = target_height / current_height
            cx, cy = (mn.x + mx.x) * 0.5, (mn.y + mx.y) * 0.5
            transform_meshes(mesh_objects, scale=scale, pivot_xy=(cx, cy))
        mn, mx = mesh_bounds(mesh_objects)
        bounds = (mn, mx)

        template = cfg["template"]
        arm, bone_coords = create_armature(template, bounds)
        bpy.ops.object.select_all(action="DESELECT")
        for obj in mesh_objects:
            obj.select_set(True)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")

        weights = [normalize_weights(obj) for obj in mesh_objects]
        for obj in mesh_objects:
            if not any(mod.type == "ARMATURE" for mod in obj.modifiers):
                mod = obj.modifiers.new("WAS_Armature", "ARMATURE")
                mod.object = arm

        action_info = create_elbow_action(arm, scene)
        scene.frame_set(0)
        rest = [evaluated_coords(obj) for obj in mesh_objects]
        scene.frame_set(6)
        posed = [evaluated_coords(obj) for obj in mesh_objects]
        scene.frame_set(0)

        max_disp = 0.0
        right_disp = 0.0
        left_disp = 0.0
        for obj, rlist, plist in zip(mesh_objects, rest, posed):
            cx = (bounds[0].x + bounds[1].x) * 0.5
            hx = (bounds[1].x - bounds[0].x) * 0.5
            for rest_pos, pose_pos in zip(rlist, plist):
                delta = (pose_pos - rest_pos).length
                max_disp = max(max_disp, delta)
                if rest_pos.x < cx - 0.55 * hx:
                    right_disp = max(right_disp, delta)
                elif rest_pos.x > cx + 0.55 * hx:
                    left_disp = max(left_disp, delta)

        if right_disp <= 0.03:
            raise RuntimeError(f"绑定变形复验失败：右前臂位移过小 ({right_disp:.6f} m)")

        if source_blend:
            try:
                bpy.ops.file.pack_all()
            except Exception:
                pass
            bpy.ops.wm.save_as_mainfile(filepath=str(source_blend), check_existing=False)

        bpy.ops.export_scene.gltf(
            filepath=str(output_glb),
            export_format="GLB",
            export_skins=True,
            export_animations=True,
            export_texcoords=True,
            export_normals=True,
            export_materials="EXPORT",
        )

        report.update({
            "ok": True,
            "input_glb": str(input_glb),
            "output_glb": str(output_glb),
            "source_blend": str(source_blend) if source_blend else None,
            "template_id": template.get("id"),
            "template_version": template.get("version"),
            "bounds_before": {"min": [mn.x, mn.y, mn.z], "max": [mx.x, mx.y, mx.z], "height": mx.z - mn.z},
            "original_height": original_height,
            "original_min_z": original_min,
            "armature": {"object": arm.name, "bones": len(arm.data.bones), "bone_names": [b.name for b in arm.data.bones], "coordinates": bone_coords},
            "mesh_objects": len(mesh_objects),
            "weights": weights,
            "action": action_info,
            "deformation_check": {"max_displacement": max_disp, "right_side_displacement": right_disp, "left_side_displacement": left_disp},
            "source_sha256": cfg.get("source_sha256"),
        })
    except Exception as exc:
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-4000:]})
        print("WAS_BLENDER_BIND_ERROR", str(exc), flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BLENDER_BIND_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
