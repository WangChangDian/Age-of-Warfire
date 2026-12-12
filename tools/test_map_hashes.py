#!/usr/bin/env python3
"""Determinism and separation tests for the map hash contract."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from compute_map_hashes import compute_map_hashes

ROOT = Path(__file__).resolve().parents[1]
CORE_MAP = ROOT / "game/godot/data/content_packs/core.base/content/maps/warfire_crossroads"
GRAND_FRONTIER_MAP = ROOT / "game/godot/data/content_packs/core.base/content/maps/warfire_grand_frontier"


class MapHashTests(unittest.TestCase):
    def test_core_map_hashes_are_stable(self) -> None:
        first = compute_map_hashes(CORE_MAP)
        second = compute_map_hashes(CORE_MAP)
        self.assertEqual(first, second)
        self.assertEqual(
            first["logical_map_hash"],
            "4ce9d0a13c6a3e74275a7a1c7e77c3c554c4018246fbd8187dd33502d37e30fe",
        )
        self.assertEqual(
            first["presentation_hash"],
            "e186917d5374300c3700d916f5dd371cf6e13337b870cf6e06f5393a34923979",
        )
        self.assertEqual(
            first["map_root_hash"],
            "91408f62744f8eae1c1d28fd485470676eb53c7e5dd322dd44cfd2f959df0a3a",
        )

    def test_grand_frontier_hashes_are_stable(self) -> None:
        result = compute_map_hashes(GRAND_FRONTIER_MAP)
        self.assertEqual(result["logical_map_hash"], "13c44f5ab765881cca2cea871f60c8d90e32c81cb8d19f05db0915fc9b6716c1")
        self.assertEqual(result["presentation_hash"], "ba8b799c6351c1e2c67cdcb62949323de0159c14395a3adfb6f52a8a1bf94014")
        self.assertEqual(result["map_root_hash"], "cadff128263440dee2240a5ab933cf755c9467e0481d31f011d3ce75e4a0b216")

    def test_presentation_change_does_not_change_logical_hash(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            map_root = self._make_pack(Path(directory))
            before = compute_map_hashes(map_root)
            map_path = map_root / "map.json"
            definition = json.loads(map_path.read_text(encoding="utf-8"))
            definition["environment_profile_id"] = "environment.night"
            map_path.write_text(json.dumps(definition, ensure_ascii=False), encoding="utf-8")
            after = compute_map_hashes(map_root)
            self.assertEqual(before["logical_map_hash"], after["logical_map_hash"])
            self.assertNotEqual(before["presentation_hash"], after["presentation_hash"])
            self.assertNotEqual(before["map_root_hash"], after["map_root_hash"])

    def test_blocker_change_changes_logical_hash(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            map_root = self._make_pack(Path(directory))
            before = compute_map_hashes(map_root)
            blockers_path = map_root.parent.parent.parent / "content/maps/test/blockers.json"
            blockers = json.loads(blockers_path.read_text(encoding="utf-8"))
            blockers["values"][0][0] = 1
            blockers_path.write_text(json.dumps(blockers), encoding="utf-8")
            after = compute_map_hashes(map_root)
            self.assertNotEqual(before["logical_map_hash"], after["logical_map_hash"])
            self.assertEqual(before["presentation_hash"], after["presentation_hash"])

    def test_unclassified_field_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            map_root = self._make_pack(Path(directory))
            map_path = map_root / "map.json"
            definition = json.loads(map_path.read_text(encoding="utf-8"))
            definition["future_unclassified_field"] = True
            map_path.write_text(json.dumps(definition), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unclassified MapDefinition"):
                compute_map_hashes(map_root)

    def _make_pack(self, root: Path) -> Path:
        map_root = root / "content/maps/test"
        map_root.mkdir(parents=True)
        definition = {
            "id": "map.test",
            "schema_version": 1,
            "content_version": "1.0.0",
            "name_key": "map.test.name",
            "description_key": "map.test.description",
            "projection": {"type": "ISOMETRIC_2_1", "cell_world_size": [128, 64], "origin": [0, 0]},
            "size_cells": [4, 4],
            "biome_id": "biome.test",
            "decoration_seed": 1,
            "terrain_layers": [],
            "navigation": {
                "blocker_ref": "content/maps/test/blockers.json",
                "cost_ref": "content/maps/test/move_cost.json",
            },
            "building_zones": [],
            "player_spawns": [],
            "resource_nodes": [],
            "decorations": [],
            "environment_profile_id": "environment.day",
            "balance_profile_id": "balance.test",
            "metadata": {"author": "test"},
        }
        (map_root / "map.json").write_text(json.dumps(definition), encoding="utf-8")
        (map_root / "blockers.json").write_text(
            json.dumps({"size_cells": [4, 4], "values": [[0, 0, 0, 0] for _ in range(4)]}),
            encoding="utf-8",
        )
        (map_root / "move_cost.json").write_text(
            json.dumps({"size_cells": [4, 4], "values": [[1, 1, 1, 1] for _ in range(4)]}),
            encoding="utf-8",
        )
        return map_root


if __name__ == "__main__":
    unittest.main()
