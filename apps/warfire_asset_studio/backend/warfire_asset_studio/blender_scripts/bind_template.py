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

sys.dont_write_bytecode = True

import bpy
from mathutils import Vector

SCRIPT_DIR = str(Path(__file__).resolve().parent)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
BACKEND_DIR = str(Path(__file__).resolve().parents[2])
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from rig_fit import (  # noqa: E402
    FIT_RULE_VERSION as ANATOMICAL_FIT_RULE_VERSION,
    evaluate_anatomical_fit,
    fit_humanoid_anatomy,
)
from warfire_asset_studio.rest_contract import (  # noqa: E402
    REST_SCHEMA_VERSION,
    build_rest_record,
    record_sha256,
)
from warfire_asset_studio.rig_calibration import (  # noqa: E402
    assess_prebind_calibration,
    fit_with_markers,
    markers_from_fit,
    normalize_markers,
)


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


def local_point_to_gltf(point: Vector) -> list[float]:
    return [round(float(point.x), 6), round(float(point.z), 6), round(float(-point.y), 6)]


def local_axes_to_gltf(bone: bpy.types.Bone) -> list[list[float]]:
    matrix = bone.matrix_local.to_3x3()
    result: list[list[float]] = []
    for column in range(3):
        vector = matrix.col[column]
        result.append([round(float(vector.x), 8), round(float(vector.z), 8), round(float(-vector.y), 8)])
    return result


def authored_rest_record(arm: bpy.types.Object, template: dict, source_sha256: str | None) -> dict:
    topology = template.get("joint_topology") if isinstance(template.get("joint_topology"), dict) else {}
    connections = topology.get("connections") if isinstance(topology.get("connections"), dict) else {}
    rows: list[dict[str, object]] = []
    for bone in sorted(arm.data.bones, key=lambda item: item.name):
        row: dict[str, object] = {
            "name": bone.name,
            "parent": bone.parent.name if bone.parent else None,
            "head": local_point_to_gltf(bone.head_local),
            "tail": local_point_to_gltf(bone.tail_local),
            "axes": local_axes_to_gltf(bone),
            "tail_source": "authored",
        }
        hint = connections.get(bone.name)
        if isinstance(hint, dict):
            row["connection_hint"] = hint
        rows.append(row)
    return build_rest_record(
        rows,
        armature_name=arm.name,
        template_id=template.get("id"),
        template_version=template.get("version"),
        provenance="bind_template",
        source_artifact_sha256=source_sha256,
        estimated=False,
    )


def armature_coordinates(arm: bpy.types.Object) -> dict[str, dict[str, list[float]]]:
    return {
        bone.name: {
            "head": [round(float(bone.head_local.x), 6), round(float(bone.head_local.y), 6), round(float(bone.head_local.z), 6)],
            "tail": [round(float(bone.tail_local.x), 6), round(float(bone.tail_local.y), 6), round(float(bone.tail_local.z), 6)],
        }
        for bone in arm.data.bones
    }


def public_rest_pose(arm: bpy.types.Object, record: dict) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    for name, item in record["bones"].items():
        head_local = armature_point_from_gltf(record["joints"][item["head_joint"]])
        tail_local = armature_point_from_gltf(record["joints"][item["tail_joint"]])
        head_world = arm.matrix_world @ head_local
        tail_world = arm.matrix_world @ tail_local
        result[name] = {
            "head": [round(float(head_world.x), 6), round(float(head_world.z), 6), round(float(-head_world.y), 6)],
            "tail": [round(float(tail_world.x), 6), round(float(tail_world.z), 6), round(float(-tail_world.y), 6)],
            "parent": item.get("parent"),
            "head_joint": item.get("head_joint"),
            "tail_joint": item.get("tail_joint"),
            "parent_connection": item.get("parent_connection"),
            "tail_source": item.get("tail_source"),
        }
    return result


def armature_point_from_gltf(point: list[float]) -> Vector:
    return Vector((float(point[0]), -float(point[2]), float(point[1])))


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


