from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.subprocess_env import clean_subprocess_env
from warfire_asset_studio.templates import template_by_id
try:
    from round11_batch4_helpers import create_confirmed_draft, rig_params
except ImportError:  # package-style execution
    from .round11_batch4_helpers import create_confirmed_draft, rig_params


REPO = Path(__file__).resolve().parents[4]
SCRIPT = (
    REPO
    / "apps"
    / "warfire_asset_studio"
    / "backend"
    / "warfire_asset_studio"
    / "blender_scripts"
    / "bind_template.py"
)
TEXTURED_MESH = Path(
    os.environ.get("WAS_R5_TEXTURED_MESH") or "/Users/wangchangdian/Downloads/埃及模型/战士/textured_mesh.glb"
)
TEXTURED_SHA256 = "31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8"
MANNEQUIN_STATIC = REPO / "WarfireAssetStudio" / "examples" / "mannequin_static.glb"
TEXTURED_WHITE_MESH = Path(
    os.environ.get("WAS_R9_WHITE_MESH") or "/Users/wangchangdian/Downloads/埃及模型/战士/white_mesh.glb"
)
VARIANT_GENERATOR = Path(__file__).resolve().parent / "r9_humanoid_fixture.py"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round9-anatomical-fit-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _bind(source: Path, root: Path) -> tuple[subprocess.CompletedProcess[str], dict]:
    root.mkdir(parents=True, exist_ok=True)
    copied = root / "input.glb"
    shutil.copy2(source, copied)
    config = {
        "input_glb": str(copied),
        "output_glb": str(root / "rigged.glb"),
        "source_blend": str(root / "editable.blend"),
        "report_json": str(root / "bind_report.json"),
        "template": template_by_id("standard_humanoid_18"),
        "auto_ground": True,
        "target_height": None,
        "source_sha256": _sha256(copied),
        # Direct adapter tests exercise anatomical fit; the public API/batch
        # confirmation gate is covered separately in test_round11_batch4.
        "pre_bind_confirmed": True,
        "views_reviewed": ["front", "side"],
    }
    config_path = root / "bind_config.json"
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    proc = subprocess.run(
        [
            BLENDER,
            "--background",
            "--factory-startup",
            "--python",
            str(SCRIPT),
            "--",
            "--config",
            str(config_path),
        ],
        cwd=str(root),
        text=True,
        capture_output=True,
        timeout=240,
        env=clean_subprocess_env(temp_dir=root / "tmp"),
    )
    report_path = root / "bind_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    return proc, report


