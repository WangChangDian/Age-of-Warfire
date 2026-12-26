from __future__ import annotations

import copy
import json
import os
import sqlite3
import subprocess
import tempfile
import unittest
import warnings
from pathlib import Path

from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import db, godot_mount_verify, mounts
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.subprocess_env import clean_subprocess_env

REPO = Path(__file__).resolve().parents[4]
APP_ROOT = Path(__file__).resolve().parents[2]
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
TOKEN = "was-r5-p5-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
MANNEQUIN = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"
CHARIOT_FIXTURE = APP_ROOT / "resources" / "mount_fixtures" / "chariot.glb"

CHARIOT_SEATS = [
    {"id": "seat_0", "name": "seat_0", "bone": "chassis", "offset": [0.0, -0.1, 0.55], "rotation_deg": [0, 0, 0], "pose": "standing_chariot"},
    {"id": "seat_1", "name": "seat_1", "bone": "chassis", "offset": [0.0, 0.38, 0.55], "rotation_deg": [0, 0, 0], "pose": "standing_chariot"},
]
CHARIOT_WHEELS = [{"bone": "wheel_L", "side": "L"}, {"bone": "wheel_R", "side": "R"}]

MUTATE_COMPOSED_SCRIPT = r'''
import bpy, sys, math
from pathlib import Path
from mathutils import Quaternion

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

def load():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 12
    bpy.ops.import_scene.gltf(filepath=str(source))
    return next(o for o in bpy.context.scene.objects if o.type == "ARMATURE" and len(o.data.bones) > 5)

def load_mount():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 12
    bpy.ops.import_scene.gltf(filepath=str(source))
    return next(
        o for o in bpy.context.scene.objects
        if o.type == "ARMATURE" and o.data.bones.get("wheel_L") is not None and o.data.bones.get("wheel_R") is not None
    )

def export(path):
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", export_skins=True, export_animations=True,
        export_animation_mode="ACTIONS", export_nla_strips=True, export_normals=True,
        export_materials="EXPORT", export_extras=True,
    )

def set_action(arm, action):
    ad = arm.animation_data
    ad.action = action
    if hasattr(ad, "action_slot") and len(getattr(action, "slots", []) or []):
        ad.action_slot = action.slots[0]

def zero_bone_rotation(action, bone):
    curves = {
        int(fc.array_index): fc
        for fc in iter_fcurves(action)
        if str(fc.data_path) == 'pose.bones["%s"].rotation_quaternion' % bone
    }
    if len(curves) != 4:
        raise RuntimeError("missing quaternion curves for " + bone)
    for index in range(4):
        curve = curves[index]
        for point in curve.keyframe_points:
            point.co.y = 1.0 if index == 0 else 0.0
        curve.update()

# 1) pose mutation: rotate shin.L by an extra 1.0 degree while keeping angle-from-rest >= 2 deg
arm = load()
pose_action = bpy.data.actions.get("rider_seat_0_elbow_test")
if pose_action is None:
    raise RuntimeError("missing rider_seat_0_elbow_test: " + str([a.name for a in bpy.data.actions]))
curves = {
    int(fc.array_index): fc
    for fc in iter_fcurves(pose_action)
    if str(fc.data_path) == 'pose.bones["shin.L"].rotation_quaternion'
}
if len(curves) != 4:
    raise RuntimeError("missing shin.L quaternion curves")
extra = Quaternion((math.cos(math.radians(0.5)), math.sin(math.radians(0.5)), 0.0, 0.0))
frames = sorted({round(float(kp.co.x), 6) for fc in curves.values() for kp in fc.keyframe_points})
for frame in frames:
    quat = Quaternion([float(curves[i].evaluate(frame)) for i in range(4)]).normalized()
    updated = (extra @ quat).normalized()
    if updated.w < 0.0:
        updated = Quaternion((-updated.w, -updated.x, -updated.y, -updated.z))
    for index in range(4):
        curve = curves[index]
        point = next(k for k in curve.keyframe_points if abs(float(k.co.x) - frame) < 1e-5)
        point.co.y = updated[index]
for curve in curves.values():
    curve.update()
export(out_dir / "pose_bad.glb")

# 2) second rolling action with wheel_R static (still rotates wheel_L -> observed rolling)
arm = load_mount()
roll = bpy.data.actions.get("chariot_roll")
if roll is None:
    raise RuntimeError("missing chariot_roll")
bad = roll.copy()
bad.name = "chariot_roll_bad"
bad.use_fake_user = True
zero_bone_rotation(bad, "wheel_R")
set_action(arm, bad)
export(out_dir / "wheel_bad_rotating.glb")

# 3) second rolling action with both wheels static (looks like idle unless expected list is honored)
arm = load_mount()
roll = bpy.data.actions.get("chariot_roll")
bad_idle = roll.copy()
bad_idle.name = "chariot_roll_bad"
bad_idle.use_fake_user = True
zero_bone_rotation(bad_idle, "wheel_L")
zero_bone_rotation(bad_idle, "wheel_R")
set_action(arm, bad_idle)
export(out_dir / "wheel_bad_expected.glb")

print("WAS_R5_GODOT_MUTATIONS_OK")
'''

