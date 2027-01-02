from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from warfire_asset_studio import batch, db
from warfire_asset_studio.config import Settings, load_settings
from warfire_asset_studio.glb_inspect import sha256_file

try:
    from test_p2_batch import AUTH, FIXTURES, P2BatchBase, REPO, scale_glb_root_nodes
    from test_round10_rest_contract import _read_glb_json, _rewrite_glb_json
except ImportError:  # package-style execution
    from .test_p2_batch import AUTH, FIXTURES, P2BatchBase, REPO, scale_glb_root_nodes
    from .test_round10_rest_contract import _read_glb_json, _rewrite_glb_json


def _governance():
    from warfire_asset_studio import asset_governance

    return asset_governance


def _sha(path: Path) -> str:
    return sha256_file(path)


def _record(
    path: Path,
    root: Path,
    *,
    sample_id: str,
    category: str,
    role: str,
    category_status: str = "confirmed",
    purpose: str = "acceptance_coverage",
    source_status: str = "verified",
    source_reference: str = "test://source/verified",
    authorization_status: str = "cleared",
    authorization_reference: str = "test://authorization/cleared",
    diagnostic_policy: str = "structural",
    diagnostic: dict | None = None,
    sha256: str | None = None,
    bytes_: int | None = None,
) -> dict:
    actual_sha = sha256 if sha256 is not None else _sha(path)
    actual_bytes = bytes_ if bytes_ is not None else path.stat().st_size
    record = {
        "sample_id": sample_id,
        # Keep the declared path, including a symlink name; resolving it would
        # hide the link from the duplicate/link diagnostic.
        "path": Path(os.path.relpath(str(path), str(root))).as_posix(),
        "sha256": actual_sha,
        "bytes": actual_bytes,
        "category": category,
        "category_status": category_status,
        "role": role,
        "purpose": purpose,
        "source": {"status": source_status, "reference": source_reference, "note": ""},
        "authorization": {"status": authorization_status, "reference": authorization_reference, "note": ""},
        "diagnostic_policy": diagnostic_policy,
    }
    if diagnostic is not None:
        record["diagnostic"] = diagnostic
    return record


def _write_ledger(
    root: Path,
    records: list[dict],
    requirements: list[dict] | None = None,
    *,
    asset_root: str = "assets",
) -> Path:
    path = root / "test_asset_ledger.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "ledger_version": "test-ledger-v1",
                "asset_root": asset_root,
                "records": records,
                "coverage_requirements": requirements or [],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _settings(root: Path) -> Settings:
    workspace = root / "workspace"
    return Settings(
        repo_root=root.resolve(),
        workspace_root=workspace.resolve(),
        db_path=(workspace / "was.sqlite3").resolve(),
        blender_path="",
        godot_path="",
        api_token="",
    )


def _update_binding_record(settings: Settings, diagnosis_id: str, **fields: object) -> None:
    allowed = {
        "asset_id", "asset_version", "content_sha256", "bytes", "job_id",
        "report_path", "report_sha256", "rule_version", "blender_version", "status",
    }
    pairs: list[str] = []
    values: list[object] = []
    for key, value in fields.items():
        if key not in allowed:
            raise KeyError(key)
        pairs.append(f"{key}=?")
        values.append(value)
    if not pairs:
        return
    values.append(diagnosis_id)
    with db.get_conn(settings) as conn:
        conn.execute(f"UPDATE asset_binding_diagnoses SET {', '.join(pairs)} WHERE id=?", values)
        conn.commit()


def _seed_server_binding_diagnosis(
    settings: Settings,
    asset_id: str,
    *,
    version_name: str = "v0001",
    job_state: str = "passed",
    job_asset_id: str | None = None,
    job_version: str | None = None,
    record_rule_version: str | None = None,
    record_blender_version: str = "5.3.1",
    report_rule_version: str | None = None,
    report_blender_version: str | None = None,
    report_binding_status: str = "passed",
    report_missing: bool = False,
    outside_report: bool = False,
    report_sha_override: str | None = None,
    job_result_override: dict | None = None,
    tamper_glb_after: bool = False,
) -> dict:
    governance = _governance()
    version = db.get_version(settings, asset_id, version_name)
    if not version or not version.get("glb_path"):
        raise AssertionError(f"missing version {asset_id}/{version_name}")
    glb_path = Path(str(version["glb_path"]))
    sha = _sha(glb_path)
    size = glb_path.stat().st_size
    rule = record_rule_version or governance.BINDING_DIAGNOSIS_RULE_VERSION
    actual_job_version = job_version or version_name
    job = db.create_job(
        settings,
        asset_id=job_asset_id or asset_id,
        type=governance.BINDING_DIAGNOSIS_JOB_TYPE,
        params={
            "source_version": actual_job_version,
            "asset_version": actual_job_version,
            "expected_sha256": sha,
            "expected_bytes": size,
            "template_id": "standard_humanoid_18",
        },
    )
    if outside_report:
        report_path = settings.workspace_root.parent / f"outside_{job['id']}.json"
        stored_report_path = f"../{report_path.name}"
    else:
        report_path = settings.workspace_root / "jobs" / job["id"] / "binding_diagnosis_report.json"
        stored_report_path = report_path.relative_to(settings.workspace_root).as_posix()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "ok": True,
        "tool": governance.BINDING_DIAGNOSIS_REPORT_TOOL,
        "rule_version": report_rule_version or rule,
        "blender_version": report_blender_version or record_blender_version,
        "asset_id": asset_id,
        "asset_version": version_name,
        "job_id": job["id"],
        "binding_mode": "verify_existing_skin",
        "content_sha256": sha,
        "bytes": size,
        "input_sha256_before": sha,
        "input_sha256_after": sha,
        "verified_glb_sha256": sha,
        "verified_glb_path": glb_path.resolve().relative_to(settings.workspace_root.resolve()).as_posix(),
        "armature_count": 1,
        "armature_name": "ProbeSkeleton",
        "joint_count": 18,
        "mesh_count": 1,
        "skinned_mesh_count": 1,
        "unweighted_vertices": 0,
        "max_influences": 4,
        "deformation_check": {"bone": "forearm.R", "axis": "x", "angle_deg": 35.0, "max_displacement": 0.2, "moved_vertices": 300},
        "binding": {"status": report_binding_status, "mode": "verify_existing_skin", "reason": "test seed"},
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_sha = report_sha_override or _sha(report_path)
    record = db.issue_binding_diagnosis(
        settings,
        asset_id=asset_id,
        asset_version=version_name,
        content_sha256=sha,
        bytes_=size,
        job_id=job["id"],
        report_path=stored_report_path,
        report_sha256=report_sha,
        rule_version=rule,
        blender_version=record_blender_version,
        status="passed",
        evidence={"test_seed": True},
    )
    result = {
        "diagnosis_id": record["id"],
        "report_sha256": report_sha,
        "content_sha256": sha,
        "bytes": size,
        "rule_version": rule,
        "blender_version": record_blender_version,
    }
    if job_result_override:
        result.update(job_result_override)
    db.update_job(
        settings, job["id"], state=job_state,
        result_json=json.dumps(result, ensure_ascii=False, separators=(",", ":")),
    )
    if report_missing:
        report_path.unlink()
    if tamper_glb_after:
        raw = bytearray(glb_path.read_bytes())
        raw[-1] ^= 0x01
        glb_path.write_bytes(bytes(raw))
    return {
        "record": record,
        "job_id": job["id"],
        "report_path": report_path,
        "glb_path": glb_path,
        "content_sha256": sha,
        "bytes": size,
    }


def _requirement(
    requirement_id: str,
    category: str,
    roles: list[str],
    *,
    kind: str = "acceptance",
    label: str | None = None,
) -> dict:
    return {
        "requirement_id": requirement_id,
        "kind": kind,
        "label": label or requirement_id,
        "category": category,
        "roles": roles,
        "required": kind == "acceptance",
        "recovery": {
            "label": "刷新治理底账并修正样本登记",
            "route": "/model/inspect",
            "action": "open_governance",
        },
    }


