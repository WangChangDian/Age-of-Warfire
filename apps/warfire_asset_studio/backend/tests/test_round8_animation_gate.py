from __future__ import annotations

import copy
import json
import math
import os
import struct
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import pipeline
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import GlbDocument, inspect_glb, read_glb, sha256_file
from warfire_asset_studio.godot_verify import verify_glb
from warfire_asset_studio.templates import template_by_id

REPO = Path(__file__).resolve().parents[4]
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
EXAMPLES = REPO / "WarfireAssetStudio" / "examples"
BLENDER_RIG = BASELINE / "blender_rig.glb"
MANNEQUIN_RIG = EXAMPLES / "mannequin_rig.glb"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round8-animation-gate-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _pack(doc: dict, blob: bytes) -> bytes:
    encoded = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    binary = bytes(blob) + b"\x00" * ((4 - len(blob) % 4) % 4)
    chunks = struct.pack("<I4s", len(encoded), b"JSON") + encoded
    chunks += struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def _append_accessor(doc: dict, blob: bytearray, *, type_name: str, component_type: int, rows: list[tuple]) -> int:
    fmt = {5121: "B", 5123: "H", 5126: "f"}[component_type]
    payload = b"".join(struct.pack("<" + fmt * len(row), *row) for row in rows)
    while len(blob) % 4:
        blob.append(0)
    offset = len(blob)
    blob.extend(payload)
    doc["buffers"][0]["byteLength"] = len(blob)
    view_index = len(doc.setdefault("bufferViews", []))
    doc["bufferViews"].append({"buffer": 0, "byteOffset": offset, "byteLength": len(payload), "target": 34962})
    accessor_index = len(doc.setdefault("accessors", []))
    doc["accessors"].append({
        "bufferView": view_index, "componentType": component_type,
        "count": len(rows), "type": type_name,
    })
    return accessor_index


def _rewrite_accessor(doc: dict, blob: bytearray, accessor_index: int, rows: list[tuple]) -> None:
    parser = GlbDocument(doc, bytes(blob))
    _acc, fmt, _size, count_comp, count, stride, start = parser._accessor_layout(accessor_index)
    if len(rows) != count:
        raise AssertionError((len(rows), count))
    pack_fmt = "<" + fmt * count_comp
    for index, row in enumerate(rows):
        struct.pack_into(pack_fmt, blob, start + index * stride, *row)


def _fresh(path: Path) -> tuple[dict, bytearray]:
    _raw, doc, blob, _chunks = read_glb(path)
    return copy.deepcopy(doc), bytearray(blob)


def _channel_sampler(doc: dict, action: dict, node_name: str, path: str) -> tuple[int, int]:
    node_index = next(i for i, node in enumerate(doc["nodes"]) if node.get("name") == node_name)
    for channel_index, channel in enumerate(action["channels"]):
        if channel["target"].get("node") == node_index and channel["target"].get("path") == path:
            return channel_index, int(channel["sampler"])
    raise KeyError((node_name, path))


def _constant_action(doc: dict, blob: bytearray, source_action: dict, name: str) -> dict:
    bad = copy.deepcopy(source_action)
    bad["name"] = name
    replaced: dict[int, int] = {}
    for sampler in bad.get("samplers", []):
        output_index = int(sampler["output"])
        if output_index not in replaced:
            accessor = doc["accessors"][output_index]
            # Build a fresh parser per sampler: _append_accessor mutates both
            # the JSON buffer length and the BIN chunk inside the loop.
            parser = GlbDocument(doc, bytes(blob))
            rows = parser.accessor(output_index)
            first = tuple(rows[0])
            replaced[output_index] = _append_accessor(
                doc, blob, type_name=str(accessor["type"]),
                component_type=int(accessor["componentType"]),
                rows=[first] * len(rows),
            )
        sampler["output"] = replaced[output_index]
    return bad


