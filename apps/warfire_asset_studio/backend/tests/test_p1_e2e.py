from __future__ import annotations

import json
import os
import shutil
import struct
import tempfile
import time
import unittest
import warnings
from pathlib import Path

from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import db
from warfire_asset_studio.api import create_app
try:
    from round11_batch4_helpers import create_confirmed_draft, rig_params
except ImportError:  # package-style execution
    from .round11_batch4_helpers import create_confirmed_draft, rig_params
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb, sha256_file

REPO = Path(__file__).resolve().parents[4]
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
TOKEN = "was-test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _glb_bin_chunk(path: Path) -> bytes:
    raw = path.read_bytes()
    json_len = struct.unpack_from("<I", raw, 12)[0]
    offset = 20 + json_len
    while offset + 8 <= len(raw):
        length, kind = struct.unpack_from("<I4s", raw, offset)
        if kind == b"BIN\x00":
            return raw[offset + 8 : offset + 8 + length]
        offset += 8 + length
    raise AssertionError(f"GLB 缺少 BIN chunk: {path}")


class P1EndToEndTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_p1_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            api_token=TOKEN,
            blender_path=BLENDER,
            godot_path=GODOT,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def client(self, settings=None):
        return TestClient(create_app(settings or self.settings))

    def wait_job(self, client: TestClient, job_id: str, timeout: float = 90.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            job = response.json()
            if job["state"] in {"passed", "failed", "interrupted", "cancelled"}:
                return job
            time.sleep(0.2)
        self.fail(f"job timeout: {job_id}")

    def confirm_candidate_if_needed(self, client: TestClient, asset_id: str, job: dict) -> None:
        result = job.get("result") or {}
        if not result.get("candidate"):
            return
        version = str(result.get("version") or "")
        response = client.post(
            f"/api/assets/{asset_id}/versions/{version}/confirm",
            headers=AUTH,
            json={"actor": "p1-test", "reason": "确认估算 rest 候选后检查发布产物"},
        )
        self.assertEqual(response.status_code, 200, response.text)

    def import_bytes(self, client: TestClient, path: Path, *, name: str, kind: str) -> dict:
        response = client.post(
            "/api/assets/import",
            params={"filename": path.name, "name": name, "kind": kind},
            headers=AUTH,
            content=path.read_bytes(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_environment_probe_is_honest(self) -> None:
        with self.client() as client:
            env = client.get("/api/environment", headers=AUTH)
            self.assertEqual(env.status_code, 200)
            data = env.json()
            self.assertTrue(data["offline_ready"])
            self.assertFalse(data["paid_cloud_enabled"])
            by_id = {x["id"]: x for x in data["core_tools"]}
            self.assertTrue(by_id["blender"]["ready"])
            self.assertTrue(by_id["godot"]["ready"])
            optional = {x["id"]: x for x in data["optional_tools"]}
            self.assertFalse(optional["unirig"]["ready"])
            self.assertIn("模板", optional["unirig"]["fallback"])

    def test_mannequin_static_rig_export_godot_cache_and_versions(self) -> None:
        source = FIXTURES / "mannequin_static.glb"
        original_sha = sha256_file(source)
        with self.client() as client:
            imported = self.import_bytes(client, source, name="P1 静态人偶", kind="humanoid")
            self.assertFalse(imported["deduplicated"])
            asset = imported["asset"]
            asset_id = asset["id"]
            self.assertEqual(asset["versions"][0]["version"], "v0001")
            inspection = imported["inspection"]
            self.assertTrue(inspection["ok"])
            self.assertFalse(inspection["rig"]["has_skin"])
            self.assertEqual(inspection["topology"]["boundary_edges"], 0)

            draft = create_confirmed_draft(
                client, asset_id, headers=AUTH, auto_ground=True, target_height=None,
            )
            base_rig_params = rig_params(draft, auto_ground=True)
            created = client.post(
                "/api/jobs",
                headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": base_rig_params},
            )
            self.assertEqual(created.status_code, 200, created.text)
            job = self.wait_job(client, created.json()["id"])
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            result = job["result"]
            self.assertEqual(result["version"], "v0002")
            self.assertFalse(result["cache_hit"])
            self.assertTrue(result["godot_ok"])
            self.assertEqual(result["actions"], ["elbow_test"])
            self.assertFalse(result["reused_existing_rig"])
            self.assertTrue(any("模板绑定与自动权重" in e["message"] for e in job["events"]))
            self.assertTrue(any("Godot 导入验证" in e["message"] for e in job["events"]))

            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(len(detail["versions"]), 2)
            latest = detail["latest"]
            self.assertEqual(latest["version"], "v0002")
            manifest = latest["manifest"]
            self.assertFalse(manifest["formal_gameplay_asset"])
            self.assertTrue(manifest["manual_art_review_required"])
            self.assertEqual(manifest["rig"]["bones"], 18)
            self.assertEqual(manifest["actions"], ["elbow_test"])
            self.assertEqual(manifest["godot"]["result"]["bones"], 18)
            self.assertEqual(manifest["godot"]["result"]["binds"], 18)
            self.assertAlmostEqual(manifest["godot"]["result"]["right_forearm_delta_deg"], 65.0, delta=0.5)

            glb_resp = client.get(latest["glb_url"], headers=AUTH)
            self.assertEqual(glb_resp.status_code, 200)
            self.assertEqual(glb_resp.headers["content-type"].split(";")[0], "model/gltf-binary")
            self.assertGreater(len(glb_resp.content), 100_000)
            out_file = self.root / "fetched.glb"
            out_file.write_bytes(glb_resp.content)
            out_report = inspect_glb(out_file)
            self.assertTrue(out_report["ok"])
            self.assertTrue(out_report["rig"]["has_skin"])
            self.assertEqual(out_report["rig"]["joint_count"], 18)
            self.assertEqual(out_report["rig"]["unweighted_vertices"], 0)
            self.assertEqual(out_report["animations"]["names"], ["elbow_test"])
            # Original fixture never written, source version read-only copy unchanged.
            self.assertEqual(sha256_file(source), original_sha)
            source_version = next(v for v in detail["versions"] if v["version"] == "v0001")
            self.assertEqual(sha256_file(Path(source_version["glb_path"])), original_sha)

            # Repeated identical job is a real content-hash cache hit.
            cached_job = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": base_rig_params},
            ).json()
            cached_done = self.wait_job(client, cached_job["id"])
            self.assertEqual(cached_done["state"], "passed", cached_done.get("error_message"))
            self.assertTrue(cached_done["result"]["cache_hit"])
            self.assertEqual(cached_done["result"]["version"], "v0002")
            detail2 = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(len(detail2["versions"]), 2)

            # Changed parameter creates a new retained version, old version remains.
            target_draft = create_confirmed_draft(
                client, asset_id, headers=AUTH, auto_ground=True, target_height=1.8,
            )
            changed = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": rig_params(target_draft, auto_ground=True, target_height=1.8)},
            ).json()
            changed_done = self.wait_job(client, changed["id"])
            self.assertEqual(changed_done["state"], "passed", changed_done.get("error_message"))
            self.assertEqual(changed_done["result"]["version"], "v0003")
            self.assertFalse(changed_done["result"]["cache_hit"])
            detail3 = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            versions = {v["version"]: v for v in detail3["versions"]}
            self.assertEqual(set(versions), {"v0001", "v0002", "v0003"})
            self.assertTrue(Path(versions["v0002"]["glb_path"]).is_file())
            self.assertTrue(Path(versions["v0003"]["glb_path"]).is_file())
            self.assertNotEqual(versions["v0002"]["manifest"]["glb"]["sha256"], versions["v0003"]["manifest"]["glb"]["sha256"])

    def test_existing_rig_skips_rebind_and_preserves_bytes(self) -> None:
        source = FIXTURES / "mannequin_rig.glb"
        source_sha = sha256_file(source)
        with self.client() as client:
            imported = self.import_bytes(client, source, name="已绑定人偶", kind="humanoid")
            asset_id = imported["asset"]["id"]
            self.assertTrue(imported["inspection"]["rig"]["has_skin"])
            job = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {}},
            ).json()
            done = self.wait_job(client, job["id"])
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            self.assertTrue(done["result"]["reused_existing_rig"])
            self.assertEqual(done["result"]["version"], "v0002")
            self.assertTrue(done["result"].get("candidate"))
            self.confirm_candidate_if_needed(client, asset_id, done)
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            published = next(v for v in detail["versions"] if v["version"] == "v0002")
            published_path = Path(published["glb_path"])
            self.assertEqual(sha256_file(source), source_sha, "复用路径不得改写原始交接 GLB")
            self.assertNotEqual(sha256_file(published_path), source_sha, "新版本必须注入版本化 was_bone_rest，不能与旧字节伪装同一结果")
            self.assertEqual(_glb_bin_chunk(source), _glb_bin_chunk(published_path), "新增元数据不得重写网格/动画二进制载荷")
            self.assertEqual(published["manifest"]["glb"]["sha256"], sha256_file(published_path))
            self.assertEqual((published["manifest"].get("rest_record") or {}).get("schema_version"), 2)
            self.assertEqual(((inspect_glb(published_path).get("rig") or {}).get("rest_metadata") or {}).get("status"), "valid_v2")
            self.assertEqual(published["manifest"]["rig"]["reused_existing_rig"], True)
            self.assertEqual(published["manifest"]["godot"]["result"]["bones"], 18)
            self.assertEqual(published["manifest"]["godot"]["result"]["clips"], ["elbow_test"])
            self.assertAlmostEqual(published["manifest"]["godot"]["result"]["right_forearm_delta_deg"], 65.0, delta=0.5)

    def test_textured_existing_animation_keeps_bytes_and_skips_rebind(self) -> None:
        source = BASELINE / "blender_rig.glb"
        source_sha = sha256_file(source)
        with self.client() as client:
            imported = self.import_bytes(client, source, name="带贴图动作基线", kind="humanoid")
            self.assertEqual(imported["inspection"]["summary"]["image_count"], 1)
            self.assertTrue(imported["inspection"]["rig"]["has_skin"])
            self.assertEqual(imported["inspection"]["animations"]["names"], ["bend"])
            job = client.post("/api/jobs", headers=AUTH, json={"type": "rig", "asset_id": imported["asset"]["id"], "params": {}}).json()
            done = self.wait_job(client, job["id"])
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            self.assertTrue(done["result"]["reused_existing_rig"])
            self.assertEqual(done["result"]["rest_estimated"], True)
            self.confirm_candidate_if_needed(client, imported["asset"]["id"], done)
            detail = client.get(f"/api/assets/{imported['asset']['id']}", headers=AUTH).json()
            published = next(v for v in detail["versions"] if v["version"] == "v0002")
            published_path = Path(published["glb_path"])
            self.assertEqual(sha256_file(source), source_sha, "复用路径不得改写原始基线 GLB")
            self.assertNotEqual(sha256_file(published_path), source_sha)
            self.assertEqual(_glb_bin_chunk(source), _glb_bin_chunk(published_path))
            self.assertEqual(published["manifest"]["glb"]["sha256"], sha256_file(published_path))
            self.assertEqual((published["manifest"].get("rest_record") or {}).get("schema_version"), 2)
            self.assertEqual(((inspect_glb(published_path).get("rig") or {}).get("rest_metadata") or {}).get("status"), "valid_v2")
            self.assertEqual(published["manifest"]["actions"], ["bend"])
            godot = published["manifest"]["godot"]["result"]
            self.assertEqual(godot["bones"], 2)
            self.assertEqual(godot["binds"], 2)
            self.assertEqual(godot["sampled_clip"], "bend")
            self.assertTrue(godot["ok"])

    def test_static_building_bypasses_rig_and_actions(self) -> None:
        source = BASELINE / "static.glb"
        source_sha = sha256_file(source)
        with self.client() as client:
            imported = self.import_bytes(client, source, name="静态建筑测试样本", kind="building")
            asset_id = imported["asset"]["id"]
            # Rig request on a static asset is rejected with a clear action hint.
            bad = client.post("/api/jobs", headers=AUTH, json={"type": "rig", "asset_id": asset_id, "params": {}})
            self.assertEqual(bad.status_code, 409)
            self.assertIn("静态", bad.json()["detail"])
            job = client.post("/api/jobs", headers=AUTH, json={"type": "static_export", "asset_id": asset_id, "params": {}}).json()
            done = self.wait_job(client, job["id"])
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            self.assertTrue(done["result"]["rig_skipped"])
            self.assertEqual(done["result"]["version"], "v0002")
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            published = next(v for v in detail["versions"] if v["version"] == "v0002")
            self.assertEqual(sha256_file(Path(published["glb_path"])), source_sha)
            report = inspect_glb(Path(published["glb_path"]))
            self.assertFalse(report["rig"]["has_skin"])
            self.assertEqual(report["animations"]["count"], 0)
            self.assertTrue(published["manifest"]["rig_skipped"])
            self.assertEqual(published["manifest"]["godot"]["result"]["mode"], "static")
            self.assertTrue(published["manifest"]["godot"]["result"]["ok"])

    def test_restart_retry_resumes_checkpoint_and_does_not_duplicate_version(self) -> None:
        # A missing executable now fails at preflight. Simulate a runtime
        # failure after the version check to exercise actual checkpoint reuse.
        broken = self.workspace / "godot-runtime-failure"
        broken.parent.mkdir(parents=True, exist_ok=True)
        broken.write_text('#!/bin/sh\nif [ "$1" = "--version" ]; then echo 4.8.stable.official; exit 0; fi\nexit 1\n')
        broken.chmod(0o755)
        broken_settings = load_settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            api_token=TOKEN,
            blender_path=BLENDER,
            godot_path=str(broken),
        )
        source = FIXTURES / "mannequin_static.glb"
        with self.client(broken_settings) as client:
            imported = self.import_bytes(client, source, name="恢复测试人偶", kind="humanoid")
            asset_id = imported["asset"]["id"]
            retry_draft = create_confirmed_draft(client, asset_id, headers=AUTH)
            job = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": rig_params(retry_draft)},
            ).json()
            failed = self.wait_job(client, job["id"])
            self.assertEqual(failed["state"], "failed")
            self.assertIn("Godot", failed.get("error_message") or "")
            completed = failed["checkpoint"]["completed"]
            self.assertIn("source_inspect", completed)
            self.assertIn("blender_bind", completed)
            self.assertIn("inspect_result", completed)
            self.assertNotIn("godot_verify", completed)
            job_id = failed["id"]

        # New app instance with valid tool paths + same SQLite workspace: retry resumes.
        with self.client(self.settings) as client:
            retry = client.post(f"/api/jobs/{job_id}/retry", headers=AUTH)
            self.assertEqual(retry.status_code, 200, retry.text)
            done = self.wait_job(client, job_id)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            self.assertEqual(done["attempt"], 2)
            self.assertEqual(done["result"]["version"], "v0002")
            event_types = [e["event_type"] for e in done["events"]]
            self.assertGreaterEqual(event_types.count("cache_hit_step"), 3)
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            published = [v for v in detail["versions"] if v["operation"] == "rig"]
            self.assertEqual(len(published), 1)
            self.assertTrue(Path(published[0]["glb_path"]).is_file())

    def test_corrupt_upload_rejected_and_retry_requires_terminal_state(self) -> None:
        with self.client() as client:
            bad = client.post("/api/assets/import?filename=bad.glb&kind=humanoid", headers=AUTH, content=b"not-a-glb")
            self.assertEqual(bad.status_code, 400)
            self.assertIn("GLB", bad.json()["detail"])
            imported = self.import_bytes(client, FIXTURES / "mannequin_static.glb", name="排队测试", kind="humanoid")
            queued_draft = create_confirmed_draft(client, imported["asset"]["id"], headers=AUTH)
            job = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": imported["asset"]["id"], "params": rig_params(queued_draft)},
            ).json()
            done = self.wait_job(client, job["id"])
            self.assertEqual(done["state"], "passed")
            retry = client.post(f"/api/jobs/{job['id']}/retry", headers=AUTH)
            self.assertEqual(retry.status_code, 409)


