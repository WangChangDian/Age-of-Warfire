from __future__ import annotations

import copy
import csv
import hashlib
import json
import os
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from warfire_asset_studio import batch, db, pipeline, rig_calibration
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.rig_calibration import (
    ALL_JOINTS,
    CORE_JOINTS,
    PROVISIONAL_MEDIAN_HEIGHT_RATIO,
    PROVISIONAL_P95_HEIGHT_RATIO,
    PROVISIONAL_REFERENCE,
    LOW_CONFIDENCE_REVIEW_THRESHOLD,
    _provisional_comparison,
    assess_prebind_calibration,
    normalize_markers,
)
from warfire_asset_studio.rig_calibration_baseline import run_calibration_baseline
from warfire_asset_studio.subprocess_env import clean_subprocess_env

try:  # unittest discover -s backend/tests
    from test_p2_batch import AUTH, BLENDER, FIXTURES, GODOT, REPO, TOKEN, P2BatchBase
except ImportError:  # package-style execution
    from .test_p2_batch import AUTH, BLENDER, FIXTURES, GODOT, REPO, TOKEN, P2BatchBase

VARIANT_GENERATOR = Path(__file__).resolve().parent / "r9_humanoid_fixture.py"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _valid_markers() -> dict[str, dict[str, list[float]]]:
    left = {
        "shoulder": [0.20, 0.0, 1.45],
        "elbow": [0.47, 0.0, 1.18],
        "wrist": [0.72, 0.0, 0.93],
        "finger_tip": [0.80, 0.0, 0.84],
        "hip": [0.10, 0.0, 0.92],
        "knee": [0.12, 0.0, 0.51],
        "ankle": [0.13, 0.0, 0.08],
        "toe": [0.13, -0.15, 0.03],
    }
    right = {}
    for joint, point in left.items():
        right[joint] = [-float(point[0]), float(point[1]), float(point[2])]
    return {"L": left, "R": right}


def _valid_probe(**overrides) -> dict:
    probe = {
        "height": 1.8,
        "fit_status": "measured",
        "fit_errors": [],
        "confidence": 0.95,
        "anatomical_errors": [],
        "max_terminal_outside_m": 0.0,
        "min_segment_inside_ratio": 1.0,
        "max_joint_centerline_deviation_m": 0.0,
        "max_symmetry_length_error": 0.0,
        "max_mirror_position_error_m": 0.0,
        "bounds": {"min": [-0.55, -0.25, 0.0], "max": [0.55, 0.25, 1.8], "height": 1.8},
        "mesh_stats": {"mesh_count": 1, "vertex_count": 5000},
    }
    probe.update(overrides)
    return probe


LEGACY_PREBIND_RULE_VERSION = "rig-prebind-gate-v1"
LEGACY_DRAFT_OPTIONS = {
    "auto_ground": True,
    "target_height": None,
    "facing": "front",
    "template_id": "standard_humanoid_18",
}


def _legacy_probe() -> dict:
    probe = _valid_probe()
    probe["options"] = copy.deepcopy(LEGACY_DRAFT_OPTIONS)
    return probe


def _legacy_v1_assessment(
    *,
    user_confirmed: bool,
    status: str,
    can_bind: bool,
    blocked: bool,
    rule_version: str = LEGACY_PREBIND_RULE_VERSION,
    views_reviewed: list[str] | None = None,
) -> dict:
    """Persisted assessment shaped like the frozen 4.0 release (rule v1)."""
    return {
        "rule_version": rule_version,
        "status": status,
        "blocked": blocked,
        "requires_confirmation": False,
        "user_confirmed": user_confirmed,
        "can_bind": can_bind,
        "markers_complete": True,
        "manual_markers_changed": False,
        "views_reviewed": list(views_reviewed or []),
        "blockers": [],
        "reviews": [],
        "checks": [],
        "recovery": None,
        "confidence": 0.95,
        "provisional_reference": copy.deepcopy(PROVISIONAL_REFERENCE),
    }


def _legacy_4_0_unconfirmed_assessment(views_reviewed: list[str] | None = None) -> dict:
    # Measured 4.0 row: high-confidence auto markers were persisted as
    # status=ready / can_bind=true while user_confirmed stayed false.
    return _legacy_v1_assessment(
        user_confirmed=False,
        status="ready",
        can_bind=True,
        blocked=False,
        views_reviewed=views_reviewed,
    )


class Round11Batch4AssessmentTests(unittest.TestCase):
    def test_missing_conflicting_overlapping_and_out_of_bounds_markers_block(self) -> None:
        auto = _valid_markers()
        probe = _valid_probe()
        missing = copy.deepcopy(auto)
        del missing["L"]["elbow"]
        result = assess_prebind_calibration(auto, missing, probe)
        self.assertTrue(result["blocked"])
        self.assertFalse(result["can_bind"])
        self.assertIn("missing_markers", {item["code"] for item in result["blockers"]})
        self.assertIn("elbow.L", result["blockers"][0]["message"])

        swapped = {"L": copy.deepcopy(auto["R"]), "R": copy.deepcopy(auto["L"])}
        result = assess_prebind_calibration(auto, swapped, probe)
        self.assertTrue(result["blocked"])
        self.assertIn("left_right_conflict", {item["code"] for item in result["blockers"]})

        overlap = copy.deepcopy(auto)
        overlap["L"]["elbow"] = list(overlap["L"]["shoulder"])
        result = assess_prebind_calibration(auto, overlap, probe)
        self.assertTrue(result["blocked"])
        self.assertIn("overlapping_joints", {item["code"] for item in result["blockers"]})

        outside = copy.deepcopy(auto)
        outside["L"]["wrist"][0] = 9.0
        result = assess_prebind_calibration(auto, outside, probe)
        self.assertTrue(result["blocked"])
        self.assertIn("marker_out_of_bounds", {item["code"] for item in result["blockers"]})

        invalid = copy.deepcopy(auto)
        invalid["L"]["hip"] = [float("nan"), 0.1, 0.9]
        clean, errors = normalize_markers(invalid)
        self.assertNotIn("hip", clean["L"])
        self.assertIn("invalid_coordinate:L.hip", errors)

    def test_low_confidence_manual_edits_and_unusual_proportions_require_confirmation(self) -> None:
        auto = _valid_markers()
        low_probe = _valid_probe(confidence=LOW_CONFIDENCE_REVIEW_THRESHOLD - 0.2)
        result = assess_prebind_calibration(auto, auto, low_probe)
        self.assertFalse(result["blocked"])
        self.assertTrue(result["requires_confirmation"])
        self.assertFalse(result["can_bind"])
        self.assertEqual(result["status"], "needs_confirmation")
        self.assertIn("low_fit_confidence", {item["code"] for item in result["reviews"]})
        confirmed = assess_prebind_calibration(auto, auto, low_probe, user_confirmed=True)
        self.assertTrue(confirmed["can_bind"])
        self.assertEqual(confirmed["status"], "confirmed")

        manual = copy.deepcopy(auto)
        manual["L"]["elbow"][2] += 0.004
        changed = assess_prebind_calibration(auto, manual, _valid_probe(), views_reviewed=[])
        self.assertFalse(changed["blocked"])
        self.assertTrue(changed["requires_confirmation"])
        self.assertIn("missing_required_views", {item["code"] for item in changed["reviews"]})
        self.assertTrue(any(item["code"] == "manual_markers_changed" for item in changed["checks"]))
        reviewed = assess_prebind_calibration(auto, manual, _valid_probe(), views_reviewed=["front", "side"])
        self.assertFalse(reviewed["blocked"])
        self.assertFalse(reviewed["requires_confirmation"], reviewed["reviews"])
        self.assertTrue(reviewed["manual_markers_changed"])

        unusual = copy.deepcopy(auto)
        unusual["L"]["shoulder"][0] = 0.78
        unusual["R"]["shoulder"][0] = -0.78
        result = assess_prebind_calibration(auto, unusual, _valid_probe())
        self.assertFalse(result["blocked"])
        self.assertTrue(result["requires_confirmation"])
        self.assertIn("unusual_shoulder_width", {item["code"] for item in result["reviews"]})

    def test_provisional_reference_is_reported_but_never_gates(self) -> None:
        auto = _valid_markers()
        probe = _valid_probe(
            median_height_ratio=0.20,
            p95_height_ratio=0.30,
            anatomical_errors=[],
        )
        result = assess_prebind_calibration(auto, auto, probe)
        self.assertEqual(result["status"], "ready")
        self.assertFalse(result["can_bind"])
        self.assertTrue(result["manual_confirmation_required"])
        self.assertFalse(result["blocked"])
        confirmed = assess_prebind_calibration(auto, auto, probe, user_confirmed=True)
        self.assertTrue(confirmed["can_bind"])
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertEqual(result["provisional_reference"]["approved"], False)
        self.assertEqual(result["provisional_reference"]["is_gate"], False)
        self.assertEqual(result["provisional_reference"]["status"], "provisional_reference_not_a_gate")
        comparison = _provisional_comparison(0.20, 0.30)
        self.assertFalse(comparison["median_within_provisional_reference"])
        self.assertFalse(comparison["p95_within_provisional_reference"])
        self.assertFalse(comparison["approved"])
        self.assertFalse(comparison["is_gate"])
        self.assertEqual(PROVISIONAL_REFERENCE["median_height_ratio_max"], PROVISIONAL_MEDIAN_HEIGHT_RATIO)
        self.assertEqual(PROVISIONAL_REFERENCE["p95_height_ratio_max"], PROVISIONAL_P95_HEIGHT_RATIO)