def weight_group_mass(objects: list[bpy.types.Object]) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for obj in objects:
        names = {group.index: group.name for group in obj.vertex_groups}
        for vertex in obj.data.vertices:
            for item in vertex.groups:
                if item.weight > 1e-8:
                    totals[names.get(item.group, str(item.group))] += float(item.weight)
    return {name: round(value, 4) for name, value in sorted(totals.items())}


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
    """Fit actual shoulder/elbow/wrist/tip and hip/knee/ankle/toe landmarks.

    Fixed template lengths are intentionally not used for limb bones. Each
    segment is measured between independently fitted joints; arm and leg
    chains may bend at the elbow/knee.
    """
    points = [obj.matrix_world @ v.co for obj in mesh_objects for v in obj.data.vertices]
    anatomy = fit_humanoid_anatomy(points, bounds, template)
    anatomy["applied"] = False
    if anatomy.get("status") == "needs_manual_rig_review" or not anatomy.get("world_bones"):
        return anatomy

    planned = anatomy["world_bones"]
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for suffix in ("L", "R"):
            clavicle = arm.data.edit_bones.get(f"clavicle.{suffix}")
            if clavicle is not None:
                shoulder = Vector(planned[f"clavicle.{suffix}"]["tail"])
                clavicle.tail = shoulder
                bone_coords[f"clavicle.{suffix}"]["tail"] = [round(v, 6) for v in shoulder]
            for name in (f"upper_arm.{suffix}", f"forearm.{suffix}", f"hand.{suffix}", f"thigh.{suffix}", f"shin.{suffix}", f"foot.{suffix}"):
                spec = planned[name]
                edit_bone = arm.data.edit_bones.get(name)
                if edit_bone is None:
                    raise RuntimeError(f"模板缺少待拟合骨骼: {name}")
                edit_bone.head = Vector(spec["head"])
                edit_bone.tail = Vector(spec["tail"])
                edit_bone.use_connect = False
                bone_coords[name] = {
                    "head": [round(float(v), 6) for v in spec["head"]],
                    "tail": [round(float(v), 6) for v in spec["tail"]],
                }
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    anatomy["applied"] = True
    anatomy["sides"] = {
        suffix: {
            "shoulder": anatomy["arms"][suffix]["world"]["shoulder"],
            "elbow": anatomy["arms"][suffix]["world"]["elbow"],
            "wrist": anatomy["arms"][suffix]["world"]["wrist"],
            "finger_tip": anatomy["arms"][suffix]["world"]["tip"],
            "hip": anatomy["legs"][suffix]["world"]["hip"],
            "knee": anatomy["legs"][suffix]["world"]["knee"],
            "ankle": anatomy["legs"][suffix]["world"]["ankle"],
            "toe": anatomy["legs"][suffix]["world"]["toe"],
        }
        for suffix in ("L", "R")
    }
    return anatomy


