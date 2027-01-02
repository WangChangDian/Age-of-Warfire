from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import db, godot_sprite_verify, pipeline, rendering
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.godot_verify import GODOT_ANIMATION_VERIFY_RULE_VERSION

REPO = Path(__file__).resolve().parents[4]
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch8-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class Round11Batch8RenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r11_b8_")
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

    def import_glb(self, client: TestClient, path: Path, *, name: str, kind: str) -> dict:
        response = client.post(
            "/api/assets/import", params={"filename": path.name, "name": name, "kind": kind},
            headers=AUTH, content=path.read_bytes(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["asset"]

    def wait_job(self, client: TestClient, job_id: str, timeout: float = 300.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
            if job["state"] in {"passed", "failed", "interrupted", "cancelled"}:
                return job
            time.sleep(0.25)
        self.fail(f"job timeout: {job_id}")

    def file_sha(self, path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def render_frame_hashes(self, manifest: dict, out_dir: Path) -> dict[str, str]:
        result: dict[str, str] = {}
        for direction, items in (manifest.get("frames") or {}).items():
            for item in items:
                for kind in ("beauty", "mask"):
                    rel = (item.get(kind) or {}).get("path")
                    if rel:
                        result[f"{direction}/{kind}/{item.get('frame')}"] = self.file_sha(out_dir / rel)
        return result

    def test_dual_dynamic_96_frames_events_mask_team_colors_and_tamper(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, FIXTURES / "mannequin_rig.glb", name="B8 动态双产物", kind="unit")
            asset_id = asset["id"]
            initial = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            initial_versions = len(initial["versions"])
            rig = client.post("/api/jobs", headers=AUTH, json={"type": "rig", "asset_id": asset_id, "params": {}})
            self.assertEqual(rig.status_code, 200, rig.text)
            rigged = self.wait_job(client, rig.json()["id"], timeout=150)
            self.assertEqual(rigged["state"], "passed", rigged.get("error_message"))
            rig_version = str(rigged["result"]["version"])
            if rigged["result"].get("candidate"):
                confirmed = client.post(
                    f"/api/assets/{asset_id}/versions/{rig_version}/confirm", headers=AUTH,
                    json={"actor": "b8-test", "reason": "确认双产物动态基准骨架"},
                )
                self.assertEqual(confirmed.status_code, 200, confirmed.text)
            action_job = client.post("/api/jobs", headers=AUTH, json={
                "type": "actions", "asset_id": asset_id,
                "params": {"actions": ["idle"], "action_policy": "only_missing"},
            })
            self.assertEqual(action_job.status_code, 200, action_job.text)
            acted = self.wait_job(client, action_job.json()["id"], timeout=120)
            self.assertEqual(acted["state"], "passed", acted.get("error_message"))
            version = str(acted["result"]["version"])
            timeline = client.put(f"/api/assets/{asset_id}/versions/{version}/timeline", headers=AUTH, json={
                "action": "idle",
                "events": [{"time_seconds": 0.5, "event_type": "footstep", "label": "落脚", "sound_id": "sound.step"}],
            })
            self.assertEqual(timeline.status_code, 200, timeline.text)

            source_version = db.get_version(self.settings, asset_id, version)
            self.assertIsNotNone(source_version)
            source_glb = Path(str(source_version["glb_path"]))
            source_sha = self.file_sha(source_glb)
            before_versions = len(client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["versions"])
            body = {
                "source_version": version, "action": "idle", "fps": 12, "frame_size": 64,
                "supersample": 1, "loop": True, "mask_mode": "z_band", "samples": 4,
            }
            created = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=body)
            self.assertEqual(created.status_code, 200, created.text)
            payload = created.json()
            render_id, job_id = payload["render"]["id"], payload["job"]["id"]
            done = self.wait_job(client, job_id, timeout=300)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            result = done["result"]
            self.assertTrue(result.get("dual_export_ok"))
            self.assertTrue(result.get("model_glb_path"))
            self.assertTrue(result.get("godot_glb_report_path"))
            after_render_asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(len(after_render_asset["versions"]), before_versions)
            self.assertEqual(after_render_asset["latest_version"], version)

            detail = client.get(f"/api/renders/{render_id}", headers=AUTH).json()
            manifest = detail["manifest"]
            out_dir = Path(detail["manifest_path"]).parent
            model_path = out_dir / "model.glb"
            self.assertEqual(result.get("manifest_sha256"), self.file_sha(Path(detail["manifest_path"])))
            self.assertEqual(manifest["artifact_contract_version"], rendering.DUAL_EXPORT_CONTRACT_VERSION)
            self.assertTrue(manifest["dual_export"]["complete"])
            self.assertEqual(manifest["source_glb"]["version"], version)
            self.assertEqual(manifest["source_glb"]["sha256"], source_sha)
            self.assertEqual(self.file_sha(model_path), source_sha)
            self.assertEqual(model_path.stat().st_size, manifest["source_glb"]["bytes"])
            self.assertEqual(manifest["dual_export"]["source_glb_sha256"], source_sha)
            profile = manifest["profile"]
            self.assertFalse(manifest["static"])
            self.assertEqual(profile["fps"], 12)
            self.assertEqual(profile["frame_count"], 12)
            self.assertEqual(profile["direction_count"], 8)
            self.assertEqual(profile["directions"], ["N", "NE", "E", "SE", "S", "SW", "W", "NW"])
            self.assertAlmostEqual(float(profile["duration_seconds"]), 1.0, places=3)
            self.assertEqual(sum(len(items) for items in manifest["frames"].values()), 96)
            self.assertEqual(manifest["atlas"]["width"], 12 * 64)
            self.assertEqual(manifest["atlas"]["height"], 8 * 64)
            self.assertEqual(manifest["mask_atlas"]["width"], 12 * 64)
            self.assertEqual(manifest["mask_atlas"]["height"], 8 * 64)
            self.assertEqual(manifest["atlas"]["pivot"], manifest["mask_atlas"]["pivot"])
            self.assertEqual(manifest["atlas"]["frame_coords"], manifest["mask_atlas"]["frame_coords"])
            self.assertEqual(profile["pivot"], manifest["atlas"]["pivot"])
            self.assertEqual(profile["frame_coords"], manifest["atlas"]["frame_coords"])
            self.assertTrue(manifest["quality"]["ok"])
            failed_quality = [item["id"] for item in manifest["quality"]["checks"] if item["status"] != "pass"]
            self.assertEqual(failed_quality, [])
            self.assertGreaterEqual(manifest["mask_stats"]["frames_with_forbidden_region"], 96)
            self.assertGreaterEqual(manifest["mask_stats"]["frames_with_tintable_region"], 96)
            self.assertTrue(manifest["godot"]["ok"])
            self.assertEqual(manifest["godot"]["rule_version"], godot_sprite_verify.GODOT_SPRITE_VERIFY_RULE_VERSION)
            godot_result = manifest["godot"]["result"]
            self.assertEqual(godot_result["rule_version"], godot_sprite_verify.GODOT_SPRITE_VERIFY_RULE_VERSION)
            self.assertEqual(godot_result["cells_checked"], 96)
            self.assertEqual(godot_result["team_colors_checked"], 8)
            self.assertEqual(godot_result["mask"]["forbidden_frames"], 96)
            self.assertEqual(godot_result["mask"]["tintable_frames"], 96)
            self.assertTrue(godot_result["team_color_pixel_checks"]["ok"])
            self.assertEqual(len(godot_result["team_color_pixel_checks"]["colors"]), 8)
            for color_check in godot_result["team_color_pixel_checks"]["colors"]:
                self.assertTrue(color_check["ok"], color_check)
                self.assertGreater(color_check["tinted_changed"], 0, color_check)
                self.assertGreater(color_check["forbidden_total"], 0, color_check)
                self.assertEqual(color_check["forbidden_unchanged"], color_check["forbidden_total"])
            self.assertNotEqual(godot_result["shared_atlas_texture_instance_id"], 0)
            self.assertTrue(manifest["glb_godot"]["ok"])
            self.assertEqual(manifest["glb_godot"]["rule_version"], GODOT_ANIMATION_VERIFY_RULE_VERSION)
            self.assertEqual(manifest["glb_godot"]["source_glb_sha256"], source_sha)
            glb_result = manifest["glb_godot"]["result"]
            self.assertEqual(glb_result["rule_version"], GODOT_ANIMATION_VERIFY_RULE_VERSION)
            self.assertTrue(glb_result["coverage_complete"])
            self.assertIn("idle", glb_result["checked_clips"])

            dual = client.get(f"/api/renders/{render_id}/dual-export", headers=AUTH)
            self.assertEqual(dual.status_code, 200, dual.text)
            dual_body = dual.json()
            self.assertTrue(dual_body["ok"], dual_body.get("errors"))
            self.assertEqual(dual_body["source_glb"]["sha256"], source_sha)
            self.assertEqual(dual_body["manifest_sha256"], self.file_sha(Path(detail["manifest_path"])))
            for kind, expected_path in (
                ("manifest", Path(detail["manifest_path"])),
                ("glb", model_path),
                ("events", out_dir / "events.json"),
                ("sound", out_dir / manifest["sounds"][0]["path"]),
            ):
                url = f"/api/renders/{render_id}/file?kind={kind}"
                if kind == "sound":
                    url += f"&sound_id={manifest['sounds'][0]['id']}"
                response = client.get(url, headers=AUTH)
                self.assertEqual(response.status_code, 200, (kind, response.text))
                self.assertEqual(response.content, expected_path.read_bytes())

            # Sound/event-only edit must not rerender or rewrite any pixel/GLB bytes.
            frame_hashes = self.render_frame_hashes(manifest, out_dir)
            immutable = {
                "model": self.file_sha(model_path),
                "atlas": self.file_sha(out_dir / manifest["atlas"]["path"]),
                "mask_atlas": self.file_sha(out_dir / manifest["mask_atlas"]["path"]),
            }
            with patch.object(pipeline, "_run_blender_adapter", side_effect=AssertionError("timeline update must not invoke Blender")):
                updated = client.put(f"/api/assets/{asset_id}/versions/{version}/timeline", headers=AUTH, json={
                    "action": "idle",
                    "events": [{"time_seconds": 0.5, "event_type": "footstep", "label": "落脚重音", "sound_id": "sound.hit_metal"}],
                })
            self.assertEqual(updated.status_code, 200, updated.text)
            self.assertEqual(updated.json()["synced_renders"], 1)
            after = client.get(f"/api/renders/{render_id}", headers=AUTH).json()["manifest"]
            self.assertEqual(self.file_sha(model_path), immutable["model"])
            self.assertEqual(self.file_sha(out_dir / after["atlas"]["path"]), immutable["atlas"])
            self.assertEqual(self.file_sha(out_dir / after["mask_atlas"]["path"]), immutable["mask_atlas"])
            self.assertEqual(self.render_frame_hashes(after, out_dir), frame_hashes)
            self.assertEqual(after["events"][0]["sound_id"], "sound.hit_metal")
            self.assertTrue(after["godot"]["ok"])
            self.assertTrue(client.get(f"/api/renders/{render_id}/dual-export", headers=AUTH).json()["ok"])

            # Tampered model/report/manifest must fail closed on package verification.
            manifest_path = Path(detail["manifest_path"])
            glb_report_path = out_dir / "godot_glb_report.json"
            sprite_report_path = out_dir / "godot_sprite_report.json"
            tamper_targets = [model_path, glb_report_path, sprite_report_path]
            for target in tamper_targets:
                original = target.read_bytes()
                os.chmod(target, 0o644)
                target.write_bytes(original + b"tampered")
                bad = client.get(f"/api/renders/{render_id}/dual-export", headers=AUTH)
                self.assertEqual(bad.status_code, 200, bad.text)
                self.assertFalse(bad.json()["ok"], target.name)
                if target == model_path:
                    self.assertEqual(client.get(f"/api/renders/{render_id}/file?kind=glb", headers=AUTH).status_code, 409)
                target.write_bytes(original)
            original_manifest = manifest_path.read_bytes()
            tampered_manifest = json.loads(original_manifest.decode("utf-8"))
            tampered_manifest["dual_export"]["complete"] = False
            manifest_path.write_text(json.dumps(tampered_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            self.assertFalse(client.get(f"/api/renders/{render_id}/dual-export", headers=AUTH).json()["ok"])
            manifest_path.write_bytes(original_manifest)
            self.assertTrue(client.get(f"/api/renders/{render_id}/dual-export", headers=AUTH).json()["ok"])
            # Even a minimised, structurally valid manifest edit must be caught
            # by the server-side digest anchor stored in the render record.
            anchored_manifest = json.loads(original_manifest.decode("utf-8"))
            anchored_manifest["render_parameters"]["samples"] = 999
            manifest_path.write_text(json.dumps(anchored_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            anchored_bad = client.get(f"/api/renders/{render_id}/dual-export", headers=AUTH).json()
            self.assertFalse(anchored_bad["ok"])
            self.assertIn("manifest_anchor_mismatch", anchored_bad.get("errors") or [])
            manifest_path.write_bytes(original_manifest)
            self.assertTrue(client.get(f"/api/renders/{render_id}/dual-export", headers=AUTH).json()["ok"])

    def test_static_single_frame_failure_retry_mask_rollback_and_cache_tamper(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="B8 静态双产物", kind="building")
            asset_id = asset["id"]
            before_asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            before_versions = len(before_asset["versions"])
            source_glb = Path(str(db.get_version(self.settings, asset_id, "v0001")["glb_path"]))
            source_sha = self.file_sha(source_glb)
            body = {"frame_size": 32, "supersample": 1, "samples": 2}
            created = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=body)
            self.assertEqual(created.status_code, 200, created.text)
            first_payload = created.json()
            first_id, first_job = first_payload["render"]["id"], first_payload["job"]["id"]
            first_done = self.wait_job(client, first_job, timeout=120)
            self.assertEqual(first_done["state"], "passed", first_done.get("error_message"))
            detail = client.get(f"/api/renders/{first_id}", headers=AUTH).json()
            manifest = detail["manifest"]
            out_dir = Path(detail["manifest_path"]).parent
            model_path = out_dir / "model.glb"
            self.assertEqual(first_done["result"].get("manifest_sha256"), self.file_sha(Path(detail["manifest_path"])))
            self.assertTrue(manifest["static"])
            self.assertEqual(manifest["profile"]["fps"], 1)
            self.assertEqual(manifest["profile"]["frame_count"], 1)
            self.assertEqual(manifest["profile"]["direction_count"], 1)
            self.assertEqual(manifest["profile"]["directions"], ["S"])
            self.assertEqual(sum(len(items) for items in manifest["frames"].values()), 1)
            self.assertEqual(manifest["atlas"]["width"], 32)
            self.assertEqual(manifest["atlas"]["height"], 32)
            self.assertEqual(self.file_sha(model_path), source_sha)
            self.assertTrue(manifest["dual_export"]["complete"])
            self.assertEqual(manifest["glb_godot"]["result"]["mode"], "static")
            self.assertTrue(manifest["glb_godot"]["ok"])
            self.assertEqual(manifest["godot"]["result"]["cells_checked"], 1)
            self.assertTrue(manifest["godot"]["result"]["team_color_pixel_checks"]["ok"])
            self.assertEqual(len(client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["versions"]), before_versions)
            self.assertEqual(client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["latest_version"], before_asset["latest_version"])
            self.assertEqual(self.file_sha(source_glb), source_sha)

            # A mask edit that removes the tintable region must fail the strict dual quality gate and roll back.
            manifest_path = Path(detail["manifest_path"])
            mask_rel = manifest["frames"]["S"][0]["mask"]["path"]
            original_mask_bytes = (out_dir / mask_rel).read_bytes()
            original_manifest_bytes = manifest_path.read_bytes()
            original_atlas_bytes = (out_dir / manifest["atlas"]["path"]).read_bytes()
            original_model_bytes = model_path.read_bytes()
            mask_img = Image.open(io.BytesIO(original_mask_bytes)).convert("RGBA")
            px = mask_img.load()
            for y in range(mask_img.height):
                for x in range(mask_img.width):
                    r, g, b, a = px[x, y]
                    if a > 0:
                        px[x, y] = (0, 0, 0, a)
            buf = io.BytesIO(); mask_img.save(buf, format="PNG")
            rejected = client.put(f"/api/renders/{first_id}/mask", headers=AUTH, json={
                "direction": "S", "frame": 0, "mask_png_base64": base64.b64encode(buf.getvalue()).decode(),
            })
            self.assertEqual(rejected.status_code, 409, rejected.text)
            self.assertEqual(manifest_path.read_bytes(), original_manifest_bytes)
            self.assertEqual((out_dir / mask_rel).read_bytes(), original_mask_bytes)
            self.assertEqual((out_dir / manifest["atlas"]["path"]).read_bytes(), original_atlas_bytes)
            self.assertEqual(model_path.read_bytes(), original_model_bytes)
            self.assertEqual(client.get(f"/api/renders/{first_id}", headers=AUTH).json()["state"], "passed")
            self.assertTrue(client.get(f"/api/renders/{first_id}/dual-export", headers=AUTH).json()["ok"])

            # Inject a failure in the independent GLB Godot gate: GLB version/latest/bytes stay intact;
            # retry must reuse Blender render/pack/atlas Godot and only rerun the failed GLB gate.
            second_body = {**body, "frame_size": 64}
            original_blender = pipeline._run_blender_adapter
            original_verify_glb = pipeline.verify_glb
            counts = {"blender": 0, "glb_verify": 0, "failed_once": False}

            def counting_blender(*args, **kwargs):
                counts["blender"] += 1
                return original_blender(*args, **kwargs)

            def flaky_verify_glb(*args, **kwargs):
                counts["glb_verify"] += 1
                if not counts["failed_once"]:
                    counts["failed_once"] = True
                    return {"ok": False, "errors": ["forced dual GLB gate failure"], "godot_result": {}}
                return original_verify_glb(*args, **kwargs)

            with patch.object(pipeline, "_run_blender_adapter", side_effect=counting_blender), \
                 patch.object(pipeline, "verify_glb", side_effect=flaky_verify_glb):
                second = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=second_body)
                self.assertEqual(second.status_code, 200, second.text)
                second_payload = second.json()
                second_id = second_payload["render"]["id"]
                failed = self.wait_job(client, second_payload["job"]["id"], timeout=120)
                self.assertEqual(failed["state"], "failed")
                self.assertIn("forced dual GLB gate failure", failed.get("error_message") or "")
                failed_dir = self.workspace / "renders" / asset_id / second_id
                self.assertFalse((failed_dir / "model.glb").exists(), "failed GLB gate must not leave model.glb")
                after_fail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                self.assertEqual(len(after_fail["versions"]), before_versions)
                self.assertEqual(after_fail["latest_version"], before_asset["latest_version"])
                self.assertEqual(self.file_sha(source_glb), source_sha)
                self.assertEqual(counts["blender"], 1)
                retried = client.post(f"/api/renders/{second_id}/retry", headers=AUTH)
                self.assertEqual(retried.status_code, 200, retried.text)
                recovered = self.wait_job(client, second_payload["job"]["id"], timeout=120)
                self.assertEqual(recovered["state"], "passed", recovered.get("error_message"))
            self.assertEqual(counts["blender"], 1, "retry must not rerun Blender render/atlas steps")
            self.assertEqual(counts["glb_verify"], 2, "retry must only rerun failed GLB Godot gate")
            recovered_detail = client.get(f"/api/renders/{second_id}", headers=AUTH).json()
            self.assertTrue(recovered_detail["manifest"]["dual_export"]["complete"])
            self.assertTrue(recovered_detail["manifest"]["glb_godot"]["ok"])
            self.assertTrue(client.get(f"/api/renders/{second_id}/dual-export", headers=AUTH).json()["ok"])
            after_recover = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(len(after_recover["versions"]), before_versions)
            self.assertEqual(after_recover["latest_version"], before_asset["latest_version"])

            # Tampered cache artifact must be rejected and rerendered, never silently reused.
            os.chmod(model_path, 0o644)
            model_path.write_bytes(model_path.read_bytes() + b"tampered-cache")
            third = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=body)
            self.assertEqual(third.status_code, 200, third.text)
            third_payload = third.json()
            third_done = self.wait_job(client, third_payload["job"]["id"], timeout=120)
            self.assertEqual(third_done["state"], "passed", third_done.get("error_message"))
            self.assertFalse(third_done["result"].get("cache_hit"))
            self.assertNotEqual(third_payload["render"]["id"], first_id)
            rejected_old = client.get(f"/api/renders/{first_id}", headers=AUTH).json()
            self.assertEqual(rejected_old["state"], "failed")
            self.assertIn("render_cache_rejected", rejected_old.get("error_message") or "")
            third_detail = client.get(f"/api/renders/{third_payload['render']['id']}", headers=AUTH).json()
            self.assertTrue(third_detail["manifest"]["dual_export"]["complete"])
            self.assertEqual(self.file_sha(Path(third_done["result"]["model_glb_path"])), source_sha)
            self.assertEqual(len(client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["versions"]), before_versions)

            # A structurally valid but unauthorised manifest cache edit must
            # also be rejected and re-rendered instead of silently reused.
            third_manifest_path = Path(third_detail["manifest_path"])
            third_manifest_bytes = third_manifest_path.read_bytes()
            third_manifest = json.loads(third_manifest_bytes.decode("utf-8"))
            third_manifest["render_parameters"]["samples"] = 999
            third_manifest_path.write_text(json.dumps(third_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            fourth = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=body)
            self.assertEqual(fourth.status_code, 200, fourth.text)
            fourth_payload = fourth.json()
            fourth_done = self.wait_job(client, fourth_payload["job"]["id"], timeout=120)
            self.assertEqual(fourth_done["state"], "passed", fourth_done.get("error_message"))
            self.assertFalse(fourth_done["result"].get("cache_hit"))
            self.assertNotEqual(fourth_payload["render"]["id"], third_payload["render"]["id"])
            rejected_manifest_cache = client.get(f"/api/renders/{third_payload['render']['id']}", headers=AUTH).json()
            self.assertEqual(rejected_manifest_cache["state"], "failed")
            self.assertIn("manifest_anchor_mismatch", rejected_manifest_cache.get("error_message") or "")


if __name__ == "__main__":
    unittest.main()
