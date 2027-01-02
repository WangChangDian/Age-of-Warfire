"""Round 11 batch 6: heterogeneous skeleton mapping and retarget preview."""
from __future__ import annotations

import copy
import json
import shutil
import struct
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from warfire_asset_studio import batch, db, pipeline, skeleton_retarget
from warfire_asset_studio.glb_inspect import inspect_glb, read_glb, sha256_file
from warfire_asset_studio.templates import load_templates

try:  # unittest discover -s backend/tests
    from test_p2_batch import AUTH, FIXTURES, P2BatchBase, REPO
except ImportError:  # package-style execution
    from .test_p2_batch import AUTH, FIXTURES, P2BatchBase, REPO

MESHY_52 = REPO / "WarfireAssetStudio" / "测试GLB模型" / "古埃及" / "士兵" / "Meshy_AI_textured_mesh_20261228_animate.glb"


def _write_glb_variant(source: Path, out: Path, mutate, *, sync_bind_matrices: bool = False) -> Path:
    from warfire_asset_studio.glb_inspect import _matrix_inverse, _node_world_matrices

    _raw, doc, blob, _chunks = read_glb(source)
    work = copy.deepcopy(doc)
    mutate(work)
    bin_mutable = bytearray(blob)
    if sync_bind_matrices:
        # A structurally valid skeleton edit must also update inverseBindMatrices,
        # otherwise inspect_glb correctly rejects the GLB as bind-inconsistent.
        _parents, world = _node_world_matrices(work)
        for skin in work.get("skins", []) or []:
            ibm_accessor_index = skin.get("inverseBindMatrices")
            if not isinstance(ibm_accessor_index, int):
                continue
            accessor = work["accessors"][ibm_accessor_index]
            view = work["bufferViews"][accessor["bufferView"]]
            base = int(view.get("byteOffset") or 0) + int(accessor.get("byteOffset") or 0)
            for slot, joint in enumerate(skin.get("joints", []) or []):
                inverse = _matrix_inverse(world[joint])
                for col in range(4):
                    for row in range(4):
                        struct.pack_into("<f", bin_mutable, base + (slot * 16 + col * 4 + row) * 4, inverse[row][col])
    json_bytes = json.dumps(work, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    bin_bytes = bytes(bin_mutable)
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
        + struct.pack("<I4s", len(bin_bytes), b"BIN\x00") + bin_bytes
    )
    return out


def _node(doc: dict, name: str) -> dict:
    for node in doc.get("nodes", []):
        if node.get("name") == name:
            return node
    raise KeyError(name)


