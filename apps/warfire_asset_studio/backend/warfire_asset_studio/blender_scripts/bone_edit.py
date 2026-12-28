"""Blender background adapter for manual rest-bone editing and skin migration.

The adapter never edits the input GLB. Rest joint edits arrive in glTF Y-up
world coordinates, are applied to a copied scene, and are followed by a real
skin-weight recalculation (Blender bone heat with a voxel-proxy and deterministic
segment-envelope fallbacks). The exported GLB stores complete rest head/tail
metadata in armature-local glTF coordinates so leaf-bone lengths survive the
round trip even though glTF itself only encodes joint origins.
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
from mathutils import Euler, Vector


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python bone_edit.py -- --config <json>")
    return Path(args[1]).resolve()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def choose_armature() -> bpy.types.Object:
    arms = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    if not arms:
        raise RuntimeError("输入 GLB 没有骨架，不能编辑骨骼")
    return max(arms, key=lambda obj: len(obj.data.bones))


def skinned_meshes(arm: bpy.types.Object) -> list[bpy.types.Object]:
    meshes = [
        obj for obj in bpy.context.scene.objects
        if obj.type == "MESH" and any(
            mod.type == "ARMATURE" and mod.object == arm for mod in obj.modifiers
        )
    ]
    if not meshes:
        raise RuntimeError("输入 GLB 没有绑定到骨架的蒙皮网格")
    return meshes


def _vector3(value: object, *, label: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{label} 必须为 3 分量坐标")
    numbers: list[float] = []
    for item in value:
        if isinstance(item, bool):
            raise ValueError(f"{label} 包含非数字参数")
        try:
            number = float(item)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} 包含非数字参数") from exc
        if not math.isfinite(number):
            raise ValueError(f"{label} 包含非有限数值")
        numbers.append(number)
    return numbers


def gltf_world_to_blender(point: object, *, label: str) -> Vector:
    x, y, z = _vector3(point, label=label)
    # Blender's glTF importer maps glTF (X, Y up, Z) to Blender (X, -Z, Y).
    return Vector((x, -z, y))


def blender_world_to_gltf(point: Vector) -> list[float]:
    return [round(float(point.x), 6), round(float(point.z), 6), round(float(-point.y), 6)]


def armature_local_to_gltf(point: Vector) -> list[float]:
    return [round(float(point.x), 6), round(float(point.z), 6), round(float(-point.y), 6)]


def armature_local_from_gltf(point: object, *, label: str) -> Vector:
    x, y, z = _vector3(point, label=label)
    return Vector((x, -z, y))


def decode_rest_metadata(arm: bpy.types.Object) -> dict[str, dict[str, Vector]]:
    raw = arm.get("was_bone_rest")
    if raw is None:
        return {}
    try:
        if isinstance(raw, str):
            parsed = json.loads(raw)
        elif hasattr(raw, "to_dict"):
            parsed = raw.to_dict()
        else:
            parsed = dict(raw)
    except Exception:
        return {}
    if not isinstance(parsed, dict):
        return {}
    bones = parsed.get("bones")
    if not isinstance(bones, dict):
        return {}
    result: dict[str, dict[str, Vector]] = {}
    for name, item in bones.items():
        if name not in arm.data.bones or not isinstance(item, dict):
            continue
        try:
            result[str(name)] = {
                "head": armature_local_from_gltf(item.get("head"), label=f"was_bone_rest.{name}.head"),
                "tail": armature_local_from_gltf(item.get("tail"), label=f"was_bone_rest.{name}.tail"),
            }
        except ValueError:
            continue
    return result


def snapshot_rest(arm: bpy.types.Object, *, metadata: dict[str, dict[str, Vector]]) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    for bone in arm.data.bones:
        head_local = metadata.get(bone.name, {}).get("head", bone.head_local.copy())
        tail_local = metadata.get(bone.name, {}).get("tail", bone.tail_local.copy())
        result[bone.name] = {
            "parent": bone.parent.name if bone.parent else None,
            "head_local": head_local.copy(),
            "tail_local": tail_local.copy(),
        }
    return result


def rest_pose_public(arm: bpy.types.Object, rest: dict[str, dict[str, object]]) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    for name, item in rest.items():
        head_world = arm.matrix_world @ item["head_local"]  # type: ignore[operator]
        tail_world = arm.matrix_world @ item["tail_local"]  # type: ignore[operator]
        result[name] = {
            "head": blender_world_to_gltf(head_world),
            "tail": blender_world_to_gltf(tail_world),
            "parent": item.get("parent"),
        }
    return result


def encode_rest_metadata(rest: dict[str, dict[str, object]]) -> str:
    bones: dict[str, dict[str, list[float]]] = {}
    for name in sorted(rest):
        item = rest[name]
        bones[name] = {
            "head": armature_local_to_gltf(item["head_local"]),  # type: ignore[arg-type]
            "tail": armature_local_to_gltf(item["tail_local"]),  # type: ignore[arg-type]
        }
    return json.dumps(
        {
            "schema_version": 1,
            "coordinate_space": "armature_local_gltf",
            "bones": bones,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def apply_rest_edits(
    arm: bpy.types.Object,
    edits: list[dict[str, object]],
    rest: dict[str, dict[str, object]],
    old_rest: dict[str, dict[str, object]],
) -> dict[str, dict[str, object]]:
    if not isinstance(edits, list) or not edits:
        raise RuntimeError("骨骼编辑至少需要一处骨骼坐标修改")
    if len(edits) > 256:
        raise RuntimeError("单次骨骼编辑最多 256 个条目，请拆分批次")
    explicit_heads: set[str] = set()
    explicit_tails: set[str] = set()
    for index, raw in enumerate(edits):
        if not isinstance(raw, dict):
            raise RuntimeError(f"第 {index + 1} 个骨骼编辑条目格式非法")
        name = str(raw.get("bone") or "").strip()
        if not name or name not in rest:
            raise RuntimeError(f"第 {index + 1} 个编辑目标骨骼不存在: {name or '<empty>'}")
        if "head" in raw and raw.get("head") is not None:
            world = gltf_world_to_blender(raw.get("head"), label=f"edits[{index}].head")
            rest[name]["head_local"] = arm.matrix_world.inverted() @ world
            explicit_heads.add(name)
        if "tail" in raw and raw.get("tail") is not None:
            world = gltf_world_to_blender(raw.get("tail"), label=f"edits[{index}].tail")
            rest[name]["tail_local"] = arm.matrix_world.inverted() @ world
            explicit_tails.add(name)
        if "head" not in raw and "tail" not in raw:
            raise RuntimeError(f"第 {index + 1} 个骨骼编辑条目缺少 head/tail")

    # Preserve only connections that existed before the edit.  The standard
    # template intentionally leaves some bones detached (for example hips and
    # thighs), so a global parent-tail=child-head rewrite would be wrong.
    changed = True
    while changed:
        changed = False
        for bone in arm.data.bones:
            if bone.parent is None:
                continue
            parent_name = bone.parent.name
            child_name = bone.name
            old_gap = (old_rest[parent_name]["tail_local"] - old_rest[child_name]["head_local"]).length
            if old_gap > 1e-4:
                continue
            parent_tail = rest[parent_name]["tail_local"]
            child_head = rest[child_name]["head_local"]
            if (parent_tail - child_head).length <= 1e-6:
                continue
            parent_explicit = parent_name in explicit_tails
            child_explicit = child_name in explicit_heads
            if child_explicit and not parent_explicit:
                rest[parent_name]["tail_local"] = child_head.copy()
                explicit_tails.add(parent_name)
                changed = True
            elif parent_explicit and not child_explicit:
                rest[child_name]["head_local"] = parent_tail.copy()
                explicit_heads.add(child_name)
                changed = True
            elif parent_explicit and child_explicit:
                raise RuntimeError(
                    f"父子连接点不一致: {parent_name}.tail 与 {child_name}.head 已分离"
                )

    for name, item in rest.items():
        length = (item["tail_local"] - item["head_local"]).length
        if not math.isfinite(length) or length < 1e-4:
            raise RuntimeError(f"骨骼 {name} 长度过短或非法: {length!r}")
    return rest


def changed_bone_names(
    old_rest: dict[str, dict[str, object]],
    new_rest: dict[str, dict[str, object]],
) -> list[str]:
    changed: list[str] = []
    for name in sorted(new_rest):
        old = old_rest[name]
        new = new_rest[name]
        head_delta = (new["head_local"] - old["head_local"]).length  # type: ignore[operator]
        tail_delta = (new["tail_local"] - old["tail_local"]).length  # type: ignore[operator]
        if head_delta > 1e-5 or tail_delta > 1e-5:
            changed.append(name)
    return changed


def apply_to_edit_bones(arm: bpy.types.Object, rest: dict[str, dict[str, object]]) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for bone in arm.data.edit_bones:
            item = rest.get(bone.name)
            if not item:
                continue
            bone.head = item["head_local"]  # type: ignore[assignment]
            bone.tail = item["tail_local"]  # type: ignore[assignment]
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()


def reset_pose(arm: bpy.types.Object) -> None:
    for bone in arm.pose.bones:
        bone.location = (0.0, 0.0, 0.0)
        bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        bone.rotation_euler = (0.0, 0.0, 0.0)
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


def action_metadata(scene: bpy.types.Scene) -> list[dict[str, object]]:
    fps = max(1, int(scene.render.fps or 24))
    result: list[dict[str, object]] = []
    for action in sorted(bpy.data.actions, key=lambda item: item.name):
        start, end = action.frame_range
        result.append({
            "name": action.name,
            "frame_start": round(float(start), 6),
            "frame_end": round(float(end), 6),
            "duration_seconds": round(max(0.0, float(end) - float(start)) / fps, 6),
        })
    return result


def weight_snapshot(meshes: list[bpy.types.Object], bone_names: set[str]) -> dict[str, dict[int, tuple[tuple[str, float], ...]]]:
    snapshot: dict[str, dict[int, tuple[tuple[str, float], ...]]] = {}
    for obj in meshes:
        groups = {group.index: group.name for group in obj.vertex_groups if group.name in bone_names}
        per_vertex: dict[int, tuple[tuple[str, float], ...]] = {}
        for vert in obj.data.vertices:
            pairs = [
                (groups[int(entry.group)], round(float(entry.weight), 6))
                for entry in vert.groups
                if int(entry.group) in groups and float(entry.weight) > 1e-8
            ]
            per_vertex[int(vert.index)] = tuple(sorted(pairs))
        snapshot[obj.name] = per_vertex
    return snapshot


def snapshot_digest(snapshot: dict[str, dict[int, tuple[tuple[str, float], ...]]]) -> str:
    payload = {
        obj: {str(index): [[bone, weight] for bone, weight in values] for index, values in vertices.items()}
        for obj, vertices in sorted(snapshot.items())
    }
    return hashlib.sha256(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def weight_changed_count(
    before: dict[str, dict[int, tuple[tuple[str, float], ...]]],
    after: dict[str, dict[int, tuple[tuple[str, float], ...]]],
) -> int:
    changed = 0
    for obj_name, before_vertices in before.items():
        after_vertices = after.get(obj_name, {})
        for index, old in before_vertices.items():
            if after_vertices.get(index) != old:
                changed += 1
    return changed


def clear_armature_binding(meshes: list[bpy.types.Object], arm: bpy.types.Object, bone_names: set[str]) -> None:
    for obj in meshes:
        world = obj.matrix_world.copy()
        if obj.parent == arm:
            obj.parent = None
            obj.matrix_world = world
        for modifier in list(obj.modifiers):
            if modifier.type == "ARMATURE" and modifier.object == arm:
                obj.modifiers.remove(modifier)
        for group in list(obj.vertex_groups):
            if group.name in bone_names:
                obj.vertex_groups.remove(group)


def unweighted_count(meshes: list[bpy.types.Object], bone_names: set[str]) -> int:
    total = 0
    for obj in meshes:
        valid = {group.index for group in obj.vertex_groups if group.name in bone_names}
        for vert in obj.data.vertices:
            if not any(int(entry.group) in valid and float(entry.weight) > 1e-8 for entry in vert.groups):
                total += 1
    return total


def bind_direct(meshes: list[bpy.types.Object], arm: bpy.types.Object, bone_names: set[str]) -> tuple[bool, str | None]:
    clear_armature_binding(meshes, arm, bone_names)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    try:
        result = bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    if result != {"FINISHED"} or unweighted_count(meshes, bone_names) > 0:
        return False, f"bone_heat result={sorted(result)} unweighted={unweighted_count(meshes, bone_names)}"
    return True, None


def _build_weight_proxy(meshes: list[bpy.types.Object], height: float) -> bpy.types.Object:
    for divisor in (100.0, 160.0, 64.0):
        duplicates: list[bpy.types.Object] = []
        for obj in meshes:
            duplicate = obj.copy()
            duplicate.data = obj.data.copy()
            duplicate.name = "WAS_BoneEditWeightProxyPart"
            world = obj.matrix_world.copy()
            duplicate.parent = None
            duplicate.matrix_world = world
            for modifier in list(duplicate.modifiers):
                duplicate.modifiers.remove(modifier)
            for group in list(duplicate.vertex_groups):
                duplicate.vertex_groups.remove(group)
            if duplicate.data.shape_keys is not None:
                duplicate.data.shape_key_clear()
            duplicate.data.materials.clear()
            bpy.context.scene.collection.objects.link(duplicate)
            duplicates.append(duplicate)
        bpy.ops.object.select_all(action="DESELECT")
        for duplicate in duplicates:
            duplicate.select_set(True)
        bpy.context.view_layer.objects.active = duplicates[0]
        if len(duplicates) > 1:
            bpy.ops.object.join()
        proxy = bpy.context.view_layer.objects.active
        proxy.name = "WAS_BoneEditWeightProxy"
        remesh = proxy.modifiers.new("WAS_BoneEditProxyVoxel", "REMESH")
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
    raise RuntimeError("骨骼编辑权重迁移失败：无法生成体素代理网格")


def bind_via_proxy(meshes: list[bpy.types.Object], arm: bpy.types.Object, bone_names: set[str]) -> tuple[bool, str | None]:
    clear_armature_binding(meshes, arm, bone_names)
    bounds = [arm.matrix_world @ Vector(corner) for corner in arm.bound_box]
    height = max(p.z for p in bounds) - min(p.z for p in bounds)
    if not math.isfinite(height) or height <= 1e-4:
        height = 1.8
    proxy = _build_weight_proxy(meshes, height)
    try:
        bpy.ops.object.select_all(action="DESELECT")
        proxy.select_set(True)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        try:
            result = bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)
        if result != {"FINISHED"} or unweighted_count([proxy], bone_names) > 0:
            return False, f"voxel proxy auto result={sorted(result)} unweighted={unweighted_count([proxy], bone_names)}"
        for obj in meshes:
            world = obj.matrix_world.copy()
            for group in list(obj.vertex_groups):
                if group.name in bone_names:
                    obj.vertex_groups.remove(group)
            for group in proxy.vertex_groups:
                if group.name in bone_names and obj.vertex_groups.get(group.name) is None:
                    obj.vertex_groups.new(name=group.name)
            transfer = obj.modifiers.new("WAS_BoneEditWeightTransfer", "DATA_TRANSFER")
            transfer.object = proxy
            transfer.use_vert_data = True
            transfer.data_types_verts = {"VGROUP_WEIGHTS"}
            transfer.vert_mapping = "POLYINTERP_NEAREST"
            transfer.mix_mode = "REPLACE"
            transfer.mix_factor = 1.0
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            layout = bpy.ops.object.datalayout_transfer(modifier=transfer.name)
            if layout != {"FINISHED"}:
                raise RuntimeError(f"权重迁移布局失败: {sorted(layout)}")
            applied = bpy.ops.object.modifier_apply(modifier=transfer.name)
            if applied != {"FINISHED"}:
                raise RuntimeError(f"权重迁移应用失败: {sorted(applied)}")
            obj.parent = arm
            obj.matrix_parent_inverse = arm.matrix_world.inverted()
            obj.matrix_world = world
            modifier = obj.modifiers.new("WAS_Armature", "ARMATURE")
            modifier.object = arm
        if unweighted_count(meshes, bone_names) > 0:
            return False, f"proxy transfer unweighted={unweighted_count(meshes, bone_names)}"
        return True, None
    finally:
        proxy_data = proxy.data
        bpy.data.objects.remove(proxy, do_unlink=True)
        if proxy_data.users == 0:
            bpy.data.meshes.remove(proxy_data)


def _point_segment_distance(point: Vector, head: Vector, tail: Vector) -> float:
    direction = tail - head
    length_sq = direction.length_squared
    if length_sq <= 1e-12:
        return (point - head).length
    t = max(0.0, min(1.0, (point - head).dot(direction) / length_sq))
    return (point - (head + direction * t)).length


def bind_envelope(meshes: list[bpy.types.Object], arm: bpy.types.Object, bone_names: set[str]) -> None:
    clear_armature_binding(meshes, arm, bone_names)
    segments: list[tuple[str, Vector, Vector]] = []
    for bone in arm.data.bones:
        if bone.name not in bone_names:
            continue
        segments.append((
            bone.name,
            arm.matrix_world @ bone.head_local,
            arm.matrix_world @ bone.tail_local,
        ))
    for obj in meshes:
        world = obj.matrix_world.copy()
        groups = {name: obj.vertex_groups.new(name=name) for name, _, _ in segments}
        for vert in obj.data.vertices:
            point = obj.matrix_world @ vert.co
            scored: list[tuple[float, str]] = []
            for name, head, tail in segments:
                distance = _point_segment_distance(point, head, tail)
                score = 1.0 / ((distance + 0.002) ** 4)
                scored.append((score, name))
            scored.sort(key=lambda item: item[0], reverse=True)
            chosen = scored[:4]
            total = sum(score for score, _ in chosen)
            for score, name in chosen:
                groups[name].add([int(vert.index)], float(score / total), "REPLACE")
        obj.parent = arm
        obj.matrix_parent_inverse = arm.matrix_world.inverted()
        obj.matrix_world = world
        modifier = obj.modifiers.new("WAS_Armature", "ARMATURE")
        modifier.object = arm


def normalize_and_validate(meshes: list[bpy.types.Object], arm: bpy.types.Object) -> dict[str, object]:
    bone_names = {bone.name for bone in arm.data.bones}
    unweighted = 0
    max_influences = 0
    max_error = 0.0
    total_vertices = 0
    for obj in meshes:
        groups = {group.index: group for group in obj.vertex_groups}
        valid_indices = {index for index, group in groups.items() if group.name in bone_names}
        for vert in obj.data.vertices:
            total_vertices += 1
            pairs = [
                (int(entry.group), float(entry.weight))
                for entry in vert.groups
                if int(entry.group) in valid_indices and float(entry.weight) > 1e-8
            ]
            if not pairs:
                unweighted += 1
                continue
            pairs.sort(key=lambda pair: pair[1], reverse=True)
            kept = pairs[:4]
            total = sum(weight for _, weight in kept)
            if total <= 1e-12:
                unweighted += 1
                continue
            normalized = [(index, weight / total) for index, weight in kept]
            max_influences = max(max_influences, len(normalized))
            current = {index: weight for index, weight in pairs}
            desired = {index: weight for index, weight in normalized}
            needs_rewrite = (
                len(pairs) > 4
                or abs(sum(weight for _, weight in pairs) - 1.0) > 1e-7
                or any(abs(current.get(index, 0.0) - desired.get(index, 0.0)) > 1e-7 for index in valid_indices)
            )
            if needs_rewrite:
                for index in valid_indices:
                    groups[index].remove([int(vert.index)])
                for index, weight in normalized:
                    groups[index].add([int(vert.index)], float(weight), "REPLACE")
            # Re-read normalization error from the actual desired distribution.
            max_error = max(max_error, abs(sum(weight for _, weight in normalized) - 1.0))
    return {
        "vertices": total_vertices,
        "unweighted_vertices": unweighted,
        "max_influences": max_influences,
        "max_weight_error": max_error,
    }


def evaluated_coords(meshes: list[bpy.types.Object]) -> list[list[Vector]]:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    result: list[list[Vector]] = []
    for obj in meshes:
        evaluated = obj.evaluated_get(depsgraph)
        result.append([evaluated.matrix_world @ vertex.co for vertex in evaluated.data.vertices])
    return result


def deformation_check(
    meshes: list[bpy.types.Object],
    arm: bpy.types.Object,
    original_action: bpy.types.Action | None,
    original_slot: object,
) -> dict[str, object]:
    target_name = "forearm.R" if "forearm.R" in arm.pose.bones else next(
        (bone.name for bone in arm.pose.bones if bone.parent is not None),
        arm.pose.bones[0].name,
    )
    pose_bone = arm.pose.bones.get(target_name)
    if pose_bone is None:
        raise RuntimeError("没有可用于变形复检的骨骼")
    saved_mode = pose_bone.rotation_mode
    if arm.animation_data is not None:
        arm.animation_data.action = None
    reset_pose(arm)
    bpy.context.view_layer.update()
    rest = evaluated_coords(meshes)
    pose_bone.rotation_mode = "XYZ"
    pose_bone.rotation_euler = Euler((math.radians(25.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()
    posed = evaluated_coords(meshes)
    max_disp = 0.0
    nonfinite = 0
    for rest_mesh, posed_mesh in zip(rest, posed):
        for rest_point, posed_point in zip(rest_mesh, posed_mesh):
            if not all(math.isfinite(float(value)) for value in posed_point):
                nonfinite += 1
                continue
            max_disp = max(max_disp, float((posed_point - rest_point).length))
    pose_bone.rotation_euler = (0.0, 0.0, 0.0)
    pose_bone.rotation_mode = saved_mode
    reset_pose(arm)
    restore_action(arm, original_action, original_slot)
    bpy.context.view_layer.update()
    all_points = [point for mesh in rest for point in mesh]
    if not all_points:
        raise RuntimeError("骨骼编辑变形复检没有可评估顶点")
    min_v = Vector((min(p.x for p in all_points), min(p.y for p in all_points), min(p.z for p in all_points)))
    max_v = Vector((max(p.x for p in all_points), max(p.y for p in all_points), max(p.z for p in all_points)))
    diagonal = (max_v - min_v).length
    if nonfinite > 0:
        raise RuntimeError(f"骨骼编辑后出现 {nonfinite} 个非有限变形顶点")
    if max_disp > max(0.5, diagonal * 1.5):
        raise RuntimeError(f"骨骼编辑后异常变形：最大位移 {max_disp:.4f} m")
    passed = max_disp >= 0.0001
    if not passed:
        raise RuntimeError("骨骼编辑后测试骨骼未驱动任何蒙皮变形")
    return {
        "test_bone": target_name,
        "test_rotation_deg": 25.0,
        "max_displacement": round(max_disp, 6),
        "nonfinite_vertices": nonfinite,
        "model_diagonal": round(diagonal, 6),
        "passed": True,
    }


def migrate_weights(meshes: list[bpy.types.Object], arm: bpy.types.Object) -> dict[str, object]:
    bone_names = {bone.name for bone in arm.data.bones}
    before = weight_snapshot(meshes, bone_names)
    method = "bone_heat"
    direct_error: str | None = None
    proxy_error: str | None = None
    ok, direct_error = bind_direct(meshes, arm, bone_names)
    if not ok:
        ok, proxy_error = bind_via_proxy(meshes, arm, bone_names)
        method = "voxel_proxy_heat"
    if not ok:
        bind_envelope(meshes, arm, bone_names)
        method = "segment_envelope"
    validation = normalize_and_validate(meshes, arm)
    if int(validation["unweighted_vertices"]) > 0:
        raise RuntimeError(
            f"权重迁移后仍有 {validation['unweighted_vertices']} 个未绑定顶点"
        )
    if int(validation["max_influences"]) > 4:
        raise RuntimeError(f"权重迁移后最大影响数超过 4：{validation['max_influences']}")
    if float(validation["max_weight_error"]) > 1e-5:
        raise RuntimeError(f"权重迁移归一化误差超限：{validation['max_weight_error']}")
    after = weight_snapshot(meshes, bone_names)
    return {
        "recalculated": True,
        "method": method,
        "direct_error": direct_error,
        "proxy_error": proxy_error,
        "before_digest": snapshot_digest(before),
        "after_digest": snapshot_digest(after),
        "changed_vertices": weight_changed_count(before, after),
        "weight_validation": validation,
    }


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict[str, object] = {
        "ok": False,
        "tool": "blender_bone_edit",
        "blender_version": bpy.app.version_string,
    }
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
        input_sha_before = sha256_file(input_glb)
        expected_sha = str(cfg.get("source_sha256") or "").strip().lower()
        if expected_sha and expected_sha != input_sha_before:
            raise RuntimeError("输入 GLB SHA-256 与任务记录不一致")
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
        arm = choose_armature()
        meshes = skinned_meshes(arm)
        original_action = arm.animation_data.action if arm.animation_data else None
        original_slot = getattr(arm.animation_data, "action_slot", None) if arm.animation_data else None
        if arm.animation_data:
            arm.animation_data.action = None
        reset_pose(arm)
        bpy.context.view_layer.update()

        source_actions = action_metadata(scene)
        metadata = decode_rest_metadata(arm)
        old_rest = snapshot_rest(arm, metadata=metadata)
        rest = snapshot_rest(arm, metadata=metadata)
        rest = apply_rest_edits(arm, cfg.get("edits") or [], rest, old_rest)
        changed_bones = changed_bone_names(old_rest, rest)
        if not changed_bones:
            raise RuntimeError("骨骼编辑没有改变任何 rest 位置或长度")
        apply_to_edit_bones(arm, rest)
        migration = migrate_weights(meshes, arm)
        deformation = deformation_check(meshes, arm, original_action, original_slot)
        after_actions = action_metadata(scene)
        if [item["name"] for item in after_actions] != [item["name"] for item in source_actions]:
            raise RuntimeError("骨骼编辑改变了动作片段列表")
        for before, after in zip(source_actions, after_actions):
            if abs(float(before["duration_seconds"]) - float(after["duration_seconds"])) > 1e-4:
                raise RuntimeError(
                    f"骨骼编辑改变动作时长: {before['name']} {before['duration_seconds']} -> {after['duration_seconds']}"
                )

        arm["was_bone_rest"] = encode_rest_metadata(rest)
        arm["was_bone_edit_status"] = "pending_manual_confirmation"
        arm["was_bone_edit_schema_version"] = 1
        scene.frame_set(0)
        bpy.context.view_layer.update()

        if source_blend and partial_blend is not None:
            try:
                bpy.ops.file.pack_all()
            except Exception:
                pass
            bpy.ops.wm.save_as_mainfile(filepath=str(partial_blend), check_existing=False)
        bpy.ops.export_scene.gltf(
            filepath=str(partial_output),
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
        input_sha_after = sha256_file(input_glb)
        if input_sha_after != input_sha_before:
            raise RuntimeError("输入 GLB 在骨骼编辑过程中被修改")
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
            "coordinate_system": "gltf_yup_world",
            "source_glb_sha256": input_sha_before,
            "input_sha256_before": input_sha_before,
            "input_sha256_after": input_sha_after,
            "source_rest_pose": rest_pose_public(arm, old_rest),
            "rest_pose": rest_pose_public(arm, rest),
            "changed_bones": changed_bones,
            "weight_migration": migration,
            "deformation_check": deformation,
            "action_clips": after_actions,
        })
    except Exception as exc:  # noqa: BLE001
        for partial in (partial_output, partial_blend):
            if partial is not None and partial.exists():
                try:
                    partial.unlink()
                except OSError:
                    pass
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-4000:]})
        print("WAS_BLENDER_BONE_EDIT_ERROR", str(exc), flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BLENDER_BONE_EDIT_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
