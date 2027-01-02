from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from warfire_asset_studio import history_inventory
from warfire_asset_studio.glb_inspect import inspect_glb, sha256_file

OUT_DIR = Path(__file__).resolve().parent
FIXTURE = Path("/Users/wangchangdian/Desktop/gitee/Age-of-Warfire/WarfireAssetStudio/examples/mannequin_rig.glb")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="was_b5_history_legacy_") as tmp:
        root = Path(tmp)
        glb = root / "legacy_v2_action_version.glb"
        shutil.copy2(FIXTURE, glb)
        inspection = inspect_glb(glb)
        animations = (inspection.get("animations") or {}).get("items") or []
        actions = [str(item.get("name")) for item in animations]
        deformation_checks = {
            str(item.get("name")): {
                "passed": True,
                "duration_seconds": float(item.get("duration_seconds") or 0.0),
            }
            for item in animations
        }
        # Exact shape of a pre-batch5 v2 result: rule v2, full deformation
        # coverage, but none of the batch5 clip_metadata / grip / action
        # quality fields.
        manifest = {
            "actions": actions,
            "godot": {
                "ok": True,
                "rule_version": "godot-animation-coverage-v2",
                "result": {
                    "rule_version": "godot-animation-coverage-v2",
                    "coverage_complete": True,
                    "deformation_checks": deformation_checks,
                },
            },
        }
        manifest_path = root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        version = {
            "asset_id": "asset_probe",
            "version": "v0002",
            "operation": "actions",
            "state": "published",
            "glb_path": str(glb),
            "manifest_path": str(manifest_path),
            "artifact_sha256": sha256_file(glb),
        }
        checked = history_inventory._check_derived_version(version, root)
        out = {
            "current_rule_version": history_inventory.GODOT_ANIMATION_VERIFY_RULE_VERSION,
            "legacy_manifest_shape": {
                "rule_version": "godot-animation-coverage-v2",
                "has_clip_metadata": False,
                "has_equipment_grip_checks": False,
                "has_action_event_validation": False,
                "has_action_details": False,
            },
            "inventory_result": {
                "godot_rule_version": checked.get("godot_rule_version"),
                "recheck_required": checked.get("recheck_required"),
                "reasons": checked.get("reasons"),
            },
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        (OUT_DIR / "history_inventory_legacy_probe.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