class Round11Batch6RetargetTests(P2BatchBase):
    def _templates(self) -> dict:
        return load_templates(self.settings.templates_path)

    def _import_meshy(self, client: TestClient, raw_path: Path, name: str) -> str:
        response = client.post(
            "/api/assets/import",
            params={"filename": raw_path.name, "name": name, "kind": "unit"},
            headers=AUTH, content=raw_path.read_bytes(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        return str(response.json()["asset"]["id"])

    def _save_mapping(self, client: TestClient, asset_id: str, version: str = "v0001", revision: int | None = 0):
        return client.put(
            f"/api/assets/{asset_id}/retarget/mapping", headers=AUTH,
            json={"version": version, "revision": revision},
        )

    def _run_job(self, client: TestClient, payload: dict, timeout: float = 240.0) -> dict:
        created = client.post("/api/jobs", headers=AUTH, json=payload)
        self.assertEqual(created.status_code, 200, created.text)
        done = self.wait_job(client, created.json()["id"], timeout=timeout)
        return done

    def test_52_bone_mapping_correction_and_retarget_preview_candidate(self) -> None:
        original_sha = sha256_file(MESHY_52)
        variant = self.root / "meshy52_isolated.glb"
        shutil.copy2(MESHY_52, variant)
        templates = self._templates()

        # --- static-pose semantic mapping (pure analysis, no job) ---
        report = skeleton_retarget.analyze_skeleton_mapping(variant, templates)
        self.assertEqual(report["status"], "mapped", report.get("blockers"))
        self.assertEqual(report["mapped_count"], 18)
        self.assertEqual(report["total_roles"], 18)
        self.assertEqual(report["source"]["joint_count"], 52)
        self.assertEqual(report["source"]["glb_sha256"], sha256_file(variant))
        expected = {
            "hips": "mixamorig:Hips", "spine": "mixamorig:Spine", "neck": "mixamorig:Neck", "head": "mixamorig:Head",
            "clavicle.L": "mixamorig:LeftShoulder", "upper_arm.L": "mixamorig:LeftArm",
            "forearm.L": "mixamorig:LeftForeArm", "hand.L": "mixamorig:LeftHand",
            "clavicle.R": "mixamorig:RightShoulder", "upper_arm.R": "mixamorig:RightArm",
            "forearm.R": "mixamorig:RightForeArm", "hand.R": "mixamorig:RightHand",
            "thigh.L": "mixamorig:LeftUpLeg", "shin.L": "mixamorig:LeftLeg", "foot.L": "mixamorig:LeftFoot",
            "thigh.R": "mixamorig:RightUpLeg", "shin.R": "mixamorig:RightLeg", "foot.R": "mixamorig:RightFoot",
        }
        for role, bone in expected.items():
            entry = report["roles"][role]
            self.assertEqual(entry["status"], "mapped", (role, entry))
            self.assertEqual(entry["source_bone"], bone, role)
            self.assertEqual(len(entry["axis_correction_matrix"]), 3, role)
            self.assertEqual(len(entry["rest_world_basis"]), 3, role)
            self.assertEqual(len(entry["rest_world_position"]), 3, role)
            self.assertTrue(entry["name_clues"], role)
        # Rest-pose verified mapping, not name-only: multi-segment spine is passthrough.
        self.assertIn("mixamorig:Spine1", report["roles"]["neck"]["intermediate_bones"])
        self.assertIn("mixamorig:Spine2", report["roles"]["neck"]["intermediate_bones"])
        self.assertIn("mixamorig:Spine2", report["roles"]["clavicle.L"]["intermediate_bones"])
        # 34 extra bones are explicitly undriven passthrough, never claimed driven.
        self.assertEqual(len(report["unmapped_bones"]), 34)
        unmapped = {item["bone"]: item for item in report["unmapped_bones"]}
        self.assertIn("mixamorig:LeftHandIndex1", unmapped)
        self.assertIn("mixamorig:LeftToeBase", unmapped)
        self.assertIn("mixamorig:Spine1", unmapped)
        for item in report["unmapped_bones"]:
            self.assertEqual(item["policy"], "passthrough_undriven")
            self.assertFalse(item["bone"] in expected.values())
        # Correction / grounding numbers.
        correction = report["correction"]
        self.assertAlmostEqual(correction["source_height_m"], 1.9, delta=0.01)
        self.assertAlmostEqual(correction["height_scale"], 1.8 / 1.9, delta=0.01)
        self.assertAlmostEqual(correction["scaled_height_m"], 1.8, delta=0.01)
        self.assertLessEqual(correction["grounding_residual_m"], 0.02)
        self.assertLessEqual(abs(correction["root_yaw_deg"]), 1.0)
        self.assertEqual(correction["rotation_transfer_rule"], "world_delta_conjugation")
        self.assertEqual(report["proportions"]["leg_height_ratio"] > 0.25, True)
        self.assertEqual(report["proportions"]["leg_height_ratio"] < 0.70, True)

        with self.client() as client:
            asset_id = self._import_meshy(client, variant, "R11 B6 Meshy 52 骨正例")
            detail_before = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail_before["latest_version"], "v0001")
            self.assertIn("Running", detail_before["latest"]["inspection"]["animations"]["names"])
            self.assertIn("Walking", detail_before["latest"]["inspection"]["animations"]["names"])
            jobs_before = len(db.list_jobs(self.settings))

            # No saved mapping -> preview job rejected before any job exists.
            status = client.get(f"/api/assets/{asset_id}/retarget", headers=AUTH).json()
            self.assertEqual(status["status"], "mapped")
            self.assertEqual(status["mapping_state"], "missing")
            self.assertEqual(status["analysis"]["mapped_count"], 18)
            self.assertFalse(status["preview_precondition"]["ok"])
            self.assertEqual(status["preview_precondition"]["code"], "retarget_mapping_missing")
            rejected = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "retarget_preview", "asset_id": asset_id, "params": {"source_version": "v0001", "actions": ["idle", "walk"]}},
            )
            self.assertEqual(rejected.status_code, 409, rejected.text)
            self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "retarget_mapping_missing")
            self.assertEqual(len(db.list_jobs(self.settings)), jobs_before)

            # Save mapping (CAS) and verify revision gate.
            saved = self._save_mapping(client, asset_id)
            self.assertEqual(saved.status_code, 200, saved.text)
            saved_body = saved.json()
            self.assertTrue(saved_body["ok"])
            self.assertEqual(saved_body["mapping_state"], "current")
            self.assertEqual(saved_body["record"]["revision"], 1)
            self.assertEqual(saved_body["record"]["asset_version"], "v0001")
            self.assertEqual(saved_body["record"]["content_sha256"], sha256_file(variant))
            self.assertEqual(saved_body["record"]["report_sha256"], report["mapping_sha256"])
            self.assertEqual(saved_body["record"]["source_joint_count"], 52)
            no_revision = self._save_mapping(client, asset_id, revision=None)
            self.assertEqual(no_revision.status_code, 409, no_revision.text)
            self.assertEqual(no_revision.json()["detail"]["code"], "retarget_mapping_revision_required")
            stale_revision = self._save_mapping(client, asset_id, revision=0)
            self.assertEqual(stale_revision.status_code, 409, stale_revision.text)
            self.assertEqual(stale_revision.json()["detail"]["code"], "retarget_mapping_revision_conflict")
            self.assertEqual(db.get_retarget_mapping(self.settings, asset_id)["revision"], 1)

            # Unsupported action -> precondition 409, no job.
            bad_action = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "retarget_preview", "asset_id": asset_id, "params": {"source_version": "v0001", "actions": ["not_an_action"]}},
            )
            self.assertEqual(bad_action.status_code, 409, bad_action.text)
            self.assertEqual(bad_action.headers.get("X-WAS-Precondition-Code"), "retarget_action_unsupported")
            self.assertEqual(len(db.list_jobs(self.settings)), jobs_before)

            # Real retarget preview job: baked clips + real Godot deformation evidence.
            done = self._run_job(client, {
                "type": "retarget_preview", "asset_id": asset_id,
                "params": {"source_version": "v0001", "actions": ["idle", "walk"]},
            })
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            result = done["result"]
            self.assertTrue(result["candidate"])
            self.assertTrue(result["preview"])
            self.assertFalse(result["cache_hit"])
            candidate = str(result["version"])
            self.assertEqual(result["preview_actions"], ["was_retarget_idle", "was_retarget_walk"])

            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0001")  # candidate never becomes latest
            self.assertEqual(detail["latest"]["version"], "v0001")
            rows = {v["version"]: v for v in detail["versions"]}
            self.assertEqual(rows[candidate]["state"], "candidate")
            self.assertEqual(rows[candidate]["operation"], "retarget_preview")
            self.assertEqual(rows[candidate]["parent_version"], "v0001")
            self.assertFalse((self.workspace / "published" / asset_id / "current.json").exists())
            manifest = rows[candidate]["manifest"]
            self.assertEqual(manifest["actions"], ["Running", "Walking", "was_retarget_idle", "was_retarget_walk"])
            retarget = manifest["retarget"]
            self.assertEqual(retarget["state"], "preview_candidate_not_published")
            self.assertFalse(retarget["candidate_published"])
            self.assertEqual(retarget["rule_version"], skeleton_retarget.RETARGET_RULE_VERSION)
            self.assertEqual(retarget["mapped_count"], 18)
            self.assertEqual(retarget["total_roles"], 18)
            self.assertEqual(retarget["original_actions"], ["Running", "Walking"])
            self.assertEqual(retarget["preview_actions"], ["was_retarget_idle", "was_retarget_walk"])
            self.assertEqual(retarget["generated_from_actions"], {"was_retarget_idle": "idle", "was_retarget_walk": "walk"})
            self.assertTrue(retarget["validation"]["ok"], retarget["validation"])
            # Declared height/ground correction must be ACTUALLY applied to the preview:
            # the WAS_RetargetCorrection wrapper scales the real scene graph (1.9m -> 1.8m,
            # hips 0.957421m -> 0.907031m) and every generated clip pins translation+scale.
            applied = retarget["correction_applied"]
            self.assertTrue(applied["applied"], applied)
            self.assertEqual(applied["wrapper_node"], "WAS_RetargetCorrection")
            self.assertAlmostEqual(applied["height_scale"], 0.947368, delta=1e-4)
            measured_correction = applied["measured"]
            self.assertAlmostEqual(measured_correction["preview_height_m"], 1.8, delta=0.01)
            self.assertAlmostEqual(measured_correction["preview_hips_world_y_m"], 0.907031, delta=0.005)
            self.assertLessEqual(abs(measured_correction["preview_mesh_min_y_m"]), 0.005)
            self.assertGreaterEqual(measured_correction["preview_mesh_max_y_m"], 1.79)
            self.assertLessEqual(measured_correction["preview_mesh_max_y_m"], 1.81)
            self.assertEqual(applied["channel_paths"], ["translation", "scale"])
            # Real Godot 4.8 world-space evaluation of the imported preview scene.
            geometry = retarget["godot_geometry"]
            self.assertAlmostEqual(geometry["skeleton_global_scale"], 0.947368, delta=0.005)
            self.assertAlmostEqual(geometry["skinned_mesh_world_height_m"], 1.8, delta=0.01)
            self.assertAlmostEqual(geometry["hips_global_rest_y_m"], 0.907031, delta=0.005)
            self.assertEqual(manifest["inspection"]["bounds"]["height"] < 1.81, True)
            self.assertEqual(manifest["inspection"]["bounds"]["height"] > 1.79, True)
            preservation = retarget["preservation"]
            self.assertTrue(preservation["ok"], preservation)
            for key in (
                "original_clips_preserved", "new_clips_present", "images_textures_materials_preserved",
                "meshes_nodes_skins_preserved", "nodes_prefix_preserved", "appended_nodes_are_correction_only",
                "buffer_views_prefix_preserved", "accessors_prefix_preserved", "original_buffer_bytes_preserved",
            ):
                self.assertTrue(preservation[key], (key, preservation))
            self.assertEqual(preservation["unexpected_clips"], [])
            self.assertEqual(preservation["appended_nodes"], ["WAS_RetargetCorrection"])
            # Real Godot 4.8 import: every clip (original + retargeted) deformed.
            godot = retarget["godot_deformation"]
            self.assertEqual(set(godot), {"Running", "Walking", "was_retarget_idle", "was_retarget_walk"})
            for name, evidence in godot.items():
                self.assertTrue(evidence["passed"], (name, evidence))
            self.assertGreater(godot["was_retarget_idle"]["max_deformation_m"], 0.001)
            self.assertGreater(godot["was_retarget_walk"]["max_deformation_m"], 0.001)
            self.assertLessEqual(abs(godot["was_retarget_idle"]["duration_seconds"] - 1.0), 0.02)
            self.assertLessEqual(abs(godot["was_retarget_walk"]["duration_seconds"] - 1.0), 0.02)
            self.assertLessEqual(abs(godot["Running"]["duration_seconds"] - 0.633333), 0.02)
            self.assertLessEqual(abs(godot["Walking"]["duration_seconds"] - 1.033333), 0.02)
            self.assertEqual(manifest["godot"]["rule_version"], "godot-animation-coverage-v3")
            # Numeric motion / grounding evidence.
            metrics = retarget["metrics"]["clips"]
            self.assertGreater(metrics["was_retarget_walk"]["max_joint_displacement_m"], 0.05)
            self.assertGreater(metrics["was_retarget_walk"]["max_non_root_rotation_deg"], 10.0)
            self.assertLessEqual(metrics["was_retarget_walk"]["max_joint_displacement_m"], 1.5 * correction["source_height_m"])
            self.assertTrue(metrics["was_retarget_walk"]["gait_counter_phase_z"])
            self.assertGreater(metrics["was_retarget_idle"]["max_joint_displacement_m"], 0.005)
            self.assertLess(metrics["was_retarget_idle"]["max_foot_lift_m"], 0.01)
            self.assertLess(metrics["was_retarget_walk"]["max_foot_lift_m"], 0.2)
            self.assertLessEqual(retarget["correction"]["grounding_residual_m"], 0.02)
            self.assertEqual(retarget["mapping_sha256"], report["mapping_sha256"])
            self.assertEqual(retarget["mapping_revision"], 1)

            # Preview candidate GLB is served and still preserves every original artifact.
            file_response = client.get(f"/api/assets/{asset_id}/versions/{candidate}/file", headers=AUTH)
            self.assertEqual(file_response.status_code, 200)
            candidate_copy = self.root / "retarget_preview_candidate.glb"
            candidate_copy.write_bytes(file_response.content)
            self.assertEqual(sha256_file(candidate_copy), manifest["glb"]["sha256"])
            self.assertTrue(inspect_glb(candidate_copy)["ok"])
            preserved = skeleton_retarget.verify_original_preserved(
                variant, candidate_copy, ["was_retarget_idle", "was_retarget_walk"],
            )
            self.assertTrue(preserved["ok"], preserved)
            self.assertEqual(preserved["original_clip_names"], ["Running", "Walking"])
            # Static document of the candidate: corrected world bounds/hips + wrapper + clip channels.
            _raw_c, candidate_doc, _blob_c, _chunks_c = read_glb(candidate_copy)
            candidate_skeleton = skeleton_retarget._Skeleton(candidate_doc)
            candidate_bounds = skeleton_retarget._mesh_y_bounds(candidate_doc)
            self.assertAlmostEqual(candidate_bounds[1] - candidate_bounds[0], 1.8, delta=0.01)
            self.assertLessEqual(abs(candidate_bounds[0]), 0.005)
            hips_node = report["roles"]["hips"]["node_index"]
            self.assertAlmostEqual(candidate_skeleton.position[hips_node][1], 0.907031, delta=0.005)
            wrapper_nodes = [n for n in candidate_doc["nodes"] if n.get("name") == "WAS_RetargetCorrection"]
            self.assertEqual(len(wrapper_nodes), 1)
            self.assertAlmostEqual(wrapper_nodes[0]["scale"][0], 0.947368, delta=1e-4)
            self.assertEqual(candidate_doc["scenes"][0]["nodes"], [len(candidate_doc["nodes"]) - 1])
            channel_paths = {}
            for animation in candidate_doc["animations"]:
                if str(animation.get("name", "")).startswith("was_retarget_"):
                    channel_paths[animation["name"]] = sorted(str(c["target"]["path"]) for c in animation["channels"])
            for name in ("was_retarget_idle", "was_retarget_walk"):
                self.assertIn("scale", channel_paths[name], channel_paths)
                self.assertIn("translation", channel_paths[name], channel_paths)
                self.assertIn("rotation", channel_paths[name], channel_paths)
            # Original clips still own no correction channels (byte-identical originals).
            original_clip_channels = {
                animation["name"]: sorted(str(c["target"]["path"]) for c in animation["channels"])
                for animation in candidate_doc["animations"] if not str(animation.get("name", "")).startswith("was_retarget_")
            }
            self.assertEqual(set(original_clip_channels), {"Running", "Walking"})

            # Status endpoint now exposes the candidate preview (still not published).
            status_after = client.get(f"/api/assets/{asset_id}/retarget", headers=AUTH).json()
            self.assertEqual(status_after["mapping_state"], "current")
            self.assertTrue(status_after["preview_precondition"]["ok"], status_after["preview_precondition"])
            self.assertEqual(status_after["candidate_version"], candidate)
            self.assertEqual(status_after["preview_versions"][0]["state"], "candidate")
            self.assertEqual(status_after["preview_versions"][0]["state_label"], "预览候选（未发布）")

            # Identical rerun reuses the candidate cache; no duplicate version and no publish.
            again = self._run_job(client, {
                "type": "retarget_preview", "asset_id": asset_id,
                "params": {"source_version": "v0001", "actions": ["idle", "walk"]},
            })
            self.assertEqual(again["state"], "passed", again.get("error_message"))
            self.assertTrue(again["result"]["cache_hit"], again["result"])
            self.assertEqual(again["result"]["version"], candidate)
            detail_again = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(sorted(v["version"] for v in detail_again["versions"]), ["v0001", candidate])
            self.assertEqual(detail_again["latest_version"], "v0001")

        self.assertEqual(sha256_file(MESHY_52), original_sha, "read-only 52-bone diagnostic GLB must not change")
        self.assertEqual(sha256_file(variant), report["source"]["glb_sha256"])

    def test_negative_skeletons_are_blocked_before_jobs_and_keep_original_clips(self) -> None:
        templates = self._templates()

        def missing_key_bone(doc: dict) -> None:
            _node(doc, "mixamorig:LeftForeArm")["name"] = "mixamorig:LeftForeArmRemoved"

        def duplicate_role(doc: dict) -> None:
            _node(doc, "mixamorig:LeftHand")["name"] = "mixamorig:LeftArm"

        def swapped_left_right_names(doc: dict) -> None:
            # Swap left/right bone names only (node hierarchy and IBMs stay valid, so
            # the asset still imports): left roles now sit on the character-right side.
            pairs = (
                ("LeftShoulder", "RightShoulder"), ("LeftArm", "RightArm"),
                ("LeftForeArm", "RightForeArm"), ("LeftHand", "RightHand"),
                ("LeftUpLeg", "RightUpLeg"), ("LeftLeg", "RightLeg"),
                ("LeftFoot", "RightFoot"), ("LeftToeBase", "RightToeBase"),
            )
            for left_suffix, right_suffix in pairs:
                left_node = _node(doc, f"mixamorig:{left_suffix}")
                right_node = _node(doc, f"mixamorig:{right_suffix}")
                left_node["name"], right_node["name"] = f"mixamorig:{right_suffix}", f"mixamorig:{left_suffix}"

        def abnormal_proportion(doc: dict) -> None:
            for name in (
                "mixamorig:LeftLeg", "mixamorig:RightLeg", "mixamorig:LeftFoot", "mixamorig:RightFoot",
                "mixamorig:LeftToeBase", "mixamorig:RightToeBase",
            ):
                node = _node(doc, name)
                node["translation"] = [node["translation"][0], node["translation"][1] * 8.0, node["translation"][2]]

        cases = (
            ("missing_key_bone", missing_key_bone, "forearm.L", "missing_role"),
            ("duplicate_role", duplicate_role, "upper_arm.L", "ambiguous_role"),
            ("left_right_swapped_names", swapped_left_right_names, "clavicle.L", "side_mismatch"),
            ("abnormal_proportion", abnormal_proportion, "thigh.L", "leg_proportion_out_of_range"),
        )
        with self.client() as client:
            for name, mutate, expected_role, expected_code in cases:
                with self.subTest(case=name):
                    variant = _write_glb_variant(
                        MESHY_52, self.root / f"neg_{name}.glb", mutate,
                        sync_bind_matrices=(name == "abnormal_proportion"),
                    )
                    report = skeleton_retarget.analyze_skeleton_mapping(variant, templates)
                    self.assertEqual(report["status"], "blocked", name)
                    self.assertLess(report["mapped_count"], 18, name)
                    codes = {code for blocker in report["blockers"] for code in blocker["codes"]}
                    self.assertIn(expected_code, codes, (name, report["blockers"]))
                    if expected_role:
                        roles = {b["role"] for b in report["blockers"]}
                        self.assertIn(expected_role, roles, (name, report["blockers"]))
                    self.assertTrue(all(blocker["message"] for blocker in report["blockers"]))

                    asset_id = self._import_meshy(client, variant, f"R11 B6 负例 {name}")
                    before = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                    jobs_before = len(db.list_jobs(self.settings))
                    status = client.get(f"/api/assets/{asset_id}/retarget", headers=AUTH).json()
                    self.assertEqual(status["status"], "blocked", name)
                    self.assertEqual(status["mapping_state"], "blocked", name)
                    self.assertFalse(status["preview_precondition"]["ok"], name)
                    self.assertEqual(status["preview_precondition"]["code"], "retarget_mapping_blocked", name)
                    # Saving a blocked mapping does not create a usable record.
                    saved = self._save_mapping(client, asset_id)
                    self.assertEqual(saved.status_code, 200, saved.text)
                    self.assertFalse(saved.json()["ok"])
                    self.assertEqual(saved.json()["status"], "blocked")
                    self.assertIsNone(db.get_retarget_mapping(self.settings, asset_id))
                    # Preview job rejected before job creation / Godot / versions / cache.
                    rejected = client.post(
                        "/api/jobs", headers=AUTH,
                        json={"type": "retarget_preview", "asset_id": asset_id, "params": {"source_version": "v0001", "actions": ["idle"]}},
                    )
                    self.assertEqual(rejected.status_code, 409, rejected.text)
                    self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "retarget_mapping_blocked")
                    self.assertEqual(len(db.list_jobs(self.settings)), jobs_before, name)
                    after = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                    self.assertEqual(after["latest_version"], "v0001")
                    self.assertEqual(sorted(v["version"] for v in after["versions"]), ["v0001"])
                    # Original clips and textures keep playing / stay intact.
                    names = after["latest"]["inspection"]["animations"]["names"]
                    self.assertEqual(names, ["Running", "Walking"], name)
                    self.assertFalse((self.workspace / "published" / asset_id / "current.json").exists())

    def test_mapping_record_goes_stale_on_content_or_version_change(self) -> None:
        variant = self.root / "meshy52_stale.glb"
        shutil.copy2(MESHY_52, variant)
        with self.client() as client:
            asset_id = self._import_meshy(client, variant, "R11 B6 映射失效")
            saved = self._save_mapping(client, asset_id)
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()["record"]["revision"], 1)
            source_glb = Path(str(db.get_version(self.settings, asset_id, "v0001")["glb_path"]))
            original_report = skeleton_retarget.analyze_skeleton_mapping(source_glb, self._templates())
            self.assertEqual(saved.json()["record"]["content_sha256"], original_report["source"]["glb_sha256"])

            # Content change under the same version (whitespace-only JSON change -> same joints, new SHA/bytes).
            import os
            import stat

            original_mode = stat.S_IMODE(source_glb.stat().st_mode)
            os.chmod(source_glb, 0o644)
            raw, doc, blob, _chunks = read_glb(source_glb)
            changed = copy.deepcopy(doc)
            changed["asset"] = {**changed.get("asset", {}), "generator": str(changed.get("asset", {}).get("generator") or "") + " (content changed)"}
            json_bytes = json.dumps(changed, ensure_ascii=False, indent=1).encode("utf-8")
            json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
            bin_bytes = bytes(blob)
            total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
            source_glb.write_bytes(
                struct.pack("<4sII", b"glTF", 2, total)
                + struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
                + struct.pack("<I4s", len(bin_bytes), b"BIN\x00") + bin_bytes
            )
            os.chmod(source_glb, original_mode)
            self.assertNotEqual(sha256_file(source_glb), original_report["source"]["glb_sha256"])

            status = client.get(f"/api/assets/{asset_id}/retarget", headers=AUTH).json()
            self.assertEqual(status["mapping_state"], "stale", status)
            self.assertFalse(status["preview_precondition"]["ok"])
            self.assertEqual(status["preview_precondition"]["code"], "retarget_mapping_stale")
            self.assertIn("content_sha256", status["gate"]["stale_fields"])
            jobs_before = len(db.list_jobs(self.settings))
            rejected = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "retarget_preview", "asset_id": asset_id, "params": {"source_version": "v0001", "actions": ["idle", "walk"]}},
            )
            self.assertEqual(rejected.status_code, 409, rejected.text)
            self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "retarget_mapping_stale")
            self.assertEqual(len(db.list_jobs(self.settings)), jobs_before)

            # Re-analyze with the current revision succeeds and bumps the revision.
            refreshed = self._save_mapping(client, asset_id, revision=1)
            self.assertEqual(refreshed.status_code, 200, refreshed.text)
            self.assertTrue(refreshed.json()["ok"])
            self.assertEqual(refreshed.json()["record"]["revision"], 2)
            self.assertEqual(refreshed.json()["record"]["content_sha256"], sha256_file(source_glb))
            self.assertEqual(refreshed.json()["mapping_state"], "current")
            after = client.get(f"/api/assets/{asset_id}/retarget", headers=AUTH).json()
            self.assertTrue(after["preview_precondition"]["ok"], after["preview_precondition"])
            # Old revision can no longer win.
            stale_again = self._save_mapping(client, asset_id, revision=1)
            self.assertEqual(stale_again.status_code, 409)
            self.assertEqual(stale_again.json()["detail"]["code"], "retarget_mapping_revision_conflict")

            # Version binding: a mapping recorded for v0001 is stale when evaluated for v0002.
            record = db.get_retarget_mapping(self.settings, asset_id)
            version_gate = skeleton_retarget.mapping_record_state(
                record,
                asset_version="v0002",
                actual_sha256=record["content_sha256"],
                actual_bytes=record["content_bytes"],
                joint_names=original_report["source"]["joint_names"],
                template_id=skeleton_retarget.TARGET_HUMANOID_TEMPLATE,
            )
            self.assertFalse(version_gate["ok"])
            self.assertIn("asset_version", version_gate["stale_fields"])
            # Joint set binding: renaming a bone invalidates the record even with the same SHA.
            joint_gate = skeleton_retarget.mapping_record_state(
                record,
                asset_version="v0001",
                actual_sha256=record["content_sha256"],
                actual_bytes=record["content_bytes"],
                joint_names=list(original_report["source"]["joint_names"])[:-1] + ["mixamorig:Renamed"],
                template_id=skeleton_retarget.TARGET_HUMANOID_TEMPLATE,
            )
            self.assertFalse(joint_gate["ok"])
            self.assertIn("source_joint_names_sha256", joint_gate["stale_fields"])
            # Rule / correction version binding.
            rule_gate = skeleton_retarget.mapping_record_state(
                {**record, "rule_version": "was-skeleton-retarget-v0"},
                asset_version="v0001",
                actual_sha256=record["content_sha256"],
                actual_bytes=record["content_bytes"],
                joint_names=original_report["source"]["joint_names"],
                template_id=skeleton_retarget.TARGET_HUMANOID_TEMPLATE,
            )
            self.assertIn("rule_version", rule_gate["stale_fields"])

    def test_standard_humanoid_18_bone_rig_maps_cleanly_and_keeps_normal_path(self) -> None:
        templates = self._templates()
        report = skeleton_retarget.analyze_skeleton_mapping(FIXTURES / "mannequin_rig.glb", templates)
        self.assertEqual(report["status"], "mapped", report.get("blockers"))
        self.assertEqual(report["mapped_count"], 18)
        self.assertEqual(report["unmapped_bones"], [])
        self.assertEqual(report["roles"]["forearm.R"]["source_bone"], "forearm.R")
        self.assertEqual(report["roles"]["thigh.L"]["source_bone"], "thigh.L")
        # The canonical template frames equal the standard rig's rest frames for the spine/arm chain.
        for role in ("hips", "spine", "neck", "head", "upper_arm.L", "forearm.R", "hand.L", "thigh.L", "foot.R"):
            alignment = report["roles"][role]["axis_correction_matrix"]
            for row_index, row in enumerate(alignment):
                for col_index, value in enumerate(row):
                    target = 1.0 if row_index == col_index else 0.0
                    self.assertAlmostEqual(value, target, delta=0.13, msg=(role, alignment))
        # The standard 18-bone action path is unaffected: actions precondition still ready after rig confirm.
        with self.client() as client:
            asset_id = self.clone_asset("R11 B6 标准 18 骨不回退", FIXTURES / "mannequin_rig.glb", confirmed=True)
            pre = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["preconditions"]
            self.assertTrue(pre["operations"]["actions"]["ok"], pre["operations"]["actions"])
            self.assertTrue(pre["actions"]["idle"]["ok"], pre["actions"]["idle"])
            # A standard rig has no retarget mapping record yet -> retarget preview is still gated (never silently bound).
            status = client.get(f"/api/assets/{asset_id}/retarget", headers=AUTH).json()
            self.assertEqual(status["status"], "mapped")
            self.assertEqual(status["mapping_state"], "missing")
            self.assertEqual(status["preview_precondition"]["code"], "retarget_mapping_missing")


    def test_retry_gate_and_api_reject_retarget_jobs_when_mapping_missing_stale_or_blocked(self) -> None:
        """R11-B6-03-R1: shared retry gate must apply the retarget-specific gate before requeue."""
        variant = self.root / "meshy52_retry_gate.glb"
        shutil.copy2(MESHY_52, variant)

        def seed_failed_job(asset_id: str, params: dict, code: str) -> dict:
            created = db.create_job(self.settings, asset_id=asset_id, type="retarget_preview", params=params)
            db.update_job(
                self.settings, created["id"], state="failed", error_code=code,
                error_message=f"{code}: pre-seeded failed retarget job", finished_at=db.utc_now(),
            )
            return db.get_job(self.settings, created["id"]) or {}

        with self.client() as client:
            asset_id = self._import_meshy(client, variant, "R11 B6 retry gate")
            good_params = {"source_version": "v0001", "asset_version": "v0001", "actions": ["idle"]}
            job_missing = seed_failed_job(asset_id, good_params, "retarget_mapping_missing")
            attempt_missing = int(job_missing.get("attempt") or 0)
            jobs_before = [item["id"] for item in db.list_jobs(self.settings)]

            # 1) missing mapping -> direct gate, shared retry gate and POST retry all reject.
            direct = batch.retarget_preview_precondition(self.settings, asset_id, good_params, version_name="v0001", check_tools=False)
            self.assertFalse(direct["ok"])
            self.assertEqual(direct["code"], "retarget_mapping_missing")
            retry_gate = batch.retry_precondition(self.settings, job_missing)
            self.assertFalse(retry_gate["ok"], retry_gate)
            self.assertEqual(retry_gate["code"], "retarget_mapping_missing")
            retried = client.post(f"/api/jobs/{job_missing['id']}/retry", headers=AUTH)
            self.assertEqual(retried.status_code, 409, retried.text)
            self.assertEqual(retried.headers.get("X-WAS-Precondition-Code"), "retarget_mapping_missing")
            self.assertEqual([item["id"] for item in db.list_jobs(self.settings)], jobs_before)
            unchanged = db.get_job(self.settings, job_missing["id"]) or {}
            self.assertEqual(unchanged.get("state"), "failed")
            self.assertEqual(int(unchanged.get("attempt") or 0), attempt_missing)

            # 2) save a valid mapping -> unsupported action is still rejected before requeue.
            saved = self._save_mapping(client, asset_id)
            self.assertEqual(saved.status_code, 200, saved.text)
            bad_params = {"source_version": "v0001", "asset_version": "v0001", "actions": ["not_an_action"]}
            job_bad = seed_failed_job(asset_id, bad_params, "retarget_action_unsupported")
            bad_attempt_before = int(job_bad.get("attempt") or 0)
            bad_gate = batch.retry_precondition(self.settings, job_bad)
            self.assertFalse(bad_gate["ok"])
            self.assertEqual(bad_gate["code"], "retarget_action_unsupported")
            bad_retry = client.post(f"/api/jobs/{job_bad['id']}/retry", headers=AUTH)
            self.assertEqual(bad_retry.status_code, 409, bad_retry.text)
            self.assertEqual(bad_retry.headers.get("X-WAS-Precondition-Code"), "retarget_action_unsupported")
            bad_after = db.get_job(self.settings, job_bad["id"]) or {}
            self.assertEqual(bad_after.get("state"), "failed")
            self.assertEqual(int(bad_after.get("attempt") or 0), bad_attempt_before)

            # 3) valid mapping: the shared retry gate is ready and POST retry really re-queues/runs.
            ok_gate = batch.retry_precondition(self.settings, job_missing)
            self.assertTrue(ok_gate["ok"], ok_gate)
            requeued = client.post(f"/api/jobs/{job_missing['id']}/retry", headers=AUTH)
            self.assertEqual(requeued.status_code, 200, requeued.text)
            done = self.wait_job(client, job_missing["id"], timeout=240)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            self.assertGreaterEqual(int(done.get("attempt") or 0), attempt_missing + 1)
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0001")
            candidate = str(done["result"]["version"])
            row = next(v for v in detail["versions"] if v["version"] == candidate)
            self.assertEqual(row["state"], "candidate")

            # 4) content change -> mapping stale -> retry rejected before requeue; refresh -> ready again.
            job_stale = seed_failed_job(asset_id, good_params, "retarget_mapping_stale")
            stale_attempt_before = int(job_stale.get("attempt") or 0)
            source_glb = Path(str(db.get_version(self.settings, asset_id, "v0001")["glb_path"]))
            import os
            import stat

            original_mode = stat.S_IMODE(source_glb.stat().st_mode)
            os.chmod(source_glb, 0o644)
            _raw, doc, blob, _chunks = read_glb(source_glb)
            changed = copy.deepcopy(doc)
            changed["asset"] = {**changed.get("asset", {}), "generator": str(changed.get("asset", {}).get("generator") or "") + " (stale)"}
            json_bytes = json.dumps(changed, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
            total = 12 + 8 + len(json_bytes) + 8 + len(blob)
            source_glb.write_bytes(
                struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
                + struct.pack("<I4s", len(blob), b"BIN\x00") + bytes(blob)
            )
            os.chmod(source_glb, original_mode)
            stale_gate = batch.retry_precondition(self.settings, job_stale)
            self.assertFalse(stale_gate["ok"])
            self.assertEqual(stale_gate["code"], "retarget_mapping_stale")
            stale_retry = client.post(f"/api/jobs/{job_stale['id']}/retry", headers=AUTH)
            self.assertEqual(stale_retry.status_code, 409, stale_retry.text)
            self.assertEqual(stale_retry.headers.get("X-WAS-Precondition-Code"), "retarget_mapping_stale")
            still = db.get_job(self.settings, job_stale["id"]) or {}
            self.assertEqual(still.get("state"), "failed")
            self.assertEqual(int(still.get("attempt") or 0), stale_attempt_before)
            refreshed = self._save_mapping(client, asset_id, revision=1)
            self.assertEqual(refreshed.status_code, 200, refreshed.text)
            self.assertEqual(refreshed.json()["record"]["revision"], 2)
            ready_again = batch.retry_precondition(self.settings, db.get_job(self.settings, job_stale["id"]))
            self.assertTrue(ready_again["ok"], ready_again)

            # 5) blocked skeleton (missing key bone): retry rejected before requeue, no attempt change.
            blocked_variant = _write_glb_variant(
                MESHY_52, self.root / "neg_retry_missing.glb",
                lambda d: _node(d, "mixamorig:LeftForeArm").__setitem__("name", "mixamorig:LeftForeArmRemoved"),
            )
            blocked_id = self._import_meshy(client, blocked_variant, "R11 B6 retry blocked")
            blocked_job = seed_failed_job(blocked_id, {"source_version": "v0001", "actions": ["idle"]}, "retarget_mapping_blocked")
            blocked_attempt_before = int(blocked_job.get("attempt") or 0)
            blocked_gate = batch.retry_precondition(self.settings, blocked_job)
            self.assertFalse(blocked_gate["ok"])
            self.assertEqual(blocked_gate["code"], "retarget_mapping_blocked")
            blocked_retry = client.post(f"/api/jobs/{blocked_job['id']}/retry", headers=AUTH)
            self.assertEqual(blocked_retry.status_code, 409, blocked_retry.text)
            self.assertEqual(blocked_retry.headers.get("X-WAS-Precondition-Code"), "retarget_mapping_blocked")
            blocked_after = db.get_job(self.settings, blocked_job["id"]) or {}
            self.assertEqual(blocked_after.get("state"), "failed")
            self.assertEqual(int(blocked_after.get("attempt") or 0), blocked_attempt_before)

    def test_timeline_api_rejects_candidate_only_clip_on_original_version(self) -> None:
        """R11-B6-03-R2 (API): candidate clips can never be written into the original version timeline."""
        variant = self.root / "meshy52_timeline_guard.glb"
        shutil.copy2(MESHY_52, variant)
        with self.client() as client:
            asset_id = self._import_meshy(client, variant, "R11 B6 timeline guard")
            before = client.get(f"/api/assets/{asset_id}/versions/v0001/timeline?action=was_retarget_walk", headers=AUTH).json()
            self.assertEqual(before["events"], [])
            self.assertEqual(before["revision"], 0)
            rejected = client.put(
                f"/api/assets/{asset_id}/versions/v0001/timeline", headers=AUTH,
                json={"action": "was_retarget_walk", "events": [{
                    "time_seconds": 0.5, "event_type": "candidate_preview_event",
                    "label": "written while candidate preview open", "sound_id": None, "target": {"probe": True},
                }]},
            )
            self.assertEqual(rejected.status_code, 409, rejected.text)
            self.assertEqual(rejected.json()["detail"]["code"], "timeline_action_not_found")
            self.assertIn("was_retarget_walk", rejected.json()["detail"]["message"])
            after = client.get(f"/api/assets/{asset_id}/versions/v0001/timeline?action=was_retarget_walk", headers=AUTH).json()
            self.assertEqual(after["events"], [])
            self.assertEqual(after["revision"], 0)
            stored = db.list_timeline_events(self.settings, asset_id, "v0001")
            self.assertEqual(stored, [])
            # A clip that really belongs to the version stays editable.
            allowed = client.put(
                f"/api/assets/{asset_id}/versions/v0001/timeline", headers=AUTH,
                json={"action": "Walking", "events": [{"time_seconds": 0.5, "event_type": "footstep", "label": "落脚"}]},
            )
            self.assertEqual(allowed.status_code, 200, allowed.text)
            self.assertEqual(allowed.json()["revision"], 1)
            saved = client.get(f"/api/assets/{asset_id}/versions/v0001/timeline?action=Walking", headers=AUTH).json()
            self.assertEqual([e["event_type"] for e in saved["events"]], ["footstep"])
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], "v0001")
            self.assertEqual([v["version"] for v in detail["versions"]], ["v0001"])


    def test_retry_gate_rejects_superseded_source_version_for_retarget_jobs(self) -> None:
        """R11-B6-03-R1 residual: superseded frozen source_version must gate retarget retries first."""
        variant = self.root / "meshy52_retry_superseded.glb"
        shutil.copy2(MESHY_52, variant)
        with self.client() as client:
            asset_id = self._import_meshy(client, variant, "R11 B6 retry superseded")
            saved = self._save_mapping(client, asset_id)
            self.assertEqual(saved.status_code, 200, saved.text)
            params = {"source_version": "v0001", "asset_version": "v0001", "actions": ["idle"]}
            job = db.create_job(self.settings, asset_id=asset_id, type="retarget_preview", params=params)
            db.update_job(
                self.settings, job["id"], state="failed", error_code="retarget_mapping_missing",
                error_message="pre-seeded failed retarget job", finished_at=db.utc_now(),
            )
            failed = db.get_job(self.settings, job["id"]) or {}
            attempt_before = int(failed.get("attempt") or 0)
            control = db.create_job(
                self.settings, asset_id=asset_id, type="actions",
                params={"source_version": "v0001", "asset_version": "v0001", "actions": ["idle"]},
            )
            db.update_job(
                self.settings, control["id"], state="failed", error_code="probe_control",
                error_message="ordinary writer control", finished_at=db.utc_now(),
            )
            old = db.get_version(self.settings, asset_id, "v0001") or {}
            newer = db.add_version(
                self.settings, asset_id=asset_id, operation="import", state="imported",
                source_sha256="f" * 64, artifact_sha256=str(old.get("artifact_sha256") or ""),
                parent_version="v0001", glb_path=old.get("glb_path"), manifest_path=old.get("manifest_path"),
            )
            asset = db.get_asset(self.settings, asset_id) or {}
            self.assertEqual(str(newer.get("version")), "v0002")
            self.assertEqual(asset.get("latest_version"), "v0002")
            # Ordinary gated writer control and retarget job now share the same superseded decision.
            control_gate = batch.retry_precondition(self.settings, db.get_job(self.settings, control["id"]) or {})
            self.assertFalse(control_gate["ok"], control_gate)
            self.assertEqual(control_gate["code"], "source_version_superseded")
            retry_gate = batch.retry_precondition(self.settings, failed)
            self.assertFalse(retry_gate["ok"], retry_gate)
            self.assertEqual(retry_gate["code"], "source_version_superseded")
            self.assertEqual((retry_gate.get("recovery") or {}).get("route"), "/library")
            listed = next(
                item for item in client.get(f"/api/jobs?asset_id={asset_id}", headers=AUTH).json()
                if item["id"] == job["id"]
            )
            self.assertEqual((listed.get("retry_precondition") or {}).get("code"), "source_version_superseded")
            jobs_before = [item["id"] for item in db.list_jobs(self.settings)]
            versions_before = [
                (v["version"], v["state"]) for v in client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["versions"]
            ]
            retried = client.post(f"/api/jobs/{job['id']}/retry", headers=AUTH)
            self.assertEqual(retried.status_code, 409, retried.text)
            self.assertEqual(retried.headers.get("X-WAS-Precondition-Code"), "source_version_superseded")
            self.assertEqual([item["id"] for item in db.list_jobs(self.settings)], jobs_before)
            still = db.get_job(self.settings, job["id"]) or {}
            self.assertEqual(still.get("state"), "failed")
            self.assertEqual(int(still.get("attempt") or 0), attempt_before)
            detail_after = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail_after["latest_version"], "v0002")
            self.assertEqual([(v["version"], v["state"]) for v in detail_after["versions"]], versions_before)
            self.assertNotIn("v0003", [v["version"] for v in detail_after["versions"]])
            self.assertFalse((self.workspace / "published" / asset_id / "current.json").exists())
            # Interrupted retarget jobs obey the same superseded gate (no attempt/state change).
            db.update_job(self.settings, job["id"], state="interrupted", error_code=None, error_message=None)
            interrupted = db.get_job(self.settings, job["id"]) or {}
            interrupted_gate = batch.retry_precondition(self.settings, interrupted)
            self.assertFalse(interrupted_gate["ok"], interrupted_gate)
            self.assertEqual(interrupted_gate["code"], "source_version_superseded")
            interrupted_retry = client.post(f"/api/jobs/{job['id']}/retry", headers=AUTH)
            self.assertEqual(interrupted_retry.status_code, 409, interrupted_retry.text)
            self.assertEqual(interrupted_retry.headers.get("X-WAS-Precondition-Code"), "source_version_superseded")
            still_interrupted = db.get_job(self.settings, job["id"]) or {}
            self.assertEqual(still_interrupted.get("state"), "interrupted")
            self.assertEqual(int(still_interrupted.get("attempt") or 0), attempt_before)
            self.assertEqual(sorted(item["id"] for item in db.list_jobs(self.settings)), sorted(jobs_before))


if __name__ == "__main__":
    unittest.main()

