"""Blender background adapter for local brush-based skin weight edits.

Coordinates in brush strokes use glTF Y-up world space (matching the Three.js
viewer). The adapter converts them to Blender Z-up, applies bounded falloff
strokes, normalizes every vertex to at most four valid bone influences, and
writes a new GLB without touching the source file.
"""
from __future__ import annotations

import json
import math
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True

import bpy
from mathutils import Euler, Vector


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python edit_weights.py -- --config <json>")
    return Path(args[1]).resolve()


def choose_armature() -> bpy.types.Object:
    arms = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    if not arms:
        raise RuntimeError("输入 GLB 没有骨架，不能编辑权重")
    return max(arms, key=lambda obj: len(obj.data.bones))


def gltf_to_blender(point: list) -> Vector:
    if not isinstance(point, list) or len(point) != 3:
        raise ValueError("笔刷中心必须为 3 分量坐标")
    values = [float(v) for v in point]
    if any(not math.isfinite(v) for v in values):
        raise ValueError("笔刷中心包含非法数值")
    # Blender's glTF importer maps glTF (X, Y up, Z) to Blender (X, -Z, Y).
    return Vector((values[0], -values[2], values[1]))


def find_meshes(scene: bpy.types.Scene, arm: bpy.types.Object, requested: str | None) -> list[bpy.types.Object]:
    meshes = [
        obj for obj in scene.objects
        if obj.type == "MESH" and any(mod.type == "ARMATURE" and mod.object == arm for mod in obj.modifiers)
    ]
    if not meshes:
        raise RuntimeError("输入 GLB 没有绑定到骨架的网格")
    if requested:
        base = requested.split(".")[0]
        exact = [obj for obj in meshes if obj.name == requested]
        if exact:
            return exact
        fuzzy = [obj for obj in meshes if obj.name.split(".")[0] == base]
        if fuzzy:
            return fuzzy
    return meshes


def vertex_weights(obj: bpy.types.Object, bone_group: bpy.types.VertexGroup | None) -> list[float]:
    if bone_group is None:
        return [0.0] * len(obj.data.vertices)
    index = bone_group.index
    return [
        next((float(group.weight) for group in vert.groups if group.group == index), 0.0)
        for vert in obj.data.vertices
    ]


def stroke_falloff(distance: float, radius: float) -> float:
    if distance >= radius:
        return 0.0
    t = max(0.0, min(1.0, 1.0 - distance / radius))
    return t * t * (3.0 - 2.0 * t)


def neighbor_map(obj: bpy.types.Object) -> list[list[int]]:
    neighbors: list[list[int]] = [[] for _ in obj.data.vertices]
    for edge in obj.data.edges:
        a, b = int(edge.vertices[0]), int(edge.vertices[1])
        neighbors[a].append(b)
        neighbors[b].append(a)
    return neighbors


def apply_stroke(
    mesh_objects: list[bpy.types.Object],
    arm: bpy.types.Object,
    stroke: dict,
    stroke_index: int,
) -> dict:
    bone_name = str(stroke.get("bone") or "")
    if bone_name not in arm.data.bones:
        raise RuntimeError(f"第 {stroke_index + 1} 笔目标骨骼不存在: {bone_name}")
    center_blender = gltf_to_blender(stroke.get("center"))
    radius = float(stroke.get("radius") or 0.0)
    strength = float(stroke.get("strength") or 0.0)
    mode = str(stroke.get("mode") or "add").lower()
    if not math.isfinite(radius) or radius <= 0.0 or radius > 10.0:
        raise RuntimeError(f"第 {stroke_index + 1} 笔半径必须在 0–10 m 之间")
    if not math.isfinite(strength) or strength < 0.01 or strength > 1.0:
        raise RuntimeError(f"第 {stroke_index + 1} 笔强度必须在 0.01–1.0 之间")
    if mode not in {"add", "subtract", "smooth"}:
        raise RuntimeError(f"第 {stroke_index + 1} 笔模式非法: {mode}")
    targets = find_meshes(bpy.context.scene, arm, stroke.get("mesh"))
    hits = 0
    changed = 0
    per_mesh: list[dict] = []
    for obj in targets:
        group = obj.vertex_groups.get(bone_name)
        if group is None:
            if mode == "add":
                group = obj.vertex_groups.new(name=bone_name)
            else:
                per_mesh.append({"mesh": obj.name, "hits": 0, "changed": 0, "reason": "missing_group"})
                continue
        old_weights = vertex_weights(obj, group)
        neighbors = neighbor_map(obj) if mode == "smooth" else None
        mesh_hits = 0
        mesh_changed = 0
        for vert in obj.data.vertices:
            world = obj.matrix_world @ vert.co
            dist = (world - center_blender).length
            if dist >= radius:
                continue
            mesh_hits += 1
            falloff = stroke_falloff(dist, radius)
            delta = max(0.0, min(1.0, strength * falloff))
            old = float(old_weights[int(vert.index)])
            if mode == "add":
                new = old + (1.0 - old) * delta
            elif mode == "subtract":
                new = old * (1.0 - delta)
            else:
                neigh = neighbors[int(vert.index)] if neighbors else []
                average = sum(float(old_weights[n]) for n in neigh) / len(neigh) if neigh else old
                new = old * (1.0 - delta) + average * delta
            new = max(0.0, min(1.0, new))
            if abs(new - old) <= 1e-5:
                continue
            if new <= 1e-6:
                group.remove([int(vert.index)])
            else:
                group.add([int(vert.index)], float(new), "REPLACE")
            mesh_changed += 1
        hits += mesh_hits
        changed += mesh_changed
        per_mesh.append({"mesh": obj.name, "hits": mesh_hits, "changed": mesh_changed})
    return {
        "stroke": stroke_index + 1,
        "bone": bone_name,
        "mode": mode,
        "radius": radius,
        "strength": strength,
        "hits": hits,
        "changed_vertices": changed,
        "meshes": per_mesh,
    }


