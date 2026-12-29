#!/usr/bin/env python3
"""R10 rest-skeleton round-trip evidence probe (real Blender 5.3.1 + Godot 4.8).

Imports a temporary procedural bent-elbow humanoid, runs initial bind, two
local rest edits, action preservation and re-import validation through the real
API pipeline, then writes per-stage endpoint deltas to CSV.
"""
from __future__ import annotations

import csv
import json
import math
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.test_round10_rest_contract import _generate_variant
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings

REPO = Path(__file__).resolve().parents[3]
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round10-roundtrip-probe-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
EVIDENCE = REPO / "docs" / "warfire_asset_studio" / "evidence" / "round10"


def distance(a: list[float], b: list[float]) -> float:
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def wait_job(client: TestClient, job_id: str, timeout: float = 360.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
        if response.status_code != 200:
            raise RuntimeError(f"job status HTTP {response.status_code}: {response.text}")
        last = response.json()
        if last.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
            return last
        time.sleep(0.25)
    raise TimeoutError(f"job {job_id} timeout; last={last}")


def run_job(client: TestClient, payload: dict[str, Any]) -> dict[str, Any]:
    response = client.post("/api/jobs", headers=AUTH, json=payload)
    if response.status_code != 200:
        raise RuntimeError(f"job create HTTP {response.status_code}: {response.text}")
    done = wait_job(client, response.json()["id"])
    if done.get("state") != "passed":
        raise RuntimeError(f"job failed: {done.get('error_message')}\n{done.get('events')}")
    return done


def version_detail(client: TestClient, asset_id: str, version: str) -> dict[str, Any]:
    detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
    return next(item for item in detail["versions"] if item["version"] == version)


def confirm(client: TestClient, asset_id: str, version: str, reason: str) -> None:
    response = client.post(
        f"/api/assets/{asset_id}/versions/{version}/confirm",
        headers=AUTH,
        json={"actor": "r10-roundtrip-probe", "reason": reason},
    )
    if response.status_code != 200:
        raise RuntimeError(f"confirm {version} HTTP {response.status_code}: {response.text}")


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    csv_path = EVIDENCE / "rest_endpoint_roundtrip.csv"
    summary_path = EVIDENCE / "rest_roundtrip_summary.json"
    with tempfile.TemporaryDirectory(prefix="was_r10_roundtrip_") as temp:
        root = Path(temp)
        workspace = root / "workspace"
        source = root / "bent_elbow_wide_stance.glb"
        _generate_variant(source, "bent_elbow_wide_stance")
        settings = load_settings(
            repo_root=REPO,
            workspace_root=workspace,
            api_token=TOKEN,
            blender_path=BLENDER,
            godot_path=GODOT,
        )
        app = create_app(settings)
        with TestClient(app) as client:
            imported = client.post(
                "/api/assets/import",
                params={"filename": source.name, "name": "R10 Rest Roundtrip Bent", "kind": "humanoid"},
                headers=AUTH,
                content=source.read_bytes(),
            )
            if imported.status_code != 200:
                raise RuntimeError(f"import failed HTTP {imported.status_code}: {imported.text}")
            asset_id = imported.json()["asset"]["id"]

            rig = run_job(client, {"type": "rig", "asset_id": asset_id, "params": {"template_id": "standard_humanoid_18", "auto_ground": True}})
            rig_version = str(rig["result"]["version"])
            rig_manifest = version_detail(client, asset_id, rig_version)["manifest"]
            initial = rig_manifest["rest_record"]
            elbow_joint = initial["bones"]["forearm.R"]["head_joint"]
            elbow0 = [float(v) for v in initial["joints"][elbow_joint]]

            elbow1 = [elbow0[0] + 0.010, elbow0[1], elbow0[2]]
            edit1 = run_job(client, {
                "type": "bone_edit", "asset_id": asset_id,
                "params": {
                    "source_version": rig_version,
                    "coordinate_space": "gltf_yup_world",
                    "weight_policy": "preserve",
                    "edits": [
                        {"bone": "upper_arm.R", "tail": elbow1},
                        {"bone": "forearm.R", "head": elbow1},
                    ],
                },
            })
            v1 = str(edit1["result"]["version"])
            confirm(client, asset_id, v1, "roundtrip round1")

            elbow2 = [elbow0[0] + 0.012, elbow0[1], elbow0[2]]
            edit2 = run_job(client, {
                "type": "bone_edit", "asset_id": asset_id,
                "params": {
                    "source_version": v1,
                    "coordinate_space": "gltf_yup_world",
                    "weight_policy": "preserve",
                    "edits": [
                        {"bone": "upper_arm.R", "tail": elbow2},
                        {"bone": "forearm.R", "head": elbow2},
                    ],
                },
            })
            v2 = str(edit2["result"]["version"])
            confirm(client, asset_id, v2, "roundtrip round2")

            actions_job = run_job(client, {
                "type": "actions", "asset_id": asset_id,
                "params": {
                    "source_version": v2,
                    "actions": ["idle"],
                    "action_policy": "only_missing",
                },
            })
            va = str(actions_job["result"]["version"])

            stages = [("initial_bind", rig_version), ("round1_elbow_x+10mm", v1), ("round2_elbow_x+12mm", v2), ("actions_idle_reimport", va)]
            records: dict[str, dict[str, Any]] = {}
            manifests: dict[str, dict[str, Any]] = {}
            for _label, version in stages:
                detail = version_detail(client, asset_id, version)
                manifests[version] = detail["manifest"]
                record = detail["manifest"].get("rest_record")
                if not isinstance(record, dict):
                    raise RuntimeError(f"stage {version} lost rest_record")
                records[version] = record

            edited_bones = {"upper_arm.R", "forearm.R"}
            stage_order = ["initial_bind", "round1_elbow_x+10mm", "round2_elbow_x+12mm", "actions_idle_reimport"]
            stage_versions = {label: version for label, version in stages}
            max_untouched_delta = 0.0
            max_shared_gap = 0.0
            rows: list[dict[str, Any]] = []
            for stage_label in stage_order:
                version = stage_versions[stage_label]
                record = records[version]
                # Verify unchanged edited endpoints / axes on untouched bones.
                joint_refs: dict[str, int] = {}
                for item in record["bones"].values():
                    joint_refs[item["head_joint"]] = joint_refs.get(item["head_joint"], 0) + 1
                    joint_refs[item["tail_joint"]] = joint_refs.get(item["tail_joint"], 0) + 1
                for name in sorted(initial["bones"]):
                    before_item = initial["bones"][name]
                    after_item = record["bones"][name]
                    if name in record["bones"]:
                        for endpoint in ("head", "tail"):
                            joint = after_item[f"{endpoint}_joint"]
                            refs = joint_refs.get(joint, 0)
                            if endpoint == "tail" and name == "spine":
                                shared_tail = record["joints"][joint]
                                for child_name in ("neck", "clavicle.L", "clavicle.R"):
                                    gap = distance(shared_tail, record["joints"][record["bones"][child_name]["head_joint"]])
                                    max_shared_gap = max(max_shared_gap, gap)
                                if len({
                                    tuple(round(float(x), 6) for x in record["joints"][record["bones"][c]["head_joint"]])
                                    for c in ("neck", "clavicle.L", "clavicle.R")
                                }) != 1:
                                    raise RuntimeError("shared neck/clavicle branch diverged")
                            before_joint = before_item[f"{endpoint}_joint"]
                            before_point = initial["joints"][before_joint]
                            after_point = record["joints"][joint]
                            delta = distance(before_point, after_point)
                            if stage_label != "initial_bind" and name not in edited_bones:
                                max_untouched_delta = max(max_untouched_delta, delta)
                                if delta > 0.0001:
                                    raise RuntimeError(f"untouched endpoint moved {stage_label}:{name}.{endpoint} by {delta:.8f}m")
                            before_axes = before_item.get("axes")
                            after_axes = after_item.get("axes")
                            axes_delta = 0.0
                            if isinstance(before_axes, list) and isinstance(after_axes, list):
                                for axis_i in range(3):
                                    axes_delta = max(axes_delta, distance(before_axes[axis_i], after_axes[axis_i]))
                            if stage_label != "initial_bind" and name not in edited_bones and axes_delta > 1e-6:
                                raise RuntimeError(f"untouched axes changed {stage_label}:{name} by {axes_delta:.8f}")
                            rows.append({
                                "stage": stage_label,
                                "version": version,
                                "bone": name,
                                "endpoint": endpoint,
                                "joint_id": joint,
                                "shared_joint": str(refs > 1).lower(),
                                "initial_x": f"{before_point[0]:.6f}",
                                "initial_y": f"{before_point[1]:.6f}",
                                "initial_z": f"{before_point[2]:.6f}",
                                "current_x": f"{after_point[0]:.6f}",
                                "current_y": f"{after_point[1]:.6f}",
                                "current_z": f"{after_point[2]:.6f}",
                                "delta_m": f"{delta:.8f}",
                                "expected_edited": str(name in edited_bones).lower(),
                                "axes_max_delta": f"{axes_delta:.8f}",
                            })
                # Confirm every declared action remains present and checked.
                manifest = manifests[version]
                if stage_label == "actions_idle_reimport":
                    actions = manifest.get("actions") or []
                    if "elbow_test" not in actions or "idle" not in actions:
                        raise RuntimeError(f"action roundtrip lost clips: {actions}")
                    deformation = (manifest.get("godot") or {}).get("result", {}).get("deformation_checks") or {}
                    if set(deformation) != set(actions):
                        raise RuntimeError(f"Godot deformation checks do not cover all clips: {sorted(deformation)} vs {actions}")

            with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
            summary = {
                "asset_id": asset_id,
                "source_fixture": "r9_humanoid_fixture.py:bent_elbow_wide_stance",
                "source_sha256": __import__("hashlib").sha256(source.read_bytes()).hexdigest(),
                "blender": str(BLENDER),
                "godot": str(GODOT),
                "versions": stage_versions,
                "edited_bones": sorted(edited_bones),
                "max_untouched_endpoint_delta_m": max_untouched_delta,
                "max_shared_branch_gap_m": max_shared_gap,
                "csv": str(csv_path),
                "actions_final": manifests[va].get("actions"),
                "godot_deformation_checks_final": sorted(((manifests[va].get("godot") or {}).get("result", {}).get("deformation_checks") or {}).keys()),
            }
            summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("ROUND10_REST_ROUNDTRIP_OK " + json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
