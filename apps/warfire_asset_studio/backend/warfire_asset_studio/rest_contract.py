"""Pure-Python versioned rest-skeleton contract shared by API and Blender adapters.

The authoritative record lives in ``was_bone_rest`` GLB extras and in the
version manifest.  Joint coordinates are stored once in armature-local glTF
space; bones reference stable joint IDs.  The legacy flat ``bones.head/tail``
fields are materialized for compatibility but are always derived from joints.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from typing import Any, Iterable, Mapping, Sequence


REST_SCHEMA_VERSION = 2
REST_RULE_VERSION = "was-rest-skeleton-v5"
REST_COORDINATE_SPACE = "armature_local_gltf"
REST_UNITS = "meters"
REST_CONNECTION_TYPES = {"root", "shared", "offset", "detached"}
REST_TAIL_SOURCES = {
    "authored", "inherited", "legacy_v1", "importer_inferred", "fallback_bone_axis",
    "bind_report", "bind_report_unverified", "editable_blend", "editable_blend_unverified",
}
REST_INFERRED_TAIL_SOURCES = {
    "importer_inferred", "legacy_v1", "fallback_bone_axis",
    "bind_report_unverified", "editable_blend_unverified",
}
REST_INFERRED_PROVENANCE = {
    "legacy_glb_inferred", "legacy_v1_migrated", "importer_inferred",
    "editable_blend_unverified", "bind_report_unverified",
}
REST_CONNECTION_EPSILON_M = 0.0001
REST_RECORD_EPSILON_M = 0.0001


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} 包含布尔值")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} 包含非数字参数") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} 包含非有限数值")
    return number


def _vec3(value: Any, label: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{label} 必须为 3 分量坐标")
    return [round(_finite_number(item, label), 6) for item in value]


def _vec3_float(value: Any, label: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{label} 必须为 3 分量坐标")
    return [_finite_number(item, label) for item in value]


def distance(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def _sub(a: Sequence[float], b: Sequence[float]) -> list[float]:
    return [float(x) - float(y) for x, y in zip(a, b)]


def _add(a: Sequence[float], b: Sequence[float]) -> list[float]:
    return [float(x) + float(y) for x, y in zip(a, b)]


def _scale(a: Sequence[float], factor: float) -> list[float]:
    return [float(x) * factor for x in a]


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(float(x) * float(y) for x, y in zip(a, b))


def _cross(a: Sequence[float], b: Sequence[float]) -> list[float]:
    return [
        float(a[1]) * float(b[2]) - float(a[2]) * float(b[1]),
        float(a[2]) * float(b[0]) - float(a[0]) * float(b[2]),
        float(a[0]) * float(b[1]) - float(a[1]) * float(b[0]),
    ]


def _norm(a: Sequence[float]) -> float:
    return math.sqrt(max(0.0, _dot(a, a)))


def _normalize(a: Sequence[float], fallback: Sequence[float] = (1.0, 0.0, 0.0)) -> list[float]:
    length = _norm(a)
    if length <= 1e-12:
        return [float(v) for v in fallback]
    return [float(v) / length for v in a]


def _orthonormal_axes(value: Any, label: str) -> list[list[float]]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{label} 必须包含三个局部轴向量")
    raw = [_normalize(_vec3_float(axis, f"{label}[{index}]")) for index, axis in enumerate(value)]
    # Preserve the stored X/Z orientation while deriving a deterministic
    # orthonormal basis.  Y remains the bone segment direction.
    y_axis = raw[1]
    x_axis = _sub(raw[0], _scale(y_axis, _dot(raw[0], y_axis)))
    if _norm(x_axis) <= 1e-7:
        candidate = [1.0, 0.0, 0.0] if abs(y_axis[0]) < 0.8 else [0.0, 0.0, 1.0]
        x_axis = _sub(candidate, _scale(y_axis, _dot(candidate, y_axis)))
    x_axis = _normalize(x_axis)
    z_axis = _normalize(_cross(x_axis, y_axis))
    x_axis = _normalize(_cross(y_axis, z_axis))
    return [
        [round(v, 8) for v in x_axis],
        [round(v, 8) for v in y_axis],
        [round(v, 8) for v in z_axis],
    ]


def _rotation_between(old_direction: Sequence[float], new_direction: Sequence[float]) -> list[list[float]]:
    """Return a 3x3 rotation matrix taking old unit vector to new unit vector."""
    a = _normalize(old_direction)
    b = _normalize(new_direction)
    cosine = max(-1.0, min(1.0, _dot(a, b)))
    if cosine >= 1.0 - 1e-12:
        return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    if cosine <= -1.0 + 1e-12:
        candidate = [1.0, 0.0, 0.0] if abs(a[0]) < 0.8 else [0.0, 1.0, 0.0]
        axis = _normalize(_cross(a, candidate))
        # 180 degrees around axis: R = 2aa^T - I
        return [
            [round(2.0 * axis[i] * axis[j] - (1.0 if i == j else 0.0), 12) for j in range(3)]
            for i in range(3)
        ]
    axis = _normalize(_cross(a, b))
    angle = math.acos(cosine)
    x, y, z = axis
    c = math.cos(angle)
    s = math.sin(angle)
    t = 1.0 - c
    return [
        [c + x * x * t, x * y * t - z * s, x * z * t + y * s],
        [y * x * t + z * s, c + y * y * t, y * z * t - x * s],
        [z * x * t - y * s, z * y * t + x * s, c + z * z * t],
    ]


def _rotate(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    return [
        sum(float(matrix[i][j]) * float(vector[j]) for j in range(3))
        for i in range(3)
    ]


def _transpose_rotate(axes: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    # axes are stored as basis vectors [X, Y, Z]; local coordinates are dot(v, axis).
    return [_dot(vector, axes[index]) for index in range(3)]


def _rebuild_axes_after_direction_change(
    axes: Sequence[Sequence[float]] | None,
    old_head: Sequence[float],
    old_tail: Sequence[float],
    new_head: Sequence[float],
    new_tail: Sequence[float],
) -> list[list[float]] | None:
    if not axes:
        return None
    rotation = _rotation_between(_sub(old_tail, old_head), _sub(new_tail, new_head))
    return [
        [round(v, 8) for v in _rotate(rotation, axis)]
        for axis in axes
    ]


def _parent_depths(parents: Mapping[str, str | None]) -> dict[str, int]:
    depths: dict[str, int] = {}
    for name in sorted(parents):
        depth = 0
        cursor = parents.get(name)
        visited = {name}
        while cursor is not None:
            if cursor in visited:
                raise ValueError(f"骨骼父子关系存在循环: {name}")
            visited.add(cursor)
            depth += 1
            cursor = parents.get(cursor)
        depths[name] = depth
    return depths


def _find_root(parents: Mapping[str, str | None], name: str) -> str:
    cursor = name
    while parents.get(cursor) is not None:
        nxt = parents[cursor]
        if nxt is None or nxt not in parents:
            break
        cursor = str(nxt)
    return cursor


class _UnionFind:
    def __init__(self, keys: Iterable[str]):
        self.parent = {str(key): str(key) for key in keys}

    def find(self, key: str) -> str:
        root = key
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[key] != key:
            nxt = self.parent[key]
            self.parent[key] = root
            key = nxt
        return root

    def union(self, left: str, right: str) -> None:
        a, b = self.find(left), self.find(right)
        if a == b:
            return
        if a < b:
            self.parent[b] = a
        else:
            self.parent[a] = b


def _topology_hash_core(record: Mapping[str, Any]) -> dict[str, Any]:
    bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    joints = record.get("joints") if isinstance(record.get("joints"), dict) else {}
    topology_bones: dict[str, Any] = {}
    for name in sorted(bones):
        item = bones[name] if isinstance(bones[name], dict) else {}
        connection = item.get("parent_connection") if isinstance(item.get("parent_connection"), dict) else {}
        topology_bones[name] = {
            "parent": item.get("parent"),
            "head_joint": item.get("head_joint"),
            "tail_joint": item.get("tail_joint"),
            "parent_connection": {
                "type": connection.get("type"),
                "anchor_joint": connection.get("anchor_joint"),
            },
        }
    return {
        "schema_version": REST_SCHEMA_VERSION,
        "rule_version": REST_RULE_VERSION,
        "coordinate_space": REST_COORDINATE_SPACE,
        "units": REST_UNITS,
        "template_id": record.get("template_id"),
        "template_version": record.get("template_version"),
        "joint_ids": sorted(joints),
        "bones": topology_bones,
    }


def _signature_core(record: Mapping[str, Any]) -> dict[str, Any]:
    bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    joints = record.get("joints") if isinstance(record.get("joints"), dict) else {}
    signed_bones: dict[str, Any] = {}
    for name in sorted(bones):
        item = bones[name] if isinstance(bones[name], dict) else {}
        connection = item.get("parent_connection") if isinstance(item.get("parent_connection"), dict) else {}
        signed_bones[name] = {
            "parent": item.get("parent"),
            "head_joint": item.get("head_joint"),
            "tail_joint": item.get("tail_joint"),
            "parent_connection": {
                "type": connection.get("type"),
                "anchor_joint": connection.get("anchor_joint"),
                "anchor": connection.get("anchor"),
                "local_offset": connection.get("local_offset"),
            },
            "axes": item.get("axes"),
            "tail_source": item.get("tail_source"),
        }
    signed_joints = {
        key: [round(_finite_number(v, f"joints.{key}"), 6) for v in joints[key]]
        for key in sorted(joints)
    }
    return {
        "schema_version": REST_SCHEMA_VERSION,
        "rule_version": REST_RULE_VERSION,
        "coordinate_space": REST_COORDINATE_SPACE,
        "units": REST_UNITS,
        "template_id": record.get("template_id"),
        "template_version": record.get("template_version"),
        "provenance": record.get("provenance"),
        "estimated": record.get("estimated"),
        "source_artifact_sha256": record.get("source_artifact_sha256"),
        "joints": signed_joints,
        "bones": signed_bones,
    }


def refresh_record_hashes(record: dict[str, Any]) -> dict[str, Any]:
    record["schema_version"] = REST_SCHEMA_VERSION
    record["rule_version"] = REST_RULE_VERSION
    record["coordinate_space"] = REST_COORDINATE_SPACE
    record["units"] = REST_UNITS
    record["topology_hash"] = sha256_json(_topology_hash_core(record))
    record["signature"] = "sha256:" + sha256_json(_signature_core(record))
    return record


def build_rest_record(
    bones: Mapping[str, Mapping[str, Any]] | Iterable[Mapping[str, Any]],
    *,
    armature_name: str = "Armature",
    template_id: str | None = None,
    template_version: str | None = None,
    provenance: str = "bind_template",
    source_artifact_sha256: str | None = None,
    estimated: bool = False,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    if isinstance(bones, Mapping):
        for name, raw in bones.items():
            rows.append({"name": str(name), **dict(raw)})
    else:
        rows = [dict(item) for item in bones]
    rows.sort(key=lambda item: str(item.get("name") or ""))
    if not rows:
        raise ValueError("骨架记录没有任何骨骼")
    raw_by_name: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = str(row.get("name") or "").strip()
        if not name or name in raw_by_name:
            raise ValueError(f"骨骼名非法或重复: {name!r}")
        raw_by_name[name] = row
    parents = {
        name: (str(row.get("parent")) if row.get("parent") is not None else None)
        for name, row in raw_by_name.items()
    }
    for name, parent in parents.items():
        if parent is not None and parent not in raw_by_name:
            raise ValueError(f"骨骼 {name} 引用了不存在的父骨骼 {parent}")
    depths = _parent_depths(parents)

    endpoint_keys: list[str] = []
    for name in sorted(raw_by_name):
        endpoint_keys.extend([f"{name}:head", f"{name}:tail"])
    uf = _UnionFind(endpoint_keys)
    hints: dict[str, dict[str, Any]] = {}
    for name in sorted(raw_by_name):
        row = raw_by_name[name]
        parent = parents[name]
        if parent is None:
            continue
        hint = row.get("connection_hint") or row.get("parent_connection_hint") or {}
        hint = dict(hint) if isinstance(hint, Mapping) else {}
        hints[name] = hint
        parent_tail = _vec3(raw_by_name[parent].get("tail"), f"{parent}.tail")
        child_head = _vec3(row.get("head"), f"{name}.head")
        gap = distance(parent_tail, child_head)
        hint_type = str(hint.get("type") or "").strip()
        if hint_type in {"offset", "detached", "root"}:
            continue
        if gap <= REST_CONNECTION_EPSILON_M:
            uf.union(f"{parent}:tail", f"{name}:head")
        elif hint_type == "shared":
            raise ValueError(f"显式 shared 连接不成立: {parent}.tail -> {name}.head gap={gap:.6f}m")

    groups: dict[str, list[str]] = {}
    for endpoint in endpoint_keys:
        groups.setdefault(uf.find(endpoint), []).append(endpoint)

    joint_for_endpoint: dict[str, str] = {}
    joints: dict[str, list[float]] = {}
    for members in groups.values():
        members = sorted(members)
        def anchor_rank(endpoint: str) -> tuple[int, int, str]:
            bone_name, role = endpoint.rsplit(":", 1)
            return (depths.get(bone_name, 0), 0 if role == "tail" else 1, endpoint)
        anchor = min(members, key=anchor_rank)
        anchor_bone, anchor_role = anchor.rsplit(":", 1)
        anchor_row = raw_by_name[anchor_bone]
        joint_id = f"joint.{anchor_bone}.{anchor_role}"
        coordinate = _vec3(anchor_row.get(anchor_role), f"{anchor_bone}.{anchor_role}")
        joints[joint_id] = coordinate
        for member in members:
            joint_for_endpoint[member] = joint_id
    joints = {key: joints[key] for key in sorted(joints)}

    record_bones: dict[str, dict[str, Any]] = {}
    for name in sorted(raw_by_name):
        row = raw_by_name[name]
        parent = parents[name]
        head_joint = joint_for_endpoint[f"{name}:head"]
        tail_joint = joint_for_endpoint[f"{name}:tail"]
        axes = None
        if row.get("axes") is not None:
            axes = _orthonormal_axes(row["axes"], f"{name}.axes")
        if parent is None:
            connection: dict[str, Any] = {"type": "root"}
        else:
            parent_item = raw_by_name[parent]
            parent_tail_joint = joint_for_endpoint[f"{parent}:tail"]
            if head_joint == parent_tail_joint:
                connection = {"type": "shared"}
            else:
                hint = hints.get(name) or {}
                hint_type = str(hint.get("type") or "detached")
                if hint_type == "offset":
                    anchor_role = str(hint.get("anchor") or "head")
                    if anchor_role not in {"head", "tail"}:
                        anchor_role = "head"
                    anchor_joint = joint_for_endpoint[f"{parent}:{anchor_role}"]
                    anchor_position = joints[anchor_joint]
                    child_position = joints[head_joint]
                    offset_world = _sub(child_position, anchor_position)
                    if parent_item.get("axes") is not None:
                        parent_axes = _orthonormal_axes(parent_item["axes"], f"{parent}.axes")
                        local_offset = [round(value, 8) for value in _transpose_rotate(parent_axes, offset_world)]
                    else:
                        local_offset = [round(value, 8) for value in offset_world]
                    connection = {
                        "type": "offset",
                        "anchor": anchor_role,
                        "anchor_joint": anchor_joint,
                        "local_offset": local_offset,
                    }
                else:
                    connection = {"type": "detached"}
        item: dict[str, Any] = {
            "id": name,
            "parent": parent,
            "head_joint": head_joint,
            "tail_joint": tail_joint,
            "head": joints[head_joint],
            "tail": joints[tail_joint],
            "parent_connection": connection,
            "tail_source": str(row.get("tail_source") or ("authored" if not estimated else "importer_inferred")),
        }
        if axes is not None:
            item["axes"] = axes
        if row.get("roll") is not None:
            item["roll"] = round(_finite_number(row["roll"], f"{name}.roll"), 8)
        record_bones[name] = item

    record: dict[str, Any] = {
        "schema_version": REST_SCHEMA_VERSION,
        "rule_version": REST_RULE_VERSION,
        "coordinate_space": REST_COORDINATE_SPACE,
        "units": REST_UNITS,
        "armature_name": str(armature_name or "Armature"),
        "template_id": template_id,
        "template_version": template_version,
        "provenance": provenance,
        "estimated": bool(estimated),
        "source_artifact_sha256": source_artifact_sha256,
        "joints": joints,
        "bones": record_bones,
    }
    refresh_record_hashes(record)
    return record


def record_sha256(record: Mapping[str, Any]) -> str:
    return sha256_json(record)


def materialize_bone_endpoints(record: dict[str, Any]) -> None:
    joints = record.get("joints") if isinstance(record.get("joints"), dict) else {}
    bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    for name, item in bones.items():
        if not isinstance(item, dict):
            continue
        head_joint = str(item.get("head_joint") or "")
        tail_joint = str(item.get("tail_joint") or "")
        if head_joint not in joints or tail_joint not in joints:
            raise ValueError(f"骨骼 {name} 引用了不存在的 joint")
        item["head"] = [round(float(v), 6) for v in joints[head_joint]]
        item["tail"] = [round(float(v), 6) for v in joints[tail_joint]]


def refresh_offset_metadata(record: dict[str, Any]) -> None:
    bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    joints = record.get("joints") if isinstance(record.get("joints"), dict) else {}
    for name, item in bones.items():
        if not isinstance(item, dict):
            continue
        connection = item.get("parent_connection")
        if not isinstance(connection, dict) or connection.get("type") != "offset":
            continue
        parent = item.get("parent")
        parent_item = bones.get(parent) if isinstance(parent, str) else None
        anchor_joint = str(connection.get("anchor_joint") or "")
        head_joint = str(item.get("head_joint") or "")
        if anchor_joint not in joints or head_joint not in joints:
            continue
        offset_world = _sub(joints[head_joint], joints[anchor_joint])
        parent_axes = parent_item.get("axes") if isinstance(parent_item, dict) else None
        if isinstance(parent_axes, list) and len(parent_axes) == 3:
            local = _transpose_rotate(parent_axes, offset_world)
        else:
            local = offset_world
        connection["local_offset"] = [round(float(v), 8) for v in local]


def _subtree_joint_ids(record: Mapping[str, Any], root_bone: str) -> set[str]:
    bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    subtree_bones: set[str] = {root_bone}
    changed = True
    while changed:
        changed = False
        for name, item in bones.items():
            if not isinstance(item, dict) or name in subtree_bones:
                continue
            if item.get("parent") in subtree_bones:
                subtree_bones.add(name)
                changed = True
    result: set[str] = set()
    for name in subtree_bones:
        item = bones.get(name)
        if isinstance(item, dict):
            if item.get("head_joint"):
                result.add(str(item["head_joint"]))
            if item.get("tail_joint"):
                result.add(str(item["tail_joint"]))
    return result


def _rotation_transform_point(
    point: Sequence[float],
    *,
    old_head: Sequence[float],
    new_head: Sequence[float],
    rotation: Sequence[Sequence[float]],
) -> list[float]:
    relative = _sub(point, old_head)
    return [round(v, 6) for v in _add(new_head, _rotate(rotation, relative))]


def apply_rest_edits(
    record: Mapping[str, Any],
    edits: Iterable[Mapping[str, Any]],
) -> dict[str, Any]:
    """Apply world/local coordinate edits expressed in record coordinate space.

    ``edits`` entries contain ``bone`` plus optional ``head`` / ``tail`` points
    already converted to the record's armature-local glTF space.  Explicit
    shared-joint coordinates must agree.  Offset branches follow a changed
    parent frame unless the branch was edited explicitly.
    """
    working = copy.deepcopy(dict(record))
    materialize_bone_endpoints(working)
    bones = working.get("bones") if isinstance(working.get("bones"), dict) else {}
    joints = working.get("joints") if isinstance(working.get("joints"), dict) else {}
    old_joints = remove_rounding_copy(joints)
    old_bones = copy.deepcopy(bones)
    explicit_targets: dict[str, list[float]] = {}
    explicit_bones: set[str] = set()

    raw_edits = list(edits)
    if not raw_edits:
        raise ValueError("骨骼编辑至少需要一处坐标修改")
    for index, raw in enumerate(raw_edits):
        if not isinstance(raw, Mapping):
            raise ValueError(f"第 {index + 1} 个骨骼编辑条目格式非法")
        name = str(raw.get("bone") or "").strip()
        if name not in bones:
            raise ValueError(f"骨骼编辑目标不存在: {name or '<empty>'}")
        explicit_bones.add(name)
        item = bones[name]
        for endpoint in ("head", "tail"):
            if endpoint not in raw or raw.get(endpoint) is None:
                continue
            joint_id = str(item.get(f"{endpoint}_joint") or "")
            if joint_id not in joints:
                raise ValueError(f"骨骼 {name}.{endpoint} 未绑定 joint")
            target = _vec3(raw[endpoint], f"edits[{index}].{endpoint}")
            previous = explicit_targets.get(joint_id)
            if previous is not None and distance(previous, target) > REST_RECORD_EPSILON_M:
                raise ValueError(f"共享关节 {joint_id} 收到冲突坐标")
            explicit_targets[joint_id] = target
    if not explicit_targets:
        raise ValueError("骨骼编辑没有改变任何 joint 坐标")
    for joint_id, target in explicit_targets.items():
        joints[joint_id] = target

    depths = _parent_depths({name: (item.get("parent") if isinstance(item, dict) else None) for name, item in bones.items()})
    offset_children: dict[str, list[str]] = {}
    for name, item in bones.items():
        if not isinstance(item, dict):
            continue
        connection = item.get("parent_connection") if isinstance(item.get("parent_connection"), dict) else {}
        if connection.get("type") == "offset" and isinstance(item.get("parent"), str):
            offset_children.setdefault(str(item["parent"]), []).append(name)
    for children in offset_children.values():
        children.sort()

    # Start from explicit targets, then propagate changed parent frames to
    # offset branches that contain no explicitly submitted joint.
    touched_joints = set(explicit_targets)
    queue = sorted(bones, key=lambda name: (depths.get(name, 0), name))
    processed: set[str] = set()
    iterations = 0
    while queue and iterations < max(8, len(bones) * 2):
        iterations += 1
        next_queue: list[str] = []
        for parent_name in queue:
            if parent_name in processed:
                continue
            processed.add(parent_name)
            parent = bones.get(parent_name)
            if not isinstance(parent, dict):
                continue
            head_joint = str(parent.get("head_joint") or "")
            tail_joint = str(parent.get("tail_joint") or "")
            if head_joint not in old_joints or tail_joint not in old_joints:
                continue
            old_head = old_joints[head_joint]
            old_tail = old_joints[tail_joint]
            new_head = joints.get(head_joint)
            new_tail = joints.get(tail_joint)
            if not isinstance(new_head, list) or not isinstance(new_tail, list):
                continue
            if distance(old_head, new_head) <= 1e-8 and distance(old_tail, new_tail) <= 1e-8:
                continue
            rotation = _rotation_between(_sub(old_tail, old_head), _sub(new_tail, new_head))
            for child_name in offset_children.get(parent_name, []):
                subtree_joints = _subtree_joint_ids(working, child_name)
                if subtree_joints & set(explicit_targets):
                    continue
                for joint_id in sorted(subtree_joints):
                    if joint_id not in joints:
                        continue
                    joints[joint_id] = _rotation_transform_point(
                        joints[joint_id],
                        old_head=old_head,
                        new_head=new_head,
                        rotation=rotation,
                    )
                    touched_joints.add(joint_id)
                # Child frame changed: allow its own offset descendants to follow.
                next_queue.append(child_name)
        queue = sorted(set(next_queue), key=lambda name: (depths.get(name, 0), name))

    # Update bone axes only for bones whose segment frame changed.
    for name in sorted(bones):
        item = bones.get(name)
        old_item = old_bones.get(name)
        if not isinstance(item, dict) or not isinstance(old_item, dict):
            continue
        head_joint = str(item.get("head_joint") or "")
        tail_joint = str(item.get("tail_joint") or "")
        if head_joint not in old_joints or tail_joint not in old_joints:
            continue
        old_head = old_joints[head_joint]
        old_tail = old_joints[tail_joint]
        new_head = joints[head_joint]
        new_tail = joints[tail_joint]
        if distance(old_head, new_head) <= 1e-8 and distance(old_tail, new_tail) <= 1e-8:
            continue
        axes = old_item.get("axes") if isinstance(old_item.get("axes"), list) else None
        new_axes = _rebuild_axes_after_direction_change(axes, old_head, old_tail, new_head, new_tail)
        if new_axes is not None:
            item["axes"] = new_axes
    materialize_bone_endpoints(working)
    refresh_offset_metadata(working)
    result_errors = validate_rest_record(working, check_signature=False)
    if result_errors:
        raise ValueError("骨骼拓扑编辑结果非法: " + "; ".join(result_errors[:12]))
    refresh_record_hashes(working)
    return working


def remove_rounding_copy(joints: Mapping[str, Any]) -> dict[str, list[float]]:
    return {
        str(key): [float(v) for v in value]
        for key, value in joints.items()
        if isinstance(value, (list, tuple)) and len(value) == 3
    }


def validate_rest_record(
    record: Mapping[str, Any],
    *,
    actual_heads: Mapping[str, Sequence[float]] | None = None,
    actual_parents: Mapping[str, str | None] | None = None,
    check_signature: bool = True,
    position_tolerance_m: float = REST_RECORD_EPSILON_M,
) -> list[str]:
    errors: list[str] = []
    if not isinstance(record, Mapping):
        return ["was_bone_rest 必须是对象"]
    if record.get("schema_version") != REST_SCHEMA_VERSION:
        errors.append(f"unsupported_schema_version:{record.get('schema_version')!r}")
    if record.get("rule_version") != REST_RULE_VERSION:
        errors.append(f"unsupported_rule_version:{record.get('rule_version')!r}")
    if record.get("coordinate_space") != REST_COORDINATE_SPACE:
        errors.append(f"unsupported_coordinate_space:{record.get('coordinate_space')!r}")
    if record.get("units") != REST_UNITS:
        errors.append(f"unsupported_units:{record.get('units')!r}")
    estimated = record.get("estimated")
    if not isinstance(estimated, bool):
        errors.append("estimated_must_be_bool")
    provenance = record.get("provenance")
    if (
        not isinstance(provenance, str)
        or not provenance
        or len(provenance) > 128
        or re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", provenance) is None
    ):
        errors.append(f"provenance_invalid:{provenance!r}")
    elif estimated is False and provenance in REST_INFERRED_PROVENANCE:
        errors.append(f"provenance={provenance} 要求 estimated=true")
    source_artifact_sha = record.get("source_artifact_sha256")
    if source_artifact_sha is not None and (
        not isinstance(source_artifact_sha, str)
        or re.fullmatch(r"[0-9a-f]{64}", source_artifact_sha) is None
    ):
        errors.append("source_artifact_sha256_invalid")
    joints_raw = record.get("joints")
    bones_raw = record.get("bones")
    if not isinstance(joints_raw, Mapping) or not joints_raw:
        errors.append("joints_missing")
        joints_raw = {}
    if not isinstance(bones_raw, Mapping) or not bones_raw:
        errors.append("bones_missing")
        bones_raw = {}
    joints: dict[str, list[float]] = {}
    for key, value in joints_raw.items():
        try:
            joints[str(key)] = _vec3(value, f"joints.{key}")
        except ValueError as exc:
            errors.append(str(exc))
    parents: dict[str, str | None] = {}
    for name, item in bones_raw.items():
        if not isinstance(item, Mapping):
            errors.append(f"bones.{name} 必须是对象")
            continue
        parent = item.get("parent")
        if parent is not None and not isinstance(parent, str):
            errors.append(f"bones.{name}.parent 非法")
            parent = None
        parents[str(name)] = parent
    try:
        _parent_depths(parents)
    except ValueError as exc:
        errors.append(str(exc))
    for name, parent in parents.items():
        if parent is not None and parent not in bones_raw:
            errors.append(f"bones.{name}.parent 不存在: {parent}")
    for name, item in bones_raw.items():
        if not isinstance(item, Mapping):
            continue
        head_joint = item.get("head_joint")
        tail_joint = item.get("tail_joint")
        if head_joint not in joints:
            errors.append(f"bones.{name}.head_joint 未定义: {head_joint}")
            continue
        if tail_joint not in joints:
            errors.append(f"bones.{name}.tail_joint 未定义: {tail_joint}")
            continue
        if distance(joints[str(head_joint)], joints[str(tail_joint)]) <= 1e-6:
            errors.append(f"bones.{name} 长度过短")
        if item.get("head") is not None:
            try:
                materialized_head = _vec3(item.get("head"), f"bones.{name}.head")
                if distance(materialized_head, joints[str(head_joint)]) > 1e-5:
                    errors.append(f"bones.{name}.head 与 joint 不一致")
            except ValueError as exc:
                errors.append(str(exc))
        if item.get("tail") is not None:
            try:
                materialized_tail = _vec3(item.get("tail"), f"bones.{name}.tail")
                if distance(materialized_tail, joints[str(tail_joint)]) > 1e-5:
                    errors.append(f"bones.{name}.tail 与 joint 不一致")
            except ValueError as exc:
                errors.append(str(exc))
        connection = item.get("parent_connection")
        if not isinstance(connection, Mapping):
            errors.append(f"bones.{name}.parent_connection 缺失")
            continue
        ctype = connection.get("type")
        if ctype not in REST_CONNECTION_TYPES:
            errors.append(f"bones.{name}.parent_connection.type 非法: {ctype!r}")
            continue
        tail_source = item.get("tail_source")
        if tail_source not in REST_TAIL_SOURCES:
            errors.append(f"bones.{name}.tail_source 非法: {tail_source!r}")
        elif estimated is False and tail_source in REST_INFERRED_TAIL_SOURCES:
            errors.append(f"bones.{name}.tail_source={tail_source} 要求 estimated=true")
        allowed_connection_keys = (
            {"type", "anchor", "anchor_joint", "local_offset"}
            if ctype == "offset" else {"type"}
        )
        forbidden_connection_fields = sorted(set(connection) - allowed_connection_keys)
        if forbidden_connection_fields:
            errors.append(
                f"bones.{name}.parent_connection.{ctype} forbids_fields: {forbidden_connection_fields}"
            )
        parent = item.get("parent")
        if parent is None:
            if ctype != "root":
                errors.append(f"bones.{name} 为根骨骼但连接类型不是 root")
        else:
            if ctype == "root":
                errors.append(f"bones.{name} 为非根骨骼，parent_connection.type 不能为 root")
            parent_item = bones_raw.get(parent)
            if isinstance(parent_item, Mapping):
                parent_tail_joint = parent_item.get("tail_joint")
                is_shared = head_joint == parent_tail_joint
                if ctype == "shared" and not is_shared:
                    errors.append(f"bones.{name} 标为 shared 但未共享父尾 joint")
                if ctype == "offset":
                    anchor = connection.get("anchor")
                    if anchor not in {"head", "tail"}:
                        errors.append(f"bones.{name}.offset anchor 缺失或非法: {anchor!r}")
                    anchor_joint = connection.get("anchor_joint")
                    if anchor_joint not in joints:
                        errors.append(f"bones.{name}.offset anchor_joint 不存在")
                    elif anchor in {"head", "tail"} and isinstance(parent_item, Mapping):
                        expected_anchor_joint = parent_item.get(f"{anchor}_joint")
                        if anchor_joint != expected_anchor_joint:
                            errors.append(f"bones.{name}.offset anchor_joint 与父骨 {anchor} 不一致")
                    offset = connection.get("local_offset")
                    if not isinstance(offset, (list, tuple)) or len(offset) != 3:
                        errors.append(f"bones.{name}.local_offset 缺失")
                    elif anchor_joint in joints and isinstance(parent_item, Mapping):
                        parent_axes = parent_item.get("axes")
                        anchor_position = joints[str(anchor_joint)]
                        world_offset = _sub(joints[str(head_joint)], anchor_position)
                        if isinstance(parent_axes, list) and len(parent_axes) == 3:
                            expected = _transpose_rotate(parent_axes, world_offset)
                        else:
                            expected = world_offset
                        if distance([float(v) for v in offset], expected) > 5e-4:
                            errors.append(f"bones.{name}.local_offset 与 joint 不一致")
                if ctype == "detached" and is_shared:
                    errors.append(f"bones.{name} 标为 detached 但意外共享父尾 joint")
        axes = item.get("axes")
        if axes is not None:
            try:
                _orthonormal_axes(axes, f"bones.{name}.axes")
            except ValueError as exc:
                errors.append(str(exc))
    if actual_heads is not None:
        missing_actual_heads = sorted(set(bones_raw) - set(actual_heads))
        if missing_actual_heads:
            errors.append(f"actual_heads_missing_record_bones:{','.join(missing_actual_heads[:12])}")
        extra_actual_heads = sorted(set(actual_heads) - set(bones_raw))
        if extra_actual_heads:
            errors.append(f"actual_heads_extra_bones:{','.join(extra_actual_heads[:12])}")
        for name, head in actual_heads.items():
            if name not in bones_raw or not isinstance(bones_raw[name], Mapping):
                continue
            head_joint = bones_raw[name].get("head_joint")
            if head_joint in joints:
                delta = distance(actual_heads[name], joints[str(head_joint)])
                if delta > position_tolerance_m:
                    errors.append(f"bones.{name}.head 与实际节点不一致: {delta:.6f}m")
    if actual_parents is not None:
        missing_actual_parents = sorted(set(bones_raw) - set(actual_parents))
        if missing_actual_parents:
            errors.append(f"actual_parents_missing_record_bones:{','.join(missing_actual_parents[:12])}")
        extra_actual_parents = sorted(set(actual_parents) - set(bones_raw))
        if extra_actual_parents:
            errors.append(f"actual_parents_extra_bones:{','.join(extra_actual_parents[:12])}")
        for name, parent in actual_parents.items():
            if name in parents and parents[name] != parent:
                errors.append(f"bones.{name}.parent 与实际层级不一致: {parents[name]!r} != {parent!r}")
    if check_signature:
        if record.get("topology_hash") != sha256_json(_topology_hash_core(record)):
            errors.append("topology_hash_mismatch")
        expected_signature = "sha256:" + sha256_json(_signature_core(record))
        if record.get("signature") != expected_signature:
            errors.append("signature_mismatch")
    return errors


def record_to_bone_map(
    record: Mapping[str, Any],
    *,
    transform_point: Any | None = None,
    transform_axes: Any | None = None,
) -> dict[str, dict[str, Any]]:
    """Expand a canonical record into the frontend-compatible BoneRestMap."""
    errors = validate_rest_record(record)
    if errors:
        raise ValueError("; ".join(errors))
    joints = record["joints"]
    result: dict[str, dict[str, Any]] = {}
    for name, item in record["bones"].items():
        if not isinstance(item, Mapping):
            continue
        head = [float(v) for v in joints[str(item["head_joint"])]]
        tail = [float(v) for v in joints[str(item["tail_joint"])]]
        if transform_point is not None:
            head = [float(v) for v in transform_point(head)]
            tail = [float(v) for v in transform_point(tail)]
        axes = copy.deepcopy(item.get("axes")) if item.get("axes") is not None else None
        if axes is not None and transform_axes is not None:
            axes = transform_axes(axes)
        result[str(name)] = {
            "parent": item.get("parent"),
            "head": [round(v, 6) for v in head],
            "tail": [round(v, 6) for v in tail],
            "head_joint": item.get("head_joint"),
            "tail_joint": item.get("tail_joint"),
            "parent_connection": copy.deepcopy(item.get("parent_connection")),
            "tail_source": item.get("tail_source"),
            **( {"axes": axes} if axes is not None else {}),
        }
    return result


def _bone_subtree_names(record: Mapping[str, Any], root: str) -> list[str]:
    bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    selected = {root}
    changed = True
    while changed:
        changed = False
        for name, item in bones.items():
            if name in selected or not isinstance(item, Mapping):
                continue
            if item.get("parent") in selected:
                selected.add(name)
                changed = True
    return sorted(selected)


def _joint_reference(record: Mapping[str, Any], joint_id: str) -> tuple[str, str] | None:
    bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    for name in sorted(bones):
        item = bones.get(name)
        if not isinstance(item, Mapping):
            continue
        if item.get("head_joint") == joint_id:
            return name, "head"
        if item.get("tail_joint") == joint_id:
            return name, "tail"
    return None


def _mirror_name(name: str) -> str | None:
    if name.endswith(".L"):
        return f"{name[:-2]}.R"
    if name.endswith(".R"):
        return f"{name[:-2]}.L"
    if name.endswith("_L"):
        return f"{name[:-2]}_R"
    if name.endswith("_R"):
        return f"{name[:-2]}_L"
    return None


def _symmetry_axis_x(
    record: Mapping[str, Any],
    *,
    exclude_names: Iterable[str] = (),
) -> float:
    joints = record.get("joints") if isinstance(record.get("joints"), dict) else {}
    bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    excluded = {str(name) for name in exclude_names}
    values: list[float] = []
    for name, item in bones.items():
        if (
            name in excluded
            or not isinstance(item, Mapping)
            or not (name.endswith(".L") or name.endswith("_L"))
        ):
            continue
        partner_name = _mirror_name(name)
        if not partner_name or partner_name in excluded:
            continue
        partner = bones.get(partner_name)
        if not isinstance(partner, Mapping):
            continue
        for endpoint in ("head_joint", "tail_joint"):
            left = joints.get(str(item.get(endpoint)))
            right = joints.get(str(partner.get(endpoint)))
            if isinstance(left, list) and isinstance(right, list):
                values.append((float(left[0]) + float(right[0])) * 0.5)
    if values:
        values.sort()
        return values[len(values) // 2]
    # The axial skeleton is a stable reference when the mirrored branches are
    # the only bilateral pairs (for example a two-bone test fixture).
    central: list[float] = []
    for name in ("hips", "spine", "neck", "head"):
        item = bones.get(name)
        if not isinstance(item, Mapping):
            continue
        for endpoint in ("head_joint", "tail_joint"):
            point = joints.get(str(item.get(endpoint)))
            if isinstance(point, list):
                central.append(float(point[0]))
    if central:
        central.sort()
        return central[len(central) // 2]
    return 0.0


def apply_bone_operation(record: Mapping[str, Any], operation: Mapping[str, Any]) -> dict[str, Any]:
    """Apply the same deterministic operation vocabulary used by the frontend."""
    kind = str(operation.get("op") or "")
    working = copy.deepcopy(dict(record))
    materialize_bone_endpoints(working)
    bones = working.get("bones") if isinstance(working.get("bones"), dict) else {}
    joints = working.get("joints") if isinstance(working.get("joints"), dict) else {}
    if kind == "move_joint":
        joint_id = str(operation.get("joint") or "")
        reference = _joint_reference(working, joint_id)
        if not reference:
            raise ValueError(f"joint 不存在: {joint_id}")
        delta = _vec3_float(operation.get("delta_m"), "delta_m")
        target = [round(float(v) + delta[i], 6) for i, v in enumerate(joints[joint_id])]
        bone, endpoint = reference
        return apply_rest_edits(working, [{"bone": bone, endpoint: target}])
    if kind == "move_bone_segment":
        name = str(operation.get("bone") or "")
        item = bones.get(name)
        if not isinstance(item, Mapping):
            raise ValueError(f"骨骼不存在: {name}")
        delta = _vec3_float(operation.get("delta_m"), "delta_m")
        head = [round(float(v) + delta[i], 6) for i, v in enumerate(joints[str(item["head_joint"])])]
        tail = [round(float(v) + delta[i], 6) for i, v in enumerate(joints[str(item["tail_joint"])])]
        return apply_rest_edits(working, [{"bone": name, "head": head, "tail": tail}])
    if kind == "move_bone_subtree":
        name = str(operation.get("bone") or "")
        if name not in bones:
            raise ValueError(f"骨骼不存在: {name}")
        delta = _vec3_float(operation.get("delta_m"), "delta_m")
        edits: list[dict[str, Any]] = []
        for bone_name in _bone_subtree_names(working, name):
            item = bones[bone_name]
            head = [round(float(v) + delta[i], 6) for i, v in enumerate(joints[str(item["head_joint"])])]
            tail = [round(float(v) + delta[i], 6) for i, v in enumerate(joints[str(item["tail_joint"])])]
            edits.append({"bone": bone_name, "head": head, "tail": tail})
        return apply_rest_edits(working, edits)
    if kind == "set_bone_tail":
        name = str(operation.get("bone") or "")
        item = bones.get(name)
        if not isinstance(item, Mapping):
            raise ValueError(f"骨骼不存在: {name}")
        tail = _vec3(operation.get("tail"), "tail")
        return apply_rest_edits(working, [{"bone": name, "tail": tail}])
    if kind == "mirror_subtree":
        source_root = str(operation.get("source_root") or "")
        target_root = str(operation.get("target_root") or _mirror_name(source_root) or "")
        if source_root not in bones or target_root not in bones:
            raise ValueError("镜像子树不存在")
        source_names = _bone_subtree_names(working, source_root)
        target_names = _bone_subtree_names(working, target_root)
        if len(source_names) != len(target_names):
            raise ValueError("左右子树结构不一致")
        axis_x = (
            float(operation.get("plane_x"))
            if operation.get("plane_x") is not None
            else _symmetry_axis_x(working, exclude_names=set(source_names) | set(target_names))
        )
        edits: list[dict[str, Any]] = []
        for source_name in source_names:
            target_name = _mirror_name(source_name)
            if not target_name or target_name not in bones:
                raise ValueError(f"缺少镜像骨骼: {source_name}")
            source_item = bones[source_name]
            target_item = bones[target_name]
            source_head = joints[str(source_item["head_joint"])]
            source_tail = joints[str(source_item["tail_joint"])]
            edits.append({
                "bone": target_name,
                "head": [round(axis_x * 2.0 - float(source_head[0]), 6), round(float(source_head[1]), 6), round(float(source_head[2]), 6)],
                "tail": [round(axis_x * 2.0 - float(source_tail[0]), 6), round(float(source_tail[1]), 6), round(float(source_tail[2]), 6)],
            })
        return apply_rest_edits(working, edits)
    raise ValueError(f"不支持的骨骼操作: {kind!r}")
