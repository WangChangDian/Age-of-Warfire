from __future__ import annotations

import copy
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from warfire_asset_studio.rest_contract import record_sha256
try:
    from round11_batch4_helpers import create_confirmed_draft, rig_params
except ImportError:  # package-style execution
    from .round11_batch4_helpers import create_confirmed_draft, rig_params


REPO = Path(__file__).resolve().parents[4]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
BIND_SCRIPT = APP_DIR / "backend" / "warfire_asset_studio" / "blender_scripts" / "bind_template.py"
BONE_EDIT_SCRIPT = APP_DIR / "backend" / "warfire_asset_studio" / "blender_scripts" / "bone_edit.py"
EXTRACT_REST_SCRIPT = APP_DIR / "backend" / "warfire_asset_studio" / "blender_scripts" / "extract_rest_record.py"
VARIANT_GENERATOR = APP_DIR / "backend" / "tests" / "r9_humanoid_fixture.py"
MANNEQUIN_RIG = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"
TEMPLATE_ID = "standard_humanoid_18"
MANNEQUIN_STATIC = REPO / "WarfireAssetStudio" / "examples" / "mannequin_static.glb"
BOB_STATIC = REPO / "WarfireAssetStudio" / "baseline" / "cases" / "bob_static.glb"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round10-rest-pipeline-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _load_template() -> dict:
    import sys

    backend = APP_DIR / "backend"
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    from warfire_asset_studio.templates import template_by_id

    return template_by_id(TEMPLATE_ID)


def _read_glb_json(path: Path) -> dict:
    raw = path.read_bytes()
    json_len = struct.unpack_from("<I", raw, 12)[0]
    return json.loads(raw[20 : 20 + json_len].decode("utf-8"))


def _rewrite_glb_json(path: Path, destination: Path, doc: dict) -> None:
    raw = path.read_bytes()
    json_len = struct.unpack_from("<I", raw, 12)[0]
    offset = 20 + json_len
    chunks: list[tuple[bytes, bytes]] = []
    while offset + 8 <= len(raw):
        length, kind = struct.unpack_from("<I4s", raw, offset)
        chunks.append((kind, raw[offset + 8 : offset + 8 + length]))
        offset += 8 + length
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    body = bytearray(struct.pack("<I4s", len(encoded), b"JSON") + encoded)
    for kind, payload in chunks:
        body.extend(struct.pack("<I4s", len(payload), kind))
        body.extend(payload)
    destination.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)


def _patch_ibm_component(source: Path, destination: Path, joint_offset: int, component_index: int, value: float) -> None:
    """Patch one float in a dense MAT4 inverseBindMatrices buffer in-place."""
    raw = bytearray(source.read_bytes())
    json_len = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(bytes(raw[20 : 20 + json_len]).decode("utf-8"))
    accessor_index = int(doc["skins"][0]["inverseBindMatrices"])
    accessor = doc["accessors"][accessor_index]
    view = doc["bufferViews"][int(accessor["bufferView"])]
    if int(view.get("buffer", 0)) != 0:
        raise AssertionError("fixture IBM buffer must be buffer 0")
    bin_offset = 20 + json_len + 8
    offset = (
        bin_offset
        + int(view.get("byteOffset") or 0)
        + int(accessor.get("byteOffset") or 0)
        + (joint_offset * 16 + component_index) * 4
    )
    struct.pack_into("<f", raw, offset, float(value))
    destination.write_bytes(raw)


def _strip_rest_extras(source: Path, destination: Path) -> None:
    doc = _read_glb_json(source)
    for node in doc.get("nodes", []):
        extras = node.get("extras")
        if isinstance(extras, dict):
            extras.pop("was_bone_rest", None)
            extras.pop("was_bone_rest_schema_version", None)
    _rewrite_glb_json(source, destination, doc)


def _inspect_glb(path: Path) -> dict:
    import sys

    backend = APP_DIR / "backend"
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    from warfire_asset_studio.glb_inspect import inspect_glb

    return inspect_glb(path)


def _rest_records(path: Path) -> list[dict]:
    doc = _read_glb_json(path)
    records: list[dict] = []
    for node in doc.get("nodes", []):
        raw = ((node.get("extras") or {}).get("was_bone_rest"))
        if not raw:
            continue
        parsed = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(parsed, dict):
            records.append(parsed)
    return records


def _run_json_script(script: Path, config: dict, root: Path, report_name: str) -> tuple[subprocess.CompletedProcess[str], dict]:
    root.mkdir(parents=True, exist_ok=True)
    config_path = root / f"{report_name}_config.json"
    report_path = root / f"{report_name}_report.json"
    config = {**config, "report_json": str(report_path)}
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    proc = subprocess.run(
        [BLENDER, "--background", "--factory-startup", "--python", str(script), "--", "--config", str(config_path)],
        cwd=str(root),
        text=True,
        capture_output=True,
        timeout=240,
    )
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    return proc, report


def _generate_variant(output: Path, variant: str = "bent_elbow_wide_stance") -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["WAS_R9_VARIANT"] = variant
    env["WAS_R9_OUTPUT"] = str(output)
    proc = subprocess.run(
        [BLENDER, "--background", "--factory-startup", "--python", str(VARIANT_GENERATOR)],
        cwd=str(output.parent),
        text=True,
        capture_output=True,
        timeout=180,
        env=env,
    )
    if proc.returncode != 0 or not output.is_file():
        raise AssertionError((proc.stderr or proc.stdout)[-1600:])


def _gltf_point(point: list[float]) -> list[float]:
    x, y, z = (float(v) for v in point)
    return [x, z, -y]


