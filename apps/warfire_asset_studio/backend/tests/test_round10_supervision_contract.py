from __future__ import annotations

import copy
import unittest

from tests.test_round10_topology_contract import _standard_record
from warfire_asset_studio.rest_contract import (
    apply_bone_operation,
    apply_rest_edits,
    record_to_bone_map,
    refresh_record_hashes,
    validate_rest_record,
)
from warfire_asset_studio.templates import load_templates, validate_template_document


class Round10SupervisionContractTests(unittest.TestCase):
    def test_estimated_provenance_and_tail_source_are_signed_and_typed(self) -> None:
        record = _standard_record()
        for field, value in (
            ("estimated", True),
            ("provenance", "legacy_glb_inferred"),
        ):
            mutated = copy.deepcopy(record)
            mutated[field] = value
            errors = validate_rest_record(mutated)
            self.assertTrue(any("signature_mismatch" in item for item in errors), (field, errors))
        mutated = copy.deepcopy(record)
        first_name = sorted(mutated["bones"])[0]
        mutated["bones"][first_name]["tail_source"] = "importer_inferred"
        self.assertTrue(any("signature_mismatch" in item for item in validate_rest_record(mutated)))

        bad_type = copy.deepcopy(record)
        bad_type["estimated"] = "false"
        self.assertTrue(validate_rest_record(bad_type, check_signature=False))
        bad_source = copy.deepcopy(record)
        bad_source["bones"][first_name]["tail_source"] = "magic"
        self.assertTrue(validate_rest_record(bad_source, check_signature=False))
        inconsistent = copy.deepcopy(record)
        inconsistent["estimated"] = False
        inconsistent["bones"][first_name]["tail_source"] = "importer_inferred"
        refresh_record_hashes(inconsistent)
        self.assertTrue(any("inferred_tail_source" in item or "estimated" in item for item in validate_rest_record(inconsistent)))

    def test_non_root_root_connection_and_invalid_apply_result_are_rejected(self) -> None:
        record = _standard_record()
        broken = copy.deepcopy(record)
        broken["bones"]["forearm.R"]["parent_connection"] = {"type": "root"}
        refresh_record_hashes(broken)
        errors = validate_rest_record(broken)
        self.assertTrue(errors)
        self.assertTrue(any("root" in item for item in errors), errors)

        # A zero-length bone result must not be silently returned by the public edit API.
        tail_joint = record["bones"]["hand.R"]["tail_joint"]
        head_joint = record["bones"]["hand.R"]["head_joint"]
        target = list(record["joints"][head_joint])
        with self.assertRaises(ValueError):
            apply_bone_operation(record, {"op": "set_bone_tail", "bone": "hand.R", "tail": target})

    def test_joint_topology_rejects_unknown_keys_and_offset_without_anchor(self) -> None:
        document = load_templates()
        template = next(item for item in document["rig_templates"] if item["id"] == "standard_humanoid_18")
        mutated = copy.deepcopy(document)
        target = next(item for item in mutated["rig_templates"] if item["id"] == "standard_humanoid_18")
        target["joint_topology"]["unknown_key"] = True
        with self.assertRaises(Exception):
            validate_template_document(mutated)

        mutated = copy.deepcopy(document)
        target = next(item for item in mutated["rig_templates"] if item["id"] == "standard_humanoid_18")
        del target["joint_topology"]["connections"]["thigh.L"]["anchor"]
        with self.assertRaises(Exception):
            validate_template_document(mutated)

    def test_bone_edit_cache_key_changes_with_template(self) -> None:
        from warfire_asset_studio.pipeline import make_cache_key

        base = {
            "coordinate_space": "gltf_yup_world",
            "edits": [{"bone": "hand.R", "tail": [0.0, 1.0, 0.0]}],
            "weight_policy": "preserve",
            "locked_regions": [],
            "template_id": "standard_humanoid_18",
            "template_fingerprint": "template-hash-a",
        }
        first = make_cache_key("bone_edit", "a" * 64, base, parent_version="v0001")
        changed_id = make_cache_key("bone_edit", "a" * 64, {**base, "template_id": "other_template"}, parent_version="v0001")
        changed_hash = make_cache_key("bone_edit", "a" * 64, {**base, "template_fingerprint": "template-hash-b"}, parent_version="v0001")
        self.assertNotEqual(first, changed_id)
        self.assertNotEqual(first, changed_hash)

    def test_mirror_uses_fixed_axis_and_copies_large_subtree_offsets(self) -> None:
        record = _standard_record()
        moved = apply_bone_operation(record, {
            "op": "move_bone_subtree",
            "bone": "upper_arm.L",
            "delta_m": [0.1, 0.0, 0.0],
        })
        mirrored = apply_bone_operation(moved, {
            "op": "mirror_subtree",
            "source_root": "upper_arm.L",
            "target_root": "upper_arm.R",
        })
        self.assertAlmostEqual(mirrored["bones"]["upper_arm.R"]["head"][0], -0.344, places=5)
        self.assertAlmostEqual(mirrored["bones"]["hand.R"]["tail"][0], -1.1, places=5)
        self.assertEqual(validate_rest_record(mirrored), [])

    def test_connection_specific_fields_inferred_provenance_and_actual_map_are_strict(self) -> None:
        record = _standard_record()
        # shared/root/detached must not carry offset-only fields even if re-signed.
        for bone_name, connection in (
            ("hips", {"type": "root", "local_offset": [0.0, 0.0, 0.0]}),
            (
                "spine",
                {
                    "type": "shared",
                    "anchor": "tail",
                    "anchor_joint": record["bones"]["hips"]["tail_joint"],
                    "local_offset": [0.0, 0.0, 0.0],
                },
            ),
            (
                "thigh.L",
                {
                    "type": "detached",
                    "anchor": "head",
                    "anchor_joint": record["bones"]["hips"]["head_joint"],
                    "local_offset": [0.0, 0.0, 0.0],
                },
            ),
        ):
            mutated = copy.deepcopy(record)
            mutated["bones"][bone_name]["parent_connection"] = connection
            refresh_record_hashes(mutated)
            errors = validate_rest_record(mutated, check_signature=False)
            self.assertTrue(any("forbids_fields" in item or "不得" in item for item in errors), (bone_name, errors))

        inferred_false = copy.deepcopy(record)
        inferred_false["estimated"] = False
        inferred_false["provenance"] = "legacy_glb_inferred"
        for item in inferred_false["bones"].values():
            item["tail_source"] = "authored"
        refresh_record_hashes(inferred_false)
        errors = validate_rest_record(inferred_false, check_signature=False)
        self.assertTrue(any("provenance" in item and "estimated" in item for item in errors), errors)

        # Partial actual maps must fail coverage, not silently validate only entries present.
        heads = {
            name: list(record["joints"][item["head_joint"]])
            for name, item in record["bones"].items()
        }
        parents = {name: item.get("parent") for name, item in record["bones"].items()}
        heads.pop("hips")
        parents.pop("hips")
        errors = validate_rest_record(record, actual_heads=heads, actual_parents=parents)
        self.assertTrue(any("actual_heads_missing_record_bones" in item for item in errors), errors)
        self.assertTrue(any("actual_parents_missing_record_bones" in item for item in errors), errors)

        # transform_axes must actually be applied rather than ignored.
        with_axes = copy.deepcopy(record)
        with_axes["bones"]["hips"]["axes"] = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        refresh_record_hashes(with_axes)
        self.assertEqual(validate_rest_record(with_axes), [])
        transformed = record_to_bone_map(
            with_axes,
            transform_axes=lambda axes: [
                [-float(axes[0][0]), -float(axes[0][1]), -float(axes[0][2])],
                list(axes[1]),
                list(axes[2]),
            ],
        )
        self.assertEqual(transformed["hips"]["axes"][0], [-1.0, 0.0, 0.0])

    def test_joint_offset_metadata_is_refreshed_after_apply(self) -> None:
        record = _standard_record()
        before = copy.deepcopy(record["bones"]["thigh.L"]["parent_connection"]["local_offset"])
        thigh = record["bones"]["thigh.L"]
        new_head = [float(thigh["head"][0]) + 0.05, float(thigh["head"][1]), float(thigh["head"][2])]
        moved = apply_rest_edits(record, [{"bone": "thigh.L", "head": new_head}])
        after = moved["bones"]["thigh.L"]["parent_connection"]["local_offset"]
        self.assertNotEqual(before, after)
        self.assertEqual(validate_rest_record(moved), [])


if __name__ == "__main__":
    unittest.main()
