#!/usr/bin/env python3
"""Real Blender 5.3.1 server-issued binding diagnosis evidence probe.

Runs against a disposable workspace only; source fixtures are imported as
temporary copies.  Saves the signed diagnosis record, report bytes and job
metadata (never user raw assets) into the evidence directory.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[4]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
BACKEND = APP_DIR / "backend"
import sys

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
if str(BACKEND / "tests") not in sys.path:
    sys.path.insert(0, str(BACKEND / "tests"))

from warfire_asset_studio import asset_governance, db, importer  # noqa: E402
from warfire_asset_studio.api import create_app  # noqa: E402
from warfire_asset_studio.config import load_settings  # noqa: E402
from warfire_asset_studio.glb_inspect import sha256_file  # noqa: E402

EVIDENCE = Path(__file__).resolve().parent
TOKEN = "was-round11-batch3-2-evidence-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
FIXTURES = REPO / "WarfireAssetStudio" / "examples"


def wait_job(client: TestClient, job_id: str, timeout: float = 120.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
        if job.get("state") in {"passed", "failed", "interrupted", "cancelled"}:
            return job
        time.sleep(0.2)
    raise TimeoutError(job_id)


def run_case(client: TestClient, settings, name: str, fixture: str) -> dict:
    imported = importer.import_glb_bytes(
        settings, (FIXTURES / fixture).read_bytes(),
        filename=f"{name}.glb", name=name, kind="unit", unit_type="farmer",
    )["asset"]
    asset_id = str(imported["id"])
    version = db.get_version(settings, asset_id, "v0001")
    glb = Path(str(version["glb_path"]))
    source_sha = sha256_file(glb)
    source_bytes = glb.stat().st_size
    registered = client.put(
        f"/api/assets/{asset_id}/governance", headers=AUTH,
        json={
            "sample_id": f"evidence.{name}",
            "category": "farmer", "role": "wide_clothed_farmer", "purpose": "acceptance_coverage",
            "source": {"status": "verified", "reference": "evidence://source", "note": "evidence probe"},
            "authorization": {"status": "cleared", "reference": "evidence://auth", "note": "evidence probe"},
            "diagnostic_policy": "structural",
        },
    )
    if registered.status_code != 200:
        raise RuntimeError(registered.text)
    initial = registered.json()["governance"]
    trigger = client.post(f"/api/assets/{asset_id}/governance/diagnose", headers=AUTH, json={})
    if trigger.status_code != 200:
        raise RuntimeError(trigger.text)
    job = trigger.json()["job"]
    done = wait_job(client, job["id"])
    if done["state"] != "passed":
        raise RuntimeError(f"{name} diagnosis failed: {done.get('error_message')}")
    final = client.get(f"/api/assets/{asset_id}/governance", headers=AUTH).json()
    diagnoses = client.get(f"/api/assets/{asset_id}/governance/diagnoses", headers=AUTH).json()
    record = db.get_binding_diagnosis(settings, done["result"]["diagnosis_id"])
    if not record:
        raise RuntimeError("diagnosis record missing")
    report_file = (settings.workspace_root / record["report_path"]).resolve()
    report = json.loads(report_file.read_text(encoding="utf-8"))
    report_copy_path = EVIDENCE / f"real_binding_diagnosis_{name}_report.json"
    report_copy_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "case": name,
        "fixture": fixture,
        "asset_id": asset_id,
        "version": version["version"],
        "source_glb_sha256_before": source_sha,
        "source_glb_sha256_after": sha256_file(glb),
        "source_bytes": source_bytes,
        "initial_governance": {"ok": initial.get("ok"), "code": initial.get("code"), "policy": (initial.get("sample") or {}).get("diagnostic_policy")},
        "job": {
            "id": done["id"],
            "type": done["type"],
            "state": done["state"],
            "params": done["params"],
            "events": [{"type": e.get("event_type"), "message": e.get("message")} for e in done.get("events", [])],
        },
        "diagnosis_record": record,
        "report_path": record["report_path"],
        "report_sha256": record["report_sha256"],
        "report_file_sha256": sha256_file(report_file),
        "final_governance": {
            "ok": final.get("ok"),
            "code": final.get("code"),
            "coverage_eligible": final.get("coverage_eligible"),
            "binding_diagnosis": final.get("binding_diagnosis"),
            "binding_diagnostic": (final.get("sample") or {}).get("binding_diagnostic"),
        },
        "diagnoses_endpoint": diagnoses,
        "report_copy": str(report_copy_path.relative_to(EVIDENCE)),
    }


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="was_b32_real_binding_") as temp:
        settings = load_settings(
            repo_root=REPO, workspace_root=Path(temp) / "workspace", api_token=TOKEN,
            blender_path=BLENDER, godot_path=GODOT,
        )
        db.init_db(settings)
        with TestClient(create_app(settings)) as client:
            result = {
                "ok": True,
                "blender": BLENDER,
                "godot": GODOT,
                "cases": [
                    run_case(client, settings, "skinned_mannequin", "mannequin_rig.glb"),
                    run_case(client, settings, "fresh_bind_mannequin", "mannequin_static.glb"),
                ],
            }
    (EVIDENCE / "real_binding_diagnosis_probe.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print("ROUND11_BATCH3_2_REAL_BINDING_DIAGNOSIS_OK")
    print(json.dumps({
        "cases": [
            {
                "case": c["case"],
                "source_sha_unchanged": c["source_glb_sha256_before"] == c["source_glb_sha256_after"],
                "final_code": c["final_governance"]["code"],
                "diagnosis_id": c["diagnosis_record"]["id"],
                "report_sha256": c["report_sha256"],
                "binding_mode": c["final_governance"]["binding_diagnostic"]["provenance"],
            }
            for c in result["cases"]
        ]
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
