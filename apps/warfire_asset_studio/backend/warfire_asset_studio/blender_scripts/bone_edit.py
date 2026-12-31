"""Blender background adapter for manual rest-bone editing and skin migration.

The adapter never edits the input GLB. Rest joint edits arrive in glTF Y-up
world coordinates, are applied to a copied scene, and are followed by a real
skin-weight recalculation (Blender bone heat with a voxel-proxy and deterministic
segment-envelope fallbacks). The exported GLB stores complete rest head/tail
metadata in armature-local glTF coordinates so leaf-bone lengths survive the
round trip even though glTF itself only encodes joint origins.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import sys
import traceback
from collections import defaultdict
from pathlib import Path

sys.dont_write_bytecode = True

import bpy
from mathutils import Euler, Vector

BACKEND_DIR = str(Path(__file__).resolve().parents[2])
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from warfire_asset_studio.rest_contract import (  # noqa: E402
    REST_RECORD_EPSILON_M,
    REST_SCHEMA_VERSION,
    apply_rest_edits as apply_record_rest_edits,
    build_rest_record,
    materialize_bone_endpoints,
    record_sha256,
    refresh_offset_metadata,
    refresh_record_hashes,
    validate_rest_record,
)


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


def _blender_vector_to_gltf(vector: Vector) -> list[float]:
    return [round(float(vector.x), 8), round(float(vector.z), 8), round(float(-vector.y), 8)]


def _gltf_vector_to_blender(value: object, *, label: str) -> Vector:
    x, y, z = _vector3(value, label=label)
    return Vector((x, -z, y))


def _bone_axes_gltf(bone: bpy.types.Bone) -> list[list[float]]:
    matrix = bone.matrix_local.to_3x3()
    return [_blender_vector_to_gltf(matrix.col[index]) for index in range(3)]


def _parse_embedded_rest(arm: bpy.types.Object) -> dict[str, object] | None:
    raw = arm.get("was_bone_rest")
    if raw is None:
        return None
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else (raw.to_dict() if hasattr(raw, "to_dict") else dict(raw))
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"was_bone_rest 元数据无法解析: {exc}") from exc
    if not isinstance(parsed, dict):
        raise RuntimeError("was_bone_rest 元数据必须为对象")
    return parsed


def _actual_armature_contract(arm: bpy.types.Object) -> tuple[dict[str, list[float]], dict[str, str | None]]:
    actual_heads: dict[str, list[float]] = {}
    actual_parents: dict[str, str | None] = {}
    for bone in arm.data.bones:
        actual_heads[bone.name] = armature_local_to_gltf(bone.head_local)
        actual_parents[bone.name] = bone.parent.name if bone.parent else None
    return actual_heads, actual_parents


def _validate_record_against_armature(arm: bpy.types.Object, record: dict[str, object]) -> None:
    errors = validate_rest_record(record)
    actual_heads, actual_parents = _actual_armature_contract(arm)
    if not errors:
        errors = validate_rest_record(
            record,
            actual_heads=actual_heads,
            actual_parents=actual_parents,
            check_signature=True,
            position_tolerance_m=REST_RECORD_EPSILON_M,
        )
    if errors:
        raise RuntimeError("was_bone_rest 元数据无效或与当前骨架不一致: " + "; ".join(errors[:12]))


def align_record_heads_to_actual_armature(arm: bpy.types.Object, record: dict[str, object]) -> dict[str, object]:
    """Keep unedited node heads at the actual imported GLB positions.

    The record's tail/roll data remains authoritative; only the node origins
    that Blender actually imported are copied into the working base before
    applying the user's requested edits.  This prevents a within-tolerance
    (<=0.1 mm) record/node difference from being silently snapped during
    export and gives untouched bones zero drift.
    """
    actual_heads, _actual_parents = _actual_armature_contract(arm)
    working = copy.deepcopy(record)
    joints = working.get("joints")
    bones = working.get("bones")
    if not isinstance(joints, dict) or not isinstance(bones, dict):
        raise RuntimeError("rest record 缺少 joints/bones")
    assigned: dict[str, list[float]] = {}
    for bone in sorted(arm.data.bones, key=lambda item: item.name):
        item = bones.get(bone.name)
        if not isinstance(item, dict):
            continue
        head_joint = str(item.get("head_joint") or "")
        actual = actual_heads.get(bone.name)
        if not head_joint or actual is None:
            continue
        if head_joint in assigned:
            previous = assigned[head_joint]
            if math.sqrt(sum((previous[i] - actual[i]) ** 2 for i in range(3))) > 1e-5:
                raise RuntimeError(f"共享关节 {head_joint} 的实际骨骼头位置不一致")
        else:
            assigned[head_joint] = [round(float(value), 6) for value in actual]
    # Blender's float32 import/export roundtrip can perturb coordinates by a
    # few micro-meters even for an exact authored record.  Keep the original
    # record value in that numerical-noise band; a material node drift within
    # the 0.1 mm contract (for example 0.05 mm) is preserved from the actual
    # imported node instead of silently pulling it back to the record.
    for joint_id, actual in assigned.items():
        previous = joints.get(joint_id)
        if isinstance(previous, list) and len(previous) == 3:
            delta = math.sqrt(sum((float(previous[i]) - float(actual[i])) ** 2 for i in range(3)))
            if delta <= 1e-5:
                continue
        joints[joint_id] = actual
    materialize_bone_endpoints(working)
    refresh_offset_metadata(working)
    refresh_record_hashes(working)
    actual_errors = validate_rest_record(
        working,
        actual_heads=actual_heads,
        actual_parents=_actual_parents,
        check_signature=True,
        position_tolerance_m=REST_RECORD_EPSILON_M,
    )
    if actual_errors:
        raise RuntimeError("实际节点位置与 rest 记录超出 0.1 mm 合同: " + "; ".join(actual_errors[:10]))
    return working


def _record_from_armature(
    arm: bpy.types.Object,
    *,
    legacy_v1: dict[str, object] | None = None,
    connection_hints: dict[str, object] | None = None,
    template_id: str | None = None,
    template_version: str | None = None,
    provenance: str = "importer_inferred",
    source_sha256: str | None = None,
) -> dict[str, object]:
    v1_bones = legacy_v1.get("bones") if isinstance(legacy_v1, dict) and isinstance(legacy_v1.get("bones"), dict) else {}
    rows: list[dict[str, object]] = []
    for bone in sorted(arm.data.bones, key=lambda item: item.name):
        actual_head = armature_local_to_gltf(bone.head_local)
        actual_tail = armature_local_to_gltf(bone.tail_local)
        head = actual_head
        tail = actual_tail
        tail_source = "importer_inferred"
        v1_item = v1_bones.get(bone.name) if isinstance(v1_bones, dict) else None
        if isinstance(v1_item, dict):
            try:
                old_head = armature_local_from_gltf(v1_item.get("head"), label=f"was_bone_rest.{bone.name}.head")
                old_tail = armature_local_from_gltf(v1_item.get("tail"), label=f"was_bone_rest.{bone.name}.tail")
            except ValueError:
                old_head = old_tail = None
            if old_head is not None and old_tail is not None:
                old_head_gltf = armature_local_to_gltf(old_head)
                old_tail_gltf = armature_local_to_gltf(old_tail)
                if (old_tail - old_head).length > 1e-4:
                    head = old_head_gltf
                    tail = old_tail_gltf
                    tail_source = "legacy_v1"
        hint = (connection_hints or {}).get(bone.name)
        row: dict[str, object] = {
            "name": bone.name,
            "parent": bone.parent.name if bone.parent else None,
            "head": head,
            "tail": tail,
            "axes": _bone_axes_gltf(bone),
            "tail_source": tail_source,
        }
        if isinstance(hint, dict):
            row["connection_hint"] = hint
        rows.append(row)
    estimated = provenance in {"importer_inferred", "legacy_glb_inferred", "legacy_v1_migrated"}
    return build_rest_record(
        rows,
        armature_name=arm.name,
        template_id=template_id,
        template_version=template_version,
        provenance=provenance,
        source_artifact_sha256=source_sha256,
        estimated=estimated,
    )


def resolve_rest_record(
    arm: bpy.types.Object,
    *,
    supplied_record: object | None = None,
    connection_hints: dict[str, object] | None = None,
    template_id: str | None = None,
    template_version: str | None = None,
    source_sha256: str | None = None,
) -> tuple[dict[str, object], dict[str, object]]:
    embedded = _parse_embedded_rest(arm)
    if embedded is not None:
        schema = embedded.get("schema_version")
        if schema == REST_SCHEMA_VERSION:
            _validate_record_against_armature(arm, embedded)
            return embedded, {"source": "was_bone_rest_v2", "estimated": bool(embedded.get("estimated")), "provenance": embedded.get("provenance")}
        if schema == 1:
            record = _record_from_armature(
                arm,
                legacy_v1=embedded,
                connection_hints=connection_hints,
                template_id=template_id,
                template_version=template_version,
                provenance="legacy_v1_migrated",
                source_sha256=source_sha256,
            )
            return record, {"source": "was_bone_rest_v1_migrated", "estimated": True, "provenance": "legacy_v1_migrated"}
        raise RuntimeError(f"was_bone_rest 不支持的 schema_version: {schema!r}")
    if isinstance(supplied_record, dict):
        _validate_record_against_armature(arm, supplied_record)
        return supplied_record, {
            "source": "manifest_or_config_rest_record",
            "estimated": bool(supplied_record.get("estimated")),
            "provenance": supplied_record.get("provenance"),
        }
    record = _record_from_armature(
        arm,
        connection_hints=connection_hints,
        template_id=template_id,
        template_version=template_version,
        provenance="importer_inferred",
        source_sha256=source_sha256,
    )
    return record, {"source": "importer_inferred_fallback", "estimated": True, "provenance": "importer_inferred"}


def rest_pose_public(arm: bpy.types.Object, record: dict[str, object]) -> dict[str, dict[str, object]]:
    joints = record.get("joints") if isinstance(record.get("joints"), dict) else {}
    bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    result: dict[str, dict[str, object]] = {}
    for name, item in bones.items():
        if not isinstance(item, dict):
            continue
        head_local = armature_local_from_gltf(joints[item["head_joint"]], label=f"{name}.head")
        tail_local = armature_local_from_gltf(joints[item["tail_joint"]], label=f"{name}.tail")
        head_world = arm.matrix_world @ head_local
        tail_world = arm.matrix_world @ tail_local
        result[name] = {
            "head": blender_world_to_gltf(head_world),
            "tail": blender_world_to_gltf(tail_world),
            "parent": item.get("parent"),
            "head_joint": item.get("head_joint"),
            "tail_joint": item.get("tail_joint"),
            "parent_connection": item.get("parent_connection"),
            "tail_source": item.get("tail_source"),
        }
    return result


def gltf_world_to_armature_local_gltf(arm: bpy.types.Object, point: object, *, label: str) -> list[float]:
    world = gltf_world_to_blender(point, label=label)
    local = arm.matrix_world.inverted() @ world
    return armature_local_to_gltf(local)


def apply_rest_edits(
    arm: bpy.types.Object,
    edits: list[dict[str, object]],
    record: dict[str, object],
) -> dict[str, object]:
    if not isinstance(edits, list) or not edits:
        raise RuntimeError("骨骼编辑至少需要一处骨骼坐标修改")
    if len(edits) > 256:
        raise RuntimeError("单次骨骼编辑最多 256 个条目，请拆分批次")
    local_edits: list[dict[str, object]] = []
    for index, raw in enumerate(edits):
        if not isinstance(raw, dict):
            raise RuntimeError(f"第 {index + 1} 个骨骼编辑条目格式非法")
        bone = str(raw.get("bone") or "").strip()
        if not bone:
            raise RuntimeError(f"第 {index + 1} 个编辑目标骨骼不存在")
        entry: dict[str, object] = {"bone": bone}
        if raw.get("head") is not None:
            entry["head"] = gltf_world_to_armature_local_gltf(arm, raw.get("head"), label=f"edits[{index}].head")
        if raw.get("tail") is not None:
            entry["tail"] = gltf_world_to_armature_local_gltf(arm, raw.get("tail"), label=f"edits[{index}].tail")
        if "head" not in entry and "tail" not in entry:
            raise RuntimeError(f"第 {index + 1} 个骨骼编辑条目缺少 head/tail")
        local_edits.append(entry)
    try:
        return apply_record_rest_edits(record, local_edits)
    except ValueError as exc:
        raise RuntimeError(f"骨骼拓扑编辑失败: {exc}") from exc


def changed_bone_names(
    old_record: dict[str, object],
    new_record: dict[str, object],
) -> list[str]:
    changed: list[str] = []
    old_bones = old_record.get("bones") if isinstance(old_record.get("bones"), dict) else {}
    new_bones = new_record.get("bones") if isinstance(new_record.get("bones"), dict) else {}
    for name in sorted(new_bones):
        old_item = old_bones.get(name)
        new_item = new_bones.get(name)
        if not isinstance(old_item, dict) or not isinstance(new_item, dict):
            changed.append(name)
            continue
        for endpoint in ("head", "tail"):
            old_value = old_item.get(endpoint)
            new_value = new_item.get(endpoint)
            if not isinstance(old_value, list) or not isinstance(new_value, list) or len(old_value) != 3 or len(new_value) != 3:
                changed.append(name)
                break
            delta = math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(old_value, new_value)))
            if delta > 1e-5:
                changed.append(name)
                break
    return changed


def apply_to_edit_bones(arm: bpy.types.Object, record: dict[str, object]) -> None:
    bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    joints = record.get("joints") if isinstance(record.get("joints"), dict) else {}
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for bone in arm.data.edit_bones:
            item = bones.get(bone.name)
            if not isinstance(item, dict):
                raise RuntimeError(f"was_bone_rest 缺少骨骼 {bone.name}")
            bone.head = armature_local_from_gltf(joints[item["head_joint"]], label=f"{bone.name}.head")
            bone.tail = armature_local_from_gltf(joints[item["tail_joint"]], label=f"{bone.name}.tail")
            bone.use_connect = False
            axes = item.get("axes")
            if isinstance(axes, list) and len(axes) == 3 and isinstance(axes[2], list):
                bone.align_roll(_gltf_vector_to_blender(axes[2], label=f"{bone.name}.z_axis"))
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def encode_rest_metadata(record: dict[str, object]) -> str:
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"))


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
                (groups[int(entry.group)], float(entry.weight))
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


def vertex_maps_for_policy(
    meshes: list[bpy.types.Object],
    *,
    old_record: dict[str, object],
    new_record: dict[str, object],
    changed_bones: set[str],
    policy: str,
    locked_regions: list[dict[str, object]],
) -> tuple[dict[str, set[int]], dict[str, set[int]], dict[str, set[int]], dict[str, int]]:
    """Return (affected, locked, restore, counts) vertex sets per mesh."""
    bones = new_record.get("bones") if isinstance(new_record.get("bones"), dict) else {}
    changed_and_neighbors: set[str] = set(changed_bones)
    for name in list(changed_bones):
        item = bones.get(name) if isinstance(bones.get(name), dict) else {}
        parent = item.get("parent")
        if isinstance(parent, str):
            changed_and_neighbors.add(parent)
        for child_name, child_item in bones.items():
            if isinstance(child_item, dict) and child_item.get("parent") == name:
                changed_and_neighbors.add(str(child_name))
    segments_world: list[tuple[Vector, Vector]] = []
    for name in sorted(changed_and_neighbors):
        for record in (old_record, new_record):
            item = (record.get("bones") or {}).get(name) if isinstance(record.get("bones"), dict) else None
            joints = record.get("joints") if isinstance(record.get("joints"), dict) else {}
            if not isinstance(item, dict):
                continue
            try:
                head_local = armature_local_from_gltf(joints[item["head_joint"]], label=f"{name}.head")
                tail_local = armature_local_from_gltf(joints[item["tail_joint"]], label=f"{name}.tail")
            except Exception:  # noqa: BLE001
                continue
            # The armature object is supplied by the caller through the vertex world compare below.
            segments_world.append((head_local, tail_local))

    lock_centers: list[tuple[Vector, float]] = []
    for index, region in enumerate(locked_regions):
        center = gltf_world_to_blender(region.get("center"), label=f"locked_regions[{index}].center")
        radius = max(0.001, float(region.get("radius") or 0.0))
        lock_centers.append((center, radius))

    affected: dict[str, set[int]] = {}
    locked: dict[str, set[int]] = {}
    restore: dict[str, set[int]] = {}
    counts = {
        "affected_vertices": 0,
        "locked_vertices": 0,
        "restored_vertices": 0,
        "total_vertices": 0,
    }
    for obj in sorted(meshes, key=lambda item: (item.name, len(item.data.vertices))):
        total = len(obj.data.vertices)
        counts["total_vertices"] += total
        world_points = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
        locked_vertices: set[int] = set()
        for vertex_index, point in enumerate(world_points):
            for center, radius in lock_centers:
                if (point - center).length <= radius:
                    locked_vertices.add(vertex_index)
                    break
        seeds: set[int] = set()
        groups = {group.index: group.name for group in obj.vertex_groups if group.name in changed_and_neighbors}
        for vertex in obj.data.vertices:
            if any(int(entry.group) in groups and float(entry.weight) > 1e-6 for entry in vertex.groups):
                seeds.add(int(vertex.index))
        # Also seed vertices near old/new changed segments. Compare in world space.
        if segments_world:
            arm_world = obj.matrix_world.copy()
            # Convert the armature-local segments to world via the object's parent armature when present.
            parent_arm = next((mod.object for mod in obj.modifiers if mod.type == "ARMATURE" and mod.object), None)
            if parent_arm is not None:
                world_segments = [
                    (parent_arm.matrix_world @ head, parent_arm.matrix_world @ tail)
                    for head, tail in segments_world
                ]
                height = 1.0
                if world_segments:
                    all_points = [p for segment in world_segments for p in segment]
                    diag = (Vector((max(p.x for p in all_points), max(p.y for p in all_points), max(p.z for p in all_points)))
                            - Vector((min(p.x for p in all_points), min(p.y for p in all_points), min(p.z for p in all_points)))).length
                    height = max(0.2, diag * 0.6)
                radius = max(0.02, height * 0.02)
                for vertex_index, point in enumerate(world_points):
                    if any(_point_segment_distance(point, a, b) <= radius for a, b in world_segments):
                        seeds.add(vertex_index)
        # Two-ring mesh-neighborhood expansion.
        adjacency: list[set[int]] = [set() for _ in range(total)]
        for edge in obj.data.edges:
            a, b = int(edge.vertices[0]), int(edge.vertices[1])
            if 0 <= a < total and 0 <= b < total:
                adjacency[a].add(b)
                adjacency[b].add(a)
        current = set(seeds)
        for _ in range(2):
            expanded = set(current)
            for index in current:
                expanded.update(adjacency[index])
            current = expanded
        affected_vertices = {index for index in current if 0 <= index < total}
        if policy == "local":
            restore_vertices = (set(range(total)) - affected_vertices) | locked_vertices
        elif policy == "full":
            restore_vertices = set(locked_vertices)
        else:
            restore_vertices = set()
        affected[obj.name] = affected_vertices
        locked[obj.name] = locked_vertices
        restore[obj.name] = restore_vertices
        counts["affected_vertices"] += len(affected_vertices)
        counts["locked_vertices"] += len(locked_vertices)
        counts["restored_vertices"] += len(restore_vertices)
    return affected, locked, restore, counts


def restore_weight_vertices(
    meshes: list[bpy.types.Object],
    bone_names: set[str],
    snapshot: dict[str, dict[int, tuple[tuple[str, float], ...]]],
    restore_by_mesh: dict[str, set[int]],
) -> int:
    restored = 0
    for obj in sorted(meshes, key=lambda item: (item.name, len(item.data.vertices))):
        indices = sorted(restore_by_mesh.get(obj.name, set()))
        if not indices:
            continue
        groups = {group.index: group for group in obj.vertex_groups}
        by_name = {group.name: group for group in obj.vertex_groups if group.name in bone_names}
        for name in sorted(bone_names):
            if name not in by_name:
                by_name[name] = obj.vertex_groups.new(name=name)
                groups[by_name[name].index] = by_name[name]
        original_mesh = snapshot.get(obj.name, {})
        for vertex_index in indices:
            original = dict(original_mesh.get(vertex_index, ()))
            vertex = obj.data.vertices[int(vertex_index)]
            current_entries = list(vertex.groups)
            changed = False
            for entry in current_entries:
                group = groups.get(int(entry.group))
                if group is None or group.name not in bone_names:
                    continue
                expected = float(original.get(group.name, 0.0))
                if abs(float(entry.weight) - expected) > 1e-9:
                    group.remove([int(vertex_index)])
                    changed = True
            for name, weight in sorted(original.items()):
                group = by_name.get(name)
                if group is None:
                    continue
                if weight > 1e-8:
                    group.add([int(vertex_index)], float(weight), "REPLACE")
                    changed = True
            if changed:
                restored += 1
    return restored


def _limb_category_for_bone(name: str) -> str | None:
    """Classify common standard/camel/suffixed bone names into limb buckets."""
    camel = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name))
    normalized = re.sub(r"[^a-z0-9]+", "_", camel.lower()).strip("_")
    tokens = [token for token in normalized.split("_") if token]
    token_set = set(tokens)
    blob = "".join(tokens)
    side = ""
    if "left" in token_set or "l" in token_set or normalized.endswith(("_l", ".l", "-l")):
        side = "left"
    elif "right" in token_set or "r" in token_set or normalized.endswith(("_r", ".r", "-r")):
        side = "right"
    if not side:
        return None
    arm_tokens = {"clavicle", "shoulder", "arm", "upperarm", "forearm", "lowerarm", "hand", "wrist", "elbow"}
    leg_tokens = {"thigh", "shin", "calf", "leg", "foot", "toe", "ankle", "knee", "upperleg", "lowerleg"}
    if any(token in arm_tokens for token in tokens) or "arm" in blob or "hand" in blob or "clavicle" in blob or "shoulder" in blob:
        return f"arm_{side}"
    if any(token in leg_tokens for token in tokens) or "leg" in blob or "foot" in blob or "thigh" in blob or "shin" in blob or "calf" in blob:
        return f"leg_{side}"
    return f"side_{side}"


def _signature_from_weights(
    pairs: tuple[tuple[str, float], ...] | dict[str, float],
    bone_categories: dict[str, str | None],
) -> tuple[str, ...]:
    """Return every active limb/side category for a vertex, including 0/1 category sets.

    An empty tuple is still a recorded signature so a previously unclassified
    vertex cannot silently acquire a limb category during a rebuild.
    """
    items = pairs.items() if isinstance(pairs, dict) else pairs
    categories = sorted({
        str(bone_categories.get(name))
        for name, weight in items
        if float(weight) > 1e-4 and bone_categories.get(name)
    })
    return tuple(categories)


def _cross_limb_weight_signatures(meshes: list[bpy.types.Object], arm: bpy.types.Object) -> dict[str, tuple[str, ...]]:
    bone_categories = {bone.name: _limb_category_for_bone(bone.name) for bone in arm.data.bones}
    signatures: dict[str, tuple[str, ...]] = {}
    for obj in meshes:
        groups = {group.index: group.name for group in obj.vertex_groups}
        for vertex in obj.data.vertices:
            pairs: list[tuple[str, float]] = []
            for entry in vertex.groups:
                name = groups.get(int(entry.group))
                if name and float(entry.weight) > 1e-4:
                    pairs.append((name, float(entry.weight)))
            signatures[f"{obj.name}:{vertex.index}"] = _signature_from_weights(tuple(pairs), bone_categories)
    return signatures


def _cross_limb_weight_counts(signatures: dict[str, tuple[str, ...]]) -> dict[str, int]:
    # Reporting keeps the historical meaning: only multi-category vertices are
    # cross-limb conflicts. The full 0/1-category signatures remain in the
    # guard maps above and drive _ensure_no_new_cross_limb_weights.
    cross = [categories for categories in signatures.values() if len(categories) > 1]
    counts = {"vertices": len(cross)}
    for categories in cross:
        key = "+".join(categories)
        counts[key] = int(counts.get(key, 0)) + 1
    return dict(sorted(counts.items()))


def _ensure_no_new_cross_limb_weights(
    before: dict[str, tuple[str, ...]],
    after: dict[str, tuple[str, ...]],
    policy: str,
) -> None:
    violations: dict[str, dict[str, object]] = {}
    for key, signature in sorted(after.items()):
        previous = tuple(before.get(key, ()))
        new_categories = [category for category in signature if category not in previous]
        if new_categories:
            violations[key] = {
                "before": list(previous),
                "after": list(signature),
                "new_categories": new_categories,
            }
    if violations:
        preview = dict(list(violations.items())[:8])
        raise RuntimeError(f"权重策略 {policy} 新增跨肢串权顶点: {json.dumps(preview, ensure_ascii=False)}")


def apply_locked_weight_policy(
    meshes: list[bpy.types.Object],
    arm: bpy.types.Object,
    *,
    old_record: dict[str, object],
    new_record: dict[str, object],
    changed_bones: set[str],
    policy: str,
    locked_regions: list[dict[str, object]],
) -> dict[str, object]:
    bone_names = {bone.name for bone in arm.data.bones}
    before = weight_snapshot(meshes, bone_names)
    before_digest = snapshot_digest(before)
    cross_before_signatures = _cross_limb_weight_signatures(meshes, arm)
    cross_before = _cross_limb_weight_counts(cross_before_signatures)
    if policy not in {"preserve", "local", "full"}:
        raise RuntimeError(f"不支持的 weight_policy: {policy!r}")
    affected, locked, restore, counts = vertex_maps_for_policy(
        meshes,
        old_record=old_record,
        new_record=new_record,
        changed_bones=changed_bones,
        policy=policy,
        locked_regions=locked_regions,
    )
    if policy == "preserve":
        validation = validate_weights_readonly(meshes, arm)
        if int(validation["unweighted_vertices"]) > 0:
            raise RuntimeError(f"保留权重失败：存在 {validation['unweighted_vertices']} 个未绑定顶点")
        if int(validation["max_influences"]) > 4:
            raise RuntimeError(f"保留权重失败：最大影响数 {validation['max_influences']} 超过 4")
        if float(validation["max_weight_error"]) > 1e-5:
            raise RuntimeError(f"保留权重失败：归一化误差 {validation['max_weight_error']:.8f} 超过阈值")
        if int(validation.get("nonfinite_weights", 0)) or int(validation.get("negative_weights", 0)):
            raise RuntimeError("保留权重失败：存在 NaN/Inf 或负权重")
        after = weight_snapshot(meshes, bone_names)
        after_digest = snapshot_digest(after)
        if after_digest != before_digest:
            raise RuntimeError("保留权重策略下权重摘要发生变化")
        return {
            "policy": "preserve",
            "recalculated": False,
            "preserved": True,
            "method": "preserve_existing",
            "before_digest": before_digest,
            "after_digest": after_digest,
            "changed_vertices": 0,
            "affected_vertices": 0,
            "restored_vertices": 0,
            "locked_vertices": counts["locked_vertices"],
            "locked_vertices_changed": 0,
            "weight_validation": validation,
            "cross_limb_weight_before": cross_before,
            "cross_limb_weight_after": _cross_limb_weight_counts(_cross_limb_weight_signatures(meshes, arm)),
        }

    if policy == "local":
        recalc = migrate_weights_local(meshes, arm, affected, locked)
        restored = 0
    else:
        recalc = migrate_weights(meshes, arm)
        restored = restore_weight_vertices(meshes, bone_names, before, restore)
    cross_after_signatures = _cross_limb_weight_signatures(meshes, arm)
    cross_after = _cross_limb_weight_counts(cross_after_signatures)
    _ensure_no_new_cross_limb_weights(cross_before_signatures, cross_after_signatures, policy)
    validation = validate_weights_readonly(meshes, arm)
    if int(validation["unweighted_vertices"]) > 0:
        raise RuntimeError(f"权重策略 {policy} 后仍有 {validation['unweighted_vertices']} 个未绑定顶点")
    if int(validation["max_influences"]) > 4:
        raise RuntimeError(f"权重策略 {policy} 后最大影响数超过 4：{validation['max_influences']}")
    if float(validation["max_weight_error"]) > 1e-5:
        raise RuntimeError(f"权重策略 {policy} 后归一化误差超限：{validation['max_weight_error']}")
    if int(validation.get("nonfinite_weights", 0)) or int(validation.get("negative_weights", 0)):
        raise RuntimeError(f"权重策略 {policy} 后出现 NaN/Inf 或负权重")
    after = weight_snapshot(meshes, bone_names)
    after_digest = snapshot_digest(after)
    changed = weight_changed_count(before, after)
    locked_changed = 0
    for obj in meshes:
        before_mesh = before.get(obj.name, {})
        after_mesh = after.get(obj.name, {})
        for index in locked.get(obj.name, set()):
            if before_mesh.get(index) != after_mesh.get(index):
                locked_changed += 1
    unauthorized = 0
    if policy == "local":
        for obj in meshes:
            before_mesh = before.get(obj.name, {})
            after_mesh = after.get(obj.name, {})
            allowed = affected.get(obj.name, set()) - locked.get(obj.name, set())
            for index in before_mesh:
                if before_mesh.get(index) != after_mesh.get(index) and index not in allowed:
                    unauthorized += 1
    if locked_changed:
        raise RuntimeError(f"权重策略 {policy} 修改了 {locked_changed} 个锁定区域顶点")
    if unauthorized:
        raise RuntimeError(f"局部权重策略修改了 {unauthorized} 个受影响范围外顶点")
    return {
        "policy": policy,
        "recalculated": True,
        "preserved": False,
        **recalc,
        "affected_vertices": counts["affected_vertices"],
        "restored_vertices": restored,
        "locked_vertices": counts["locked_vertices"],
        "locked_vertices_changed": locked_changed,
        "weight_validation": validation,
        "changed_vertices": changed,
        "before_digest": before_digest,
        "after_digest": after_digest,
        "cross_limb_weight_before": cross_before,
        "cross_limb_weight_after": cross_after,
    }


def detach_armature_for_export(meshes: list[bpy.types.Object], arm: bpy.types.Object) -> None:
    """Bake parent-wrapper transforms into the exported armature/mesh roots.

    Blender's glTF exporter computes inverseBindMatrices relative to the
    world-transformed joints while keeping a wrapper parent node.  With a
    translated/rotated/scaled parent this makes the exporter emit IBM values
    that no longer map mesh bind space to joint bind space.  Detaching the
    armature and skinned meshes while preserving each object's matrix_world
    keeps the exact world geometry, rest pose and animation while letting the
    exporter write the spec-correct IBMs.
    """
    objects = [arm, *meshes]
    worlds = {obj: obj.matrix_world.copy() for obj in objects}
    for obj in objects:
        obj.parent = None
    # Assign after all detach operations so Blender cannot recompute a child
    # from the already-detached armature and lose its world transform.
    for obj in objects:
        obj.matrix_world = worlds[obj]
    bpy.context.view_layer.update()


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


def validate_weights_readonly(meshes: list[bpy.types.Object], arm: bpy.types.Object) -> dict[str, object]:
    """Validate existing skin weights without rewriting a single weight."""
    bone_names = {bone.name for bone in arm.data.bones}
    unweighted = 0
    max_influences = 0
    max_error = 0.0
    nonfinite = 0
    negative = 0
    total_vertices = 0
    for obj in meshes:
        groups = {group.index: group.name for group in obj.vertex_groups if group.name in bone_names}
        for vert in obj.data.vertices:
            total_vertices += 1
            weights: list[float] = []
            for entry in vert.groups:
                if int(entry.group) not in groups:
                    continue
                weight = float(entry.weight)
                if not math.isfinite(weight):
                    nonfinite += 1
                    continue
                if weight < -1e-8:
                    negative += 1
                    continue
                if weight > 1e-8:
                    weights.append(weight)
            if not weights:
                unweighted += 1
                continue
            max_influences = max(max_influences, len(weights))
            max_error = max(max_error, abs(sum(weights) - 1.0))
    return {
        "vertices": total_vertices,
        "unweighted_vertices": unweighted,
        "max_influences": max_influences,
        "max_weight_error": max_error,
        "nonfinite_weights": nonfinite,
        "negative_weights": negative,
        "rewritten": False,
    }


def normalize_and_validate(meshes: list[bpy.types.Object], arm: bpy.types.Object) -> dict[str, object]:
    bone_names = {bone.name for bone in arm.data.bones}
    unweighted = 0
    max_influences = 0
    max_error = 0.0
    total_vertices = 0
    for obj in sorted(meshes, key=lambda item: (item.name, len(item.data.vertices))):
        groups = {group.index: group for group in obj.vertex_groups}
        valid_indices = {index for index, group in groups.items() if group.name in bone_names}
        valid_names = {groups[index].name for index in valid_indices}
        for vert in obj.data.vertices:
            total_vertices += 1
            pairs = [
                (int(entry.group), float(entry.weight), groups[int(entry.group)].name)
                for entry in vert.groups
                if int(entry.group) in valid_indices and float(entry.weight) > 1e-8
            ]
            if not pairs:
                unweighted += 1
                continue
            # Deterministic order: weight descending, then stable bone ID ascending.
            pairs.sort(key=lambda pair: (-pair[1], pair[2]))
            kept = pairs[:4]
            total = sum(weight for _, weight, _name in kept)
            if total <= 1e-12:
                unweighted += 1
                continue
            normalized = [(index, weight / total, name) for index, weight, name in kept]
            max_influences = max(max_influences, len(normalized))
            current = {name: weight for _index, weight, name in pairs}
            desired = {name: weight for _index, weight, name in normalized}
            needs_rewrite = (
                len(pairs) > 4
                or abs(sum(weight for _index, weight, _name in pairs) - 1.0) > 1e-7
                or any(abs(current.get(name, 0.0) - desired.get(name, 0.0)) > 1e-7 for name in valid_names)
            )
            if needs_rewrite:
                for index in sorted(valid_indices):
                    groups[index].remove([int(vert.index)])
                for index, weight, _name in sorted(normalized, key=lambda item: item[2]):
                    groups[index].add([int(vert.index)], float(weight), "REPLACE")
            max_error = max(max_error, abs(sum(weight for _index, weight, _name in normalized) - 1.0))
    return {
        "vertices": total_vertices,
        "unweighted_vertices": unweighted,
        "max_influences": max_influences,
        "max_weight_error": max_error,
        "rewritten": True,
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
    weighted_bones: set[str] = set()
    weight_mass: dict[str, float] = defaultdict(float)
    bone_names = {bone.name for bone in arm.data.bones}
    for obj in meshes:
        groups = {group.index: group.name for group in obj.vertex_groups if group.name in bone_names}
        for vertex in obj.data.vertices:
            for entry in vertex.groups:
                name = groups.get(int(entry.group))
                if name and float(entry.weight) > 1e-6:
                    weighted_bones.add(name)
                    weight_mass[name] += float(entry.weight)
    preferred_targets = [
        "forearm.R", "forearm.L", "shin.R", "shin.L",
        "upper_arm.R", "upper_arm.L", "hand.R", "hand.L", "foot.R", "foot.L",
    ]
    targets = [name for name in preferred_targets if name in arm.pose.bones and name in weighted_bones]
    if not targets:
        targets = [bone.name for bone in arm.pose.bones if bone.name in weighted_bones]
    if not targets:
        raise RuntimeError("骨骼编辑变形复检没有找到带权重的可测试骨骼")
    if arm.animation_data is not None:
        arm.animation_data.action = None
    reset_pose(arm)
    bpy.context.view_layer.update()
    rest = evaluated_coords(meshes)
    all_points = [point for mesh in rest for point in mesh]
    if not all_points:
        raise RuntimeError("骨骼编辑变形复检没有可评估顶点")
    min_v = Vector((min(p.x for p in all_points), min(p.y for p in all_points), min(p.z for p in all_points)))
    max_v = Vector((max(p.x for p in all_points), max(p.y for p in all_points), max(p.z for p in all_points)))
    diagonal = (max_v - min_v).length
    articulation: dict[str, dict[str, object]] = {}
    overall_max = 0.0
    nonfinite = 0
    for target_name in targets:
        pose_bone = arm.pose.bones.get(target_name)
        if pose_bone is None:
            continue
        saved_mode = pose_bone.rotation_mode
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler = Euler((math.radians(25.0), 0.0, 0.0), "XYZ")
        bpy.context.view_layer.update()
        posed = evaluated_coords(meshes)
        max_disp = 0.0
        finite = 0
        for rest_mesh, posed_mesh in zip(rest, posed):
            for rest_point, posed_point in zip(rest_mesh, posed_mesh):
                if not all(math.isfinite(float(value)) for value in posed_point):
                    nonfinite += 1
                    continue
                finite += 1
                max_disp = max(max_disp, float((posed_point - rest_point).length))
        articulation[target_name] = {
            "rotation_deg": 25.0,
            "max_displacement": round(max_disp, 6),
            "finite_vertices": finite,
            "weight_mass": round(weight_mass.get(target_name, 0.0), 6),
        }
        overall_max = max(overall_max, max_disp)
        pose_bone.rotation_euler = (0.0, 0.0, 0.0)
        pose_bone.rotation_mode = saved_mode
        reset_pose(arm)
        bpy.context.view_layer.update()
    restore_action(arm, original_action, original_slot)
    bpy.context.view_layer.update()
    if nonfinite > 0:
        raise RuntimeError(f"骨骼编辑后出现 {nonfinite} 个非有限变形顶点")
    if overall_max > max(0.5, diagonal * 1.5):
        raise RuntimeError(f"骨骼编辑后异常变形：最大位移 {overall_max:.4f} m")
    if overall_max < 0.0001:
        raise RuntimeError("骨骼编辑后测试骨骼未驱动任何蒙皮变形")
    for name, metrics in articulation.items():
        if float(metrics["max_displacement"]) <= 0.0001:
            raise RuntimeError(f"骨骼 {name} 未驱动其权重区域变形")
    cross_limb = _cross_limb_weight_counts(_cross_limb_weight_signatures(meshes, arm))
    return {
        "test_bones": targets,
        "test_rotation_deg": 25.0,
        "max_displacement": round(overall_max, 6),
        "nonfinite_vertices": nonfinite,
        "model_diagonal": round(diagonal, 6),
        "articulation_checks": articulation,
        "cross_limb_weight_vertices": cross_limb,
        "passed": True,
    }

def _local_envelope_weights(
    point: Vector,
    segments: list[tuple[str, Vector, Vector]],
    *,
    allowed_categories: set[str] | None = None,
    bone_categories: dict[str, str | None] | None = None,
) -> dict[str, float]:
    candidates = segments
    if allowed_categories and bone_categories is not None:
        filtered = [
            segment for segment in segments
            if bone_categories.get(segment[0]) is None or bone_categories.get(segment[0]) in allowed_categories
        ]
        if filtered:
            candidates = filtered
    scored: list[tuple[float, str]] = []
    for name, head, tail in candidates:
        distance = _point_segment_distance(point, head, tail)
        scored.append((1.0 / ((distance + 0.002) ** 4), name))
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = scored[:4]
    total = sum(score for score, _name in chosen)
    if total <= 1e-12 or not math.isfinite(total):
        return {}
    return {name: float(score / total) for score, name in chosen}


def migrate_weights_local(
    meshes: list[bpy.types.Object],
    arm: bpy.types.Object,
    affected: dict[str, set[int]],
    locked: dict[str, set[int]],
) -> dict[str, object]:
    """Recalculate affected-unlocked vertices directly; never bind the full mesh."""
    bone_names = {bone.name for bone in arm.data.bones}
    segments: list[tuple[str, Vector, Vector]] = []
    for bone in arm.data.bones:
        if bone.name not in bone_names:
            continue
        segments.append((
            bone.name,
            arm.matrix_world @ bone.head_local,
            arm.matrix_world @ bone.tail_local,
        ))
    if not segments:
        raise RuntimeError("局部权重重算没有可用骨骼")
    bone_categories = {name: _limb_category_for_bone(name) for name in bone_names}
    before = weight_snapshot(meshes, bone_names)
    cross_before = _cross_limb_weight_signatures(meshes, arm)
    predicted_signatures = dict(cross_before)
    plans: dict[str, dict[int, dict[str, float]]] = {}
    processed_vertices = 0
    change_count = 0

    # Plan every changed vertex first and verify cross-limb safety before any
    # original mesh/vertex group is mutated (failure injection leaves originals intact).
    for obj in meshes:
        allowed = sorted(set(affected.get(obj.name, set())) - set(locked.get(obj.name, set())))
        if not allowed:
            plans[obj.name] = {}
            continue
        mesh_before = before.get(obj.name, {})
        obj_plans: dict[int, dict[str, float]] = {}
        for index in allowed:
            vertex = obj.data.vertices[int(index)]
            point = obj.matrix_world @ vertex.co
            old_pairs = mesh_before.get(int(index), ())
            existing_categories = {
                str(bone_categories.get(name))
                for name, weight in old_pairs
                if float(weight) > 1e-4 and bone_categories.get(name)
            }
            raw = _local_envelope_weights(
                point,
                segments,
                allowed_categories=existing_categories or None,
                bone_categories=bone_categories,
            )
            if not raw:
                raise RuntimeError(f"局部权重重算顶点 {obj.name}:{index} 无法得到有效权重")
            pairs = tuple(sorted((name, round(float(weight), 8)) for name, weight in raw.items() if weight > 1e-8))
            # Normalize after rounding so the stored values still meet the 1e-5 gate.
            total = sum(weight for _name, weight in pairs)
            normalized = {name: weight / total for name, weight in pairs}
            old = mesh_before.get(int(index), ())
            old_float = tuple(sorted((name, float(weight)) for name, weight in old if float(weight) > 1e-8))
            processed_vertices += 1
            if old_float == tuple(sorted(normalized.items())):
                continue
            obj_plans[int(index)] = normalized
            change_count += 1
            key = f"{obj.name}:{int(index)}"
            predicted_signatures[key] = _signature_from_weights(normalized, bone_categories)
        plans[obj.name] = obj_plans

    _ensure_no_new_cross_limb_weights(cross_before, predicted_signatures, "local")

    changed = 0
    for obj in meshes:
        obj_plans = plans.get(obj.name, {})
        if not obj_plans:
            continue
        groups_by_name = {group.name: group for group in obj.vertex_groups if group.name in bone_names}
        for name in sorted(bone_names):
            if name not in groups_by_name:
                groups_by_name[name] = obj.vertex_groups.new(name=name)
        for index, desired in sorted(obj_plans.items()):
            for group in groups_by_name.values():
                try:
                    group.remove([index])
                except RuntimeError:
                    pass
            for name, weight in desired.items():
                if weight > 1e-8:
                    groups_by_name[name].add([index], float(weight), "REPLACE")
            changed += 1

    validation = validate_weights_readonly(meshes, arm)
    return {
        "recalculated": True,
        "method": "local_vertex_envelope",
        "mesh_clone_created": False,
        "full_mesh_recompute": False,
        "processed_vertices": processed_vertices,
        "planned_changed_vertices": change_count,
        "changed_vertices": changed,
        "weight_validation": validation,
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
        meshes = sorted(skinned_meshes(arm), key=lambda item: (item.name, len(item.data.vertices)))
        original_action = arm.animation_data.action if arm.animation_data else None
        original_slot = getattr(arm.animation_data, "action_slot", None) if arm.animation_data else None
        if arm.animation_data:
            arm.animation_data.action = None
        reset_pose(arm)
        bpy.context.view_layer.update()

        source_actions = action_metadata(scene)
        weight_policy = str(cfg.get("weight_policy") or "preserve").strip()
        if weight_policy not in {"preserve", "local", "full"}:
            raise RuntimeError(f"weight_policy 非法: {weight_policy!r}")
        locked_regions: list[dict[str, object]] = []
        raw_locked = cfg.get("locked_regions") or []
        if not isinstance(raw_locked, list) or len(raw_locked) > 64:
            raise RuntimeError("locked_regions 必须是最多 64 项的数组")
        for index, raw_region in enumerate(raw_locked):
            if not isinstance(raw_region, dict):
                raise RuntimeError(f"locked_regions[{index}] 必须为对象")
            center = _vector3(raw_region.get("center"), label=f"locked_regions[{index}].center")
            radius = float(raw_region.get("radius") or 0.0)
            if not math.isfinite(radius) or radius <= 0.0 or radius > 10.0:
                raise RuntimeError(f"locked_regions[{index}].radius 必须为 0–10m 的有限正数")
            locked_regions.append({"center": center, "radius": radius, "label": str(raw_region.get("label") or "")})
        template_cfg = cfg.get("template") if isinstance(cfg.get("template"), dict) else {}
        topology_cfg = template_cfg.get("joint_topology") if isinstance(template_cfg.get("joint_topology"), dict) else {}
        connection_hints = cfg.get("connection_hints") or topology_cfg.get("connections") or {}
        if not isinstance(connection_hints, dict):
            connection_hints = {}
        old_record, rest_source = resolve_rest_record(
            arm,
            supplied_record=cfg.get("rest_record"),
            connection_hints=connection_hints,
            template_id=cfg.get("template_id") or template_cfg.get("id"),
            template_version=cfg.get("template_version") or template_cfg.get("version"),
            source_sha256=input_sha_before,
        )
        working_base = align_record_heads_to_actual_armature(arm, old_record)
        rest = apply_rest_edits(arm, cfg.get("edits") or [], working_base)
        changed_bones = changed_bone_names(working_base, rest)
        if not changed_bones:
            raise RuntimeError("骨骼编辑没有改变任何 rest 位置或长度")
        rest["provenance"] = "bone_edit"
        rest["estimated"] = bool(old_record.get("estimated"))
        refresh_record_hashes(rest)
        apply_to_edit_bones(arm, rest)
        actual_heads, actual_parents = _actual_armature_contract(arm)
        compatibility_errors = validate_rest_record(
            rest,
            actual_heads=actual_heads,
            actual_parents=actual_parents,
            check_signature=True,
            position_tolerance_m=REST_RECORD_EPSILON_M,
        )
        if compatibility_errors:
            raise RuntimeError("应用骨骼编辑后导出骨架与 rest record 不一致: " + "; ".join(compatibility_errors[:12]))
        migration = apply_locked_weight_policy(
            meshes,
            arm,
            old_record=old_record,
            new_record=rest,
            changed_bones=set(changed_bones),
            policy=weight_policy,
            locked_regions=locked_regions,
        )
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
        arm["was_bone_rest_schema_version"] = REST_SCHEMA_VERSION
        scene.frame_set(0)
        detach_armature_for_export(meshes, arm)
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
            "source_rest_record": old_record,
            "source_rest_record_sha256": record_sha256(old_record),
            "rest_record": rest,
            "rest_record_sha256": record_sha256(rest),
            "output_glb_sha256": sha256_file(output_glb),
            "rest_source": rest_source,
            "source_rest_pose": rest_pose_public(arm, old_record),
            "rest_pose": rest_pose_public(arm, rest),
            "changed_bones": changed_bones,
            "weight_policy": weight_policy,
            "locked_regions": locked_regions,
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
