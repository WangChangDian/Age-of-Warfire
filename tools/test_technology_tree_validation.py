#!/usr/bin/env python3
"""Negative and positive tests for technology tree graph validation."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_content_pack import (  # noqa: E402
    validate_age_and_technology_graphs,
    validate_technology_tree_definition,
)


def base_definitions() -> dict[str, dict[str, object]]:
    return {
        "age.1": {"id": "age.1", "tier": 1, "prerequisite_age_id": None},
        "age.2": {"id": "age.2", "tier": 2, "prerequisite_age_id": "age.1"},
        "tech.test.tool": {"id": "tech.test.tool", "age_id": "age.1", "prerequisite_ids": []},
        "building.test.barracks": {"id": "building.test.barracks"},
    }


def valid_tree() -> dict[str, object]:
    return {
        "id": "technology_tree.test",
        "root_node_ids": ["technology_node.test.age1"],
        "nodes": [
            {
                "id": "technology_node.test.age1",
                "age_id": "age.1",
                "technology_ids": ["tech.test.tool"],
                "required_technology_ids": [],
                "required_building_ids": [],
                "next_node_ids": ["technology_node.test.age2"],
            },
            {
                "id": "technology_node.test.age2",
                "age_id": "age.2",
                "technology_ids": [],
                "required_technology_ids": ["tech.test.tool"],
                "required_building_ids": ["building.test.barracks"],
                "next_node_ids": [],
            },
        ],
    }


class TechnologyTreeValidationTests(unittest.TestCase):
    def test_valid_tree_passes(self) -> None:
        definitions = base_definitions()
        tree = valid_tree()
        self.assertEqual(validate_technology_tree_definition("technology_tree.test", tree, definitions), [])
        self.assertEqual(validate_age_and_technology_graphs(definitions), [])

    def test_cycle_is_rejected(self) -> None:
        definitions = base_definitions()
        tree = valid_tree()
        tree["nodes"][1]["next_node_ids"] = ["technology_node.test.age1"]
        errors = validate_technology_tree_definition("technology_tree.test", tree, definitions)
        self.assertTrue(any("cycle detected" in error for error in errors), errors)

    def test_technology_age_mismatch_is_rejected(self) -> None:
        definitions = base_definitions()
        tree = valid_tree()
        tree["nodes"][1]["technology_ids"] = ["tech.test.tool"]
        errors = validate_technology_tree_definition("technology_tree.test", tree, definitions)
        self.assertTrue(any("belongs to age.1 not age.2" in error for error in errors), errors)

    def test_required_technology_must_be_earlier(self) -> None:
        definitions = base_definitions()
        tree = valid_tree()
        tree["nodes"][1]["required_technology_ids"] = ["tech.test.other"]
        definitions["tech.test.other"] = {"id": "tech.test.other", "age_id": "age.2", "prerequisite_ids": []}
        tree["nodes"][1]["technology_ids"] = ["tech.test.other"]
        errors = validate_technology_tree_definition("technology_tree.test", tree, definitions)
        self.assertTrue(any("must belong to an earlier age" in error for error in errors), errors)

    def test_technology_prerequisite_cycle_is_rejected(self) -> None:
        definitions = base_definitions()
        definitions["tech.test.a"] = {"id": "tech.test.a", "age_id": "age.1", "prerequisite_ids": ["tech.test.b"]}
        definitions["tech.test.b"] = {"id": "tech.test.b", "age_id": "age.1", "prerequisite_ids": ["tech.test.a"]}
        errors = validate_age_and_technology_graphs(definitions)
        self.assertTrue(any("technology prerequisite cycle" in error for error in errors), errors)

    def test_unreachable_node_is_rejected(self) -> None:
        definitions = base_definitions()
        tree = valid_tree()
        isolated = copy.deepcopy(tree["nodes"][1])
        isolated["id"] = "technology_node.test.unreachable"
        tree["nodes"].append(isolated)
        errors = validate_technology_tree_definition("technology_tree.test", tree, definitions)
        self.assertTrue(any("unreachable from root" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
