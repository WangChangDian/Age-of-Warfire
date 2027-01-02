from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import warnings
from pathlib import Path

from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import db, mounts
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import sha256_file
from warfire_asset_studio.subprocess_env import clean_subprocess_env


REPO = Path(__file__).resolve().parents[4]
APP_ROOT = REPO / "apps" / "warfire_asset_studio"
MANNEQUIN = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"
CHARIOT_FIXTURE = APP_ROOT / "resources" / "mount_fixtures" / "chariot.glb"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch7-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class Round11Batch7MountTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r11_b7_")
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
            job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
            if job["state"] in {"passed", "failed", "interrupted", "cancelled"}:
                return job
            time.sleep(0.2)
        self.fail(f"job timeout: {job_id}")

    def bootstrap(self, client: TestClient) -> tuple[dict, dict[str, dict], dict]:
        resp = client.post("/api/mounts/bootstrap-fixtures", headers=AUTH)
        self.assertEqual(resp.status_code, 200, resp.text)
        catalog = resp.json()
        by_type = {item["mount_type"]: item for item in catalog["mounts"]}
        self.assertEqual(set(by_type), {"horse", "elephant", "chariot"})
        self.assertTrue(catalog["riders"])
        return catalog, by_type, catalog["riders"][0]

    def run_blender_helper(self, name: str, source: str, *args: str) -> str:
        script_dir = self.root / "helpers"
        script_dir.mkdir(parents=True, exist_ok=True)
        script_path = script_dir / f"{name}.py"
        script_path.write_text(source, encoding="utf-8")
        proc = subprocess.run(
            [BLENDER, "--background", "--factory-startup", "--python", str(script_path), "--", *args],
            text=True, capture_output=True, timeout=120,
            env=clean_subprocess_env(temp_dir=self.root / "helper_tmp"),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:] + proc.stdout[-1500:])
        return proc.stdout or ""

    def state_snapshot(self) -> dict:
        with db.get_conn(self.settings) as conn:
            jobs = int(conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"])
            versions = int(conn.execute("SELECT COUNT(*) AS n FROM versions").fetchone()["n"])
            combinations = int(conn.execute("SELECT COUNT(*) AS n FROM mount_combinations").fetchone()["n"])
            profiles = int(conn.execute("SELECT COUNT(*) AS n FROM mount_profiles").fetchone()["n"])
        files: dict[str, str] = {}
        for subdir in ("combinations", "cache", "published"):
            root = self.workspace / subdir
            if root.is_dir():
                for path in sorted(root.rglob("*")):
                    if path.is_file():
                        files[str(path.relative_to(self.workspace))] = sha256_file(path)
        return {"jobs": jobs, "versions": versions, "combinations": combinations, "profiles": profiles, "files": files}

    def test_terminal_composition_rejected_as_rider_mount_and_derivation(self) -> None:
        with self.client() as client:
            _, by_type, rider = self.bootstrap(client)
            source = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "终态源组合",
                "mount_asset_id": by_type["chariot"]["asset_id"],
                "riders": [{
                    "seat_id": "seat_0", "asset_id": rider["asset_id"],
                    "action": "elbow_test", "pose": "standing_chariot",
                }],
            })
            self.assertEqual(source.status_code, 200, source.text)
            created = client.post(f"/api/mounts/combinations/{source.json()['id']}/compose", headers=AUTH)
            self.assertEqual(created.status_code, 200, created.text)
            job = self.wait_job(client, created.json()["job"]["id"])
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            terminal_glb = Path(job["result"]["glb_path"])
            self.assertTrue(terminal_glb.is_file())

            imported = client.post(
                "/api/assets/import",
                params={"filename": "terminal_composed_copy.glb", "name": "终态组合副本", "kind": "chariot"},
                headers=AUTH,
                content=terminal_glb.read_bytes(),
            )
            self.assertEqual(imported.status_code, 200, imported.text)
            terminal_id = imported.json()["asset"]["id"]

            # A composed artifact is terminal and must never be offered as a
            # fresh rider or mount input, even if its bone set happens to look
            # humanoid.
            bad_rider = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "终态再组合乘员",
                "mount_asset_id": by_type["horse"]["asset_id"],
                "riders": [{
                    "seat_id": "seat_0", "asset_id": terminal_id,
                    "action": "rider_seat_0_elbow_test",
                }],
            })
            self.assertEqual(bad_rider.status_code, 409, bad_rider.text)
            self.assertEqual(bad_rider.json()["detail"]["code"], "terminal_multi_armature")

            bad_profile = client.post("/api/mounts/profiles", headers=AUTH, json={
                "asset_id": terminal_id,
                "mount_type": "chariot",
                "rig_template_id": "vehicle_chassis_4",
                "root_bone": "root",
                "seats": by_type["chariot"]["seats"][:1],
                "wheels": by_type["chariot"]["wheels"],
            })
            self.assertEqual(bad_profile.status_code, 409, bad_profile.text)
            self.assertEqual(bad_profile.json()["detail"]["code"], "terminal_multi_armature")

            with self.assertRaises(mounts.MountError) as context:
                mounts._upsert_profile(
                    self.settings,
                    asset_id=terminal_id,
                    mount_type="chariot",
                    rig_template_id="vehicle_chassis_4",
                    root_bone="root",
                    seats=by_type["chariot"]["seats"][:1],
                    wheels=by_type["chariot"]["wheels"],
                    fixture=False,
                    limitations=[],
                )
            self.assertEqual(context.exception.code, "terminal_multi_armature")

            # Defense in depth: an older workspace may already carry a profile
            # row for a now-terminal asset. Validation must still reject before
            # creating a combination or job.
            now = mounts._now()
            with db.get_conn(self.settings) as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO mount_profiles(asset_id, mount_type, rig_template_id, root_bone, seats_json, wheels_json, fixture, limitations_json, created_at, updated_at) "
                    "VALUES(?, ?, ?, ?, ?, ?, 0, '[]', ?, ?)",
                    (
                        terminal_id, "chariot", "vehicle_chassis_4", "root",
                        mounts._json(by_type["chariot"]["seats"][:1]),
                        mounts._json(by_type["chariot"]["wheels"]), now, now,
                    ),
                )
                conn.commit()

            snapshot = self.state_snapshot()
            bad_mount = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "终态再组合载体",
                "mount_asset_id": terminal_id,
                "riders": [{
                    "seat_id": "seat_0", "asset_id": rider["asset_id"],
                    "action": "elbow_test", "pose": "standing_chariot",
                }],
            })
            self.assertEqual(bad_mount.status_code, 409, bad_mount.text)
            self.assertEqual(bad_mount.json()["detail"]["code"], "terminal_multi_armature")
            with self.assertRaises(mounts.MountError) as validate_context:
                mounts.validate_combination(
                    self.settings,
                    mount_asset_id=terminal_id,
                    riders=[{"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test"}],
                )
            self.assertEqual(validate_context.exception.code, "terminal_multi_armature")

            terminal_cases = [
                ("rig", {"template_id": "vehicle_chassis_4"}),
                ("equip", {"items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}]}),
                ("actions", {"actions": ["idle"]}),
            ]
            for job_type, params in terminal_cases:
                response = client.post(
                    "/api/jobs", headers=AUTH,
                    json={"type": job_type, "asset_id": terminal_id, "params": {"source_version": "v0001", **params}},
                )
                self.assertEqual(response.status_code, 409, (job_type, response.text))
                self.assertEqual(response.headers.get("X-WAS-Precondition-Code"), "terminal_multi_armature")
            self.assertEqual(self.state_snapshot(), snapshot)

    def test_capacity_swap_remove_and_third_seat_no_side_effects(self) -> None:
        with self.client() as client:
            _, by_type, rider_a = self.bootstrap(client)
            rider_b_import = client.post(
                "/api/assets/import",
                params={"filename": "rider_b_copy.glb", "name": "第二名骑手", "kind": "unit"},
                headers=AUTH,
                content=MANNEQUIN.read_bytes(),
            )
            self.assertEqual(rider_b_import.status_code, 200, rider_b_import.text)
            rider_b_id = rider_b_import.json()["asset"]["id"]

            horse = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "单座战马", "mount_asset_id": by_type["horse"]["asset_id"],
                "riders": [{
                    "seat_id": "seat_0", "asset_id": rider_a["asset_id"],
                    "action": "elbow_test", "pose": "cross_saddle",
                }],
            })
            self.assertEqual(horse.status_code, 200, horse.text)
            elephant = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "双座战象", "mount_asset_id": by_type["elephant"]["asset_id"],
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test", "pose": "seated_elephant"},
                    {"seat_id": "seat_1", "asset_id": rider_b_id, "action": "elbow_test", "pose": "seated_elephant"},
                ],
            })
            self.assertEqual(elephant.status_code, 200, elephant.text)
            chariot = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "双座战车", "mount_asset_id": by_type["chariot"]["asset_id"],
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                    {"seat_id": "seat_1", "asset_id": rider_b_id, "action": "elbow_test", "pose": "standing_chariot"},
                ],
            })
            self.assertEqual(chariot.status_code, 200, chariot.text)
            chariot_id = chariot.json()["id"]
            self.assertEqual(horse.json()["capacity"], 1)
            self.assertEqual(elephant.json()["capacity"], 2)
            self.assertEqual(chariot.json()["capacity"], 2)
            self.assertEqual({r["pose"] for r in chariot.json()["riders"]}, {"standing_chariot"})

            before = self.state_snapshot()
            third = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "第三乘员", "mount_asset_id": by_type["chariot"]["asset_id"],
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test"},
                    {"seat_id": "seat_1", "asset_id": rider_b_id, "action": "elbow_test"},
                    {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test"},
                ],
            })
            self.assertEqual(third.status_code, 409, third.text)
            self.assertEqual(third.json()["detail"]["code"], "max_two_riders")
            update_third = client.put(f"/api/mounts/combinations/{chariot_id}", headers=AUTH, json={
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test"},
                    {"seat_id": "seat_1", "asset_id": rider_b_id, "action": "elbow_test"},
                    {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test"},
                ],
            })
            self.assertEqual(update_third.status_code, 409, update_third.text)
            horse_second = client.put(f"/api/mounts/combinations/{horse.json()['id']}", headers=AUTH, json={
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test"},
                    {"seat_id": "seat_1", "asset_id": rider_b_id, "action": "elbow_test"},
                ],
            })
            self.assertEqual(horse_second.status_code, 409, horse_second.text)
            self.assertEqual(horse_second.json()["detail"]["code"], "mount_full")
            disabled_turn = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "关闭转向同步", "mount_asset_id": by_type["horse"]["asset_id"],
                "riders": [{"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test"}],
                "options": {"turn_sync": False},
            })
            self.assertEqual(disabled_turn.status_code, 400, disabled_turn.text)
            self.assertEqual(disabled_turn.json()["detail"]["code"], "turn_sync_required")
            self.assertEqual(self.state_snapshot(), before)

            # Compose the first chariot, then swap seat_0 and remove seat_1.
            first_compose = client.post(f"/api/mounts/combinations/{chariot_id}/compose", headers=AUTH)
            self.assertEqual(first_compose.status_code, 200, first_compose.text)
            first_job = self.wait_job(client, first_compose.json()["job"]["id"])
            self.assertEqual(first_job["state"], "passed", first_job.get("error_message"))
            first_glb = Path(first_job["result"]["glb_path"])
            first_sha = sha256_file(first_glb)
            first_release_files = sorted(str(p.relative_to(self.workspace)) for p in (self.workspace / "combinations").rglob("*") if p.is_file())
            horse_before = client.get(f"/api/mounts/combinations/{horse.json()['id']}", headers=AUTH).json()
            elephant_before = client.get(f"/api/mounts/combinations/{elephant.json()['id']}", headers=AUTH).json()

            updated = client.put(f"/api/mounts/combinations/{chariot_id}", headers=AUTH, json={
                "riders": [{
                    "seat_id": "seat_0", "asset_id": rider_b_id,
                    "action": "elbow_test", "pose": "standing_chariot",
                }],
            })
            self.assertEqual(updated.status_code, 200, updated.text)
            self.assertEqual(updated.json()["rider_count"], 1)
            self.assertEqual(updated.json()["riders"][0]["asset_id"], rider_b_id)
            self.assertEqual(updated.json()["riders"][0]["pose"], "standing_chariot")
            self.assertEqual(client.get(f"/api/mounts/combinations/{horse.json()['id']}", headers=AUTH).json()["riders"], horse_before["riders"])
            self.assertEqual(client.get(f"/api/mounts/combinations/{elephant.json()['id']}", headers=AUTH).json()["riders"], elephant_before["riders"])
            self.assertTrue(first_glb.is_file())
            self.assertEqual(sha256_file(first_glb), first_sha)

            second_compose = client.post(f"/api/mounts/combinations/{chariot_id}/compose", headers=AUTH)
            self.assertEqual(second_compose.status_code, 200, second_compose.text)
            second_job = self.wait_job(client, second_compose.json()["job"]["id"])
            self.assertEqual(second_job["state"], "passed", second_job.get("error_message"))
            result = second_job["result"]
            self.assertEqual(result["rider_count"], 1)
            self.assertEqual(result["seat_ids"], ["seat_0"])
            self.assertEqual(result["riders"][0]["source_action"], "elbow_test")
            self.assertEqual(result["riders"][0]["pose"], "standing_chariot")
            self.assertEqual(len(result["mount_actions"]), 2)
            self.assertEqual(result["godot"]["errors"], [])
            self.assertNotEqual(Path(result["glb_path"]), first_glb)
            all_files = sorted(str(p.relative_to(self.workspace)) for p in (self.workspace / "combinations").rglob("*") if p.is_file())
            self.assertTrue(set(first_release_files).issubset(set(all_files)))
            self.assertEqual(len(list((self.workspace / "combinations" / chariot_id / "releases").iterdir())), 2)

    def test_real_root_motion_turn_sync_and_wheel_evidence(self) -> None:
        turn_script = r'''
import bpy, sys, math
from pathlib import Path
from mathutils import Quaternion
args = sys.argv[sys.argv.index("--") + 1:]
source, output = Path(args[0]), Path(args[1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = 12
bpy.ops.import_scene.gltf(filepath=str(source))
arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
roll = bpy.data.actions.get("chariot_roll")
if roll is None:
    raise RuntimeError("missing chariot_roll")
ad = arm.animation_data
ad.action = roll
if hasattr(ad, "action_slot") and len(roll.slots):
    ad.action_slot = roll.slots[0]
root = arm.pose.bones["root"]
root.rotation_mode = "QUATERNION"
for frame, yaw_deg, loc in ((0, 0.0, (0.0, 0.0, 0.0)), (6, 45.0, (0.0, 0.3, 0.0)), (12, 0.0, (0.0, 0.0, 0.0))):
    bpy.context.scene.frame_set(frame)
    root.rotation_quaternion = Quaternion((0, 0, 1), math.radians(yaw_deg))
    root.location = loc
    root.keyframe_insert(data_path="rotation_quaternion", frame=frame)
    root.keyframe_insert(data_path="location", frame=frame)
bpy.context.scene.frame_set(0)
bpy.ops.export_scene.gltf(
    filepath=str(output), export_format="GLB", export_skins=True, export_animations=True,
    export_animation_mode="ACTIONS", export_nla_strips=True, export_normals=True,
    export_materials="EXPORT", export_extras=True,
)
'''
        turn_glb = self.root / "chariot_turn_derived.glb"
        self.run_blender_helper("make_turn_mount", turn_script, str(CHARIOT_FIXTURE), str(turn_glb))

        with self.client() as client:
            _, by_type, rider = self.bootstrap(client)
            imported = client.post(
                "/api/assets/import",
                params={"filename": turn_glb.name, "name": "转向根运动战车（临时派生夹具）", "kind": "chariot"},
                headers=AUTH,
                content=turn_glb.read_bytes(),
            )
            self.assertEqual(imported.status_code, 200, imported.text)
            mount_id = imported.json()["asset"]["id"]
            profile = client.post("/api/mounts/profiles", headers=AUTH, json={
                "asset_id": mount_id,
                "mount_type": "chariot",
                "rig_template_id": "vehicle_chassis_4",
                "root_bone": "root",
                "seats": by_type["chariot"]["seats"],
                "wheels": by_type["chariot"]["wheels"],
            })
            self.assertEqual(profile.status_code, 200, profile.text)
            combo = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "转向与根运动同步", "mount_asset_id": mount_id,
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                    {"seat_id": "seat_1", "asset_id": rider["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                ],
            })
            self.assertEqual(combo.status_code, 200, combo.text)
            self.assertIs(combo.json()["options"]["turn_sync"], True)
            self.assertIs(combo.json()["options"]["wheel_sync"], True)
            created = client.post(f"/api/mounts/combinations/{combo.json()['id']}/compose", headers=AUTH)
            self.assertEqual(created.status_code, 200, created.text)
            job = self.wait_job(client, created.json()["job"]["id"])
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            result = job["result"]
            self.assertIn("chariot_roll", result["mount_actions"])
            self.assertTrue(result["root_motion_suppressed"])
            self.assertFalse(result["duplicate_root_motion"])
            self.assertEqual(result["root_motion_channels"], 0)

            seat_report = result["seat_verification"]
            self.assertEqual(seat_report["action"], "chariot_roll")
            for seat_id in ("seat_0", "seat_1"):
                seat = seat_report["seats"][seat_id]
                self.assertGreater(seat["max_travel_m"], 0.1)
                self.assertGreater(seat["max_travel_rotation_deg"], 20.0)
                self.assertLessEqual(seat["hips_follow_error_m"], 0.01)
                self.assertLessEqual(seat["hips_rotation_follow_error_deg"], 1.0)
            godot = result["godot"]
            self.assertEqual(godot["seat_verification"]["clip"], "chariot_roll")
            for seat_id in ("seat_0", "seat_1"):
                seat = godot["seat_verification"]["seats"][seat_id]
                self.assertGreater(seat["max_travel_rotation_deg"], 20.0)
                self.assertLessEqual(seat["hips_rotation_follow_error_deg"], 1.0)
                self.assertLessEqual(seat["hips_follow_error_m"], 0.01)
                checks = godot["seat_action_checks"]["chariot_roll"]
                self.assertLessEqual(float(checks["rotation_follow_error_deg"][seat_id]), 1.0)
            self.assertTrue(godot["wheel_verification"]["ok"])
            for wheel in ("wheel_L", "wheel_R"):
                self.assertTrue(godot["wheel_verification"]["wheels"][wheel]["axis_consistent"])
                self.assertTrue(godot["wheel_verification"]["wheels"][wheel]["direction_consistent"])
                self.assertGreater(godot["wheel_verification"]["wheels"][wheel]["total_turn_deg"], 300.0)
            self.assertTrue(godot["wheel_verification"]["left_right"]["ok"])
            self.assertTrue(godot["wheel_verification"]["sync_ok"])
            for rider_report in result["riders"]:
                self.assertEqual(rider_report["source_action"], "elbow_test")
                self.assertTrue(rider_report["copy_verified"])
                self.assertGreaterEqual(rider_report["root_motion_channels_removed"], 1)
                self.assertEqual(rider_report["root_motion_channels"], 0)
                self.assertFalse(rider_report["duplicate_root_motion"])
                self.assertLessEqual(rider_report["root_motion_evaluation"]["root_hips_max_displacement_m"], 0.001)
                self.assertTrue(all(item.get("source_archive_action") for item in rider_report["mapped_actions"]))


if __name__ == "__main__":
    unittest.main()
