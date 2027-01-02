"""Blender 5.x background adapter: apply/replace standard humanoid action clips.

Input is a rigged GLB; the adapter never mutates the source file. It creates
keyframed actions on the existing armature, preserves existing clips according
to policy, verifies each generated clip moves a bone, saves an optional .blend,
and exports a GLB containing all compatible actions.
"""
from __future__ import annotations

import copy
import json
import math
import re
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True

import bpy
from mathutils import Euler, Matrix, Vector

BACKEND_DIR = str(Path(__file__).resolve().parents[2])
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from warfire_asset_studio.rest_contract import (  # noqa: E402
    REST_SCHEMA_VERSION,
    record_sha256,
    refresh_record_hashes,
    validate_rest_record,
)


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python apply_actions.py -- --config <json>")
    return Path(args[1]).resolve()


def choose_armature() -> bpy.types.Object:
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    if not arms:
        raise RuntimeError("输入 GLB 没有骨架，不能应用动作")
    return max(arms, key=lambda o: len(o.data.bones))


def transform_matrix(transform: dict | None) -> Matrix:
    transform = transform or {}
    offset = transform.get("offset") or transform.get("location") or [0.0, 0.0, 0.0]
    rot = transform.get("rotation_deg") or transform.get("rotation") or [0.0, 0.0, 0.0]
    scale = transform.get("scale") or [1.0, 1.0, 1.0]
    if len(offset) != 3 or len(rot) != 3 or len(scale) != 3:
        raise ValueError("挂点变换必须包含 3 分量 offset/rotation/scale")
    rotation = Euler(tuple(math.radians(float(v)) for v in rot), "XYZ").to_matrix().to_4x4()
    scaling = Matrix.Diagonal((float(scale[0]), float(scale[1]), float(scale[2]), 1.0))
    return Matrix.Translation(Vector(tuple(float(v) for v in offset))) @ rotation @ scaling


def matrix_from_flat(values) -> Matrix:
    try:
        flat = [float(v) for v in values]
    except Exception:
        return Matrix.Identity(4)
    if len(flat) != 16 or any(not math.isfinite(v) for v in flat):
        return Matrix.Identity(4)
    return Matrix([flat[row * 4 : row * 4 + 4] for row in range(4)])


def stable_bone_name(prefix: str, value: str, used: set[str]) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", value).strip("_") or "item"
    candidate = f"{prefix}_{cleaned}"[:58]
    if candidate not in used:
        used.add(candidate)
        return candidate
    index = 2
    while f"{candidate}_{index}" in used:
        index += 1
    final = f"{candidate}_{index}"
    used.add(final)
    return final


def local_point_to_gltf(point: Vector) -> list[float]:
    return [round(float(point.x), 6), round(float(point.z), 6), round(float(-point.y), 6)]


def local_axes_to_gltf(bone: bpy.types.Bone) -> list[list[float]]:
    matrix = bone.matrix_local.to_3x3()
    result: list[list[float]] = []
    for column in range(3):
        vector = matrix.col[column]
        result.append([round(float(vector.x), 8), round(float(vector.z), 8), round(float(-vector.y), 8)])
    return result


