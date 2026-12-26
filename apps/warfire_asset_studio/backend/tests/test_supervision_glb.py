from __future__ import annotations

import copy
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb
from warfire_asset_studio.importer import ImportRejected, import_glb_bytes


REPO = Path(__file__).resolve().parents[4]


def _json_chunk(document: object, *, ensure_ascii: bool = False) -> bytes:
    encoded = json.dumps(document, ensure_ascii=ensure_ascii, separators=(",", ":")).encode("utf-8")
    return encoded + b" " * ((4 - len(encoded) % 4) % 4)


def _glb_bytes(document: object, blob: bytes = b"") -> bytes:
    json_bytes = _json_chunk(document)
    binary = blob + b"\x00" * ((4 - len(blob) % 4) % 4)
    chunks = struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
    if binary:
        chunks += struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def _triangle_document(indices: tuple[int, int, int] = (0, 1, 2)) -> tuple[dict, bytes]:
    positions = ((0.0, 0.4, 0.0), (1.0, 0.4, 0.5), (0.0, 2.4, 1.0))
    normals = ((0.0, 0.0, 1.0),) * 3
    position_blob = b"".join(struct.pack("<3f", *position) for position in positions)
    normal_blob = b"".join(struct.pack("<3f", *normal) for normal in normals)
    index_blob = struct.pack("<3H", *indices)
    blob = position_blob + normal_blob + index_blob
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "Triangle", "mesh": 0}],
        "meshes": [{
            "name": "Triangle",
            "primitives": [{
                "attributes": {"POSITION": 0, "NORMAL": 1},
                "indices": 2,
                "material": 0,
            }],
        }],
        "materials": [{"name": "Default"}],
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(position_blob), "target": 34962},
            {"buffer": 0, "byteOffset": len(position_blob), "byteLength": len(normal_blob), "target": 34962},
            {"buffer": 0, "byteOffset": len(position_blob) + len(normal_blob), "byteLength": len(index_blob), "target": 34963},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5123, "count": 3, "type": "SCALAR"},
        ],
    }
    return doc, blob


def _box_document(nodes: list[dict], scene_nodes: list[int]) -> tuple[dict, bytes]:
    positions = (
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 2.0, 0.0), (0.0, 2.0, 0.0),
        (0.0, 0.0, 3.0), (1.0, 0.0, 3.0), (1.0, 2.0, 3.0), (0.0, 2.0, 3.0),
    )
    indices = (
        0, 2, 1, 0, 3, 2,
        4, 5, 6, 4, 6, 7,
        0, 1, 5, 0, 5, 4,
        3, 7, 6, 3, 6, 2,
        0, 4, 7, 0, 7, 3,
        1, 2, 6, 1, 6, 5,
    )
    position_blob = b"".join(struct.pack("<3f", *position) for position in positions)
    normal_blob = b"".join(struct.pack("<3f", 0.0, 1.0, 0.0) for _ in positions)
    index_blob = struct.pack(f"<{len(indices)}H", *indices)
    blob = position_blob + normal_blob + index_blob
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": scene_nodes}],
        "nodes": nodes,
        "meshes": [{
            "name": "Box",
            "primitives": [{
                "attributes": {"POSITION": 0, "NORMAL": 1},
                "indices": 2,
                "material": 0,
            }],
        }],
        "materials": [{"name": "Default"}],
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(position_blob), "target": 34962},
            {"buffer": 0, "byteOffset": len(position_blob), "byteLength": len(normal_blob), "target": 34962},
            {"buffer": 0, "byteOffset": len(position_blob) + len(normal_blob), "byteLength": len(index_blob), "target": 34963},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(positions), "type": "VEC3"},
            {"bufferView": 1, "componentType": 5126, "count": len(positions), "type": "VEC3"},
            {"bufferView": 2, "componentType": 5123, "count": len(indices), "type": "SCALAR"},
        ],
    }
    return doc, blob


