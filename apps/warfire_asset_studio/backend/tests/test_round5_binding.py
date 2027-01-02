from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb
from warfire_asset_studio.subprocess_env import clean_subprocess_env
from warfire_asset_studio.templates import template_by_id
try:
    from round11_batch4_helpers import create_confirmed_draft, rig_params
except ImportError:  # package-style execution
    from .round11_batch4_helpers import create_confirmed_draft, rig_params


REPO = Path(__file__).resolve().parents[4]
SCRIPT = (
    REPO
    / "apps"
    / "warfire_asset_studio"
    / "backend"
    / "warfire_asset_studio"
    / "blender_scripts"
    / "bind_template.py"
)
MANNEQUIN_STATIC = REPO / "WarfireAssetStudio" / "examples" / "mannequin_static.glb"
BLENDER_RIG = REPO / "WarfireAssetStudio" / "baseline" / "cases" / "blender_rig.glb"
TEXTURED_MESH = Path(
    os.environ.get("WAS_R5_TEXTURED_MESH") or "/Users/wangchangdian/Downloads/埃及模型/战士/textured_mesh.glb"
)
TEXTURED_SHA256 = "31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round5-binding-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _bind_with_blender(source: Path, root: Path) -> tuple[subprocess.CompletedProcess[str], dict]:
    copied = root / "input.glb"
    shutil.copy2(source, copied)
    config = {
        "input_glb": str(copied),
        "output_glb": str(root / "rigged.glb"),
        "source_blend": str(root / "editable.blend"),
        "report_json": str(root / "bind_report.json"),
        "template": template_by_id("standard_humanoid_18"),
        "auto_ground": True,
        "target_height": None,
        "source_sha256": _sha256(copied),
        "pre_bind_confirmed": True,
        "views_reviewed": ["front", "side"],
    }
    config_path = root / "bind_config.json"
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    proc = subprocess.run(
        [
            BLENDER,
            "--background",
            "--factory-startup",
            "--python",
            str(SCRIPT),
            "--",
            "--config",
            str(config_path),
        ],
        cwd=str(root),
        text=True,
        capture_output=True,
        timeout=240,
        env=clean_subprocess_env(temp_dir=root / "tmp"),
    )
    report_path = root / "bind_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    return proc, report


def _reimport_displacement(glb_path: Path, root: Path) -> dict:
    script = root / "reimport_displacement.py"
    script.write_text(
        r'''import bpy
import json
import sys
from pathlib import Path

source = Path(sys.argv[sys.argv.index("--") + 1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(source))
scene = bpy.context.scene
arm = next(obj for obj in scene.objects if obj.type == "ARMATURE")
meshes = [
    obj for obj in scene.objects
    if obj.type == "MESH" and any(mod.type == "ARMATURE" for mod in obj.modifiers)
]
action = bpy.data.actions.get("elbow_test") or (bpy.data.actions[0] if bpy.data.actions else None)
if action is None or not meshes:
    raise RuntimeError("重导入后缺少 elbow_test 或蒙皮网格")
if arm.animation_data is None:
    arm.animation_data_create()
arm.animation_data.action = action
slots = getattr(action, "slots", ()) or ()
if hasattr(arm.animation_data, "action_slot") and getattr(arm.animation_data, "action_slot", None) is None and slots:
    arm.animation_data.action_slot = slots[0]

def coords(obj):
    deps = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(deps)
    return [evaluated.matrix_world @ vertex.co for vertex in evaluated.data.vertices]

start, end = action.frame_range
scene.frame_set(int(round(start)))
rest = [coords(mesh) for mesh in meshes]
scene.frame_set(int(round(start + (end - start) * 0.5)))
posed = [coords(mesh) for mesh in meshes]
maximum = 0.0
moved = 0
for before, after in zip(rest, posed):
    for rest_pos, posed_pos in zip(before, after):
        distance = (posed_pos - rest_pos).length
        maximum = max(maximum, distance)
        if distance > 0.001:
            moved += 1
print("WAS_REIMPORT_JSON " + json.dumps({
    "bones": len(arm.data.bones),
    "mesh_objects": len(meshes),
    "frame_range": [start, end],
    "max_displacement": maximum,
    "moved_gt_1mm": moved,
}, ensure_ascii=False), flush=True)
''',
        encoding="utf-8",
    )
    proc = subprocess.run(
        [BLENDER, "--background", "--factory-startup", "--python", str(script), "--", str(glb_path)],
        cwd=str(root),
        text=True,
        capture_output=True,
        timeout=120,
        env=clean_subprocess_env(temp_dir=root / "tmp"),
    )
    payload = None
    for line in (proc.stdout or "").splitlines():
        if line.startswith("WAS_REIMPORT_JSON "):
            payload = json.loads(line[len("WAS_REIMPORT_JSON ") :])
    if proc.returncode != 0 or payload is None:
        raise AssertionError(
            f"Blender 重导入位移检查失败 (exit={proc.returncode}): "
            f"{(proc.stderr or proc.stdout or '')[-1200:]}"
        )
    return payload