def record_rest_helpers(arm: bpy.types.Object, helpers: list[dict]) -> dict | None:
    """Add action-only baking helper roots to the authoritative rest record.

    The helper bones become real skin joints in the exported GLB, so leaving the
    input v2 record unchanged would make joint coverage stale.  Existing
    joints/bones are preserved byte-for-byte in structure; only helper roots are
    appended and both content hashes are refreshed.
    """
    raw = arm.get("was_bone_rest")
    if raw is None:
        if helpers:
            raise RuntimeError("动作烘焙添加辅助骨前缺少 was_bone_rest v2 权威记录")
        return None
    try:
        record = json.loads(raw) if isinstance(raw, str) else copy.deepcopy(raw)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"was_bone_rest 元数据无法解析: {exc}") from exc
    if not isinstance(record, dict):
        raise RuntimeError("was_bone_rest 元数据必须为对象")
    errors = validate_rest_record(record)
    if errors:
        raise RuntimeError("was_bone_rest 元数据无效，拒绝追加动作辅助骨: " + "; ".join(errors[:10]))
    for binding in helpers:
        name = str(binding.get("helper") or "")
        bone = arm.data.bones.get(name)
        if not name or bone is None:
            raise RuntimeError(f"动作辅助骨不存在: {name!r}")
        if name in record.get("bones", {}):
            raise RuntimeError(f"动作辅助骨与既有骨骼重名: {name}")
        head = local_point_to_gltf(bone.head_local)
        tail = local_point_to_gltf(bone.tail_local)
        head_joint = f"joint.{name}.head"
        tail_joint = f"joint.{name}.tail"
        if head_joint in record.get("joints", {}) or tail_joint in record.get("joints", {}) or head_joint == tail_joint:
            raise RuntimeError(f"动作辅助骨 joint ID 冲突: {name}")
        record.setdefault("joints", {})[head_joint] = head
        record.setdefault("joints", {})[tail_joint] = tail
        record.setdefault("bones", {})[name] = {
            "id": name,
            "parent": None,
            "head_joint": head_joint,
            "tail_joint": tail_joint,
            "head": head,
            "tail": tail,
            "parent_connection": {"type": "root"},
            "tail_source": "authored",
            "axes": local_axes_to_gltf(bone),
        }
    refresh_record_hashes(record)
    errors = validate_rest_record(record)
    if errors:
        raise RuntimeError("动作辅助骨追加后的 rest record 无效: " + "; ".join(errors[:10]))
    arm["was_bone_rest"] = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    arm["was_bone_rest_schema_version"] = REST_SCHEMA_VERSION
    return record


def collect_switch_events(actions: list[dict]) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = {}
    for spec in actions:
        action_id = str(spec.get("id") or "")
        events = []
        for event in spec.get("events") or []:
            if isinstance(event, dict) and event.get("type") == "socket_switch":
                events.append(event)
        if events:
            result[action_id] = events
    return result


def create_switch_helpers(
    arm: bpy.types.Object,
    scene: bpy.types.Scene,
    socket_map: dict[str, dict],
    switches_by_action: dict[str, list[dict]],
) -> list[dict]:
    switch_sources = {
        str(event.get("from") or "")
        for events in switches_by_action.values()
        for event in events
    }
    if not switch_sources:
        return []
    equipment = [
        obj for obj in scene.objects
        if obj.type == "MESH" and str(obj.get("was_equipment_slot") or "") in switch_sources
    ]
    if not equipment:
        return []
    used_names = {bone.name for bone in arm.data.bones}
    bindings: list[dict] = []
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for obj in equipment:
            from_slot = str(obj.get("was_equipment_slot") or "")
            if from_slot not in socket_map:
                raise RuntimeError(f"装备挂点 {from_slot} 不在挂点配置中")
            equipment_id = str(obj.get("was_equipment_id") or obj.name)
            helper_name = stable_bone_name("WAS_Bake", f"{from_slot}_{equipment_id.split('.')[-1]}", used_names)
            edit_bone = arm.data.edit_bones.new(helper_name)
            edit_bone.head = (0.0, 0.0, 0.0)
            edit_bone.tail = (0.0, 0.1, 0.0)
            edit_bone.roll = 0.0
            edit_bone.use_deform = True
            bindings.append({
                "object": obj.name,
                "equipment_id": equipment_id,
                "from_slot": from_slot,
                "helper": helper_name,
            })
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    for binding in bindings:
        obj = scene.objects.get(binding["object"])
        if obj is None:
            raise RuntimeError(f"装备对象丢失: {binding['object']}")
        helper_name = binding["helper"]
        helper_rest = arm.data.bones[helper_name].matrix_local.copy()
        from_socket = socket_map[binding["from_slot"]]
        from_bone_name = str(from_socket.get("bone") or "")
        if from_bone_name not in arm.data.bones:
            raise RuntimeError(f"挂点 {binding['from_slot']} 的骨骼 {from_bone_name} 不存在")
        raw_extra = obj.get("was_equipment_extra_matrix")
        if raw_extra is None:
            raise RuntimeError(
                f"装备 {binding['equipment_id']} 缺少握持/挂点修正元数据；请重新执行装备装配后再烘焙收剑动作"
            )
        extra = matrix_from_flat(raw_extra)
        l_from = transform_matrix(from_socket.get("local_transform")) @ extra
        # Reweight the rigid equipment mesh to the helper bone. The helper is
        # keyed to follow the original socket for ordinary clips and to
        # transition to the target socket only during its switch event.
        for group in list(obj.vertex_groups):
            obj.vertex_groups.remove(group)
        group = obj.vertex_groups.new(name=helper_name)
        group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        binding.update({
            "helper_rest": helper_rest,
            "from_bone": from_bone_name,
            "from_rest": arm.data.bones[from_bone_name].matrix_local.copy(),
            "l_from": l_from,
            "_extra_matrix": extra.copy(),
        })
    bpy.context.view_layer.update()
    return bindings


