from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import Settings, load_settings
from warfire_asset_studio.environment import (
    BLENDER_VERIFIED_MATRIX,
    blender_version_supported,
    probe_environment,
    require_verified_blender_runtime,
)

REPO = Path(__file__).resolve().parents[4]
MANNEQUIN_RIG = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"
TOKEN = "was-round8-environment-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class R8BlenderSupportMatrixTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r8_env_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        godot = self.root / "godot"
        godot.write_text("#!/bin/sh\necho 4.8.stable.official\n")
        godot.chmod(0o755)
        self.godot = str(godot)
        for name in ("unirig", "kimodo"):
            (self.root / name).mkdir()
        self.env_patch = patch.dict(
            os.environ,
            {
                "WAS_UNIRIG_HOME": str(self.root / "unirig"),
                "WAS_KIMODO_HOME": str(self.root / "kimodo"),
                "WAS_UNIRIG_MANIFEST": "",
                "WAS_KIMODO_MANIFEST": "",
            },
            clear=False,
        )
        self.env_patch.start()
        self.sentinel = self.root / "blender_was_started"

    def tearDown(self) -> None:
        self.env_patch.stop()
        self.temp.cleanup()

    def _capabilities(self) -> dict[str, bool]:
        return {
            "action_assignment": True,
            "action_slots": True,
            "animation_data_action_slot": True,
            "armature_auto_bind": True,
            "gltf_export": True,
            "gltf_import": True,
            "mesh_data_transfer": True,
            "modifier_apply": True,
            "remesh_modifier": True,
        }

    def _write_blender(self, version: str, *, capabilities: dict[str, bool] | None = None, exit_code: int = 0) -> Path:
        path = self.root / "blender_shim"
        if capabilities is None:
            capabilities = self._capabilities()
        missing = [name for name, ok in capabilities.items() if not ok]
        payload = json.dumps({"capabilities": capabilities, "missing": missing}, separators=(",", ":"), sort_keys=True)
        path.write_text(
            "#!/bin/sh\n"
            f"if [ \"$1\" = \"--version\" ]; then\n  printf '%s\\n' 'Blender {version}'\n  exit 0\nfi\n"
            f"touch '{self.sentinel}'\n"
            f"printf '%s\\n' 'WAS_BLENDER_CAPABILITIES {payload}'\n"
            f"exit {exit_code}\n",
            encoding="utf-8",
        )
        path.chmod(0o755)
        return path

    def _settings(self, blender: Path) -> Settings:
        return Settings(
            repo_root=REPO, workspace_root=self.workspace, db_path=self.workspace / "was.sqlite3",
            blender_path=str(blender), godot_path=self.godot, api_token="",
        )

    def _probe_blender(self, blender: Path) -> tuple[dict, dict]:
        response = probe_environment(self._settings(blender))
        core = next(item for item in response["core_tools"] if item["id"] == "blender")
        return response, core

    def test_verified_matrix_registers_only_macos_arm64_blender_5_3_1(self) -> None:
        self.assertEqual(tuple(BLENDER_VERIFIED_MATRIX), ((5, 3, 1, "Darwin", "arm64"),))
        supported, reason = blender_version_supported((5, 3, 1), system="Darwin", machine="arm64")
        self.assertTrue(supported, reason)
        supported, reason = blender_version_supported((5, 3, 1), system="Linux", machine="x86_64")
        self.assertFalse(supported)
        self.assertIn("5.3.1", reason)
        future_matrix = ((5, 3, 1, "Darwin", "arm64"), (5, 4, 0, "Darwin", "arm64"))
        supported, reason = blender_version_supported((5, 4, 0), matrix=future_matrix, system="Darwin", machine="arm64")
        self.assertTrue(supported, reason)
        supported, _reason = blender_version_supported((5, 4, 1), matrix=future_matrix, system="Darwin", machine="arm64")
        self.assertFalse(supported)

    def test_unverified_versions_are_blocked_before_capability_probe(self) -> None:
        for version in ("4.3.2", "4.4.0", "5.2.0", "5.3.0", "5.3.2", "5.4.0"):
            with self.subTest(version=version):
                blender = self._write_blender(version)
                response, core = self._probe_blender(blender)
                self.assertFalse(core["ready"], core)
                self.assertEqual(core["status"], "blocked")
                self.assertFalse(core["version_supported"])
                self.assertFalse(response["offline_ready"])
                self.assertIn("未完成兼容性复验", core["reason"])
                self.assertIn("5.3.1", core["reason"])
                self.assertTrue(core["capability_probe"].get("skipped"))
                self.assertFalse(self.sentinel.exists(), "未验证版本不应运行能力探针")

    def test_real_verified_5_3_1_shim_runs_capability_probe_and_is_ready(self) -> None:
        blender = self._write_blender("5.3.1")
        response, core = self._probe_blender(blender)
        self.assertTrue(core["ready"], core)
        self.assertEqual(core["status"], "ready")
        self.assertTrue(core["version_supported"])
        self.assertTrue(response["offline_ready"])
        self.assertTrue(core["capability_probe"].get("verified"))
        self.assertTrue(self.sentinel.exists())

    def test_require_verified_blender_runtime_raises_clear_blocker_for_render_and_mount_jobs(self) -> None:
        blender = self._write_blender("4.3.2")
        settings = self._settings(blender)
        with self.assertRaises(RuntimeError) as ctx:
            require_verified_blender_runtime(settings)
        message = str(ctx.exception)
        self.assertIn("4.3.2", message)
        self.assertIn("未完成兼容性复验", message)
        self.assertIn("5.3.1", message)

        sentinel = self.root / "compose_called"
        with patch("warfire_asset_studio.mounts.execute_compose_job") as compose:
            compose.side_effect = lambda *args, **kwargs: sentinel.write_text("called")
            with self.assertRaises(RuntimeError):
                from warfire_asset_studio import pipeline
                pipeline.execute_job(
                    settings,
                    {"id": "job_r8_blocked_compose", "type": "mount_compose", "params": {}},
                    lambda *args, **kwargs: None,
                )
        self.assertFalse(sentinel.exists())
        compose.assert_not_called()

    def test_render_api_job_is_blocked_before_blender_process_launch(self) -> None:
        blender = self._write_blender("4.3.2")
        settings = load_settings(
            repo_root=REPO, workspace_root=self.workspace, api_token=TOKEN,
            blender_path=str(blender), godot_path=self.godot,
        )
        with TestClient(create_app(settings)) as client:
            imported = client.post(
                "/api/assets/import",
                params={"filename": MANNEQUIN_RIG.name, "name": "R8 blocked render", "kind": "humanoid"},
                headers=AUTH, content=MANNEQUIN_RIG.read_bytes(),
            )
            self.assertEqual(imported.status_code, 200, imported.text)
            asset_id = imported.json()["asset"]["id"]
            created = client.post(
                f"/api/assets/{asset_id}/renders", headers=AUTH,
                json={"action": "elbow_test", "fps": 12, "frame_size": 64, "loop": False, "directions": ["S"]},
            )
            self.assertEqual(created.status_code, 200, created.text)
            job_id = created.json()["job"]["id"]
            deadline = time.monotonic() + 30
            job = {}
            while time.monotonic() < deadline:
                job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
                if job.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
                    break
                time.sleep(0.1)
            self.assertEqual(job.get("state"), "failed", job)
            self.assertIn("未完成兼容性复验", str(job.get("error_message") or ""))
            self.assertIn("5.3.1", str(job.get("error_message") or ""))
            self.assertFalse(self.sentinel.exists(), "未验证 Blender 不应被渲染任务实际启动")


if __name__ == "__main__":
    unittest.main()
