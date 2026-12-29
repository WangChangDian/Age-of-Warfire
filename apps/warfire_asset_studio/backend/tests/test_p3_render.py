from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import shutil
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import db, godot_sprite_verify, pipeline, render_events, rendering
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings

REPO = Path(__file__).resolve().parents[4]
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
TOKEN = "was-p3-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class P3RenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_p3_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO, workspace_root=self.workspace, api_token=TOKEN,
            blender_path=BLENDER, godot_path=GODOT,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def client(self):
        return TestClient(create_app(self.settings))

    def import_glb(self, client: TestClient, path: Path, *, name: str, kind: str) -> dict:
        response = client.post(
            "/api/assets/import",
            params={"filename": path.name, "name": name, "kind": kind},
            headers=AUTH, content=path.read_bytes(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["asset"]

    def wait_job(self, client: TestClient, job_id: str, timeout: float = 240.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
            if job["state"] in {"passed", "failed", "interrupted", "cancelled"}:
                return job
            time.sleep(0.25)
        self.fail(f"job timeout: {job_id}")

    def write_p3_fixture(
        self,
        directory: Path,
        *,
        columns: int,
        fps: int,
        duration: float,
        loop: bool,
        frame_size: int = 48,
        action: str = "idle",
    ) -> Path:
        """Create a minimal real image/atlas fixture consumed by Godot acceptance."""
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "atlases").mkdir(exist_ok=True)
        atlas = Image.new("RGBA", (columns * frame_size, frame_size), (0, 0, 0, 0))
        mask = Image.new("RGBA", (columns * frame_size, frame_size), (0, 0, 0, 0))
        atlas_draw = ImageDraw.Draw(atlas)
        mask_draw = ImageDraw.Draw(mask)
        pad = max(4, frame_size // 5)
        for col in range(columns):
            left = col * frame_size + pad + (col % 3)
            right = (col + 1) * frame_size - pad - 2
            top = pad + (col % 2)
            bottom = frame_size - pad
            atlas_draw.rectangle((left, top, right, bottom), fill=(165 + (col % 5) * 8, 82, 48, 255))
            mask_draw.rectangle((left, top, right, bottom), fill=(128, 128, 128, 255))
        atlas_path = directory / "atlases" / f"{action}_atlas.png"
        mask_path = directory / "atlases" / f"{action}_mask_atlas.png"
        atlas.save(atlas_path, format="PNG")
        mask.save(mask_path, format="PNG")
        manifest = {
            "schema_version": 1,
            "render_id": "render_fixture",
            "asset_id": "asset_fixture",
            "source_version": "v1",
            "operation": "sprite_render",
            "created_at": "2026-01-01T00:00:00Z",
            "action": action,
            "static": False,
            "profile": {
                "packer": rendering.PACKER_VERSION,
                "fps": fps,
                "loop": loop,
                "duration_seconds": duration,
                "frame_size": frame_size,
                "frame_count": columns,
                "direction_count": 1,
                "directions": ["S"],
                "anchor": {"x": frame_size // 2, "y": frame_size - 8, "space": "pixels", "shared": True},
            },
            "atlas": {
                "path": f"atlases/{action}_atlas.png",
                "sha256": rendering.sha256_file(atlas_path),
                "bytes": atlas_path.stat().st_size,
                "width": columns * frame_size,
                "height": frame_size,
                "cell": frame_size,
                "columns": columns,
                "rows": 1,
            },
            "mask_atlas": {
                "path": f"atlases/{action}_mask_atlas.png",
                "sha256": rendering.sha256_file(mask_path),
                "bytes": mask_path.stat().st_size,
                "width": columns * frame_size,
                "height": frame_size,
                "cell": frame_size,
                "columns": columns,
                "rows": 1,
            },
            "frames": {"S": []},
            "quality": {"ok": True, "checks": []},
        }
        manifest_path = directory / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return manifest_path

    def test_static_building_single_frame_and_failed_gate_retries_without_rerender(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="P3 静态建筑", kind="building")
            asset_id = asset["id"]
            created = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json={"frame_size": 64, "supersample": 1, "samples": 2})
            self.assertEqual(created.status_code, 200, created.text)
            render_id = created.json()["render"]["id"]
            job_id = created.json()["job"]["id"]
            done = self.wait_job(client, job_id, timeout=90)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            detail = client.get(f"/api/renders/{render_id}", headers=AUTH).json()
            self.assertEqual(detail["state"], "passed")
            manifest = detail["manifest"]
            self.assertTrue(manifest["static"])
            self.assertEqual(manifest["profile"]["frame_count"], 1)
            self.assertEqual(manifest["profile"]["direction_count"], 1)
            self.assertEqual(manifest["atlas"]["width"], 64)
            self.assertEqual(manifest["atlas"]["height"], 64)
            self.assertTrue(manifest["quality"]["ok"])
            self.assertTrue(manifest["godot"]["ok"])
            atlas = client.get(f"/api/renders/{render_id}/file?kind=atlas", headers=AUTH)
            self.assertEqual(atlas.status_code, 200)
            self.assertEqual(atlas.content[:8], b"\x89PNG\r\n\x1a\n")

            # Inject a failure only in the Godot gate; retry must reuse raw render + packed atlas.
            original_verify = pipeline.verify_sprite_atlas
            original_blender = pipeline._run_blender_adapter
            original_pack = rendering.pack_sprites
            counts = {"blender": 0, "pack": 0, "godot": 0, "failed_once": False}
            def flaky_blender(*args, **kwargs):
                counts["blender"] += 1
                return original_blender(*args, **kwargs)
            def flaky_pack(*args, **kwargs):
                counts["pack"] += 1
                return original_pack(*args, **kwargs)
            def flaky_godot(*args, **kwargs):
                counts["godot"] += 1
                if not counts["failed_once"]:
                    counts["failed_once"] = True
                    return {"ok": False, "errors": ["模拟图集验收失败"], "godot_result": {}}
                return original_verify(*args, **kwargs)
            with patch.object(pipeline, "_run_blender_adapter", side_effect=flaky_blender), \
                 patch.object(rendering, "pack_sprites", side_effect=flaky_pack), \
                 patch.object(pipeline, "verify_sprite_atlas", side_effect=flaky_godot):
                second = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json={"frame_size": 48, "supersample": 1, "samples": 2}).json()
                failed = self.wait_job(client, second["job"]["id"], timeout=60)
                self.assertEqual(failed["state"], "failed")
                self.assertIn("模拟图集验收失败", failed["error_message"])
                failed_detail = client.get(f"/api/renders/{second['render']['id']}", headers=AUTH).json()
                self.assertEqual(failed_detail["state"], "failed")
                retried = client.post(f"/api/renders/{second['render']['id']}/retry", headers=AUTH)
                self.assertEqual(retried.status_code, 200, retried.text)
                passed = self.wait_job(client, second["job"]["id"], timeout=60)
                self.assertEqual(passed["state"], "passed", passed.get("error_message"))
            self.assertEqual(counts["blender"], 1, "retry must not re-run Blender render")
            self.assertEqual(counts["pack"], 1, "retry must not repack atlas")
            self.assertEqual(counts["godot"], 2, "retry only re-runs failed Godot gate")
            retried_detail = client.get(f"/api/renders/{second['render']['id']}", headers=AUTH).json()
            self.assertEqual(retried_detail["state"], "passed")
            self.assertTrue(retried_detail["manifest"]["godot"]["ok"])

    def test_timeline_and_mask_edit_staging_godot_reverify_and_rollback(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="P3 编辑回滚建筑", kind="building")
            asset_id = asset["id"]
            created = client.post(
                f"/api/assets/{asset_id}/renders", headers=AUTH,
                json={"frame_size": 32, "supersample": 1, "samples": 2},
            )
            self.assertEqual(created.status_code, 200, created.text)
            payload = created.json()
            render_id = payload["render"]["id"]
            done = self.wait_job(client, payload["job"]["id"], timeout=90)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            detail = client.get(f"/api/renders/{render_id}", headers=AUTH).json()
            manifest = detail["manifest"]
            version = detail["source_version"]
            manifest_path = Path(detail["manifest_path"])
            out_dir = manifest_path.parent
            events_path = out_dir / "events.json"
            mask_frame_rel = manifest["frames"]["S"][0]["mask"]["path"]
            mask_frame_path = out_dir / mask_frame_rel
            mask_atlas_path = out_dir / manifest["mask_atlas"]["path"]
            snapshot = {
                "manifest": manifest_path.read_bytes(),
                "events": events_path.read_bytes(),
                "mask_frame": mask_frame_path.read_bytes(),
                "mask_atlas": mask_atlas_path.read_bytes(),
            }

            def assert_unchanged() -> None:
                self.assertEqual(manifest_path.read_bytes(), snapshot["manifest"])
                self.assertEqual(events_path.read_bytes(), snapshot["events"])
                self.assertEqual(mask_frame_path.read_bytes(), snapshot["mask_frame"])
                self.assertEqual(mask_atlas_path.read_bytes(), snapshot["mask_atlas"])
                leftovers = [p.name for p in out_dir.parent.iterdir() if p.name.startswith(f".{out_dir.name}.")]
                self.assertEqual(leftovers, [])

            # 1) Timeline update must re-run Godot; failure rolls back DB + files.
            with patch.object(
                godot_sprite_verify,
                "reverify_render_after_edit",
                return_value={
                    "ok": False, "quality": {"ok": True}, "timeline_validation": {"ok": True},
                    "godot": {"ok": False, "errors": ["forced timeline godot failure"]},
                    "errors": ["forced timeline godot failure"],
                },
            ):
                failed_timeline = client.put(
                    f"/api/assets/{asset_id}/versions/{version}/timeline", headers=AUTH,
                    json={"action": "static", "events": [{"time_seconds": 0.0, "event_type": "step", "sound_id": "sound.step"}]},
                )
            self.assertEqual(failed_timeline.status_code, 409, failed_timeline.text)
            self.assertEqual(failed_timeline.json()["detail"]["code"], "render_timeline_godot_failed")
            assert_unchanged()
            self.assertEqual(db.list_timeline_events(self.settings, asset_id, version, "static"), [])

            original_mask_bytes = snapshot["mask_frame"]
            original_mask_png = Image.open(mask_frame_path).convert("RGBA")
            buf = io.BytesIO()
            original_mask_png.save(buf, format="PNG")
            mask_b64 = base64.b64encode(buf.getvalue()).decode()

            # 2) Mask edit must validate/Godot in staging; failure leaves original intact.
            with patch.object(
                godot_sprite_verify,
                "reverify_render_after_edit",
                return_value={
                    "ok": False, "quality": {"ok": True}, "timeline_validation": {"ok": True},
                    "godot": {"ok": False, "errors": ["forced mask godot failure"]},
                    "errors": ["forced mask godot failure"],
                },
            ):
                failed_mask = client.put(
                    f"/api/renders/{render_id}/mask", headers=AUTH,
                    json={"direction": "S", "frame": 0, "mask_png_base64": mask_b64},
                )
            self.assertEqual(failed_mask.status_code, 409, failed_mask.text)
            self.assertEqual(failed_mask.json()["detail"]["code"], "mask_edit_godot_verify_failed")
            assert_unchanged()
            self.assertEqual(mask_frame_path.read_bytes(), original_mask_bytes)

            # 3) Real successful mask edit atomically commits and updates Godot/audit.
            edited = Image.open(mask_frame_path).convert("RGBA")
            px = edited.load()
            for y in range(edited.height):
                for x in range(edited.width):
                    if px[x, y][3] > 0:
                        px[x, y] = (96, 96, 96, px[x, y][3])
                        break
                else:
                    continue
                break
            buf = io.BytesIO()
            edited.save(buf, format="PNG")
            ok_mask = client.put(
                f"/api/renders/{render_id}/mask", headers=AUTH,
                json={"direction": "S", "frame": 0, "mask_png_base64": base64.b64encode(buf.getvalue()).decode()},
            )
            self.assertEqual(ok_mask.status_code, 200, ok_mask.text)
            final_detail = client.get(f"/api/renders/{render_id}", headers=AUTH).json()
            final_manifest = final_detail["manifest"]
            self.assertIn("S/0", final_manifest["mask_overrides"])
            self.assertTrue(final_manifest["quality"]["ok"])
            self.assertTrue(final_manifest["godot"]["ok"])
            self.assertTrue((out_dir / str(final_manifest["godot"]["report"])).is_file())
            self.assertNotEqual(final_manifest["frames"]["S"][0]["mask"]["sha256"], manifest["frames"]["S"][0]["mask"]["sha256"])
            self.assertEqual(final_manifest["atlas"]["sha256"], manifest["atlas"]["sha256"])
            self.assertEqual(final_detail["report_path"], str(out_dir / "godot_sprite_report.json"))
            audit_lines = [
                json.loads(line) for line in (out_dir / "edit_audit.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertTrue(any(item.get("kind") == "mask_edit" and item.get("status") == "failed" for item in audit_lines))
            self.assertTrue(any(item.get("kind") == "mask_edit" and item.get("status") == "passed" for item in audit_lines))
            self.assertTrue(any(item.get("kind") == "timeline_update" and item.get("status") == "failed" for item in audit_lines))
            leftovers = [p.name for p in out_dir.parent.iterdir() if p.name.startswith(f".{out_dir.name}.")]
            self.assertEqual(leftovers, [])

    def test_render_cache_rejects_tampered_quality_godot_atlas_and_rerenders(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="渲染缓存门禁件", kind="building")
            asset_id = asset["id"]
            body = {"frame_size": 32, "supersample": 1, "samples": 2}
            first = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=body)
            self.assertEqual(first.status_code, 200, first.text)
            first_payload = first.json()
            first_job = self.wait_job(client, first_payload["job"]["id"], timeout=90)
            self.assertEqual(first_job["state"], "passed", first_job.get("error_message"))
            first_result = first_job["result"]
            first_render_id = first_result["render_id"]
            manifest_path = Path(first_result["manifest_path"])
            atlas_path = Path(first_result["atlas_path"])
            tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
            tampered["quality"] = {"ok": False, "errors": ["simulated quality failure"], "checks": []}
            tampered["godot"] = {"ok": False, "errors": ["simulated godot failure"], "result": {}}
            manifest_path.write_text(json.dumps(tampered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            atlas_path.write_bytes(b"corrupted-atlas-not-png")

            second = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=body)
            self.assertEqual(second.status_code, 200, second.text)
            second_job = self.wait_job(client, second.json()["job"]["id"], timeout=90)
            self.assertEqual(second_job["state"], "passed", second_job.get("error_message"))
            second_result = second_job["result"]
            self.assertFalse(second_result.get("cache_hit"), "tampered render cache must never hit")
            self.assertNotEqual(second_result["render_id"], first_render_id)
            self.assertTrue(second_result["quality_ok"])
            self.assertTrue(second_result["godot_ok"])
            fresh_manifest = json.loads(Path(second_result["manifest_path"]).read_text(encoding="utf-8"))
            self.assertTrue(fresh_manifest["quality"]["ok"])
            self.assertTrue(fresh_manifest["godot"]["ok"])
            self.assertEqual(Path(second_result["atlas_path"]).read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            first_after = client.get(f"/api/renders/{first_render_id}", headers=AUTH).json()
            self.assertEqual(first_after["state"], "failed")
            self.assertIn("render_cache_rejected", first_after.get("error_message") or "")

    def test_dynamic_idle_12fps_8dir_96_frames_mask_edit_timeline_and_cache(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, FIXTURES / "mannequin_rig.glb", name="P3 动态单位", kind="unit")
            asset_id = asset["id"]
            rig_created = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {}},
            )
            self.assertEqual(rig_created.status_code, 200, rig_created.text)
            rigged = self.wait_job(client, rig_created.json()["id"], timeout=120)
            self.assertEqual(rigged["state"], "passed", rigged.get("error_message"))
            rig_version = str(rigged["result"]["version"])
            if rigged["result"].get("candidate"):
                confirmed = client.post(
                    f"/api/assets/{asset_id}/versions/{rig_version}/confirm", headers=AUTH,
                    json={"actor": "p3-test", "reason": "确认估算 rest 后追加 idle"},
                )
                self.assertEqual(confirmed.status_code, 200, confirmed.text)
            # Add a real 1-second idle clip with the existing action pipeline.
            action_job = client.post("/api/jobs", headers=AUTH, json={
                "type": "actions", "asset_id": asset_id, "params": {"actions": ["idle"], "action_policy": "only_missing"},
            }).json()
            acted = self.wait_job(client, action_job["id"], timeout=90)
            self.assertEqual(acted["state"], "passed", acted.get("error_message"))
            version = acted["result"]["version"]
            timeline = client.put(f"/api/assets/{asset_id}/versions/{version}/timeline", headers=AUTH, json={
                "action": "idle",
                "events": [{"time_seconds": 0.5, "event_type": "footstep", "label": "落脚", "sound_id": "sound.step"}],
            })
            self.assertEqual(timeline.status_code, 200, timeline.text)
            created = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json={
                "source_version": version, "action": "idle", "fps": 12, "frame_size": 64,
                "supersample": 1, "loop": True, "mask_mode": "z_band", "samples": 4,
            })
            self.assertEqual(created.status_code, 200, created.text)
            payload = created.json()
            render_id = payload["render"]["id"]
            job_id = payload["job"]["id"]
            done = self.wait_job(client, job_id, timeout=240)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            detail = client.get(f"/api/renders/{render_id}", headers=AUTH).json()
            manifest = detail["manifest"]
            self.assertFalse(manifest["static"])
            self.assertEqual(manifest["profile"]["fps"], 12)
            self.assertEqual(manifest["profile"]["frame_count"], 12)
            self.assertEqual(manifest["profile"]["direction_count"], 8)
            self.assertEqual(sum(len(v) for v in manifest["frames"].values()), 96)
            self.assertEqual(manifest["atlas"]["width"], 12 * 64)
            self.assertEqual(manifest["atlas"]["height"], 8 * 64)
            self.assertEqual(manifest["mask_atlas"]["width"], 12 * 64)
            self.assertEqual(manifest["mask_atlas"]["height"], 8 * 64)
            self.assertTrue(manifest["quality"]["ok"])
            self.assertTrue(manifest["godot"]["ok"])
            self.assertEqual(manifest["godot"]["result"]["cells_checked"], 96)
            self.assertEqual(manifest["godot"]["result"]["team_colors_checked"], 8)
            self.assertEqual(manifest["events"][0]["event_type"], "footstep")
            self.assertEqual(manifest["events_manifest"], "events.json")
            self.assertTrue(manifest.get("sounds"))
            sound_rel = manifest["sounds"][0]["path"]
            self.assertTrue((self.workspace / "renders" / asset_id / render_id / sound_rel).is_file())
            original_atlas_sha = manifest["atlas"]["sha256"]
            original_mask_sha = manifest["mask_atlas"]["sha256"]
            original_mask_frame_sha = manifest["frames"]["SE"][0]["mask"]["sha256"]

            # Invalid mask dimensions are rejected by the API.
            tiny = Image.new("RGBA", (8, 8), (255, 255, 255, 255))
            buf = io.BytesIO(); tiny.save(buf, format="PNG")
            bad = client.put(f"/api/renders/{render_id}/mask", headers=AUTH, json={
                "direction": "SE", "frame": 0, "mask_png_base64": base64.b64encode(buf.getvalue()).decode(),
            })
            self.assertEqual(bad.status_code, 400)

            # Edit a real mask frame: paint opaque white on covered pixels, preserve silhouette alpha.
            original_mask = Image.open(self.workspace / "renders" / asset_id / render_id / manifest["frames"]["SE"][0]["mask"]["path"]).convert("RGBA")
            edited = original_mask.copy()
            px = edited.load()
            changed = 0
            for y in range(edited.height):
                for x in range(edited.width):
                    r, g, b, a = px[x, y]
                    if a > 0 and changed < 12:
                        px[x, y] = (128, 128, 128, a)
                        changed += 1
            self.assertGreater(changed, 0)
            out = io.BytesIO(); edited.save(out, format="PNG")
            edit_resp = client.put(f"/api/renders/{render_id}/mask", headers=AUTH, json={
                "direction": "SE", "frame": 0,
                "mask_png_base64": "data:image/png;base64," + base64.b64encode(out.getvalue()).decode(),
            })
            self.assertEqual(edit_resp.status_code, 200, edit_resp.text)
            edited_detail = client.get(f"/api/renders/{render_id}", headers=AUTH).json()
            edited_manifest = edited_detail["manifest"]
            self.assertIn("SE/0", edited_manifest["mask_overrides"])
            self.assertNotEqual(edited_manifest["frames"]["SE"][0]["mask"]["sha256"], original_mask_frame_sha)
            self.assertNotEqual(edited_manifest["mask_atlas"]["sha256"], original_mask_sha)
            self.assertEqual(edited_manifest["atlas"]["sha256"], original_atlas_sha, "mask edit must not touch beauty atlas")
            self.assertTrue(edited_manifest["quality"]["ok"])

            # Mask edits must be able to re-run the full Godot import/playback gate.
            manifest_file = self.workspace / "renders" / asset_id / render_id / "manifest.json"
            reverified = godot_sprite_verify.reverify_render_after_mask_edit(
                self.settings, manifest_path=manifest_file
            )
            self.assertTrue(reverified["ok"], reverified.get("errors"))
            self.assertTrue(reverified["quality"]["ok"])
            self.assertTrue(reverified["godot"]["ok"])
            persisted_after_reverify = json.loads(manifest_file.read_text(encoding="utf-8"))
            self.assertTrue(persisted_after_reverify["godot"]["ok"])
            self.assertEqual(
                persisted_after_reverify["godot"]["result"]["cells_checked"],
                96,
            )

            # Changing only sound/event data updates render metadata, never rerenders sprite pixels.
            before_retry_sha = edited_manifest["mask_atlas"]["sha256"]
            sound_update = client.put(f"/api/assets/{asset_id}/versions/{version}/timeline", headers=AUTH, json={
                "action": "idle",
                "events": [{"time_seconds": 0.5, "event_type": "footstep", "label": "落脚重音", "sound_id": "sound.hit_metal"}],
            })
            self.assertEqual(sound_update.status_code, 200, sound_update.text)
            self.assertEqual(sound_update.json()["synced_renders"], 1)
            after_sound = client.get(f"/api/renders/{render_id}", headers=AUTH).json()["manifest"]
            self.assertEqual(after_sound["events"][0]["sound_id"], "sound.hit_metal")
            self.assertEqual(after_sound["atlas"]["sha256"], original_atlas_sha)
            self.assertEqual(after_sound["mask_atlas"]["sha256"], before_retry_sha)
            self.assertEqual(after_sound["quality"], edited_manifest["quality"])
            self.assertTrue(after_sound["godot"]["ok"])
            self.assertEqual(after_sound["godot"]["result"]["events"]["missing_audio"], 0)
            render_dir = self.workspace / "renders" / asset_id / render_id
            self.assertTrue((render_dir / str(after_sound["godot"]["report"])).is_file())
            audit_lines = [
                json.loads(line) for line in (render_dir / "edit_audit.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertTrue(any(item.get("kind") == "timeline_update" and item.get("status") == "passed" for item in audit_lines))

            # Same inputs use content-hash cache and do not rerun Blender.
            cached = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json={
                "source_version": version, "action": "idle", "fps": 12, "frame_size": 64,
                "supersample": 1, "loop": True, "mask_mode": "z_band", "samples": 4,
            }).json()
            cached_done = self.wait_job(client, cached["job"]["id"], timeout=30)
            self.assertEqual(cached_done["state"], "passed", cached_done.get("error_message"))
            self.assertTrue(cached_done["result"]["cache_hit"])
            cached_render_id = cached["render"]["id"]
            self.assertEqual(
                Path(cached_done["result"]["atlas_path"]).resolve(),
                (self.workspace / "renders" / asset_id / cached_render_id / "atlases" / "idle_atlas.png").resolve(),
            )
            cached_detail = client.get(f"/api/renders/{cached_render_id}", headers=AUTH).json()
            self.assertEqual(cached_detail["manifest"]["render_id"], cached_render_id)
            self.assertNotEqual(cached_detail["manifest_path"], detail["manifest_path"])

            invalid_time = client.put(f"/api/assets/{asset_id}/versions/{version}/timeline", headers=AUTH, json={
                "action": "idle", "events": [{"time_seconds": 3.0, "event_type": "bad"}],
            })
            self.assertEqual(invalid_time.status_code, 400)


    def test_render_timeline_sync_is_atomic_canonical_and_packages_referenced_sounds(self) -> None:
        db.init_db(self.settings)
        out = self.root / "render_sync"
        out.mkdir()
        (out / "atlases").mkdir()
        atlas = Image.new("RGBA", (256, 64), (0, 0, 0, 0))
        mask = Image.new("RGBA", (256, 64), (0, 0, 0, 0))
        ImageDraw.Draw(atlas).rectangle((20, 16, 44, 48), fill=(180, 90, 50, 255))
        ImageDraw.Draw(mask).rectangle((20, 16, 44, 48), fill=(128, 128, 128, 255))
        atlas_path = out / "atlases" / "idle_atlas.png"
        mask_path = out / "atlases" / "idle_mask_atlas.png"
        atlas.save(atlas_path)
        mask.save(mask_path)
        (out / "sounds").mkdir()
        step_sound = out / "sounds" / "sound_step.wav"
        shutil.copy2(REPO / "apps" / "warfire_asset_studio" / "resources" / "sounds" / "step.wav", step_sound)
        initial_event = {
            "id": "evt-initial",
            "action": "idle",
            "time_seconds": 0.5,
            "event_type": "footstep",
            "label": "旧脚步",
            "sound_id": "sound.step",
            "target": {},
        }
        initial_manifest = {
            "schema_version": 1,
            "action": "idle",
            "static": False,
            "profile": {
                "fps": 1,
                "loop": True,
                "duration_seconds": 4.0,
                "frame_size": 64,
                "frame_count": 4,
                "direction_count": 1,
                "directions": ["S"],
                "anchor": {"x": 32, "y": 56, "space": "pixels", "shared": True},
            },
            "atlas": {"path": "atlases/idle_atlas.png", "sha256": rendering.sha256_file(atlas_path)},
            "mask_atlas": {"path": "atlases/idle_mask_atlas.png", "sha256": rendering.sha256_file(mask_path)},
            "frames": {"S": []},
            "events": [initial_event],
            "events_manifest": "events.json",
            "sounds": [{
                "id": "sound.step",
                "path": "sounds/sound_step.wav",
                "sha256": rendering.sha256_file(step_sound),
                "bytes": step_sound.stat().st_size,
            }],
            "quality": {"ok": True, "checks": [{"id": "fixture", "status": "pass", "detail": "keep"}]},
        }
        manifest_path = out / "manifest.json"
        manifest_path.write_text(json.dumps(initial_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out / "events.json").write_text(
            json.dumps({"schema_version": 1, "action": "idle", "events": [initial_event]}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self.assertTrue(render_events.validate_render_timeline(out)["ok"])

        summary = render_events.sync_render_timeline(
            self.settings,
            manifest_path=manifest_path,
            events=[
                {"id": "evt-legacy", "type": "footstep", "time_seconds": 0.5, "label": "重音", "sound_id": "sound.hit_metal"},
                {"id": "evt-late", "event_type": "impact", "time_seconds": 3.0, "label": "晚段", "sound_id": "sound.hit_metal"},
            ],
            action="idle",
        )
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["events_count"], 2)
        self.assertEqual(summary["sounds_count"], 1)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        events_payload = json.loads((out / "events.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["events"], events_payload["events"])
        self.assertEqual([e["time_seconds"] for e in manifest["events"]], [0.5, 3.0])
        self.assertEqual([e["event_type"] for e in manifest["events"]], ["footstep", "impact"])
        for event in manifest["events"] + events_payload["events"]:
            self.assertNotIn("type", event)
            self.assertIn("event_type", event)
        self.assertEqual(manifest["events_count"], 2)
        self.assertEqual(manifest["sounds_count"], 1)
        self.assertEqual(manifest["sounds"][0]["id"], "sound.hit_metal")
        self.assertEqual(manifest["sounds"][0]["path"], "sounds/sound_hit_metal.wav")
        self.assertEqual(
            manifest["events_manifest_sha256"],
            hashlib.sha256((out / "events.json").read_bytes()).hexdigest(),
        )
        self.assertEqual(
            manifest["events_hash"],
            hashlib.sha256(json.dumps(manifest["events"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest(),
        )
        self.assertTrue((out / "sounds" / "sound_hit_metal.wav").is_file())
        self.assertFalse((out / "sounds" / "sound_step.wav").exists())
        self.assertEqual(manifest["quality"], initial_manifest["quality"])
        self.assertEqual(manifest["atlas"], initial_manifest["atlas"])
        self.assertTrue(render_events.validate_render_timeline(out)["ok"])

        # Invalid events/validation failures must leave every artifact byte-identical.
        def snapshot() -> dict[str, bytes]:
            return {p.relative_to(out).as_posix(): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}

        before_invalid = snapshot()
        with self.assertRaises(render_events.RenderTimelineError):
            render_events.sync_render_timeline(
                self.settings, manifest_path=manifest_path,
                events=[{"time_seconds": 0.25, "event_type": "impact", "sound_id": "sound.missing"}],
            )
        self.assertEqual(snapshot(), before_invalid)
        with self.assertRaises(render_events.RenderTimelineError):
            render_events.sync_render_timeline(
                self.settings, manifest_path=manifest_path,
                events=[{"time_seconds": 4.0, "event_type": "impact", "sound_id": "sound.step"}],
            )
        self.assertEqual(snapshot(), before_invalid)

        # Fault injection after sound replacement/stale cleanup but before events.json
        # replace must roll back all files, not leave mixed old/new state.
        before_failure = snapshot()
        real_replace = render_events._replace_file
        def fail_on_events(source: Path, target: Path) -> None:
            if Path(target).name == "events.json":
                raise OSError("injected events.json replace failure")
            real_replace(source, target)
        with patch.object(render_events, "_replace_file", side_effect=fail_on_events):
            with self.assertRaises(render_events.RenderTimelineError) as caught:
                render_events.sync_render_timeline(
                    self.settings, manifest_path=manifest_path,
                    events=[{"id": "evt-rollback", "time_seconds": 1.0, "event_type": "impact", "sound_id": "sound.step"}],
                )
        self.assertEqual(caught.exception.code, "render_timeline_commit_failed")
        self.assertEqual(snapshot(), before_failure)
        self.assertTrue(render_events.validate_render_timeline(out)["ok"])
        self.assertEqual(list(out.glob(".render-timeline-*")), [])

    def test_godot_real_playback_non_loop_late_event_and_loop_boundary(self) -> None:
        db.init_db(self.settings)
        # 4-second non-loop clip: a 3.0s event exceeds the old fixed 34-step
        # (2.75s) simulation and must still trigger; playback must stop at frame 48.
        non_loop_dir = self.root / "godot_non_loop"
        non_loop_manifest = self.write_p3_fixture(
            non_loop_dir, columns=49, fps=12, duration=4.0, loop=False, frame_size=32, action="attack"
        )
        render_events.sync_render_timeline(
            self.settings, manifest_path=non_loop_manifest,
            events=[{"id": "late", "event_type": "impact", "time_seconds": 3.0, "sound_id": "sound.block"}],
        )
        non_loop_report = godot_sprite_verify.verify_sprite_atlas(
            self.settings,
            atlas_path=non_loop_dir / "atlases" / "attack_atlas.png",
            mask_atlas_path=non_loop_dir / "atlases" / "attack_mask_atlas.png",
            manifest_path=non_loop_manifest,
            out_dir=self.root / "godot_non_loop_run",
            timeout=60,
        )
        self.assertTrue(non_loop_report["ok"], non_loop_report.get("errors"))
        result = non_loop_report["godot_result"]
        self.assertEqual(result["playback"]["mode"], "non_loop")
        self.assertFalse(result["playback"]["playing"])
        self.assertEqual(result["playback"]["current_frame"], 48)
        self.assertEqual(result["playback"]["loop_count"], 0)
        self.assertEqual(result["events"]["checked"], 1)
        self.assertEqual(result["events"]["dispatched"], 1)
        self.assertEqual(result["events"]["missing_audio"], 0)
        self.assertGreaterEqual(result["events"]["audio_finished_callbacks"], 1)
        self.assertTrue(result["timeline_validation"]["events_json_consistent"])
        self.assertTrue(result["timeline_validation"]["canonical_event_types"])
        dispatched = result["timeline_validation"]["dispatch_records"]
        self.assertEqual(dispatched[0]["event_type"], "impact")
        self.assertEqual(dispatched[0]["time_seconds"], 3.0)
        self.assertTrue(dispatched[0]["has_event_type"])
        self.assertFalse(dispatched[0]["has_legacy_type"])
        self.assertTrue(dispatched[0]["audio_loaded"])
        self.assertTrue(dispatched[0]["audio_started"])
        self.assertTrue(dispatched[0]["audio_finished"])

        # Loop clip: real _process(delta) wraps once; legacy `type` input is
        # normalized by the helper and the event fires exactly once per cycle.
        loop_dir = self.root / "godot_loop"
        loop_manifest = self.write_p3_fixture(
            loop_dir, columns=3, fps=12, duration=0.25, loop=True, frame_size=48, action="idle"
        )
        render_events.sync_render_timeline(
            self.settings, manifest_path=loop_manifest,
            events=[{"type": "footstep", "time_seconds": 0.1, "sound_id": "sound.hit_metal"}],
        )
        loop_report = godot_sprite_verify.verify_sprite_atlas(
            self.settings,
            atlas_path=loop_dir / "atlases" / "idle_atlas.png",
            mask_atlas_path=loop_dir / "atlases" / "idle_mask_atlas.png",
            manifest_path=loop_manifest,
            out_dir=self.root / "godot_loop_run",
            timeout=60,
        )
        self.assertTrue(loop_report["ok"], loop_report.get("errors"))
        loop_result = loop_report["godot_result"]
        self.assertEqual(loop_result["playback"]["mode"], "loop")
        self.assertGreaterEqual(loop_result["playback"]["loop_count"], 1)
        self.assertEqual(loop_result["events"]["missing_audio"], 0)
        self.assertEqual(loop_result["events"]["duplicate_dispatches"], 0)
        self.assertGreaterEqual(loop_result["events"]["audio_finished_callbacks"], 1)
        self.assertTrue(loop_result["timeline_validation"]["events_json_consistent"])
        self.assertTrue(loop_result["timeline_validation"]["canonical_event_types"])
        for record in loop_result["timeline_validation"]["dispatch_records"]:
            self.assertEqual(record["event_type"], "footstep")
            self.assertTrue(record["has_event_type"])
            self.assertFalse(record["has_legacy_type"])
            self.assertTrue(record["audio_finished"])

if __name__ == "__main__":
    unittest.main()