def blend_matrices(first: Matrix, second: Matrix, factor: float) -> Matrix:
    t = max(0.0, min(1.0, factor))
    smooth = t * t * (3.0 - 2.0 * t)
    a_loc, a_rot, a_scale = first.decompose()
    b_loc, b_rot, b_scale = second.decompose()
    loc = a_loc.lerp(b_loc, smooth)
    rot = a_rot.slerp(b_rot, smooth)
    scale = a_scale.lerp(b_scale, smooth)
    return Matrix.LocRotScale(loc, rot, scale)


def matrix_difference(first: Matrix, second: Matrix) -> float:
    return max(abs(float(first[row][column] - second[row][column])) for row in range(4) for column in range(4))


def action_fcurves(action: bpy.types.Action) -> list:
    curves: list = []
    seen: set[int] = set()

    def collect(candidate) -> None:
        if candidate is None or id(candidate) in seen:
            return
        seen.add(id(candidate))
        curves.append(candidate)

    if hasattr(action, "layers"):
        for layer in getattr(action, "layers", []) or []:
            for strip in getattr(layer, "strips", []) or []:
                for slot in getattr(action, "slots", []) or []:
                    try:
                        channelbag = strip.channelbag(slot)
                    except Exception:
                        channelbag = None
                    if channelbag is not None:
                        for fcurve in getattr(channelbag, "fcurves", []) or []:
                            collect(fcurve)
    if not curves and hasattr(action, "fcurves"):
        try:
            for fcurve in action.fcurves:
                collect(fcurve)
        except Exception:
            pass
    return curves


def action_fcurve_paths(action: bpy.types.Action) -> set[str]:
    return {fcurve.data_path for fcurve in action_fcurves(action)}


def rescale_action_timebase(action: bpy.types.Action, scale: float) -> dict:
    """Retarget an imported action to the export scene fps without changing time in seconds."""
    curves = action_fcurves(action)
    if abs(scale - 1.0) <= 1e-9:
        return {"fcurves": len(curves), "keyframes": 0, "scale": scale}
    keyframes = 0
    for fcurve in curves:
        for point in fcurve.keyframe_points:
            point.co.x *= scale
            point.handle_left.x *= scale
            point.handle_right.x *= scale
            keyframes += 1
        fcurve.update()
    return {"fcurves": len(curves), "keyframes": keyframes, "scale": scale}


def prepare_pose_rotation_modes(arm: bpy.types.Object, action: bpy.types.Action) -> None:
    """Apply the action's actual rotation channel modes before evaluation/export."""
    paths = action_fcurve_paths(action)
    for pose_bone in arm.pose.bones:
        prefix = f'pose.bones["{pose_bone.name}"]'
        if f"{prefix}.rotation_euler" in paths:
            mode = "XYZ"
        elif f"{prefix}.rotation_quaternion" in paths:
            mode = "QUATERNION"
        else:
            # Missing rotation channels are emitted as explicit quaternion rest
            # keys for self-contained glTF export.
            mode = "QUATERNION"
        pose_bone.rotation_mode = mode