def normalize_and_validate(mesh_objects: list[bpy.types.Object], arm: bpy.types.Object) -> dict:
    bone_names = {bone.name for bone in arm.data.bones}
    unweighted = 0
    max_influences = 0
    max_error = 0.0
    total_vertices = 0
    invalid_groups = 0
    for obj in mesh_objects:
        groups = {group.index: group for group in obj.vertex_groups}
        bone_group_indices = {idx for idx, group in groups.items() if group.name in bone_names}
        invalid_groups += sum(1 for group in groups.values() if group.name not in bone_names)
        for vert in obj.data.vertices:
            total_vertices += 1
            pairs = [
                (int(entry.group), float(entry.weight))
                for entry in vert.groups
                if int(entry.group) in bone_group_indices and float(entry.weight) > 1e-8
            ]
            if not pairs:
                unweighted += 1
                continue
            pairs.sort(key=lambda pair: pair[1], reverse=True)
            kept = pairs[:4]
            total = sum(weight for _, weight in kept)
            if total <= 1e-10:
                unweighted += 1
                continue
            normalized = [(idx, weight / total) for idx, weight in kept]
            max_influences = max(max_influences, len(normalized))
            # Rewrite only when normalization or truncation changes anything.
            if len(pairs) > 4 or abs(total - 1.0) > 1e-7:
                for idx in bone_group_indices:
                    groups[idx].remove([int(vert.index)])
                for idx, weight in normalized:
                    groups[idx].add([int(vert.index)], float(weight), "REPLACE")
            max_error = max(max_error, abs(sum(weight for _, weight in normalized) - 1.0))
    return {
        "vertices": total_vertices,
        "unweighted_vertices": unweighted,
        "max_influences": max_influences,
        "max_weight_error": max_error,
        "invalid_groups": invalid_groups,
    }


def reset_pose(arm: bpy.types.Object) -> None:
    for bone in arm.pose.bones:
        bone.rotation_mode = bone.rotation_mode
        bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        bone.rotation_euler = (0.0, 0.0, 0.0)
        bone.location = (0.0, 0.0, 0.0)
        bone.scale = (1.0, 1.0, 1.0)


def restore_action(arm: bpy.types.Object, action: bpy.types.Action | None, slot: object = None) -> None:
    if action is None:
        return
    if arm.animation_data is None:
        arm.animation_data_create()
    arm.animation_data.action = action
    if hasattr(arm.animation_data, "action_slot"):
        slots = list(getattr(action, "slots", ()) or ())
        chosen = slot if slot in slots else (slots[0] if slots else None)
        if chosen is not None:
            arm.animation_data.action_slot = chosen


