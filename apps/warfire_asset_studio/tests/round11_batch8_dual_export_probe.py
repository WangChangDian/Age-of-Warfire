#!/usr/bin/env python3
"""Real Mac (Blender 5.3.1 / Godot 4.8) probe for R11 batch 8 dual-artifact export."""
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

from warfire_asset_studio import db, rendering
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import sha256_file

REPO = Path(__file__).resolve().parents[3]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
BASELINE_STATIC = REPO / "WarfireAssetStudio" / "baseline" / "cases" / "static.glb"
MANNEQUIN_RIG = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch8-dual-probe"
AUTH = {"Authorization": f"Bearer {TOKEN}"}

READ_ONLY = {
    "static_fixture": BASELINE_STATIC,
    "mannequin_rig": MANNEQUIN_RIG,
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
    return {
        name: {"path": str(path), "exists": path.is_file(), "sha256": sha256_file(path) if path.is_file() else None}
        for name, path in READ_ONLY.items()
    }


def wait_job(client: TestClient, job_id: str, timeout: float = 240.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
        if job.get("state") in {"passed", "failed", "interrupted", "cancelled"}:
            return job
        time.sleep(0.25)
    raise TimeoutError(f"job timeout: {job_id}")


def copy_bundle(client: TestClient, render_id: str, target_dir: Path) -> dict[str, Any]:
    detail = client.get(f"/api/renders/{render_id}", headers=AUTH).json()
    manifest_path = Path(str(detail["manifest_path"]))
    out_dir = manifest_path.parent
    manifest = detail["manifest"]
    target_dir.mkdir(parents=True, exist_ok=True)
    copied: dict[str, Any] = {}

    def copy(rel: str, name: str | None = None) -> None:
        source = out_dir / rel
        if not source.is_file():
            return
        dest = target_dir / (name if name is not None else rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            try:
                os.chmod(dest, 0o644)
            except OSError:
                pass
            dest.unlink()
        shutil.copy2(source, dest)
        copied[dest.relative_to(target_dir).as_posix()] = {
            "bytes": dest.stat().st_size, "sha256": sha256_file(dest),
        }

    copy("model.glb")
    copy("manifest.json")
    copy(str(manifest["atlas"]["path"]))
    copy(str(manifest["mask_atlas"]["path"]))
    copy(str(manifest["atlas"]["path"]), "atlas.png")
    copy(str(manifest["mask_atlas"]["path"]), "mask_atlas.png")
    copy("events.json")
    for sound in manifest.get("sounds") or []:
        if isinstance(sound, dict) and sound.get("path"):
            copy(str(sound["path"]), str(sound["path"]))
    for items in (manifest.get("frames") or {}).values():
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            for pixel_kind in ("beauty", "mask"):
                pixel = item.get(pixel_kind)
                if isinstance(pixel, dict) and pixel.get("path"):
                    copy(str(pixel["path"]), str(pixel["path"]))
    copy("godot_sprite_report.json")
    copy("godot_glb_report.json")
    job_id = str(detail.get("job_id") or "")
    job_dir = Path(str(out_dir)).parents[2] / "jobs" / job_id if job_id else None
    if job_dir and job_dir.is_dir():
        for filename in ("blender_render_stdout.log", "blender_render_stderr.log"):
            source = job_dir / filename
            if source.is_file():
                shutil.copy2(source, target_dir / filename)
                copied[filename] = {"bytes": (target_dir / filename).stat().st_size, "sha256": sha256_file(target_dir / filename)}
    validation = rendering.validate_dual_export_bundle(
        target_dir, manifest,
        expected_asset_id=str(detail.get("asset_id") or ""),
        expected_source_version=str(detail.get("source_version") or ""),
        expected_action=str(detail.get("action") or ""),
        expected_glb_sha256=str((manifest.get("source_glb") or {}).get("sha256") or ""),
        expected_glb_bytes=int((manifest.get("source_glb") or {}).get("bytes") or 0),
        manifest_path=target_dir / "manifest.json",
    )
    if not validation.get("ok"):
        raise RuntimeError("copied evidence bundle failed dual validation: " + "; ".join(validation.get("errors") or []))
    return {
        "render_id": render_id, "manifest": manifest, "files": copied,
        "bundle_validation": {"ok": True, "checks": len(validation.get("checks") or [])},
        "manifest_anchor_sha256": str((detail.get("result") or {}).get("manifest_sha256") or ""),
    }


def render_summary(detail: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    manifest = bundle["manifest"]
    return {
        "render_id": bundle["render_id"],
        "source_version": manifest.get("source_version"),
        "action": manifest.get("action"),
        "static": manifest.get("static"),
        "source_glb": manifest.get("source_glb"),
        "dual_export": manifest.get("dual_export"),
        "profile": manifest.get("profile"),
        "atlas": manifest.get("atlas"),
        "mask_atlas": manifest.get("mask_atlas"),
        "mask_stats": manifest.get("mask_stats"),
        "quality_ok": bool((manifest.get("quality") or {}).get("ok")),
        "quality_checks": manifest.get("quality", {}).get("checks"),
        "godot_rule_version": (manifest.get("godot") or {}).get("rule_version"),
        "godot_version": (manifest.get("godot") or {}).get("godot_version"),
        "godot_ok": bool((manifest.get("godot") or {}).get("ok")),
        "godot_result": manifest.get("godot", {}).get("result"),
        "glb_godot_rule_version": (manifest.get("glb_godot") or {}).get("rule_version"),
        "glb_godot_version": (manifest.get("glb_godot") or {}).get("godot_version"),
        "glb_godot_ok": bool((manifest.get("glb_godot") or {}).get("ok")),
        "glb_godot_result": manifest.get("glb_godot", {}).get("result"),
        "artifacts": bundle["files"],
        "manifest_anchor_sha256": bundle.get("manifest_anchor_sha256"),
        "evidence_bundle_validation": bundle.get("bundle_validation"),
        "detail_state": detail.get("state"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    out_dir = Path(args.output).resolve().parent if args.output else Path("/tmp")
    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts = out_dir / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)
    before = read_only_hashes()
    payload: dict[str, Any] = {
        "ok": False,
        "environment": {
            "machine": os.uname().machine,
            "blender": version_line([BLENDER, "--version"]),
            "godot": version_line([GODOT, "--version"]),
        },
        "read_only_before": before,
        "cases": {},
    }
    with tempfile.TemporaryDirectory(prefix="was_r11_b8_probe_") as temp_dir_name:
        root = Path(temp_dir_name)
        settings = load_settings(
            repo_root=REPO, workspace_root=root / "workspace", api_token=TOKEN,
            blender_path=BLENDER, godot_path=GODOT,
        )
        db.init_db(settings)
        with TestClient(create_app(settings)) as client:
            # Static building: one direction, one frame, real GLB + atlas + mask + events + sound.
            imported = client.post(
                "/api/assets/import", params={"filename": "static.glb", "name": "B8 探针静态建筑", "kind": "building"},
                headers=AUTH, content=BASELINE_STATIC.read_bytes(),
            )
            assert imported.status_code == 200, imported.text
            static_id = imported.json()["asset"]["id"]
            timeline = client.put(f"/api/assets/{static_id}/versions/v0001/timeline", headers=AUTH, json={
                "action": "static", "events": [{"time_seconds": 0.0, "event_type": "step", "label": "静态落点", "sound_id": "sound.step"}],
            })
            assert timeline.status_code == 200, timeline.text
            created = client.post(f"/api/assets/{static_id}/renders", headers=AUTH, json={
                "source_version": "v0001", "action": "static", "fps": 1, "frame_size": 32,
                "supersample": 1, "loop": False, "mask_mode": "combined", "samples": 2,
            })
            assert created.status_code == 200, created.text
            static_render_id = created.json()["render"]["id"]
            done = wait_job(client, created.json()["job"]["id"], 150)
            assert done["state"] == "passed", done.get("error_message")
            static_detail = client.get(f"/api/renders/{static_render_id}", headers=AUTH).json()
            static_bundle = copy_bundle(client, static_render_id, artifacts / "static")
            payload["cases"]["static"] = render_summary(static_detail, static_bundle)
            assert static_bundle["manifest"]["static"] is True
            assert static_bundle["manifest"]["profile"]["frame_count"] == 1
            assert static_bundle["manifest"]["profile"]["direction_count"] == 1
            assert static_bundle["manifest"]["dual_export"]["complete"] is True
            dual_static = client.get(f"/api/renders/{static_render_id}/dual-export", headers=AUTH).json()
            assert dual_static.get("ok") is True, dual_static.get("errors")

            # Tamper/recovery evidence: broken copied GLB must fail closed and restore must re-open the same package.
            model_path = Path(str(static_detail["manifest_path"])).parent / "model.glb"
            original_model = model_path.read_bytes()
            os.chmod(model_path, 0o644)
            model_path.write_bytes(original_model + b"probe-tamper")
            bad_dual = client.get(f"/api/renders/{static_render_id}/dual-export", headers=AUTH).json()
            assert bad_dual.get("ok") is False, bad_dual
            model_path.write_bytes(original_model)
            restored_dual = client.get(f"/api/renders/{static_render_id}/dual-export", headers=AUTH).json()
            assert restored_dual.get("ok") is True, restored_dual.get("errors")
            payload["cases"]["static"]["tamper_recovery"] = {
                "before_ok": False,
                "tamper_error": bad_dual.get("errors"),
                "after_restore_ok": restored_dual.get("ok"),
            }

            # Dynamic mannequin: real 8 directions x 12 fps x 1 s = 96 base + 96 mask frames.
            imported = client.post(
                "/api/assets/import", params={"filename": "mannequin_rig.glb", "name": "B8 探针动态角色", "kind": "unit"},
                headers=AUTH, content=MANNEQUIN_RIG.read_bytes(),
            )
            assert imported.status_code == 200, imported.text
            dynamic_id = imported.json()["asset"]["id"]
            rig_job = client.post("/api/jobs", headers=AUTH, json={"type": "rig", "asset_id": dynamic_id, "params": {}})
            assert rig_job.status_code == 200, rig_job.text
            rigged = wait_job(client, rig_job.json()["id"], 180)
            assert rigged["state"] == "passed", rigged.get("error_message")
            rig_version = str(rigged["result"]["version"])
            if rigged["result"].get("candidate"):
                confirm = client.post(f"/api/assets/{dynamic_id}/versions/{rig_version}/confirm", headers=AUTH, json={"actor": "b8-probe", "reason": "确认动态双产物探针骨架"})
                assert confirm.status_code == 200, confirm.text
            action_job = client.post("/api/jobs", headers=AUTH, json={
                "type": "actions", "asset_id": dynamic_id,
                "params": {"actions": ["idle"], "action_policy": "only_missing"},
            })
            assert action_job.status_code == 200, action_job.text
            acted = wait_job(client, action_job.json()["id"], 150)
            assert acted["state"] == "passed", acted.get("error_message")
            dynamic_version = str(acted["result"]["version"])
            timeline = client.put(f"/api/assets/{dynamic_id}/versions/{dynamic_version}/timeline", headers=AUTH, json={
                "action": "idle", "events": [{"time_seconds": 0.5, "event_type": "footstep", "label": "落脚", "sound_id": "sound.step"}],
            })
            assert timeline.status_code == 200, timeline.text
            created = client.post(f"/api/assets/{dynamic_id}/renders", headers=AUTH, json={
                "source_version": dynamic_version, "action": "idle", "fps": 12, "frame_size": 64,
                "supersample": 1, "loop": True, "mask_mode": "z_band", "samples": 4,
            })
            assert created.status_code == 200, created.text
            dynamic_render_id = created.json()["render"]["id"]
            done = wait_job(client, created.json()["job"]["id"], 300)
            assert done["state"] == "passed", done.get("error_message")
            dynamic_detail = client.get(f"/api/renders/{dynamic_render_id}", headers=AUTH).json()
            dynamic_bundle = copy_bundle(client, dynamic_render_id, artifacts / "dynamic")
            payload["cases"]["dynamic"] = render_summary(dynamic_detail, dynamic_bundle)
            manifest = dynamic_bundle["manifest"]
            assert manifest["profile"]["fps"] == 12
            assert manifest["profile"]["frame_count"] == 12
            assert manifest["profile"]["direction_count"] == 8
            assert sum(len(items) for items in manifest["frames"].values()) == 96
            assert manifest["atlas"]["width"] == 12 * 64 and manifest["atlas"]["height"] == 8 * 64
            assert manifest["mask_atlas"]["width"] == 12 * 64 and manifest["mask_atlas"]["height"] == 8 * 64
            assert manifest["mask_stats"]["frames_with_forbidden_region"] >= 96
            assert manifest["mask_stats"]["frames_with_tintable_region"] >= 96
            assert manifest["godot"]["result"]["cells_checked"] == 96
            assert manifest["godot"]["result"]["team_colors_checked"] == 8
            assert manifest["godot"]["result"]["team_color_pixel_checks"]["ok"] is True
            assert manifest["glb_godot"]["ok"] is True
            assert manifest["glb_godot"]["result"]["coverage_complete"] is True
            dual_dynamic = client.get(f"/api/renders/{dynamic_render_id}/dual-export", headers=AUTH).json()
            assert dual_dynamic.get("ok") is True, dual_dynamic.get("errors")

    after = read_only_hashes()
    payload["read_only_after"] = after
    payload["read_only_unchanged"] = before == after
    payload["source_fixture_sha256"] = {name: item["sha256"] for name, item in before.items() if item["exists"]}
    payload["ok"] = bool(payload["read_only_unchanged"])
    output = Path(args.output) if args.output else out_dir / "probe.json"
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ROUND11_BATCH8_REAL_PROBE_OK" if payload["ok"] else "ROUND11_BATCH8_REAL_PROBE_FAILED", json.dumps({
        "ok": payload["ok"],
        "static_frames": payload["cases"]["static"]["profile"]["frame_count"],
        "dynamic_frames": int(payload["cases"]["dynamic"]["profile"]["frame_count"]) * int(payload["cases"]["dynamic"]["profile"]["direction_count"]),
        "dynamic_atlas": [payload["cases"]["dynamic"]["atlas"]["width"], payload["cases"]["dynamic"]["atlas"]["height"]],
        "dynamic_mask_atlas": [payload["cases"]["dynamic"]["mask_atlas"]["width"], payload["cases"]["dynamic"]["mask_atlas"]["height"]],
        "godot_rule": payload["cases"]["dynamic"]["godot_rule_version"],
        "glb_godot_rule": payload["cases"]["dynamic"]["glb_godot_rule_version"],
        "read_only_unchanged": payload["read_only_unchanged"],
    }, ensure_ascii=False))
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
