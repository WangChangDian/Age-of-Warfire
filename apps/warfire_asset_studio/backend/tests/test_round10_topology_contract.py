from __future__ import annotations

import json
import math
import unittest
from copy import deepcopy
from pathlib import Path

from warfire_asset_studio.rest_contract import (
    apply_bone_operation,
    build_rest_record,
    record_sha256,
    validate_rest_record,
)


REPO = Path(__file__).resolve().parents[4]
TEMPLATES = REPO / "apps" / "warfire_asset_studio" / "resources" / "templates.json"


def _dist(a, b):
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def _template_rows(reverse: bool = False) -> list[dict]:
    document = json.loads(TEMPLATES.read_text(encoding="utf-8"))
    template = next(item for item in document["rig_templates"] if item["id"] == "standard_humanoid_18")
    hints = (template.get("joint_topology") or {}).get("connections") or {}
    source = list(template["bones"])
    if reverse:
        source = list(reversed(source))
    rows = []
    for bone in source:
        rows.append({
            "name": bone["name"],
            "parent": bone.get("parent"),
            "head": [bone["head"][0], bone["head"][2], -bone["head"][1]],
            "tail": [bone["tail"][0], bone["tail"][2], -bone["tail"][1]],
            "connection_hint": hints.get(bone["name"]),
        })
    return rows


def _standard_record() -> dict:
    return build_rest_record(
        _template_rows(),
        armature_name="WAS_TemplateArmature",
        template_id="standard_humanoid_18",
        template_version="1.0.0",
        provenance="contract_test",
        estimated=False,
    )