def _load_binding_module_with_fake_bpy(fake_bpy: types.ModuleType):
    fake_mathutils = types.ModuleType("mathutils")
    fake_mathutils.Vector = object  # type: ignore[attr-defined]
    with patch.dict(sys.modules, {"bpy": fake_bpy, "mathutils": fake_mathutils}):
        spec = importlib.util.spec_from_file_location("was_bind_template_round5_test", SCRIPT)
        if spec is None or spec.loader is None:
            raise RuntimeError("无法加载 bind_template.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class LegacyActionCompatibilityTests(unittest.TestCase):
    def _run_create_elbow_action(self, action: object, animation_data: object) -> dict:
        fake_bpy = types.ModuleType("bpy")
        fake_bpy.data = SimpleNamespace(actions=SimpleNamespace(new=lambda name: action))  # type: ignore[attr-defined]
        module = _load_binding_module_with_fake_bpy(fake_bpy)
        module.bpy = fake_bpy
        bone = SimpleNamespace(
            rotation_mode="XYZ",
            rotation_euler=(0.0, 0.0, 0.0),
            keyframe_insert=lambda **kwargs: None,
        )
        arm = SimpleNamespace(
            animation_data=None,
            pose=SimpleNamespace(bones=SimpleNamespace(get=lambda name: bone if name == "forearm.R" else None)),
        )

        def animation_data_create() -> None:
            arm.animation_data = animation_data

        arm.animation_data_create = animation_data_create
        scene = SimpleNamespace(render=SimpleNamespace(fps=0), frame_start=0, frame_end=0)
        return module.create_elbow_action(arm, scene)

    def test_legacy_action_without_slots_does_not_raise(self) -> None:
        legacy_action = SimpleNamespace(name="elbow_test")
        legacy_animation_data = SimpleNamespace(action=None)
        result = self._run_create_elbow_action(legacy_action, legacy_animation_data)
        self.assertEqual(result["name"], "elbow_test")
        self.assertFalse(hasattr(legacy_animation_data, "action_slot"))

    def test_slotted_action_selects_first_slot_when_available(self) -> None:
        slot = SimpleNamespace(identifier="OBSlot")
        slotted_action = SimpleNamespace(name="elbow_test", slots=[slot])
        slotted_animation_data = SimpleNamespace(action=None, action_slot=None)
        self._run_create_elbow_action(slotted_action, slotted_animation_data)
        self.assertIs(slotted_animation_data.action_slot, slot)


@unittest.skipUnless(MANNEQUIN_STATIC.is_file() and Path(BLENDER).is_file(), "缺少 mannequin_static.glb 或 Blender")
class DirectBlenderBindingTests(unittest.TestCase):
    def test_binder_refuses_to_overwrite_input_without_partial_outputs(self) -> None:
        with tempfile.TemporaryDirectory(prefix="was_r5_bind_guard_") as temp:
            root = Path(temp)
            copied = root / "input.glb"
            shutil.copy2(MANNEQUIN_STATIC, copied)
            before = _sha256(copied)
            config = {
                "input_glb": str(copied),
                "output_glb": str(copied),
                "source_blend": str(root / "editable.blend"),
                "report_json": str(root / "bind_report.json"),
                "template": template_by_id("standard_humanoid_18"),
                "auto_ground": True,
                "target_height": None,
                "source_sha256": before,
            }
            config_path = root / "bind_config.json"
            config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
            proc = subprocess.run(
                [
                    BLENDER,
                    "--background",
                    "--factory-startup",
                    "--python",
                    str(SCRIPT),
                    "--",
                    "--config",
                    str(config_path),
                ],
                cwd=str(root),
                text=True,
                capture_output=True,
                timeout=120,
                env=clean_subprocess_env(temp_dir=root / "tmp"),
            )
            self.assertNotEqual(proc.returncode, 0)
            report = json.loads((root / "bind_report.json").read_text(encoding="utf-8"))
            self.assertFalse(report["ok"])
            self.assertIn("不得覆盖输入", report["error"])
            self.assertEqual(_sha256(copied), before)
            self.assertEqual([path.name for path in root.iterdir() if ".partial-" in path.name], [])

    def test_mannequin_bone_heat_positive_case_continues(self) -> None:
        with tempfile.TemporaryDirectory(prefix="was_r5_mannequin_bind_") as temp:
            root = Path(temp)
            before = _sha256(MANNEQUIN_STATIC)
            proc, report = _bind_with_blender(MANNEQUIN_STATIC, root)
            self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout)[-1200:])
            self.assertTrue(report.get("ok"), report.get("error"))
            self.assertEqual((report.get("armature") or {}).get("bones"), 18)
            weights = report.get("weights") or []
            self.assertTrue(weights)
            self.assertEqual(sum(int(item.get("unweighted", -1)) for item in weights), 0)
            self.assertLessEqual(max(float(item.get("max_weight_error", 1.0)) for item in weights), 1e-5)
            self.assertLessEqual(max(int(item.get("max_influences", 99)) for item in weights), 4)
            self.assertEqual((report.get("weight_binding") or {}).get("method"), "bone_heat")
            self.assertGreater(float((report.get("deformation_check") or {}).get("right_side_displacement", 0.0)), 0.03)
            inspected = inspect_glb(root / "rigged.glb")
            self.assertTrue(inspected["ok"], inspected.get("errors"))
            self.assertEqual(inspected["rig"]["joint_count"], 18)
            self.assertEqual(inspected["rig"]["unweighted_vertices"], 0)
            self.assertLessEqual(inspected["rig"]["max_influences"], 4)
            self.assertEqual(_sha256(MANNEQUIN_STATIC), before)

    def test_original_textured_mesh_binds_without_preprocessing(self) -> None:
        self.assertTrue(TEXTURED_MESH.is_file(), f"缺少原始用户资产，请设置 WAS_R5_TEXTURED_MESH: {TEXTURED_MESH}")
        with tempfile.TemporaryDirectory(prefix="was_r5_textured_bind_") as temp:
            root = Path(temp)
            original_before = _sha256(TEXTURED_MESH)
            self.assertEqual(original_before, TEXTURED_SHA256)
            proc, report = _bind_with_blender(TEXTURED_MESH, root)
            self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout)[-1600:])
            self.assertTrue(report.get("ok"), report.get("error"))
            self.assertGreaterEqual(int((report.get("armature") or {}).get("bones", 0)), 18)
            weights = report.get("weights") or []
            self.assertTrue(weights)
            self.assertEqual(sum(int(item.get("vertices", 0)) for item in weights), 24696)
            self.assertEqual(sum(int(item.get("unweighted", -1)) for item in weights), 0)
            self.assertLessEqual(max(float(item.get("max_weight_error", 1.0)) for item in weights), 1e-5)
            self.assertLessEqual(max(int(item.get("max_influences", 99)) for item in weights), 4)
            self.assertGreater(float((report.get("deformation_check") or {}).get("right_side_displacement", 0.0)), 0.03)
            self.assertEqual(report.get("input_sha256_before"), original_before)
            self.assertEqual(report.get("input_sha256_after"), original_before)
            self.assertTrue((root / "editable.blend").is_file())

            rigged = root / "rigged.glb"
            inspected = inspect_glb(rigged)
            self.assertTrue(inspected["ok"], inspected.get("errors"))
            self.assertGreaterEqual(inspected["rig"]["joint_count"], 18)
            self.assertEqual(inspected["rig"]["unweighted_vertices"], 0)
            self.assertLessEqual(inspected["rig"]["max_influences"], 4)
            self.assertLessEqual(inspected["rig"]["max_weight_error"], 1e-4)
            self.assertIn("elbow_test", inspected["animations"]["names"])
            self.assertEqual(inspected["summary"]["material_count"], 1)
            self.assertEqual(inspected["summary"]["texture_count"], 1)

            reimported = _reimport_displacement(rigged, root)
            self.assertGreaterEqual(reimported["bones"], 18)
            self.assertGreater(reimported["max_displacement"], 0.03)
            self.assertGreater(reimported["moved_gt_1mm"], 100)
            self.assertEqual(_sha256(TEXTURED_MESH), original_before)