def deformation_check(
    mesh_objects: list[bpy.types.Object],
    arm: bpy.types.Object,
    bone_name: str,
    *,
    restore_original_action: bool = True,
) -> dict:
    pose_bone = arm.pose.bones.get(bone_name)
    if pose_bone is None:
        raise RuntimeError(f"测试骨骼不存在: {bone_name}")
    saved_mode = pose_bone.rotation_mode
    anim = arm.animation_data
    saved_action = anim.action if anim is not None else None
    saved_slot = getattr(anim, "action_slot", None) if anim is not None else None
    if anim is not None:
        anim.action = None
    reset_pose(arm)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()

    def evaluated(objs: list[bpy.types.Object]) -> list[list[Vector]]:
        result: list[list[Vector]] = []
        for obj in objs:
            ev = obj.evaluated_get(depsgraph)
            result.append([ev.matrix_world @ vertex.co for vertex in ev.data.vertices])
        return result

    rest = evaluated(mesh_objects)
    pose_bone.rotation_mode = "XYZ"
    pose_bone.rotation_euler = Euler((math.radians(25.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()
    posed = evaluated(mesh_objects)
    max_disp = 0.0
    nonfinite = 0
    for rest_mesh, posed_mesh in zip(rest, posed):
        for rest_point, posed_point in zip(rest_mesh, posed_mesh):
            if not all(math.isfinite(float(v)) for v in posed_point):
                nonfinite += 1
                continue
            max_disp = max(max_disp, float((posed_point - rest_point).length))
    pose_bone.rotation_euler = (0.0, 0.0, 0.0)
    pose_bone.rotation_mode = saved_mode
    reset_pose(arm)
    if restore_original_action:
        restore_action(arm, saved_action, saved_slot)
    bpy.context.view_layer.update()
    all_points = [point for mesh in rest for point in mesh]
    if not all_points:
        raise RuntimeError("变形检查没有可评估顶点")
    min_v = Vector((min(p.x for p in all_points), min(p.y for p in all_points), min(p.z for p in all_points)))
    max_v = Vector((max(p.x for p in all_points), max(p.y for p in all_points), max(p.z for p in all_points)))
    diagonal = (max_v - min_v).length
    if nonfinite > 0:
        raise RuntimeError(f"权重修正后出现 {nonfinite} 个非有限变形顶点")
    if max_disp > max(0.5, diagonal * 1.5):
        raise RuntimeError(f"权重修正后异常骨骼变形：最大位移 {max_disp:.4f} m")
    return {
        "test_bone": bone_name,
        "test_rotation_deg": 25.0,
        "max_displacement": round(max_disp, 6),
        "nonfinite_vertices": nonfinite,
        "model_diagonal": round(diagonal, 6),
        "passed": max_disp >= 0.0001,
    }


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict = {
        "ok": False,
        "tool": "blender_edit_weights",
        "blender_version": bpy.app.version_string,
    }
    try:
        input_glb = Path(cfg["input_glb"]).resolve()
        output_glb = Path(cfg["output_glb"]).resolve()
        output_glb.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        source_blend = Path(cfg["source_blend"]).resolve() if cfg.get("source_blend") else None
        raw_strokes = cfg.get("strokes") or []
        if not isinstance(raw_strokes, list) or not raw_strokes:
            raise RuntimeError("权重修正任务至少需要一笔笔刷记录")
        if len(raw_strokes) > 500:
            raise RuntimeError("单次权重修正最多 500 笔，请先撤销或拆分批次")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(input_glb))
        scene = bpy.context.scene
        arm = choose_armature()
        skinned = find_meshes(scene, arm, None)
        original_action = arm.animation_data.action if arm.animation_data else None
        original_slot = getattr(arm.animation_data, "action_slot", None) if arm.animation_data else None
        if arm.animation_data:
            arm.animation_data.action = None
        # Preserve each bone's imported rotation mode.  Editing is evaluated at
        # the rest pose, but export must retain quaternion/slot action channels.
        reset_pose(arm)
        bpy.context.view_layer.update()

        stroke_results: list[dict] = []
        total_changed = 0
        for index, stroke in enumerate(raw_strokes):
            if not isinstance(stroke, dict):
                raise RuntimeError(f"第 {index + 1} 笔格式非法")
            result = apply_stroke(skinned, arm, stroke, index)
            stroke_results.append(result)
            total_changed += int(result["changed_vertices"])
        if total_changed <= 0:
            raise RuntimeError("笔刷未命中可修改的蒙皮顶点，权重未改变")

        validation = normalize_and_validate(skinned, arm)
        if validation["unweighted_vertices"] > 0:
            raise RuntimeError(
                f"权重修正产生 {validation['unweighted_vertices']} 个未绑定顶点；请撤销该笔或改用增加模式"
            )
        if validation["max_influences"] > 4:
            raise RuntimeError(f"权重修正后最大影响数超过 4：{validation['max_influences']}")
        if validation["max_weight_error"] > 1e-5:
            raise RuntimeError(f"权重归一化误差超限：{validation['max_weight_error']}")
        target_bone = str(raw_strokes[-1].get("bone") or "")
        deformation = deformation_check(skinned, arm, target_bone, restore_original_action=False)
        if not deformation["passed"]:
            raise RuntimeError("权重修正后测试骨骼未驱动任何变形，目标骨权重可能未命中")
        restore_action(arm, original_action, original_slot)
        bpy.context.scene.frame_set(0)
        bpy.context.view_layer.update()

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
            export_animation_mode="ACTIONS",
            export_nla_strips=True,
            export_texcoords=True,
            export_normals=True,
            export_materials="EXPORT",
            export_extras=True,
        )
        report.update({
            "ok": True,
            "input_glb": str(input_glb),
            "output_glb": str(output_glb),
            "source_blend": str(source_blend) if source_blend else None,
            "strokes": stroke_results,
            "changed_vertices": total_changed,
            "weight_validation": validation,
            "deformation_check": deformation,
            "coordinate_system": "gltf_yup_to_blender_zup",
        })
    except Exception as exc:  # noqa: BLE001
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-4000:]})
        print("WAS_BLENDER_WEIGHT_ERROR", str(exc), flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BLENDER_WEIGHT_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