BLENDER_POSE_GATE_SCRIPT = r'''
import bpy, sys, math, json
from mathutils import Quaternion

script_dir = sys.argv[sys.argv.index("--") + 1]
rider_glb = sys.argv[sys.argv.index("--") + 2]
sys.path.insert(0, script_dir)
import compose_mount as cm

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 12
bpy.ops.import_scene.gltf(filepath=rider_glb)
arm = next(obj for obj in scene.objects if obj.type == "ARMATURE")
imported = bpy.data.actions.get("elbow_test")
if imported is None:
    raise RuntimeError("elbow_test missing")
copied = imported.copy()
copied.name = "pose_gate_probe"
copied.use_fake_user = True
slot_id = cm.slot_identifier_for_action(arm, imported)
pose_apply = cm.apply_pose_to_action(copied, "standing_chariot")
legal = cm.evaluate_rider_pose_transform(
    scene, arm, copied, slot_id, "standing_chariot", pose_apply=pose_apply
)
if legal.get("composition_verified") is not True or float(legal.get("max_composition_error_deg") or 0.0) > 0.5:
    raise RuntimeError("legal pose composition was not verified: " + json.dumps(legal, ensure_ascii=False)[:400])

curves = {
    int(fc.array_index): fc
    for fc in cm.iter_action_fcurves(copied)
    if str(fc.data_path) == 'pose.bones["shin.L"].rotation_quaternion'
}
extra = Quaternion((math.cos(math.radians(0.5)), math.sin(math.radians(0.5)), 0.0, 0.0))
frames = sorted({round(float(kp.co.x), 6) for fc in curves.values() for kp in fc.keyframe_points})
for frame in frames:
    quat = Quaternion([float(curves[i].evaluate(frame)) for i in range(4)]).normalized()
    updated = (extra @ quat).normalized()
    if updated.w < 0.0:
        updated = Quaternion((-updated.w, -updated.x, -updated.y, -updated.z))
    for index in range(4):
        curve = curves[index]
        point = next(k for k in curve.keyframe_points if abs(float(k.co.x) - frame) < 1e-5)
        point.co.y = updated[index]
for curve in curves.values():
    curve.update()

cm.activate_action(arm, copied, slot_id)
angles = []
for frame in cm.sample_times(*cm.action_frame_range(copied)):
    cm.set_scene_frame(scene, frame)
    angles.append(cm.pose_angle_deg(arm.pose.bones["shin.L"].matrix_basis.to_quaternion().normalized()))
cm.deactivate_action(arm)
if min(angles) < 2.0:
    raise RuntimeError("perturbed pose dropped below the legacy 2 degree gate: " + str(min(angles)))

try:
    cm.evaluate_rider_pose_transform(
        scene, arm, copied, slot_id, "standing_chariot", pose_apply=pose_apply
    )
except RuntimeError as exc:
    message = str(exc)
    if "不一致" not in message and "max_error" not in message:
        raise RuntimeError("pose gate rejected for an unexpected reason: " + message) from exc
    print("WAS_R5_BLENDER_POSE_GATE " + json.dumps({
        "legal_error_deg": float(legal.get("max_composition_error_deg") or 0.0),
        "perturbed_min_angle_from_rest_deg": float(min(angles)),
        "error": message[:200],
    }, ensure_ascii=False))
else:
    raise RuntimeError("pose gate accepted a 1.0 degree quaternion mismatch")
'''


