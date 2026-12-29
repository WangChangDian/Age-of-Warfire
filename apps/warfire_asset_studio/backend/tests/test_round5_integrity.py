from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import struct
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import GlbDocument, inspect_glb, read_glb, sha256_file
from warfire_asset_studio.godot_verify import verify_glb

REPO = Path(__file__).resolve().parents[4]
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
GODOT = "/Applications/Godot.app/Contents/MacOS/Godot"
WHITE_MESH = Path(os.environ.get("WAS_R5_WHITE_MESH") or "/Users/wangchangdian/Downloads/埃及模型/战士/white_mesh.glb")
WHITE_MESH_SHA = "22699fb85c9fa0d73fc97c8bddc0f9bed98b0a2cae813a76c23ec31179af1291"
TEXTURED_MESH_SHA = "31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8"
TOKEN = "round5-integrity-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _pack(doc: dict, blob: bytes) -> bytes:
    encoded = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    binary = bytes(blob) + b"\x00" * ((4 - len(blob) % 4) % 4)
    chunks = struct.pack("<I4s", len(encoded), b"JSON") + encoded
    chunks += struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def _rewrite_accessor(doc: dict, blob: bytearray, accessor_index: int, rows: list[tuple]) -> None:
    parser = GlbDocument(doc, bytes(blob))
    acc, fmt, _size, count_comp, count, stride, start = parser._accessor_layout(accessor_index)
    if len(rows) != count:
        raise AssertionError((len(rows), count))
    pack_fmt = "<" + fmt * count_comp
    for index, row in enumerate(rows):
        if len(row) != count_comp:
            raise AssertionError((row, count_comp))
        struct.pack_into(pack_fmt, blob, start + index * stride, *row)


def _indices(blob: bytes, doc: dict, accessor_index: int) -> list[tuple]:
    return GlbDocument(doc, blob).accessor(accessor_index)


def _write_variant(root: Path, name: str, doc: dict, blob: bytes) -> Path:
    path = root / f"{name}.glb"
    path.write_bytes(_pack(doc, blob))
    return path