def _distance(a: list[float], b: list[float]) -> float:
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def _sha256(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(Path(BLENDER).is_file(), "缺少 Blender 5.3.1")

def _read_glb_parts(path: Path) -> tuple[dict, bytes]:
    from warfire_asset_studio.glb_inspect import read_glb

    _raw, doc, blob, _chunks = read_glb(path)
    return doc, bytes(blob)


def _write_glb_parts(path: Path, doc: dict, blob: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    binary = bytes(blob) + b"\x00" * ((4 - len(blob) % 4) % 4)
    body = bytearray(struct.pack("<I4s", len(encoded), b"JSON") + encoded)
    body.extend(struct.pack("<I4s", len(binary), b"BIN\x00") + binary)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)


def _append_glb_accessor(
    doc: dict,
    blob: bytearray,
    *,
    type_name: str,
    component_type: int,
    rows: list[tuple],
    target: int | None = None,
) -> int:
    fmt = {5121: "B", 5123: "H", 5126: "f"}[component_type]
    payload = b"".join(struct.pack("<" + fmt * len(row), *row) for row in rows)
    while len(blob) % 4:
        blob.append(0)
    offset = len(blob)
    blob.extend(payload)
    doc.setdefault("buffers", [{"byteLength": 0}])[0]["byteLength"] = len(blob)
    view_index = len(doc.setdefault("bufferViews", []))
    view: dict = {"buffer": 0, "byteOffset": offset, "byteLength": len(payload)}
    if target is not None:
        view["target"] = target
    doc["bufferViews"].append(view)
    accessor_index = len(doc.setdefault("accessors", []))
    doc["accessors"].append({
        "bufferView": view_index,
        "componentType": component_type,
        "count": len(rows),
        "type": type_name,
    })
    return accessor_index


def _unrecorded_second_skin_variant(source: Path, destination: Path, *, joint_name: str = "R10_OutOfTreeJoint") -> None:
    doc, original_blob = _read_glb_parts(source)
    blob = bytearray(original_blob)
    identity = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    pos = _append_glb_accessor(
        doc, blob, type_name="VEC3", component_type=5126,
        rows=[(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)], target=34962,
    )
    joints = _append_glb_accessor(
        doc, blob, type_name="VEC4", component_type=5121,
        rows=[(0, 0, 0, 0)] * 3, target=34962,
    )
    weights = _append_glb_accessor(
        doc, blob, type_name="VEC4", component_type=5126,
        rows=[(1.0, 0.0, 0.0, 0.0)] * 3, target=34962,
    )
    ibm = _append_glb_accessor(
        doc, blob, type_name="MAT4", component_type=5126, rows=[identity], target=None,
    )
    extra_joint_index = len(doc["nodes"])
    doc["nodes"].append({"name": joint_name})
    mesh_index = len(doc["meshes"])
    doc["meshes"].append({
        "name": "R10_OutOfTreeMesh",
        "primitives": [{
            "attributes": {"POSITION": pos, "JOINTS_0": joints, "WEIGHTS_0": weights},
            "mode": 4,
        }],
    })
    skin_index = len(doc["skins"])
    doc["skins"].append({
        "name": "R10_OutOfTreeSkin",
        "joints": [extra_joint_index],
        "inverseBindMatrices": ibm,
    })
    mesh_node_index = len(doc["nodes"])
    doc["nodes"].append({"name": "R10_OutOfTreeSkinnedMesh", "mesh": mesh_index, "skin": skin_index})
    scene = doc["scenes"][doc.get("scene", 0)]
    roots = list(scene.get("nodes") or [])
    roots.extend([extra_joint_index, mesh_node_index])
    scene["nodes"] = roots
    _write_glb_parts(destination, doc, bytes(blob))


def _same_armature_second_skin_variant(
    source: Path,
    destination: Path,
    *,
    joint_subset: int | None = None,
) -> None:
    """Add a second skin that reuses joint nodes from the primary skin."""
    doc, original_blob = _read_glb_parts(source)
    blob = bytearray(original_blob)
    skins = doc.get("skins") or []
    if not skins:
        raise AssertionError("fixture source has no skin")
    base_skin = skins[0]
    base_joints = [int(index) for index in (base_skin.get("joints") or [])]
    if not base_joints:
        raise AssertionError("fixture primary skin has no joints")
    if joint_subset is None:
        second_joints = list(base_joints)
        second_ibm = int(base_skin["inverseBindMatrices"])
        joint_rows = [(0, 0, 0, 0)] * 3
        weight_rows = [(1.0, 0.0, 0.0, 0.0)] * 3
    else:
        if not 1 <= joint_subset <= len(base_joints):
            raise AssertionError("joint_subset outside primary skin range")
        from warfire_asset_studio.glb_inspect import GlbDocument

        second_joints = base_joints[:joint_subset]
        decoded_ibm = GlbDocument(doc, bytearray(original_blob)).accessor(
            int(base_skin["inverseBindMatrices"])
        )
        ibm_rows = [tuple(float(value) for value in decoded_ibm[index]) for index in range(joint_subset)]
        second_ibm = _append_glb_accessor(
            doc,
            blob,
            type_name="MAT4",
            component_type=5126,
            rows=ibm_rows,
            target=None,
        )
        if joint_subset >= 2:
            joint_rows = [(0, 1, 0, 0)] * 3
            weight_rows = [(0.5, 0.5, 0.0, 0.0)] * 3
        else:
            joint_rows = [(0, 0, 0, 0)] * 3
            weight_rows = [(1.0, 0.0, 0.0, 0.0)] * 3
    positions = _append_glb_accessor(
        doc,
        blob,
        type_name="VEC3",
        component_type=5126,
        rows=[(0.0, 0.0, 0.0), (0.1, 0.0, 0.0), (0.0, 0.1, 0.0)],
        target=34962,
    )
    joints = _append_glb_accessor(
        doc,
        blob,
        type_name="VEC4",
        component_type=5121,
        rows=joint_rows,
        target=34962,
    )
    weights = _append_glb_accessor(
        doc,
        blob,
        type_name="VEC4",
        component_type=5126,
        rows=weight_rows,
        target=34962,
    )
    mesh_index = len(doc["meshes"])
    doc["meshes"].append({
        "name": "R10_SameArmatureSecondMesh",
        "primitives": [{
            "attributes": {"POSITION": positions, "JOINTS_0": joints, "WEIGHTS_0": weights},
            "mode": 4,
        }],
    })
    skin_index = len(doc["skins"])
    doc["skins"].append({
        "name": "R10_SameArmatureSecondSkin",
        "joints": second_joints,
        "inverseBindMatrices": second_ibm,
    })
    mesh_node_index = len(doc["nodes"])
    doc["nodes"].append({
        "name": "R10_SameArmatureSecondSkinnedMesh",
        "mesh": mesh_index,
        "skin": skin_index,
    })
    scene = doc["scenes"][doc.get("scene", 0)]
    roots = list(scene.get("nodes") or [])
    roots.append(mesh_node_index)
    scene["nodes"] = roots
    _write_glb_parts(destination, doc, bytes(blob))


class Round10RestRecordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temp = tempfile.TemporaryDirectory(prefix="was_round10_rest_")
        cls.root = Path(cls.temp.name)
        cls.source = cls.root / "fixtures" / "bent.glb"
        _generate_variant(cls.source)
        cls.rigged = cls.root / "bound" / "rigged.glb"
        cls.bind_proc, cls.bind_report = _run_json_script(
            BIND_SCRIPT,
            {
                "input_glb": str(cls.source),
                "output_glb": str(cls.rigged),
                "source_blend": str(cls.root / "bound" / "editable.blend"),
                "template": _load_template(),
                "auto_ground": True,
                "target_height": None,
                "source_sha256": __import__("hashlib").sha256(cls.source.read_bytes()).hexdigest(),
                "pre_bind_confirmed": True,
                "views_reviewed": ["front", "side"],
            },
            cls.root / "bound",
            "bind",
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp.cleanup()

    def test_initial_bind_writes_authored_v2_rest_record_to_glb_and_report(self) -> None:
        self.assertEqual(self.bind_proc.returncode, 0, (self.bind_proc.stderr or self.bind_proc.stdout)[-1600:])
        records = _rest_records(self.rigged)
        self.assertEqual(len(records), 1, "初绑 GLB 必须包含且只包含一份 armature 的 was_bone_rest v2")
        record = records[0]
        self.assertEqual(record.get("schema_version"), 2)
        self.assertEqual(record.get("coordinate_space"), "armature_local_gltf")
        self.assertEqual(record.get("template_id"), TEMPLATE_ID)
        self.assertTrue(record.get("signature"))
        self.assertIsInstance(record.get("joints"), dict)
        self.assertIsInstance(record.get("bones"), dict)
        self.assertEqual(len(record["bones"]), 18)
        inspection = _inspect_glb(self.rigged)
        self.assertTrue(inspection.get("ok"), inspection.get("errors"))
        self.assertEqual(((inspection.get("rig") or {}).get("rest_metadata") or {}).get("status"), "valid_v2", (inspection.get("rig") or {}).get("rest_metadata"))
        self.assertEqual(record, self.bind_report.get("rest_record"), "bind_report 与 GLB extras 必须来自同一规范记录")
        bones = record["bones"]
        self.assertEqual(bones["spine"]["parent_connection"]["type"], "shared")
        self.assertEqual(bones["neck"]["parent_connection"]["type"], "shared")
        self.assertEqual(bones["clavicle.L"]["parent_connection"]["type"], "shared")
        self.assertEqual(bones["thigh.L"]["parent_connection"]["type"], "offset")
        self.assertEqual(bones["thigh.R"]["parent_connection"]["type"], "offset")
        self.assertNotEqual(bones["thigh.L"]["head_joint"], bones["hips"]["tail_joint"])
        for bone_name, item in bones.items():
            self.assertIn(item["head_joint"], record["joints"], bone_name)
            self.assertIn(item["tail_joint"], record["joints"], bone_name)

    def test_default_bone_edit_preserves_weight_and_untouched_geometry(self) -> None:
        self.assertEqual(self.bind_proc.returncode, 0, (self.bind_proc.stderr or self.bind_proc.stdout)[-1600:])
        records = _rest_records(self.rigged)
        self.assertTrue(records, "初绑缺少 was_bone_rest，无法建立权威源记录")
        record = records[0]
        elbow_joint = record["bones"]["upper_arm.R"]["tail_joint"]
        elbow = list(record["joints"][elbow_joint])
        moved = [elbow[0] + 0.010, elbow[1], elbow[2]]
        output = self.root / "bone_edit" / "edited.glb"
        output.parent.mkdir(parents=True, exist_ok=True)
        proc, report = _run_json_script(
            BONE_EDIT_SCRIPT,
            {
                "input_glb": str(self.rigged),
                "output_glb": str(output),
                "source_blend": str(output.parent / "edited.blend"),
                "source_sha256": __import__("hashlib").sha256(self.rigged.read_bytes()).hexdigest(),
                "weight_policy": "preserve",
                "edits": [
                    {"bone": "upper_arm.R", "tail": moved},
                    {"bone": "forearm.R", "head": moved},
                ],
            },
            output.parent,
            "bone_edit",
        )
        self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout)[-1600:])
        self.assertTrue(report.get("ok"), report.get("error"))
        migration = report.get("weight_migration") or {}
        self.assertEqual(migration.get("policy"), "preserve")
        self.assertEqual(migration.get("changed_vertices"), 0)
        self.assertEqual(migration.get("before_digest"), migration.get("after_digest"))
        self.assertFalse(migration.get("recalculated"), "默认 preserve 不应清空并重算已有权重")
        source_rest = report.get("source_rest_pose") or {}
        edited_rest = report.get("rest_pose") or {}
        changed = set(report.get("changed_bones") or [])
        self.assertEqual(changed, {"upper_arm.R", "forearm.R"})
        for name, before in source_rest.items():
            if name in changed:
                continue
            for endpoint in ("head", "tail"):
                delta = _distance(before[endpoint], edited_rest[name][endpoint])
                self.assertLessEqual(delta, 0.0001, f"{name}.{endpoint} 被未授权改动 {delta * 1000:.3f} mm")
        self.assertLessEqual(_distance(edited_rest["hips"]["tail"], edited_rest["spine"]["head"]), 0.0001)
        output_records = _rest_records(output)
        self.assertEqual(len(output_records), 1)
        self.assertEqual(output_records[0].get("schema_version"), 2)
        self.assertTrue(output_records[0].get("signature"))

    def test_legacy_mannequin_default_bone_edit_preserves_existing_weights(self) -> None:
        self.assertTrue(MANNEQUIN_RIG.is_file())
        output = self.root / "legacy_edit" / "edited.glb"
        output.parent.mkdir(parents=True, exist_ok=True)
        proc, report = _run_json_script(
            BONE_EDIT_SCRIPT,
            {
                "input_glb": str(MANNEQUIN_RIG),
                "output_glb": str(output),
                "source_blend": str(output.parent / "edited.blend"),
                "source_sha256": __import__("hashlib").sha256(MANNEQUIN_RIG.read_bytes()).hexdigest(),
                "weight_policy": "preserve",
                "edits": [{"bone": "hand.R", "tail": [0.0, 1.25, 0.95]}],
            },
            output.parent,
            "legacy_bone_edit",
        )
        self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout)[-1600:])
        migration = report.get("weight_migration") or {}
        self.assertEqual(migration.get("policy"), "preserve")
        self.assertEqual(migration.get("changed_vertices"), 0)
        self.assertEqual(migration.get("before_digest"), migration.get("after_digest"))

    def test_missing_metadata_recovers_from_matching_bind_report_or_editable_blend(self) -> None:
        self.assertEqual(self.bind_proc.returncode, 0, (self.bind_proc.stderr or self.bind_proc.stdout)[-1600:])
        original = _rest_records(self.rigged)[0]
        stripped = self.root / "recovered" / "stripped.glb"
        stripped.parent.mkdir(parents=True, exist_ok=True)
        _strip_rest_extras(self.rigged, stripped)
        self.assertEqual(_rest_records(stripped), [])
        inspection = _inspect_glb(stripped)
        self.assertEqual(((inspection.get("rig") or {}).get("rest_metadata") or {}).get("status"), "missing")

        from warfire_asset_studio.glb_inspect import recover_rest_record_from_bind_report

        # Simulate a pre-v2 bind report: exact head/tail coordinates are
        # present, but no was_bone_rest record.
        legacy_report = copy.deepcopy(self.bind_report)
        legacy_report.pop("rest_record", None)
        legacy_report.pop("rest_record_sha256", None)
        legacy_report.pop("rest_pose", None)
        legacy_report["output_glb_sha256"] = _sha256(stripped)
        recovered = recover_rest_record_from_bind_report(stripped, legacy_report, template=_load_template())
        self.assertIsInstance(recovered, dict)
        self.assertEqual(recovered.get("schema_version"), 2)
        self.assertTrue(recovered.get("estimated"), "coordinate-only report 不能洗成 estimated=false")
        self.assertEqual(recovered.get("provenance"), "bind_report_unverified")
        self.assertEqual(len(recovered.get("bones") or {}), 18)
        self.assertEqual(
            {item.get("tail_source") for item in recovered["bones"].values()},
            {"bind_report_unverified"},
        )
        from warfire_asset_studio.rest_contract import validate_rest_record
        self.assertEqual(validate_rest_record(recovered), [])
        for name, item in original["bones"].items():
            recovered_item = recovered["bones"][name]
            for endpoint in ("head", "tail"):
                self.assertLessEqual(
                    _distance(
                        original["joints"][item[f"{endpoint}_joint"]],
                        recovered["joints"][recovered_item[f"{endpoint}_joint"]],
                    ),
                    0.0001,
                    f"{name}.{endpoint}",
                )

        tampered = copy.deepcopy(legacy_report)
        hand_tail = tampered["armature"]["coordinates"]["hand.R"]["tail"]
        tampered["armature"]["coordinates"]["hand.R"]["tail"] = [
            float(hand_tail[0]) - 0.146714,
            float(hand_tail[1]),
            float(hand_tail[2]),
        ]
        tampered_recovered = recover_rest_record_from_bind_report(
            stripped, tampered, template=_load_template(),
        )
        self.assertIsInstance(tampered_recovered, dict)
        self.assertTrue(tampered_recovered.get("estimated"), "篡改坐标报告绝不能成为 estimated=false 权威记录")
        self.assertEqual(tampered_recovered.get("provenance"), "bind_report_unverified")
        self.assertEqual(validate_rest_record(tampered_recovered), [])
        self.assertEqual(
            {item.get("tail_source") for item in tampered_recovered["bones"].values()},
            {"bind_report_unverified"},
        )
        from warfire_asset_studio.glb_inspect import attach_rest_record_to_glb
        from warfire_asset_studio.pipeline import _rest_contract_fields
        tampered_attached = self.root / "recovered" / "tampered_attached.glb"
        attach_rest_record_to_glb(
            stripped, tampered_attached, tampered_recovered,
            str(tampered_recovered.get("armature_name") or "Armature"),
        )
        tampered_fields = _rest_contract_fields(_inspect_glb(tampered_attached))
        self.assertTrue(tampered_fields.get("rest_confirmation_required"))
        self.assertEqual(tampered_fields.get("rest_confirmation_status"), "pending")

        # If the report is for another skeleton, recovery must reject it
        # instead of adopting mismatched tails.
        wrong = copy.deepcopy(legacy_report)
        first_name = sorted((wrong.get("armature") or {}).get("coordinates") or {})[0]
        wrong["armature"]["coordinates"][first_name]["head"][0] += 0.05
        self.assertIsNone(recover_rest_record_from_bind_report(stripped, wrong, template=_load_template()))

        # An editable .blend is the second artifact fallback and yields the
        # same exact rest endpoints without inventing an estimated tail.
        blend = self.root / "bound" / "editable.blend"
        self.assertTrue(blend.is_file(), "初绑测试必须保存 editable.blend")
        extract_report = self.root / "recovered" / "extract_report.json"
        config_path = self.root / "recovered" / "extract_config.json"
        config_path.write_text(json.dumps({
            "blend": str(blend),
            "source_glb": str(stripped),
            "report_json": str(extract_report),
            "template_id": TEMPLATE_ID,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        proc = subprocess.run(
            [BLENDER, "--background", "--factory-startup", "--python", str(EXTRACT_REST_SCRIPT), "--", "--config", str(config_path)],
            cwd=str(config_path.parent), text=True, capture_output=True, timeout=180,
        )
        self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout)[-1600:])
        extracted_report = json.loads(extract_report.read_text(encoding="utf-8"))
        extracted = extracted_report.get("rest_record")
        self.assertIsInstance(extracted, dict)
        self.assertFalse(extracted.get("estimated"))
        self.assertIn(extracted.get("provenance"), {"bind_template", "editable_blend_recovered"})
        self.assertEqual(extracted_report.get("source"), "editable_blend_embedded_v2")
        self.assertEqual(validate_rest_record(extracted), [])
        for name, item in original["bones"].items():
            extracted_item = extracted["bones"][name]
            for endpoint in ("head", "tail"):
                self.assertLessEqual(
                    _distance(
                        original["joints"][item[f"{endpoint}_joint"]],
                        extracted["joints"][extracted_item[f"{endpoint}_joint"]],
                    ),
                    0.0001,
                    f"{name}.{endpoint}",
                )

    def test_recovery_rejects_unbound_reports_and_never_launders_estimated(self) -> None:
        from warfire_asset_studio.glb_inspect import infer_rest_record_from_glb, recover_rest_record_from_bind_report

        inferred, _arm = infer_rest_record_from_glb(MANNEQUIN_RIG, template=_load_template())
        self.assertTrue(inferred.get("estimated"))
        self.assertIsNone(recover_rest_record_from_bind_report(MANNEQUIN_RIG, {"rest_record": inferred}, template=_load_template()))
        self.assertIsNone(recover_rest_record_from_bind_report(MANNEQUIN_RIG, {
            "rest_record": inferred,
            "output_glb_sha256": _sha256(MANNEQUIN_RIG),
            "tool": "untrusted_tool",
        }, template=_load_template()))
        bound = recover_rest_record_from_bind_report(MANNEQUIN_RIG, {
            "rest_record": inferred,
            "output_glb_sha256": _sha256(MANNEQUIN_RIG),
            "tool": "blender_bind_template",
        }, template=_load_template())
        self.assertIsNotNone(bound)
        self.assertTrue(bound.get("estimated"))
        self.assertEqual(bound.get("provenance"), inferred.get("provenance"))
        self.assertEqual(bound, inferred)

        # Top-level report gate fields must not contradict the record they claim.
        bound_report = copy.deepcopy(self.bind_report)
        bound_report["output_glb_sha256"] = _sha256(self.rigged)
        self.assertIsNone(recover_rest_record_from_bind_report(
            self.rigged,
            {**bound_report, "estimated": not bool(bound_report["rest_record"].get("estimated"))},
            template=_load_template(),
        ))
        self.assertIsNone(recover_rest_record_from_bind_report(
            self.rigged,
            {**bound_report, "rest_record_sha256": "0" * 64},
            template=_load_template(),
        ))
        missing_record_conflict = copy.deepcopy(bound_report)
        missing_record_conflict.pop("rest_record", None)
        self.assertIsNone(recover_rest_record_from_bind_report(
            self.rigged, missing_record_conflict, template=_load_template(),
        ))

        # A report with a matching sha but an arbitrary tail must not become
        # authored merely by matching head positions.
        bad = copy.deepcopy(self.bind_report)
        bad.pop("rest_record", None)
        bad.pop("rest_record_sha256", None)
        bad.pop("rest_pose", None)
        bad["output_glb_sha256"] = _sha256(self.rigged)
        # A coordinate-only report is legacy/unverified by definition.  Test
        # against a metadata-stripped GLB so embedded v2 metadata cannot mask
        # the decision; any top-level gate claim (including estimated=true)
        # must be rejected instead of laundered into estimated=false.
        coordinate_source = self.root / "negative_recovery" / "coordinate_only.glb"
        coordinate_source.parent.mkdir(parents=True, exist_ok=True)
        _strip_rest_extras(self.rigged, coordinate_source)
        coordinate_only = copy.deepcopy(self.bind_report)
        coordinate_only.pop("rest_record", None)
        coordinate_only.pop("rest_record_sha256", None)
        coordinate_only.pop("rest_pose", None)
        coordinate_only["output_glb_sha256"] = _sha256(coordinate_source)
        coordinate_recovered = recover_rest_record_from_bind_report(
            coordinate_source, coordinate_only, template=_load_template(),
        )
        self.assertIsNotNone(coordinate_recovered)
        self.assertTrue(coordinate_recovered.get("estimated"))
        self.assertEqual(coordinate_recovered.get("provenance"), "bind_report_unverified")
        self.assertIsNone(recover_rest_record_from_bind_report(
            coordinate_source, {**coordinate_only, "estimated": True}, template=_load_template(),
        ))
        self.assertIsNone(recover_rest_record_from_bind_report(
            coordinate_source, {**coordinate_only, "estimated": None}, template=_load_template(),
        ))
        self.assertIsNone(recover_rest_record_from_bind_report(
            coordinate_source, {**coordinate_only, "rest_record_sha256": "0" * 64}, template=_load_template(),
        ))
        first_name = sorted((bad.get("armature") or {}).get("coordinates") or {})[0]
        bad["armature"]["coordinates"][first_name]["tail"] = [0.0, 9.0, 0.0]
        self.assertIsNone(recover_rest_record_from_bind_report(self.rigged, bad, template=_load_template()))

    def test_inspector_rejects_partial_record_ibm_count_and_conflicting_records(self) -> None:
        from warfire_asset_studio.rest_contract import refresh_record_hashes

        def write_variant(name: str, mutate) -> Path:
            doc = _read_glb_json(self.rigged)
            mutate(doc)
            path = self.root / "negative_inspect" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            _rewrite_glb_json(self.rigged, path, doc)
            return path

        def set_armature_record(doc: dict, record: dict) -> None:
            for node in doc.get("nodes", []):
                extras = node.get("extras")
                if isinstance(extras, dict) and "was_bone_rest" in extras:
                    extras["was_bone_rest"] = json.dumps(record, ensure_ascii=False, separators=(",", ":"))

        def partial_record(doc: dict) -> None:
            for node in doc.get("nodes", []):
                extras = node.get("extras") if isinstance(node.get("extras"), dict) else {}
                raw = extras.get("was_bone_rest")
                if not raw:
                    continue
                record = json.loads(raw) if isinstance(raw, str) else raw
                record["bones"] = {"hips": record["bones"]["hips"]}
                refresh_record_hashes(record)
                extras["was_bone_rest"] = json.dumps(record, ensure_ascii=False, separators=(",", ":"))

        partial = write_variant("partial_record.glb", partial_record)
        report = _inspect_glb(partial)
        self.assertFalse(report["ok"], report)
        self.assertEqual((report.get("rig") or {}).get("rest_metadata", {}).get("status"), "invalid")
        self.assertTrue(any("coverage" in item or "missing_skin_joints" in item for item in report["errors"]))

        for count in (0, 17, 19):
            def mutate_count(doc: dict, count=count) -> None:
                skins = doc.get("skins") or []
                self.assertTrue(skins)
                accessor_index = int(skins[0]["inverseBindMatrices"])
                doc["accessors"][accessor_index]["count"] = count
            path = write_variant(f"ibm_count_{count}.glb", mutate_count)
            report = _inspect_glb(path)
            self.assertFalse(report["ok"], (count, report))
            self.assertTrue(any("skin_ibm_count_mismatch" in item or "inverse_bind" in item or "GLB 结构无效" in item for item in report["errors"]), report["errors"])

        def conflicting_records(doc: dict) -> None:
            import copy as _copy
            target = next(node for node in doc["nodes"] if isinstance(node.get("extras"), dict) and "was_bone_rest" in node["extras"])
            raw = target["extras"]["was_bone_rest"]
            record = json.loads(raw) if isinstance(raw, str) else raw
            duplicate = _copy.deepcopy(record)
            duplicate["armature_name"] = "SecondArmature"
            doc["nodes"].append({"name": "R10_ConflictRecordNode", "extras": {"was_bone_rest": json.dumps(duplicate, ensure_ascii=False, separators=(",", ":"))}})
        duplicate_joints = write_variant("duplicate_joints.glb", lambda doc: doc["skins"][0].__setitem__("joints", [doc["skins"][0]["joints"][0]] * len(doc["skins"][0]["joints"])))
        report = _inspect_glb(duplicate_joints)
        self.assertFalse(report["ok"], report)
        self.assertTrue(any("skin_joints_duplicate" in item for item in report["errors"]), report["errors"])

        def tag_ibm_bufferview(doc: dict) -> None:
            accessor = doc["accessors"][int(doc["skins"][0]["inverseBindMatrices"])]
            doc["bufferViews"][int(accessor["bufferView"])]["target"] = 34962
        bad_view = write_variant("ibm_bufferview_target.glb", tag_ibm_bufferview)
        report = _inspect_glb(bad_view)
        self.assertFalse(report["ok"], report)
        self.assertTrue(any("skin_ibm_bufferview_invalid" in item for item in report["errors"]), report["errors"])

        raw_doc = _read_glb_json(self.rigged)
        acc_index = int(raw_doc["skins"][0]["inverseBindMatrices"])
        first_offset = int(raw_doc["accessors"][acc_index].get("byteOffset") or 0)
        self.assertEqual(first_offset, 0)
        # Corrupt one joint's translation: the remaining joints still map
        # stored vertices through the original rest matrix, while this joint
        # drifts, so M_j * IBM_j must fail cross-joint consistency.
        first_value = struct.unpack_from(
            "<f",
            self.rigged.read_bytes(),
            20 + struct.unpack_from("<I", self.rigged.read_bytes(), 12)[0] + 8,
        )[0]
        inconsistent = self.root / "negative_inspect" / "ibm_joint_inconsistent.glb"
        _patch_ibm_component(self.rigged, inconsistent, 0, 0, first_value + 0.02)
        report = _inspect_glb(inconsistent)
        self.assertFalse(report["ok"], report)
        self.assertTrue(any("inverse_bind_matrix_inconsistent" in item for item in report["errors"]), report["errors"])

        nonfinite = self.root / "negative_inspect" / "ibm_nonfinite.glb"
        _patch_ibm_component(self.rigged, nonfinite, 0, 0, float("nan"))
        report = _inspect_glb(nonfinite)
        self.assertFalse(report["ok"], report)
        self.assertTrue(any("skin_ibm_shape_invalid" in item for item in report["errors"]), report["errors"])

        bad_row4 = self.root / "negative_inspect" / "ibm_row4_invalid.glb"
        _patch_ibm_component(self.rigged, bad_row4, 0, 15, 0.5)
        report = _inspect_glb(bad_row4)
        self.assertFalse(report["ok"], report)
        self.assertTrue(any("skin_ibm_row4_invalid" in item for item in report["errors"]), report["errors"])

        conflict = write_variant("conflicting_v2.glb", conflicting_records)
        report = _inspect_glb(conflict)
        self.assertFalse(report["ok"], report)
        self.assertEqual((report.get("rig") or {}).get("rest_metadata", {}).get("status"), "invalid")

        def mixed_record(doc: dict) -> None:
            doc["nodes"].append({"name": "R10_LegacyRecordNode", "extras": {"was_bone_rest": json.dumps({"schema_version": 1, "bones": {"hips": {"head": [0, 0, 0], "tail": [0, 0, 0.1]}}}, ensure_ascii=False)}})
        mixed = write_variant("mixed_v2_v1.glb", mixed_record)
        report = _inspect_glb(mixed)
        self.assertFalse(report["ok"], report)
        self.assertEqual((report.get("rig") or {}).get("rest_metadata", {}).get("status"), "invalid")

        extra_skin = self.root / "negative_inspect" / "unrecorded_second_skin.glb"
        _unrecorded_second_skin_variant(self.rigged, extra_skin)
        report = _inspect_glb(extra_skin)
        self.assertFalse(report["ok"], report)
        metadata = (report.get("rig") or {}).get("rest_metadata") or {}
        self.assertEqual(metadata.get("status"), "invalid")
        self.assertTrue(
            any("not_covered_by_rest_record" in item or "rest_record" in item for item in report.get("errors") or []),
            report.get("errors"),
        )
        self.assertEqual(metadata.get("record"), None)
        from warfire_asset_studio.glb_inspect import recover_rest_record_from_bind_report, validate_rest_record_against_glb
        self.assertTrue(validate_rest_record_against_glb(extra_skin, _rest_records(self.rigged)[0], template=_load_template()))

        stripped_extra = self.root / "negative_inspect" / "unrecorded_second_skin_no_metadata.glb"
        _strip_rest_extras(extra_skin, stripped_extra)
        stripped_report = _inspect_glb(stripped_extra)
        self.assertEqual((stripped_report.get("rig") or {}).get("rest_metadata", {}).get("status"), "missing")
        candidate_errors = validate_rest_record_against_glb(
            stripped_extra, _rest_records(self.rigged)[0], template=_load_template(),
        )
        self.assertTrue(any("candidate_record_skin_uncovered" in item for item in candidate_errors), candidate_errors)

        duplicate_extra = self.root / "negative_inspect" / "unrecorded_second_skin_duplicate_name.glb"
        _unrecorded_second_skin_variant(self.rigged, duplicate_extra, joint_name="hips")
        duplicate_embedded = _inspect_glb(duplicate_extra)
        self.assertFalse(duplicate_embedded.get("ok"), duplicate_embedded)
        duplicate_metadata = (duplicate_embedded.get("rig") or {}).get("rest_metadata") or {}
        self.assertEqual(duplicate_metadata.get("status"), "invalid")
        duplicate_stripped = self.root / "negative_inspect" / "unrecorded_second_skin_duplicate_name_no_metadata.glb"
        _strip_rest_extras(duplicate_extra, duplicate_stripped)
        duplicate_stripped_report = _inspect_glb(duplicate_stripped)
        self.assertEqual(
            ((duplicate_stripped_report.get("rig") or {}).get("rest_metadata") or {}).get("status"),
            "missing",
        )
        self.assertEqual((duplicate_stripped_report.get("rig") or {}).get("binding_mode"), "multi_skin")
        duplicate_errors = validate_rest_record_against_glb(
            duplicate_stripped, _rest_records(self.rigged)[0], template=_load_template(),
        )
        self.assertTrue(duplicate_errors, "同名但不同 node 的第二 skin 不得通过候选校验")
        self.assertTrue(
            any(
                "duplicate_joint_node_name" in item or "candidate_record_skin_uncovered" in item
                for item in duplicate_errors
            ),
            duplicate_errors,
        )
        duplicate_report = copy.deepcopy(self.bind_report)
        duplicate_report.pop("rest_record", None)
        duplicate_report.pop("rest_record_sha256", None)
        duplicate_report.pop("rest_pose", None)
        duplicate_report["output_glb_sha256"] = _sha256(duplicate_stripped)
        self.assertIsNone(recover_rest_record_from_bind_report(
            duplicate_stripped, duplicate_report, template=_load_template(),
        ))

    def test_inspector_applies_0_1mm_node_position_contract(self) -> None:
        def shift_hips(doc: dict, delta: float) -> None:
            for node in doc.get("nodes", []):
                if str(node.get("name") or "") == "hips":
                    translation = list(node.get("translation") or [0.0, 0.0, 0.0])
                    translation[0] = float(translation[0]) + delta
                    node["translation"] = translation
                    return
            raise AssertionError("hips node missing")

        for delta, expected_ok in ((0.00005, True), (0.0005, False)):
            doc = _read_glb_json(self.rigged)
            shift_hips(doc, delta)
            path = self.root / "negative_inspect" / f"hips_shift_{delta}.glb"
            path.parent.mkdir(parents=True, exist_ok=True)
            _rewrite_glb_json(self.rigged, path, doc)
            report = _inspect_glb(path)
            self.assertEqual(bool(report["ok"]), expected_ok, (delta, report["errors"]))
            if not expected_ok:
                self.assertTrue(any("bone_node_transform_mismatch" in item for item in report["errors"]), report["errors"])

    def test_two_round_local_edits_preserve_untouched_endpoints_and_axes(self) -> None:
        self.assertEqual(self.bind_proc.returncode, 0, (self.bind_proc.stderr or self.bind_proc.stdout)[-1600:])
        initial = _rest_records(self.rigged)[0]
        elbow_joint = initial["bones"]["forearm.R"]["head_joint"]
        elbow_initial = list(initial["joints"][elbow_joint])
        elbow_round1 = [elbow_initial[0] + 0.010, elbow_initial[1], elbow_initial[2]]
        output1 = self.root / "two_round" / "round1.glb"
        output1.parent.mkdir(parents=True, exist_ok=True)
        proc1, report1 = _run_json_script(
            BONE_EDIT_SCRIPT,
            {
                "input_glb": str(self.rigged),
                "output_glb": str(output1),
                "source_blend": str(output1.parent / "round1.blend"),
                "source_sha256": _sha256(self.rigged),
                "weight_policy": "preserve",
                "edits": [
                    {"bone": "upper_arm.R", "tail": elbow_round1},
                    {"bone": "forearm.R", "head": elbow_round1},
                ],
            },
            output1.parent,
            "bone_edit_round1",
        )
        self.assertEqual(proc1.returncode, 0, (proc1.stderr or proc1.stdout)[-1600:])
        self.assertTrue(report1.get("ok"), report1.get("error"))
        record1 = _rest_records(output1)[0]

        def endpoints(record):
            return {
                name: {
                    "head": list(record["joints"][item["head_joint"]]),
                    "tail": list(record["joints"][item["tail_joint"]]),
                }
                for name, item in record["bones"].items()
            }

        def axes(record):
            return {name: item.get("axes") for name, item in record["bones"].items()}

        before = endpoints(initial)
        after1 = endpoints(record1)
        changed_round1 = {"upper_arm.R", "forearm.R"}
        for name in before:
            if name in changed_round1:
                continue
            for endpoint in ("head", "tail"):
                self.assertLessEqual(_distance(before[name][endpoint], after1[name][endpoint]), 0.0001, f"{name}.{endpoint}")
        for name, value in axes(initial).items():
            if name in changed_round1 or value is None:
                continue
            self.assertEqual(record1["bones"][name].get("axes"), value, name)
        self.assertLessEqual(_distance(record1["bones"]["hips"]["tail"], record1["bones"]["spine"]["head"]), 0.0001)
        self.assertLessEqual(_distance(record1["bones"]["spine"]["tail"], record1["bones"]["neck"]["head"]), 0.0001)
        self.assertLessEqual(_distance(record1["bones"]["spine"]["tail"], record1["bones"]["clavicle.L"]["head"]), 0.0001)

        hand_joint = record1["bones"]["hand.R"]["tail_joint"]
        hand_initial = list(record1["joints"][hand_joint])
        hand_round2 = [hand_initial[0], hand_initial[1] + 0.004, hand_initial[2]]
        output2 = output1.parent / "round2.glb"
        proc2, report2 = _run_json_script(
            BONE_EDIT_SCRIPT,
            {
                "input_glb": str(output1),
                "output_glb": str(output2),
                "source_blend": str(output1.parent / "round2.blend"),
                "source_sha256": _sha256(output1),
                "weight_policy": "preserve",
                "edits": [{"bone": "hand.R", "tail": hand_round2}],
            },
            output1.parent,
            "bone_edit_round2",
        )
        self.assertEqual(proc2.returncode, 0, (proc2.stderr or proc2.stdout)[-1600:])
        self.assertTrue(report2.get("ok"), report2.get("error"))
        record2 = _rest_records(output2)[0]
        after2 = endpoints(record2)
        for name in before:
            if name in {"upper_arm.R", "forearm.R", "hand.R"}:
                continue
            for endpoint in ("head", "tail"):
                self.assertLessEqual(_distance(before[name][endpoint], after2[name][endpoint]), 0.0001, f"round2 {name}.{endpoint}")
        for name, value in axes(initial).items():
            if name in {"upper_arm.R", "forearm.R", "hand.R"} or value is None:
                continue
            self.assertEqual(record2["bones"][name].get("axes"), value, f"round2 {name}")
        self.assertLessEqual(_distance(after2["upper_arm.R"]["tail"], after2["forearm.R"]["head"]), 1e-6)
        self.assertLessEqual(_distance(after2["forearm.R"]["tail"], after2["hand.R"]["head"]), 1e-6)
        self.assertEqual(report2.get("rest_record"), record2)

    def test_pipeline_artifact_recovery_uses_report_then_editable_blend(self) -> None:
        self.assertEqual(self.bind_proc.returncode, 0, (self.bind_proc.stderr or self.bind_proc.stdout)[-1600:])
        original = _rest_records(self.rigged)[0]
        stripped = self.root / "artifact_recovery" / "model.glb"
        stripped.parent.mkdir(parents=True, exist_ok=True)
        _strip_rest_extras(self.rigged, stripped)
        report_path = stripped.parent / "reports" / "bind_report.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        legacy_report = copy.deepcopy(self.bind_report)
        legacy_report.pop("rest_record", None)
        legacy_report.pop("rest_record_sha256", None)
        legacy_report.pop("rest_pose", None)
        legacy_report["output_glb_sha256"] = _sha256(stripped)
        report_path.write_text(json.dumps(legacy_report, ensure_ascii=False, indent=2), encoding="utf-8")

        from warfire_asset_studio.config import load_settings
        from warfire_asset_studio.pipeline import _recover_rest_record_from_version_artifacts

        settings = load_settings(repo_root=REPO, workspace_root=self.root / "artifact_workspace", api_token="t", blender_path=BLENDER, godot_path=GODOT)
        version = {"version": "v0002", "glb_path": str(stripped), "manifest_path": str(stripped.parent / "manifest.json")}
        manifest = {"files": [{"role": "bind_report", "path": "reports/bind_report.json", "sha256": _sha256(report_path)}]}
        recovered = _recover_rest_record_from_version_artifacts(
            settings,
            source_version=version,
            source_manifest=manifest,
            source_glb=stripped,
            template=_load_template(),
            job_dir=self.root / "artifact_job_report",
        )
        self.assertIsNotNone(recovered)
        record, source = recovered
        self.assertEqual(source, "bind_report.json_recovered")
        self.assertEqual(record.get("provenance"), "bind_report_unverified")
        self.assertTrue(record.get("estimated"))
        self.assertEqual(
            {item.get("tail_source") for item in record["bones"].values()},
            {"bind_report_unverified"},
        )
        for name, item in original["bones"].items():
            for endpoint in ("head", "tail"):
                self.assertLessEqual(
                    _distance(
                        original["joints"][item[f"{endpoint}_joint"]],
                        record["joints"][record["bones"][name][f"{endpoint}_joint"]],
                    ),
                    0.0001,
                    f"report recovery {name}.{endpoint}",
                )

        # Manifest record fallback must validate against the actual GLB.
        recovered_manifest = _recover_rest_record_from_version_artifacts(
            settings,
            source_version=version,
            source_manifest={"rest_record": original, "rest_record_sha256": record_sha256(original)},
            source_glb=stripped,
            template=_load_template(),
            job_dir=self.root / "artifact_job_manifest",
        )
        self.assertIsNotNone(recovered_manifest)
        self.assertEqual(recovered_manifest[1], "manifest_rest_record_recovered")
        self.assertEqual(recovered_manifest[0], original)

        # With neither manifest metadata nor a report, editable.blend is used.
        report_path.unlink()
        blend_path = stripped.parent / "editable.blend"
        shutil.copy2(self.root / "bound" / "editable.blend", blend_path)
        manifest_blend = {"files": [{"role": "editable_blend", "path": "editable.blend", "sha256": _sha256(blend_path)}]}
        recovered_blend = _recover_rest_record_from_version_artifacts(
            settings,
            source_version=version,
            source_manifest=manifest_blend,
            source_glb=stripped,
            template=_load_template(),
            job_dir=self.root / "artifact_job_blend",
        )
        self.assertIsNotNone(recovered_blend)
        blend_record, blend_source = recovered_blend
        self.assertEqual(blend_source, "editable_blend_recovered")
        self.assertFalse(blend_record.get("estimated"))
        for name, item in original["bones"].items():
            for endpoint in ("head", "tail"):
                self.assertLessEqual(
                    _distance(
                        original["joints"][item[f"{endpoint}_joint"]],
                        blend_record["joints"][blend_record["bones"][name][f"{endpoint}_joint"]],
                    ),
                    0.0001,
                    f"blend recovery {name}.{endpoint}",
                )

    def test_scaled_parent_and_multi_skin_are_validated_against_inverse_bind_matrices(self) -> None:
        self.assertTrue(self.rigged.is_file())
        doc = _read_glb_json(self.rigged)
        nodes = doc.get("nodes", [])
        skins = doc.get("skins", [])
        self.assertTrue(skins)
        mesh_node_index = next((index for index, node in enumerate(nodes) if node.get("skin") is not None and node.get("mesh") is not None), None)
        self.assertIsNotNone(mesh_node_index)
        duplicate_skin = copy.deepcopy(skins[0])
        skins.append(duplicate_skin)
        duplicate_skin_index = len(skins) - 1
        duplicate_mesh = copy.deepcopy(nodes[int(mesh_node_index)])
        duplicate_mesh["name"] = f"{duplicate_mesh.get('name', 'mesh')}_multi_skin"
        duplicate_mesh["skin"] = duplicate_skin_index
        duplicate_mesh_index = len(nodes)
        nodes.append(duplicate_mesh)
        scene = doc["scenes"][doc.get("scene", 0)]
        roots = list(scene.get("nodes") or [])
        parent_index = len(nodes)
        nodes.append({
            "name": "R10_ScaledParent",
            "translation": [0.31, -0.27, 0.19],
            "rotation": [0.0, 0.2588190451, 0.0, 0.9659258263],
            "scale": [0.73, 0.73, 0.73],
            "children": roots + [duplicate_mesh_index],
        })
        scene["nodes"] = [parent_index]
        wrapped = self.root / "wrapped" / "scaled-multi.glb"
        wrapped.parent.mkdir(parents=True, exist_ok=True)
        _rewrite_glb_json(self.rigged, wrapped, doc)
        report = _inspect_glb(wrapped)
        self.assertTrue(report.get("ok"), report.get("errors"))
        self.assertEqual((report.get("rig") or {}).get("rest_metadata", {}).get("status"), "valid_v2")

    def test_metadata_free_same_armature_multi_skin_is_not_terminal_and_infers_candidate(self) -> None:
        from warfire_asset_studio.glb_inspect import infer_rest_record_from_glb, validate_rest_record_against_glb

        template = _load_template()
        for label, joint_subset in (("same_joint_set", None), ("same_armature_subset", 2)):
            with self.subTest(case=label):
                raw = self.root / "multi_skin_probe" / f"{label}_raw.glb"
                source = self.root / "multi_skin_probe" / f"{label}.glb"
                raw.parent.mkdir(parents=True, exist_ok=True)
                _same_armature_second_skin_variant(self.rigged, raw, joint_subset=joint_subset)
                _strip_rest_extras(raw, source)
                report = _inspect_glb(source)
                self.assertTrue(report.get("ok"), report.get("errors"))
                rig = report.get("rig") or {}
                self.assertEqual(rig.get("binding_mode"), "multi_skin")
                self.assertEqual((rig.get("rest_metadata") or {}).get("status"), "missing")
                self.assertFalse(
                    rig.get("terminal_multi_skin_assembly"),
                    "同 armature 的多 skin（相同或子集 joint 节点）不是终态组合",
                )
                inferred, _armature_name = infer_rest_record_from_glb(source, template=template)
                self.assertTrue(inferred.get("estimated"))
                self.assertEqual(len(inferred.get("bones") or {}), 18)
                self.assertEqual(validate_rest_record_against_glb(source, inferred, template=template), [])

        terminal_raw = self.root / "multi_skin_probe" / "independent_armature_raw.glb"
        terminal_source = self.root / "multi_skin_probe" / "independent_armature.glb"
        _unrecorded_second_skin_variant(self.rigged, terminal_raw, joint_name="R10_IndependentJoint")
        _strip_rest_extras(terminal_raw, terminal_source)
        terminal_report = _inspect_glb(terminal_source)
        self.assertTrue(terminal_report.get("ok"), terminal_report.get("errors"))
        terminal_rig = terminal_report.get("rig") or {}
        self.assertEqual(terminal_rig.get("binding_mode"), "multi_skin")
        self.assertEqual((terminal_rig.get("rest_metadata") or {}).get("status"), "missing")
        self.assertTrue(terminal_rig.get("terminal_multi_skin_assembly"))
        with self.assertRaisesRegex(ValueError, "主 skin 之外的 joint"):
            infer_rest_record_from_glb(terminal_source, template=template)

    def test_bone_edit_roundtrip_preserves_parent_transform_and_weight_policies(self) -> None:
        self.assertTrue(self.rigged.is_file())
        doc = _read_glb_json(self.rigged)
        nodes = doc.get("nodes", [])
        skins = doc.get("skins", [])
        mesh_node_index = next(index for index, node in enumerate(nodes) if node.get("skin") is not None and node.get("mesh") is not None)
        duplicate_skin = copy.deepcopy(skins[0])
        skins.append(duplicate_skin)
        duplicate_mesh = copy.deepcopy(nodes[mesh_node_index])
        duplicate_mesh["name"] = f"{duplicate_mesh.get('name', 'mesh')}_multi_skin"
        duplicate_mesh["skin"] = len(skins) - 1
        duplicate_mesh_index = len(nodes)
        nodes.append(duplicate_mesh)
        scene = doc["scenes"][doc.get("scene", 0)]
        roots = list(scene.get("nodes") or [])
        parent_index = len(nodes)
        nodes.append({
            "name": "R10_EditScaledParent",
            "translation": [0.31, -0.27, 0.19],
            "rotation": [0.0, 0.2588190451, 0.0, 0.9659258263],
            "scale": [0.73, 0.73, 0.73],
            "children": roots + [duplicate_mesh_index],
        })
        scene["nodes"] = [parent_index]
        wrapped = self.root / "wrapped_edit" / "scaled-multi.glb"
        wrapped.parent.mkdir(parents=True, exist_ok=True)
        _rewrite_glb_json(self.rigged, wrapped, doc)
        input_report = _inspect_glb(wrapped)
        self.assertTrue(input_report.get("ok"), input_report.get("errors"))
        record = _rest_records(wrapped)[0]
        hand_joint = record["bones"]["hand.L"]["tail_joint"]
        target_tail = list(record["joints"][hand_joint])
        target_tail[0] = float(target_tail[0]) + 0.01
        for policy in ("preserve", "local", "full"):
            output = self.root / "wrapped_edit" / f"{policy}.glb"
            proc, report = _run_json_script(
                BONE_EDIT_SCRIPT,
                {
                    "input_glb": str(wrapped),
                    "output_glb": str(output),
                    "source_blend": str(output.parent / f"{policy}.blend"),
                    "source_sha256": _sha256(wrapped),
                    "weight_policy": policy,
                    "locked_regions": [{"center": [0.0, 0.0, 0.0], "radius": 0.05, "label": "r10"}],
                    "edits": [{"bone": "hand.L", "tail": target_tail}],
                },
                output.parent,
                f"bone_edit_{policy}",
            )
            self.assertEqual(proc.returncode, 0, (policy, (proc.stderr or proc.stdout)[-1600:]))
            self.assertTrue(report.get("ok"), (policy, report.get("error")))
            output_report = _inspect_glb(output)
            self.assertTrue(output_report.get("ok"), (policy, output_report.get("errors")))
            self.assertEqual((output_report.get("rig") or {}).get("rest_metadata", {}).get("status"), "valid_v2", policy)
            self.assertEqual((report.get("weight_migration") or {}).get("policy"), policy)

    def test_bone_edit_preserves_sub_tolerance_node_offsets_and_rejects_over_tolerance(self) -> None:
        original = _rest_records(self.rigged)[0]
        hips_joint = original["bones"]["hips"]["head_joint"]
        base_hips = list(original["joints"][hips_joint])

        for delta, should_pass in ((0.00005, True), (0.00015, False)):
            doc = _read_glb_json(self.rigged)
            for node in doc["nodes"]:
                if str(node.get("name") or "") == "hips":
                    translation = list(node.get("translation") or [0.0, 0.0, 0.0])
                    translation[0] = float(translation[0]) + delta
                    node["translation"] = translation
                    break
            shifted = self.root / "node_offset" / f"hips_{delta}.glb"
            shifted.parent.mkdir(parents=True, exist_ok=True)
            _rewrite_glb_json(self.rigged, shifted, doc)
            report = _inspect_glb(shifted)
            self.assertEqual(bool(report.get("ok")), should_pass, (delta, report.get("errors")))
            if not should_pass:
                output = shifted.parent / f"rejected_{delta}.glb"
                proc, edit_report = _run_json_script(
                    BONE_EDIT_SCRIPT,
                    {
                        "input_glb": str(shifted), "output_glb": str(output),
                        "source_blend": str(output.parent / "rejected.blend"),
                        "source_sha256": _sha256(shifted), "weight_policy": "preserve",
                        "edits": [{"bone": "hand.L", "tail": [float(original["bones"]["hand.L"]["tail"][0]) + 0.01, float(original["bones"]["hand.L"]["tail"][1]), float(original["bones"]["hand.L"]["tail"][2])]}],
                    },
                    output.parent, "rejected",
                )
                self.assertNotEqual(proc.returncode, 0)
                self.assertFalse(edit_report.get("ok"))
                self.assertFalse(output.exists())
                continue
            output = shifted.parent / f"preserved_{delta}.glb"
            tail = list(original["bones"]["hand.L"]["tail"])
            tail[0] = float(tail[0]) + 0.01
            proc, edit_report = _run_json_script(
                BONE_EDIT_SCRIPT,
                {
                    "input_glb": str(shifted), "output_glb": str(output),
                    "source_blend": str(output.parent / "preserved.blend"),
                    "source_sha256": _sha256(shifted), "weight_policy": "preserve",
                    "edits": [{"bone": "hand.L", "tail": tail}],
                },
                output.parent, "preserved",
            )
            self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout)[-1200:])
            self.assertTrue(edit_report.get("ok"), edit_report.get("error"))
            output_report = _inspect_glb(output)
            self.assertTrue(output_report.get("ok"), output_report.get("errors"))
            output_record = _rest_records(output)[0]
            preserved_hips = output_record["joints"][output_record["bones"]["hips"]["head_joint"]]
            self.assertLessEqual(_distance(preserved_hips, [base_hips[0] + delta, base_hips[1], base_hips[2]]), 1e-5)

    def test_inspector_rejects_corrupt_v2_signature_and_node_mismatch(self) -> None:
        doc = _read_glb_json(self.rigged)
        changed = False
        for node in doc.get("nodes", []):
            extras = node.get("extras")
            if not isinstance(extras, dict) or "was_bone_rest" not in extras:
                continue
            record = json.loads(extras["was_bone_rest"]) if isinstance(extras["was_bone_rest"], str) else extras["was_bone_rest"]
            record["signature"] = "sha256:" + "0" * 64
            extras["was_bone_rest"] = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
            changed = True
            break
        self.assertTrue(changed)
        corrupt = self.root / "corrupt-inspect" / "bad-signature.glb"
        corrupt.parent.mkdir(parents=True, exist_ok=True)
        _rewrite_glb_json(self.rigged, corrupt, doc)
        report = _inspect_glb(corrupt)
        self.assertFalse(report.get("ok"))
        metadata = (report.get("rig") or {}).get("rest_metadata") or {}
        self.assertEqual(metadata.get("status"), "invalid")
        self.assertTrue(any("signature_mismatch" in item for item in metadata.get("errors") or []))

    def test_bone_edit_rejects_corrupt_v2_rest_metadata(self) -> None:
        self.assertTrue(self.rigged.is_file())
        corrupt = self.root / "corrupt" / "input.glb"
        corrupt.parent.mkdir(parents=True, exist_ok=True)
        doc = _read_glb_json(self.rigged)
        injected = False
        for node in doc.get("nodes", []):
            if "Armature" in str(node.get("name") or ""):
                node.setdefault("extras", {})["was_bone_rest"] = json.dumps(
                    {
                        "schema_version": 2,
                        "coordinate_space": "armature_local_gltf",
                        "signature": "deliberately-wrong",
                        "joints": {"joint.bad": [99.0, 99.0, 99.0]},
                        "bones": {"hips": {"head": [99.0, 99.0, 99.0], "tail": [99.0, 99.0, 99.0]}},
                    },
                    separators=(",", ":"),
                )
                injected = True
                break
        self.assertTrue(injected, "未找到 armature 节点用于注入损坏元数据")
        _rewrite_glb_json(self.rigged, corrupt, doc)
        output = self.root / "corrupt" / "out.glb"
        proc, report = _run_json_script(
            BONE_EDIT_SCRIPT,
            {
                "input_glb": str(corrupt),
                "output_glb": str(output),
                "source_blend": str(output.parent / "out.blend"),
                "source_sha256": __import__("hashlib").sha256(corrupt.read_bytes()).hexdigest(),
                "weight_policy": "preserve",
                "edits": [{"bone": "hand.R", "tail": [0.0, 1.25, 0.95]}],
            },
            output.parent,
            "corrupt_edit",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(report.get("ok"))
        self.assertIn("was_bone_rest", str(report.get("error") or ""))
        self.assertFalse(output.exists())


@unittest.skipUnless(MANNEQUIN_STATIC.is_file() and Path(BLENDER).is_file() and Path(GODOT).is_file(), "缺少 Blender/Godot 或人偶夹具")
class Round10RestPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r10_rest_pipeline_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        from warfire_asset_studio.api import create_app
        from warfire_asset_studio.config import load_settings

        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            api_token=TOKEN,
            blender_path=BLENDER,
            godot_path=GODOT,
        )
        self.app = create_app(self.settings)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _client(self) -> TestClient:
        return TestClient(self.app)

    def _wait_job(self, client: TestClient, job_id: str, timeout: float = 300.0) -> dict:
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

    def _job(self, client: TestClient, payload: dict) -> dict:
        response = client.post("/api/jobs", headers=AUTH, json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        return self._wait_job(client, response.json()["id"])

    def test_rig_manifest_glb_rest_and_default_preserve_policy(self) -> None:
        source = self.root / "private" / "mannequin_static.glb"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(MANNEQUIN_STATIC.read_bytes())
        source_before = source.read_bytes()
        with self._client() as client:
            response = client.post(
                "/api/assets/import",
                params={"filename": source.name, "name": "R10 Rest Contract", "kind": "humanoid"},
                headers=AUTH,
                content=source.read_bytes(),
            )
            self.assertEqual(response.status_code, 200, response.text)
            asset_id = response.json()["asset"]["id"]
            calibration_draft = create_confirmed_draft(
                client, asset_id, headers=AUTH, template_id=TEMPLATE_ID,
            )
            rig_payload = {
                "type": "rig", "asset_id": asset_id,
                "params": rig_params(calibration_draft, template_id=TEMPLATE_ID),
            }
            rig = self._job(client, rig_payload)
            self.assertEqual(rig["state"], "passed", rig.get("error_message"))
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            version = next(item for item in detail["versions"] if item["version"] == "v0002")
            manifest = version["manifest"]
            record = manifest.get("rest_record")
            self.assertIsInstance(record, dict)
            self.assertEqual(manifest.get("rest_record_sha256"), record_sha256(record))
            self.assertEqual(record.get("schema_version"), 2)
            self.assertEqual(manifest.get("inspection", {}).get("rig", {}).get("rest_metadata", {}).get("status"), "valid_v2")
            self.assertEqual(_rest_records(Path(version["glb_path"])), [record])
            self.assertEqual(source.read_bytes(), source_before)

            elbow_joint = record["bones"]["forearm.R"]["head_joint"]
            elbow = [float(v) for v in record["joints"][elbow_joint]]
            moved = [elbow[0] + 0.010, elbow[1], elbow[2]]
            edit_params = {
                "source_version": "v0002",
                "coordinate_space": "gltf_yup_world",
                "weight_policy": "preserve",
                "edits": [
                    {"bone": "upper_arm.R", "tail": moved},
                    {"bone": "forearm.R", "head": moved},
                ],
            }
            edited = self._job(client, {"type": "bone_edit", "asset_id": asset_id, "params": edit_params})
            self.assertEqual(edited["state"], "passed", edited.get("error_message"))
            self.assertEqual(edited["result"]["version"], "v0003")
            detail2 = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            candidate = next(item for item in detail2["versions"] if item["version"] == "v0003")
            candidate_manifest = candidate["manifest"]
            bone_edit = candidate_manifest["bone_edit"]
            self.assertEqual(bone_edit.get("weight_policy"), "preserve")
            migration = bone_edit["weight_migration"]
            self.assertEqual(migration.get("policy"), "preserve")
            self.assertFalse(migration.get("recalculated"))
            self.assertTrue(migration.get("preserved"))
            self.assertEqual(migration.get("changed_vertices"), 0)
            self.assertEqual(migration.get("before_digest"), migration.get("after_digest"))
            self.assertEqual(bone_edit.get("changed_bones"), ["forearm.R", "upper_arm.R"])
            edited_record = candidate_manifest["rest_record"]
            self.assertEqual(candidate_manifest.get("rest_record_sha256"), record_sha256(edited_record))
            self.assertEqual(_rest_records(Path(candidate["glb_path"])), [edited_record])
            for name, before in bone_edit["source_rest_pose"].items():
                if name in {"forearm.R", "upper_arm.R"}:
                    continue
                after = bone_edit["rest_pose"][name]
                for endpoint in ("head", "tail"):
                    self.assertLessEqual(_distance(before[endpoint], after[endpoint]), 0.0001, name)
            self.assertLessEqual(_distance(bone_edit["rest_pose"]["hips"]["tail"], bone_edit["rest_pose"]["spine"]["head"]), 0.0001)

            confirmed = client.post(
                f"/api/assets/{asset_id}/versions/v0003/confirm",
                headers=AUTH,
                json={"actor": "r10-test", "reason": "preserve policy verification"},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)

            # Same input and policy must reuse the exact candidate; the older
            # r7/toolchain cache cannot match the r8 v2 contract key.
            replay = self._job(client, {"type": "bone_edit", "asset_id": asset_id, "params": edit_params})
            self.assertEqual(replay["state"], "passed", replay.get("error_message"))
            self.assertTrue(replay["result"]["cache_hit"], replay["result"])
            self.assertEqual(replay["result"]["version"], "v0003")

            same = self._job(
                client,
                {
                    "type": "bone_edit",
                    "asset_id": asset_id,
                    "params": {
                        "source_version": "v0002",
                        "coordinate_space": "gltf_yup_world",
                        "weight_policy": "preserve",
                        "edits": [{"bone": "forearm.R", "head": elbow}],
                    },
                },
            )
            self.assertEqual(same["state"], "failed")
            detail3 = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail3["latest_version"], "v0003")
            self.assertFalse(any(item["version"] == "v0004" for item in detail3["versions"]))

            # Explicit local recalculation protects the requested lock region.
            foot_joint = edited_record["bones"]["foot.L"]["tail_joint"]
            foot_center = [float(v) for v in edited_record["joints"][foot_joint]]
            hand_joint = edited_record["bones"]["hand.L"]["tail_joint"]
            hand_tail = [float(v) for v in edited_record["joints"][hand_joint]]
            local = self._job(
                client,
                {
                    "type": "bone_edit",
                    "asset_id": asset_id,
                    "params": {
                        "source_version": "v0003",
                        "coordinate_space": "gltf_yup_world",
                        "weight_policy": "local",
                        "locked_regions": [{"center": foot_center, "radius": 0.08, "label": "左足保护"}],
                        "edits": [{"bone": "hand.L", "tail": [hand_tail[0] + 0.015, hand_tail[1], hand_tail[2]]}],
                    },
                },
            )
            self.assertEqual(local["state"], "passed", local.get("error_message"))
            local_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            local_version = next(item for item in local_detail["versions"] if item["version"] == local["result"]["version"])
            local_edit = local_version["manifest"]["bone_edit"]
            local_migration = local_edit["weight_migration"]
            self.assertEqual(local_edit["weight_policy"], "local")
            self.assertTrue(local_migration["recalculated"])
            self.assertGreater(local_migration.get("locked_vertices", 0), 0)
            self.assertEqual(local_migration.get("locked_vertices_changed"), 0)
            self.assertEqual(local_migration.get("method"), "local_vertex_envelope")
            self.assertFalse(local_migration.get("mesh_clone_created"))
            self.assertFalse(local_migration.get("full_mesh_recompute"))
            self.assertGreater(int(local_migration.get("processed_vertices", 0)), 0)
            local_vertices = int(local_migration.get("weight_validation", {}).get("vertices", 0))
            self.assertGreater(local_vertices, 0)
            self.assertGreater(int(local_migration.get("changed_vertices", 0)), 0)
            self.assertLess(int(local_migration.get("changed_vertices", 0)), local_vertices)
            self.assertEqual(local_migration.get("cross_limb_weight_before"), local_migration.get("cross_limb_weight_after"))
            local_version_name = str(local["result"]["version"])
            local_before = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            local_row_before = next(item for item in local_before["versions"] if item["version"] == local_version_name)
            self.assertEqual(local_row_before["state"], "candidate")
            self.assertEqual(local_before["latest_version"], "v0003")

            # A failing follow-up edit must not mutate the existing candidate,
            # its manifest or the active latest pointer.
            failed = self._job(
                client,
                {
                    "type": "bone_edit",
                    "asset_id": asset_id,
                    "params": {
                        "source_version": "v0003",
                        "coordinate_space": "gltf_yup_world",
                        "weight_policy": "preserve",
                        "edits": [
                            {"bone": "neck", "head": [0.31, 1.51, 0.02]},
                            {"bone": "spine", "tail": [0.32, 1.51, 0.02]},
                        ],
                    },
                },
            )
            self.assertEqual(failed["state"], "failed")
            local_after_failure = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            local_row_after = next(item for item in local_after_failure["versions"] if item["version"] == local_version_name)
            self.assertEqual(local_row_after["state"], "candidate")
            self.assertEqual(local_row_after["artifact_sha256"], local_row_before["artifact_sha256"])
            self.assertEqual(local_after_failure["latest_version"], "v0003")
            self.assertEqual(len(local_after_failure["versions"]), len(local_before["versions"]))

            confirmed_local = client.post(
                f"/api/assets/{asset_id}/versions/{local_version_name}/confirm",
                headers=AUTH,
                json={"actor": "r10-test", "reason": "confirm local policy candidate"},
            )
            self.assertEqual(confirmed_local.status_code, 200, confirmed_local.text)
            self.assertEqual(client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["latest_version"], local_version_name)

            right_hand_joint = edited_record["bones"]["hand.R"]["tail_joint"]
            right_hand_tail = [float(v) for v in edited_record["joints"][right_hand_joint]]
            full = self._job(
                client,
                {
                    "type": "bone_edit",
                    "asset_id": asset_id,
                    "params": {
                        "source_version": "v0003",
                        "coordinate_space": "gltf_yup_world",
                        "weight_policy": "full",
                        "locked_regions": [{"center": foot_center, "radius": 0.08, "label": "左足保护"}],
                        "edits": [{"bone": "hand.R", "tail": [right_hand_tail[0], right_hand_tail[1] + 0.015, right_hand_tail[2]]}],
                    },
                },
            )
            self.assertEqual(full["state"], "passed", full.get("error_message"))
            full_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            full_version = next(item for item in full_detail["versions"] if item["version"] == full["result"]["version"])
            full_migration = full_version["manifest"]["bone_edit"]["weight_migration"]
            self.assertTrue(full_migration["recalculated"])
            self.assertEqual(full_migration.get("policy"), "full")
            self.assertGreater(full_migration.get("locked_vertices", 0), 0)
            self.assertEqual(full_migration.get("locked_vertices_changed"), 0)

    def test_mesh_repair_gate_uses_actual_skin_and_allows_unskinned_nonse_static_kinds(self) -> None:
        cases = [
            ("humanoid", MANNEQUIN_STATIC),
            ("unit", MANNEQUIN_STATIC),
            ("equipment", BOB_STATIC),
            ("mount", BOB_STATIC),
            ("vehicle", BOB_STATIC),
            ("chariot", BOB_STATIC),
        ]
        with self._client() as client:
            for index, (kind, source) in enumerate(cases):
                imported = client.post(
                    "/api/assets/import",
                    params={"filename": f"r10_repair_{index}.glb", "name": f"R10 静态修复 {kind}", "kind": kind},
                    headers=AUTH,
                    content=source.read_bytes(),
                )
                self.assertEqual(imported.status_code, 200, (kind, imported.text))
                asset_id = imported.json()["asset"]["id"]
                job = self._job(client, {
                    "type": "mesh_repair",
                    "asset_id": asset_id,
                    "params": {
                        "source_version": "v0001",
                        "fill_holes": False,
                        "recalc_normals": False,
                        "decimate": True,
                        "decimate_ratio": 0.85,
                        "preview": True,
                    },
                })
                self.assertEqual(job["state"], "passed", (kind, job.get("error_message")))
                self.assertTrue(job["result"].get("candidate"), job["result"])
                detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                self.assertEqual(detail["latest_version"], "v0001", kind)
                self.assertTrue(any(v["operation"] == "mesh_repair" for v in detail["versions"]), kind)

            legacy = client.post(
                "/api/assets/import",
                params={"filename": "r10_repair_skinned_legacy.glb", "name": "R10 有皮肤缺 v2", "kind": "humanoid"},
                headers=AUTH,
                content=MANNEQUIN_RIG.read_bytes(),
            )
            self.assertEqual(legacy.status_code, 200, legacy.text)
            legacy_id = legacy.json()["asset"]["id"]
            jobs_before = client.get("/api/jobs", headers=AUTH).json()
            rejected = client.post(
                "/api/jobs",
                headers=AUTH,
                json={
                    "type": "mesh_repair",
                    "asset_id": legacy_id,
                    "params": {"source_version": "v0001", "fill_holes": True, "preview": True},
                },
            )
            self.assertEqual(rejected.status_code, 409, rejected.text)
            self.assertIn("was_bone_rest", rejected.json()["detail"])
            self.assertEqual(client.get("/api/jobs", headers=AUTH).json(), jobs_before)
            legacy_detail = client.get(f"/api/assets/{legacy_id}", headers=AUTH).json()
            self.assertEqual([v["version"] for v in legacy_detail["versions"]], ["v0001"])

    def test_unconfirmed_estimated_candidate_cannot_feed_any_derived_publish(self) -> None:
        from warfire_asset_studio.pipeline import _manifest_matches_version

        source = self.root / "private" / "mannequin_rig_derived_gate.glb"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(MANNEQUIN_RIG.read_bytes())
        stroke = {
            "bone": "forearm.R", "center": [-0.6, 1.38, 0.0], "radius": 0.25,
            "strength": 0.4, "mode": "add", "mesh": "Mannequin",
        }
        with self._client() as client:
            imported = client.post(
                "/api/assets/import",
                params={"filename": source.name, "name": "R10 Derived Gate", "kind": "humanoid"},
                headers=AUTH,
                content=source.read_bytes(),
            )
            self.assertEqual(imported.status_code, 200, imported.text)
            asset_id = imported.json()["asset"]["id"]
            rig = self._job(client, {"type": "rig", "asset_id": asset_id, "params": {"template_id": TEMPLATE_ID}})
            self.assertEqual(rig["state"], "passed", rig.get("error_message"))
            self.assertTrue(rig["result"].get("candidate"))
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0001")
            versions_before = {item["version"]: item["state"] for item in detail["versions"]}
            record = next(item for item in detail["versions"] if item["version"] == "v0002")["manifest"]["rest_record"]
            hand_head = list(record["joints"][record["bones"]["hand.R"]["head_joint"]])
            operations = [
                ("equip", {"preview": False}),
                ("actions", {"actions": ["idle"], "action_policy": "only_missing"}),
                ("action", {"actions": ["idle"], "action_policy": "only_missing"}),
                ("weight_edit", {"strokes": [stroke], "preview": False}),
                ("mesh_repair", {"fill_holes": True, "preview": False}),
                ("bone_edit", {
                    "coordinate_space": "gltf_yup_world",
                    "edits": [{"bone": "hand.R", "head": [hand_head[0] + 0.001, hand_head[1], hand_head[2]]}],
                }),
            ]
            for job_type, params in operations:
                response = client.post(
                    "/api/jobs", headers=AUTH,
                    json={"type": job_type, "asset_id": asset_id, "params": {"source_version": "v0002", **params}},
                )
                if response.status_code == 200:
                    failed = self._wait_job(client, response.json()["id"], timeout=90)
                    self.assertEqual(failed["state"], "failed", (job_type, failed))
                    self.assertIn("rest", str(failed.get("error_message") or "").lower(), (job_type, failed))
                else:
                    self.assertGreaterEqual(response.status_code, 400, (job_type, response.text))
                current = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                self.assertEqual(current["latest_version"], "v0001", job_type)
                self.assertEqual({item["version"]: item["state"] for item in current["versions"]}, versions_before, job_type)
                self.assertEqual(current["versions"][0]["state"] if current["versions"][0]["version"] == "v0002" else next(v for v in current["versions"] if v["version"] == "v0002")["state"], "candidate")

            confirmed = client.post(
                f"/api/assets/{asset_id}/versions/v0002/confirm", headers=AUTH,
                json={"actor": "r10-test", "reason": "confirm estimated rest before derived preview"},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            preview = self._job(client, {
                "type": "weight_edit", "asset_id": asset_id,
                "params": {"source_version": "v0002", "strokes": [stroke], "preview": True},
            })
            self.assertEqual(preview["state"], "passed", preview.get("error_message"))
            self.assertTrue(preview["result"].get("candidate"))
            preview_version = str(preview["result"]["version"])
            detail_after_preview = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail_after_preview["latest_version"], "v0002")
            preview_row = next(item for item in detail_after_preview["versions"] if item["version"] == preview_version)
            manifest = preview_row["manifest"]
            self.assertTrue(manifest.get("rest_estimated"))
            self.assertTrue(manifest.get("rest_confirmation_required"))
            self.assertEqual(manifest.get("rest_confirmation_status"), "confirmed")
            self.assertTrue(_manifest_matches_version(preview_row, manifest, expected_cache_key=preview_row.get("cache_key"), expected_parent_version="v0002"))

            promoted = self._job(client, {
                "type": "weight_edit", "asset_id": asset_id,
                "params": {"source_version": "v0002", "strokes": [stroke], "preview": False},
            })
            self.assertEqual(promoted["state"], "passed", promoted.get("error_message"))
            self.assertEqual(promoted["result"]["version"], preview_version)
            final_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(final_detail["latest_version"], preview_version)
            final_row = next(item for item in final_detail["versions"] if item["version"] == preview_version)
            self.assertTrue(_manifest_matches_version(final_row, final_row["manifest"], expected_cache_key=final_row.get("cache_key"), expected_parent_version="v0002"))

    def test_legacy_import_derived_operations_fail_before_blender(self) -> None:
        source = self.root / "private" / "mannequin_rig_legacy_chain.glb"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(MANNEQUIN_RIG.read_bytes())
        stroke = {
            "bone": "forearm.R", "center": [-0.6, 1.38, 0.0], "radius": 0.25,
            "strength": 0.4, "mode": "add", "mesh": "Mannequin",
        }
        operations = [
            ("equip", {"preview": False}),
            ("actions", {"actions": ["idle"], "action_policy": "only_missing"}),
            ("action", {"actions": ["idle"], "action_policy": "only_missing"}),
            ("weight_edit", {"strokes": [stroke], "preview": False}),
            ("mesh_repair", {"fill_holes": True, "preview": False}),
        ]
        with self._client() as client:
            imported = client.post(
                "/api/assets/import",
                params={"filename": source.name, "name": "R10 Legacy Derived", "kind": "humanoid"},
                headers=AUTH,
                content=source.read_bytes(),
            )
            self.assertEqual(imported.status_code, 200, imported.text)
            asset_id = imported.json()["asset"]["id"]
            for job_type, params in operations:
                response = client.post(
                    "/api/jobs", headers=AUTH,
                    json={"type": job_type, "asset_id": asset_id, "params": {"source_version": "v0001", **params}},
                )
                if response.status_code == 200:
                    failed = self._wait_job(client, response.json()["id"], timeout=90)
                    self.assertEqual(failed["state"], "failed", (job_type, failed))
                    self.assertIn("rest", str(failed.get("error_message") or "").lower(), (job_type, failed))
                else:
                    self.assertGreaterEqual(response.status_code, 400, (job_type, response.text))
                detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                self.assertEqual(detail["latest_version"], "v0001", job_type)
                self.assertEqual([item["version"] for item in detail["versions"]], ["v0001"], job_type)

            terminal_raw = self.root / "private" / "terminal_multi_skin_raw.glb"
            terminal_source = self.root / "private" / "terminal_multi_skin.glb"
            _unrecorded_second_skin_variant(MANNEQUIN_RIG, terminal_raw, joint_name="terminal_joint")
            _strip_rest_extras(terminal_raw, terminal_source)
            terminal_inspect = _inspect_glb(terminal_source)
            self.assertTrue(terminal_inspect.get("ok"), terminal_inspect.get("errors"))
            terminal_rig = terminal_inspect.get("rig") or {}
            self.assertEqual(terminal_rig.get("binding_mode"), "multi_skin")
            self.assertEqual((terminal_rig.get("rest_metadata") or {}).get("status"), "missing")
            self.assertTrue(terminal_rig.get("terminal_multi_skin_assembly"))
            terminal_import = client.post(
                "/api/assets/import",
                params={"filename": terminal_source.name, "name": "R10 Terminal Multi-Skin", "kind": "chariot"},
                headers=AUTH,
                content=terminal_source.read_bytes(),
            )
            self.assertEqual(terminal_import.status_code, 200, terminal_import.text)
            terminal_id = terminal_import.json()["asset"]["id"]
            terminal_operations = [
                ("rig", {"template_id": TEMPLATE_ID}),
                ("equip", {"preview": False}),
                ("actions", {"actions": ["idle"], "action_policy": "only_missing"}),
                ("action", {"actions": ["idle"], "action_policy": "only_missing"}),
                ("weight_edit", {"strokes": [stroke], "preview": False}),
                ("mesh_repair", {"fill_holes": True, "preview": False}),
                ("bone_edit", {
                    "coordinate_space": "gltf_yup_world",
                    "edits": [{"bone": "hips", "head": [0.0, 1.0, 0.0]}],
                }),
            ]
            for job_type, params in terminal_operations:
                response = client.post(
                    "/api/jobs", headers=AUTH,
                    json={"type": job_type, "asset_id": terminal_id, "params": {"source_version": "v0001", **params}},
                )
                if response.status_code == 200:
                    failed = self._wait_job(client, response.json()["id"], timeout=90)
                    self.assertEqual(failed["state"], "failed", (job_type, failed))
                    self.assertIn("终态", str(failed.get("error_message") or ""), (job_type, failed))
                else:
                    self.assertGreaterEqual(response.status_code, 400, (job_type, response.text))
                    self.assertIn("终态", response.text, (job_type, response.text))
                detail = client.get(f"/api/assets/{terminal_id}", headers=AUTH).json()
                self.assertEqual(detail["latest_version"], "v0001", job_type)
                self.assertEqual([item["version"] for item in detail["versions"]], ["v0001"], job_type)

    def test_legacy_missing_rest_metadata_is_candidate_and_requires_confirmation(self) -> None:
        source = self.root / "private" / "mannequin_rig.glb"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(MANNEQUIN_RIG.read_bytes())
        source_sha = _sha256(source)
        with self._client() as client:
            response = client.post(
                "/api/assets/import",
                params={"filename": source.name, "name": "R10 Legacy Rest Confirmation", "kind": "humanoid"},
                headers=AUTH,
                content=source.read_bytes(),
            )
            self.assertEqual(response.status_code, 200, response.text)
            asset_id = response.json()["asset"]["id"]
            payload = {"type": "rig", "asset_id": asset_id, "params": {"template_id": TEMPLATE_ID}}
            first = self._job(client, payload)
            self.assertEqual(first["state"], "passed", first.get("error_message"))
            self.assertTrue(first["result"].get("candidate"), first["result"])
            self.assertEqual(first["result"]["version"], "v0002")
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0001", "估算 rest 不得静默激活为当前版本")
            version = next(item for item in detail["versions"] if item["version"] == "v0002")
            self.assertEqual(version["state"], "candidate")
            manifest = version["manifest"]
            self.assertTrue(manifest.get("rest_estimated"))
            self.assertEqual(manifest.get("rest_confirmation_status"), "pending")
            self.assertEqual(_sha256(source), source_sha, "恢复流程不得修改用户原始 GLB")
            self.assertEqual((_rest_records(Path(version["glb_path"]))[0]).get("estimated"), True)

            # Repeating the same request must not auto-promote the estimated
            # candidate into latest/published pointers.
            replay = self._job(client, payload)
            self.assertEqual(replay["state"], "passed", replay.get("error_message"))
            self.assertTrue(replay["result"].get("cache_hit"))
            self.assertTrue(replay["result"].get("candidate"))
            self.assertEqual(client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["latest_version"], "v0001")

            confirmed = client.post(
                f"/api/assets/{asset_id}/versions/v0002/confirm",
                headers=AUTH,
                json={"actor": "r10-reviewer", "reason": "人工确认估算 rest 记录"},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            post = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(post["latest_version"], "v0002")
            confirmed_version = next(item for item in post["versions"] if item["version"] == "v0002")
            self.assertEqual(confirmed_version["state"], "published")
            self.assertEqual(confirmed_version["manifest"].get("rest_confirmation_status"), "confirmed")
            self.assertEqual(confirmed_version["manifest"].get("rest_confirmation", {}).get("actor"), "r10-reviewer")

    def test_same_armature_multi_skin_missing_rest_is_candidate_then_confirmed_for_derivation(self) -> None:
        from warfire_asset_studio.glb_inspect import infer_rest_record_from_glb, validate_rest_record_against_glb

        raw = self.root / "private" / "same_armature_multi_skin_raw.glb"
        source = self.root / "private" / "same_armature_multi_skin.glb"
        raw.parent.mkdir(parents=True, exist_ok=True)
        _same_armature_second_skin_variant(MANNEQUIN_RIG, raw)
        _strip_rest_extras(raw, source)
        source_before = source.read_bytes()
        inspection = _inspect_glb(source)
        self.assertTrue(inspection.get("ok"), inspection.get("errors"))
        rig_info = inspection.get("rig") or {}
        self.assertEqual(rig_info.get("binding_mode"), "multi_skin")
        self.assertEqual((rig_info.get("rest_metadata") or {}).get("status"), "missing")
        self.assertFalse(rig_info.get("terminal_multi_skin_assembly"))
        inferred, _armature = infer_rest_record_from_glb(source, template=_load_template())
        self.assertTrue(inferred.get("estimated"))
        self.assertEqual(validate_rest_record_against_glb(source, inferred, template=_load_template()), [])

        with self._client() as client:
            response = client.post(
                "/api/assets/import",
                params={"filename": source.name, "name": "R11 Same Armature Multi-Skin", "kind": "humanoid"},
                headers=AUTH,
                content=source.read_bytes(),
            )
            self.assertEqual(response.status_code, 200, response.text)
            asset_id = response.json()["asset"]["id"]
            rig = self._job(client, {
                "type": "rig", "asset_id": asset_id,
                "params": {"template_id": TEMPLATE_ID},
            })
            self.assertEqual(rig["state"], "passed", rig.get("error_message"))
            self.assertTrue(rig["result"].get("candidate"), rig["result"])
            self.assertEqual(rig["result"]["version"], "v0002")
            self.assertEqual(source.read_bytes(), source_before, "候选生成不得修改源 GLB")
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0001")
            candidate = next(item for item in detail["versions"] if item["version"] == "v0002")
            self.assertEqual(candidate["state"], "candidate")
            self.assertTrue(candidate["manifest"].get("rest_estimated"))
            self.assertEqual(candidate["manifest"].get("rest_confirmation_status"), "pending")

            replay = self._job(client, {
                "type": "rig", "asset_id": asset_id,
                "params": {"template_id": TEMPLATE_ID},
            })
            self.assertEqual(replay["state"], "passed", replay.get("error_message"))
            self.assertTrue(replay["result"].get("cache_hit"))
            self.assertTrue(replay["result"].get("candidate"))
            self.assertEqual(client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["latest_version"], "v0001")

            confirmed = client.post(
                f"/api/assets/{asset_id}/versions/v0002/confirm",
                headers=AUTH,
                json={"actor": "r11-reviewer", "reason": "确认同 armature 多 skin 推断骨架"},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            after_confirm = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(after_confirm["latest_version"], "v0002")
            confirmed_row = next(item for item in after_confirm["versions"] if item["version"] == "v0002")
            self.assertEqual(confirmed_row["state"], "published")
            self.assertEqual(confirmed_row["manifest"].get("rest_confirmation_status"), "confirmed")

            actions = self._job(client, {
                "type": "actions", "asset_id": asset_id,
                "params": {
                    "source_version": "v0002",
                    "actions": ["idle"],
                    "action_policy": "only_missing",
                },
            })
            self.assertEqual(actions["state"], "passed", actions.get("error_message"))
            derived_version = str(actions["result"]["version"])
            final_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(final_detail["latest_version"], derived_version)
            derived = next(item for item in final_detail["versions"] if item["version"] == derived_version)
            self.assertEqual(derived["manifest"].get("rest_confirmation_status"), "confirmed")
            self.assertEqual(source.read_bytes(), source_before, "派生流程不得修改源 GLB")



class Round10CrossLimbGuardTests(unittest.TestCase):
    @unittest.skipUnless(Path(BLENDER).is_file(), "缺少 Blender 5.3.1")
    def test_local_and_full_policies_reject_new_cross_limb_vertices_not_just_net_counts(self) -> None:
        code = r"""
import importlib.util
import pathlib
path = pathlib.Path(r"__BONE_EDIT__")
spec = importlib.util.spec_from_file_location("r10_bone_edit_guard", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
assert module._limb_category_for_bone("LeftUpperArm") == "arm_left"
assert module._limb_category_for_bone("RightUpperArm") == "arm_right"
assert module._limb_category_for_bone("Bip01_L_Calf") == "leg_left"
assert module._limb_category_for_bone("R_Foot") == "leg_right"
assert module._limb_category_for_bone("weapon.L") == "side_left"
before = {"Mesh:1": ("arm_left", "arm_right"), "Mesh:2": ("leg_left", "leg_right")}
cases = {
    "equal_count_swap": {"Mesh:3": ("arm_left", "arm_right")},
    "left_right_swap": {"Mesh:1": ("leg_left", "leg_right")},
    "arm_to_leg": {"Mesh:4": ("arm_left", "leg_right")},
}
for label, after in cases.items():
    for policy in ("local", "full"):
        try:
            module._ensure_no_new_cross_limb_weights(before, after, policy)
        except RuntimeError as exc:
            if "新增跨肢串权顶点" not in str(exc):
                raise RuntimeError(f"unexpected {label}/{policy}: {exc}")
        else:
            raise RuntimeError(f"{label}/{policy} was not rejected")
module._ensure_no_new_cross_limb_weights(before, {"Mesh:1": ("arm_left", "arm_right")}, "local")
single_categories = {
    name: module._limb_category_for_bone(name)
    for name in ("upper_arm.L", "upper_arm.R", "thigh.L", "custom_left", "spine")
}
single_cases = (
    ("single_arm_left_to_arm_right", (("upper_arm.L", 1.0),), (("upper_arm.R", 1.0),)),
    ("single_arm_left_to_leg_left", (("upper_arm.L", 1.0),), (("thigh.L", 1.0),)),
    ("single_custom_side_left_to_arm_right", (("custom_left", 1.0),), (("upper_arm.R", 1.0),)),
    ("unclassified_spine_to_arm_right", (("spine", 1.0),), (("upper_arm.R", 1.0),)),
)
for label, before_pairs, after_pairs in single_cases:
    before_sig = module._signature_from_weights(before_pairs, single_categories)
    after_sig = module._signature_from_weights(after_pairs, single_categories)
    before_map = {"Mesh:200": before_sig} if before_sig is not None else {}
    after_map = {"Mesh:200": after_sig} if after_sig is not None else {}
    for policy in ("local", "full"):
        try:
            module._ensure_no_new_cross_limb_weights(before_map, after_map, policy)
        except RuntimeError as exc:
            if "新增跨肢串权顶点" not in str(exc):
                raise RuntimeError(f"unexpected {label}/{policy}: {exc}")
        else:
            raise RuntimeError(f"{label}/{policy} was not rejected")
# Removing a pre-existing cross-limb category must remain allowed (cleaning).
module._ensure_no_new_cross_limb_weights(
    {"Mesh:201": ("arm_left", "arm_right")},
    {"Mesh:201": ("arm_left",)},
    "full",
)
print("R10_CROSS_LIMB_SIGNATURE_GUARD_OK")
""".replace("__BONE_EDIT__", str(BONE_EDIT_SCRIPT))
        proc = subprocess.run(
            [BLENDER, "--background", "--factory-startup", "--python-expr", code],
            text=True, capture_output=True, timeout=90,
        )
        self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout)[-2000:])
        self.assertIn("R10_CROSS_LIMB_SIGNATURE_GUARD_OK", proc.stdout)

    @unittest.skipUnless(Path(BLENDER).is_file(), "缺少 Blender 5.3.1")
    def test_local_recompute_large_mesh_is_vertex_local_and_failure_atomic(self) -> None:
        code = r"""
import importlib.util
import pathlib
import time
import bpy

path = pathlib.Path(r"__BONE_EDIT__")
spec = importlib.util.spec_from_file_location("r10_bone_edit_local", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
arm_data = bpy.data.armatures.new("R10_LocalArm")
arm = bpy.data.objects.new("R10_LocalArm", arm_data)
scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
root = arm_data.edit_bones.new("spine")
root.head = (0.0, 0.0, 0.0)
root.tail = (0.0, 0.0, 0.2)
upper = arm_data.edit_bones.new("upper_arm.L")
upper.parent = root
upper.head = (0.0, 0.0, 0.2)
upper.tail = (0.0, 0.0, 0.4)
fore = arm_data.edit_bones.new("forearm.L")
fore.parent = upper
fore.head = (0.0, 0.0, 0.4)
fore.tail = (0.0, 0.0, 0.6)
hand = arm_data.edit_bones.new("hand.L")
hand.parent = fore
hand.head = (0.0, 0.0, 0.6)
hand.tail = (0.0, 0.0, 0.8)
bpy.ops.object.mode_set(mode="OBJECT")

count = 20000
mesh = bpy.data.meshes.new("R10_LargeMesh")
verts = [(0.0, 0.0, 0.01 + (index % 5000) * 0.00005) for index in range(count)]
mesh.from_pydata(verts, [], [])
obj = bpy.data.objects.new("R10_LargeMesh", mesh)
scene.collection.objects.link(obj)
group = obj.vertex_groups.new(name="hand.L")
group.add(list(range(count)), 1.0, "REPLACE")
bpy.context.view_layer.update()

started = time.perf_counter()
result = module.migrate_weights_local(
    [obj],
    arm,
    {"R10_LargeMesh": set(range(60))},
    {"R10_LargeMesh": {10, 11, 12}},
)
elapsed = time.perf_counter() - started
assert result["method"] == "local_vertex_envelope", result
assert result["mesh_clone_created"] is False, result
assert result["full_mesh_recompute"] is False, result
assert result["processed_vertices"] == 57, result
assert result["changed_vertices"] > 0, result
assert elapsed < 5.0, f"local large-mesh recompute too slow: {elapsed:.3f}s"

bone_names = {bone.name for bone in arm.data.bones}
before_failure = module.weight_snapshot([obj], bone_names)
original_envelope = module._local_envelope_weights
def fail_envelope(*args, **kwargs):
    raise RuntimeError("R10 injected local failure")
module._local_envelope_weights = fail_envelope
try:
    try:
        module.migrate_weights_local([obj], arm, {"R10_LargeMesh": {0, 1}}, {"R10_LargeMesh": set()})
    except RuntimeError as exc:
        if "R10 injected local failure" not in str(exc):
            raise
    else:
        raise RuntimeError("injected local recompute failure was not propagated")
finally:
    module._local_envelope_weights = original_envelope
after_failure = module.weight_snapshot([obj], bone_names)
assert before_failure == after_failure, "failed local recompute mutated original vertex groups"
print(f"R10_LOCAL_LARGE_MESH_OK elapsed={elapsed:.4f}s processed=57")
""".replace("__BONE_EDIT__", str(BONE_EDIT_SCRIPT))
        proc = subprocess.run(
            [BLENDER, "--background", "--factory-startup", "--python-expr", code],
            text=True, capture_output=True, timeout=90,
        )
        self.assertEqual(proc.returncode, 0, (proc.stderr or proc.stdout)[-2000:])
        output = proc.stdout + proc.stderr
        self.assertIn("R10_LOCAL_LARGE_MESH_OK", output)

if __name__ == "__main__":
    unittest.main()
