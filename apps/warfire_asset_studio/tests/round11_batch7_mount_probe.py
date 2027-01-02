#!/usr/bin/env python3
"""Real Mac (Blender 5.3.1 / Godot 4.8) probe for R11 batch 7 mounts.

Uses isolated workspace copies of the project-owned development fixtures and
never writes to the source fixtures or user GLBs.  The temporary turn/root
fixture is derived in the job temp directory so the checked-in fixture stays
unchanged and remains a development-only behavioural fixture.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from warfire_asset_studio import db, mounts
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb, sha256_file
from warfire_asset_studio.subprocess_env import clean_subprocess_env

REPO = Path(__file__).resolve().parents[3]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
MANNEQUIN = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"
FIXTURE_DIR = APP_DIR / "resources" / "mount_fixtures"
CHARIOT_FIXTURE = FIXTURE_DIR / "chariot.glb"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch7-mount-probe"
AUTH = {"Authorization": f"Bearer {TOKEN}"}

READ_ONLY_FILES = {
    "horse_fixture": FIXTURE_DIR / "horse.glb",
    "elephant_fixture": FIXTURE_DIR / "elephant.glb",
    "chariot_fixture": FIXTURE_DIR / "chariot.glb",
    "mannequin_rig": MANNEQUIN,
    "mannequin_static": REPO / "WarfireAssetStudio" / "examples" / "mannequin_static.glb",
    "meshy_52": REPO / "WarfireAssetStudio" / "测试GLB模型" / "古埃及" / "士兵" / "Meshy_AI_textured_mesh_20261228_animate.glb",
    "user_textured_mesh": Path("/Users/wangchangdian/Downloads/埃及模型/战士/textured_mesh.glb"),
    "user_white_mesh": Path("/Users/wangchangdian/Downloads/埃及模型/战士/white_mesh.glb"),
    "test_asset_ledger": APP_DIR / "resources" / "test_asset_ledger.json",
}


def version_line(command: list[str]) -> str:
    try:
        proc = subprocess.run(command, text=True, capture_output=True, timeout=20)
        return (proc.stdout or proc.stderr or "").strip().splitlines()[0]
    except Exception as exc:  # noqa: BLE001
        return f"unavailable: {exc}"


def read_only_hashes() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for name, path in READ_ONLY_FILES.items():
        result[name] = {
            "path": str(path),
            "exists": path.is_file(),
            "sha256": sha256_file(path) if path.is_file() else None,
        }
    return result


def wait_job(client: TestClient, job_id: str, timeout: float = 180.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
        if job.get("state") in {"passed", "failed", "interrupted", "cancelled"}:
            return job
        time.sleep(0.2)
    raise TimeoutError(f"mount compose job timeout: {job_id}")


def compose(client: TestClient, combo_id: str) -> dict[str, Any]:
    created = client.post(f"/api/mounts/combinations/{combo_id}/compose", headers=AUTH)
    assert created.status_code == 200, created.text
    job = wait_job(client, created.json()["job"]["id"])
    assert job["state"] == "passed", job.get("error_message")
    return job["result"]


def state_snapshot(settings: Any) -> dict[str, Any]:
    with db.get_conn(settings) as conn:
        jobs = int(conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"])
        versions = int(conn.execute("SELECT COUNT(*) AS n FROM versions").fetchone()["n"])
        combinations = int(conn.execute("SELECT COUNT(*) AS n FROM mount_combinations").fetchone()["n"])
        profiles = int(conn.execute("SELECT COUNT(*) AS n FROM mount_profiles").fetchone()["n"])
    files: dict[str, str] = {}
    for subdir in ("combinations", "cache", "published"):
        root = settings.workspace_root / subdir
        if root.is_dir():
            for path in sorted(root.rglob("*")):
                if path.is_file():
                    files[str(path.relative_to(settings.workspace_root))] = sha256_file(path)
    return {"jobs": jobs, "versions": versions, "combinations": combinations, "profiles": profiles, "files": files}


def copy_artifact_bundle(result: dict[str, Any], target_dir: Path) -> dict[str, Any]:
    target_dir.mkdir(parents=True, exist_ok=True)
    mapping = {
        "composed.glb": result.get("glb_path"),
        "release_manifest.json": result.get("release_manifest_path"),
        "compose_report.json": result.get("report_path"),
        "inspect_report.json": result.get("inspect_report_path"),
        "godot_report.json": result.get("godot_report_path"),
    }
    copied: dict[str, Any] = {}
    for filename, raw_path in mapping.items():
        if not raw_path or not Path(raw_path).is_file():
            continue
        destination = target_dir / filename
        shutil.copy2(Path(raw_path), destination)
        copied[filename] = {
            "path": str(destination),
            "sha256": sha256_file(destination),
            "bytes": destination.stat().st_size,
        }
    return copied


def summary_from_result(result: dict[str, Any], artifacts: dict[str, Any]) -> dict[str, Any]:
    riders = []
    for rider in result.get("riders") or []:
        riders.append({
            "seat_id": rider.get("seat_id"),
            "source_action": rider.get("source_action"),
            "action": rider.get("action"),
            "pose": rider.get("pose"),
            "available_actions": rider.get("available_actions"),
            "copy_verified": rider.get("copy_verified"),
            "pose_transform_applied": rider.get("pose_transform_applied"),
            "pose_transform": rider.get("pose_transform"),
            "root_motion_channels_removed": rider.get("root_motion_channels_removed"),
            "root_motion_channels": rider.get("root_motion_channels"),
            "duplicate_root_motion": rider.get("duplicate_root_motion"),
            "root_motion_evaluation": rider.get("root_motion_evaluation"),
            "mapped_actions": [
                {
                    "source_action": item.get("source_action"),
                    "exported_action": item.get("exported_action"),
                    "source_archive_action": item.get("source_archive_action"),
                    "copy_verified": item.get("copy_verified"),
                    "root_motion_channels_removed": item.get("root_motion_channels_removed"),
                }
                for item in rider.get("mapped_actions") or []
            ],
        })
    return {
        "terminal_output": result.get("terminal_output"),
        "derivation_allowed": result.get("derivation_allowed"),
        "derivation_policy": result.get("derivation_policy"),
        "rest_metadata_status": result.get("rest_metadata_status"),
        "rider_count": result.get("rider_count"),
        "seat_ids": result.get("seat_ids"),
        "mount_actions": result.get("mount_actions"),
        "root_motion_suppressed": result.get("root_motion_suppressed"),
        "duplicate_root_motion": result.get("duplicate_root_motion"),
        "root_motion_channels": result.get("root_motion_channels"),
        "root_motion_channels_removed": result.get("root_motion_channels_removed"),
        "wheel_bones": result.get("wheel_bones"),
        "wheel_rotation_deg": result.get("wheel_rotation_deg"),
        "wheel_verification": result.get("wheel_verification"),
        "seat_verification": result.get("seat_verification"),
        "godot_wheel_verification": result.get("godot_wheel_verification"),
        "godot_seat_verification": (result.get("godot") or {}).get("seat_verification"),
        "godot_seat_action_checks": (result.get("godot") or {}).get("seat_action_checks"),
        "godot_errors": (result.get("godot") or {}).get("errors"),
        "riders": riders,
        "artifacts": artifacts,
    }


def make_turn_fixture(root: Path) -> Path:
    script = root / "make_turn_fixture.py"
    script.write_text(r'''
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
root_bone = arm.pose.bones["root"]
root_bone.rotation_mode = "QUATERNION"
for frame, yaw_deg, loc in ((0, 0.0, (0.0, 0.0, 0.0)), (6, 45.0, (0.0, 0.3, 0.0)), (12, 0.0, (0.0, 0.0, 0.0))):
    bpy.context.scene.frame_set(frame)
    root_bone.rotation_quaternion = Quaternion((0, 0, 1), math.radians(yaw_deg))
    root_bone.location = loc
    root_bone.keyframe_insert(data_path="rotation_quaternion", frame=frame)
    root_bone.keyframe_insert(data_path="location", frame=frame)
bpy.context.scene.frame_set(0)
bpy.ops.export_scene.gltf(
    filepath=str(output), export_format="GLB", export_skins=True, export_animations=True,
    export_animation_mode="ACTIONS", export_nla_strips=True, export_normals=True,
    export_materials="EXPORT", export_extras=True,
)
''', encoding="utf-8")
    output = root / "chariot_turn_derived.glb"
    proc = subprocess.run(
        [BLENDER, "--background", "--factory-startup", "--python", str(script), "--", str(CHARIOT_FIXTURE), str(output)],
        text=True, capture_output=True, timeout=120,
        env=clean_subprocess_env(temp_dir=root / "blender_helper_tmp"),
    )
    assert proc.returncode == 0 and output.is_file(), proc.stderr[-1000:] + proc.stdout[-1000:]
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    out_dir = Path(args.output).resolve().parent if args.output else Path("/tmp")
    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts_root = out_dir / "artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)
    before_hashes = read_only_hashes()
    payload: dict[str, Any] = {
        "ok": False,
        "environment": {
            "macos_arm64": os.uname().machine,
            "blender": version_line([BLENDER, "--version"]),
            "godot": version_line([GODOT, "--version"]),
        },
        "read_only_before": before_hashes,
        "positive": {},
        "negative": {},
        "terminal_boundary": {},
        "swap_remove": {},
        "turn_sync": {},
        "r11_b7_01_mac_reproduction": {
            "result": "Linux environment/fixture difference; macOS 5.3.1 + Godot 4.8 did not reproduce",
            "logs": [
                "repro_b7_01_action_copy.log",
                "repro_b7_01_blender_second_rolling.log",
                "repro_b7_01_godot_second_rolling.log",
            ],
        },
    }

    with tempfile.TemporaryDirectory(prefix="was_r11_b7_real_probe_") as temp_dir_name:
        temp = Path(temp_dir_name)
        settings = load_settings(
            repo_root=REPO, workspace_root=temp / "workspace", api_token=TOKEN,
            blender_path=BLENDER, godot_path=GODOT,
        )
        db.init_db(settings)
        turn_fixture = make_turn_fixture(temp)
        with TestClient(create_app(settings)) as client:
            boot = client.post("/api/mounts/bootstrap-fixtures", headers=AUTH)
            assert boot.status_code == 200, boot.text
            catalog = boot.json()
            by_type = {item["mount_type"]: item for item in catalog["mounts"]}
            rider_a = catalog["riders"][0]
            assert set(by_type) == {"horse", "elephant", "chariot"}

            positive_defs = {
                "horse": (1, [{"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test", "pose": "cross_saddle"}]),
                "elephant": (2, [
                    {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test", "pose": "seated_elephant"},
                    {"seat_id": "seat_1", "asset_id": rider_a["asset_id"], "action": "elbow_test", "pose": "seated_elephant"},
                ]),
                "chariot": (2, [
                    {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                    {"seat_id": "seat_1", "asset_id": rider_a["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                ]),
            }
            combo_ids: dict[str, str] = {}
            positive_results: dict[str, dict[str, Any]] = {}
            for kind, (expected_count, riders) in positive_defs.items():
                combo = client.post("/api/mounts/combinations", headers=AUTH, json={
                    "name": f"R11 B7 正例 {kind}", "mount_asset_id": by_type[kind]["asset_id"], "riders": riders,
                })
                assert combo.status_code == 200, combo.text
                combo_ids[kind] = combo.json()["id"]
                result = compose(client, combo_ids[kind])
                assert result["rider_count"] == expected_count, result
                assert result["root_motion_suppressed"] is True and result["duplicate_root_motion"] is False
                assert result["root_motion_channels"] == 0
                assert {item["pose"] for item in result["riders"]} == {item["pose"] for item in riders}
                for item in result["riders"]:
                    assert item["source_action"] == "elbow_test" and item["copy_verified"] is True
                    assert all(mapped.get("source_archive_action") for mapped in item["mapped_actions"])
                if kind == "chariot":
                    assert result["godot"]["wheel_verification"]["ok"] is True
                    for wheel in ("wheel_L", "wheel_R"):
                        assert result["godot"]["wheel_verification"]["wheels"][wheel]["total_turn_deg"] > 300.0
                    assert result["godot"]["wheel_verification"]["left_right"]["ok"] is True
                artifacts = copy_artifact_bundle(result, artifacts_root / kind)
                positive_results[kind] = result
                payload["positive"][kind] = summary_from_result(result, artifacts)

            # Negative pre-job requests must not alter jobs/versions/combinations/files.
            snapshot = state_snapshot(settings)
            negatives: dict[str, Any] = {}
            neg_cases = {
                "third_rider": (
                    "/api/mounts/combinations",
                    {
                        "name": "R11 B7 第三乘员", "mount_asset_id": by_type["chariot"]["asset_id"],
                        "riders": [
                            {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test"},
                            {"seat_id": "seat_1", "asset_id": rider_a["asset_id"], "action": "elbow_test"},
                            {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test"},
                        ],
                    },
                    409, "max_two_riders",
                ),
                "wrong_action_name": (
                    "/api/mounts/combinations",
                    {
                        "name": "R11 B7 错动作名", "mount_asset_id": by_type["horse"]["asset_id"],
                        "riders": [{"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test_ProbeSkeleton"}],
                    },
                    409, "rider_action_unavailable",
                ),
                "bad_pose": (
                    "/api/mounts/combinations",
                    {
                        "name": "R11 B7 非法姿态", "mount_asset_id": by_type["horse"]["asset_id"],
                        "riders": [{"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test", "pose": "slouched"}],
                    },
                    400, "invalid_rider_pose",
                ),
                "turn_sync_disabled": (
                    "/api/mounts/combinations",
                    {
                        "name": "R11 B7 关闭转向同步", "mount_asset_id": by_type["horse"]["asset_id"],
                        "riders": [{"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test"}],
                        "options": {"turn_sync": False},
                    },
                    400, "turn_sync_required",
                ),
            }
            for name, (path, body, expected_status, expected_code) in neg_cases.items():
                response = client.post(path, headers=AUTH, json=body)
                assert response.status_code == expected_status, (name, response.text)
                detail = response.json().get("detail") or {}
                assert detail.get("code") == expected_code, (name, detail)
                negatives[name] = {
                    "http_status": response.status_code,
                    "code": detail.get("code"),
                    "message": detail.get("message"),
                    "jobs_delta": 0,
                }
            assert state_snapshot(settings) == snapshot
            payload["negative"] = negatives

            # Real composed multi-armature artifact must be terminal for every
            # ordinary derivation and for re-combination as rider or mount.
            chariot_glb = Path(positive_results["chariot"]["glb_path"])
            imported = client.post(
                "/api/assets/import",
                params={"filename": "terminal_chariot_copy.glb", "name": "R11 B7 终态战车副本", "kind": "chariot"},
                headers=AUTH, content=chariot_glb.read_bytes(),
            )
            assert imported.status_code == 200, imported.text
            terminal_id = imported.json()["asset"]["id"]
            terminal_inspect = inspect_glb(chariot_glb)
            terminal_rig = terminal_inspect.get("rig") or {}
            assert terminal_rig.get("terminal_multi_skin_assembly") is True
            assert (terminal_rig.get("rest_metadata") or {}).get("status") == "missing"
            terminal_snapshot = state_snapshot(settings)
            terminal_cases: dict[str, Any] = {}
            for job_type, params in (
                ("rig", {"template_id": "vehicle_chassis_4"}),
                ("equip", {"items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}]}),
                ("actions", {"actions": ["idle"]}),
            ):
                response = client.post(
                    "/api/jobs", headers=AUTH,
                    json={"type": job_type, "asset_id": terminal_id, "params": {"source_version": "v0001", **params}},
                )
                assert response.status_code == 409, (job_type, response.text)
                assert response.headers.get("X-WAS-Precondition-Code") == "terminal_multi_armature"
                terminal_cases[f"job_{job_type}"] = {
                    "http_status": response.status_code,
                    "code": response.headers.get("X-WAS-Precondition-Code"),
                }
            bad_profile = client.post("/api/mounts/profiles", headers=AUTH, json={
                "asset_id": terminal_id, "mount_type": "chariot", "rig_template_id": "vehicle_chassis_4",
                "root_bone": "root", "seats": by_type["chariot"]["seats"][:1], "wheels": by_type["chariot"]["wheels"],
            })
            assert bad_profile.status_code == 409 and bad_profile.json()["detail"]["code"] == "terminal_multi_armature"
            terminal_cases["profile_as_mount"] = {
                "http_status": bad_profile.status_code, "code": bad_profile.json()["detail"]["code"],
            }
            bad_rider = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "R11 B7 终态乘员", "mount_asset_id": by_type["horse"]["asset_id"],
                "riders": [{"seat_id": "seat_0", "asset_id": terminal_id, "action": "rider_seat_0_elbow_test"}],
            })
            assert bad_rider.status_code == 409 and bad_rider.json()["detail"]["code"] == "terminal_multi_armature"
            terminal_cases["combination_as_rider"] = {
                "http_status": bad_rider.status_code, "code": bad_rider.json()["detail"]["code"],
            }
            assert state_snapshot(settings) == terminal_snapshot

            now = mounts._now()
            with db.get_conn(settings) as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO mount_profiles(asset_id, mount_type, rig_template_id, root_bone, seats_json, wheels_json, fixture, limitations_json, created_at, updated_at) "
                    "VALUES(?, ?, ?, ?, ?, ?, 0, '[]', ?, ?)",
                    (
                        terminal_id, "chariot", "vehicle_chassis_4", "root",
                        mounts._json(by_type["chariot"]["seats"][:1]), mounts._json(by_type["chariot"]["wheels"]), now, now,
                    ),
                )
                conn.commit()
            legacy_snapshot = state_snapshot(settings)
            bad_mount = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "R11 B7 终态载体", "mount_asset_id": terminal_id,
                "riders": [{"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test"}],
            })
            assert bad_mount.status_code == 409 and bad_mount.json()["detail"]["code"] == "terminal_multi_armature"
            assert state_snapshot(settings) == legacy_snapshot
            terminal_cases["legacy_profile_as_mount"] = {
                "http_status": bad_mount.status_code, "code": bad_mount.json()["detail"]["code"],
            }
            payload["terminal_boundary"] = {
                "inspect_terminal": bool(terminal_rig.get("terminal_multi_skin_assembly")),
                "joint_count": terminal_rig.get("joint_count"),
                "binding_mode": terminal_rig.get("binding_mode"),
                "rest_metadata_status": (terminal_rig.get("rest_metadata") or {}).get("status"),
                "cases": terminal_cases,
                "state_unchanged": state_snapshot(settings) == legacy_snapshot,
            }

            # Swap seat_0 to a second real rider and remove seat_1; unrelated
            # combos and the first immutable release stay intact.
            rider_b_import = client.post(
                "/api/assets/import",
                params={"filename": "rider_b_copy.glb", "name": "R11 B7 第二骑手", "kind": "unit"},
                headers=AUTH, content=MANNEQUIN.read_bytes(),
            )
            assert rider_b_import.status_code == 200, rider_b_import.text
            rider_b_id = rider_b_import.json()["asset"]["id"]
            first_chariot_glb = Path(positive_results["chariot"]["glb_path"])
            first_chariot_sha = sha256_file(first_chariot_glb)
            unrelated_before = {
                kind: client.get(f"/api/mounts/combinations/{combo_ids[kind]}", headers=AUTH).json()["riders"]
                for kind in ("horse", "elephant")
            }
            updated = client.put(f"/api/mounts/combinations/{combo_ids['chariot']}", headers=AUTH, json={
                "riders": [{"seat_id": "seat_0", "asset_id": rider_b_id, "action": "elbow_test", "pose": "standing_chariot"}],
            })
            assert updated.status_code == 200, updated.text
            assert updated.json()["rider_count"] == 1
            swapped_result = compose(client, combo_ids["chariot"])
            assert swapped_result["rider_count"] == 1 and swapped_result["seat_ids"] == ["seat_0"]
            assert swapped_result["riders"][0]["source_action"] == "elbow_test"
            assert swapped_result["riders"][0]["pose"] == "standing_chariot"
            swapped_artifacts = copy_artifact_bundle(swapped_result, artifacts_root / "chariot_swapped")
            unrelated_after = {
                kind: client.get(f"/api/mounts/combinations/{combo_ids[kind]}", headers=AUTH).json()["riders"]
                for kind in ("horse", "elephant")
            }
            assert unrelated_after == unrelated_before
            assert first_chariot_glb.is_file() and sha256_file(first_chariot_glb) == first_chariot_sha
            payload["swap_remove"] = {
                "updated_rider_count": updated.json()["rider_count"],
                "unrelated_combinations_unchanged": unrelated_after == unrelated_before,
                "first_release_preserved": sha256_file(first_chariot_glb) == first_chariot_sha,
                "second_release_distinct": str(swapped_result["glb_path"]) != str(first_chariot_glb),
                "result": summary_from_result(swapped_result, swapped_artifacts),
            }

            # Derived development fixture with real root translation + 45-degree
            # yaw on the mount; proves seat/rider translation and rotation follow,
            # no duplicated rider root motion, and real Godot wheel evidence.
            turn_import = client.post(
                "/api/assets/import",
                params={"filename": "chariot_turn_derived.glb", "name": "R11 B7 转向根运动战车", "kind": "chariot"},
                headers=AUTH, content=turn_fixture.read_bytes(),
            )
            assert turn_import.status_code == 200, turn_import.text
            turn_mount_id = turn_import.json()["asset"]["id"]
            turn_profile = client.post("/api/mounts/profiles", headers=AUTH, json={
                "asset_id": turn_mount_id, "mount_type": "chariot", "rig_template_id": "vehicle_chassis_4",
                "root_bone": "root", "seats": by_type["chariot"]["seats"], "wheels": by_type["chariot"]["wheels"],
            })
            assert turn_profile.status_code == 200, turn_profile.text
            turn_combo = client.post("/api/mounts/combinations", headers=AUTH, json={
                "name": "R11 B7 转向根运动同步", "mount_asset_id": turn_mount_id,
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider_a["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                    {"seat_id": "seat_1", "asset_id": rider_a["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                ],
            })
            assert turn_combo.status_code == 200, turn_combo.text
            assert turn_combo.json()["options"]["turn_sync"] is True
            turn_result = compose(client, turn_combo.json()["id"])
            turn_artifacts = copy_artifact_bundle(turn_result, artifacts_root / "turn_derived")
            shutil.copy2(turn_fixture, artifacts_root / "turn_derived" / "chariot_turn_derived_input.glb")
            seat_report = turn_result["seat_verification"]
            godot = turn_result["godot"]
            assert seat_report["action"] == "chariot_roll"
            for seat_id in ("seat_0", "seat_1"):
                seat = seat_report["seats"][seat_id]
                assert seat["max_travel_m"] > 0.1
                assert seat["max_travel_rotation_deg"] > 20.0
                assert seat["hips_follow_error_m"] <= 0.01
                assert seat["hips_rotation_follow_error_deg"] <= 1.0
                gseat = godot["seat_verification"]["seats"][seat_id]
                assert gseat["max_travel_rotation_deg"] > 20.0
                assert gseat["hips_rotation_follow_error_deg"] <= 1.0
                checks = godot["seat_action_checks"]["chariot_roll"]
                assert float(checks["rotation_follow_error_deg"][seat_id]) <= 1.0
            assert godot["seat_verification"]["clip"] == "chariot_roll"
            assert godot["wheel_verification"]["ok"] is True
            assert godot["wheel_verification"]["left_right"]["ok"] is True
            assert godot["wheel_verification"]["sync_ok"] is True
            payload["turn_sync"] = {
                "result": summary_from_result(turn_result, turn_artifacts),
                "derived_input_sha256": sha256_file(turn_fixture),
            }

    after_hashes = read_only_hashes()
    payload["read_only_after"] = after_hashes
    payload["read_only_unchanged"] = before_hashes == after_hashes
    payload["source_fixture_sha256"] = {
        name: item["sha256"] for name, item in before_hashes.items()
        if name in {"horse_fixture", "elephant_fixture", "chariot_fixture", "mannequin_rig"}
    }
    payload["ok"] = bool(payload["read_only_unchanged"])
    output = Path(args.output) if args.output else out_dir / "mount_probe.json"
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ROUND11_BATCH7_REAL_PROBE_OK" if payload["ok"] else "ROUND11_BATCH7_REAL_PROBE_FAILED", json.dumps({
        "ok": payload["ok"],
        "horse_riders": payload["positive"]["horse"]["rider_count"],
        "elephant_riders": payload["positive"]["elephant"]["rider_count"],
        "chariot_riders": payload["positive"]["chariot"]["rider_count"],
        "wheel_total_turn": {
            bone: payload["positive"]["chariot"]["wheel_rotation_deg"][bone]["total_turn_deg"]
            for bone in ("wheel_L", "wheel_R")
        },
        "turn_seat_max_travel_m": payload["turn_sync"]["result"]["seat_verification"]["seats"]["seat_0"]["max_travel_m"],
        "turn_seat_max_rotation_deg": payload["turn_sync"]["result"]["seat_verification"]["seats"]["seat_0"]["max_travel_rotation_deg"],
        "turn_rotation_follow_error_deg": payload["turn_sync"]["result"]["seat_verification"]["seats"]["seat_0"]["hips_rotation_follow_error_deg"],
        "terminal_cases": payload["terminal_boundary"]["cases"],
        "read_only_unchanged": payload["read_only_unchanged"],
    }, ensure_ascii=False))
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