class GlbInspectorTests(unittest.TestCase):
    def test_mannequin_and_existing_rig_real_checks(self) -> None:
        static_report = inspect_glb(FIXTURES / "mannequin_static.glb")
        self.assertTrue(static_report["ok"])
        self.assertEqual(static_report["summary"]["vertex_count"], 2754)
        self.assertEqual(static_report["summary"]["triangle_count"], 5504)
        self.assertEqual(static_report["topology"]["boundary_edges"], 0)
        self.assertFalse(static_report["rig"]["has_skin"])
        rig_report = inspect_glb(FIXTURES / "mannequin_rig.glb")
        self.assertTrue(rig_report["ok"])
        self.assertTrue(rig_report["rig"]["has_skin"])
        self.assertEqual(rig_report["rig"]["joint_count"], 18)
        self.assertEqual(rig_report["rig"]["unweighted_vertices"], 0)
        self.assertEqual(rig_report["animations"]["names"], ["elbow_test"])

    def test_open_triangle_reports_boundary_warning(self) -> None:
        # Minimal valid GLB with one triangle: topology checker must report 3 boundary edges.
        positions = struct.pack("<9f", 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.25)
        normals = struct.pack("<9f", 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0)
        indices = struct.pack("<3H", 0, 1, 2) + b"\x00\x00"
        blob = positions + normals + indices
        doc = {
            "asset": {"version": "2.0"},
            "scene": 0,
            "scenes": [{"nodes": [0]}],
            "nodes": [{"name": "Open", "mesh": 0}],
            "meshes": [{"name": "Open", "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2, "material": 0}]}],
            "materials": [{"name": "Default"}],
            "buffers": [{"byteLength": len(blob)}],
            "bufferViews": [
                {"buffer": 0, "byteOffset": 0, "byteLength": len(positions), "target": 34962},
                {"buffer": 0, "byteOffset": len(positions), "byteLength": len(normals), "target": 34962},
                {"buffer": 0, "byteOffset": len(positions) + len(normals), "byteLength": 6, "target": 34963},
            ],
            "accessors": [
                {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 0.25]},
                {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC3"},
                {"bufferView": 2, "componentType": 5123, "count": 3, "type": "SCALAR"},
            ],
        }
        json_bytes = json.dumps(doc, separators=(",", ":")).encode()
        json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
        total = 12 + 8 + len(json_bytes) + 8 + len(blob)
        glb = struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes + struct.pack("<I4s", len(blob), b"BIN\x00") + blob
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "open.glb"
            p.write_bytes(glb)
            report = inspect_glb(p)
        self.assertTrue(report["ok"])
        self.assertEqual(report["topology"]["boundary_edges"], 3)
        self.assertEqual(report["topology"]["triangles"], 1)
        self.assertTrue(any(c["id"] == "mesh_integrity" and c["status"] == "warn" for c in report["checks"]))


if __name__ == "__main__":
    unittest.main()