def _generate_variant(variant: str, root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    output = root / f"{variant}.glb"
    env = os.environ.copy()
    env["WAS_R9_VARIANT"] = variant
    env["WAS_R9_OUTPUT"] = str(output)
    proc = subprocess.run(
        [BLENDER, "--background", "--factory-startup", "--python", str(VARIANT_GENERATOR)],
        cwd=str(root),
        text=True,
        capture_output=True,
        timeout=180,
        env=env,
    )
    if proc.returncode != 0 or not output.is_file():
        raise AssertionError(f"无法生成人形回归样本 {variant}: {(proc.stderr or proc.stdout)[-1200:]}")
    return output


@unittest.skipUnless(Path(BLENDER).is_file(), "缺少 Blender 5.3.1")
class Round9AnatomicalFitTests(unittest.TestCase):
    def _assert_fit_contract(self, report: dict, height: float) -> None:
        fit = report.get("anatomical_fit")
        self.assertIsInstance(fit, dict, report.get("error"))
        self.assertEqual(fit.get("rule_version"), "rig-anatomical-fit-v1")
        self.assertEqual(fit.get("status"), "passed", fit.get("errors"))
        self.assertGreaterEqual(float(fit.get("confidence", 0.0)), 0.62)
        self.assertLessEqual(float(fit.get("max_terminal_outside_m", 99.0)), height * 0.01)
        self.assertGreaterEqual(float(fit.get("min_segment_inside_ratio", 0.0)), 0.85)
        self.assertLessEqual(float(fit.get("max_joint_centerline_deviation_m", 99.0)), height * 0.05)
        self.assertLessEqual(float(fit.get("max_symmetry_length_error", 1.0)), 0.25)
        bones = (report.get("armature") or {}).get("coordinates") or {}
        for side in ("L", "R"):
            upper = bones[f"upper_arm.{side}"]
            fore = bones[f"forearm.{side}"]
            hand = bones[f"hand.{side}"]
            self.assertAlmostEqual(upper["tail"], fore["head"], places=4)
            self.assertAlmostEqual(fore["tail"], hand["head"], places=4)
            upper_len = sum((upper["tail"][i] - upper["head"][i]) ** 2 for i in range(3)) ** 0.5
            fore_len = sum((fore["tail"][i] - fore["head"][i]) ** 2 for i in range(3)) ** 0.5
            hand_len = sum((hand["tail"][i] - hand["head"][i]) ** 2 for i in range(3)) ** 0.5
            self.assertGreater(upper_len, height * 0.10)
            self.assertGreater(fore_len, height * 0.07)
            self.assertGreater(hand_len, height * 0.025)
            self.assertLess(hand_len, height * 0.16)

    def test_textured_mesh_reports_anatomical_fit_instead_of_bbox_template(self) -> None:
        self.assertTrue(TEXTURED_MESH.is_file(), f"缺少原始用户资产，请设置 WAS_R5_TEXTURED_MESH: {TEXTURED_MESH}")
        self.assertEqual(_sha256(TEXTURED_MESH), TEXTURED_SHA256)
        with tempfile.TemporaryDirectory(prefix="was_r9_anatomical_textured_") as temp:
            proc, report = _bind(TEXTURED_MESH, Path(temp))
            self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout or report.get("error"))[-1600:])
            self.assertTrue(report.get("ok"), report.get("error"))
            height = float((report.get("bounds_before") or {}).get("height") or 0.0)
            self._assert_fit_contract(report, height)
            self.assertEqual(_sha256(TEXTURED_MESH), TEXTURED_SHA256)

    @unittest.skipUnless(MANNEQUIN_STATIC.is_file(), "缺少 mannequin_static.glb")
    def test_mannequin_t_pose_remains_supported_by_anatomical_fit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="was_r9_anatomical_mannequin_") as temp:
            proc, report = _bind(MANNEQUIN_STATIC, Path(temp))
            self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout or report.get("error"))[-1600:])
            self.assertTrue(report.get("ok"), report.get("error"))
            height = float((report.get("bounds_before") or {}).get("height") or 0.0)
            self._assert_fit_contract(report, height)

    def test_white_mesh_keeps_full_binding_and_deformation(self) -> None:
        self.assertTrue(TEXTURED_WHITE_MESH.is_file(), f"缺少原始用户资产，请设置 WAS_R9_WHITE_MESH: {TEXTURED_WHITE_MESH}")
        before = _sha256(TEXTURED_WHITE_MESH)
        with tempfile.TemporaryDirectory(prefix="was_r9_anatomical_white_") as temp:
            root = Path(temp)
            proc, report = _bind(TEXTURED_WHITE_MESH, root)
            self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout or report.get("error"))[-1600:])
            self.assertTrue(report.get("ok"), report.get("error"))
            height = float((report.get("bounds_before") or {}).get("height") or 0.0)
            self._assert_fit_contract(report, height)
            self.assertGreater(float((report.get("deformation_check") or {}).get("right_side_displacement", 0.0)), 0.03)
            weights = report.get("weights") or []
            self.assertTrue(weights)
            self.assertEqual(sum(int(item.get("unweighted", -1)) for item in weights), 0)
            self.assertLessEqual(max(int(item.get("max_influences", 99)) for item in weights), 4)
            self.assertTrue((root / "editable.blend").is_file())
            self.assertEqual(_sha256(TEXTURED_WHITE_MESH), before)

    def test_three_different_humanoid_proportions_and_poses_fit_anatomy(self) -> None:
        cases = ["tall_slim_tpose", "short_broad_apose", "bent_elbow_wide_stance"]
        observed_heights: list[float] = []
        with tempfile.TemporaryDirectory(prefix="was_r9_anatomical_variants_") as temp:
            root = Path(temp)
            for variant in cases:
                generated = _generate_variant(variant, root / "generated")
                before = _sha256(generated)
                proc, report = _bind(generated, root / variant)
                self.assertEqual(proc.returncode, 0, f"{variant}: {(proc.stderr or proc.stdout or report.get('error'))[-1600:]}")
                self.assertTrue(report.get("ok"), f"{variant}: {report.get('error')}")
                height = float((report.get("bounds_before") or {}).get("height") or 0.0)
                observed_heights.append(round(height, 3))
                self._assert_fit_contract(report, height)
                self.assertEqual(_sha256(generated), before)
                weights = report.get("weights") or []
                self.assertTrue(weights)
                self.assertEqual(sum(int(item.get("unweighted", -1)) for item in weights), 0)
                self.assertLessEqual(max(int(item.get("max_influences", 99)) for item in weights), 4)
                self.assertLessEqual(max(float(item.get("max_weight_error", 1.0)) for item in weights), 1e-5)
                bones = (report.get("armature") or {}).get("coordinates") or {}
                if variant == "bent_elbow_wide_stance":
                    upper = bones["upper_arm.L"]
                    fore = bones["forearm.L"]
                    v1 = [upper["tail"][i] - upper["head"][i] for i in range(3)]
                    v2 = [fore["tail"][i] - fore["head"][i] for i in range(3)]
                    n1 = sum(v * v for v in v1) ** 0.5
                    n2 = sum(v * v for v in v2) ** 0.5
                    cosine = sum(v1[i] * v2[i] for i in range(3)) / (n1 * n2)
                    self.assertLess(cosine, 0.985, "肘弯姿态仍被拟合成一条直线")
                    self.assertEqual((report.get("anatomical_fit", {}).get("arms", {}).get("L", {}).get("evidence", {}) or {}).get("elbow"), "piecewise_centerline_bend")
        self.assertEqual(len(set(observed_heights)), 3, observed_heights)

    def test_low_confidence_blob_is_blocked_for_manual_rig_review(self) -> None:
        with tempfile.TemporaryDirectory(prefix="was_r9_anatomical_lowconf_") as temp:
            root = Path(temp)
            generated = _generate_variant("incomplete_blob", root / "generated")
            before = _sha256(generated)
            proc, report = _bind(generated, root / "case")
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(report.get("ok"))
            self.assertEqual(report.get("error_code"), "needs_manual_rig_review")
            self.assertEqual((report.get("anatomical_fit") or {}).get("status"), "needs_manual_rig_review")
            self.assertIn("needs_manual_rig_review", report.get("error") or "")
            self.assertFalse((root / "case" / "rigged.glb").exists())
            self.assertEqual(_sha256(generated), before)


