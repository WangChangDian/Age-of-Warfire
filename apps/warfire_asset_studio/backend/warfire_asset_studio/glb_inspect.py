from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import struct
import sys
import threading
from array import array as native_array
from collections import OrderedDict
from pathlib import Path
from typing import Any

try:
    from .rest_contract import (
        REST_CONNECTION_EPSILON_M,
        REST_COORDINATE_SPACE,
        REST_RECORD_EPSILON_M,
        REST_SCHEMA_VERSION,
        build_rest_record,
        distance as rest_distance,
        record_sha256,
        validate_rest_record,
    )
except ImportError:  # pragma: no cover - direct script execution
    from rest_contract import (  # type: ignore[no-redef]
        REST_CONNECTION_EPSILON_M,
        REST_COORDINATE_SPACE,
        REST_RECORD_EPSILON_M,
        REST_SCHEMA_VERSION,
        build_rest_record,
        distance as rest_distance,
        record_sha256,
        validate_rest_record,
    )

COMPONENT = {
    5120: ("b", 1),
    5121: ("B", 1),
    5122: ("h", 2),
    5123: ("H", 2),
    5125: ("I", 4),
    5126: ("f", 4),
}
TYPE_COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
NORMALIZE_MAX = {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0, 5125: 4294967295.0}
TOP_LEVEL_LIST_FIELDS = (
    "scenes", "nodes", "meshes", "materials", "textures", "images", "samplers",
    "accessors", "bufferViews", "buffers", "skins", "animations", "cameras",
)


class _Vec3Sequence:
    """Lazy VEC3 view over a compact flat numeric buffer.

    Large GLB meshes can contain millions of vertices.  Materialising a Python
    tuple per vertex costs hundreds of megabytes for no benefit; this sequence
    keeps the accessor in a compact ``array``/``memoryview`` and only builds a
    transient tuple when a caller explicitly asks for one element.
    """

    __slots__ = ("flat", "count")

    def __init__(self, flat: Any, count: int):
        self.flat = flat
        self.count = count

    def __len__(self) -> int:
        return self.count

    def __iter__(self):
        flat = self.flat
        for index in range(self.count):
            offset = index * 3
            yield (flat[offset], flat[offset + 1], flat[offset + 2])

    def __getitem__(self, index: int) -> tuple[float, float, float]:
        if index < 0:
            index += self.count
        if index < 0 or index >= self.count:
            raise IndexError(index)
        offset = index * 3
        return (self.flat[offset], self.flat[offset + 1], self.flat[offset + 2])


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _require_int(value: Any, label: str, *, minimum: int | None = None) -> int:
    if not _is_int(value):
        raise ValueError(f"{label} 必须为整数")
    if minimum is not None and value < minimum:
        raise ValueError(f"{label} 不得小于 {minimum}")
    return value


def _require_index(value: Any, size: int, label: str) -> int:
    index = _require_int(value, label, minimum=0)
    if index >= size:
        raise ValueError(f"{label} 索引越界: {index}（长度 {size}）")
    return index


def _material_texture_values(material: Any, prefix: str = "") -> list[tuple[str, Any]]:
    values: list[tuple[str, Any]] = []
    if isinstance(material, dict):
        for key, value in material.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if str(key).lower().endswith("texture"):
                values.append((path, value))
            elif isinstance(value, (dict, list)):
                values.extend(_material_texture_values(value, path))
    elif isinstance(material, list):
        for index, value in enumerate(material):
            if isinstance(value, (dict, list)):
                values.extend(_material_texture_values(value, f"{prefix}[{index}]"))
    return values


def _validate_texture_info(value: Any, texture_count: int, label: str) -> int:
    if not isinstance(value, dict):
        raise ValueError(f"{label} 必须是对象")
    if "index" not in value:
        raise ValueError(f"{label} 缺少 texture index")
    index = _require_index(value["index"], texture_count, f"{label}.index")
    if "texCoord" in value:
        _require_int(value["texCoord"], f"{label}.texCoord", minimum=0)
    if "extensions" in value and not isinstance(value["extensions"], dict):
        raise ValueError(f"{label}.extensions 必须是对象")
    extensions = value.get("extensions") if isinstance(value.get("extensions"), dict) else {}
    transform = extensions.get("KHR_texture_transform")
    if transform is not None:
        if not isinstance(transform, dict):
            raise ValueError(f"{label}.extensions.KHR_texture_transform 必须是对象")
        if "texCoord" in transform:
            _require_int(transform["texCoord"], f"{label}.extensions.KHR_texture_transform.texCoord", minimum=0)
    return index


def _effective_texture_coord(value: Any) -> int:
    """Resolve textureInfo.texCoord with the standard KHR_texture_transform override."""
    if not isinstance(value, dict):
        return 0
    coordinate = value.get("texCoord", 0)
    if not _is_int(coordinate) or coordinate < 0:
        return -1
    extensions = value.get("extensions") if isinstance(value.get("extensions"), dict) else {}
    transform = extensions.get("KHR_texture_transform")
    if isinstance(transform, dict) and "texCoord" in transform:
        coordinate = transform.get("texCoord")
        if not _is_int(coordinate) or coordinate < 0:
            return -1
    return int(coordinate)


def _require_finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} 必须为有限数值")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{label} 必须为有限数值") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} 必须为有限数值")
    return number


def _vector(value: Any, length: int, default: tuple[float, ...], label: str) -> list[float]:
    if value is None:
        return list(default)
    if not isinstance(value, (list, tuple)) or len(value) != length:
        raise ValueError(f"{label} 必须为长度 {length} 的数组")
    return [_require_finite(item, f"{label}[{idx}]") for idx, item in enumerate(value)]


def _identity_matrix() -> list[list[float]]:
    return [[1.0 if row == col else 0.0 for col in range(4)] for row in range(4)]


def _matrix_multiply(left: list[list[float]], right: list[list[float]]) -> list[list[float]]:
    return [
        [sum(left[row][k] * right[k][col] for k in range(4)) for col in range(4)]
        for row in range(4)
    ]


