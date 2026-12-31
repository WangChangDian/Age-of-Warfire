#!/usr/bin/env python3
"""Real macOS Blender 5.3.1 + Godot 4.8 batch precondition/recovery probe.

Runs against a disposable workspace and temporary GLB copies only.  The probe
uses real Blender/Godot pipelines for equipment/actions stages; one controlled
post-Blender failure is injected to exercise failed-row retry without a second
publish, and the restart case reproduces the durable running-job crash window
before creating a new FastAPI lifespan.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import threading
import time
import unittest
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[3]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
BACKEND = APP_DIR / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from warfire_asset_studio import batch, db, pipeline  # noqa: E402
from warfire_asset_studio.api import create_app  # noqa: E402
from warfire_asset_studio.config import load_settings  # noqa: E402
from warfire_asset_studio.glb_inspect import inspect_glb  # noqa: E402

BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch2-probe-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
BATCH_FIXTURE = REPO / "WarfireAssetStudio" / "ui" / "checks" / "batch.json"
EQUIPMENT_NAMES = {
    "青铜短剑": "equipment.bronze_sword",
    "太阳圆盾": "equipment.bronze_shield",
    "罗马短剑": "equipment.roman_sword",
    "长盾": "equipment.long_shield",
    "铁剑": "equipment.iron_sword",
    "木盾": "equipment.wooden_shield",
    "黑曜石剑": "equipment.obsidian_sword",
    "弯刀": "equipment.saber",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def wait_job(client: TestClient, job_id: str, timeout: float = 300.0) -> dict:
    deadline = time.monotonic() + timeout
    last: dict = {}
    while time.monotonic() < deadline:
        response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
        assert response.status_code == 200, response.text
        last = response.json()
        if last.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
            return last
        time.sleep(0.25)
    raise AssertionError(f"job timeout {job_id}: {last}")


def clone_confirmed_rig(settings, name: str, *, kind: str = "unit") -> str:
    asset = db.create_asset(settings, name=name, kind=kind, civilization="probe", unit_type=name)
    asset_id = asset["id"]
    source_dir = settings.workspace_root / "assets" / asset_id / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    target = source_dir / "source.glb"
    shutil.copy2(FIXTURES / "mannequin_rig.glb", target)
    template = pipeline.template_by_id("standard_humanoid_18")
    record, armature_name = pipeline.infer_rest_record_from_glb(target, template=template)
    pipeline.attach_rest_record_to_glb(target, target, record, armature_name)
    report = inspect_glb(target)
    report_path = source_dir / "inspection.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "asset_id": asset_id,
        "operation": "rig",
        "version": "v0001",
        "inspection": report,
        "glb": {"path": target.name, "sha256": report["sha256"], "bytes": target.stat().st_size},
        "files": [{"path": target.name, "sha256": report["sha256"], "bytes": target.stat().st_size}],
        "rig": {"bones": report["rig"]["joint_count"]},
        "rest_record": record,
        "rest_record_sha256": pipeline.record_sha256(record),
        "rest_schema_version": pipeline.REST_SCHEMA_VERSION,
        "rest_contract_version": pipeline.REST_CONTRACT_VERSION,
        "rest_estimated": bool(record.get("estimated")),
        "rest_confirmation_required": bool(record.get("estimated")),
        "rest_confirmation_status": "confirmed",
        "rest_provenance": record.get("provenance"),
    }
    manifest_path = source_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    db.add_version(
        settings, asset_id=asset_id, version="v0001", operation="rig", state="published",
        source_sha256=report["sha256"], glb_path=str(target), manifest_path=str(manifest_path),
        report_path=str(report_path),
    )
    return asset_id


def asset_fingerprint(settings, client: TestClient, asset_id: str) -> dict:
    detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
    versions = []
    for version in detail.get("versions", []):
        glb_path = Path(str(version.get("glb_path") or ""))
        manifest_path = Path(str(version.get("manifest_path") or ""))
        versions.append({
            "version": version["version"],
            "state": version["state"],
            "operation": version["operation"],
            "glb_sha256": sha256_file(glb_path) if glb_path.is_file() else None,
            "manifest_sha256": sha256_file(manifest_path) if manifest_path.is_file() else None,
        })
    pointer = settings.workspace_root / "published" / asset_id / "current.json"
    return {
        "latest": detail.get("latest_version"),
        "versions": versions,
        "pointer_sha256": sha256_file(pointer) if pointer.is_file() else None,
        "rest_confirmation_status": (
            ((detail.get("latest") or {}).get("manifest") or {}).get("rest_confirmation_status")
        ),
    }


def create_batch(client: TestClient, name: str, asset_ids: list[str], options: dict, overrides: dict | None = None) -> dict:
    response = client.post(
        "/api/batches", headers=AUTH,
        json={
            "name": name,
            "asset_ids": asset_ids,
            "selected_asset_ids": asset_ids,
            "options": options,
            "row_overrides": overrides or {},
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def execute_batch(client: TestClient, snapshot: dict) -> tuple[dict, str]:
    response = client.post(
        f"/api/batches/{snapshot['id']}/execute", headers=AUTH,
        json={"revision": snapshot["revision"]},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert len(payload["jobs"]) == 1, payload
    return payload["batch"], str(payload["jobs"][0]["id"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    if not Path(BLENDER).is_file() or not Path(GODOT).is_file():
        raise SystemExit(f"missing verified tools: blender={BLENDER} godot={GODOT}")
    import tempfile

    temp = tempfile.TemporaryDirectory(prefix="was_r11_batch2_real_")
    root = Path(temp.name)
    settings = load_settings(
        repo_root=REPO,
        workspace_root=root / "workspace",
        api_token=TOKEN,
        blender_path=BLENDER,
        godot_path=GODOT,
    )
    db.init_db(settings)
    fixture = json.loads(BATCH_FIXTURE.read_text(encoding="utf-8"))
    six_ids: dict[str, str] = {}
    overrides: dict[str, dict] = {}
    for row in fixture["rows"]:
        asset_id = clone_confirmed_rig(settings, str(row["name"]))
        six_ids[str(row["name"])] = asset_id
        equipment: dict[str, str] = {}
        if row.get("right"):
            equipment["hand.R"] = EQUIPMENT_NAMES[row["right"]]
        if row.get("left"):
            equipment["hand.L"] = EQUIPMENT_NAMES[row["left"]]
        override: dict = {"equipment": equipment}
        if row["rig"] != "标准人形":
            override["rig_template_id"] = "standard_cavalry"
        overrides[asset_id] = override

    report: dict = {
        "probe": "ROUND11_BATCH2_REAL_PROBE",
        "mac_platform": sys.platform,
        "blender": str(Path(BLENDER)),
        "godot": str(Path(GODOT)),
        "checks": {},
    }

    with TestClient(create_app(settings)) as client:
        six_rows = [six_ids[str(row["name"])] for row in fixture["rows"]]
        selected = [six_ids[str(row["name"])] for row in fixture["rows"] if row["selected"]]
        options = {
            "steps": {"rig": True, "equip": True, "action": False},
            "required_equipment_slots": ["hand.R", "hand.L"],
            "skip_blocked": True,
        }
        snap_resp = client.post(
            "/api/batches", headers=AUTH,
            json={
                "name": "R11 Batch2 Six Row Real Probe",
                "asset_ids": six_rows,
                "selected_asset_ids": selected,
                "options": options,
                "row_overrides": overrides,
            },
        )
        assert snap_resp.status_code == 200, snap_resp.text
        snap = snap_resp.json()
        assert snap["preflight_counts"] == {
            "total": 6, "selected": 5, "excluded": 1, "ready": 3, "pending": 2, "not_applicable": 0,
        }, snap["preflight_counts"]
        by_name = {row["asset"]["name"]: row for row in snap["rows"]}
        assert by_name["埃及农民"]["state"] == "excluded"
        assert by_name["玛雅战士"]["reason_code"] == "missing_equipment"
        assert by_name["蒙古骑兵"]["reason_code"] == "template_unavailable"

        roman_id = six_ids["罗马剑士"]
        selected_without_roman = [asset_id for asset_id in selected if asset_id != roman_id]
        excl = client.put(
            f"/api/batches/{snap['id']}", headers=AUTH,
            json={"revision": snap["revision"], "selected_asset_ids": selected_without_roman},
        )
        assert excl.status_code == 200, excl.text
        excl_snap = excl.json()
        assert excl_snap["preflight_counts"]["selected"] == 4
        assert excl_snap["preflight_counts"]["excluded"] == 2
        assert excl_snap["preflight_counts"]["ready"] == 2
        by_name_excl = {row["asset"]["name"]: row for row in excl_snap["rows"]}
        assert by_name_excl["罗马剑士"]["state"] == "excluded"
        switched = client.put(
            f"/api/batches/{snap['id']}", headers=AUTH,
            json={"revision": excl_snap["revision"], "options": {**options, "rig_template_id": "standard_quadruped_14"}},
        )
        assert switched.status_code == 200, switched.text
        switched_snap = switched.json()
        by_name_sw = {row["asset"]["name"]: row for row in switched_snap["rows"]}
        assert by_name_sw["罗马剑士"]["state"] == "excluded"
        for row in switched_snap["rows"]:
            if row["asset"]["name"] == "罗马剑士":
                continue
            for op in row["precheck"].get("operations", []):
                if op.get("step") == "rig":
                    assert op.get("action") not in {"create", "replace"}, row
        restored = client.put(
            f"/api/batches/{snap['id']}", headers=AUTH,
            json={"revision": switched_snap["revision"], "options": options},
        )
        assert restored.status_code == 200, restored.text
        restored_snap = restored.json()
        assert restored_snap["preflight_counts"]["ready"] == 2
        assert {row["asset"]["name"]: row for row in restored_snap["rows"]}["罗马剑士"]["state"] == "excluded"
        report["checks"]["six_row_exclusion_template"] = {
            "initial": snap["preflight_counts"],
            "after_exclude_roman": excl_snap["preflight_counts"],
            "roman_after_template_switch": by_name_sw["罗马剑士"]["state"],
            "ready_after_restore": restored_snap["preflight_counts"]["ready"],
        }

        base_fingerprints = {
            name: asset_fingerprint(settings, client, asset_id)
            for name, asset_id in six_ids.items()
            if name != "华夏剑士"
        }

        # Only Huaxia is changed (Roman sword instead of iron) and only its
        # single-row snapshot is executed through real Blender + Godot.
        huaxia_id = six_ids["华夏剑士"]
        huaxia_snap = create_batch(
            client,
            "华夏剑士换剑单行",
            [huaxia_id],
            {
                "steps": {"rig": True, "equip": True, "action": True},
                "required_equipment_slots": ["hand.R", "hand.L"],
                "equipment_defaults": {
                    "hand.R": "equipment.roman_sword", "hand.L": "equipment.wooden_shield",
                },
                "actions": ["idle"], "action_policy": "only_missing",
                "skip_blocked": True,
            },
        )
        assert huaxia_snap["rows"][0]["state"] == "ready", huaxia_snap["rows"][0]["precheck"]
        huaxia_snap, huaxia_job_id = execute_batch(client, huaxia_snap)
        huaxia_job = wait_job(client, huaxia_job_id)
        assert huaxia_job["state"] == "passed", huaxia_job.get("error_message")
        huaxia_detail = client.get(f"/api/assets/{huaxia_id}", headers=AUTH).json()
        huaxia_latest = huaxia_detail["latest"]
        huaxia_manifest = huaxia_latest["manifest"]
        assert huaxia_latest["state"] == "published"
        assert huaxia_latest["operation"] == "actions"
        assert set(huaxia_manifest.get("actions") or []) >= {"elbow_test", "idle"}
        assert huaxia_manifest.get("rest_confirmation_status") == "confirmed"
        assert huaxia_manifest.get("rest_record_sha256")
        godot_checks = ((huaxia_manifest.get("godot") or {}).get("result") or {}).get("deformation_checks") or {}
        assert {"elbow_test", "idle"}.issubset(set(godot_checks)), godot_checks
        assert all(bool((godot_checks[name] or {}).get("passed")) for name in ("elbow_test", "idle")), godot_checks
        huaxia_versions = [(v["version"], v["operation"], v["state"]) for v in huaxia_detail["versions"]]
        assert any(op == "equip" and state == "published" for _, op, state in huaxia_versions)
        assert any(op == "actions" and state == "published" for _, op, state in huaxia_versions)
        for name, asset_id in six_ids.items():
            if name == "华夏剑士":
                continue
            assert asset_fingerprint(settings, client, asset_id) == base_fingerprints[name], name
        huaxia_after_huaxia = asset_fingerprint(settings, client, huaxia_id)
        others_after_huaxia = {
            name: asset_fingerprint(settings, client, asset_id)
            for name, asset_id in six_ids.items()
            if name != "华夏剑士"
        }
        report["checks"]["huaxia_sword_only"] = {
            "job_id": huaxia_job_id,
            "attempt": huaxia_job["attempt"],
            "versions": huaxia_versions,
            "actions": huaxia_manifest.get("actions"),
            "godot_checks": sorted(godot_checks),
            "other_rows_unchanged": True,
        }

        # Maya: real Blender executes once, then a controlled post-adapter failure
        # makes the row failed.  Adding the missing left-hand shield and retrying
        # only that row must publish one equip version, never twice.
        maya_id = six_ids["玛雅战士"]
        maya_snap = create_batch(
            client,
            "玛雅补盾失败续跑",
            [maya_id],
            {
                "steps": {"rig": False, "equip": True, "action": False},
                "required_equipment_slots": ["hand.R"],
                "equipment_defaults": {"hand.R": "equipment.obsidian_sword"},
                "skip_blocked": True,
            },
            {maya_id: {"equipment": {"hand.R": "equipment.obsidian_sword"}}},
        )
        assert maya_snap["rows"][0]["state"] == "ready", maya_snap["rows"][0]["precheck"]
        original_adapter = pipeline._run_blender_adapter
        injected = {"failed": False}

        def fail_once_after_real_blender(*adapter_args, **adapter_kwargs):
            result = original_adapter(*adapter_args, **adapter_kwargs)
            if adapter_kwargs.get("script_name") == "apply_equipment.py" and not injected["failed"]:
                injected["failed"] = True
                raise RuntimeError("probe_controlled_post_blender_failure")
            return result

        with patch.object(pipeline, "_run_blender_adapter", side_effect=fail_once_after_real_blender):
            maya_snap, maya_job_id = execute_batch(client, maya_snap)
            maya_failed = wait_job(client, maya_job_id)
        assert injected["failed"] is True
        assert maya_failed["state"] == "failed", maya_failed
        assert "probe_controlled_post_blender_failure" in str(maya_failed.get("error_message"))
        maya_mid = client.get(f"/api/assets/{maya_id}", headers=AUTH).json()
        assert [v["version"] for v in maya_mid["versions"]] == ["v0001"]
        maya_mid_snap = client.get(f"/api/batches/{maya_snap['id']}", headers=AUTH).json()
        assert maya_mid_snap["rows"][0]["state"] == "failed"
        assert maya_mid_snap["rows"][0]["recovery"]["action"] == "retry_row"

        maya_override = client.put(
            f"/api/batches/{maya_snap['id']}", headers=AUTH,
            json={
                "revision": maya_mid_snap["revision"],
                "row_overrides": {
                    maya_id: {"equipment": {
                        "hand.R": "equipment.obsidian_sword", "hand.L": "equipment.wooden_shield",
                    }},
                },
            },
        )
        assert maya_override.status_code == 200, maya_override.text
        maya_override_snap = maya_override.json()
        assert maya_override_snap["rows"][0]["precheck"]["state"] == "ready", maya_override_snap["rows"][0]["precheck"]
        retry_resp = client.post(
            f"/api/batches/{maya_snap['id']}/rows/{maya_id}/retry", headers=AUTH,
        )
        assert retry_resp.status_code == 200, retry_resp.text
        retry_payload = retry_resp.json()
        assert retry_payload["job"]["id"] == maya_job_id
        maya_done = wait_job(client, maya_job_id)
        assert maya_done["state"] == "passed", maya_done.get("error_message")
        assert maya_done["attempt"] == 2
        maya_final = client.get(f"/api/assets/{maya_id}", headers=AUTH).json()
        maya_versions = [(v["version"], v["operation"], v["state"]) for v in maya_final["versions"]]
        assert [op for _, op, _ in maya_versions].count("equip") == 1, maya_versions
        assert maya_final["latest_version"] == "v0002"
        assert maya_final["latest"]["manifest"].get("rest_confirmation_status") == "confirmed"
        for name, asset_id in six_ids.items():
            if name in {"华夏剑士", "玛雅战士"}:
                continue
            assert asset_fingerprint(settings, client, asset_id) == others_after_huaxia[name], name
        assert asset_fingerprint(settings, client, huaxia_id) == huaxia_after_huaxia
        report["checks"]["maya_add_shield_retry"] = {
            "job_id": maya_job_id,
            "failed_state": maya_failed["state"],
            "retry_attempt": maya_done["attempt"],
            "versions": maya_versions,
        }

        # Cancel at a real stage boundary after Blender finishes, then retry.
        cancel_id = clone_confirmed_rig(settings, "取消恢复单位")
        cancel_snap = create_batch(
            client,
            "取消阶段边界重试",
            [cancel_id],
            {
                "steps": {"rig": False, "equip": True, "action": False},
                "required_equipment_slots": ["hand.R"],
                "equipment_defaults": {"hand.R": "equipment.bronze_sword"},
                "skip_blocked": True,
            },
        )
        blender_done = threading.Event()
        release = threading.Event()
        hook_state = {"armed": True}

        def cancel_hook(*adapter_args, **adapter_kwargs):
            result = original_adapter(*adapter_args, **adapter_kwargs)
            if adapter_kwargs.get("script_name") == "apply_equipment.py" and hook_state["armed"]:
                hook_state["armed"] = False
                blender_done.set()
                release.wait(30.0)
            return result

        with patch.object(pipeline, "_run_blender_adapter", side_effect=cancel_hook):
            cancel_snap, cancel_job_id = execute_batch(client, cancel_snap)
            assert blender_done.wait(90.0), "real Blender apply_equipment did not run"
            db.cancel_job_transaction(settings, cancel_job_id)
            release.set()
            cancelled = wait_job(client, cancel_job_id)
        assert cancelled["state"] == "cancelled", cancelled
        cancel_asset = client.get(f"/api/assets/{cancel_id}", headers=AUTH).json()
        assert [v["version"] for v in cancel_asset["versions"]] == ["v0001"]
        cancel_retry = client.post(f"/api/jobs/{cancel_job_id}/retry", headers=AUTH)
        assert cancel_retry.status_code == 200, cancel_retry.text
        cancel_done = wait_job(client, cancel_job_id)
        assert cancel_done["state"] == "passed", cancel_done.get("error_message")
        cancel_final = client.get(f"/api/assets/{cancel_id}", headers=AUTH).json()
        cancel_versions = [(v["version"], v["operation"], v["state"]) for v in cancel_final["versions"]]
        assert [op for _, op, _ in cancel_versions].count("equip") == 1, cancel_versions
        assert cancel_done["attempt"] == 2
        report["checks"]["cancel_stage_boundary_retry"] = {
            "job_id": cancel_job_id,
            "cancelled_versions": ["v0001"],
            "retry_attempt": cancel_done["attempt"],
            "versions": cancel_versions,
        }

        # Durable running-job crash window: close the app, create a new lifespan
        # that recovers the interrupted row, then retry using real Blender/Godot.
        restart_id = clone_confirmed_rig(settings, "重启恢复单位")
        db.set_setting(settings, "queue_paused", True)
        restart_snap = create_batch(
            client,
            "进程中断重启恢复",
            [restart_id],
            {
                "steps": {"rig": False, "equip": True, "action": False},
                "required_equipment_slots": ["hand.R"],
                "equipment_defaults": {"hand.R": "equipment.bronze_sword"},
                "skip_blocked": True,
            },
        )
        restart_snap, restart_job_id = execute_batch(client, restart_snap)
        db.update_job(settings, restart_job_id, state="running")
        db.update_batch_row(settings, restart_snap["id"], restart_id, state="running", job_id=restart_job_id)

    # Simulated process restart.  Lifespan calls recover_interrupted_jobs and
    # synchronizes batch_rows/counts before the new queue worker starts.
    restart_app = create_app(settings)
    with TestClient(restart_app) as restarted:
        db.set_setting(settings, "queue_paused", False)
        interrupted_job = restarted.get(f"/api/jobs/{restart_job_id}", headers=AUTH).json()
        assert interrupted_job["state"] == "interrupted", interrupted_job
        assert interrupted_job["retry_precondition"]["ok"] is True, interrupted_job["retry_precondition"]
        interrupted_snap = restarted.get(f"/api/batches/{restart_snap['id']}", headers=AUTH).json()
        assert interrupted_snap["rows"][0]["state"] == "interrupted", interrupted_snap["rows"][0]
        assert interrupted_snap["rows"][0]["recovery"]["action"] == "retry_row"
        restart_asset_mid = restarted.get(f"/api/assets/{restart_id}", headers=AUTH).json()
        assert [v["version"] for v in restart_asset_mid["versions"]] == ["v0001"]
        restart_retry = restarted.post(f"/api/jobs/{restart_job_id}/retry", headers=AUTH)
        assert restart_retry.status_code == 200, restart_retry.text
        restart_done = wait_job(restarted, restart_job_id)
        assert restart_done["state"] == "passed", restart_done.get("error_message")
        restart_final = restarted.get(f"/api/assets/{restart_id}", headers=AUTH).json()
        restart_versions = [(v["version"], v["operation"], v["state"]) for v in restart_final["versions"]]
        assert [op for _, op, _ in restart_versions].count("equip") == 1, restart_versions
        assert restart_done["attempt"] == 2
        report["checks"]["process_interrupt_restart"] = {
            "job_id": restart_job_id,
            "interrupted_state": interrupted_job["state"],
            "retry_precondition": interrupted_job["retry_precondition"]["code"],
            "versions": restart_versions,
        }

        # Corrupt cache + version switch: build a stale v0002 snapshot, corrupt
        # v0002's GLB, run the same equipment request from v0001 (must miss cache
        # and publish v0003), then the stale snapshot must fail 409 with no jobs.
        cache_id = clone_confirmed_rig(settings, "损坏缓存换版单位")
        cache_options = {
            "steps": {"rig": False, "equip": True, "action": False},
            "required_equipment_slots": ["hand.R"],
            "equipment_defaults": {"hand.R": "equipment.bronze_sword"},
            "skip_blocked": True,
        }
        cache_snap = create_batch(restarted, "缓存初始装备", [cache_id], cache_options)
        cache_snap, cache_job1 = execute_batch(restarted, cache_snap)
        cache_job1_done = wait_job(restarted, cache_job1)
        assert cache_job1_done["state"] == "passed", cache_job1_done.get("error_message")
        cache_after_first = restarted.get(f"/api/assets/{cache_id}", headers=AUTH).json()
        assert cache_after_first["latest_version"] == "v0002"
        stale_snap = create_batch(restarted, "换版前夕旧快照", [cache_id], cache_options)
        assert stale_snap["rows"][0]["asset_version"] == "v0002"
        v2 = next(v for v in cache_after_first["versions"] if v["version"] == "v0002")
        v2_glb = Path(str(v2["glb_path"]))
        v2_glb.write_bytes(b"corrupted-cache-glb-for-probe")
        same_job_resp = restarted.post(
            "/api/jobs", headers=AUTH,
            json={
                "type": "equip", "asset_id": cache_id,
                "params": {
                    "source_version": "v0001",
                    "items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}],
                },
            },
        )
        assert same_job_resp.status_code == 200, same_job_resp.text
        cache_job2 = same_job_resp.json()["id"]
        cache_job2_done = wait_job(restarted, cache_job2)
        assert cache_job2_done["state"] == "passed", cache_job2_done.get("error_message")
        assert cache_job2_done["result"]["cache_hit"] is False, cache_job2_done["result"]
        cache_final = restarted.get(f"/api/assets/{cache_id}", headers=AUTH).json()
        assert cache_final["latest_version"] == "v0003"
        v3_path = Path(str(cache_final["latest"]["glb_path"]))
        assert inspect_glb(v3_path)["ok"] is True
        stale_refresh = restarted.get(f"/api/batches/{stale_snap['id']}", headers=AUTH).json()
        assert stale_refresh["rows"][0]["state"] == "blocked", stale_refresh["rows"][0]
        assert stale_refresh["rows"][0]["reason_code"] == "source_version_superseded"
        jobs_before = len(restarted.get("/api/jobs", headers=AUTH).json())
        stale_execute = restarted.post(
            f"/api/batches/{stale_snap['id']}/execute", headers=AUTH,
            json={"revision": stale_refresh["revision"]},
        )
        assert stale_execute.status_code == 409, stale_execute.text
        assert len(restarted.get("/api/jobs", headers=AUTH).json()) == jobs_before
        report["checks"]["corrupt_cache_and_version_switch"] = {
            "first_equip_version": "v0002",
            "second_equip_cache_hit": cache_job2_done["result"].get("cache_hit"),
            "second_equip_version": cache_final["latest_version"],
            "stale_reason_code": stale_refresh["rows"][0]["reason_code"],
            "stale_execute_status": stale_execute.status_code,
        }

    report["ok"] = True
    report["workspace"] = str(settings.workspace_root)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
    print("ROUND11_BATCH2_REAL_PROBE_OK")
    print(payload)
    temp.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