def _all_root_weights(doc: dict, blob: bytearray) -> None:
    attrs = doc["meshes"][0]["primitives"][0]["attributes"]
    count = len(GlbDocument(doc, bytes(blob)).accessor(attrs["WEIGHTS_0"]))
    _rewrite_accessor(doc, blob, attrs["WEIGHTS_0"], [(1.0, 0.0, 0.0, 0.0)] * count)
    _rewrite_accessor(doc, blob, attrs["JOINTS_0"], [(0, 0, 0, 0)] * count)


class _Round8AnimationBase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r8_gate_")
        self.root = Path(self.temp.name)
        self.variants = self.root / "variants"
        self.variants.mkdir()
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO, workspace_root=self.workspace, api_token=TOKEN,
            blender_path=BLENDER, godot_path=GODOT,
        )
        self._verify_index = 0
        self.original_sha = sha256_file(BLENDER_RIG)

    def tearDown(self) -> None:
        self.temp.cleanup()
        self.assertEqual(sha256_file(BLENDER_RIG), self.original_sha)

    def _write(self, name: str, doc: dict, blob: bytes | bytearray) -> Path:
        path = self.variants / f"{name}.glb"
        path.write_bytes(_pack(doc, bytes(blob)))
        return path

    def _verify(
        self,
        path: Path,
        *,
        action: str,
        expected_bones: int = 2,
        expected_actions: list[str] | None = None,
    ) -> dict:
        self._verify_index += 1
        return verify_glb(
            godot_path=GODOT, glb_path=path, out_dir=self.root / f"verify_{self._verify_index}",
            mode="rig", expected_bones=expected_bones, expected_action=action,
            require_bend=False, expected_actions=expected_actions, timeout=120,
        )

    def _error_text(self, report: dict) -> str:
        return "；".join(str(item) for item in report.get("errors", []))

    def _client(self) -> TestClient:
        return TestClient(create_app(self.settings))

    def _wait_job(self, client: TestClient, job_id: str, timeout: float = 120.0) -> dict:
        deadline = time.monotonic() + timeout
        last: dict = {}
        while time.monotonic() < deadline:
            response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            last = response.json()
            if last.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
                return last
            time.sleep(0.2)
        self.fail(f"job timeout: {job_id} last={last}")

    def _import(self, client: TestClient, path: Path, *, name: str, kind: str = "humanoid") -> dict:
        response = client.post(
            "/api/assets/import",
            params={"filename": path.name, "name": name, "kind": kind},
            headers=AUTH, content=path.read_bytes(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def _rig_job(self, client: TestClient, asset_id: str, params: dict | None = None) -> dict:
        created = client.post(
            "/api/jobs", headers=AUTH,
            json={"type": "rig", "asset_id": asset_id, "params": params or {}},
        )
        self.assertEqual(created.status_code, 200, created.text)
        return self._wait_job(client, created.json()["id"])

    def _make_named_actions(self, name: str, actions: list[tuple[str, str]]) -> Path:
        """actions: (kind, action_name), kind in {'good','bad'}"""
        doc, blob = _fresh(BLENDER_RIG)
        source = doc["animations"][0]
        made = []
        for kind, action_name in actions:
            if kind == "good":
                item = copy.deepcopy(source)
                item["name"] = action_name
            else:
                item = _constant_action(doc, blob, source, action_name)
            made.append(item)
        doc["animations"] = made
        return self._write(name, doc, blob)


class R8FinalClipCoverageTests(_Round8AnimationBase):
    def test_only_bad_first_bad_last_bad_and_middle_bad_are_all_rejected_even_if_expected_action_is_good(self) -> None:
        cases = [
            ("only_bad_attack", [("bad", "attack")], "attack"),
            ("bad_first_good_second", [("bad", "attack"), ("good", "bend")], "attack"),
            ("good_first_bad_second", [("good", "bend"), ("bad", "attack")], "bend"),
            ("good_bad_good_middle", [("good", "bend"), ("bad", "attack"), ("good", "bend_copy")], "bend"),
        ]
        for name, actions, expected_action in cases:
            with self.subTest(name=name):
                path = self._make_named_actions(name, actions)
                report = self._verify(path, action=expected_action)
                self.assertFalse(report["ok"], report)
                text = self._error_text(report)
                self.assertIn("zero_skin_deformation", text)
                self.assertIn("attack", text)
                checks = (report.get("godot_result") or {}).get("deformation_checks") or {}
                self.assertIn("attack", checks, checks)
                self.assertFalse(checks["attack"]["passed"], checks["attack"])
                self.assertGreater(int(checks["attack"].get("sampled_vertices") or 0), 0)

    def test_two_good_clips_both_have_deformation_evidence(self) -> None:
        path = self._make_named_actions("two_good", [("good", "bend"), ("good", "bend_copy")])
        report = self._verify(path, action="bend")
        self.assertTrue(report["ok"], self._error_text(report))
        checks = (report.get("godot_result") or {}).get("deformation_checks") or {}
        self.assertEqual(set(checks), {"bend", "bend_copy"}, checks)
        self.assertTrue(all(item.get("passed") for item in checks.values()), checks)
        self.assertTrue((report.get("godot_result") or {}).get("coverage_complete"))

    def test_declared_actions_must_match_loaded_clips_without_duplicates_missing_or_extra(self) -> None:
        two_good = self._make_named_actions("coverage_two_good", [("good", "bend"), ("good", "bend_copy")])
        declared_cases = [
            ("missing", ["bend", "ghost"], two_good),
            ("extra_undeclared", ["bend"], two_good),
            ("duplicate_declared", ["bend", "bend"], self._make_named_actions("coverage_one", [("good", "bend")])),
        ]
        for label, declared, path in declared_cases:
            with self.subTest(label=label):
                report = self._verify(path, action="bend", expected_actions=declared)
                self.assertFalse(report["ok"], report)
                text = self._error_text(report)
                self.assertTrue(
                    any(token in text for token in ("coverage", "覆盖", "重复", "缺少", "未声明", "missing", "duplicate")),
                    text,
                )

    def test_rig_api_rejects_later_bad_clip_and_explicit_good_expected_action_without_versions_or_cache(self) -> None:
        bad_late = self._make_named_actions("api_good_then_bad", [("good", "bend"), ("bad", "attack")])
        bad_first_explicit = self._make_named_actions("api_bad_then_good", [("bad", "attack"), ("good", "bend")])
        with self._client() as client:
            for label, path, params in (
                ("good_then_bad", bad_late, {}),
                ("bad_first_explicit_good", bad_first_explicit, {"expected_action": "bend"}),
            ):
                with self.subTest(label=label):
                    imported = self._import(client, path, name=f"R8 {label}")
                    asset_id = imported["asset"]["id"]
                    job = self._rig_job(client, asset_id, params)
                    self.assertEqual(job["state"], "failed", job)
                    self.assertIn("attack", str(job.get("error_message") or ""))
                    detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                    self.assertEqual([v["version"] for v in detail["versions"]], ["v0001"])
                    self.assertFalse((self.workspace / "published" / asset_id / "current.json").exists())
                    retry = self._rig_job(client, asset_id, params)
                    self.assertEqual(retry["state"], "failed", retry)
                    self.assertFalse(bool((retry.get("result") or {}).get("cache_hit")))
                    detail_after = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                    self.assertEqual([v["version"] for v in detail_after["versions"]], ["v0001"])

    def test_rig_api_two_good_clips_manifest_has_all_checks(self) -> None:
        path = self._make_named_actions("api_two_good", [("good", "bend"), ("good", "bend_copy")])
        with self._client() as client:
            imported = self._import(client, path, name="R8 two good")
            asset_id = imported["asset"]["id"]
            job = self._rig_job(client, asset_id)
            self.assertEqual(job["state"], "passed", job.get("error_message"))
            result = job.get("result") or {}
            self.assertEqual(result.get("version"), "v0002")
            if result.get("candidate"):
                confirmed = client.post(
                    f"/api/assets/{asset_id}/versions/v0002/confirm", headers=AUTH,
                    json={"actor": "r8-test", "reason": "确认估算 rest 候选后检查全片段门禁"},
                )
                self.assertEqual(confirmed.status_code, 200, confirmed.text)
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            manifest = detail["latest"]["manifest"]
            self.assertEqual(set(manifest.get("actions") or []), {"bend", "bend_copy"})
            checks = ((manifest.get("godot") or {}).get("result") or {}).get("deformation_checks") or {}
            self.assertEqual(set(checks), {"bend", "bend_copy"}, checks)
            self.assertTrue(all(item.get("passed") for item in checks.values()), checks)
            self.assertTrue(((manifest.get("godot") or {}).get("result") or {}).get("coverage_complete"))
            retry = self._rig_job(client, asset_id)
            self.assertEqual(retry["state"], "passed", retry.get("error_message"))
            self.assertTrue(bool((retry.get("result") or {}).get("cache_hit")))

    def test_standard_18_bone_mannequin_good_elbow_plus_bad_attack_is_rejected(self) -> None:
        doc, blob = _fresh(MANNEQUIN_RIG)
        source = doc["animations"][0]
        good = copy.deepcopy(source)
        good["name"] = "elbow_test"
        bad = _constant_action(doc, blob, source, "attack")
        doc["animations"] = [good, bad]
        path = self._write("mannequin_good_elbow_bad_attack", doc, blob)
        self.assertTrue(inspect_glb(path)["ok"])
        report = self._verify(path, action="elbow_test", expected_bones=18)
        self.assertFalse(report["ok"], report)
        text = self._error_text(report)
        self.assertIn("attack", text)
        self.assertIn("zero_skin_deformation", text)
        checks = (report.get("godot_result") or {}).get("deformation_checks") or {}
        self.assertIn("elbow_test", checks)
        self.assertIn("attack", checks)
        self.assertTrue(checks["elbow_test"]["passed"], checks["elbow_test"])
        self.assertFalse(checks["attack"]["passed"], checks["attack"])


class R8MotionClassificationTests(_Round8AnimationBase):
    def _all_root_named(self, name: str) -> Path:
        doc, blob = _fresh(BLENDER_RIG)
        _all_root_weights(doc, blob)
        doc["animations"][0]["name"] = name
        return self._write(f"all_root_{name}", doc, blob)

    def test_stationary_root_negative_fails_for_every_clip_name_with_real_sampling(self) -> None:
        names = ["bend", "root_bend", "rigid_bend", "WHEEL_attack", "axle_test", "chariot_roll", "root_only", "rigid"]
        outcomes = []
        for name in names:
            with self.subTest(name=name):
                report = self._verify(self._all_root_named(name), action=name)
                self.assertFalse(report["ok"], report)
                evidence = ((report.get("godot_result") or {}).get("deformation_checks") or {}).get(name) or {}
                self.assertGreater(int(evidence.get("sampled_vertices") or 0), 0, evidence)
                self.assertFalse(bool(evidence.get("passed")), evidence)
                self.assertEqual(evidence.get("motion_class"), "zero_motion", evidence)
                self.assertIn("zero_skin_deformation", self._error_text(report))
                outcomes.append((evidence.get("motion_class"), evidence.get("passed")))
        self.assertEqual(len(set(outcomes)), 1, outcomes)

    def test_true_pure_root_motion_passes_with_sampling_and_classification(self) -> None:
        doc, blob = _fresh(BLENDER_RIG)
        _all_root_weights(doc, blob)
        action = doc["animations"][0]
        _ci, tip_si = _channel_sampler(doc, action, "tip", "rotation")
        tip_input = int(action["samplers"][tip_si]["input"])
        tip_count = len(GlbDocument(doc, bytes(blob)).accessor(tip_input))
        tip_out = _append_accessor(
            doc, blob, type_name="VEC4", component_type=5126,
            rows=[(0.0, 0.0, 0.0, 1.0)] * tip_count,
        )
        action["samplers"][tip_si] = {"input": tip_input, "output": tip_out, "interpolation": "LINEAR"}
        _ci, base_si = _channel_sampler(doc, action, "base", "rotation")
        base_input = int(action["samplers"][base_si]["input"])
        base_count = len(GlbDocument(doc, bytes(blob)).accessor(base_input))
        angle = math.radians(30.0)
        rows = [(0.0, 0.0, 0.0, 1.0)] + [
            ((0.0, math.sin(angle / 2.0), 0.0, math.cos(angle / 2.0)) if i == base_count - 1 else (0.0, 0.0, 0.0, 1.0))
            for i in range(1, base_count)
        ]
        base_out = _append_accessor(doc, blob, type_name="VEC4", component_type=5126, rows=rows)
        action["samplers"][base_si] = {"input": base_input, "output": base_out, "interpolation": "LINEAR"}
        action["name"] = "bend"
        report = self._verify(self._write("true_pure_root_motion", doc, blob), action="bend")
        self.assertTrue(report["ok"], self._error_text(report))
        evidence = ((report.get("godot_result") or {}).get("deformation_checks") or {}).get("bend") or {}
        self.assertTrue(evidence.get("passed"), evidence)
        self.assertTrue(evidence.get("pure_root_motion"), evidence)
        self.assertEqual(evidence.get("motion_class"), "pure_root_motion", evidence)
        self.assertGreater(int(evidence.get("sampled_vertices") or 0), 0)
        self.assertGreater(float(evidence.get("max_raw_displacement_m") or 0.0), 0.01)
        self.assertLess(float(evidence.get("max_deformation_m") or -1.0), 0.00001)
        self.assertFalse(bool(evidence.get("non_root_local_pose_changed")), evidence)

    def test_rigid_wheel_motion_passes_only_with_real_node_motion_evidence(self) -> None:
        doc, blob = _fresh(BLENDER_RIG)
        attrs = doc["meshes"][0]["primitives"][0]["attributes"]
        count = len(GlbDocument(doc, bytes(blob)).accessor(attrs["WEIGHTS_0"]))
        _rewrite_accessor(doc, blob, attrs["WEIGHTS_0"], [(1.0, 0.0, 0.0, 0.0)] * count)
        _rewrite_accessor(doc, blob, attrs["JOINTS_0"], [(1, 0, 0, 0)] * count)
        doc["animations"][0]["name"] = "wheel_roll"
        report = self._verify(self._write("rigid_wheel_roll_positive", doc, blob), action="wheel_roll")
        self.assertTrue(report["ok"], self._error_text(report))
        evidence = ((report.get("godot_result") or {}).get("deformation_checks") or {}).get("wheel_roll") or {}
        self.assertTrue(evidence.get("passed"), evidence)
        self.assertFalse(bool(evidence.get("deform_required")), evidence)
        self.assertEqual(evidence.get("motion_class"), "rigid_articulated_motion", evidence)
        self.assertGreater(int(evidence.get("sampled_vertices") or 0), 0)
        self.assertGreater(float(evidence.get("max_raw_displacement_m") or 0.0), 0.01)
        self.assertLess(float(evidence.get("max_deformation_m") or -1.0), 0.00001)
        self.assertFalse(bool(evidence.get("pure_root_motion")), evidence)
        self.assertTrue(evidence.get("moved_non_root_bones"), evidence)

    def test_rule_and_toolchain_versions_are_bumped(self) -> None:
        self.assertEqual(pipeline.TOOLCHAIN_SIGNATURE, "was-p2-blender53-godot48-r8")
        payload = {**pipeline.normalize_params({}), "template_fingerprint": pipeline._fingerprint(template_by_id("standard_humanoid_18", self.settings.templates_path))}
        with patch.object(pipeline, "TOOLCHAIN_SIGNATURE", "was-p2-blender53-godot48-r6"):
            old_key = pipeline.make_cache_key("rig", "a" * 64, payload, parent_version="v0001")
        new_key = pipeline.make_cache_key("rig", "a" * 64, payload, parent_version="v0001")
        self.assertNotEqual(old_key, new_key)


if __name__ == "__main__":
    unittest.main()
