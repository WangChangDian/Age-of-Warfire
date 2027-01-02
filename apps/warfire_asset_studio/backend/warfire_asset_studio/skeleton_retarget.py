"""Static-pose semantic skeleton mapping and preview retargeting for WAS.

This module is pure Python (no Blender, no numpy).  It has three jobs:

1. `analyze_skeleton_mapping` reads a skinned GLB, computes every joint's
   rest world transform, separates *name clues* from *rest-pose verification*
   and resolves the 18 core semantic roles of the standard humanoid template.
   Missing / duplicate / mirrored / merged / abnormal rigs produce explicit
   per-role blockers instead of a silently guessed mapping.
2. `bake_retarget_preview` appends retargeted standard action clips to a
   copy of the source GLB (original clips, meshes, skin, textures and the
   original binary buffer prefix stay byte-identical).  Rotations are
   transferred with rest-pose axis conjugation (world-space delta retargeting),
   never by copying target quaternions onto differently oriented bones.
3. `verify_original_preserved` re-reads source and preview GLBs and proves
   the original clips / images / meshes / accessors were not modified.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import struct
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .glb_inspect import (
    _matrix_columns,
    _matrix_origin,
    _node_world_matrices,
    read_glb,
    sha256_file,
)

RETARGET_RULE_VERSION = "was-skeleton-retarget-v1"
RETARGET_CORRECTION_VERSION = "rest-delta-conjugation-v1"
RETARGET_PREVIEW_OPERATION = "retarget_preview"
RETARGET_PREVIEW_ACTIONS = ("idle", "walk")
TARGET_HEIGHT_M = 1.8
TARGET_HUMANOID_TEMPLATE = "standard_humanoid_18"
CORRECTION_NODE_NAME = "WAS_RetargetCorrection"
SOURCE_FRAME_CONVENTION = "gltf_y_up_character_faces_plus_z_left_is_plus_x"

# ---------------------------------------------------------------------------
# Small pure-python linear algebra helpers (column-vector convention).
# ---------------------------------------------------------------------------


def _mat_identity(n: int = 3) -> list[list[float]]:
    return [[1.0 if row == col else 0.0 for col in range(n)] for row in range(n)]


def _mat_mul(left: list[list[float]], right: list[list[float]]) -> list[list[float]]:
    inner = len(right)
    cols = len(right[0])
    return [
        [sum(left[row][k] * right[k][col] for k in range(inner)) for col in range(cols)]
        for row in range(len(left))
    ]


def _mat_transpose(matrix: list[list[float]]) -> list[list[float]]:
    return [[matrix[col][row] for col in range(len(matrix))] for row in range(len(matrix[0]))]


def _mat_vec(matrix: list[list[float]], vector: Sequence[float]) -> list[float]:
    return [sum(matrix[row][k] * float(vector[k]) for k in range(len(vector))) for row in range(len(matrix))]


def _vec_sub(a: Sequence[float], b: Sequence[float]) -> list[float]:
    return [float(a[i]) - float(b[i]) for i in range(3)]


def _vec_add(a: Sequence[float], b: Sequence[float]) -> list[float]:
    return [float(a[i]) + float(b[i]) for i in range(3)]


def _vec_scale(a: Sequence[float], scalar: float) -> list[float]:
    return [float(value) * scalar for value in a]


def _vec_dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(float(x) * float(y) for x, y in zip(a, b))


def _vec_cross(a: Sequence[float], b: Sequence[float]) -> list[float]:
    return [
        float(a[1]) * float(b[2]) - float(a[2]) * float(b[1]),
        float(a[2]) * float(b[0]) - float(a[0]) * float(b[2]),
        float(a[0]) * float(b[1]) - float(a[1]) * float(b[0]),
    ]


def _vec_norm(a: Sequence[float]) -> float:
    return math.sqrt(sum(float(x) * float(x) for x in a))


def _vec_unit(a: Sequence[float]) -> list[float]:
    length = _vec_norm(a)
    if length <= 1e-12:
        return [0.0, 0.0, 0.0]
    return [float(x) / length for x in a]


def _round_list(values: Sequence[float], digits: int = 6) -> list[float]:
    return [round(float(value), digits) for value in values]


def _round_matrix(matrix: list[list[float]], digits: int = 6) -> list[list[float]]:
    return [[round(float(value), digits) for value in row] for row in matrix]


def _quat_normalize(q: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(float(v) * float(v) for v in q))
    if not math.isfinite(norm) or norm <= 1e-12:
        return [0.0, 0.0, 0.0, 1.0]
    return [float(v) / norm for v in q]


def _quat_mul(a: Sequence[float], b: Sequence[float]) -> list[float]:
    ax, ay, az, aw = (float(v) for v in a)
    bx, by, bz, bw = (float(v) for v in b)
    return _quat_normalize([
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    ])


def _quat_from_matrix(matrix: list[list[float]]) -> list[float]:
    m00, m01, m02 = matrix[0]
    m10, m11, m12 = matrix[1]
    m20, m21, m22 = matrix[2]
    trace = m00 + m11 + m22
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        w = 0.25 * s
        x = (m21 - m12) / s
        y = (m02 - m20) / s
        z = (m10 - m01) / s
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(max(0.0, 1.0 + m00 - m11 - m22)) * 2.0
        w = (m21 - m12) / s if s > 1e-12 else 0.0
        x = 0.25 * s
        y = (m01 + m10) / s if s > 1e-12 else 0.0
        z = (m02 + m20) / s if s > 1e-12 else 0.0
    elif m11 > m22:
        s = math.sqrt(max(0.0, 1.0 + m11 - m00 - m22)) * 2.0
        w = (m02 - m20) / s if s > 1e-12 else 0.0
        x = (m01 + m10) / s if s > 1e-12 else 0.0
        y = 0.25 * s
        z = (m12 + m21) / s if s > 1e-12 else 0.0
    else:
        s = math.sqrt(max(0.0, 1.0 + m22 - m00 - m11)) * 2.0
        w = (m10 - m01) / s if s > 1e-12 else 0.0
        x = (m02 + m20) / s if s > 1e-12 else 0.0
        y = (m12 + m21) / s if s > 1e-12 else 0.0
        z = 0.25 * s
    return _quat_normalize([x, y, z, w])


def _quat_to_matrix(q: Sequence[float]) -> list[list[float]]:
    x, y, z, w = _quat_normalize(q)
    return [
        [1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w)],
        [2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w)],
        [2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y)],
    ]


def _quat_angle_deg(a: Sequence[float], b: Sequence[float]) -> float:
    qa = _quat_normalize(a)
    qb = _quat_normalize(b)
    dot = abs(sum(qa[i] * qb[i] for i in range(4)))
    dot = max(-1.0, min(1.0, dot))
    return math.degrees(2.0 * math.acos(dot))


def _quat_slerp(a: Sequence[float], b: Sequence[float], t: float) -> list[float]:
    qa = _quat_normalize(a)
    qb = list(_quat_normalize(b))
    dot = sum(qa[i] * qb[i] for i in range(4))
    if dot < 0.0:
        qb = [-v for v in qb]
        dot = -dot
    if dot > 0.9995:
        return _quat_normalize([qa[i] + (qb[i] - qa[i]) * t for i in range(4)])
    theta0 = math.acos(max(-1.0, min(1.0, dot)))
    theta = theta0 * t
    sin0 = math.sin(theta0)
    s0 = math.sin(theta0 - theta) / sin0
    s1 = math.sin(theta) / sin0
    return _quat_normalize([qa[i] * s0 + qb[i] * s1 for i in range(4)])


def _euler_xyz_quat(degrees: Sequence[float]) -> list[float]:
    """Blender Euler((rx, ry, rz), 'XYZ').to_quaternion() convention (R = Rz Ry Rx)."""
    rx, ry, rz = (math.radians(float(v)) for v in degrees)
    qx = [math.sin(rx / 2.0), 0.0, 0.0, math.cos(rx / 2.0)]
    qy = [0.0, math.sin(ry / 2.0), 0.0, math.cos(ry / 2.0)]
    qz = [0.0, 0.0, math.sin(rz / 2.0), math.cos(rz / 2.0)]
    return _quat_mul(qz, _quat_mul(qy, qx))


def _conjugate_rotation(q_local: Sequence[float], alignment: list[list[float]]) -> list[float]:
    """Express a target-local rotation in the source bone's local frame.

    alignment maps source-local coordinates to target-local coordinates
    (A = R_source^T * R_target).  The returned quaternion satisfies
    R_s = A * R_t * A^T, i.e. the world-space rotation delta of the target
    bone is reproduced on the source bone.
    """
    r_t = _quat_to_matrix(q_local)
    r_s = _mat_mul(_mat_mul(alignment, r_t), _mat_transpose(alignment))
    return _quat_from_matrix(r_s)


def _orientation_quat_from_world(matrix: list[list[float]]) -> list[float]:
    cols: list[list[float]] = []
    for col in range(3):
        vector = [float(matrix[0][col]), float(matrix[1][col]), float(matrix[2][col])]
        cols.append(_vec_unit(vector))
    rot = [[cols[c][r] for c in range(3)] for r in range(3)]
    return _quat_from_matrix(rot)


def _vec_roll_to_mat3(vector: Sequence[float]) -> list[list[float]]:
    """Blender vec_roll_to_mat3(vec, 0): columns are the bone local axes."""
    nor = _vec_unit(vector)
    target = [0.0, 1.0, 0.0]
    axis = _vec_cross(target, nor)
    if _vec_norm(axis) > 1e-6:
        axis = _vec_unit(axis)
        theta = math.acos(max(-1.0, min(1.0, _vec_dot(target, nor))))
        x, y, z = axis
        skew = [[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]]
        skew2 = _mat_mul(skew, skew)
        result = _mat_identity(3)
        for row in range(3):
            for col in range(3):
                result[row][col] += math.sin(theta) * skew[row][col] + (1.0 - math.cos(theta)) * skew2[row][col]
        return result
    if _vec_dot(target, nor) < 0.0:
        return [[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, -1.0]]
    return _mat_identity(3)


_BLENDER_TO_GLTF = [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]]


def canonical_template_rest_frames(templates: Mapping[str, Any], template_id: str) -> dict[str, list[list[float]]]:
    """Rest world rotations for the standard template bones in glTF space.

    Computed from resources/templates.json head/tail definitions with
    Blender's roll=0 bone convention, then converted Blender(Z-up) -> glTF(Y-up).
    These are the semantic frames in which template Euler tracks are authored.
    """
    for rig in templates.get("rig_templates", []):
        if str(rig.get("id")) != template_id:
            continue
        frames: dict[str, list[list[float]]] = {}
        for bone in rig.get("bones", []):
            head = [float(v) for v in bone.get("head", [0.0, 0.0, 0.0])]
            tail = [float(v) for v in bone.get("tail", [0.0, 0.0, 1.0])]
            direction = _vec_unit(_vec_sub(tail, head))
            frames[str(bone["name"])] = _mat_mul(_BLENDER_TO_GLTF, _vec_roll_to_mat3(direction))
        return frames
    raise ValueError(f"未知骨架模板: {template_id}")


# ---------------------------------------------------------------------------
# Semantic role catalog (name clues are only hints; rest pose verifies).
# ---------------------------------------------------------------------------

_CORE_ROLE_SPECS: tuple[dict[str, Any], ...] = (
    {"role": "hips", "parent": None, "side": None,
     "clues": ("hips", "hip", "pelvis", "root"), "label": "根/髋"},
    {"role": "spine", "parent": "hips", "side": None,
     "clues": ("spine", "spine0"), "label": "脊柱"},
    {"role": "neck", "parent": "spine", "side": None,
     "clues": ("neck",), "label": "颈"},
    {"role": "head", "parent": "neck", "side": None,
     "clues": ("head",), "label": "头"},
    {"role": "clavicle.L", "parent": "spine", "side": "L",
     "clues": ("claviclel", "leftclavicle", "leftshoulder", "shoulderl"), "label": "左锁骨"},
    {"role": "upper_arm.L", "parent": "clavicle.L", "side": "L",
     "clues": ("upperarml", "leftupperarm", "leftarm"), "label": "左上臂"},
    {"role": "forearm.L", "parent": "upper_arm.L", "side": "L",
     "clues": ("forearml", "lowerarml", "leftforearm", "leftlowerarm"), "label": "左前臂"},
    {"role": "hand.L", "parent": "forearm.L", "side": "L",
     "clues": ("handl", "lefthand"), "label": "左手"},
    {"role": "clavicle.R", "parent": "spine", "side": "R",
     "clues": ("clavicler", "rightclavicle", "rightshoulder", "shoulderr"), "label": "右锁骨"},
    {"role": "upper_arm.R", "parent": "clavicle.R", "side": "R",
     "clues": ("upperarmr", "rightupperarm", "rightarm"), "label": "右上臂"},
    {"role": "forearm.R", "parent": "upper_arm.R", "side": "R",
     "clues": ("forearmr", "lowerarmr", "rightforearm", "rightlowerarm"), "label": "右前臂"},
    {"role": "hand.R", "parent": "forearm.R", "side": "R",
     "clues": ("handr", "righthand"), "label": "右手"},
    {"role": "thigh.L", "parent": "hips", "side": "L",
     "clues": ("thighl", "upperlegl", "leftupleg", "leftupperleg", "leftthigh"), "label": "左大腿"},
    {"role": "shin.L", "parent": "thigh.L", "side": "L",
     "clues": ("shinl", "calfl", "lowerlegl", "leftleg", "leftshin", "leftcalf", "leftlowerleg"), "label": "左小腿"},
    {"role": "foot.L", "parent": "shin.L", "side": "L",
     "clues": ("footl", "leftfoot"), "label": "左脚"},
    {"role": "thigh.R", "parent": "hips", "side": "R",
     "clues": ("thighr", "upperlegr", "rightupleg", "rightupperleg", "rightthigh"), "label": "右大腿"},
    {"role": "shin.R", "parent": "thigh.R", "side": "R",
     "clues": ("shinr", "calfr", "lowerlegr", "rightleg", "rightshin", "rightcalf", "rightlowerleg"), "label": "右小腿"},
    {"role": "foot.R", "parent": "shin.R", "side": "R",
     "clues": ("footr", "rightfoot"), "label": "右脚"},
)
CORE_ROLES: tuple[str, ...] = tuple(str(spec["role"]) for spec in _CORE_ROLE_SPECS)
_SIDE_PAIRS = (
    ("clavicle.L", "clavicle.R"), ("upper_arm.L", "upper_arm.R"),
    ("forearm.L", "forearm.R"), ("hand.L", "hand.R"),
    ("thigh.L", "thigh.R"), ("shin.L", "shin.R"), ("foot.L", "foot.R"),
)


def _normalize_bone_name(name: str) -> str:
    raw = str(name or "").split("|")[-1].split(":")[-1]
    return "".join(ch for ch in raw.lower() if ch.isalnum())


def _round(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


# ---------------------------------------------------------------------------
# Skeleton rest pose loading.
# ---------------------------------------------------------------------------

def _local_trs(node: Mapping[str, Any]) -> dict[str, list[float]]:
    if "matrix" in node and isinstance(node.get("matrix"), list) and len(node["matrix"]) == 16:
        m = [float(v) for v in node["matrix"]]
        translation = [m[12], m[13], m[14]]
        cols = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]
        scale = [_vec_norm(col) for col in cols]
        rot = [[cols[c][r] / (scale[c] or 1.0) for c in range(3)] for r in range(3)]
        rotation = _quat_from_matrix(rot)
        return {"translation": translation, "rotation": rotation, "scale": scale}
    return {
        "translation": [float(v) for v in (node.get("translation") or [0.0, 0.0, 0.0])],
        "rotation": _quat_normalize(node.get("rotation") or [0.0, 0.0, 0.0, 1.0]),
        "scale": [float(v) for v in (node.get("scale") or [1.0, 1.0, 1.0])],
    }


def _trs_matrix(translation: Sequence[float], rotation: Sequence[float], scale: Sequence[float]) -> list[list[float]]:
    r = _quat_to_matrix(rotation)
    sx, sy, sz = (float(v) for v in scale)
    return [
        [r[0][0] * sx, r[0][1] * sy, r[0][2] * sz, float(translation[0])],
        [r[1][0] * sx, r[1][1] * sy, r[1][2] * sz, float(translation[1])],
        [r[2][0] * sx, r[2][1] * sy, r[2][2] * sz, float(translation[2])],
        [0.0, 0.0, 0.0, 1.0],
    ]


class _Skeleton:
    def __init__(self, doc: dict[str, Any]):
        self.doc = doc
        nodes = doc.get("nodes", [])
        self.nodes = nodes
        self.parents, self.world = _node_world_matrices(doc)
        skins = doc.get("skins", []) or []
        self.skin_count = len(skins)
        joint_nodes: list[int] = []
        seen: set[int] = set()
        for skin in skins:
            for joint in skin.get("joints", []) or []:
                if isinstance(joint, int) and 0 <= joint < len(nodes) and joint not in seen:
                    seen.add(joint)
                    joint_nodes.append(joint)
        self.joint_nodes = joint_nodes
        self.joint_set = set(joint_nodes)
        self.name = [str(nodes[i].get("name") or f"node_{i}") for i in range(len(nodes))]
        self.joint_parent: dict[int, int | None] = {}
        for joint in joint_nodes:
            parent = self.parents.get(joint)
            while parent is not None and parent not in self.joint_set:
                parent = self.parents.get(parent)
            self.joint_parent[joint] = parent
        self.children: dict[int, list[int]] = {joint: [] for joint in joint_nodes}
        for joint, parent in self.joint_parent.items():
            if parent is not None:
                self.children.setdefault(parent, []).append(joint)
        self.position: dict[int, list[float]] = {}
        self.basis: dict[int, list[list[float]]] = {}
        self.raw_scale: dict[int, float] = {}
        for joint in joint_nodes:
            matrix = self.world[joint]
            self.position[joint] = _matrix_origin(matrix)
            try:
                cols = _matrix_columns(matrix)
            except ValueError:
                cols = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
            self.basis[joint] = [[cols[c][r] for c in range(3)] for r in range(3)]
            self.raw_scale[joint] = _vec_norm([matrix[0][c] for c in range(3)])
        self.local = {i: _local_trs(nodes[i]) for i in range(len(nodes))}
        self._ancestors_cache: dict[int, set[int]] = {}

    def ancestors(self, node: int) -> set[int]:
        if node in self._ancestors_cache:
            return self._ancestors_cache[node]
        result: set[int] = set()
        current = node
        guard = 0
        while current is not None and guard < 4096:
            guard += 1
            current = self.parents.get(current)
            if current is None:
                break
            result.add(current)
        self._ancestors_cache[node] = result
        return result

    def is_ancestor(self, ancestor: int, node: int) -> bool:
        return ancestor != node and ancestor in self.ancestors(node)

    def forward_kinematics(self, overrides: Mapping[int, Sequence[float]]) -> dict[int, list[list[float]]]:
        """World matrices with local-rotation overrides (node -> quaternion)."""
        cache: dict[int, list[list[float]]] = {}

        def world(index: int) -> list[list[float]]:
            if index in cache:
                return cache[index]
            local = self.local[index]
            rotation = overrides.get(index, local["rotation"])
            matrix = _trs_matrix(local["translation"], rotation, local["scale"])
            parent = self.parents.get(index)
            result = matrix if parent is None else _mat_mul(world(parent), matrix)
            cache[index] = result
            return result

        for index in range(len(self.nodes)):
            world(index)
        return cache


def _load_skeleton(glb_path: Path) -> tuple[_Skeleton, dict[str, Any], bytes, bytes]:
    raw, doc, blob, _chunks = read_glb(glb_path)
    skeleton = _Skeleton(doc)
    if not skeleton.joint_nodes:
        raise ValueError("GLB 没有 skin/joint，无法分析骨架映射")
    return skeleton, doc, raw, blob


# ---------------------------------------------------------------------------
# Mapping analysis.
# ---------------------------------------------------------------------------

def _bone_lengths(skeleton: _Skeleton, role_nodes: Mapping[str, int]) -> dict[str, float]:
    """Structural bone lengths measured between mapped semantic neighbours."""
    def dist(a: int | None, b: int | None) -> float | None:
        if a is None or b is None:
            return None
        return _vec_norm(_vec_sub(skeleton.position[a], skeleton.position[b]))

    lengths: dict[str, float | None] = {
        "spine": dist(role_nodes.get("spine"), role_nodes.get("neck")),
        "neck": dist(role_nodes.get("neck"), role_nodes.get("head")),
        "upper_arm.L": dist(role_nodes.get("upper_arm.L"), role_nodes.get("forearm.L")),
        "forearm.L": dist(role_nodes.get("forearm.L"), role_nodes.get("hand.L")),
        "upper_arm.R": dist(role_nodes.get("upper_arm.R"), role_nodes.get("forearm.R")),
        "forearm.R": dist(role_nodes.get("forearm.R"), role_nodes.get("hand.R")),
        "thigh.L": dist(role_nodes.get("thigh.L"), role_nodes.get("shin.L")),
        "shin.L": dist(role_nodes.get("shin.L"), role_nodes.get("foot.L")),
        "thigh.R": dist(role_nodes.get("thigh.R"), role_nodes.get("shin.R")),
        "shin.R": dist(role_nodes.get("shin.R"), role_nodes.get("foot.R")),
    }
    for side in ("L", "R"):
        foot = role_nodes.get(f"foot.{side}")
        children = skeleton.children.get(foot, []) if foot is not None else []
        if children:
            lengths[f"foot.{side}"] = dist(foot, children[0])
    return {key: float(value) for key, value in lengths.items() if value is not None}


def _unmapped_classification(name: str) -> str:
    norm = _normalize_bone_name(name)
    for token in ("thumb", "index", "middle", "ring", "pinky", "finger"):
        if token in norm:
            return "finger"
    if "toe" in norm:
        return "toe"
    if "spine" in norm or "twist" in norm or "roll" in norm:
        return "spine_or_twist_auxiliary"
    if "eye" in norm or "jaw" in norm or "teeth" in norm or "tongue" in norm:
        return "face_auxiliary"
    return "extra"


def analyze_skeleton_mapping(
    glb_path: str | Path,
    templates: Mapping[str, Any],
    *,
    template_id: str = TARGET_HUMANOID_TEMPLATE,
) -> dict[str, Any]:
    """Build the versioned static-pose semantic mapping report for one GLB."""
    path = Path(glb_path)
    skeleton, doc, _raw, _blob = _load_skeleton(path)
    target_frames = canonical_template_rest_frames(templates, template_id)
    joints = skeleton.joint_nodes
    names = [skeleton.name[j] for j in joints]
    name_counts: dict[str, int] = {}
    for name in names:
        name_counts[name] = name_counts.get(name, 0) + 1
    duplicate_names = sorted(name for name, count in name_counts.items() if count > 1)
    normalized = {joint: _normalize_bone_name(skeleton.name[joint]) for joint in joints}
    height_min_y = min(skeleton.position[j][1] for j in joints)
    height_max_y = max(skeleton.position[j][1] for j in joints)
    height = max(height_max_y - height_min_y, 1e-9)

    candidates_by_role: dict[str, list[int]] = {}
    for spec in _CORE_ROLE_SPECS:
        clues = set(spec["clues"])
        candidates = [joint for joint in joints if normalized[joint] in clues]
        candidates_by_role[spec["role"]] = candidates

    roles: dict[str, dict[str, Any]] = {}
    resolved: dict[str, int | None] = {}
    reasons_by_role: dict[str, list[dict[str, str]]] = {}

    def add_reason(role: str, code: str, message: str) -> None:
        bucket = reasons_by_role.setdefault(role, [])
        if not any(item["code"] == code and item["message"] == message for item in bucket):
            bucket.append({"code": code, "message": message})

    for spec in _CORE_ROLE_SPECS:
        role = str(spec["role"])
        candidates = candidates_by_role[role]
        status = "mapped"
        chosen: int | None = None
        if not candidates:
            status = "missing"
            add_reason(role, "missing_role", f"缺少核心角色 {role}（{spec['label']}）：没有骨名线索匹配 {', '.join(spec['clues'])}")
        elif len(candidates) > 1:
            status = "ambiguous"
            names_text = ", ".join(sorted({skeleton.name[c] for c in candidates}))
            add_reason(role, "ambiguous_role", f"核心角色 {role} 存在多个候选骨骼（{names_text}），拒绝静默选第一个")
        else:
            chosen = candidates[0]
        resolved[role] = chosen
        if chosen is not None and spec["parent"]:
            parent_node = resolved.get(str(spec["parent"]))
            if parent_node is None:
                if status == "mapped":
                    status = "parent_unmapped"
                    add_reason(role, "parent_role_unmapped", f"核心角色 {role} 的父角色 {spec['parent']} 未能映射")
            elif not skeleton.is_ancestor(parent_node, chosen):
                status = "hierarchy_mismatch"
                add_reason(
                    role, "parent_chain_mismatch",
                    f"核心角色 {role} 的候选骨 {skeleton.name[chosen]} 不是 {spec['parent']}（{skeleton.name[parent_node]}）的后代，父子链不一致或左右命名互换",
                )
        if role == "hips" and chosen is not None:
            parent = skeleton.joint_parent.get(chosen)
            if parent is not None:
                status = "merged_root"
                add_reason(
                    role, "merged_or_nested_root",
                    f"根角色 hips 的候选骨 {skeleton.name[chosen]} 仍有父关节 {skeleton.name[parent]}，疑似合并/嵌套根或重复根",
                )
        roles[role] = {
            "role": role,
            "label": spec["label"],
            "side": spec["side"],
            "parent_role": spec["parent"],
            "status": status,
            "source_bone": skeleton.name[chosen] if chosen is not None else None,
            "node_index": chosen,
            "name_clues": list(spec["clues"]),
            "candidate_count": len(candidates),
            "candidates": [skeleton.name[c] for c in candidates],
            "reasons": reasons_by_role.get(role, []),
        }

    for left_role, right_role in _SIDE_PAIRS:
        left_node = roles[left_role].get("node_index")
        right_node = roles[right_role].get("node_index")
        if left_node is None or right_node is None:
            continue
        left_x = skeleton.position[left_node][0]
        right_x = skeleton.position[right_node][0]
        hips_node = roles["hips"].get("node_index")
        hips_x = skeleton.position[hips_node][0] if hips_node is not None else 0.0
        expected_gap = 1e-4
        swapped = (left_x - right_x) < -expected_gap
        rel_left = (left_x - hips_x) < -expected_gap if hips_node is not None else False
        rel_right = (right_x - hips_x) > expected_gap if hips_node is not None else False
        if swapped or rel_left or rel_right:
            message = (
                f"左右角色方向异常：{left_role}={skeleton.name[left_node]}(x={left_x:+.4f}) 与 "
                f"{right_role}={skeleton.name[right_node]}(x={right_x:+.4f}) 未按约定“角色左侧=世界 +X”分布，"
                "疑似左右反向或整体镜像/朝向翻转"
            )
            for role in (left_role, right_role):
                add_reason(role, "side_mismatch", message)
                if roles[role]["status"] == "mapped":
                    roles[role]["status"] = "side_mismatch"
            if hips_node is not None and (rel_left or rel_right):
                add_reason("hips", "side_convention_mismatch", f"根 hips 与左右肢体不在同一左右约定下（hips.x={hips_x:+.4f}）")

    role_nodes = {role: node for role, node in resolved.items() if node is not None}
    lengths = _bone_lengths(skeleton, role_nodes)
    min_length = 1e-4
    for role, value in lengths.items():
        if value < min_length:
            add_reason(role, "zero_length_bone", f"核心角色 {role} 骨段长度异常（{value:.6f} m），无法作为有效驱动骨")
            if roles[role]["status"] == "mapped":
                roles[role]["status"] = "proportion_anomaly"
    for left_role, right_role in _SIDE_PAIRS:
        ll = lengths.get(left_role)
        rr = lengths.get(right_role)
        if ll is None or rr is None:
            continue
        worst = max(ll, rr)
        if worst > min_length and abs(ll - rr) / worst > 0.30:
            message = f"左右骨段长度不对称：{left_role}={ll:.4f} m，{right_role}={rr:.4f} m（偏差 {abs(ll - rr) / worst:.0%}）"
            for role in (left_role, right_role):
                add_reason(role, "left_right_asymmetry", message)
                if roles[role]["status"] == "mapped":
                    roles[role]["status"] = "proportion_anomaly"
    proportions: dict[str, Any] = {}
    if all(roles[r]["status"] == "mapped" for r in CORE_ROLES):
        hips_node = role_nodes["hips"]
        head_node = role_nodes["head"]
        foot_nodes = [role_nodes["foot.L"], role_nodes["foot.R"]]
        hand_nodes = [role_nodes["hand.L"], role_nodes["hand.R"]]
        leg_length = float(lengths.get("thigh.L", 0.0) + lengths.get("shin.L", 0.0))
        arm_length = float(lengths.get("upper_arm.L", 0.0) + lengths.get("forearm.L", 0.0))
        shoulder_width = abs(skeleton.position[role_nodes["upper_arm.L"]][0] - skeleton.position[role_nodes["upper_arm.R"]][0])
        hip_width = abs(skeleton.position[role_nodes["thigh.L"]][0] - skeleton.position[role_nodes["thigh.R"]][0])
        proportions = {
            "height_m": _round(height),
            "leg_length_m": _round(leg_length),
            "arm_length_m": _round(arm_length),
            "leg_height_ratio": _round(leg_length / height),
            "arm_height_ratio": _round(arm_length / height),
            "shoulder_width_m": _round(shoulder_width),
            "shoulder_width_ratio": _round(shoulder_width / height),
            "hip_width_m": _round(hip_width),
            "hip_width_ratio": _round(hip_width / height),
            "head_above_hips_m": _round(skeleton.position[head_node][1] - skeleton.position[hips_node][1]),
            "feet_below_hips_m": _round(skeleton.position[hips_node][1] - max(skeleton.position[f][1] for f in foot_nodes)),
            "hands_below_head_m": _round(skeleton.position[head_node][1] - min(skeleton.position[h][1] for h in hand_nodes)),
        }

        def proportion_issue(code: str, roles_affected: Iterable[str], message: str) -> None:
            for role in list(roles_affected):
                add_reason(role, code, message)
                if roles[role]["status"] == "mapped":
                    roles[role]["status"] = "proportion_anomaly"

        if not (0.2 <= height <= 10.0):
            proportion_issue("height_out_of_range", CORE_ROLES, f"骨架高度 {height:.3f} m 超出可校正范围 [0.2, 10.0] m")
        elif not (0.25 <= proportions["leg_height_ratio"] <= 0.70):
            proportion_issue("leg_proportion_out_of_range", ["thigh.L", "thigh.R", "shin.L", "shin.R"],
                             f"腿长/身高比例 {proportions['leg_height_ratio']:.3f} 超出允许范围 [0.25, 0.70]")
        if 0.2 <= height <= 10.0 and not (0.15 <= proportions["arm_height_ratio"] <= 0.75):
            proportion_issue("arm_proportion_out_of_range", ["upper_arm.L", "upper_arm.R", "forearm.L", "forearm.R"],
                             f"臂长/身高比例 {proportions['arm_height_ratio']:.3f} 超出允许范围 [0.15, 0.75]")
        if proportions["head_above_hips_m"] < 0.15 * height:
            proportion_issue("head_not_above_hips", ["head", "neck"], f"头部未位于髋部上方足够高度（{proportions['head_above_hips_m']:.3f} m）")
        if proportions["feet_below_hips_m"] < 0.10 * height:
            proportion_issue("feet_not_below_hips", ["foot.L", "foot.R"], f"脚部未位于髋部下方足够距离（{proportions['feet_below_hips_m']:.3f} m）")
        if not (0.02 <= proportions["shoulder_width_ratio"] <= 0.60):
            proportion_issue("shoulder_width_out_of_range", ["clavicle.L", "clavicle.R"], f"肩宽/身高比例 {proportions['shoulder_width_ratio']:.3f} 异常")
        if not (0.005 <= proportions["hip_width_ratio"] <= 0.50):
            proportion_issue("hip_width_out_of_range", ["thigh.L", "thigh.R"], f"髋宽/身高比例 {proportions['hip_width_ratio']:.3f} 异常")

    core_role_nodes = {node for node in resolved.values() if node is not None}
    for spec in _CORE_ROLE_SPECS:
        role = str(spec["role"])
        entry = roles[role]
        entry["reasons"] = reasons_by_role.get(role, [])
        node = entry.get("node_index")
        if node is not None:
            entry["rest_world_position"] = _round_list(skeleton.position[node])
            entry["rest_world_basis"] = _round_matrix(skeleton.basis[node])
            entry["parent_joint"] = skeleton.name[skeleton.joint_parent[node]] if skeleton.joint_parent.get(node) is not None else None
            entry["scale"] = _round(skeleton.raw_scale[node])
            entry["bone_length_m"] = _round(lengths[role]) if role in lengths else None
            parent_node = role_nodes.get(str(spec["parent"])) if spec["parent"] else None
            intermediates: list[str] = []
            cursor = skeleton.joint_parent.get(node)
            while cursor is not None and cursor != parent_node and cursor not in core_role_nodes:
                intermediates.append(skeleton.name[cursor])
                cursor = skeleton.joint_parent.get(cursor)
            entry["intermediate_bones"] = intermediates
        frame = target_frames.get(role)
        if node is not None and frame is not None:
            alignment = _mat_mul(_mat_transpose(skeleton.basis[node]), frame)
            entry["target_rest_frame"] = _round_matrix(frame)
            entry["axis_correction_matrix"] = _round_matrix(alignment)
            entry["axis_correction_rule"] = "source_local = A * target_local * A^T, A = R_source^T * R_target"
        else:
            entry["target_rest_frame"] = _round_matrix(frame) if frame is not None else None
            entry["axis_correction_matrix"] = None

    mapped_roles = [role for role in CORE_ROLES if roles[role]["status"] == "mapped"]
    blocked_roles = [role for role in CORE_ROLES if roles[role]["status"] != "mapped"]
    mapped_nodes = {roles[r]["node_index"] for r in mapped_roles if roles[r].get("node_index") is not None}
    unmapped_bones: list[dict[str, Any]] = []
    for joint in joints:
        if joint in mapped_nodes:
            continue
        kind = _unmapped_classification(skeleton.name[joint])
        unmapped_bones.append({
            "bone": skeleton.name[joint],
            "node_index": joint,
            "kind": kind,
            "policy": "passthrough_undriven",
            "policy_label": "未驱动/透传（不写入轨道，仅随父骨刚性运动）",
            "reason": f"非 18 核心语义角色（{kind}）；不生成驱动轨道，不宣称已驱动",
        })

    toe_nodes = [j for j in joints if _unmapped_classification(skeleton.name[j]) == "toe"]
    min_joint_y = min(skeleton.position[j][1] for j in joints)
    min_mesh_y, max_mesh_y = _mesh_y_bounds(doc)
    source_height_mesh = (max_mesh_y - min_mesh_y) if min_mesh_y is not None else height
    hips_node = roles["hips"].get("node_index")
    hips_y = skeleton.position[hips_node][1] if hips_node is not None else 0.0
    scale = TARGET_HEIGHT_M / source_height_mesh if source_height_mesh and source_height_mesh > 1e-6 else 1.0
    ground_y = min_mesh_y if min_mesh_y is not None else min_joint_y
    ground_offset = -ground_y
    hips_scaled = (hips_y + ground_offset) * scale
    template_rig = next((r for r in templates.get("rig_templates", []) if str(r.get("id")) == template_id), {})
    template_hips = next((b for b in template_rig.get("bones", []) if str(b.get("name")) == "hips"), {})
    target_hip_m = float((template_hips.get("head") or [0.0, 0.0, 0.0])[2]) * TARGET_HEIGHT_M
    yaw_deg, yaw_spread = _root_yaw_degrees(skeleton, role_nodes)
    correction = {
        "correction_version": RETARGET_CORRECTION_VERSION,
        "target_template_id": template_id,
        "target_height_m": _round(TARGET_HEIGHT_M),
        "source_height_m": _round(source_height_mesh),
        "height_scale": _round(scale),
        "scaled_height_m": _round(source_height_mesh * scale),
        "source_hip_height_m": _round(hips_y - ground_y),
        "scaled_hip_height_m": _round(hips_scaled),
        "target_hip_height_m": _round(target_hip_m),
        "hip_height_residual_m": _round(abs(hips_scaled - target_hip_m)),
        "source_ground_y_m": _round(ground_y),
        "ground_offset_m": _round(ground_offset),
        "grounding_residual_m": _round(abs(ground_y + ground_offset)),
        "source_min_joint_y_m": _round(min_joint_y),
        "toe_joint_count": len(toe_nodes),
        "root_yaw_deg": _round(yaw_deg, 3),
        "root_yaw_spread_deg": _round(yaw_spread, 3),
        "root_orientation_rule": "glTF Y-up: character faces +Z, left side is +X; yaw computed from foot->toe direction",
        "rotation_transfer_rule": "world_delta_conjugation",
        "rotation_transfer_formula": "q_source_local = A * q_target_local * A^-1; A = R_source_rest^T * R_target_rest",
        "translation_policy": "无根位移轨道的标准占位动作只烘焙骨骼局部旋转；不修改源静止姿势、网格与 bind 矩阵",
    }
    blockers: list[dict[str, Any]] = []
    for role in blocked_roles:
        entry = roles[role]
        msg = "；".join(r["message"] for r in entry["reasons"]) or f"角色 {role} 未通过静姿校验"
        blockers.append({
            "role": role,
            "label": entry["label"],
            "status": entry["status"],
            "message": msg,
            "codes": [r["code"] for r in entry["reasons"]],
            "candidates": entry.get("candidates") or [],
        })
    status = "mapped" if not blocked_roles else "blocked"
    report: dict[str, Any] = {
        "rule_version": RETARGET_RULE_VERSION,
        "correction_version": RETARGET_CORRECTION_VERSION,
        "template_id": template_id,
        "status": status,
        "mapped_count": len(mapped_roles),
        "total_roles": len(CORE_ROLES),
        "source": {
            "glb_sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            "joint_count": len(joints),
            "joint_names": names,
            "joint_names_sha256": _joint_names_sha256(names),
            "duplicate_bone_names": duplicate_names,
            "skin_count": skeleton.skin_count,
        },
        "target": {
            "template_id": template_id,
            "role_count": len(CORE_ROLES),
            "roles": list(CORE_ROLES),
            "rest_frame_source": "resources/templates.json:standard_humanoid_18@1.0.0 + Blender roll=0 -> glTF Y-up",
            "frame_convention": SOURCE_FRAME_CONVENTION,
        },
        "roles": roles,
        "unmapped_bones": unmapped_bones,
        "correction": correction,
        "proportions": proportions,
        "blockers": blockers,
        "blocked_roles": blocked_roles,
        "mapped_roles": mapped_roles,
    }
    report["mapping_sha256"] = mapping_report_sha256(report)
    return report


def _joint_names_sha256(names: Sequence[str]) -> str:
    payload = json.dumps(sorted(str(n) for n in names), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _mesh_y_bounds(doc: Mapping[str, Any]) -> tuple[float | None, float | None]:
    """World-space Y bounds of every POSITION accessor instance.

    Accessor min/max are local to the mesh; each instancing node's world matrix
    is applied so that a scene-graph correction wrapper (for example the
    WAS_RetargetCorrection root scale) is reflected in reported height.
    Meshes without a node instance fall back to their local accessor bounds.
    """
    accessors = doc.get("accessors", []) or []
    nodes = doc.get("nodes", []) or []
    try:
        _parents, world = _node_world_matrices(dict(doc))
    except Exception:  # noqa: BLE001
        world = {}
    mesh_nodes: dict[int, list[int]] = {}
    for node_index, node in enumerate(nodes):
        if isinstance(node, dict) and isinstance(node.get("mesh"), int):
            mesh_nodes.setdefault(int(node["mesh"]), []).append(node_index)
    mins: list[float] = []
    maxs: list[float] = []
    for mesh_index, mesh in enumerate(doc.get("meshes", []) or []):
        for prim in mesh.get("primitives", []) or []:
            attrs = prim.get("attributes") if isinstance(prim, dict) else None
            pos = attrs.get("POSITION") if isinstance(attrs, dict) else None
            if not isinstance(pos, int) or not (0 <= pos < len(accessors)):
                continue
            acc = accessors[pos]
            raw_min = acc.get("min")
            raw_max = acc.get("max")
            if not (isinstance(raw_min, list) and len(raw_min) == 3 and isinstance(raw_max, list) and len(raw_max) == 3):
                continue
            corners = [
                (float(x), float(y), float(z))
                for x in (raw_min[0], raw_max[0])
                for y in (raw_min[1], raw_max[1])
                for z in (raw_min[2], raw_max[2])
            ]
            for node_index in (mesh_nodes.get(mesh_index) or [None]):
                matrix = world.get(node_index) if node_index is not None else None
                ys: list[float] = []
                for cx, cy, cz in corners:
                    if matrix is None:
                        ys.append(cy)
                    else:
                        ys.append(matrix[1][0] * cx + matrix[1][1] * cy + matrix[1][2] * cz + matrix[1][3])
                if ys:
                    mins.append(min(ys))
                    maxs.append(max(ys))
    if not mins or not maxs:
        return None, None
    return min(mins), max(maxs)


def _root_yaw_degrees(skeleton: _Skeleton, role_nodes: Mapping[str, int]) -> tuple[float, float]:
    yaws: list[float] = []
    for side in ("L", "R"):
        foot = role_nodes.get(f"foot.{side}")
        if foot is None:
            continue
        children = skeleton.children.get(foot, [])
        if not children:
            continue
        toe = max(children, key=lambda c: skeleton.position[c][2])
        delta = _vec_sub(skeleton.position[toe], skeleton.position[foot])
        if math.hypot(delta[0], delta[2]) > 1e-5:
            yaws.append(math.degrees(math.atan2(delta[0], delta[2])))
    if not yaws:
        return 0.0, 0.0
    if len(yaws) == 1:
        return yaws[0], 0.0
    sx = sum(math.sin(math.radians(v)) for v in yaws)
    cz = sum(math.cos(math.radians(v)) for v in yaws)
    mean = math.degrees(math.atan2(sx, cz))
    spread = max(abs(((v - mean + 180.0) % 360.0) - 180.0) for v in yaws)
    return mean, spread


_MAPPING_HASH_FIELDS = ("rule_version", "correction_version", "template_id", "status", "roles", "unmapped_bones", "correction", "proportions")


def mapping_report_sha256(report: Mapping[str, Any]) -> str:
    subset = {field: report.get(field) for field in _MAPPING_HASH_FIELDS}
    subset["source_sha256"] = (report.get("source") or {}).get("glb_sha256")
    subset["source_joint_names_sha256"] = (report.get("source") or {}).get("joint_names_sha256")
    subset["source_joint_count"] = (report.get("source") or {}).get("joint_count")
    payload = json.dumps(subset, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def summarize_retarget_report(report: Mapping[str, Any]) -> dict[str, Any]:
    """Compact machine-readable summary safe to return from the API/UI."""
    roles = report.get("roles") or {}
    return {
        "rule_version": report.get("rule_version"),
        "correction_version": report.get("correction_version"),
        "template_id": report.get("template_id"),
        "status": report.get("status"),
        "mapped_count": report.get("mapped_count"),
        "total_roles": report.get("total_roles"),
        "mapping_sha256": report.get("mapping_sha256"),
        "source": {
            key: (report.get("source") or {}).get(key)
            for key in ("glb_sha256", "bytes", "joint_count", "duplicate_bone_names", "skin_count", "joint_names_sha256")
        },
        "roles": {
            role: {
                "status": entry.get("status"),
                "source_bone": entry.get("source_bone"),
                "label": entry.get("label"),
                "side": entry.get("side"),
                "parent_role": entry.get("parent_role"),
                "bone_length_m": entry.get("bone_length_m"),
                "reasons": entry.get("reasons") or [],
                "intermediate_bones": entry.get("intermediate_bones") or [],
            }
            for role, entry in roles.items()
        },
        "unmapped_count": len(report.get("unmapped_bones") or []),
        "unmapped_bones": report.get("unmapped_bones") or [],
        "correction": report.get("correction"),
        "proportions": report.get("proportions"),
        "blockers": report.get("blockers") or [],
        "blocked_roles": report.get("blocked_roles") or [],
    }


# ---------------------------------------------------------------------------
# Retarget preview baking (append-only GLB writer).
# ---------------------------------------------------------------------------

def _actions_by_id(templates: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(item.get("id")): item for item in templates.get("actions", []) if isinstance(item, dict)}


def resolve_preview_actions(templates: Mapping[str, Any], action_ids: Sequence[str], template_id: str) -> list[dict[str, Any]]:
    table = _actions_by_id(templates)
    resolved: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in action_ids:
        action_id = str(raw or "").strip()
        if not action_id or action_id in seen:
            continue
        seen.add(action_id)
        definition = table.get(action_id)
        if not isinstance(definition, dict):
            raise ValueError(f"未知标准动作: {action_id}")
        compatible = definition.get("rig_templates") or []
        if compatible and template_id not in compatible:
            raise ValueError(f"动作 {action_id} 与模板 {template_id} 不兼容")
        tracks = definition.get("tracks") or []
        if not tracks:
            raise ValueError(f"动作 {action_id} 没有可重定向轨道")
        resolved.append(definition)
    if not resolved:
        raise ValueError("至少选择 1 个标准动作")
    return resolved


def bake_retarget_preview(
    source_path: str | Path,
    report: Mapping[str, Any],
    action_ids: Sequence[str],
    templates: Mapping[str, Any],
    out_path: str | Path,
) -> dict[str, Any]:
    """Append retargeted standard clips to a copy of the source GLB.

    The original JSON subtrees (nodes/meshes/skins/materials/textures/images/
    original animations/bufferViews/accessors) and the original BIN prefix are
    kept untouched; only new bufferViews, accessors and animations are appended.
    """
    if report.get("status") != "mapped":
        raise ValueError("骨架映射未通过，拒绝烘焙重定向预览")
    template_id = str(report.get("template_id") or TARGET_HUMANOID_TEMPLATE)
    definitions = resolve_preview_actions(templates, action_ids, template_id)
    roles = report.get("roles") or {}
    source = Path(source_path)
    _raw, doc, blob, _chunks = read_glb(source)
    skeleton = _Skeleton(doc)
    work = copy.deepcopy(doc)
    bin_data = bytearray(blob)
    while len(bin_data) % 4:
        bin_data.append(0)
    appended_from = len(bin_data)

    buffer_views = work.setdefault("bufferViews", [])
    accessors = work.setdefault("accessors", [])
    animations = work.setdefault("animations", [])

    # ---- correction wrapper: height_scale / ground_offset / root_yaw applied to the scene graph ----
    correction = report.get("correction") or {}
    height_scale = float(correction.get("height_scale") or 1.0)
    ground_offset = float(correction.get("ground_offset_m") or 0.0)
    root_yaw_deg = float(correction.get("root_yaw_deg") or 0.0)
    if not math.isfinite(height_scale) or height_scale <= 0.05 or height_scale > 20.0:
        raise ValueError("校正 height_scale 非法，拒绝烘焙重定向预览")
    correction_scale = [round(height_scale, 9)] * 3
    correction_translation = [0.0, round(height_scale * ground_offset, 9), 0.0]
    if abs(root_yaw_deg) > 0.01:
        yaw_half = -math.radians(root_yaw_deg) / 2.0
        correction_rotation = [0.0, round(math.sin(yaw_half), 9), 0.0, round(math.cos(yaw_half), 9)]
    else:
        correction_rotation = [0.0, 0.0, 0.0, 1.0]
    nodes = work.setdefault("nodes", [])
    scenes = work.get("scenes") if isinstance(work.get("scenes"), list) else []
    scene_index = work.get("scene") if isinstance(work.get("scene"), int) else 0
    original_roots: list[int] = []
    if scenes and 0 <= scene_index < len(scenes) and isinstance(scenes[scene_index], dict):
        original_roots = [int(x) for x in (scenes[scene_index].get("nodes") or [])]
    wrapper: dict[str, Any] = {"name": CORRECTION_NODE_NAME, "children": list(original_roots), "scale": correction_scale}
    if abs(correction_translation[1]) > 1e-9:
        wrapper["translation"] = correction_translation
    if abs(root_yaw_deg) > 0.01:
        wrapper["rotation"] = correction_rotation
    nodes.append(wrapper)
    wrapper_index = len(nodes) - 1
    if scenes and 0 <= scene_index < len(scenes) and isinstance(scenes[scene_index], dict):
        scenes[scene_index] = {**scenes[scene_index], "nodes": [wrapper_index]}

    def append_float_accessor(values: Sequence[float], kind: str) -> int:
        payload = b"".join(struct.pack("<f", float(value)) for value in values)
        offset = len(bin_data)
        bin_data.extend(payload)
        while len(bin_data) % 4:
            bin_data.append(0)
        buffer_views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(payload)})
        components = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[kind]
        entry: dict[str, Any] = {
            "bufferView": len(buffer_views) - 1, "componentType": 5126,
            "count": len(values) // components, "type": kind,
        }
        if kind == "SCALAR":
            entry["min"] = [min(values)]
            entry["max"] = [max(values)]
        accessors.append(entry)
        return len(accessors) - 1

    existing_names = {str(a.get("name")) for a in animations if isinstance(a, dict)}
    generated: list[dict[str, Any]] = []
    for definition in definitions:
        action_id = str(definition["id"])
        clip_name = f"was_retarget_{action_id}"
        if clip_name in existing_names:
            raise ValueError(f"源 GLB 已存在同名片段 {clip_name}，拒绝覆盖原动作")
        fps = float(definition.get("fps") or 12)
        channels: list[dict[str, Any]] = []
        samplers: list[dict[str, Any]] = []
        tracks_summary: list[dict[str, Any]] = []
        for track in definition.get("tracks") or []:
            role = str(track.get("bone") or "")
            entry = roles.get(role)
            if not isinstance(entry, dict) or entry.get("status") != "mapped" or entry.get("node_index") is None:
                raise ValueError(f"动作 {action_id} 的轨道骨 {role} 没有通过静姿校验的映射")
            node = int(entry["node_index"])
            alignment = entry.get("axis_correction_matrix")
            if not isinstance(alignment, list) or len(alignment) != 3:
                raise ValueError(f"角色 {role} 缺少静姿轴向校正矩阵")
            rest_rotation = skeleton.local[node]["rotation"]
            frames = [float(v) for v in (track.get("frames") or [])]
            rotations = list(track.get("rotation_euler_deg") or [])
            if not frames or len(frames) != len(rotations):
                raise ValueError(f"动作 {action_id} 轨道 {role} 关键帧数据不一致")
            times = [round(frame / fps, 6) for frame in frames]
            quats: list[list[float]] = []
            for deg in rotations:
                q_target = _euler_xyz_quat(deg)
                q_delta_source = _conjugate_rotation(q_target, alignment)
                q_local = _quat_mul(rest_rotation, q_delta_source)
                quats.append([round(v, 8) for v in _quat_normalize(q_local)])
            time_bytes = b"".join(struct.pack("<f", t) for t in times)
            quat_bytes = b"".join(struct.pack("<4f", *q) for q in quats)
            input_offset = len(bin_data)
            bin_data.extend(time_bytes)
            while len(bin_data) % 4:
                bin_data.append(0)
            output_offset = len(bin_data)
            bin_data.extend(quat_bytes)
            while len(bin_data) % 4:
                bin_data.append(0)
            buffer_views.append({"buffer": 0, "byteOffset": input_offset, "byteLength": len(time_bytes)})
            input_view = len(buffer_views) - 1
            buffer_views.append({"buffer": 0, "byteOffset": output_offset, "byteLength": len(quat_bytes)})
            output_view = len(buffer_views) - 1
            accessors.append({
                "bufferView": input_view, "componentType": 5126, "count": len(times),
                "type": "SCALAR", "min": [min(times)], "max": [max(times)],
            })
            input_accessor = len(accessors) - 1
            accessors.append({
                "bufferView": output_view, "componentType": 5126, "count": len(quats), "type": "VEC4",
            })
            output_accessor = len(accessors) - 1
            samplers.append({"input": input_accessor, "output": output_accessor, "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": node, "path": "rotation"}})
            tracks_summary.append({
                "role": role, "source_bone": entry.get("source_bone"), "node_index": node,
                "frames": frames, "times": times,
                "axis_correction_matrix": alignment,
                "rest_local_rotation": [round(v, 8) for v in rest_rotation],
                "baked_local_rotations": quats,
            })
        duration = max((max(t["times"]) for t in tracks_summary), default=0.0)
        correction_channel_paths: list[str] = []
        wrapper_times = [0.0, round(duration, 6)] if duration > 0 else [0.0]

        def add_wrapper_channel(path: str, values_per_key: list[float], kind: str) -> None:
            input_acc = append_float_accessor(wrapper_times, "SCALAR")
            flat: list[float] = []
            for _ in wrapper_times:
                flat.extend(values_per_key)
            output_acc = append_float_accessor(flat, kind)
            samplers.append({"input": input_acc, "output": output_acc, "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": wrapper_index, "path": path}})
            correction_channel_paths.append(path)

        add_wrapper_channel("translation", correction_translation, "VEC3")
        add_wrapper_channel("scale", correction_scale, "VEC3")
        if abs(root_yaw_deg) > 0.01:
            add_wrapper_channel("rotation", correction_rotation, "VEC4")
        animations.append({"name": clip_name, "channels": channels, "samplers": samplers})
        existing_names.add(clip_name)
        generated.append({
            "id": clip_name,
            "source_action": action_id,
            "name": str(definition.get("name") or action_id),
            "duration_seconds": round(duration, 6),
            "fps": int(fps),
            "frame_end": int(definition.get("frame_end") or round(duration * fps)),
            "loop": bool(definition.get("loop", False)),
            "data_grade": str(definition.get("data_grade") or "basic_placeholder"),
            "channel_count": len(channels),
            "correction_node": wrapper_index,
            "correction_channels": correction_channel_paths,
            "tracks": tracks_summary,
        })
    work.setdefault("buffers", [{}])[0]["byteLength"] = len(bin_data)
    json_bytes = json.dumps(work, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_data)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
        + struct.pack("<I4s", len(bin_data), b"BIN\x00") + bytes(bin_data)
    )
    preview_skeleton = _Skeleton(work)
    metrics = _motion_metrics(preview_skeleton, generated, report)
    preview_bounds = _mesh_y_bounds(work)
    hips_role = (report.get("roles") or {}).get("hips") or {}
    hips_node = hips_role.get("node_index")
    preview_hips_y = None
    if isinstance(hips_node, int) and hips_node in preview_skeleton.position:
        preview_hips_y = float(preview_skeleton.position[hips_node][1])
    preview_height = None
    if preview_bounds[0] is not None and preview_bounds[1] is not None:
        preview_height = float(preview_bounds[1]) - float(preview_bounds[0])
    applied_correction = {
        "applied": True,
        "rule_version": RETARGET_RULE_VERSION,
        "correction_version": RETARGET_CORRECTION_VERSION,
        "wrapper_node": CORRECTION_NODE_NAME,
        "wrapper_node_index": wrapper_index,
        "height_scale": round(height_scale, 6),
        "scale": [round(v, 6) for v in correction_scale],
        "translation": [round(v, 6) for v in correction_translation],
        "rotation": [round(v, 6) for v in correction_rotation],
        "root_yaw_deg": round(root_yaw_deg, 3),
        "ground_offset_m": round(ground_offset, 6),
        "channel_paths": ["translation", "scale"] + (["rotation"] if abs(root_yaw_deg) > 0.01 else []),
        "measured": {
            "preview_mesh_min_y_m": round(float(preview_bounds[0]), 6) if preview_bounds[0] is not None else None,
            "preview_mesh_max_y_m": round(float(preview_bounds[1]), 6) if preview_bounds[1] is not None else None,
            "preview_height_m": round(preview_height, 6) if preview_height is not None else None,
            "preview_hips_world_y_m": round(preview_hips_y, 6) if preview_hips_y is not None else None,
        },
    }
    metrics["correction_applied"] = applied_correction
    metrics["preview_height_m"] = applied_correction["measured"]["preview_height_m"]
    metrics["preview_hips_world_y_m"] = applied_correction["measured"]["preview_hips_world_y_m"]
    return {
        "ok": True,
        "rule_version": RETARGET_RULE_VERSION,
        "correction_version": RETARGET_CORRECTION_VERSION,
        "source_glb_sha256": sha256_file(source),
        "preview_glb_sha256": sha256_file(out),
        "preview_bytes": out.stat().st_size,
        "generated_actions": generated,
        "generated_action_names": [item["id"] for item in generated],
        "source_original_actions": [str(a.get("name")) for a in doc.get("animations", []) or []],
        "appended_bin_bytes": len(bin_data) - appended_from,
        "applied_correction": applied_correction,
        "metrics": metrics,
    }


def _motion_metrics(skeleton: _Skeleton, generated: Sequence[Mapping[str, Any]], report: Mapping[str, Any]) -> dict[str, Any]:
    roles = report.get("roles") or {}
    mapped = {role: int(entry["node_index"]) for role, entry in roles.items()
              if isinstance(entry, dict) and entry.get("status") == "mapped" and entry.get("node_index") is not None}
    height = float((report.get("correction") or {}).get("source_height_m") or 1.0)
    toe_nodes = [j for j in skeleton.joint_nodes if _unmapped_classification(skeleton.name[j]) == "toe"]
    ground_nodes = [mapped[r] for r in ("foot.L", "foot.R") if r in mapped] + toe_nodes
    results: dict[str, Any] = {}
    for item in generated:
        clip = str(item["id"])
        frame_end = int(item.get("frame_end") or 0)
        fps = float(item.get("fps") or 12)
        overrides_by_node: dict[int, list[tuple[float, list[float]]]] = {}
        for track in item.get("tracks") or []:
            node = int(track["node_index"])
            overrides_by_node[node] = [(float(t), q) for t, q in zip(track["times"], track["baked_local_rotations"])]
        rest_overrides = {node: skeleton.local[node]["rotation"] for node in mapped.values()}
        rest_world = skeleton.forward_kinematics(rest_overrides)
        rest_positions = {role: _matrix_origin(rest_world[node]) for role, node in mapped.items()}
        rest_orientation = {role: _orientation_quat_from_world(rest_world[node]) for role, node in mapped.items()}

        def sample_overrides(time_s: float) -> dict[int, list[float]]:
            result: dict[int, list[float]] = {}
            for node, keys in overrides_by_node.items():
                if time_s <= keys[0][0]:
                    result[node] = keys[0][1]
                elif time_s >= keys[-1][0]:
                    result[node] = keys[-1][1]
                else:
                    for (t0, q0), (t1, q1) in zip(keys, keys[1:]):
                        if t0 <= time_s <= t1:
                            alpha = 0.0 if t1 <= t0 else (time_s - t0) / (t1 - t0)
                            result[node] = _quat_slerp(q0, q1, alpha)
                            break
            return result

        sample_times = sorted({round(frame / fps, 6) for frame in range(frame_end + 1)})
        per_role_max: dict[str, float] = {role: 0.0 for role in mapped}
        max_disp = 0.0
        max_disp_role = ""
        max_disp_time = 0.0
        max_rot = 0.0
        max_rot_role = ""
        min_ground_y = float("inf")
        for time_s in sample_times:
            overrides = dict(rest_overrides)
            overrides.update(sample_overrides(time_s))
            world = skeleton.forward_kinematics(overrides)
            for role, node in mapped.items():
                pos = _matrix_origin(world[node])
                disp = _vec_norm(_vec_sub(pos, rest_positions[role]))
                if disp > per_role_max[role]:
                    per_role_max[role] = disp
                if disp > max_disp:
                    max_disp = disp
                    max_disp_role = role
                    max_disp_time = time_s
                if role != "hips":
                    angle = _quat_angle_deg(rest_orientation[role], _orientation_quat_from_world(world[node]))
                    if angle > max_rot:
                        max_rot = angle
                        max_rot_role = role
            for node in ground_nodes:
                y = _matrix_origin(world[node])[1]
                if y < min_ground_y:
                    min_ground_y = y
        foot_disp_at_max: dict[str, list[float]] = {}
        for side in ("L", "R"):
            role = f"foot.{side}"
            if role in mapped:
                node = mapped[role]
                overrides = dict(rest_overrides)
                overrides.update(sample_overrides(max_disp_time))
                world = skeleton.forward_kinematics(overrides)
                foot_disp_at_max[role] = _round_list(_vec_sub(_matrix_origin(world[node]), rest_positions[role]))
        left_z = (foot_disp_at_max.get("foot.L") or [0.0, 0.0, 0.0])[2]
        right_z = (foot_disp_at_max.get("foot.R") or [0.0, 0.0, 0.0])[2]
        rest_ground_y = min(skeleton.position[node][1] for node in ground_nodes) if ground_nodes else 0.0
        results[clip] = {
            "source_action": item.get("source_action"),
            "max_joint_displacement_m": _round(max_disp),
            "max_joint_displacement_role": max_disp_role,
            "max_joint_displacement_time_s": round(max_disp_time, 6),
            "max_non_root_rotation_deg": _round(max_rot, 3),
            "max_non_root_rotation_role": max_rot_role,
            "per_role_max_displacement_m": {role: _round(value) for role, value in per_role_max.items()},
            "foot_displacement_at_max_m": foot_disp_at_max,
            "gait_counter_phase_z": (left_z * right_z) <= 0.0,
            "rest_lowest_joint_y_m": _round(rest_ground_y),
            "min_lowest_joint_y_m": _round(min_ground_y),
            "max_foot_lift_m": _round(max(0.0, min_ground_y - rest_ground_y)),
            "displacement_within_height_limit": bool(max_disp <= 1.5 * height),
        }
    return {"rule_version": RETARGET_RULE_VERSION, "source_height_m": _round(height), "clips": results}


def validate_preview_metrics(bake_report: Mapping[str, Any], analysis: Mapping[str, Any]) -> dict[str, Any]:
    """Numeric grounding / collapse / reverse gates for a baked preview."""
    correction = analysis.get("correction") or {}
    height = float(correction.get("source_height_m") or 0.0)
    clips = ((bake_report.get("metrics") or {}).get("clips") or {})
    failures: list[str] = []
    if abs(float(correction.get("grounding_residual_m") or 0.0)) > 0.02:
        failures.append(f"rest_grounding_residual_too_large:{correction.get('grounding_residual_m')}")
    if abs(float(correction.get("root_yaw_deg") or 0.0)) > 30.0:
        failures.append(f"root_yaw_anomaly:{correction.get('root_yaw_deg')}")
    for clip, metrics in clips.items():
        max_disp = float(metrics.get("max_joint_displacement_m") or 0.0)
        if max_disp < 0.005:
            failures.append(f"preview_motion_collapsed:{clip}:{max_disp}")
        if max_disp > 1.5 * height:
            failures.append(f"preview_motion_exploded:{clip}:{max_disp}")
        source_action = str(metrics.get("source_action") or "")
        if source_action in {"walk", "run"} and not bool(metrics.get("gait_counter_phase_z")):
            failures.append(f"preview_gait_phase_not_opposite:{clip}")
    applied = bake_report.get("applied_correction") if isinstance(bake_report.get("applied_correction"), dict) else {}
    applied_ok = bool(applied.get("applied"))
    height_ok = False
    hip_ok = False
    if not applied_ok:
        failures.append("correction_not_applied")
    else:
        expected_height = float(correction.get("scaled_height_m") or 0.0)
        expected_hip = float(correction.get("scaled_hip_height_m") or 0.0)
        expected_scale = float(correction.get("height_scale") or 0.0)
        expected_offset = float(correction.get("ground_offset_m") or 0.0)
        measured = applied.get("measured") if isinstance(applied.get("measured"), dict) else {}
        got_height = measured.get("preview_height_m")
        got_hip = measured.get("preview_hips_world_y_m")
        height_ok = got_height is not None and abs(float(got_height) - expected_height) <= 0.01
        hip_ok = got_hip is not None and abs(float(got_hip) - expected_hip) <= 0.005
        if not height_ok:
            failures.append(f"preview_height_not_corrected:{got_height}:{expected_height}")
        if not hip_ok:
            failures.append(f"preview_hip_height_not_corrected:{got_hip}:{expected_hip}")
        if abs(float(applied.get("height_scale") or 0.0) - expected_scale) > 1e-5:
            failures.append("preview_scale_mismatch")
        if abs(float(applied.get("ground_offset_m") or 0.0) - expected_offset) > 1e-6:
            failures.append("preview_ground_offset_mismatch")
    return {
        "ok": not failures,
        "failures": failures,
        "checks": {
            "rest_grounded": abs(float(correction.get("grounding_residual_m") or 0.0)) <= 0.02,
            "root_yaw_ok": abs(float(correction.get("root_yaw_deg") or 0.0)) <= 30.0,
            "correction_applied": applied_ok,
            "preview_height_matches_declared_scaled_height": height_ok,
            "preview_hips_matches_declared_scaled_hip_height": hip_ok,
            "clips": len(clips),
        },
    }


def _canonical_hash(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_original_preserved(
    source_path: str | Path,
    preview_path: str | Path,
    generated_action_names: Sequence[str],
) -> dict[str, Any]:
    """Prove the preview only appended clips and kept every original artifact."""
    _raw_s, source_doc, source_blob, _chunks_s = read_glb(source_path)
    _raw_p, preview_doc, preview_blob, _chunks_p = read_glb(preview_path)
    source_animations = list(source_doc.get("animations", []) or [])
    preview_animations = list(preview_doc.get("animations", []) or [])
    expected_original = {str(a.get("name")): _canonical_hash(a) for a in source_animations}
    preview_by_name = {str(a.get("name")): _canonical_hash(a) for a in preview_animations}
    original_clips_preserved = all(preview_by_name.get(name) == digest for name, digest in expected_original.items())
    preview_names = [str(a.get("name")) for a in preview_animations]
    generated = [str(name) for name in generated_action_names]
    new_clips_present = all(name in preview_names for name in generated)
    extra_clips = [name for name in preview_names if name not in expected_original and name not in generated]

    def prefix_equal(key: str) -> bool:
        source_items = list(source_doc.get(key) or [])
        preview_items = list(preview_doc.get(key) or [])
        return preview_items[: len(source_items)] == source_items

    source_nodes = list(source_doc.get("nodes") or [])
    preview_nodes = list(preview_doc.get("nodes") or [])
    nodes_prefix_preserved = preview_nodes[: len(source_nodes)] == source_nodes
    appended_nodes = preview_nodes[len(source_nodes):]
    appended_node_names = [str(node.get("name") or "") for node in appended_nodes if isinstance(node, dict)]
    appended_nodes_are_correction_only = all(name == CORRECTION_NODE_NAME for name in appended_node_names) and len(appended_nodes) <= 1
    images_preserved = prefix_equal("images") and prefix_equal("textures") and prefix_equal("materials")
    meshes_preserved = (
        prefix_equal("meshes") and nodes_prefix_preserved and prefix_equal("skins")
        and appended_nodes_are_correction_only
    )
    source_views = list(source_doc.get("bufferViews", []) or [])
    preview_views = list(preview_doc.get("bufferViews", []) or [])
    views_preserved = preview_views[: len(source_views)] == source_views
    source_accessors = list(source_doc.get("accessors", []) or [])
    preview_accessors = list(preview_doc.get("accessors", []) or [])
    accessors_preserved = preview_accessors[: len(source_accessors)] == source_accessors
    original_bytes_preserved = True
    for view in source_views:
        offset = int(view.get("byteOffset") or 0)
        length = int(view.get("byteLength") or 0)
        if source_blob[offset: offset + length] != preview_blob[offset: offset + length]:
            original_bytes_preserved = False
            break
    original_blob_prefix_sha = hashlib.sha256(source_blob).hexdigest()
    preview_original_prefix_sha = hashlib.sha256(preview_blob[: len(source_blob)]).hexdigest()
    ok = all([
        original_clips_preserved, new_clips_present, not extra_clips,
        images_preserved, meshes_preserved, views_preserved, accessors_preserved, original_bytes_preserved,
    ])
    return {
        "ok": ok,
        "original_clips_preserved": original_clips_preserved,
        "original_clip_names": sorted(expected_original),
        "new_clips": generated,
        "new_clips_present": new_clips_present,
        "unexpected_clips": extra_clips,
        "images_textures_materials_preserved": images_preserved,
        "meshes_nodes_skins_preserved": meshes_preserved,
        "nodes_prefix_preserved": nodes_prefix_preserved,
        "appended_nodes": appended_node_names,
        "appended_nodes_are_correction_only": appended_nodes_are_correction_only,
        "buffer_views_prefix_preserved": views_preserved,
        "accessors_prefix_preserved": accessors_preserved,
        "original_buffer_bytes_preserved": original_bytes_preserved,
        "original_buffer_sha256": original_blob_prefix_sha,
        "preview_original_prefix_sha256": preview_original_prefix_sha,
        "source_glb_sha256": sha256_file(source_path),
        "preview_glb_sha256": sha256_file(preview_path),
    }


# ---------------------------------------------------------------------------
# Mapping record freshness contract (shared by API / pipeline / tests).
# ---------------------------------------------------------------------------

def mapping_record_state(
    record: Mapping[str, Any] | None,
    *,
    asset_version: str,
    actual_sha256: str,
    actual_bytes: int,
    joint_names: Sequence[str],
    template_id: str,
) -> dict[str, Any]:
    """Return whether a stored mapping record is still valid for current content."""
    if not record:
        return {"state": "missing", "ok": False, "code": "retarget_mapping_missing",
                "message": "尚未保存骨架映射；请先分析并保存映射（PUT /retarget/mapping），再生成重定向预览"}
    checks = {
        "asset_version": str(record.get("asset_version") or "") == asset_version,
        "content_sha256": str(record.get("content_sha256") or "") == actual_sha256,
        "content_bytes": int(record.get("content_bytes") or -1) == int(actual_bytes),
        "template_id": str(record.get("template_id") or "") == template_id,
        "rule_version": str(record.get("rule_version") or "") == RETARGET_RULE_VERSION,
        "correction_version": str(record.get("correction_version") or "") == RETARGET_CORRECTION_VERSION,
        "source_joint_names_sha256": str(record.get("source_joint_names_sha256") or "") == _joint_names_sha256(joint_names),
        "status": str(record.get("status") or "") == "mapped",
    }
    stale_keys = [key for key, ok in checks.items() if not ok]
    if stale_keys:
        return {
            "state": "stale", "ok": False, "code": "retarget_mapping_stale",
            "message": "已保存的骨架映射与当前资产版本/GLB 内容/源骨集合/校正版本不一致，已失效：请重新分析并保存映射",
            "stale_fields": stale_keys,
        }
    return {"state": "current", "ok": True, "code": "ready", "message": ""}