def apply_calibration_markers(
    arm: bpy.types.Object,
    markers: dict[str, dict[str, list[float]]],
    bone_coords: dict[str, dict[str, list[float]]],
) -> None:
    """Apply user-confirmed pre-bind joint markers to the armature edit bones."""
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for suffix in ("L", "R"):
            side = markers.get(suffix) if isinstance(markers.get(suffix), dict) else {}

            def point(name: str) -> Vector:
                value = side.get(name)
                if not isinstance(value, (list, tuple)) or len(value) != 3:
                    raise RuntimeError(f"绑架校准缺少关节标记: {name}.{suffix}")
                return Vector((float(value[0]), float(value[1]), float(value[2])))

            shoulder, elbow, wrist, tip = point("shoulder"), point("elbow"), point("wrist"), point("finger_tip")
            hip, knee, ankle, toe = point("hip"), point("knee"), point("ankle"), point("toe")
            planned = {
                f"clavicle.{suffix}": {"head": None, "tail": [shoulder.x, shoulder.y, shoulder.z]},
                f"upper_arm.{suffix}": {"head": [shoulder.x, shoulder.y, shoulder.z], "tail": [elbow.x, elbow.y, elbow.z]},
                f"forearm.{suffix}": {"head": [elbow.x, elbow.y, elbow.z], "tail": [wrist.x, wrist.y, wrist.z]},
                f"hand.{suffix}": {"head": [wrist.x, wrist.y, wrist.z], "tail": [tip.x, tip.y, tip.z]},
                f"thigh.{suffix}": {"head": [hip.x, hip.y, hip.z], "tail": [knee.x, knee.y, knee.z]},
                f"shin.{suffix}": {"head": [knee.x, knee.y, knee.z], "tail": [ankle.x, ankle.y, ankle.z]},
                f"foot.{suffix}": {"head": [ankle.x, ankle.y, ankle.z], "tail": [toe.x, toe.y, toe.z]},
            }
            clavicle = arm.data.edit_bones.get(f"clavicle.{suffix}")
            if clavicle is not None:
                clavicle.tail = shoulder
                bone_coords.setdefault(f"clavicle.{suffix}", {})["tail"] = [round(v, 6) for v in [shoulder.x, shoulder.y, shoulder.z]]
            for name, spec in planned.items():
                if name.startswith("clavicle."):
                    continue
                edit_bone = arm.data.edit_bones.get(name)
                if edit_bone is None:
                    raise RuntimeError(f"模板缺少待校准骨骼: {name}")
                edit_bone.head = Vector(spec["head"])
                edit_bone.tail = Vector(spec["tail"])
                edit_bone.use_connect = False
                bone_coords[name] = {
                    "head": [round(float(v), 6) for v in spec["head"]],
                    "tail": [round(float(v), 6) for v in spec["tail"]],
                }
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def build_rest_bvh(mesh_objects: list[bpy.types.Object]) -> BVHTree:
    from mathutils.bvhtree import BVHTree

    vertices: list[Vector] = []
    polygons: list[tuple[int, ...]] = []
    for obj in mesh_objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        polygons.extend(tuple(offset + int(index) for index in poly.vertices) for poly in obj.data.polygons)
    if not vertices or not polygons:
        raise RuntimeError("无法为解剖贴合度检查建立网格 BVH")
    return BVHTree.FromPolygons(vertices, polygons, all_triangles=False)