def stabilize_actions_for_export(arm: bpy.types.Object, scene: bpy.types.Scene) -> dict:
    """Give every action explicit rest keys for channels it does not animate.

    Blender's glTF action exporter may sample a bone left over from the
    previously evaluated action when the next clip has no F-curve for that
    bone. Explicit rest keys make every clip self-contained and deterministic.
    """
    actions = list(bpy.data.actions)
    inserted = 0
    for action in actions:
        assign_action(arm, action)
        prepare_pose_rotation_modes(arm, action)
        start = int(math.floor(float(action.frame_range[0])))
        end = int(math.ceil(float(action.frame_range[1])))
        scene.frame_set(start)
        bpy.context.view_layer.update()
        paths = action_fcurve_paths(action)
        for pose_bone in arm.pose.bones:
            if pose_bone.name.startswith("WAS_Bake_"):
                continue
            prefix = f'pose.bones["{pose_bone.name}"]'
            if f"{prefix}.location" not in paths:
                pose_bone.location = (0.0, 0.0, 0.0)
                for frame in (start, end):
                    pose_bone.keyframe_insert(data_path="location", frame=frame, group=pose_bone.name)
                inserted += 2
            rotation_paths = {
                f"{prefix}.rotation_euler",
                f"{prefix}.rotation_quaternion",
                f"{prefix}.rotation_axis_angle",
            }
            if not (rotation_paths & paths):
                pose_bone.rotation_mode = "QUATERNION"
                pose_bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                for frame in (start, end):
                    pose_bone.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=pose_bone.name)
                inserted += 2
            if f"{prefix}.scale" not in paths:
                pose_bone.scale = (1.0, 1.0, 1.0)
                for frame in (start, end):
                    pose_bone.keyframe_insert(data_path="scale", frame=frame, group=pose_bone.name)
                inserted += 2
    return {"actions": len(actions), "default_keys_inserted": inserted}


def validate_actions_before_export(
    arm: bpy.types.Object,
    scene: bpy.types.Scene,
    export_fps: int,
    expected_durations: dict[str, float],
) -> list[dict]:
    """Verify every action's rotation mode, timebase and actual motion before export."""
    results: list[dict] = []
    for action in list(bpy.data.actions):
        assign_action(arm, action)
        paths = action_fcurve_paths(action)
        unsupported = sorted(
            path for path in paths
            if path.endswith(".rotation_euler") or path.endswith(".rotation_axis_angle")
        )
        if unsupported:
            raise RuntimeError(
                f"动作 {action.name} 含非四元数旋转曲线，当前 GLB 动作导出仅支持 QUATERNION: {unsupported[:3]}"
            )
        prepare_pose_rotation_modes(arm, action)
        start_raw, end_raw = (float(value) for value in action.frame_range[:2])
        if end_raw < start_raw:
            raise RuntimeError(f"动作 {action.name} 的帧范围无效: {start_raw}..{end_raw}")
        duration = (end_raw - start_raw) / float(export_fps)
        expected = expected_durations.get(action.name)
        if expected is None:
            raise RuntimeError(f"动作 {action.name} 缺少保留时长基线")
        if abs(duration - float(expected)) > 0.002:
            raise RuntimeError(
                f"动作 {action.name} 时长与保留基线不一致: expected={float(expected):.6f}s actual={duration:.6f}s export_fps={export_fps}"
            )
        clear_pose(arm)
        samples: list[dict[str, Matrix]] = []
        sample_count = 5
        for sample_index in range(sample_count):
            frame = int(round(start_raw + (end_raw - start_raw) * sample_index / float(sample_count - 1)))
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            samples.append({pose_bone.name: pose_bone.matrix.copy() for pose_bone in arm.pose.bones})
        moved: list[str] = []
        for pose_bone in arm.pose.bones:
            baseline = samples[0][pose_bone.name]
            if any(matrix_difference(baseline, sample[pose_bone.name]) > 1e-6 for sample in samples[1:]):
                moved.append(pose_bone.name)
        if not moved:
            raise RuntimeError(f"动作 {action.name} 导出前复检未产生任何骨骼运动")
        results.append({
            "action": action.name,
            "rotation_mode": "QUATERNION",
            "export_fps": export_fps,
            "frame_range": [start_raw, end_raw],
            "duration_seconds": duration,
            "expected_duration_seconds": float(expected),
            "fcurve_count": len(action_fcurves(action)),
            "moved_bones": moved,
        })
    return results


def bone_deformation(arm: bpy.types.Object, bone_name: str) -> Matrix:
    pose_bone = arm.pose.bones.get(bone_name)
    if pose_bone is None:
        raise RuntimeError(f"动画骨骼不存在: {bone_name}")
    rest = arm.data.bones[bone_name].matrix_local
    return pose_bone.matrix @ rest.inverted()


