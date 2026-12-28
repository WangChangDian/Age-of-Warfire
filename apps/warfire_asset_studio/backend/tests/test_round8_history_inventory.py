from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from warfire_asset_studio import db
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import sha256_file
from warfire_asset_studio.history_inventory import inventory_workspace

REPO = Path(__file__).resolve().parents[4]
BLENDER_RIG = REPO / "WarfireAssetStudio" / "baseline" / "cases" / "blender_rig.glb"


def _file_signature(path: Path) -> tuple[int, int, str]:
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest()


class R8HistoryInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r8_history_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.settings = load_settings(repo_root=REPO, workspace_root=self.workspace, api_token="")
        db.init_db(self.settings)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_read_only_inventory_flags_old_r6_bad_v0003_and_never_mutates_workspace(self) -> None:
        asset = db.create_asset(self.settings, name="R8 history asset", kind="humanoid")
        asset_id = asset["id"]
        source_dir = self.workspace / "assets" / asset_id / "source"
        source_dir.mkdir(parents=True)
        source_glb = source_dir / "source.glb"
        shutil.copy2(BLENDER_RIG, source_glb)
        source_sha = sha256_file(source_glb)
        db.add_version(
            self.settings, asset_id=asset_id, version="v0001", operation="import", state="imported",
            source_sha256=source_sha, artifact_sha256=source_sha, glb_path=str(source_glb),
        )
        version_dir = self.workspace / "versions" / asset_id / "v0003"
        version_dir.mkdir(parents=True)
        model_path = version_dir / "model.glb"
        shutil.copy2(source_glb, model_path)
        manifest_path = version_dir / "manifest.json"
        manifest = {
            "schema_version": 1, "asset_id": asset_id, "version": "v0003", "operation": "actions",
            "parent_version": "v0001", "actions": ["bend"], "rig": {"bones": 2},
            "inspection": {"ok": True, "checks": [], "summary": {}, "rig": {"has_skin": True}},
            "godot": {"ok": True, "result": {"clips": ["bend"], "deformation_checks": {}}},
            "producer": {"toolchain": "was-p2-blender53-godot48-r6", "job_id": "job_old_r6"},
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        db.add_version(
            self.settings, asset_id=asset_id, version="v0003", operation="actions", parent_version="v0001",
            state="published", cache_key="old-r6-cache", source_sha256=source_sha,
            artifact_sha256=sha256_file(model_path), glb_path=str(model_path),
            manifest_path=str(manifest_path), report_path=str(manifest_path),
        )
        before = {
            path: _file_signature(path)
            for path in (self.settings.db_path, model_path, manifest_path)
        }
        files_before = sorted(str(path.relative_to(self.workspace)) for path in self.workspace.rglob("*") if path.is_file())

        report = inventory_workspace(self.settings)

        self.assertTrue(report["read_only"])
        self.assertFalse(report["writes_performed"])
        self.assertEqual(report["summary"]["derived_versions"], 1)
        self.assertEqual(report["summary"]["recheck_required"], 1)
        derived = [item for item in report["versions"] if item["operation"] != "import"]
        self.assertEqual(len(derived), 1)
        self.assertTrue(derived[0]["recheck_required"])
        self.assertIn("legacy_or_missing_animation_rule_version", derived[0]["reasons"])
        self.assertIn("animation_coverage_incomplete", derived[0]["reasons"])
        self.assertEqual(derived[0]["missing_actions"], ["bend"])
        for path, signature in before.items():
            self.assertEqual(_file_signature(path), signature, f"read-only inventory mutated {path}")
        files_after = sorted(str(path.relative_to(self.workspace)) for path in self.workspace.rglob("*") if path.is_file())
        self.assertEqual(files_after, files_before)


if __name__ == "__main__":
    unittest.main()
