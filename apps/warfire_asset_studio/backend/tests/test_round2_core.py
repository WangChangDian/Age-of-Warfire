from __future__ import annotations

import copy
import json
import os
import shutil
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from warfire_asset_studio import batch, db, pipeline
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb, sha256_file
from warfire_asset_studio.subprocess_env import clean_subprocess_env
from warfire_asset_studio.templates import TemplateLoadError, TemplateSchemaError, load_template_bundle

REPO = Path(__file__).resolve().parents[4]
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "round2-core-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _glb_bytes(document: dict, blob: bytes = b"") -> bytes:
    encoded = json.dumps(document, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    chunks = struct.pack("<I4s", len(encoded), b"JSON") + encoded
    if blob:
        binary = blob + b"\x00" * ((4 - len(blob) % 4) % 4)
        chunks += struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def _triangle_with_material(ref_index: int | None = None) -> bytes:
    positions = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 2, 0)
    normals = struct.pack("<9f", 0, 0, 1, 0, 0, 1, 0, 0, 1)
    indices = struct.pack("<3H", 0, 1, 2)
    blob = positions + normals + indices
    material: dict = {"name": "BadRef"}
    if ref_index is not None:
        material["pbrMetallicRoughness"] = {"baseColorTexture": {"index": ref_index}}
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2, "material": 0}]}],
        "materials": [material],
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(positions)},
            {"buffer": 0, "byteOffset": len(positions), "byteLength": len(normals)},
            {"buffer": 0, "byteOffset": len(positions) + len(normals), "byteLength": len(indices)},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5123, "count": 3, "type": "SCALAR"},
        ],
    }
    return _glb_bytes(doc, blob)


