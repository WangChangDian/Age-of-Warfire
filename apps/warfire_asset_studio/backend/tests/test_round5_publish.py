from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from warfire_asset_studio import db, pipeline
from warfire_asset_studio.config import load_settings

REPO = Path(__file__).resolve().parents[4]
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"


class Round5PublishOutboxTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r5_publish_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(repo_root=REPO, workspace_root=self.workspace, api_token="round5-publish")
        db.init_db(self.settings)
        self.asset = db.create_asset(self.settings, name="R5 outbox", kind="building")
        self.asset_id = self.asset["id"]
        source = self.root / "source.glb"
        source.write_bytes((BASELINE / "static.glb").read_bytes())
        db.add_version(
            self.settings, asset_id=self.asset_id, version="v0001", operation="import", state="imported",
            source_sha256=pipeline.sha256_file(source), artifact_sha256=pipeline.sha256_file(source), glb_path=str(source),
        )
        self.publishing = self._seed_publishing("v0002")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _seed_publishing(self, version: str) -> dict:
        directory = self.workspace / "versions" / self.asset_id / version
        directory.mkdir(parents=True, exist_ok=True)
        glb = directory / "model.glb"
        glb.write_bytes((BASELINE / "static.glb").read_bytes())
        manifest = directory / "manifest.json"
        manifest.write_text(json.dumps({"schema_version": 1}) + "\n", encoding="utf-8")
        db.add_version(
            self.settings, asset_id=self.asset_id, version=version, operation="static_export", state="publishing",
            source_sha256=pipeline.sha256_file(BASELINE / "static.glb"),
            artifact_sha256=pipeline.sha256_file(glb), glb_path=str(glb), manifest_path=str(manifest),
        )
        return {"dir": directory, "glb": glb}

    def _outbox(self, *, status: str, previous_latest: str | None = "v0001") -> dict:
        outbox = db.create_activation_outbox(
            self.settings, asset_id=self.asset_id, version="v0002",
            pointer={"asset_id": self.asset_id, "version": "v0002", "glb": str(self.publishing["glb"]), "glb_sha256": pipeline.sha256_file(self.publishing["glb"])},
            previous_pointer=None, action="publish", actor="test", reason="round5",
            previous_latest_version=previous_latest,
        )
        db.update_activation_outbox(self.settings, int(outbox["id"]), status=status)
        return outbox

    def test_aborted_and_non_pointer_written_outboxes_never_activate(self) -> None:
        before = db.get_asset(self.settings, self.asset_id)
        aborted = self._outbox(status="aborted")
        with self.assertRaisesRegex(RuntimeError, "outbox 已中止"):
            db.activate_version(self.settings, self.asset_id, "v0002", outbox_id=int(aborted["id"]))
        pending = self._outbox(status="pending")
        with self.assertRaisesRegex(RuntimeError, "状态不允许激活"):
            db.activate_version(self.settings, self.asset_id, "v0002", outbox_id=int(pending["id"]))
        self.assertEqual(db.get_asset(self.settings, self.asset_id).get("latest_version"), before.get("latest_version"))
        self.assertEqual(db.get_version(self.settings, self.asset_id, "v0002").get("state"), "publishing")
        self.assertEqual(db.get_activation_outbox(self.settings, int(aborted["id"])).get("status"), "aborted")

    def test_expected_latest_cas_prevents_stale_activation_then_matching_value_succeeds(self) -> None:
        ready = self._outbox(status="pointer_written")
        with self.assertRaisesRegex(RuntimeError, "CAS 冲突"):
            db.activate_version(self.settings, self.asset_id, "v0002", outbox_id=int(ready["id"]), expected_latest_version="v9999")
        self.assertEqual(db.get_asset(self.settings, self.asset_id).get("latest_version"), "v0001")
        self.assertEqual(db.get_version(self.settings, self.asset_id, "v0002").get("state"), "publishing")
        result = db.activate_version(self.settings, self.asset_id, "v0002", outbox_id=int(ready["id"]))
        self.assertEqual(result["version"], "v0002")
        self.assertEqual(db.get_asset(self.settings, self.asset_id).get("latest_version"), "v0002")
        self.assertEqual(db.get_activation_outbox(self.settings, int(ready["id"])).get("status"), "completed")

    def test_publishing_row_without_pointer_written_outbox_is_quarantined_on_recovery(self) -> None:
        directory = Path(self.publishing["dir"])
        self.assertTrue(directory.is_dir())
        self.assertEqual(db.get_version(self.settings, self.asset_id, "v0002").get("state"), "publishing")
        pipeline.reconcile_workspace_state(self.settings, self.asset_id)
        self.assertIsNone(db.get_version(self.settings, self.asset_id, "v0002"))
        self.assertFalse(directory.exists())
        self.assertEqual(db.get_asset(self.settings, self.asset_id).get("latest_version"), "v0001")
        self.assertFalse((self.workspace / "published" / self.asset_id / "current.json").exists())
        # Recovery is idempotent and never recreates or publishes the failed reservation.
        pipeline.reconcile_workspace_state(self.settings, self.asset_id)
        self.assertIsNone(db.get_version(self.settings, self.asset_id, "v0002"))


if __name__ == "__main__":
    unittest.main()
