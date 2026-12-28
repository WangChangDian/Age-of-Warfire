from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .subprocess_env import clean_subprocess_env

PROJECT_FILE = """config_version=5
[application]
config/name=\"WAS local verification\"
[rendering]
renderer/rendering_method=\"gl_compatibility\"
"""

GODOT_ANIMATION_VERIFY_RULE_VERSION = "godot-animation-coverage-v2"

VERIFY_GD = r'''extends SceneTree
var result: Dictionary = {}
var mode: String = "__MODE__"
var expected_bones: int = __EXPECTED_BONES__
var expected_action: String = "__EXPECTED_ACTION__"
var require_bend: bool = __REQUIRE_BEND__
var expected_actions: Variant = __EXPECTED_ACTIONS__
const RULE_VERSION := "godot-animation-coverage-v2"
const DEFORM_SAMPLE_LIMIT := 128
const DEFORM_SAMPLE_FRAMES := 17
const DEFORM_EPSILON_M := 0.00001
const ROOT_MOTION_EPSILON_M := 0.0001
const LOCAL_POSE_EPSILON_DEG := 0.001
const LOCAL_POSE_EPSILON_M := 0.000001

func _initialize() -> void:
    call_deferred("run")

func finish(ok: bool, reason: String = "") -> void:
    result["ok"] = ok
    result["reason"] = reason
    result["mode"] = mode
    result["rule_version"] = RULE_VERSION
    print("WAS_VERIFY_JSON ", JSON.stringify(result))
    quit(0 if ok else 1)

func sampled_vertex_indices(vertex_count: int) -> PackedInt32Array:
    var indices := PackedInt32Array()
    if vertex_count <= 0:
        return indices
    var sample_count: int = mini(vertex_count, DEFORM_SAMPLE_LIMIT)
    if sample_count == 1:
        indices.append(0)
        return indices
    var previous := -1
    for sample_index in range(sample_count):
        var vertex_index := int(round(float(sample_index) * float(vertex_count - 1) / float(sample_count - 1)))
        if vertex_index != previous:
            indices.append(vertex_index)
            previous = vertex_index
    return indices

func skin_sampled_vertices(mi: MeshInstance3D, sk: Skeleton3D, indices: PackedInt32Array) -> PackedVector3Array:
    var output := PackedVector3Array()
    if mi.mesh == null or mi.skin == null or indices.is_empty():
        return output
    var skin: Skin = mi.skin
    var bind_poses: Array = []
    bind_poses.resize(sk.get_bone_count())
    for bone_index in range(sk.get_bone_count()):
        bind_poses[bone_index] = Transform3D.IDENTITY
    for bind_index in range(skin.get_bind_count()):
        var bind_name := str(skin.get_bind_name(bind_index))
        var bone_index := sk.find_bone(bind_name) if bind_name != "" else skin.get_bind_bone(bind_index)
        if bone_index >= 0 and bone_index < bind_poses.size():
            bind_poses[bone_index] = skin.get_bind_pose(bind_index)
    var global_poses: Array = []
    global_poses.resize(sk.get_bone_count())
    for bone_index in range(sk.get_bone_count()):
        global_poses[bone_index] = sk.get_bone_global_pose(bone_index)
    for surface_index in range(mi.mesh.get_surface_count()):
        var arrays := mi.mesh.surface_get_arrays(surface_index)
        if arrays.size() <= Mesh.ARRAY_WEIGHTS or arrays.size() <= Mesh.ARRAY_BONES:
            continue
        var vertices = arrays[Mesh.ARRAY_VERTEX]
        var bones = arrays[Mesh.ARRAY_BONES]
        var weights = arrays[Mesh.ARRAY_WEIGHTS]
        if vertices == null or bones == null or weights == null:
            continue
        if weights.size() < vertices.size() * 4 or bones.size() < vertices.size() * 4:
            continue
        for vertex_index in indices:
            if vertex_index < 0 or vertex_index >= vertices.size():
                continue
            var vertex: Vector3 = vertices[vertex_index]
            var skinned := Vector3.ZERO
            for influence in range(4):
                var weight := float(weights[vertex_index * 4 + influence])
                if weight <= 0.0000001:
                    continue
                var bone_index := int(bones[vertex_index * 4 + influence])
                if bone_index < 0 or bone_index >= sk.get_bone_count():
                    continue
                var skin_transform: Transform3D = global_poses[bone_index] * bind_poses[bone_index]
                skinned += (skin_transform * vertex) * weight
            output.append(skinned)
    return output

func max_pair_distance_delta(rest: PackedVector3Array, posed: PackedVector3Array) -> float:
    var maximum := 0.0
    var count: int = mini(rest.size(), posed.size())
    for left in range(count):
        for right in range(left + 1, count):
            var rest_distance := rest[left].distance_to(rest[right])
            var posed_distance := posed[left].distance_to(posed[right])
            maximum = max(maximum, abs(rest_distance - posed_distance))
    return maximum

func analyze_clip_deformation(ap: AnimationPlayer, skinned: Array, sk: Skeleton3D, clip_name: String) -> Dictionary:
    var clip := ap.get_animation(clip_name)
    var evidence := {
        "clip": clip_name, "deform_required": true,
        "duration_seconds": clip.length, "sample_frames": DEFORM_SAMPLE_FRAMES,
        "sampled_vertices": 0, "max_deformation_m": 0.0,
        "max_raw_displacement_m": 0.0, "moved_vertices": 0,
        "non_root_local_pose_changed": false, "pure_root_motion": false,
        "motion_class": "unclassified", "moved_root_bones": [], "moved_non_root_bones": [],
        "max_non_root_rotation_deg": 0.0, "max_non_root_translation_m": 0.0,
        "rigid_mesh_motion": false,
        "passed": false, "reason": "",
    }
    # Name-independent motion analysis: every clip is sampled from the actual
    # Godot-imported animation.  There is deliberately no clip-name exemption.
    ap.play(clip_name)
    ap.seek(0.0, true)
    sk.force_update_all_bone_transforms()
    var rest_meshes: Array = []
    var vertex_count := 0
    for item in skinned:
        var mi := item["mesh"] as MeshInstance3D
        var mesh_sk := item["skeleton"] as Skeleton3D
        var arrays_count := 0
        for surface_index in range(mi.mesh.get_surface_count()):
            var arr := mi.mesh.surface_get_arrays(surface_index)
            if arr.size() > Mesh.ARRAY_VERTEX and arr[Mesh.ARRAY_VERTEX] != null:
                arrays_count = max(arrays_count, arr[Mesh.ARRAY_VERTEX].size())
        var indices := sampled_vertex_indices(arrays_count)
        vertex_count = max(vertex_count, arrays_count)
        rest_meshes.append({"mesh": mi, "skeleton": mesh_sk, "indices": indices, "rest": skin_sampled_vertices(mi, mesh_sk, indices)})
    evidence["sampled_vertices"] = vertex_count
    var rest_pose_rotation: Array = []
    var rest_pose_position: Array = []
    rest_pose_rotation.resize(sk.get_bone_count())
    rest_pose_position.resize(sk.get_bone_count())
    for bone_index in range(sk.get_bone_count()):
        rest_pose_rotation[bone_index] = sk.get_bone_pose_rotation(bone_index)
        rest_pose_position[bone_index] = sk.get_bone_pose_position(bone_index)
    var non_root_changed := false
    var moved_root_bones: Array = []
    var moved_non_root_bones: Array = []
    var max_non_root_rotation_deg := 0.0
    var max_non_root_translation_m := 0.0
    var maximum_raw := 0.0
    var moved := 0
    var maximum_deformation := 0.0
    for frame_index in range(DEFORM_SAMPLE_FRAMES):
        var time := 0.0 if DEFORM_SAMPLE_FRAMES <= 1 else clip.length * float(frame_index) / float(DEFORM_SAMPLE_FRAMES - 1)
        ap.seek(time, true)
        sk.force_update_all_bone_transforms()
        for bone_index in range(sk.get_bone_count()):
            var rotation_delta := rad_to_deg((rest_pose_rotation[bone_index] as Quaternion).angle_to(sk.get_bone_pose_rotation(bone_index)))
            var position_delta := (rest_pose_position[bone_index] as Vector3).distance_to(sk.get_bone_pose_position(bone_index))
            if rotation_delta <= LOCAL_POSE_EPSILON_DEG and position_delta <= LOCAL_POSE_EPSILON_M:
                continue
            var bone_name := sk.get_bone_name(bone_index)
            if sk.get_bone_parent(bone_index) < 0:
                if not moved_root_bones.has(bone_name):
                    moved_root_bones.append(bone_name)
            else:
                non_root_changed = true
                if not moved_non_root_bones.has(bone_name):
                    moved_non_root_bones.append(bone_name)
                max_non_root_rotation_deg = max(max_non_root_rotation_deg, rotation_delta)
                max_non_root_translation_m = max(max_non_root_translation_m, position_delta)
        for item in rest_meshes:
            var posed := skin_sampled_vertices(item["mesh"] as MeshInstance3D, item["skeleton"] as Skeleton3D, item["indices"] as PackedInt32Array)
            var rest: PackedVector3Array = item["rest"]
            maximum_deformation = max(maximum_deformation, max_pair_distance_delta(rest, posed))
            var local_raw := 0.0
            for vertex_index in range(min(rest.size(), posed.size())):
                var delta := rest[vertex_index].distance_to(posed[vertex_index])
                local_raw = max(local_raw, delta)
                if delta > DEFORM_EPSILON_M:
                    moved += 1
            maximum_raw = max(maximum_raw, local_raw)
    evidence["max_deformation_m"] = maximum_deformation
    evidence["max_raw_displacement_m"] = maximum_raw
    evidence["moved_vertices"] = moved
    evidence["non_root_local_pose_changed"] = non_root_changed
    evidence["moved_root_bones"] = moved_root_bones
    evidence["moved_non_root_bones"] = moved_non_root_bones
    evidence["max_non_root_rotation_deg"] = max_non_root_rotation_deg
    evidence["max_non_root_translation_m"] = max_non_root_translation_m
    var deformed := maximum_deformation > DEFORM_EPSILON_M
    var pure_root := maximum_raw > ROOT_MOTION_EPSILON_M and not non_root_changed
    var rigid_articulated := maximum_raw > ROOT_MOTION_EPSILON_M and maximum_deformation <= DEFORM_EPSILON_M and non_root_changed and not moved_non_root_bones.is_empty()
    var motion_class := "zero_motion"
    var passed := false
    if deformed:
        motion_class = "skinned_deformation"
        passed = true
    elif pure_root:
        motion_class = "pure_root_motion"
        passed = true
    elif rigid_articulated:
        motion_class = "rigid_articulated_motion"
        passed = true
    evidence["motion_class"] = motion_class
    evidence["rigid_mesh_motion"] = rigid_articulated
    evidence["deform_required"] = motion_class != "rigid_articulated_motion"
    evidence["pure_root_motion"] = pure_root
    evidence["passed"] = passed
    if not evidence["passed"]:
        evidence["reason"] = "zero_skin_deformation: action=%s max_deformation=%.8fm max_raw_displacement=%.8fm moved_vertices=%d non_root_pose_changed=%s motion_class=%s" % [
            clip_name, maximum_deformation, maximum_raw, moved, str(non_root_changed), motion_class
        ]
    ap.stop()
    return evidence

func run() -> void:
    if not ResourceLoader.exists("res://asset.glb"):
        finish(false, "asset.glb 不存在")
        return
    var packed = load("res://asset.glb")
    if packed == null:
        finish(false, "资源加载失败")
        return
    var node = packed.instantiate()
    root.add_child(node)
    var meshes = node.find_children("*", "MeshInstance3D", true, false)
    var skeletons = node.find_children("*", "Skeleton3D", true, false)
    var players = node.find_children("*", "AnimationPlayer", true, false)
    result["meshes"] = meshes.size()
    result["skeletons"] = skeletons.size()
    result["players"] = players.size()
    if meshes.is_empty():
        finish(false, "没有 MeshInstance3D")
        return
    var total_surfaces := 0
    var total_triangles := 0
    for mesh_node in meshes:
        var mi := mesh_node as MeshInstance3D
        if mi.mesh == null:
            continue
        total_surfaces += mi.mesh.get_surface_count()
        for si in range(mi.mesh.get_surface_count()):
            var arrays := mi.mesh.surface_get_arrays(si)
            var idx = arrays[Mesh.ARRAY_INDEX]
            if idx != null and typeof(idx) != TYPE_NIL:
                total_triangles += int(idx.size() / 3)
    result["surfaces"] = total_surfaces
    result["triangles"] = total_triangles
    if mode == "static":
        result["has_skeleton"] = not skeletons.is_empty()
        if skeletons.is_empty() and players.is_empty():
            finish(true, "")
        else:
            finish(false, "静态资产不应包含骨架或动画播放器")
        return

    if skeletons.is_empty() or (mode != "skin" and players.is_empty()):
        finish(false, "动态资产缺少 Skeleton3D 或 AnimationPlayer")
        return
    var sk := skeletons[0] as Skeleton3D
    var bone_count := sk.get_bone_count()
    var bind_count := 0
    var skinned_meshes := 0
    var skinned_entries: Array = []
    for mesh_candidate in meshes:
        var candidate := mesh_candidate as MeshInstance3D
        if candidate.skin != null:
            skinned_meshes += 1
            bind_count = max(bind_count, candidate.skin.get_bind_count())
            var entry_sk: Skeleton3D = null
            if candidate.skeleton != NodePath(""):
                entry_sk = candidate.get_node_or_null(candidate.skeleton) as Skeleton3D
            if entry_sk == null:
                entry_sk = sk
            skinned_entries.append({"mesh": candidate, "skeleton": entry_sk})
    result["bones"] = bone_count
    result["binds"] = bind_count
    result["skinned_meshes"] = skinned_meshes
    if bone_count != expected_bones or bind_count != expected_bones:
        finish(false, "骨骼或 bind 数量不匹配")
        return
    if mode == "skin":
        finish(true, "")
        return
    var ap := players[0] as AnimationPlayer
    var clips: Array = []
    for clip in ap.get_animation_list():
        clips.append(str(clip))
    result["clips"] = clips
    result["loaded_clips"] = clips.duplicate()
    var seen_loaded: Dictionary = {}
    for clip_name in clips:
        if seen_loaded.has(clip_name):
            finish(false, "animation_coverage_mismatch: loaded_duplicate=" + str(clip_name))
            return
        seen_loaded[clip_name] = true
    var declared_clips: Array = []
    var declared_provided: bool = typeof(expected_actions) == TYPE_ARRAY
    if declared_provided:
        for raw_name in expected_actions:
            declared_clips.append(str(raw_name))
    result["declared_clips"] = declared_clips.duplicate()
    if declared_provided:
        var seen_declared: Dictionary = {}
        for declared_name in declared_clips:
            if seen_declared.has(declared_name):
                finish(false, "animation_coverage_mismatch: declared_duplicate=" + str(declared_name))
                return
            seen_declared[declared_name] = true
        var loaded_sorted := clips.duplicate()
        loaded_sorted.sort()
        var declared_sorted := declared_clips.duplicate()
        declared_sorted.sort()
        for loaded_name in loaded_sorted:
            if not declared_sorted.has(loaded_name):
                finish(false, "animation_coverage_mismatch: undeclared_loaded_clip=" + str(loaded_name) + " declared=" + str(declared_sorted) + " loaded=" + str(loaded_sorted))
                return
        for declared_name in declared_sorted:
            if not loaded_sorted.has(declared_name):
                finish(false, "缺少预期动作: " + str(declared_name) + " (animation_coverage_mismatch declared=" + str(declared_sorted) + " loaded=" + str(loaded_sorted) + ")")
                return
    if clips.is_empty():
        finish(false, "动态资产没有任何动作片段")
        return
    if skinned_entries.is_empty():
        finish(false, "动态资产没有可求值的蒙皮网格")
        return
    # Coverage is always the complete set of clips actually loaded by Godot.
    # expected_action is only an optional extra assertion; it never narrows this list.
    var clips_to_check: Array = clips.duplicate()
    var deformation_checks: Dictionary = {}
    var deformation_failures: Array = []
    for clip_name in clips_to_check:
        var clip_key := str(clip_name)
        var evidence := analyze_clip_deformation(ap, skinned_entries, sk, clip_key)
        deformation_checks[clip_key] = evidence
        if not bool(evidence["passed"]):
            deformation_failures.append(str(evidence["reason"]))
    result["deformation_checks"] = deformation_checks
    result["checked_clips"] = clips.duplicate()
    result["coverage_complete"] = deformation_failures.is_empty()
    if not deformation_failures.is_empty():
        finish(false, "蒙皮形变门禁失败: " + "；".join(deformation_failures))
        return
    if not require_bend:
        var sample_name: String = expected_action if expected_action != "" and ap.has_animation(expected_action) else str(clips[0])
        var sample_anim := ap.get_animation(sample_name)
        result["sampled_clip"] = sample_name
        result["clip_duration"] = sample_anim.length
        finish(true, "")
        return
    if not ap.has_animation(expected_action):
        finish(false, "缺少预期动作: " + expected_action)
        return
    var joint := sk.find_bone("forearm.R")
    if joint < 0:
        joint = sk.find_bone("forearm_R")
    if joint < 0:
        finish(false, "找不到 forearm.R 骨骼")
        return
    var anim := ap.get_animation(expected_action)
    result["clip_duration"] = anim.length
    ap.play(expected_action)
    ap.seek(0.0, true)
    var q0 := sk.get_bone_pose_rotation(joint)
    ap.seek(0.5, true)
    var q1 := sk.get_bone_pose_rotation(joint)
    var delta := rad_to_deg(q0.angle_to(q1))
    result["right_forearm_delta_deg"] = delta
    if abs(delta - 65.0) > 0.5:
        finish(false, "右前臂弯曲角度不在 65°±0.5° 内")
        return
    if abs(anim.length - 1.0) > 0.001:
        finish(false, "动作时长不是 1.0s")
        return
    finish(true, "")
'''


