from __future__ import annotations

import copy
import json
import struct
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from warfire_asset_studio import pipeline
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import GlbDocument, inspect_glb, read_glb, sha256_file

REPO = Path(__file__).resolve().parents[4]
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
BLENDER_RIG = BASELINE / "blender_rig.glb"
TOKEN = "round6-skin-sets-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _pack(doc: dict, blob: bytes) -> bytes:
    encoded = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    binary = bytes(blob) + b"\x00" * ((4 - len(blob) % 4) % 4)
    chunks = struct.pack("<I4s", len(encoded), b"JSON") + encoded
    chunks += struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def _append_accessor(
    doc: dict,
    blob: bytearray,
    *,
    type_name: str,
    component_type: int,
    rows: list[tuple],
    normalized: bool = False,
) -> int:
    fmt = {5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}[component_type]
    payload = b"".join(struct.pack("<" + fmt * len(row), *row) for row in rows)
    while len(blob) % 4:
        blob.append(0)
    offset = len(blob)
    blob.extend(payload)
    doc["buffers"][0]["byteLength"] = len(blob)
    view_index = len(doc.setdefault("bufferViews", []))
    doc["bufferViews"].append({
        "buffer": 0, "byteOffset": offset, "byteLength": len(payload), "target": 34962,
    })
    accessor_index = len(doc.setdefault("accessors", []))
    accessor = {
        "bufferView": view_index,
        "componentType": component_type,
        "count": len(rows),
        "type": type_name,
    }
    if normalized:
        accessor["normalized"] = True
    doc["accessors"].append(accessor)
    return accessor_index


def _rewrite_accessor(doc: dict, blob: bytearray, accessor_index: int, rows: list[tuple]) -> None:
    parser = GlbDocument(doc, bytes(blob))
    _acc, fmt, _size, count_comp, count, stride, start = parser._accessor_layout(accessor_index)
    if len(rows) != count:
        raise AssertionError((len(rows), count))
    pack_fmt = "<" + fmt * count_comp
    for index, row in enumerate(rows):
        if len(row) != count_comp:
            raise AssertionError((row, count_comp))
        struct.pack_into(pack_fmt, blob, start + index * stride, *row)


class Round6ExtraSkinInfluenceSetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r6_skin_sets_")
        self.root = Path(self.temp.name)
        _raw, raw_doc, blob, _chunks = read_glb(BLENDER_RIG)
        self.doc = copy.deepcopy(raw_doc)
        self.blob = bytearray(blob)
        self.attrs = self.doc["meshes"][0]["primitives"][0]["attributes"]
        self.vertex_count = len(GlbDocument(self.doc, bytes(self.blob)).accessor(self.attrs["WEIGHTS_0"]))
        self.original_sha = sha256_file(BLENDER_RIG)

    def tearDown(self) -> None:
        self.temp.cleanup()
        self.assertEqual(sha256_file(BLENDER_RIG), self.original_sha)

    def _variant(self, name: str, *, doc: dict | None = None, blob: bytes | bytearray | None = None) -> tuple[Path, bytes]:
        raw = _pack(doc or self.doc, bytes(self.blob if blob is None else blob))
        path = self.root / f"{name}.glb"
        path.write_bytes(raw)
        return path, raw

    def _assert_rejected(self, path: Path, *needles: str) -> dict:
        report = inspect_glb(path)
        self.assertFalse(report["ok"], report.get("errors") or report.get("checks"))
        rig = report.get("rig") or {}
        self.assertFalse(rig.get("has_skin"), rig)
        rig_check = next(item for item in report.get("checks", []) if item.get("id") == "rig")
        self.assertEqual(rig_check["status"], "fail", rig_check)
        errors = "\n".join(str(item) for item in report.get("errors", []))
        for needle in needles:
            self.assertIn(needle, errors)
        return report

    def _assert_import_rejected(self, path: Path, raw: bytes) -> None:
        settings = load_settings(repo_root=REPO, workspace_root=self.root / "workspace", api_token=TOKEN)
        with TestClient(create_app(settings)) as client:
            response = client.post(
                "/api/assets/import",
                params={"filename": path.name, "name": path.stem, "kind": "humanoid"},
                headers=AUTH,
                content=raw,
            )
            self.assertEqual(response.status_code, 400, response.text)
            assets = client.get("/api/assets", headers=AUTH).json()
            self.assertEqual(assets, [])
            self.assertFalse((settings.workspace_root / "published").exists() and any((settings.workspace_root / "published").rglob("current.json")))

    def test_duplicate_second_set_sum_2_is_rejected_before_import_or_version_creation(self) -> None:
        self.attrs["JOINTS_1"] = self.attrs["JOINTS_0"]
        self.attrs["WEIGHTS_1"] = self.attrs["WEIGHTS_0"]
        path, raw = self._variant("duplicate_weight_sum_2")
        report = self._assert_rejected(
            path,
            "multiple_skin_influence_sets_unsupported",
            "mesh[0]", "primitive[0]", "JOINTS_1", "WEIGHTS_1", "vertex 0", "2.0",
        )
        rig = report["rig"]
        self.assertEqual(rig["rule_version"], "skin-binding-v3")
        self.assertEqual(rig["influence_set_count"], 2, rig)
        self.assertEqual(rig["unsupported_influence_set_count"], 1, rig)
        self.assertEqual(rig["skinned_primitive_count"], 0, rig)
        self.assertGreater(rig["invalid_weight_rows"], 0, rig)
        self.assertAlmostEqual(rig["max_weight_error"], 1.0, places=6)
        self._assert_import_rejected(path, raw)

    def test_invalid_joint_255_in_second_set_is_rejected_and_counted(self) -> None:
        self.attrs["WEIGHTS_1"] = self.attrs["WEIGHTS_0"]
        self.attrs["JOINTS_1"] = _append_accessor(
            self.doc, self.blob, type_name="VEC4", component_type=5121,
            rows=[(255, 0, 0, 0)] * self.vertex_count,
        )
        path, raw = self._variant("invalid_joint_index_in_set_1")
        report = self._assert_rejected(
            path,
            "multiple_skin_influence_sets_unsupported",
            "mesh[0]", "primitive[0]", "vertex 0", "JOINTS_1", "JOINTS_1[0]=255", "超出局部关节范围 0..1",
        )
        self.assertGreaterEqual(report["rig"]["invalid_joint_references"], self.vertex_count, report["rig"])
        self.assertEqual(report["rig"]["skinned_primitive_count"], 0, report["rig"])
        self._assert_import_rejected(path, raw)

    def test_unpaired_joints_1_or_weights_1_is_explicitly_rejected(self) -> None:
        for present, missing, accessor_kind in (
            ("JOINTS_1", "WEIGHTS_1", "joints"),
            ("WEIGHTS_1", "JOINTS_1", "weights"),
        ):
            with self.subTest(present=present):
                doc = copy.deepcopy(self.doc)
                blob = bytearray(self.blob)
                attrs = doc["meshes"][0]["primitives"][0]["attributes"]
                if accessor_kind == "joints":
                    attrs[present] = _append_accessor(doc, blob, type_name="VEC4", component_type=5121, rows=[(0, 0, 0, 0)] * self.vertex_count)
                else:
                    attrs[present] = _append_accessor(doc, blob, type_name="VEC4", component_type=5126, rows=[(1.0, 0.0, 0.0, 0.0)] * self.vertex_count)
                path, _raw = self._variant(f"only_{present.lower()}", doc=doc, blob=blob)
                self._assert_rejected(path, "multiple_skin_influence_sets_unsupported", present, "mesh[0]", "primitive[0]", "缺少", missing)

    def test_malformed_weights_1_type_count_nonfinite_range_and_sum_are_all_rejected(self) -> None:
        cases: list[tuple[str, int, str, list[tuple], bool]] = [
            ("wrong_type_vec3", 5126, "VEC3", [(1.0, 0.0, 0.0)] * self.vertex_count, False),
            ("count_mismatch", 5126, "VEC4", [(1.0, 0.0, 0.0, 0.0)] * (self.vertex_count - 1), False),
            ("unnormalized_integer", 5121, "VEC4", [(255, 0, 0, 0)] * self.vertex_count, False),
            ("nan", 5126, "VEC4", [(float("nan"), 0.0, 0.0, 0.0)] * self.vertex_count, False),
            ("inf", 5126, "VEC4", [(float("inf"), 0.0, 0.0, 0.0)] * self.vertex_count, False),
            ("negative", 5126, "VEC4", [(-0.25, 1.25, 0.0, 0.0)] * self.vertex_count, False),
            ("greater_than_one", 5126, "VEC4", [(2.0, 0.0, 0.0, 0.0)] * self.vertex_count, False),
            ("bad_row_sum", 5126, "VEC4", [(0.5, 0.0, 0.0, 0.0)] * self.vertex_count, False),
        ]
        for name, component_type, type_name, rows, normalized in cases:
            with self.subTest(name=name):
                doc = copy.deepcopy(self.doc)
                blob = bytearray(self.blob)
                attrs = doc["meshes"][0]["primitives"][0]["attributes"]
                attrs["JOINTS_1"] = _append_accessor(doc, blob, type_name="VEC4", component_type=5121, rows=[(0, 0, 0, 0)] * self.vertex_count)
                attrs["WEIGHTS_1"] = _append_accessor(
                    doc, blob, type_name=type_name, component_type=component_type, rows=rows, normalized=normalized,
                )
                path, _raw = self._variant(name, doc=doc, blob=blob)
                report = self._assert_rejected(path, "multiple_skin_influence_sets_unsupported", "WEIGHTS_1", "mesh[0]", "primitive[0]")
                rig = report["rig"]
                if name == "wrong_type_vec3":
                    self.assertIn("VEC4", "\n".join(report["errors"]))
                elif name == "count_mismatch":
                    self.assertIn("数量", "\n".join(report["errors"]))
                elif name == "unnormalized_integer":
                    self.assertIn("normalized", "\n".join(report["errors"]))
                if name in {"nan", "inf", "negative", "greater_than_one"}:
                    self.assertGreater(rig["invalid_weight_components"], 0, rig)
                    self.assertGreater(rig["invalid_weight_rows"], 0, rig)
                if name == "bad_row_sum":
                    self.assertEqual(rig["invalid_weight_components"], 0, rig)
                    self.assertGreater(rig["invalid_weight_rows"], 0, rig)

    def test_malformed_joints_1_type_count_component_and_normalized_are_rejected(self) -> None:
        cases: list[tuple[str, str, int, list[tuple], bool, str]] = [
            ("joints_wrong_type_vec3", "VEC3", 5121, [(0, 0, 0)] * self.vertex_count, False, "VEC4"),
            ("joints_count_mismatch", "VEC4", 5121, [(0, 0, 0, 0)] * (self.vertex_count - 1), False, "数量"),
            ("joints_signed_component", "VEC4", 5122, [(0, 0, 0, 0)] * self.vertex_count, False, "无符号"),
            ("joints_normalized_unsigned_byte", "VEC4", 5121, [(0, 0, 0, 0)] * self.vertex_count, True, "normalized"),
        ]
        for name, type_name, component_type, rows, normalized, needle in cases:
            with self.subTest(name=name):
                doc = copy.deepcopy(self.doc)
                blob = bytearray(self.blob)
                attrs = doc["meshes"][0]["primitives"][0]["attributes"]
                attrs["WEIGHTS_1"] = attrs["WEIGHTS_0"]
                attrs["JOINTS_1"] = _append_accessor(
                    doc, blob, type_name=type_name, component_type=component_type, rows=rows, normalized=normalized,
                )
                path, _raw = self._variant(name, doc=doc, blob=blob)
                report = self._assert_rejected(
                    path, "multiple_skin_influence_sets_unsupported", "JOINTS_1", "mesh[0]", "primitive[0]", needle,
                )
                self.assertEqual(report["rig"]["skinned_primitive_count"], 0, report["rig"])

    def test_duplicate_nonzero_joint_reference_across_sets_is_reported(self) -> None:
        doc = copy.deepcopy(self.doc)
        blob = bytearray(self.blob)
        attrs = doc["meshes"][0]["primitives"][0]["attributes"]
        _rewrite_accessor(doc, blob, attrs["WEIGHTS_0"], [(0.5, 0.0, 0.0, 0.0)] * self.vertex_count)
        _rewrite_accessor(doc, blob, attrs["JOINTS_0"], [(0, 0, 0, 0)] * self.vertex_count)
        attrs["WEIGHTS_1"] = _append_accessor(
            doc, blob, type_name="VEC4", component_type=5126,
            rows=[(0.5, 0.0, 0.0, 0.0)] * self.vertex_count,
        )
        attrs["JOINTS_1"] = _append_accessor(
            doc, blob, type_name="VEC4", component_type=5121,
            rows=[(0, 0, 0, 0)] * self.vertex_count,
        )
        path, raw = self._variant("duplicate_nonzero_joint", doc=doc, blob=blob)
        report = self._assert_rejected(
            path,
            "multiple_skin_influence_sets_unsupported",
            "duplicate_nonzero_joint_reference",
            "JOINTS_0[0]", "JOINTS_1[0]", "vertex 0", "局部关节 0",
        )
        rig = report["rig"]
        self.assertEqual(rig["duplicate_joint_references"], self.vertex_count, rig)
        self.assertEqual(rig["invalid_joint_references"], 0, rig)
        self.assertEqual(rig["invalid_weight_rows"], 0, rig)
        self.assertEqual(rig["skinned_primitive_count"], 0, rig)
        self._assert_import_rejected(path, raw)

    def test_even_a_well_formed_extra_set_is_explicitly_unsupported(self) -> None:
        # A semantically well-formed two-set stream: 0.5 weight on joint 1 in
        # set 0 plus 0.5 weight on joint 0 in set 1 (total 1.0, unique nonzero
        # joints, valid local indices).  Scheme A still rejects it explicitly
        # because the rest of the pipeline only consumes four influences.
        doc = copy.deepcopy(self.doc)
        blob = bytearray(self.blob)
        attrs = doc["meshes"][0]["primitives"][0]["attributes"]
        _rewrite_accessor(doc, blob, attrs["WEIGHTS_0"], [(0.5, 0.0, 0.0, 0.0)] * self.vertex_count)
        _rewrite_accessor(doc, blob, attrs["JOINTS_0"], [(1, 0, 0, 0)] * self.vertex_count)
        attrs["WEIGHTS_1"] = _append_accessor(
            doc, blob, type_name="VEC4", component_type=5126,
            rows=[(0.5, 0.0, 0.0, 0.0)] * self.vertex_count,
        )
        attrs["JOINTS_1"] = _append_accessor(
            doc, blob, type_name="VEC4", component_type=5121,
            rows=[(0, 0, 0, 0)] * self.vertex_count,
        )
        path, raw = self._variant("well_formed_extra_still_unsupported", doc=doc, blob=blob)
        report = self._assert_rejected(
            path, "multiple_skin_influence_sets_unsupported", "JOINTS_1", "WEIGHTS_1", "mesh[0]", "primitive[0]",
        )
        rig = report["rig"]
        self.assertEqual(rig["invalid_weight_rows"], 0, rig)
        self.assertEqual(rig["invalid_weight_components"], 0, rig)
        self.assertEqual(rig["invalid_joint_references"], 0, rig)
        self.assertEqual(rig["duplicate_joint_references"], 0, rig)
        self.assertLessEqual(rig["max_weight_error"], 1e-4, rig)
        self.assertEqual(rig["skinned_primitive_count"], 0, rig)
        self._assert_import_rejected(path, raw)

    def test_single_set_controls_remain_accepted_and_toolchain_cache_version_is_bumped(self) -> None:
        controls = [BLENDER_RIG, REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb", BASELINE / "static.glb"]
        for path in controls:
            with self.subTest(name=path.name):
                report = inspect_glb(path)
                self.assertTrue(report["ok"], report.get("errors") or report.get("checks"))
                rig = report["rig"]
                self.assertEqual(rig["rule_version"], "skin-binding-v3")
                if path.name == "static.glb":
                    self.assertFalse(rig["has_skin"])
                    self.assertEqual(rig["influence_set_count"], 0)
                else:
                    self.assertTrue(rig["has_skin"])
                    self.assertEqual(rig["influence_set_count"], 1)
                    self.assertEqual(rig["unsupported_influence_set_count"], 0)
                    self.assertEqual(rig["duplicate_joint_references"], 0)
        # R8 bumps the toolchain cache namespace again; the current signature
        # must invalidate every older r6/r5 derived cache.
        self.assertTrue(pipeline.TOOLCHAIN_SIGNATURE.endswith("-r7"), pipeline.TOOLCHAIN_SIGNATURE)


if __name__ == "__main__":
    unittest.main()
