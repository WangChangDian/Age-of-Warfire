from __future__ import annotations

import base64
import copy
import hashlib
import io
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import api, db, godot_sprite_verify, pipeline, render_events, rendering
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.render_events import RenderTimelineError

REPO = Path(__file__).resolve().parents[4]
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
TOKEN = "was-r5-render-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_digest(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): sha256_file(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


class Round5RenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r5_render_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO, workspace_root=self.workspace, api_token=TOKEN,
            blender_path=BLENDER, godot_path=GODOT,
        )
        db.init_db(self.settings)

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

    def wait_job(self, client: TestClient, job_id: str, timeout: float = 180.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
            if job["state"] in {"passed", "failed", "interrupted", "cancelled"}:
                return job
            time.sleep(0.2)
        self.fail(f"job timeout: {job_id}")

    # ------------------------------------------------------------------
    # Synthetic P3 render fixture (valid Pillow/gate output, no Blender)
    # ------------------------------------------------------------------
    def make_synthetic_render(
        self,
        *,
        render_id: str,
        asset_id: str,
        source_version: str = "v0001",
        action: str = "idle",
        frame_size: int = 32,
        frame_count: int = 2,
        directions: tuple[str, ...] = ("N", "S"),
        fps: int = 6,
        loop: bool = True,
    ) -> dict:
        out_dir = self.workspace / "renders" / asset_id / render_id
        (out_dir / "atlases").mkdir(parents=True, exist_ok=True)
        anchor_y = frame_size - 8
        pad = 8
        cells: dict[str, list[Image.Image]] = {direction: [] for direction in directions}
        mask_cells: dict[str, list[Image.Image]] = {direction: [] for direction in directions}
        manifest_frames: dict[str, list[dict]] = {direction: [] for direction in directions}
        for row, direction in enumerate(directions):
            frame_dir = out_dir / "frames" / action / direction
            mask_dir = out_dir / "mask_frames" / action / direction
            frame_dir.mkdir(parents=True, exist_ok=True)
            mask_dir.mkdir(parents=True, exist_ok=True)
            for index in range(frame_count):
                beauty = Image.new("RGBA", (frame_size, frame_size), (0, 0, 0, 0))
                ImageDraw.Draw(beauty).rectangle(
                    (pad, pad, frame_size - pad - 1, anchor_y - 1),
                    fill=(160 + index * 10, 82, 48, 255),
                )
                mask = Image.new("RGBA", (frame_size, frame_size), (0, 0, 0, 0))
                ImageDraw.Draw(mask).rectangle(
                    (pad, pad, frame_size - pad - 1, anchor_y - 1),
                    fill=(128, 128, 128, 255),
                )
                beauty_rel = Path("frames") / action / direction / f"frame_{index:03d}.png"
                mask_rel = Path("mask_frames") / action / direction / f"frame_{index:03d}.png"
                beauty_path = out_dir / beauty_rel
                mask_path = out_dir / mask_rel
                beauty.save(beauty_path, format="PNG")
                mask.save(mask_path, format="PNG")
                cells[direction].append(beauty)
                mask_cells[direction].append(mask)
                manifest_frames[direction].append({
                    "frame": index,
                    "time_seconds": round(index / float(fps), 6),
                    "beauty": {"path": beauty_rel.as_posix(), "sha256": sha256_file(beauty_path), "bytes": beauty_path.stat().st_size},
                    "mask": {"path": mask_rel.as_posix(), "sha256": sha256_file(mask_path), "bytes": mask_path.stat().st_size},
                    "bbox": [pad, pad, frame_size - pad, anchor_y],
                })

        def build_atlas(cell_map: dict[str, list[Image.Image]], filename: str) -> Path:
            atlas = Image.new("RGBA", (frame_count * frame_size, len(directions) * frame_size), (0, 0, 0, 0))
            for row, direction in enumerate(directions):
                for col, cell in enumerate(cell_map[direction]):
                    atlas.paste(cell, (col * frame_size, row * frame_size))
            path = out_dir / "atlases" / filename
            atlas.save(path, format="PNG")
            return path

        atlas_path = build_atlas(cells, f"{action}_atlas.png")
        mask_atlas_path = build_atlas(mask_cells, f"{action}_mask_atlas.png")
        events_path = out_dir / "events.json"
        events_path.write_text(
            json.dumps({"schema_version": 1, "action": action, "events": []}) + "\n",
            encoding="utf-8",
        )
        dependencies, _ = pipeline._render_cache_dependencies(self.settings, [])
        manifest_path = out_dir / "manifest.json"
        report_path = out_dir / "godot_sprite_report.json"
        godot_result = {"ok": True, "cells_checked": frame_count * len(directions)}
        report_payload = {
            "ok": True,
            "errors": [],
            "source_manifest": str(manifest_path.resolve()),
            "render_id": render_id,
            "godot_result": godot_result,
        }
        report_path.write_text(json.dumps(report_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        atlas_stats = {
            "path": f"atlases/{action}_atlas.png",
            "sha256": sha256_file(atlas_path),
            "bytes": atlas_path.stat().st_size,
            "width": frame_count * frame_size,
            "height": len(directions) * frame_size,
            "cell": frame_size,
            "columns": frame_count,
            "rows": len(directions),
        }
        mask_stats = dict(atlas_stats)
        mask_stats["path"] = f"atlases/{action}_mask_atlas.png"
        mask_stats["sha256"] = sha256_file(mask_atlas_path)
        mask_stats["bytes"] = mask_atlas_path.stat().st_size
        manifest = {
            "schema_version": 1,
            "render_id": render_id,
            "asset_id": asset_id,
            "source_version": source_version,
            "operation": "sprite_render",
            "created_at": "2026-01-01T00:00:00Z",
            "action": action,
            "static": False,
            "profile": {
                "packer": rendering.PACKER_VERSION,
                "fps": fps,
                "loop": loop,
                "duration_seconds": frame_count / float(fps),
                "frame_size": frame_size,
                "frame_count": frame_count,
                "direction_count": len(directions),
                "directions": list(directions),
                "anchor": {"x": frame_size // 2, "y": anchor_y, "space": "pixels", "shared": True},
                "supersample": 1.0,
            },
            "atlas": atlas_stats,
            "mask_atlas": mask_stats,
            "frames": manifest_frames,
            "events": [],
            "events_manifest": "events.json",
            "events_manifest_sha256": sha256_file(events_path),
            "render_dependencies_sha256": dependencies["sha256"],
            "sounds": [],
            "files": [],
            "quality": {"ok": True, "checks": [{"id": "prebuilt", "status": "pass", "detail": "ok"}]},
            "godot": {
                "ok": True,
                "result": godot_result,
                "report": "godot_sprite_report.json",
                "report_sha256": sha256_file(report_path),
            },
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {
            "out_dir": out_dir,
            "manifest_path": manifest_path,
            "report_path": report_path,
            "atlas_path": atlas_path,
            "mask_atlas_path": mask_atlas_path,
            "manifest": manifest,
            "frame_count": frame_count,
            "directions": list(directions),
            "profile": manifest["profile"],
        }

    def mask_edit_png(self, mask_path: Path) -> str:
        image = Image.open(mask_path).convert("RGBA")
        px = image.load()
        for y in range(image.height):
            for x in range(image.width):
                if px[x, y][3] > 0:
                    px[x, y] = (208, 208, 208, px[x, y][3])
                    break
            else:
                continue
            break
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii")

    def seed_synthetic_action_version(self, *, clips: dict[str, float], name: str) -> tuple[dict, str]:
        asset = db.create_asset(self.settings, name=name, kind="unit")
        glb = self.root / f"{asset['id']}-rig.glb"
        shutil.copy2(REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb", glb)
        manifest_path = self.root / f"{asset['id']}-manifest.json"
        manifest_path.write_text(json.dumps({
            "inspection": {
                "rig": {"has_skin": True},
                "animations": {
                    "names": list(clips.keys()),
                    "items": [{"name": clip, "duration_seconds": duration} for clip, duration in clips.items()],
                },
            },
        }, ensure_ascii=False), encoding="utf-8")
        digest = sha256_file(glb)
        db.add_version(
            self.settings, asset_id=asset["id"], version="v0001", operation="rig", state="published",
            source_sha256=digest, artifact_sha256=digest, glb_path=str(glb), manifest_path=str(manifest_path),
        )
        return asset, "v0001"

    # ------------------------------------------------------------------
    # R5-04: effective action loop/fps profile on the render API
    # ------------------------------------------------------------------
    def test_render_action_loop_profile_resolution(self) -> None:
        asset, version = self.seed_synthetic_action_version(
            clips={"idle": 1.0, "walk": 1.0, "attack": 0.75, "custom_swing": 0.5, "custom_loop": 0.5},
            name="R5 动作循环语义",
        )
        asset_id = asset["id"]
        url = f"/api/assets/{asset_id}/renders"
        base = {
            "source_version": version, "frame_size": 32, "supersample": 1,
            "samples": 1, "directions": ["S"],
        }
        # No lifespan here: we only assert request validation/effective job
        # profile without starting a Blender worker on the synthetic version.
        client = TestClient(create_app(self.settings))
        try:
            def create(payload: dict) -> tuple[int, dict]:
                response = client.post(url, headers=AUTH, json=payload)
                return response.status_code, response.json() if response.headers.get("content-type", "").startswith("application/json") else {}

            # Template non-loop action must reject an explicit loop=true override.
            status, body = create({**base, "action": "attack", "loop": True})
            self.assertIn(status, {400, 409}, body)
            self.assertEqual(db.list_render_exports(self.settings, asset_id), [])
            self.assertEqual(db.list_jobs(self.settings, asset_id=asset_id), [])

            # Default (absent) loop inherits attack.loop=false: 0.75s * 12fps
            # non-loop keeps the final endpoint => 10 frames.
            for label, payload in (
                ("attack_default", {**base, "action": "attack"}),
                ("attack_explicit_false", {**base, "action": "attack", "loop": False}),
            ):
                with self.subTest(label=label):
                    status, body = create(payload)
                    self.assertEqual(status, 200, body)
                    render = body["render"]
                    job = body["job"]
                    self.assertEqual(render["action"], "attack")
                    self.assertIs(render["loop"], False)
                    self.assertEqual(render["fps"], 12)
                    self.assertEqual(render["frame_count"], 10)
                    self.assertIs(job["params"]["loop"], False)
                    self.assertEqual(job["params"]["fps"], 12)
                    self.assertEqual(job["params"]["frame_count"], 10)
                    self.assertEqual(job["params"]["duration_seconds"], 0.75)
                    self.assertEqual(job["params"]["loop_source"], "template")

            # idle/walk inherit template loop=true (no duplicated endpoint frame).
            for action in ("idle", "walk"):
                with self.subTest(action=action):
                    status, body = create({**base, "action": action})
                    self.assertEqual(status, 200, body)
                    render = body["render"]
                    job = body["job"]
                    self.assertIs(render["loop"], True)
                    self.assertEqual(render["fps"], 12)
                    self.assertEqual(render["frame_count"], 12)
                    self.assertIs(job["params"]["loop"], True)
                    self.assertEqual(job["params"]["frame_count"], 12)
                    self.assertEqual(job["params"]["loop_source"], "template")

            # Unknown external GLB actions have no template loop and must be
            # resolved explicitly by the caller.
            status, body = create({**base, "action": "custom_swing"})
            self.assertIn(status, {400, 409}, body)
            self.assertIn("循环", json.dumps(body, ensure_ascii=False))

            for action, loop, expected_frames in (
                ("custom_swing", False, 7),
                ("custom_loop", True, 6),
            ):
                with self.subTest(action=action, loop=loop):
                    status, body = create({**base, "action": action, "loop": loop})
                    self.assertEqual(status, 200, body)
                    render = body["render"]
                    job = body["job"]
                    self.assertIs(render["loop"], loop)
                    self.assertEqual(render["fps"], 12)
                    self.assertEqual(render["frame_count"], expected_frames)
                    self.assertIs(job["params"]["loop"], loop)
                    self.assertEqual(job["params"]["fps"], 12)
                    self.assertEqual(job["params"]["frame_count"], expected_frames)
                    self.assertEqual(job["params"]["duration_seconds"], 0.5)
                    self.assertEqual(job["params"]["loop_source"], "explicit")
        finally:
            client.close()

    def register_render_record(
        self,
        *,
        render_id: str,
        asset_id: str,
        paths: dict,
        source_version: str = "v0001",
        action: str = "idle",
    ) -> dict:
        record = db.create_render_export(
            self.settings,
            asset_id=asset_id,
            source_version=source_version,
            action=action,
            job_id=f"job_{render_id}",
            fps=int(paths["profile"]["fps"]),
            frame_size=int(paths["profile"]["frame_size"]),
            frame_count=int(paths["profile"]["frame_count"]),
            direction_count=int(paths["profile"]["direction_count"]),
            loop=bool(paths["profile"]["loop"]),
        )
        db.update_render_export(
            self.settings, record["id"], state="passed",
            manifest_path=str(paths["manifest_path"]),
            atlas_path=str(paths["atlas_path"]),
            mask_atlas_path=str(paths["mask_atlas_path"]),
            report_path=str(paths["report_path"]),
        )
        return db.get_render_export(self.settings, record["id"]) or record

    # ------------------------------------------------------------------
    # R4-03 / R5-08: MaskEdit action + version + ownership validation
    # ------------------------------------------------------------------
    def test_mask_edit_rejects_wrong_action_and_version_mismatch(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="R5 遮罩校验", kind="building")
            asset_id = asset["id"]
            render_id = "render_mask_guard"
            paths = self.make_synthetic_render(render_id=render_id, asset_id=asset_id, action="idle")
            record = self.register_render_record(render_id=render_id, asset_id=asset_id, paths=paths, action="idle")
            mask_path = paths["out_dir"] / paths["manifest"]["frames"]["N"][0]["mask"]["path"]
            png = self.mask_edit_png(mask_path)
            before = tree_digest(paths["out_dir"])

            wrong_action = client.put(
                f"/api/renders/{record['id']}/mask", headers=AUTH,
                json={"direction": "N", "frame": 0, "action": "deliberately-wrong-action", "mask_png_base64": png},
            )
            self.assertEqual(wrong_action.status_code, 400, wrong_action.text)
            self.assertEqual(tree_digest(paths["out_dir"]), before)

            wrong_version = client.put(
                f"/api/renders/{record['id']}/mask", headers=AUTH,
                json={"direction": "N", "frame": 0, "action": "idle", "source_version": "v9999", "mask_png_base64": png},
            )
            self.assertEqual(wrong_version.status_code, 400, wrong_version.text)
            self.assertEqual(tree_digest(paths["out_dir"]), before)

            # A manifest that claims a different version must never be edited
            # under an unrelated DB record.
            manifest_path = paths["manifest_path"]
            tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
            tampered["source_version"] = "v9999"
            manifest_path.write_text(json.dumps(tampered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            stale_version = client.put(
                f"/api/renders/{record['id']}/mask", headers=AUTH,
                json={"direction": "N", "frame": 0, "action": "idle", "mask_png_base64": png},
            )
            self.assertIn(stale_version.status_code, {400, 409}, stale_version.text)
            self.assertEqual(manifest_path.read_text(encoding="utf-8"), json.dumps(tampered, ensure_ascii=False, indent=2) + "\n")

    def test_render_file_rejects_tampered_artifact_and_wrong_action(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="R5 文件完整性", kind="building")
            asset_id = asset["id"]
            paths = self.make_synthetic_render(render_id="render_file_guard", asset_id=asset_id, action="idle")
            record = self.register_render_record(render_id="render_file_guard", asset_id=asset_id, paths=paths, action="idle")
            frame_url = f"/api/renders/{record['id']}/file?kind=frame&direction=N&frame=0&action=idle"
            ok = client.get(frame_url, headers=AUTH)
            self.assertEqual(ok.status_code, 200, ok.text)
            wrong_action = client.get(
                f"/api/renders/{record['id']}/file?kind=frame&direction=N&frame=0&action=wrong", headers=AUTH,
            )
            self.assertEqual(wrong_action.status_code, 400, wrong_action.text)

            beauty_entry = paths["manifest"]["frames"]["N"][0]["beauty"]
            beauty_path = paths["out_dir"] / beauty_entry["path"]
            original = beauty_path.read_bytes()
            beauty_path.write_bytes(original[:-1] + bytes([original[-1] ^ 0xFF]))
            tampered_frame = client.get(frame_url, headers=AUTH)
            self.assertEqual(tampered_frame.status_code, 409, tampered_frame.text)
            beauty_path.write_bytes(original)

            atlas_path = paths["atlas_path"]
            atlas_original = atlas_path.read_bytes()
            atlas_path.write_bytes(atlas_original + b"tamper")
            tampered_atlas = client.get(f"/api/renders/{record['id']}/file?kind=atlas", headers=AUTH)
            self.assertEqual(tampered_atlas.status_code, 409, tampered_atlas.text)
            atlas_path.write_bytes(atlas_original)
            self.assertEqual(client.get(f"/api/renders/{record['id']}/file?kind=atlas", headers=AUTH).status_code, 200)

    def test_legacy_cache_alias_mask_edit_materializes_without_touching_owner(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="R5 缓存别名隔离", kind="building")
            asset_id = asset["id"]
            owner_paths = self.make_synthetic_render(render_id="render_owner_a", asset_id=asset_id, action="idle")
            owner = self.register_render_record(render_id="render_owner_a", asset_id=asset_id, paths=owner_paths, action="idle")
            alias_paths = dict(owner_paths)
            alias = db.create_render_export(
                self.settings, asset_id=asset_id, source_version="v0001", action="idle", job_id="job_alias_b",
                fps=6, frame_size=32, frame_count=2, direction_count=2, loop=True,
            )
            # Simulate a legacy cache hit that points B at A's physical directory.
            db.update_render_export(
                self.settings, alias["id"], state="passed",
                manifest_path=str(owner["manifest_path"]), atlas_path=str(owner["atlas_path"]),
                mask_atlas_path=str(owner["mask_atlas_path"]), report_path=str(owner["report_path"]),
            )
            alias = db.get_render_export(self.settings, alias["id"]) or alias
            owner_before = db.get_render_export(self.settings, owner["id"])
            owner_digest_before = tree_digest(owner_paths["out_dir"])
            mask_path = owner_paths["out_dir"] / owner_paths["manifest"]["frames"]["N"][0]["mask"]["path"]
            png = self.mask_edit_png(mask_path)

            # Wrong action through an alias must fail before any copy/audit.
            wrong = client.put(
                f"/api/renders/{alias['id']}/mask", headers=AUTH,
                json={"direction": "N", "frame": 0, "action": "wrong", "mask_png_base64": png},
            )
            self.assertEqual(wrong.status_code, 400, wrong.text)
            self.assertEqual(tree_digest(owner_paths["out_dir"]), owner_digest_before)

            with patch.object(
                godot_sprite_verify, "verify_sprite_atlas",
                return_value={"ok": True, "errors": [], "godot_result": {"ok": True, "cells_checked": 4}},
            ):
                edited = client.put(
                    f"/api/renders/{alias['id']}/mask", headers=AUTH,
                    json={
                        "direction": "N", "frame": 0, "action": "idle", "source_version": "v0001",
                        "mask_png_base64": png,
                    },
                )
            self.assertEqual(edited.status_code, 200, edited.text)
            owner_after = db.get_render_export(self.settings, owner["id"])
            self.assertEqual(tree_digest(owner_paths["out_dir"]), owner_digest_before)
            self.assertEqual(owner_after.get("manifest_path"), owner_before.get("manifest_path"))
            self.assertEqual(owner_after.get("updated_at"), owner_before.get("updated_at"))
            self.assertFalse((owner_paths["out_dir"] / "edit_audit.jsonl").exists())

            alias_after = db.get_render_export(self.settings, alias["id"])
            alias_dir = self.workspace / "renders" / asset_id / alias["id"]
            self.assertEqual(Path(alias_after["manifest_path"]).resolve(), (alias_dir / "manifest.json").resolve())
            self.assertNotEqual(Path(alias_after["manifest_path"]).resolve(), owner_paths["manifest_path"].resolve())
            alias_manifest = json.loads(Path(alias_after["manifest_path"]).read_text(encoding="utf-8"))
            self.assertEqual(alias_manifest["render_id"], alias["id"])
            self.assertEqual(alias_manifest["mask_overrides"], ["N/0"])
            alias_report = json.loads(Path(alias_after["report_path"]).read_text(encoding="utf-8"))
            self.assertEqual(alias_report.get("render_id"), alias["id"])
            self.assertEqual(Path(alias_report.get("source_manifest") or "").resolve(), Path(alias_after["manifest_path"]).resolve())
            self.assertEqual(alias_manifest["godot"]["report_sha256"], sha256_file(Path(alias_after["report_path"])))

    # ------------------------------------------------------------------
    # R4-03: timeline PUT CAS + concurrency + rollback safety
    # ------------------------------------------------------------------
    def test_timeline_put_expected_revision_cas_and_concurrent_writers(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="R5 时间轴 CAS", kind="building")
            asset_id = asset["id"]
            version = "v0001"
            url = f"/api/assets/{asset_id}/versions/{version}/timeline"
            initial = client.get(url, headers=AUTH, params={"action": "idle"})
            self.assertEqual(initial.status_code, 200, initial.text)
            self.assertIn("revision", initial.json())
            self.assertEqual(initial.json()["revision"], 0)

            first = client.put(url, headers=AUTH, json={
                "action": "idle", "expected_revision": 0,
                "events": [{"id": "evt_first", "time_seconds": 0.25, "event_type": "step"}],
            })
            self.assertEqual(first.status_code, 200, first.text)
            self.assertEqual(first.json()["revision"], 1)
            stale = client.put(url, headers=AUTH, json={
                "action": "idle", "expected_revision": 0,
                "events": [{"id": "evt_stale", "time_seconds": 0.5, "event_type": "step"}],
            })
            self.assertEqual(stale.status_code, 409, stale.text)
            self.assertEqual(stale.json()["detail"]["code"], "timeline_revision_conflict")
            stored = db.list_timeline_events(self.settings, asset_id, version, "idle")
            self.assertEqual([item["id"] for item in stored], ["evt_first"])

            for round_index in range(4):
                base = client.get(url, headers=AUTH, params={"action": "idle"}).json()["revision"]
                barrier = threading.Barrier(2)
                payloads = [
                    {"action": "idle", "expected_revision": base, "events": [{"id": f"evt_{round_index}_a", "time_seconds": 0.1, "event_type": "step"}]},
                    {"action": "idle", "expected_revision": base, "events": [{"id": f"evt_{round_index}_b", "time_seconds": 0.2, "event_type": "step"}]},
                ]

                def writer(payload: dict) -> int:
                    barrier.wait(timeout=10)
                    with self.client() as worker_client:
                        return worker_client.put(url, headers=AUTH, json=payload).status_code

                with ThreadPoolExecutor(max_workers=2) as pool:
                    statuses = sorted(pool.map(writer, payloads))
                self.assertEqual(statuses, [200, 409], f"round={round_index} statuses={statuses}")
                final = client.get(url, headers=AUTH, params={"action": "idle"}).json()
                self.assertEqual(final["revision"], base + 1)
                self.assertEqual(len(final["events"]), 1)

    def test_timeline_failed_sync_rollback_never_overwrites_concurrent_success(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="R5 回滚不覆盖", kind="building")
            asset_id = asset["id"]
            version = "v0001"
            competitor = [{
                "id": "evt_competitor", "action": "idle", "time_seconds": 0.5,
                "event_type": "step", "label": "并发成功", "sound_id": None, "target": {},
            }]

            def conflicting_sync(*args, **kwargs):
                # Another replica succeeds while this request is syncing renders.
                db.replace_timeline_events(
                    self.settings, asset_id=asset_id, version=version, action="idle",
                    events=competitor, expected_revision=1,
                )
                raise RenderTimelineError("simulated render sync failure", code="render_timeline_failed", status_code=409)

            with patch.object(api, "_sync_render_timeline_events", side_effect=conflicting_sync):
                response = client.put(
                    f"/api/assets/{asset_id}/versions/{version}/timeline", headers=AUTH,
                    json={"action": "idle", "expected_revision": 0, "events": [{"id": "evt_mine", "time_seconds": 0.25, "event_type": "step"}]},
                )
            self.assertEqual(response.status_code, 409, response.text)
            self.assertEqual(response.json()["detail"]["code"], "timeline_revision_conflict")
            stored = db.list_timeline_events(self.settings, asset_id, version, "idle")
            self.assertEqual([item["id"] for item in stored], ["evt_competitor"])

    def test_timeline_put_serializes_with_render_sync_in_one_lock(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="R5 统一锁", kind="building")
            asset_id = asset["id"]
            version = "v0001"
            url = f"/api/assets/{asset_id}/versions/{version}/timeline"
            entered = threading.Event()
            release = threading.Event()

            def slow_sync(*args, **kwargs):
                entered.set()
                self.assertTrue(release.wait(10))
                return 0

            with patch.object(api, "_sync_render_timeline_events", side_effect=slow_sync):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    first_future = pool.submit(
                        lambda: client.put(url, headers=AUTH, json={
                            "action": "idle", "expected_revision": 0,
                            "events": [{"id": "evt_long", "time_seconds": 0.1, "event_type": "step"}],
                        }).status_code
                    )
                    self.assertTrue(entered.wait(10))
                    second_future = pool.submit(
                        lambda: client.put(url, headers=AUTH, json={
                            "action": "idle", "expected_revision": 0,
                            "events": [{"id": "evt_waiting", "time_seconds": 0.2, "event_type": "step"}],
                        }).status_code
                    )
                    time.sleep(0.3)
                    self.assertFalse(second_future.done(), "second PUT must wait for the unified timeline lock")
                    release.set()
                    statuses = [first_future.result(timeout=10), second_future.result(timeout=10)]
            self.assertEqual(statuses, [200, 409], statuses)
            stored = db.list_timeline_events(self.settings, asset_id, version, "idle")
            self.assertEqual([item["id"] for item in stored], ["evt_long"])

    # ------------------------------------------------------------------
    # R4-03: directory swap journal / crash recovery
    # ------------------------------------------------------------------
    def test_swap_journal_recovery_handles_each_phase_and_cleans_orphans(self) -> None:
        renders_root = self.workspace / "renders" / "asset_swap"
        renders_root.mkdir(parents=True, exist_ok=True)

        def make_case(name: str, *, phase: str, out_present: bool, backup_present: bool, staging_present: bool) -> tuple[Path, Path, Path, Path]:
            out_dir = renders_root / name
            backup = renders_root / f".{name}.backup-fixed"
            staging = renders_root / f".{name}.edit-fixed"
            journal = renders_root / f".was-render-swap-{name}.json"
            if out_present:
                out_dir.mkdir(parents=True, exist_ok=True)
                (out_dir / "state.txt").write_text("new" if phase in {"installed", "committed"} else "old", encoding="utf-8")
            if backup_present:
                backup.mkdir(parents=True, exist_ok=True)
                (backup / "state.txt").write_text("old", encoding="utf-8")
            if staging_present:
                staging.mkdir(parents=True, exist_ok=True)
                (staging / "state.txt").write_text("staged", encoding="utf-8")
            journal.write_text(json.dumps({
                "schema_version": 1, "out_dir": str(out_dir.resolve()),
                "staging_dir": str(staging.resolve()), "backup_dir": str(backup.resolve()),
                "phase": phase,
            }), encoding="utf-8")
            return out_dir, backup, staging, journal

        # backed_up: source already renamed away; recovery restores backup.
        out_missing, backup_missing, staging_missing, journal_missing = make_case(
            "render_backed_up", phase="backed_up", out_present=False, backup_present=True, staging_present=True,
        )
        # prepared: crash happened before out_dir rename; original stays.
        out_prepared, backup_prepared, staging_prepared, journal_prepared = make_case(
            "render_prepared", phase="prepared", out_present=True, backup_present=False, staging_present=True,
        )
        # installed: new dir in place, DB not yet committed; rollback to old.
        out_installed, backup_installed, staging_installed, journal_installed = make_case(
            "render_installed", phase="installed", out_present=True, backup_present=True, staging_present=False,
        )
        # committed: new dir kept, backup/staging cleaned.
        out_committed, backup_committed, staging_committed, journal_committed = make_case(
            "render_committed", phase="committed", out_present=True, backup_present=True, staging_present=True,
        )
        # Orphan staging/backup without journal (crash before journal write).
        orphan_out = renders_root / "render_orphan"
        orphan_out.mkdir(parents=True, exist_ok=True)
        (orphan_out / "manifest.json").write_text("{}", encoding="utf-8")
        orphan_edit = renders_root / ".render_orphan.edit-dead"
        orphan_backup = renders_root / ".render_orphan.backup-dead"
        orphan_edit.mkdir(); orphan_backup.mkdir()
        tmp_journal = renders_root / ".was-render-swap-render_orphan.json.123.tmp"
        tmp_journal.write_text("{}", encoding="utf-8")

        result = api.recover_render_swaps(self.workspace)
        self.assertGreaterEqual(result["journals"], 4)
        self.assertEqual((out_missing / "state.txt").read_text(encoding="utf-8"), "old")
        self.assertFalse(staging_missing.exists())
        self.assertFalse(journal_missing.exists())
        self.assertEqual((out_prepared / "state.txt").read_text(encoding="utf-8"), "old")
        self.assertFalse(staging_prepared.exists())
        self.assertFalse(journal_prepared.exists())
        self.assertEqual((out_installed / "state.txt").read_text(encoding="utf-8"), "old")
        self.assertFalse(backup_installed.exists())
        self.assertFalse(journal_installed.exists())
        self.assertEqual((out_committed / "state.txt").read_text(encoding="utf-8"), "new")
        self.assertFalse(backup_committed.exists())
        self.assertFalse(staging_committed.exists())
        self.assertFalse(journal_committed.exists())
        self.assertFalse(orphan_edit.exists())
        self.assertFalse(orphan_backup.exists())
        self.assertFalse(tmp_journal.exists())

    def test_interrupted_swap_rolls_back_on_startup(self) -> None:
        asset_id = "asset_restart"
        out_dir = self.workspace / "renders" / asset_id / "render_restart"
        out_dir.mkdir(parents=True)
        (out_dir / "manifest.json").write_text('{"version": 1}\n', encoding="utf-8")
        staging = api._stage_render_dir(out_dir)
        (staging / "manifest.json").write_text('{"version": 2}\n', encoding="utf-8")
        # Perform the directory swap but stop before DB commit/_finish_render_swap.
        backup = api._swap_render_dir(out_dir, staging)
        self.assertTrue(backup.is_dir())
        self.assertTrue(api._swap_journal_path(out_dir).is_file())

        result = api.recover_render_swaps(self.workspace)
        self.assertEqual(result["rolled_back"], 1)
        self.assertEqual(json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))["version"], 1)
        self.assertFalse(backup.exists())
        self.assertFalse(api._swap_journal_path(out_dir).exists())
        leftovers = [p.name for p in out_dir.parent.iterdir() if p.name.startswith(f".{out_dir.name}.")]
        self.assertEqual(leftovers, [])

    # ------------------------------------------------------------------
    # R4-03: per-frame beauty/mask sha256 + bytes validation
    # ------------------------------------------------------------------
    def test_rendering_validator_rejects_frame_tamper_and_layout_errors(self) -> None:
        paths = self.make_synthetic_render(render_id="render_frames", asset_id="asset_frames", action="idle")
        out_dir = paths["out_dir"]
        manifest_path = paths["manifest_path"]
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        ok = rendering.validate_render_output(out_dir, manifest)
        self.assertTrue(ok["ok"], ok)

        def failed_ids() -> set[str]:
            result = rendering.validate_render_output(out_dir, manifest)
            self.assertFalse(result["ok"], result)
            return {item["id"] for item in result["checks"] if item["status"] != "pass"}

        beauty_entry = manifest["frames"]["N"][0]["beauty"]
        mask_entry = manifest["frames"]["N"][0]["mask"]
        beauty_path = out_dir / beauty_entry["path"]
        mask_path = out_dir / mask_entry["path"]
        original_beauty = beauty_path.read_bytes()
        original_mask = mask_path.read_bytes()

        tampered = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        ImageDraw.Draw(tampered).rectangle((8, 8, 23, 23), fill=(1, 2, 3, 255))
        tampered.save(beauty_path, format="PNG")
        self.assertIn("frame_manifest_hashes", failed_ids())
        beauty_path.write_bytes(original_beauty)

        tampered_mask = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        ImageDraw.Draw(tampered_mask).rectangle((8, 8, 23, 23), fill=(64, 64, 64, 255))
        tampered_mask.save(mask_path, format="PNG")
        self.assertIn("frame_manifest_hashes", failed_ids())
        mask_path.write_bytes(original_mask)

        manifest["frames"]["N"][0]["beauty"]["bytes"] = beauty_entry["bytes"] + 1
        self.assertIn("frame_manifest_hashes", failed_ids())
        manifest["frames"]["N"][0]["beauty"]["bytes"] = beauty_entry["bytes"]

        duplicated = copy.deepcopy(manifest["frames"]["N"])
        duplicated[1] = copy.deepcopy(duplicated[0])
        manifest["frames"]["N"] = duplicated
        self.assertIn("frame_manifest_layout", failed_ids())
        manifest["frames"]["N"] = copy.deepcopy(paths["manifest"]["frames"]["N"])

        manifest["frames"]["S"][1]["beauty"]["path"] = "../escape.png"
        self.assertIn("frame_manifest_files", failed_ids())

    # ------------------------------------------------------------------
    # R4-01 audit: edited render report must satisfy cache validator contract
    # ------------------------------------------------------------------
    def test_reverify_report_is_cache_validator_compatible(self) -> None:
        asset_id = "asset_r401"
        paths = self.make_synthetic_render(render_id="render_r401", asset_id=asset_id, action="idle")
        manifest_path = paths["manifest_path"]
        cached = {
            "id": "render_r401", "state": "passed", "source_version": "v0001", "action": "idle",
            "fps": 6, "frame_size": 32, "frame_count": 2, "direction_count": 2, "loop": True,
            "manifest_path": str(manifest_path), "atlas_path": str(paths["atlas_path"]),
            "mask_atlas_path": str(paths["mask_atlas_path"]), "report_path": str(paths["report_path"]),
        }
        dependency_sha = str(paths["manifest"]["render_dependencies_sha256"])

        def validate() -> tuple[bool, dict | None, str]:
            return pipeline._validate_render_cache_candidate(
                self.settings, cached=copy.deepcopy(cached), asset_id=asset_id,
                source_version={"version": "v0001"}, action="idle", static=False,
                fps=6, frame_size=32, loop=True, directions=["N", "S"], supersample=1,
                dependency_sha256=dependency_sha,
            )

        ok, _payload, reason = validate()
        self.assertTrue(ok, reason)

        with patch.object(
            godot_sprite_verify, "verify_sprite_atlas",
            return_value={"ok": True, "errors": [], "godot_result": {"ok": True, "cells_checked": 4}},
        ):
            report = godot_sprite_verify.reverify_render_after_edit(
                self.settings, manifest_path=manifest_path, out_dir=paths["out_dir"],
                update_manifest=True, operation="timeline_update",
            )
        self.assertTrue(report.get("ok"), report.get("errors"))
        stored_report = json.loads(paths["report_path"].read_text(encoding="utf-8"))
        stored_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(stored_report.get("source_manifest"), str(manifest_path.resolve()))
        self.assertEqual(stored_report.get("render_id"), "render_r401")
        self.assertEqual(stored_report.get("godot_result"), {"ok": True, "cells_checked": 4})
        self.assertTrue(stored_report.get("ok"))
        self.assertEqual(stored_report.get("errors"), [])
        self.assertEqual(stored_manifest["godot"]["report_sha256"], sha256_file(paths["report_path"]))
        ok, _payload, reason = validate()
        self.assertTrue(ok, reason)

    def test_r4_01_cache_validator_rejects_foreign_render_id(self) -> None:
        asset_id = "asset_owner"
        paths = self.make_synthetic_render(render_id="render_owned", asset_id=asset_id, action="idle")
        manifest_path = paths["manifest_path"]
        report_path = paths["report_path"]
        cached = {
            "id": "render_owned", "state": "passed", "source_version": "v0001", "action": "idle",
            "fps": 6, "frame_size": 32, "frame_count": 2, "direction_count": 2, "loop": True,
            "manifest_path": str(manifest_path), "atlas_path": str(paths["atlas_path"]),
            "mask_atlas_path": str(paths["mask_atlas_path"]), "report_path": str(report_path),
        }
        dependency_sha = str(paths["manifest"]["render_dependencies_sha256"])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        report = json.loads(report_path.read_text(encoding="utf-8"))
        manifest["render_id"] = "render_foreign"
        report["render_id"] = "render_foreign"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        manifest["godot"]["report_sha256"] = sha256_file(report_path)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        ok, _payload, reason = pipeline._validate_render_cache_candidate(
            self.settings, cached=cached, asset_id=asset_id, source_version={"version": "v0001"},
            action="idle", static=False, fps=6, frame_size=32, loop=True,
            directions=["N", "S"], supersample=1, dependency_sha256=dependency_sha,
        )
        self.assertFalse(ok, "cache validator must bind manifest/report render_id to cached record")
        self.assertIn("render_id", reason)

    # ------------------------------------------------------------------
    # R5-08 runtime acceptance: cache hit copy is an independent directory
    # ------------------------------------------------------------------
    def test_cache_hit_returns_independent_copy_and_edit_isolated_from_owner(self) -> None:
        with self.client() as client:
            asset = self.import_glb(client, BASELINE / "static.glb", name="R5 缓存命中隔离", kind="building")
            asset_id = asset["id"]
            body = {"frame_size": 32, "supersample": 1, "samples": 2}
            created_a = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=body)
            self.assertEqual(created_a.status_code, 200, created_a.text)
            payload_a = created_a.json()
            render_a, job_a = payload_a["render"]["id"], payload_a["job"]["id"]
            first = self.wait_job(client, job_a, timeout=120)
            self.assertEqual(first["state"], "passed", first.get("error_message"))
            detail_a = client.get(f"/api/renders/{render_a}", headers=AUTH).json()

            created_b = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=body)
            self.assertEqual(created_b.status_code, 200, created_b.text)
            payload_b = created_b.json()
            render_b, job_b = payload_b["render"]["id"], payload_b["job"]["id"]
            second = self.wait_job(client, job_b, timeout=60)
            self.assertEqual(second["state"], "passed", second.get("error_message"))
            self.assertTrue((second.get("result") or {}).get("cache_hit"), second.get("result"))
            detail_b = client.get(f"/api/renders/{render_b}", headers=AUTH).json()

            dir_a = Path(detail_a["manifest_path"]).parent.resolve()
            dir_b = Path(detail_b["manifest_path"]).parent.resolve()
            self.assertNotEqual(dir_a, dir_b, "cache hit must materialize its own render directory")
            self.assertEqual(dir_b, (self.workspace / "renders" / asset_id / render_b).resolve())
            self.assertEqual(detail_b["manifest"]["render_id"], render_b)
            self.assertEqual(detail_b["manifest"]["godot"]["report"], "godot_sprite_report.json")
            report_b = json.loads(Path(detail_b["report_path"]).read_text(encoding="utf-8"))
            self.assertEqual(Path(str(report_b.get("source_manifest") or "")).resolve(), (dir_b / "manifest.json").resolve())
            self.assertEqual(report_b.get("render_id"), render_b)

            owner_digest_before = tree_digest(dir_a)
            owner_record_before = {
                key: detail_a.get(key) for key in (
                    "updated_at", "state", "manifest_path", "atlas_path", "mask_atlas_path", "report_path", "cache_key",
                )
            }
            mask_path = dir_b / detail_b["manifest"]["frames"]["S"][0]["mask"]["path"]
            edited = client.put(
                f"/api/renders/{render_b}/mask", headers=AUTH,
                json={
                    "direction": "S", "frame": 0, "action": "static", "source_version": detail_b["source_version"],
                    "mask_png_base64": self.mask_edit_png(mask_path),
                },
            )
            self.assertEqual(edited.status_code, 200, edited.text)
            detail_b_after = client.get(f"/api/renders/{render_b}", headers=AUTH).json()
            detail_a_after = client.get(f"/api/renders/{render_a}", headers=AUTH).json()
            self.assertEqual(tree_digest(dir_a), owner_digest_before, "editing B must not modify A's directory")
            owner_record_after = {
                key: detail_a_after.get(key) for key in (
                    "updated_at", "state", "manifest_path", "atlas_path", "mask_atlas_path", "report_path", "cache_key",
                )
            }
            self.assertEqual(owner_record_after, owner_record_before)
            self.assertEqual(detail_b_after["manifest"]["mask_overrides"], ["S/0"])
            self.assertNotEqual(
                detail_b_after["manifest"]["mask_atlas"]["sha256"],
                detail_b["manifest"]["mask_atlas"]["sha256"],
            )

            # A later identical request still hits cache and gets its own copy
            # of the latest (edited) revision without touching A or B.
            created_c = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=body)
            self.assertEqual(created_c.status_code, 200, created_c.text)
            payload_c = created_c.json()
            render_c, job_c = payload_c["render"]["id"], payload_c["job"]["id"]
            third = self.wait_job(client, job_c, timeout=60)
            self.assertEqual(third["state"], "passed", third.get("error_message"))
            self.assertTrue((third.get("result") or {}).get("cache_hit"), third.get("result"))
            detail_c = client.get(f"/api/renders/{render_c}", headers=AUTH).json()
            dir_c = Path(detail_c["manifest_path"]).parent.resolve()
            self.assertEqual(dir_c, (self.workspace / "renders" / asset_id / render_c).resolve())
            self.assertNotIn(dir_c, {dir_a, dir_b})
            self.assertEqual(detail_c["manifest"]["render_id"], render_c)
            self.assertEqual(
                detail_c["manifest"]["mask_atlas"]["sha256"],
                detail_b_after["manifest"]["mask_atlas"]["sha256"],
            )
            self.assertEqual(tree_digest(dir_a), owner_digest_before)

    # ------------------------------------------------------------------
    # R5-04: action profile loop/fps inheritance and explicit overrides
    # ------------------------------------------------------------------
    def _post_profile_render(
        self,
        client: TestClient,
        asset_id: str,
        *,
        action: str,
        duration: float,
        body: dict | None = None,
    ):
        inspection = {
            "rig": {"has_skin": True},
            "animations": {
                "names": [action],
                "items": [{"name": action, "duration_seconds": duration}],
            },
        }
        payload = dict(body or {})
        payload["action"] = action
        with patch.object(api, "inspect_glb", return_value=inspection):
            response = client.post(f"/api/assets/{asset_id}/renders", headers=AUTH, json=payload)
        if response.status_code != 200:
            return response, None, None
        body_json = response.json()
        job = db.get_job(self.settings, body_json["job"]["id"])
        record = db.get_render_export(self.settings, body_json["render"]["id"])
        return response, job, record

    def test_attack_rejects_explicit_loop_true(self) -> None:
        client = self.client()
        try:
            asset = self.import_glb(client, BASELINE / "blender_rig.glb", name="R5 攻击循环拒绝", kind="humanoid")
            response, job, record = self._post_profile_render(
                client, asset["id"], action="attack", duration=0.75,
                body={"loop": True},
            )
            self.assertEqual(response.status_code, 400, response.text)
            detail = response.json()["detail"]
            self.assertEqual(detail["code"], "action_loop_conflict")
            self.assertIn("loop=false", detail["message"])
            self.assertIsNone(job)
            self.assertIsNone(record)
        finally:
            client.close()

    def test_attack_default_and_explicit_false_use_single_shot_profile(self) -> None:
        client = self.client()
        try:
            asset = self.import_glb(client, BASELINE / "blender_rig.glb", name="R5 攻击单次帧", kind="humanoid")
            for body in ({}, {"loop": False}):
                with self.subTest(body=body):
                    response, job, record = self._post_profile_render(
                        client, asset["id"], action="attack", duration=0.75, body=body,
                    )
                    self.assertEqual(response.status_code, 200, response.text)
                    params = job["params"]
                    self.assertEqual(params["action"], "attack")
                    self.assertFalse(params["loop"])
                    self.assertEqual(params["loop_source"], "template")
                    self.assertEqual(params["fps"], 12)
                    self.assertAlmostEqual(params["duration_seconds"], 0.75, places=6)
                    self.assertEqual(params["frame_count"], 10)
                    self.assertFalse(record["loop"])
                    self.assertEqual(record["fps"], 12)
                    self.assertEqual(record["frame_count"], 10)
        finally:
            client.close()

    def test_idle_and_walk_inherit_or_accept_loop_true(self) -> None:
        client = self.client()
        try:
            asset = self.import_glb(client, BASELINE / "blender_rig.glb", name="R5 循环动作", kind="humanoid")
            for action in ("idle", "walk"):
                for body in ({}, {"loop": True}):
                    with self.subTest(action=action, body=body):
                        response, job, record = self._post_profile_render(
                            client, asset["id"], action=action, duration=1.0, body=body,
                        )
                        self.assertEqual(response.status_code, 200, response.text)
                        params = job["params"]
                        self.assertTrue(params["loop"])
                        self.assertEqual(params["loop_source"], "template")
                        self.assertEqual(params["fps"], 12)
                        self.assertEqual(params["frame_count"], 12)
                        self.assertTrue(record["loop"])
                        self.assertEqual(record["fps"], 12)
                        self.assertEqual(record["frame_count"], 12)
        finally:
            client.close()

    def test_unknown_external_action_requires_explicit_loop_and_honors_it(self) -> None:
        client = self.client()
        try:
            asset = self.import_glb(client, BASELINE / "blender_rig.glb", name="R5 外部动作循环", kind="humanoid")
            missing = self._post_profile_render(
                client, asset["id"], action="custom_spin", duration=0.5,
            )
            response, job, record = missing
            self.assertEqual(response.status_code, 409, response.text)
            detail = response.json()["detail"]
            self.assertEqual(detail["code"], "unknown_action_loop_required")
            self.assertIn("loop", detail["message"])
            self.assertIsNone(job)
            self.assertIsNone(record)

            for requested_loop, expected_frames in ((False, 7), (True, 6)):
                with self.subTest(requested_loop=requested_loop):
                    response, job, record = self._post_profile_render(
                        client, asset["id"], action="custom_spin", duration=0.5,
                        body={"loop": requested_loop},
                    )
                    self.assertEqual(response.status_code, 200, response.text)
                    params = job["params"]
                    self.assertEqual(params["loop"], requested_loop)
                    self.assertEqual(params["loop_source"], "explicit")
                    self.assertEqual(params["fps"], 12)
                    self.assertAlmostEqual(params["duration_seconds"], 0.5, places=6)
                    self.assertEqual(params["frame_count"], expected_frames)
                    self.assertEqual(record["loop"], requested_loop)
                    self.assertEqual(record["fps"], 12)
                    self.assertEqual(record["frame_count"], expected_frames)
        finally:
            client.close()


if __name__ == "__main__":
    unittest.main()
