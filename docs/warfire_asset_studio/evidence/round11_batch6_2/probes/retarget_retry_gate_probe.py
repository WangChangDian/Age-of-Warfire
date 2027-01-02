from __future__ import annotations

import json
import time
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
            asset_id = test._import_meshy(client, MESHY_52, "B6 retry gate probe")
            params = {
                "source_version": "v0001",
                "asset_version": "v0001",
                "actions": ["idle"],
            }
            job = db.create_job(
                test.settings,
                asset_id=asset_id,
                type="retarget_preview",
                params=params,
            )
            db.update_job(
                test.settings,
                job["id"],
                state="failed",
                error_code="retarget_mapping_missing",
                error_message="retarget_mapping_missing: probe failed source job",
                finished_at=db.utc_now(),
            )
            failed = db.get_job(test.settings, job["id"])
            direct_gate = batch.retarget_preview_precondition(
                test.settings,
                asset_id,
                params,
                version_name="v0001",
                check_tools=False,
            )
            retry_gate = batch.retry_precondition(test.settings, failed)
            jobs_before = [item["id"] for item in db.list_jobs(test.settings)]
            retried = client.post(f"/api/jobs/{job['id']}/retry", headers=AUTH)
            jobs_after = [item["id"] for item in db.list_jobs(test.settings)]
            final = db.get_job(test.settings, job["id"]) or {}
            deadline = time.time() + 8
            while time.time() < deadline and final.get("state") in {"queued", "running"}:
                time.sleep(0.1)
                final = db.get_job(test.settings, job["id"]) or {}
            out = {
                "direct_retarget_gate": {
                    "ok": direct_gate.get("ok"),
                    "code": direct_gate.get("code"),
                },
                "shared_retry_precondition": {
                    "ok": retry_gate.get("ok"),
                    "code": retry_gate.get("code"),
                },
                "retry_api_status": retried.status_code,
                "retry_api_body": retried.json(),
                "retry_created_job": len(jobs_after) > len(jobs_before),
                "jobs_before": len(jobs_before),
                "jobs_after": len(jobs_after),
                "new_job_states": [
                    {"id": item["id"], "type": item["type"], "state": item["state"]}
                    for item in db.list_jobs(test.settings)
                    if item["id"] not in jobs_before
                ],
                "retried_job_final": {
                    "state": final.get("state"),
                    "attempt": final.get("attempt"),
                    "error_code": final.get("error_code"),
                    "error_message": final.get("error_message"),
                },
            }
            print(json.dumps(out, ensure_ascii=False, indent=2))
            (OUT_DIR / "retarget_retry_gate_probe.json").write_text(
                json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    finally:
        test.tearDown()


if __name__ == "__main__":
    main()
