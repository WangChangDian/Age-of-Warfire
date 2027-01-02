"""Compose an independent mount/vehicle with up to two independently animated riders.

Rider clips are copied from the imported rider GLB rather than synthesized.
Root/hips translation channels are mapped out for seated composition and the
result is checked with real frame-by-frame Blender pose evaluation.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import traceback
from pathlib import Path
from typing import Any, Iterator

sys.dont_write_bytecode = True

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

ROOT_TRACK_BONES = ("root", "hips")
UPPER_BODY_BONES = (
    "spine", "chest", "upper_chest", "neck", "head",
    "clavicle.L", "clavicle.R", "upper_arm.L", "upper_arm.R",
    "forearm.L", "forearm.R", "hand.L", "hand.R",
)
POSITION_TOLERANCE_M = 1e-3
UPPER_BODY_ROTATION_TOLERANCE_DEG = 1.0
SEAT_ROTATION_SYNC_TOLERANCE_DEG = 1.0
WHEEL_MIN_TURN_DEG = 5.0
WHEEL_AXIS_TOLERANCE_DEG = 5.0
WHEEL_ROLL_RATIO_TOLERANCE = 0.02
WHEEL_SYNC_TOLERANCE_RATIO = 0.01
WHEEL_SYNC_MIN_TOLERANCE_DEG = 0.5
WHEEL_STEP_EPSILON_DEG = 0.05
SAMPLE_COUNT = 25
POSE_COMPOSITION_TOLERANCE_DEG = 0.5

VALID_RIDER_POSES = ("cross_saddle", "seated_elephant", "standing_chariot")
POSE_OFFSETS_DEG: dict[str, dict[str, tuple[float, float]]] = {
    "cross_saddle": {
        "thigh.L": (-25.0, -42.0),
        "thigh.R": (-25.0, 42.0),
        "shin.L": (55.0, 0.0),
        "shin.R": (55.0, 0.0),
    },
    "seated_elephant": {
        "thigh.L": (-35.0, -58.0),
        "thigh.R": (-35.0, 58.0),
        "shin.L": (78.0, 0.0),
        "shin.R": (78.0, 0.0),
    },
    "standing_chariot": {
        "thigh.L": (-4.0, -10.0),
        "thigh.R": (-4.0, 10.0),
        "shin.L": (8.0, 0.0),
        "shin.R": (8.0, 0.0),
    },
}


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python compose_mount.py -- --config <json>")
    return Path(args[1]).resolve()


def transform_matrix(spec: dict | None) -> Matrix:
    spec = spec or {}
    offset = spec.get("offset") or [0.0, 0.0, 0.0]
    rot = spec.get("rotation_deg") or spec.get("rotation") or [0.0, 0.0, 0.0]
    scale = spec.get("scale") or [1.0, 1.0, 1.0]
    rm = Euler(tuple(math.radians(float(v)) for v in rot), "XYZ").to_matrix().to_4x4()
    sm = Matrix.Diagonal((float(scale[0]), float(scale[1]), float(scale[2]), 1.0))
    return Matrix.Translation(Vector(tuple(float(v) for v in offset))) @ rm @ sm


def choose_armature(objects: list[bpy.types.Object]) -> bpy.types.Object | None:
    arms = [obj for obj in objects if obj.type == "ARMATURE"]
    return max(arms, key=lambda obj: len(obj.data.bones)) if arms else None


def clear_pose(arm: bpy.types.Object) -> None:
    for pb in arm.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)


def deactivate_action(arm: bpy.types.Object) -> None:
    if arm.animation_data is not None:
        arm.animation_data.action = None
    clear_pose(arm)


def slot_identifier_for_action(arm: bpy.types.Object, action: bpy.types.Action) -> str | None:
    try:
        ad = arm.animation_data
        if ad is not None and ad.action == action and getattr(ad, "action_slot", None) is not None:
            return str(ad.action_slot.identifier)
    except Exception:  # noqa: BLE001
        pass
    slots = list(getattr(action, "slots", []) or [])
    if slots:
        try:
            return str(slots[0].identifier)
        except Exception:  # noqa: BLE001
            return None
    return None


def activate_action(arm: bpy.types.Object, action: bpy.types.Action, slot_identifier: str | None = None) -> None:
    if arm.animation_data is None:
        arm.animation_data_create()
    clear_pose(arm)
    ad = arm.animation_data
    ad.action = action
    if hasattr(ad, "action_slot"):
        slots = list(getattr(action, "slots", []) or [])
        chosen = None
        if slot_identifier:
            chosen = next((slot for slot in slots if str(slot.identifier) == str(slot_identifier)), None)
        if chosen is None and slots:
            chosen = slots[0]
        if chosen is not None:
            ad.action_slot = chosen


def stash_action_track(arm: bpy.types.Object, action: bpy.types.Action, slot_identifier: str | None = None) -> None:
    """Expose every preserved real action to the glTF ACTIONS exporter without blending it."""
    if arm.animation_data is None:
        arm.animation_data_create()
    ad = arm.animation_data
    track = ad.nla_tracks.new()
    track.name = action.name
    start = int(math.floor(action_frame_range(action)[0]))
    strip = track.strips.new(action.name, start, action)
    if slot_identifier and hasattr(strip, "action_slot"):
        slots = list(getattr(action, "slots", []) or [])
        chosen = next((slot for slot in slots if str(slot.identifier) == str(slot_identifier)), None)
        if chosen is not None:
            strip.action_slot = chosen
    elif hasattr(strip, "action_slot"):
        slots = list(getattr(action, "slots", []) or [])
        if slots:
            strip.action_slot = slots[0]
    track.mute = True


def iter_action_fcurves(action: bpy.types.Action) -> Iterator[Any]:
    layers = getattr(action, "layers", None)
    if layers:
        for layer in layers:
            for strip in getattr(layer, "strips", []) or []:
                for bag in getattr(strip, "channelbags", []) or []:
                    for fc in getattr(bag, "fcurves", []) or []:
                        yield fc
        return
    try:
        fcurves = action.fcurves
    except Exception:  # noqa: BLE001
        return
    for fc in fcurves:
        yield fc


def action_fingerprint(action: bpy.types.Action) -> dict[str, Any]:
    records: list[Any] = []
    for fc in iter_action_fcurves(action):
        keyframes = []
        for kp in fc.keyframe_points:
            keyframes.append([
                round(float(kp.co.x), 8),
                round(float(kp.co.y), 8),
                str(kp.interpolation),
            ])
        records.append([str(fc.data_path), int(fc.array_index), keyframes])
    records.sort(key=lambda item: (item[0], item[1]))
    payload = json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return {"sha256": hashlib.sha256(payload).hexdigest(), "fcurve_count": len(records)}


def is_root_motion_location_path(path: str) -> bool:
    path = str(path)
    if path == "location":
        return True
    match = re.match(r"""^pose\.bones\[["'](.+?)["']\]\.location$""", path)
    return bool(match and match.group(1) in ROOT_TRACK_BONES)


def strip_root_motion_locations(action: bpy.types.Action) -> list[dict[str, Any]]:
    removed: list[dict[str, Any]] = []
    layers = getattr(action, "layers", None)
    if layers:
        for layer in layers:
            for strip in getattr(layer, "strips", []) or []:
                for bag in getattr(strip, "channelbags", []) or []:
                    for fc in list(getattr(bag, "fcurves", []) or []):
                        if is_root_motion_location_path(str(fc.data_path)):
                            removed.append({"path": str(fc.data_path), "index": int(fc.array_index)})
                            bag.fcurves.remove(fc)
        return removed
    try:
        fcurves = list(action.fcurves)
    except Exception:  # noqa: BLE001
        return removed
    for fc in fcurves:
        if is_root_motion_location_path(str(fc.data_path)):
            removed.append({"path": str(fc.data_path), "index": int(fc.array_index)})
            action.fcurves.remove(fc)
    return removed


def pose_bone_targets(action: bpy.types.Action) -> set[str]:
    bones: set[str] = set()
    for fc in iter_action_fcurves(action):
        match = re.match(r"""^pose\.bones\[["'](.+?)["']\]""", str(fc.data_path))
        if match:
            bones.add(match.group(1))
    return bones


def source_action_name(imported_name: str, available_hints: list[str]) -> str:
    if imported_name in available_hints:
        return imported_name
    stripped = re.sub(r"\.\d{3}$", "", imported_name)
    if stripped in available_hints:
        return stripped
    return stripped if stripped != imported_name else imported_name


def unique_clip_name(seat_id: str, source_name: str, used: set[str]) -> str:
    safe_source = re.sub(r"[^\w.\-]+", "_", source_name, flags=re.UNICODE).strip("_") or "action"
    safe_seat = re.sub(r"[^\w.\-]+", "_", seat_id, flags=re.UNICODE).strip("_") or "seat"
    base = f"rider_{safe_seat}_{safe_source}"
    candidate = base
    index = 2
    while candidate in used:
        candidate = f"{base}_{index}"
        index += 1
    used.add(candidate)
    return candidate


def action_frame_range(action: bpy.types.Action) -> tuple[float, float]:
    try:
        start, end = action.frame_range
        return float(start), float(end)
    except Exception:  # noqa: BLE001
        return 0.0, 0.0


def sample_times(start: float, end: float, count: int = SAMPLE_COUNT) -> list[float]:
    if end <= start + 1e-9 or count <= 1:
        return [start]
    span = end - start
    return [start + span * index / (count - 1) for index in range(count)]


def set_scene_frame(scene: bpy.types.Scene, frame: float) -> None:
    base = int(math.floor(frame))
    scene.frame_set(base, subframe=max(0.0, float(frame) - base))
    bpy.context.view_layer.update()


def quat_angle_deg(a: Any, b: Any) -> float:
    try:
        angle = float(a.rotation_difference(b).angle)
        if angle > math.pi:
            angle = 2.0 * math.pi - angle
        return math.degrees(max(0.0, angle))
    except Exception:  # noqa: BLE001
        return 0.0


def world_bone_pose(arm: bpy.types.Object, bone_name: str) -> tuple[Vector, Any] | None:
    pb = arm.pose.bones.get(bone_name)
    if pb is None:
        return None
    world = arm.matrix_world @ pb.matrix
    return world.translation.copy(), world.to_quaternion()


def normalize_wheel_specs(raw_wheels: Any) -> list[dict[str, Any]]:
    if raw_wheels is None:
        return []
    if not isinstance(raw_wheels, list):
        raise RuntimeError("wheels 配置必须为数组")
    specs: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_wheels):
        if isinstance(raw, str):
            item = {"bone": raw}
        elif isinstance(raw, dict):
            item = dict(raw)
        else:
            raise RuntimeError(f"第 {index + 1} 个轮轴配置格式非法")
        bone = str(item.get("bone") or "").strip()
        if not bone:
            raise RuntimeError(f"第 {index + 1} 个轮轴配置缺少 bone")
        if bone in seen:
            raise RuntimeError(f"轮轴骨骼重复配置: {bone}")
        seen.add(bone)
        side = str(item.get("side") or "").strip().upper()
        if side not in {"", "L", "R"}:
            raise RuntimeError(f"轮轴 {bone} 的 side 只能为 L/R")
        radius = 1.0
        if item.get("radius") is not None:
            try:
                radius = float(item["radius"])
            except (TypeError, ValueError) as exc:
                raise RuntimeError(f"轮轴 {bone} 的 radius 非数值") from exc
            if not math.isfinite(radius) or radius <= 0.0:
                raise RuntimeError(f"轮轴 {bone} 的 radius 必须为正数")
        specs.append({"bone": bone, "side": side, "radius": radius})
    return specs


def rider_pose_offsets(pose_name: str) -> dict[str, Quaternion]:
    pose = str(pose_name or "").strip()
    if pose not in POSE_OFFSETS_DEG:
        raise RuntimeError(f"非法骑乘姿态: {pose or '<empty>'}; allowed={list(VALID_RIDER_POSES)}")
    offsets: dict[str, Quaternion] = {}
    for bone_name, (rot_x, rot_z) in POSE_OFFSETS_DEG[pose].items():
        offsets[bone_name] = Euler(
            (math.radians(rot_x), 0.0, math.radians(rot_z)), "XYZ"
        ).to_quaternion().normalized()
    return offsets


def pose_angle_deg(quat: Quaternion) -> float:
    try:
        normalized = quat.normalized()
        w = max(-1.0, min(1.0, abs(float(normalized.w))))
        return math.degrees(2.0 * math.acos(w))
    except Exception:  # noqa: BLE001
        return 0.0


def apply_pose_to_action(action: bpy.types.Action, pose_name: str) -> dict[str, Any]:
    """Compose the selected posture into real rotation channels of a copied rider clip."""
    offsets = rider_pose_offsets(pose_name)
    fcurves = list(iter_action_fcurves(action))
    start, end = action_frame_range(action)
    sample_keys = [round(float(value), 6) for value in sample_times(start, end)]
    modified_curves = 0
    expected_samples: dict[str, list[list[float]]] = {}
    expected_angles: dict[str, list[float]] = {}
    for bone_name, offset in offsets.items():
        path = f'pose.bones["{bone_name}"].rotation_quaternion'
        curves = {int(fc.array_index): fc for fc in fcurves if str(fc.data_path) == path}
        missing = [index for index in range(4) if index not in curves]
        if missing:
            raise RuntimeError(
                f"动作 {action.name} 缺少姿态骨骼 {bone_name} 的四元数通道: {missing}"
            )
        existing_frames = {
            round(float(point.co.x), 6)
            for curve in curves.values()
            for point in curve.keyframe_points
        }
        frames = sorted(existing_frames | set(sample_keys))
        expected_by_frame: dict[float, Quaternion] = {}
        for frame in frames:
            raw_values = [float(curves[index].evaluate(frame)) for index in range(4)]
            base = Quaternion(raw_values)
            if base.magnitude <= 1e-8:
                base = Quaternion((1.0, 0.0, 0.0, 0.0))
            composed = (offset @ base.normalized()).normalized()
            if composed.w < 0.0:
                composed = Quaternion((-composed.w, -composed.x, -composed.y, -composed.z))
            expected_by_frame[frame] = composed
        for frame in frames:
            composed = expected_by_frame[frame]
            for index in range(4):
                curve = curves[index]
                existing = next(
                    (point for point in curve.keyframe_points if abs(float(point.co.x) - frame) < 1e-5),
                    None,
                )
                if existing is None:
                    existing = curve.keyframe_points.insert(frame, float(composed[index]), options={"FAST"})
                else:
                    existing.co.y = float(composed[index])
                modified_curves += 1
        for curve in curves.values():
            curve.update()
        expected_samples[bone_name] = [
            [round(float(value), 8) for value in expected_by_frame[frame]]
            for frame in sample_keys
        ]
        expected_angles[bone_name] = [
            round(pose_angle_deg(expected_by_frame[frame]), 6)
            for frame in sample_keys
        ]
    return {
        "applied": True,
        "pose": pose_name,
        "target_bones": sorted(offsets),
        "quaternions": {
            bone: [round(float(value), 8) for value in quat]
            for bone, quat in offsets.items()
        },
        "modified_curves": modified_curves,
        "sample_count": len(sample_keys),
        "expected_samples": expected_samples,
        "expected_angles_from_rest_deg": expected_angles,
    }


def evaluate_rider_pose_transform(
    scene: bpy.types.Scene,
    arm: bpy.types.Object,
    action: bpy.types.Action,
    slot_identifier: str | None,
    pose_name: str,
    pose_apply: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read evaluated pose rotations and compare every sample to the composed target."""
    offsets = rider_pose_offsets(pose_name)
    activate_action(arm, action, slot_identifier)
    start, end = action_frame_range(action)
    times = sample_times(start, end)
    expected_samples = pose_apply.get("expected_samples") if isinstance(pose_apply, dict) else None
    if expected_samples is not None:
        if not isinstance(expected_samples, dict):
            raise RuntimeError("姿态合成样本格式非法")
        for bone_name in offsets:
            values = expected_samples.get(bone_name)
            if not isinstance(values, list) or len(values) != len(times):
                raise RuntimeError(
                    f"姿态 {pose_name} 骨骼 {bone_name} 的期望样本数量不一致: "
                    f"{len(values) if isinstance(values, list) else 'null'} != {len(times)}"
                )
    evaluated: dict[str, Any] = {}
    max_angles = {bone_name: 0.0 for bone_name in offsets}
    max_quats: dict[str, Quaternion] = {}
    sample_angles: dict[str, list[float]] = {bone_name: [] for bone_name in offsets}
    composition_errors: dict[str, float] = {bone_name: 0.0 for bone_name in offsets}
    for sample_index, frame in enumerate(times):
        set_scene_frame(scene, frame)
        for bone_name in sorted(offsets):
            pb = arm.pose.bones.get(bone_name)
            if pb is None:
                raise RuntimeError(f"骑手骨架缺少姿态骨骼: {bone_name}")
            actual = pb.matrix_basis.to_quaternion().normalized()
            angle = pose_angle_deg(actual)
            sample_angles[bone_name].append(round(angle, 6))
            if angle >= max_angles[bone_name]:
                max_angles[bone_name] = angle
                max_quats[bone_name] = actual
            if expected_samples is not None:
                sample = expected_samples[bone_name][sample_index]
                if not isinstance(sample, (list, tuple)) or len(sample) != 4:
                    raise RuntimeError(
                        f"姿态 {pose_name} 骨骼 {bone_name} 的期望四元数样本格式非法: sample={sample!r}"
                    )
                try:
                    expected_values = [float(value) for value in sample]
                except (TypeError, ValueError) as exc:
                    raise RuntimeError(
                        f"姿态 {pose_name} 骨骼 {bone_name} 的期望四元数样本非数值"
                    ) from exc
                if not all(math.isfinite(value) for value in expected_values):
                    raise RuntimeError(
                        f"姿态 {pose_name} 骨骼 {bone_name} 的期望四元数样本含非有限值"
                    )
                expected_quat = Quaternion(expected_values)
                if expected_quat.magnitude <= 1e-8:
                    raise RuntimeError(
                        f"姿态 {pose_name} 骨骼 {bone_name} 的期望四元数样本为零向量"
                    )
                expected = expected_quat.normalized()
                actual_angle = float(actual.rotation_difference(expected).angle)
                if actual_angle > math.pi:
                    actual_angle = 2.0 * math.pi - actual_angle
                composition_errors[bone_name] = max(
                    composition_errors[bone_name], math.degrees(max(0.0, actual_angle))
                )
    deactivate_action(arm)
    max_composition_error = max(composition_errors.values(), default=0.0)
    if expected_samples is not None and max_composition_error > POSE_COMPOSITION_TOLERANCE_DEG:
        raise RuntimeError(
            f"姿态 {pose_name} 合成结果与期望四元数不一致: max_error={max_composition_error:.5f}°"
        )
    for bone_name in sorted(offsets):
        evaluated[bone_name] = {
            "quaternion": [round(float(value), 8) for value in max_quats[bone_name]],
            "angle_from_rest_deg": round(max_angles[bone_name], 6),
            "max_composition_error_deg": round(composition_errors[bone_name], 6),
            "sample_angles_deg": sample_angles[bone_name],
        }
    min_angle = min(max_angles.values())
    max_angle = max(max_angles.values())
    if min_angle < 1.0 or max_angle < 2.0:
        raise RuntimeError(
            f"姿态 {pose_name} 未真实改变骑手骨骼旋转: min={min_angle:.4f} max={max_angle:.4f}"
        )
    return {
        "applied": True,
        "pose": pose_name,
        "target_bones": sorted(offsets),
        "evaluated": evaluated,
        "min_angle_from_rest_deg": round(min_angle, 6),
        "max_angle_from_rest_deg": round(max_angle, 6),
        "sample_count": len(times),
        "composition_verified": expected_samples is not None,
        "max_composition_error_deg": round(max_composition_error, 6),
    }


def evaluate_rider_action(scene: bpy.types.Scene, arm: bpy.types.Object, action: bpy.types.Action, slot_identifier: str | None) -> dict[str, Any]:
    start, end = action_frame_range(action)
    times = sample_times(start, end)
    root_bones = [name for name in ROOT_TRACK_BONES if arm.pose.bones.get(name) is not None]
    upper_bones = [name for name in UPPER_BODY_BONES if arm.pose.bones.get(name) is not None]
    if not root_bones:
        raise RuntimeError("骑手骨架缺少 root/hips 骨骼，无法验证根运动")
    activate_action(arm, action, slot_identifier)
    root_positions: dict[str, list[Vector]] = {name: [] for name in root_bones}
    root_rotations: dict[str, list[Any]] = {name: [] for name in root_bones}
    upper_positions: dict[str, list[Vector]] = {name: [] for name in upper_bones}
    upper_rotations: dict[str, list[Any]] = {name: [] for name in upper_bones}
    for frame in times:
        set_scene_frame(scene, frame)
        for name in root_bones:
            pose = world_bone_pose(arm, name)
            if pose:
                root_positions[name].append(pose[0])
                root_rotations[name].append(pose[1])
        for name in upper_bones:
            pb = arm.pose.bones.get(name)
            if pb is None:
                continue
            # Evaluate the bone's own animated pose channel rather than a parent
            # root/hips transform, so root-only motion cannot masquerade as
            # preserved upper-body animation.
            basis = pb.matrix_basis.copy()
            upper_positions[name].append(basis.translation.copy())
            upper_rotations[name].append(basis.to_quaternion())
    deactivate_action(arm)

    root_report: dict[str, Any] = {}
    max_root_displacement = 0.0
    max_root_net = 0.0
    for name in root_bones:
        positions = root_positions[name]
        rotations = root_rotations[name]
        max_disp = max(((pos - positions[0]).length for pos in positions), default=0.0)
        net_disp = (positions[-1] - positions[0]).length if len(positions) > 1 else 0.0
        max_rot = max((quat_angle_deg(rotations[0], rot) for rot in rotations), default=0.0)
        max_root_displacement = max(max_root_displacement, max_disp)
        max_root_net = max(max_root_net, net_disp)
        root_report[name] = {
            "net_displacement_m": round(net_disp, 7),
            "max_displacement_m": round(max_disp, 7),
            "max_rotation_deg": round(max_rot, 5),
        }

    upper_report: dict[str, Any] = {}
    moving_bones: list[str] = []
    max_upper_deg = 0.0
    max_upper_pos = 0.0
    for name in upper_bones:
        positions = upper_positions[name]
        rotations = upper_rotations[name]
        if not positions or not rotations:
            continue
        angle_deg = max((quat_angle_deg(rotations[0], rot) for rot in rotations), default=0.0)
        pos_delta = max(((pos - positions[0]).length for pos in positions), default=0.0)
        peak_time = times[0]
        for index, rot in enumerate(rotations):
            if quat_angle_deg(rotations[0], rot) >= angle_deg - 1e-9:
                peak_time = times[index]
                break
        upper_report[name] = {
            "max_rotation_deg": round(angle_deg, 5),
            "max_position_delta_m": round(pos_delta, 7),
            "peak_time_seconds": round(peak_time / 12.0, 6),
        }
        max_upper_deg = max(max_upper_deg, angle_deg)
        max_upper_pos = max(max_upper_pos, pos_delta)
        if angle_deg > UPPER_BODY_ROTATION_TOLERANCE_DEG or pos_delta > POSITION_TOLERANCE_M:
            moving_bones.append(name)

    duplicate_root_motion = max_root_displacement > POSITION_TOLERANCE_M or max_root_net > POSITION_TOLERANCE_M
    upper_body_preserved = bool(moving_bones)
    return {
        "sampled_frames": len(times),
        "frame_range": [round(start, 6), round(end, 6)],
        "duration_seconds": round(max(0.0, end - start) / 12.0, 6),
        "root_hips": root_report,
        "root_hips_max_displacement_m": round(max_root_displacement, 7),
        "root_hips_max_net_displacement_m": round(max_root_net, 7),
        "duplicate_root_motion": duplicate_root_motion,
        "upper_body": upper_report,
        "upper_body_moving_bones": moving_bones,
        "upper_body_max_rotation_deg": round(max_upper_deg, 5),
        "upper_body_max_position_delta_m": round(max_upper_pos, 7),
        "upper_body_preserved": upper_body_preserved,
        "position_tolerance_m": POSITION_TOLERANCE_M,
        "upper_body_rotation_tolerance_deg": UPPER_BODY_ROTATION_TOLERANCE_DEG,
    }


def raw_wheel_steps(samples: list[Quaternion]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for previous, current in zip(samples, samples[1:]):
        delta = previous.rotation_difference(current)
        angle = float(delta.angle)
        axis = Vector(delta.axis)
        if angle > math.pi:
            angle = 2.0 * math.pi - angle
            axis = -axis
        angle_deg = math.degrees(max(0.0, min(math.pi, angle)))
        if not math.isfinite(angle_deg) or angle_deg < WHEEL_STEP_EPSILON_DEG or axis.length < 1e-8:
            steps.append({"angle_deg": 0.0, "axis": None})
            continue
        axis.normalize()
        steps.append({"angle_deg": angle_deg, "axis": axis})
    return steps


def analyze_wheel_steps(
    steps: list[dict[str, Any]],
    canonical_axis: Vector | None,
    *,
    sample_count: int,
) -> dict[str, Any]:
    own_axis = next((step["axis"].copy() for step in steps if step["axis"] is not None), None)
    if canonical_axis is None and own_axis is not None:
        canonical_axis = own_axis.copy()
    axis_ready = canonical_axis is not None and canonical_axis.length > 1e-8
    total_turn = 0.0
    signed_total = 0.0
    max_deviation = 0.0
    axis_consistent = axis_ready or not steps
    direction_consistent = axis_ready or not steps
    cumulative: list[float] = [0.0]
    cos_tolerance = math.cos(math.radians(WHEEL_AXIS_TOLERANCE_DEG))
    for step in steps:
        angle = float(step["angle_deg"])
        axis = step["axis"]
        if angle <= 0.0 or axis is None or not axis_ready or canonical_axis is None:
            cumulative.append(signed_total)
            continue
        dot = max(-1.0, min(1.0, float(axis.dot(canonical_axis))))
        deviation = math.degrees(math.acos(dot))
        max_deviation = max(max_deviation, deviation)
        if dot < cos_tolerance:
            axis_consistent = False
        if dot < 0.0:
            direction_consistent = False
        signed_step = angle if dot >= 0.0 else -angle
        total_turn += angle
        signed_total += signed_step
        cumulative.append(signed_total)
    if total_turn <= 0.0:
        axis_consistent = False
        direction_consistent = False
        max_deviation = 180.0
    direction = 1 if signed_total >= 0.0 else -1
    return {
        "total_turn_deg": total_turn,
        "signed_turn_deg": signed_total,
        "direction": direction,
        "axis": own_axis.copy() if own_axis is not None else Vector((0.0, 0.0, 0.0)),
        "canonical_axis": canonical_axis.copy() if canonical_axis is not None else Vector((0.0, 0.0, 0.0)),
        "axis_max_deviation_deg": max_deviation,
        "axis_consistent": axis_consistent,
        "direction_consistent": direction_consistent,
        "sample_count": sample_count,
        "step_count": len(steps),
        "cumulative": cumulative,
    }


def analyze_wheel_action(
    action_name: str,
    wheel_specs: list[dict[str, Any]],
    steps_by_bone: dict[str, list[dict[str, Any]]],
    sample_count: int,
) -> dict[str, Any]:
    errors: list[str] = []
    canonical_axis: Vector | None = None
    for spec in wheel_specs:
        for step in steps_by_bone.get(spec["bone"], []):
            if step["axis"] is not None:
                canonical_axis = step["axis"].copy()
                break
        if canonical_axis is not None:
            break
    analyses: dict[str, dict[str, Any]] = {}
    for spec in wheel_specs:
        bone = spec["bone"]
        steps = steps_by_bone.get(bone, [])
        if len(steps) + 1 != sample_count:
            errors.append(f"{bone} 采样数组长度不一致: {len(steps) + 1} != {sample_count}")
        analysis = analyze_wheel_steps(steps, canonical_axis, sample_count=sample_count)
        analyses[bone] = analysis
        if canonical_axis is None and analysis["total_turn_deg"] > 0.0:
            canonical_axis = Vector(analysis["axis"])
        if analysis["total_turn_deg"] < WHEEL_MIN_TURN_DEG:
            errors.append(
                f"{bone} 未产生足够真实旋转: action={action_name} total_turn_deg={analysis['total_turn_deg']:.5f}"
            )
        if not analysis["axis_consistent"]:
            errors.append(
                f"{bone} 旋转轴不稳定或偏离: max_deviation_deg={analysis['axis_max_deviation_deg']:.5f}"
            )
        if not analysis["direction_consistent"]:
            errors.append(f"{bone} 滚动方向发生反向或与另一轮不一致")

    ratios: dict[str, float] = {}
    expected_ratios: dict[str, float] = {}
    ratio_by_bone: dict[str, tuple[float, float]] = {}
    sync_errors: list[float] = []
    sync_tolerances: list[float] = []
    sync_ok = True
    roll_ratio_ok = True
    if wheel_specs:
        reference = wheel_specs[0]
        ref_bone = reference["bone"]
        ref_analysis = analyses[ref_bone]
        ref_total = float(ref_analysis["total_turn_deg"])
        ratio_by_bone[ref_bone] = (1.0, 1.0)
        for spec in wheel_specs[1:]:
            bone = spec["bone"]
            analysis = analyses[bone]
            key = f"{bone}|{ref_bone}"
            expected = float(reference.get("radius") or 1.0) / float(spec.get("radius") or 1.0)
            ratio = float(analysis["total_turn_deg"]) / ref_total if ref_total > 0.0 else 0.0
            ratios[key] = ratio
            expected_ratios[key] = expected
            ratio_by_bone[bone] = (ratio, expected)
            ratio_ok = ref_total > 0.0 and float(analysis["total_turn_deg"]) > 0.0 and (
                abs(ratio - expected) <= max(0.0001, abs(expected) * WHEEL_ROLL_RATIO_TOLERANCE)
            )
            if not ratio_ok:
                roll_ratio_ok = False
                errors.append(f"滚动比不合格 {key}: ratio={ratio:.6f} expected={expected:.6f}")
            ref_cumulative = ref_analysis["cumulative"]
            current_cumulative = analysis["cumulative"]
            tolerance_deg = max(WHEEL_SYNC_MIN_TOLERANCE_DEG, ref_total * WHEEL_SYNC_TOLERANCE_RATIO)
            sync_tolerances.append(tolerance_deg)
            if len(ref_cumulative) != len(current_cumulative):
                errors.append(
                    f"同步采样数组长度不一致 {key}: {len(current_cumulative)} != {len(ref_cumulative)}"
                )
                sync_ok = False
                sync_errors.append(180.0)
                continue
            max_error = max(
                (abs(current_cumulative[index] - ref_cumulative[index] * expected) for index in range(len(ref_cumulative))),
                default=0.0,
            )
            sync_errors.append(max_error)
            if max_error > tolerance_deg:
                sync_ok = False
                errors.append(
                    f"左右轮逐帧不同步 {key}: max_error_deg={max_error:.5f} tolerance={tolerance_deg:.5f}"
                )

    left_right: dict[str, Any] = {"checked": False}
    left_spec = next((spec for spec in wheel_specs if spec.get("side") == "L"), None)
    right_spec = next((spec for spec in wheel_specs if spec.get("side") == "R"), None)
    if left_spec is not None and right_spec is not None:
        left_analysis = analyses[left_spec["bone"]]
        right_analysis = analyses[right_spec["bone"]]
        expected = float(left_spec.get("radius") or 1.0) / float(right_spec.get("radius") or 1.0)
        left_total = float(left_analysis["total_turn_deg"])
        right_total = float(right_analysis["total_turn_deg"])
        pair_ratio = right_total / left_total if left_total > 0.0 else 0.0
        ratio_ok = left_total > 0.0 and right_total > 0.0 and (
            abs(pair_ratio - expected) <= max(0.0001, abs(expected) * WHEEL_ROLL_RATIO_TOLERANCE)
        )
        left_axis = left_analysis["axis"]
        right_axis = right_analysis["axis"]
        axis_ok = (
            left_axis.length > 0.5
            and right_axis.length > 0.5
            and left_axis.dot(right_axis) >= math.cos(math.radians(WHEEL_AXIS_TOLERANCE_DEG * 2.0))
        )
        direction_ok = left_analysis["signed_turn_deg"] > 0.0 and right_analysis["signed_turn_deg"] > 0.0
        left_cumulative = left_analysis["cumulative"]
        right_cumulative = right_analysis["cumulative"]
        tolerance_deg = max(WHEEL_SYNC_MIN_TOLERANCE_DEG, left_total * WHEEL_SYNC_TOLERANCE_RATIO)
        if len(left_cumulative) != len(right_cumulative):
            pair_sync_error = 180.0
            pair_sync_ok = False
        else:
            pair_sync_error = max(
                (abs(right_cumulative[index] - left_cumulative[index] * expected) for index in range(len(left_cumulative))),
                default=0.0,
            )
            pair_sync_ok = pair_sync_error <= tolerance_deg
        pair_ok = ratio_ok and axis_ok and direction_ok and pair_sync_ok
        roll_ratio_ok = roll_ratio_ok and ratio_ok
        if not pair_ok:
            errors.append(
                f"左右轮同步门禁失败: ratio={pair_ratio:.6f} expected={expected:.6f} "
                f"axis_ok={axis_ok} direction_ok={direction_ok} sync_error={pair_sync_error:.5f}"
            )
        left_right = {
            "checked": True,
            "ok": pair_ok,
            "left_bone": left_spec["bone"],
            "right_bone": right_spec["bone"],
            "same_action": True,
            "action": action_name,
            "axis_ok": axis_ok,
            "direction_ok": direction_ok,
            "roll_ratio": pair_ratio,
            "expected_roll_ratio": expected,
            "roll_ratio_ok": ratio_ok,
            "sync_max_error_deg": pair_sync_error,
            "sync_tolerance_deg": tolerance_deg,
            "sync_ok": pair_sync_ok,
        }

    wheels_report: dict[str, Any] = {}
    for spec in wheel_specs:
        bone = spec["bone"]
        analysis = analyses[bone]
        ratio, expected = ratio_by_bone.get(bone, (1.0, 1.0))
        wheels_report[bone] = {
            "bone": bone,
            "side": spec.get("side") or "",
            "action": action_name,
            "clip": action_name,
            "total_turn_deg": round(float(analysis["total_turn_deg"]), 5),
            "signed_turn_deg": round(float(analysis["signed_turn_deg"]), 5),
            "direction": int(analysis["direction"]),
            "axis": [round(float(value), 6) for value in analysis["axis"]],
            "canonical_axis": [round(float(value), 6) for value in analysis["canonical_axis"]],
            "axis_max_deviation_deg": round(float(analysis["axis_max_deviation_deg"]), 5),
            "axis_consistent": bool(analysis["axis_consistent"]),
            "direction_consistent": bool(analysis["direction_consistent"]),
            "roll_ratio": round(ratio, 6),
            "expected_roll_ratio": round(expected, 6),
            "sample_count": int(analysis["sample_count"]),
            "step_count": int(analysis["step_count"]),
        }
    axis_consistent = bool(wheels_report) and all(bool(item["axis_consistent"]) for item in wheels_report.values())
    direction_consistent = bool(wheels_report) and all(bool(item["direction_consistent"]) for item in wheels_report.values())
    sync_ok = sync_ok and bool(left_right.get("ok", True))
    sync_max_error = max(sync_errors, default=0.0)
    sync_tolerance = min(sync_tolerances, default=WHEEL_SYNC_MIN_TOLERANCE_DEG)
    return {
        "ok": not errors,
        "required": bool(wheel_specs),
        "action": action_name,
        "clip": action_name,
        "all_wheels_same_action": True,
        "sample_count": sample_count,
        "axis_space": "bone_pose",
        "axis_tolerance_deg": WHEEL_AXIS_TOLERANCE_DEG,
        "roll_ratio_tolerance": WHEEL_ROLL_RATIO_TOLERANCE,
        "sync_tolerance_deg": sync_tolerance,
        "sync_max_error_deg": sync_max_error,
        "axis_consistent": axis_consistent,
        "direction_consistent": direction_consistent,
        "roll_ratio_ok": roll_ratio_ok,
        "sync_ok": sync_ok,
        "roll_ratios": ratios,
        "expected_roll_ratios": expected_ratios,
        "left_right": left_right,
        "wheels": wheels_report,
        "errors": errors,
    }


def evaluate_mount_actions(
    scene: bpy.types.Scene,
    mount_arm: bpy.types.Object,
    mount_actions: dict[str, bpy.types.Action],
    wheel_specs: list[dict[str, Any]],
    markers: dict[str, bpy.types.Object],
    rider_arms: dict[str, bpy.types.Object],
    seat_ids: list[str],
) -> dict[str, Any]:
    wheel_bones = [spec["bone"] for spec in wheel_specs]
    action_results: dict[str, Any] = {}
    for action_name, action in mount_actions.items():
        slot_id = slot_identifier_for_action(mount_arm, action)
        start, end = action_frame_range(action)
        times = sample_times(start, end)
        activate_action(mount_arm, action, slot_id)
        wheel_samples: dict[str, list[Quaternion]] = {name: [] for name in wheel_bones}
        seat_samples: dict[str, list[Vector]] = {sid: [] for sid in seat_ids}
        seat_rotations: dict[str, list[Any]] = {sid: [] for sid in seat_ids}
        hips_samples: dict[str, list[Vector]] = {sid: [] for sid in seat_ids}
        hips_rotations: dict[str, list[Any]] = {sid: [] for sid in seat_ids}
        mount_root_positions: list[Vector] = []
        for frame in times:
            set_scene_frame(scene, frame)
            for wheel in wheel_bones:
                pb = mount_arm.pose.bones.get(wheel)
                if pb is not None:
                    wheel_samples[wheel].append(pb.matrix_basis.to_quaternion().normalized())
            for sid, marker in markers.items():
                wm = marker.matrix_world
                seat_samples[sid].append(wm.translation.copy())
                seat_rotations[sid].append(wm.to_quaternion())
                arm = rider_arms.get(sid)
                if arm is not None:
                    pose = world_bone_pose(arm, "hips")
                    if pose:
                        hips_samples[sid].append(pose[0])
                        hips_rotations[sid].append(pose[1])
            root_pose = world_bone_pose(mount_arm, "root")
            if root_pose:
                mount_root_positions.append(root_pose[0])
        deactivate_action(mount_arm)

        sample_count = len(times)
        for wheel in wheel_bones:
            if len(wheel_samples[wheel]) != sample_count:
                raise RuntimeError(
                    f"轮轴 {wheel} 采样数组长度不一致: action={action_name} "
                    f"samples={len(wheel_samples[wheel])} expected={sample_count}"
                )
        steps_by_bone = {
            wheel: raw_wheel_steps(wheel_samples[wheel])
            for wheel in wheel_bones
        }
        wheel_verification = (
            analyze_wheel_action(action_name, wheel_specs, steps_by_bone, sample_count)
            if wheel_specs
            else {
                "ok": True, "required": False, "action": action_name, "clip": action_name,
                "all_wheels_same_action": True, "sample_count": sample_count,
                "axis_space": "bone_pose", "axis_consistent": True, "direction_consistent": True,
                "roll_ratio_ok": True, "sync_ok": True, "sync_max_error_deg": 0.0,
                "sync_tolerance_deg": 0.0, "roll_ratios": {}, "expected_roll_ratios": {},
                "left_right": {"checked": False}, "wheels": {}, "errors": [],
            }
        )

        for sid in seat_ids:
            if len(seat_samples[sid]) != sample_count or len(seat_rotations[sid]) != sample_count:
                raise RuntimeError(f"座位 {sid} 采样数组长度不一致: action={action_name}")
            if len(hips_samples[sid]) != sample_count or len(hips_rotations[sid]) != sample_count:
                raise RuntimeError(
                    f"骑手 {sid} hips 采样数组长度不一致: action={action_name} "
                    f"samples={len(hips_samples[sid])}/{len(hips_rotations[sid])} expected={sample_count}"
                )
        pair_min: dict[str, float] = {}
        pair_rest: dict[str, float] = {}
        for left_index, left in enumerate(seat_ids):
            for right in seat_ids[left_index + 1:]:
                left_positions = seat_samples[left]
                right_positions = seat_samples[right]
                if len(left_positions) != len(right_positions):
                    raise RuntimeError(
                        f"乘员座位采样数组长度不一致: action={action_name} {left}={len(left_positions)} {right}={len(right_positions)}"
                    )
                distances = [
                    (left_positions[index] - right_positions[index]).length
                    for index in range(len(left_positions))
                ]
                key = f"{left}|{right}"
                pair_rest[key] = distances[0] if distances else 0.0
                pair_min[key] = min(distances) if distances else 0.0
                if pair_min[key] <= POSITION_TOLERANCE_M:
                    raise RuntimeError(
                        f"乘员座位世界变换重合: action={action_name} {key} min_distance_m={pair_min[key]}"
                    )
        follow_errors: dict[str, float] = {}
        rotation_follow_errors: dict[str, float] = {}
        seat_rotation_travel: dict[str, float] = {}
        for sid in seat_ids:
            positions = seat_samples[sid]
            hips_positions = hips_samples[sid]
            if len(positions) != len(hips_positions):
                raise RuntimeError(
                    f"骑手 {sid} 座位/hips 采样长度不一致: action={action_name} "
                    f"{len(positions)} != {len(hips_positions)}"
                )
            error = 0.0
            if positions:
                for index in range(len(positions)):
                    seat_delta = positions[index] - positions[0]
                    hips_delta = hips_positions[index] - hips_positions[0]
                    error = max(error, (hips_delta - seat_delta).length)
            if error > 0.01:
                raise RuntimeError(
                    f"骑手 {sid} 未真实跟随座位: action={action_name} follow_error_m={error:.6f}"
                )
            follow_errors[sid] = error
            rotations = seat_rotations[sid]
            hip_rotations = hips_rotations[sid]
            if len(rotations) != len(hip_rotations):
                raise RuntimeError(
                    f"骑手 {sid} 座位/hips 旋转采样长度不一致: action={action_name} "
                    f"{len(rotations)} != {len(hip_rotations)}"
                )
            rotation_error = 0.0
            rotation_travel = 0.0
            if rotations:
                rest_seat = rotations[0].normalized()
                rest_hips = hip_rotations[0].normalized()
                for index in range(len(rotations)):
                    seat_now = rotations[index].normalized()
                    hips_now = hip_rotations[index].normalized()
                    rotation_travel = max(rotation_travel, quat_angle_deg(rest_seat, seat_now))
                    # Compare world-space deltas: left-multiplying both rest
                    # orientations by the same parent turn must yield the same
                    # rotation quaternion, independent of each bone's static frame.
                    seat_delta = (seat_now @ rest_seat.inverted()).normalized()
                    hips_delta = (hips_now @ rest_hips.inverted()).normalized()
                    rotation_error = max(rotation_error, quat_angle_deg(seat_delta, hips_delta))
            if rotation_error > SEAT_ROTATION_SYNC_TOLERANCE_DEG:
                raise RuntimeError(
                    f"骑手 {sid} 未真实跟随座位转向: action={action_name} "
                    f"rotation_follow_error_deg={rotation_error:.6f}"
                )
            rotation_follow_errors[sid] = rotation_error
            seat_rotation_travel[sid] = rotation_travel

        action_results[action_name] = {
            "wheel_verification": wheel_verification,
            "wheel_rotation": wheel_verification["wheels"],
            "seat_positions": {
                sid: [[round(float(v), 6) for v in pos] for pos in samples]
                for sid, samples in seat_samples.items()
            },
            "seat_rotations": {
                sid: [[round(float(v), 6) for v in rotation_sample] for rotation_sample in rotation_samples]
                for sid, rotation_samples in seat_rotations.items()
            },
            "hips_positions": {
                sid: [[round(float(v), 6) for v in pos] for pos in samples]
                for sid, samples in hips_samples.items()
            },
            "seat_pair_min_m": {name: round(value, 7) for name, value in pair_min.items()},
            "seat_pair_rest_m": {name: round(value, 7) for name, value in pair_rest.items()},
            "seat_follow_error_m": {sid: round(value, 7) for sid, value in follow_errors.items()},
            "seat_rotation_follow_error_deg": {
                sid: round(value, 7) for sid, value in rotation_follow_errors.items()
            },
            "seat_rotation_travel_deg": {
                sid: round(value, 7) for sid, value in seat_rotation_travel.items()
            },
            "seat_travel_m": {
                sid: round(max(((pos - samples[0]).length for pos in samples), default=0.0), 7)
                for sid, samples in seat_samples.items()
            },
            "mount_root_max_displacement_m": round(
                max(((pos - mount_root_positions[0]).length for pos in mount_root_positions), default=0.0), 7
            ) if mount_root_positions else None,
            "sample_count": sample_count,
        }

    if not action_results:
        raise RuntimeError("载具 GLB 缺少可供验收的真实动作片段")

    wheel_verification: dict[str, Any]
    best_wheels: dict[str, Any] = {}
    rolling_wheel_action_checks: dict[str, Any] = {}
    if wheel_specs:
        rolling_failures: dict[str, Any] = {}
        for action_name, data in action_results.items():
            verification = data["wheel_verification"]
            reports = verification.get("wheels") or {}
            rotates = any(
                float(report.get("total_turn_deg") or 0.0) >= WHEEL_MIN_TURN_DEG
                for report in reports.values()
            )
            if not rotates:
                continue
            rolling_wheel_action_checks[action_name] = verification
            all_wheels_turn = all(
                float(reports.get(spec["bone"], {}).get("total_turn_deg") or 0.0) >= WHEEL_MIN_TURN_DEG
                for spec in wheel_specs
            )
            if verification.get("ok") is not True or not all_wheels_turn:
                rolling_failures[action_name] = verification.get("errors") or ["联合门禁未通过"]
        if rolling_failures:
            raise RuntimeError(
                "载具轮轴逐动作验收失败（每个应滚动动作都必须满足轴/方向/比例/同步）: "
                + json.dumps(rolling_failures, ensure_ascii=False)[:1600]
            )
        if not rolling_wheel_action_checks:
            failures = {
                action_name: data["wheel_verification"].get("errors") or ["联合门禁未通过"]
                for action_name, data in action_results.items()
            }
            raise RuntimeError(
                "载具轮轴联合验收失败（缺少符合最低转角的滚动动作）: "
                + json.dumps(failures, ensure_ascii=False)[:1600]
            )
        candidates = [
            (action_name, action_results[action_name])
            for action_name in rolling_wheel_action_checks
        ]
        selected_action, selected_data = max(
            candidates,
            key=lambda item: min(
                float((item[1]["wheel_verification"].get("wheels") or {}).get(spec["bone"], {}).get("total_turn_deg") or 0.0)
                for spec in wheel_specs
            ),
        )
        wheel_verification = selected_data["wheel_verification"]
        for spec in wheel_specs:
            bone = spec["bone"]
            report = dict((wheel_verification.get("wheels") or {}).get(bone) or {})
            report["action"] = selected_action
            report["clip"] = selected_action
            best_wheels[bone] = report
    else:
        selected_action = next(iter(action_results))
        wheel_verification = {
            "ok": True, "required": False, "action": "", "clip": "",
            "all_wheels_same_action": True, "sample_count": int(action_results[selected_action]["sample_count"]),
            "axis_space": "bone_pose", "axis_consistent": True, "direction_consistent": True,
            "roll_ratio_ok": True, "sync_ok": True, "sync_max_error_deg": 0.0,
            "sync_tolerance_deg": 0.0, "roll_ratios": {}, "expected_roll_ratios": {},
            "left_right": {"checked": False}, "wheels": {}, "errors": [],
        }

    seat_action = max(
        action_results.items(),
        key=lambda item: sum(float(value) for value in item[1]["seat_travel_m"].values()),
    )[0]
    chosen = action_results[seat_action]
    seat_positions = chosen["seat_positions"]
    sample_count = int(chosen["sample_count"])
    for sid in seat_ids:
        if len(seat_positions[sid]) != sample_count or len(chosen["hips_positions"][sid]) != sample_count:
            raise RuntimeError(f"座位 {sid} 最终采样数组长度不一致: action={seat_action}")
    pair_distances: dict[str, list[float]] = {}
    for left_index, left in enumerate(seat_ids):
        for right in seat_ids[left_index + 1:]:
            left_positions = seat_positions[left]
            right_positions = seat_positions[right]
            if len(left_positions) != len(right_positions):
                raise RuntimeError(f"座位采样数组长度不一致: {left}={len(left_positions)} {right}={len(right_positions)}")
            pair_distances[f"{left}|{right}"] = [
                (Vector(left_positions[index]) - Vector(right_positions[index])).length
                for index in range(len(left_positions))
            ]
    min_pair = {name: round(min(values), 7) for name, values in pair_distances.items()}
    rest_pair = {name: round(values[0], 7) for name, values in pair_distances.items()}
    for name, distance in min_pair.items():
        if distance <= POSITION_TOLERANCE_M:
            raise RuntimeError(f"乘员座位世界变换重合: {name} min_distance_m={distance}")

    seat_details: dict[str, Any] = {}
    for sid in seat_ids:
        positions = [Vector(pos) for pos in seat_positions[sid]]
        peak_index = max(range(len(positions)), key=lambda index: (positions[index] - positions[0]).length)
        marker = markers[sid]
        rotation_at_peak = chosen["seat_rotations"][sid][peak_index]
        hips_positions = [Vector(pos) for pos in chosen["hips_positions"].get(sid, [])]
        if len(hips_positions) != len(positions):
            raise RuntimeError(f"骑手 {sid} 座位/hips 长度不一致: {len(positions)} != {len(hips_positions)}")
        follow_error = 0.0
        for index in range(len(positions)):
            seat_delta = positions[index] - positions[0]
            hips_delta = hips_positions[index] - hips_positions[0]
            follow_error = max(follow_error, (hips_delta - seat_delta).length)
        if follow_error > 0.01:
            raise RuntimeError(f"骑手 {sid} 未真实跟随座位: follow_error_m={follow_error:.6f}")
        rotation_follow_error = float(chosen.get("seat_rotation_follow_error_deg", {}).get(sid, 0.0))
        max_travel_rotation = float(chosen.get("seat_rotation_travel_deg", {}).get(sid, 0.0))
        seat_action_range = action_frame_range(mount_actions[seat_action])
        seat_details[sid] = {
            "marker_path": marker.name,
            "rest_world": [round(float(v), 6) for v in positions[0]],
            "rest_rotation_quaternion": [round(float(v), 6) for v in chosen["seat_rotations"][sid][0]],
            "peak_time_frame": round(
                seat_action_range[0] + (seat_action_range[1] - seat_action_range[0])
                * peak_index / max(1, len(positions) - 1),
                4,
            ),
            "max_travel_world": [round(float(v), 6) for v in positions[peak_index]],
            "max_travel_rotation_quaternion": [round(float(v), 6) for v in rotation_at_peak],
            "max_travel_rotation_deg": round(max_travel_rotation, 5),
            "max_travel_m": round((positions[peak_index] - positions[0]).length, 7),
            "hips_follow_error_m": round(follow_error, 7),
            "hips_rotation_follow_error_deg": round(rotation_follow_error, 7),
        }
    return {
        "wheel_rotation_deg": best_wheels,
        "wheel_verification": wheel_verification,
        "rolling_wheel_action_checks": rolling_wheel_action_checks,
        "seat_verification": {
            "action": seat_action,
            "sample_count": sample_count,
            "pair_distance_rest_m": rest_pair,
            "pair_distance_min_m": min_pair,
            "seats": seat_details,
            "all_actions_checked": sorted(action_results),
            "action_checks": {
                name: {
                    "pair_distance_min_m": data["seat_pair_min_m"],
                    "action_follow_error_m": data["seat_follow_error_m"],
                    "sample_count": data["sample_count"],
                }
                for name, data in action_results.items()
            },
        },
        "action_details": {
            name: {
                "seat_travel_m": data["seat_travel_m"],
                "seat_rotation_travel_deg": data["seat_rotation_travel_deg"],
                "seat_rotation_follow_error_deg": data["seat_rotation_follow_error_deg"],
                "seat_pair_min_m": data["seat_pair_min_m"],
                "seat_follow_error_m": data["seat_follow_error_m"],
                "mount_root_max_displacement_m": data["mount_root_max_displacement_m"],
                "wheel_rotation": data["wheel_rotation"],
                "wheel_verification": data["wheel_verification"],
                "sample_count": data["sample_count"],
            }
            for name, data in action_results.items()
        },
    }


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict[str, Any] = {"ok": False, "tool": "blender_compose_mount", "blender_version": bpy.app.version_string}
    try:
        mount_glb = Path(cfg["mount_glb"]).resolve()
        output_glb = Path(cfg["output_glb"]).resolve()
        output_glb.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.render.fps = 12
        bpy.ops.import_scene.gltf(filepath=str(mount_glb))
        mount_objects = list(scene.objects)
        mount_arm = choose_armature(mount_objects)
        if mount_arm is None:
            raise RuntimeError("载具/坐骑 GLB 缺少骨架")
        mount_actions = {action.name: action for action in bpy.data.actions}
        mount_action_names = list(mount_actions.keys())
        mount_bones = [bone.name for bone in mount_arm.data.bones]
        wheel_specs = normalize_wheel_specs(cfg.get("wheels") or [])
        wheel_bones = [spec["bone"] for spec in wheel_specs]
        mount_type = str(cfg.get("mount_type") or "").strip().lower()
        asset_kind = str(cfg.get("asset_kind") or "").strip().lower()
        if (mount_type in {"vehicle", "chariot"} or asset_kind in {"vehicle", "chariot"}) and not wheel_specs:
            raise RuntimeError("vehicle/chariot 必须提供非空 wheels，空轮轴配置禁止进入组合门禁")
        deactivate_action(mount_arm)
        scene.frame_set(0)
        bpy.context.view_layer.update()

        seat_defs = {str(seat["id"]): seat for seat in (cfg.get("seats") or [])}
        riders_cfg = cfg.get("riders") or []
        if len(riders_cfg) > 2:
            raise RuntimeError("组合最多允许 2 名乘员")

        placed_internal: list[dict[str, Any]] = []
        markers: dict[str, bpy.types.Object] = {}
        used_seats: set[str] = set()
        used_clip_names: set[str] = set()

        for rider_cfg in riders_cfg:
            seat_id = str(rider_cfg["seat_id"])
            if seat_id in used_seats:
                raise RuntimeError(f"座位重复占用: {seat_id}")
            if seat_id not in seat_defs:
                raise RuntimeError(f"载具不存在座位: {seat_id}")
            seat = seat_defs[seat_id]
            pose_name = str(rider_cfg.get("pose") or seat.get("pose") or "cross_saddle").strip()
            pose_offsets = rider_pose_offsets(pose_name)
            used_seats.add(seat_id)
            seat_bone_name = str(seat.get("bone") or "spine")
            seat_bone = mount_arm.data.bones.get(seat_bone_name)
            if seat_bone is None:
                raise RuntimeError(f"座位 {seat_id} 需要缺失骨骼: {seat_bone_name}")
            seat_local = transform_matrix(seat)
            seat_world = mount_arm.matrix_world @ seat_bone.matrix_local @ seat_local

            rider_glb = Path(rider_cfg["rider_glb"]).resolve()
            before_objects = set(scene.objects)
            before_actions = set(bpy.data.actions)
            bpy.ops.import_scene.gltf(filepath=str(rider_glb))
            new_objects = [obj for obj in scene.objects if obj not in before_objects]
            rider_arm = choose_armature(new_objects)
            if rider_arm is None:
                raise RuntimeError(f"骑手 GLB 缺少骨架: {rider_glb}")
            imported_actions = [action for action in bpy.data.actions if action not in before_actions]
            if not imported_actions:
                raise RuntimeError(f"骑手 GLB 缺少真实动作片段: {rider_glb}")
            available_hints = [str(item) for item in (rider_cfg.get("available_actions") or [])]
            action_pairs = [(action, source_action_name(action.name, available_hints)) for action in imported_actions]
            available_actions = [source for _, source in action_pairs]
            requested_action = str(rider_cfg.get("action") or "")
            if not requested_action:
                raise RuntimeError("骑手配置缺少 action")
            selected_pair = next((pair for pair in action_pairs if pair[1] == requested_action), None)
            if selected_pair is None:
                raise RuntimeError(
                    f"骑手 {seat_id} 请求的动作不可用: requested={requested_action} available={available_actions}"
                )
            selected_imported, _ = selected_pair
            selected_slot_id = slot_identifier_for_action(rider_arm, selected_imported)
            selected_source_fingerprint = action_fingerprint(selected_imported)
            selected_source_targets = pose_bone_targets(selected_imported)
            missing_targets = sorted(name for name in selected_source_targets if rider_arm.pose.bones.get(name) is None)
            if missing_targets:
                raise RuntimeError(
                    f"骑手动作与骨架不兼容: action={requested_action} missing_bones={missing_targets}"
                )
            if selected_source_fingerprint["fcurve_count"] == 0:
                raise RuntimeError(f"骑手动作没有关键帧数据: {requested_action}")
            missing_pose_bones = sorted(
                bone_name for bone_name in pose_offsets
                if rider_arm.pose.bones.get(bone_name) is None
            )
            if missing_pose_bones:
                raise RuntimeError(
                    f"骑手 {seat_id} 姿态 {pose_name} 需要缺失骨骼: {missing_pose_bones}"
                )

            mapped_actions: list[dict[str, Any]] = []
            mapped_by_source: dict[str, tuple[bpy.types.Action, str | None]] = {}
            pose_applications: dict[str, dict[str, Any]] = {}
            if rider_arm.animation_data is not None:
                rider_arm.animation_data.action = None
            for imported, source_name in action_pairs:
                before_copy = action_fingerprint(imported)
                copied = imported.copy()
                copied.name = unique_clip_name(seat_id, source_name, used_clip_names)
                copied.use_fake_user = True
                after_copy = action_fingerprint(copied)
                if after_copy["sha256"] != before_copy["sha256"]:
                    raise RuntimeError(f"真实动作复制数据不一致: source={source_name}")
                slot_id = slot_identifier_for_action(rider_arm, imported)
                removed_channels = strip_root_motion_locations(copied)
                residual_root_channels = sum(
                    1 for fc in iter_action_fcurves(copied)
                    if is_root_motion_location_path(str(fc.data_path))
                )
                pose_apply = apply_pose_to_action(copied, pose_name)
                pose_check = evaluate_rider_pose_transform(
                    scene, rider_arm, copied, slot_id, pose_name, pose_apply=pose_apply
                )
                pose_applications[source_name] = pose_apply
                mapped_fingerprint = action_fingerprint(copied)
                stash_action_track(rider_arm, copied, slot_id)
                mapped_by_source[source_name] = (copied, slot_id)
                mapped_actions.append({
                    "source_action": source_name,
                    "exported_action": copied.name,
                    "source_fingerprint": before_copy,
                    "copied_fingerprint": after_copy,
                    "mapped_fingerprint": mapped_fingerprint,
                    "copy_verified": True,
                    "root_motion_channels_removed": len(removed_channels),
                    "residual_root_motion_channels": residual_root_channels,
                    "removed_root_motion_paths": removed_channels,
                    "frame_range": [round(v, 6) for v in action_frame_range(copied)],
                    "pose_bone_targets": sorted(pose_bone_targets(copied)),
                    "pose_applied": True,
                    "pose": pose_name,
                    "pose_transform_bones": pose_apply["target_bones"],
                    "pose_modified_curves": int(pose_apply["modified_curves"]),
                    "pose_expected_samples_deg": pose_apply.get("expected_angles_from_rest_deg") or {},
                    "pose_verification": {
                        "composition_verified": bool(pose_check.get("composition_verified")),
                        "max_composition_error_deg": float(pose_check.get("max_composition_error_deg") or 0.0),
                        "sample_count": int(pose_check.get("sample_count") or 0),
                    },
                })
            # Keep the untouched imported actions in the editable .blend as named
            # source archives; only the mapped copies are exported to glTF.
            for imported, source_name in action_pairs:
                archive_base = f"source__rider_{seat_id}__{source_name}"
                archive_name = archive_base
                archive_index = 2
                while bpy.data.actions.get(archive_name) not in {None, imported}:
                    archive_name = f"{archive_base}_{archive_index}"
                    archive_index += 1
                imported.use_fake_user = True
                imported.name = archive_name
                # Detach the archived source action from the armature slots so the
                # glTF ACTIONS exporter cannot emit an unfiltered raw clip (which
                # may still contain root motion). Its real keyframes stay intact
                # in the editable .blend as source provenance.
                slots = list(getattr(imported, "slots", []) or [])
                for slot in slots:
                    try:
                        imported.slots.remove(slot)
                    except Exception:  # noqa: BLE001
                        pass
                for item in mapped_actions:
                    if item["source_action"] == source_name:
                        item["source_archive_action"] = archive_name
                        item["source_archive_slot_detached"] = True

            selected_mapped, selected_slot = mapped_by_source[requested_action]
            selected_meta = next(item for item in mapped_actions if item["source_action"] == requested_action)
            selected_pose_apply = pose_applications.get(requested_action) or {}
            activate_action(rider_arm, selected_mapped, selected_slot or selected_slot_id)

            hips = rider_arm.data.bones.get("hips")
            if hips is None:
                raise RuntimeError(f"骑手 {seat_id} 骨架缺少 hips")
            hips_local = hips.head_local.copy()
            rotation = mount_arm.matrix_world.to_quaternion()
            new_matrix = mount_arm.matrix_world.copy()
            new_matrix.translation = seat_world.translation - (rotation @ hips_local)
            rider_arm.parent = mount_arm
            rider_arm.parent_type = "BONE"
            rider_arm.parent_bone = seat_bone_name
            rider_arm.matrix_world = new_matrix
            rider_arm["was_seat_id"] = seat_id
            rider_arm["was_root_motion_suppressed"] = True
            rider_arm["was_role"] = "rider"
            rider_arm["was_weapon_root_motion_channels"] = 0
            rider_arm["was_source_action"] = requested_action
            rider_arm["was_action_clip"] = selected_mapped.name
            for mesh in [obj for obj in new_objects if obj.type == "MESH"]:
                mesh["was_rider_seat"] = seat_id

            marker = bpy.data.objects.new(f"WAS_SEAT_{seat_id}", None)
            scene.collection.objects.link(marker)
            marker.empty_display_type = "ARROWS"
            marker.empty_display_size = 0.25
            marker.parent = mount_arm
            marker.parent_type = "BONE"
            marker.parent_bone = seat_bone_name
            marker.matrix_world = seat_world.copy()
            marker["was_seat_id"] = seat_id
            marker["was_root_motion_suppressed"] = True
            markers[seat_id] = marker
            bpy.context.view_layer.update()

            placed_internal.append({
                "seat_id": seat_id,
                "seat_bone": seat_bone_name,
                "seat_world": seat_world.copy(),
                "rider_glb": rider_glb,
                "rider_arm": rider_arm,
                "rider_arm_name": rider_arm.name,
                "hips_name": "hips",
                "hips_rest_local": hips_local.copy(),
                "available_actions": available_actions,
                "source_action": requested_action,
                "exported_action": selected_mapped.name,
                "selected_action": selected_mapped,
                "selected_slot": selected_slot or selected_slot_id,
                "pose": pose_name,
                "pose_offsets": {name: [round(float(v), 8) for v in quat] for name, quat in pose_offsets.items()},
                "pose_apply": selected_pose_apply,
                "rider_bones": len(rider_arm.data.bones),
                "mapped_actions": mapped_actions,
                "selected_meta": selected_meta,
            })

        for wheel in wheel_bones:
            if wheel not in mount_bones:
                raise RuntimeError(f"车辆缺少轮轴骨骼: {wheel}")

        # Measure each rider's real selected action with every mount/rider action cleared.
        deactivate_action(mount_arm)
        for internal in placed_internal:
            deactivate_action(internal["rider_arm"])
        scene.frame_set(0)
        bpy.context.view_layer.update()

        placed_reports: list[dict[str, Any]] = []
        for internal in placed_internal:
            arm = internal["rider_arm"]
            marker = markers[internal["seat_id"]]
            seat_translation = marker.matrix_world.translation.copy()
            seat_rotation = marker.matrix_world.to_quaternion()
            rest_pose = world_bone_pose(arm, "hips")
            rest_hips_pos = rest_pose[0] if rest_pose else Vector((0.0, 0.0, 0.0))
            rest_offset_m = (rest_hips_pos - seat_translation).length
            pose_transform = evaluate_rider_pose_transform(
                scene, arm, internal["selected_action"], internal["selected_slot"], internal["pose"],
                pose_apply=internal.get("pose_apply"),
            )
            eval_result = evaluate_rider_action(scene, arm, internal["selected_action"], internal["selected_slot"])
            duplicate_root = bool(eval_result["duplicate_root_motion"])
            upper_body_preserved = bool(eval_result["upper_body_preserved"])
            selected_residual_channels = int(internal["selected_meta"].get("residual_root_motion_channels") or 0)
            if selected_residual_channels != 0:
                raise RuntimeError(
                    f"骑手 {internal['seat_id']} 映射后仍残留 root/hips 位移通道: {selected_residual_channels}"
                )
            if duplicate_root:
                raise RuntimeError(
                    f"骑手 {internal['seat_id']} 根运动评估失败: root/hips_max_displacement_m="
                    f"{eval_result['root_hips_max_displacement_m']}"
                )
            if not upper_body_preserved:
                raise RuntimeError(
                    f"骑手 {internal['seat_id']} 真实动作未驱动上身骨骼: action={internal['source_action']} "
                    f"upper_body_max_rotation_deg={eval_result['upper_body_max_rotation_deg']}"
                )
            mapped_removed = sum(int(item["root_motion_channels_removed"]) for item in internal["mapped_actions"])
            selected_meta = internal["selected_meta"]
            report_item = {
                "seat_id": internal["seat_id"],
                "seat_bone": internal["seat_bone"],
                "seat_world": [round(float(v), 6) for v in seat_translation],
                "seat_rotation_quaternion": [round(float(v), 6) for v in seat_rotation],
                "rider_glb": str(internal["rider_glb"]),
                "rider_armature": internal["rider_arm_name"],
                "rider_hips_rest_world": [round(float(v), 6) for v in rest_hips_pos],
                "seat_hips_rest_distance_m": round(rest_offset_m, 7),
                "rider_bones": internal["rider_bones"],
                "available_actions": internal["available_actions"],
                "original_actions": internal["available_actions"],
                "source_action": internal["source_action"],
                "requested_action": internal["source_action"],
                "action": internal["exported_action"],
                "pose": internal["pose"],
                "pose_transform_applied": bool(pose_transform.get("applied")),
                "pose_transform": pose_transform,
                "mapped_actions": internal["mapped_actions"],
                "source_action_fingerprint": selected_meta["source_fingerprint"],
                "copied_action_fingerprint": selected_meta["copied_fingerprint"],
                "mapped_action_fingerprint": selected_meta["mapped_fingerprint"],
                "copy_verified": True,
                "root_motion_channels_removed": int(selected_meta["root_motion_channels_removed"]),
                "root_motion_channels_removed_total": mapped_removed,
                "root_motion_channels_removed_paths": selected_meta["removed_root_motion_paths"],
                "root_motion_channels": selected_residual_channels,
                "root_motion_suppressed": not duplicate_root,
                "duplicate_root_motion": duplicate_root,
                "root_motion_evaluation": eval_result,
                "upper_body_preserved": upper_body_preserved,
                **{
                    key: eval_result[key]
                    for key in (
                        "sampled_frames", "frame_range", "duration_seconds", "upper_body",
                        "upper_body_moving_bones", "upper_body_max_rotation_deg",
                    )
                },
            }
            placed_reports.append(report_item)

        # Evaluate the mount's real actions for wheel rotation and seat transforms.
        mount_eval = evaluate_mount_actions(
            scene, mount_arm, mount_actions, wheel_specs, markers,
            {internal["seat_id"]: internal["rider_arm"] for internal in placed_internal},
            sorted(used_seats),
        )

        # Restore representative actions for deterministic export and editable blend output.
        if mount_action_names:
            first_mount = mount_actions[mount_action_names[0]]
            activate_action(mount_arm, first_mount, slot_identifier_for_action(mount_arm, first_mount))
        for internal in placed_internal:
            activate_action(internal["rider_arm"], internal["selected_action"], internal["selected_slot"])
        scene.frame_set(0)
        bpy.context.view_layer.update()

        # A composed vehicle/quadruped plus rider is a multi-armature asset.
        # Never export a single armature's was_bone_rest as if it covered every
        # skin in the combined GLB; partial multi-skin coverage is invalid.
        for obj in scene.objects:
            if "was_bone_rest" in obj:
                del obj["was_bone_rest"]
            if "was_bone_rest_schema_version" in obj:
                del obj["was_bone_rest_schema_version"]

        if cfg.get("source_blend"):
            bpy.ops.wm.save_as_mainfile(filepath=str(Path(cfg["source_blend"]).resolve()), check_existing=False)
        bpy.ops.export_scene.gltf(
            filepath=str(output_glb), export_format="GLB", export_skins=True, export_animations=True,
            export_animation_mode="ACTIONS", export_nla_strips=True, export_normals=True,
            export_materials="EXPORT", export_extras=True,
        )
        if not output_glb.is_file() or output_glb.stat().st_size == 0:
            raise RuntimeError("Blender 未生成组合 GLB")
        seat_positions_rest = [tuple(item["seat_world"]) for item in placed_reports]
        duplicate_seat_used = len(set(seat_positions_rest)) != len(seat_positions_rest)
        report.update({
            "ok": True,
            "terminal_output": True,
            "derivation_allowed": False,
            "derivation_policy": "composed_multi_armature_terminal",
            "rest_metadata_status": "missing",
            "output_glb": str(output_glb),
            "mount_glb": str(mount_glb),
            "mount_version": cfg.get("mount_version"),
            "mount_armature": mount_arm.name,
            "mount_bones": mount_bones,
            "mount_actions": mount_action_names,
            "riders": placed_reports,
            "rider_count": len(placed_reports),
            "seat_ids": sorted(used_seats),
            "wheel_bones": wheel_bones,
            "wheel_rotation_deg": mount_eval["wheel_rotation_deg"],
            "wheel_verification": mount_eval["wheel_verification"],
            "rolling_wheel_action_checks": mount_eval["rolling_wheel_action_checks"],
            "seat_verification": mount_eval["seat_verification"],
            "mount_action_details": mount_eval["action_details"],
            "duplicate_seat_used": duplicate_seat_used or bool(mount_eval["seat_verification"]["pair_distance_min_m"] and min(mount_eval["seat_verification"]["pair_distance_min_m"].values()) <= POSITION_TOLERANCE_M),
            "root_motion_suppressed": all(item["root_motion_suppressed"] for item in placed_reports),
            "duplicate_root_motion": any(item["duplicate_root_motion"] for item in placed_reports),
            "root_motion_channels": sum(int(item["root_motion_channels"]) for item in placed_reports),
            "root_motion_channels_removed": sum(item["root_motion_channels_removed_total"] for item in placed_reports),
            "limitations": list(cfg.get("limitations") or []),
        })
    except Exception as exc:  # noqa: BLE001
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-4000:]})
        print("WAS_BLENDER_COMPOSE_ERROR", str(exc), flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BLENDER_COMPOSE_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
