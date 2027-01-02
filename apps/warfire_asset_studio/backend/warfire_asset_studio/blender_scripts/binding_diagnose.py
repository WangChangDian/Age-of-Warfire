"""Blender 5.x background adapter: verify real skin binding and deformation.

The adapter imports a GLB copy read-only, inspects armature/vertex weights and
rotates a weighted deform bone in memory to prove that the mesh actually
deforms.  It never saves or overwrites the input file.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python binding_diagnose.py -- --config <json>")
    return Path(args[1]).resolve()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def clear_pose(arm: bpy.types.Object) -> None:
    if arm.animation_data is not None:
        arm.animation_data.action = None
    for pose_bone in arm.pose.bones:
        pose_bone.rotation_mode = "XYZ"
        pose_bone.location = (0.0, 0.0, 0.0)
        pose_bone.rotation_euler = (0.0, 0.0, 0.0)
        pose_bone.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()


def evaluated_world_coords(objects: list[bpy.types.Object]) -> dict[str, list[Vector]]:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    result: dict[str, list[Vector]] = {}
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            result[obj.name] = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
        finally:
            evaluated.to_mesh_clear()
    return result


def skinned_meshes_for(arm: bpy.types.Object, meshes: list[bpy.types.Object]) -> list[bpy.types.Object]:
    return [
        obj for obj in meshes
        if any(mod.type == "ARMATURE" and mod.object is arm for mod in obj.modifiers)
    ]


def weight_stats(meshes: list[bpy.types.Object], arm: bpy.types.Object) -> dict[str, object]:
    bone_names = {bone.name for bone in arm.data.bones}
    total_vertices = 0
    weighted_vertices = 0
    unweighted_vertices = 0
    max_influences = 0
    max_weight_sum_error = 0.0
    bone_mass: dict[str, float] = {}
    for obj in meshes:
        names = {group.index: group.name for group in obj.vertex_groups}
        for vertex in obj.data.vertices:
            total_vertices += 1
            weights: list[tuple[str, float]] = []
            for group in vertex.groups:
                name = names.get(group.group, "")
                weight = float(group.weight)
                if name in bone_names and math.isfinite(weight) and weight > 1e-8:
                    weights.append((name, weight))
            if not weights:
                unweighted_vertices += 1
                continue
            weighted_vertices += 1
            max_influences = max(max_influences, len(weights))
            max_weight_sum_error = max(max_weight_sum_error, abs(sum(w for _, w in weights) - 1.0))
            for name, weight in weights:
                bone_mass[name] = bone_mass.get(name, 0.0) + weight
    return {
        "total_vertices": total_vertices,
        "weighted_vertices": weighted_vertices,
        "unweighted_vertices": unweighted_vertices,
        "max_influences": max_influences,
        "max_weight_sum_error": round(max_weight_sum_error, 9),
        "weighted_bones": sorted(bone_mass, key=lambda name: (-bone_mass[name], name)),
        "bone_mass": {name: round(mass, 6) for name, mass in sorted(bone_mass.items())},
    }


def choose_deform_bone(arm: bpy.types.Object, weighted_bones: list[str], meshes: list[bpy.types.Object]) -> str:
    for preferred in ("forearm.R", "forearm.L", "upper_arm.R", "upper_arm.L", "thigh.R", "thigh.L", "shin.R", "shin.L"):
        if preferred in weighted_bones and preferred in arm.pose.bones:
            return preferred
    # Prefer non-root weighted bones, then any weighted bone.
    for name in weighted_bones:
        bone = arm.data.bones.get(name)
        if bone is not None and bone.parent is not None and name in arm.pose.bones:
            return name
    for name in weighted_bones:
        if name in arm.pose.bones:
            return name
    for pose_bone in arm.pose.bones:
        if pose_bone.name in {bone.name for bone in arm.data.bones}:
            return pose_bone.name
    raise RuntimeError("绑定诊断失败：没有可用的变形骨骼")


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict[str, object] = {
        "ok": False,
        "tool": "was_binding_diagnosis",
        "rule_version": cfg.get("rule_version"),
        "blender_version": str(bpy.app.version_string),
        "asset_id": cfg.get("asset_id"),
        "asset_version": cfg.get("asset_version"),
        "job_id": cfg.get("job_id"),
        "binding_mode": cfg.get("binding_mode") or "verify_existing_skin",
        "content_sha256": cfg.get("source_content_sha256"),
        "bytes": cfg.get("source_bytes"),
    }
    input_glb = Path(cfg["input_glb"]).resolve()
    try:
        if not input_glb.is_file():
            raise RuntimeError(f"待验证 GLB 不存在: {input_glb}")
        report_path.parent.mkdir(parents=True, exist_ok=True)
        input_sha_before = file_sha256(input_glb)
        report["input_sha256_before"] = input_sha_before
        report["verified_glb_sha256"] = input_sha_before
        workspace_raw = cfg.get("workspace_root")
        if workspace_raw:
            workspace_root = Path(str(workspace_raw)).resolve()
            if input_glb != workspace_root and workspace_root not in input_glb.parents:
                raise RuntimeError("待验证 GLB 不在允许的 workspace 内")
            report["verified_glb_path"] = input_glb.relative_to(workspace_root).as_posix()
        expected_source = str(cfg.get("source_content_sha256") or "").strip().lower()
        if not expected_source:
            raise RuntimeError("诊断配置缺少源内容 SHA-256")
        if not cfg.get("asset_id") or not cfg.get("asset_version") or not cfg.get("job_id"):
            raise RuntimeError("诊断配置缺少 asset_id / asset_version / job_id")

        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(input_glb))
        scene = bpy.context.scene
        meshes = [obj for obj in scene.objects if obj.type == "MESH"]
        armatures = [obj for obj in scene.objects if obj.type == "ARMATURE"]
        if not meshes:
            raise RuntimeError("绑定诊断失败：GLB 不含网格对象")
        if not armatures:
            raise RuntimeError("绑定诊断失败：GLB 不含骨架/蒙皮，请先完成真实绑定")
        if len(armatures) > 1:
            raise RuntimeError(f"绑定诊断失败：存在 {len(armatures)} 个 armature，不由单次绑定诊断背书")

        arm = armatures[0]
        skinned = skinned_meshes_for(arm, meshes)
        if not skinned:
            raise RuntimeError("绑定诊断失败：网格没有指向该 armature 的蒙皮修改器")
        stats = weight_stats(skinned, arm)
        report.update({
            "armature_count": len(armatures),
            "armature_name": arm.name,
            "joint_count": len(arm.data.bones),
            "bone_names": sorted(bone.name for bone in arm.data.bones),
            "mesh_count": len(meshes),
            "skinned_mesh_count": len(skinned),
            **{key: stats[key] for key in ("total_vertices", "weighted_vertices", "unweighted_vertices", "max_influences", "max_weight_sum_error")},
            "weighted_bones": stats["weighted_bones"],
        })
        if int(stats["unweighted_vertices"]) != 0:
            raise RuntimeError(f"绑定诊断失败：存在 {stats['unweighted_vertices']} 个未绑定顶点")
        if int(stats["weighted_vertices"]) < 1 or not stats["weighted_bones"]:
            raise RuntimeError("绑定诊断失败：没有有效的骨骼权重")

        clear_pose(arm)
        rest_coords = evaluated_world_coords(skinned)
        deform_bone = choose_deform_bone(arm, list(stats["weighted_bones"]), skinned)
        pose_bone = arm.pose.bones[deform_bone]
        deformation = None
        for axis, axis_name in ((0, "x"), (1, "y"), (2, "z")):
            clear_pose(arm)
            euler = [0.0, 0.0, 0.0]
            euler[axis] = math.radians(35.0)
            pose_bone.rotation_mode = "XYZ"
            pose_bone.rotation_euler = tuple(euler)
            bpy.context.view_layer.update()
            posed_coords = evaluated_world_coords(skinned)
            max_disp = 0.0
            moved = 0
            for obj in skinned:
                for rest, posed in zip(rest_coords[obj.name], posed_coords[obj.name]):
                    delta = (posed - rest).length
                    max_disp = max(max_disp, float(delta))
                    if delta > 1e-4:
                        moved += 1
            deformation = {
                "bone": deform_bone,
                "axis": axis_name,
                "angle_deg": 35.0,
                "max_displacement": round(max_disp, 6),
                "moved_vertices": moved,
            }
            if max_disp > 0.001 and moved > 0:
                break
        clear_pose(arm)
        if not deformation or deformation["max_displacement"] <= 0.001 or deformation["moved_vertices"] < 1:
            raise RuntimeError(f"绑定诊断失败：旋转 {deform_bone} 后网格无真实形变")
        report["deformation_check"] = deformation
        report["binding"] = {
            "status": "passed",
            "mode": str(report.get("binding_mode") or "verify_existing_skin"),
            "reason": "Blender 5.3.1 实际导入、权重检查与骨骼变形验证通过",
        }
        input_sha_after = file_sha256(input_glb)
        report["input_sha256_after"] = input_sha_after
        if input_sha_after != input_sha_before:
            raise RuntimeError("绑定诊断过程中待验证 GLB 被修改")
        if str(report.get("binding_mode")) == "fresh_bind":
            bind_report_meta = cfg.get("bind_template_report") if isinstance(cfg.get("bind_template_report"), dict) else None
            if not bind_report_meta or not bind_report_meta.get("path") or not bind_report_meta.get("sha256"):
                raise RuntimeError("fresh_bind 诊断缺少 bind_template 报告引用")
            workspace_raw = cfg.get("workspace_root")
            if not workspace_raw:
                raise RuntimeError("fresh_bind 诊断缺少 workspace_root")
            workspace_root = Path(str(workspace_raw)).resolve()
            raw_bind_path = Path(str(bind_report_meta["path"]))
            bind_path = raw_bind_path.resolve() if raw_bind_path.is_absolute() else (workspace_root / raw_bind_path).resolve()
            if bind_path != workspace_root and workspace_root not in bind_path.parents:
                raise RuntimeError("bind_template 报告路径不在 workspace 内")
            if not bind_path.is_file() or file_sha256(bind_path) != str(bind_report_meta.get("sha256")):
                raise RuntimeError("bind_template 报告缺失或 SHA 不一致")
            bind_report = json.loads(bind_path.read_text(encoding="utf-8"))
            if not isinstance(bind_report, dict) or not bind_report.get("ok"):
                raise RuntimeError("bind_template 报告未通过")
            if str(bind_report.get("input_sha256_before") or "").lower() != expected_source:
                raise RuntimeError("bind_template 输入 SHA 与源 GLB 不一致")
            if str(bind_report.get("input_sha256_after") or "").lower() != expected_source:
                raise RuntimeError("bind_template 期间源 GLB 发生变化")
            if str(bind_report.get("output_glb_sha256") or "").lower() != input_sha_before:
                raise RuntimeError("bind_template 输出 GLB SHA 与验证对象不一致")
            report["bind_template_report"] = {
                "path": bind_path.relative_to(workspace_root).as_posix(),
                "sha256": str(bind_report_meta["sha256"]),
                "template_id": bind_report.get("template_id"),
                "template_version": bind_report.get("template_version"),
                "rest_record_sha256": bind_report.get("rest_record_sha256"),
                "output_glb_sha256": bind_report.get("output_glb_sha256"),
            }
            report["bound_output_sha256"] = input_sha_before
        else:
            if input_sha_before != expected_source:
                raise RuntimeError("待验证 GLB SHA 与源内容 SHA 不一致")
        report["ok"] = True
    except Exception as exc:  # noqa: BLE001
        report.update({
            "ok": False,
            "error": str(exc),
            "traceback": traceback.format_exc()[-4000:],
            "binding": {"status": "failed", "reason": str(exc)},
        })
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BINDING_DIAGNOSIS_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