class Round5SkinAndUvTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r5_integrity_")
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _rig_base(self) -> tuple[dict, bytearray, GlbDocument]:
        _raw, raw_doc, blob, _chunks = read_glb(BASELINE / "blender_rig.glb")
        doc = copy.deepcopy(raw_doc)
        return doc, bytearray(blob), GlbDocument(doc, blob)

    def _attrs(self, doc: dict) -> dict:
        return doc["meshes"][0]["primitives"][0]["attributes"]

    def _check_failure(self, path: Path, *needles: str) -> dict:
        report = inspect_glb(path)
        self.assertFalse(report["ok"], report.get("checks"))
        rig = report.get("rig") or {}
        rig_check = next(item for item in report.get("checks", []) if item.get("id") == "rig")
        self.assertEqual(rig_check["status"], "fail", rig_check)
        self.assertFalse(rig.get("has_skin"), rig)
        text = "\n".join(str(value) for value in report.get("errors", []))
        for needle in needles:
            self.assertIn(needle, text)
        return report

    def test_skin_weights_must_be_present_finite_bounded_normalized_and_locally_bound(self) -> None:
        doc, blob, parser = self._rig_base()
        attrs = self._attrs(doc)
        weights_index = attrs["WEIGHTS_0"]
        joints_index = attrs["JOINTS_0"]
        weight_count = len(parser.accessor(weights_index))

        missing_doc = copy.deepcopy(doc)
        missing_attrs = self._attrs(missing_doc)
        missing_attrs.pop("JOINTS_0")
        missing_attrs.pop("WEIGHTS_0")
        missing = _write_variant(self.root, "weights_absent", missing_doc, bytes(blob))
        self._check_failure(missing, "nodes[2]", "mesh[0]", "primitive[0]", "JOINTS_0", "WEIGHTS_0")

        negative_blob = bytearray(blob)
        rows = [(-0.25, 1.25, 0.0, 0.0)] * weight_count
        _rewrite_accessor(doc, negative_blob, weights_index, rows)
        joint_type = doc["accessors"][joints_index]["componentType"]
        invalid_joints = (1, 0, 0, 0) if joint_type == 5123 else (1, 0, 0, 0)
        _rewrite_accessor(doc, negative_blob, joints_index, [invalid_joints] * weight_count)
        negative = _write_variant(self.root, "negative_weights", doc, bytes(negative_blob))
        self._check_failure(negative, "nodes[2]", "mesh[0]", "primitive[0]", "vertex 0", "-0.25", "1.25")

        detached_doc = copy.deepcopy(doc)
        for node in detached_doc["nodes"]:
            node.pop("skin", None)
        detached = _write_variant(self.root, "skin_detached", detached_doc, bytes(blob))
        self._check_failure(detached, "skin_detached", "nodes[2]", "mesh[0]")

        cross_doc = copy.deepcopy(doc)
        cross_doc["skins"].append(copy.deepcopy(cross_doc["skins"][0]))
        cross_blob = bytearray(blob)
        cross_weights = [(1.0, 0.0, 0.0, 0.0)] * weight_count
        _rewrite_accessor(cross_doc, cross_blob, weights_index, cross_weights)
        _rewrite_accessor(cross_doc, cross_blob, joints_index, [(2, 0, 0, 0)] * weight_count)
        cross = _write_variant(self.root, "second_skin_cross_reference", cross_doc, bytes(cross_blob))
        self._check_failure(cross, "nodes[2]", "skins[0]", "vertex 0", "JOINTS_0[0]=2", "2")

    def test_skin_valid_controls_remain_accepted(self) -> None:
        controls = [
            BASELINE / "blender_rig.glb",
            REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb",
            BASELINE / "static.glb",
        ]
        for path in controls:
            name = path.name
            with self.subTest(name=name):
                report = inspect_glb(path)
                self.assertTrue(report["ok"], report.get("errors") or report.get("checks"))
                if name == "blender_rig.glb":
                    self.assertTrue(report["rig"]["has_skin"])
                    self.assertEqual(report["rig"]["unweighted_vertices"], 0)

    def test_textured_materials_require_each_referenced_uv_set(self) -> None:
        for name, mutation in (("uv_missing", "remove"), ("uv_wrong_set", "texcoord_1")):
            with self.subTest(name=name):
                _raw, raw_doc, blob, _chunks = read_glb(BASELINE / "static.glb")
                doc = copy.deepcopy(raw_doc)
                attrs = self._attrs(doc)
                if mutation == "remove":
                    attrs.pop("TEXCOORD_0", None)
                    needles = ("mesh[0]", "primitive[0]", "material[0]", "texCoord=0", "TEXCOORD_0")
                else:
                    doc["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["texCoord"] = 1
                    needles = ("mesh[0]", "primitive[0]", "material[0]", "texCoord=1", "TEXCOORD_1")
                path = _write_variant(self.root, name, doc, blob)
                report = inspect_glb(path)
                self.assertFalse(report["ok"], report.get("checks"))
                text = "\n".join(str(item) for item in report.get("errors", []))
                for needle in needles:
                    self.assertIn(needle, text)
                uv_check = next((item for item in report.get("checks", []) if item.get("id") == "uv"), None)
                self.assertIsNotNone(uv_check, report.get("checks"))
                self.assertEqual(uv_check["status"], "fail")

        _raw, raw_doc, blob, _chunks = read_glb(BASELINE / "blender_rig.glb")
        doc = copy.deepcopy(raw_doc)
        self._attrs(doc).pop("TEXCOORD_0", None)
        report = inspect_glb(_write_variant(self.root, "rig_uv_missing", doc, blob))
        self.assertFalse(report["ok"])
        self.assertTrue(any("TEXCOORD_0" in str(error) for error in report.get("errors", [])), report.get("errors"))

    def test_texture_transform_texcoord_and_untextured_default_material(self) -> None:
        _raw, raw_doc, blob, _chunks = read_glb(BASELINE / "static.glb")
        transform = copy.deepcopy(raw_doc)
        info = transform["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]
        info["extensions"] = {"KHR_texture_transform": {"scale": [1.0, 1.0], "texCoord": 1}}
        report = inspect_glb(_write_variant(self.root, "texture_transform_set1", transform, blob))
        self.assertFalse(report["ok"])
        self.assertTrue(any("texCoord=1" in str(error) and "TEXCOORD_1" in str(error) for error in report.get("errors", [])), report.get("errors"))

        white = copy.deepcopy(raw_doc)
        self._attrs(white).pop("TEXCOORD_0", None)
        white["meshes"][0]["primitives"][0].pop("material", None)
        white.pop("materials", None)
        white.pop("textures", None)
        white.pop("images", None)
        white_path = _write_variant(self.root, "constant_untextured", white, blob)
        report = inspect_glb(white_path)
        self.assertTrue(report["ok"], report.get("errors") or report.get("checks"))
        self.assertTrue(report.get("materials", {}).get("default_material_used"))
        self.assertEqual(report["rig"]["has_skin"], False)

    def test_user_white_mesh_admitted_with_visible_topology_warnings(self) -> None:
        path = WHITE_MESH
        self.assertTrue(path.is_file(), f"缺少用户 white_mesh.glb，请设置 WAS_R5_WHITE_MESH: {path}")
        before = sha256_file(path)
        self.assertEqual(before, WHITE_MESH_SHA)
        report = inspect_glb(path)
        self.assertTrue(report["ok"], report.get("errors") or report.get("checks"))
        self.assertEqual(report["summary"]["material_count"], 0)
        self.assertTrue(report["materials"].get("default_material_used"))
        self.assertEqual(report["topology"]["boundary_edges"], 3)
        self.assertEqual(report["topology"]["degenerate_triangles"], 3)
        mesh_check = next(item for item in report["checks"] if item["id"] == "mesh_integrity")
        self.assertEqual(mesh_check["status"], "warn")
        self.assertIn("边界边 3", mesh_check["detail"])
        self.assertIn("退化面 3", mesh_check["detail"])
        self.assertEqual(sha256_file(path), before)

    def test_invalid_skin_and_uv_payloads_are_rejected_before_versions_are_created(self) -> None:
        doc, blob, parser = self._rig_base()
        attrs = self._attrs(doc)
        weights_index = attrs["WEIGHTS_0"]
        count = len(parser.accessor(weights_index))
        negative_blob = bytearray(blob)
        _rewrite_accessor(doc, negative_blob, weights_index, [(-0.25, 1.25, 0.0, 0.0)] * count)
        missing_doc = copy.deepcopy(doc)
        self._attrs(missing_doc).pop("JOINTS_0")
        self._attrs(missing_doc).pop("WEIGHTS_0")
        _raw, static_doc, static_blob, _ = read_glb(BASELINE / "static.glb")
        uv_doc = copy.deepcopy(static_doc)
        self._attrs(uv_doc).pop("TEXCOORD_0")
        cases = [
            ("negative_weights", doc, bytes(negative_blob), "humanoid"),
            ("weights_absent", missing_doc, bytes(blob), "humanoid"),
            ("uv_missing", uv_doc, static_blob, "building"),
        ]
        settings = load_settings(repo_root=REPO, workspace_root=self.root / "import_workspace", api_token=TOKEN)
        with TestClient(create_app(settings)) as client:
            for name, payload_doc, payload_blob, kind in cases:
                with self.subTest(name=name):
                    response = client.post(
                        "/api/assets/import",
                        params={"filename": f"{name}.glb", "name": name, "kind": kind},
                        headers=AUTH,
                        content=_pack(payload_doc, payload_blob),
                    )
                    self.assertEqual(response.status_code, 400, response.text)
                    assets = client.get("/api/assets", headers=AUTH).json()
                    self.assertFalse(any(item.get("name") == name for item in assets), assets)


class Round5DeformationGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r5_deform_gate_")
        self.root = Path(self.temp.name)
        _raw, self.base_doc, self.base_blob, _chunks = read_glb(BASELINE / "blender_rig.glb")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _verify(self, path: Path, action: str = "bend") -> dict:
        return verify_glb(
            godot_path=GODOT, glb_path=path, out_dir=self.root / f"out_{path.stem}",
            mode="rig", expected_bones=2, expected_action=action,
            require_bend=False, expected_actions=[action], timeout=90,
        )

    def _all_root(self) -> tuple[dict, bytearray]:
        doc = copy.deepcopy(self.base_doc)
        blob = bytearray(self.base_blob)
        attrs = doc["meshes"][0]["primitives"][0]["attributes"]
        count = len(GlbDocument(doc, bytes(blob)).accessor(attrs["WEIGHTS_0"]))
        _rewrite_accessor(doc, blob, attrs["WEIGHTS_0"], [(1.0, 0.0, 0.0, 0.0)] * count)
        _rewrite_accessor(doc, blob, attrs["JOINTS_0"], [(0, 0, 0, 0)] * count)
        return doc, blob

    def test_control_bend_passes_but_all_root_zero_deformation_is_rejected(self) -> None:
        control = self._verify(BASELINE / "blender_rig.glb")
        self.assertTrue(control["ok"], control.get("errors"))
        result = control["godot_result"]
        checks = result.get("deformation_checks") or {}
        self.assertGreater(float(checks["bend"]["max_deformation_m"]), 0.01, checks)

        doc, blob = self._all_root()
        all_root = self._verify(_write_variant(self.root, "all_root", doc, bytes(blob)))
        self.assertFalse(all_root["ok"], all_root)
        errors = "；".join(str(item) for item in all_root.get("errors", []))
        self.assertIn("bend", errors)
        self.assertIn("形变", errors)
        evidence = all_root["godot_result"].get("deformation_checks", {}).get("bend", {})
        self.assertEqual(float(evidence.get("max_deformation_m", -1)), 0.0)
        self.assertEqual(float(evidence.get("max_raw_displacement_m", -1)), 0.0)

    def test_midpoint_returning_to_rest_still_passes_when_peak_frames_deform(self) -> None:
        doc = copy.deepcopy(self.base_doc)
        blob = bytearray(self.base_blob)
        output_index = doc["animations"][0]["samplers"][4]["output"]
        rotation = _indices(bytes(blob), doc, output_index)
        self.assertEqual(len(rotation), 13)
        rotation[6] = (0.0, 0.0, 0.0, 1.0)
        _rewrite_accessor(doc, blob, output_index, rotation)
        report = self._verify(_write_variant(self.root, "midpoint_rest", doc, bytes(blob)))
        self.assertTrue(report["ok"], report.get("errors"))
        evidence = report["godot_result"]["deformation_checks"]["bend"]
        self.assertGreater(float(evidence["max_deformation_m"]), 0.01)

    def test_pure_root_motion_and_named_rigid_wheel_do_not_false_reject(self) -> None:
        doc, blob = self._all_root()
        sampler_tip = doc["animations"][0]["samplers"][4]["output"]
        sampler_base = doc["animations"][0]["samplers"][1]["output"]
        bend_rotation = _indices(bytes(blob), doc, sampler_tip)
        peak = bend_rotation[6]
        _rewrite_accessor(doc, blob, sampler_tip, [(0.0, 0.0, 0.0, 1.0)] * len(bend_rotation))
        # A pure root clip may rotate only the root; the entire mesh moves as a
        # rigid body while every non-root local pose stays at rest.
        _rewrite_accessor(doc, blob, sampler_base, [(0.0, 0.0, 0.0, 1.0), peak])
        root_path = _write_variant(self.root, "pure_root_motion", doc, bytes(blob))
        root_report = self._verify(root_path)
        self.assertTrue(root_report["ok"], root_report.get("errors"))
        root_evidence = root_report["godot_result"]["deformation_checks"]["bend"]
        self.assertLess(float(root_evidence["max_deformation_m"]), 0.00001)
        self.assertGreater(float(root_evidence["max_raw_displacement_m"]), 0.01)

        wheel_doc, wheel_blob = self._all_root()
        attrs = wheel_doc["meshes"][0]["primitives"][0]["attributes"]
        count = len(GlbDocument(wheel_doc, bytes(wheel_blob)).accessor(attrs["WEIGHTS_0"]))
        _rewrite_accessor(wheel_doc, wheel_blob, attrs["JOINTS_0"], [(1, 0, 0, 0)] * count)
        wheel_doc["animations"][0]["name"] = "wheel_roll"
        wheel_report = self._verify(_write_variant(self.root, "rigid_wheel", wheel_doc, bytes(wheel_blob)), action="wheel_roll")
        self.assertTrue(wheel_report["ok"], wheel_report.get("errors"))
        wheel_evidence = wheel_report["godot_result"]["deformation_checks"]["wheel_roll"]
        self.assertFalse(wheel_evidence["deform_required"])

    def test_all_root_is_rejected_by_real_rig_job_before_publish(self) -> None:
        doc, blob = self._all_root()
        raw = _pack(doc, bytes(blob))
        settings = load_settings(
            repo_root=REPO, workspace_root=self.root / "pipeline_workspace", api_token=TOKEN,
            blender_path="/Applications/Blender.app/Contents/MacOS/Blender", godot_path=GODOT,
        )
        with TestClient(create_app(settings)) as client:
            imported = client.post(
                "/api/assets/import",
                params={"filename": "all_root.glb", "name": "all_root pipeline", "kind": "humanoid"},
                headers=AUTH, content=raw,
            )
            self.assertEqual(imported.status_code, 200, imported.text)
            asset_id = imported.json()["asset"]["id"]
            created = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": {}},
            )
            self.assertEqual(created.status_code, 200, created.text)
            job_id = created.json()["id"]
            deadline = time.monotonic() + 90
            job = {}
            while time.monotonic() < deadline:
                job = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
                if job.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
                    break
                time.sleep(0.25)
            self.assertEqual(job.get("state"), "failed", job)
            self.assertIn("bend", str(job.get("error_message") or ""))
            self.assertIn("形变", str(job.get("error_message") or ""))
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual([item["version"] for item in detail["versions"]], ["v0001"])
            self.assertEqual(detail.get("latest_version"), "v0001")
            self.assertFalse((settings.workspace_root / "published" / asset_id / "current.json").exists())


if __name__ == "__main__":
    unittest.main()
