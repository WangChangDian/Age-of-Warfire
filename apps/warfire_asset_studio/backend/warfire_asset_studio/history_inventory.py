"""Read-only inventory/recheck list for pre-current-rule derived assets.

This module never opens the SQLite database writable, never deletes or rewrites
historical versions, and never mutates workspace artifacts. It only reports
which published versions should be manually rechecked under the current
Godot animation-coverage rule version.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .glb_inspect import inspect_glb, sha256_file
from .godot_verify import GODOT_ANIMATION_VERIFY_RULE_VERSION

DURATION_TOLERANCE_SECONDS = 0.01
# Batch 5.1 (rule v3) added mandatory clip/track/loop/event/import-fps evidence
# for action versions and copied action-library evidence for equip versions.
# Older manifests that merely relabel themselves v3 must still be rechecked.
ANIMATION_RULE_EVIDENCE_OPERATIONS = {"actions", "action", "equip"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _read_json_readonly(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "manifest_missing"
    except Exception as exc:  # noqa: BLE001
        return None, f"manifest_unreadable:{type(exc).__name__}"
    if not isinstance(raw, dict):
        return None, "manifest_not_object"
    return raw, None


def _animation_evidence_gaps(
    operation: str,
    manifest: dict[str, Any],
    result: dict[str, Any],
    clips: list[str],
) -> list[str]:
    """Return batch 5.1 rule-v3 evidence gaps for action/equip derived versions."""
    if operation not in ANIMATION_RULE_EVIDENCE_OPERATIONS:
        return []
    gaps: list[str] = []

    def mark_missing(key: str) -> None:
        reason = f"animation_v3_evidence_missing:{key}"
        if reason not in gaps:
            gaps.append(reason)

    action_details = manifest.get("action_details")
    if not isinstance(action_details, list):
        mark_missing("action_details")
    elif operation in {"actions", "action"} and clips:
        detailed = {
            str(item.get("id") or item.get("name") or "")
            for item in action_details if isinstance(item, dict)
        }
        if not set(clips).issubset(detailed):
            mark_missing("action_details")

    if operation in {"actions", "action"}:
        if not isinstance(manifest.get("action_event_validation"), list):
            mark_missing("action_event_validation")
        clip_metadata = result.get("clip_metadata")
        if not isinstance(clip_metadata, dict):
            mark_missing("clip_metadata")
        elif clips and not set(clips).issubset({str(key) for key in clip_metadata}):
            mark_missing("clip_metadata")
        fps = result.get("import_fps")
        if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
            mark_missing("import_fps")
        assembly = manifest.get("assembly") if isinstance(manifest.get("assembly"), dict) else {}
        has_equipment = bool(manifest.get("equipment_items")) or bool(assembly.get("items"))
        if has_equipment:
            grip_checks = result.get("equipment_grip_checks")
            if not isinstance(grip_checks, dict):
                mark_missing("equipment_grip_checks")
            elif clips and not set(clips).issubset({str(key) for key in grip_checks}):
                mark_missing("equipment_grip_checks")
    else:
        # The current equip pipeline copies the source action library evidence
        # into its manifest; pre-batch5 equip manifests lack action_events.
        if not isinstance(manifest.get("action_events"), list):
            mark_missing("action_events")
    return gaps


def _check_derived_version(version: dict[str, Any], workspace_root: Path) -> dict[str, Any]:
    reasons: list[str] = []
    glb_raw = str(version.get("glb_path") or "")
    manifest_raw = str(version.get("manifest_path") or "")
    glb_path = Path(glb_raw) if glb_raw else None
    manifest_path = Path(manifest_raw) if manifest_raw else None
    actual_sha = ""
    inspection: dict[str, Any] = {}
    manifest: dict[str, Any] = {}
    if glb_path is None or not glb_path.is_file():
        reasons.append("glb_missing")
    else:
        actual_sha = sha256_file(glb_path)
        recorded_sha = str(version.get("artifact_sha256") or "")
        if recorded_sha and recorded_sha != actual_sha:
            reasons.append("artifact_hash_mismatch")
        try:
            inspection = inspect_glb(glb_path)
            if not inspection.get("ok"):
                reasons.append("glb_inspection_failed")
        except Exception as exc:  # noqa: BLE001
            reasons.append(f"glb_inspection_error:{type(exc).__name__}")
    if manifest_path is None:
        reasons.append("manifest_path_missing")
    else:
        loaded, error = _read_json_readonly(manifest_path)
        if error:
            reasons.append(error)
        elif loaded is not None:
            manifest = loaded

    inspection_actions = [
        str(name) for name in ((inspection.get("animations") or {}).get("names") or [])
    ]
    inspection_durations: dict[str, float] = {}
    for item in ((inspection.get("animations") or {}).get("items") or []):
        if isinstance(item, dict) and item.get("name"):
            value = item.get("duration_seconds")
            if not isinstance(value, bool) and isinstance(value, (int, float)):
                inspection_durations[str(item["name"])] = float(value)

    declared_actions = manifest.get("actions")
    if isinstance(declared_actions, list):
        declared = [str(name) for name in declared_actions]
        if sorted(declared) != sorted(inspection_actions):
            reasons.append("manifest_actions_mismatch")
    else:
        declared = []
        if inspection_actions:
            reasons.append("manifest_actions_missing")

    godot = manifest.get("godot") if isinstance(manifest.get("godot"), dict) else {}
    result = godot.get("result") if isinstance(godot.get("result"), dict) else {}
    rule_versions = {
        str(godot.get("rule_version") or ""),
        str(result.get("rule_version") or ""),
    }
    if rule_versions != {GODOT_ANIMATION_VERIFY_RULE_VERSION}:
        reasons.append("legacy_or_missing_animation_rule_version")

    reasons.extend(_animation_evidence_gaps(
        str(version.get("operation") or ""), manifest, result, inspection_actions,
    ))

    checks = result.get("deformation_checks") if isinstance(result.get("deformation_checks"), dict) else {}
    covered = sorted(str(name) for name in checks)
    missing_checks = sorted(set(inspection_actions) - set(covered))
    if inspection_actions and (result.get("coverage_complete") is not True or missing_checks):
        reasons.append("animation_coverage_incomplete")
    for action_name in inspection_actions:
        evidence = checks.get(action_name)
        if not isinstance(evidence, dict):
            continue
        if evidence.get("passed") is not True:
            reasons.append(f"animation_check_failed:{action_name}")
        duration = evidence.get("duration_seconds")
        expected_duration = inspection_durations.get(action_name)
        if (
            expected_duration is None
            or isinstance(duration, bool)
            or not isinstance(duration, (int, float))
            or abs(float(duration) - expected_duration) > DURATION_TOLERANCE_SECONDS
        ):
            reasons.append(f"duration_inconsistent:{action_name}")

    unique_reasons = list(dict.fromkeys(reasons))
    return {
        "asset_id": str(version.get("asset_id") or ""),
        "version": str(version.get("version") or ""),
        "operation": str(version.get("operation") or ""),
        "state": str(version.get("state") or ""),
        "parent_version": version.get("parent_version"),
        "cache_key": version.get("cache_key"),
        "glb_path": glb_raw or None,
        "manifest_path": manifest_raw or None,
        "artifact_sha256_recorded": version.get("artifact_sha256"),
        "artifact_sha256_actual": actual_sha or None,
        "inspection_ok": bool(inspection.get("ok")) if inspection else False,
        "declared_actions": declared,
        "inspection_actions": inspection_actions,
        "godot_rule_version": str(godot.get("rule_version") or result.get("rule_version") or ""),
        "covered_actions": covered,
        "missing_actions": missing_checks,
        "recheck_required": bool(unique_reasons),
        "reasons": unique_reasons,
    }


def inventory_workspace(settings: Any, *, db_path: Path | None = None) -> dict[str, Any]:
    """Build a read-only inventory of all registered assets and derived versions."""
    database = Path(db_path or settings.db_path).expanduser().resolve()
    workspace_root = Path(settings.workspace_root).expanduser().resolve()
    report: dict[str, Any] = {
        "schema_version": 1,
        "generated_at": _now(),
        "read_only": True,
        "writes_performed": False,
        "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION,
        "workspace_root": str(workspace_root),
        "db_path": str(database),
        "db_exists": database.is_file(),
        "assets": [],
        "versions": [],
        "summary": {},
    }
    if not database.is_file():
        return report
    # SQLite URI read-only + immutable avoids creating -wal/-shm side files in
    # the audited workspace; query_only is a second guard against any writes.
    uri = f"{database.as_uri()}?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        assets = [dict(row) for row in conn.execute("SELECT * FROM assets ORDER BY id ASC").fetchall()]
        versions = [dict(row) for row in conn.execute("SELECT * FROM versions ORDER BY asset_id ASC, version ASC").fetchall()]
    finally:
        conn.close()

    by_asset: dict[str, list[dict[str, Any]]] = {}
    for row in versions:
        by_asset.setdefault(str(row.get("asset_id") or ""), []).append(row)
    for asset in assets:
        asset_id = str(asset.get("id") or "")
        asset_versions = by_asset.get(asset_id, [])
        asset_entry = {
            "asset_id": asset_id,
            "name": asset.get("name"),
            "kind": asset.get("kind"),
            "status": asset.get("status"),
            "latest_version": asset.get("latest_version"),
            "versions": [str(row.get("version") or "") for row in asset_versions],
        }
        report["assets"].append(asset_entry)
        for version in asset_versions:
            operation = str(version.get("operation") or "")
            if operation == "import":
                report["versions"].append({
                    "asset_id": asset_id,
                    "version": str(version.get("version") or ""),
                    "operation": operation,
                    "state": str(version.get("state") or ""),
                    "recheck_required": False,
                    "reasons": [],
                })
                continue
            report["versions"].append(_check_derived_version(version, workspace_root))

    derived = [item for item in report["versions"] if item.get("operation") != "import"]
    report["summary"] = {
        "assets": len(report["assets"]),
        "versions": len(report["versions"]),
        "import_versions": len(report["versions"]) - len(derived),
        "derived_versions": len(derived),
        "recheck_required": sum(1 for item in derived if item.get("recheck_required")),
        "current_rule_verified": sum(1 for item in derived if not item.get("recheck_required")),
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workspace",
        type=Path,
        default=Path(
            os.environ.get("WARFIRE_ASSET_STUDIO_WORKSPACE")
            or (Path.home() / "Library" / "Application Support" / "Warfire Asset Studio" / "workspace")
        ),
    )
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)
    workspace = args.workspace.expanduser().resolve()
    database = (args.db.expanduser().resolve() if args.db else workspace / "was.sqlite3")

    class _Settings:
        workspace_root = workspace
        db_path = database

    report = inventory_workspace(_Settings(), db_path=database)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        output = args.output.expanduser().resolve()
        try:
            output.relative_to(workspace)
        except ValueError:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8")
        else:
            raise SystemExit("拒绝把历史复查清单写入被审计 workspace（只读约束）")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
