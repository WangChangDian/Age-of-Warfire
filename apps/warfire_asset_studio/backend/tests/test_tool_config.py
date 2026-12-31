from __future__ import annotations

import json
import os
import tempfile
import unittest
import warnings
from pathlib import Path

from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.environment import effective_tool_path

REPO = Path(__file__).resolve().parents[4]
TOKEN = "was-tool-config-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class ToolPathConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_tool_paths_")
        self.root = Path(self.temp.name)
        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.root / "workspace",
            api_token=TOKEN,
        )
        self.fake_blender = self._blender_script()
        self.fake_godot = self._script("fake-godot", "Godot Engine 9.9")
        self.non_exec = self.root / "not-executable"
        self.non_exec.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.non_exec.chmod(0o644)
        self.unirig_manifest = self._make_manifest("unirig", "UniRig")
        self.kimodo_manifest = self._make_manifest("kimodo", "Kimodo")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _script(self, name: str, output: str) -> Path:
        path = self.root / name
        path.write_text(f"#!/bin/sh\necho '{output}'\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def _blender_script(self) -> Path:
        path = self.root / "fake-blender"
        capabilities = {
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
        payload = json.dumps({"capabilities": capabilities, "missing": []}, separators=(",", ":"), sort_keys=True)
        path.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"--version\" ]; then\n  echo 'Blender 5.3.1'\n  exit 0\nfi\n"
            f"printf '%s\\n' 'WAS_BLENDER_CAPABILITIES {payload}'\n"
            "exit 0\n",
            encoding="utf-8",
        )
        path.chmod(0o755)
        return path

    def _make_manifest(self, tool_id: str, name: str) -> Path:
        home = self.root / tool_id
        (home / "bin").mkdir(parents=True, exist_ok=True)
        (home / "weights").mkdir(parents=True, exist_ok=True)
        entry = home / "bin" / tool_id
        entry.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        entry.chmod(0o755)
        (home / "weights" / "model.bin").write_bytes(b"test-weight")
        (home / "LICENSE").write_text("MIT test license\n", encoding="utf-8")
        manifest = {
            "schema_version": 1,
            "id": tool_id,
            "version": "0.9.0",
            "entrypoint": f"bin/{tool_id}",
            "weights": ["weights/model.bin"],
            "license": {"name": "MIT", "spdx": "MIT", "file": "LICENSE"},
        }
        path = home / "was-tool.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        return path

    def test_path_overrides_require_confirmation_validate_and_affect_subsequent_probe(self) -> None:
        with TestClient(create_app(self.settings)) as client:
            initial = client.get("/api/tools/config", headers=AUTH)
            self.assertEqual(initial.status_code, 200, initial.text)
            self.assertEqual(initial.json()["overrides"], {})

            unconfirmed = client.put(
                "/api/tools/config", headers=AUTH,
                json={"blender_path": str(self.fake_blender)},
            )
            self.assertEqual(unconfirmed.status_code, 409, unconfirmed.text)
            self.assertEqual(unconfirmed.json()["detail"]["code"], "confirmation_required")

            relative = client.put(
                "/api/tools/config", headers=AUTH,
                json={"blender_path": "relative/blender", "confirm": True},
            )
            self.assertEqual(relative.status_code, 400, relative.text)
            self.assertEqual(relative.json()["detail"]["code"], "path_not_absolute")

            nonexec = client.put(
                "/api/tools/config", headers=AUTH,
                json={"blender_path": str(self.non_exec), "confirm": True},
            )
            self.assertEqual(nonexec.status_code, 400, nonexec.text)
            self.assertEqual(nonexec.json()["detail"]["code"], "path_not_executable")

            saved = client.put(
                "/api/tools/config", headers=AUTH,
                json={
                    "blender_path": str(self.fake_blender),
                    "godot_path": str(self.fake_godot),
                    "unirig_manifest": str(self.unirig_manifest),
                    "kimodo_manifest": str(self.kimodo_manifest),
                    "confirm": True,
                },
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            body = saved.json()
            core = {item["id"]: item for item in body["environment"]["core_tools"]}
            optional = {item["id"]: item for item in body["environment"]["optional_tools"]}
            self.assertTrue(core["blender"]["ready"], core["blender"])
            self.assertEqual(core["blender"]["version"], "5.3.1")
            self.assertEqual(core["blender"]["path"], str(self.fake_blender.resolve()))
            self.assertEqual(core["blender"]["path_source"], "workspace_override")
            self.assertFalse(core["godot"]["ready"], core["godot"])
            self.assertIn("4.8", core["godot"]["reason"])
            self.assertEqual(core["godot"]["version"], "9.9")
            self.assertTrue(optional["unirig"]["ready"], optional["unirig"])
            self.assertEqual(optional["unirig"]["manifest_path"], str(self.unirig_manifest.resolve()))
            self.assertTrue(optional["kimodo"]["ready"], optional["kimodo"])

            cached = client.get("/api/tools/config", headers=AUTH).json()
            self.assertEqual(cached["overrides"]["blender_path"], str(self.fake_blender.resolve()))
            self.assertEqual(cached["sources"]["blender_path"], "workspace_override")
            self.assertEqual(effective_tool_path(self.settings, "blender_path"), str(self.fake_blender.resolve()))

            cleared = client.put(
                "/api/tools/config", headers=AUTH,
                json={"blender_path": None, "confirm": True},
            )
            self.assertEqual(cleared.status_code, 200, cleared.text)
            self.assertEqual(effective_tool_path(self.settings, "blender_path"), self.settings.blender_path)
            self.assertEqual(cleared.json()["config"]["sources"]["blender_path"], "environment")
            self.assertNotIn("blender_path", cleared.json()["config"]["overrides"])


if __name__ == "__main__":
    unittest.main()
