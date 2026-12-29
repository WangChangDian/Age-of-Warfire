from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import unittest
import warnings
from pathlib import Path

from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb, sha256_file

REPO = Path(__file__).resolve().parents[4]
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-p6-remediation-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class P6RemediationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_p6_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            api_token=TOKEN,
            blender_path=BLENDER,
            godot_path=GODOT,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def client(self) -> TestClient:
        return TestClient(create_app(self.settings))

    def wait_job(self, client: TestClient, job_id: str, timeout: float = 180.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            job = response.json()
            if job["state"] in {"passed", "failed", "interrupted", "cancelled"}:
                return job
            time.sleep(0.2)
        self.fail(f"job timeout: {job_id}")

    def import_file(self, client: TestClient, path: Path, *, name: str, kind: str) -> str:
        response = client.post(
            "/api/assets/import",
            params={"filename": path.name, "name": name, "kind": kind},
            headers=AUTH,
            content=path.read_bytes(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["asset"]["id"]

    def ensure_authoritative_rig(self, client: TestClient, asset_id: str) -> str:
        created = client.post(
            "/api/jobs", headers=AUTH,
            json={"type": "rig", "asset_id": asset_id, "params": {}},
        )
        self.assertEqual(created.status_code, 200, created.text)
        done = self.wait_job(client, created.json()["id"], timeout=120)
        self.assertEqual(done["state"], "passed", done.get("error_message"))
        version = str(done["result"]["version"])
        if done["result"].get("candidate"):
            confirmed = client.post(
                f"/api/assets/{asset_id}/versions/{version}/confirm", headers=AUTH,
                json={"actor": "p6-test", "reason": "确认估算 rest 后继续局部编辑"},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
        detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
        self.assertEqual(detail["latest_version"], version)
        return version

    def make_open_box_glb(self) -> Path:
        script = self.root / "make_open_box.py"
        output = self.root / "open_box.glb"
        script.write_text(
            """import bpy, bmesh, os
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=2.0)
obj = bpy.context.active_object
mat = bpy.data.materials.new('WAS_P6_TestMaterial')
mat.use_nodes = True
obj.data.materials.append(mat)
bm = bmesh.new()
bm.from_mesh(obj.data)
bm.faces.ensure_lookup_table()
bm.faces.remove(bm.faces[-1])
bm.to_mesh(obj.data)
bm.free()
bpy.ops.export_scene.gltf(filepath=os.environ['WAS_TEST_BOX_OUT'], export_format='GLB', export_materials='EXPORT')
""",
            encoding="utf-8",
        )
        env = os.environ.copy()
        env["WAS_TEST_BOX_OUT"] = str(output)
        proc = subprocess.run(
            [BLENDER, "--background", "--factory-startup", "--python", str(script)],
            text=True,
            capture_output=True,
            timeout=90,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertTrue(output.is_file())
        return output

    def test_mesh_repair_preview_apply_and_cache_are_real(self) -> None:
        source = self.make_open_box_glb()
        original_sha = sha256_file(source)
        before_report = inspect_glb(source)
        self.assertTrue(before_report["ok"], before_report.get("checks"))
        self.assertEqual(before_report["topology"]["boundary_edges"], 4)
        with self.client() as client:
            asset_id = self.import_file(client, source, name="P6 破洞测试", kind="static")
            params = {
                "source_version": "v0001",
                "fill_holes": True,
                "recalc_normals": False,
                "decimate": False,
                "preview": True,
            }
            created = client.post(
                "/api/jobs",
                headers=AUTH,
                json={"type": "mesh_repair", "asset_id": asset_id, "params": params},
            )
            self.assertEqual(created.status_code, 200, created.text)
            preview = self.wait_job(client, created.json()["id"])
            self.assertEqual(preview["state"], "passed", preview.get("error_message"))
            result = preview["result"]
            self.assertTrue(result["candidate"])
            self.assertEqual(result["version"], "v0002")
            self.assertGreater(result["repair"]["changes"]["added_faces"], 0)
            self.assertEqual(result["repair"]["before_topology"]["boundary_edges"], 4)
            self.assertEqual(result["repair"]["after_topology"]["boundary_edges"], 0)
            self.assertTrue(result["repair"]["texture_recheck_required"])
            self.assertTrue(result["godot_ok"])
            asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(asset["latest_version"], "v0001")
            candidate = next(v for v in asset["versions"] if v["version"] == "v0002")
            self.assertEqual(candidate["state"], "candidate")
            self.assertTrue(candidate["manifest"]["godot"]["ok"])
            self.assertEqual(sha256_file(source), original_sha)

            formal_params = {**params, "preview": False}
            created_formal = client.post(
                "/api/jobs",
                headers=AUTH,
                json={"type": "mesh_repair", "asset_id": asset_id, "params": formal_params},
            )
            formal = self.wait_job(client, created_formal.json()["id"])
            self.assertEqual(formal["state"], "passed", formal.get("error_message"))
            self.assertTrue(formal["result"]["cache_hit"])
            self.assertEqual(formal["result"]["version"], "v0002")
            asset_after = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(asset_after["latest_version"], "v0002")
            self.assertEqual([v["version"] for v in asset_after["versions"]], ["v0002", "v0001"])
            self.assertEqual(next(v for v in asset_after["versions"] if v["version"] == "v0002")["state"], "published")

    def test_safe_decimation_preview_reduces_triangles_without_publishing(self) -> None:
        with self.client() as client:
            asset_id = self.import_file(client, FIXTURES / "mannequin_static.glb", name="P6 减面测试", kind="static")
            created = client.post(
                "/api/jobs",
                headers=AUTH,
                json={
                    "type": "mesh_repair",
                    "asset_id": asset_id,
                    "params": {
                        "source_version": "v0001",
                        "fill_holes": False,
                        "recalc_normals": False,
                        "decimate": True,
                        "decimate_ratio": 0.55,
                        "preview": True,
                    },
                },
            )
            job = self.wait_job(client, created.json()["id"])
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            repair = job["result"]["repair"]
            self.assertLess(
                repair["after_topology"]["triangles"],
                repair["before_topology"]["triangles"],
            )
            self.assertGreater(repair["changes"]["reduced_triangles"], 0)
            self.assertEqual(repair["after_topology"]["boundary_edges"], 0)
            self.assertTrue(job["result"]["godot_ok"])
            asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(asset["latest_version"], "v0001")

    def test_weight_brush_preview_normalizes_weights_and_rejects_miss(self) -> None:
        with self.client() as client:
            asset_id = self.import_file(client, FIXTURES / "mannequin_rig.glb", name="P6 权重笔刷", kind="humanoid")
            rig_version = self.ensure_authoritative_rig(client, asset_id)
            stroke = {
                "bone": "forearm.R",
                "center": [-0.6, 1.38, 0.0],
                "radius": 0.25,
                "strength": 0.4,
                "mode": "add",
                "mesh": "Mannequin",
            }
            created = client.post(
                "/api/jobs",
                headers=AUTH,
                json={
                    "type": "weight_edit",
                    "asset_id": asset_id,
                    "params": {"source_version": rig_version, "strokes": [stroke], "preview": True},
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            preview = self.wait_job(client, created.json()["id"])
            self.assertEqual(preview["state"], "passed", preview.get("error_message"))
            result = preview["result"]
            self.assertTrue(result["candidate"])
            self.assertEqual(result["version"], "v0003")
            weight_edit = result["weight_edit"]
            self.assertGreater(weight_edit["changed_vertices"], 0)
            self.assertEqual(weight_edit["weight_validation"]["unweighted_vertices"], 0)
            self.assertLessEqual(weight_edit["weight_validation"]["max_influences"], 4)
            self.assertLessEqual(weight_edit["weight_validation"]["max_weight_error"], 1e-5)
            self.assertTrue(weight_edit["deformation_check"]["passed"])
            self.assertTrue(result["godot_ok"])
            asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(asset["latest_version"], rig_version)
            candidate = next(v for v in asset["versions"] if v["version"] == "v0003")
            rig = candidate["inspection"]["rig"]
            self.assertTrue(rig["has_skin"])
            self.assertEqual(rig["unweighted_vertices"], 0)
            self.assertLessEqual(rig["max_influences"], 4)
            self.assertEqual(rig["joint_count"], 18)

            # A miss must fail without creating another candidate version.
            miss = client.post(
                "/api/jobs",
                headers=AUTH,
                json={
                    "type": "weight_edit",
                    "asset_id": asset_id,
                    "params": {
                        "source_version": rig_version,
                        "strokes": [{**stroke, "center": [50.0, 50.0, 50.0], "radius": 0.05}],
                        "preview": True,
                    },
                },
            )
            missed = self.wait_job(client, miss.json()["id"])
            self.assertEqual(missed["state"], "failed")
            self.assertIn("未命中", missed.get("error_message") or "")
            asset_after_miss = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(len(asset_after_miss["versions"]), 3)

    def test_draw_weapon_parent_switch_is_baked_and_reimported(self) -> None:
        with self.client() as client:
            asset_id = self.import_file(client, FIXTURES / "mannequin_rig.glb", name="P6 收剑烘焙", kind="humanoid")
            self.ensure_authoritative_rig(client, asset_id)
            items = [
                {"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}},
                {"slot": "sheath.R", "equipment_id": "equipment.roman_sword", "correction": {}},
            ]
            saved = client.put(f"/api/assets/{asset_id}/assembly", headers=AUTH, json={"items": items})
            self.assertEqual(saved.status_code, 200, saved.text)
            equip_created = client.post(f"/api/assets/{asset_id}/assembly/apply", headers=AUTH, json={"items": items})
            equip_job = self.wait_job(client, equip_created.json()["id"])
            self.assertEqual(equip_job["state"], "passed", equip_job.get("error_message"))
            equipped_version = equip_job["result"]["version"]

            actions_created = client.post(
                "/api/jobs",
                headers=AUTH,
                json={
                    "type": "actions",
                    "asset_id": asset_id,
                    "params": {
                        "source_version": equipped_version,
                        "template_id": "standard_humanoid_18",
                        "actions": ["draw_weapon", "idle"],
                        "action_policy": "replace",
                        "preview": True,
                    },
                },
            )
            actions_job = self.wait_job(client, actions_created.json()["id"])
            self.assertEqual(actions_job["state"], "passed", actions_job.get("error_message"))
            self.assertTrue(actions_job["result"]["candidate"])
            asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(asset["latest_version"], equipped_version)
            candidate = next(v for v in asset["versions"] if v["version"] == actions_job["result"]["version"])
            manifest = candidate["manifest"]
            bakes = manifest["socket_bake"]
            self.assertEqual(len(bakes), 1)
            bake = bakes[0]
            self.assertEqual(bake["action"], "draw_weapon")
            self.assertEqual(bake["from_slot"], "hand.R")
            self.assertEqual(bake["to_slot"], "sheath.R")
            self.assertEqual(bake["switch_frame"], 6)
            self.assertTrue(bake["hold_world_pose"])
            self.assertLess(bake["max_matrix_error"], 1e-4)
            self.assertIn(bake["helper_bone"], candidate["inspection"]["rig"]["joint_names"])
            self.assertTrue(manifest["godot"]["ok"])

            # Re-import the exported GLB with Blender and sample the animation.
            verify_script = self.root / "verify_bake.py"
            verify_script.write_text(
                """import bpy, json, sys
from pathlib import Path
cfg = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = 12
bpy.context.scene.render.fps_base = 1.0
bpy.ops.import_scene.gltf(filepath=cfg['glb'])
arm = max([o for o in bpy.context.scene.objects if o.type == 'ARMATURE'], key=lambda o: len(o.data.bones))
helper = arm.pose.bones[cfg['helper']]
hand = arm.pose.bones['hand.R']
def set_action(name):
    action = bpy.data.actions[name]
    arm.animation_data.action = action
    arm.animation_data.action_slot = action.slots[0]
def deform(pb):
    return pb.matrix @ pb.bone.matrix_local.inverted()
def diff(a, b):
    return max(abs(a[r][c] - b[r][c]) for r in range(4) for c in range(4))
set_action('draw_weapon')
bpy.context.scene.frame_set(0); bpy.context.view_layer.update(); d0 = deform(helper).copy()
bpy.context.scene.frame_set(6); bpy.context.view_layer.update(); d6 = deform(helper).copy(); h6 = deform(hand).copy()
bpy.context.scene.frame_set(12); bpy.context.view_layer.update(); d12 = deform(helper).copy(); h12 = deform(hand).copy()
set_action('idle')
bpy.context.scene.frame_set(6); bpy.context.view_layer.update(); idle = diff(deform(helper), deform(hand))
result = {
    'draw_start_end_delta': diff(d0, d12),
    'hold_vs_hand': diff(d6, h6),
    'end_vs_hand': diff(d12, h12),
    'idle_vs_hand': idle,
}
Path(cfg['out']).write_text(json.dumps(result), encoding='utf-8')
print('WAS_BAKE_REIMPORT', json.dumps(result))
""",
                encoding="utf-8",
            )
            verify_out = self.root / "bake_verify.json"
            config = self.root / "bake_verify_config.json"
            config.write_text(
                json.dumps({"glb": candidate["glb_path"], "helper": bake["helper_bone"], "out": str(verify_out)}),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [BLENDER, "--background", "--factory-startup", "--python", str(verify_script), "--", str(config)],
                text=True,
                capture_output=True,
                timeout=90,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
            metrics = json.loads(verify_out.read_text(encoding="utf-8"))
            self.assertGreater(metrics["draw_start_end_delta"], 0.5)
            self.assertLess(metrics["hold_vs_hand"], 1e-4)
            self.assertGreater(metrics["end_vs_hand"], 0.2)
            self.assertLess(metrics["idle_vs_hand"], 1e-4)


if __name__ == "__main__":
    unittest.main()