def expected_target_deformation(arm: bpy.types.Object, binding: dict, target_slot: str, socket_map: dict[str, dict]) -> Matrix:
    target_socket = socket_map.get(target_slot)
    if target_socket is None:
        raise RuntimeError(f"收剑目标挂点不存在: {target_slot}")
    target_bone_name = str(target_socket.get("bone") or "")
    if target_bone_name not in arm.data.bones:
        raise RuntimeError(f"目标挂点骨骼不存在: {target_bone_name}")
    target_deform = bone_deformation(arm, target_bone_name)
    # l_to uses the same calibrated grip offset on the destination socket.
    l_to = transform_matrix(target_socket.get("local_transform")) @ binding["_extra_matrix"]
    return target_deform @ l_to @ binding["l_from"].inverted() @ binding["from_rest"].inverted()


def bake_socket_switches(
    arm: bpy.types.Object,
    scene: bpy.types.Scene,
    bindings: list[dict],
    switches_by_action: dict[str, list[dict]],
    socket_map: dict[str, dict],
    action_specs: dict[str, dict],
) -> list[dict]:
    if not bindings:
        return []
    results: list[dict] = []
    for action in list(bpy.data.actions):
        assign_action(arm, action)
        prepare_pose_rotation_modes(arm, action)
        start = int(math.floor(float(action.frame_range[0])))
        end = int(math.ceil(float(action.frame_range[1])))
        if end - start > 1200:
            raise RuntimeError(f"动作 {action.name} 帧范围过大，拒绝逐帧烘焙")
        # Imported/preserved actions were rescaled to the common export fps;
        # event times must be mapped with that same timebase.
        fps = int(scene.render.fps)
        events = switches_by_action.get(action.name) or []
        action_bakes: list[dict] = []
        for binding in bindings:
            matched = [
                event for event in events
                if str(event.get("from") or "") == binding["from_slot"]
            ]
            if len(matched) > 1:
                raise RuntimeError(f"动作 {action.name} 在同一装备槽 {binding['from_slot']} 上存在多个切换事件")
            event = matched[0] if matched else None
            switch_frame: int | None = None
            hold_deform: Matrix | None = None
            if event is not None:
                switch_time = float(event.get("time") or 0.0)
                switch_frame = max(start, min(end, start + int(round(switch_time * fps))))
                if switch_frame >= end:
                    raise RuntimeError(f"动作 {action.name} 的切换事件必须早于结束帧，才能对齐剑鞘")
                scene.frame_set(switch_frame)
                bpy.context.view_layer.update()
                hold_deform = bone_deformation(arm, binding["from_bone"])
            helper = arm.pose.bones.get(binding["helper"])
            if helper is None:
                raise RuntimeError(f"辅助骨不存在: {binding['helper']}")
            expected_start: Matrix | None = None
            expected_hold: Matrix | None = None
            expected_end: Matrix | None = None
            expected_by_frame: dict[int, Matrix] = {}
            for frame in range(start, end + 1):
                scene.frame_set(frame)
                bpy.context.view_layer.update()
                from_deform = bone_deformation(arm, binding["from_bone"])
                desired = from_deform
                if event is not None and hold_deform is not None and switch_frame is not None and frame > switch_frame:
                    target_deform = expected_target_deformation(arm, binding, str(event.get("to")), socket_map)
                    span = max(1, end - switch_frame)
                    desired = blend_matrices(hold_deform, target_deform, (frame - switch_frame) / span)
                helper.rotation_mode = "QUATERNION"
                # The modifier computes pose @ rest^-1; pre-multiplying by the
                # helper rest matrix makes that equal to the desired deformation.
                # Set matrix_basis explicitly so location/quaternion keyframes
                # are captured from the same value Blender evaluates later.
                rest = binding["helper_rest"]
                helper.matrix_basis = rest.inverted() @ desired @ rest
                bpy.context.view_layer.update()
                helper.keyframe_insert(data_path="location", frame=frame, group=binding["helper"])
                helper.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=binding["helper"])
                helper.keyframe_insert(data_path="scale", frame=frame, group=binding["helper"])
                expected_by_frame[frame] = desired.copy()
                if frame == start:
                    expected_start = desired.copy()
                if event is not None and frame == switch_frame:
                    expected_hold = desired.copy()
                if frame == end:
                    expected_end = desired.copy()
            # Verify every evaluated frame against the expected deformation.
            def actual_deform(frame: int) -> Matrix:
                scene.frame_set(frame)
                bpy.context.view_layer.update()
                return helper.matrix @ binding["helper_rest"].inverted()
            error_start = matrix_difference(actual_deform(start), expected_start) if expected_start is not None else 0.0
            error_hold = matrix_difference(actual_deform(int(switch_frame)), expected_hold) if event is not None and switch_frame is not None and expected_hold is not None else 0.0
            error_end = matrix_difference(actual_deform(end), expected_end) if expected_end is not None else 0.0
            actual_by_frame: dict[int, Matrix] = {}
            max_error_all = 0.0
            for frame in range(start, end + 1):
                actual = actual_deform(frame)
                actual_by_frame[frame] = actual.copy()
                if frame in expected_by_frame:
                    max_error_all = max(max_error_all, matrix_difference(actual, expected_by_frame[frame]))
            max_error = max(error_start, error_hold, error_end, max_error_all)
            if max_error > 1e-4:
                raise RuntimeError(f"装备 {binding['equipment_id']} 在动作 {action.name} 的父级烘焙误差过大: {max_error:.6f}")
            if event is not None:
                max_pre_step = 0.0
                max_after_step = 0.0
                max_adjacent_step = 0.0
                step_into_switch = 0.0
                step_out_switch = 0.0
                for frame in range(start + 1, end + 1):
                    delta = matrix_difference(actual_by_frame[frame - 1], actual_by_frame[frame])
                    max_adjacent_step = max(max_adjacent_step, delta)
                    if switch_frame is not None and frame <= switch_frame:
                        max_pre_step = max(max_pre_step, delta)
                    if switch_frame is not None and frame == switch_frame:
                        step_into_switch = delta
                    if switch_frame is not None and frame > switch_frame:
                        max_after_step = max(max_after_step, delta)
                    if switch_frame is not None and frame == switch_frame + 1:
                        step_out_switch = delta
                switch_continuity_ok = (
                    max_error_all <= 1e-4
                    and step_into_switch <= max(0.05, 2.0 * max_pre_step)
                )
                if not switch_continuity_ok:
                    raise RuntimeError(
                        f"装备 {binding['equipment_id']} 在动作 {action.name} 的切换连续/无跳变校验失败: "
                        f"max_frame_error={max_error_all:.6f} step_into_switch={step_into_switch:.6f}"
                    )
                action_bakes.append({
                    "action": action.name,
                    "equipment_id": binding["equipment_id"],
                    "mesh_object": binding["object"],
                    "helper_bone": binding["helper"],
                    "from_slot": binding["from_slot"],
                    "to_slot": str(event.get("to")),
                    "switch_frame": switch_frame,
                    "frame_start": start,
                    "frame_end": end,
                    "hold_world_pose": True,
                    "max_matrix_error": max_error,
                    "max_matrix_error_all_frames": max_error_all,
                    "frames_checked": end - start + 1,
                    "max_adjacent_deform_delta": max_adjacent_step,
                    "max_pre_switch_step": max_pre_step,
                    "step_into_switch": step_into_switch,
                    "step_out_of_switch": step_out_switch,
                    "max_step_after_switch": max_after_step,
                    "switch_continuity_ok": switch_continuity_ok,
                })
        if action_bakes:
            results.extend(action_bakes)
    return results