class Round5MountTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r5_mounts_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO, workspace_root=self.workspace, api_token=TOKEN,
            blender_path=BLENDER, godot_path=GODOT,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def client(self) -> TestClient:
        return TestClient(create_app(self.settings))

    def bootstrap(self, client: TestClient) -> tuple[dict[str, dict], dict]:
        resp = client.post("/api/mounts/bootstrap-fixtures", headers=AUTH)
        self.assertEqual(resp.status_code, 200, resp.text)
        catalog = resp.json()
        by_type = {item["mount_type"]: item for item in catalog["mounts"]}
        return by_type, catalog["riders"][0]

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

    def compose_config(self, mount_glb: Path, out_dir: Path, seats: tuple[str, ...]) -> tuple[Path, Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        config = {
            "mount_glb": str(mount_glb),
            "output_glb": str(out_dir / "composed.glb"),
            "source_blend": str(out_dir / "composed.blend"),
            "report_json": str(out_dir / "compose_report.json"),
            "mount_version": "v0001",
            "mount_type": "chariot",
            "asset_kind": "chariot",
            "seats": [seat for seat in CHARIOT_SEATS if seat["id"] in seats],
            "wheels": CHARIOT_WHEELS,
            "limitations": [],
            "riders": [
                {
                    "seat_id": seat_id, "rider_glb": str(MANNEQUIN), "pose": "standing_chariot",
                    "action": "elbow_test", "available_actions": ["elbow_test"], "version": "v0001",
                }
                for seat_id in seats
            ],
        }
        config_path = out_dir / "compose_config.json"
        config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        return config_path, out_dir / "compose_report.json"

    def test_profile_snapshot_is_frozen_and_profile_change_is_rejected(self) -> None:
        with self.client() as client:
            catalog, rider = self.bootstrap(client)
            mounted = catalog["chariot"]
            combo = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "快照冻结", "mount_asset_id": mounted["asset_id"],
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                ],
            }).json()
        _, job = mounts.create_compose_job(self.settings, combo["id"])
        self.assertEqual(job["type"], "mount_compose")
        params = job["params"]
        self.assertEqual(params["combination_id"], combo["id"])
        self.assertEqual(params["mount_version"], combo["mount_version"])
        snapshot = params["profile_snapshot"]
        self.assertEqual(params["profile_sha256"], mounts._stable_sha256(snapshot))
        self.assertEqual(snapshot["asset_id"], mounted["asset_id"])
        self.assertEqual(snapshot["mount_type"], "chariot")
        self.assertTrue(snapshot["wheeled_mount"])
        self.assertEqual([spec["bone"] for spec in snapshot["wheel_specs"]], ["wheel_L", "wheel_R"])
        self.assertNotIn("updated_at", snapshot)
        self.assertNotIn("created_at", snapshot)
        self.assertNotIn("profile_snapshot", params.get("profile_snapshot", {}))

        job_dir = self.root / "profile_job"
        job_dir.mkdir(parents=True, exist_ok=True)

        class _Sentinel(Exception):
            pass

        class _Steps:
            def __init__(self) -> None:
                self.completed: list[str] = []
                self.data: dict = {}
                self.calls: list[str] = []

            def run(self, name: str, **_kwargs):
                self.calls.append(name)
                raise _Sentinel(name)

        tampered = copy.deepcopy(job)
        tampered["params"]["profile_snapshot"]["seats"][0]["offset"][0] += 1.0
        steps = _Steps()
        with self.assertRaisesRegex(RuntimeError, "快照哈希不一致"):
            mounts.execute_compose_job(self.settings, tampered, job_dir, steps, lambda *_a, **_k: None)
        self.assertEqual(steps.calls, [])

        # Bookkeeping timestamp changes are not profile drift.
        with db.get_conn(self.settings) as conn:
            conn.execute(
                "UPDATE mount_profiles SET updated_at='2099-01-01T00:00:00Z' WHERE asset_id=?",
                (mounted["asset_id"],),
            )
            conn.commit()
        steps = _Steps()
        with self.assertRaises(_Sentinel):
            mounts.execute_compose_job(self.settings, job, job_dir, steps, lambda *_a, **_k: None)
        self.assertEqual(steps.calls, ["compose_blender"])

        mounts._upsert_profile(
            self.settings,
            asset_id=mounted["asset_id"],
            mount_type="chariot",
            rig_template_id="vehicle_chassis_4",
            root_bone="root",
            seats=mounted["seats"],
            wheels=[
                {"bone": "wheel_L", "side": "L", "radius": 1.5},
                {"bone": "wheel_R", "side": "R", "radius": 1.0},
            ],
            fixture=True,
            limitations=[],
        )
        steps = _Steps()
        with self.assertRaisesRegex(RuntimeError, "配置在任务创建后发生变化"):
            mounts.execute_compose_job(self.settings, job, job_dir, steps, lambda *_a, **_k: None)
        self.assertEqual(steps.calls, [])

    def test_wheel_side_is_required_and_must_cover_both_sides(self) -> None:
        with self.client() as client:
            catalog, _ = self.bootstrap(client)
        mounted = catalog["chariot"]
        common = {
            "asset_id": mounted["asset_id"], "rig_template_id": "vehicle_chassis_4", "root_bone": "root",
            "seats": mounted["seats"], "fixture": True, "limitations": [],
        }
        for mount_type in ("chariot", "vehicle"):
            with self.subTest(mount_type=mount_type, case="empty"):
                with self.assertRaises(mounts.MountError) as ctx:
                    mounts._upsert_profile(self.settings, mount_type=mount_type, wheels=[], **common)
                self.assertEqual(ctx.exception.code, "wheel_config_required")
            for label, wheels in (
                ("missing_side", [{"bone": "wheel_L", "side": ""}, {"bone": "wheel_R", "side": "R"}]),
                ("bad_side", [{"bone": "wheel_L", "side": "X"}, {"bone": "wheel_R", "side": "R"}]),
                ("left_only", [{"bone": "wheel_L", "side": "L"}, {"bone": "wheel_R", "side": "L"}]),
                ("not_list", "wheel_L"),
            ):
                with self.subTest(mount_type=mount_type, case=label):
                    with self.assertRaises(mounts.MountError) as ctx:
                        mounts._upsert_profile(self.settings, mount_type=mount_type, wheels=wheels, **common)
                    self.assertEqual(ctx.exception.code, "invalid_wheel_config")
        with self.subTest(case="non_wheeled_mount_with_wheels_missing_side"):
            with self.assertRaises(mounts.MountError) as ctx:
                mounts._upsert_profile(
                    self.settings, mount_type="horse", wheels=[{"bone": "wheel_L"}], **common,
                )
            self.assertEqual(ctx.exception.code, "invalid_wheel_config")
        mounts._upsert_profile(self.settings, mount_type="chariot", wheels=CHARIOT_WHEELS, **common)

        # Legacy rows written before the side requirement must not pass combination validation.
        with db.get_conn(self.settings) as conn:
            conn.execute(
                "UPDATE mount_profiles SET wheels_json=? WHERE asset_id=?",
                (json.dumps([{"bone": "wheel_L"}, {"bone": "wheel_R"}]), mounted["asset_id"]),
            )
            conn.commit()
        with self.assertRaises(mounts.MountError) as ctx:
            mounts.validate_combination(
                self.settings, mount_asset_id=mounted["asset_id"], riders=[], options={},
                mount_version=mounted["latest_version"],
            )
        self.assertEqual(ctx.exception.code, "invalid_wheel_config")
        with self.assertRaises(RuntimeError):
            mounts._validate_wheel_verification(
                {"wheel_verification": {}, "wheel_rotation_deg": {}},
                [{"bone": "wheel_L", "side": ""}, {"bone": "wheel_R", "side": ""}],
                source="unit",
            )

    def test_fail_compose_job_atomic_rolls_back_and_handles_cancel(self) -> None:
        with self.client() as client:
            catalog, rider = self.bootstrap(client)
            horse = catalog["horse"]
            combo_resp = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "失败收口", "mount_asset_id": horse["asset_id"],
                "riders": [{"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test"}],
            })
            self.assertEqual(combo_resp.status_code, 200, combo_resp.text)
            combo_id = combo_resp.json()["id"]
        _, job = mounts.create_compose_job(self.settings, combo_id)
        job_id = job["id"]
        with db.get_conn(self.settings) as conn:
            conn.execute(
                "CREATE TRIGGER fail_combo_finalize BEFORE UPDATE OF state ON mount_combinations "
                f"WHEN OLD.id='{combo_id}' AND NEW.state='failed' "
                "BEGIN SELECT RAISE(ABORT, 'injected combo finalize failure'); END"
            )
            conn.commit()
        with self.assertRaises(sqlite3.DatabaseError):
            mounts.fail_compose_job_atomic(self.settings, job_id=job_id, error="boom")
        with db.get_conn(self.settings) as conn:
            conn.execute("DROP TRIGGER fail_combo_finalize")
            conn.commit()
            job_row = conn.execute("SELECT state FROM jobs WHERE id=?", (job_id,)).fetchone()
            combo_row = conn.execute("SELECT state FROM mount_combinations WHERE id=?", (combo_id,)).fetchone()
        self.assertEqual(job_row["state"], "queued")
        self.assertEqual(combo_row["state"], "queued")

        mounts.fail_compose_job_atomic(self.settings, job_id=job_id, error="boom")
        job_row = db.get_job(self.settings, job_id)
        combo_row = mounts._combination_row(self.settings, combo_id)
        self.assertEqual(job_row["state"], "failed")
        self.assertEqual(job_row["error_code"], "compose_failed")
        self.assertEqual(job_row["error_message"], "boom")
        self.assertEqual(combo_row["state"], "failed")
        self.assertEqual(combo_row["error_message"], "boom")

        with self.client() as client:
            combo2 = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "取消收口", "mount_asset_id": horse["asset_id"],
                "riders": [{"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test"}],
            }).json()
        _, job2 = mounts.create_compose_job(self.settings, combo2["id"])
        mounts.fail_compose_job_atomic(
            self.settings, job_id=job2["id"], error="用户取消", state="cancelled", error_code="cancelled",
        )
        job2_row = db.get_job(self.settings, job2["id"])
        combo2_row = mounts._combination_row(self.settings, combo2["id"])
        self.assertEqual(job2_row["state"], "cancelled")
        self.assertEqual(job2_row["error_code"], "cancelled")
        self.assertEqual(combo2_row["state"], "failed")
        self.assertEqual(combo2_row["error_message"], "用户取消")

    def test_recover_compose_state_reconciles_and_removes_orphan_releases(self) -> None:
        with self.client() as client:
            catalog, rider = self.bootstrap(client)
        horse = catalog["horse"]
        riders = [{"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test"}]

        def new_combo(name: str) -> str:
            return mounts.create_combination(
                self.settings, name=name, mount_asset_id=horse["asset_id"], riders=riders, options={},
            )["id"]

        published = new_combo("published")
        interrupted = new_combo("interrupted")
        queued = new_combo("queued")
        recovered = new_combo("recovered")

        keep_release = self.workspace / "combinations" / published / "releases" / "rel_keep"
        old_release = self.workspace / "combinations" / published / "releases" / "rel_old"
        published_staging = self.workspace / "combinations" / published / ".publish-old.tmp"
        keep_glb = keep_release / "composed.glb"
        for path in (keep_release, old_release, published_staging):
            path.mkdir(parents=True, exist_ok=True)
        keep_glb.write_bytes(b"glTF-keep")
        (old_release / "composed.glb").write_bytes(b"glTF-old")
        with db.get_conn(self.settings) as conn:
            conn.execute(
                "UPDATE mount_combinations SET state='passed', preview_glb_path=?, report_path=? WHERE id=?",
                (str(keep_glb), str(keep_release / "compose_report.json"), published),
            )
            conn.commit()

        # Historical backup referenced by a passed job result must survive recovery.
        backup_release = self.workspace / "combinations" / published / "releases" / "rel_backup"
        backup_release.mkdir(parents=True, exist_ok=True)
        backup_glb = backup_release / "composed.glb"
        backup_glb.write_bytes(b"glTF-backup")
        with db.get_conn(self.settings) as conn:
            conn.execute(
                "INSERT INTO jobs(id, asset_id, type, state, params_json, checkpoint_json, result_json, created_at) "
                "VALUES(?, NULL, 'mount_compose', 'passed', '{}', '{}', ?, ?)",
                (
                    "job_backup_keep",
                    json.dumps({"release_dir": str(backup_release), "glb_path": str(backup_glb)}),
                    mounts._now(),
                ),
            )
            conn.commit()

        _, interrupted_job = mounts.create_compose_job(self.settings, interrupted)
        with db.get_conn(self.settings) as conn:
            conn.execute(
                "UPDATE jobs SET state='interrupted', error_message='后端重启时任务中断' WHERE id=?",
                (interrupted_job["id"],),
            )
            conn.commit()
        interrupted_release = self.workspace / "combinations" / interrupted / "releases" / "rel_orphan"
        interrupted_release.mkdir(parents=True, exist_ok=True)
        (interrupted_release / "composed.glb").write_bytes(b"glTF-orphan")

        _, queued_job = mounts.create_compose_job(self.settings, queued)
        queued_staging = self.workspace / "combinations" / queued / ".publish-active.tmp"
        queued_staging.mkdir(parents=True, exist_ok=True)

        _, recovered_job = mounts.create_compose_job(self.settings, recovered)
        recovered_release = self.workspace / "combinations" / recovered / "releases" / "rel_recovered"
        recovered_release.mkdir(parents=True, exist_ok=True)
        recovered_glb = recovered_release / "composed.glb"
        recovered_glb.write_bytes(b"glTF-recovered")
        with db.get_conn(self.settings) as conn:
            conn.execute("UPDATE jobs SET state='passed' WHERE id=?", (recovered_job["id"],))
            conn.execute(
                "UPDATE mount_combinations SET preview_glb_path=? WHERE id=?",
                (str(recovered_glb), recovered),
            )
            conn.commit()

        result = mounts.recover_compose_state(self.settings)
        self.assertGreaterEqual(result["reconciled_combinations"], 2)
        self.assertEqual(result["removed_orphan_releases"], 2)
        self.assertEqual(result["removed_staging_dirs"], 1)

        published_row = mounts._combination_row(self.settings, published)
        self.assertEqual(published_row["state"], "passed")
        self.assertEqual(published_row["preview_glb_path"], str(keep_glb))
        self.assertTrue(keep_release.is_dir())
        self.assertTrue(keep_glb.is_file())
        self.assertTrue(backup_release.is_dir())
        self.assertTrue(backup_glb.is_file())
        self.assertFalse(old_release.exists())
        self.assertFalse(published_staging.exists())

        interrupted_row = mounts._combination_row(self.settings, interrupted)
        self.assertEqual(interrupted_row["state"], "failed")
        self.assertIn("中断", interrupted_row["error_message"] or "")
        self.assertFalse(interrupted_release.exists())

        queued_row = mounts._combination_row(self.settings, queued)
        self.assertEqual(queued_row["state"], "queued")
        self.assertEqual(db.get_job(self.settings, queued_job["id"])["state"], "queued")
        self.assertTrue(queued_staging.is_dir())

        recovered_row = mounts._combination_row(self.settings, recovered)
        self.assertEqual(recovered_row["state"], "passed")
        self.assertEqual(recovered_row["preview_glb_path"], str(recovered_glb))
        self.assertTrue(recovered_glb.is_file())

    def test_wheel_evidence_rejects_tampered_ratios_sides_and_action_keys(self) -> None:
        specs = [
            {"bone": "wheel_L", "side": "L", "radius": 1.0},
            {"bone": "wheel_R", "side": "R", "radius": 1.0},
        ]
        wheel = {
            "bone": "wheel_L", "side": "L", "action": "wheel_roll", "clip": "wheel_roll",
            "total_turn_deg": 360.0, "signed_turn_deg": 360.0, "direction": 1,
            "axis": [1.0, 0.0, 0.0], "canonical_axis": [1.0, 0.0, 0.0],
            "axis_max_deviation_deg": 0.0, "axis_consistent": True,
            "direction_consistent": True, "roll_ratio": 1.0, "expected_roll_ratio": 1.0,
            "sample_count": 25, "step_count": 24,
        }
        right = copy.deepcopy(wheel)
        right.update({"bone": "wheel_R", "side": "R"})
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
            "wheels": {"wheel_L": wheel, "wheel_R": right},
            "errors": [],
        }
        base = {
            "wheel_verification": copy.deepcopy(verification),
            "wheel_rotation_deg": {"wheel_L": copy.deepcopy(wheel), "wheel_R": copy.deepcopy(right)},
            "rolling_wheel_action_checks": {"wheel_roll": copy.deepcopy(verification)},
        }
        mounts._validate_wheel_verification(base, specs, source="unit")

        cases: list[tuple[dict, str]] = []

        broken = copy.deepcopy(base)
        broken["rolling_wheel_action_checks"] = {"other_roll": copy.deepcopy(verification)}
        cases.append((broken, "证据动作名不一致"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["roll_ratios"] = {}
        broken["rolling_wheel_action_checks"]["wheel_roll"]["roll_ratios"] = {}
        cases.append((broken, "滚动比证据键"))

        broken = copy.deepcopy(base)
        for target in (broken["wheel_verification"], broken["rolling_wheel_action_checks"]["wheel_roll"]):
            target["roll_ratios"]["wheel_R|wheel_L"] = 1.02
            target["expected_roll_ratios"]["wheel_R|wheel_L"] = 1.02
        cases.append((broken, "期望值与配置不一致"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["wheels"]["wheel_R"]["side"] = "L"
        broken["rolling_wheel_action_checks"]["wheel_roll"]["wheels"]["wheel_R"]["side"] = "L"
        cases.append((broken, "side 与配置不一致"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["wheels"]["wheel_R"]["signed_turn_deg"] = -360.0
        broken["wheel_verification"]["wheels"]["wheel_R"]["direction"] = 1
        cases.append((broken, "方向数值与方向标记不一致"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["left_right"]["roll_ratio"] = 0.5
        cases.append((broken, "左右轮滚动比超限"))

        broken = copy.deepcopy(base)
        broken["wheel_verification"]["sync_tolerance_deg"] = 99.0
        broken["wheel_verification"]["left_right"]["sync_tolerance_deg"] = 99.0
        broken["rolling_wheel_action_checks"]["wheel_roll"]["sync_tolerance_deg"] = 99.0
        broken["rolling_wheel_action_checks"]["wheel_roll"]["left_right"]["sync_tolerance_deg"] = 99.0
        cases.append((broken, "同步容差超出上限"))

        for broken_case, expected in cases:
            with self.subTest(expected=expected):
                with self.assertRaisesRegex(RuntimeError, expected):
                    mounts._validate_wheel_verification(broken_case, specs, source="unit")

    def test_real_blender_compose_rejects_bad_second_rolling_action(self) -> None:
        build_script = r'''
import bpy, sys
from pathlib import Path
args = sys.argv[sys.argv.index("--") + 1:]
source, output = Path(args[0]), Path(args[1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = 12
bpy.ops.import_scene.gltf(filepath=str(source))
arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
roll = bpy.data.actions.get("chariot_roll")
if roll is None:
    raise RuntimeError("missing chariot_roll")
bad = roll.copy()
bad.name = "chariot_roll_bad"
bad.use_fake_user = True

def iter_fcurves(action):
    layers = getattr(action, "layers", None)
    if layers:
        for layer in layers:
            for strip in getattr(layer, "strips", []) or []:
                for bag in getattr(strip, "channelbags", []) or []:
                    yield from (getattr(bag, "fcurves", []) or [])
        return
    yield from (getattr(action, "fcurves", []) or [])

curves = {
    int(fc.array_index): fc
    for fc in iter_fcurves(bad)
    if str(fc.data_path) == 'pose.bones["wheel_R"].rotation_quaternion'
}
for index in range(4):
    curve = curves[index]
    for point in curve.keyframe_points:
        point.co.y = 1.0 if index == 0 else 0.0
    curve.update()
ad = arm.animation_data
ad.action = bad
if hasattr(ad, "action_slot") and len(bad.slots):
    ad.action_slot = bad.slots[0]
bpy.ops.export_scene.gltf(
    filepath=str(output), export_format="GLB", export_skins=True, export_animations=True,
    export_animation_mode="ACTIONS", export_nla_strips=True, export_normals=True,
    export_materials="EXPORT", export_extras=True,
)
'''
        bad_mount = self.root / "chariot_dual_bad.glb"
        self.run_blender_helper("build_bad_mount", build_script, str(CHARIOT_FIXTURE), str(bad_mount))

        good_cfg, good_report_path = self.compose_config(CHARIOT_FIXTURE, self.root / "compose_good", ("seat_0",))
        good_dir = self.root / "compose_good"
        mounts._run_blender(self.settings, "compose_mount.py", good_cfg, good_report_path, good_dir, "r5_good")
        good_report = json.loads(good_report_path.read_text(encoding="utf-8"))
        self.assertTrue(good_report["ok"])
        self.assertEqual(set(good_report["rolling_wheel_action_checks"]), {"chariot_roll"})
        self.assertIn("chariot_idle", good_report["mount_actions"])
        self.assertNotIn("chariot_idle", good_report["rolling_wheel_action_checks"])
        for wheel in ("wheel_L", "wheel_R"):
            self.assertGreater(good_report["wheel_verification"]["wheels"][wheel]["total_turn_deg"], 300.0)

        bad_cfg, bad_report_path = self.compose_config(bad_mount, self.root / "compose_bad", ("seat_0",))
        bad_dir = self.root / "compose_bad"
        with self.assertRaises(RuntimeError) as ctx:
            mounts._run_blender(self.settings, "compose_mount.py", bad_cfg, bad_report_path, bad_dir, "r5_bad")
        self.assertIn("chariot_roll_bad", str(ctx.exception))
        self.assertIn("轮轴", str(ctx.exception))
        bad_report = json.loads(bad_report_path.read_text(encoding="utf-8"))
        self.assertFalse(bad_report["ok"])
        self.assertIn("chariot_roll_bad", bad_report.get("error") or "")
        self.assertFalse((bad_dir / "composed.glb").exists())

    def test_real_blender_pose_gate_rejects_small_extra_rotation(self) -> None:
        script_dir = APP_ROOT / "backend" / "warfire_asset_studio" / "blender_scripts"
        output = self.run_blender_helper(
            "blender_pose_gate", BLENDER_POSE_GATE_SCRIPT, str(script_dir), str(MANNEQUIN),
        )
        self.assertIn("WAS_R5_BLENDER_POSE_GATE", output)
        line = next(item for item in output.splitlines() if item.startswith("WAS_R5_BLENDER_POSE_GATE "))
        payload = json.loads(line.split(" ", 1)[1])
        self.assertLessEqual(payload["legal_error_deg"], 0.5)
        self.assertGreaterEqual(payload["perturbed_min_angle_from_rest_deg"], 2.0)
        self.assertIn("不一致", payload["error"])

    def test_real_godot_rejects_pose_error_and_bad_second_rolling_action(self) -> None:
        compose_dir = self.root / "compose_legal"
        cfg_path, report_path = self.compose_config(CHARIOT_FIXTURE, compose_dir, ("seat_0", "seat_1"))
        mounts._run_blender(self.settings, "compose_mount.py", cfg_path, report_path, compose_dir, "r5_godot")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertTrue(report["ok"])
        legal_glb = compose_dir / "composed.glb"
        self.assertEqual(set(report["rolling_wheel_action_checks"]), {"chariot_roll"})

        riders = report["riders"]
        rider_clips = [
            {
                "seat_id": rider["seat_id"],
                "clip": item["exported_action"],
                "source_action": item.get("source_action"),
                "pose": rider.get("pose"),
                "pose_expected_samples_deg": item.get("pose_expected_samples_deg") or {},
                "selected": item["exported_action"] == rider.get("action"),
            }
            for rider in riders
            for item in (rider.get("mapped_actions") or [])
            if item.get("exported_action")
        ]
        preserved = [
            str(item["exported_action"])
            for rider in riders
            for item in (rider.get("mapped_actions") or [])
            if item.get("exported_action")
        ]
        specs = [
            {"bone": "wheel_L", "side": "L", "radius": 1.0},
            {"bone": "wheel_R", "side": "R", "radius": 1.0},
        ]
        expected_rolling = sorted(report["rolling_wheel_action_checks"])
        base_kwargs = dict(
            expected_riders=len(riders),
            expected_seats=[rider["seat_id"] for rider in riders],
            expected_rider_actions=[rider["action"] for rider in riders],
            expected_wheels=["wheel_L", "wheel_R"],
            expected_wheel_specs=specs,
            expected_rider_clips=rider_clips,
            expected_mount_actions=list(report["mount_actions"]),
            expected_preserved_clips=preserved,
            expected_rolling_actions=expected_rolling,
        )

        legal = godot_mount_verify.verify_mount_glb(
            self.settings, glb_path=legal_glb, out_dir=self.root / "godot_legal", **base_kwargs,
        )
        self.assertTrue(legal["ok"], legal.get("errors"))
        legal_checks = legal["godot_result"]["rider_action_checks_by_clip"]
        for check in legal_checks.values():
            self.assertTrue(check["pose_samples_checked"])
            self.assertTrue(check["pose_samples_ok"])
            self.assertLessEqual(check["pose_sample_max_error_deg"], 0.5)
        self.assertEqual(set(legal["godot_result"]["rolling_wheel_action_checks"]), {"chariot_roll"})

        mutation_dir = self.root / "mutations"
        output = self.run_blender_helper(
            "mutate_composed", MUTATE_COMPOSED_SCRIPT, str(legal_glb), str(mutation_dir),
        )
        self.assertIn("WAS_R5_GODOT_MUTATIONS_OK", output)

        bad_pose = godot_mount_verify.verify_mount_glb(
            self.settings, glb_path=mutation_dir / "pose_bad.glb", out_dir=self.root / "godot_pose_bad", **base_kwargs,
        )
        self.assertFalse(bad_pose["ok"])
        pose_checks = bad_pose["godot_result"]["rider_action_checks_by_clip"]
        bad_check = pose_checks["rider_seat_0_elbow_test"]
        self.assertTrue(bad_check["pose_samples_checked"])
        self.assertFalse(bad_check["pose_samples_ok"])
        self.assertGreater(bad_check["pose_sample_max_error_deg"], 0.5)
        self.assertGreaterEqual(bad_check["pose_min_delta_deg"], 2.0)
        self.assertFalse(bad_check["pose_transform_applied"])
        self.assertTrue(
            any("pose" in str(item).lower() or "姿态" in str(item) for item in bad_pose.get("errors") or []),
            bad_pose.get("errors"),
        )
        self.assertTrue(legal_checks["rider_seat_1_elbow_test"]["pose_samples_ok"])

        bad_rotating_kwargs = dict(base_kwargs)
        bad_rotating_kwargs["expected_mount_actions"] = list(report["mount_actions"]) + ["chariot_roll_bad"]
        bad_rotating_kwargs["expected_rolling_actions"] = ["chariot_roll"]
        bad_rotating = godot_mount_verify.verify_mount_glb(
            self.settings, glb_path=mutation_dir / "wheel_bad_rotating.glb",
            out_dir=self.root / "godot_wheel_rotating", **bad_rotating_kwargs,
        )
        self.assertFalse(bad_rotating["ok"])
        self.assertIn("wheel rolling action checks failed in Godot", " ".join(bad_rotating.get("errors") or []))
        self.assertIn("chariot_roll_bad", " ".join(bad_rotating.get("errors") or []))
        self.assertTrue(bad_rotating["godot_result"]["wheel_verification"]["ok"])

        bad_expected_kwargs = dict(base_kwargs)
        bad_expected_kwargs["expected_mount_actions"] = list(report["mount_actions"]) + ["chariot_roll_bad"]
        bad_expected_kwargs["expected_rolling_actions"] = ["chariot_roll", "chariot_roll_bad"]
        bad_expected = godot_mount_verify.verify_mount_glb(
            self.settings, glb_path=mutation_dir / "wheel_bad_expected.glb",
            out_dir=self.root / "godot_wheel_expected", **bad_expected_kwargs,
        )
        self.assertFalse(bad_expected["ok"])
        self.assertIn("chariot_roll_bad", " ".join(bad_expected.get("errors") or []))
        self.assertTrue(bad_expected["godot_result"]["wheel_verification"]["ok"])


if __name__ == "__main__":
    unittest.main()
