from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import db, mounts
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb, sha256_file
from warfire_asset_studio import godot_mount_verify
from warfire_asset_studio.subprocess_env import clean_subprocess_env

REPO = Path(__file__).resolve().parents[4]
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
TOKEN = "was-p5-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
MANNEQUIN = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"


class P5MountTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_p5_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO, workspace_root=self.workspace, api_token=TOKEN,
            blender_path=BLENDER, godot_path=GODOT,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def client(self):
        return TestClient(create_app(self.settings))

    def wait_job(self, client: TestClient, job_id: str, timeout: float = 120.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
            if job["state"] in {"passed", "failed", "interrupted", "cancelled"}:
                return job
            time.sleep(0.2)
        self.fail(f"job timeout: {job_id}")

    def bootstrap(self, client: TestClient) -> tuple[dict, dict[str, dict], dict]:
        resp = client.post("/api/mounts/bootstrap-fixtures", headers=AUTH)
        self.assertEqual(resp.status_code, 200, resp.text)
        catalog = resp.json()
        by_type = {m["mount_type"]: m for m in catalog["mounts"]}
        self.assertEqual(set(by_type), {"horse", "elephant", "chariot"})
        self.assertTrue(catalog["riders"])
        return catalog, by_type, catalog["riders"][0]

    def run_blender_helper(self, name: str, source: str, *args: str) -> None:
        script_dir = self.root / "helpers"
        script_dir.mkdir(parents=True, exist_ok=True)
        script_path = script_dir / f"{name}.py"
        if not script_path.exists():
            script_path.write_text(source, encoding="utf-8")
        proc = subprocess.run(
            [BLENDER, "--background", "--factory-startup", "--python", str(script_path), "--", *args],
            text=True, capture_output=True, timeout=120,
            env=clean_subprocess_env(temp_dir=self.root / "helper_tmp"),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:] + proc.stdout[-1500:])

    def build_root_motion_rider(self) -> Path:
        output = self.root / "rider_root_motion.glb"
        script = r'''
import sys, bpy
args = sys.argv[sys.argv.index("--") + 1:]
source, output = args[0], args[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 12
bpy.ops.import_scene.gltf(filepath=source)
arm = next(obj for obj in scene.objects if obj.type == "ARMATURE")
base = bpy.data.actions.get("elbow_test")
action = base.copy()
action.name = "root_motion_test"
action.use_fake_user = True
ad = arm.animation_data
ad.action = action
if hasattr(ad, "action_slot") and len(action.slots):
    ad.action_slot = action.slots[0]
hips = arm.pose.bones["hips"]
for frame, location in ((0, (0.0, 0.0, 0.0)), (6, (1.0, 0.0, 0.0)), (12, (0.0, 0.0, 0.0))):
    scene.frame_set(frame)
    hips.location = location
    hips.keyframe_insert(data_path="location", frame=frame)
scene.frame_set(0)
bpy.ops.export_scene.gltf(
    filepath=output, export_format="GLB", export_skins=True, export_animations=True,
    export_animation_mode="ACTIONS", export_nla_strips=True, export_normals=True,
    export_materials="EXPORT", export_extras=True,
)
'''
        self.run_blender_helper("build_root_motion_rider", script, str(MANNEQUIN), str(output))
        return output

    def test_independent_quadruped_templates_and_fixture_bootstrap(self) -> None:
        with self.client() as client:
            templates = client.get("/api/templates", headers=AUTH).json()
            rigs = {r["id"]: r for r in templates["rig_templates"]}
            self.assertIn("standard_quadruped_14", rigs)
            self.assertIn("vehicle_chassis_4", rigs)
            quad_bones = [b["name"] for b in rigs["standard_quadruped_14"]["bones"]]
            self.assertEqual(len(quad_bones), 14)
            self.assertIn("root", quad_bones)
            self.assertIn("spine", quad_bones)
            self.assertNotIn("hips", quad_bones)
            self.assertNotIn("upper_arm.R", quad_bones)
            actions = {a["id"]: a for a in templates["actions"]}
            self.assertEqual(actions["quadruped_idle"]["rig_templates"], ["standard_quadruped_14"])
            self.assertEqual(actions["quadruped_walk"]["rig_templates"], ["standard_quadruped_14"])
            self.assertEqual(actions["quadruped_idle"]["rig_templates"], actions["quadruped_walk"]["rig_templates"])
            self.assertNotEqual(actions["idle"]["rig_templates"], actions["quadruped_idle"]["rig_templates"])
            self.assertIn("chariot_roll", actions)

            catalog, by_type, rider = self.bootstrap(client)
            self.assertEqual(by_type["horse"]["capacity"], 1)
            self.assertEqual(by_type["elephant"]["capacity"], 2)
            self.assertEqual(by_type["chariot"]["capacity"], 2)
            self.assertEqual(len(by_type["chariot"]["wheels"]), 2)
            self.assertTrue(by_type["elephant"]["fixture"])
            self.assertIn("development_fixture", by_type["horse"]["tags"])
            self.assertEqual(by_type["horse"]["rig"]["joint_count"], 14)
            self.assertEqual(by_type["chariot"]["rig"]["joint_count"], 4)
            self.assertEqual(by_type["chariot"]["rig_template_id"], "vehicle_chassis_4")
            self.assertIn("hips", rider["rig"]["joint_names"])
            self.assertIn("thigh.L", rider["rig"]["joint_names"])
            self.assertEqual(rider["actions"], ["elbow_test"])
            again = client.post("/api/mounts/bootstrap-fixtures", headers=AUTH).json()
            self.assertEqual({m["asset_id"] for m in again["mounts"]}, {m["asset_id"] for m in catalog["mounts"]})
            self.assertEqual(len(again["riders"]), len(catalog["riders"]))

    def test_capacity_switching_and_asset_independence(self) -> None:
        with self.client() as client:
            _, mounts_catalog, rider = self.bootstrap(client)
            rider_id = rider["asset_id"]
            rider_before = client.get(f"/api/assets/{rider_id}", headers=AUTH).json()
            rider_files_before = {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.workspace.joinpath("assets", rider_id).rglob("*.glb")
            }
            self.assertTrue(rider_files_before)
            horse_combo = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "一人一马", "mount_asset_id": mounts_catalog["horse"]["asset_id"],
                "riders": [{"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test", "pose": "cross_saddle"}],
            })
            self.assertEqual(horse_combo.status_code, 200, horse_combo.text)
            horse = horse_combo.json()
            elephant_combo = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "一人战象", "mount_asset_id": mounts_catalog["elephant"]["asset_id"],
                "riders": [{"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test", "pose": "seated_elephant"}],
            })
            self.assertEqual(elephant_combo.status_code, 200, elephant_combo.text)
            chariot_combo = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "两人战车", "mount_asset_id": mounts_catalog["chariot"]["asset_id"],
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test", "pose": "standing_chariot"},
                    {"seat_id": "seat_1", "asset_id": rider_id, "action": "elbow_test", "pose": "standing_chariot"},
                ],
            })
            self.assertEqual(chariot_combo.status_code, 200, chariot_combo.text)
            chariot = chariot_combo.json()
            self.assertEqual(chariot["rider_count"], 2)
            self.assertEqual({r["seat_id"] for r in chariot["riders"]}, {"seat_0", "seat_1"})

            # Capacity and exclusion gates.
            third = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "三人战车", "mount_asset_id": mounts_catalog["chariot"]["asset_id"],
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test"},
                    {"seat_id": "seat_1", "asset_id": rider_id, "action": "elbow_test"},
                    {"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test"},
                ],
            })
            self.assertEqual(third.status_code, 409, third.text)
            self.assertEqual(third.json()["detail"]["code"], "max_two_riders")
            horse_second = client.put(f"/api/mounts/combinations/{horse['id']}", headers=AUTH, json={
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test"},
                    {"seat_id": "seat_1", "asset_id": rider_id, "action": "elbow_test"},
                ],
            })
            self.assertEqual(horse_second.status_code, 409, horse_second.text)
            self.assertEqual(horse_second.json()["detail"]["code"], "mount_full")
            duplicate = client.put(f"/api/mounts/combinations/{chariot['id']}", headers=AUTH, json={
                "riders": [
                    {"seat_id": "seat_1", "asset_id": rider_id, "action": "elbow_test"},
                    {"seat_id": "seat_1", "asset_id": rider_id, "action": "elbow_test"},
                ],
            })
            self.assertEqual(duplicate.status_code, 409, duplicate.text)
            self.assertEqual(duplicate.json()["detail"]["code"], "seat_occupied")

            horse_before = client.get(f"/api/mounts/combinations/{horse['id']}", headers=AUTH).json()
            updated_chariot = client.put(f"/api/mounts/combinations/{chariot['id']}", headers=AUTH, json={
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test", "pose": "standing_chariot"},
                    {"seat_id": "seat_1", "asset_id": rider_id, "action": "elbow_test", "pose": "standing_chariot"},
                ],
                "options": {"turn_sync": True, "wheel_sync": True, "root_motion_suppressed": True},
            })
            self.assertEqual(updated_chariot.status_code, 200, updated_chariot.text)
            horse_after = client.get(f"/api/mounts/combinations/{horse['id']}", headers=AUTH).json()
            self.assertEqual(horse_after["riders"], horse_before["riders"])
            self.assertEqual(horse_after["state"], "draft")
            rider_mid = client.get(f"/api/assets/{rider_id}", headers=AUTH).json()
            self.assertEqual(rider_mid["latest_version"], rider_before["latest_version"])
            self.assertEqual(len(rider_mid["versions"]), len(rider_before["versions"]))
            rider_files_after = {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.workspace.joinpath("assets", rider_id).rglob("*.glb")
            }
            self.assertEqual(rider_files_after, rider_files_before)

            rejected_root = client.put(f"/api/mounts/combinations/{horse['id']}", headers=AUTH, json={"options": {"root_motion_suppressed": False}})
            self.assertEqual(rejected_root.status_code, 400)
            self.assertEqual(rejected_root.json()["detail"]["code"], "root_motion_must_be_suppressed")

    def test_compose_horse_chariot_elephant_godot_and_numeric_evidence(self) -> None:
        with self.client() as client:
            _, mounts_catalog, rider = self.bootstrap(client)
            rider_id = rider["asset_id"]
            combos = {
                "horse": client.post("/api/mounts/combinations", headers=AUTH, json={
                    "name": "一人一马", "mount_asset_id": mounts_catalog["horse"]["asset_id"],
                    "riders": [{"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test", "pose": "cross_saddle"}],
                }).json(),
                "chariot": client.post("/api/mounts/combinations", headers=AUTH, json={
                    "name": "两人战车", "mount_asset_id": mounts_catalog["chariot"]["asset_id"],
                    "riders": [
                        {"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test", "pose": "standing_chariot"},
                        {"seat_id": "seat_1", "asset_id": rider_id, "action": "elbow_test", "pose": "standing_chariot"},
                    ],
                }).json(),
                "elephant": client.post("/api/mounts/combinations", headers=AUTH, json={
                    "name": "两人战象", "mount_asset_id": mounts_catalog["elephant"]["asset_id"],
                    "riders": [
                        {"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test", "pose": "seated_elephant"},
                        {"seat_id": "seat_1", "asset_id": rider_id, "action": "elbow_test", "pose": "seated_elephant"},
                    ],
                }).json(),
            }
            expected = {
                "horse": (1, []),
                "chariot": (2, ["wheel_L", "wheel_R"]),
                "elephant": (2, []),
            }
            for kind, (expected_riders, expected_wheels) in expected.items():
                combo = combos[kind]
                self.assertEqual(combo["mount_version_locked"], True)
                self.assertEqual(combo["mount_version_superseded"], False)
                created = client.post(f"/api/mounts/combinations/{combo['id']}/compose", headers=AUTH)
                self.assertEqual(created.status_code, 200, created.text)
                job = self.wait_job(client, created.json()["job"]["id"], timeout=120)
                self.assertEqual(job["state"], "passed", job.get("error_message"))
                result = job["result"]
                self.assertEqual(result["rider_count"], expected_riders)
                self.assertTrue(result["root_motion_suppressed"])
                self.assertFalse(result["duplicate_root_motion"])
                self.assertEqual(result["root_motion_channels"], 0)
                self.assertEqual(result["wheel_bones"], expected_wheels)
                self.assertEqual(result["mount_version"], combo["mount_version"])
                self.assertIn("/releases/", result["glb_path"])
                self.assertTrue(Path(result["release_manifest_path"]).is_file())
                self.assertTrue(result.get("terminal_output"), "组合产物必须明确标记终态")
                self.assertFalse(result.get("derivation_allowed"))
                self.assertEqual(result.get("derivation_policy"), "composed_multi_armature_terminal")
                combo_inspect = inspect_glb(Path(result["glb_path"]))
                combo_rig = combo_inspect.get("rig") or {}
                self.assertEqual(combo_rig.get("binding_mode"), "multi_skin")
                self.assertEqual((combo_rig.get("rest_metadata") or {}).get("status"), "missing")
                self.assertTrue(combo_rig.get("terminal_multi_skin_assembly"))
                self.assertTrue(result["godot"]["ok"])
                self.assertGreaterEqual(result["godot"]["meshes"], 2)
                self.assertEqual(result["godot"]["rider_root_translation_tracks"], 0)
                self.assertLessEqual(result["godot"]["rider_root_motion_max_displacement_m"], 0.001)
                self.assertEqual(sorted(result["seat_ids"]), sorted(result["godot"]["seats_found"]))
                clip_names = set()
                for idx, rider_report in enumerate(result["riders"]):
                    self.assertEqual(rider_report["source_action"], "elbow_test")
                    self.assertIn("elbow_test", rider_report["available_actions"])
                    self.assertTrue(rider_report["copy_verified"])
                    self.assertTrue(rider_report["pose_transform_applied"])
                    self.assertEqual(rider_report["pose_transform"]["pose"], rider_report["pose"])
                    self.assertTrue(rider_report["pose_transform"]["applied"])
                    self.assertGreaterEqual(rider_report["pose_transform"]["min_angle_from_rest_deg"], 2.0)
                    self.assertIn("thigh.L", rider_report["pose_transform"]["evaluated"])
                    self.assertIn("shin.R", rider_report["pose_transform"]["evaluated"])
                    self.assertTrue(all(item.get("pose_applied") for item in rider_report["mapped_actions"]))
                    self.assertTrue(rider_report["upper_body_preserved"])
                    self.assertGreater(rider_report["upper_body_max_rotation_deg"], 10.0)
                    self.assertGreaterEqual(rider_report["root_motion_channels_removed"], 1)
                    self.assertEqual(rider_report["root_motion_channels"], 0)
                    self.assertFalse(rider_report["duplicate_root_motion"])
                    self.assertLessEqual(rider_report["root_motion_evaluation"]["root_hips_max_displacement_m"], 0.001)
                    self.assertIn("hips", rider_report["root_motion_evaluation"]["root_hips"])
                    self.assertIn("forearm.R", rider_report["upper_body_moving_bones"])
                    clip_names.add(rider_report["action"])
                self.assertEqual(len(clip_names), expected_riders)

                godot = result["godot"]
                self.assertEqual(godot["errors"], [])
                groups = godot["rider_groups"]
                self.assertEqual(set(groups), {r["seat_id"] for r in result["riders"]})
                seat_ids = sorted(groups)
                for i, left in enumerate(seat_ids):
                    self.assertGreaterEqual(groups[left]["bind_count"], 18)
                    for right in seat_ids[i + 1:]:
                        self.assertFalse(set(groups[left]["bind_indices"]) & set(groups[right]["bind_indices"]))
                        self.assertNotEqual(groups[left]["armature_group_bone"], groups[right]["armature_group_bone"])
                for rider_report in result["riders"]:
                    sid = rider_report["seat_id"]
                    checks = godot["rider_action_checks"][sid]
                    self.assertEqual(checks["clip"], rider_report["action"])
                    self.assertEqual(checks["expected_pose"], rider_report["pose"])
                    self.assertTrue(checks["pose_transform_applied"])
                    self.assertGreaterEqual(checks["pose_min_delta_deg"], 2.0)
                    self.assertGreater(checks["bone_tracks"], 0)
                    self.assertGreater(checks["rotation_3d_tracks"], 0)
                    self.assertGreater(checks["target_seat_rotation_tracks"], 0)
                    self.assertEqual(checks["root_hips_nonconstant_position_tracks"], 0)
                    self.assertLessEqual(checks["root_motion_max_displacement_m"], 0.001)
                    self.assertTrue(checks["upper_body_moving_bones"])
                    self.assertGreater(checks["upper_body_max_motion_deg"], 5.0)
                    if expected_riders > 1:
                        self.assertLessEqual(checks["other_rider_upper_body_max_motion_deg"], 0.1)
                godot_seats = godot["seat_verification"]
                if expected_riders > 1:
                    self.assertEqual(len(godot_seats["pair_distance_rest_m"]), 1)
                    self.assertGreater(min(godot_seats["pair_distance_min_m"].values()), 0.01)
                for seat_id in seat_ids:
                    seat = godot_seats["seats"][seat_id]
                    self.assertLess(seat["hips_follow_error_m"], 0.01)
                    self.assertLess(seat["hips_rest_distance_m"], 0.02)
                if expected_wheels:
                    self.assertEqual(set(godot["wheel_rotation_deg"]), set(expected_wheels))
                    blender_verification = result["wheel_verification"]
                    godot_verification = godot["wheel_verification"]
                    for verification in (blender_verification, godot_verification):
                        self.assertTrue(verification["ok"])
                        self.assertEqual(verification["action"], "chariot_roll")
                        self.assertTrue(verification["all_wheels_same_action"])
                        self.assertTrue(verification["axis_consistent"])
                        self.assertTrue(verification["direction_consistent"])
                        self.assertTrue(verification["roll_ratio_ok"])
                        self.assertTrue(verification["sync_ok"])
                        self.assertLessEqual(verification["sync_max_error_deg"], verification["sync_tolerance_deg"])
                        self.assertTrue(verification["left_right"]["checked"])
                        self.assertTrue(verification["left_right"]["ok"])
                        self.assertEqual(verification["left_right"]["left_bone"], "wheel_L")
                        self.assertEqual(verification["left_right"]["right_bone"], "wheel_R")
                        for wheel_evidence in verification["wheels"].values():
                            self.assertTrue(wheel_evidence["axis_consistent"])
                            self.assertTrue(wheel_evidence["direction_consistent"])
                            self.assertLessEqual(wheel_evidence["axis_max_deviation_deg"], 5.0)
                            self.assertAlmostEqual(sum(v * v for v in wheel_evidence["axis"]), 1.0, places=4)
                    for wheel, evidence in godot["wheel_rotation_deg"].items():
                        self.assertEqual(evidence["clip"], "chariot_roll")
                        self.assertGreater(evidence["total_turn_deg"], 300.0)
                        self.assertGreaterEqual(evidence["rotation_track_keys"], 2)
                        self.assertGreater(sum(v * v for v in evidence["axis"]), 0.5)
                        self.assertAlmostEqual(evidence["roll_ratio"], 1.0, places=3)
                        blender_wheel = result["wheel_rotation_deg"][wheel]
                        self.assertEqual(blender_wheel["action"], "chariot_roll")
                        self.assertEqual(blender_wheel["action"], evidence["clip"])
                        self.assertGreater(blender_wheel["total_turn_deg"], 300.0)
                        self.assertTrue(blender_wheel["axis_consistent"])
                        self.assertTrue(blender_wheel["direction_consistent"])
                detail = client.get(f"/api/mounts/combinations/{combo['id']}", headers=AUTH).json()
                self.assertEqual(detail["state"], "passed")
                self.assertTrue(detail["preview_ready"])
                self.assertFalse(detail["mount_version_superseded"])
                preview = client.get(f"/api/mounts/combinations/{combo['id']}/file", headers=AUTH)
                self.assertEqual(preview.status_code, 200)
                self.assertEqual(preview.content[:4], b"glTF")
                report = client.get(f"/api/mounts/combinations/{combo['id']}/report", headers=AUTH).json()
                self.assertTrue(report["root_motion_suppressed"])
                self.assertFalse(report["duplicate_root_motion"])
                self.assertEqual(report["mount_version"], combo["mount_version"])
                if kind == "chariot":
                    positions = [tuple(r["seat_world"]) for r in report["riders"]]
                    self.assertEqual(len(set(positions)), 2)
                    self.assertIn("chariot_roll", report["mount_actions"])
                    self.assertIn("chariot_idle", report["mount_actions"])
                    self.assertEqual(set(report["wheel_rotation_deg"]), {"wheel_L", "wheel_R"})
                if kind == "elephant":
                    self.assertTrue(any("象鼻" in text for text in report.get("limitations") or []))

    def test_invalid_action_and_mount_version_lock(self) -> None:
        with self.client() as client:
            _, mounts_catalog, rider = self.bootstrap(client)
            rider_id = rider["asset_id"]
            horse_id = mounts_catalog["horse"]["asset_id"]
            bad = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "无效动作", "mount_asset_id": horse_id,
                "riders": [{"seat_id": "seat_0", "asset_id": rider_id, "action": "definitely_missing_action"}],
            })
            self.assertEqual(bad.status_code, 409, bad.text)
            detail = bad.json()["detail"]
            self.assertEqual(detail["code"], "rider_action_unavailable")
            self.assertEqual(detail["details"]["action"], "definitely_missing_action")
            self.assertIn("elbow_test", detail["details"]["available_actions"])
            self.assertEqual(detail["details"]["available_actions"], ["elbow_test"])
            bad_version = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "无效乘员版本", "mount_asset_id": horse_id,
                "riders": [{
                    "seat_id": "seat_0", "asset_id": rider_id,
                    "version": "v9999", "action": "elbow_test",
                }],
            })
            self.assertEqual(bad_version.status_code, 409, bad_version.text)
            self.assertEqual(bad_version.json()["detail"]["code"], "rider_version_missing")
            with self.assertRaises(mounts.RiderActionError) as empty_action:
                mounts.validate_rider_action("", ["elbow_test"])
            self.assertEqual(empty_action.exception.code, "rider_action_required")
            self.assertEqual(empty_action.exception.status, 400)

            combo_resp = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "版本锁定", "mount_asset_id": horse_id,
                "riders": [{"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test"}],
            })
            self.assertEqual(combo_resp.status_code, 200, combo_resp.text)
            combo = combo_resp.json()
            locked_version = combo["mount_version"]
            self.assertEqual(locked_version, mounts_catalog["horse"]["latest_version"])
            bad_update = client.put(f"/api/mounts/combinations/{combo['id']}", headers=AUTH, json={
                "riders": [{"seat_id": "seat_0", "asset_id": rider_id, "action": "definitely_missing_action"}],
            })
            self.assertEqual(bad_update.status_code, 409, bad_update.text)
            self.assertEqual(bad_update.json()["detail"]["code"], "rider_action_unavailable")

            # Publish a real new version for the same mount asset; old combination must never drift.
            asset_detail = client.get(f"/api/assets/{horse_id}", headers=AUTH).json()
            v1 = next(v for v in asset_detail["versions"] if v["version"] == locked_version)
            v2_path = self.root / "horse_v0002.glb"
            shutil.copy2(v1["glb_path"], v2_path)
            v2 = db.add_version(
                self.settings, asset_id=horse_id, operation="fixture_revision",
                source_sha256=sha256_file(v2_path), parent_version=locked_version,
                glb_path=str(v2_path), state="source",
            )
            self.assertEqual(v2["version"], "v0002")
            locked_after = client.get(f"/api/mounts/combinations/{combo['id']}", headers=AUTH).json()
            self.assertEqual(locked_after["mount_version"], locked_version)
            self.assertEqual(locked_after["mount_latest_version"], "v0002")
            self.assertTrue(locked_after["mount_version_superseded"])

            drifted = client.post(f"/api/mounts/combinations/{combo['id']}/compose", headers=AUTH)
            self.assertEqual(drifted.status_code, 409, drifted.text)
            self.assertEqual(drifted.json()["detail"]["code"], "mount_version_superseded")
            self.assertEqual(drifted.json()["detail"]["details"]["locked_version"], locked_version)
            self.assertEqual(drifted.json()["detail"]["details"]["latest_version"], "v0002")
            stale_update = client.put(f"/api/mounts/combinations/{combo['id']}", headers=AUTH, json={
                "name": "不应静默漂移",
            })
            self.assertEqual(stale_update.status_code, 409, stale_update.text)
            self.assertEqual(stale_update.json()["detail"]["code"], "mount_version_superseded")

            fresh = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "新版本组合", "mount_asset_id": horse_id,
                "riders": [{"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test"}],
            })
            self.assertEqual(fresh.status_code, 200, fresh.text)
            self.assertEqual(fresh.json()["mount_version"], "v0002")

            # Explicit version patch is the intentional re-validation path; the default
            # REST schema still needs the main agent to expose optional mount_version.
            locked_validation = mounts.validate_combination(
                self.settings, mount_asset_id=horse_id, riders=combo["riders"], options=combo["options"],
                mount_version=locked_version, require_current_mount_version=False,
            )
            self.assertEqual(locked_validation["mount_version"]["version"], locked_version)
            self.assertTrue(locked_validation["mount_version_superseded"])
            self.assertEqual(locked_validation["mount_latest_version"], "v0002")
            updated = mounts.update_combination(self.settings, combo["id"], {"mount_version": "v0002"})
            self.assertEqual(updated["mount_version"], "v0002")
            self.assertFalse(updated["mount_version_superseded"])

            created = client.post(f"/api/mounts/combinations/{combo['id']}/compose", headers=AUTH)
            self.assertEqual(created.status_code, 200, created.text)
            job = self.wait_job(client, created.json()["job"]["id"], timeout=120)
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            self.assertEqual(job["result"]["mount_version"], "v0002")
            self.assertEqual(job["result"]["riders"][0]["source_action"], "elbow_test")

    def test_real_action_copy_root_motion_evaluator(self) -> None:
        custom_glb = self.build_root_motion_rider()
        with self.client() as client:
            _, mounts_catalog, _ = self.bootstrap(client)
            imported = client.post(
                "/api/assets/import",
                params={"filename": custom_glb.name, "name": "根运动骑手", "kind": "humanoid"},
                headers=AUTH, content=custom_glb.read_bytes(),
            )
            self.assertEqual(imported.status_code, 200, imported.text)
            payload = imported.json()
            rider_id = payload["asset"]["id"]
            self.assertEqual(set(payload["inspection"]["animations"]["names"]), {"elbow_test", "root_motion_test"})
            combo_resp = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "根运动求值", "mount_asset_id": mounts_catalog["horse"]["asset_id"],
                "riders": [{"seat_id": "seat_0", "asset_id": rider_id, "action": "root_motion_test"}],
            })
            self.assertEqual(combo_resp.status_code, 200, combo_resp.text)
            combo = combo_resp.json()
            created = client.post(f"/api/mounts/combinations/{combo['id']}/compose", headers=AUTH)
            self.assertEqual(created.status_code, 200, created.text)
            job = self.wait_job(client, created.json()["job"]["id"], timeout=120)
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            result = job["result"]
            rider_report = result["riders"][0]
            self.assertEqual(rider_report["source_action"], "root_motion_test")
            self.assertEqual(set(rider_report["available_actions"]), {"elbow_test", "root_motion_test"})
            self.assertTrue(rider_report["copy_verified"])
            self.assertTrue(rider_report["upper_body_preserved"])
            self.assertGreater(rider_report["upper_body_max_rotation_deg"], 10.0)
            self.assertGreaterEqual(rider_report["root_motion_channels_removed"], 1)
            self.assertEqual(rider_report["root_motion_channels"], 0)
            self.assertFalse(rider_report["duplicate_root_motion"])
            self.assertLessEqual(rider_report["root_motion_evaluation"]["root_hips_max_displacement_m"], 0.001)
            self.assertEqual(rider_report["root_motion_evaluation"]["root_hips"]["hips"]["max_displacement_m"], 0.0)
            mapped_sources = {item["source_action"] for item in rider_report["mapped_actions"]}
            self.assertEqual(mapped_sources, {"elbow_test", "root_motion_test"})
            self.assertTrue(all(item["copy_verified"] for item in rider_report["mapped_actions"]))
            self.assertTrue(all(item.get("source_archive_action") for item in rider_report["mapped_actions"]))
            self.assertEqual(rider_report["action"], "rider_seat_0_root_motion_test")
            self.assertIn("rider_seat_0_elbow_test", result["godot"]["clips"])
            self.assertIn("rider_seat_0_root_motion_test", result["godot"]["clips"])
            self.assertFalse(any(clip.startswith("source__") for clip in result["godot"]["clips"]))
            godot_check = result["godot"]["rider_action_checks"]["seat_0"]
            self.assertEqual(godot_check["clip"], "rider_seat_0_root_motion_test")
            self.assertLessEqual(godot_check["root_motion_max_displacement_m"], 0.001)
            self.assertEqual(godot_check["root_hips_nonconstant_position_tracks"], 0)
            self.assertGreater(godot_check["target_seat_rotation_tracks"], 0)
            self.assertTrue(godot_check["upper_body_moving_bones"])
            self.assertGreater(godot_check["upper_body_max_motion_deg"], 5.0)

    def test_atomic_publish_fault_recovery_and_concurrency(self) -> None:
        with self.client() as client:
            _, mounts_catalog, rider = self.bootstrap(client)
            rider_id = rider["asset_id"]
            combo = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "发布故障恢复", "mount_asset_id": mounts_catalog["chariot"]["asset_id"],
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test", "pose": "standing_chariot"},
                    {"seat_id": "seat_1", "asset_id": rider_id, "action": "elbow_test", "pose": "standing_chariot"},
                ],
            }).json()
            created = client.post(f"/api/mounts/combinations/{combo['id']}/compose", headers=AUTH)
            self.assertEqual(created.status_code, 200, created.text)
            first_job = self.wait_job(client, created.json()["job"]["id"], timeout=120)
            self.assertEqual(first_job["state"], "passed", first_job.get("error_message"))
            first_result = first_job["result"]
            first_path = Path(first_result["glb_path"])
            first_report_path = Path(first_result["report_path"])
            first_release_dir = Path(first_result["release_dir"])
            first_hash = sha256_file(first_path)
            self.assertTrue(first_path.is_file())
            self.assertTrue(first_report_path.is_file())
            self.assertTrue(first_release_dir.is_dir())
            self.assertNotEqual(first_path.parent, self.workspace / "combinations" / combo["id"])

            # Staging fault: partial hidden staging directory is cleaned and no old file is touched.
            def fail_staging(staging_dir: Path, release_dir: Path, files: dict, manifest: dict) -> None:
                staging_dir.mkdir(parents=True)
                (staging_dir / "composed.glb").write_bytes(b"partial")
                raise RuntimeError("injected staging failure")

            dummy_files = {"composed.glb": first_path, "compose_report.json": first_report_path}
            with mock.patch.object(mounts, "_write_release_staging", side_effect=fail_staging):
                with self.assertRaisesRegex(RuntimeError, "injected staging failure"):
                    mounts._publish_release_bundle(
                        self.settings, combo_id=combo["id"], job_id="job_fault_staging", files=dummy_files,
                    )
            combo_root = self.workspace / "combinations" / combo["id"]
            self.assertEqual(list(combo_root.glob(".publish-*.tmp")), [])
            self.assertTrue(first_path.is_file())
            self.assertEqual(sha256_file(first_path), first_hash)

            # Real fault after release bundle preparation: pointer commit is refused/raced.
            with mock.patch.object(mounts, "_commit_release_pointer", return_value=False):
                failed = client.post(f"/api/mounts/combinations/{combo['id']}/compose", headers=AUTH)
                self.assertEqual(failed.status_code, 200, failed.text)
                failed_job = self.wait_job(client, failed.json()["job"]["id"], timeout=120)
            self.assertEqual(failed_job["state"], "failed")
            self.assertIn("发布冲突", failed_job.get("error_message") or "")
            raw_after_failure = mounts._combination_row(self.settings, combo["id"])
            self.assertEqual(raw_after_failure["preview_glb_path"], str(first_path))
            self.assertEqual(raw_after_failure["report_path"], str(first_report_path))
            self.assertEqual(len(list((combo_root / "releases").iterdir())), 1)
            self.assertTrue(first_path.is_file())
            self.assertEqual(sha256_file(first_path), first_hash)
            preview_after_failure = client.get(f"/api/mounts/combinations/{combo['id']}/file", headers=AUTH)
            self.assertEqual(preview_after_failure.status_code, 200)
            self.assertEqual(preview_after_failure.content[:4], b"glTF")

            # Retry creates a new immutable release; old release remains intact as backup.
            retried = client.post(f"/api/mounts/combinations/{combo['id']}/compose", headers=AUTH)
            self.assertEqual(retried.status_code, 200, retried.text)
            retry_job = self.wait_job(client, retried.json()["job"]["id"], timeout=120)
            self.assertEqual(retry_job["state"], "passed", retry_job.get("error_message"))
            retry_result = retry_job["result"]
            second_path = Path(retry_result["glb_path"])
            self.assertNotEqual(second_path, first_path)
            self.assertNotEqual(Path(retry_result["release_dir"]), first_release_dir)
            self.assertTrue(first_path.is_file())
            self.assertEqual(sha256_file(first_path), first_hash)
            self.assertTrue(second_path.is_file())
            detail = client.get(f"/api/mounts/combinations/{combo['id']}", headers=AUTH).json()
            self.assertEqual(detail["state"], "passed")
            self.assertTrue(detail["preview_ready"])

            # Active-job guard and stale conditional pointer cannot overwrite the published release.
            fake_job_id = db.new_id("job")
            now = mounts._now()
            with db.get_conn(self.settings) as conn:
                # Insert a running sentinel directly: create_job(state=queued)
                # could be claimed by the test's real JobRunner thread first.
                conn.execute(
                    "INSERT INTO jobs(id, asset_id, type, state, step, progress, params_json, checkpoint_json, result_json, created_at, started_at) "
                    "VALUES(?, NULL, 'mount_compose', 'running', 'test guard', 0, ?, '{}', '{}', ?, ?)",
                    (fake_job_id, json.dumps({"combination_id": combo["id"]}), now, now),
                )
                conn.execute(
                    "UPDATE mount_combinations SET state='queued', job_id=? WHERE id=?",
                    (fake_job_id, combo["id"]),
                )
                conn.commit()
            with self.assertRaises(mounts.MountError) as context:
                mounts.create_compose_job(self.settings, combo["id"])
            self.assertEqual(context.exception.code, "compose_in_progress")
            self.assertEqual(context.exception.status, 409)
            # Finalizing the job and moving the combo pointer are one transaction:
            # an injected job-row failure must roll the combo pointer back too.
            with db.get_conn(self.settings) as conn:
                conn.execute(
                    "CREATE TRIGGER fail_finalize_job BEFORE UPDATE OF state ON jobs "
                    f"WHEN OLD.id='{fake_job_id}' AND NEW.state='passed' "
                    "BEGIN SELECT RAISE(ABORT, 'injected job finalize failure'); END"
                )
                conn.commit()
            with self.assertRaises(Exception):
                mounts._commit_release_pointer(
                    self.settings,
                    combo_id=combo["id"],
                    job_id=fake_job_id,
                    result={"glb_path": "/tmp/atomic_stale.glb", "report_path": "/tmp/atomic_stale.json"},
                    finalize_job=True,
                    checkpoint_json="{}",
                )
            with db.get_conn(self.settings) as conn:
                conn.execute("DROP TRIGGER fail_finalize_job")
                conn.commit()
                fake_job = conn.execute("SELECT state FROM jobs WHERE id=?", (fake_job_id,)).fetchone()
            self.assertEqual(fake_job["state"], "running")
            raw_after_rollback = mounts._combination_row(self.settings, combo["id"])
            self.assertEqual(raw_after_rollback["state"], "queued")
            self.assertEqual(raw_after_rollback["preview_glb_path"], str(second_path))
            stale = mounts._commit_release_pointer(
                self.settings, combo_id=combo["id"], job_id="job_stale_concurrent",
                result={"glb_path": "/tmp/stale.glb", "report_path": "/tmp/stale.json"},
            )
            self.assertFalse(stale)
            raw_after_stale = mounts._combination_row(self.settings, combo["id"])
            self.assertEqual(raw_after_stale["preview_glb_path"], str(second_path))
            self.assertTrue(second_path.is_file())
            preview_after_stale = client.get(f"/api/mounts/combinations/{combo['id']}/file", headers=AUTH)
            self.assertEqual(preview_after_stale.status_code, 200)
            self.assertEqual(preview_after_stale.content[:4], b"glTF")

    def test_pose_enum_and_wheel_configuration_gates(self) -> None:
        with self.client() as client:
            _, mounts_catalog, rider = self.bootstrap(client)
            rider_id = rider["asset_id"]
            invalid_pose = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "非法姿态", "mount_asset_id": mounts_catalog["horse"]["asset_id"],
                "riders": [{
                    "seat_id": "seat_0", "asset_id": rider_id,
                    "action": "elbow_test", "pose": "slouched_unknown",
                }],
            })
            self.assertEqual(invalid_pose.status_code, 400, invalid_pose.text)
            detail = invalid_pose.json()["detail"]
            self.assertEqual(detail["code"], "invalid_rider_pose")
            self.assertEqual(
                set(detail["details"]["allowed_poses"]),
                {"cross_saddle", "seated_elephant", "standing_chariot"},
            )
            with self.assertRaises(mounts.MountError) as pose_error:
                mounts.validate_rider_pose("")
            self.assertEqual(pose_error.exception.code, "invalid_rider_pose")

            disabled_sync = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "关闭轮轴同步", "mount_asset_id": mounts_catalog["chariot"]["asset_id"],
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_id, "action": "elbow_test", "pose": "standing_chariot"},
                    {"seat_id": "seat_1", "asset_id": rider_id, "action": "elbow_test", "pose": "standing_chariot"},
                ],
                "options": {"wheel_sync": False},
            })
            self.assertEqual(disabled_sync.status_code, 400, disabled_sync.text)
            self.assertEqual(disabled_sync.json()["detail"]["code"], "wheel_sync_required")

            for mount_type in ("chariot", "vehicle"):
                with self.assertRaises(mounts.MountError) as empty_profile:
                    mounts._upsert_profile(
                        self.settings,
                        asset_id=mounts_catalog["chariot"]["asset_id"],
                        mount_type=mount_type,
                        rig_template_id="vehicle_chassis_4",
                        root_bone="root",
                        seats=mounts_catalog["chariot"]["seats"],
                        wheels=[],
                        fixture=True,
                        limitations=[],
                    )
                self.assertEqual(empty_profile.exception.code, "wheel_config_required")
                with self.assertRaises(mounts.MountError) as missing_side:
                    mounts._upsert_profile(
                        self.settings,
                        asset_id=mounts_catalog["chariot"]["asset_id"],
                        mount_type=mount_type,
                        rig_template_id="vehicle_chassis_4",
                        root_bone="root",
                        seats=mounts_catalog["chariot"]["seats"],
                        wheels=[{"bone": "wheel_L", "side": ""}, {"bone": "wheel_R", "side": "R"}],
                        fixture=True,
                        limitations=[],
                    )
                self.assertEqual(missing_side.exception.code, "invalid_wheel_config")

    def test_wheel_evidence_rejects_axis_direction_ratio_sync_action_and_length_mismatches(self) -> None:
        specs = [
            {"bone": "wheel_L", "side": "L", "radius": 1.0},
            {"bone": "wheel_R", "side": "R", "radius": 1.0},
        ]
        wheel_l = {
            "bone": "wheel_L", "side": "L", "action": "wheel_roll", "clip": "wheel_roll",
            "total_turn_deg": 360.0, "signed_turn_deg": 360.0, "direction": 1,
            "axis": [1.0, 0.0, 0.0], "canonical_axis": [1.0, 0.0, 0.0],
            "axis_max_deviation_deg": 0.0, "axis_consistent": True,
            "direction_consistent": True, "roll_ratio": 1.0, "expected_roll_ratio": 1.0,
            "sample_count": 25, "step_count": 24,
        }
        wheel_r = copy.deepcopy(wheel_l)
        wheel_r.update({"bone": "wheel_R", "side": "R"})
        verification = {
            "ok": True, "required": True, "action": "wheel_roll", "clip": "wheel_roll",
            "all_wheels_same_action": True, "sample_count": 25,
            "axis_space": "bone_pose", "axis_consistent": True,
            "direction_consistent": True, "roll_ratio_ok": True, "sync_ok": True,
            "sync_max_error_deg": 0.0, "sync_tolerance_deg": 3.6,
            "roll_ratios": {"wheel_R|wheel_L": 1.0},
            "expected_roll_ratios": {"wheel_R|wheel_L": 1.0},
            "left_right": {
                "checked": True, "ok": True, "left_bone": "wheel_L", "right_bone": "wheel_R",
                "same_action": True, "action": "wheel_roll", "axis_ok": True,
                "direction_ok": True, "roll_ratio": 1.0, "expected_roll_ratio": 1.0,
                "roll_ratio_ok": True, "sync_max_error_deg": 0.0, "sync_tolerance_deg": 3.6,
                "sync_ok": True,
            },
            "wheels": {"wheel_L": wheel_l, "wheel_R": wheel_r},
            "errors": [],
        }
        base = {
            "wheel_verification": copy.deepcopy(verification),
            "wheel_rotation_deg": {"wheel_L": copy.deepcopy(wheel_l), "wheel_R": copy.deepcopy(wheel_r)},
            "rolling_wheel_action_checks": {"wheel_roll": copy.deepcopy(verification)},
        }
        mounts._validate_wheel_verification(base, specs, source="unit")

        cases = []

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["wheels"]["wheel_R"]["action"] = "other_roll"
        broken["wheel_rotation_deg"]["wheel_R"]["action"] = "other_roll"
        cases.append((broken, "动作不一致"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["all_wheels_same_action"] = False
        cases.append((broken, "同一动作"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["wheels"]["wheel_R"]["axis"] = [0.0, 1.0, 0.0]
        broken["wheel_verification"]["wheels"]["wheel_R"]["axis_max_deviation_deg"] = 90.0
        broken["wheel_verification"]["wheels"]["wheel_R"]["axis_consistent"] = False
        broken["wheel_rotation_deg"]["wheel_R"]["axis"] = [0.0, 1.0, 0.0]
        cases.append((broken, "旋转轴"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["wheels"]["wheel_R"]["signed_turn_deg"] = -360.0
        broken["wheel_verification"]["wheels"]["wheel_R"]["direction"] = -1
        broken["wheel_verification"]["wheels"]["wheel_R"]["direction_consistent"] = False
        cases.append((broken, "滚动方向"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["roll_ratios"]["wheel_R|wheel_L"] = 0.5
        broken["wheel_verification"]["roll_ratio_ok"] = False
        cases.append((broken, "滚动比"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["sync_max_error_deg"] = 12.0
        broken["wheel_verification"]["sync_ok"] = False
        cases.append((broken, "同步误差"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["wheels"]["wheel_R"]["sample_count"] = 24
        cases.append((broken, "采样数不一致"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["left_right"]["ok"] = False
        cases.append((broken, "左右轮同步"))

        broken = copy.deepcopy(base)
        broken["rolling_wheel_action_checks"]["wheel_roll"]["wheels"]["wheel_R"]["total_turn_deg"] = 0.0
        cases.append((broken, "wheel_R 旋转不足"))

        broken = copy.deepcopy(base)
        broken["rolling_wheel_action_checks"]["wheel_roll"]["sync_ok"] = False
        cases.append((broken, "左右轮逐帧同步"))

        for broken, expected in cases:
            with self.subTest(expected=expected):
                with self.assertRaisesRegex(RuntimeError, expected):
                    mounts._validate_wheel_verification(broken, specs, source="unit")

    def test_create_compose_job_is_atomic_and_concurrency_safe(self) -> None:
        with self.client() as client:
            _, mounts_catalog, rider = self.bootstrap(client)
            created = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "任务事务", "mount_asset_id": mounts_catalog["horse"]["asset_id"],
                "riders": [{
                    "seat_id": "seat_0", "asset_id": rider["asset_id"],
                    "action": "elbow_test", "pose": "cross_saddle",
                }],
            })
            self.assertEqual(created.status_code, 200, created.text)
            combo_id = created.json()["id"]

        def mount_job_count() -> int:
            with db.get_conn(self.settings) as conn:
                row = conn.execute(
                    "SELECT COUNT(*) AS count FROM jobs WHERE type='mount_compose' AND params_json LIKE ?",
                    (f'%"combination_id":"{combo_id}"%',),
                ).fetchone()
            return int(row["count"])

        self.assertEqual(mount_job_count(), 0)
        with db.get_conn(self.settings) as conn:
            conn.execute(
                "CREATE TRIGGER fail_combo_link BEFORE UPDATE OF state ON mount_combinations "
                "WHEN NEW.state='queued' AND NEW.job_id IS NOT NULL "
                "BEGIN SELECT RAISE(ABORT, 'injected combo link failure'); END"
            )
            conn.commit()
        with self.assertRaises(Exception):
            mounts.create_compose_job(self.settings, combo_id)
        with db.get_conn(self.settings) as conn:
            conn.execute("DROP TRIGGER fail_combo_link")
            conn.commit()
            row = conn.execute(
                "SELECT state, job_id FROM mount_combinations WHERE id=?", (combo_id,),
            ).fetchone()
        self.assertNotEqual(row["state"], "queued")
        self.assertIsNone(row["job_id"])
        self.assertEqual(mount_job_count(), 0)

        barrier = threading.Barrier(2)

        def attempt() -> tuple[str, object]:
            barrier.wait(timeout=5)
            try:
                _, job = mounts.create_compose_job(self.settings, combo_id)
                return "ok", job
            except mounts.MountError as exc:
                return "error", exc

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(attempt) for _ in range(2)]
            results = [future.result(timeout=10) for future in futures]
        successes = [value for kind, value in results if kind == "ok"]
        errors = [value for kind, value in results if kind == "error"]
        self.assertEqual(len(successes), 1, results)
        self.assertEqual(len(errors), 1, results)
        self.assertIsInstance(errors[0], mounts.MountError)
        self.assertEqual(errors[0].code, "compose_in_progress")
        self.assertEqual(mount_job_count(), 1)
        row = mounts._combination_row(self.settings, combo_id)
        self.assertEqual(row["state"], "queued")
        self.assertEqual(row["job_id"], successes[0]["id"])
        job = db.get_job(self.settings, successes[0]["id"])
        self.assertEqual(job["type"], "mount_compose")
        self.assertEqual(job["state"], "queued")
        self.assertEqual(job["params"]["combination_id"], combo_id)

    def test_godot_wheel_verifier_rejects_real_axis_direction_ratio_sync_mutations(self) -> None:
        with self.client() as client:
            _, mounts_catalog, rider = self.bootstrap(client)
            combo = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "轮轴反例", "mount_asset_id": mounts_catalog["chariot"]["asset_id"],
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                    {"seat_id": "seat_1", "asset_id": rider["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                ],
            })
            self.assertEqual(combo.status_code, 200, combo.text)
            created = client.post(f"/api/mounts/combinations/{combo.json()['id']}/compose", headers=AUTH)
            self.assertEqual(created.status_code, 200, created.text)
            job = self.wait_job(client, created.json()["job"]["id"], timeout=120)
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            result = job["result"]
            source_glb = Path(result["glb_path"])
            riders = result["riders"]
            expected_specs = [
                {"bone": "wheel_L", "side": "L", "radius": 1.0},
                {"bone": "wheel_R", "side": "R", "radius": 1.0},
            ]

        mutate_script = """
import math, sys
from pathlib import Path
import bpy

args = sys.argv[sys.argv.index("--") + 1:]
source, out_dir = Path(args[0]), Path(args[1])
out_dir.mkdir(parents=True, exist_ok=True)

def iter_fcurves(action):
    layers = getattr(action, "layers", None)
    if layers:
        for layer in layers:
            for strip in getattr(layer, "strips", []) or []:
                for bag in getattr(strip, "channelbags", []) or []:
                    yield from (getattr(bag, "fcurves", []) or [])
        return
    yield from (getattr(action, "fcurves", []) or [])

def create_bad(mode):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 12
    bpy.ops.import_scene.gltf(filepath=str(source))
    action = bpy.data.actions.get("chariot_roll")
    if action is None:
        raise RuntimeError("missing chariot_roll")
    curves = {
        int(fc.array_index): fc
        for fc in iter_fcurves(action)
        if str(fc.data_path) == 'pose.bones["wheel_R"].rotation_quaternion'
    }
    if len(curves) != 4:
        raise RuntimeError(f"missing wheel_R quaternion curves: {sorted(curves)}")
    frames = sorted({round(float(k.co.x), 6) for fc in curves.values() for k in fc.keyframe_points})
    for frame in frames:
        w, x, y, z = [float(curves[i].evaluate(frame)) for i in range(4)]
        if mode == "axis":
            nw, nx, ny, nz = w, 0.0, 0.0, x
        elif mode == "direction":
            nw, nx, ny, nz = w, -x, 0.0, 0.0
        elif mode == "ratio":
            theta = 2.0 * math.atan2(x, w)
            half = theta * 0.5
            nw, nx, ny, nz = math.cos(half * 0.5), math.sin(half * 0.5), 0.0, 0.0
        elif mode == "sync":
            norm_t = max(0.0, min(1.0, frame / max(frames[-1], 1e-9)))
            theta = 2.0 * math.pi * min(1.0, norm_t * 2.0)
            nw, nx, ny, nz = math.cos(theta * 0.5), math.sin(theta * 0.5), 0.0, 0.0
        else:
            raise RuntimeError(mode)
        norm = math.sqrt(nw*nw + nx*nx + ny*ny + nz*nz) or 1.0
        vals = [nw / norm, nx / norm, ny / norm, nz / norm]
        for index in range(4):
            curve = curves[index]
            existing = next(
                (point for point in curve.keyframe_points if abs(float(point.co.x) - frame) < 1e-5),
                None,
            )
            if existing is None:
                existing = curve.keyframe_points.insert(frame, vals[index], options={"FAST"})
            else:
                existing.co.y = vals[index]
        for curve in curves.values():
            curve.update()
    bpy.ops.export_scene.gltf(
        filepath=str(out_dir / f"bad_{mode}.glb"), export_format="GLB", export_skins=True,
        export_animations=True, export_animation_mode="ACTIONS", export_nla_strips=True,
        export_normals=True, export_materials="EXPORT", export_extras=True,
    )

for mode in ("axis", "direction", "ratio", "sync"):
    create_bad(mode)
"""
        out_dir = self.root / "bad_wheel_glbs"
        self.run_blender_helper("mutate_wheels", mutate_script, str(source_glb), str(out_dir))
        expected_errors = {
            "axis": "旋转轴",
            "direction": "滚动方向",
            "ratio": "滚动比",
            "sync": "同步",
        }
        for mode, expected_text in expected_errors.items():
            with self.subTest(mode=mode):
                report = godot_mount_verify.verify_mount_glb(
                    self.settings,
                    glb_path=out_dir / f"bad_{mode}.glb",
                    out_dir=self.root / f"bad_verify_{mode}",
                    expected_riders=result["rider_count"],
                    expected_seats=result["seat_ids"],
                    expected_rider_actions=[item["action"] for item in riders],
                    expected_wheels=result["wheel_bones"],
                    expected_wheel_specs=expected_specs,
                    expected_rider_clips=[
                        {
                            "seat_id": item["seat_id"], "clip": item["action"],
                            "source_action": item.get("source_action"), "pose": item["pose"],
                        }
                        for item in riders
                    ],
                    expected_mount_actions=result["mount_actions"],
                    expected_preserved_clips=[
                        mapped["exported_action"]
                        for item in riders
                        for mapped in item.get("mapped_actions") or []
                        if mapped.get("exported_action")
                    ],
                )
                self.assertFalse(report["ok"], report)
                godot_result = report.get("godot_result") or {}
                wheel_result = godot_result.get("wheel_verification") or {}
                self.assertFalse(wheel_result.get("ok", True), godot_result)
                combined_errors = " ".join(
                    [str(item) for item in report.get("errors") or []]
                    + [str(item) for item in godot_result.get("errors") or []]
                )
                self.assertIn(expected_text, combined_errors)

    def test_blender_and_godot_subprocesses_use_minimal_env(self) -> None:
        fake = mock.Mock(returncode=1, stdout="", stderr="stop")
        job_dir = self.root / "env_job"
        job_dir.mkdir(parents=True)
        secret_env = {
            "WAS_API_TOKEN": "secret-api-token",
            "ARK_API_KEY": "secret-ark-key",
            "VITE_DEBUG_TOKEN": "secret-vite-token",
        }
        with mock.patch.dict(os.environ, secret_env, clear=False):
            with mock.patch.object(mounts.subprocess, "run", return_value=fake) as blender_run:
                with self.assertRaises(RuntimeError):
                    mounts._run_blender(
                        self.settings, "compose_mount.py", self.root / "config.json",
                        self.root / "report.json", job_dir, "env_probe",
                    )
            blender_env = blender_run.call_args.kwargs["env"]
            for key in secret_env:
                self.assertNotIn(key, blender_env)
            self.assertEqual(Path(blender_env["TMPDIR"]).resolve(), (job_dir / "tmp_blender").resolve())

            glb = self.root / "dummy.glb"
            glb.write_bytes(b"glTF" + b"\x00" * 16)
            with mock.patch.object(godot_mount_verify.subprocess, "run", return_value=fake) as godot_run:
                report = godot_mount_verify.verify_mount_glb(
                    self.settings, glb_path=glb, out_dir=self.root / "godot_env_probe",
                    expected_riders=1, expected_seats=["seat_0"],
                    expected_rider_actions=["elbow_test"], expected_wheels=[],
                )
            self.assertFalse(report["ok"])
            godot_env = godot_run.call_args.kwargs["env"]
            for key in secret_env:
                self.assertNotIn(key, godot_env)
            self.assertEqual(
                Path(godot_env["TMPDIR"]).resolve(),
                (self.root / "godot_env_probe" / "godot_mount_project" / ".tmp").resolve(),
            )


if __name__ == "__main__":
    unittest.main()