def assign_action(arm: bpy.types.Object, action: bpy.types.Action) -> None:
    if arm.animation_data is None:
        arm.animation_data_create()
    arm.animation_data.action = action
    try:
        if hasattr(arm.animation_data, "action_slot") and arm.animation_data.action_slot is None and len(action.slots):
            arm.animation_data.action_slot = action.slots[0]
    except Exception:  # noqa: BLE001
        pass


def clear_pose(arm: bpy.types.Object) -> None:
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)


def create_clip(arm: bpy.types.Object, scene: bpy.types.Scene, spec: dict, *, export_fps: int) -> dict:
    name = str(spec["id"])
    fps = int(spec.get("fps") or 12)
    frame_end = int(spec.get("frame_end") or round(float(spec.get("duration_seconds", 1.0)) * fps))
    frame_scale = float(export_fps) / float(fps)
    export_frame_end = int(round(frame_end * frame_scale))
    scene.render.fps = export_fps
    scene.render.fps_base = 1.0
    scene.frame_start = 0
    scene.frame_end = export_frame_end
    old = bpy.data.actions.get(name)
    if old is not None:
        if arm.animation_data and arm.animation_data.action == old:
            arm.animation_data.action = None
        bpy.data.actions.remove(old)
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    assign_action(arm, action)
    clear_pose(arm)
    tracks = spec.get("tracks") or []
    if not tracks:
        raise RuntimeError(f"动作 {name} 没有关键帧轨道")
    for track in tracks:
        bone_name = str(track.get("bone") or "")
        bone = arm.pose.bones.get(bone_name)
        if bone is None:
            raise RuntimeError(f"动作 {name} 需要缺失骨骼: {bone_name}")
        bone.rotation_mode = "QUATERNION"
        frames = track.get("frames") or []
        rotations = track.get("rotation_euler_deg") or []
        if len(frames) != len(rotations) or not frames:
            raise RuntimeError(f"动作 {name} 的骨骼 {bone_name} 帧数据不一致")
        for frame, deg in zip(frames, rotations):
            if len(deg) != 3:
                raise RuntimeError(f"动作 {name} 旋转必须为 3 分量")
            euler = Euler(tuple(math.radians(float(v)) for v in deg), "XYZ")
            bone.rotation_quaternion = euler.to_quaternion()
            bone.keyframe_insert(
                data_path="rotation_quaternion",
                frame=int(round(float(frame) * frame_scale)),
                group=bone_name,
            )
    try:
        if hasattr(arm.animation_data, "action_slot") and arm.animation_data.action_slot is None and len(action.slots):
            arm.animation_data.action_slot = action.slots[0]
    except Exception:  # noqa: BLE001
        pass
    # Verify the action really changes at least one pose bone relative to frame 0.
    assign_action(arm, action)
    scene.frame_set(0)
    bpy.context.view_layer.update()
    rest = {pb.name: tuple(round(v, 7) for v in pb.matrix.to_translation()) + tuple(round(v, 7) for v in pb.matrix.to_quaternion()) for pb in arm.pose.bones}
    mid = max(0, export_frame_end // 2)
    scene.frame_set(mid)
    bpy.context.view_layer.update()
    moved = []
    for pb in arm.pose.bones:
        cur = tuple(round(v, 7) for v in pb.matrix.to_translation()) + tuple(round(v, 7) for v in pb.matrix.to_quaternion())
        if cur != rest[pb.name]:
            moved.append(pb.name)
    if not moved:
        raise RuntimeError(f"动作 {name} 未产生可见骨骼变化")
    return {
        "id": name,
        "name": spec.get("name", name),
        "action": action.name,
        "fps": fps,
        "frame_end": frame_end,
        "duration_seconds": frame_end / fps,
        "export_fps": export_fps,
        "export_frame_end": export_frame_end,
        "loop": bool(spec.get("loop", False)),
        "moved_bones": moved,
    }


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict = {"ok": False, "tool": "blender_apply_actions", "blender_version": bpy.app.version_string}
    try:
        input_glb = Path(cfg["input_glb"]).resolve()
        output_glb = Path(cfg["output_glb"]).resolve()
        output_glb.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        source_blend = Path(cfg["source_blend"]).resolve() if cfg.get("source_blend") else None
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(input_glb))
        scene = bpy.context.scene
        original_fps = float(scene.render.fps) / float(scene.render.fps_base or 1.0)
        existing_actions = list(bpy.data.actions)
        expected_durations: dict[str, float] = {}
        original_action_ranges: dict[str, tuple[float, float]] = {}
        for action in existing_actions:
            start_raw, end_raw = (float(value) for value in action.frame_range[:2])
            original_action_ranges[action.name] = (start_raw, end_raw)
            expected_durations[action.name] = (end_raw - start_raw) / original_fps if original_fps > 0 else 0.0
        arm = choose_armature()
        if arm.animation_data is None:
            arm.animation_data_create()
        old_action = arm.animation_data.action
        socket_map = {
            str(socket.get("slot") or ""): socket
            for socket in (cfg.get("sockets") or [])
            if isinstance(socket, dict) and socket.get("slot")
        }
        action_spec_list = [spec for spec in (cfg.get("actions") or []) if isinstance(spec, dict)]
        action_specs = {str(spec.get("id") or ""): spec for spec in action_spec_list}
        spec_fps_values = sorted({int(spec.get("fps") or 12) for spec in action_spec_list}) or [12]
        export_fps = int(cfg.get("export_fps") or (spec_fps_values[0] if len(spec_fps_values) == 1 else math.lcm(*spec_fps_values)))
        if export_fps <= 0 or export_fps > 120:
            raise RuntimeError(f"动作导出帧率非法: {export_fps}")
        time_scale = float(export_fps) / original_fps if original_fps > 0 else 1.0
        scene.render.fps = export_fps
        scene.render.fps_base = 1.0
        timebase_rescale: list[dict] = []
        for action in existing_actions:
            before_range = original_action_ranges[action.name]
            rescaled = rescale_action_timebase(action, time_scale)
            after_start, after_end = (float(value) for value in action.frame_range[:2])
            timebase_rescale.append({
                "action": action.name,
                "original_fps": original_fps,
                "export_fps": export_fps,
                "scale": time_scale,
                "before_frame_range": [before_range[0], before_range[1]],
                "after_frame_range": [after_start, after_end],
                "before_duration_seconds": expected_durations.get(action.name),
                "after_duration_seconds": (after_end - after_start) / float(export_fps),
                "fcurves": rescaled["fcurves"],
                "keyframes": rescaled["keyframes"],
            })
        switches_by_action = collect_switch_events(action_spec_list)
        helpers = create_switch_helpers(arm, scene, socket_map, switches_by_action)
        rest_record_after_helpers = record_rest_helpers(arm, helpers)
        policy = str(cfg.get("policy") or "only_missing")
        allow_replace_manual = bool(cfg.get("allow_replace_manual", False))
        manual_ids = set(str(x) for x in cfg.get("manual_action_ids", []))
        existing_names = {a.name for a in bpy.data.actions}
        created: list[dict] = []
        preserved: list[dict] = []
        for spec in cfg.get("actions", []):
            action_id = str(spec["id"])
            exists = action_id in existing_names
            manual = action_id in manual_ids
            should_keep = exists and (policy in {"only_missing", "keep"} or (manual and not allow_replace_manual))
            if should_keep:
                preserved.append({"id": action_id, "name": spec.get("name", action_id), "reason": "manual_protected" if manual and policy == "replace" and not allow_replace_manual else "existing"})
                continue
            info = create_clip(arm, scene, spec, export_fps=export_fps)
            created.append(info)
            expected_durations[str(info["id"])] = float(info["duration_seconds"])
            existing_names.add(action_id)
        final_names = sorted(a.name for a in bpy.data.actions)
        stabilization = stabilize_actions_for_export(arm, scene)
        socket_bakes = bake_socket_switches(
            arm,
            scene,
            helpers,
            switches_by_action,
            socket_map,
            action_specs,
        )
        action_validation = validate_actions_before_export(arm, scene, export_fps, expected_durations)
        # Keep an active action so re-importers see a deterministic clip.
        preferred = str(cfg.get("active_action") or (created[-1]["id"] if created else (final_names[0] if final_names else "")))
        target = bpy.data.actions.get(preferred) if preferred else None
        if target is not None:
            assign_action(arm, target)
        elif old_action is not None and old_action.name in bpy.data.actions:
            assign_action(arm, old_action)
        scene.frame_set(0)
        bpy.context.view_layer.update()
        if source_blend:
            try:
                bpy.ops.file.pack_all()
            except Exception:  # noqa: BLE001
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
            "armature": arm.name,
            "policy": policy,
            "created": created,
            "preserved": preserved,
            "final_actions": final_names,
            "socket_bakes": socket_bakes,
            "switch_helper_bones": sorted(binding["helper"] for binding in helpers),
            "rest_record": rest_record_after_helpers,
            "rest_record_sha256": record_sha256(rest_record_after_helpers) if rest_record_after_helpers is not None else None,
            "action_stabilization": stabilization,
            "original_fps": original_fps,
            "export_fps": export_fps,
            "timebase_rescale": timebase_rescale,
            "action_validation": action_validation,
        })
    except Exception as exc:  # noqa: BLE001
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-4000:]})
        print("WAS_BLENDER_ACTIONS_ERROR", str(exc), flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BLENDER_ACTIONS_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
