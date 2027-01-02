from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from warfire_asset_studio import db
from warfire_asset_studio.api import create_app
try:
    from round11_batch4_helpers import create_confirmed_draft, rig_params
except ImportError:  # package-style execution
    from .round11_batch4_helpers import create_confirmed_draft, rig_params
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb, sha256_file
from warfire_asset_studio.subprocess_env import clean_subprocess_env


REPO = Path(__file__).resolve().parents[4]
MANNEQUIN_RIG = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"
TEXTURED_MESH = Path(
    os.environ.get("WAS_R9_TEXTURED_MESH") or "/Users/wangchangdian/Downloads/埃及模型/战士/textured_mesh.glb"
)
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
BLENDER_SCRIPT = (
    REPO / "apps" / "warfire_asset_studio" / "backend" / "warfire_asset_studio" / "blender_scripts" / "bone_edit.py"
)
TOKEN = "was-round9-bone-edit-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _copy_private(source: Path, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return destination


@unittest.skipUnless(MANNEQUIN_RIG.is_file() and Path(BLENDER).is_file() and Path(GODOT).is_file(), "缺少真实绑定夹具、Blender 或 Godot")
class R9BoneEditBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r9_bone_edit_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            api_token=TOKEN,
            blender_path=BLENDER,
            godot_path=GODOT,
        )
        self.original_fixture_sha = sha256_file(MANNEQUIN_RIG)

    def tearDown(self) -> None:
        self.temp.cleanup()
        self.assertEqual(sha256_file(MANNEQUIN_RIG), self.original_fixture_sha, "测试夹具原件被修改")

    def _client(self) -> TestClient:
        return TestClient(create_app(self.settings))

    def _wait_job(self, client: TestClient, job_id: str, timeout: float = 240.0) -> dict:
        deadline = time.monotonic() + timeout
        last: dict = {}
        while time.monotonic() < deadline:
            response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            last = response.json()
            if last.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
                return last
            time.sleep(0.2)
        self.fail(f"job timeout: {job_id} last={last}")

    def _import_fixture(self, client: TestClient, *, name: str = "R9 骨骼编辑夹具") -> dict:
        source_copy = _copy_private(MANNEQUIN_RIG, self.root / "private-input" / "character.glb")
        response = client.post(
            "/api/assets/import",
            params={"filename": source_copy.name, "name": name, "kind": "humanoid"},
            headers=AUTH,
            content=source_copy.read_bytes(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        return payload.get("asset") or payload

    def test_bone_edit_api_rejects_display_only_and_invalid_payloads_before_queueing(self) -> None:
        with self._client() as client:
            asset = self._import_fixture(client)
            invalid_cases = [
                ({"source_version": "v0001", "edits": [], "display_only": True}, "仅显示"),
                ({"source_version": "v0001", "edits": []}, "至少"),
                (
                    {
                        "source_version": "v0001",
                        "edits": [{"bone": "forearm.R", "head": [-0.47, 1.33, 0.06]}],
                        "coordinate_space": "blender_zup_local",
                    },
                    "坐标",
                ),
                (
                    {"source_version": "v0001", "edits": [{"bone": "missing.bone", "head": [0, 0, 0]}]},
                    "骨骼",
                ),
            ]
            for params, expected in invalid_cases:
                with self.subTest(expected=expected, params=params):
                    response = client.post(
                        "/api/jobs",
                        headers=AUTH,
                        json={"type": "bone_edit", "asset_id": asset["id"], "params": params},
                    )
                    self.assertIn(response.status_code, {400, 409, 422}, response.text)
                    self.assertIn(expected, response.text)
            jobs = client.get("/api/jobs", headers=AUTH).json()
            self.assertFalse(any(job.get("type") == "bone_edit" for job in jobs))

    def test_bone_edit_creates_candidate_only_preserves_history_and_requires_manual_confirm(self) -> None:
        with self._client() as client:
            asset = self._import_fixture(client)
            before = client.get(f"/api/assets/{asset['id']}", headers=AUTH).json()
            self.assertEqual(before["latest_version"], "v0001")
            source_version = next(v for v in before["versions"] if v["version"] == "v0001")
            source_glb = Path(source_version["glb_path"])
            source_sha = sha256_file(source_glb)
            source_bytes = source_glb.read_bytes()

            # Move the elbow joint and keep the parent upper-arm endpoint connected.
            elbow = [-0.47, 1.33, 0.06]
            created = client.post(
                "/api/jobs",
                headers=AUTH,
                json={
                    "type": "bone_edit",
                    "asset_id": asset["id"],
                    "params": {
                        "source_version": "v0001",
                        "coordinate_space": "gltf_yup_world",
                        # A caller cannot opt a bone edit out of human review.
                        "preview": False,
                        "edits": [
                            {"bone": "upper_arm.R", "tail": elbow},
                            {"bone": "forearm.R", "head": elbow},
                        ],
                    },
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            job = self._wait_job(client, created.json()["id"])
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            result = job["result"]
            self.assertTrue(result["candidate"])
            self.assertEqual(result["version"], "v0002")
            self.assertTrue(result["godot_ok"])

            edited = client.get(f"/api/assets/{asset['id']}", headers=AUTH).json()
            self.assertEqual(edited["latest_version"], "v0001", "bone_edit 不得自动发布")
            versions = {item["version"]: item for item in edited["versions"]}
            self.assertEqual(set(versions), {"v0001", "v0002"})
            self.assertEqual(versions["v0001"]["state"], "imported")
            self.assertEqual(versions["v0002"]["state"], "candidate")
            self.assertEqual(sha256_file(source_glb), source_sha)
            self.assertEqual(source_glb.read_bytes(), source_bytes)

            candidate = versions["v0002"]
            candidate_glb = Path(candidate["glb_path"])
            self.assertNotEqual(sha256_file(candidate_glb), source_sha)
            self.assertNotEqual(candidate_glb.resolve(), source_glb.resolve())
            report = inspect_glb(candidate_glb)
            self.assertTrue(report["ok"], report.get("errors"))
            self.assertEqual(report["rig"]["joint_count"], 18)
            self.assertEqual(report["rig"]["unweighted_vertices"], 0)
            self.assertLessEqual(report["rig"]["max_influences"], 4)
            self.assertLessEqual(report["rig"]["max_weight_error"], 1e-5)
            self.assertEqual(report["animations"]["names"], ["elbow_test"])

            manifest = candidate["manifest"]
            bone_edit = manifest["bone_edit"]
            self.assertEqual(bone_edit["status"], "pending_manual_confirmation")
            self.assertEqual(bone_edit["coordinate_space"], "gltf_yup_world")
            self.assertEqual(bone_edit["changed_bones"], ["forearm.R", "upper_arm.R"])
            moved_head = bone_edit["rest_pose"]["forearm.R"]["head"]
            moved_tail = bone_edit["rest_pose"]["upper_arm.R"]["tail"]
            for actual, expected in zip(moved_head, elbow):
                self.assertTrue(math.isclose(actual, expected, abs_tol=1e-4), (moved_head, elbow))
            for actual, expected in zip(moved_tail, elbow):
                self.assertTrue(math.isclose(actual, expected, abs_tol=1e-4), (moved_tail, elbow))
            self.assertTrue(bone_edit["source_glb_sha256"])
            self.assertEqual(bone_edit["source_glb_sha256"], bone_edit["input_sha256_after"])
            migration = bone_edit["weight_migration"]
            self.assertEqual(migration["weight_validation"]["unweighted_vertices"], 0)
            self.assertLessEqual(migration["weight_validation"]["max_influences"], 4)
            self.assertLessEqual(migration["weight_validation"]["max_weight_error"], 1e-5)
            self.assertEqual(bone_edit["weight_policy"], "preserve")
            self.assertEqual(migration["policy"], "preserve")
            self.assertFalse(migration["recalculated"])
            self.assertTrue(migration["preserved"])
            self.assertEqual(migration["changed_vertices"], 0)
            self.assertEqual(migration["before_digest"], migration["after_digest"])
            checks = manifest["godot"]["result"]["deformation_checks"]
            self.assertEqual(set(checks), {"elbow_test"})
            self.assertTrue(checks["elbow_test"]["passed"])
            self.assertTrue(math.isclose(checks["elbow_test"]["duration_seconds"], 1.0, abs_tol=0.01))
            self.assertFalse(manifest["formal_gameplay_asset"])
            self.assertEqual(manifest["manual_art_review_status"], "pending")

            # Old versions remain readable while the candidate waits for a person.
            self.assertEqual(client.get(f"/api/assets/{asset['id']}/versions/v0001/file", headers=AUTH).content, source_bytes)
            self.assertEqual(client.get(f"/api/assets/{asset['id']}/versions/v0002/file", headers=AUTH).status_code, 200)
            self.assertNotIn(
                "published",
                [event.get("action") for event in db.list_version_audit_events(self.settings, asset["id"])],
            )

            confirmed = client.post(
                f"/api/assets/{asset['id']}/versions/v0002/confirm",
                headers=AUTH,
                json={"actor": "human-reviewer", "reason": "人工确认肘部折点与形变"},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            after = client.get(f"/api/assets/{asset['id']}", headers=AUTH).json()
            self.assertEqual(after["latest_version"], "v0002")
            published = next(item for item in after["versions"] if item["version"] == "v0002")
            self.assertEqual(published["state"], "published")
            self.assertEqual(published["manifest"]["bone_edit"]["status"], "confirmed")
            self.assertFalse(published["manifest"]["formal_gameplay_asset"])
            self.assertEqual(published["manifest"]["manual_art_review_status"], "pending")
            self.assertEqual(sha256_file(source_glb), source_sha)
            audits = db.list_version_audit_events(self.settings, asset["id"])
            self.assertEqual(audits[0]["action"], "confirm_bone_edit")
            self.assertEqual(audits[0]["actor"], "human-reviewer")


@unittest.skipUnless(MANNEQUIN_RIG.is_file() and Path(BLENDER).is_file() and BLENDER_SCRIPT.is_file(), "缺少真实绑定夹具或 Blender")
class R9BoneEditScriptRoundTripTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r9_bone_script_")
        self.root = Path(self.temp.name)
        self.original_sha = sha256_file(MANNEQUIN_RIG)

    def tearDown(self) -> None:
        self.temp.cleanup()
        self.assertEqual(sha256_file(MANNEQUIN_RIG), self.original_sha)

    def _run(self, source: Path, output: Path, edits: list[dict]) -> dict:
        config_path = self.root / f"{output.stem}_config.json"
        report_path = self.root / f"{output.stem}_report.json"
        config_path.write_text(
            json.dumps(
                {
                    "input_glb": str(source),
                    "output_glb": str(output),
                    "source_blend": str(self.root / f"{output.stem}.blend"),
                    "report_json": str(report_path),
                    "source_sha256": sha256_file(source),
                    "edits": edits,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        proc = subprocess.run(
            [
                BLENDER,
                "--background",
                "--factory-startup",
                "--python",
                str(BLENDER_SCRIPT),
                "--",
                "--config",
                str(config_path),
            ],
            cwd=str(self.root),
            text=True,
            capture_output=True,
            timeout=240,
            env=clean_subprocess_env(temp_dir=self.root / "tmp"),
        )
        report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
        self.assertEqual(proc.returncode, 0, f"{report.get('error')}\n{proc.stderr[-1200:]}")
        self.assertTrue(report.get("ok"), report)
        return report

    def test_leaf_tail_length_round_trips_through_rest_metadata_without_touching_inputs(self) -> None:
        first_input = _copy_private(MANNEQUIN_RIG, self.root / "inputs" / "source.glb")
        first_sha = sha256_file(first_input)
        first_output = self.root / "outputs" / "first.glb"
        first_tail = [-0.99, 1.46, 0.12]
        first = self._run(first_input, first_output, [{"bone": "hand.R", "tail": first_tail}])
        self.assertEqual(sha256_file(first_input), first_sha)
        self.assertNotEqual(sha256_file(first_output), first_sha)
        self.assertEqual(first["changed_bones"], ["hand.R"])
        for actual, expected in zip(first["rest_pose"]["hand.R"]["tail"], first_tail):
            self.assertTrue(math.isclose(actual, expected, abs_tol=1e-4), (first["rest_pose"]["hand.R"]["tail"], first_tail))
        self.assertEqual(first["weight_migration"]["policy"], "preserve")
        self.assertFalse(first["weight_migration"]["recalculated"])
        self.assertEqual(first["weight_migration"]["changed_vertices"], 0)
        self.assertEqual(first["weight_migration"]["weight_validation"]["unweighted_vertices"], 0)

        second_input = first_output
        second_sha = sha256_file(second_input)
        second_output = self.root / "outputs" / "second.glb"
        second_tail = [-1.0, 1.50, 0.15]
        second = self._run(second_input, second_output, [{"bone": "hand.R", "tail": second_tail}])
        self.assertEqual(sha256_file(second_input), second_sha)
        self.assertNotEqual(sha256_file(second_output), second_sha)
        for actual, expected in zip(second["source_rest_pose"]["hand.R"]["tail"], first_tail):
            self.assertTrue(math.isclose(actual, expected, abs_tol=1e-4), (second["source_rest_pose"]["hand.R"]["tail"], first_tail))
        for actual, expected in zip(second["rest_pose"]["hand.R"]["tail"], second_tail):
            self.assertTrue(math.isclose(actual, expected, abs_tol=1e-4), (second["rest_pose"]["hand.R"]["tail"], second_tail))


class R9TexturedMeshBoneEditTests(unittest.TestCase):
    setUp = R9BoneEditBackendTests.setUp
    tearDown = R9BoneEditBackendTests.tearDown
    _client = R9BoneEditBackendTests._client
    _wait_job = R9BoneEditBackendTests._wait_job
    _import_fixture = R9BoneEditBackendTests._import_fixture

    def test_textured_mesh_copy_rig_bone_edit_candidate_without_touching_original(self) -> None:
        self.assertTrue(Path(BLENDER).is_file(), "缺少 Blender 5.3.1")
        self.assertTrue(Path(GODOT).is_file(), "缺少 Godot 4.8")
        self.assertTrue(TEXTURED_MESH.is_file(), f"缺少原始用户资产，请设置 WAS_R9_TEXTURED_MESH: {TEXTURED_MESH}")
        original_sha = sha256_file(TEXTURED_MESH)
        with self._client() as client:
            copy_path = _copy_private(TEXTURED_MESH, self.root / "private-textured" / "textured_mesh.glb")
            imported = client.post(
                "/api/assets/import",
                params={"filename": copy_path.name, "name": "textured_mesh R9 copy", "kind": "humanoid"},
                headers=AUTH,
                content=copy_path.read_bytes(),
            )
            self.assertEqual(imported.status_code, 200, imported.text)
            asset_id = imported.json()["asset"]["id"]
            draft = create_confirmed_draft(client, asset_id, headers=AUTH, auto_ground=True)
            rig = client.post(
                "/api/jobs",
                headers=AUTH,
                json={
                    "type": "rig",
                    "asset_id": asset_id,
                    "params": rig_params(draft, auto_ground=True),
                },
            )
            self.assertEqual(rig.status_code, 200, rig.text)
            rig_job = self._wait_job(client, rig.json()["id"], timeout=360.0)
            self.assertEqual(rig_job["state"], "passed", rig_job.get("error_message"))
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            rigged_version = detail["latest_version"]
            rigged = next(item for item in detail["versions"] if item["version"] == rigged_version)
            bounds = rigged["inspection"]["bounds"]
            # Move the right elbow inward/forward by a small visible delta, derived
            # from the real inspected bounds instead of hard-coding a fixture shape.
            elbow = [
                bounds["min"][0] * 0.72,
                bounds["min"][1] + bounds["size"][1] * 0.57,
                bounds["center"][2] + max(0.02, bounds["size"][2] * 0.08),
            ]
            edited = client.post(
                "/api/jobs",
                headers=AUTH,
                json={
                    "type": "bone_edit",
                    "asset_id": asset_id,
                    "params": {
                        "source_version": rigged_version,
                        "edits": [
                            {"bone": "upper_arm.R", "tail": elbow},
                            {"bone": "forearm.R", "head": elbow},
                        ],
                    },
                },
            )
            self.assertEqual(edited.status_code, 200, edited.text)
            job = self._wait_job(client, edited.json()["id"], timeout=360.0)
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            self.assertTrue(job["result"]["candidate"])
            after = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(after["latest_version"], rigged_version)
            self.assertEqual(sha256_file(TEXTURED_MESH), original_sha, "用户原始 GLB 被修改")


if __name__ == "__main__":
    unittest.main()