def _transform_point(matrix: list[list[float]], point: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = point
    w = matrix[3][0] * x + matrix[3][1] * y + matrix[3][2] * z + matrix[3][3]
    if not math.isfinite(w) or abs(w) <= 1e-12:
        raise ValueError("节点矩阵产生了无效的齐次坐标")
    result = (
        (matrix[0][0] * x + matrix[0][1] * y + matrix[0][2] * z + matrix[0][3]) / w,
        (matrix[1][0] * x + matrix[1][1] * y + matrix[1][2] * z + matrix[1][3]) / w,
        (matrix[2][0] * x + matrix[2][1] * y + matrix[2][2] * z + matrix[2][3]) / w,
    )
    if not all(math.isfinite(value) for value in result):
        raise ValueError("节点矩阵变换结果不是有限数值")
    return result


def _node_local_matrix(node: dict[str, Any], label: str) -> list[list[float]]:
    trs_keys = ("translation", "rotation", "scale")
    if "matrix" in node:
        if any(key in node for key in trs_keys):
            raise ValueError(f"{label} 不得同时声明 matrix 与 TRS")
        values = node["matrix"]
        if not isinstance(values, (list, tuple)) or len(values) != 16:
            raise ValueError(f"{label}.matrix 必须为长度 16 的数组")
        numbers = [_require_finite(value, f"{label}.matrix[{idx}]") for idx, value in enumerate(values)]
        # glTF matrix is column-major; bounds math uses row-major matrices.
        return [[numbers[col * 4 + row] for col in range(4)] for row in range(4)]

    translation = _vector(node.get("translation"), 3, (0.0, 0.0, 0.0), f"{label}.translation")
    rotation = _vector(node.get("rotation"), 4, (0.0, 0.0, 0.0, 1.0), f"{label}.rotation")
    scale = _vector(node.get("scale"), 3, (1.0, 1.0, 1.0), f"{label}.scale")
    x, y, z, w = rotation
    norm = math.sqrt(x * x + y * y + z * z + w * w)
    if not math.isfinite(norm) or norm <= 1e-12:
        raise ValueError(f"{label}.rotation 必须为非零四元数")
    x, y, z, w = x / norm, y / norm, z / norm, w / norm
    sx, sy, sz = scale
    return [
        [(1.0 - 2.0 * (y * y + z * z)) * sx, 2.0 * (x * y - z * w) * sy, 2.0 * (x * z + y * w) * sz, translation[0]],
        [2.0 * (x * y + z * w) * sx, (1.0 - 2.0 * (x * x + z * z)) * sy, 2.0 * (y * z - x * w) * sz, translation[1]],
        [2.0 * (x * z - y * w) * sx, 2.0 * (y * z + x * w) * sy, (1.0 - 2.0 * (x * x + y * y)) * sz, translation[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _matrix_inverse(matrix: list[list[float]]) -> list[list[float]]:
    size = 4
    work = [
        [float(matrix[row][col]) for col in range(size)]
        + [1.0 if row == col else 0.0 for col in range(size)]
        for row in range(size)
    ]
    for col in range(size):
        pivot = max(range(col, size), key=lambda row: abs(work[row][col]))
        if abs(work[pivot][col]) <= 1e-12:
            raise ValueError("节点变换矩阵不可逆")
        if pivot != col:
            work[col], work[pivot] = work[pivot], work[col]
        scale = work[col][col]
        work[col] = [value / scale for value in work[col]]
        for row in range(size):
            if row == col:
                continue
            factor = work[row][col]
            if abs(factor) <= 1e-16:
                continue
            work[row] = [work[row][i] - factor * work[col][i] for i in range(size * 2)]
    return [row[size:] for row in work]


def _node_parent_map(doc: dict[str, Any]) -> dict[int, int]:
    parents: dict[int, int] = {}
    for parent_index, node in enumerate(doc.get("nodes", [])):
        for child in node.get("children", []) or []:
            parents[int(child)] = parent_index
    return parents


def _node_world_matrices(doc: dict[str, Any]) -> tuple[dict[int, int], dict[int, list[list[float]]]]:
    nodes = doc.get("nodes", [])
    parents = _node_parent_map(doc)
    local = [_node_local_matrix(node, f"nodes[{index}]") for index, node in enumerate(nodes)]
    cache: dict[int, list[list[float]]] = {}
    visiting: set[int] = set()

    def world(index: int) -> list[list[float]]:
        if index in cache:
            return cache[index]
        if index in visiting:
            raise ValueError("节点父子关系存在循环")
        visiting.add(index)
        parent = parents.get(index)
        result = local[index] if parent is None else _matrix_multiply(world(parent), local[index])
        visiting.remove(index)
        cache[index] = result
        return result

    for index in range(len(nodes)):
        world(index)
    return parents, cache


def _matrix_origin(matrix: list[list[float]]) -> list[float]:
    return [float(matrix[0][3]), float(matrix[1][3]), float(matrix[2][3])]


def _matrix_columns(matrix: list[list[float]]) -> list[list[float]]:
    columns: list[list[float]] = []
    for col in range(3):
        vector = [float(matrix[row][col]) for row in range(3)]
        norm = math.sqrt(sum(value * value for value in vector))
        if norm <= 1e-12:
            raise ValueError("节点局部轴长度为零")
        columns.append([value / norm for value in vector])
    return columns


def _matrix_scale(matrix: list[list[float]]) -> float:
    scales: list[float] = []
    for col in range(3):
        vector = [float(matrix[row][col]) for row in range(3)]
        scales.append(math.sqrt(sum(value * value for value in vector)))
    return max(scales) if scales else 1.0


def _decoded_rest_extras(doc: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for node_index, node in enumerate(doc.get("nodes", [])):
        extras = node.get("extras")
        if not isinstance(extras, dict) or "was_bone_rest" not in extras:
            continue
        raw = extras.get("was_bone_rest")
        entry: dict[str, Any] = {"node_index": node_index, "node_name": node.get("name")}
        try:
            parsed = json.loads(raw) if isinstance(raw, str) else raw
        except Exception as exc:  # noqa: BLE001
            entry.update({"parse_error": f"was_bone_rest JSON 解析失败: {exc}"})
            records.append(entry)
            continue
        if not isinstance(parsed, dict):
            entry.update({"parse_error": "was_bone_rest 必须为对象"})
            records.append(entry)
            continue
        entry["record"] = parsed
        records.append(entry)
    return records


def _descendant_nodes(parents: dict[int, int], root: int) -> set[int]:
    children: dict[int, list[int]] = {}
    for child, parent in parents.items():
        children.setdefault(parent, []).append(child)
    result: set[int] = set()
    stack = [root]
    while stack:
        current = stack.pop()
        if current in result:
            continue
        result.add(current)
        stack.extend(children.get(current, []))
    return result


def _nearest_bone_parent(
    node_index: int,
    parents: dict[int, int],
    bone_indices: set[int],
) -> int | None:
    cursor = parents.get(node_index)
    while cursor is not None:
        if cursor in bone_indices:
            return cursor
        cursor = parents.get(cursor)
    return None


def _lca_node(indices: list[int], parents: dict[int, int]) -> int:
    if not indices:
        raise ValueError("没有 joint 节点")
    ancestor_chain: list[int] = []
    cursor: int | None = indices[0]
    while cursor is not None:
        ancestor_chain.append(cursor)
        cursor = parents.get(cursor)
    for candidate in ancestor_chain:
        ok = True
        for index in indices[1:]:
            cursor = index
            found = False
            while cursor is not None:
                if cursor == candidate:
                    found = True
                    break
                cursor = parents.get(cursor)
            if not found:
                ok = False
                break
        if ok:
            return candidate
    return ancestor_chain[-1]


def _skin_binding_errors(doc: GlbDocument) -> list[str]:
    """Validate every skin's IBM count/shape/finite values and bind equation.

    This runs even when a GLB has no was_bone_rest metadata.  The check uses
    the actual glTF node world transforms; it never trusts an optional rest
    record or an accessor count that disagrees with skin.joints.
    """
    raw_doc = doc.doc
    nodes = raw_doc.get("nodes", [])
    skins = raw_doc.get("skins", [])
    if not skins:
        return []
    try:
        _parents, worlds = _node_world_matrices(raw_doc)
    except Exception as exc:  # noqa: BLE001
        return [f"skin_world_matrix_invalid:{exc}"]
    errors: list[str] = []
    for skin_index, skin in enumerate(skins):
        rule = f"skins[{skin_index}]"
        joints = skin.get("joints")
        if not isinstance(joints, list) or not joints:
            errors.append(f"skin_joints_missing:{rule}")
            continue
        if any(not _is_int(node_index) or node_index < 0 or node_index >= len(nodes) for node_index in joints):
            errors.append(f"skin_joints_invalid:{rule}")
            continue
        if len(set(int(node_index) for node_index in joints)) != len(joints):
            errors.append(f"skin_joints_duplicate:{rule}")
            continue
        ibm_index = skin.get("inverseBindMatrices")
        if ibm_index is None:
            errors.append(f"skin_ibm_missing:{rule}")
            continue
        if not _is_int(ibm_index) or ibm_index < 0 or ibm_index >= len(raw_doc.get("accessors", [])):
            errors.append(f"skin_ibm_invalid:{rule}")
            continue
        accessor = raw_doc["accessors"][ibm_index]
        if not isinstance(accessor, dict):
            errors.append(f"skin_ibm_accessor_invalid:{rule}")
            continue
        if accessor.get("type") != "MAT4" or accessor.get("componentType") != 5126 or accessor.get("normalized") not in (None, False):
            errors.append(f"skin_ibm_type_invalid:{rule}:{accessor.get('type')!r}/{accessor.get('componentType')!r}")
            continue
        view_index = accessor.get("bufferView")
        views = raw_doc.get("bufferViews") if isinstance(raw_doc.get("bufferViews"), list) else []
        view = views[view_index] if _is_int(view_index) and 0 <= view_index < len(views) and isinstance(views[view_index], dict) else {}
        if view.get("byteStride") is not None or view.get("target") is not None:
            errors.append(f"skin_ibm_bufferview_invalid:{rule}:byteStride/target")
            continue
        expected_count = len(joints)
        if accessor.get("count") != expected_count:
            errors.append(f"skin_ibm_count_mismatch:{rule}:count={accessor.get('count')!r},joints={expected_count}")
            continue
        try:
            values = doc.accessor(ibm_index)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"skin_ibm_accessor_invalid:{rule}:{exc}")
            continue
        if len(values) != expected_count:
            errors.append(f"skin_ibm_decoded_count_mismatch:{rule}:{len(values)}!={expected_count}")
            continue
        mesh_nodes = [index for index, node in enumerate(nodes) if isinstance(node, dict) and node.get("skin") == skin_index]
        if not mesh_nodes:
            errors.append(f"skin_has_no_skinned_mesh:{rule}")
        # glTF ignores the transform of the node that instantiates a skinned
        # mesh and computes each vertex with M_joint * inverseBindMatrix.  At
        # rest, every joint must therefore map stored vertices through the
        # same matrix; otherwise vertices shear apart depending on weights.
        # This invariant holds for both valid authoring conventions (identity
        # product after baking vertex positions, and product == mesh world for
        # armature-local vertex positions).
        products: list[tuple[int, list[list[float]]]] = []
        for joint_offset, joint_node in enumerate(joints):
            row = values[joint_offset]
            if not isinstance(row, (list, tuple)) or len(row) != 16 or any(
                isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value))
                for value in row
            ):
                errors.append(f"skin_ibm_shape_invalid:{rule}:joint[{joint_offset}]")
                continue
            ibm = [[float(row[col * 4 + row_index]) for col in range(4)] for row_index in range(4)]
            if any(abs(ibm[3][col] - (1.0 if col == 3 else 0.0)) > 1e-4 for col in range(4)):
                errors.append(f"skin_ibm_row4_invalid:{rule}:joint[{joint_offset}]")
                continue
            product = _matrix_multiply(worlds[joint_node], ibm)
            if any(not math.isfinite(product[r][c]) for r in range(4) for c in range(4)):
                errors.append(f"skin_ibm_product_nonfinite:{rule}:joint[{joint_offset}]")
                continue
            products.append((joint_offset, product))
        if products:
            reference = products[0][1]
            for joint_offset, product in products[1:]:
                max_diff = max(abs(product[r][c] - reference[r][c]) for r in range(4) for c in range(4))
                scale = max(1.0, _matrix_scale(reference), _matrix_scale(product))
                if max_diff > max(0.001, 0.001 * scale):
                    errors.append(
                        f"inverse_bind_matrix_inconsistent:{rule}:joint[{joint_offset}]:{max_diff:.6f}"
                    )
                    break
    return errors


def _rest_metadata_from_document(doc: GlbDocument) -> dict[str, Any]:
    doc_raw = doc.doc
    nodes = doc_raw.get("nodes", [])
    skins = doc_raw.get("skins", [])
    decoded = _decoded_rest_extras(doc_raw)
    if not skins:
        return {"status": "not_applicable", "schema_version": None, "record": None, "records": [], "errors": [], "warnings": []}
    if not decoded:
        return {
            "status": "missing",
            "schema_version": None,
            "record": None,
            "records": [],
            "errors": [],
            "warnings": ["GLB 缺少 was_bone_rest；不得把 importer 推断骨尾当作权威记录"],
        }
    parents, worlds = _node_world_matrices(doc_raw)
    global_skin_errors = _skin_binding_errors(doc)
    skin_joint_indices = {
        int(index)
        for skin in skins
        for index in (skin.get("joints") or [])
        if isinstance(index, int) and 0 <= index < len(nodes)
    }
    summaries: list[dict[str, Any]] = []
    errors: list[str] = list(global_skin_errors)
    warnings: list[str] = []
    valid_records: list[dict[str, Any]] = []
    legacy_records: list[dict[str, Any]] = []
    for entry in decoded:
        if entry.get("parse_error"):
            message = f"nodes[{entry['node_index']}].was_bone_rest: {entry['parse_error']}"
            errors.append(message)
            summaries.append({"node_index": entry["node_index"], "node_name": entry.get("node_name"), "status": "invalid", "error": entry["parse_error"]})
            continue
        record = entry["record"]
        schema = record.get("schema_version")
        node_index = int(entry["node_index"])
        if schema == 1:
            bones = record.get("bones")
            if not isinstance(bones, dict) or not bones:
                errors.append(f"nodes[{node_index}].was_bone_rest: legacy v1 bones 缺失")
                summaries.append({"node_index": node_index, "node_name": entry.get("node_name"), "status": "invalid", "error": "v1 bones missing"})
                continue
            legacy_records.append(record)
            summaries.append({"node_index": node_index, "node_name": entry.get("node_name"), "status": "legacy_v1", "schema_version": 1})
            warnings.append("GLB 使用旧版 was_bone_rest v1；可只读兼容，不作为 v2 缓存权威记录")
            continue
        if schema != REST_SCHEMA_VERSION:
            message = f"nodes[{node_index}].was_bone_rest: 不支持的 schema_version={schema!r}"
            errors.append(message)
            summaries.append({"node_index": node_index, "node_name": entry.get("node_name"), "status": "invalid", "error": message})
            continue
        record_errors = validate_rest_record(record)
        if record_errors:
            errors.extend(f"nodes[{node_index}].was_bone_rest: {item}" for item in record_errors)
            summaries.append({"node_index": node_index, "node_name": entry.get("node_name"), "status": "invalid", "errors": record_errors})
            continue
        if record.get("coordinate_space") != REST_COORDINATE_SPACE:
            errors.append(f"nodes[{node_index}].was_bone_rest: coordinate_space 非法")
            summaries.append({"node_index": node_index, "node_name": entry.get("node_name"), "status": "invalid", "error": "coordinate_space"})
            continue
        descendants = _descendant_nodes(parents, node_index)
        actual_joint_nodes = sorted(descendants & skin_joint_indices)
        actual_names = [str(nodes[index].get("name") or f"joint_{index}") for index in actual_joint_nodes]
        if len(actual_names) != len(set(actual_names)):
            record_errors.append("skin_joint_names_duplicate")
        record_names = set(record["bones"])
        actual_name_set = set(actual_names)
        if record_names != actual_name_set:
            missing = sorted(actual_name_set - record_names)
            extra = sorted(record_names - actual_name_set)
            if missing:
                record_errors.append(f"rest_record_missing_skin_joints:{','.join(missing[:12])}")
            if extra:
                record_errors.append(f"rest_record_extra_bones:{','.join(extra[:12])}")
            record_errors.append(
                f"rest_record_joint_coverage_mismatch:record={len(record_names)} actual={len(actual_names)}"
            )
        bone_nodes: dict[str, int] = {}
        for joint_node in actual_joint_nodes:
            bone_name = str(nodes[joint_node].get("name") or f"joint_{joint_node}")
            if bone_name in bone_nodes:
                record_errors.append(f"bone_node_ambiguous:{bone_name}")
            else:
                bone_nodes[bone_name] = joint_node
        if record_errors:
            errors.extend(f"nodes[{node_index}].was_bone_rest: {item}" for item in record_errors)
            summaries.append({"node_index": node_index, "node_name": entry.get("node_name"), "status": "invalid", "errors": record_errors})
            continue
        armature_world = worlds[node_index]
        armature_inverse = _matrix_inverse(armature_world)
        bone_indices = set(bone_nodes.values())
        for bone_name, item in record["bones"].items():
            node = bone_nodes[bone_name]
            # Compare in armature-local space so the 0.1 mm contract is
            # invariant under uniform/non-uniform parent scale and rotation.
            actual_local = _transform_point(armature_inverse, tuple(_matrix_origin(worlds[node])))
            joint_local = record["joints"][item["head_joint"]]
            delta = math.sqrt(sum((actual_local[i] - float(joint_local[i])) ** 2 for i in range(3)))
            if delta > REST_RECORD_EPSILON_M:
                record_errors.append(f"bone_node_transform_mismatch:{bone_name}:{delta:.6f}m")
            actual_parent_node = _nearest_bone_parent(node, parents, bone_indices)
            actual_parent_name = str(nodes[actual_parent_node].get("name") or "") if actual_parent_node is not None else None
            if item.get("parent") != actual_parent_name:
                record_errors.append(f"bone_parent_mismatch:{bone_name}:{item.get('parent')!r}!={actual_parent_name!r}")
            if item.get("axes") is not None:
                relative = _matrix_multiply(armature_inverse, worlds[node])
                actual_axes = _matrix_columns(relative)
                for axis_index in range(3):
                    if rest_distance(actual_axes[axis_index], item["axes"][axis_index]) > 0.01:
                        record_errors.append(f"bone_axes_mismatch:{bone_name}:axis{axis_index}")
                        break
        # A single authoritative v2 record must cover every referenced skin.
        # In particular, do not skip a second independent skin whose joints
        # happen to live outside the armature node subtree that owns the
        # record; that was the R10-03 fail-open path.
        for skin_index, skin in enumerate(skins):
            skin_joints = [int(index) for index in (skin.get("joints") or [])]
            missing_skin_joints = sorted(set(skin_joints) - bone_indices)
            if missing_skin_joints:
                missing_names = [
                    str(nodes[index].get("name") or f"joint_{index}")
                    for index in missing_skin_joints[:12]
                ]
                record_errors.append(
                    f"skin_joints_not_covered_by_rest_record:skin[{skin_index}]:"
                    f"missing={len(missing_skin_joints)}:{','.join(missing_names)}"
                )
        if any(error.startswith(("skin_ibm", "inverse_bind_matrix")) for error in global_skin_errors):
            record_errors.extend(global_skin_errors)
        if record_errors:
            errors.extend(f"nodes[{node_index}].was_bone_rest: {item}" for item in record_errors)
            summaries.append({"node_index": node_index, "node_name": entry.get("node_name"), "status": "invalid", "errors": record_errors})
            continue
        valid_records.append(record)
        summaries.append({
            "node_index": node_index,
            "node_name": entry.get("node_name"),
            "status": "valid_v2",
            "schema_version": REST_SCHEMA_VERSION,
            "signature": record.get("signature"),
            "topology_hash": record.get("topology_hash"),
            "record_sha256": record_sha256(record),
            "bones": len(record.get("bones") or {}),
        })
    if len(valid_records) > 1:
        errors.append("multiple_v2_rest_records_unsupported")
    if valid_records and legacy_records:
        errors.append("mixed_v2_legacy_v1_unsupported")
    if errors:
        status = "invalid"
    elif valid_records and not legacy_records and len(valid_records) == 1:
        status = "valid_v2"
    elif legacy_records:
        status = "legacy_v1"
    else:
        status = "missing"
    authoritative = valid_records[0] if status == "valid_v2" and len(valid_records) == 1 else None
    return {
        "status": status,
        "schema_version": REST_SCHEMA_VERSION if valid_records else (1 if legacy_records else None),
        "record": authoritative,
        "records": valid_records,
        "record_sha256": record_sha256(authoritative) if authoritative is not None else None,
        "summaries": summaries,
        "errors": errors,
        "warnings": warnings,
    }


def _collect_skin_joint_nodes(
    raw_doc: dict[str, Any],
) -> tuple[list[list[int]], dict[int, str], list[str]]:
    """Collect referenced skin joint node identities and identity-level errors.

    The rest-record schema is name-based, but glTF skin joints are node
    identities.  Candidate validation and inference both use this collector so
    two distinct nodes sharing a bone name can never masquerade as one joint.
    """
    nodes = raw_doc.get("nodes") if isinstance(raw_doc.get("nodes"), list) else []
    skins = raw_doc.get("skins") if isinstance(raw_doc.get("skins"), list) else []
    errors: list[str] = []
    skin_joint_lists: list[list[int]] = []
    node_names: dict[int, str] = {}
    for skin_index, skin in enumerate(skins):
        if not isinstance(skin, dict):
            errors.append(f"skin[{skin_index}] 不是对象")
            skin_joint_lists.append([])
            continue
        raw_joints = skin.get("joints")
        if not isinstance(raw_joints, list) or not raw_joints:
            errors.append(f"skin[{skin_index}] joints 缺失")
            skin_joint_lists.append([])
            continue
        seen: set[int] = set()
        valid_indices: list[int] = []
        for joint_offset, raw_node in enumerate(raw_joints):
            if not _is_int(raw_node) or raw_node < 0 or raw_node >= len(nodes):
                errors.append(f"skin[{skin_index}].joints[{joint_offset}] 节点索引非法: {raw_node!r}")
                continue
            node_index = int(raw_node)
            if node_index in seen:
                errors.append(f"skin[{skin_index}].joints[{joint_offset}] 重复节点 node[{node_index}]")
                continue
            seen.add(node_index)
            valid_indices.append(node_index)
            node = nodes[node_index] if isinstance(nodes[node_index], dict) else {}
            node_names[node_index] = str(node.get("name") or f"joint_{node_index}")
        skin_joint_lists.append(valid_indices)
    indices_by_name: dict[str, list[int]] = {}
    for node_index, name in node_names.items():
        indices_by_name.setdefault(name, []).append(node_index)
    for name, indices in sorted(indices_by_name.items()):
        if len(indices) > 1:
            errors.append(
                f"duplicate_joint_node_name:{name}:nodes["
                + ",".join(str(node_index) for node_index in sorted(indices))
                + "]"
            )
    return skin_joint_lists, node_names, errors


def _multi_skin_has_uncovered_joint_nodes(
    raw_doc: dict[str, Any],
    referenced_skins: set[int],
) -> bool:
    """Return whether referenced skins cannot be covered by one rest record.

    Duplicate skins over the primary joint-node set (including subsets) belong
    to the same armature and remain eligible for single-record inference.  A
    skin contributing joint nodes outside the largest referenced skin requires
    multiple incompatible armature records and is therefore terminal.
    """
    nodes = raw_doc.get("nodes") if isinstance(raw_doc.get("nodes"), list) else []
    skins = raw_doc.get("skins") if isinstance(raw_doc.get("skins"), list) else []
    joint_sets: list[set[int]] = []
    for raw_skin_index in sorted(referenced_skins):
        if not _is_int(raw_skin_index):
            continue
        skin_index = int(raw_skin_index)
        if skin_index < 0 or skin_index >= len(skins):
            continue
        skin = skins[skin_index]
        if not isinstance(skin, dict):
            continue
        joints = skin.get("joints")
        if not isinstance(joints, list):
            continue
        joint_set = {
            int(node_index)
            for node_index in joints
            if _is_int(node_index) and 0 <= int(node_index) < len(nodes)
        }
        if joint_set:
            joint_sets.append(joint_set)
    if len(joint_sets) < 2:
        return False
    primary = max(joint_sets, key=len)
    union = set().union(*joint_sets)
    return bool(union - primary)


def infer_rest_record_from_glb(
    path: str | Path,
    *,
    template: dict[str, Any] | None = None,
    provenance: str = "legacy_glb_inferred",
) -> tuple[dict[str, Any], str]:
    _raw, raw_doc, blob, _chunks = read_glb(path)
    doc = GlbDocument(raw_doc, blob)
    doc.validate_structure()
    nodes = raw_doc.get("nodes", [])
    skins = raw_doc.get("skins", [])
    if not isinstance(skins, list) or not skins:
        raise ValueError("GLB 没有可推断 rest record 的 skin")
    skin_joint_lists, node_names, identity_errors = _collect_skin_joint_nodes(raw_doc)
    if identity_errors:
        raise ValueError("；".join(identity_errors[:8]))
    if not skin_joint_lists:
        raise ValueError("GLB 没有可推断 rest record 的 skin")
    primary_skin_index = max(
        range(len(skin_joint_lists)),
        key=lambda index: len(skin_joint_lists[index]),
    )
    joint_indices = skin_joint_lists[primary_skin_index]
    if not joint_indices:
        raise ValueError("skin 没有 joints")
    primary_joint_set = set(joint_indices)
    extra_joint_nodes = sorted(
        {index for indices in skin_joint_lists for index in indices} - primary_joint_set
    )
    if extra_joint_nodes:
        detail = ", ".join(
            f"node[{index}]:{node_names.get(index, f'joint_{index}')}"
            for index in extra_joint_nodes[:12]
        )
        raise ValueError(
            "多 skin 存在主 skin 之外的 joint 节点，当前单 record schema 不支持: " + detail
        )
    parents, worlds = _node_world_matrices(raw_doc)
    lca = _lca_node(joint_indices, parents)
    armature_index = parents.get(lca, lca)
    armature_world = worlds[armature_index]
    armature_inverse = _matrix_inverse(armature_world)
    joint_set = set(joint_indices)
    names = {index: node_names[index] for index in joint_indices}
    if len(set(names.values())) != len(names):
        raise ValueError("skin joints 名称重复，无法安全推断 rest record")
    local_heads: dict[str, list[float]] = {}
    axes_by_name: dict[str, list[list[float]]] = {}
    parents_by_name: dict[str, str | None] = {}
    for index in joint_indices:
        name = names[index]
        relative = _matrix_multiply(armature_inverse, worlds[index])
        local_heads[name] = [round(float(v), 6) for v in _matrix_origin(relative)]
        axes_by_name[name] = [[round(float(v), 8) for v in axis] for axis in _matrix_columns(relative)]
        parent_index = _nearest_bone_parent(index, parents, joint_set)
        parents_by_name[name] = names[parent_index] if parent_index is not None else None

    legacy_tails: dict[str, list[float]] = {}
    legacy_heads: dict[str, list[float]] = {}
    for entry in _decoded_rest_extras(raw_doc):
        record = entry.get("record")
        if not isinstance(record, dict) or record.get("schema_version") != 1:
            continue
        bones = record.get("bones")
        if isinstance(bones, dict):
            for name, item in bones.items():
                if not isinstance(item, dict):
                    continue
                try:
                    head = [float(v) for v in item.get("head")]
                    tail = [float(v) for v in item.get("tail")]
                except (TypeError, ValueError):
                    continue
                if len(head) == 3 and len(tail) == 3 and all(math.isfinite(v) for v in head + tail):
                    legacy_heads[str(name)] = head
                    legacy_tails[str(name)] = tail
            break

    child_map: dict[str, list[str]] = {}
    for child, parent in parents_by_name.items():
        if parent is not None:
            child_map.setdefault(parent, []).append(child)
    for children in child_map.values():
        children.sort()
    topology = (template or {}).get("joint_topology") if isinstance(template, dict) else {}
    primary_map = topology.get("primary_children") if isinstance(topology, dict) else {}
    connections = topology.get("connections") if isinstance(topology, dict) else {}
    primary_map = primary_map if isinstance(primary_map, dict) else {}
    connections = connections if isinstance(connections, dict) else {}
    all_heads = list(local_heads.values())
    if all_heads:
        mins = [min(point[i] for point in all_heads) for i in range(3)]
        maxs = [max(point[i] for point in all_heads) for i in range(3)]
        skeleton_span = math.sqrt(sum((maxs[i] - mins[i]) ** 2 for i in range(3)))
    else:
        skeleton_span = 1.0
    bones_payload: list[dict[str, Any]] = []
    any_estimated = bool(legacy_tails)
    for name in sorted(local_heads):
        head = local_heads[name]
        if name in legacy_tails and rest_distance(legacy_heads.get(name, head), head) <= max(0.01, skeleton_span * 0.01):
            tail = legacy_tails[name]
            tail_source = "legacy_v1"
        else:
            children = child_map.get(name, [])
            primary = str(primary_map.get(name) or "")
            if primary in children:
                tail = local_heads[primary]
                tail_source = "inherited"
            elif children:
                tail = local_heads[children[0]]
                tail_source = "inherited"
            else:
                parent = parents_by_name.get(name)
                parent_length = 0.0
                if parent:
                    parent_dir = [local_heads[name][i] - local_heads[parent][i] for i in range(3)]
                    parent_length = math.sqrt(sum(value * value for value in parent_dir))
                length = max(0.03, min(skeleton_span * 0.12, parent_length * 0.38 if parent_length > 1e-5 else skeleton_span * 0.06))
                direction = axes_by_name[name][1]
                tail = [round(head[i] + direction[i] * length, 6) for i in range(3)]
                tail_source = "importer_inferred"
                any_estimated = True
        item: dict[str, Any] = {
            "name": name,
            "parent": parents_by_name.get(name),
            "head": head,
            "tail": tail,
            "axes": axes_by_name[name],
            "tail_source": tail_source,
        }
        hint = connections.get(name)
        if isinstance(hint, dict):
            item["connection_hint"] = hint
        bones_payload.append(item)
    record = build_rest_record(
        bones_payload,
        armature_name=str(nodes[armature_index].get("name") or "Armature"),
        template_id=(template or {}).get("id") if isinstance(template, dict) else None,
        template_version=(template or {}).get("version") if isinstance(template, dict) else None,
        provenance="legacy_v1_migrated" if legacy_tails else provenance,
        estimated=bool(any_estimated or not legacy_tails),
    )
    return record, str(nodes[armature_index].get("name") or "Armature")


def _actual_rest_contract_from_inferred(
    inferred: dict[str, Any],
) -> tuple[dict[str, list[float]], dict[str, str | None], str]:
    joints = inferred.get("joints") if isinstance(inferred.get("joints"), dict) else {}
    bones = inferred.get("bones") if isinstance(inferred.get("bones"), dict) else {}
    heads: dict[str, list[float]] = {}
    parents: dict[str, str | None] = {}
    for name, item in bones.items():
        if not isinstance(item, dict):
            continue
        head_joint = item.get("head_joint")
        if head_joint in joints and isinstance(joints[head_joint], list):
            heads[str(name)] = [float(v) for v in joints[head_joint]]
        parent = item.get("parent")
        parents[str(name)] = str(parent) if isinstance(parent, str) else None
    armature_name = str(inferred.get("armature_name") or "Armature")
    return heads, parents, armature_name


def validate_rest_record_against_glb(
    path: str | Path,
    record: dict[str, Any],
    *,
    template: dict[str, Any] | None = None,
    position_tolerance_m: float = REST_RECORD_EPSILON_M,
) -> list[str]:
    """Validate a candidate record against actual nodes, hierarchy and skin."""
    errors = list(validate_rest_record(record))
    if errors:
        return errors
    try:
        report = inspect_glb(path)
        _raw, raw_doc, _blob, _chunks = read_glb(path)
    except Exception as exc:  # noqa: BLE001
        return [f"无法检查实际 GLB 骨架: {exc}"]
    # validate_rest_record_against_glb is also called for a candidate record
    # when the GLB has no embedded v2 metadata. Check every skin by glTF joint
    # node identity (not bone-name set) before trusting the inferred record.
    record_bones = {str(name) for name in (record.get("bones") or {})}
    skin_joint_lists, node_names, identity_errors = _collect_skin_joint_nodes(raw_doc)
    for item in identity_errors:
        errors.append(item if item.startswith("candidate_record_") else f"candidate_record_{item}")
    for skin_index, joint_indices in enumerate(skin_joint_lists):
        for joint_node in joint_indices:
            joint_name = node_names.get(joint_node, f"joint_{joint_node}")
            if joint_name not in record_bones:
                errors.append(
                    f"candidate_record_skin_uncovered:skin[{skin_index}]:node[{joint_node}]:{joint_name}"
                )
    referenced_names = set(node_names.values())
    missing_record_bones = sorted(record_bones - referenced_names)
    if missing_record_bones:
        errors.append(
            "candidate_record_bones_not_in_skin:" + ",".join(missing_record_bones[:12])
        )
    if not report.get("ok"):
        errors.extend(str(item) for item in (report.get("errors") or ["GLB 检查失败"]))
        return errors
    if errors:
        return errors
    try:
        inferred, _armature = infer_rest_record_from_glb(path, template=template)
    except Exception as exc:  # noqa: BLE001
        return [f"无法检查实际 GLB 骨架: {exc}"]
    metadata = (report.get("rig") or {}).get("rest_metadata") or {}
    status = metadata.get("status")
    if status == "valid_v2" and metadata.get("record") != record:
        errors.append("候选记录与 GLB 内嵌权威 was_bone_rest 不一致")
    elif status not in {"valid_v2", "missing"}:
        errors.extend(str(item) for item in (metadata.get("errors") or [f"rest_metadata_status={status!r}"]))
    actual_heads, actual_parents, _ = _actual_rest_contract_from_inferred(inferred)
    if set(record.get("bones") or {}) != set(inferred.get("bones") or {}):
        errors.append("candidate_record_bone_coverage_mismatch")
    errors.extend(
        validate_rest_record(
            record,
            actual_heads=actual_heads,
            actual_parents=actual_parents,
            check_signature=True,
            position_tolerance_m=position_tolerance_m,
        )
    )
    inferred_bones = inferred.get("bones") if isinstance(inferred.get("bones"), dict) else {}
    record_bones = record.get("bones") if isinstance(record.get("bones"), dict) else {}
    for name, item in record_bones.items():
        if not isinstance(item, dict) or not isinstance(item.get("axes"), list):
            continue
        actual_item = inferred_bones.get(name)
        actual_axes = actual_item.get("axes") if isinstance(actual_item, dict) else None
        if not isinstance(actual_axes, list) or len(actual_axes) != 3:
            continue
        for axis_index in range(3):
            if rest_distance(item["axes"][axis_index], actual_axes[axis_index]) > 0.01:
                errors.append(f"bones.{name}.axes[{axis_index}] 与实际节点不一致")
                break
    return errors

def recover_rest_record_from_bind_report(
    path: str | Path,
    report: Any,
    *,
    template: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Recover a v2 record only from a report bound to this exact GLB SHA.

    A complete embedded/validated v2 record may recover as exact.  A legacy
    coordinate-only report cannot prove authored v2 provenance: its tails are
    returned only as an estimated=true ``bind_report_unverified`` candidate,
    which pipeline gates must keep pending manual confirmation. If a report
    has no matching output artifact SHA or its record was inferred, it is
    rejected here and the caller must keep/fall back to an explicit candidate.
    """
    if not isinstance(report, dict):
        return None
    actual_sha = sha256_file(path)
    bound_sha = str(report.get("output_glb_sha256") or "").strip().lower()
    if not bound_sha or bound_sha != actual_sha:
        return None
    if str(report.get("tool") or "") not in {"blender_bind_template", "blender_bone_edit"}:
        return None
    report_estimated = report.get("estimated") if "estimated" in report else None
    if report_estimated is not None and not isinstance(report_estimated, bool):
        return None
    declared_rest_hash = report.get("rest_record_sha256") if "rest_record_sha256" in report else None
    if declared_rest_hash is not None and (
        not isinstance(declared_rest_hash, str)
        or not declared_rest_hash
        or len(declared_rest_hash) != 64
        or any(ch not in "0123456789abcdefABCDEF" for ch in declared_rest_hash)
    ):
        return None
    existing = report.get("rest_record")
    if isinstance(existing, dict):
        if existing.get("schema_version") != REST_SCHEMA_VERSION:
            return None
        if validate_rest_record(existing):
            return None
        if report_estimated is not None and report_estimated is not bool(existing.get("estimated")):
            return None
        if declared_rest_hash is not None and declared_rest_hash.lower() != record_sha256(existing):
            return None
        if validate_rest_record_against_glb(path, existing, template=template):
            return None
        return copy.deepcopy(existing)
    if "rest_record" in report and report.get("rest_record") is not None:
        return None
    # Coordinate-only reports are inferred/unverified by definition.  Any
    # top-level estimated/rest_record_sha256 field is a claim about an omitted
    # v2 record and must not be ignored or laundered into estimated=false.
    if "estimated" in report or "rest_record_sha256" in report:
        return None
    armature = report.get("armature") if isinstance(report.get("armature"), dict) else {}
    coordinates = armature.get("coordinates")
    if not isinstance(coordinates, dict) or not coordinates:
        return None
    try:
        inferred, _armature_name = infer_rest_record_from_glb(path, template=template)
    except Exception:  # noqa: BLE001
        return None
    joints = inferred.get("joints") if isinstance(inferred.get("joints"), dict) else {}
    inferred_bones = inferred.get("bones") if isinstance(inferred.get("bones"), dict) else {}
    if not inferred_bones:
        return None
    topology = (template or {}).get("joint_topology") if isinstance(template, dict) else {}
    connections = topology.get("connections") if isinstance(topology, dict) else {}
    connections = connections if isinstance(connections, dict) else {}

    def _converted(point: Any, *, blender_z_up: bool) -> list[float] | None:
        if not isinstance(point, (list, tuple)) or len(point) != 3:
            return None
        try:
            x, y, z = (float(value) for value in point)
        except (TypeError, ValueError):
            return None
        if not all(math.isfinite(value) for value in (x, y, z)):
            return None
        return [round(x, 6), round(z, 6), round(-y, 6)] if blender_z_up else [round(x, 6), round(y, 6), round(z, 6)]

    converted_coordinates: dict[str, dict[str, list[float]]] = {}
    for mode in (True, False):
        candidate: dict[str, dict[str, list[float]]] = {}
        matched = 0
        considered = 0
        for name, item in inferred_bones.items():
            raw = coordinates.get(name)
            if not isinstance(raw, dict):
                continue
            head = _converted(raw.get("head"), blender_z_up=mode)
            tail = _converted(raw.get("tail"), blender_z_up=mode)
            if head is None or tail is None:
                continue
            head_joint = item.get("head_joint") if isinstance(item, dict) else None
            actual_head = joints.get(str(head_joint)) if isinstance(joints, dict) else None
            if not isinstance(actual_head, list) or len(actual_head) != 3:
                continue
            considered += 1
            if rest_distance(head, actual_head) <= REST_RECORD_EPSILON_M:
                matched += 1
            candidate[name] = {"head": head, "tail": tail}
        if considered == len(inferred_bones) and matched == len(inferred_bones):
            converted_coordinates = candidate
            break
    if not converted_coordinates:
        return None
    all_actual_heads = [
        joints[str(item.get("head_joint"))]
        for item in inferred_bones.values()
        if isinstance(item, dict) and isinstance(joints.get(str(item.get("head_joint"))), list)
    ]
    if all_actual_heads:
        span = math.sqrt(sum(
            (max(point[axis] for point in all_actual_heads) - min(point[axis] for point in all_actual_heads)) ** 2
            for axis in range(3)
        ))
        bounds_min = [min(point[axis] for point in all_actual_heads) for axis in range(3)]
        bounds_max = [max(point[axis] for point in all_actual_heads) for axis in range(3)]
    else:
        span, bounds_min, bounds_max = 1.0, [-1.0, -1.0, -1.0], [1.0, 1.0, 1.0]
    max_tail_length = max(1.0, span * 2.0)
    margin = max(0.5, span * 0.75)
    rows: list[dict[str, Any]] = []
    for name, item in inferred_bones.items():
        if not isinstance(item, dict):
            return None
        coordinate = converted_coordinates.get(name)
        if coordinate is None:
            return None
        head_joint = item.get("head_joint")
        actual_head = joints.get(str(head_joint)) if isinstance(joints, dict) else None
        if not isinstance(actual_head, list):
            return None
        tail = coordinate["tail"]
        tail_length = rest_distance(actual_head, tail)
        if tail_length <= 1e-5 or tail_length > max_tail_length:
            return None
        if any(
            float(tail[axis]) < bounds_min[axis] - margin or float(tail[axis]) > bounds_max[axis] + margin
            for axis in range(3)
        ):
            return None
        row: dict[str, Any] = {
            "name": name,
            "parent": item.get("parent"),
            "head": actual_head,
            "tail": tail,
            "axes": item.get("axes"),
            "tail_source": "bind_report_unverified",
        }
        hint = connections.get(name)
        if isinstance(hint, dict):
            row["connection_hint"] = hint
        rows.append(row)
    try:
        recovered = build_rest_record(
            rows,
            armature_name=str(inferred.get("armature_name") or "Armature"),
            template_id=(template or {}).get("id") if isinstance(template, dict) else inferred.get("template_id"),
            template_version=(template or {}).get("version") if isinstance(template, dict) else inferred.get("template_version"),
            provenance="bind_report_unverified",
            source_artifact_sha256=actual_sha,
            estimated=True,
        )
    except ValueError:
        return None
    if validate_rest_record_against_glb(path, recovered, template=template):
        return None
    return recovered

def attach_rest_record_to_glb(
    source: str | Path,
    destination: str | Path,
    record: dict[str, Any],
    armature_node_name: str | None = None,
) -> dict[str, Any]:
    raw = Path(source).read_bytes()
    if len(raw) < 20 or raw[:4] != b"glTF":
        raise ValueError("无法写入 was_bone_rest: 不是 GLB 文件")
    declared = struct.unpack_from("<I", raw, 8)[0]
    json_len = struct.unpack_from("<I", raw, 12)[0]
    if declared != len(raw) or raw[16:20] != b"JSON":
        raise ValueError("无法写入 was_bone_rest: GLB 头非法")
    doc = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    if not isinstance(doc, dict):
        raise ValueError("无法写入 was_bone_rest: GLB JSON 顶层非法")
    nodes = doc.get("nodes")
    if not isinstance(nodes, list):
        raise ValueError("无法写入 was_bone_rest: nodes 缺失")
    candidates = [
        (index, node)
        for index, node in enumerate(nodes)
        if armature_node_name and str(node.get("name") or "") == armature_node_name
    ]
    if not candidates:
        candidates = [
            (index, node)
            for index, node in enumerate(nodes)
            if isinstance(node.get("extras"), dict) and "was_bone_rest" in node["extras"]
        ]
    if len(candidates) != 1:
        raise ValueError("无法写入 was_bone_rest: 无法唯一确定 armature 节点")
    node_index, node = candidates[0]
    extras = node.get("extras")
    if not isinstance(extras, dict):
        extras = {}
        node["extras"] = extras
    extras["was_bone_rest"] = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    offset = 20 + json_len
    other_chunks = bytearray()
    while offset + 8 <= len(raw):
        length, kind = struct.unpack_from("<I4s", raw, offset)
        other_chunks.extend(raw[offset : offset + 8 + length])
        offset += 8 + length
    body = bytearray(struct.pack("<I4s", len(encoded), b"JSON") + encoded + other_chunks)
    written = struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + bytes(body)
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.was-rest-{len(written)}.tmp")
    temp.write_bytes(written)
    temp.replace(target)
    return {"node_index": node_index, "node_name": node.get("name"), "bytes": len(written)}


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"非法 JSON 数值: {value}")


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_glb(
    path: str | Path,
    *,
    share_bin: bool = False,
) -> tuple[bytes, dict[str, Any], bytes | memoryview, list[dict[str, Any]]]:
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise ValueError(f"无法读取 GLB 文件: {exc}") from exc
    if len(raw) < 20:
        raise ValueError("GLB 文件过短")
    try:
        magic, version, declared, json_len, json_type = struct.unpack_from("<4sIII4s", raw, 0)
    except struct.error as exc:
        raise ValueError("GLB 文件头不完整") from exc
    if magic != b"glTF" or version != 2 or json_type != b"JSON":
        raise ValueError("不是有效的 glTF 2.0 GLB 文件")
    if declared != len(raw):
        raise ValueError(f"GLB 声明长度不一致: declared={declared} actual={len(raw)}")
    if json_len % 4 != 0:
        raise ValueError("JSON chunk 长度未按 4 字节对齐")
    if 20 + json_len > len(raw):
        raise ValueError("JSON chunk 越界")
    try:
        text = raw[20 : 20 + json_len].decode("utf-8")
        doc = json.loads(text, parse_constant=_reject_json_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"JSON chunk 解析失败: {exc}") from exc
    if not isinstance(doc, dict):
        raise ValueError("GLB JSON 顶层必须是对象")
    chunks = [{"type": "JSON", "bytes": json_len}]
    offset = 20 + json_len
    bin_chunk: bytes | memoryview = b""
    while offset + 8 <= len(raw):
        try:
            length, kind = struct.unpack_from("<I4s", raw, offset)
        except struct.error as exc:
            raise ValueError("GLB chunk 头不完整") from exc
        if length % 4 != 0:
            raise ValueError("GLB chunk 长度未按 4 字节对齐")
        start = offset + 8
        end = start + length
        if end > len(raw):
            raise ValueError("GLB chunk 越界")
        label = kind.rstrip(b"\x00").decode("ascii", errors="replace")
        chunks.append({"type": label, "bytes": length})
        if kind == b"BIN\x00":
            # Inspection only reads the BIN chunk.  A zero-copy view avoids a
            # second ~59MB allocation for large GLBs; other callers retain the
            # historical bytes return value unless they explicitly opt in.
            bin_chunk = memoryview(raw)[start:end] if share_bin else raw[start:end]
        offset = end
    if offset != len(raw):
        raise ValueError("GLB chunk 尾部存在未解析字节")
    return raw, doc, bin_chunk, chunks


class GlbDocument:
    def __init__(self, doc: dict[str, Any], blob: bytes | bytearray | memoryview):
        self.doc = doc
        self.blob = blob

    def validate_structure(self) -> None:
        if not isinstance(self.doc, dict):
            raise ValueError("GLB JSON 顶层必须是对象")
        if "asset" in self.doc and not isinstance(self.doc["asset"], dict):
            raise ValueError("asset 必须是对象")
        for field in TOP_LEVEL_LIST_FIELDS:
            value = self.doc.get(field, [])
            if not isinstance(value, list):
                raise ValueError(f"{field} 必须是数组")
            for idx, item in enumerate(value):
                if not isinstance(item, dict):
                    raise ValueError(f"{field}[{idx}] 必须是对象")

        nodes = self.doc.get("nodes", [])
        meshes = self.doc.get("meshes", [])
        materials = self.doc.get("materials", [])
        textures = self.doc.get("textures", [])
        scenes = self.doc.get("scenes", [])
        accessors = self.doc.get("accessors", [])
        skins = self.doc.get("skins", [])
        images = self.doc.get("images", [])
        samplers = self.doc.get("samplers", [])
        cameras = self.doc.get("cameras", [])
        buffer_views = self.doc.get("bufferViews", [])
        root_extensions = self.doc.get("extensions")
        if root_extensions is not None and not isinstance(root_extensions, dict):
            raise ValueError("extensions 必须是对象")
        variant_count = 0
        light_count = 0
        if isinstance(root_extensions, dict):
            variants_ext = root_extensions.get("KHR_materials_variants")
            if variants_ext is not None:
                if not isinstance(variants_ext, dict) or not isinstance(variants_ext.get("variants"), list):
                    raise ValueError("extensions.KHR_materials_variants.variants 必须是数组")
                for idx, variant in enumerate(variants_ext["variants"]):
                    if not isinstance(variant, dict):
                        raise ValueError(f"extensions.KHR_materials_variants.variants[{idx}] 必须是对象")
                variant_count = len(variants_ext["variants"])
            lights_ext = root_extensions.get("KHR_lights_punctual")
            if lights_ext is not None:
                if not isinstance(lights_ext, dict) or not isinstance(lights_ext.get("lights"), list):
                    raise ValueError("extensions.KHR_lights_punctual.lights 必须是数组")
                for idx, light in enumerate(lights_ext["lights"]):
                    if not isinstance(light, dict):
                        raise ValueError(f"extensions.KHR_lights_punctual.lights[{idx}] 必须是对象")
                light_count = len(lights_ext["lights"])

        if "scene" in self.doc:
            _require_index(self.doc["scene"], len(scenes), "scene")
        for scene_index, scene in enumerate(scenes):
            scene_nodes = scene.get("nodes", [])
            if not isinstance(scene_nodes, list):
                raise ValueError(f"scenes[{scene_index}].nodes 必须是数组")
            for idx, node_index in enumerate(scene_nodes):
                _require_index(node_index, len(nodes), f"scenes[{scene_index}].nodes[{idx}]")
        for node_index, node in enumerate(nodes):
            _node_local_matrix(node, f"nodes[{node_index}]")
            children = node.get("children", [])
            if not isinstance(children, list):
                raise ValueError(f"nodes[{node_index}].children 必须是数组")
            for idx, child in enumerate(children):
                _require_index(child, len(nodes), f"nodes[{node_index}].children[{idx}]")
            if "mesh" in node:
                _require_index(node["mesh"], len(meshes), f"nodes[{node_index}].mesh")
            if "skin" in node:
                _require_index(node["skin"], len(skins), f"nodes[{node_index}].skin")
            if "camera" in node:
                _require_index(node["camera"], len(cameras), f"nodes[{node_index}].camera")
            node_extensions = node.get("extensions")
            if node_extensions is not None:
                if not isinstance(node_extensions, dict):
                    raise ValueError(f"nodes[{node_index}].extensions 必须是对象")
                instancing = node_extensions.get("EXT_mesh_gpu_instancing")
                if instancing is not None:
                    if not isinstance(instancing, dict):
                        raise ValueError(f"nodes[{node_index}].extensions.EXT_mesh_gpu_instancing 必须是对象")
                    inst_attrs = instancing.get("attributes")
                    if not isinstance(inst_attrs, dict):
                        raise ValueError(f"nodes[{node_index}].extensions.EXT_mesh_gpu_instancing.attributes 必须是对象")
                    for semantic, accessor_index in inst_attrs.items():
                        _require_index(accessor_index, len(accessors), f"nodes[{node_index}].extensions.EXT_mesh_gpu_instancing.attributes.{semantic}")
                light_ext = node_extensions.get("KHR_lights_punctual")
                if light_ext is not None:
                    if not isinstance(light_ext, dict) or "light" not in light_ext:
                        raise ValueError(f"nodes[{node_index}].extensions.KHR_lights_punctual 缺少 light")
                    _require_index(light_ext["light"], light_count, f"nodes[{node_index}].extensions.KHR_lights_punctual.light")
        for mesh_index, mesh in enumerate(meshes):
            primitives = mesh.get("primitives", [])
            if not isinstance(primitives, list):
                raise ValueError(f"meshes[{mesh_index}].primitives 必须是数组")
            for prim_index, primitive in enumerate(primitives):
                if not isinstance(primitive, dict):
                    raise ValueError(f"meshes[{mesh_index}].primitives[{prim_index}] 必须是对象")
                attributes = primitive.get("attributes", {})
                if not isinstance(attributes, dict):
                    raise ValueError(f"meshes[{mesh_index}].primitives[{prim_index}].attributes 必须是对象")
                for semantic, accessor_index in attributes.items():
                    _require_index(accessor_index, len(accessors), f"primitive {mesh_index}/{prim_index} 属性 {semantic}")
                if "indices" in primitive:
                    _require_index(primitive["indices"], len(accessors), f"primitive {mesh_index}/{prim_index}.indices")
                if "material" in primitive:
                    _require_index(primitive["material"], len(materials), f"primitive {mesh_index}/{prim_index}.material")
                if "mode" in primitive:
                    mode = _require_int(primitive["mode"], f"primitive {mesh_index}/{prim_index}.mode", minimum=0)
                    if mode > 6:
                        raise ValueError(f"primitive {mesh_index}/{prim_index}.mode 超出 0..6")
                targets = primitive.get("targets")
                if targets is not None:
                    if not isinstance(targets, list):
                        raise ValueError(f"primitive {mesh_index}/{prim_index}.targets 必须是数组")
                    for target_index, target in enumerate(targets):
                        if not isinstance(target, dict):
                            raise ValueError(f"primitive {mesh_index}/{prim_index}.targets[{target_index}] 必须是对象")
                        for semantic, accessor_index in target.items():
                            _require_index(
                                accessor_index,
                                len(accessors),
                                f"primitive {mesh_index}/{prim_index}.targets[{target_index}].{semantic}",
                            )
                prim_extensions = primitive.get("extensions")
                if prim_extensions is not None:
                    if not isinstance(prim_extensions, dict):
                        raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions 必须是对象")
                    draco = prim_extensions.get("KHR_draco_mesh_compression")
                    if draco is not None:
                        if not isinstance(draco, dict):
                            raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_draco_mesh_compression 必须是对象")
                        if "bufferView" not in draco:
                            raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_draco_mesh_compression 缺少 bufferView")
                        _require_index(
                            draco["bufferView"], len(buffer_views),
                            f"primitive {mesh_index}/{prim_index}.extensions.KHR_draco_mesh_compression.bufferView",
                        )
                        draco_attrs = draco.get("attributes")
                        if not isinstance(draco_attrs, dict) or not draco_attrs:
                            raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_draco_mesh_compression.attributes 必须是非空对象")
                        for semantic, accessor_index in draco_attrs.items():
                            _require_index(
                                accessor_index, len(accessors),
                                f"primitive {mesh_index}/{prim_index}.extensions.KHR_draco_mesh_compression.attributes.{semantic}",
                            )
                    variants_ext = prim_extensions.get("KHR_materials_variants")
                    if variants_ext is not None:
                        if not isinstance(variants_ext, dict) or not isinstance(variants_ext.get("mappings"), list):
                            raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_materials_variants.mappings 必须是数组")
                        for mapping_index, mapping in enumerate(variants_ext["mappings"]):
                            if not isinstance(mapping, dict) or "material" not in mapping:
                                raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_materials_variants.mappings[{mapping_index}] 缺少 material")
                            _require_index(
                                mapping["material"], len(materials),
                                f"primitive {mesh_index}/{prim_index}.extensions.KHR_materials_variants.mappings[{mapping_index}].material",
                            )
                            mapping_variants = mapping.get("variants", [])
                            if not isinstance(mapping_variants, list):
                                raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_materials_variants.mappings[{mapping_index}].variants 必须是数组")
                            for variant_index, variant in enumerate(mapping_variants):
                                _require_index(
                                    variant, variant_count,
                                    f"primitive {mesh_index}/{prim_index}.extensions.KHR_materials_variants.mappings[{mapping_index}].variants[{variant_index}]",
                                )
        for skin_index, skin in enumerate(skins):
            joints = skin.get("joints", [])
            if not isinstance(joints, list):
                raise ValueError(f"skins[{skin_index}].joints 必须是数组")
            for idx, node_index in enumerate(joints):
                _require_index(node_index, len(nodes), f"skins[{skin_index}].joints[{idx}]")
            for key in ("inverseBindMatrices", "skeleton"):
                if key in skin:
                    size = len(accessors) if key == "inverseBindMatrices" else len(nodes)
                    _require_index(skin[key], size, f"skins[{skin_index}].{key}")
        for animation_index, animation in enumerate(self.doc.get("animations", [])):
            animation_samplers = animation.get("samplers", [])
            animation_channels = animation.get("channels", [])
            if not isinstance(animation_samplers, list) or any(not isinstance(item, dict) for item in animation_samplers):
                raise ValueError(f"animations[{animation_index}].samplers 必须是对象数组")
            if not isinstance(animation_channels, list) or any(not isinstance(item, dict) for item in animation_channels):
                raise ValueError(f"animations[{animation_index}].channels 必须是对象数组")
            for sampler_index, sampler in enumerate(animation_samplers):
                for key in ("input", "output"):
                    if key not in sampler:
                        raise ValueError(f"animations[{animation_index}].samplers[{sampler_index}] 缺少 {key}")
                    _require_index(sampler[key], len(accessors), f"animations[{animation_index}].samplers[{sampler_index}].{key}")
            for channel_index, channel in enumerate(animation_channels):
                if "sampler" not in channel:
                    raise ValueError(f"animations[{animation_index}].channels[{channel_index}] 缺少 sampler")
                _require_index(channel["sampler"], len(animation_samplers), f"animations[{animation_index}].channels[{channel_index}].sampler")
                target = channel.get("target", {})
                if not isinstance(target, dict):
                    raise ValueError(f"animations[{animation_index}].channels[{channel_index}].target 必须是对象")
                if "node" in target:
                    _require_index(target["node"], len(nodes), f"animations[{animation_index}].channels[{channel_index}].target.node")
                if "path" in target and str(target["path"]) not in {"translation", "rotation", "scale", "weights"}:
                    raise ValueError(f"animations[{animation_index}].channels[{channel_index}].target.path 非法")
            for sampler_index, sampler in enumerate(animation_samplers):
                if "interpolation" in sampler and str(sampler["interpolation"]) not in {"LINEAR", "STEP", "CUBICSPLINE"}:
                    raise ValueError(f"animations[{animation_index}].samplers[{sampler_index}].interpolation 非法")
        for material_index, material in enumerate(materials):
            if "extensions" in material and not isinstance(material.get("extensions"), dict):
                raise ValueError(f"materials[{material_index}].extensions 必须是对象")
            for path, value in _material_texture_values(material):
                _validate_texture_info(value, len(textures), f"materials[{material_index}].{path}")
        for texture_index, texture in enumerate(textures):
            if "source" in texture:
                _require_index(texture["source"], len(images), f"textures[{texture_index}].source")
            if "sampler" in texture:
                _require_index(texture["sampler"], len(samplers), f"textures[{texture_index}].sampler")
            texture_extensions = texture.get("extensions")
            if texture_extensions is not None:
                if not isinstance(texture_extensions, dict):
                    raise ValueError(f"textures[{texture_index}].extensions 必须是对象")
                for ext_name, ext_value in texture_extensions.items():
                    if isinstance(ext_value, dict) and "source" in ext_value:
                        _require_index(
                            ext_value["source"], len(images),
                            f"textures[{texture_index}].extensions.{ext_name}.source",
                        )
        for buffer_index in range(len(self.doc.get("buffers", []))):
            self._buffer_layout(buffer_index)
        for view_index in range(len(self.doc.get("bufferViews", []))):
            self._view(view_index)
        for accessor_index in range(len(accessors)):
            self._accessor_layout(accessor_index)

    def _buffer_layout(self, index: int) -> tuple[dict[str, Any], int]:
        buffers = self.doc.get("buffers", [])
        _require_index(index, len(buffers), "buffer")
        buffer = buffers[index]
        if not isinstance(buffer, dict):
            raise ValueError(f"buffers[{index}] 必须是对象")
        declared_length = _require_int(buffer.get("byteLength"), f"buffers[{index}].byteLength", minimum=0)
        if "uri" in buffer:
            raise ValueError(f"buffers[{index}] 使用外部 URI，检查器仅支持 GLB 内嵌 BIN")
        if index != 0:
            raise ValueError(f"buffers[{index}] 无对应 BIN chunk")
        if declared_length > len(self.blob):
            raise ValueError(f"buffers[{index}].byteLength 超出 BIN chunk 范围")
        return buffer, declared_length

    def _view(self, index: int) -> dict[str, Any]:
        views = self.doc.get("bufferViews", [])
        _require_index(index, len(views), "bufferView")
        view = views[index]
        if not isinstance(view, dict):
            raise ValueError(f"bufferView[{index}] 必须是对象")
        buffer_index = _require_index(view.get("buffer"), len(self.doc.get("buffers", [])), f"bufferViews[{index}].buffer")
        _buffer, declared_length = self._buffer_layout(buffer_index)
        byte_offset = _require_int(view.get("byteOffset", 0), f"bufferViews[{index}].byteOffset", minimum=0)
        byte_length = _require_int(view.get("byteLength"), f"bufferViews[{index}].byteLength", minimum=0)
        if byte_offset + byte_length > declared_length:
            raise ValueError(f"bufferViews[{index}] 超出 buffer.byteLength 范围")
        if "byteStride" in view:
            stride = _require_int(view["byteStride"], f"bufferViews[{index}].byteStride", minimum=1)
            if stride < 4 or stride > 252 or stride % 4 != 0:
                raise ValueError(f"bufferViews[{index}].byteStride 必须在 4–252 且按 4 对齐")
        if byte_offset + byte_length > len(self.blob):
            raise ValueError(f"bufferViews[{index}] 超出 BIN chunk 范围")
        return view

    def _accessor_layout(self, index: int) -> tuple[dict[str, Any], str, int, int, int, int, int]:
        accessors = self.doc.get("accessors", [])
        _require_index(index, len(accessors), "accessor")
        acc = accessors[index]
        if not isinstance(acc, dict):
            raise ValueError(f"accessors[{index}] 必须是对象")
        if "sparse" in acc:
            raise ValueError("检查器暂不解析 sparse accessor")
        if "bufferView" not in acc:
            raise ValueError(f"accessors[{index}] 缺少 bufferView")
        component_type = _require_int(acc.get("componentType"), f"accessors[{index}].componentType")
        component = COMPONENT.get(component_type)
        if component is None:
            raise ValueError(f"不支持的 componentType: {component_type}")
        fmt_char, component_size = component
        type_name = acc.get("type")
        if not isinstance(type_name, str) or type_name not in TYPE_COUNT:
            raise ValueError(f"不支持的 accessor type: {type_name!r}")
        count_comp = TYPE_COUNT[type_name]
        count = _require_int(acc.get("count"), f"accessors[{index}].count", minimum=0)
        acc_offset = _require_int(acc.get("byteOffset", 0), f"accessors[{index}].byteOffset", minimum=0)
        if "normalized" in acc and not isinstance(acc["normalized"], bool):
            raise ValueError(f"accessors[{index}].normalized 必须为布尔值")
        view = self._view(acc["bufferView"])
        view_offset = _require_int(view.get("byteOffset", 0), "bufferView.byteOffset", minimum=0)
        view_length = _require_int(view.get("byteLength"), "bufferView.byteLength", minimum=0)
        if acc_offset > view_length or view_offset + acc_offset > len(self.blob):
            raise ValueError(f"accessors[{index}].byteOffset 超出 bufferView 范围")
        element_size = component_size * count_comp
        stride = _require_int(view["byteStride"], "bufferView.byteStride", minimum=1) if "byteStride" in view else element_size
        if stride < element_size:
            raise ValueError(f"accessors[{index}] byteStride 小于元素长度")
        if count:
            required_end = acc_offset + (count - 1) * stride + element_size
            if required_end > view_length:
                raise ValueError(f"accessors[{index}] 数据超出 bufferView 范围")
            if view_offset + required_end > len(self.blob):
                raise ValueError(f"accessors[{index}] 数据超出 BIN chunk 范围")
        return acc, fmt_char, component_size, count_comp, count, stride, view_offset + acc_offset

    def accessor_count(self, index: int) -> int:
        return int(self._accessor_layout(index)[4])

    def iter_accessor(self, index: int):
        acc, fmt_char, _component_size, count_comp, count, stride, start = self._accessor_layout(index)
        unpacker = struct.Struct("<" + fmt_char * count_comp)
        normalized = bool(acc.get("normalized") and acc.get("componentType") in NORMALIZE_MAX)
        denom = float(NORMALIZE_MAX.get(acc.get("componentType"), 1.0))
        for i in range(count):
            off = start + i * stride
            vals = unpacker.unpack_from(self.blob, off)
            if normalized:
                vals = tuple(max(-1.0, v / denom) if fmt_char in {"b", "h"} else v / denom for v in vals)
            if count_comp == 1:
                yield vals[0]
            else:
                yield tuple(float(v) if isinstance(v, float) else v for v in vals)

    def accessor(self, index: int) -> list[Any]:
        return list(self.iter_accessor(index))

    def accessor_float_view(self, index: int, components: int) -> tuple[Any, int]:
        """Return a compact native float buffer for a FLOAT accessor.

        Contiguous little-endian accessors (the normal glTF layout) are exposed
        as a zero-copy ``memoryview.cast`` slice.  Strided accessors are copied
        into an ``array('f')`` so callers still never materialise Python tuples.
        """
        acc, fmt_char, component_size, count_comp, count, stride, start = self._accessor_layout(index)
        if fmt_char != "f" or count_comp != components or acc.get("normalized"):
            raise ValueError(f"accessor[{index}] 不是原生 {components} 分量 FLOAT 数组")
        element_size = component_size * count_comp
        if stride == element_size and sys.byteorder == "little":
            view = memoryview(self.blob)[start : start + count * element_size]
            try:
                return view.cast("f"), count
            except (TypeError, ValueError):
                pass
        out = native_array("f")
        unpacker = struct.Struct("<" + "f" * components)
        for i in range(count):
            out.extend(unpacker.unpack_from(self.blob, start + i * stride))
        if sys.byteorder != "little":
            out.byteswap()
        return out, count

    def accessor_uint_view(self, index: int, expected_components: int = 1) -> tuple[Any, int]:
        """Return a compact native unsigned-int buffer for scalar/vector indices."""
        acc, fmt_char, component_size, count_comp, count, stride, start = self._accessor_layout(index)
        if fmt_char not in {"B", "H", "I"} or count_comp != expected_components or acc.get("normalized"):
            raise ValueError(f"accessor[{index}] 不是无符号整数数组")
        typecode = {"B": "B", "H": "H", "I": "I"}[fmt_char]
        element_size = component_size * count_comp
        if stride == element_size and sys.byteorder == "little":
            view = memoryview(self.blob)[start : start + count * element_size]
            try:
                return view.cast(typecode), count
            except (TypeError, ValueError):
                pass
        out = native_array(typecode)
        unpacker = struct.Struct("<" + fmt_char * count_comp)
        for i in range(count):
            out.extend(unpacker.unpack_from(self.blob, start + i * stride))
        if sys.byteorder != "little":
            out.byteswap()
        return out, count

    def accessor_minmax(self, index: int) -> tuple[list[float], list[float]]:
        acc, _fmt, _size, count_comp, _count, _stride, _start = self._accessor_layout(index)
        if "min" in acc or "max" in acc:
            raw_min = acc.get("min")
            raw_max = acc.get("max")
            if not isinstance(raw_min, list) or not isinstance(raw_max, list):
                raise ValueError(f"accessors[{index}] min/max 必须同时为数组")
            if len(raw_min) != count_comp or len(raw_max) != count_comp:
                raise ValueError(f"accessors[{index}] min/max 长度与 accessor type 不一致")
            minimum = [_require_finite(value, f"accessors[{index}].min") for value in raw_min]
            maximum = [_require_finite(value, f"accessors[{index}].max") for value in raw_max]
            return minimum, maximum
        vals = self.accessor(index)
        if not vals:
            return [], []
        if isinstance(vals[0], tuple):
            return [min(v[i] for v in vals) for i in range(len(vals[0]))], [max(v[i] for v in vals) for i in range(len(vals[0]))]
        return [min(vals)], [max(vals)]


def _image_info(doc: GlbDocument) -> list[dict[str, Any]]:
    result = []
    for image_index, image in enumerate(doc.doc.get("images", [])):
        if not isinstance(image, dict):
            raise ValueError(f"images[{image_index}] 必须是对象")
        info: dict[str, Any] = {
            "name": _safe_name(image.get("name"), f"image_{image_index}") if "name" in image else None,
            "mime": image.get("mimeType") if isinstance(image.get("mimeType"), str) else None,
            "width": None,
            "height": None,
            "embedded": False,
        }
        if "uri" in image:
            if not isinstance(image["uri"], str):
                raise ValueError(f"images[{image_index}].uri 必须是字符串")
            info["uri"] = image["uri"]
        if "bufferView" in image:
            if "uri" in image:
                raise ValueError(f"images[{image_index}] 不得同时声明 uri 与 bufferView")
            view = doc._view(image["bufferView"])
            start = _require_int(view.get("byteOffset", 0), "image bufferView.byteOffset", minimum=0)
            length = _require_int(view.get("byteLength"), "image bufferView.byteLength", minimum=0)
            if start + length > len(doc.blob):
                raise ValueError(f"images[{image_index}].bufferView 超出 BIN chunk 范围")
            data = bytes(doc.blob[start : start + length])
            info["embedded"] = True
            info["bytes"] = len(data)
            if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
                info["mime"] = "image/png"
                info["width"], info["height"] = struct.unpack_from(">II", data, 16)
            elif data.startswith(b"\xff\xd8"):
                info["mime"] = "image/jpeg"
                pos = 2
                while pos + 3 < len(data):
                    if data[pos] != 0xFF:
                        pos += 1
                        continue
                    while pos < len(data) and data[pos] == 0xFF:
                        pos += 1
                    if pos >= len(data):
                        break
                    marker = data[pos]
                    pos += 1
                    if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
                        continue
                    if pos + 2 > len(data):
                        break
                    segment_length = int.from_bytes(data[pos : pos + 2], "big")
                    if segment_length < 2 or pos + segment_length > len(data):
                        break
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                        if segment_length >= 7:
                            info["height"], info["width"] = struct.unpack_from(">HH", data, pos + 3)
                        break
                    pos += segment_length
        result.append(info)
    return result


def _topology_for_primitive(
    doc: GlbDocument,
    positions: Any,
    indices: Any | None,
) -> dict[str, int]:
    # Weld vertices by position for topology checks across hard-normal export
    # seams, but keep every large collection compact.  The previous naive path
    # materialised tuples for every vertex/edge and peaked above 1.6GB on the
    # 56MB / 2.45M-triangle reference building.
    n = len(positions)
    flat = getattr(positions, "flat", None)
    weld: dict[tuple[int, int, int], int] = {}
    remap = native_array("I")
    if flat is not None:
        for index in range(n):
            offset = index * 3
            key = (
                round(flat[offset] * 1_000_000),
                round(flat[offset + 1] * 1_000_000),
                round(flat[offset + 2] * 1_000_000),
            )
            welded = weld.get(key)
            if welded is None:
                welded = len(weld)
                weld[key] = welded
            remap.append(welded)
    else:
        for index in range(n):
            pos = positions[index]
            key = (round(pos[0] * 1_000_000), round(pos[1] * 1_000_000), round(pos[2] * 1_000_000))
            welded = weld.get(key)
            if welded is None:
                welded = len(weld)
                weld[key] = welded
            remap.append(welded)
    weld_count = len(weld)
    del weld
    index_count = n if indices is None else len(indices)
    if index_count % 3 != 0:
        return {"degenerate_triangles": 0, "invalid_indices": 1, "boundary_edges": 0, "non_manifold_edges": 0, "loose_vertices": 0, "triangles": 0}
    invalid = 0
    degenerate = 0
    edges: dict[int, int] = {}
    used = bytearray(weld_count)
    for t in range(0, index_count, 3):
        if indices is None:
            i0, i1, i2 = t, t + 1, t + 2
        else:
            i0, i1, i2 = int(indices[t]), int(indices[t + 1]), int(indices[t + 2])
        if i0 < 0 or i0 >= n or i1 < 0 or i1 >= n or i2 < 0 or i2 >= n:
            invalid += 1
            continue
        a, b, c = int(remap[i0]), int(remap[i1]), int(remap[i2])
        if a == b or b == c or a == c:
            degenerate += 1
            continue
        if flat is not None:
            pa0, pa1, pa2 = flat[i0 * 3], flat[i0 * 3 + 1], flat[i0 * 3 + 2]
            pb0, pb1, pb2 = flat[i1 * 3], flat[i1 * 3 + 1], flat[i1 * 3 + 2]
            pc0, pc1, pc2 = flat[i2 * 3], flat[i2 * 3 + 1], flat[i2 * 3 + 2]
        else:
            pa, pb, pc = positions[i0], positions[i1], positions[i2]
            pa0, pa1, pa2 = pa[0], pa[1], pa[2]
            pb0, pb1, pb2 = pb[0], pb[1], pb[2]
            pc0, pc1, pc2 = pc[0], pc[1], pc[2]
        ux, uy, uz = pb0 - pa0, pb1 - pa1, pb2 - pa2
        vx, vy, vz = pc0 - pa0, pc1 - pa1, pc2 - pa2
        cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if math.sqrt(cx * cx + cy * cy + cz * cz) <= 1e-12:
            degenerate += 1
            continue
        used[a] = 1
        used[b] = 1
        used[c] = 1
        for u, v in ((a, b), (b, c), (c, a)):
            key = (u << 32) | v if u < v else (v << 32) | u
            edges[key] = edges.get(key, 0) + 1
    boundary = 0
    nonmanifold = 0
    for count in edges.values():
        if count == 1:
            boundary += 1
        elif count > 2:
            nonmanifold += 1
    loose = weld_count - sum(used)
    return {
        "triangles": index_count // 3,
        "degenerate_triangles": degenerate,
        "invalid_indices": invalid,
        "boundary_edges": boundary,
        "non_manifold_edges": nonmanifold,
        "loose_vertices": max(0, loose),
    }


def _scene_mesh_instances(doc: GlbDocument) -> list[tuple[int, list[list[float]]]]:
    nodes = doc.doc.get("nodes", [])
    meshes = doc.doc.get("meshes", [])
    scenes = doc.doc.get("scenes", [])
    if not nodes:
        return [(mesh_index, _identity_matrix()) for mesh_index in range(len(meshes))]

    if scenes:
        scene_index = doc.doc.get("scene", 0)
        _require_index(scene_index, len(scenes), "scene")
        roots = scenes[scene_index].get("nodes", [])
    else:
        children = {child for node in nodes for child in node.get("children", [])}
        roots = [index for index in range(len(nodes)) if index not in children]

    instances: list[tuple[int, list[list[float]]]] = []

    def visit(node_index: int, parent_matrix: list[list[float]], ancestors: set[int]) -> None:
        _require_index(node_index, len(nodes), "scene node")
        if node_index in ancestors:
            raise ValueError(f"节点层级存在循环: node {node_index}")
        node = nodes[node_index]
        world_matrix = _matrix_multiply(parent_matrix, _node_local_matrix(node, f"nodes[{node_index}]"))
        if "mesh" in node:
            mesh_index = _require_index(node["mesh"], len(meshes), f"nodes[{node_index}].mesh")
            instances.append((mesh_index, world_matrix))
        for child_index in node.get("children", []):
            visit(child_index, world_matrix, ancestors | {node_index})

    for root_index in roots:
        visit(root_index, _identity_matrix(), set())
    return instances


_INSPECTION_CACHE_MAX = 16
_INSPECTION_CACHE_LOCK = threading.RLock()
_INSPECTION_CACHE: OrderedDict[str, tuple[int, int, str, dict[str, Any]]] = OrderedDict()
_INSPECTION_CONTENT_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_INSPECTION_CACHE_STATS = {"hits": 0, "misses": 0, "stores": 0, "evictions": 0}


def inspection_cache_stats() -> dict[str, int]:
    with _INSPECTION_CACHE_LOCK:
        return {**_INSPECTION_CACHE_STATS, "entries": len(_INSPECTION_CACHE), "max_entries": _INSPECTION_CACHE_MAX}


def clear_inspection_cache() -> None:
    with _INSPECTION_CACHE_LOCK:
        _INSPECTION_CACHE.clear()
        _INSPECTION_CONTENT_CACHE.clear()


def _store_inspection_cache(
    cache_key: str,
    mtime_ns: int,
    size: int,
    digest: str,
    report: dict[str, Any],
) -> None:
    with _INSPECTION_CACHE_LOCK:
        stored = copy.deepcopy(report)
        _INSPECTION_CACHE[cache_key] = (mtime_ns, size, digest, stored)
        _INSPECTION_CACHE.move_to_end(cache_key)
        _INSPECTION_CONTENT_CACHE[digest] = stored
        _INSPECTION_CONTENT_CACHE.move_to_end(digest)
        _INSPECTION_CACHE_STATS["stores"] += 1
        while len(_INSPECTION_CACHE) > _INSPECTION_CACHE_MAX:
            _INSPECTION_CACHE.popitem(last=False)
            _INSPECTION_CACHE_STATS["evictions"] += 1
        while len(_INSPECTION_CONTENT_CACHE) > _INSPECTION_CACHE_MAX:
            _INSPECTION_CONTENT_CACHE.popitem(last=False)


def prime_inspection_cache(path: str | Path, report: dict[str, Any]) -> bool:
    """Seed the path cache after an atomic move/copy of an already-inspected GLB."""
    if not isinstance(report, dict):
        return False
    digest = str(report.get("sha256") or "").strip().lower()
    if len(digest) != 64:
        return False
    file_path = Path(path)
    try:
        file_stat = file_path.stat()
    except OSError:
        return False
    _store_inspection_cache(str(file_path.resolve()), file_stat.st_mtime_ns, file_stat.st_size, digest, report)
    return True


def _new_inspection_report(
    file_path: Path,
    *,
    raw: bytes | None = None,
    digest: str | None = None,
) -> dict[str, Any]:
    byte_count = 0
    try:
        if raw is not None:
            byte_count = len(raw)
            digest = digest or hashlib.sha256(raw).hexdigest()
        else:
            byte_count = file_path.stat().st_size
            digest = sha256_file(file_path)
    except OSError:
        pass
    return {
        "schema_version": 1,
        "path": str(file_path),
        "filename": file_path.name,
        "bytes": byte_count,
        "sha256": digest,
        "ok": False,
        "checks": [],
        "errors": [],
        "warnings": [],
        "summary": {},
        "bounds": {},
        "topology": {"degenerate_triangles": 0, "invalid_indices": 0, "boundary_edges": 0, "non_manifold_edges": 0, "loose_vertices": 0, "triangles": 0},
        "normals": {},
        "materials": {},
        "rig": {},
        "animations": {},
    }


def _append_report_failure(report: dict[str, Any], check_id: str, label: str, message: str) -> dict[str, Any]:
    detail = message.strip() or "未知 GLB 检查错误"
    report["errors"].append(detail)
    report["checks"].append({"id": check_id, "label": label, "status": "fail", "detail": detail})
    report["ok"] = False
    return report


def _safe_name(value: Any, fallback: str) -> str:
    return value if isinstance(value, str) and value else fallback


def inspect_glb(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    try:
        cache_key = str(file_path.resolve())
        file_stat = file_path.stat()
    except OSError:
        cache_key = str(file_path)
        file_stat = None
    if file_stat is not None:
        with _INSPECTION_CACHE_LOCK:
            cached = _INSPECTION_CACHE.get(cache_key)
        if cached is not None and cached[0] == file_stat.st_mtime_ns and cached[1] == file_stat.st_size:
            try:
                digest = sha256_file(file_path)
            except OSError:
                digest = ""
            if digest and digest == cached[2]:
                with _INSPECTION_CACHE_LOCK:
                    _INSPECTION_CACHE.move_to_end(cache_key)
                    _INSPECTION_CACHE_STATS["hits"] += 1
                result = copy.deepcopy(cached[3])
                result["path"] = str(file_path)
                result["filename"] = file_path.name
                return result
    # Content cache: the same bytes may be moved/copied to another workspace
    # path (for example an environment copy or retry).  A streaming SHA-256
    # check avoids re-parsing millions of vertices while never trusting mtime.
    try:
        pre_digest = sha256_file(file_path)
    except OSError:
        pre_digest = ""
    if pre_digest:
        with _INSPECTION_CACHE_LOCK:
            content_cached = _INSPECTION_CONTENT_CACHE.get(pre_digest)
        if content_cached is not None:
            result = copy.deepcopy(content_cached)
            result["path"] = str(file_path)
            result["filename"] = file_path.name
            if file_stat is not None:
                _store_inspection_cache(cache_key, file_stat.st_mtime_ns, file_stat.st_size, pre_digest, result)
            with _INSPECTION_CACHE_LOCK:
                _INSPECTION_CACHE_STATS["hits"] += 1
            return result
    with _INSPECTION_CACHE_LOCK:
        _INSPECTION_CACHE_STATS["misses"] += 1
    try:
        raw, raw_doc, blob, chunks = read_glb(file_path, share_bin=True)
    except Exception as exc:
        report = _new_inspection_report(file_path)
        return _append_report_failure(report, "file_integrity", "GLB 文件完整性", f"GLB 文件无效: {exc}")

    raw_len = len(raw)
    digest = pre_digest or hashlib.sha256(raw).hexdigest()
    report = _new_inspection_report(file_path, raw=raw, digest=digest)
    doc = GlbDocument(raw_doc, blob)
    report["checks"].append({"id": "file_integrity", "label": "GLB 文件完整性", "status": "pass", "detail": f"glTF 2.0，{len(chunks)} 个 chunk，{raw_len} bytes"})
    try:
        doc.validate_structure()
    except Exception as exc:
        return _append_report_failure(report, "gltf_structure", "GLB 结构校验", f"GLB 结构无效: {exc}")
    try:
        result = _inspect_document(report, doc)
    except Exception as exc:
        result = _append_report_failure(
            report,
            "inspection_complete",
            "GLB 检查完成性",
            f"GLB 检查失败: {type(exc).__name__}: {exc}",
        )
    if file_stat is not None:
        try:
            after_stat = file_path.stat()
        except OSError:
            after_stat = None
        if after_stat is not None and after_stat.st_size == file_stat.st_size and after_stat.st_mtime_ns == file_stat.st_mtime_ns:
            _store_inspection_cache(cache_key, file_stat.st_mtime_ns, file_stat.st_size, digest, result)
    return result


def _load_position_values(doc: GlbDocument, accessor_index: Any) -> tuple[_Vec3Sequence, int]:
    if not _is_int(accessor_index):
        raise ValueError("POSITION accessor 索引必须为整数")
    _require_index(accessor_index, len(doc.doc.get("accessors", [])), "POSITION accessor")
    accessor = doc.doc["accessors"][accessor_index]
    if not isinstance(accessor, dict) or accessor.get("type") != "VEC3" or accessor.get("componentType") != 5126:
        raise ValueError("POSITION accessor 必须为 FLOAT VEC3")
    flat, count = doc.accessor_float_view(int(accessor_index), 3)
    nonfinite = 0
    for vertex_index in range(count):
        offset = vertex_index * 3
        if not all(math.isfinite(float(flat[offset + axis])) for axis in range(3)):
            nonfinite += 1
    if not nonfinite:
        return _Vec3Sequence(flat, count), 0
    cleaned = native_array("f")
    for vertex_index in range(count):
        offset = vertex_index * 3
        values = (float(flat[offset]), float(flat[offset + 1]), float(flat[offset + 2]))
        cleaned.extend(values if all(math.isfinite(value) for value in values) else (0.0, 0.0, 0.0))
    return _Vec3Sequence(cleaned, count), nonfinite


def _load_index_values(doc: GlbDocument, accessor_index: Any) -> Any:
    if not _is_int(accessor_index):
        raise ValueError("indices accessor 索引必须为整数")
    _require_index(accessor_index, len(doc.doc.get("accessors", [])), "indices accessor")
    accessor = doc.doc["accessors"][accessor_index]
    if not isinstance(accessor, dict) or accessor.get("type") != "SCALAR" or accessor.get("componentType") not in (5121, 5123, 5125):
        raise ValueError("indices accessor 必须为无符号整数 SCALAR")
    values, _count = doc.accessor_uint_view(int(accessor_index), 1)
    return values


def _inspect_document(report: dict[str, Any], doc: GlbDocument) -> dict[str, Any]:
    primitive_positions: dict[tuple[int, int], _Vec3Sequence] = {}
    primitive_skin: dict[tuple[int, int], dict[str, Any]] = {}
    total_verts = total_tris = total_prims = 0
    topo = {"degenerate_triangles": 0, "invalid_indices": 0, "boundary_edges": 0, "non_manifold_edges": 0, "loose_vertices": 0, "triangles": 0}
    normal_count = normal_zero = normal_nonfinite = 0
    material_indices: set[int] = set()
    weight_rows: list[Any] = []
    invalid_weight_components = 0
    invalid_weight_rows = 0
    weight_error_details_logged = 0
    extra_weight_error_details_logged = 0
    cross_weight_error_details_logged = 0
    duplicate_joint_details_logged = 0
    node_weight_error_details_logged = 0
    max_influences = 0
    unweighted = 0
    max_weight_error = 0.0
    max_influence_sets_per_primitive = 0
    unsupported_influence_set_count = 0
    duplicate_joint_references = 0
    primitive_errors: list[str] = []
    resource_errors: list[str] = []
    animation_errors: list[str] = []
    uv_errors: list[str] = []
    uv_bindings: list[dict[str, Any]] = []
    required_uv_sets: set[int] = set()
    present_uv_sets: set[int] = set()
    textured_primitives = 0
    untextured_primitives = 0
    default_material_primitives = 0
    invalid_material_references = 0
    materials = doc.doc.get("materials", [])

    for mesh_index, mesh in enumerate(doc.doc.get("meshes", [])):
        for prim_index, prim in enumerate(mesh.get("primitives", [])):
            total_prims += 1
            attrs = prim.get("attributes", {})
            # glTF allows JOINTS_n/WEIGHTS_n influence sets (n >= 0) where each
            # set carries up to four influences.  WAS consumes only set 0 today,
            # so any extra set must be rejected explicitly instead of silently
            # ignored.  Collect all sets first so pairing, type, count, weight,
            # normalization, duplicate-joint and skin-local-index diagnostics
            # can still be reported precisely for malformed extra sets.
            influence_attrs: dict[int, dict[str, str]] = {}
            for semantic in attrs:
                if not isinstance(semantic, str) or not semantic.startswith(("JOINTS_", "WEIGHTS_")):
                    continue
                match = re.fullmatch(r"(JOINTS|WEIGHTS)_([0-9]+)", semantic)
                if match is None:
                    primitive_errors.append(
                        f"mesh[{mesh_index}] primitive[{prim_index}] 蒙皮属性 {semantic} 语义名非法"
                    )
                    continue
                kind, raw_set_index = match.groups()
                influence_attrs.setdefault(int(raw_set_index), {})[kind] = semantic
            max_influence_sets_per_primitive = max(max_influence_sets_per_primitive, len(influence_attrs))
            extra_set_indices = sorted(index for index in influence_attrs if index >= 1)
            has_extra_influence_sets = bool(extra_set_indices)
            if "POSITION" not in attrs:
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 缺少 POSITION")
                continue
            try:
                positions, nonfinite_pos = _load_position_values(doc, attrs["POSITION"])
            except Exception as exc:
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} POSITION 非法: {exc}")
                continue
            primitive_positions[(mesh_index, prim_index)] = positions
            for semantic in attrs:
                if isinstance(semantic, str) and semantic.startswith("TEXCOORD_"):
                    try:
                        present_uv_sets.add(int(semantic.split("_", 1)[1]))
                    except ValueError:
                        uv_errors.append(f"mesh[{mesh_index}] primitive[{prim_index}] 含非法 UV 语义名 {semantic}")
            if nonfinite_pos:
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 发现 {nonfinite_pos} 个非有限顶点坐标")
            total_verts += len(positions)
            indices: Any | None = None
            indices_valid = True
            if "indices" in prim:
                try:
                    indices = _load_index_values(doc, prim["indices"])
                except Exception as exc:
                    primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} indices 非法: {exc}")
                    indices_valid = False
            if indices_valid:
                t = _topology_for_primitive(doc, positions, indices)
            else:
                t = {"degenerate_triangles": 0, "invalid_indices": 1, "boundary_edges": 0, "non_manifold_edges": 0, "loose_vertices": 0, "triangles": 0}
            for key in topo:
                topo[key] += t.get(key, 0)
            total_tris += t.get("triangles", 0)
            if t.get("invalid_indices", 0):
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 含 {t['invalid_indices']} 个非法顶点索引")
            if "material" in prim:
                material_index = prim["material"]
                if not _is_int(material_index) or material_index < 0 or material_index >= len(materials):
                    invalid_material_references += 1
                    primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 材质索引越界: {material_index!r}")
                else:
                    material_indices.add(material_index)

            # Resolve material -> textureInfo -> effective texCoord -> UV
            # accessor instead of trusting the mere presence of TEXCOORD_0.
            primitive_materials: list[int] = []
            if "material" in prim and _is_int(prim.get("material")) and 0 <= int(prim["material"]) < len(materials):
                primitive_materials.append(int(prim["material"]))
            prim_ext = prim.get("extensions") if isinstance(prim.get("extensions"), dict) else {}
            variant_mappings = (prim_ext.get("KHR_materials_variants") or {}).get("mappings") if isinstance(prim_ext, dict) else None
            for mapping in variant_mappings if isinstance(variant_mappings, list) else []:
                if isinstance(mapping, dict) and _is_int(mapping.get("material")) and 0 <= int(mapping["material"]) < len(materials):
                    if int(mapping["material"]) not in primitive_materials:
                        primitive_materials.append(int(mapping["material"]))
            if not primitive_materials:
                default_material_primitives += 1
            primitive_textured = False
            for material_index in primitive_materials:
                material = materials[material_index]
                for texture_path, texture_info in _material_texture_values(material):
                    primitive_textured = True
                    coord = _effective_texture_coord(texture_info)
                    prefix = f"material[{material_index}].{texture_path}"
                    if coord < 0:
                        uv_errors.append(f"{prefix} 的 texCoord 非法，mesh[{mesh_index}] primitive[{prim_index}] 无法解析 UV 集")
                        continue
                    required_uv_sets.add(coord)
                    uv_bindings.append({
                        "mesh": mesh_index, "primitive": prim_index,
                        "material": material_index, "texture_path": texture_path,
                        "tex_coord": coord,
                    })
                    uv_semantic = f"TEXCOORD_{coord}"
                    if uv_semantic not in attrs:
                        uv_errors.append(
                            f"{prefix} 引用 texCoord={coord}，但 mesh[{mesh_index}] primitive[{prim_index}] 缺少 {uv_semantic}"
                        )
                        continue
                    try:
                        uv_index = attrs[uv_semantic]
                        uv_acc = doc.doc["accessors"][uv_index]
                        if uv_acc.get("type") not in {"VEC2", "VEC3"}:
                            raise ValueError(f"{uv_semantic} accessor 必须为 VEC2 或 VEC3")
                        component_type = uv_acc.get("componentType")
                        if component_type not in (5126, 5121, 5123) or (component_type != 5126 and not uv_acc.get("normalized")):
                            raise ValueError(f"{uv_semantic} 必须为 FLOAT 或 normalized 无符号整数 accessor")
                        uv_values = doc.accessor(uv_index)
                        if len(uv_values) != len(positions):
                            raise ValueError(f"{uv_semantic} 顶点数量 {len(uv_values)} 与 POSITION {len(positions)} 不一致")
                        for vertex_index, value in enumerate(uv_values):
                            if not isinstance(value, tuple) or len(value) not in {2, 3} or any(not math.isfinite(float(x)) for x in value):
                                raise ValueError(f"{uv_semantic} vertex {vertex_index} 含非有限 UV 分量")
                    except Exception as exc:
                        uv_errors.append(
                            f"{prefix} 引用 texCoord={coord}，mesh[{mesh_index}] primitive[{prim_index}] 的 {uv_semantic} 非法: {exc}"
                        )
            if primitive_textured:
                textured_primitives += 1
            else:
                untextured_primitives += 1
            if "NORMAL" in attrs:
                try:
                    normal_accessor = doc.doc["accessors"][attrs["NORMAL"]]
                    if normal_accessor.get("type") != "VEC3" or normal_accessor.get("componentType") != 5126:
                        raise ValueError("NORMAL accessor 必须为 FLOAT VEC3")
                    normal_flat, normal_len = doc.accessor_float_view(attrs["NORMAL"], 3)
                    normal_count += normal_len
                    for normal_index in range(normal_len):
                        offset = normal_index * 3
                        x, y, z = normal_flat[offset], normal_flat[offset + 1], normal_flat[offset + 2]
                        if not math.isfinite(float(x)) or not math.isfinite(float(y)) or not math.isfinite(float(z)):
                            normal_nonfinite += 1
                        elif float(x) * float(x) + float(y) * float(y) + float(z) * float(z) <= 1e-12:
                            normal_zero += 1
                except Exception as exc:
                    primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} NORMAL 非法: {exc}")
            skin_record: dict[str, Any] = {
                "vertex_count": len(positions), "attributes": attrs,
                "weights": None, "joints": None,
                "extra_sets": [],
                "unsupported_influence_sets": [
                    (
                        influence_attrs[index].get("JOINTS", f"JOINTS_{index}"),
                        influence_attrs[index].get("WEIGHTS", f"WEIGHTS_{index}"),
                    )
                    for index in extra_set_indices
                ],
            }
            primitive_skin[(mesh_index, prim_index)] = skin_record
            if ("WEIGHTS_0" in attrs) != ("JOINTS_0" in attrs):
                skin_record["attribute_error"] = "WEIGHTS_0 与 JOINTS_0 必须成对出现"
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} WEIGHTS_0 与 JOINTS_0 必须成对出现")
            elif "WEIGHTS_0" in attrs and "JOINTS_0" in attrs:
                try:
                    weight_accessor = doc.doc["accessors"][attrs["WEIGHTS_0"]]
                    joint_accessor = doc.doc["accessors"][attrs["JOINTS_0"]]
                    if weight_accessor.get("type") != "VEC4" or joint_accessor.get("type") != "VEC4":
                        raise ValueError("WEIGHTS_0/JOINTS_0 必须为 VEC4 accessor")
                    if joint_accessor.get("componentType") not in (5121, 5123):
                        raise ValueError("JOINTS_0 必须为无符号整数 accessor")
                    weight_component = weight_accessor.get("componentType")
                    if weight_component not in (5126, 5121, 5123) or (weight_component != 5126 and not weight_accessor.get("normalized")):
                        raise ValueError("WEIGHTS_0 必须为 FLOAT 或 normalized 无符号整数 accessor")
                    weights = doc.accessor(attrs["WEIGHTS_0"])
                    joints_for_primitive = doc.accessor(attrs["JOINTS_0"])
                    if len(weights) != len(positions) or len(joints_for_primitive) != len(positions):
                        raise ValueError("WEIGHTS_0/JOINTS_0 顶点数量与 POSITION 不一致")
                    weight_rows.extend(weights)
                    skin_record["weights"] = weights
                    skin_record["joints"] = joints_for_primitive
                    for vertex_index, row in enumerate(weights):
                        if not isinstance(row, tuple) or len(row) != 4:
                            invalid_weight_rows += 1
                            primitive_errors.append(
                                f"mesh {mesh_index} primitive {prim_index} vertex {vertex_index} WEIGHTS_0 必须含 4 个分量"
                            )
                            continue
                        values = [float(value) for value in row]
                        row_invalid = False
                        if any(not math.isfinite(value) or value < -1e-6 or value > 1.0 + 1e-6 for value in values):
                            invalid_weight_components += sum(
                                1 for value in values if not math.isfinite(value) or value < -1e-6 or value > 1.0 + 1e-6
                            )
                            invalid_weight_rows += 1
                            row_invalid = True
                            if weight_error_details_logged < 8:
                                weight_error_details_logged += 1
                                primitive_errors.append(
                                    f"mesh {mesh_index} primitive {prim_index} vertex {vertex_index} WEIGHTS_0 分量必须有限且位于 0..1: {values}"
                                )
                        max_influences = max(max_influences, sum(1 for value in values if math.isfinite(value) and value > 1e-6))
                        row_sum = sum(value for value in values if math.isfinite(value))
                        # With additional influence sets the normalization
                        # rule applies to the per-vertex sum across all sets,
                        # which is evaluated below once every set is parsed.
                        if not has_extra_influence_sets:
                            max_weight_error = max(max_weight_error, abs(row_sum - 1.0))
                            if row_sum <= 1e-6:
                                unweighted += 1
                            if not row_invalid and abs(row_sum - 1.0) > 1e-4:
                                invalid_weight_rows += 1
                                if weight_error_details_logged < 8:
                                    weight_error_details_logged += 1
                                    primitive_errors.append(
                                        f"mesh {mesh_index} primitive {prim_index} vertex {vertex_index} WEIGHTS_0 行和 {row_sum:.8g} 未归一化"
                                    )
                except Exception as exc:
                    primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 蒙皮 accessor 非法: {exc}")

            if has_extra_influence_sets:
                extra_sets: list[dict[str, Any]] = []
                for set_index in extra_set_indices:
                    unsupported_influence_set_count += 1
                    names = influence_attrs.get(set_index, {})
                    joints_name = names.get("JOINTS", f"JOINTS_{set_index}")
                    weights_name = names.get("WEIGHTS", f"WEIGHTS_{set_index}")
                    if "JOINTS" in names and "WEIGHTS" in names:
                        primitive_errors.append(
                            f"multiple_skin_influence_sets_unsupported: mesh[{mesh_index}] primitive[{prim_index}] "
                            f"属性 {joints_name}/{weights_name}（当前管线仅支持第 0 组 4 个影响）"
                        )
                    else:
                        present_name = joints_name if "JOINTS" in names else weights_name
                        missing_name = weights_name if "JOINTS" in names else joints_name
                        primitive_errors.append(
                            f"multiple_skin_influence_sets_unsupported: mesh[{mesh_index}] primitive[{prim_index}] "
                            f"属性 {present_name} 缺少配对的 {missing_name}（当前管线仅支持第 0 组 4 个影响）"
                        )
                    parsed_set: dict[str, Any] = {
                        "index": set_index,
                        "joints_name": joints_name,
                        "weights_name": weights_name,
                        "joints": None,
                        "weights": None,
                    }
                    if "JOINTS" in names:
                        try:
                            extra_joint_accessor = doc.doc["accessors"][attrs[joints_name]]
                            if extra_joint_accessor.get("type") != "VEC4":
                                raise ValueError(f"{joints_name} 必须为 VEC4 accessor")
                            if extra_joint_accessor.get("componentType") not in (5121, 5123):
                                raise ValueError(f"{joints_name} 必须为无符号整数 accessor")
                            if extra_joint_accessor.get("normalized"):
                                raise ValueError(f"{joints_name} 不得声明 normalized")
                            extra_joints = doc.accessor(attrs[joints_name])
                            if len(extra_joints) != len(positions):
                                raise ValueError(f"{joints_name} 顶点数量 {len(extra_joints)} 与 POSITION {len(positions)} 不一致")
                            parsed_set["joints"] = extra_joints
                        except Exception as exc:
                            primitive_errors.append(
                                f"mesh[{mesh_index}] primitive[{prim_index}] {joints_name} 非法: {exc}"
                            )
                    if "WEIGHTS" in names:
                        try:
                            extra_weight_accessor = doc.doc["accessors"][attrs[weights_name]]
                            if extra_weight_accessor.get("type") != "VEC4":
                                raise ValueError(f"{weights_name} 必须为 VEC4 accessor")
                            extra_weight_component = extra_weight_accessor.get("componentType")
                            if extra_weight_component not in (5126, 5121, 5123) or (
                                extra_weight_component != 5126 and not extra_weight_accessor.get("normalized")
                            ):
                                raise ValueError(f"{weights_name} 必须为 FLOAT 或 normalized 无符号整数 accessor")
                            extra_weights = doc.accessor(attrs[weights_name])
                            if len(extra_weights) != len(positions):
                                raise ValueError(f"{weights_name} 顶点数量 {len(extra_weights)} 与 POSITION {len(positions)} 不一致")
                            parsed_set["weights"] = extra_weights
                            for vertex_index, row in enumerate(extra_weights):
                                if not isinstance(row, tuple) or len(row) != 4:
                                    invalid_weight_rows += 1
                                    if extra_weight_error_details_logged < 8:
                                        extra_weight_error_details_logged += 1
                                        primitive_errors.append(
                                            f"mesh[{mesh_index}] primitive[{prim_index}] vertex {vertex_index} {weights_name} 必须含 4 个分量"
                                        )
                                    continue
                                values = [float(value) for value in row]
                                bad_components = [
                                    value for value in values
                                    if not math.isfinite(value) or value < -1e-6 or value > 1.0 + 1e-6
                                ]
                                if bad_components:
                                    invalid_weight_components += len(bad_components)
                                    invalid_weight_rows += 1
                                    if extra_weight_error_details_logged < 8:
                                        extra_weight_error_details_logged += 1
                                        primitive_errors.append(
                                            f"mesh[{mesh_index}] primitive[{prim_index}] vertex {vertex_index} "
                                            f"{weights_name} 分量必须有限且位于 0..1: {values}"
                                        )
                        except Exception as exc:
                            primitive_errors.append(
                                f"mesh[{mesh_index}] primitive[{prim_index}] {weights_name} 非法: {exc}"
                            )
                    extra_sets.append(parsed_set)
                skin_record["extra_sets"] = extra_sets

                base_weights = skin_record.get("weights")
                base_joints = skin_record.get("joints")
                weight_streams: list[tuple[str, list[Any]]] = []
                joint_streams: list[tuple[str, list[Any]]] = []
                streams_complete = isinstance(base_weights, list) and len(base_weights) == len(positions)
                if streams_complete:
                    weight_streams.append(("WEIGHTS_0", base_weights))
                    if isinstance(base_joints, list) and len(base_joints) == len(positions):
                        joint_streams.append(("JOINTS_0", base_joints))
                for extra in extra_sets:
                    extra_weights = extra.get("weights")
                    if not isinstance(extra_weights, list) or len(extra_weights) != len(positions):
                        streams_complete = False
                        continue
                    weight_streams.append((str(extra.get("weights_name")), extra_weights))
                    extra_joints = extra.get("joints")
                    if isinstance(extra_joints, list) and len(extra_joints) == len(positions):
                        joint_streams.append((str(extra.get("joints_name")), extra_joints))
                if streams_complete and weight_streams:
                    joints_complete = len(joint_streams) == len(weight_streams)
                    weights_names = "/".join(name for name, _stream in weight_streams)
                    for vertex_index in range(len(positions)):
                        total_weight = 0.0
                        influence_count = 0
                        vertex_invalid_component = False
                        for _stream_name, stream in weight_streams:
                            row = stream[vertex_index]
                            if not isinstance(row, tuple) or len(row) != 4:
                                vertex_invalid_component = True
                                continue
                            for raw_value in row:
                                value = float(raw_value)
                                if not math.isfinite(value) or value < -1e-6 or value > 1.0 + 1e-6:
                                    vertex_invalid_component = True
                                if math.isfinite(value):
                                    total_weight += value
                                    if value > 1e-6:
                                        influence_count += 1
                        max_influences = max(max_influences, influence_count)
                        if math.isfinite(total_weight):
                            max_weight_error = max(max_weight_error, abs(total_weight - 1.0))
                        if total_weight <= 1e-6:
                            unweighted += 1
                        if not vertex_invalid_component and math.isfinite(total_weight) and abs(total_weight - 1.0) > 1e-4:
                            invalid_weight_rows += 1
                            if cross_weight_error_details_logged < 8:
                                cross_weight_error_details_logged += 1
                                primitive_errors.append(
                                    f"mesh[{mesh_index}] primitive[{prim_index}] vertex {vertex_index} "
                                    f"跨组权重和 {total_weight!r} 未归一化（容差 1e-4；属性 {weights_names}）"
                                )
                        if joints_complete:
                            seen_joint_slots: dict[int, str] = {}
                            duplicate_reported = False
                            for (_weights_name, weight_stream), (joints_name, joint_stream) in zip(
                                weight_streams, joint_streams
                            ):
                                weights_row = weight_stream[vertex_index]
                                joints_row = joint_stream[vertex_index]
                                if not isinstance(weights_row, tuple) or len(weights_row) != 4:
                                    continue
                                if not isinstance(joints_row, tuple) or len(joints_row) != 4:
                                    continue
                                for component_index, raw_joint in enumerate(joints_row):
                                    raw_weight = weights_row[component_index]
                                    try:
                                        weight_value = float(raw_weight)
                                    except (TypeError, ValueError):
                                        continue
                                    if not math.isfinite(weight_value) or weight_value <= 1e-6 or not _is_int(raw_joint):
                                        continue
                                    joint_value = int(raw_joint)
                                    slot = f"{joints_name}[{component_index}]"
                                    if joint_value in seen_joint_slots:
                                        duplicate_joint_references += 1
                                        if not duplicate_reported and duplicate_joint_details_logged < 8:
                                            duplicate_joint_details_logged += 1
                                            duplicate_reported = True
                                            primitive_errors.append(
                                                f"duplicate_nonzero_joint_reference: mesh[{mesh_index}] primitive[{prim_index}] vertex {vertex_index} "
                                                f"非零权重重复引用局部关节 {joint_value}: {seen_joint_slots[joint_value]} 与 {slot}"
                                            )
                                    else:
                                        seen_joint_slots[joint_value] = slot

    # Skin validity is a node/mesh/primitive binding property.  A JOINTS_0
    # index is local to the skin attached to the node that instantiates the
    # mesh; merging all skins into one global joint list both mis-validates
    # cross-skin references and treats detached weight streams as a valid rig.
    nodes = doc.doc.get("nodes", [])
    skins = doc.doc.get("skins", [])
    mesh_nodes: dict[int, list[int]] = {}
    for node_index, node in enumerate(nodes):
        if "skin" in node and "mesh" not in node:
            primitive_errors.append(f"nodes[{node_index}] 声明 skin 但未引用 mesh，蒙皮绑定脱链")
        if "mesh" in node:
            mesh_nodes.setdefault(int(node["mesh"]), []).append(node_index)
    referenced_skins: set[int] = set()
    skin_binding_errors: list[str] = list(_skin_binding_errors(doc))
    invalid_weight_joint_refs = 0
    valid_bound_primitives = 0
    joints: list[str] = []
    for mesh_index, primitives in ((i, m.get("primitives", [])) for i, m in enumerate(doc.doc.get("meshes", []))):
        users = mesh_nodes.get(mesh_index, [])
        if not users:
            users = []
        skinned_users = [n for n in users if "skin" in nodes[n]]
        unskinned_users = [n for n in users if "skin" not in nodes[n]]
        for prim_index, _prim in enumerate(primitives):
            record = primitive_skin.get((mesh_index, prim_index), {})
            attrs = record.get("attributes") if isinstance(record.get("attributes"), dict) else {}
            has_weight_attrs = any(str(name).startswith(("JOINTS_", "WEIGHTS_")) for name in attrs)
            if has_weight_attrs and not skinned_users:
                user = unskinned_users[0] if unskinned_users else -1
                location = f"nodes[{user}]" if user >= 0 else "无节点引用"
                skin_binding_errors.append(
                    f"skin_detached: {location} mesh[{mesh_index}] primitive[{prim_index}] 含 JOINTS_0/WEIGHTS_0 但节点未绑定 skin"
                )
            if has_weight_attrs and skinned_users and unskinned_users:
                skin_binding_errors.append(
                    f"nodes[{unskinned_users[0]}] mesh[{mesh_index}] primitive[{prim_index}] 同时被绑定与未绑定节点复用，混合蒙皮语义不支持"
                )
            if skinned_users and not ("JOINTS_0" in attrs and "WEIGHTS_0" in attrs):
                node_index = skinned_users[0]
                skin_index = int(nodes[node_index]["skin"])
                missing = [name for name in ("JOINTS_0", "WEIGHTS_0") if name not in attrs]
                skin_binding_errors.append(
                    f"weights_absent: nodes[{node_index}] -> skins[{skin_index}] mesh[{mesh_index}] primitive[{prim_index}] 缺少 {'/'.join(missing)}"
                )
            for node_index in skinned_users:
                skin_index = int(nodes[node_index]["skin"])
                referenced_skins.add(skin_index)
                skin = skins[skin_index]
                local_joint_nodes = list(skin.get("joints") or [])
                local_joint_count = len(local_joint_nodes)
                if local_joint_count <= 0:
                    skin_binding_errors.append(f"nodes[{node_index}] -> skins[{skin_index}] 没有 joints")
                for joint_node in local_joint_nodes:
                    joint_name = _safe_name(nodes[int(joint_node)].get("name"), f"joint_{int(joint_node)}")
                    if joint_name not in joints:
                        joints.append(joint_name)
                row_weights = record.get("weights")
                row_joints = record.get("joints")
                primitive_ok = isinstance(row_weights, list) and isinstance(row_joints, list)
                if primitive_ok:
                    for vertex_index, (weights_row, joints_row) in enumerate(zip(row_weights, row_joints)):
                        if not isinstance(joints_row, tuple) or len(joints_row) != 4:
                            skin_binding_errors.append(
                                f"nodes[{node_index}] -> skins[{skin_index}] mesh[{mesh_index}] primitive[{prim_index}] vertex {vertex_index} JOINTS_0 必须含 4 个关节索引"
                            )
                            primitive_ok = False
                            continue
                        if not isinstance(weights_row, tuple) or len(weights_row) != 4:
                            primitive_ok = False
                            continue
                        row_values = [float(value) for value in weights_row]
                        if any(not math.isfinite(value) or value < -1e-6 or value > 1.0 + 1e-6 for value in row_values):
                            primitive_ok = False
                            if node_weight_error_details_logged < 8:
                                node_weight_error_details_logged += 1
                                skin_binding_errors.append(
                                    f"nodes[{node_index}] -> skins[{skin_index}] mesh[{mesh_index}] primitive[{prim_index}] vertex {vertex_index} "
                                    f"WEIGHTS_0 分量必须有限且位于 0..1: {row_values}"
                                )
                        for component_index, raw_index in enumerate(joints_row):
                            weight_value = float(weights_row[component_index]) if component_index < len(weights_row) else 0.0
                            if not _is_int(raw_index) or raw_index < 0 or raw_index >= local_joint_count:
                                invalid_weight_joint_refs += 1
                                primitive_ok = False
                                if invalid_weight_joint_refs <= 8:
                                    skin_binding_errors.append(
                                        f"nodes[{node_index}] -> skins[{skin_index}] mesh[{mesh_index}] primitive[{prim_index}] vertex {vertex_index} "
                                        f"JOINTS_0[{component_index}]={raw_index!r} 超出局部关节范围 0..{max(0, local_joint_count - 1)}（权重 {weight_value:g}）"
                                    )
                extra_sets = record.get("extra_sets") if isinstance(record.get("extra_sets"), list) else []
                if extra_sets:
                    # Scheme A deliberately rejects every n >= 1 influence
                    # stream, but still binds the diagnostics to the node's
                    # actual skin so invalid indices and weight issues are
                    # counted accurately before the file is refused.
                    primitive_ok = False
                    for extra in extra_sets:
                        if not isinstance(extra, dict):
                            continue
                        extra_joints = extra.get("joints")
                        extra_weights = extra.get("weights")
                        if not isinstance(extra_joints, list) or not isinstance(extra_weights, list):
                            continue
                        joints_name = str(extra.get("joints_name") or f"JOINTS_{extra.get('index')}")
                        weights_name = str(extra.get("weights_name") or f"WEIGHTS_{extra.get('index')}")
                        for vertex_index, (weights_row, joints_row) in enumerate(zip(extra_weights, extra_joints)):
                            if not isinstance(joints_row, tuple) or len(joints_row) != 4:
                                skin_binding_errors.append(
                                    f"nodes[{node_index}] -> skins[{skin_index}] mesh[{mesh_index}] primitive[{prim_index}] vertex {vertex_index} {joints_name} 必须含 4 个关节索引"
                                )
                                continue
                            if not isinstance(weights_row, tuple) or len(weights_row) != 4:
                                continue
                            row_values = [float(value) for value in weights_row]
                            if any(not math.isfinite(value) or value < -1e-6 or value > 1.0 + 1e-6 for value in row_values):
                                if node_weight_error_details_logged < 8:
                                    node_weight_error_details_logged += 1
                                    skin_binding_errors.append(
                                        f"nodes[{node_index}] -> skins[{skin_index}] mesh[{mesh_index}] primitive[{prim_index}] vertex {vertex_index} "
                                        f"{weights_name} 分量必须有限且位于 0..1: {row_values}"
                                    )
                            for component_index, raw_index in enumerate(joints_row):
                                weight_value = float(weights_row[component_index]) if component_index < len(weights_row) else 0.0
                                if not _is_int(raw_index) or raw_index < 0 or raw_index >= local_joint_count:
                                    invalid_weight_joint_refs += 1
                                    if invalid_weight_joint_refs <= 8:
                                        skin_binding_errors.append(
                                            f"nodes[{node_index}] -> skins[{skin_index}] mesh[{mesh_index}] primitive[{prim_index}] vertex {vertex_index} "
                                            f"{joints_name}[{component_index}]={raw_index!r} 超出局部关节范围 0..{max(0, local_joint_count - 1)}（权重 {weight_value:g}）"
                                        )
                if primitive_ok:
                    valid_bound_primitives += 1
    for skin_index, skin in enumerate(skins):
        if skin_index not in referenced_skins:
            skin_binding_errors.append(f"skins[{skin_index}] 未被任何含网格节点引用（skin_detached）")
    # Multiple independent skins are valid for composed assets (mount + riders):
    # each mesh node was validated above against only the skin it names.
    has_skin = valid_bound_primitives > 0 and not skin_binding_errors and not primitive_errors
    joint_count = len(joints) if has_skin or skins else 0
    primitive_errors.extend(skin_binding_errors)
    if weight_rows and max_influences > 4:
        report["warnings"].append(f"单顶点最大有效骨骼影响数为 {max_influences}，超过 4")

    animations = []
    for animation_index, anim in enumerate(doc.doc.get("animations", [])):
        duration = 0.0
        channels = anim.get("channels", [])
        for sampler_index, sampler in enumerate(anim.get("samplers", [])):
            inp = sampler.get("input")
            if not _is_int(inp):
                animation_errors.append(f"animations[{animation_index}].samplers[{sampler_index}].input 索引非法")
                continue
            if _is_int(sampler.get("output")) is False:
                animation_errors.append(f"animations[{animation_index}].samplers[{sampler_index}].output 索引非法")
            try:
                _mn, mx = doc.accessor_minmax(inp)
                if mx:
                    duration = max(duration, _require_finite(mx[0], "animation duration"))
            except Exception as exc:
                animation_errors.append(f"animations[{animation_index}].samplers[{sampler_index}].input 非法: {exc}")
        animations.append({"name": _safe_name(anim.get("name"), f"animation_{animation_index}"), "channels": len(channels), "duration_seconds": round(duration, 6)})

    mins: list[float] | None = None
    maxs: list[float] | None = None
    for mesh_index, world_matrix in _scene_mesh_instances(doc):
        for (position_mesh_index, _prim_index), positions in primitive_positions.items():
            if position_mesh_index != mesh_index:
                continue
            for position in positions:
                point = _transform_point(world_matrix, position)
                if mins is None or maxs is None:
                    mins = [point[0], point[1], point[2]]
                    maxs = [point[0], point[1], point[2]]
                else:
                    if point[0] < mins[0]:
                        mins[0] = point[0]
                    if point[1] < mins[1]:
                        mins[1] = point[1]
                    if point[2] < mins[2]:
                        mins[2] = point[2]
                    if point[0] > maxs[0]:
                        maxs[0] = point[0]
                    if point[1] > maxs[1]:
                        maxs[1] = point[1]
                    if point[2] > maxs[2]:
                        maxs[2] = point[2]
    if mins is None or maxs is None:
        mins = [0.0, 0.0, 0.0]
        maxs = [0.0, 0.0, 0.0]
    size = [maxs[i] - mins[i] for i in range(3)]
    center = [(maxs[i] + mins[i]) * 0.5 for i in range(3)]
    try:
        images = _image_info(doc)
    except Exception as exc:
        images = []
        resource_errors.append(f"内嵌图片资源非法: {exc}")
    textures = doc.doc.get("textures", [])
    report["summary"] = {
        "scene_count": len(doc.doc.get("scenes", [])),
        "node_count": len(doc.doc.get("nodes", [])),
        "mesh_count": len(doc.doc.get("meshes", [])),
        "primitive_count": total_prims,
        "vertex_count": total_verts,
        "triangle_count": total_tris,
        "material_count": len(materials),
        "texture_count": len(textures),
        "image_count": len(images),
        "animation_count": len(animations),
        "skin_count": len(doc.doc.get("skins", [])),
        "textured_primitive_count": textured_primitives,
        "untextured_primitive_count": untextured_primitives,
        "default_material_primitive_count": default_material_primitives,
    }
    report["bounds"] = {"min": mins, "max": maxs, "size": size, "center": center, "height": size[1], "ground_y": mins[1]}
    report["materials"] = {
        "materials": [_safe_name(m.get("name"), f"material_{i}") for i, m in enumerate(materials)],
        "used_material_indices": sorted(material_indices),
        "textures": len(textures),
        "images": images,
        "default_material_used": len(materials) == 0 or default_material_primitives > 0,
        "untextured_primitives": untextured_primitives,
        "textured_primitives": textured_primitives,
    }
    uv_ok = not uv_errors
    report["uv"] = {
        "ok": uv_ok,
        "required_sets": sorted(required_uv_sets),
        "present_sets": sorted(present_uv_sets),
        "textured_primitives": textured_primitives,
        "untextured_primitives": untextured_primitives,
        "default_material_primitives": default_material_primitives,
        "bindings": uv_bindings,
        "errors": uv_errors,
        "policy": "constant_or_default_material_requires_no_uv",
    }
    report["topology"] = topo
    report["normals"] = {"normal_records": normal_count, "zero_normals": normal_zero, "non_finite_normals": normal_nonfinite}
    rest_metadata = _rest_metadata_from_document(doc)
    binding_mode = (
        "single_skin" if len(referenced_skins) == 1
        else ("multi_skin" if len(referenced_skins) > 1 else "none")
    )
    terminal_multi_skin_assembly = bool(
        binding_mode == "multi_skin"
        and str(rest_metadata.get("status") or "") == "missing"
        and _multi_skin_has_uncovered_joint_nodes(doc.doc, referenced_skins)
    )
    report["rig"] = {
        "has_skin": has_skin,
        "joint_count": joint_count,
        "joint_names": joints,
        "weighted_vertex_count": len(weight_rows),
        "unweighted_vertices": unweighted,
        "max_influences": max_influences,
        "max_weight_error": max_weight_error,
        "invalid_joint_references": invalid_weight_joint_refs,
        "invalid_weight_components": invalid_weight_components,
        "invalid_weight_rows": invalid_weight_rows,
        "duplicate_joint_references": duplicate_joint_references,
        "influence_set_count": max_influence_sets_per_primitive,
        "unsupported_influence_set_count": unsupported_influence_set_count,
        "skinned_primitive_count": valid_bound_primitives,
        "binding_mode": binding_mode,
        "terminal_multi_skin_assembly": terminal_multi_skin_assembly,
        "rule_version": "skin-binding-v3",
        "rest_metadata": rest_metadata,
    }
    report["animations"] = {"count": len(animations), "items": animations, "names": [a["name"] for a in animations]}

    # Check list is the real source for the model inspection page.
    mesh_ok = not primitive_errors and total_tris > 0 and topo["invalid_indices"] == 0
    mesh_status = "pass" if mesh_ok else "fail"
    if mesh_ok and (topo["boundary_edges"] or topo["non_manifold_edges"] or topo["degenerate_triangles"] or topo["loose_vertices"]):
        mesh_status = "warn"
    report["checks"].append({
        "id": "mesh_integrity",
        "label": "网格完整性",
        "status": mesh_status,
        "detail": (
            f"{total_tris} 三角面；边界边 {topo['boundary_edges']}，非流形边 {topo['non_manifold_edges']}，"
            f"退化面 {topo['degenerate_triangles']}，松散顶点 {topo['loose_vertices']}"
        ),
    })
    normals_ok = normal_count == total_verts and normal_zero == 0 and normal_nonfinite == 0
    mat_ok = invalid_material_references == 0 and all(0 <= index < len(materials) for index in material_indices)
    norm_status = "pass" if normals_ok and mat_ok else ("fail" if not mat_ok or normal_nonfinite > 0 else "warn")
    report["checks"].append({
        "id": "normals_materials",
        "label": "法线与材质",
        "status": norm_status,
        "detail": f"法线 {normal_count} 条，零法线 {normal_zero}；材质 {len(materials)}，贴图 {len(images)}",
    })
    report["checks"].append({
        "id": "uv",
        "label": "UV / 纹理坐标",
        "status": "pass" if uv_ok else "fail",
        "detail": (
            f"贴图图元 {textured_primitives}；所需 UV 集 {sorted(required_uv_sets) or '无'}；"
            f"默认/常量材质图元 {untextured_primitives}"
            if uv_ok else "；".join(uv_errors[:6])
        ),
    })
    ground_ok = -0.03 <= mins[1] <= 0.12
    bounds_ok = size[1] > 0 and size[0] > 0 and size[2] > 0 and all(math.isfinite(v) for v in mins + maxs)
    report["checks"].append({
        "id": "bounds_orientation",
        "label": "尺寸与朝向 / 贴地",
        "status": "pass" if bounds_ok and ground_ok else ("fail" if not bounds_ok else "warn"),
        "detail": f"高 {size[1]:.4f} m，宽 {size[0]:.4f} m，深 {size[2]:.4f} m；最低点 Y={mins[1]:.4f} m（glTF Y-up）",
    })
    skin_present = bool(skins) or any(
        isinstance(record.get("attributes"), dict)
        and any(str(name).startswith(("JOINTS_", "WEIGHTS_")) for name in record["attributes"])
        for record in primitive_skin.values()
    )
    if not has_skin and not skin_present:
        rig_check = {"id": "rig", "label": "骨骼与蒙皮", "status": "skipped", "detail": "源文件没有蒙皮；静态资产可跳过绑骨，人形等待模板绑定"}
    else:
        rig_ok = (
            has_skin and joint_count > 0 and valid_bound_primitives > 0 and unweighted == 0
            and invalid_weight_components == 0 and invalid_weight_rows == 0
            and max_weight_error <= 1e-4 and invalid_weight_joint_refs == 0
            and duplicate_joint_references == 0 and unsupported_influence_set_count == 0
            and not skin_binding_errors and len(referenced_skins) >= 1
        )
        rig_check = {
            "id": "rig",
            "label": "骨骼与蒙皮",
            "status": "pass" if rig_ok else "fail",
            "detail": (
                f"{joint_count} 骨；已绑定图元 {valid_bound_primitives}；未绑定顶点 {unweighted}；"
                f"非法权重分量 {invalid_weight_components}；最大权重和误差 {max_weight_error:.6g}；最大影响 {max_influences}"
                + (f"；绑定错误: {'；'.join(skin_binding_errors[:3])}" if skin_binding_errors else "")
                + (
                    f"；不支持的蒙皮影响集 {unsupported_influence_set_count} 组（仅支持 JOINTS_0/WEIGHTS_0）"
                    if unsupported_influence_set_count else ""
                )
            ),
        }
    report["checks"].append(rig_check)
    if not skin_present and rest_metadata.get("status") == "not_applicable":
        rest_check = {
            "id": "rest_skeleton_metadata",
            "label": "静止骨架记录",
            "status": "skipped",
            "detail": "无骨架/蒙皮，静态资产跳过 rest record",
        }
    elif rest_metadata.get("status") in {"valid_v2", "mixed_v2_legacy_v1"}:
        rest_check = {
            "id": "rest_skeleton_metadata",
            "label": "静止骨架记录",
            "status": "pass",
            "detail": (
                f"was_bone_rest v2 有效；记录 {len(rest_metadata.get('records') or [])} 份；"
                f"signature={rest_metadata.get('record', {}).get('signature') if isinstance(rest_metadata.get('record'), dict) else 'multiple'}"
            ),
        }
    elif rest_metadata.get("status") in {"legacy_v1", "missing"}:
        rest_check = {
            "id": "rest_skeleton_metadata",
            "label": "静止骨架记录",
            "status": "warn",
            "detail": "未发现可验证的 was_bone_rest v2；仅允许显式未验证回退，不得作为新缓存权威结果",
        }
    else:
        rest_check = {
            "id": "rest_skeleton_metadata",
            "label": "静止骨架记录",
            "status": "fail",
            "detail": "；".join(rest_metadata.get("errors") or ["was_bone_rest 无效"])[:1200],
        }
    report["checks"].append(rest_check)
    if not animations:
        anim_check = {"id": "animations", "label": "动作片段", "status": "skipped", "detail": "尚未写入动作片段"}
    else:
        anim_check = {
            "id": "animations",
            "label": "动作片段",
            "status": "pass" if not animation_errors and all(a["channels"] > 0 for a in animations) else "fail",
            "detail": ", ".join(a["name"] for a in animations),
        }
    report["checks"].append(anim_check)
    if resource_errors:
        report["checks"].append({
            "id": "resources_integrity",
            "label": "资源数据完整性",
            "status": "fail",
            "detail": "；".join(resource_errors),
        })

    if topo["boundary_edges"]:
        report["warnings"].append(f"网格存在 {topo['boundary_edges']} 条边界边（可能是开口/破洞，或独立开口部件）")
    if topo["non_manifold_edges"]:
        report["warnings"].append(f"网格存在 {topo['non_manifold_edges']} 条非流形边")
    if topo["degenerate_triangles"]:
        report["warnings"].append(f"网格存在 {topo['degenerate_triangles']} 个退化三角面")
    if not materials:
        report["warnings"].append("未声明材质：使用 glTF 默认材质（无贴图白模），可进入绑定/修复但不会推断屏幕颜色")
    elif not images:
        report["warnings"].append("未发现内嵌贴图（仅常量材质时可接受）")
    if not skin_present:
        report["warnings"].append("GLB 没有骨架/蒙皮")
    elif not has_skin:
        report["warnings"].append("存在蒙皮数据但节点/图元绑定无效，禁止复用、缓存或发布")
    report["errors"].extend(primitive_errors)
    report["errors"].extend(resource_errors)
    report["errors"].extend(animation_errors)
    report["errors"].extend(uv_errors)
    report["errors"].extend(str(item) for item in (rest_metadata.get("errors") or []))
    report["ok"] = all(c["status"] != "fail" for c in report["checks"])
    return report


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m warfire_asset_studio.glb_inspect <file.glb>")
    print(json.dumps(inspect_glb(sys.argv[1]), ensure_ascii=False, indent=2))