@unittest.skipUnless(BLENDER_RIG.is_file(), "缺少 blender_rig.glb")
class ExistingRigPositiveCaseTests(unittest.TestCase):
    def test_blender_rig_fixture_remains_valid(self) -> None:
        report = inspect_glb(BLENDER_RIG)
        self.assertTrue(report["ok"], report.get("errors"))
        self.assertTrue(report["rig"]["has_skin"])
        self.assertEqual(report["rig"]["unweighted_vertices"], 0)
        self.assertEqual(report["animations"]["names"], ["bend"])


class TexturedRigPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.assertTrue(Path(BLENDER).is_file(), "缺少 Blender 5.3.1")
        self.assertTrue(Path(GODOT).is_file(), "缺少 Godot 4.8")
        self.assertTrue(TEXTURED_MESH.is_file(), f"缺少原始 textured_mesh.glb，请设置 WAS_R5_TEXTURED_MESH: {TEXTURED_MESH}")
        self.temp = tempfile.TemporaryDirectory(prefix="was_r5_textured_pipeline_")
        self.root = Path(self.temp.name)
        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.root / "workspace",
            api_token=TOKEN,
            blender_path=BLENDER,
            godot_path=GODOT,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _wait_job(self, client: TestClient, job_id: str, timeout: float = 120.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            job = response.json()
            if job["state"] in {"passed", "failed", "interrupted", "cancelled"}:
                return job
            time.sleep(0.25)
        self.fail(f"rig job timeout: {job_id}")

    def test_textured_mesh_completes_real_rig_job_and_publishes(self) -> None:
        original_before = _sha256(TEXTURED_MESH)
        self.assertEqual(original_before, TEXTURED_SHA256)
        copied = self.root / "textured_mesh.glb"
        shutil.copy2(TEXTURED_MESH, copied)
        self.assertEqual(_sha256(copied), original_before)

        with TestClient(create_app(self.settings)) as client:
            imported = client.post(
                "/api/assets/import",
                params={"filename": copied.name, "name": "R5 用户贴图人形", "kind": "humanoid"},
                headers=AUTH,
                content=copied.read_bytes(),
            )
            self.assertEqual(imported.status_code, 200, imported.text)
            imported_body = imported.json()
            self.assertTrue(imported_body["inspection"]["ok"])
            self.assertFalse(imported_body["inspection"]["rig"]["has_skin"])
            asset_id = imported_body["asset"]["id"]
            draft = create_confirmed_draft(client, asset_id, headers=AUTH, auto_ground=True)
            created = client.post(
                "/api/jobs",
                headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": rig_params(draft, auto_ground=True)},
            )
            self.assertEqual(created.status_code, 200, created.text)
            job = self._wait_job(client, created.json()["id"])
            if job["state"] != "passed":
                events = [(item.get("event_type"), item.get("message")) for item in job.get("events", [])]
                self.fail(f"rig job failed: {job.get('error_message')} events={events[-6:]}")
            result = job["result"]
            self.assertEqual(result["version"], "v0002")
            self.assertFalse(result["reused_existing_rig"])
            self.assertTrue(result["godot_ok"])
            self.assertIn("elbow_test", result["actions"])

            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            latest = detail["latest"]
            self.assertEqual(latest["version"], "v0002")
            self.assertEqual(latest["state"], "published")
            manifest = latest["manifest"]
            self.assertEqual(manifest["operation"], "rig")
            self.assertGreaterEqual(manifest["rig"]["bones"], 18)
            self.assertIn("elbow_test", manifest["actions"])
            self.assertTrue(manifest["godot"]["ok"])
            godot_result = manifest["godot"]["result"]
            self.assertGreaterEqual(godot_result["bones"], 18)
            self.assertGreaterEqual(godot_result["binds"], 18)
            self.assertAlmostEqual(godot_result["right_forearm_delta_deg"], 65.0, delta=0.5)
            self.assertTrue(manifest.get("files"))

            output = Path(latest["glb_path"])
            self.assertTrue(output.is_file())
            inspected = inspect_glb(output)
            self.assertTrue(inspected["ok"], inspected.get("errors"))
            self.assertGreaterEqual(inspected["rig"]["joint_count"], 18)
            self.assertEqual(inspected["rig"]["unweighted_vertices"], 0)
            self.assertLessEqual(inspected["rig"]["max_influences"], 4)
            source_version = next(item for item in detail["versions"] if item["version"] == "v0001")
            self.assertEqual(_sha256(Path(source_version["glb_path"])), original_before)

        self.assertEqual(_sha256(TEXTURED_MESH), original_before)
        self.assertEqual(_sha256(copied), original_before)


if __name__ == "__main__":
    unittest.main()