@unittest.skipUnless(Path(BLENDER).is_file(), "缺少 Blender 5.3.1")
class Round11Batch4BaselineTests(unittest.TestCase):
    def test_baseline_outputs_quantiles_same_source_differences_and_provisional_status(self) -> None:
        with tempfile.TemporaryDirectory(prefix="was_r11_b4_baseline_test_") as temp:
            out = Path(temp)
            report = run_calibration_baseline(REPO, out, blender_path=BLENDER)
            self.assertEqual(report["rule_version"], "rig-calibration-baseline-v1")
            self.assertEqual(report["status"], "measured")
            self.assertFalse(report["hard_gate_applied"])
            provisional = report["provisional_reference"]
            self.assertFalse(provisional["approved"])
            self.assertFalse(provisional["is_gate"])
            self.assertEqual(provisional["status"], "provisional_reference_not_a_gate")
            result = report["provisional_reference_result"]
            self.assertFalse(result["approved"])
            self.assertFalse(result["is_gate"])
            # The measured baseline is above the unapproved trial lines; that
            # must be reported honestly and must not fail or alter the baseline.
            self.assertFalse(result["median_within_provisional_reference"])
            self.assertFalse(result["p95_within_provisional_reference"])

            samples = {item["sample_id"]: item for item in report["samples"]}
            self.assertEqual(len(samples), 9)
            for sample_id in (
                "mannequin_static", "mannequin_rig", "mannequin_scale_0.82",
                "soldier_textured", "soldier_white", "sword_shield_textured", "sword_shield_white",
                "tall_slim_tpose", "short_broad_apose",
            ):
                self.assertIn(sample_id, samples)
                self.assertEqual(samples[sample_id]["missing_joint_keys"], [], sample_id)
                self.assertEqual(len(samples[sample_id]["errors"]), 12, sample_id)
                silhouette = samples[sample_id]["mesh_silhouette"]
                for view in ("front", "side"):
                    self.assertEqual(silhouette[view]["cols"], 64, (sample_id, view))
                    self.assertEqual(silhouette[view]["rows"], 64, (sample_id, view))
                    self.assertGreater(silhouette[view]["occupied_cells"], 100, (sample_id, view))
                    self.assertTrue(silhouette[view]["runs"], (sample_id, view))
            self.assertTrue(samples["mannequin_scale_0.82"]["geometry_scale_only"])
            self.assertFalse(samples["mannequin_scale_0.82"]["count_in_quantiles"])
            self.assertFalse(samples["mannequin_scale_0.82"]["independent_body_type"])
            diversity = report["body_diversity"]
            self.assertIn("mannequin_scale_0.82", diversity["geometry_scale_only_excluded_from_diversity"])
            self.assertEqual(diversity["real_unique_body_type_count"], 3)
            self.assertEqual(len(diversity["real_independent_body_types"]), 3)
            self.assertEqual(len(diversity["parametric_fixture_body_types"]), 2)
            self.assertEqual(diversity["unique_quantile_body_type_count"], 5)
            self.assertEqual(len(diversity["quantile_sample_ids"]), 8)
            heights = {round(float(item["height_m"]), 3) for item in report["samples"] if item["count_in_quantiles"]}
            self.assertGreaterEqual(len(heights), 4)

            summary = report["summary"]
            self.assertEqual(summary["sample_count"], 9)
            self.assertEqual(summary["quantile_sample_count"], 8)
            self.assertEqual(summary["quantile_joint_count"], 96)
            for joint in CORE_JOINTS:
                item = summary["by_joint"][joint]
                self.assertEqual(item["count"], 16, joint)
                for key in ("median_height_ratio", "p95_height_ratio", "worst_height_ratio", "median_error_m", "p95_error_m", "worst_error_m"):
                    self.assertIsNotNone(item[key], (joint, key))
                self.assertLessEqual(item["median_height_ratio"], item["p95_height_ratio"])
                self.assertLessEqual(item["p95_height_ratio"], item["worst_height_ratio"])
                self.assertFalse(item["provisional_reference_approved"])
            self.assertEqual(summary["overall"]["count"], 96)

            pairs = {item["pair"]: item for item in report["same_source_differences"]}
            self.assertEqual(set(pairs), {"mannequin_same_source", "soldier_texture_vs_white", "sword_shield_texture_vs_white"})
            for pair in pairs.values():
                self.assertTrue(pair["explanation"])
                self.assertTrue(pair["joint_deltas"])
                self.assertIn("vertex_count_left", pair)

            self.assertTrue((out / "rig_calibration_baseline.json").is_file())
            csv_path = out / "rig_calibration_joint_errors.csv"
            with csv_path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 108)
            self.assertIn("error_height_ratio", rows[0])
            self.assertIn("pred_front_px", rows[0])
            self.assertIn("ref_side_py", rows[0])
            svgs = sorted((out / "front_side_views").glob("*.svg"))
            self.assertEqual(len(svgs), 18)
            for svg in svgs:
                self.assertIn("calibration-silhouette-run", svg.read_text(encoding="utf-8"), svg.name)
            self.assertFalse((out / "generated_fixtures").exists())


def _generate_variant(variant: str, root: Path) -> Path:
    output = root / f"{variant}.glb"
    env = clean_subprocess_env(temp_dir=root / "tmp")
    env["WAS_R9_VARIANT"] = variant
    env["WAS_R9_OUTPUT"] = str(output)
    proc = subprocess.run(
        [BLENDER, "--background", "--factory-startup", "--python", str(VARIANT_GENERATOR)],
        cwd=str(root), text=True, capture_output=True, timeout=180, env=env,
    )
    if proc.returncode != 0 or not output.is_file():
        raise AssertionError(f"无法生成校准负例 {variant}: {(proc.stderr or proc.stdout)[-1200:]}")
    return output


