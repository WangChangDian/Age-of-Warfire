from __future__ import annotations

import copy
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from warfire_asset_studio import templates
from warfire_asset_studio.config import Settings
from warfire_asset_studio.environment import probe_environment

REPO = Path(__file__).resolve().parents[4]
TEMPLATES_PATH = REPO / "apps" / "warfire_asset_studio" / "resources" / "templates.json"
REAL_BLENDER = Path(
    os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
)


class OptionalToolProbeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_optional_probe_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        true_bin = shutil.which("true") or "/usr/bin/true"
        self.settings = Settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            db_path=self.workspace / "was.sqlite3",
            blender_path=true_bin,
            godot_path=true_bin,
            api_token="",
        )
        self.unirig_home = self.root / "unirig"
        self.kimodo_home = self.root / "kimodo"
        self.unirig_home.mkdir()
        self.kimodo_home.mkdir()
        self.env_patch = patch.dict(
            os.environ,
            {
                "WAS_UNIRIG_HOME": str(self.unirig_home),
                "WAS_KIMODO_HOME": str(self.kimodo_home),
                "WAS_UNIRIG_MANIFEST": "",
                "WAS_KIMODO_MANIFEST": "",
            },
            clear=False,
        )
        self.env_patch.start()

    def tearDown(self) -> None:
        self.env_patch.stop()
        self.temp.cleanup()

    def _probe(self) -> dict[str, dict]:
        response = probe_environment(self.settings)
        return {item["id"]: item for item in response["optional_tools"]}

    def _write_tool(
        self,
        home: Path,
        tool_id: str,
        *,
        executable: bool = True,
        weights_present: bool = True,
        license_metadata: bool = True,
        license_file_present: bool = True,
    ) -> None:
        (home / "bin").mkdir(parents=True, exist_ok=True)
        (home / "weights").mkdir(parents=True, exist_ok=True)
        entry = home / "bin" / tool_id
        entry.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        entry.chmod(0o755 if executable else 0o644)
        if weights_present:
            (home / "weights" / "model.safetensors").write_bytes(b"verified-weight-data")
        license_path = home / "LICENSE"
        if license_file_present:
            license_path.write_text("Test-only license metadata\n", encoding="utf-8")
        manifest: dict = {
            "schema_version": 1,
            "id": tool_id,
            "version": "1.2.3",
            "entrypoint": f"bin/{tool_id}",
            "weights": ["weights/model.safetensors"],
            "license": {
                "name": "Test License",
                "spdx": "MIT",
                "file": "LICENSE",
            },
        }
        if not license_metadata:
            manifest.pop("license")
        (home / "was-tool.json").write_text(json.dumps(manifest), encoding="utf-8")

    def test_empty_directories_are_not_ready(self) -> None:
        (self.unirig_home / "weights").mkdir()
        (self.kimodo_home / "checkpoints").mkdir()
        tools = self._probe()
        for tool_id in ("unirig", "kimodo"):
            item = tools[tool_id]
            self.assertFalse(item["ready"])
            self.assertEqual(item["status"], "blocked")
            self.assertEqual(item["reason_code"], "manifest_missing")
            self.assertIn("was-tool.json", item["reason"])
            self.assertTrue(item["fallback"])

    def test_valid_manifest_entry_weights_and_license_are_ready(self) -> None:
        self._write_tool(self.unirig_home, "unirig")
        self._write_tool(self.kimodo_home, "kimodo")
        tools = self._probe()
        for tool_id in ("unirig", "kimodo"):
            item = tools[tool_id]
            self.assertTrue(item["ready"], item["reason"])
            self.assertEqual(item["status"], "ready")
            self.assertEqual(item["version"], "1.2.3")
            self.assertTrue(item["checks"]["manifest"]["ok"])
            self.assertTrue(item["checks"]["entrypoint"]["ok"])
            self.assertTrue(item["checks"]["weights"]["ok"])
            self.assertTrue(item["checks"]["license"]["ok"])
            self.assertGreater(item["checks"]["weights"]["files"], 0)

    def test_missing_executable_permission_blocks_ready(self) -> None:
        self._write_tool(self.unirig_home, "unirig", executable=False)
        item = self._probe()["unirig"]
        self.assertFalse(item["ready"])
        self.assertEqual(item["status"], "blocked")
        self.assertEqual(item["reason_code"], "entrypoint_not_executable")
        self.assertIn("执行权限", item["reason"])
        self.assertTrue(item["fallback"])

    def test_empty_weight_directory_blocks_ready(self) -> None:
        self._write_tool(self.unirig_home, "unirig", weights_present=False)
        item = self._probe()["unirig"]
        self.assertFalse(item["ready"])
        self.assertEqual(item["status"], "blocked")
        self.assertEqual(item["reason_code"], "weights_missing")
        self.assertIn("权重", item["reason"])
        self.assertEqual(item["checks"]["weights"]["files"], 0)

    def test_missing_license_metadata_or_file_blocks_ready(self) -> None:
        self._write_tool(self.unirig_home, "unirig", license_metadata=False)
        self._write_tool(self.kimodo_home, "kimodo", license_file_present=False)
        tools = self._probe()
        self.assertFalse(tools["unirig"]["ready"])
        self.assertEqual(tools["unirig"]["reason_code"], "manifest_invalid")
        self.assertIn("license", tools["unirig"]["reason"])
        self.assertFalse(tools["kimodo"]["ready"])
        self.assertEqual(tools["kimodo"]["reason_code"], "license_missing")
        self.assertIn("许可证文件", tools["kimodo"]["reason"])

    def test_malformed_manifest_blocks_instead_of_claiming_ready(self) -> None:
        (self.unirig_home / "was-tool.json").write_text("{not-json", encoding="utf-8")
        item = self._probe()["unirig"]
        self.assertFalse(item["ready"])
        self.assertEqual(item["status"], "blocked")
        self.assertEqual(item["reason_code"], "manifest_invalid")
        self.assertIn("无法解析", item["reason"])


class BlenderCompatibilityProbeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_blender_probe_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        true_bin = shutil.which("true") or "/usr/bin/true"
        self.godot = true_bin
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

    def tearDown(self) -> None:
        self.env_patch.stop()
        self.temp.cleanup()

    def _write_blender(
        self,
        version_line: str,
        *,
        capabilities: dict[str, bool] | None = None,
        exit_code: int = 0,
    ) -> Path:
        path = self.root / "blender"
        if capabilities is None:
            probe_body = "echo 'capability probe should not run' >&2\nexit 99"
        else:
            missing = [name for name, supported in capabilities.items() if not supported]
            payload = {"capabilities": capabilities, "missing": missing}
            probe_body = (
                "printf '%s\\n' '"
                + "WAS_BLENDER_CAPABILITIES "
                + json.dumps(payload, separators=(",", ":"), sort_keys=True)
                + "'\n"
                + f"exit {exit_code}"
            )
        path.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"--version\" ]; then\n"
            f"  printf '%s\\n' '{version_line}'\n"
            "  exit 0\n"
            "fi\n"
            f"{probe_body}\n",
            encoding="utf-8",
        )
        path.chmod(0o755)
        return path

    def _blender_core(self, blender_path: Path) -> dict:
        settings = Settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            db_path=self.workspace / "was.sqlite3",
            blender_path=str(blender_path),
            godot_path=self.godot,
            api_token="",
        )
        response = probe_environment(settings)
        return next(item for item in response["core_tools"] if item["id"] == "blender")

    def _capabilities(self, *, action_slots: bool) -> dict[str, bool]:
        return {
            "action_assignment": True,
            "action_slots": action_slots,
            "animation_data_action_slot": action_slots,
            "armature_auto_bind": True,
            "gltf_export": True,
            "gltf_import": True,
            "mesh_data_transfer": True,
            "modifier_apply": True,
            "remesh_modifier": True,
        }

    def test_blender_4_3_legacy_action_is_blocked_as_unverified(self) -> None:
        blender = self._write_blender(
            "Blender 4.3.2",
            capabilities=self._capabilities(action_slots=False),
        )
        core = self._blender_core(blender)
        self.assertFalse(core["ready"], core)
        self.assertEqual(core["status"], "blocked")
        self.assertEqual(core["version"], "4.3.2")
        self.assertFalse(core["version_supported"])
        self.assertIn("未完成兼容性复验", core["reason"])
        self.assertIn("5.3.1", core["reason"])
        probe = core["capability_probe"]
        self.assertTrue(probe["skipped"], probe)
        self.assertFalse(probe["ok"], probe)
        self.assertFalse(probe["verified"], probe)

    def test_blender_5_3_slotted_action_capabilities_are_ready(self) -> None:
        blender = self._write_blender(
            "Blender 5.3.1",
            capabilities=self._capabilities(action_slots=True),
        )
        core = self._blender_core(blender)
        self.assertTrue(core["ready"], core)
        self.assertTrue(core["capability_probe"]["verified"])
        self.assertTrue(core["capabilities"]["action_slots"])
        self.assertTrue(core["capabilities"]["animation_data_action_slot"])

    def test_blender_below_4_3_is_blocked_before_capability_probe(self) -> None:
        blender = self._write_blender("Blender 4.2.10", capabilities=None)
        core = self._blender_core(blender)
        self.assertFalse(core["ready"])
        self.assertEqual(core["status"], "blocked")
        self.assertFalse(core["version_supported"])
        self.assertIn("未完成兼容性复验", core["reason"])
        self.assertIn("5.3.1", core["reason"])
        self.assertTrue(core["capability_probe"].get("skipped"))

    def test_missing_blender_capability_blocks_ready(self) -> None:
        capabilities = self._capabilities(action_slots=True)
        capabilities["gltf_export"] = False
        blender = self._write_blender("Blender 5.3.1", capabilities=capabilities, exit_code=17)
        settings = Settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            db_path=self.workspace / "was.sqlite3",
            blender_path=str(blender),
            godot_path=self.godot,
            api_token="",
        )
        response = probe_environment(settings)
        core = next(item for item in response["core_tools"] if item["id"] == "blender")
        self.assertFalse(core["ready"])
        self.assertEqual(core["status"], "blocked")
        self.assertIn("gltf_export", core["reason"])
        self.assertFalse(response["offline_ready"])

    @unittest.skipUnless(REAL_BLENDER.is_file(), f"本机无 Blender: {REAL_BLENDER}")
    def test_local_blender_capability_probe_is_verified(self) -> None:
        core = self._blender_core(REAL_BLENDER)
        self.assertTrue(core["ready"], core)
        self.assertTrue(core["version_supported"], core)
        probe = core["capability_probe"]
        self.assertTrue(probe["ok"], probe)
        self.assertTrue(probe["verified"], probe)
        self.assertEqual(probe["missing"], [])


class TemplateLoaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.document = json.loads(TEMPLATES_PATH.read_text(encoding="utf-8"))
        self.temp = tempfile.TemporaryDirectory(prefix="was_templates_")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write(self, value: object, name: str = "templates.json") -> Path:
        path = Path(self.temp.name) / name
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def test_resource_file_is_single_source_and_hash_is_stable(self) -> None:
        bundle = templates.load_template_bundle()
        self.assertEqual(bundle.source_path, TEMPLATES_PATH.resolve())
        self.assertEqual(bundle.schema_version, 2)
        self.assertEqual(bundle.document, self.document)
        self.assertEqual(len(bundle.sha256), 64)
        self.assertEqual(bundle.sha256, templates.template_sha256(self.document))
        self.assertEqual(templates.DEFAULT_RESOURCE_LIBRARY, self.document)
        self.assertEqual(templates.STANDARD_HUMANOID_18, self.document["rig_templates"][0])

        compact = Path(self.temp.name) / "compact.json"
        compact.write_text(
            json.dumps(self.document, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            encoding="utf-8",
        )
        copied_bundle = templates.load_template_bundle(compact)
        self.assertEqual(copied_bundle.sha256, bundle.sha256)
        self.assertEqual(copied_bundle.document, bundle.document)

        changed = copy.deepcopy(self.document)
        changed["actions"][0]["description"] += " changed"
        changed_path = self._write(changed, "changed.json")
        changed_bundle = templates.load_template_bundle(changed_path)
        self.assertNotEqual(changed_bundle.sha256, bundle.sha256)

    def test_explicit_missing_path_does_not_fall_back(self) -> None:
        missing = Path(self.temp.name) / "missing.json"
        with self.assertRaises(templates.TemplateLoadError) as context:
            templates.load_templates(missing)
        self.assertEqual(context.exception.code, "file_not_found")

    def test_invalid_root_schema_is_rejected_with_stable_path(self) -> None:
        invalid = copy.deepcopy(self.document)
        invalid["schema_version"] = 3
        with self.assertRaises(templates.TemplateSchemaError) as context:
            templates.load_template_bundle(self._write(invalid))
        self.assertEqual(context.exception.code, "unsupported_schema")
        self.assertEqual(context.exception.path, "$.schema_version")

    def test_missing_collection_is_rejected(self) -> None:
        invalid = copy.deepcopy(self.document)
        invalid.pop("sounds")
        with self.assertRaises(templates.TemplateSchemaError) as context:
            templates.load_template_bundle(self._write(invalid))
        self.assertEqual(context.exception.code, "invalid_type")
        self.assertEqual(context.exception.path, "$.sounds")

    def test_duplicate_ids_are_rejected(self) -> None:
        invalid = copy.deepcopy(self.document)
        invalid["actions"][1]["id"] = invalid["actions"][0]["id"]
        with self.assertRaises(templates.TemplateSchemaError) as context:
            templates.load_template_bundle(self._write(invalid))
        self.assertEqual(context.exception.code, "duplicate_id")
        self.assertEqual(context.exception.path, "$.actions[1].id")

    def test_unknown_references_and_bone_cycles_are_rejected(self) -> None:
        invalid_action = copy.deepcopy(self.document)
        invalid_action["actions"][0]["rig_templates"] = ["missing_rig"]
        with self.assertRaises(templates.TemplateSchemaError) as action_context:
            templates.load_template_bundle(self._write(invalid_action, "bad-action.json"))
        self.assertEqual(action_context.exception.code, "unknown_reference")
        self.assertEqual(action_context.exception.path, "$.actions[0].rig_templates[0]")

        invalid_bones = copy.deepcopy(self.document)
        humanoid = next(item for item in invalid_bones["rig_templates"] if item["id"] == "standard_humanoid_18")
        humanoid["bones"][0]["parent"] = "foot.R"
        with self.assertRaises(templates.TemplateSchemaError) as bone_context:
            templates.load_template_bundle(self._write(invalid_bones, "bad-bones.json"))
        self.assertEqual(bone_context.exception.code, "bone_cycle")
        self.assertEqual(bone_context.exception.path, "$.rig_templates[0].bones[0].parent")

    def test_template_by_id_uses_validated_resource(self) -> None:
        item = templates.template_by_id("standard_humanoid_18")
        self.assertEqual(item["id"], "standard_humanoid_18")
        with self.assertRaises(KeyError):
            templates.template_by_id("missing_rig")


if __name__ == "__main__":
    unittest.main()