class Round2CoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_round2_core_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            api_token=TOKEN,
            blender_path=BLENDER,
            godot_path=GODOT,
        )
        db.init_db(self.settings)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def wait_job(self, client: TestClient, job_id: str, timeout: float = 150.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            job = response.json()
            if job["state"] in {"passed", "failed", "cancelled", "interrupted"}:
                return job
            time.sleep(0.2)
        self.fail(f"job timeout: {job_id}")

    def _seed_version(self) -> tuple[dict, dict, Path]:
        asset = db.create_asset(self.settings, name="Round2 Asset", kind="static")
        staged = self.root / "staged.glb"
        shutil.copy2(FIXTURES / "mannequin_static.glb", staged)
        db.add_version(
            self.settings,
            asset_id=asset["id"],
            version="v0001",
            operation="import",
            state="imported",
            source_sha256=sha256_file(staged),
            artifact_sha256=sha256_file(staged),
            glb_path=str(staged),
        )
        return asset, db.get_version(self.settings, asset["id"], "v0001") or {}, staged

    def test_action_cache_key_includes_socket_dependency(self) -> None:
        base = {
            "actions": ["idle"],
            "definitions": [{"id": "idle", "version": "1.0.0"}],
            "sockets": [{"slot": "hand.R", "local_transform": {"offset": [0, 0, 0]}}],
        }
        changed = copy.deepcopy(base)
        changed["sockets"][0]["local_transform"]["offset"] = [0.25, 0, 0]
        key1 = pipeline.make_cache_key("actions", "a" * 64, base, parent_version="v0002")
        key2 = pipeline.make_cache_key("actions", "a" * 64, changed, parent_version="v0002")
        self.assertNotEqual(key1, key2)
        changed2 = copy.deepcopy(base)
        changed2["sockets"][0]["local_transform"]["rotation_deg"] = [0, 15, 0]
        self.assertNotEqual(key1, pipeline.make_cache_key("actions", "a" * 64, changed2, parent_version="v0002"))

    def test_cache_hit_validates_manifest_artifact_hashes(self) -> None:
        asset, source, staged = self._seed_version()
        artifact = self.root / "report.json"
        artifact.write_text('{"ok": true}\n', encoding="utf-8")
        first = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="cache-files",
            job_id="job_files_a",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={"inspect_report": artifact},
        )
        self.assertEqual(first["version"], "v0002")
        cached = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="cache-files",
            job_id="job_files_b",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={"inspect_report": artifact},
        )
        self.assertEqual(cached["version"], "v0002")
        stored_report = Path(first["version_dir"]) / "reports" / artifact.name
        stored_report.write_text("tampered", encoding="utf-8")
        rebuilt = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="cache-files",
            job_id="job_files_c",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={"inspect_report": artifact},
        )
        self.assertEqual(rebuilt["version"], "v0003")

    def test_semantic_manifest_corruption_blocks_batch_auto_bind(self) -> None:
        asset, source, staged = self._seed_version()
        version = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="semantic-corrupt",
            job_id="job_semantic",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
        )
        manifest_path = Path(version["manifest_path"])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest.pop("inspection", None)
        manifest.pop("rig", None)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        snapshot = batch.create_snapshot(
            self.settings,
            name="语义损坏",
            asset_ids=[asset["id"]],
            selected_asset_ids=[asset["id"]],
            options={"steps": {"rig": True, "equip": False, "action": False}, "required_equipment_slots": [], "skip_blocked": True},
        )
        row = snapshot["rows"][0]
        self.assertEqual(row["state"], "blocked")
        self.assertEqual(row["reason_code"], "manifest_corrupt")

    def test_nested_gltf_texture_indices_and_import_are_rejected_structurally(self) -> None:
        bad_glb = self.root / "bad-texture.glb"
        bad_glb.write_bytes(_triangle_with_material(99))
        report = inspect_glb(bad_glb)
        self.assertFalse(report["ok"])
        self.assertTrue(any("baseColorTexture.index" in error and "索引越界" in error for error in report["errors"]))
        with TestClient(create_app(self.settings)) as client:
            response = client.post(
                "/api/assets/import",
                params={"filename": bad_glb.name, "name": "坏贴图索引", "kind": "static"},
                headers=AUTH,
                content=bad_glb.read_bytes(),
            )
            self.assertEqual(response.status_code, 400, response.text)
            payload = response.json()
            self.assertIn("inspection", payload)
            self.assertTrue(any("baseColorTexture.index" in error for error in payload["inspection"]["errors"]))

    def test_external_equipment_dependency_is_persisted_and_reused_by_batch_override(self) -> None:
        external = self.root / "external_equipment.glb"
        shutil.copy2(BASELINE / "static.glb", external)
        external_sha = sha256_file(external)
        with TestClient(create_app(self.settings)) as client:
            imported = client.post(
                "/api/assets/import",
                params={"filename": "mannequin_rig.glb", "name": "外部装备持久化", "kind": "humanoid"},
                headers=AUTH,
                content=(FIXTURES / "mannequin_rig.glb").read_bytes(),
            ).json()
            asset_id = imported["asset"]["id"]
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
                    json={"actor": "round2-test", "reason": "确认估算 rest 后继续装配"},
                )
                self.assertEqual(confirmed.status_code, 200, confirmed.text)
            items = [{
                "slot": "hand.R",
                "equipment_id": "equipment.bronze_sword",
                "glb_path": str(external),
                "correction": {"offset": [0, 0, 0], "rotation_deg": [0, 0, 0], "scale": [0.25, 0.25, 0.25]},
            }]
            applied = client.post(f"/api/assets/{asset_id}/assembly/apply", headers=AUTH, json={"items": items}).json()
            done = self.wait_job(client, applied["id"], timeout=90)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            assembly_item = detail["latest"]["manifest"]["assembly"]["items"][0]
            self.assertEqual(assembly_item["source_glb_sha256"], external_sha)
            relpath = assembly_item["source_glb_relpath"]
            self.assertTrue(relpath.startswith("reports/"))
            dependency_copy = Path(detail["latest"]["glb_path"]).parent / relpath
            self.assertTrue(dependency_copy.is_file())
            self.assertEqual(sha256_file(dependency_copy), external_sha)
            # Remove the original external file to prove the next batch uses the relocatable copy.
            external.unlink()

            options = {
                "steps": {"rig": False, "equip": True, "action": False},
                "required_equipment_slots": [],
                "equipment_defaults": {},
                "actions": [],
                "skip_blocked": True,
            }
            snapshot = client.post("/api/batches", headers=AUTH, json={
                "name": "外部依赖后续覆盖",
                "asset_ids": [asset_id],
                "selected_asset_ids": [asset_id],
                "options": options,
                "row_overrides": {asset_id: {"equipment": {"hand.L": "equipment.bronze_shield"}}},
            })
            self.assertEqual(snapshot.status_code, 200, snapshot.text)
            snap = snapshot.json()
            merged = snap["rows"][0]["precheck"]["merged_equipment"]
            self.assertEqual(merged["hand.R"]["source_glb_relpath"], relpath)
            preview = client.post(f"/api/batches/{snap['id']}/preview", headers=AUTH, json={"revision": snap["revision"]})
            self.assertEqual(preview.status_code, 200, preview.text)
            preview_job = self.wait_job(client, preview.json()["jobs"][0]["id"], timeout=120)
            self.assertEqual(preview_job["state"], "passed", preview_job.get("error_message"))
            candidate_version = preview_job["result"]["stages"]["equip"]["version"]
            asset_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            candidate = next(v for v in asset_detail["versions"] if v["version"] == candidate_version)
            hand_r = next(i for i in candidate["manifest"]["assembly"]["items"] if i["slot"] == "hand.R")
            self.assertEqual(hand_r["source_glb_sha256"], external_sha)
            candidate_dep = Path(candidate["glb_path"]).parent / hand_r["source_glb_relpath"]
            self.assertEqual(sha256_file(candidate_dep), external_sha)

            bad_update = client.put(
                f"/api/batches/{snap['id']}",
                headers=AUTH,
                json={"row_overrides": {asset_id: {"equipment": "not-an-object"}}},
            )
            self.assertEqual(bad_update.status_code, 400, bad_update.text)

    def test_pointer_failure_and_db_activation_failure_keep_consistent_state(self) -> None:
        asset, source, staged = self._seed_version()
        v2 = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="pointer-test",
            job_id="job_pointer_a",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
        )
        pointer_path = self.workspace / "published" / asset["id"] / "current.json"
        self.assertEqual(json.loads(pointer_path.read_text())["version"], v2["version"])
        with patch.object(pipeline, "_write_published_pointer", side_effect=OSError("pointer fail")):
            with self.assertRaises(OSError):
                pipeline.promote_version(self.settings, asset["id"], "v0001", action="rollback", actor="test", reason="probe")
        self.assertEqual((db.get_asset(self.settings, asset["id"]) or {}).get("latest_version"), v2["version"])
        self.assertEqual(json.loads(pointer_path.read_text())["version"], v2["version"])

        original_activate = db.activate_version
        calls = {"n": 0}

        def fail_once(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("simulated db activation failure")
            return original_activate(*args, **kwargs)

        with patch.object(db, "activate_version", side_effect=fail_once):
            with self.assertRaises(RuntimeError):
                pipeline.promote_version(self.settings, asset["id"], "v0001", action="rollback", actor="test", reason="probe2")
        self.assertEqual((db.get_asset(self.settings, asset["id"]) or {}).get("latest_version"), v2["version"])
        self.assertEqual(json.loads(pointer_path.read_text())["version"], v2["version"])
        audits_before = len(db.list_version_audit_events(self.settings, asset["id"]))
        pipeline.promote_version(self.settings, asset["id"], "v0001", action="rollback", actor="test", reason="probe2")
        audits_after = len(db.list_version_audit_events(self.settings, asset["id"]))
        self.assertEqual(audits_after, audits_before + 1)
        self.assertEqual((db.get_asset(self.settings, asset["id"]) or {}).get("latest_version"), "v0001")
        self.assertEqual(json.loads(pointer_path.read_text())["version"], "v0001")

    def test_subprocess_environment_strips_service_secrets(self) -> None:
        with patch.dict(os.environ, {
            "WAS_API_TOKEN": "secret-token",
            "ARK_API_KEY": "secret-ark",
            "FAL_KEY": "secret-fal",
            "VITE_WAS_TOKEN": "secret-vite",
            "PATH": "/usr/bin:/bin",
        }, clear=False):
            env = clean_subprocess_env(
                temp_dir=self.root / "tmp",
                extra={
                    "FAL_KEY": "extra-fal",
                    "ARK_API_KEY": "extra-ark",
                    "MY_TOKEN": "extra-token",
                    "CUSTOM_KEY": "extra-key",
                    "VITE_SECRET": "extra-vite",
                    "SAFE_VALUE": "ok",
                },
            )
        self.assertNotIn("WAS_API_TOKEN", env)
        self.assertNotIn("ARK_API_KEY", env)
        self.assertNotIn("FAL_KEY", env)
        self.assertNotIn("MY_TOKEN", env)
        self.assertNotIn("CUSTOM_KEY", env)
        self.assertFalse(any(key.startswith("VITE_") for key in env))
        self.assertEqual(env.get("SAFE_VALUE"), "ok")
        self.assertEqual(env.get("PATH"), "/usr/bin:/bin")
        self.assertEqual(env.get("PYTHONNOUSERSITE"), "1")
        self.assertTrue(str(env.get("TMPDIR", "")).endswith("tmp"))

    def test_activation_outbox_reconciles_pointer_written_crash_once(self) -> None:
        asset, source, staged = self._seed_version()
        v2 = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="outbox-reconcile",
            job_id="job_outbox_a",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
        )
        pointer_path = self.workspace / "published" / asset["id"] / "current.json"
        previous_pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
        version_one = db.get_version(self.settings, asset["id"], "v0001") or {}
        target_pointer = pipeline._published_pointer_payload(
            asset_id=asset["id"],
            version="v0001",
            glb_path=version_one.get("glb_path"),
            manifest_path=version_one.get("manifest_path"),
            glb_sha256=sha256_file(Path(str(version_one["glb_path"]))),
        )
        outbox = db.create_activation_outbox(
            self.settings,
            asset_id=asset["id"],
            version="v0001",
            pointer=target_pointer,
            previous_pointer=previous_pointer,
            action="rollback",
            actor="crash-test",
            reason="simulate crash after pointer write",
        )
        pipeline._write_published_pointer(
            self.settings,
            asset_id=asset["id"],
            version="v0001",
            glb_path=version_one.get("glb_path"),
            manifest_path=version_one.get("manifest_path"),
            glb_sha256=target_pointer["glb_sha256"],
            published_at=target_pointer["published_at"],
        )
        db.update_activation_outbox(self.settings, int(outbox["id"]), status="pointer_written")
        # Simulate the process dying between pointer and DB activation.
        self.assertEqual((db.get_asset(self.settings, asset["id"]) or {}).get("latest_version"), v2["version"])
        pipeline.reconcile_workspace_state(self.settings, asset["id"])
        self.assertEqual((db.get_asset(self.settings, asset["id"]) or {}).get("latest_version"), "v0001")
        self.assertEqual(json.loads(pointer_path.read_text(encoding="utf-8"))["version"], "v0001")
        audits = db.list_version_audit_events(self.settings, asset["id"])
        self.assertEqual(sum(1 for audit in audits if audit.get("action") == "rollback"), 1)
        completed = db.get_activation_outbox(self.settings, int(outbox["id"])) or {}
        self.assertEqual(completed.get("status"), "completed")
        pipeline.reconcile_workspace_state(self.settings, asset["id"])
        self.assertEqual(
            sum(1 for audit in db.list_version_audit_events(self.settings, asset["id"]) if audit.get("action") == "rollback"),
            1,
        )

    def test_candidate_formal_reuse_updates_manifest_and_preview_skips_publish_recovery(self) -> None:
        asset, source, staged = self._seed_version()
        candidate = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="candidate-reuse",
            job_id="job_candidate_a",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
            preview=True,
        )
        candidate_manifest_path = Path(candidate["manifest_path"])
        self.assertEqual(json.loads(candidate_manifest_path.read_text())["publication_state"], "candidate")
        self.assertEqual((db.get_asset(self.settings, asset["id"]) or {}).get("latest_version"), "v0001")
        published = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="candidate-reuse",
            job_id="job_candidate_b",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
            preview=False,
        )
        self.assertEqual(published["version"], candidate["version"])
        self.assertEqual(json.loads(candidate_manifest_path.read_text())["publication_state"], "published")
        self.assertEqual((db.get_asset(self.settings, asset["id"]) or {}).get("latest_version"), candidate["version"])

        # Simulate a crashed formal publish, then ensure preview lookup does not
        # recover/activate the publishing row as a side effect.
        original_activate = db.activate_version

        def refuse_once(*args, **kwargs):
            raise RuntimeError("simulated crash publish")

        with patch.object(db, "activate_version", side_effect=refuse_once):
            with self.assertRaises(RuntimeError):
                pipeline._publish_version(
                    self.settings,
                    asset=asset,
                    source_version=source,
                    operation="static_export",
                    cache_key="preview-no-recover",
                    job_id="job_preview_safe",
                    staged_glb=staged,
                    manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
                    artifacts={},
                )
        latest_before = (db.get_asset(self.settings, asset["id"]) or {}).get("latest_version")
        self.assertEqual(latest_before, candidate["version"])
        publishing = [v for v in db.list_versions_by_state(self.settings, asset_id=asset["id"], state="publishing")]
        self.assertEqual(len(publishing), 0)
        aborted = [row for row in db.list_activation_outbox(self.settings, asset_id=asset["id"]) if row.get("status") == "aborted"]
        self.assertEqual(len(aborted), 1)
        self.assertFalse((self.workspace / "versions" / asset["id"] / "v0003").exists())
        self.assertIsNone(db.get_version(self.settings, asset["id"], "v0003"))
        preview_lookup = pipeline._find_reusable_version(
            self.settings,
            asset_id=asset["id"],
            cache_key="preview-no-recover",
            parent_version="v0001",
            parent_artifact_sha256=sha256_file(staged),
            preview=True,
        )
        self.assertIsNone(preview_lookup)
        self.assertEqual((db.get_asset(self.settings, asset["id"]) or {}).get("latest_version"), latest_before)
        recovered = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="preview-no-recover",
            job_id="job_preview_recover",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
        )
        self.assertNotEqual(recovered["version"], candidate["version"])
        self.assertEqual(recovered["version"], "v0004")
        self.assertEqual((db.get_version(self.settings, asset["id"], recovered["version"]) or {}).get("state"), "published")

    def test_template_runtime_change_reseeds_library_and_cross_refs_are_checked(self) -> None:
        fake_repo = self.root / "fake_repo"
        resources = fake_repo / "apps" / "warfire_asset_studio" / "resources"
        resources.mkdir(parents=True)
        templates_path = resources / "templates.json"
        shutil.copy2(REPO / "apps" / "warfire_asset_studio" / "resources" / "templates.json", templates_path)
        settings = load_settings(
            repo_root=fake_repo,
            workspace_root=self.root / "runtime_ws",
            api_token=TOKEN,
            blender_path=BLENDER,
            godot_path=GODOT,
        )
        with TestClient(create_app(settings)) as client:
            before = client.get("/api/library", headers=AUTH).json()
            document = json.loads(templates_path.read_text(encoding="utf-8"))
            target_id = f"equipment:{document['equipment'][0]['id']}"
            old_name = next(item["name"] for item in before if item["id"] == target_id)
            document["equipment"][0]["name"] = "运行中重新播种的装备"
            templates_path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
            after = client.get("/api/library", headers=AUTH).json()
            new_name = next(item["name"] for item in after if item["id"] == target_id)
            self.assertNotEqual(old_name, new_name)
            self.assertEqual(new_name, "运行中重新播种的装备")

        document["sockets"][0]["bone"] = "definitely_missing_bone"
        templates_path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
        with self.assertRaises((TemplateLoadError, TemplateSchemaError)):
            load_template_bundle(templates_path)


    def test_running_cancel_finalize_and_restart_recovery_are_atomic(self) -> None:
        asset, _source, _staged = self._seed_version()
        options = {
            "steps": {"rig": False, "equip": False, "action": False},
            "required_equipment_slots": [],
            "skip_blocked": True,
        }
        snapshot = batch.create_snapshot(
            self.settings,
            name="running-cancel-atomic",
            asset_ids=[asset["id"]],
            selected_asset_ids=[asset["id"]],
            options=options,
        )
        job = db.create_job(
            self.settings,
            asset_id=asset["id"],
            type="batch_item",
            params={"snapshot_id": snapshot["id"], "asset_id": asset["id"], "preview": False},
        )
        db.update_batch_row(self.settings, snapshot["id"], asset["id"], state="queued", job_id=job["id"])
        db.update_job(self.settings, job["id"], state="running")
        with patch.object(db, "finish_batch_row", side_effect=AssertionError("legacy split finisher must not run")):
            with patch.object(pipeline, "execute_job", side_effect=pipeline.CancelledJob("用户取消任务")):
                pipeline.JobRunner(self.settings)._run(db.get_job(self.settings, job["id"]))
        done_job = db.get_job(self.settings, job["id"]) or {}
        done_row = db.get_batch_row(self.settings, snapshot["id"], asset["id"]) or {}
        done_snapshot = db.get_batch_snapshot(self.settings, snapshot["id"]) or {}
        self.assertEqual(done_job.get("state"), "cancelled")
        self.assertEqual(done_job.get("error_code"), "cancelled")
        self.assertEqual(done_row.get("state"), "cancelled")
        self.assertEqual(done_snapshot.get("state"), "cancelled")

        # Crash window: the API captured cancel_requested while the job was
        # running, then the process died before the worker reached its boundary.
        snapshot2 = batch.create_snapshot(
            self.settings,
            name="running-cancel-recovery",
            asset_ids=[asset["id"]],
            selected_asset_ids=[asset["id"]],
            options=options,
        )
        job2 = db.create_job(
            self.settings,
            asset_id=asset["id"],
            type="batch_item",
            params={"snapshot_id": snapshot2["id"], "asset_id": asset["id"], "preview": False},
        )
        db.update_batch_row(self.settings, snapshot2["id"], asset["id"], state="queued", job_id=job2["id"])
        db.update_job(self.settings, job2["id"], state="running")
        db.cancel_job_transaction(self.settings, job2["id"])
        self.assertTrue((db.get_job(self.settings, job2["id"]) or {}).get("cancel_requested"))
        db.recover_interrupted_jobs(self.settings)
        recovered_job = db.get_job(self.settings, job2["id"]) or {}
        recovered_row = db.get_batch_row(self.settings, snapshot2["id"], asset["id"]) or {}
        recovered_snapshot = db.get_batch_snapshot(self.settings, snapshot2["id"]) or {}
        self.assertEqual(recovered_job.get("state"), "cancelled")
        self.assertEqual(recovered_job.get("error_code"), "cancelled")
        self.assertEqual(recovered_row.get("state"), "cancelled")
        self.assertEqual(recovered_snapshot.get("state"), "cancelled")


    def test_concurrent_job_event_appends_allocate_unique_sequences(self) -> None:
        from concurrent.futures import ThreadPoolExecutor

        job = db.create_job(self.settings, asset_id=None, type="inspect", params={})
        job_id = job["id"]

        def append(index: int) -> int:
            return db.append_event(
                self.settings,
                job_id,
                event_type="concurrent_probe",
                message=f"event-{index}",
            )

        with ThreadPoolExecutor(max_workers=8) as pool:
            sequences = list(pool.map(append, range(24)))
        self.assertEqual(sorted(sequences), list(range(1, 25)))
        events = db.job_events(self.settings, job_id)
        self.assertEqual([int(event["seq"]) for event in events], list(range(1, 25)))


    def test_package_cleanup_matches_only_warfire_backend_python(self) -> None:
        import importlib.util

        cleanup_path = REPO / "apps" / "warfire_asset_studio" / "scripts" / "package_cleanup.py"
        spec = importlib.util.spec_from_file_location("was_package_cleanup", cleanup_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        cleanup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cleanup)

        self.assertTrue(cleanup.is_app_backend("/usr/bin/python3 -m warfire_asset_studio --port 8770"))
        self.assertTrue(cleanup.is_app_backend("/opt/homebrew/bin/python3.13 -m warfire_asset_studio.__main__"))
        self.assertTrue(cleanup.is_app_backend("/usr/bin/python3 /tmp/foo/warfire_asset_studio/__main__.py --port 1"))
        self.assertFalse(cleanup.is_app_backend("/usr/bin/python3 -c 'print(\"warfire_asset_studio\")'"))
        self.assertFalse(cleanup.is_app_backend("/bin/zsh -c 'python3 -m warfire_asset_studio'"))
        self.assertFalse(cleanup.is_app_backend("/usr/bin/python3 -m other_tool --name warfire_asset_studio"))
        self.assertFalse(cleanup.is_app_backend("rg warfire_asset_studio/__main__.py"))

        table = {
            1: {"pid": 1, "ppid": 0, "pgid": 1, "command": "/sbin/launchd"},
            10: {"pid": 10, "ppid": 1, "pgid": 10, "command": "/usr/bin/python3 -m warfire_asset_studio --port 8770"},
            11: {"pid": 11, "ppid": 1, "pgid": 11, "command": "/usr/bin/python3 -c \"import time; time.sleep(60)\""},
            12: {"pid": 12, "ppid": 1, "pgid": 12, "command": "/bin/zsh -c 'python3 -m warfire_asset_studio'"},
            13: {"pid": 13, "ppid": 1, "pgid": 13, "command": "/Applications/Warfire Asset Studio.app/Contents/Resources/was/runtime/python/bin/python3.13 -m warfire_asset_studio"},
            14: {"pid": 14, "ppid": 999, "pgid": 14, "command": "/usr/bin/python3 -m warfire_asset_studio"},
        }
        registry = {14: {"parent_pid": 999}}
        orphan_ids = [target["pid"] for target in cleanup.select_targets(table, registry, "orphans", None)]
        self.assertEqual(orphan_ids, [10, 13, 14])
        installed_ids = [target["pid"] for target in cleanup.select_targets(table, registry, "installed", None)]
        self.assertEqual(installed_ids, [10, 13, 14])
        self.assertNotIn(11, installed_ids)
        self.assertNotIn(12, installed_ids)
        scoped = cleanup.select_targets(
            table,
            {14: {"workspace": "/tmp/was scoped workspace", "parent_pid": 999}},
            "workspace",
            "/tmp/was scoped workspace",
        )
        self.assertEqual([target["pid"] for target in scoped], [14])


if __name__ == "__main__":
    unittest.main()