def mesh_inside_parity(bvh: BVHTree, point: Vector, height: float) -> bool:
    direction = Vector((0.9731, 0.2107, 0.0937)).normalized()
    origin = point.copy()
    hits = 0
    epsilon = max(height * 1e-5, 1e-6)
    for _ in range(128):
        location, _normal, _index, _distance = bvh.ray_cast(origin, direction)
        if location is None:
            break
        hits += 1
        origin = location + direction * epsilon
    return hits % 2 == 1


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
    divisors: tuple[float, ...] = (100.0, 160.0, 64.0),
) -> bpy.types.Object:
    """Voxel-union disconnected shells so Blender bone heat has one watertight body."""
    for divisor in divisors:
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

    last_unweighted = 0
    last_error: str | None = None
    for divisor in (100.0, 80.0, 64.0, 50.0, 40.0):
        clear_binding(mesh_objects)
        try:
            proxy = build_weight_proxy(bpy.context.scene, mesh_objects, height, divisors=(divisor,))
        except RuntimeError as exc:
            last_error = str(exc)
            continue
        proxy_vertices = len(proxy.data.vertices)
        try:
            bpy.ops.object.select_all(action="DESELECT")
            proxy.select_set(True)
            arm.select_set(True)
            bpy.context.view_layer.objects.active = arm
            proxy_result = bpy.ops.object.parent_set(type="ARMATURE_AUTO")
            proxy_unweighted = weight_stats(proxy)[0]
            last_unweighted = proxy_unweighted
            last_error = None
            if proxy_result != {"FINISHED"} or proxy_unweighted:
                continue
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
            return {
                "method": "voxel_proxy_heat",
                "direct_unweighted_vertices": direct_unweighted,
                "proxy_vertices": proxy_vertices,
                "proxy_voxel_divisor": divisor,
                "direct_error": direct_error,
                "direct_result": sorted(direct_result) if direct_result is not None else [],
            }
        finally:
            proxy_data = proxy.data
            bpy.data.objects.remove(proxy, do_unlink=True)
            if proxy_data.users == 0:
                bpy.data.meshes.remove(proxy_data)
    if last_error:
        raise RuntimeError(last_error)
    raise RuntimeError(f"体素代理自动权重失败：仍有 {last_unweighted} 个未绑定顶点")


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
        height = float(mx.z - mn.z)
        pose_fit = fit_a_pose_arms(arm, template, bounds, mesh_objects, bone_coords)
        auto_markers = markers_from_fit(pose_fit)
        calibration_markers_raw, calibration_marker_errors = normalize_markers(cfg.get("calibration_markers") or {})
        calibration_markers_complete = (
            not calibration_marker_errors
            and cfg.get("calibration_markers") is not None
            and all(
                isinstance((calibration_markers_raw.get(side) or {}).get(joint), (list, tuple))
                for side in ("L", "R") for joint in ("shoulder", "elbow", "wrist", "finger_tip", "hip", "knee", "ankle", "toe")
            )
        )
        rest_bvh = build_rest_bvh(mesh_objects)
        auto_anatomical_fit: dict[str, object] = {}
        if pose_fit.get("status") == "measured" and pose_fit.get("world_bones"):
            auto_anatomical_fit = evaluate_anatomical_fit(
                pose_fit,
                height,
                inside_point=lambda p: mesh_inside_parity(rest_bvh, Vector(p), height),
                nearest_distance=lambda p: float(rest_bvh.find_nearest(Vector(p))[3]),
            )
        probe = {
            "height": height,
            "fit_status": pose_fit.get("status"),
            "fit_errors": list(pose_fit.get("errors") or []),
            "confidence": auto_anatomical_fit.get("confidence") if auto_anatomical_fit else pose_fit.get("confidence"),
            "anatomical_errors": list(auto_anatomical_fit.get("errors") or []),
            "max_terminal_outside_m": auto_anatomical_fit.get("max_terminal_outside_m"),
            "min_segment_inside_ratio": auto_anatomical_fit.get("min_segment_inside_ratio"),
            "max_joint_centerline_deviation_m": auto_anatomical_fit.get("max_joint_centerline_deviation_m"),
            "max_symmetry_length_error": auto_anatomical_fit.get("max_symmetry_length_error"),
            "max_mirror_position_error_m": auto_anatomical_fit.get("max_mirror_position_error_m"),
            "bounds": {"min": [float(mn.x), float(mn.y), float(mn.z)], "max": [float(mx.x), float(mx.y), float(mx.z)], "height": height},
            "mesh_stats": {"mesh_count": len(mesh_objects), "vertex_count": sum(len(o.data.vertices) for o in mesh_objects)},
        }
        configured_views = cfg["views_reviewed"] if "views_reviewed" in cfg else ["front", "side"]
        if pose_fit.get("status") == "needs_manual_rig_review" and not calibration_markers_complete:
            prebind = assess_prebind_calibration(
                auto_markers, cfg.get("calibration_markers") or {}, probe,
                options={"template_id": template.get("id"), "auto_ground": auto_ground, "target_height": target_height},
                views_reviewed=configured_views,
                user_confirmed=bool(cfg.get("pre_bind_confirmed")),
            )
            report["pre_bind_calibration"] = prebind
            report["anatomical_fit"] = {
                **pose_fit,
                "rule_version": ANATOMICAL_FIT_RULE_VERSION,
                "thresholds": pose_fit.get("thresholds", {}),
            }
            report["error_code"] = "needs_manual_rig_review"
            reason = ", ".join(str(item) for item in (pose_fit.get("errors") or [])) or "landmark profiles unavailable"
            raise RuntimeError(f"needs_manual_rig_review: 自动骨骼拟合置信度不足或肢体不完整 ({reason})")
        effective_markers = calibration_markers_raw if calibration_markers_complete else auto_markers
        if calibration_markers_complete:
            apply_calibration_markers(arm, effective_markers, bone_coords)
            pose_fit = fit_with_markers(pose_fit if pose_fit.get("status") == "measured" else None, effective_markers, height)
        pre_bind_calibration = assess_prebind_calibration(
            auto_markers,
            effective_markers,
            probe,
            options={"template_id": template.get("id"), "auto_ground": auto_ground, "target_height": target_height},
            views_reviewed=configured_views,
            user_confirmed=bool(cfg.get("pre_bind_confirmed")),
        )
        diagnostic_mode = bool(cfg.get("diagnostic_mode", False))
        if diagnostic_mode:
            pre_bind_calibration["diagnostic_mode"] = True
        report["pre_bind_calibration"] = pre_bind_calibration
        report["calibration_markers_applied"] = bool(calibration_markers_complete)
        # Diagnostic mode is an internal, non-publishing server probe used by
        # binding_diagnosis to prove that a model can be skinned. It keeps
        # user_confirmed/auto_accepted false and is never a formal rig path.
        if not diagnostic_mode and not pre_bind_calibration.get("can_bind"):
            first = ((pre_bind_calibration.get("blockers") or pre_bind_calibration.get("reviews") or [{}])[0])
            report["error_code"] = "needs_prebind_confirmation"
            raise RuntimeError(
                "needs_prebind_confirmation: "
                + (str(first.get("message")) if first.get("message") else "绑前关节标记需核对并由用户显式确认")
            )
        anatomical_fit = evaluate_anatomical_fit(
            pose_fit,
            height,
            inside_point=lambda p: mesh_inside_parity(rest_bvh, Vector(p), height),
            nearest_distance=lambda p: float(rest_bvh.find_nearest(Vector(p))[3]),
        )
        if pre_bind_calibration.get("user_confirmed"):
            override_prefixes = (
                "anatomical_fit_confidence_too_low",
                "joint_centerline_deviation_too_large",
            )
            kept_errors = [
                item for item in (anatomical_fit.get("errors") or [])
                if not str(item).startswith(override_prefixes)
            ]
            overridden = [
                item for item in (anatomical_fit.get("errors") or [])
                if str(item).startswith(override_prefixes)
            ]
            if overridden:
                anatomical_fit["manual_confirmation_override"] = True
                anatomical_fit["override_errors"] = overridden
            anatomical_fit["errors"] = kept_errors
            anatomical_fit["status"] = "passed" if not kept_errors else "needs_manual_rig_review"
        report["anatomical_fit"] = anatomical_fit
        if anatomical_fit.get("status") != "passed":
            report["error_code"] = "needs_manual_rig_review"
            reason = ", ".join(str(item) for item in (anatomical_fit.get("errors") or []))
            raise RuntimeError(f"needs_manual_rig_review: 自动绑定未通过解剖贴合度门禁 ({reason})")
        rest_record = authored_rest_record(arm, template, str(cfg.get("source_sha256") or input_sha_before))
        arm["was_bone_rest"] = json.dumps(rest_record, ensure_ascii=False, separators=(",", ":"))
        arm["was_bone_rest_schema_version"] = REST_SCHEMA_VERSION
        bone_coords = armature_coordinates(arm)
        weight_binding = bind_mesh_weights(arm, mesh_objects, mx.z - mn.z)
        report["weight_binding"] = weight_binding

        weights = [normalize_weights(obj) for obj in mesh_objects]
        report["weights"] = weights
        report["weight_group_mass"] = weight_group_mass(mesh_objects)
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
            export_extras=True,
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
            "rest_record": rest_record,
            "rest_record_sha256": record_sha256(rest_record),
            "output_glb_sha256": file_sha256(output_glb),
            "rest_pose": public_rest_pose(arm, rest_record),
            "pose_alignment": pose_fit,
            "anatomical_fit": anatomical_fit,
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