def _run_godot(godot: str, project_dir: Path, *args: str, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [godot, "--headless", "--path", str(project_dir), *args],
        text=True,
        capture_output=True,
        timeout=timeout,
        env=clean_subprocess_env(temp_dir=project_dir / ".tmp"),
    )


def _disable_animation_optimizer(import_file: Path) -> bool:
    if not import_file.is_file():
        return False
    text = import_file.read_text(encoding="utf-8")
    if "_subresources={}" not in text:
        return False
    replacement = '''_subresources={
"nodes": {
"PATH:AnimationPlayer": {
"optimizer/enabled": false
}
}
}'''
    import_file.write_text(text.replace("_subresources={}", replacement, 1), encoding="utf-8")
    return True


def verify_glb(
    *,
    godot_path: str,
    glb_path: str | Path,
    out_dir: str | Path,
    mode: str = "rig",
    expected_bones: int = 18,
    expected_action: str = "elbow_test",
    timeout: int = 120,
    require_bend: bool = True,
    expected_actions: list[str] | None = None,
) -> dict[str, Any]:
    """Run a real Godot 4.8 headless import/instantiate/animation check."""
    godot = str(godot_path)
    source = Path(glb_path).resolve()
    out = Path(out_dir).resolve()
    project_dir = out / "godot_verify_project"
    report: dict[str, Any] = {
        "ok": False,
        "mode": mode,
        "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION,
        "godot": godot,
        "source_glb": str(source),
        "project_dir": str(project_dir),
        "errors": [],
        "steps": [],
    }
    if not Path(godot).is_file():
        report["errors"].append(f"Godot 可执行文件不存在: {godot}")
        return report
    if not source.is_file():
        report["errors"].append(f"GLB 不存在: {source}")
        return report
    if project_dir.exists():
        shutil.rmtree(project_dir)
    project_dir.mkdir(parents=True)
    (project_dir / "project.godot").write_text(PROJECT_FILE, encoding="utf-8")
    shutil.copy2(source, project_dir / "asset.glb")
    script = (
        VERIFY_GD.replace("__MODE__", mode)
        .replace("__EXPECTED_BONES__", str(int(expected_bones)))
        .replace("__EXPECTED_ACTION__", expected_action)
        .replace("__REQUIRE_BEND__", "true" if require_bend else "false")
        .replace(
            "__EXPECTED_ACTIONS__",
            "null" if expected_actions is None else json.dumps([str(item) for item in expected_actions], ensure_ascii=False),
        )
    )
    (project_dir / "verify.gd").write_text(script, encoding="utf-8")

    first = _run_godot(godot, project_dir, "--import", timeout=timeout)
    report["steps"].append({"name": "import_initial", "returncode": first.returncode, "stdout_tail": first.stdout[-500:], "stderr_tail": first.stderr[-500:]})
    if first.returncode != 0:
        report["errors"].append(f"Godot 首次导入失败: {(first.stderr or first.stdout)[-800:]}")
        return report
    if mode == "rig":
        changed = _disable_animation_optimizer(project_dir / "asset.glb.import")
        report["optimizer_disabled"] = changed
        if not changed:
            report["errors"].append("未找到或未能修改 asset.glb.import 的动画优化器配置")
            return report
        # Editing the .import file alone can share the same second-resolution
        # mtime as the first imported scene; force a clean re-import so the
        # optimizer flag is definitely applied (Godot 4.8).
        imported_cache = project_dir / ".godot" / "imported"
        if imported_cache.exists():
            shutil.rmtree(imported_cache, ignore_errors=True)
        second = _run_godot(godot, project_dir, "--import", timeout=timeout)
        report["steps"].append({"name": "import_optimizer_disabled", "returncode": second.returncode, "stdout_tail": second.stdout[-500:], "stderr_tail": second.stderr[-500:]})
        if second.returncode != 0:
            report["errors"].append(f"Godot 二次导入失败: {(second.stderr or second.stdout)[-800:]}")
            return report

    result = _run_godot(godot, project_dir, "-s", "res://verify.gd", timeout=timeout)
    report["steps"].append({"name": "verify", "returncode": result.returncode, "stdout_tail": result.stdout[-1500:], "stderr_tail": result.stderr[-800:]})
    parsed = None
    for line in (result.stdout or "").splitlines():
        if line.startswith("WAS_VERIFY_JSON "):
            try:
                parsed = json.loads(line[len("WAS_VERIFY_JSON "):])
            except json.JSONDecodeError as exc:
                report["errors"].append(f"验证输出 JSON 解析失败: {exc}")
    if parsed is None:
        report["errors"].append("Godot 未返回 WAS_VERIFY_JSON 结果")
        return report
    report["godot_result"] = parsed
    report["ok"] = bool(parsed.get("ok")) and result.returncode == 0
    if not report["ok"]:
        report["errors"].append(parsed.get("reason") or "Godot 校验失败")
    return report