class Round9AnatomicalFitPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.assertTrue(Path(BLENDER).is_file(), "缺少 Blender 5.3.1")
        self.assertTrue(Path(GODOT).is_file(), "缺少 Godot 4.8")
        self.assertTrue(TEXTURED_MESH.is_file(), f"缺少 textured_mesh.glb，请设置 WAS_R5_TEXTURED_MESH: {TEXTURED_MESH}")
        self.temp = tempfile.TemporaryDirectory(prefix="was_r9_anatomical_pipeline_")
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

    def _client(self) -> TestClient:
        return TestClient(create_app(self.settings))

    def _wait(self, client: TestClient, job_id: str, timeout: float = 240.0) -> dict:
        deadline = time.monotonic() + timeout
        last: dict = {}
        while time.monotonic() < deadline:
            response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            last = response.json()
            if last.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
                return last
            time.sleep(0.2)
        self.fail(f"R9 rig job timeout: {job_id} last={last}")

    def _import(self, client: TestClient, path: Path, *, name: str) -> str:
        response = client.post(
            "/api/assets/import",
            params={"filename": path.name, "name": name, "kind": "humanoid"},
            headers=AUTH,
            content=path.read_bytes(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["asset"]["id"]

    def test_textured_rig_job_publishes_anatomical_evidence_and_reuses_new_cache(self) -> None:
        original = _sha256(TEXTURED_MESH)
        copy = self.root / "textured_mesh_copy.glb"
        shutil.copy2(TEXTURED_MESH, copy)
        with self._client() as client:
            asset_id = self._import(client, copy, name="R9 解剖拟合真实用户输入")
            draft = create_confirmed_draft(client, asset_id, headers=AUTH, auto_ground=True)
            rig_job_params = rig_params(draft, auto_ground=True)
            created = client.post(
                "/api/jobs",
                headers=AUTH,
                json={
                    "type": "rig",
                    "asset_id": asset_id,
                    "params": rig_job_params,
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            job = self._wait(client, created.json()["id"])
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            self.assertEqual(job["result"]["version"], "v0002")
            self.assertFalse(job["result"]["cache_hit"])
            fit = job["result"].get("anatomical_fit") or {}
            self.assertEqual(fit.get("rule_version"), "rig-anatomical-fit-v1")
            self.assertEqual(fit.get("status"), "passed")
            self.assertGreaterEqual(float(fit.get("confidence", 0.0)), 0.62)
            self.assertLessEqual(float(fit.get("max_terminal_outside_m", 9.0)), 0.01 * 1.9881)
            self.assertGreaterEqual(float(fit.get("min_segment_inside_ratio", 0.0)), 0.85)

            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0002")
            published = next(item for item in detail["versions"] if item["version"] == "v0002")
            self.assertEqual(published["state"], "published")
            manifest_fit = published["manifest"]["rig"].get("anatomical_fit") or {}
            self.assertEqual(manifest_fit.get("rule_version"), "rig-anatomical-fit-v1")
            self.assertEqual(manifest_fit.get("status"), "passed")
            self.assertIn("upper_arm.L", manifest_fit.get("bone_lengths_m") or {})
            self.assertIn("hand.L", manifest_fit.get("segment_inside_ratio") or {})

            second = client.post(
                "/api/jobs",
                headers=AUTH,
                json={
                    "type": "rig",
                    "asset_id": asset_id,
                    "params": rig_job_params,
                },
            )
            second_job = self._wait(client, second.json()["id"])
            self.assertEqual(second_job["state"], "passed", second_job.get("error_message"))
            self.assertTrue(second_job["result"].get("cache_hit"))
            self.assertEqual(second_job["result"].get("version"), "v0002")
            after = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(len(after["versions"]), 2)
        self.assertEqual(_sha256(TEXTURED_MESH), original)

    def test_low_confidence_mesh_fails_without_version_or_pointer(self) -> None:
        source = _generate_variant("incomplete_blob", self.root / "generated")
        before = _sha256(source)
        with self._client() as client:
            asset_id = self._import(client, source, name="R9 低置信度非人形")
            # R11-B4.1: no unconfirmed/no-draft public rig job may be queued.
            queued_without_draft = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {"template_id": "standard_humanoid_18"}},
            )
            self.assertEqual(queued_without_draft.status_code, 409, queued_without_draft.text)
            self.assertEqual(queued_without_draft.headers.get("X-WAS-Precondition-Code"), "prebind_calibration_draft_required")
            preview = client.post(f"/api/assets/{asset_id}/rig-calibration", headers=AUTH, json={})
            self.assertEqual(preview.status_code, 200, preview.text)
            blocked_draft = preview.json()
            self.assertTrue(blocked_draft["assessment"]["blocked"])
            self.assertIn("missing_markers", {item["code"] for item in blocked_draft["assessment"]["blockers"]})
            created = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {
                    "template_id": "standard_humanoid_18", "calibration_draft_id": blocked_draft["id"],
                }},
            )
            self.assertEqual(created.status_code, 409, created.text)
            self.assertEqual(created.headers.get("X-WAS-Precondition-Code"), "missing_markers")
            self.assertEqual(client.get("/api/jobs", headers=AUTH).json(), [])
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0001")
            self.assertEqual([item["version"] for item in detail["versions"]], ["v0001"])
            self.assertFalse((self.workspace / "assets" / asset_id / "versions" / "v0002").exists())
            pointers = list((self.workspace / "assets" / asset_id).glob("**/current.json"))
            self.assertFalse(pointers)
        self.assertEqual(_sha256(source), before)


if __name__ == "__main__":
    unittest.main()