class Round11Batch4ApiTests(P2BatchBase):
    def _state(self, client: TestClient, asset_id: str) -> tuple:
        detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
        jobs = client.get("/api/jobs", headers=AUTH).json()
        versions = [
            (item["version"], item.get("state"), item.get("artifact_sha256"))
            for item in detail.get("versions", [])
        ]
        pointers = []
        published_root = self.workspace / "published"
        if published_root.is_dir():
            for path in sorted(published_root.rglob("*")):
                if path.is_file():
                    pointers.append((str(path.relative_to(self.workspace)), _sha256(path)))
        return detail.get("latest_version"), tuple(versions), len(jobs), tuple(pointers)

    def test_calibration_api_blocks_bad_markers_then_confirmed_real_bind(self) -> None:
        original_fixture = FIXTURES / "mannequin_static.glb"
        original_sha = _sha256(original_fixture)
        with self.client() as client:
            asset_id = self.clone_asset("绑前校准真实正例", original_fixture)
            source = Path(str(db.source_version(self.settings, asset_id)["glb_path"]))
            source_sha = _sha256(source)
            before = self._state(client, asset_id)
            created = client.post(f"/api/assets/{asset_id}/rig-calibration", headers=AUTH, json={})
            self.assertEqual(created.status_code, 200, created.text)
            draft = created.json()
            self.assertEqual(draft["asset_version"], "v0001")
            self.assertEqual(draft["assessment"]["status"], "ready", draft["assessment"])
            self.assertFalse(draft["assessment"]["can_bind"])
            self.assertFalse(draft["assessment"]["user_confirmed"])
            self.assertFalse(draft["assessment"]["auto_accepted"])
            self.assertTrue(draft["assessment"]["manual_confirmation_required"])
            self.assertEqual(draft["assessment"]["recovery"]["code"], "manual_confirmation_required")
            self.assertFalse(draft["assessment"]["provisional_reference"]["is_gate"])
            self.assertEqual(draft["options"]["facing"], "front")
            for side in ("L", "R"):
                self.assertEqual(set(draft["markers"][side]), set(ALL_JOINTS))
            draft_id = draft["id"]

            swapped = copy.deepcopy(draft["markers"])
            swapped["L"], swapped["R"] = swapped["R"], swapped["L"]
            bad = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft_id}", headers=AUTH,
                json={"markers": swapped, "views_reviewed": [], "user_confirmed": False, "revision": draft["revision"]},
            )
            self.assertEqual(bad.status_code, 200, bad.text)
            bad_draft = bad.json()
            self.assertEqual(bad_draft["assessment"]["status"], "blocked")
            self.assertIn("left_right_conflict", {item["code"] for item in bad_draft["assessment"]["blockers"]})
            rejected = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {
                    "source_version": "v0001", "template_id": "standard_humanoid_18", "calibration_draft_id": draft_id,
                }},
            )
            self.assertEqual(rejected.status_code, 409, rejected.text)
            self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "left_right_conflict")
            self.assertEqual(self._state(client, asset_id), before)

            reset = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft_id}", headers=AUTH,
                json={"markers": draft["auto_markers"], "views_reviewed": [], "user_confirmed": False, "revision": bad_draft["revision"]},
            )
            self.assertEqual(reset.status_code, 200, reset.text)
            reset_draft = reset.json()
            self.assertEqual(reset_draft["assessment"]["status"], "ready", reset_draft["assessment"])
            self.assertFalse(reset_draft["assessment"]["can_bind"])

            unconfirmed_auto = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {
                    "source_version": "v0001", "template_id": "standard_humanoid_18", "calibration_draft_id": draft_id,
                }},
            )
            self.assertEqual(unconfirmed_auto.status_code, 409, unconfirmed_auto.text)
            self.assertEqual(unconfirmed_auto.headers.get("X-WAS-Precondition-Code"), "prebind_confirmation_required")
            self.assertEqual(self._state(client, asset_id), before)

            manual = copy.deepcopy(draft["auto_markers"])
            manual["L"]["elbow"][1] = round(float(manual["L"]["elbow"][1]) + 0.004, 6)
            edited = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft_id}", headers=AUTH,
                json={"markers": manual, "views_reviewed": [], "user_confirmed": False, "revision": reset_draft["revision"]},
            )
            self.assertEqual(edited.status_code, 200, edited.text)
            edited_draft = edited.json()
            self.assertFalse(edited_draft["assessment"]["blocked"])
            self.assertTrue(edited_draft["assessment"]["requires_confirmation"])
            self.assertTrue(edited_draft["assessment"]["manual_markers_changed"])
            self.assertIn("missing_required_views", {item["code"] for item in edited_draft["assessment"]["reviews"]})
            self.assertFalse(edited_draft["assessment"]["can_bind"])
            unconfirmed = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {
                    "source_version": "v0001", "template_id": "standard_humanoid_18", "calibration_draft_id": draft_id,
                }},
            )
            self.assertEqual(unconfirmed.status_code, 409, unconfirmed.text)
            self.assertEqual(unconfirmed.headers.get("X-WAS-Precondition-Code"), "prebind_confirmation_required")
            self.assertEqual(self._state(client, asset_id), before)

            confirmed = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft_id}", headers=AUTH,
                json={
                    "markers": manual, "views_reviewed": ["front", "side"],
                    "user_confirmed": True, "revision": edited_draft["revision"],
                },
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            confirmed_draft = confirmed.json()
            self.assertEqual(confirmed_draft["assessment"]["status"], "confirmed", confirmed_draft["assessment"])
            self.assertTrue(confirmed_draft["assessment"]["can_bind"])

            queued = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {
                    "source_version": "v0001", "template_id": "standard_humanoid_18", "calibration_draft_id": draft_id,
                }},
            )
            self.assertEqual(queued.status_code, 200, queued.text)
            done = self.wait_job(client, queued.json()["id"], timeout=240)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            result = done["result"]
            self.assertEqual(result["version"], "v0002")
            self.assertFalse(result["cache_hit"])
            self.assertEqual(result["calibration_draft_id"], draft_id)
            self.assertTrue(result["calibration_markers_applied"])
            pre_bind = result["pre_bind_calibration"]
            self.assertEqual(pre_bind["status"], "confirmed")
            self.assertTrue(pre_bind["manual_markers_changed"])
            self.assertTrue(pre_bind["user_confirmed"])
            self.assertFalse(pre_bind["auto_accepted"])
            self.assertEqual(pre_bind["views_reviewed"], ["front", "side"])
            self.assertFalse(pre_bind["provisional_reference"]["is_gate"])
            self.assertFalse(result["auto_accepted"])
            self.assertTrue(result["user_confirmed"])
            manifest = json.loads(Path(result["manifest_path"]).read_text(encoding="utf-8"))
            self.assertTrue(manifest["rig"]["calibration_markers_applied"])
            self.assertEqual(manifest["rig"]["calibration_draft_id"], draft_id)
            self.assertEqual(manifest["rig"]["pre_bind_calibration"]["status"], "confirmed")
            self.assertFalse(manifest["rig"]["auto_accepted"])
            self.assertTrue(manifest["rig"]["user_confirmed"])
            self.assertEqual(manifest["rig"]["pre_bind_calibration"]["views_reviewed"], ["front", "side"])
            rest_record = manifest["rest_record"]
            self.assertFalse(rest_record["estimated"])
            bones = rest_record["bones"]
            for bone, joint in (("upper_arm.L", "shoulder"), ("forearm.L", "elbow"), ("hand.L", "wrist")):
                self.assertEqual(bones[bone]["head"], [
                    round(float(manual["L"][joint][0]), 6),
                    round(float(manual["L"][joint][2]), 6),
                    round(-float(manual["L"][joint][1]), 6),
                ])
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0002")
            self.assertEqual({item["version"] for item in detail["versions"]}, {"v0001", "v0002"})
            self.assertEqual(_sha256(original_fixture), original_sha)
            self.assertEqual(_sha256(source), source_sha)

    def test_calibration_cancel_and_stale_preview_options_never_create_version_or_job(self) -> None:
        original_fixture = FIXTURES / "mannequin_static.glb"
        original_sha = _sha256(original_fixture)
        with self.client() as client:
            asset_id = self.clone_asset("绑前校准取消与选项失效", original_fixture)
            before = self._state(client, asset_id)
            created = client.post(f"/api/assets/{asset_id}/rig-calibration", headers=AUTH, json={})
            self.assertEqual(created.status_code, 200, created.text)
            draft = created.json()
            draft_id = draft["id"]
            # Facing is a reversible annotation-view orientation: it saves
            # immediately and mirrors the front projection without invalidating
            # the geometric preview or requiring a new Blender run.
            facing = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft_id}", headers=AUTH,
                json={"options": {"facing": "back"}, "revision": draft["revision"]},
            )
            self.assertEqual(facing.status_code, 200, facing.text)
            facing_draft = facing.json()
            self.assertEqual(facing_draft["options"]["facing"], "back")
            self.assertEqual(facing_draft["assessment"]["status"], "ready", facing_draft["assessment"])
            self.assertFalse(facing_draft["assessment"]["can_bind"])
            self.assertFalse(facing_draft["assessment"]["user_confirmed"])
            stale = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft_id}", headers=AUTH,
                json={"options": {"auto_ground": False}, "revision": facing_draft["revision"]},
            )
            self.assertEqual(stale.status_code, 200, stale.text)
            stale_draft = stale.json()
            self.assertTrue(stale_draft["assessment"]["blocked"], stale_draft["assessment"])
            self.assertIn("preview_options_stale", {item["code"] for item in stale_draft["assessment"]["blockers"]})
            rejected = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {
                    "source_version": "v0001", "template_id": "standard_humanoid_18", "calibration_draft_id": draft_id,
                }},
            )
            self.assertEqual(rejected.status_code, 409, rejected.text)
            self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "preview_options_stale")
            self.assertEqual(self._state(client, asset_id), before)

            cancelled = client.delete(f"/api/assets/{asset_id}/rig-calibration/{draft_id}", headers=AUTH)
            self.assertEqual(cancelled.status_code, 200, cancelled.text)
            self.assertEqual(cancelled.json()["status"], "cancelled")
            after_cancel = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {
                    "source_version": "v0001", "template_id": "standard_humanoid_18", "calibration_draft_id": draft_id,
                }},
            )
            self.assertEqual(after_cancel.status_code, 409, after_cancel.text)
            self.assertEqual(after_cancel.headers.get("X-WAS-Precondition-Code"), "prebind_calibration_cancelled")
            self.assertEqual(self._state(client, asset_id), before)

            back = client.post(
                f"/api/assets/{asset_id}/rig-calibration", headers=AUTH,
                json={"facing": "back", "auto_ground": True},
            )
            self.assertEqual(back.status_code, 200, back.text)
            back_draft = back.json()
            self.assertEqual(back_draft["options"]["facing"], "back")
            self.assertEqual(back_draft["probe"]["options"]["facing"], "back")
            self.assertFalse(back_draft["assessment"]["can_bind"], back_draft["assessment"])
            self.assertEqual(back_draft["assessment"]["status"], "ready")
            client.delete(f"/api/assets/{asset_id}/rig-calibration/{back_draft['id']}", headers=AUTH)
            self.assertEqual(self._state(client, asset_id), before)
            self.assertEqual(_sha256(original_fixture), original_sha)

    def test_no_draft_single_and_batch_block_unskinned_before_job_or_blender(self) -> None:
        with tempfile.TemporaryDirectory(prefix="was_r11_b4_1_gate_") as temp:
            blob = _generate_variant("incomplete_blob", Path(temp))
            cases = [
                ("低把握歧义无草稿", blob),
                ("高把握自动标记无草稿", FIXTURES / "mannequin_static.glb"),
            ]
            with self.client() as client:
                for label, fixture in cases:
                    asset_id = self.clone_asset(label, fixture)
                    before = self._state(client, asset_id)
                    # Single public API: no draft => 409 before a job exists.
                    rejected = client.post(
                        "/api/jobs", headers=AUTH,
                        json={"type": "rig", "asset_id": asset_id, "params": {
                            "source_version": "v0001", "template_id": "standard_humanoid_18",
                        }},
                    )
                    self.assertEqual(rejected.status_code, 409, (label, rejected.text))
                    self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "prebind_calibration_draft_required")
                    detail = rejected.json()
                    self.assertIn("无骨架模型必须先经过服务端绑前校准", str(detail))
                    # Recovery is actionable and points at the single calibration page.
                    pre = batch.operation_precondition(
                        self.settings, asset_id, "rig",
                        {"source_version": "v0001", "template_id": "standard_humanoid_18"},
                        version_name="v0001",
                    )
                    self.assertFalse(pre["ok"], pre)
                    self.assertEqual(pre["code"], "prebind_calibration_draft_required")
                    self.assertEqual((pre.get("recovery") or {}).get("route"), "/model/rigging")
                    self.assertEqual((pre.get("recovery") or {}).get("action"), "open_prebind_calibration")
                    self.assertEqual(self._state(client, asset_id), before)

                    # Authoritative batch precheck: unskinned create is blocked, not auto_bind.
                    options = {
                        "steps": {"rig": True, "equip": False, "action": False},
                        "keep_valid_rigs": False,
                        "skip_blocked": True,
                    }
                    row_precheck = batch.precheck_row(
                        self.settings, db.get_asset(self.settings, asset_id), "v0001", options, {}, selected=True,
                    )
                    self.assertEqual(row_precheck["state"], "blocked", row_precheck)
                    self.assertEqual(row_precheck["reason_code"], "prebind_calibration_draft_required")
                    self.assertEqual(row_precheck["recovery"]["route"], "/model/rigging")
                    rig_op = next(item for item in row_precheck["operations"] if item["step"] == "rig")
                    self.assertEqual(rig_op["action"], "blocked")
                    self.assertEqual(rig_op["reason_code"], "prebind_calibration_draft_required")
                    self.assertNotIn("auto_bind", str(row_precheck["operations"]))

                    created = client.post("/api/batches", headers=AUTH, json={
                        "name": f"批次门禁-{label}", "asset_ids": [asset_id], "selected_asset_ids": [asset_id],
                        "options": options,
                    })
                    self.assertEqual(created.status_code, 200, created.text)
                    snapshot = created.json()
                    self.assertEqual(snapshot["rows"][0]["state"], "blocked", snapshot["rows"][0])
                    self.assertEqual(snapshot["rows"][0]["reason_code"], "prebind_calibration_draft_required")
                    execute = client.post(
                        f"/api/batches/{snapshot['id']}/execute", headers=AUTH,
                        json={"revision": snapshot["revision"]},
                    )
                    self.assertEqual(execute.status_code, 409, execute.text)
                    self.assertEqual(execute.json().get("detail"), "no_ready_rows")
                    self.assertEqual(self._state(client, asset_id), before)
                    self.assertEqual([j for j in client.get("/api/jobs", headers=AUTH).json() if j.get("asset_id") == asset_id], [])
                self.assertEqual(_sha256(FIXTURES / "mannequin_static.glb"), "907763b864b4e4220b2671b32eaafba38e73ea18be0c5c1cbb7c28d18144e25a")

    def test_unconfirmed_draft_preserves_false_provenance_and_requires_explicit_confirmation(self) -> None:
        original = FIXTURES / "mannequin_static.glb"
        with self.client() as client:
            asset_id = self.clone_asset("未确认高把握草稿不得自动发布", original)
            before = self._state(client, asset_id)
            created = client.post(f"/api/assets/{asset_id}/rig-calibration", headers=AUTH, json={})
            self.assertEqual(created.status_code, 200, created.text)
            draft = created.json()
            self.assertEqual(draft["assessment"]["status"], "ready")
            self.assertFalse(draft["assessment"]["can_bind"])
            self.assertFalse(draft["user_confirmed"])
            self.assertEqual(draft["views_reviewed"], [])
            self.assertFalse(draft["assessment"]["auto_accepted"])
            # resolve_draft_for_pipeline must not launder missing confirmation.
            with self.assertRaises(RuntimeError) as raised:
                rig_calibration.resolve_draft_for_pipeline(
                    self.settings,
                    draft_id=draft["id"], asset_id=asset_id, asset_version="v0001",
                    source_sha256=draft["source_sha256"], source_bytes=int(draft["source_bytes"]),
                    template_id="standard_humanoid_18",
                )
            self.assertIn("prebind_confirmation_required", str(raised.exception))
            stored = db.get_rig_calibration_draft(self.settings, draft["id"])
            self.assertEqual(int(stored["user_confirmed"]), 0)
            self.assertFalse(stored["assessment"]["can_bind"])
            rejected = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {
                    "source_version": "v0001", "template_id": "standard_humanoid_18",
                    "calibration_draft_id": draft["id"],
                }},
            )
            self.assertEqual(rejected.status_code, 409, rejected.text)
            self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "prebind_confirmation_required")
            self.assertEqual(self._state(client, asset_id), before)
            # Explicit human confirmation is the only route to bind.
            confirm = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft['id']}", headers=AUTH,
                json={
                    "markers": draft["auto_markers"], "views_reviewed": ["front", "side"],
                    "user_confirmed": True, "revision": draft["revision"],
                },
            )
            self.assertEqual(confirm.status_code, 200, confirm.text)
            confirmed = confirm.json()
            self.assertEqual(confirmed["assessment"]["status"], "confirmed")
            self.assertTrue(confirmed["assessment"]["can_bind"])
            self.assertFalse(confirmed["assessment"]["auto_accepted"])
            stored = db.get_rig_calibration_draft(self.settings, draft["id"])
            self.assertEqual(int(stored["user_confirmed"]), 1)
            self.assertEqual(stored["views_reviewed"], ["front", "side"])
            queued = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {
                    "source_version": "v0001", "template_id": "standard_humanoid_18",
                    "calibration_draft_id": draft["id"],
                }},
            )
            self.assertEqual(queued.status_code, 200, queued.text)
            done = self.wait_job(client, queued.json()["id"], timeout=240)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            result = done["result"]
            self.assertTrue(result["user_confirmed"])
            self.assertFalse(result["auto_accepted"])
            manifest = json.loads(Path(result["manifest_path"]).read_text(encoding="utf-8"))
            pre_bind = manifest["rig"]["pre_bind_calibration"]
            self.assertTrue(pre_bind["user_confirmed"])
            self.assertFalse(pre_bind["auto_accepted"])
            self.assertEqual(pre_bind["views_reviewed"], ["front", "side"])
            self.assertEqual(pre_bind["status"], "confirmed")
            self.assertFalse(pre_bind["manual_markers_changed"])

    def test_public_draft_put_requires_revision_and_uses_atomic_conditional_update(self) -> None:
        original = FIXTURES / "mannequin_static.glb"
        with self.client() as client:
            asset_id = self.clone_asset("草稿 revision 并发门禁", original)
            created = client.post(f"/api/assets/{asset_id}/rig-calibration", headers=AUTH, json={})
            self.assertEqual(created.status_code, 200, created.text)
            draft = created.json()
            draft_id = draft["id"]
            original_revision = int(draft["revision"])
            original_markers = copy.deepcopy(draft["markers"])
            changed = copy.deepcopy(original_markers)
            changed["L"]["elbow"][1] = round(float(changed["L"]["elbow"][1]) + 0.003, 6)

            missing = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft_id}", headers=AUTH,
                json={"markers": changed, "views_reviewed": ["front"], "user_confirmed": False},
            )
            self.assertEqual(missing.status_code, 409, missing.text)
            self.assertEqual(missing.json()["detail"]["code"], "rig_calibration_revision_required")
            unchanged = db.get_rig_calibration_draft(self.settings, draft_id)
            self.assertEqual(int(unchanged["revision"]), original_revision)
            self.assertEqual(unchanged["markers"], original_markers)
            self.assertEqual(unchanged["views_reviewed"], [])

            stale_revision = original_revision - 1
            stale = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft_id}", headers=AUTH,
                json={"markers": changed, "views_reviewed": ["front"], "user_confirmed": False, "revision": stale_revision},
            )
            self.assertEqual(stale.status_code, 409, stale.text)
            self.assertEqual(stale.json()["detail"]["code"], "rig_calibration_revision_conflict")
            unchanged = db.get_rig_calibration_draft(self.settings, draft_id)
            self.assertEqual(int(unchanged["revision"]), original_revision)
            self.assertEqual(unchanged["markers"], original_markers)
            self.assertEqual(unchanged["views_reviewed"], [])

            snapshot = db.get_rig_calibration_draft(self.settings, draft_id)
            barrier = threading.Barrier(2)

            def attempt(offset: float):
                marker_map = copy.deepcopy(original_markers)
                marker_map["L"]["elbow"][1] = round(float(marker_map["L"]["elbow"][1]) + offset, 6)
                barrier.wait(timeout=10)
                try:
                    updated = rig_calibration.update_draft(
                        self.settings, draft=copy.deepcopy(snapshot), markers=marker_map,
                        views_reviewed=["front"], user_confirmed=False, revision=original_revision,
                    )
                    return ("ok", updated)
                except Exception as exc:  # noqa: BLE001
                    return ("error", str(exc))

            with ThreadPoolExecutor(max_workers=2) as pool:
                outcomes = list(pool.map(attempt, (0.004, 0.006)))
            self.assertEqual([item[0] for item in outcomes].count("ok"), 1, outcomes)
            self.assertEqual([item[0] for item in outcomes].count("error"), 1, outcomes)
            winner = next(item[1] for item in outcomes if item[0] == "ok")
            loser = next(item[1] for item in outcomes if item[0] == "error")
            self.assertIn("已被更新", loser)
            self.assertEqual(int(winner["revision"]), original_revision + 1)
            final = db.get_rig_calibration_draft(self.settings, draft_id)
            self.assertEqual(int(final["revision"]), original_revision + 1)
            self.assertEqual(final["markers"], winner["markers"])
            base_elbow_y = float(original_markers["L"]["elbow"][1])
            self.assertIn(final["markers"]["L"]["elbow"][1], {
                round(base_elbow_y + 0.004, 6),
                round(base_elbow_y + 0.006, 6),
            })
            # Direct core call with missing revision must also fail.
            with self.assertRaises(ValueError):
                rig_calibration.update_draft(self.settings, draft=final, markers=changed, revision=None)

    def test_raw_calibration_fields_without_validated_draft_are_rejected_before_job(self) -> None:
        original_fixture = FIXTURES / "mannequin_static.glb"
        original_sha = _sha256(original_fixture)
        with self.client() as client:
            asset_id = self.clone_asset("绑前校准原始字段绕过负例", original_fixture)
            before = self._state(client, asset_id)
            injected_markers = _valid_markers()
            injected_markers["L"]["shoulder"][0] = -0.9
            injected_markers["R"]["shoulder"][0] = 0.9
            for payload in (
                {"calibration_markers": injected_markers},
                {"pre_bind_confirmed": True},
                {"views_reviewed": ["front", "side"]},
                {"calibration_revision": 999},
                {
                    "calibration_markers": injected_markers,
                    "pre_bind_confirmed": True,
                    "views_reviewed": ["front", "side"],
                    "calibration_revision": 999,
                },
            ):
                rejected = client.post(
                    "/api/jobs", headers=AUTH,
                    json={"type": "rig", "asset_id": asset_id, "params": {
                        "source_version": "v0001", "template_id": "standard_humanoid_18", **payload,
                    }},
                )
                self.assertEqual(rejected.status_code, 409, (payload.keys(), rejected.text))
                self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "prebind_calibration_draft_required")
                self.assertEqual(self._state(client, asset_id), before)
            self.assertEqual(_sha256(original_fixture), original_sha)

    def test_ambiguous_geometry_calibration_is_blocked_before_blender_job_or_pointer(self) -> None:
        original_fixture = FIXTURES / "mannequin_static.glb"
        original_sha = _sha256(original_fixture)
        with tempfile.TemporaryDirectory(prefix="was_r11_b4_ambiguous_") as temp:
            blob = _generate_variant("incomplete_blob", Path(temp))
            blob_sha = _sha256(blob)
            with self.client() as client:
                asset_id = self.clone_asset("绑前校准低把握歧义负例", blob)
                before = self._state(client, asset_id)
                created = client.post(f"/api/assets/{asset_id}/rig-calibration", headers=AUTH, json={})
                self.assertEqual(created.status_code, 200, created.text)
                draft = created.json()
                assessment = draft["assessment"]
                self.assertTrue(assessment["blocked"], assessment)
                self.assertFalse(assessment["can_bind"])
                self.assertEqual(assessment["status"], "blocked")
                self.assertIn("missing_markers", {item["code"] for item in assessment["blockers"]})
                self.assertIn("ambiguous_geometry", {item["code"] for item in assessment["reviews"]})
                self.assertFalse(assessment["provisional_reference"]["is_gate"])
                rejected = client.post(
                    "/api/jobs", headers=AUTH,
                    json={"type": "rig", "asset_id": asset_id, "params": {
                        "source_version": "v0001", "template_id": "standard_humanoid_18", "calibration_draft_id": draft["id"],
                    }},
                )
                self.assertEqual(rejected.status_code, 409, rejected.text)
                self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "missing_markers")
                self.assertEqual(self._state(client, asset_id), before)
                self.assertEqual(_sha256(blob), blob_sha)
                self.assertEqual(_sha256(original_fixture), original_sha)

    # ---- Batch 4.2: persisted legacy (4.0 / rule v1) draft upgrades -----

    def _store_legacy_draft(
        self,
        asset_id: str,
        *,
        user_confirmed: int,
        assessment: dict,
        views_reviewed: list[str] | None = None,
    ) -> str:
        """Insert a draft row whose shape matches the frozen 4.0 SQLite data."""
        source = Path(str(db.source_version(self.settings, asset_id)["glb_path"]))
        markers = _valid_markers()
        draft = db.create_rig_calibration_draft(
            self.settings,
            asset_id=asset_id,
            asset_version="v0001",
            source_sha256=_sha256(source),
            source_bytes=source.stat().st_size,
            template_id="standard_humanoid_18",
            options=copy.deepcopy(LEGACY_DRAFT_OPTIONS),
            auto_markers=copy.deepcopy(markers),
            markers=copy.deepcopy(markers),
            probe=_legacy_probe(),
            assessment=assessment,
            report_path=None,
            report_sha256=None,
        )
        updated = db.update_rig_calibration_draft(
            self.settings,
            str(draft["id"]),
            user_confirmed=bool(user_confirmed),
            views_reviewed=list(views_reviewed or []),
        )
        return str(updated["id"])

    def test_legacy_4_0_unconfirmed_draft_blocks_before_job_or_blender(self) -> None:
        original_fixture = FIXTURES / "mannequin_static.glb"
        original_sha = _sha256(original_fixture)
        with self.client() as client:
            asset_id = self.clone_asset("4.0旧草稿未确认升级门禁", original_fixture)
            source = Path(str(db.source_version(self.settings, asset_id)["glb_path"]))
            source_sha = _sha256(source)
            before = self._state(client, asset_id)
            for label, views in (("empty_views", []), ("views_reviewed_but_unconfirmed", ["front", "side"])):
                draft_id = self._store_legacy_draft(
                    asset_id,
                    user_confirmed=0,
                    assessment=_legacy_4_0_unconfirmed_assessment(views),
                    views_reviewed=views,
                )
                stored = db.get_rig_calibration_draft(self.settings, draft_id)
                self.assertEqual(int(stored["user_confirmed"]), 0)
                self.assertEqual(stored["views_reviewed"], views)
                self.assertEqual(stored["assessment"]["rule_version"], LEGACY_PREBIND_RULE_VERSION)
                self.assertEqual(stored["assessment"]["status"], "ready")
                self.assertTrue(stored["assessment"]["can_bind"], label)
                self.assertFalse(stored["assessment"]["user_confirmed"], label)

                public = rig_calibration.draft_public(stored)
                self.assertEqual(public["stored_assessment_rule_version"], LEGACY_PREBIND_RULE_VERSION)
                self.assertEqual(public["provenance_conflict"], [], label)
                self.assertEqual(public["assessment"]["rule_version"], rig_calibration.PREBIND_RULE_VERSION)
                self.assertEqual(public["assessment"]["status"], "ready", label)
                self.assertFalse(public["assessment"]["can_bind"], label)
                self.assertFalse(public["assessment"]["user_confirmed"], label)
                self.assertTrue(public["assessment"]["manual_confirmation_required"], label)
                self.assertFalse(public["assessment"]["auto_accepted"], label)
                self.assertEqual(public["assessment"]["recovery"]["action"], "confirm_prebind_calibration")

                validate = rig_calibration.validate_draft_for_binding(
                    self.settings,
                    draft_id=draft_id,
                    asset_id=asset_id,
                    asset_version="v0001",
                    source_sha256=source_sha,
                    source_bytes=source.stat().st_size,
                    template_id="standard_humanoid_18",
                )
                self.assertFalse(validate["ok"], (label, validate))
                self.assertEqual(validate["code"], "prebind_confirmation_required")
                self.assertFalse(validate["assessment"]["can_bind"])
                self.assertEqual(validate["recovery"]["route"], "/model/rigging")
                self.assertEqual(validate["recovery"]["action"], "confirm_prebind_calibration")

                with self.assertRaises(RuntimeError) as resolved:
                    rig_calibration.resolve_draft_for_pipeline(
                        self.settings,
                        draft_id=draft_id,
                        asset_id=asset_id,
                        asset_version="v0001",
                        source_sha256=source_sha,
                        source_bytes=source.stat().st_size,
                        template_id="standard_humanoid_18",
                    )
                self.assertIn("prebind_confirmation_required", str(resolved.exception))

                gate = rig_calibration.binding_draft_gate(
                    self.settings,
                    source_has_skin=False,
                    asset_id=asset_id,
                    asset_version="v0001",
                    source_glb=source,
                    template_id="standard_humanoid_18",
                    draft_id=draft_id,
                )
                self.assertFalse(gate["ok"], label)
                self.assertEqual(gate["code"], "prebind_confirmation_required")

                params = {
                    "source_version": "v0001",
                    "template_id": "standard_humanoid_18",
                    "calibration_draft_id": draft_id,
                }
                pre = batch.operation_precondition(
                    self.settings, asset_id, "rig", params, version_name="v0001", check_tools=False,
                )
                self.assertFalse(pre["ok"], (label, pre))
                self.assertEqual(pre["code"], "prebind_confirmation_required")
                self.assertEqual((pre.get("recovery") or {}).get("route"), "/model/rigging")
                self.assertEqual((pre.get("recovery") or {}).get("action"), "confirm_prebind_calibration")

                jobs_before = len(db.list_jobs(self.settings))
                with patch.object(
                    pipeline.subprocess, "run",
                    side_effect=AssertionError("未确认旧草稿必须在 Blender/外部进程前拒绝"),
                ) as subprocess_spy:
                    rejected = client.post(
                        "/api/jobs", headers=AUTH,
                        json={"type": "rig", "asset_id": asset_id, "params": params},
                    )
                    self.assertEqual(rejected.status_code, 409, (label, rejected.text))
                    self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "prebind_confirmation_required")
                    self.assertEqual(rejected.headers.get("X-WAS-Recovery-Route"), "/model/rigging")
                    self.assertEqual(rejected.headers.get("X-WAS-Recovery-Action"), "confirm_prebind_calibration")
                    self.assertEqual(subprocess_spy.call_count, 0)
                self.assertEqual(len(db.list_jobs(self.settings)), jobs_before)
                self.assertEqual(self._state(client, asset_id), before)
                # Reading/validating must not launder or rewrite the stored v1 row.
                stored_after = db.get_rig_calibration_draft(self.settings, draft_id)
                self.assertEqual(int(stored_after["user_confirmed"]), 0)
                self.assertEqual(stored_after["assessment"]["rule_version"], LEGACY_PREBIND_RULE_VERSION)
                self.assertTrue(stored_after["assessment"]["can_bind"])

            # The explicit recovery route works: human confirmation via the
            # public PUT rewrites the assessment with current v2 semantics.
            last_stored = db.get_rig_calibration_draft(self.settings, draft_id)
            recovered = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft_id}", headers=AUTH,
                json={
                    "markers": last_stored["markers"],
                    "views_reviewed": ["front", "side"],
                    "user_confirmed": True,
                    "revision": last_stored["revision"],
                },
            )
            self.assertEqual(recovered.status_code, 200, recovered.text)
            recovered_draft = recovered.json()
            self.assertEqual(recovered_draft["assessment"]["rule_version"], rig_calibration.PREBIND_RULE_VERSION)
            self.assertEqual(recovered_draft["assessment"]["status"], "confirmed")
            self.assertTrue(recovered_draft["assessment"]["can_bind"])
            self.assertTrue(recovered_draft["assessment"]["user_confirmed"])
            self.assertFalse(recovered_draft["assessment"]["auto_accepted"])
            self.assertEqual(recovered_draft["provenance_conflict"], [])
            revalidate = rig_calibration.validate_draft_for_binding(
                self.settings,
                draft_id=draft_id,
                asset_id=asset_id,
                asset_version="v0001",
                source_sha256=source_sha,
                source_bytes=source.stat().st_size,
                template_id="standard_humanoid_18",
            )
            self.assertTrue(revalidate["ok"], revalidate)
            self.assertEqual(revalidate["code"], "prebind_ready")
            self.assertEqual(self._state(client, asset_id), before)
            self.assertEqual(_sha256(original_fixture), original_sha)
            self.assertEqual(_sha256(source), source_sha)

    def test_legacy_draft_conflicting_confirmation_provenance_fails_closed(self) -> None:
        original_fixture = FIXTURES / "mannequin_static.glb"
        original_sha = _sha256(original_fixture)
        with self.client() as client:
            asset_id = self.clone_asset("4.0旧草稿确认字段矛盾负例", original_fixture)
            source = Path(str(db.source_version(self.settings, asset_id)["glb_path"]))
            source_sha = _sha256(source)
            before = self._state(client, asset_id)

            missing_user_confirmed = _legacy_v1_assessment(
                user_confirmed=True, status="confirmed", can_bind=True, blocked=False,
            )
            missing_user_confirmed.pop("user_confirmed")
            variants = [
                (
                    "top_confirmed_assessment_unconfirmed",
                    1,
                    _legacy_v1_assessment(
                        user_confirmed=False, status="ready", can_bind=False, blocked=False,
                    ),
                ),
                (
                    "top_unconfirmed_assessment_confirmed",
                    0,
                    _legacy_v1_assessment(
                        user_confirmed=True, status="confirmed", can_bind=True, blocked=False,
                    ),
                ),
                (
                    "confirmed_but_can_bind_false",
                    1,
                    _legacy_v1_assessment(
                        user_confirmed=True, status="confirmed", can_bind=False, blocked=False,
                    ),
                ),
                (
                    "confirmed_but_blocked_true",
                    1,
                    _legacy_v1_assessment(
                        user_confirmed=True, status="confirmed", can_bind=True, blocked=True,
                    ),
                ),
                ("missing_assessment_user_confirmed", 1, missing_user_confirmed),
                (
                    "unknown_rule_version",
                    1,
                    _legacy_v1_assessment(
                        user_confirmed=True, status="confirmed", can_bind=True, blocked=False,
                        rule_version="rig-prebind-gate-v0",
                    ),
                ),
            ]
            for label, stored_confirmed, assessment in variants:
                draft_id = self._store_legacy_draft(
                    asset_id, user_confirmed=stored_confirmed, assessment=assessment,
                )
                public = rig_calibration.draft_public(
                    db.get_rig_calibration_draft(self.settings, draft_id)
                )
                self.assertTrue(public["provenance_conflict"], label)
                self.assertTrue(public["assessment"]["blocked"], label)
                self.assertFalse(public["assessment"]["can_bind"], label)
                self.assertEqual(
                    public["assessment"]["blockers"][0]["code"], "prebind_provenance_conflict", label,
                )

                validate = rig_calibration.validate_draft_for_binding(
                    self.settings,
                    draft_id=draft_id,
                    asset_id=asset_id,
                    asset_version="v0001",
                    source_sha256=source_sha,
                    source_bytes=source.stat().st_size,
                    template_id="standard_humanoid_18",
                )
                self.assertFalse(validate["ok"], (label, validate))
                self.assertEqual(validate["code"], "prebind_provenance_conflict", label)
                self.assertEqual(validate["recovery"]["route"], "/model/rigging")
                self.assertEqual(validate["recovery"]["action"], "confirm_prebind_calibration")

                params = {
                    "source_version": "v0001",
                    "template_id": "standard_humanoid_18",
                    "calibration_draft_id": draft_id,
                }
                pre = batch.operation_precondition(
                    self.settings, asset_id, "rig", params, version_name="v0001", check_tools=False,
                )
                self.assertFalse(pre["ok"], (label, pre))
                self.assertEqual(pre["code"], "prebind_provenance_conflict", label)

                jobs_before = len(db.list_jobs(self.settings))
                with patch.object(
                    pipeline.subprocess, "run",
                    side_effect=AssertionError("矛盾旧草稿必须在 Blender/外部进程前拒绝"),
                ) as subprocess_spy:
                    rejected = client.post(
                        "/api/jobs", headers=AUTH,
                        json={"type": "rig", "asset_id": asset_id, "params": params},
                    )
                    self.assertEqual(rejected.status_code, 409, (label, rejected.text))
                    self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "prebind_provenance_conflict")
                    self.assertEqual(rejected.headers.get("X-WAS-Recovery-Route"), "/model/rigging")
                    self.assertEqual(rejected.headers.get("X-WAS-Recovery-Action"), "confirm_prebind_calibration")
                    self.assertEqual(subprocess_spy.call_count, 0)
                self.assertEqual(len(db.list_jobs(self.settings)), jobs_before)
                self.assertEqual(self._state(client, asset_id), before)
            self.assertEqual(_sha256(original_fixture), original_sha)

    def test_legacy_4_0_confirmed_draft_recomputed_v2_and_real_bind(self) -> None:
        original_fixture = FIXTURES / "mannequin_static.glb"
        original_sha = _sha256(original_fixture)
        with self.client() as client:
            asset_id = self.clone_asset("4.0旧已确认草稿升级正例", original_fixture)
            source = Path(str(db.source_version(self.settings, asset_id)["glb_path"]))
            source_sha = _sha256(source)
            created = client.post(f"/api/assets/{asset_id}/rig-calibration", headers=AUTH, json={})
            self.assertEqual(created.status_code, 200, created.text)
            draft = created.json()
            confirmed = client.put(
                f"/api/assets/{asset_id}/rig-calibration/{draft['id']}", headers=AUTH,
                json={
                    "markers": draft["auto_markers"],
                    "views_reviewed": ["front", "side"],
                    "user_confirmed": True,
                    "revision": draft["revision"],
                },
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            confirmed_assessment = confirmed.json()["assessment"]
            self.assertEqual(confirmed_assessment["status"], "confirmed")
            legacy = _legacy_v1_assessment(
                user_confirmed=True, status="confirmed", can_bind=True, blocked=False,
                views_reviewed=["front", "side"],
            )
            legacy["requires_confirmation"] = bool(confirmed_assessment["requires_confirmation"])
            legacy["markers_complete"] = bool(confirmed_assessment["markers_complete"])
            legacy["manual_markers_changed"] = bool(confirmed_assessment["manual_markers_changed"])
            legacy["confidence"] = confirmed_assessment.get("confidence")
            db.update_rig_calibration_draft(self.settings, draft["id"], assessment=legacy)
            stored = db.get_rig_calibration_draft(self.settings, draft["id"])
            self.assertEqual(int(stored["user_confirmed"]), 1)
            self.assertEqual(stored["views_reviewed"], ["front", "side"])
            self.assertEqual(stored["assessment"]["rule_version"], LEGACY_PREBIND_RULE_VERSION)

            validate = rig_calibration.validate_draft_for_binding(
                self.settings,
                draft_id=draft["id"],
                asset_id=asset_id,
                asset_version="v0001",
                source_sha256=source_sha,
                source_bytes=source.stat().st_size,
                template_id="standard_humanoid_18",
            )
            self.assertTrue(validate["ok"], validate)
            self.assertEqual(validate["code"], "prebind_ready")
            self.assertEqual(validate["assessment"]["rule_version"], rig_calibration.PREBIND_RULE_VERSION)
            self.assertEqual(validate["assessment"]["status"], "confirmed")
            self.assertTrue(validate["assessment"]["user_confirmed"])
            self.assertTrue(validate["assessment"]["can_bind"])
            self.assertFalse(validate["assessment"]["auto_accepted"])
            # Validation is read-only: the persisted legacy evidence is not rewritten.
            still_v1 = db.get_rig_calibration_draft(self.settings, draft["id"])
            self.assertEqual(still_v1["assessment"]["rule_version"], LEGACY_PREBIND_RULE_VERSION)
            self.assertEqual(int(still_v1["user_confirmed"]), 1)

            params = {
                "source_version": "v0001",
                "template_id": "standard_humanoid_18",
                "calibration_draft_id": draft["id"],
            }
            captured: list[tuple] = []
            original_make_cache_key = pipeline.make_cache_key

            def spy_make_cache_key(operation, parent_sha, payload, **kwargs):
                captured.append((operation, parent_sha, dict(payload), dict(kwargs)))
                return original_make_cache_key(operation, parent_sha, payload, **kwargs)

            with patch.object(pipeline, "make_cache_key", side_effect=spy_make_cache_key):
                queued = client.post(
                    "/api/jobs", headers=AUTH,
                    json={"type": "rig", "asset_id": asset_id, "params": params},
                )
                self.assertEqual(queued.status_code, 200, queued.text)
                done = self.wait_job(client, queued.json()["id"], timeout=300)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            result = done["result"]
            self.assertEqual(result["version"], "v0002")
            self.assertFalse(result["cache_hit"])
            self.assertTrue(result["user_confirmed"])
            self.assertFalse(result["auto_accepted"])
            pre_bind = result["pre_bind_calibration"]
            self.assertEqual(pre_bind["rule_version"], rig_calibration.PREBIND_RULE_VERSION)
            self.assertEqual(pre_bind["status"], "confirmed")
            self.assertTrue(pre_bind["user_confirmed"])
            self.assertFalse(pre_bind["auto_accepted"])
            self.assertEqual(pre_bind["views_reviewed"], ["front", "side"])
            self.assertFalse(pre_bind["provisional_reference"]["is_gate"])
            manifest = json.loads(Path(result["manifest_path"]).read_text(encoding="utf-8"))
            self.assertEqual(manifest["rig"]["pre_bind_calibration"]["rule_version"], "rig-prebind-gate-v2")
            self.assertTrue(manifest["rig"]["user_confirmed"])
            self.assertFalse(manifest["rig"]["auto_accepted"])
            self.assertEqual(manifest["rig"]["pre_bind_calibration"]["views_reviewed"], ["front", "side"])

            # Legacy evidence stays as stored; only the current evaluation is v2.
            stored_after = db.get_rig_calibration_draft(self.settings, draft["id"])
            self.assertEqual(stored_after["assessment"]["rule_version"], LEGACY_PREBIND_RULE_VERSION)
            self.assertEqual(int(stored_after["user_confirmed"]), 1)

            rig_calls = [item for item in captured if item[0] == "rig"]
            self.assertTrue(rig_calls, captured)
            cache_payload = rig_calls[0][2]
            self.assertEqual(cache_payload.get("rig_prebind_rule_version"), "rig-prebind-gate-v2")
            self.assertEqual(
                cache_payload.get("rig_anatomical_fit_rule_version"),
                pipeline.RIG_ANATOMICAL_FIT_RULE_VERSION,
            )
            v2_row = db.get_version(self.settings, asset_id, "v0002")
            self.assertIsNotNone(v2_row)
            legacy_key = original_make_cache_key(
                "rig", rig_calls[0][1],
                {**cache_payload, "rig_prebind_rule_version": LEGACY_PREBIND_RULE_VERSION},
                **rig_calls[0][3],
            )
            self.assertNotEqual(legacy_key, v2_row.get("cache_key"))
            self.assertEqual(
                v2_row.get("cache_key"),
                original_make_cache_key("rig", rig_calls[0][1], cache_payload, **rig_calls[0][3]),
            )

            # A v2 rerun of the same confirmed legacy draft may reuse the v2 cache.
            second = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": params},
            )
            self.assertEqual(second.status_code, 200, second.text)
            cached = self.wait_job(client, second.json()["id"], timeout=120)
            self.assertEqual(cached["state"], "passed", cached.get("error_message"))
            self.assertTrue(cached["result"]["cache_hit"])
            self.assertEqual(cached["result"]["version"], "v0002")
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0002")
            self.assertEqual({item["version"] for item in detail["versions"]}, {"v0001", "v0002"})
            self.assertEqual(_sha256(original_fixture), original_sha)
            self.assertEqual(_sha256(source), source_sha)

    def test_legacy_unconfirmed_draft_retry_blocked_before_new_job_or_blender(self) -> None:
        original_fixture = FIXTURES / "mannequin_static.glb"
        original_sha = _sha256(original_fixture)
        with self.client() as client:
            asset_id = self.clone_asset("4.0旧草稿重试门禁", original_fixture)
            draft_id = self._store_legacy_draft(
                asset_id,
                user_confirmed=0,
                assessment=_legacy_4_0_unconfirmed_assessment([]),
                views_reviewed=[],
            )
            params = {
                "source_version": "v0001",
                "asset_version": "v0001",
                "template_id": "standard_humanoid_18",
                "calibration_draft_id": draft_id,
            }
            job = db.create_job(self.settings, asset_id=asset_id, type="rig", params=params)
            db.update_job(
                self.settings, job["id"], state="failed",
                error_code="prebind_confirmation_required",
                error_message="prebind_confirmation_required: 旧版未确认草稿任务失败",
                finished_at=db.utc_now(),
            )
            failed = db.get_job(self.settings, job["id"])
            self.assertEqual(failed["state"], "failed")
            self.assertEqual(int(failed.get("attempt") or 1), 1)
            before = self._state(client, asset_id)
            jobs_before = [item["id"] for item in db.list_jobs(self.settings)]

            gate = batch.retry_precondition(self.settings, failed)
            self.assertFalse(gate["ok"], gate)
            self.assertEqual(gate["code"], "prebind_confirmation_required")
            self.assertEqual((gate.get("recovery") or {}).get("route"), "/model/rigging")
            self.assertEqual((gate.get("recovery") or {}).get("action"), "confirm_prebind_calibration")

            with patch.object(
                pipeline.subprocess, "run",
                side_effect=AssertionError("未确认旧草稿重试必须在 Blender/外部进程前拒绝"),
            ) as subprocess_spy:
                retried = client.post(f"/api/jobs/{job['id']}/retry", headers=AUTH)
                self.assertEqual(retried.status_code, 409, retried.text)
                self.assertEqual(retried.headers.get("X-WAS-Precondition-Code"), "prebind_confirmation_required")
                self.assertEqual(retried.headers.get("X-WAS-Recovery-Route"), "/model/rigging")
                self.assertEqual(retried.headers.get("X-WAS-Recovery-Action"), "confirm_prebind_calibration")
                self.assertEqual(subprocess_spy.call_count, 0)
            after_job = db.get_job(self.settings, job["id"])
            self.assertEqual(after_job["state"], "failed")
            self.assertEqual(int(after_job.get("attempt") or 1), 1)
            self.assertEqual(after_job.get("error_code"), "prebind_confirmation_required")
            self.assertEqual(after_job.get("error_message"), failed.get("error_message"))
            self.assertEqual([item["id"] for item in db.list_jobs(self.settings)], jobs_before)
            self.assertEqual(self._state(client, asset_id), before)
            self.assertEqual(_sha256(original_fixture), original_sha)


if __name__ == "__main__":
    unittest.main()
