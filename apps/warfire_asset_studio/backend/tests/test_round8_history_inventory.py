from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from warfire_asset_studio import db, history_inventory
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb, sha256_file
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

    def _seed_derived(self, asset_id: str, version: str, operation: str, manifest: dict) -> dict:
        version_dir = self.workspace / "versions" / asset_id / version
        version_dir.mkdir(parents=True, exist_ok=True)
        model_path = version_dir / "model.glb"
        shutil.copy2(BLENDER_RIG, model_path)
        payload = {
            "schema_version": 1, "asset_id": asset_id, "version": version,
            "operation": operation, "parent_version": "v0001", **manifest,
        }
        manifest_path = version_dir / "manifest.json"
        manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        row = {
            "asset_id": asset_id, "version": version, "operation": operation, "state": "published",
            "parent_version": "v0001", "cache_key": f"cache-{version}",
            "glb_path": str(model_path), "manifest_path": str(manifest_path),
            "artifact_sha256": sha256_file(model_path),
        }
        return history_inventory._check_derived_version(row, self.workspace)

    def test_animation_rule_v3_and_new_evidence_are_required_for_actions_and_equip(self) -> None:
        """R11-B5-02-R1: pre-batch5 v2 manifests are never reported as current."""
        asset = db.create_asset(self.settings, name="R11 B5.1 inventory", kind="humanoid")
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
        inspection = inspect_glb(source_glb)
        animations = (inspection.get("animations") or {}).get("items") or []
        actions = [str(item["name"]) for item in animations]
        self.assertTrue(actions)
        deformation_checks = {
            str(item["name"]): {
                "passed": True, "duration_seconds": float(item.get("duration_seconds") or 0.0),
            }
            for item in animations
        }
        current = history_inventory.GODOT_ANIMATION_VERIFY_RULE_VERSION
        self.assertTrue(current.startswith("godot-animation-coverage-v"), current)

        def manifest(rule_version: str) -> dict:
            return {
                "actions": actions,
                "godot": {
                    "ok": True, "rule_version": rule_version,
                    "result": {
                        "rule_version": rule_version,
                        "coverage_complete": True,
                        "deformation_checks": json.loads(json.dumps(deformation_checks)),
                    },
                },
            }

        # Pre-batch5 v2 action manifest: exact shape the supervisor probed with.
        legacy_v2_actions = self._seed_derived(asset_id, "v0002", "actions", manifest("godot-animation-coverage-v2"))
        self.assertTrue(legacy_v2_actions["recheck_required"], legacy_v2_actions)
        self.assertIn("legacy_or_missing_animation_rule_version", legacy_v2_actions["reasons"])
        self.assertEqual(legacy_v2_actions["godot_rule_version"], "godot-animation-coverage-v2")
        self.assertNotEqual(legacy_v2_actions["godot_rule_version"], current)

        # Simply relabelling the legacy manifest to the current rule must not pass:
        # the batch5 clip/grip/event evidence is still missing.
        relabelled = self._seed_derived(asset_id, "v0003", "actions", manifest(current))
        self.assertTrue(relabelled["recheck_required"], relabelled)
        self.assertNotIn("legacy_or_missing_animation_rule_version", relabelled["reasons"])
        self.assertTrue(
            any(str(reason).startswith("animation_v3_evidence_missing") for reason in relabelled["reasons"]),
            relabelled["reasons"],
        )
        for missing_key in ("action_details", "action_event_validation", "clip_metadata", "import_fps"):
            self.assertIn(f"animation_v3_evidence_missing:{missing_key}", relabelled["reasons"])

        # A complete current-rule actions manifest is accepted as current.
        full_actions = manifest(current)
        full_actions.update({
            "action_details": [{"id": name, "source": "generated"} for name in actions],
            "action_event_validation": [],
            "export_fps": 12,
            "preserved_action_ids": [],
        })
        full_actions["godot"]["result"].update({
            "import_fps": 12,
            "clip_metadata": {
                name: {
                    "clip": name,
                    "duration_seconds": deformation_checks[name]["duration_seconds"],
                    "track_bones": ["hips"],
                    "declared_loop": False,
                    "applied_loop_mode": 0,
                }
                for name in actions
            },
        })
        accepted = self._seed_derived(asset_id, "v0004", "actions", full_actions)
        self.assertFalse(accepted["recheck_required"], accepted)

        # Actions on an equipped source additionally require real grip evidence.
        equipped = json.loads(json.dumps(full_actions))
        equipped["equipment_items"] = ["equipment.bronze_sword"]
        equipped["assembly"] = {"items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}]}
        missing_grip = self._seed_derived(asset_id, "v0005", "actions", equipped)
        self.assertTrue(missing_grip["recheck_required"], missing_grip)
        self.assertIn("animation_v3_evidence_missing:equipment_grip_checks", missing_grip["reasons"])
        equipped["godot"]["result"]["equipment_grip_checks"] = {
            name: [{"mesh_node": "WAS_Equip_hand_R_bronze_sword", "mesh_found": True, "grip_drift_m": 0.0}]
            for name in actions
        }
        equipped_ok = self._seed_derived(asset_id, "v0006", "actions", equipped)
        self.assertFalse(equipped_ok["recheck_required"], equipped_ok)

        # Equip manifests carry the copied action library evidence; a v2 manifest
        # (or a relabelled one without action_events) still requires a recheck.
        equip_manifest = manifest("godot-animation-coverage-v2")
        equip_manifest.update({"action_details": [{"id": name, "source": "preserved"} for name in actions]})
        legacy_v2_equip = self._seed_derived(asset_id, "v0007", "equip", equip_manifest)
        self.assertTrue(legacy_v2_equip["recheck_required"], legacy_v2_equip)
        self.assertIn("legacy_or_missing_animation_rule_version", legacy_v2_equip["reasons"])
        relabelled_equip = dict(equip_manifest)
        relabelled_equip["godot"] = manifest(current)["godot"]
        stale_equip = self._seed_derived(asset_id, "v0008", "equip", relabelled_equip)
        self.assertTrue(stale_equip["recheck_required"], stale_equip)
        self.assertIn("animation_v3_evidence_missing:action_events", stale_equip["reasons"])
        current_equip = json.loads(json.dumps(relabelled_equip))
        current_equip["action_events"] = []
        equip_ok = self._seed_derived(asset_id, "v0009", "equip", current_equip)
        self.assertFalse(equip_ok["recheck_required"], equip_ok)


if __name__ == "__main__":
    unittest.main()
