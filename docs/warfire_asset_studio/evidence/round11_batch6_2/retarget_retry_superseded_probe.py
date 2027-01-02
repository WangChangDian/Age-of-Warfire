from __future__ import annotations

import json
import shutil
from pathlib import Path

from test_p2_batch import AUTH
from test_round11_batch6 import MESHY_52, Round11Batch6RetargetTests
from warfire_asset_studio import batch, db

OUT_DIR = Path(__file__).resolve().parent


def main() -> None:
    test = Round11Batch6RetargetTests(
        "test_standard_humanoid_18_bone_rig_maps_cleanly_and_keeps_normal_path"
    )
    test.setUp()
    try:
        with test.client() as client:
            variant = test.root / "meshy52_retry_superseded.glb"
            shutil.copy2(MESHY_52, variant)
            asset_id = test._import_meshy(client, variant, "B6 retry superseded probe")
            saved = test._save_mapping(client, asset_id)
            assert saved.status_code == 200 and saved.json().get("ok"), saved.text
            params = {"source_version": "v0001", "asset_version": "v0001", "actions": ["idle"]}
            job = db.create_job(test.settings, asset_id=asset_id, type="retarget_preview", params=params)
            db.update_job(
                test.settings, job["id"], state="failed", error_code="retarget_mapping_missing",
                error_message="probe pre-seeded failed job", finished_at=db.utc_now(),
            )
            failed = db.get_job(test.settings, job["id"]) or {}
            attempt_before = int(failed.get("attempt") or 0)
            # Simulate an ordinary newer source version becoming latest after the old job failed.
            old = db.get_version(test.settings, asset_id, "v0001") or {}
            newer = db.add_version(
                test.settings, asset_id=asset_id, operation="import", state="imported",
                source_sha256="f" * 64, artifact_sha256=str(old.get("artifact_sha256") or ""),
                parent_version="v0001", glb_path=old.get("glb_path"), manifest_path=old.get("manifest_path"),
            )
            asset = db.get_asset(test.settings, asset_id) or {}
            retry_gate = batch.retry_precondition(test.settings, failed)
            control = db.create_job(
                test.settings, asset_id=asset_id, type="actions",
                params={"source_version": "v0001", "asset_version": "v0001", "actions": ["idle"]},
            )
            db.update_job(
                test.settings, control["id"], state="failed", error_code="probe_control",
                error_message="probe ordinary writer control", finished_at=db.utc_now(),
            )
            control_gate = batch.retry_precondition(test.settings, db.get_job(test.settings, control["id"]) or {})
            jobs_before = [item["id"] for item in db.list_jobs(test.settings)]
            retried = client.post(f"/api/jobs/{job['id']}/retry", headers=AUTH)
            jobs_after = [item["id"] for item in db.list_jobs(test.settings)]
            final = db.get_job(test.settings, job["id"]) or {}
            if retried.status_code == 200 and final.get("state") in {"queued", "running"}:
                final = test.wait_job(client, job["id"], timeout=180)
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            out = {
                "latest_after_new_version": asset.get("latest_version"),
                "simulated_new_version_state": newer.get("state"),
                "failed_job_frozen_source_version": params["source_version"],
                "ordinary_writer_control_retry_gate": {"ok": control_gate.get("ok"), "code": control_gate.get("code")},
                "attempt_before": attempt_before,
                "shared_retry_precondition": {"ok": retry_gate.get("ok"), "code": retry_gate.get("code"), "details": retry_gate.get("details")},
                "retry_api_status": retried.status_code,
                "retry_api_body": retried.json(),
                "jobs_before": len(jobs_before),
                "jobs_after": len(jobs_after),
                "retried_job_final": {
                    "state": final.get("state"), "attempt": final.get("attempt"),
                    "error_code": final.get("error_code"), "error_message": final.get("error_message"),
                    "result_version": (final.get("result") or {}).get("version"),
                },
                "latest_after_retry": detail.get("latest_version"),
                "versions_after_retry": [
                    {"version": v.get("version"), "state": v.get("state"), "operation": v.get("operation"), "parent_version": v.get("parent_version")}
                    for v in detail.get("versions", [])
                ],
            }
            print(json.dumps(out, ensure_ascii=False, indent=2))
            (OUT_DIR / "retarget_retry_superseded_probe.json").write_text(
                json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    finally:
        test.tearDown()


if __name__ == "__main__":
    main()
