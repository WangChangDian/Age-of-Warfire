from __future__ import annotations

import json
import shutil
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
from warfire_asset_studio.glb_inspect import sha256_file
from warfire_asset_studio.templates import load_template_bundle
try:
    from round11_batch4_helpers import create_confirmed_draft, rig_params
except ImportError:  # package-style execution
    from .round11_batch4_helpers import create_confirmed_draft, rig_params

REPO = Path(__file__).resolve().parents[4]
FIXTURE = REPO / "WarfireAssetStudio" / "examples" / "mannequin_static.glb"
TOKEN = "was-remediation-test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class RemediationBase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_remediation_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            api_token=TOKEN,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def client(self) -> TestClient:
        return TestClient(create_app(self.settings))

    @staticmethod
    def wait_job(client: TestClient, job_id: str, timeout: float = 30.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
            if job["state"] in {"passed", "failed", "cancelled", "interrupted"}:
                return job
            time.sleep(0.05)
        raise TimeoutError(job_id)

    def import_fixture(self, client: TestClient, name: str = "整改测试资产", kind: str = "humanoid") -> str:
        response = client.post(
            "/api/assets/import",
            params={"filename": FIXTURE.name, "name": name, "kind": kind},
            headers=AUTH,
            content=FIXTURE.read_bytes(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["asset"]["id"]


class PublishRecoveryTests(RemediationBase):
    def _seed_asset(self) -> tuple[dict, Path]:
        db.init_db(self.settings)
        asset = db.create_asset(self.settings, name="发布恢复资产", kind="static")
        staged = self.root / "staged.glb"
        shutil.copy2(FIXTURE, staged)
        db.add_version(
            self.settings,
            asset_id=asset["id"],
            version="v0001",
            operation="import",
            source_sha256=sha256_file(staged),
            glb_path=str(staged),
        )
        return db.get_asset(self.settings, asset["id"]) or asset, staged

    def test_db_insert_failure_burns_version_and_leaves_no_orphan(self) -> None:
        asset, staged = self._seed_asset()
        source = db.get_version(self.settings, asset["id"], "v0001") or {}
        original = db.add_version

        def flaky(*args, **kwargs):
            if kwargs.get("version") == "v0002":
                raise RuntimeError("simulated sqlite failure after allocation")
            return original(*args, **kwargs)

        with patch.object(db, "add_version", side_effect=flaky):
            with self.assertRaises(RuntimeError):
                pipeline._publish_version(
                    self.settings,
                    asset=asset,
                    source_version=source,
                    operation="static_export",
                    cache_key="cache-recovery-a",
                    job_id="job_recovery_a",
                    staged_glb=staged,
                    manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
                    artifacts={},
                )
        orphan = self.workspace / "versions" / asset["id"] / "v0002"
        self.assertFalse(orphan.exists())
        published = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="cache-recovery-a",
            job_id="job_recovery_b",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
        )
        self.assertEqual(published["version"], "v0003")
        self.assertEqual((db.get_version(self.settings, asset["id"], "v0003") or {}).get("state"), "published")

    def test_failure_after_rename_is_reconciled_without_duplicate_version(self) -> None:
        asset, staged = self._seed_asset()
        source = db.get_version(self.settings, asset["id"], "v0001") or {}
        original = db.activate_version
        calls = {"n": 0}

        def fail_once(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("simulated sqlite failure after rename")
            return original(*args, **kwargs)

        with patch.object(db, "activate_version", side_effect=fail_once):
            with self.assertRaises(RuntimeError):
                pipeline._publish_version(
                    self.settings,
                    asset=asset,
                    source_version=source,
                    operation="static_export",
                    cache_key="cache-recovery-b",
                    job_id="job_recovery_c",
                    staged_glb=staged,
                    manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
                    artifacts={},
                )
        version_dir = self.workspace / "versions" / asset["id"] / "v0002"
        self.assertFalse(version_dir.exists())
        self.assertIsNone(db.get_version(self.settings, asset["id"], "v0002"))
        outbox = db.list_activation_outbox(self.settings, asset_id=asset["id"])
        self.assertTrue(any(row.get("status") == "aborted" for row in outbox))
        # An aborted outbox must never auto-publish on restart; an explicit
        # new publish allocates a fresh version and succeeds normally.
        pipeline.reconcile_workspace_state(self.settings, asset["id"])
        self.assertIsNone(db.get_version(self.settings, asset["id"], "v0002"))
        recovered = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="cache-recovery-b",
            job_id="job_recovery_d",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
        )
        self.assertEqual(recovered["version"], "v0003")
        rows = db.list_versions_by_state(self.settings, asset_id=asset["id"])
        self.assertEqual(len([r for r in rows if r.get("operation") == "static_export"]), 1)
        self.assertEqual((db.get_version(self.settings, asset["id"], "v0003") or {}).get("state"), "published")

    def test_cache_hit_validates_file_hash_and_rebuilds_when_corrupted(self) -> None:
        asset, staged = self._seed_asset()
        source = db.get_version(self.settings, asset["id"], "v0001") or {}
        first = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="cache-integrity",
            job_id="job_integrity_a",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
        )
        second = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="cache-integrity",
            job_id="job_integrity_b",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
        )
        self.assertEqual(first["version"], second["version"])
        Path(first["glb_path"]).write_bytes(b"corrupted-cache-output")
        third = pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key="cache-integrity",
            job_id="job_integrity_c",
            staged_glb=staged,
            manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
            artifacts={},
        )
        self.assertNotEqual(third["version"], first["version"])
        self.assertEqual((db.get_asset(self.settings, asset["id"]) or {}).get("latest_version"), third["version"])