class Round11Batch3LedgerTests(unittest.TestCase):
    def test_real_ledger_reports_nine_paths_seven_sha_two_duplicate_pairs_and_missing_coverage(self) -> None:
        governance = _governance()
        with tempfile.TemporaryDirectory(prefix="was_r11_b3_real_") as temp:
            settings = load_settings(
                repo_root=REPO,
                workspace_root=Path(temp) / "workspace",
                api_token="was-r11-b3-token",
            )
            report = governance.evaluate_ledger(settings)

        summary = report["summary"]
        self.assertEqual(summary["catalog_paths"], 9)
        self.assertEqual(summary["unique_sha256"], 7)
        self.assertEqual(summary["duplicate_groups"], 2)
        self.assertEqual(summary["eligible_records"], 0)
        self.assertEqual(summary["coverage_requirements_total"], 9)
        self.assertEqual(summary["coverage_requirements_covered"], 0)
        self.assertFalse(report["delivery_ready"])
        self.assertFalse(report["ok"])

        records = report["records"]
        self.assertEqual(len(records), 9)
        duplicate_groups = report["duplicate_groups"]
        self.assertEqual(len(duplicate_groups), 2)
        expected_pair_hashes = {
            "5c9115a56fa85c94cf869817a7e7bf5723ece2ecc23d04f24fe13686150a7b4a",
            "c2e9cdadf431268bf05ea74a889f344665bbb776d936c4c411b8470785d065b6",
        }
        self.assertEqual({group["sha256"] for group in duplicate_groups}, expected_pair_hashes)
        for group in duplicate_groups:
            self.assertEqual(group["path_count"], 2)
            self.assertEqual(set(group["declared_categories"]), {"building", "elephant"})
            self.assertTrue(all(item in group["sample_ids"] for item in group["sample_ids"][:2]))

        building_pair = [
            item for item in records
            if item.get("recorded_sha256") in expected_pair_hashes
        ]
        self.assertEqual(len(building_pair), 4)
        for item in building_pair:
            self.assertFalse(item["coverage_eligible"])
            self.assertIn("sample_duplicate_content", item["blockers"])
            self.assertIn("sample_category_conflict", item["blockers"])
            self.assertIn("sample_source_missing", item["blockers"])
            self.assertIn("sample_authorization_missing", item["blockers"])
            self.assertIsNone(item["effective_category"])

        for item in records:
            self.assertFalse(item["coverage_eligible"])
            diagnostic = item["diagnostic"]
            self.assertEqual(diagnostic["status"], "completed", item["sample_id"])
            self.assertIn("summary", diagnostic)
            self.assertIn("topology", diagnostic)
            self.assertIn("binding", diagnostic)
            self.assertTrue(diagnostic["binding"].get("status"))
            self.assertTrue(diagnostic["binding"].get("reason"))
            self.assertIn("sample_source_missing", item["blockers"])
            self.assertIn("sample_authorization_missing", item["blockers"])

        matrix = {row["requirement_id"]: row for row in report["coverage_matrix"]}
        acceptance_rows = [row for row in matrix.values() if row["kind"] == "acceptance"]
        diagnostic_rows = [row for row in matrix.values() if row["kind"] == "diagnostic"]
        self.assertEqual(len(acceptance_rows), 9)
        self.assertEqual(len(diagnostic_rows), 3)
        for row in acceptance_rows:
            self.assertEqual(row["status"], "blocked", row)
            self.assertIn("sample_missing", row["blockers"], row)
            self.assertFalse(row["required"] is False)
        self.assertTrue(report["blockers"])
        self.assertTrue(any("sample_missing" in row["blockers"] for row in acceptance_rows))
        for row in diagnostic_rows:
            self.assertEqual(row["status"], "diagnostic_only", row)
            self.assertTrue(row["diagnostic_completed_count"] > 0, row)
        self.assertEqual(
            {row["category"] for row in diagnostic_rows},
            {"sword_shield_infantry", "soldier", "humanoid_mixamo_52"},
        )

    def test_duplicate_copy_rename_hardlink_symlink_and_category_conflict(self) -> None:
        governance = _governance()
        with tempfile.TemporaryDirectory(prefix="was_r11_b3_dup_") as temp:
            root = Path(temp)
            assets = root / "assets"
            assets.mkdir()
            source = FIXTURES / "mannequin_static.glb"
            first = assets / "building.glb"
            renamed = assets / "renamed_copy.glb"
            hard = assets / "hardlink.glb"
            soft = assets / "softlink.glb"
            shutil.copy2(source, first)
            shutil.copy2(source, renamed)
            os.link(first, hard)
            os.symlink(first.name, soft)
            records = [
                _record(first, root, sample_id="sample.building", category="building", role="static_building"),
                _record(renamed, root, sample_id="sample.building.copy", category="building", role="static_building"),
                _record(hard, root, sample_id="sample.elephant.hard", category="elephant", role="body"),
                _record(soft, root, sample_id="sample.farmer.soft", category="farmer", role="wide_clothing"),
            ]
            ledger = _write_ledger(
                root,
                records,
                [
                    _requirement("coverage.building.independent", "building", ["static_building"]),
                    _requirement("coverage.elephant.body", "elephant", ["body"]),
                ],
            )
            report = governance.evaluate_ledger(
                _settings(root), ledger_path=ledger, refresh_diagnostics=True, include_registrations=False,
            )

        self.assertEqual(report["summary"]["unique_sha256"], 1)
        self.assertEqual(len(report["duplicate_groups"]), 1)
        group = report["duplicate_groups"][0]
        self.assertEqual(group["path_count"], 4)
        self.assertEqual(set(group["declared_categories"]), {"building", "elephant", "farmer"})
        self.assertEqual(len(group["sample_ids"]), 4)
        self.assertEqual(len(report["records"]), 4)
        for item in report["records"]:
            self.assertFalse(item["coverage_eligible"])
            self.assertIn("sample_duplicate_content", item["blockers"])
            self.assertIn("sample_category_conflict", item["blockers"])
            self.assertIsNone(item["effective_category"])
            self.assertIn(item["link_kind"], {"file", "hardlink", "symlink"})
        self.assertEqual({item["link_kind"] for item in report["records"]}, {"file", "hardlink", "symlink"})
        self.assertFalse(report["delivery_ready"])

    def test_tampered_file_fails_closed_without_reusing_old_diagnostic(self) -> None:
        governance = _governance()
        with tempfile.TemporaryDirectory(prefix="was_r11_b3_tamper_") as temp:
            root = Path(temp)
            assets = root / "assets"
            assets.mkdir()
            target = assets / "sample.glb"
            shutil.copy2(FIXTURES / "mannequin_static.glb", target)
            record = _record(
                target, root, sample_id="sample.building", category="building", role="static_building",
            )
            ledger_path = _write_ledger(
                root,
                [record],
                [_requirement("coverage.building.independent", "building", ["static_building"])],
            )
            settings = _settings(root)
            first = governance.evaluate_ledger(
                settings, ledger_path=ledger_path, refresh_diagnostics=True, include_registrations=False,
            )
            self.assertTrue(first["records"][0]["coverage_eligible"], first["records"][0])
            cached = copy.deepcopy(first["records"][0]["diagnostic"])
            ledger_payload = json.loads(ledger_path.read_text(encoding="utf-8"))
            ledger_payload["records"][0]["diagnostic"] = cached
            ledger_path.write_text(json.dumps(ledger_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            raw = bytearray(target.read_bytes())
            raw[-1] ^= 0x01
            target.write_bytes(bytes(raw))
            second = governance.evaluate_ledger(
                settings, ledger_path=ledger_path, refresh_diagnostics=False, include_registrations=False,
            )

        item = second["records"][0]
        self.assertFalse(item["coverage_eligible"])
        self.assertIn("sample_sha_mismatch", item["blockers"])
        self.assertNotEqual(item["sha256"], item["recorded_sha256"])
        self.assertEqual(item["diagnostic"]["status"], "invalidated_sha_mismatch")
        self.assertFalse(item["diagnostics_reused"])
        self.assertNotIn("summary", item["diagnostic"])
        self.assertFalse(second["delivery_ready"])
        row = next(row for row in second["coverage_matrix"] if row["kind"] == "acceptance")
        self.assertIn("sample_sha_mismatch", row["blockers"])

    def test_missing_source_authorization_diagnostic_and_file_are_blocked(self) -> None:
        governance = _governance()
        cases = (
            ("source_missing", {"source_status": "missing", "source_reference": ""}, "sample_source_missing"),
            ("authorization_missing", {"authorization_status": "unknown", "authorization_reference": ""}, "sample_authorization_missing"),
            ("binding_diagnostic_missing", {"diagnostic_policy": "binding_required"}, "sample_diagnostic_missing"),
            ("file_missing", {"remove_file": True}, "sample_missing"),
        )
        for label, kwargs, expected in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory(prefix=f"was_r11_b3_{label}_") as temp:
                root = Path(temp)
                assets = root / "assets"
                assets.mkdir()
                target = assets / "sample.glb"
                shutil.copy2(FIXTURES / "mannequin_static.glb", target)
                remove_file = bool(kwargs.pop("remove_file", False))
                record = _record(
                    target, root, sample_id=f"sample.{label}", category="building", role="static_building", **kwargs,
                )
                if remove_file:
                    target.unlink()
                ledger = _write_ledger(root, [record], [_requirement("coverage.building.independent", "building", ["static_building"])])
                report = governance.evaluate_ledger(
                    _settings(root), ledger_path=ledger, refresh_diagnostics=True, include_registrations=False,
                )
                item = report["records"][0]
                self.assertFalse(item["coverage_eligible"], item)
                self.assertIn(expected, item["blockers"], item)
                self.assertFalse(report["delivery_ready"])

    def test_failed_diagnostic_is_blocked(self) -> None:
        governance = _governance()
        with tempfile.TemporaryDirectory(prefix="was_r11_b3_badglb_") as temp:
            root = Path(temp)
            assets = root / "assets"
            assets.mkdir()
            target = assets / "broken.glb"
            target.write_bytes(b"not-a-valid-glb")
            record = _record(target, root, sample_id="sample.broken", category="building", role="static_building")
            ledger = _write_ledger(root, [record], [_requirement("coverage.building.independent", "building", ["static_building"])])
            report = governance.evaluate_ledger(
                _settings(root), ledger_path=ledger, refresh_diagnostics=True, include_registrations=False,
            )
        item = report["records"][0]
        self.assertFalse(item["coverage_eligible"])
        self.assertIn("sample_diagnostic_failed", item["blockers"])
        self.assertEqual(item["diagnostic"]["status"], "failed")

    def test_positive_unique_confirmed_authorized_diagnosed_sample_counts_for_coverage(self) -> None:
        governance = _governance()
        with tempfile.TemporaryDirectory(prefix="was_r11_b3_positive_") as temp:
            root = Path(temp)
            assets = root / "assets"
            assets.mkdir()
            target = assets / "building.glb"
            shutil.copy2(FIXTURES / "mannequin_static.glb", target)
            record = _record(
                target, root, sample_id="sample.building.ready", category="building", role="static_building",
            )
            ledger = _write_ledger(root, [record], [_requirement("coverage.building.independent", "building", ["static_building"])])
            report = governance.evaluate_ledger(
                _settings(root), ledger_path=ledger, refresh_diagnostics=True, include_registrations=False,
            )
        item = report["records"][0]
        self.assertTrue(item["coverage_eligible"], item)
        self.assertEqual(item["blockers"], [])
        self.assertEqual(item["diagnostic"]["status"], "completed")
        self.assertEqual(item["diagnostic"]["binding"]["status"], "not_applicable")
        self.assertTrue(item["diagnostic"]["binding"]["reason"])
        row = next(row for row in report["coverage_matrix"] if row["kind"] == "acceptance")
        self.assertEqual(row["status"], "covered")
        self.assertEqual(row["eligible_sample_ids"], ["sample.building.ready"])
        self.assertTrue(report["summary"]["delivery_ready"])
        self.assertTrue(report["ok"])

    def test_refresh_resets_stale_confirmations_and_report_matches_disk(self) -> None:
        governance = _governance()
        with tempfile.TemporaryDirectory(prefix="was_r11_b31_refresh_") as temp:
            root = Path(temp)
            assets = root / "assets"
            assets.mkdir()
            changed_file = assets / "building_changed.glb"
            stable_file = assets / "building_stable.glb"
            shutil.copy2(FIXTURES / "mannequin_static.glb", changed_file)
            scale_glb_root_nodes(FIXTURES / "mannequin_static.glb", stable_file, 1.031)
            records = [
                _record(changed_file, root, sample_id="sample.changed", category="building", role="static_building"),
                _record(stable_file, root, sample_id="sample.stable", category="building", role="static_building"),
            ]
            ledger = _write_ledger(
                root, records,
                [_requirement("coverage.building.independent", "building", ["static_building"])],
            )
            settings = _settings(root)
            first = governance.evaluate_ledger(
                settings, ledger_path=ledger, refresh_diagnostics=True, include_registrations=False,
            )
            self.assertTrue(first["records"][0]["coverage_eligible"])
            self.assertTrue(first["records"][1]["coverage_eligible"])
            self.assertTrue(first["delivery_ready"])
            first_changed_sha = first["records"][0]["sha256"]

            raw = bytearray(changed_file.read_bytes())
            raw[-1] ^= 0x01
            changed_file.write_bytes(bytes(raw))
            second = governance.evaluate_ledger(
                settings, ledger_path=ledger, refresh_diagnostics=False, include_registrations=False,
            )
            changed = next(item for item in second["records"] if item["sample_id"] == "sample.changed")
            stable = next(item for item in second["records"] if item["sample_id"] == "sample.stable")
            self.assertIn("sample_sha_mismatch", changed["blockers"])
            self.assertFalse(changed["coverage_eligible"])
            self.assertTrue(stable["coverage_eligible"])
            row = next(row for row in second["coverage_matrix"] if row["kind"] == "acceptance")
            self.assertEqual(row["status"], "covered")
            self.assertEqual(row["blockers"], [])
            self.assertFalse(second["delivery_ready"])

            refreshed = governance.refresh_ledger_file(ledger, repo_root=root)
            refreshed_changed = next(item for item in refreshed["records"] if item["sample_id"] == "sample.changed")
            refreshed_stable = next(item for item in refreshed["records"] if item["sample_id"] == "sample.stable")
            self.assertFalse(refreshed_changed["coverage_eligible"])
            self.assertNotEqual(refreshed_changed["sha256"], first_changed_sha)
            self.assertEqual(refreshed_changed["category_status"], "unconfirmed")
            self.assertEqual(refreshed_changed["source"]["status"], "missing")
            self.assertEqual(refreshed_changed["authorization"]["status"], "missing")
            self.assertIn("sample_category_unconfirmed", refreshed_changed["blockers"])
            self.assertIn("sample_source_missing", refreshed_changed["blockers"])
            self.assertIn("sample_authorization_missing", refreshed_changed["blockers"])
            self.assertTrue(refreshed_stable["coverage_eligible"])
            self.assertEqual(refreshed["ledger_sha256"], hashlib.sha256(ledger.read_bytes()).hexdigest())
            self.assertFalse(refreshed["delivery_ready"])

            on_disk = governance.evaluate_ledger(
                settings, ledger_path=ledger, refresh_diagnostics=False, include_registrations=False,
            )
            disk_changed = next(item for item in on_disk["records"] if item["sample_id"] == "sample.changed")
            self.assertEqual(disk_changed["blockers"], refreshed_changed["blockers"])
            self.assertEqual(disk_changed["category_status"], "unconfirmed")
            self.assertEqual(on_disk["ledger_sha256"], refreshed["ledger_sha256"])
            self.assertFalse(disk_changed["coverage_eligible"])
            self.assertEqual(on_disk["delivery_ready"], refreshed["delivery_ready"])
            raw_after = json.loads(ledger.read_text(encoding="utf-8"))
            changed_raw = next(item for item in raw_after["records"] if item["sample_id"] == "sample.changed")
            self.assertTrue(changed_raw.get("audit_history"))

            # Only an explicit re-confirmation of the new content may restore
            # eligibility; refresh itself never launders old confirmation.
            changed_raw["category_status"] = "confirmed"
            changed_raw["source"] = {"status": "verified", "reference": "owner://source", "note": "reconfirmed"}
            changed_raw["authorization"] = {"status": "cleared", "reference": "owner://auth", "note": "reconfirmed"}
            ledger.write_text(json.dumps(raw_after, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            restored = governance.evaluate_ledger(
                settings, ledger_path=ledger, refresh_diagnostics=True, include_registrations=False,
            )
            restored_changed = next(item for item in restored["records"] if item["sample_id"] == "sample.changed")
            self.assertTrue(restored_changed["coverage_eligible"], restored_changed)
            self.assertTrue(restored["delivery_ready"])

    def test_delivery_ready_requires_clean_diagnostic_rows(self) -> None:
        governance = _governance()
        with tempfile.TemporaryDirectory(prefix="was_r11_b31_diag_rows_") as temp:
            root = Path(temp)
            assets = root / "assets"
            assets.mkdir()
            building = assets / "building.glb"
            soldier = assets / "soldier.glb"
            shutil.copy2(FIXTURES / "mannequin_static.glb", building)
            shutil.copy2(FIXTURES / "mannequin_rig.glb", soldier)
            building_record = _record(
                building, root, sample_id="sample.building.ready", category="building", role="static_building",
            )
            dirty_diagnostic = _record(
                soldier, root, sample_id="sample.soldier.diagnostic", category="soldier", role="textured_source",
                purpose="diagnostic_only", source_status="missing", source_reference="",
                authorization_status="missing", authorization_reference="",
            )
            requirements = [
                _requirement("coverage.building.independent", "building", ["static_building"]),
                _requirement("diagnostic.soldier", "soldier", ["textured_source"], kind="diagnostic"),
            ]
            ledger = _write_ledger(root, [building_record, dirty_diagnostic], requirements)
            dirty_report = governance.evaluate_ledger(
                _settings(root), ledger_path=ledger, refresh_diagnostics=True, include_registrations=False,
            )
            building_row = next(row for row in dirty_report["coverage_matrix"] if row["kind"] == "acceptance")
            diagnostic_row = next(row for row in dirty_report["coverage_matrix"] if row["kind"] == "diagnostic")
            self.assertEqual(building_row["status"], "covered")
            self.assertEqual(building_row["blockers"], [])
            self.assertEqual(diagnostic_row["status"], "diagnostic_only")
            self.assertIn("sample_source_missing", diagnostic_row["blockers"])
            self.assertFalse(dirty_report["delivery_ready"])

            clean_diagnostic = _record(
                soldier, root, sample_id="sample.soldier.diagnostic", category="soldier", role="textured_source",
                purpose="diagnostic_only",
            )
            _write_ledger(root, [building_record, clean_diagnostic], requirements)
            clean_report = governance.evaluate_ledger(
                _settings(root), ledger_path=ledger, refresh_diagnostics=True, include_registrations=False,
            )
            clean_diagnostic_row = next(
                row for row in clean_report["coverage_matrix"] if row["kind"] == "diagnostic"
            )
            self.assertEqual(clean_diagnostic_row["status"], "diagnostic_only")
            self.assertEqual(clean_diagnostic_row["blockers"], [])
            self.assertTrue(clean_report["delivery_ready"])

    def test_diagnostic_only_cannot_cover_acceptance_or_claim_delivery_ready(self) -> None:
        governance = _governance()
        with tempfile.TemporaryDirectory(prefix="was_r11_b31_diag_purpose_") as temp:
            root = Path(temp)
            assets = root / "assets"
            assets.mkdir()
            target = assets / "diagnostic.glb"
            shutil.copy2(FIXTURES / "mannequin_static.glb", target)
            record = _record(
                target, root, sample_id="sample.diagnostic_only", category="building", role="static_building",
                purpose="diagnostic_only",
            )
            ledger = _write_ledger(
                root, [record],
                [_requirement("coverage.building.independent", "building", ["static_building"])],
            )
            report = governance.evaluate_ledger(
                _settings(root), ledger_path=ledger, refresh_diagnostics=True, include_registrations=False,
            )
        item = report["records"][0]
        self.assertTrue(item.get("diagnostic_eligible"), item)
        self.assertFalse(item.get("acceptance_eligible"), item)
        self.assertFalse(item["coverage_eligible"])
        row = next(row for row in report["coverage_matrix"] if row["kind"] == "acceptance")
        self.assertEqual(row["status"], "blocked")
        self.assertEqual(row["eligible_sample_ids"], [])
        self.assertIn("sample_purpose_not_coverage", row["blockers"])
        self.assertFalse(report["delivery_ready"])
        self.assertEqual(report["summary"]["eligible_records"], 0)
        self.assertEqual(report["summary"]["diagnostic_eligible_records"], 1)
        self.assertEqual(report["summary"]["coverage_requirements_covered"], 0)

    def test_binding_policy_cannot_be_downgraded_and_matching_binding_report_is_required(self) -> None:
        governance = _governance()
        expected_rule = governance.DIAGNOSTIC_RULE_VERSION
        with tempfile.TemporaryDirectory(prefix="was_r11_b31_binding_") as temp:
            root = Path(temp)
            assets = root / "assets"
            assets.mkdir()
            target = assets / "farmer_rig.glb"
            shutil.copy2(FIXTURES / "mannequin_rig.glb", target)
            sha = _sha(target)
            size = target.stat().st_size
            structural = governance._compute_diagnostic(target, sha, size)
            requested_structural = _record(
                target, root, sample_id="sample.farmer.structural", category="farmer",
                role="wide_clothed_farmer", diagnostic_policy="structural",
            )
            ledger = _write_ledger(
                root, [requested_structural],
                [_requirement("coverage.farmer.wide_clothing", "farmer", ["wide_clothed_farmer"])],
            )
            rejected = governance.evaluate_ledger(
                _settings(root), ledger_path=ledger, refresh_diagnostics=True, include_registrations=False,
            )
            rejected_item = rejected["records"][0]
            self.assertEqual(rejected_item["diagnostic_policy"], "binding_required")
            self.assertEqual(rejected_item["diagnostic"]["binding"]["status"], "structural_only")
            self.assertIn("sample_diagnostic_missing", rejected_item["blockers"])
            self.assertFalse(rejected_item["coverage_eligible"])

            # Raw ledger/API diagnostic JSON can never self-assert binding
            # success; only a server-issued diagnosis record can satisfy it.
            passed_diagnostic = copy.deepcopy(structural)
            passed_diagnostic["binding"] = {
                "status": "passed",
                "content_sha256": sha,
                "bytes": size,
                "rule_version": expected_rule,
                "reason": "caller supplied ledger json",
            }
            passed_record = _record(
                target, root, sample_id="sample.farmer.binding", category="farmer",
                role="wide_clothed_farmer", diagnostic_policy="structural", diagnostic=passed_diagnostic,
            )
            ledger.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "ledger_version": "test-ledger-binding",
                        "asset_root": "assets",
                        "records": [passed_record],
                        "coverage_requirements": [
                            _requirement("coverage.farmer.wide_clothing", "farmer", ["wide_clothed_farmer"]),
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            rejected_again = governance.evaluate_ledger(
                _settings(root), ledger_path=ledger, refresh_diagnostics=False, include_registrations=False,
            )
            rejected_item2 = rejected_again["records"][0]
            self.assertEqual(rejected_item2["diagnostic_policy"], "binding_required")
            self.assertIn("sample_diagnostic_missing", rejected_item2["blockers"])
            self.assertFalse(rejected_item2["coverage_eligible"])
            self.assertFalse(rejected_item2["binding_diagnostic"].get("server_verified"))
            self.assertFalse(rejected_again["delivery_ready"])


class Round11Batch3GovernanceGateTests(P2BatchBase):
    def _tag(self, asset_id: str, *tags: str) -> None:
        db.update_asset(self.settings, asset_id, tags_json=json.dumps(list(tags), ensure_ascii=False))

    def _governance(self, client: TestClient, asset_id: str) -> dict:
        response = client.get(f"/api/assets/{asset_id}/governance", headers=AUTH)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def _register(
        self,
        client: TestClient,
        asset_id: str,
        *,
        category: str = "sword",
        role: str = "sword",
        purpose: str = "acceptance_coverage",
        source_status: str = "verified",
        source_reference: str = "test://source/owner-confirmed",
        authorization_status: str = "cleared",
        authorization_reference: str = "test://authorization/owner-confirmed",
        diagnostic_policy: str = "structural",
    ) -> dict:
        response = client.put(
            f"/api/assets/{asset_id}/governance",
            headers=AUTH,
            json={
                "sample_id": f"registered.{asset_id}",
                "category": category,
                "role": role,
                "purpose": purpose,
                "source": {"status": source_status, "reference": source_reference, "note": "test"},
                "authorization": {"status": authorization_status, "reference": authorization_reference, "note": "test"},
                "diagnostic_policy": diagnostic_policy,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_governance_endpoints_expose_real_matrix_and_ordinary_assets_are_not_blocked(self) -> None:
        with self.client() as client:
            ledger = client.get("/api/governance/ledger", headers=AUTH)
            self.assertEqual(ledger.status_code, 200, ledger.text)
            payload = ledger.json()
            self.assertEqual(payload["summary"]["catalog_paths"], 9)
            self.assertEqual(payload["summary"]["unique_sha256"], 7)
            self.assertEqual(payload["summary"]["duplicate_groups"], 2)
            self.assertFalse(payload["delivery_ready"])

            asset_id = self.clone_asset("普通建筑编辑", FIXTURES / "mannequin_static.glb", kind="building")
            status = self._governance(client, asset_id)
            self.assertFalse(status["tracked"])
            self.assertTrue(status["ok"])
            self.assertEqual(status["status"], "ordinary")
            ordinary = batch.operation_precondition(
                self.settings, asset_id, "static_export", {}, check_tools=False,
            )
            self.assertTrue(ordinary["ok"], ordinary)

            self._tag(asset_id, "delivery_coverage")
            blocked = self._governance(client, asset_id)
            self.assertTrue(blocked["tracked"])
            self.assertFalse(blocked["ok"])
            self.assertEqual(blocked["code"], "sample_source_missing")
            self.assertIn("sample_source_missing", blocked["blockers"])
            self.assertIn("sample_authorization_missing", blocked["blockers"])
            self.assertEqual(blocked["recovery"]["route"], "/model/inspect")
            self.assertTrue(blocked["message"])
            precondition = batch.operation_precondition(
                self.settings, asset_id, "static_export", {}, check_tools=False,
            )
            self.assertFalse(precondition["ok"])
            self.assertEqual(precondition["code"], "sample_source_missing")
            self.assertEqual(precondition["recovery"]["route"], "/model/inspect")

    def test_registered_positive_sample_passes_and_missing_authorization_blocks_jobs_and_batches(self) -> None:
        with self.client() as client:
            positive_id = self.clone_asset(
                "已登记验收农夫", FIXTURES / "mannequin_rig.glb", kind="unit", confirmed=True,
            )
            registered = self._register(client, positive_id)
            self.assertTrue(registered["governance"]["tracked"])
            self.assertTrue(registered["governance"]["ok"], registered)
            self.assertEqual(registered["governance"]["code"], "coverage_ready")
            self.assertTrue(registered["governance"]["coverage_eligible"])
            self.assertEqual(registered["governance"]["blockers"], [])
            positive_precondition = batch.operation_precondition(
                self.settings, positive_id, "bone_edit", {"bone": "forearm.R", "position": [0, 0, 0]}, check_tools=False,
            )
            self.assertNotEqual(positive_precondition["code"], "sample_authorization_missing")

            asset_id = self.clone_asset(
                "缺授权验收农夫", FIXTURES / "mannequin_static.glb", kind="unit", confirmed=False,
            )
            registered = self._register(
                client, asset_id, authorization_status="missing", authorization_reference="",
            )
            self.assertFalse(registered["governance"]["ok"])
            self.assertEqual(registered["governance"]["code"], "sample_authorization_missing")

            before_asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            before_jobs = client.get("/api/jobs", headers=AUTH).json()
            before_pointers = sorted(
                (str(path.relative_to(self.workspace)), _sha(path))
                for path in (self.workspace / "published").rglob("*")
                if path.is_file()
            ) if (self.workspace / "published").is_dir() else []
            blocked_job = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {}},
            )
            self.assertEqual(blocked_job.status_code, 409, blocked_job.text)
            self.assertEqual(blocked_job.headers.get("X-WAS-Precondition-Code"), "sample_authorization_missing")
            self.assertEqual(len(client.get("/api/jobs", headers=AUTH).json()), len(before_jobs))

            batch_response = client.post(
                "/api/batches", headers=AUTH,
                json={
                    "name": "覆盖门禁批次",
                    "asset_ids": [asset_id],
                    "selected_asset_ids": [asset_id],
                    "options": {
                        "steps": {"rig": True, "equip": False, "action": False},
                        "keep_valid_rigs": False,
                        "coverage_mode": True,
                        "skip_blocked": True,
                    },
                },
            )
            self.assertEqual(batch_response.status_code, 200, batch_response.text)
            snapshot = batch_response.json()
            row = snapshot["rows"][0]
            self.assertEqual(row["state"], "blocked")
            self.assertEqual(row["reason_code"], "sample_authorization_missing")
            self.assertEqual(row["precheck"]["governance"]["code"], "sample_authorization_missing")

            execute = client.post(
                f"/api/batches/{snapshot['id']}/execute", headers=AUTH,
                json={"revision": snapshot["revision"]},
            )
            self.assertEqual(execute.status_code, 409, execute.text)
            self.assertEqual(execute.headers.get("X-WAS-Precondition-Code"), "sample_authorization_missing")
            detail = execute.json()["detail"]
            self.assertEqual(detail["code"], "sample_authorization_missing")
            self.assertEqual(len(client.get("/api/jobs", headers=AUTH).json()), len(before_jobs))
            after_asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(after_asset["latest_version"], before_asset["latest_version"])
            self.assertEqual(
                [(item["version"], item["state"]) for item in after_asset["versions"]],
                [(item["version"], item["state"]) for item in before_asset["versions"]],
            )
            after_pointers = sorted(
                (str(path.relative_to(self.workspace)), _sha(path))
                for path in (self.workspace / "published").rglob("*")
                if path.is_file()
            ) if (self.workspace / "published").is_dir() else []
            self.assertEqual(after_pointers, before_pointers)

    def test_registered_positive_coverage_batch_reaches_ready_and_ordinary_asset_still_plans(self) -> None:
        with self.client() as client:
            positive_id = self.clone_asset(
                "覆盖正例农夫", FIXTURES / "mannequin_rig.glb", kind="unit", confirmed=True,
            )
            self._register(client, positive_id)
            snapshot = client.post(
                "/api/batches", headers=AUTH,
                json={
                    "name": "覆盖正例批次",
                    "asset_ids": [positive_id],
                    "selected_asset_ids": [positive_id],
                    "options": {
                        "steps": {"rig": True, "equip": False, "action": False},
                        "keep_valid_rigs": False,
                        "coverage_mode": True,
                        "skip_blocked": True,
                    },
                },
            )
            self.assertEqual(snapshot.status_code, 200, snapshot.text)
            row = snapshot.json()["rows"][0]
            self.assertEqual(row["state"], "ready", row["precheck"])
            self.assertTrue(row["precheck"]["governance"]["ok"])
            self.assertEqual(row["precheck"]["governance"]["code"], "coverage_ready")

            # Keep ordinary content distinct from the registered positive
            # sample so this assertion exercises missing source/authorization,
            # not the duplicate-content rule.
            unique_rig = self.root / "ordinary_scaled_rig.glb"
            scale_glb_root_nodes(FIXTURES / "mannequin_rig.glb", unique_rig, 1.07)
            ordinary_id = self.clone_asset(
                "普通未登记单位", unique_rig, kind="unit", confirmed=True,
            )
            ordinary_precheck = batch.precheck_row(
                self.settings,
                db.get_asset(self.settings, ordinary_id) or {},
                "v0001",
                {
                    "steps": {"rig": True, "equip": False, "action": False},
                    "keep_valid_rigs": False,
                    "skip_blocked": True,
                },
                {},
                selected=True,
            )
            self.assertNotEqual(ordinary_precheck["state"], "blocked")
            self.assertFalse(ordinary_precheck["governance"]["tracked"])

            batch_denied = client.post(
                "/api/batches", headers=AUTH,
                json={
                    "name": "普通资产误标记覆盖批次",
                    "asset_ids": [ordinary_id],
                    "selected_asset_ids": [ordinary_id],
                    "options": {
                        "steps": {"rig": True, "equip": False, "action": False},
                        "keep_valid_rigs": False,
                        "coverage_mode": True,
                        "skip_blocked": True,
                    },
                },
            )
            self.assertEqual(batch_denied.status_code, 200, batch_denied.text)
            denied_row = batch_denied.json()["rows"][0]
            self.assertEqual(denied_row["state"], "blocked")
            self.assertEqual(denied_row["reason_code"], "sample_source_missing")

    def _add_modified_v2(self, asset_id: str) -> tuple[str, Path]:
        v1 = db.get_version(self.settings, asset_id, "v0001")
        self.assertIsNotNone(v1)
        v1_glb = Path(str(v1["glb_path"]))
        doc = _read_glb_json(v1_glb)
        doc.setdefault("asset", {})["extras"] = {"r11_b31_probe": "v0002-unregistered-content"}
        v2_glb = v1_glb.parent / "v0002_b31.glb"
        _rewrite_glb_json(v1_glb, v2_glb, doc)
        v2_sha = _sha(v2_glb)
        manifest_raw = v1.get("manifest_path")
        self.assertTrue(manifest_raw)
        manifest = json.loads(Path(str(manifest_raw)).read_text(encoding="utf-8"))
        manifest["version"] = "v0002"
        manifest["parent_version"] = "v0001"
        manifest["operation"] = "mesh_repair"
        manifest["glb"]["path"] = v2_glb.name
        manifest["glb"]["sha256"] = v2_sha
        manifest["glb"]["bytes"] = v2_glb.stat().st_size
        for entry in manifest.get("files", []):
            if isinstance(entry, dict) and entry.get("path") == v1_glb.name:
                entry["path"] = v2_glb.name
                entry["sha256"] = v2_sha
                entry["bytes"] = v2_glb.stat().st_size
        if isinstance(manifest.get("inspection"), dict):
            manifest["inspection"]["sha256"] = v2_sha
            manifest["inspection"]["bytes"] = v2_glb.stat().st_size
        v2_manifest = v1_glb.parent / "v0002_b31_manifest.json"
        v2_manifest.write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        db.add_version(
            self.settings, asset_id=asset_id, version="v0002", operation="mesh_repair",
            parent_version="v0001", state="published", source_sha256=v2_sha,
            glb_path=str(v2_glb), manifest_path=str(v2_manifest),
        )
        return v2_sha, v2_glb

    def test_version_change_requires_reregistration_before_coverage_gate(self) -> None:
        with self.client() as client:
            asset_id = self.clone_asset(
                "版本绑定门禁", FIXTURES / "mannequin_rig.glb", kind="unit", confirmed=True,
            )
            registered_v1 = self._register(client, asset_id, category="sword", role="sword")
            self.assertTrue(registered_v1["governance"]["ok"], registered_v1)
            v1_status = self._governance(client, asset_id)
            self.assertEqual(v1_status["version"], "v0001")
            self.assertEqual(v1_status["code"], "coverage_ready")

            v2_sha, v2_glb = self._add_modified_v2(asset_id)
            v2 = db.get_version(self.settings, asset_id, "v0002")
            asset = db.get_asset(self.settings, asset_id)
            v2_status = self._governance(client, asset_id)
            self.assertFalse(v2_status["ok"], v2_status)
            self.assertEqual(v2_status["version"], "v0002")
            self.assertEqual(v2_status["code"], "sample_version_mismatch")
            self.assertEqual(v2_status["sample"]["sha256"], v2_sha)
            self.assertNotEqual(v2_status["sample"].get("diagnostic", {}).get("status"), "completed")
            self.assertFalse(v2_status["coverage_eligible"])
            gate = __import__("warfire_asset_studio.asset_governance", fromlist=["gate_asset"]).gate_asset(
                self.settings, asset, v2, coverage_requested=True, version_name="v0002",
            )
            self.assertFalse(gate["ok"], gate)
            self.assertEqual(gate["code"], "sample_version_mismatch")

            precheck = batch.precheck_row(
                self.settings, asset, "v0002",
                {
                    "steps": {"rig": False, "equip": False, "action": True},
                    "actions": ["idle"], "action_policy": "only_missing",
                    "keep_valid_rigs": True, "skip_blocked": True, "coverage_mode": True,
                },
                {}, selected=True,
            )
            self.assertEqual(precheck["state"], "blocked")
            self.assertEqual(precheck["reason_code"], "sample_version_mismatch")

            before_jobs = len(db.list_jobs(self.settings))
            created = client.post(
                "/api/batches", headers=AUTH,
                json={
                    "name": "版本绑定覆盖批次",
                    "asset_ids": [asset_id], "selected_asset_ids": [asset_id],
                    "options": {
                        "steps": {"rig": False, "equip": False, "action": True},
                        "actions": ["idle"], "action_policy": "only_missing",
                        "keep_valid_rigs": True, "skip_blocked": True, "coverage_mode": True,
                    },
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            snapshot = created.json()
            row = snapshot["rows"][0]
            self.assertEqual(row["state"], "blocked")
            self.assertEqual(row["reason_code"], "sample_version_mismatch")
            execute = client.post(
                f"/api/batches/{snapshot['id']}/execute", headers=AUTH,
                json={"revision": snapshot["revision"]},
            )
            self.assertEqual(execute.status_code, 409, execute.text)
            self.assertEqual(execute.headers.get("X-WAS-Precondition-Code"), "sample_version_mismatch")
            self.assertEqual(len(db.list_jobs(self.settings)), before_jobs)

            reregistered = self._register(client, asset_id, category="sword", role="sword")
            self.assertTrue(reregistered["governance"]["ok"], reregistered)
            self.assertEqual(reregistered["governance"]["version"], "v0002")
            self.assertEqual(reregistered["governance"]["sample"]["sha256"], v2_sha)
            self.assertEqual(reregistered["governance"]["code"], "coverage_ready")
            old_version_gate = __import__("warfire_asset_studio.asset_governance", fromlist=["asset_status"]).asset_status(
                self.settings, asset_id, version_name="v0001",
            )
            self.assertFalse(old_version_gate["ok"])
            self.assertEqual(old_version_gate["code"], "sample_version_mismatch")
            self.assertIsNotNone(v2_glb)

    def test_tag_and_registration_removal_control_coverage_gate(self) -> None:
        with self.client() as client:
            tagged_id = self.clone_asset("仅标签覆盖", FIXTURES / "mannequin_static.glb", kind="building")
            self._tag(tagged_id, "delivery_coverage")
            tagged = self._governance(client, tagged_id)
            self.assertFalse(tagged["ok"])
            self.assertIn("delivery_coverage", tagged.get("coverage_tags", []))
            removed = client.delete(f"/api/assets/{tagged_id}/governance/tags", headers=AUTH)
            self.assertEqual(removed.status_code, 200, removed.text)
            self.assertTrue(removed.json()["governance"]["ok"])
            self.assertEqual(removed.json()["governance"]["status"], "ordinary")

            scaled = self.root / "registered_with_tag.glb"
            scale_glb_root_nodes(FIXTURES / "mannequin_static.glb", scaled, 1.061)
            registered_id = self.clone_asset("登记加标签", scaled, kind="building")
            self._register(client, registered_id, category="building", role="static_building")
            self._tag(registered_id, "delivery_coverage")
            unregistered = client.delete(f"/api/assets/{registered_id}/governance", headers=AUTH)
            self.assertEqual(unregistered.status_code, 200, unregistered.text)
            still_blocked = unregistered.json()["governance"]
            self.assertFalse(still_blocked["ok"], still_blocked)
            self.assertIn("delivery_coverage", still_blocked.get("coverage_tags", []))
            self.assertNotEqual(still_blocked.get("status"), "ordinary")
            removed_tag = client.delete(f"/api/assets/{registered_id}/governance/tags", headers=AUTH)
            self.assertEqual(removed_tag.status_code, 200, removed_tag.text)
            self.assertEqual(removed_tag.json()["governance"]["status"], "ordinary")
            self.assertTrue(removed_tag.json()["governance"]["ok"])

    def test_diagnostic_only_registration_does_not_block_ordinary_but_cannot_cover(self) -> None:
        asset_governance = __import__("warfire_asset_studio.asset_governance", fromlist=["x"])
        with self.client() as client:
            asset_id = self.clone_asset(
                "仅诊断登记", FIXTURES / "mannequin_rig.glb", kind="unit", confirmed=True,
            )
            registered = self._register(
                client, asset_id, category="farmer", role="wide_clothed_farmer", purpose="diagnostic_only",
            )
            status = registered["governance"]
            self.assertTrue(status["ok"], status)
            self.assertEqual(status["status"], "diagnostic_only")
            self.assertFalse(status["coverage_eligible"])
            self.assertEqual(status["sample"]["purpose"], "diagnostic_only")
            gate = asset_governance.gate_asset(
                self.settings, db.get_asset(self.settings, asset_id), db.get_version(self.settings, asset_id, "v0001"),
                coverage_requested=True, version_name="v0001",
            )
            self.assertFalse(gate["ok"], gate)
            self.assertEqual(gate["code"], "sample_purpose_not_coverage")
            precheck = batch.precheck_row(
                self.settings, db.get_asset(self.settings, asset_id), "v0001",
                {"steps": {"rig": True}, "keep_valid_rigs": False, "skip_blocked": True}, {}, selected=True,
            )
            self.assertNotEqual(precheck["state"], "blocked")
            report = asset_governance.evaluate_ledger(self.settings)
            farmer_row = next(row for row in report["coverage_matrix"] if row["category"] == "farmer")
            self.assertEqual(farmer_row["status"], "blocked")
            self.assertEqual(farmer_row["eligible_sample_ids"], [])
            self.assertIn("sample_purpose_not_coverage", farmer_row["blockers"])
            self.assertFalse(report["delivery_ready"])
            self.assertEqual(report["summary"]["eligible_records"], 0)

    def test_diagnostic_only_registration_binds_exact_version_and_content(self) -> None:
        asset_governance = __import__("warfire_asset_studio.asset_governance", fromlist=["x"])
        with self.client() as client:
            asset_id = self.clone_asset(
                "仅诊断版本绑定", FIXTURES / "mannequin_rig.glb", kind="unit", confirmed=True,
            )
            v1 = db.get_version(self.settings, asset_id, "v0001")
            self.assertIsNotNone(v1)
            v1_sha = _sha(Path(str(v1["glb_path"])))
            registered = self._register(
                client, asset_id, category="building", role="static_building", purpose="diagnostic_only",
            )
            first = registered["governance"]
            self.assertTrue(first["ok"], first)
            self.assertEqual(first["status"], "diagnostic_only")
            self.assertEqual(first["version"], "v0001")
            self.assertTrue(first["diagnostic_eligible"])
            self.assertEqual(first["sample"]["sha256"], v1_sha)

            v2_sha, _v2_glb = self._add_modified_v2(asset_id)
            latest = self._governance(client, asset_id)
            self.assertEqual(latest["version"], "v0002")
            self.assertEqual(latest["status"], "diagnostic_only")
            self.assertFalse(latest["gate_applies"])
            self.assertTrue(latest["ok"], latest)
            self.assertEqual(latest["code"], "sample_version_mismatch")
            self.assertFalse(latest["diagnostic_eligible"])
            self.assertFalse(latest["coverage_eligible"])
            self.assertFalse(latest["acceptance_eligible"])
            self.assertEqual(latest["sample"]["sha256"], v2_sha)
            self.assertEqual(latest["sample"]["registered_version"], "v0001")
            self.assertEqual(latest["sample"]["asset_version"], "v0002")
            self.assertNotEqual(latest["sample"]["diagnostic"]["status"], "completed")

            old_match = asset_governance.asset_status(
                self.settings, asset_id, version_name="v0001",
            )
            self.assertTrue(old_match["ok"], old_match)
            self.assertEqual(old_match["code"], "diagnostic_only")
            self.assertTrue(old_match["diagnostic_eligible"])
            self.assertEqual(old_match["sample"]["sha256"], v1_sha)

            coverage_gate = asset_governance.gate_asset(
                self.settings, db.get_asset(self.settings, asset_id),
                db.get_version(self.settings, asset_id, "v0002"),
                coverage_requested=True, version_name="v0002",
            )
            self.assertFalse(coverage_gate["ok"], coverage_gate)
            self.assertEqual(coverage_gate["code"], "sample_version_mismatch")

            precheck = batch.precheck_row(
                self.settings, db.get_asset(self.settings, asset_id), "v0002",
                {"steps": {"rig": True}, "keep_valid_rigs": True, "skip_blocked": True},
                {}, selected=True,
            )
            self.assertNotEqual(precheck["state"], "blocked", precheck)
            self.assertEqual(precheck["governance"]["code"], "sample_version_mismatch")

            reregistered = self._register(
                client, asset_id, category="building", role="static_building", purpose="diagnostic_only",
            )
            current = reregistered["governance"]
            self.assertTrue(current["ok"], current)
            self.assertEqual(current["version"], "v0002")
            self.assertEqual(current["code"], "diagnostic_only")
            self.assertTrue(current["diagnostic_eligible"])
            self.assertEqual(current["sample"]["sha256"], v2_sha)

    def test_many_diagnostic_only_registrations_never_make_delivery_ready(self) -> None:
        asset_governance = __import__("warfire_asset_studio.asset_governance", fromlist=["x"])
        pairs = [
            ("building", "static_building"), ("elephant", "body"), ("elephant", "trunk"),
            ("horse", "riderless"), ("chariot", "vehicle"), ("sword", "sword"),
            ("shield", "shield"), ("scabbard", "scabbard"), ("farmer", "wide_clothed_farmer"),
        ]
        for index, (category, role) in enumerate(pairs):
            target = self.root / f"many_diag_{index}.glb"
            scale_glb_root_nodes(FIXTURES / "mannequin_static.glb", target, 1.02 + index * 0.017)
            asset_id = self.clone_asset(f"多诊断登记-{index}", target, kind="building")
            asset_governance.register_asset(self.settings, asset_id, {
                "sample_id": f"probe.purpose.{index}", "category": category, "role": role,
                "purpose": "diagnostic_only",
                "source": {"status": "verified", "reference": "probe://source", "note": "probe"},
                "authorization": {"status": "cleared", "reference": "probe://auth", "note": "probe"},
                "diagnostic_policy": "structural",
            })
        report = asset_governance.evaluate_ledger(self.settings)
        self.assertFalse(report["delivery_ready"])
        self.assertEqual(report["summary"]["coverage_requirements_covered"], 0)
        for row in report["coverage_matrix"]:
            if row["kind"] == "acceptance":
                self.assertEqual(row["status"], "blocked", row)
                self.assertEqual(row["eligible_sample_ids"], [], row)

    def test_category_policy_blocks_structural_only_rigged_coverage(self) -> None:
        with self.client() as client:
            asset_id = self.clone_asset(
                "绑定策略阻断", FIXTURES / "mannequin_rig.glb", kind="unit", confirmed=True,
            )
            registered = self._register(
                client, asset_id, category="farmer", role="wide_clothed_farmer", diagnostic_policy="structural",
            )
            governance = registered["governance"]
            self.assertFalse(governance["ok"], governance)
            self.assertEqual(governance["code"], "sample_diagnostic_missing")
            sample = governance["sample"]
            self.assertEqual(sample["diagnostic_policy"], "binding_required")
            self.assertEqual(sample["diagnostic"]["binding"]["status"], "structural_only")
            self.assertFalse(sample["coverage_eligible"])

    def test_forged_client_diagnostic_payload_is_ignored(self) -> None:
        governance = _governance()
        with self.client() as client:
            asset_id = self.clone_asset(
                "伪造绑定诊断反例", FIXTURES / "mannequin_rig.glb", kind="unit", confirmed=True,
            )
            version = db.get_version(self.settings, asset_id, "v0001")
            self.assertIsNotNone(version)
            glb_path = Path(str(version["glb_path"]))
            sha = _sha(glb_path)
            size = glb_path.stat().st_size
            rules = [governance.DIAGNOSTIC_RULE_VERSION]
            binding_rule = getattr(governance, "BINDING_DIAGNOSIS_RULE_VERSION", "")
            if binding_rule and binding_rule not in rules:
                rules.append(binding_rule)
            for rule in rules:
                forged = {
                    "status": "completed",
                    "rule_version": rule,
                    "content_sha256": sha,
                    "bytes": size,
                    "inspection_ok": True,
                    "binding": {
                        "status": "passed",
                        "content_sha256": sha,
                        "bytes": size,
                        "rule_version": rule,
                        "reason": "caller supplied string",
                    },
                }
                response = client.put(
                    f"/api/assets/{asset_id}/governance",
                    headers=AUTH,
                    json={
                        "sample_id": "probe.binding.forged",
                        "category": "farmer",
                        "role": "wide_clothed_farmer",
                        "purpose": "acceptance_coverage",
                        "source": {"status": "verified", "reference": "probe://source", "note": ""},
                        "authorization": {"status": "cleared", "reference": "probe://auth", "note": ""},
                        "diagnostic_policy": "structural",
                        "diagnostic": forged,
                    },
                )
                self.assertEqual(response.status_code, 200, response.text)
                status = response.json()["governance"]
                self.assertFalse(status["ok"], status)
                self.assertEqual(status["code"], "sample_diagnostic_missing")
                self.assertFalse(status["coverage_eligible"])
                self.assertEqual(status["sample"]["diagnostic_policy"], "binding_required")
                self.assertNotEqual(status["sample"]["binding_diagnostic"].get("status"), "passed")
                self.assertFalse(status["sample"]["binding_diagnostic"].get("server_verified"))
                self.assertEqual(status["binding_diagnosis"]["status"], "missing")
            registration = db.get_asset_governance_registration(self.settings, asset_id)
            self.assertFalse(registration.get("diagnostic"))
            self.assertEqual(db.list_binding_diagnoses(self.settings, asset_id=asset_id), [])
            self.assertEqual(
                [job for job in db.list_jobs(self.settings, asset_id=asset_id) if job["type"] == "binding_diagnosis"],
                [],
            )

    def test_real_blender_binding_diagnosis_unlocks_skinned_farmer(self) -> None:
        governance = _governance()
        with self.client() as client:
            asset_id = self.clone_asset(
                "绑定诊断正例-已蒙皮", FIXTURES / "mannequin_rig.glb", kind="unit", confirmed=True,
            )
            version = db.get_version(self.settings, asset_id, "v0001")
            self.assertIsNotNone(version)
            glb_path = Path(str(version["glb_path"]))
            source_sha = _sha(glb_path)
            source_bytes = glb_path.stat().st_size
            before_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            before_versions = [(item["version"], item["state"]) for item in before_detail["versions"]]
            initial = self._register(
                client, asset_id, category="farmer", role="wide_clothed_farmer", diagnostic_policy="structural",
            )["governance"]
            self.assertFalse(initial["ok"], initial)
            self.assertEqual(initial["code"], "sample_diagnostic_missing")
            self.assertEqual(initial["sample"]["diagnostic_policy"], "binding_required")
            self.assertEqual(initial["binding_diagnosis"]["status"], "missing")

            triggered = client.post(f"/api/assets/{asset_id}/governance/diagnose", headers=AUTH, json={})
            self.assertEqual(triggered.status_code, 200, triggered.text)
            trigger_payload = triggered.json()
            job = trigger_payload["job"]
            self.assertIsNotNone(job)
            self.assertEqual(job["type"], "binding_diagnosis")
            self.assertEqual(job["asset_id"], asset_id)
            self.assertEqual(job["params"]["asset_version"], "v0001")
            self.assertEqual(job["params"]["expected_sha256"], source_sha)
            self.assertEqual(job["params"]["expected_bytes"], source_bytes)
            done = self.wait_job(client, job["id"], timeout=120)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            result = done["result"]
            self.assertTrue(str(result["diagnosis_id"]).startswith("binddiag_"))
            self.assertEqual(result["binding_mode"], "verify_existing_skin")
            self.assertEqual(result["content_sha256"], source_sha)
            self.assertEqual(result["bytes"], source_bytes)
            self.assertEqual(result["blender_version"], "5.3.1")
            self.assertEqual(result["rule_version"], governance.BINDING_DIAGNOSIS_RULE_VERSION)
            self.assertTrue(any(event.get("event_type") == "binding_diagnosis_issued" for event in done.get("events", [])))

            record = db.get_binding_diagnosis(self.settings, result["diagnosis_id"])
            self.assertIsNotNone(record)
            report_file = (self.workspace / str(record["report_path"])).resolve()
            self.assertTrue(str(report_file).startswith(str(self.workspace.resolve())))
            self.assertTrue(report_file.is_file())
            self.assertEqual(_sha(report_file), record["report_sha256"])
            report = json.loads(report_file.read_text(encoding="utf-8"))
            self.assertTrue(report["ok"])
            self.assertEqual(report["binding"]["status"], "passed")
            self.assertEqual(report["blender_version"], "5.3.1")
            self.assertGreater(float(report["deformation_check"]["max_displacement"]), 0.001)
            self.assertGreater(int(report["deformation_check"]["moved_vertices"]), 0)

            self.assertEqual(_sha(glb_path), source_sha)
            after_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(after_detail.get("latest_version"), before_detail.get("latest_version"))
            self.assertEqual([(item["version"], item["state"]) for item in after_detail["versions"]], before_versions)

            recovered = self._governance(client, asset_id)
            self.assertTrue(recovered["ok"], recovered)
            self.assertEqual(recovered["code"], "coverage_ready")
            self.assertTrue(recovered["coverage_eligible"])
            self.assertEqual(recovered["binding_diagnosis"]["status"], "passed")
            self.assertTrue(recovered["binding_diagnosis"]["valid"])
            binding = recovered["sample"]["binding_diagnostic"]
            self.assertTrue(binding["server_verified"])
            self.assertEqual(binding["status"], "passed")
            self.assertEqual(binding["diagnosis_id"], record["id"])
            self.assertEqual(binding["report_sha256"], record["report_sha256"])

            diagnoses = client.get(f"/api/assets/{asset_id}/governance/diagnoses", headers=AUTH).json()
            self.assertEqual(diagnoses["version"], "v0001")
            self.assertEqual(diagnoses["latest"]["status"], "passed")
            self.assertTrue(diagnoses["latest"]["valid"])
            self.assertEqual(len(diagnoses["diagnoses"]), 1)
            self.assertTrue(diagnoses["diagnoses"][0]["valid_for_current_version"])

            reused = client.post(f"/api/assets/{asset_id}/governance/diagnose", headers=AUTH, json={})
            self.assertEqual(reused.status_code, 200, reused.text)
            self.assertTrue(reused.json()["reused_existing_diagnosis"])
            self.assertIsNone(reused.json()["job"])
            self.assertEqual(
                len([item for item in db.list_jobs(self.settings, asset_id=asset_id) if item["type"] == "binding_diagnosis"]),
                1,
            )

    def test_real_blender_fresh_bind_diagnosis_for_unskinned_humanoid(self) -> None:
        governance = _governance()
        with self.client() as client:
            asset_id = self.clone_asset(
                "绑定诊断正例-临时绑定", FIXTURES / "mannequin_static.glb", kind="unit", confirmed=False,
            )
            version = db.get_version(self.settings, asset_id, "v0001")
            self.assertIsNotNone(version)
            glb_path = Path(str(version["glb_path"]))
            source_sha = _sha(glb_path)
            before_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            before_versions = [(item["version"], item["state"]) for item in before_detail["versions"]]
            initial = self._register(
                client, asset_id, category="farmer", role="wide_clothed_farmer", diagnostic_policy="structural",
            )["governance"]
            self.assertFalse(initial["ok"], initial)
            self.assertEqual(initial["code"], "sample_diagnostic_missing")

            triggered = client.post(f"/api/assets/{asset_id}/governance/diagnose", headers=AUTH, json={})
            self.assertEqual(triggered.status_code, 200, triggered.text)
            job = triggered.json()["job"]
            self.assertEqual(job["type"], "binding_diagnosis")
            done = self.wait_job(client, job["id"], timeout=180)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            result = done["result"]
            self.assertEqual(result["binding_mode"], "fresh_bind")
            self.assertEqual(result["blender_version"], "5.3.1")
            record = db.get_binding_diagnosis(self.settings, result["diagnosis_id"])
            self.assertIsNotNone(record)
            report_file = (self.workspace / str(record["report_path"])).resolve()
            report = json.loads(report_file.read_text(encoding="utf-8"))
            self.assertEqual(report["binding_mode"], "fresh_bind")
            self.assertEqual(report["content_sha256"], source_sha)
            self.assertNotEqual(report["verified_glb_sha256"], source_sha)
            self.assertEqual(report["verified_glb_sha256"], report["bound_output_sha256"])
            bind_meta = report["bind_template_report"]
            self.assertTrue(str(bind_meta["path"]).endswith("bind_template_report.json"))
            bind_path = (self.workspace / str(bind_meta["path"])).resolve()
            self.assertTrue(bind_path.is_file())
            self.assertEqual(_sha(bind_path), bind_meta["sha256"])
            self.assertEqual(_sha(glb_path), source_sha)
            after_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual([(item["version"], item["state"]) for item in after_detail["versions"]], before_versions)
            recovered = self._governance(client, asset_id)
            self.assertTrue(recovered["ok"], recovered)
            self.assertEqual(recovered["code"], "coverage_ready")
            self.assertEqual(recovered["binding_diagnosis"]["status"], "passed")
            self.assertTrue(recovered["binding_diagnosis"]["valid"])

    def test_server_binding_diagnosis_mismatches_are_blocked(self) -> None:
        governance = _governance()
        with self.client() as client:
            baseline_id = self.clone_asset(
                "绑定诊断有效种子", FIXTURES / "mannequin_rig.glb", kind="unit", confirmed=True,
            )
            self._register(client, baseline_id, category="farmer", role="wide_clothed_farmer")
        _seed_server_binding_diagnosis(self.settings, baseline_id)
        baseline = governance.asset_status(self.settings, baseline_id)
        self.assertTrue(baseline["ok"], baseline)
        self.assertEqual(baseline["code"], "coverage_ready")

        cases = (
            ("missing_report", {"report_missing": True}),
            ("outside_report", {"outside_report": True}),
            ("report_sha_mismatch", {"report_sha_override": "0" * 64}),
            ("job_not_passed", {"job_state": "failed"}),
            ("job_asset_mismatch", {"job_asset_id": "asset_other"}),
            ("job_version_mismatch", {"job_version": "v9999"}),
            ("job_result_diagnosis_mismatch", {"job_result_override": {"diagnosis_id": "binddiag_wrong"}}),
            ("rule_version_mismatch", {"record_rule_version": "was-binding-diagnosis-v0"}),
            ("blender_version_unverified", {"record_blender_version": "4.3.2", "report_blender_version": "4.3.2"}),
            ("only_structural_status", {"report_binding_status": "structural_only"}),
            ("glb_content_changed", {"tamper_glb_after": True}),
        )
        for index, (name, kwargs) in enumerate(cases):
            with self.subTest(case=name):
                scaled = self.root / f"binding_mismatch_{index}.glb"
                scale_glb_root_nodes(FIXTURES / "mannequin_rig.glb", scaled, 1.071 + index * 0.013)
                asset_id = self.clone_asset(
                    f"绑定诊断失配-{name}", scaled, kind="unit", confirmed=True,
                )
                with self.client() as client:
                    initial = self._register(
                        client, asset_id, category="farmer", role="wide_clothed_farmer", diagnostic_policy="structural",
                    )["governance"]
                    self.assertEqual(initial["code"], "sample_diagnostic_missing")
                _seed_server_binding_diagnosis(self.settings, asset_id, **kwargs)
                status = governance.asset_status(self.settings, asset_id)
                self.assertFalse(status["ok"], status)
                self.assertFalse(status["coverage_eligible"])
                self.assertIn(status["code"], {"sample_diagnostic_missing", "sample_sha_mismatch"})
                binding = (status.get("sample") or {}).get("binding_diagnostic") or {}
                if status["code"] == "sample_diagnostic_missing":
                    self.assertFalse(bool(binding.get("server_verified")))
                    self.assertNotEqual(binding.get("status"), "passed")


if __name__ == "__main__":
    unittest.main()
