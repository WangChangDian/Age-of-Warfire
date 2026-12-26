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

VERIFY_GD = r'''extends SceneTree
var result: Dictionary = {}
var mode: String = "__MODE__"
var expected_bones: int = __EXPECTED_BONES__
var expected_action: String = "__EXPECTED_ACTION__"
var require_bend: bool = __REQUIRE_BEND__
var expected_actions: Array = __EXPECTED_ACTIONS__

func _initialize() -> void:
    call_deferred("run")

func finish(ok: bool, reason: String = "") -> void:
    result["ok"] = ok
    result["reason"] = reason
    result["mode"] = mode
    print("WAS_VERIFY_JSON ", JSON.stringify(result))
    quit(0 if ok else 1)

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
    for mesh_candidate in meshes:
        var candidate := mesh_candidate as MeshInstance3D
        if candidate.skin != null:
            skinned_meshes += 1
            bind_count = max(bind_count, candidate.skin.get_bind_count())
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
    for expected_name in expected_actions:
        if not ap.has_animation(str(expected_name)):
            finish(false, "缺少预期动作: " + str(expected_name))
            return
    if not require_bend:
        if clips.is_empty():
            finish(false, "动态资产没有任何动作片段")
            return
        var sample_name: String = str(clips[0])
        var sample_anim := ap.get_animation(sample_name)
        result["sampled_clip"] = sample_name
        result["clip_duration"] = sample_anim.length
        ap.play(sample_name)
        ap.seek(0.0, true)
        ap.seek(min(0.5, sample_anim.length * 0.5), true)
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
        .replace("__EXPECTED_ACTIONS__", json.dumps(list(expected_actions or []), ensure_ascii=False))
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