class Round10TopologyContractTests(unittest.TestCase):
    def test_standard_topology_has_shared_and_offset_connections(self) -> None:
        record = _standard_record()
        self.assertEqual(validate_rest_record(record), [])
        bones = record["bones"]
        self.assertEqual(bones["spine"]["head_joint"], bones["hips"]["tail_joint"])
        self.assertEqual(bones["neck"]["head_joint"], bones["spine"]["tail_joint"])
        self.assertEqual(bones["clavicle.L"]["head_joint"], bones["spine"]["tail_joint"])
        self.assertEqual(bones["clavicle.R"]["head_joint"], bones["spine"]["tail_joint"])
        self.assertEqual(bones["thigh.L"]["parent_connection"]["type"], "offset")
        self.assertEqual(bones["thigh.R"]["parent_connection"]["type"], "offset")
        self.assertNotEqual(bones["thigh.L"]["head_joint"], bones["hips"]["tail_joint"])
        self.assertAlmostEqual(
            _dist(record["joints"][bones["thigh.L"]["head_joint"]], record["joints"][bones["thigh.R"]["head_joint"]]),
            0.314,
            places=5,
        )

    def test_move_joint_moves_all_branches_atomically(self) -> None:
        record = _standard_record()
        joint = record["bones"]["neck"]["head_joint"]
        target = [float(v) for v in record["joints"][joint]]
        target[0] += 0.1
        target[1] += 0.2
        target[2] -= 0.3
        before = {name: deepcopy(record["bones"][name]["tail"]) for name in ("spine", "neck", "clavicle.L", "clavicle.R")}
        result = apply_bone_operation(record, {"op": "move_joint", "joint": joint, "delta_m": [0.1, 0.2, -0.3]})
        for name in ("neck", "clavicle.L", "clavicle.R"):
            self.assertEqual(result["bones"][name]["head"], [round(v, 6) for v in target])
        self.assertEqual(result["bones"]["spine"]["tail"], [round(v, 6) for v in target])
        self.assertEqual(result["bones"]["neck"]["tail"], before["neck"])
        self.assertEqual(result["bones"]["clavicle.L"]["tail"], before["clavicle.L"])
        self.assertLessEqual(_dist(result["bones"]["spine"]["tail"], result["bones"]["neck"]["head"]), 1e-6)
        self.assertLessEqual(_dist(result["bones"]["clavicle.L"]["head"], result["bones"]["clavicle.R"]["head"]), 1e-6)

    def test_move_bone_segment_translates_both_ends_and_offset_branches(self) -> None:
        record = _standard_record()
        delta = [0.1, 0.0, 0.0]
        result = apply_bone_operation(record, {"op": "move_bone_segment", "bone": "hips", "delta_m": delta})
        for endpoint in ("head", "tail"):
            expected = [round(record["bones"]["hips"][endpoint][i] + delta[i], 6) for i in range(3)]
            self.assertEqual(result["bones"]["hips"][endpoint], expected)
        self.assertLessEqual(_dist(result["bones"]["hips"]["tail"], result["bones"]["spine"]["head"]), 0.0001)
        self.assertGreaterEqual(_dist(record["bones"]["thigh.L"]["head"], result["bones"]["thigh.L"]["head"]), 0.099)
        self.assertGreaterEqual(_dist(record["bones"]["thigh.L"]["tail"], result["bones"]["thigh.L"]["tail"]), 0.099)
        old_width = _dist(record["bones"]["thigh.L"]["head"], record["bones"]["thigh.R"]["head"])
        new_width = _dist(result["bones"]["thigh.L"]["head"], result["bones"]["thigh.R"]["head"])
        self.assertLessEqual(abs(old_width - new_width), 0.0001)

    def test_offset_child_edit_does_not_move_unrelated_parent(self) -> None:
        record = _standard_record()
        result = apply_bone_operation(record, {"op": "set_bone_tail", "bone": "thigh.L", "tail": [0.12, 0.42, 0.12]})
        self.assertEqual(result["bones"]["thigh.L"]["tail"], [0.12, 0.42, 0.12])
        for name in ("hips", "spine", "thigh.R"):
            self.assertEqual(result["bones"][name]["head"], record["bones"][name]["head"], name)
            self.assertEqual(result["bones"][name]["tail"], record["bones"][name]["tail"], name)
        self.assertEqual(result["bones"]["shin.L"]["head"], [0.12, 0.42, 0.12])
        self.assertEqual(result["bones"]["shin.L"]["tail"], record["bones"]["shin.L"]["tail"])
        self.assertEqual(result["bones"]["thigh.L"]["parent_connection"]["type"], "offset")

    def test_topology_tolerance_0_1mm_is_not_a_3mm_guess(self) -> None:
        base = {
            "armature_name": "tolerance_test",
            "template_id": "tolerance",
            "template_version": "1",
            "provenance": "test",
        }
        detached = build_rest_record(
            [
                {"name": "parent", "parent": None, "head": [0, 0, 0], "tail": [0, 1, 0]},
                {"name": "child", "parent": "parent", "head": [0, 0.9995, 0], "tail": [0, 1.5, 0]},
            ],
            **base,
        )
        self.assertEqual(detached["bones"]["child"]["parent_connection"]["type"], "detached")
        result = apply_bone_operation(detached, {"op": "set_bone_tail", "bone": "parent", "tail": [0, 1.1, 0]})
        self.assertEqual(result["bones"]["child"]["head"], [0, 0.9995, 0])

        shared = build_rest_record(
            [
                {"name": "parent", "parent": None, "head": [0, 0, 0], "tail": [0, 1, 0]},
                {"name": "child", "parent": "parent", "head": [0, 1.00005, 0], "tail": [0, 1.5, 0]},
            ],
            **base,
        )
        self.assertEqual(shared["bones"]["child"]["parent_connection"]["type"], "shared")
        moved = apply_bone_operation(shared, {"op": "set_bone_tail", "bone": "parent", "tail": [0, 1.1, 0]})
        self.assertEqual(moved["bones"]["child"]["head"], [0, 1.1, 0])

    def test_conflicting_shared_joint_input_is_rejected(self) -> None:
        record = _standard_record()
        # Direct low-level edits conflicting at the same shared joint must fail.
        from warfire_asset_studio.rest_contract import apply_rest_edits
        with self.assertRaises(ValueError):
            apply_rest_edits(
                record,
                [
                    {"bone": "neck", "head": [0.1, 0.2, 0.3]},
                    {"bone": "spine", "tail": [0.2, 0.2, 0.3]},
                ],
            )

    def test_mirror_subtree_copies_complete_chain(self) -> None:
        record = _standard_record()
        changed = apply_bone_operation(record, {"op": "move_joint", "joint": record["bones"]["forearm.L"]["tail_joint"], "delta_m": [0.03, 0.02, -0.01]})
        changed = apply_bone_operation(changed, {"op": "move_joint", "joint": changed["bones"]["hand.L"]["tail_joint"], "delta_m": [0.04, 0.0, 0.02]})
        mirrored = apply_bone_operation(changed, {"op": "mirror_subtree", "source_root": "upper_arm.L", "target_root": "upper_arm.R"})
        for left_name, right_name in (("upper_arm.L", "upper_arm.R"), ("forearm.L", "forearm.R"), ("hand.L", "hand.R")):
            for endpoint in ("head", "tail"):
                left = changed["bones"][left_name][endpoint]
                right = mirrored["bones"][right_name][endpoint]
                self.assertAlmostEqual(right[0], -left[0], places=6)
                self.assertAlmostEqual(right[1], left[1], places=6)
                self.assertAlmostEqual(right[2], left[2], places=6)
        self.assertEqual(validate_rest_record(mirrored), [])

    def test_record_build_is_order_and_hash_deterministic(self) -> None:
        record = _standard_record()
        rebuilt = build_rest_record(
            _template_rows(reverse=True),
            armature_name="different_armature_name",
            template_id="standard_humanoid_18",
            template_version="1.0.0",
            provenance="contract_test",
            estimated=False,
        )
        self.assertEqual(record["signature"], rebuilt["signature"])
        self.assertEqual(record["topology_hash"], rebuilt["topology_hash"])


if __name__ == "__main__":
    unittest.main()
