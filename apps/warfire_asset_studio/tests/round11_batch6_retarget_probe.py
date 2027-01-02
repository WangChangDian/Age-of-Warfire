#!/usr/bin/env python3
"""Real Mac (Blender 5.3.1 / Godot 4.8) probe for R11 batch 6 retarget preview.

Uses only isolated copies of the project's read-only 52-bone Meshy diagnostic
GLB; the original file SHA is verified before and after.
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from warfire_asset_studio import db, skeleton_retarget
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb, read_glb, sha256_file
from warfire_asset_studio.templates import load_templates

REPO = Path(__file__).resolve().parents[3]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
MESHY_52 = REPO / "WarfireAssetStudio" / "测试GLB模型" / "古埃及" / "士兵" / "Meshy_AI_textured_mesh_20261228_animate.glb"
TOKEN = "was-r11-b6-real-probe"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def write_missing_bone_variant(source: Path, out: Path) -> Path:
    _raw, doc, blob, _chunks = read_glb(source)
    work = copy.deepcopy(doc)
    for node in work.get("nodes", []):
        if node.get("name") == "mixamorig:LeftForeArm":
            node["name"] = "mixamorig:LeftForeArmRemoved"
    json_bytes = json.dumps(work, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    binary = bytes(blob)
    total = 12 + 8 + len(json_bytes) + 8 + len(binary)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
        + struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    )
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    out_dir = Path(args.output).resolve().parent if args.output else Path("/tmp")
    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts = out_dir / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)
    original_sha = sha256_file(MESHY_52)
    report_payload: dict = {"ok": False, "original_sha256": original_sha, "environment": {"blender": "5.3.1", "godot": "4.8"}, "checks": {}}
    with tempfile.TemporaryDirectory(prefix="was_r11_b6_real_") as temp_name:
        root = Path(temp_name)
        workspace = root / "workspace"
        positive = root / "meshy52_isolated.glb"
        shutil.copy2(MESHY_52, positive)
        negative = write_missing_bone_variant(MESHY_52, root / "meshy52_missing_forearm.glb")
        settings = load_settings(
            repo_root=REPO, workspace_root=workspace, api_token=TOKEN,
            blender_path="/Applications/Blender.app/Contents/MacOS/Blender",
            godot_path="/Applications/Godot.app/Contents/MacOS/Godot",
        )
        db.init_db(settings)
        templates = load_templates(settings.templates_path)
        analysis = skeleton_retarget.analyze_skeleton_mapping(positive, templates)
        (out_dir / "mapping_report.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report_payload["mapping"] = {
            "status": analysis["status"], "mapped_count": analysis["mapped_count"], "total_roles": analysis["total_roles"],
            "unmapped_count": len(analysis["unmapped_bones"]), "mapping_sha256": analysis["mapping_sha256"],
            "correction": analysis["correction"], "proportions": analysis["proportions"],
        }
        negative_analysis = skeleton_retarget.analyze_skeleton_mapping(negative, templates)
        report_payload["negative_missing_forearm"] = {
            "status": negative_analysis["status"], "mapped_count": negative_analysis["mapped_count"],
            "blockers": negative_analysis["blockers"],
        }
        shutil.copy2(negative, artifacts / "negative_missing_forearm.glb")
        with TestClient(create_app(settings)) as client:
            imported = client.post(
                "/api/assets/import", params={"filename": positive.name, "name": "R11 B6 52 骨真实探针", "kind": "unit"},
                headers=AUTH, content=positive.read_bytes(),
            )
            assert imported.status_code == 200, imported.text
            asset_id = str(imported.json()["asset"]["id"])
            saved = client.put(f"/api/assets/{asset_id}/retarget/mapping", headers=AUTH, json={"version": "v0001", "revision": 0})
            assert saved.status_code == 200 and saved.json()["ok"], saved.text
            created = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "retarget_preview", "asset_id": asset_id, "params": {"source_version": "v0001", "actions": ["idle", "walk"]}},
            )
            assert created.status_code == 200, created.text
            job_id = str(created.json()["id"])
            done: dict = {}
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                done = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
                if done.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
                    break
                time.sleep(0.2)
            assert done.get("state") == "passed", done.get("error_message")
            result = done["result"]
            candidate = str(result["version"])
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            row = next(v for v in detail["versions"] if v["version"] == candidate)
            manifest = row["manifest"]
            retarget = manifest["retarget"]
            candidate_bytes = client.get(f"/api/assets/{asset_id}/versions/{candidate}/file", headers=AUTH).content
            candidate_path = artifacts / f"retarget_preview_{candidate}.glb"
            candidate_path.write_bytes(candidate_bytes)
            preserved = skeleton_retarget.verify_original_preserved(
                positive, candidate_path, retarget["preview_actions"],
            )
            correction_applied = retarget.get("correction_applied") or {}
            godot_geometry = retarget.get("godot_geometry") or {}
            measured = correction_applied.get("measured") or {}
            assert correction_applied.get("applied") is True, correction_applied
            assert abs(float(measured.get("preview_height_m") or 0.0) - 1.8) <= 0.01, measured
            assert abs(float(measured.get("preview_hips_world_y_m") or 0.0) - 0.907031) <= 0.005, measured
            assert abs(float(godot_geometry.get("skeleton_global_scale") or 0.0) - 0.947368) <= 0.005, godot_geometry
            assert abs(float(godot_geometry.get("skinned_mesh_world_height_m") or 0.0) - 1.8) <= 0.01, godot_geometry
            assert abs(float(godot_geometry.get("hips_global_rest_y_m") or 0.0) - 0.907031) <= 0.005, godot_geometry
            report_payload["checks"] = {
                "candidate_version": candidate,
                "candidate_state": row["state"],
                "latest_version": detail["latest_version"],
                "cache_hit": result.get("cache_hit"),
                "manifest_actions": manifest["actions"],
                "retarget_state": retarget["state"],
                "original_actions": retarget["original_actions"],
                "preview_actions": retarget["preview_actions"],
                "validation": retarget["validation"],
                "correction_applied": correction_applied,
                "godot_geometry": godot_geometry,
                "preservation": preserved,
                "godot_deformation": retarget["godot_deformation"],
                "metrics": retarget["metrics"],
                "candidate_glb_sha256": sha256_file(candidate_path),
                "candidate_glb_bytes": candidate_path.stat().st_size,
                "inspect_candidate_ok": inspect_glb(candidate_path)["ok"],
            }
            # Negative: blocked skeleton is rejected before any job/version/pointer.
            neg_import = client.post(
                "/api/assets/import", params={"filename": negative.name, "name": "R11 B6 缺前臂负例", "kind": "unit"},
                headers=AUTH, content=negative.read_bytes(),
            )
            assert neg_import.status_code == 200, neg_import.text
            neg_id = str(neg_import.json()["asset"]["id"])
            neg_status = client.get(f"/api/assets/{neg_id}/retarget", headers=AUTH).json()
            jobs_before = len(db.list_jobs(settings))
            neg_job = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "retarget_preview", "asset_id": neg_id, "params": {"source_version": "v0001", "actions": ["idle"]}},
            )
            neg_detail = client.get(f"/api/assets/{neg_id}", headers=AUTH).json()
            report_payload["checks"]["negative_api"] = {
                "retarget_status": neg_status.get("status"),
                "mapping_state": neg_status.get("mapping_state"),
                "precondition": neg_status.get("preview_precondition", {}).get("code"),
                "job_http_status": neg_job.status_code,
                "job_error_code": neg_job.headers.get("X-WAS-Precondition-Code"),
                "jobs_delta": len(db.list_jobs(settings)) - jobs_before,
                "versions": [v["version"] for v in neg_detail["versions"]],
                "latest_version": neg_detail["latest_version"],
                "original_clips": neg_detail["latest"]["inspection"]["animations"]["names"],
            }
            assert neg_job.status_code == 409 and report_payload["checks"]["negative_api"]["jobs_delta"] == 0
        report_payload["original_sha_after"] = sha256_file(MESHY_52)
        report_payload["original_unchanged"] = report_payload["original_sha_after"] == original_sha
        report_payload["ok"] = bool(
            report_payload["original_unchanged"]
            and analysis["status"] == "mapped"
            and report_payload["checks"]["candidate_state"] == "candidate"
            and report_payload["checks"]["latest_version"] == "v0001"
            and preserved["ok"]
        )
    output = Path(args.output) if args.output else out_dir / "retarget_probe.json"
    output.write_text(json.dumps(report_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if report_payload["ok"]:
        print("ROUND11_BATCH6_REAL_PROBE_OK " + json.dumps({
            "candidate_version": report_payload["checks"]["candidate_version"],
            "candidate_state": report_payload["checks"]["candidate_state"],
            "latest_version": report_payload["checks"]["latest_version"],
            "manifest_actions": report_payload["checks"]["manifest_actions"],
            "mapped": report_payload["mapping"]["mapped_count"],
            "unmapped": report_payload["mapping"]["unmapped_count"],
            "candidate_glb_sha256": report_payload["checks"]["candidate_glb_sha256"],
            "candidate_glb_bytes": report_payload["checks"]["candidate_glb_bytes"],
            "negative_blocked_roles": [b["role"] for b in report_payload["negative_missing_forearm"]["blockers"]],
            "preview_height_m": report_payload["checks"]["correction_applied"]["measured"]["preview_height_m"],
            "preview_hips_world_y_m": report_payload["checks"]["correction_applied"]["measured"]["preview_hips_world_y_m"],
            "godot_geometry": report_payload["checks"]["godot_geometry"],
            "original_sha256": report_payload["original_sha256"],
        }, ensure_ascii=False))
        return 0
    print("ROUND11_BATCH6_REAL_PROBE_FAILED " + json.dumps(report_payload, ensure_ascii=False)[:2000])
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

