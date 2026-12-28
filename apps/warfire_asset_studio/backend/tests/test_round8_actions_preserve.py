from __future__ import annotations

import copy
import json
import os
import shutil
import struct
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import db, pipeline
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import GlbDocument, inspect_glb, read_glb, sha256_file
from warfire_asset_studio.godot_verify import verify_glb
from warfire_asset_studio.templates import load_templates, template_by_id

REPO = Path(__file__).resolve().parents[4]
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
MANNEQUIN_RIG = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"
BLENDER_RIG = BASELINE / "blender_rig.glb"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round8-actions-preserve-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _pack(doc: dict, blob: bytes) -> bytes:
    encoded = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    binary = bytes(blob) + b"\x00" * ((4 - len(blob) % 4) % 4)
    chunks = struct.pack("<I4s", len(encoded), b"JSON") + encoded
    chunks += struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def _append_accessor(doc: dict, blob: bytearray, *, type_name: str, component_type: int, rows: list[tuple]) -> int:
    fmt = {5121: "B", 5123: "H", 5126: "f"}[component_type]
    payload = b"".join(struct.pack("<" + fmt * len(row), *row) for row in rows)
    while len(blob) % 4:
        blob.append(0)
    offset = len(blob)
    blob.extend(payload)
    doc["buffers"][0]["byteLength"] = len(blob)
    view_index = len(doc.setdefault("bufferViews", []))
    doc["bufferViews"].append({"buffer": 0, "byteOffset": offset, "byteLength": len(payload), "target": 34962})
    accessor_index = len(doc.setdefault("accessors", []))
    doc["accessors"].append({"bufferView": view_index, "componentType": component_type, "count": len(rows), "type": type_name})
    return accessor_index


def _rewrite_accessor(doc: dict, blob: bytearray, accessor_index: int, rows: list[tuple]) -> None:
    parser = GlbDocument(doc, bytes(blob))
    _acc, fmt, _size, count_comp, count, stride, start = parser._accessor_layout(accessor_index)
    if len(rows) != count:
        raise AssertionError((len(rows), count))
    pack_fmt = "<" + fmt * count_comp
    for index, row in enumerate(rows):
        struct.pack_into(pack_fmt, blob, start + index * stride, *row)


def _constant_action(doc: dict, blob: bytearray, source_action: dict, name: str) -> dict:
    bad = copy.deepcopy(source_action)
    bad["name"] = name
    replaced: dict[int, int] = {}
    for sampler in bad.get("samplers", []):
        output_index = int(sampler["output"])
        if output_index not in replaced:
            accessor = doc["accessors"][output_index]
            parser = GlbDocument(doc, bytes(blob))
            rows = parser.accessor(output_index)
            first = tuple(rows[0])
            replaced[output_index] = _append_accessor(
                doc, blob, type_name=str(accessor["type"]),
                component_type=int(accessor["componentType"]),
                rows=[first] * len(rows),
            )
        sampler["output"] = replaced[output_index]
    return bad


