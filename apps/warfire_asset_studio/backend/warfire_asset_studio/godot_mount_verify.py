"""Godot 4.8 import verification for P5 composed mount/vehicle GLBs.

The verifier reads real AnimationPlayer bone tracks and evaluates the
Skeleton3D poses instead of trusting track-path naming conventions.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .config import Settings
from .environment import effective_tool_path
from .subprocess_env import clean_subprocess_env

PROJECT_FILE = """config_version=5
[application]
config/name="WAS Mount Verify"
[rendering]
renderer/rendering_method="gl_compatibility"
"""

VERIFY_GD = r'''extends SceneTree
const TRACK_POSITION_3D := 1
const TRACK_ROTATION_3D := 2
const TRACK_SCALE_3D := 3
const UPPER_BODY_BASES := [
	"spine", "chest", "upper_chest", "neck", "head",
	"clavicle.L", "clavicle.R", "upper_arm.L", "upper_arm.R",
	"forearm.L", "forearm.R", "hand.L", "hand.R",
]
const POSITION_TOLERANCE_M := 0.001
const UPPER_BODY_MOTION_DEG := 1.0
const SEAT_ROTATION_SYNC_TOLERANCE_DEG := 1.0
const WHEEL_MIN_TURN_DEG := 5.0
const WHEEL_AXIS_TOLERANCE_DEG := 5.0
const WHEEL_ROLL_RATIO_TOLERANCE := 0.02
const WHEEL_SYNC_TOLERANCE_RATIO := 0.01
const WHEEL_SYNC_MIN_TOLERANCE_DEG := 0.5
const WHEEL_STEP_EPSILON_DEG := 0.05
const RIDER_POSE_TARGET_BONES := ["thigh.L", "thigh.R", "shin.L", "shin.R"]
const RIDER_POSE_MIN_DELTA_DEG := 2.0
const RIDER_POSE_SAMPLE_TOLERANCE_DEG := 0.5
const SAMPLE_COUNT := 25

var expected_riders: int = __EXPECTED_RIDERS__
var expected_seats: Array = __EXPECTED_SEATS__
var expected_rider_clips: Array = __EXPECTED_RIDER_CLIPS__
var expected_wheels: Array = __EXPECTED_WHEELS__
var expected_wheel_specs: Array = __EXPECTED_WHEEL_SPECS__
var expected_mount_actions: Array = __EXPECTED_MOUNT_ACTIONS__
var expected_preserved_clips: Array = __EXPECTED_PRESERVED_CLIPS__
var expected_rolling_actions: Array = __EXPECTED_ROLLING_ACTIONS__

func _initialize() -> void:
	call_deferred("run")

func collect_nodes(node: Node, out: Array) -> void:
	out.append(node)
	for child in node.get_children():
		collect_nodes(child, out)

func extras_of(node: Node) -> Dictionary:
	if node.has_meta("extras"):
		var value = node.get_meta("extras")
		if value is Dictionary:
			return value
	return {}

func base_bone_name(name: String) -> String:
	var idx := name.rfind("_")
	if idx >= 0:
		var tail := name.substr(idx + 1)
		if tail.is_valid_int():
			return name.substr(0, idx)
	return name

func vec3_json(value: Vector3) -> Array:
	return [value.x, value.y, value.z]

func quat_json(value: Quaternion) -> Array:
	return [value.x, value.y, value.z, value.w]

func transform_rotation(node: Node3D) -> Quaternion:
	return node.global_transform.basis.orthonormalized().get_rotation_quaternion()

func bone_global_transform(skeleton: Skeleton3D, bone_index: int) -> Transform3D:
	return skeleton.global_transform * skeleton.get_bone_global_pose(bone_index)

func bone_global_origin(skeleton: Skeleton3D, bone_index: int) -> Vector3:
	return bone_global_transform(skeleton, bone_index).origin

func bone_global_rotation(skeleton: Skeleton3D, bone_index: int) -> Quaternion:
	return bone_global_transform(skeleton, bone_index).basis.orthonormalized().get_rotation_quaternion()

func find_bone_in_skeletons(skeletons: Array, bone_name: String) -> Dictionary:
	for item in skeletons:
		var skeleton := item as Skeleton3D
		var idx := skeleton.find_bone(bone_name)
		if idx >= 0:
			return {"skeleton": skeleton, "index": idx}
	for item in skeletons:
		var skeleton := item as Skeleton3D
		for idx in range(skeleton.get_bone_count()):
			if base_bone_name(skeleton.get_bone_name(idx)) == bone_name:
				return {"skeleton": skeleton, "index": idx}
	return {}

func skeleton_for_skin(meshes: Array, skeletons: Array, skin: Skin) -> Skeleton3D:
	if skeletons.size() == 1:
		return skeletons[0] as Skeleton3D
	for item in skeletons:
		var skeleton := item as Skeleton3D
		var all_found := true
		for bind_index in range(skin.get_bind_count()):
			if skeleton.find_bone(skin.get_bind_name(bind_index)) < 0:
				all_found = false
				break
		if all_found:
			return skeleton
	return null

func resolve_track_skeleton(ap: AnimationPlayer, skeletons: Array, node_path: String) -> Skeleton3D:
	var base := ap.get_node_or_null(ap.root_node)
	if base == null:
		return null
	for item in skeletons:
		var skeleton := item as Skeleton3D
		if str(base.get_path_to(skeleton)) == node_path:
			return skeleton
	return null

func find_clip(players: Array, clip_name: String) -> Dictionary:
	for item in players:
		var player := item as AnimationPlayer
		if player.has_animation(clip_name):
			return {"player": player, "animation": player.get_animation(clip_name)}
	return {}

func stop_and_reset(players: Array, skeletons: Array) -> void:
	for item in players:
		(item as AnimationPlayer).stop()
	for item in skeletons:
		(item as Skeleton3D).reset_bone_poses()

func seek_clip_fast(ap: AnimationPlayer, clip_name: String, time_s: float, skeletons: Array) -> void:
	if ap.current_animation != clip_name:
		ap.play(clip_name)
	ap.seek(time_s, true)
	for item in skeletons:
		var skeleton := item as Skeleton3D
		if skeleton.has_method("force_update_all_bone_transforms"):
			skeleton.force_update_all_bone_transforms()

func seek_clip_settled(ap: AnimationPlayer, clip_name: String, time_s: float, skeletons: Array) -> void:
	seek_clip_fast(ap, clip_name, time_s, skeletons)
	await process_frame
	for item in skeletons:
		var skeleton := item as Skeleton3D
		if skeleton.has_method("force_update_all_bone_transforms"):
			skeleton.force_update_all_bone_transforms()

func sample_times(length: float, count: int = SAMPLE_COUNT) -> Array:
	if length <= 0.000001 or count <= 1:
		return [0.0]
	var times: Array = []
	for index in range(count):
		times.append(length * float(index) / float(count - 1))
	return times

func normalize_wheel_specs() -> Array:
	var specs: Array = []
	if not expected_wheel_specs.is_empty():
		for item in expected_wheel_specs:
			if not (item is Dictionary):
				continue
			var spec: Dictionary = (item as Dictionary).duplicate(true)
			var bone := str(spec.get("bone", "")).strip_edges()
			if bone == "":
				continue
			spec["bone"] = bone
			spec["side"] = str(spec.get("side", "")).strip_edges().to_upper()
			var radius := float(spec.get("radius", 1.0))
			if radius <= 0.0 or not is_finite(radius):
				radius = 1.0
			spec["radius"] = radius
			specs.append(spec)
		return specs
	for raw_wheel in expected_wheels:
		var bone := str(raw_wheel)
		var side := ""
		if bone.ends_with("_L") or bone.ends_with(".L"):
			side = "L"
		elif bone.ends_with("_R") or bone.ends_with(".R"):
			side = "R"
		specs.append({"bone": bone, "side": side, "radius": 1.0})
	return specs

func quat_shortest_delta(previous: Quaternion, current: Quaternion) -> Quaternion:
	var delta := previous.normalized().inverse() * current.normalized()
	if delta.w < 0.0:
		delta = Quaternion(-delta.x, -delta.y, -delta.z, -delta.w)
	return delta.normalized()

func quat_world_delta(rest: Quaternion, current: Quaternion) -> Quaternion:
	var delta := current.normalized() * rest.normalized().inverse()
	if delta.w < 0.0:
		delta = Quaternion(-delta.x, -delta.y, -delta.z, -delta.w)
	return delta.normalized()

func quat_angle_deg(value: Quaternion) -> float:
	var q := value.normalized()
	return rad_to_deg(2.0 * acos(clampf(absf(q.w), 0.0, 1.0)))

func wheel_raw_steps(samples: Array) -> Array:
	var steps: Array = []
	for index in range(1, samples.size()):
		var delta := quat_shortest_delta(samples[index - 1] as Quaternion, samples[index] as Quaternion)
		var w := clampf(delta.w, -1.0, 1.0)
		var angle_deg := rad_to_deg(2.0 * acos(w))
		var axis := Vector3(delta.x, delta.y, delta.z)
		if angle_deg < WHEEL_STEP_EPSILON_DEG or axis.length() < 0.000001:
			steps.append({"angle_deg": 0.0, "axis": Vector3.ZERO})
		else:
			steps.append({"angle_deg": angle_deg, "axis": axis.normalized()})
	return steps

func analyze_wheel_steps(steps: Array, canonical_axis: Vector3, sample_count: int) -> Dictionary:
	var own_axis := Vector3.ZERO
	for step in steps:
		if float(step["angle_deg"]) > 0.0:
			own_axis = step["axis"] as Vector3
			break
	var reference_axis := canonical_axis
	if reference_axis.length() < 0.5 and own_axis.length() > 0.5:
		reference_axis = own_axis
	var has_reference := reference_axis.length() > 0.5
	var total_turn := 0.0
	var signed_total := 0.0
	var max_deviation := 0.0
	var axis_consistent := has_reference
	var direction_consistent := has_reference
	var cumulative: Array = [0.0]
	var cos_tolerance := cos(deg_to_rad(WHEEL_AXIS_TOLERANCE_DEG))
	for step in steps:
		var angle_deg := float(step["angle_deg"])
		var axis: Vector3 = step["axis"]
		if angle_deg <= 0.0 or not has_reference:
			cumulative.append(signed_total)
			continue
		var dot_value := clampf(axis.dot(reference_axis), -1.0, 1.0)
		var deviation := rad_to_deg(acos(dot_value))
		max_deviation = max(max_deviation, deviation)
		if dot_value < cos_tolerance:
			axis_consistent = false
		var direction := 1.0 if dot_value >= 0.0 else -1.0
		if direction < 0.0:
			direction_consistent = false
		var signed_step := angle_deg * direction
		total_turn += angle_deg
		signed_total += signed_step
		cumulative.append(signed_total)
	if total_turn <= 0.0:
		axis_consistent = false
		direction_consistent = false
		max_deviation = 180.0
	return {
		"total_turn_deg": total_turn,
		"signed_turn_deg": signed_total,
		"direction": 1 if signed_total >= 0.0 else -1,
		"axis": own_axis,
		"canonical_axis": reference_axis,
		"axis_max_deviation_deg": max_deviation,
		"axis_consistent": axis_consistent,
		"direction_consistent": direction_consistent,
		"sample_count": sample_count,
		"step_count": steps.size(),
		"cumulative": cumulative,
	}

func evaluate_wheel_action(action_name: String, specs: Array, steps_by_bone: Dictionary, sample_count: int) -> Dictionary:
	var errors: Array = []
	var canonical_axis := Vector3.ZERO
	for spec in specs:
		var bone := str(spec["bone"])
		var candidate_steps: Array = steps_by_bone.get(bone, [])
		for step in candidate_steps:
			if float(step["angle_deg"]) > 0.0:
				canonical_axis = step["axis"] as Vector3
				break
		if canonical_axis.length() > 0.5:
			break
	var analyses: Dictionary = {}
	for spec in specs:
		var bone := str(spec["bone"])
		var steps: Array = steps_by_bone.get(bone, [])
		if steps.size() + 1 != sample_count:
			errors.append("%s 采样数组长度不一致: %d != %d" % [bone, steps.size() + 1, sample_count])
		var analysis := analyze_wheel_steps(steps, canonical_axis, sample_count)
		analyses[bone] = analysis
		if float(analysis["total_turn_deg"]) < WHEEL_MIN_TURN_DEG:
			errors.append("%s 未产生足够真实旋转: action=%s total_turn_deg=%.5f" % [bone, action_name, float(analysis["total_turn_deg"])])
		if not bool(analysis["axis_consistent"]):
			errors.append("%s 旋转轴不稳定或偏离: max_deviation_deg=%.5f" % [bone, float(analysis["axis_max_deviation_deg"])])
		if not bool(analysis["direction_consistent"]):
			errors.append("%s 滚动方向发生反向或与另一轮不一致" % [bone])

	var ratios: Dictionary = {}
	var expected_ratios: Dictionary = {}
	var ratio_by_bone: Dictionary = {}
	var sync_errors: Array = []
	var sync_tolerances: Array = []
	var sync_ok := true
	var roll_ratio_ok := true
	if not specs.is_empty():
		var ref_spec: Dictionary = specs[0]
		var ref_bone := str(ref_spec["bone"])
		var ref_analysis: Dictionary = analyses[ref_bone]
		var ref_total := float(ref_analysis["total_turn_deg"])
		ratio_by_bone[ref_bone] = {"ratio": 1.0, "expected": 1.0}
		for spec_index in range(1, specs.size()):
			var spec: Dictionary = specs[spec_index]
			var bone := str(spec["bone"])
			var analysis: Dictionary = analyses[bone]
			var key := "%s|%s" % [bone, ref_bone]
			var expected_ratio := float(ref_spec["radius"]) / float(spec["radius"])
			var ratio := float(analysis["total_turn_deg"]) / ref_total if ref_total > 0.0 else 0.0
			ratios[key] = ratio
			expected_ratios[key] = expected_ratio
			ratio_by_bone[bone] = {"ratio": ratio, "expected": expected_ratio}
			var ratio_ok: bool = ref_total > 0.0 and float(analysis["total_turn_deg"]) > 0.0 and abs(ratio - expected_ratio) <= max(0.0001, abs(expected_ratio) * WHEEL_ROLL_RATIO_TOLERANCE)
			if not ratio_ok:
				roll_ratio_ok = false
				errors.append("滚动比不合格 %s: ratio=%.6f expected=%.6f" % [key, ratio, expected_ratio])
			var tolerance_deg: float = max(WHEEL_SYNC_MIN_TOLERANCE_DEG, ref_total * WHEEL_SYNC_TOLERANCE_RATIO)
			sync_tolerances.append(tolerance_deg)
			var ref_cumulative: Array = ref_analysis["cumulative"]
			var current_cumulative: Array = analysis["cumulative"]
			if ref_cumulative.size() != current_cumulative.size():
				errors.append("同步采样数组长度不一致 %s: %d != %d" % [key, current_cumulative.size(), ref_cumulative.size()])
				sync_ok = false
				sync_errors.append(180.0)
				continue
			var max_error := 0.0
			for sample_index in range(ref_cumulative.size()):
				max_error = max(max_error, abs(float(current_cumulative[sample_index]) - float(ref_cumulative[sample_index]) * expected_ratio))
			sync_errors.append(max_error)
			if max_error > tolerance_deg:
				sync_ok = false
				errors.append("左右轮逐帧不同步 %s: max_error_deg=%.5f tolerance=%.5f" % [key, max_error, tolerance_deg])

	var left_right: Dictionary = {"checked": false}
	var left_spec: Dictionary = {}
	var right_spec: Dictionary = {}
	for spec in specs:
		if str(spec["side"]) == "L" and left_spec.is_empty():
			left_spec = spec as Dictionary
		if str(spec["side"]) == "R" and right_spec.is_empty():
			right_spec = spec as Dictionary
	if not left_spec.is_empty() and not right_spec.is_empty():
		var left_analysis: Dictionary = analyses[str(left_spec["bone"])]
		var right_analysis: Dictionary = analyses[str(right_spec["bone"])]
		var expected_ratio := float(left_spec["radius"]) / float(right_spec["radius"])
		var left_total := float(left_analysis["total_turn_deg"])
		var right_total := float(right_analysis["total_turn_deg"])
		var pair_ratio := right_total / left_total if left_total > 0.0 else 0.0
		var pair_ratio_ok: bool = left_total > 0.0 and right_total > 0.0 and abs(pair_ratio - expected_ratio) <= max(0.0001, abs(expected_ratio) * WHEEL_ROLL_RATIO_TOLERANCE)
		var left_axis: Vector3 = left_analysis["axis"]
		var right_axis: Vector3 = right_analysis["axis"]
		var pair_axis_ok := left_axis.length() > 0.5 and right_axis.length() > 0.5 and left_axis.dot(right_axis) >= cos(deg_to_rad(WHEEL_AXIS_TOLERANCE_DEG * 2.0))
		var pair_direction_ok := float(left_analysis["signed_turn_deg"]) > 0.0 and float(right_analysis["signed_turn_deg"]) > 0.0
		var left_cumulative: Array = left_analysis["cumulative"]
		var right_cumulative: Array = right_analysis["cumulative"]
		var tolerance_deg: float = max(WHEEL_SYNC_MIN_TOLERANCE_DEG, left_total * WHEEL_SYNC_TOLERANCE_RATIO)
		var pair_sync_error := 180.0
		var pair_sync_ok := false
		if left_cumulative.size() == right_cumulative.size():
			pair_sync_error = 0.0
			for sample_index in range(left_cumulative.size()):
				pair_sync_error = max(pair_sync_error, abs(float(right_cumulative[sample_index]) - float(left_cumulative[sample_index]) * expected_ratio))
			pair_sync_ok = pair_sync_error <= tolerance_deg
		var pair_ok: bool = pair_ratio_ok and pair_axis_ok and pair_direction_ok and pair_sync_ok
		roll_ratio_ok = roll_ratio_ok and pair_ratio_ok
		if not pair_ok:
			errors.append("左右轮同步门禁失败: ratio=%.6f expected=%.6f axis_ok=%s direction_ok=%s sync_error=%.5f" % [pair_ratio, expected_ratio, str(pair_axis_ok), str(pair_direction_ok), pair_sync_error])
		left_right = {
			"checked": true,
			"ok": pair_ok,
			"left_bone": str(left_spec["bone"]),
			"right_bone": str(right_spec["bone"]),
			"same_action": true,
			"action": action_name,
			"axis_ok": pair_axis_ok,
			"direction_ok": pair_direction_ok,
			"roll_ratio": pair_ratio,
			"expected_roll_ratio": expected_ratio,
			"roll_ratio_ok": pair_ratio_ok,
			"sync_max_error_deg": pair_sync_error,
			"sync_tolerance_deg": tolerance_deg,
			"sync_ok": pair_sync_ok,
		}

	var wheels_report: Dictionary = {}
	var all_axis_consistent := not specs.is_empty()
	var all_direction_consistent := not specs.is_empty()
	for spec in specs:
		var bone := str(spec["bone"])
		var analysis: Dictionary = analyses[bone]
		var ratio_info: Dictionary = ratio_by_bone.get(bone, {"ratio": 1.0, "expected": 1.0})
		all_axis_consistent = all_axis_consistent and bool(analysis["axis_consistent"])
		all_direction_consistent = all_direction_consistent and bool(analysis["direction_consistent"])
		wheels_report[bone] = {
			"bone": bone,
			"side": str(spec["side"]),
			"action": action_name,
			"clip": action_name,
			"total_turn_deg": float(analysis["total_turn_deg"]),
			"signed_turn_deg": float(analysis["signed_turn_deg"]),
			"direction": int(analysis["direction"]),
			"axis": vec3_json(analysis["axis"] as Vector3),
			"canonical_axis": vec3_json(analysis["canonical_axis"] as Vector3),
			"axis_max_deviation_deg": float(analysis["axis_max_deviation_deg"]),
			"axis_consistent": bool(analysis["axis_consistent"]),
			"direction_consistent": bool(analysis["direction_consistent"]),
			"roll_ratio": float(ratio_info["ratio"]),
			"expected_roll_ratio": float(ratio_info["expected"]),
			"sample_count": int(analysis["sample_count"]),
			"step_count": int(analysis["step_count"]),
		}
	if left_right.get("checked", false) and not bool(left_right.get("ok", false)):
		sync_ok = false
	var sync_max_error := 0.0
	for value in sync_errors:
		sync_max_error = max(sync_max_error, float(value))
	var sync_tolerance: float = WHEEL_SYNC_MIN_TOLERANCE_DEG
	if not sync_tolerances.is_empty():
		sync_tolerance = float(sync_tolerances[0])
		for tolerance_value in sync_tolerances:
			sync_tolerance = min(sync_tolerance, float(tolerance_value))
	return {
		"ok": errors.is_empty(),
		"required": not specs.is_empty(),
		"action": action_name,
		"clip": action_name,
		"all_wheels_same_action": true,
		"sample_count": sample_count,
		"axis_space": "bone_pose",
		"axis_tolerance_deg": WHEEL_AXIS_TOLERANCE_DEG,
		"roll_ratio_tolerance": WHEEL_ROLL_RATIO_TOLERANCE,
		"sync_tolerance_deg": sync_tolerance,
		"sync_max_error_deg": sync_max_error,
		"axis_consistent": all_axis_consistent,
		"direction_consistent": all_direction_consistent,
		"roll_ratio_ok": roll_ratio_ok,
		"sync_ok": sync_ok,
		"roll_ratios": ratios,
		"expected_roll_ratios": expected_ratios,
		"left_right": left_right,
		"wheels": wheels_report,
		"errors": errors,
	}

func collect_track_info(ap: AnimationPlayer, anim: Animation, skeletons: Array) -> Dictionary:
	var info := {
		"track_count": anim.get_track_count(),
		"bone_tracks": 0,
		"rotation_3d_tracks": 0,
		"position_3d_tracks": 0,
		"scale_3d_tracks": 0,
		"other_tracks": 0,
		"root_hips_position_tracks": 0,
		"root_hips_nonconstant_position_tracks": 0,
		"nonconstant_bone_tracks": 0,
		"entries": [],
	}
	for track_index in range(anim.get_track_count()):
		var track_type := anim.track_get_type(track_index)
		var path_text := str(anim.track_get_path(track_index))
		var sep := path_text.find(":")
		if sep < 0:
			info["other_tracks"] += 1
			continue
		var node_path := path_text.substr(0, sep)
		var bone_name := path_text.substr(sep + 1)
		var skeleton := resolve_track_skeleton(ap, skeletons, node_path)
		if skeleton == null:
			info["other_tracks"] += 1
			continue
		var bone_index := skeleton.find_bone(bone_name)
		if bone_index < 0:
			info["other_tracks"] += 1
			continue
		info["bone_tracks"] += 1
		var key_count := anim.track_get_key_count(track_index)
		var nonconstant := false
		if track_type == TRACK_POSITION_3D:
			info["position_3d_tracks"] += 1
		elif track_type == TRACK_ROTATION_3D:
			info["rotation_3d_tracks"] += 1
		elif track_type == TRACK_SCALE_3D:
			info["scale_3d_tracks"] += 1
		else:
			info["other_tracks"] += 1
		if key_count >= 2 and (track_type == TRACK_POSITION_3D or track_type == TRACK_ROTATION_3D or track_type == TRACK_SCALE_3D):
			var first_value = anim.track_get_key_value(track_index, 0)
			for key_index in range(1, key_count):
				var value = anim.track_get_key_value(track_index, key_index)
				if track_type == TRACK_ROTATION_3D and first_value is Quaternion and value is Quaternion:
					if rad_to_deg((first_value as Quaternion).angle_to(value as Quaternion)) > 0.05:
						nonconstant = true
						break
				elif first_value is Vector3 and value is Vector3:
					var threshold := 0.0001
					if (first_value as Vector3).distance_to(value as Vector3) > threshold:
						nonconstant = true
						break
		if nonconstant:
			info["nonconstant_bone_tracks"] += 1
		var base_name := base_bone_name(bone_name)
		if (base_name == "root" or base_name == "hips") and track_type == TRACK_POSITION_3D:
			info["root_hips_position_tracks"] += 1
			if nonconstant:
				info["root_hips_nonconstant_position_tracks"] += 1
		info["entries"].append({
			"skeleton_path": str(skeleton.get_path()),
			"bone_name": bone_name,
			"base_bone_name": base_name,
			"bone_index": bone_index,
			"type": track_type,
			"keys": key_count,
			"nonconstant": nonconstant,
		})
	return info

func seat_for_bone(entry: Dictionary, rider_runtime: Dictionary) -> String:
	for seat in rider_runtime.keys():
		var group: Dictionary = rider_runtime[seat]
		if str((group["skeleton"] as Skeleton3D).get_path()) == str(entry["skeleton_path"]):
			if (group["bind_indices"] as Array).has(int(entry["bone_index"])):
				return str(seat)
	return ""

func evaluate_rider_clip(
	players: Array,
	skeletons: Array,
	rider_runtime: Dictionary,
	clip_name: String,
	expected_seat: String,
	track_info: Dictionary,
	expected_pose: String = "",
	expected_pose_samples: Dictionary = {}
) -> Dictionary:
	var clip := find_clip(players, clip_name)
	if clip.is_empty():
		return {"ok": false, "error": "missing clip " + clip_name}
	var ap := clip["player"] as AnimationPlayer
	var anim := clip["animation"] as Animation
	var times := sample_times(anim.length)
	var pose_skeleton: Skeleton3D = null
	var pose_bone_indices: Dictionary = {}
	var pose_max_delta: Dictionary = {}
	var pose_sample_angles: Dictionary = {}
	if expected_pose != "" and rider_runtime.has(expected_seat):
		var target_group: Dictionary = rider_runtime[expected_seat]
		pose_skeleton = target_group["skeleton"] as Skeleton3D
		var target_bind_names: Array = target_group["bind_names"]
		var target_bind_indices: Array = target_group["bind_indices"]
		for bone_name in RIDER_POSE_TARGET_BONES:
			var pose_idx := -1
			for bind_pos in range(target_bind_names.size()):
				if base_bone_name(str(target_bind_names[bind_pos])) == str(bone_name):
					pose_idx = int(target_bind_indices[bind_pos])
					break
			if pose_idx >= 0:
				pose_bone_indices[str(bone_name)] = pose_idx
				pose_max_delta[str(bone_name)] = 0.0
				pose_sample_angles[str(bone_name)] = []
	stop_and_reset(players, skeletons)
	await process_frame
	var start_root: Dictionary = {}
	var last_root: Dictionary = {}
	var max_root: Dictionary = {}
	var start_upper_rot: Dictionary = {}
	var start_upper_pos: Dictionary = {}
	var max_upper_deg: Dictionary = {}
	var max_upper_pos: Dictionary = {}
	for seat in rider_runtime.keys():
		var group: Dictionary = rider_runtime[seat]
		start_root[seat] = {}
		last_root[seat] = {}
		max_root[seat] = {}
		start_upper_rot[seat] = {}
		start_upper_pos[seat] = {}
		max_upper_deg[seat] = {}
		max_upper_pos[seat] = {}
		for bone_index in group["root_hips_indices"]:
			var key := str(bone_index)
			var origin := bone_global_origin(group["skeleton"] as Skeleton3D, int(bone_index))
			start_root[seat][key] = origin
			last_root[seat][key] = origin
			max_root[seat][key] = 0.0
		for bone_index in group["upper_body_indices"]:
			var key := str(bone_index)
			var skeleton := group["skeleton"] as Skeleton3D
			start_upper_rot[seat][key] = bone_global_rotation(skeleton, int(bone_index))
			start_upper_pos[seat][key] = bone_global_origin(skeleton, int(bone_index))
			max_upper_deg[seat][key] = 0.0
			max_upper_pos[seat][key] = 0.0

	for time_s in times:
		seek_clip_fast(ap, clip_name, float(time_s), skeletons)
		if pose_skeleton != null:
			for bone_name in pose_bone_indices.keys():
				var pose_idx := int(pose_bone_indices[bone_name])
				var rest_q := pose_skeleton.get_bone_rest(pose_idx).basis.orthonormalized().get_rotation_quaternion()
				var pose_q := pose_skeleton.get_bone_pose_rotation(pose_idx)
				var pose_delta := quat_shortest_delta(rest_q, pose_q)
				var pose_angle_deg := rad_to_deg(2.0 * acos(clampf(pose_delta.w, -1.0, 1.0)))
				pose_max_delta[bone_name] = max(float(pose_max_delta[bone_name]), pose_angle_deg)
				if pose_sample_angles.has(bone_name):
					(pose_sample_angles[bone_name] as Array).append(pose_angle_deg)
		for seat in rider_runtime.keys():
			var group: Dictionary = rider_runtime[seat]
			var skeleton := group["skeleton"] as Skeleton3D
			for bone_index in group["root_hips_indices"]:
				var key := str(bone_index)
				var origin := bone_global_origin(skeleton, int(bone_index))
				last_root[seat][key] = origin
				var displacement := origin.distance_to(start_root[seat][key] as Vector3)
				max_root[seat][key] = max(float(max_root[seat][key]), displacement)
			for bone_index in group["upper_body_indices"]:
				var key := str(bone_index)
				var rotation := bone_global_rotation(skeleton, int(bone_index))
				var origin := bone_global_origin(skeleton, int(bone_index))
				var angle_deg := rad_to_deg((start_upper_rot[seat][key] as Quaternion).angle_to(rotation))
				var pos_delta := origin.distance_to(start_upper_pos[seat][key] as Vector3)
				max_upper_deg[seat][key] = max(float(max_upper_deg[seat][key]), angle_deg)
				max_upper_pos[seat][key] = max(float(max_upper_pos[seat][key]), pos_delta)
	stop_and_reset(players, skeletons)

	var pose_samples_checked := false
	var pose_samples_ok := true
	var pose_sample_max_error := 0.0
	if expected_pose != "" and not expected_pose_samples.is_empty():
		pose_samples_checked = true
		for bone_name in RIDER_POSE_TARGET_BONES:
			var expected_angles: Array = expected_pose_samples.get(str(bone_name), [])
			var actual_angles: Array = pose_sample_angles.get(str(bone_name), [])
			if expected_angles.is_empty() or expected_angles.size() != actual_angles.size():
				pose_samples_ok = false
				continue
			for sample_index in range(expected_angles.size()):
				pose_sample_max_error = max(
					pose_sample_max_error,
					abs(float(expected_angles[sample_index]) - float(actual_angles[sample_index]))
				)
		if pose_sample_max_error > RIDER_POSE_SAMPLE_TOLERANCE_DEG:
			pose_samples_ok = false

	var per_seat := {}
	var overall_root := 0.0
	var target_moving: Array = []
	var other_max_deg := 0.0
	for seat in rider_runtime.keys():
		var group: Dictionary = rider_runtime[seat]
		var skeleton := group["skeleton"] as Skeleton3D
		var root_report := {}
		var seat_root_max := 0.0
		var seat_root_net := 0.0
		for bone_index in group["root_hips_indices"]:
			var key := str(bone_index)
			var first_pos := start_root[seat][key] as Vector3
			var last_pos := last_root[seat][key] as Vector3
			var maximum := float(max_root[seat][key])
			var net := first_pos.distance_to(last_pos)
			seat_root_max = max(seat_root_max, maximum)
			seat_root_net = max(seat_root_net, net)
			root_report[skeleton.get_bone_name(int(bone_index))] = {
				"max_displacement_m": maximum,
				"net_displacement_m": net,
			}
		overall_root = max(overall_root, seat_root_max)
		var upper_report := {}
		var moving_bones: Array = []
		for bone_index in group["upper_body_indices"]:
			var key := str(bone_index)
			var bone_name := skeleton.get_bone_name(int(bone_index))
			var angle_deg := float(max_upper_deg[seat][key])
			var pos_delta := float(max_upper_pos[seat][key])
			upper_report[bone_name] = {
				"max_rotation_deg": angle_deg,
				"max_position_delta_m": pos_delta,
			}
			if angle_deg > UPPER_BODY_MOTION_DEG or pos_delta > POSITION_TOLERANCE_M:
				moving_bones.append(str(bone_name))
		if str(seat) == expected_seat:
			target_moving = moving_bones
		else:
			for bone_name in upper_report.keys():
				other_max_deg = max(other_max_deg, float(upper_report[bone_name]["max_rotation_deg"]))
		per_seat[str(seat)] = {
			"root_hips": root_report,
			"root_hips_max_displacement_m": seat_root_max,
			"root_hips_max_net_displacement_m": seat_root_net,
			"upper_body": upper_report,
			"upper_body_moving_bones": moving_bones,
		}

	var target_group: Dictionary = rider_runtime[expected_seat]
	var target_bind_names: Array = target_group["bind_names"]
	var target_upper_indices: Array = target_group["upper_body_indices"]
	var target_tracks: Array = []
	var target_rotation_tracks := 0
	var target_nonconstant_upper_tracks := 0
	for entry in track_info["entries"]:
		var entry_seat := seat_for_bone(entry, rider_runtime)
		if entry_seat == expected_seat:
			target_tracks.append(entry)
			if int(entry["type"]) == TRACK_ROTATION_3D:
				target_rotation_tracks += 1
			if bool(entry["nonconstant"]) and target_upper_indices.has(int(entry["bone_index"])):
				target_nonconstant_upper_tracks += 1
	var target_upper_motion := 0.0
	for bone_index in target_upper_indices:
		var key := str(bone_index)
		target_upper_motion = max(target_upper_motion, float(max_upper_deg[expected_seat][key]))
	var pose_transform_applied := expected_pose == ""
	var pose_min_delta := 0.0
	if expected_pose != "":
		pose_transform_applied = true
		pose_min_delta = 180.0
		for bone_name in RIDER_POSE_TARGET_BONES:
			if not pose_max_delta.has(str(bone_name)):
				pose_transform_applied = false
				pose_min_delta = 0.0
				continue
			var delta_value := float(pose_max_delta[str(bone_name)])
			pose_min_delta = min(pose_min_delta, delta_value)
			if delta_value < RIDER_POSE_MIN_DELTA_DEG:
				pose_transform_applied = false
		if pose_samples_checked and not pose_samples_ok:
			pose_transform_applied = false
	var expected_result := {
		"clip": clip_name,
		"seat_id": expected_seat,
		"track_count": track_info["track_count"],
		"bone_tracks": track_info["bone_tracks"],
		"rotation_3d_tracks": track_info["rotation_3d_tracks"],
		"position_3d_tracks": track_info["position_3d_tracks"],
		"scale_3d_tracks": track_info["scale_3d_tracks"],
		"root_hips_position_tracks": track_info["root_hips_position_tracks"],
		"root_hips_nonconstant_position_tracks": track_info["root_hips_nonconstant_position_tracks"],
		"target_seat_tracks": target_tracks,
		"target_seat_rotation_tracks": target_rotation_tracks,
		"target_seat_nonconstant_upper_tracks": target_nonconstant_upper_tracks,
		"target_seat_bind_names": target_bind_names,
		"root_motion_max_displacement_m": overall_root,
		"upper_body_max_motion_deg": target_upper_motion,
		"upper_body_moving_bones": target_moving,
		"other_rider_upper_body_max_motion_deg": other_max_deg,
		"expected_pose": expected_pose,
		"pose_transform_applied": pose_transform_applied,
		"pose_max_delta_deg": pose_max_delta,
		"pose_min_delta_deg": pose_min_delta,
		"pose_samples_checked": pose_samples_checked,
		"pose_samples_ok": pose_samples_ok,
		"pose_sample_max_error_deg": pose_sample_max_error,
		"pose_sample_angles_deg": pose_sample_angles,
		"seats": per_seat,
		"sampled_frames": times.size(),
	}
	return {"ok": true, "data": expected_result}

func compare_seat_groups(rider_runtime: Dictionary, seat_nodes: Dictionary, skeletons: Array, result: Dictionary) -> void:
	var seat_ids := rider_runtime.keys()
	seat_ids.sort()
	for i in range(seat_ids.size()):
		for j in range(i + 1, seat_ids.size()):
			var left: Dictionary = rider_runtime[seat_ids[i]]
			var right: Dictionary = rider_runtime[seat_ids[j]]
			for idx in left["bind_indices"]:
				if (right["bind_indices"] as Array).has(int(idx)):
					result["errors"].append("骑手骨架绑定组交叉: " + str(seat_ids[i]) + " / " + str(seat_ids[j]))
			if str(left["armature_group_bone"]) == str(right["armature_group_bone"]):
				result["errors"].append("骑手骨架根节点未独立: " + str(seat_ids[i]) + " / " + str(seat_ids[j]))
	for seat in seat_ids:
		var group: Dictionary = rider_runtime[seat]
		if not seat_nodes.has(seat):
			continue
		var seat_node := seat_nodes[seat] as Node3D
		var hips_index := int(group["hips_index"])
		var hips_origin := bone_global_origin(group["skeleton"] as Skeleton3D, hips_index)
		var own_distance := seat_node.global_position.distance_to(hips_origin)
		group["hips_rest_distance_m"] = own_distance
		if seat_ids.size() > 1:
			var nearest := str(seat)
			var nearest_distance := own_distance
			for other in seat_ids:
				if str(other) == str(seat):
					continue
				var other_seat := seat_nodes[other] as Node3D
				var distance := other_seat.global_position.distance_to(hips_origin)
				if distance < nearest_distance:
					nearest_distance = distance
					nearest = str(other)
			if nearest != str(seat):
				result["errors"].append("骑手 " + str(seat) + " 的头部未落在对应座位最近处")
		if own_distance > 0.20:
			result["errors"].append("骑手 " + str(seat) + " 与座位距离异常: " + str(snapped(own_distance, 0.0001)))

func run() -> void:
	var result: Dictionary = {"ok": false, "errors": []}
	if not ResourceLoader.exists("res://asset.glb"):
		result["errors"].append("asset.glb missing")
		print("WAS_MOUNT_VERIFY_JSON ", JSON.stringify(result))
		quit(1)
		return
	var packed := load("res://asset.glb") as PackedScene
	if packed == null:
		result["errors"].append("asset.glb failed to load as PackedScene")
		print("WAS_MOUNT_VERIFY_JSON ", JSON.stringify(result))
		quit(1)
		return
	var node := packed.instantiate()
	root.add_child(node)
	await process_frame
	var meshes: Array = node.find_children("*", "MeshInstance3D", true, false)
	var skeletons: Array = node.find_children("*", "Skeleton3D", true, false)
	var players: Array = node.find_children("*", "AnimationPlayer", true, false)
	result["meshes"] = meshes.size()
	result["skeletons"] = skeletons.size()
	result["players"] = players.size()
	if meshes.size() < 2:
		result["errors"].append("combined GLB must contain mount/vehicle mesh and rider mesh")
	if skeletons.is_empty():
		result["errors"].append("combined GLB has no Skeleton3D")
	if players.is_empty():
		result["errors"].append("combined GLB has no AnimationPlayer")
	if skeletons.is_empty() or players.is_empty():
		result["ok"] = result["errors"].is_empty()
		print("WAS_MOUNT_VERIFY_JSON ", JSON.stringify(result))
		quit(1)
		return

	var all_nodes: Array = []
	collect_nodes(node, all_nodes)
	var seat_nodes: Dictionary = {}
	var suppressed_count := 0
	for item in all_nodes:
		var extras := extras_of(item)
		if str(item.name).begins_with("WAS_SEAT_"):
			var sid := str(item.name).trim_prefix("WAS_SEAT_")
			if item is Node3D:
				seat_nodes[sid] = item
		if bool(extras.get("was_root_motion_suppressed", false)) or str(item.name).begins_with("WAS_SEAT_"):
			suppressed_count += 1
	var seats_found: Array = seat_nodes.keys()
	seats_found.sort()
	result["seats_found"] = seats_found
	result["root_motion_suppressed_nodes"] = suppressed_count
	if expected_riders > 0 and seat_nodes.size() < expected_riders:
		result["errors"].append("seat nodes missing for some riders")
	for seat in expected_seats:
		if not seat_nodes.has(str(seat)):
			result["errors"].append("missing seat node " + str(seat))
	if expected_riders > 0 and suppressed_count < expected_riders:
		result["errors"].append("rider root-motion suppression markers missing")

	var rider_runtime: Dictionary = {}
	var rider_groups_json: Dictionary = {}
	for mesh in meshes:
		var extras := extras_of(mesh)
		var sid := str(extras.get("was_rider_seat", ""))
		if sid == "":
			continue
		var skin = (mesh as MeshInstance3D).skin
		if skin == null:
			result["errors"].append("rider mesh " + str(mesh.name) + " has no Skin")
			continue
		var skeleton := skeleton_for_skin(meshes, skeletons, skin)
		if skeleton == null:
			result["errors"].append("rider mesh " + str(mesh.name) + " has no matching Skeleton3D")
			continue
		var bind_names: Array = []
		var bind_indices: Array = []
		var root_hips_indices: Array = []
		var upper_body_indices: Array = []
		var hips_index := -1
		for bind_index in range(skin.get_bind_count()):
			var bone_name := str(skin.get_bind_name(bind_index))
			var bone_index := skeleton.find_bone(bone_name)
			if bone_index < 0:
				result["errors"].append("rider skin bind bone missing in skeleton: " + bone_name)
				continue
			bind_names.append(bone_name)
			bind_indices.append(bone_index)
			var base_name := base_bone_name(bone_name)
			if base_name == "root" or base_name == "hips":
				root_hips_indices.append(bone_index)
			if UPPER_BODY_BASES.has(base_name):
				upper_body_indices.append(bone_index)
			if base_name == "hips":
				hips_index = bone_index
		if hips_index < 0:
			result["errors"].append("rider " + sid + " skeleton missing hips")
		var parent_index := skeleton.get_bone_parent(hips_index) if hips_index >= 0 else -1
		var group_bone := skeleton.get_bone_name(parent_index) if parent_index >= 0 else ""
		var ancestors: Array = []
		var cursor := hips_index
		while cursor >= 0:
			ancestors.append(str(skeleton.get_bone_name(cursor)))
			cursor = skeleton.get_bone_parent(cursor)
		rider_runtime[sid] = {
			"skeleton": skeleton,
			"mesh": mesh,
			"skin": skin,
			"skin_id": str(skin.get_instance_id()),
			"mesh_path": str(mesh.get_path()),
			"bind_names": bind_names,
			"bind_indices": bind_indices,
			"root_hips_indices": root_hips_indices,
			"upper_body_indices": upper_body_indices,
			"hips_index": hips_index,
			"armature_group_bone": group_bone,
			"ancestors": ancestors,
		}
		rider_groups_json[sid] = {
			"mesh_path": str(mesh.get_path()),
			"skin_path": str(skin.resource_path),
			"skin_instance_id": str(skin.get_instance_id()),
			"skeleton_path": str(skeleton.get_path()),
			"bind_count": bind_names.size(),
			"bind_names": bind_names,
			"bind_indices": bind_indices,
			"root_hips_indices": root_hips_indices,
			"upper_body_indices": upper_body_indices,
			"armature_group_bone": group_bone,
			"ancestor_bones": ancestors,
		}
	result["rider_groups"] = rider_groups_json
	if rider_runtime.size() < expected_riders:
		result["errors"].append("rider skin groups missing: expected=" + str(expected_riders) + " found=" + str(rider_runtime.size()))

	var clips: Array = []
	for item in players:
		var ap := item as AnimationPlayer
		for clip_name in ap.get_animation_list():
			if not clips.has(str(clip_name)):
				clips.append(str(clip_name))
	clips.sort()
	result["clips"] = clips
	for action_name in expected_rider_clips:
		if not clips.has(str(action_name["clip"])):
			result["errors"].append("missing rider action clip " + str(action_name["clip"]))
	for mount_action in expected_mount_actions:
		if not clips.has(str(mount_action)):
			result["errors"].append("missing mount action clip " + str(mount_action))
	for preserved_clip in expected_preserved_clips:
		if not clips.has(str(preserved_clip)):
			result["errors"].append("missing preserved real rider clip " + str(preserved_clip))
	if not expected_mount_actions.is_empty():
		var allowed_clips: Dictionary = {}
		for mount_action in expected_mount_actions:
			allowed_clips[str(mount_action)] = true
		for preserved_clip in expected_preserved_clips:
			allowed_clips[str(preserved_clip)] = true
		for clip_name in clips:
			if not allowed_clips.has(str(clip_name)):
				result["errors"].append("unexpected animation clip in composed GLB: " + str(clip_name))

	compare_seat_groups(rider_runtime, seat_nodes, skeletons, result)

	var rider_clip_names: Array = []
	for item in expected_rider_clips:
		rider_clip_names.append(str(item["clip"]))
	var rider_action_checks: Dictionary = {}
	var rider_action_checks_by_clip: Dictionary = {}
	var rider_root_nonconstant_tracks := 0
	var max_rider_root := 0.0
	for item in expected_rider_clips:
		var clip_name := str(item["clip"])
		var seat_id := str(item["seat_id"])
		var clip := find_clip(players, clip_name)
		if clip.is_empty():
			continue
		if not rider_runtime.has(seat_id):
			result["errors"].append("rider clip " + clip_name + " has no matching rider seat group " + seat_id)
			continue
		var ap := clip["player"] as AnimationPlayer
		var anim := clip["animation"] as Animation
		var track_info := collect_track_info(ap, anim, skeletons)
		var expected_pose := str(item.get("pose", ""))
		var expected_pose_samples: Dictionary = item.get("pose_expected_samples_deg", {}) if item.get("pose_expected_samples_deg", {}) is Dictionary else {}
		var eval_result := await evaluate_rider_clip(players, skeletons, rider_runtime, clip_name, seat_id, track_info, expected_pose, expected_pose_samples)
		if not bool(eval_result.get("ok", false)):
			result["errors"].append(str(eval_result.get("error", "rider clip evaluation failed")))
			continue
		var data: Dictionary = eval_result["data"]
		rider_action_checks_by_clip[clip_name] = data
		if bool(item.get("selected", false)) or not rider_action_checks.has(seat_id):
			rider_action_checks[seat_id] = data
		rider_root_nonconstant_tracks += int(data["root_hips_nonconstant_position_tracks"])
		max_rider_root = max(max_rider_root, float(data["root_motion_max_displacement_m"]))
		if int(data["bone_tracks"]) <= 0:
			result["errors"].append("rider clip has no real bone tracks: " + clip_name)
		if int(data["target_seat_rotation_tracks"]) <= 0:
			result["errors"].append("rider clip has no rotation track for target rider: " + clip_name)
		if int(data["target_seat_nonconstant_upper_tracks"]) <= 0:
			result["errors"].append("rider clip has no nonconstant upper-body track for target rider: " + clip_name)
		if (data["upper_body_moving_bones"] as Array).is_empty():
			result["errors"].append("rider clip upper-body bones are not moving: " + clip_name)
		if float(data["other_rider_upper_body_max_motion_deg"]) > 0.1:
			result["errors"].append("rider clip moves another rider's upper body: " + clip_name)
		if float(data["root_motion_max_displacement_m"]) > POSITION_TOLERANCE_M:
			result["errors"].append("rider clip root/hips displacement too large: " + clip_name + " = " + str(data["root_motion_max_displacement_m"]))
		if int(data["root_hips_nonconstant_position_tracks"]) > 0:
			result["errors"].append("rider clip has nonconstant root/hips position tracks: " + clip_name)
		if expected_pose != "" and not bool(data.get("pose_transform_applied", false)):
			result["errors"].append("rider pose transform not applied in Godot: pose=" + expected_pose + " clip=" + clip_name)
	result["rider_action_checks"] = rider_action_checks
	result["rider_action_checks_by_clip"] = rider_action_checks_by_clip
	result["rider_root_translation_tracks"] = rider_root_nonconstant_tracks
	result["rider_root_motion_max_displacement_m"] = max_rider_root

	# Evaluate mount clips for wheel rotation and seat motion with real AnimationPlayer seeks.
	var mount_clip_names: Array = []
	if not expected_mount_actions.is_empty():
		for mount_action in expected_mount_actions:
			if clips.has(str(mount_action)):
				mount_clip_names.append(str(mount_action))
	else:
		for item in clips:
			if not rider_clip_names.has(str(item)) and not expected_preserved_clips.has(str(item)):
				mount_clip_names.append(str(item))
	if mount_clip_names.is_empty():
		result["errors"].append("no mount/vehicle animation clips available")
	var wheel_specs: Array = normalize_wheel_specs()
	result["expected_wheel_specs"] = wheel_specs
	var mount_samples: Dictionary = {}
	for clip_name in mount_clip_names:
		var clip := find_clip(players, clip_name)
		if clip.is_empty():
			continue
		var ap := clip["player"] as AnimationPlayer
		var anim := clip["animation"] as Animation
		var track_info := collect_track_info(ap, anim, skeletons)
		var times := sample_times(anim.length)
		stop_and_reset(players, skeletons)
		await process_frame
		var wheel_quats: Dictionary = {}
		var wheel_locations: Dictionary = {}
		for spec in wheel_specs:
			var bone := str((spec as Dictionary)["bone"])
			var wheel_info := find_bone_in_skeletons(skeletons, bone)
			if not wheel_info.is_empty():
				wheel_quats[bone] = []
				wheel_locations[bone] = wheel_info
		var seat_positions: Dictionary = {}
		var seat_rotations: Dictionary = {}
		var hips_positions: Dictionary = {}
		var hips_rotations: Dictionary = {}
		for seat in rider_runtime.keys():
			seat_positions[seat] = []
			seat_rotations[seat] = []
			hips_positions[seat] = []
			hips_rotations[seat] = []
		for time_s in times:
			await seek_clip_settled(ap, clip_name, float(time_s), skeletons)
			for bone in wheel_quats.keys():
				var wheel_info: Dictionary = wheel_locations[bone]
				(wheel_quats[bone] as Array).append(
					(wheel_info["skeleton"] as Skeleton3D).get_bone_pose_rotation(int(wheel_info["index"]))
				)
			for seat in rider_runtime.keys():
				var group: Dictionary = rider_runtime[seat]
				var skeleton := group["skeleton"] as Skeleton3D
				if seat_nodes.has(seat):
					var seat_node := seat_nodes[seat] as Node3D
					(seat_positions[seat] as Array).append(seat_node.global_position)
					(seat_rotations[seat] as Array).append(transform_rotation(seat_node))
				(hips_positions[seat] as Array).append(bone_global_origin(skeleton, int(group["hips_index"])))
				if int(group["hips_index"]) >= 0:
					(hips_rotations[seat] as Array).append(bone_global_rotation(skeleton, int(group["hips_index"])))
		stop_and_reset(players, skeletons)

		for spec in wheel_specs:
			var bone := str((spec as Dictionary)["bone"])
			if not wheel_quats.has(bone):
				result["errors"].append("wheel bone missing during sampling: " + bone)
			elif (wheel_quats[bone] as Array).size() != times.size():
				result["errors"].append(
					"wheel sample array length mismatch: clip=" + clip_name + " bone=" + bone
					+ " samples=" + str((wheel_quats[bone] as Array).size()) + " expected=" + str(times.size())
				)
		for seat in seat_positions.keys():
			if (seat_positions[seat] as Array).size() != times.size() or (hips_positions[seat] as Array).size() != times.size() or (hips_rotations[seat] as Array).size() != times.size():
				result["errors"].append(
					"seat sample array length mismatch: clip=" + clip_name + " seat=" + str(seat)
					+ " seats=" + str((seat_positions[seat] as Array).size())
					+ " hips=" + str((hips_positions[seat] as Array).size())
					+ " hips_rotations=" + str((hips_rotations[seat] as Array).size()) + " expected=" + str(times.size())
				)
		var steps_by_bone: Dictionary = {}
		for bone in wheel_quats.keys():
			steps_by_bone[bone] = wheel_raw_steps(wheel_quats[bone] as Array)
		var wheel_verification: Dictionary
		if wheel_specs.is_empty():
			wheel_verification = {
				"ok": true, "required": false, "action": clip_name, "clip": clip_name,
				"all_wheels_same_action": true, "sample_count": times.size(), "axis_space": "bone_pose",
				"axis_consistent": true, "direction_consistent": true, "roll_ratio_ok": true,
				"sync_ok": true, "sync_max_error_deg": 0.0, "sync_tolerance_deg": 0.0,
				"roll_ratios": {}, "expected_roll_ratios": {}, "left_right": {"checked": false},
				"wheels": {}, "errors": [],
			}
		else:
			wheel_verification = evaluate_wheel_action(clip_name, wheel_specs, steps_by_bone, times.size())
			for spec in wheel_specs:
				var bone := str((spec as Dictionary)["bone"])
				if not wheel_quats.has(bone):
					wheel_verification["ok"] = false
					(wheel_verification["errors"] as Array).append("wheel bone missing from skeleton: " + bone)
					continue
				var reports: Dictionary = wheel_verification["wheels"]
				if not reports.has(bone):
					continue
				var rotation_keys := 0
				for entry in track_info["entries"]:
					if int(entry["type"]) == TRACK_ROTATION_3D and base_bone_name(str(entry["bone_name"])) == bone:
						rotation_keys = max(rotation_keys, int(entry["keys"]))
				var wheel_report: Dictionary = reports[bone]
				wheel_report["rotation_track_keys"] = rotation_keys
				wheel_report["max_angle_deg"] = float(wheel_report.get("total_turn_deg", 0.0))
				if rotation_keys <= 1:
					wheel_verification["ok"] = false
					(wheel_verification["errors"] as Array).append("wheel has no multi-key rotation track: " + bone)
		mount_samples[clip_name] = {
			"track_info": track_info,
			"wheel_reports": wheel_verification["wheels"],
			"wheel_verification": wheel_verification,
			"seat_positions": seat_positions,
			"seat_rotations": seat_rotations,
			"hips_positions": hips_positions,
			"hips_rotations": hips_rotations,
			"sample_count": times.size(),
		}

	var rolling_wheel_action_checks: Dictionary = {}
	var rolling_wheel_failures: Dictionary = {}
	if not wheel_specs.is_empty():
		for clip_name in mount_samples.keys():
			var verification: Dictionary = mount_samples[clip_name]["wheel_verification"]
			var reports: Dictionary = verification.get("wheels", {})
			var rotates := false
			for spec in wheel_specs:
				var bone := str((spec as Dictionary)["bone"])
				var turn := absf(float((reports.get(bone, {}) as Dictionary).get("total_turn_deg", 0.0)))
				if turn >= WHEEL_MIN_TURN_DEG:
					rotates = true
			if not rotates:
				continue
			rolling_wheel_action_checks[clip_name] = verification
			var all_turn := true
			for spec in wheel_specs:
				var bone := str((spec as Dictionary)["bone"])
				var turn := absf(float((reports.get(bone, {}) as Dictionary).get("total_turn_deg", 0.0)))
				if turn < WHEEL_MIN_TURN_DEG:
					all_turn = false
			if not bool(verification.get("ok", false)) or not all_turn:
				rolling_wheel_failures[clip_name] = verification.get("errors", [])
		for expected_action in expected_rolling_actions:
			var expected_name := str(expected_action)
			if not mount_samples.has(expected_name):
				rolling_wheel_failures[expected_name] = ["缺失应滚动动作片段"]
				continue
			if not rolling_wheel_action_checks.has(expected_name):
				rolling_wheel_failures[expected_name] = ["应滚动动作未产生满足最低阈值的轮轴旋转"]
		if not rolling_wheel_failures.is_empty():
			result["errors"].append("wheel rolling action checks failed in Godot: " + JSON.stringify(rolling_wheel_failures))
	result["rolling_wheel_action_checks"] = rolling_wheel_action_checks

	var wheel_rotation_deg: Dictionary = {}
	if wheel_specs.is_empty():
		result["wheel_verification"] = {
			"ok": true, "required": false, "action": "", "clip": "",
			"all_wheels_same_action": true, "sample_count": 0, "axis_space": "bone_pose",
			"axis_consistent": true, "direction_consistent": true, "roll_ratio_ok": true,
			"sync_ok": true, "sync_max_error_deg": 0.0, "sync_tolerance_deg": 0.0,
			"roll_ratios": {}, "expected_roll_ratios": {}, "left_right": {"checked": false},
			"wheels": {}, "errors": [],
		}
	else:
		var best_wheel_clip := ""
		var best_wheel_score := -1.0
		var best_wheel_data: Dictionary = {}
		var wheel_failures: Dictionary = {}
		for clip_name in mount_samples.keys():
			var sample_data: Dictionary = mount_samples[clip_name]
			var verification: Dictionary = sample_data["wheel_verification"]
			var score := 1.0e9
			var reports: Dictionary = verification.get("wheels", {})
			for spec in wheel_specs:
				var bone := str((spec as Dictionary)["bone"])
				var wheel_report: Dictionary = reports.get(bone, {})
				score = min(score, float(wheel_report.get("total_turn_deg", 0.0)))
			if bool(verification.get("ok", false)) and score >= WHEEL_MIN_TURN_DEG and score > best_wheel_score:
				best_wheel_score = score
				best_wheel_clip = str(clip_name)
				best_wheel_data = sample_data
			else:
				wheel_failures[str(clip_name)] = verification.get("errors", [])
		if best_wheel_clip == "":
			result["errors"].append("wheel same-action axis/direction/ratio/sync gate failed: " + JSON.stringify(wheel_failures))
			result["wheel_verification"] = {
				"ok": false, "required": true, "action": "", "clip": "", "wheels": {},
				"action_failures": wheel_failures, "errors": [JSON.stringify(wheel_failures)],
			}
		else:
			var best_verification: Dictionary = best_wheel_data["wheel_verification"]
			result["wheel_verification"] = best_verification
			var best_reports: Dictionary = best_verification.get("wheels", {})
			for spec in wheel_specs:
				var bone := str((spec as Dictionary)["bone"])
				if not best_reports.has(bone):
					result["errors"].append("wheel bone missing from selected wheel action: " + bone)
					continue
				var wheel_report: Dictionary = (best_reports[bone] as Dictionary).duplicate(true)
				wheel_report["clip"] = best_wheel_clip
				wheel_report["action"] = best_wheel_clip
				wheel_rotation_deg[bone] = wheel_report
				if int(wheel_report.get("rotation_track_keys", 0)) <= 1:
					result["errors"].append("wheel has no multi-key rotation track: " + bone)
				if float(wheel_report.get("total_turn_deg", 0.0)) < WHEEL_MIN_TURN_DEG:
					result["errors"].append("wheel did not rotate in Godot evaluator: " + bone)
	result["wheel_rotation_deg"] = wheel_rotation_deg

	var seat_action_checks: Dictionary = {}
	for clip_name in mount_samples.keys():
		var sample_data: Dictionary = mount_samples[clip_name]
		var seat_positions: Dictionary = sample_data["seat_positions"]
		var seat_rotations: Dictionary = sample_data["seat_rotations"]
		var hips_positions: Dictionary = sample_data["hips_positions"]
		var hips_rotations: Dictionary = sample_data["hips_rotations"]
		var sample_count := int(sample_data["sample_count"])
		var checks: Dictionary = {
			"pair_distance_min_m": {}, "follow_error_m": {},
			"rotation_follow_error_deg": {}, "rotation_travel_deg": {},
		}
		var seat_ids_for_check: Array = rider_runtime.keys()
		seat_ids_for_check.sort()
		for seat in seat_ids_for_check:
			var left := str(seat)
			var positions: Array = seat_positions.get(left, [])
			var hips_list: Array = hips_positions.get(left, [])
			var seat_rotations_list: Array = seat_rotations.get(left, [])
			var hips_rotations_list: Array = hips_rotations.get(left, [])
			if positions.size() != sample_count or hips_list.size() != sample_count or positions.size() != hips_list.size() or seat_rotations_list.size() != sample_count or hips_rotations_list.size() != sample_count:
				result["errors"].append(
					"seat/hips sample array length mismatch: clip=" + str(clip_name) + " seat=" + left
					+ " seat_samples=" + str(positions.size()) + " hips_samples=" + str(hips_list.size())
					+ " rotations=" + str(seat_rotations_list.size()) + " hips_rotations=" + str(hips_rotations_list.size())
					+ " expected=" + str(sample_count)
				)
				checks["follow_error_m"][left] = null
				checks["rotation_follow_error_deg"][left] = null
				checks["rotation_travel_deg"][left] = null
				continue
			var follow_error := 0.0
			for index in range(positions.size()):
				var seat_delta := (positions[index] as Vector3) - (positions[0] as Vector3)
				var hips_delta := (hips_list[index] as Vector3) - (hips_list[0] as Vector3)
				follow_error = max(follow_error, seat_delta.distance_to(hips_delta))
			checks["follow_error_m"][left] = follow_error
			if follow_error > 0.01:
				result["errors"].append("rider hips do not follow seat in Godot: clip=" + str(clip_name) + " seat=" + left + " error=" + str(follow_error))
			var rotation_follow_error := 0.0
			var rotation_travel := 0.0
			if not seat_rotations_list.is_empty():
				var rest_seat: Quaternion = (seat_rotations_list[0] as Quaternion).normalized()
				var rest_hips: Quaternion = (hips_rotations_list[0] as Quaternion).normalized()
				for index in range(seat_rotations_list.size()):
					var seat_now: Quaternion = (seat_rotations_list[index] as Quaternion).normalized()
					var hips_now: Quaternion = (hips_rotations_list[index] as Quaternion).normalized()
					var seat_delta := quat_world_delta(rest_seat, seat_now)
					var hips_delta := quat_world_delta(rest_hips, hips_now)
					rotation_travel = max(rotation_travel, quat_angle_deg(quat_shortest_delta(rest_seat, seat_now)))
					rotation_follow_error = max(rotation_follow_error, quat_angle_deg(quat_shortest_delta(seat_delta, hips_delta)))
			checks["rotation_follow_error_deg"][left] = rotation_follow_error
			checks["rotation_travel_deg"][left] = rotation_travel
			if rotation_follow_error > SEAT_ROTATION_SYNC_TOLERANCE_DEG:
				result["errors"].append("rider hips do not follow seat rotation in Godot: clip=" + str(clip_name) + " seat=" + left + " error_deg=" + str(rotation_follow_error))
		for i in range(seat_ids_for_check.size()):
			var left := str(seat_ids_for_check[i])
			var left_positions: Array = seat_positions.get(left, [])
			for j in range(i + 1, seat_ids_for_check.size()):
				var right := str(seat_ids_for_check[j])
				var right_positions: Array = seat_positions.get(right, [])
				var key := left + "|" + right
				if left_positions.size() != right_positions.size() or left_positions.size() != sample_count:
					result["errors"].append(
						"seat pair sample array length mismatch: clip=" + str(clip_name) + " pair=" + key
						+ " left=" + str(left_positions.size()) + " right=" + str(right_positions.size())
						+ " expected=" + str(sample_count)
					)
					checks["pair_distance_min_m"][key] = null
					continue
				var min_distance := 1.0e9
				for index in range(left_positions.size()):
					min_distance = min(min_distance, (left_positions[index] as Vector3).distance_to(right_positions[index] as Vector3))
				checks["pair_distance_min_m"][key] = min_distance
				if min_distance <= POSITION_TOLERANCE_M:
					result["errors"].append("seat transforms overlap in Godot: clip=" + str(clip_name) + " pair=" + key)
		seat_action_checks[str(clip_name)] = checks
	result["seat_action_checks"] = seat_action_checks

	var best_seat_clip := ""
	var best_seat_travel := -1.0
	for clip_name in mount_samples.keys():
		var seat_positions: Dictionary = mount_samples[clip_name]["seat_positions"]
		var total_travel := 0.0
		for seat in seat_positions.keys():
			var samples: Array = seat_positions[seat]
			if samples.size() > 1:
				var peak_travel := 0.0
				for index in range(samples.size()):
					peak_travel = max(peak_travel, (samples[0] as Vector3).distance_to(samples[index] as Vector3))
				total_travel += peak_travel
		if total_travel > best_seat_travel:
			best_seat_travel = total_travel
			best_seat_clip = str(clip_name)
	var seat_verification: Dictionary = {}
	if best_seat_clip != "":
		var seat_positions: Dictionary = mount_samples[best_seat_clip]["seat_positions"]
		var seat_rotations: Dictionary = mount_samples[best_seat_clip]["seat_rotations"]
		var hips_positions: Dictionary = mount_samples[best_seat_clip]["hips_positions"]
		var seat_checks: Dictionary = seat_action_checks.get(best_seat_clip, {})
		var seats_json: Dictionary = {}
		var pair_rest: Dictionary = {}
		var pair_min: Dictionary = {}
		var seat_ids: Array = rider_runtime.keys()
		seat_ids.sort()
		for i in range(seat_ids.size()):
			var left := str(seat_ids[i])
			var left_positions: Array = seat_positions.get(left, [])
			var hips_list: Array = hips_positions.get(left, [])
			if left_positions.is_empty():
				result["errors"].append("seat has no samples: clip=" + best_seat_clip + " seat=" + left)
				continue
			var travel := 0.0
			var peak_index := 0
			for index in range(left_positions.size()):
				var distance := (left_positions[0] as Vector3).distance_to(left_positions[index] as Vector3)
				if distance > travel:
					travel = distance
					peak_index = index
			var follow_error := 180.0
			if left_positions.size() == hips_list.size():
				follow_error = 0.0
				for index in range(left_positions.size()):
					var seat_delta := (left_positions[index] as Vector3) - (left_positions[0] as Vector3)
					var hips_delta := (hips_list[index] as Vector3) - (hips_list[0] as Vector3)
					follow_error = max(follow_error, seat_delta.distance_to(hips_delta))
			var own_seat_distance := 180.0
			if left_positions.size() == hips_list.size() and not left_positions.is_empty():
				own_seat_distance = (left_positions[0] as Vector3).distance_to(hips_list[0] as Vector3)
			seats_json[left] = {
				"rest_world": vec3_json(left_positions[0] as Vector3),
				"rest_rotation_quaternion": quat_json(seat_rotations[left][0] as Quaternion),
				"peak_world": vec3_json(left_positions[peak_index] as Vector3),
				"peak_rotation_quaternion": quat_json(seat_rotations[left][peak_index] as Quaternion),
				"max_travel_rotation_deg": float((seat_checks.get("rotation_travel_deg", {}) as Dictionary).get(left, 0.0)),
				"max_travel_m": travel,
				"hips_follow_error_m": follow_error,
				"hips_rotation_follow_error_deg": float((seat_checks.get("rotation_follow_error_deg", {}) as Dictionary).get(left, 0.0)),
				"hips_rest_distance_m": own_seat_distance,
			}
			if follow_error > 0.01:
				result["errors"].append("rider hips do not follow seat " + left + " in Godot: " + str(follow_error))
			for j in range(i + 1, seat_ids.size()):
				var right := str(seat_ids[j])
				var right_positions: Array = seat_positions.get(right, [])
				var key := left + "|" + right
				if left_positions.size() != right_positions.size() or left_positions.is_empty():
					result["errors"].append("seat pair sample array length mismatch in summary: " + key)
					pair_rest[key] = null
					pair_min[key] = null
					continue
				var min_distance := 1.0e9
				for index in range(left_positions.size()):
					min_distance = min(min_distance, (left_positions[index] as Vector3).distance_to(right_positions[index] as Vector3))
				pair_rest[key] = (left_positions[0] as Vector3).distance_to(right_positions[0] as Vector3)
				pair_min[key] = min_distance
				if min_distance <= POSITION_TOLERANCE_M:
					result["errors"].append("seat transforms overlap in Godot: " + key)
		seat_verification = {
			"clip": best_seat_clip,
			"sample_count": mount_samples[best_seat_clip]["sample_count"],
			"pair_distance_rest_m": pair_rest,
			"pair_distance_min_m": pair_min,
			"seats": seats_json,
			"all_actions_checked": seat_action_checks.keys(),
		}
	result["seat_verification"] = seat_verification

	var bone_count := 0
	var bone_names: Array = []
	for item in skeletons:
		var skeleton := item as Skeleton3D
		bone_count += skeleton.get_bone_count()
		for index in range(skeleton.get_bone_count()):
			bone_names.append(str(skeleton.get_bone_name(index)))
	result["bone_count"] = bone_count
	result["bone_names"] = bone_names
	if expected_riders > 0 and not bone_names.has("hips") and not bone_names.has("hips_2"):
		result["errors"].append("rider skeleton missing hips bone")
	if expected_riders > 0 and not bone_names.has("root") and not bone_names.has("root_2"):
		# Rider rigs may not have a root bone; the mount/vehicle must still expose one.
		if not bone_names.has("root"):
			result["errors"].append("mount/vehicle root bone missing")
	for wheel in expected_wheels:
		if not bone_names.has(str(wheel)):
			result["errors"].append("wheel bone missing " + str(wheel))

	result["ok"] = (result["errors"] as Array).is_empty()
	print("WAS_MOUNT_VERIFY_JSON ", JSON.stringify(result))
	quit(0 if result["ok"] else 1)
'''


def verify_mount_glb(
    settings: Settings,
    *,
    glb_path: Path,
    out_dir: Path,
    expected_riders: int,
    expected_seats: list[str],
    expected_rider_actions: list[str],
    expected_wheels: list[str],
    expected_wheel_specs: list[dict[str, Any]] | None = None,
    expected_rider_clips: list[dict[str, Any]] | None = None,
    expected_mount_actions: list[str] | None = None,
    expected_preserved_clips: list[str] | None = None,
    expected_rolling_actions: list[str] | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    project_dir = out_dir / "godot_mount_project"
    report: dict[str, Any] = {"ok": False, "source_glb": str(glb_path), "project_dir": str(project_dir), "steps": [], "errors": []}
    godot = str(effective_tool_path(settings, "godot_path"))
    if not Path(godot).is_file():
        report["errors"].append(f"Godot 不存在: {godot}")
        return report
    if not Path(glb_path).is_file():
        report["errors"].append(f"GLB 不存在: {glb_path}")
        return report
    if project_dir.exists():
        shutil.rmtree(project_dir)
    project_dir.mkdir(parents=True)
    (project_dir / "project.godot").write_text(PROJECT_FILE, encoding="utf-8")
    shutil.copy2(glb_path, project_dir / "asset.glb")
    rider_clips = list(expected_rider_clips or [])
    if not rider_clips:
        rider_clips = [
            {"seat_id": seat, "clip": clip}
            for seat, clip in zip(expected_seats, expected_rider_actions)
        ]
    wheel_specs: list[dict[str, Any]] = []
    for raw_spec in (expected_wheel_specs or []):
        if not isinstance(raw_spec, dict):
            continue
        bone = str(raw_spec.get("bone") or "").strip()
        if not bone:
            continue
        side = str(raw_spec.get("side") or "").strip().upper()
        radius = float(raw_spec.get("radius") or 1.0)
        wheel_specs.append({"bone": bone, "side": side, "radius": radius})
    if not wheel_specs:
        for raw_wheel in expected_wheels:
            bone = str(raw_wheel)
            side = "L" if bone.endswith(("_L", ".L")) else ("R" if bone.endswith(("_R", ".R")) else "")
            wheel_specs.append({"bone": bone, "side": side, "radius": 1.0})
    script = (
        VERIFY_GD.replace("__EXPECTED_RIDERS__", str(int(expected_riders)))
        .replace("__EXPECTED_SEATS__", json.dumps(expected_seats, ensure_ascii=False))
        .replace("__EXPECTED_RIDER_CLIPS__", json.dumps(rider_clips, ensure_ascii=False))
        .replace("__EXPECTED_WHEELS__", json.dumps(expected_wheels, ensure_ascii=False))
        .replace("__EXPECTED_WHEEL_SPECS__", json.dumps(wheel_specs, ensure_ascii=False))
        .replace("__EXPECTED_MOUNT_ACTIONS__", json.dumps(list(expected_mount_actions or []), ensure_ascii=False))
        .replace("__EXPECTED_PRESERVED_CLIPS__", json.dumps(list(expected_preserved_clips or []), ensure_ascii=False))
        .replace("__EXPECTED_ROLLING_ACTIONS__", json.dumps(list(expected_rolling_actions or []), ensure_ascii=False))
    )
    (project_dir / "verify_mount.gd").write_text(script, encoding="utf-8")
    temp_dir = project_dir / ".tmp"
    first = subprocess.run(
        [godot, "--headless", "--path", str(project_dir), "--import"],
        text=True, capture_output=True, timeout=timeout,
        env=clean_subprocess_env(temp_dir=temp_dir),
    )
    report["steps"].append({"name": "import", "returncode": first.returncode, "stderr_tail": first.stderr[-500:]})
    if first.returncode != 0:
        report["errors"].append("Godot 导入失败: " + (first.stderr or first.stdout)[-700:])
        return report
    result = subprocess.run(
        [godot, "--headless", "--path", str(project_dir), "-s", "res://verify_mount.gd"],
        text=True, capture_output=True, timeout=timeout,
        env=clean_subprocess_env(temp_dir=temp_dir),
    )
    report["steps"].append({"name": "verify", "returncode": result.returncode, "stdout_tail": result.stdout[-2500:], "stderr_tail": result.stderr[-500:]})
    parsed = None
    for line in (result.stdout or "").splitlines():
        if line.startswith("WAS_MOUNT_VERIFY_JSON "):
            try:
                parsed = json.loads(line[len("WAS_MOUNT_VERIFY_JSON "):])
            except json.JSONDecodeError:
                parsed = None
    if parsed is None:
        report["errors"].append("Godot 未返回 WAS_MOUNT_VERIFY_JSON")
        return report
    report["godot_result"] = parsed
    report["ok"] = bool(parsed.get("ok")) and result.returncode == 0
    if not report["ok"]:
        report["errors"].extend(str(x) for x in parsed.get("errors") or ["Godot 组合验收失败"])
    return report