class BackendIntegrationRemediationTests(RemediationBase):
    def test_library_seed_uses_validated_template_bundle_hash(self) -> None:
        db.init_db(self.settings)
        bundle = load_template_bundle(self.settings.templates_path)
        with db.get_conn(self.settings) as conn:
            stored = conn.execute("SELECT value FROM meta WHERE key='template_sha256'").fetchone()
        self.assertEqual(stored["value"], bundle.sha256)
        library = db.list_library(self.settings, "action")
        self.assertEqual(
            {item["id"] for item in library},
            {f"action:{action['id']}" for action in bundle.document["actions"]},
        )
        self.assertEqual(len(db.list_library(self.settings, "rig")), len(bundle.document["rig_templates"]))

    def test_rollback_and_promote_existing_immutable_versions_with_audit(self) -> None:
        with self.client() as client:
            asset_id = self.import_fixture(client, "回滚验证资产", "static")
            asset = db.get_asset(self.settings, asset_id) or {}
            source = db.get_version(self.settings, asset_id, "v0001") or {}
            staged = self.root / "publish.glb"
            shutil.copy2(FIXTURE, staged)
            v2 = pipeline._publish_version(
                self.settings,
                asset=asset,
                source_version=source,
                operation="static_export",
                cache_key="promote-a",
                job_id="job_promote_a",
                staged_glb=staged,
                manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
                artifacts={},
            )
            v3 = pipeline._publish_version(
                self.settings,
                asset=asset,
                source_version=source,
                operation="static_export",
                cache_key="promote-b",
                job_id="job_promote_b",
                staged_glb=staged,
                manifest_payload={"inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}}, "rig_skipped": True},
                artifacts={},
            )
            self.assertEqual((v2["version"], v3["version"]), ("v0002", "v0003"))
            hashes = {
                v: sha256_file(Path((db.get_version(self.settings, asset_id, v) or {})["glb_path"]))
                for v in ("v0001", "v0002", "v0003")
            }
            rollback = client.post(
                f"/api/assets/{asset_id}/versions/v0002/rollback",
                headers=AUTH,
                json={"reason": "回退到已验证候选", "actor": "tester"},
            )
            self.assertEqual(rollback.status_code, 200, rollback.text)
            self.assertEqual(rollback.json()["asset"]["latest_version"], "v0002")
            pointer = self.workspace / "published" / asset_id / "current.json"
            self.assertEqual(json.loads(pointer.read_text(encoding="utf-8"))["version"], "v0002")
            promote = client.post(
                f"/api/assets/{asset_id}/versions/v0003/promote",
                headers=AUTH,
                json={"reason": "恢复最新通过版本", "actor": "tester"},
            )
            self.assertEqual(promote.status_code, 200, promote.text)
            self.assertEqual(promote.json()["asset"]["latest_version"], "v0003")
            for version, expected in hashes.items():
                row = db.get_version(self.settings, asset_id, version) or {}
                self.assertEqual(sha256_file(Path(row["glb_path"])), expected)
            audits = db.list_version_audit_events(self.settings, asset_id)
            self.assertEqual([(e["action"], e["to_version"]) for e in audits[:2]], [("promote", "v0003"), ("rollback", "v0002")])
            # Original immutable import can also be restored.
            back_to_import = client.post(
                f"/api/assets/{asset_id}/versions/v0001/rollback",
                headers=AUTH,
                json={"reason": "恢复原始导入", "actor": "tester"},
            )
            self.assertEqual(back_to_import.status_code, 200, back_to_import.text)
            self.assertEqual(back_to_import.json()["asset"]["latest_version"], "v0001")

    def test_cancel_atomic_put_explicit_version_and_corrupt_manifest(self) -> None:
        db.init_db(self.settings)
        with self.client() as client:
            first_id = self.import_fixture(client, "取消原子件 A")
            # R11-B4.1: obtain the authoritative rig through the explicit
            # single-asset pre-bind confirmation; batch then exercises a real
            # equip job that can be cancelled while queued.
            authority_draft = create_confirmed_draft(client, first_id, headers=AUTH, auto_ground=True)
            authority_job = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": first_id, "params": rig_params(authority_draft, auto_ground=True)},
            )
            self.assertEqual(authority_job.status_code, 200, authority_job.text)
            authority_done = self.wait_job(client, authority_job.json()["id"], timeout=120.0)
            self.assertEqual(authority_done["state"], "passed", authority_done.get("error_message"))
            client.post("/api/queue/pause", headers=AUTH).raise_for_status()
            second_id = self.import_fixture(client, "取消原子件 B", kind="building")
            options = {
                "steps": {"rig": False, "equip": True, "action": False},
                "required_equipment_slots": ["hand.R"],
                "equipment_defaults": {"hand.R": "equipment.bronze_sword"},
                "skip_blocked": True,
            }
            snap = client.post(
                "/api/batches",
                headers=AUTH,
                json={"name": "取消测试", "asset_ids": [first_id], "selected_asset_ids": [first_id], "options": options},
            ).json()
            run = client.post(
                f"/api/batches/{snap['id']}/execute",
                headers=AUTH,
                json={"revision": snap["revision"]},
            )
            self.assertEqual(run.status_code, 200, run.text)
            job_id = run.json()["jobs"][0]["id"]
            cancelled = client.post(f"/api/jobs/{job_id}/cancel", headers=AUTH)
            self.assertEqual(cancelled.status_code, 200, cancelled.text)
            after_cancel = client.get(f"/api/batches/{snap['id']}", headers=AUTH).json()
            self.assertEqual(after_cancel["rows"][0]["state"], "cancelled")
            self.assertEqual(after_cancel["state"], "cancelled")
            self.assertEqual(after_cancel["execution_counts"]["cancelled"], 1)
            retry = client.post(
                f"/api/batches/{snap['id']}/execute",
                headers=AUTH,
                json={"revision": after_cancel["revision"]},
            )
            self.assertEqual(retry.status_code, 200, retry.text)
            retry_job = retry.json()["jobs"][0]["id"]
            client.post(f"/api/jobs/{retry_job}/cancel", headers=AUTH).raise_for_status()
            client.post("/api/queue/resume", headers=AUTH).raise_for_status()

            # Multi-row PUT must validate every row before writing anything.
            atomic = client.post(
                "/api/batches",
                headers=AUTH,
                json={
                    "name": "原子更新",
                    "asset_ids": [first_id, second_id],
                    "selected_asset_ids": [first_id, second_id],
                    "options": options,
                },
            ).json()
            bad = client.put(
                f"/api/batches/{atomic['id']}",
                headers=AUTH,
                json={
                    "revision": atomic["revision"],
                    "row_overrides": {
                        first_id: {"actions": ["idle"]},
                        "missing_asset": {"actions": ["walk"]},
                    },
                },
            )
            self.assertEqual(bad.status_code, 404)
            unchanged = client.get(f"/api/batches/{atomic['id']}", headers=AUTH).json()
            self.assertEqual(unchanged["revision"], atomic["revision"])
            first_row = next(r for r in unchanged["rows"] if r["asset_id"] == first_id)
            self.assertEqual(first_row.get("overrides"), {})

            # Explicit missing source_version must fail instead of resolving v0001.
            explicit = client.post(
                "/api/jobs",
                headers=AUTH,
                json={"type": "inspect", "asset_id": first_id, "params": {"source_version": "v9999"}},
            ).json()
            explicit_done = self.wait_job(client, explicit["id"])
            self.assertEqual(explicit_done["state"], "failed")
            self.assertNotIn("version", explicit_done.get("result") or {})

            # Corrupt inspection report must block batch precheck with a stable reason.
            detail = client.get(f"/api/assets/{first_id}", headers=AUTH).json()
            report_path = Path(detail["versions"][0]["report_path"])
            report_path.write_text("{broken", encoding="utf-8")
            corrupt = client.post(
                "/api/batches",
                headers=AUTH,
                json={"name": "损坏 manifest", "asset_ids": [first_id], "selected_asset_ids": [first_id], "options": options},
            ).json()
            self.assertEqual(corrupt["rows"][0]["state"], "blocked")
            self.assertEqual(corrupt["rows"][0]["reason_code"], "manifest_corrupt")

    def test_health_is_public_and_websocket_requires_one_time_ticket(self) -> None:
        with self.client() as client:
            self.assertEqual(client.get("/api/health").status_code, 200)
            self.assertEqual(client.get("/api/assets").status_code, 401)
            response = client.post("/api/ws/ticket", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            ticket = response.json()["ticket"]
            with client.websocket_connect(f"/api/ws?ticket={ticket}") as socket:
                pass
            # Long-lived bearer token in the query is no longer accepted.
            with self.assertRaises(Exception):
                with client.websocket_connect(f"/api/ws?token={TOKEN}") as socket:
                    socket.receive_json()


if __name__ == "__main__":
    unittest.main()
