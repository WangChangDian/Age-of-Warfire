"""Blender 5.x background adapter: bind a static humanoid mesh to the WAS 18-bone template.

Invoked only through the local API job runner with an explicit JSON config file.
The original GLB is never opened for writing.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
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


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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


def weight_stats(obj: bpy.types.Object) -> tuple[int, int, float, int]:
    unweighted = 0
    mixed = 0
    max_err = 0.0
    max_influences = 0
    for v in obj.data.vertices:
        weights = [g.weight for g in v.groups if g.weight > 1e-8]
        max_influences = max(max_influences, len(weights))
        if not weights:
            unweighted += 1
        else:
            if len(weights) > 1:
                mixed += 1
            max_err = max(max_err, abs(sum(weights) - 1.0))
    return unweighted, mixed, max_err, max_influences


def normalize_weights(obj: bpy.types.Object, max_influences: int = 4) -> dict[str, float | int]:
    mesh = obj.data
    all_indices = list(range(len(mesh.vertices)))
    per_vertex: list[list[tuple[int, float]]] = []
    unweighted = 0
    for v in mesh.vertices:
        pairs = [
            (g.group, float(g.weight))
            for g in v.groups
            if math.isfinite(g.weight) and g.weight > 1e-8
        ]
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
    unweighted2, mixed, max_err, actual_max_influences = weight_stats(obj)
    if unweighted2:
        raise RuntimeError(f"自动权重归一化失败：存在 {unweighted2} 个未绑定顶点；原网格未被改动")
    if actual_max_influences > max_influences:
        raise RuntimeError(f"自动权重归一化失败：最大影响数 {actual_max_influences} 超过 Top-{max_influences}")
    return {
        "vertices": len(mesh.vertices),
        "unweighted": unweighted2,
        "mixed": mixed,
        "max_weight_error": max_err,
        "max_influences": actual_max_influences,
        "top4_normalized": bool(actual_max_influences <= max_influences and max_err <= 1e-4),
    }


def fit_a_pose_arms(
    arm: bpy.types.Object,
    template: dict,
    bounds: tuple[Vector, Vector],
    mesh_objects: list[bpy.types.Object],
    bone_coords: dict[str, dict[str, list[float]]],
) -> dict[str, object]:
    """Align arm chains to a lowered A-pose while retaining standard template lengths."""
    mn, mx = bounds
    height = mx.z - mn.z
    if height <= 1e-6:
        return {"applied": False, "sides": {}}
    cx = (mn.x + mx.x) * 0.5
    cy = (mn.y + mx.y) * 0.5
    points = [obj.matrix_world @ v.co for obj in mesh_objects for v in obj.data.vertices]
    specs = {str(spec["name"]): spec for spec in template.get("bones", [])}
    reference = height * 0.5
    planned: dict[str, dict[str, object]] = {}
    for side, suffix in ((1.0, "L"), (-1.0, "R")):
        shoulder_spec = specs.get(f"upper_arm.{suffix}")
        names = [f"upper_arm.{suffix}", f"forearm.{suffix}", f"hand.{suffix}"]
        if shoulder_spec is None or any(name not in specs for name in names):
            continue
        candidates = [
            point
            for point in points
            if 0.36 * height < point.z - mn.z < 0.90 * height
            and side * (point.x - cx) > 0.12 * height
        ]
        if len(candidates) < 12:
            continue
        max_dx = max(side * (point.x - cx) for point in candidates)
        band = [point for point in candidates if side * (point.x - cx) >= max_dx * 0.92]
        if len(band) < 3:
            continue
        endpoint_x = sum(point.x for point in band) / len(band)
        endpoint_z = sum(point.z for point in band) / len(band)
        endpoint_z_frac = (endpoint_z - mn.z) / height
        if endpoint_z_frac >= 0.69:
            continue
        shoulder_x = float(shoulder_spec["head"][0]) * reference
        shoulder_z = mn.z + float(shoulder_spec["head"][2]) * height
        shoulder = Vector((cx + shoulder_x, cy, shoulder_z))
        endpoint = Vector((endpoint_x, cy, endpoint_z))
        vector = endpoint - shoulder
        if vector.length < 1e-6:
            continue
        lengths = [
            abs(float(specs[name]["tail"][0]) - float(specs[name]["head"][0])) * reference
            for name in names
        ]
        canonical_length = sum(lengths)
        if canonical_length <= 1e-6:
            continue
        fit_scale = max(0.72, min(1.25, vector.length / canonical_length))
        direction = vector.normalized()
        planned[suffix] = {
            "side": side,
            "shoulder": shoulder,
            "direction": direction,
            "lengths": [length * fit_scale for length in lengths],
            "names": names,
            "endpoint": endpoint,
            "scale": fit_scale,
        }
    if not planned:
        return {"applied": False, "sides": {}}

    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for suffix, plan in planned.items():
            clavicle = arm.data.edit_bones.get(f"clavicle.{suffix}")
            shoulder = plan["shoulder"]
            if clavicle is not None:
                clavicle.tail = shoulder
                bone_coords[f"clavicle.{suffix}"]["tail"] = [
                    round(shoulder.x, 6), round(shoulder.y, 6), round(shoulder.z, 6)
                ]
            current = shoulder
            direction = plan["direction"]
            for name, length in zip(plan["names"], plan["lengths"]):
                edit_bone = arm.data.edit_bones.get(name)
                if edit_bone is None:
                    continue
                edit_bone.head = current
                current = current + direction * length
                edit_bone.tail = current
                bone_coords[name] = {
                    "head": [round(edit_bone.head.x, 6), round(edit_bone.head.y, 6), round(edit_bone.head.z, 6)],
                    "tail": [round(edit_bone.tail.x, 6), round(edit_bone.tail.y, 6), round(edit_bone.tail.z, 6)],
                }
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    sides = {
        suffix: {
            "shoulder": [round(plan["shoulder"].x, 6), round(plan["shoulder"].y, 6), round(plan["shoulder"].z, 6)],
            "detected_endpoint": [round(plan["endpoint"].x, 6), round(plan["endpoint"].y, 6), round(plan["endpoint"].z, 6)],
            "fit_scale": round(float(plan["scale"]), 6),
        }
        for suffix, plan in planned.items()
    }
    return {"applied": True, "sides": sides}


def clear_binding(mesh_objects: list[bpy.types.Object]) -> None:
    for obj in mesh_objects:
        world = obj.matrix_world.copy()
        if obj.parent is not None:
            obj.parent = None
            obj.matrix_world = world
        for modifier in list(obj.modifiers):
            if modifier.type == "ARMATURE":
                obj.modifiers.remove(modifier)
        for group in list(obj.vertex_groups):
            obj.vertex_groups.remove(group)


def build_weight_proxy(
    scene: bpy.types.Scene,
    mesh_objects: list[bpy.types.Object],
    height: float,
) -> bpy.types.Object:
    """Voxel-union disconnected shells so Blender bone heat has one watertight body."""
    for divisor in (100.0, 160.0, 64.0):
        duplicates: list[bpy.types.Object] = []
        for obj in mesh_objects:
            duplicate = obj.copy()
            duplicate.data = obj.data.copy()
            duplicate.name = "WAS_WeightProxyPart"
            duplicate.parent = None
            duplicate.matrix_world = obj.matrix_world.copy()
            for modifier in list(duplicate.modifiers):
                duplicate.modifiers.remove(modifier)
            if duplicate.data.shape_keys is not None:
                duplicate.shape_key_clear()
            duplicate.data.materials.clear()
            scene.collection.objects.link(duplicate)
            duplicates.append(duplicate)
        bpy.ops.object.select_all(action="DESELECT")
        for duplicate in duplicates:
            duplicate.select_set(True)
        bpy.context.view_layer.objects.active = duplicates[0]
        if len(duplicates) > 1:
            bpy.ops.object.join()
        proxy = bpy.context.view_layer.objects.active
        proxy.name = "WAS_WeightProxy"
        remesh = proxy.modifiers.new("WAS_WeightProxyVoxel", "REMESH")
        remesh.mode = "VOXEL"
        remesh.voxel_size = max(height / divisor, 1e-4)
        remesh.use_smooth_shade = True
        bpy.ops.object.modifier_apply(modifier=remesh.name)
        proxy.data.update()
        if len(proxy.data.vertices) >= 16 and len(proxy.data.polygons) >= 16:
            return proxy
        mesh_data = proxy.data
        bpy.data.objects.remove(proxy, do_unlink=True)
        if mesh_data.users == 0:
            bpy.data.meshes.remove(mesh_data)
    raise RuntimeError("自动权重失败：无法生成可用的体素代理网格")


def bind_mesh_weights(
    arm: bpy.types.Object,
    mesh_objects: list[bpy.types.Object],
    height: float,
) -> dict[str, object]:
    bpy.ops.object.select_all(action="DESELECT")
    for obj in mesh_objects:
        obj.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    direct_error = None
    direct_result = None
    try:
        direct_result = bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    except RuntimeError as exc:
        direct_error = str(exc)
    direct_unweighted = sum(weight_stats(obj)[0] for obj in mesh_objects)
    if direct_error is None and direct_result == {"FINISHED"} and direct_unweighted == 0:
        return {
            "method": "bone_heat",
            "direct_unweighted_vertices": 0,
            "proxy_vertices": 0,
            "direct_result": sorted(direct_result),
        }

    clear_binding(mesh_objects)
    proxy = build_weight_proxy(bpy.context.scene, mesh_objects, height)
    proxy_vertices = len(proxy.data.vertices)
    try:
        bpy.ops.object.select_all(action="DESELECT")
        proxy.select_set(True)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        proxy_result = bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        proxy_unweighted = weight_stats(proxy)[0]
        if proxy_result != {"FINISHED"} or proxy_unweighted:
            raise RuntimeError(f"体素代理自动权重失败：仍有 {proxy_unweighted} 个未绑定顶点")
        for obj in mesh_objects:
            for group in list(obj.vertex_groups):
                obj.vertex_groups.remove(group)
            for group in proxy.vertex_groups:
                obj.vertex_groups.new(name=group.name)
            transfer = obj.modifiers.new("WAS_WeightTransfer", "DATA_TRANSFER")
            transfer.object = proxy
            transfer.use_vert_data = True
            transfer.data_types_verts = {"VGROUP_WEIGHTS"}
            transfer.vert_mapping = "POLYINTERP_NEAREST"
            transfer.mix_mode = "REPLACE"
            transfer.mix_factor = 1.0
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            layout_result = bpy.ops.object.datalayout_transfer(modifier=transfer.name)
            if layout_result != {"FINISHED"}:
                raise RuntimeError(f"体素代理 Data Transfer 布局失败: {sorted(layout_result)}")
            transfer_result = bpy.ops.object.modifier_apply(modifier=transfer.name)
            if transfer_result != {"FINISHED"}:
                raise RuntimeError(f"体素代理 Data Transfer 应用失败: {sorted(transfer_result)}")
            world = obj.matrix_world.copy()
            obj.parent = arm
            obj.matrix_parent_inverse = arm.matrix_world.inverted()
            obj.matrix_world = world
            armature_modifier = obj.modifiers.new("WAS_Armature", "ARMATURE")
            armature_modifier.object = arm
    finally:
        proxy_data = proxy.data
        bpy.data.objects.remove(proxy, do_unlink=True)
        if proxy_data.users == 0:
            bpy.data.meshes.remove(proxy_data)
    return {
        "method": "voxel_proxy_heat",
        "direct_unweighted_vertices": direct_unweighted,
        "proxy_vertices": proxy_vertices,
        "direct_error": direct_error,
        "direct_result": sorted(direct_result) if direct_result is not None else [],
    }


def evaluated_coords(obj: bpy.types.Object) -> list[Vector]:
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    return [ev.matrix_world @ v.co for v in ev.data.vertices]


def sync_action_slot(animation_data: object, action: object) -> object | None:
    """Select the first action slot only when the running Blender exposes slots."""
    slots = getattr(action, "slots", ()) or ()
    if hasattr(animation_data, "action_slot") and getattr(animation_data, "action_slot", None) is None and slots:
        animation_data.action_slot = slots[0]  # type: ignore[attr-defined]
        return slots[0]
    return None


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
    # Blender 4.4+ exposes slotted Actions; 4.3 Actions do not have a slots property.
    sync_action_slot(arm.animation_data, action)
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
    partial_output: Path | None = None
    partial_blend: Path | None = None
    try:
        input_glb = Path(cfg["input_glb"]).resolve()
        output_glb = Path(cfg["output_glb"]).resolve()
        source_blend = Path(cfg["source_blend"]).resolve() if cfg.get("source_blend") else None
        if not input_glb.is_file():
            raise RuntimeError(f"输入 GLB 不存在: {input_glb}")
        if output_glb == input_glb or (source_blend is not None and source_blend in {input_glb, output_glb}):
            raise RuntimeError("输出 GLB 与 editable.blend 不得覆盖输入 GLB 或彼此相同")
        input_sha_before = file_sha256(input_glb)
        expected_source_sha = str(cfg.get("source_sha256") or "").strip().lower()
        if expected_source_sha and expected_source_sha != input_sha_before:
            raise RuntimeError("输入 GLB SHA-256 与任务记录不一致")
        report["input_sha256_before"] = input_sha_before

        output_glb.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        if source_blend:
            source_blend.parent.mkdir(parents=True, exist_ok=True)
        partial_output = output_glb.with_name(f".{output_glb.stem}.partial-{os.getpid()}.glb")
        if source_blend:
            partial_blend = source_blend.with_name(f".{source_blend.stem}.partial-{os.getpid()}.blend")
        for partial in (partial_output, partial_blend):
            if partial is not None and partial.exists():
                partial.unlink()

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
        pose_fit = fit_a_pose_arms(arm, template, bounds, mesh_objects, bone_coords)
        weight_binding = bind_mesh_weights(arm, mesh_objects, mx.z - mn.z)

        weights = [normalize_weights(obj) for obj in mesh_objects]
        for obj in mesh_objects:
            armature_modifiers = [mod for mod in obj.modifiers if mod.type == "ARMATURE"]
            if not armature_modifiers:
                mod = obj.modifiers.new("WAS_Armature", "ARMATURE")
                mod.object = arm
            else:
                for mod in armature_modifiers:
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
            assert partial_blend is not None
            bpy.ops.wm.save_as_mainfile(filepath=str(partial_blend), check_existing=False)

        assert partial_output is not None
        bpy.ops.export_scene.gltf(
            filepath=str(partial_output),
            export_format="GLB",
            export_skins=True,
            export_animations=True,
            export_texcoords=True,
            export_normals=True,
            export_materials="EXPORT",
        )
        input_sha_after = file_sha256(input_glb)
        report["input_sha256_after"] = input_sha_after
        if input_sha_after != input_sha_before:
            raise RuntimeError("输入 GLB 在绑定过程中被修改")
        if source_blend and partial_blend is not None:
            os.replace(partial_blend, source_blend)
            partial_blend = None
        os.replace(partial_output, output_glb)
        partial_output = None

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
            "pose_alignment": pose_fit,
            "weight_binding": weight_binding,
            "mesh_objects": len(mesh_objects),
            "weights": weights,
            "action": action_info,
            "deformation_check": {"max_displacement": max_disp, "right_side_displacement": right_disp, "left_side_displacement": left_disp},
            "source_sha256": cfg.get("source_sha256"),
        })
    except Exception as exc:
        for partial in (partial_output, partial_blend):
            if partial is not None and partial.exists():
                try:
                    partial.unlink()
                except OSError:
                    pass
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-4000:]})
        print("WAS_BLENDER_BIND_ERROR", str(exc), flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BLENDER_BIND_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
