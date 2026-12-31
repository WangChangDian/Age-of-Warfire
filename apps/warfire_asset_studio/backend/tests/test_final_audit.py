"""Regression coverage for runtime and action readiness."""
import sys
import unittest
from unittest.mock import patch

from warfire_asset_studio import batch, environment, pipeline
from warfire_asset_studio.templates import load_templates


class ReadinessTests(unittest.TestCase):
    def test_godot_version(self):
        for output, allowed in [
            ("4.8.stable.official.abcdef", True), ("Godot Engine 4.8.1.stable", True),
            ("4.8.dev1", False), ("4.7.2.stable", False), ("9.9", False), ("4.80", False),
        ]:
            with self.subTest(version=output), patch.object(environment, "_run_version", return_value=(True, output, None)):
                ok, _, reason = environment._godot_status(sys.executable)
                self.assertEqual(ok, allowed)
                self.assertEqual(bool(reason), not allowed)

    def test_godot_preflight_precedes_static_export(self):
        with patch.object(environment, "effective_tool_path", return_value=""), self.assertRaisesRegex(RuntimeError, "Godot"):
            pipeline.execute_job(None, {"id": "blocked", "type": "static_export"}, lambda *args: None)

    def test_humanoid_action_tracks_and_requirements(self):
        data = load_templates()
        bones = [b["name"] for b in next(t for t in data["rig_templates"] if t["id"] == "standard_humanoid_18")["bones"]]
        actions = {a["id"]: a for a in data["actions"]}
        self.assertEqual(len(actions), len(data["actions"]))
        for key in ("idle", "walk", "run", "attack", "ranged_attack", "hit", "death", "gather", "build"):
            action = actions[key]
            with self.subTest(key=key):
                rig = {"has_skin": True, "joint_names": bones}
                self.assertEqual(batch.action_blocker(action, rig, {"hand.R": {}}), ("", ""))
                self.assertEqual(batch.action_blocker(action, {"has_skin": True, "joint_names": ["other"]}, {})[0], "missing_joint")
                for track in action["tracks"]:
                    self.assertEqual(len(track["frames"]), len(track["rotation_euler_deg"]))
                    self.assertEqual(sorted(set(track["frames"])), track["frames"])
        self.assertEqual(batch.action_blocker(actions["attack"], rig, {})[0], "action_equipment_missing")
        self.assertEqual(batch.action_blocker({"name": "empty"}, rig, {})[0], "missing_tracks")