class R8ActionPreservationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r8_actions_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO, workspace_root=self.workspace, api_token=TOKEN,
            blender_path=BLENDER, godot_path=GODOT,
        )
        self.original_sha = sha256_file(MANNEQUIN_RIG)

    def tearDown(self) -> None:
        self.temp.cleanup()
        self.assertEqual(sha256_file(MANNEQUIN_RIG), self.original_sha)

    def _client(self) -> TestClient:
        return TestClient(create_app(self.settings))

    def _wait_job(self, client: TestClient, job_id: str, timeout: float = 180.0) -> dict:
        deadline = time.monotonic() + timeout
        last: dict = {}
        while time.monotonic() < deadline:
            response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            last = response.json()
            if last.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
                return last
            time.sleep(0.2)
        self.fail(f"job timeout: {job_id} last={last}")

    def _import_bytes(self, client: TestClient, raw: bytes, *, name: str) -> str:
        response = client.post(
            "/api/assets/import",
            params={"filename": f"{name}.glb", "name": name, "kind": "humanoid"},
            headers=AUTH, content=raw,
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["asset"]["id"]

    def _rig_job(self, client: TestClient, asset_id: str) -> dict:
        response = client.post("/api/jobs", headers=AUTH, json={"type": "rig", "asset_id": asset_id, "params": {}})
        self.assertEqual(response.status_code, 200, response.text)
        return self._wait_job(client, response.json()["id"])

    def _action_job(self, client: TestClient, asset_id: str, actions: list[str] | None = None) -> dict:
        response = client.post(
            "/api/jobs", headers=AUTH,
            json={"type": "actions", "asset_id": asset_id, "params": {"actions": actions or ["idle"], "action_policy": "only_missing"}},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return self._wait_job(client, response.json()["id"])

    def _batch_add_idle(self, client: TestClient, asset_id: str) -> tuple[int, dict, str]:
        body = {
            "name": "R8 batch idle preserve",
            "asset_ids": [asset_id], "selected_asset_ids": [asset_id],
            "options": {
                "steps": {"rig": True, "equip": False, "action": True},
                "required_equipment_slots": [], "equipment_defaults": {},
                "actions": ["idle"], "action_policy": "only_missing", "skip_blocked": True,
                "keep_valid_rigs": True,
            },
        }
        created = client.post("/api/batches", headers=AUTH, json=body)
        self.assertEqual(created.status_code, 200, created.text)
        snapshot = created.json()
        executed = client.post(
            f"/api/batches/{snapshot['id']}/execute", headers=AUTH,
            json={"revision": snapshot["revision"]},
        )
        return executed.status_code, executed.json(), str(snapshot["id"])

    def _verify_published(self, glb: Path, actions: list[str]) -> dict:
        return verify_glb(
            godot_path=GODOT, glb_path=glb, out_dir=self.root / f"verify_{glb.parent.name}_{len(actions)}",
            mode="rig", expected_bones=18, expected_action=actions[0], require_bend=False,
            expected_actions=actions, timeout=120,
        )

    def _variant_two_good(self) -> bytes:
        _raw, doc, blob, _chunks = read_glb(MANNEQUIN_RIG)
        doc = copy.deepcopy(doc)
        source = doc["animations"][0]
        good = copy.deepcopy(source)
        good["name"] = "elbow_test"
        copy_action = copy.deepcopy(source)
        copy_action["name"] = "elbow_copy"
        doc["animations"] = [good, copy_action]
        return _pack(doc, bytes(blob))

    def _variant_good_and_bad(self) -> bytes:
        _raw, doc, blob, _chunks = read_glb(MANNEQUIN_RIG)
        blob = bytearray(blob)
        doc = copy.deepcopy(doc)
        source = doc["animations"][0]
        good = copy.deepcopy(source)
        good["name"] = "elbow_test"
        bad = _constant_action(doc, blob, source, "attack")
        doc["animations"] = [good, bad]
        return _pack(doc, bytes(blob))

    def _variant_all_root_root_bend(self) -> bytes:
        _raw, doc, blob, _chunks = read_glb(BLENDER_RIG)
        blob = bytearray(blob)
        doc = copy.deepcopy(doc)
        attrs = doc["meshes"][0]["primitives"][0]["attributes"]
        count = len(GlbDocument(doc, bytes(blob)).accessor(attrs["WEIGHTS_0"]))
        _rewrite_accessor(doc, blob, attrs["WEIGHTS_0"], [(1.0, 0.0, 0.0, 0.0)] * count)
        _rewrite_accessor(doc, blob, attrs["JOINTS_0"], [(0, 0, 0, 0)] * count)
        doc["animations"][0]["name"] = "root_bend"
        return _pack(doc, bytes(blob))

    def test_old_r6_bad_rig_v0002_cache_is_never_reused_or_activated(self) -> None:
        variants = [
            ("r8_01_rig_bad_late", self._variant_good_and_bad(), "attack"),
            ("r8_02_rig_renamed_stationary", self._variant_all_root_root_bend(), "root_bend"),
        ]
        for index, (name, raw, bad_clip) in enumerate(variants):
            with self.subTest(name=name):
                # Each subtest runs in an isolated workspace/client so versions do not mix.
                sub_workspace = self.root / f"old_cache_rig_{index}"
                sub_settings = load_settings(
                    repo_root=REPO, workspace_root=sub_workspace, api_token=TOKEN,
                    blender_path=BLENDER, godot_path=GODOT,
                )
                with TestClient(create_app(sub_settings)) as client:
                    imported = client.post(
                        "/api/assets/import",
                        params={"filename": f"{name}.glb", "name": name, "kind": "humanoid"},
                        headers=AUTH, content=raw,
                    )
                    self.assertEqual(imported.status_code, 200, imported.text)
                    asset_id = imported.json()["asset"]["id"]
                    source = db.get_version(sub_settings, asset_id, "v0001") or {}
                    source_glb = Path(str(source["glb_path"]))
                    parent_sha = sha256_file(source_glb)
                    template = template_by_id("standard_humanoid_18", sub_settings.templates_path)
                    payload = {**pipeline.normalize_params({}), "template_fingerprint": pipeline._fingerprint(template)}
                    with patch.object(pipeline, "TOOLCHAIN_SIGNATURE", "was-p2-blender53-godot48-r6"):
                        old_key = pipeline.make_cache_key("rig", parent_sha, payload, parent_version="v0001")
                    new_key = pipeline.make_cache_key("rig", parent_sha, payload, parent_version="v0001")
                    self.assertNotEqual(old_key, new_key)
                    seed_dir = sub_workspace / "versions" / asset_id
                    # Seed helper expects self.workspace; seed manually in this isolated workspace.
                    version_dir = seed_dir / "v0002"
                    version_dir.mkdir(parents=True)
                    model_path = version_dir / "model.glb"
                    shutil.copy2(source_glb, model_path)
                    artifact_sha = sha256_file(model_path)
                    manifest_path = version_dir / "manifest.json"
                    manifest = {
                        "schema_version": 1, "asset_id": asset_id, "version": "v0002", "operation": "rig",
                        "parent_version": "v0001", "cache_key": old_key, "input_artifact_sha256": parent_sha,
                        "glb": {"path": "model.glb", "sha256": artifact_sha, "bytes": model_path.stat().st_size},
                        "files": [], "inspection": pipeline.compact_inspection(inspect_glb(model_path)),
                        "rig": {"bones": int((inspect_glb(model_path).get("rig") or {}).get("joint_count") or 0)},
                        "actions": list((inspect_glb(model_path).get("animations") or {}).get("names") or []),
                        "godot": {"ok": True, "result": {"clips": [bad_clip], "deformation_checks": {bad_clip: {"passed": True, "duration_seconds": 1.0}}}},
                        "producer": {"toolchain": "was-p2-blender53-godot48-r6", "job_id": "job_old_r6_bad_v0002"},
                    }
                    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    db.add_version(
                        sub_settings, asset_id=asset_id, version="v0002", operation="rig", parent_version="v0001",
                        state="published", cache_key=old_key, source_sha256=parent_sha, artifact_sha256=artifact_sha,
                        glb_path=str(model_path), manifest_path=str(manifest_path), report_path=str(manifest_path),
                    )
                    pipeline._write_published_pointer(
                        sub_settings, asset_id=asset_id, version="v0002", glb_path=str(model_path),
                        manifest_path=str(manifest_path), glb_sha256=artifact_sha, expected_previous=None,
                    )
                    self.assertTrue((sub_workspace / "published" / asset_id / "current.json").is_file())
                    created = client.post("/api/jobs", headers=AUTH, json={"type": "rig", "asset_id": asset_id, "params": {}})
                    self.assertEqual(created.status_code, 200, created.text)
                    job = self._wait_job(client, created.json()["id"])
                    self.assertEqual(job["state"], "failed", job)
                    self.assertIn(bad_clip, str(job.get("error_message") or ""))
                    self.assertFalse(bool((job.get("result") or {}).get("cache_hit")))
                    detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                    self.assertEqual([v["version"] for v in detail["versions"]], ["v0002", "v0001"])
                    self.assertEqual(sha256_file(model_path), artifact_sha)

    def test_old_r6_bad_action_v0003_cache_is_not_reused_and_new_v0004_is_correct(self) -> None:
        with self._client() as client:
            asset_id = self._import_bytes(client, MANNEQUIN_RIG.read_bytes(), name="R8 old r6 bad v0003")
            rigged = self._rig_job(client, asset_id)
            self.assertEqual(rigged["state"], "passed", rigged.get("error_message"))
            v2 = db.get_version(self.settings, asset_id, "v0002") or {}
            v2_glb = Path(str(v2["glb_path"]))
            v2_manifest = json.loads(Path(str(v2["manifest_path"])).read_text(encoding="utf-8"))
            parent_sha = sha256_file(v2_glb)
            templates = load_templates(self.settings.templates_path)
            sockets = templates.get("sockets") or []
            definitions = [next(item for item in templates.get("actions", []) if item.get("id") == "idle")]
            cache_payload = {
                "actions": ["idle"], "action_policy": "only_missing", "allow_replace_manual": False,
                "template_id": "standard_humanoid_18", "definitions": definitions, "sockets": sockets,
                "manual_ids": [], "source_actions": [str(x) for x in (v2_manifest.get("actions") or [])],
                "source_action_metadata": [],
            }
            with patch.object(pipeline, "TOOLCHAIN_SIGNATURE", "was-p2-blender53-godot48-r6"):
                old_key = pipeline.make_cache_key("actions", parent_sha, cache_payload, parent_version="v0002")
            new_key = pipeline.make_cache_key("actions", parent_sha, cache_payload, parent_version="v0002")
            self.assertNotEqual(old_key, new_key)
            version_dir = self.workspace / "versions" / asset_id / "v0003"
            version_dir.mkdir(parents=True)
            model_path = version_dir / "model.glb"
            shutil.copy2(v2_glb, model_path)
            artifact_sha = sha256_file(model_path)
            manifest_path = version_dir / "manifest.json"
            manifest = {
                "schema_version": 1, "asset_id": asset_id, "asset_name": "old bad v0003", "kind": "humanoid",
                "version": "v0003", "operation": "actions", "parent_version": "v0002",
                "cache_key": old_key, "input_artifact_sha256": parent_sha, "parent_artifact_sha256": parent_sha,
                "glb": {"path": "model.glb", "sha256": artifact_sha, "bytes": model_path.stat().st_size},
                "files": [], "inspection": pipeline.compact_inspection(inspect_glb(model_path)),
                "rig": {"bones": 18}, "actions": ["elbow_test", "idle"],
                "action_policy": "only_missing", "allow_replace_manual": False, "manual_action_ids": [],
                "action_details": [{"id": "elbow_test", "source": "preserved"}, {"id": "idle", "source": "generated"}],
                "source_actions": cache_payload["source_actions"], "source_action_metadata": [],
                "godot": {"ok": True, "result": {"clips": ["idle"], "deformation_checks": {"idle": {"passed": True, "duration_seconds": 1.0}}}},
                "producer": {"toolchain": "was-p2-blender53-godot48-r6", "job_id": "job_old_r6_bad_v0003"},
            }
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            db.add_version(
                self.settings, asset_id=asset_id, version="v0003", operation="actions", parent_version="v0002",
                state="published", cache_key=old_key, source_sha256=str(v2.get("source_sha256") or parent_sha),
                artifact_sha256=artifact_sha, glb_path=str(model_path), manifest_path=str(manifest_path), report_path=str(manifest_path),
            )
            pipeline._write_published_pointer(
                self.settings, asset_id=asset_id, version="v0003", glb_path=str(model_path),
                manifest_path=str(manifest_path), glb_sha256=artifact_sha,
            )
            created = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "actions", "asset_id": asset_id, "params": {"actions": ["idle"], "action_policy": "only_missing", "source_version": "v0002"}},
            )
            self.assertEqual(created.status_code, 200, created.text)
            job = self._wait_job(client, created.json()["id"])
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            self.assertFalse(bool((job.get("result") or {}).get("cache_hit")))
            self.assertEqual((job.get("result") or {}).get("version"), "v0004")
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            latest = detail["latest"]
            self.assertEqual(latest["version"], "v0004")
            self.assertEqual(set(latest["manifest"]["actions"]), {"elbow_test", "idle"})
            checks = latest["manifest"]["godot"]["result"]["deformation_checks"]
            self.assertEqual(set(checks), {"elbow_test", "idle"})
            self.assertTrue(all(item["passed"] for item in checks.values()), checks)
            self.assertGreater(float(checks["elbow_test"]["max_deformation_m"]), 0.05)
            self.assertAlmostEqual(float(checks["elbow_test"]["duration_seconds"]), 1.0, delta=0.02)
            self.assertEqual(sha256_file(model_path), artifact_sha)

    def test_original_mannequin_rig_plus_idle_batch_preserves_elbow_test_and_checks_all_clips(self) -> None:
        with self._client() as client:
            asset_id = self._import_bytes(client, MANNEQUIN_RIG.read_bytes(), name="R8 original mannequin")
            rigged = self._rig_job(client, asset_id)
            self.assertEqual(rigged["state"], "passed", rigged.get("error_message"))
            self.assertEqual(rigged["result"]["version"], "v0002")
            v2 = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["latest"]
            v2_glb = Path(v2["glb_path"])
            before = self._verify_published(v2_glb, ["elbow_test"])
            self.assertTrue(before["ok"], before.get("errors"))
            elbow_before = before["godot_result"]["deformation_checks"]["elbow_test"]
            self.assertGreater(float(elbow_before["max_deformation_m"]), 0.05)
            self.assertAlmostEqual(float(elbow_before["duration_seconds"]), 1.0, delta=0.02)

            status, payload, batch_id = self._batch_add_idle(client, asset_id)
            self.assertEqual(status, 200, payload)
            jobs = payload.get("jobs") or []
            self.assertTrue(jobs, payload)
            batch_job = self._wait_job(client, jobs[0]["id"])
            self.assertEqual(batch_job["state"], "passed", batch_job.get("error_message"))
            snapshot = client.get(f"/api/batches/{batch_id}", headers=AUTH).json()
            self.assertEqual(snapshot["rows"][0]["state"], "passed")
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0003")
            manifest = detail["latest"]["manifest"]
            self.assertEqual(set(manifest.get("actions") or []), {"elbow_test", "idle"})
            godot = manifest.get("godot") or {}
            self.assertTrue(godot.get("ok"))
            result = godot.get("result") or {}
            checks = result.get("deformation_checks") or {}
            self.assertEqual(set(checks), {"elbow_test", "idle"}, checks)
            self.assertTrue(result.get("coverage_complete"), result)
            self.assertEqual(result.get("rule_version"), "godot-animation-coverage-v2", result)
            self.assertTrue(checks["elbow_test"]["passed"], checks["elbow_test"])
            self.assertTrue(checks["idle"]["passed"], checks["idle"])
            self.assertGreater(float(checks["elbow_test"]["max_deformation_m"]), 0.05, checks["elbow_test"])
            self.assertGreater(float(checks["idle"]["max_deformation_m"]), 0.005, checks["idle"])
            self.assertAlmostEqual(float(checks["elbow_test"]["duration_seconds"]), 1.0, delta=0.02)
            self.assertAlmostEqual(float(checks["idle"]["duration_seconds"]), 1.0, delta=0.02)
            full = self._verify_published(Path(detail["latest"]["glb_path"]), sorted(manifest["actions"]))
            self.assertTrue(full["ok"], full.get("errors"))
            full_checks = full["godot_result"]["deformation_checks"]
            self.assertEqual(set(full_checks), {"elbow_test", "idle"})
            self.assertTrue(all(item["passed"] for item in full_checks.values()), full_checks)
            self.assertEqual(sha256_file(MANNEQUIN_RIG), self.original_sha)

    def test_two_good_preserved_clips_plus_idle_all_keep_duration_and_deformation(self) -> None:
        raw = self._variant_two_good()
        self.assertTrue(inspect_glb(self._write_temp("two_good", raw))["ok"])
        with self._client() as client:
            asset_id = self._import_bytes(client, raw, name="R8 two good plus idle")
            acted = self._action_job(client, asset_id)
            self.assertEqual(acted["state"], "passed", acted.get("error_message"))
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            manifest = detail["latest"]["manifest"]
            self.assertEqual(set(manifest["actions"]), {"elbow_test", "elbow_copy", "idle"})
            result = manifest["godot"]["result"]
            checks = result["deformation_checks"]
            self.assertEqual(set(checks), {"elbow_test", "elbow_copy", "idle"}, checks)
            self.assertTrue(result.get("coverage_complete"), result)
            for name in ("elbow_test", "elbow_copy"):
                self.assertTrue(checks[name]["passed"], checks[name])
                self.assertGreater(float(checks[name]["max_deformation_m"]), 0.05, checks[name])
                self.assertAlmostEqual(float(checks[name]["duration_seconds"]), 1.0, delta=0.02)
            self.assertTrue(checks["idle"]["passed"], checks["idle"])
            self.assertAlmostEqual(float(checks["idle"]["duration_seconds"]), 1.0, delta=0.02)

    def test_batch_with_bad_preserved_clip_fails_without_new_version_pointer_or_cache(self) -> None:
        raw = self._variant_good_and_bad()
        self.assertTrue(inspect_glb(self._write_temp("good_and_bad", raw))["ok"])
        with self._client() as client:
            asset_id = self._import_bytes(client, raw, name="R8 bad preserved plus idle")
            status, payload, _batch_id = self._batch_add_idle(client, asset_id)
            if status == 200 and payload.get("jobs"):
                job = self._wait_job(client, payload["jobs"][0]["id"])
                self.assertEqual(job["state"], "failed", job)
                self.assertIn("attack", str(job.get("error_message") or ""))
            else:
                self.assertIn(status, {400, 409}, payload)
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual([v["version"] for v in detail["versions"]], ["v0001"])
            self.assertFalse((self.workspace / "published" / asset_id / "current.json").exists())
            retry_status, retry_payload, _retry_batch_id = self._batch_add_idle(client, asset_id)
            if retry_status == 200 and retry_payload.get("jobs"):
                retry_job = self._wait_job(client, retry_payload["jobs"][0]["id"])
                self.assertEqual(retry_job["state"], "failed", retry_job)
                self.assertFalse(bool((retry_job.get("result") or {}).get("cache_hit")))
            detail_after = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual([v["version"] for v in detail_after["versions"]], ["v0001"])

    def _write_temp(self, name: str, raw: bytes) -> Path:
        path = self.root / f"{name}.glb"
        path.write_bytes(raw)
        return path


if __name__ == "__main__":
    unittest.main()