class GlbSupervisionTests(unittest.TestCase):
    def inspect_document(self, doc: object, blob: bytes = b"") -> dict:
        with tempfile.TemporaryDirectory(prefix="was_glb_supervision_") as tmp:
            path = Path(tmp) / "candidate.glb"
            path.write_bytes(_glb_bytes(doc, blob))
            return inspect_glb(path)

    def assert_close_list(self, actual: list[float], expected: list[float]) -> None:
        self.assertEqual(len(actual), len(expected))
        for left, right in zip(actual, expected):
            self.assertAlmostEqual(left, right, places=6)

    def test_root_scale_half_updates_height_and_ground_y(self) -> None:
        doc, blob = _triangle_document()
        baseline = self.inspect_document(doc, blob)
        self.assertTrue(baseline["ok"], baseline["errors"])
        self.assertAlmostEqual(baseline["bounds"]["height"], 2.0, places=6)
        self.assertAlmostEqual(baseline["bounds"]["ground_y"], 0.4, places=6)

        doc["nodes"][0]["scale"] = [0.5, 0.5, 0.5]
        scaled = self.inspect_document(doc, blob)
        self.assertTrue(scaled["ok"], scaled["errors"])
        self.assertAlmostEqual(scaled["bounds"]["height"], 1.0, places=6)
        self.assertAlmostEqual(scaled["bounds"]["ground_y"], 0.2, places=6)
        self.assert_close_list(scaled["bounds"]["size"], [0.5, 1.0, 0.5])

    def test_nested_nonuniform_trs_is_composed_into_bounds(self) -> None:
        nodes = [
            {
                "name": "Parent",
                "children": [1],
                "translation": [10.0, 2.0, 0.0],
                "scale": [2.0, 0.5, 4.0],
            },
            {
                "name": "ChildMesh",
                "mesh": 0,
                "translation": [1.0, -2.0, 3.0],
                "scale": [0.25, 3.0, 0.5],
            },
        ]
        doc, blob = _box_document(nodes, [0])
        report = self.inspect_document(doc, blob)
        self.assertTrue(report["ok"], report["errors"])
        self.assert_close_list(report["bounds"]["min"], [12.0, 1.0, 12.0])
        self.assert_close_list(report["bounds"]["max"], [12.5, 4.0, 18.0])
        self.assert_close_list(report["bounds"]["size"], [0.5, 3.0, 6.0])
        self.assertAlmostEqual(report["bounds"]["height"], 3.0, places=6)
        self.assertAlmostEqual(report["bounds"]["ground_y"], 1.0, places=6)

    def test_column_major_matrix_and_child_trs_are_applied(self) -> None:
        # Column-major matrix = translation (5, 7, 9) * RotZ(90deg) * scale(2, 3, 1).
        matrix = [
            0.0, 2.0, 0.0, 0.0,
            -3.0, 0.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            5.0, 7.0, 9.0, 1.0,
        ]
        nodes = [
            {"name": "MatrixParent", "children": [1], "matrix": matrix},
            {"name": "ChildMesh", "mesh": 0, "translation": [1.0, 0.0, 0.0], "scale": [0.5, 1.0, 0.5]},
        ]
        doc, blob = _box_document(nodes, [0])
        report = self.inspect_document(doc, blob)
        self.assertTrue(report["ok"], report["errors"])
        self.assert_close_list(report["bounds"]["min"], [-1.0, 9.0, 9.0])
        self.assert_close_list(report["bounds"]["max"], [5.0, 10.0, 10.5])
        self.assert_close_list(report["bounds"]["size"], [6.0, 1.0, 1.5])
        self.assertAlmostEqual(report["bounds"]["height"], 1.0, places=6)
        self.assertAlmostEqual(report["bounds"]["ground_y"], 9.0, places=6)

    def test_image_buffer_view_out_of_range_returns_structured_failure(self) -> None:
        doc, blob = _triangle_document()
        doc["images"] = [{"name": "BrokenImage", "mimeType": "image/png", "bufferView": 999}]
        report = self.inspect_document(doc, blob)
        self.assertFalse(report["ok"])
        self.assertTrue(any("bufferView" in error for error in report["errors"]))
        self.assertTrue(any(check["id"] == "resources_integrity" and check["status"] == "fail" for check in report["checks"]))

    def test_invalid_vertex_index_fails_without_exception(self) -> None:
        doc, blob = _triangle_document(indices=(0, 1, 99))
        report = self.inspect_document(doc, blob)
        self.assertFalse(report["ok"])
        self.assertEqual(report["topology"]["invalid_indices"], 1)
        self.assertTrue(any("非法顶点索引" in error for error in report["errors"]))
        self.assertTrue(any(check["id"] == "mesh_integrity" and check["status"] == "fail" for check in report["checks"]))

    def test_untrusted_json_indices_lengths_and_types_never_escape(self) -> None:
        base_doc, base_blob = _triangle_document()
        malformed: list[tuple[str, object, bytes, str]] = []

        doc = copy.deepcopy(base_doc)
        doc["nodes"] = "not-an-array"
        malformed.append(("container_type", doc, base_blob, "nodes 必须是数组"))

        doc = copy.deepcopy(base_doc)
        doc["accessors"][0]["count"] = "many"
        malformed.append(("accessor_count_type", doc, base_blob, "必须为整数"))

        doc = copy.deepcopy(base_doc)
        doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"] = 404
        malformed.append(("accessor_index_range", doc, base_blob, "索引越界"))

        doc = copy.deepcopy(base_doc)
        doc["bufferViews"][0]["byteLength"] = 10_000_000
        malformed.append(("buffer_view_length", doc, base_blob, "超出"))

        doc = copy.deepcopy(base_doc)
        doc["nodes"][0]["scale"] = [0.5, 0.5]
        malformed.append(("transform_type", doc, base_blob, "scale 必须为长度 3"))

        doc = copy.deepcopy(base_doc)
        doc["nodes"][0]["children"] = [0]
        malformed.append(("node_cycle", doc, base_blob, "循环"))

        for label, doc, blob, expected in malformed:
            with self.subTest(label=label):
                report = self.inspect_document(doc, blob)
                self.assertIsInstance(report, dict)
                self.assertFalse(report["ok"])
                self.assertIsInstance(report["checks"], list)
                self.assertTrue(any(expected in error or any(expected in str(check.get("detail", "")) for check in report["checks"]) for error in report["errors"]))

    def test_truncated_binary_and_non_object_json_return_reports(self) -> None:
        with tempfile.TemporaryDirectory(prefix="was_glb_bad_binary_") as tmp:
            directory = Path(tmp)
            truncated = directory / "truncated.glb"
            truncated.write_bytes(b"glTF\x02\x00")
            report = inspect_glb(truncated)
            self.assertFalse(report["ok"])
            self.assertTrue(report["errors"])
            self.assertEqual(report["checks"][0]["id"], "file_integrity")

            array_json = directory / "array.glb"
            array_json.write_bytes(_glb_bytes([], b""))
            report = inspect_glb(array_json)
            self.assertFalse(report["ok"])
            self.assertTrue(any("顶层必须是对象" in error for error in report["errors"]))

    def test_importer_wraps_malformed_glb_as_import_rejected_with_report(self) -> None:
        doc, blob = _triangle_document()
        doc["images"] = [{"bufferView": 999}]
        raw = _glb_bytes(doc, blob)
        with tempfile.TemporaryDirectory(prefix="was_glb_import_") as tmp:
            settings = load_settings(
                repo_root=REPO,
                workspace_root=Path(tmp) / "workspace",
                api_token="test-token",
                blender_path="",
                godot_path="",
            )
            with self.assertRaises(ImportRejected) as raised:
                import_glb_bytes(settings, raw, filename="broken.glb", kind="unit")
        exc = raised.exception
        self.assertIn("GLB 检查未通过", str(exc))
        self.assertRegex(str(exc), r"[\u4e00-\u9fff]")
        self.assertIsInstance(exc.report, dict)
        self.assertFalse(exc.report["ok"])
        self.assertTrue(exc.report["errors"])
        self.assertTrue(exc.report["checks"])

    def test_importer_wraps_unexpected_inspector_error_as_import_rejected(self) -> None:
        doc, blob = _triangle_document()
        raw = _glb_bytes(doc, blob)
        with tempfile.TemporaryDirectory(prefix="was_glb_import_error_") as tmp:
            settings = load_settings(
                repo_root=REPO,
                workspace_root=Path(tmp) / "workspace",
                api_token="test-token",
                blender_path="",
                godot_path="",
            )
            with patch("warfire_asset_studio.importer.inspect_glb", side_effect=RuntimeError("boom")):
                with self.assertRaises(ImportRejected) as raised:
                    import_glb_bytes(settings, raw, filename="crash.glb", kind="unit")
        self.assertIn("GLB 检查未通过", str(raised.exception))
        self.assertFalse(raised.exception.report["ok"])
        self.assertTrue(any("检查器异常" in error for error in raised.exception.report["errors"]))


if __name__ == "__main__":
    unittest.main()
