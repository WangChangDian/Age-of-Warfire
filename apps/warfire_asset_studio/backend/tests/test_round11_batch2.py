from __future__ import annotations

import copy
import hashlib
import json
import shutil
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from warfire_asset_studio import batch, db, pipeline
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import infer_rest_record_from_glb, inspect_glb

try:  # unittest discover -s backend/tests
    from test_p2_batch import BASELINE, BATCH_FIXTURE, EQUIPMENT_NAMES, FIXTURES, REPO, P2BatchBase
    from test_round10_rest_contract import (
        _inspect_glb,
        _rewrite_glb_json,
        _unrecorded_second_skin_variant,
        _same_armature_second_skin_variant,
        _strip_rest_extras,
    )
except ImportError:  # package-style execution
    from .test_p2_batch import BASELINE, BATCH_FIXTURE, EQUIPMENT_NAMES, FIXTURES, REPO, P2BatchBase
    from .test_round10_rest_contract import (
        _inspect_glb,
        _rewrite_glb_json,
        _unrecorded_second_skin_variant,
        _same_armature_second_skin_variant,
        _strip_rest_extras,
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_glb_json(path: Path) -> dict:
    raw = path.read_bytes()
    json_len = struct.unpack_from("<I", raw, 12)[0]
    return json.loads(raw[20 : 20 + json_len].decode("utf-8"))


class Round11Batch2PreconditionTests(P2BatchBase):
    def _precondition_state(self, client: TestClient, asset_id: str) -> tuple:
        detail = client.get(f"/api/assets/{asset_id}", headers={"Authorization": "Bearer was-p2-token"}).json()
        jobs = client.get("/api/jobs", headers={"Authorization": "Bearer was-p2-token"}).json()
        published_root = self.workspace / "published"
        pointers = []
        if published_root.is_dir():
            for path in sorted(published_root.rglob("*")):
                if path.is_file():
                    pointers.append((str(path.relative_to(self.workspace)), _sha256(path)))
        versions = [
            (item["version"], item["state"], item.get("artifact_sha256"))
            for item in detail.get("versions", [])
        ]
        return (detail.get("latest_version"), tuple(versions), len(jobs), tuple(pointers))

    def _manifest_path(self, asset_id: str, version: str = "v0001") -> Path:
        row = db.get_version(self.settings, asset_id, version)
        self.assertIsNotNone(row, (asset_id, version))
        return Path(str(row["manifest_path"]))

    def _rewrite_manifest(self, asset_id: str, version: str, mutate, *, refresh_glb_sha: bool = False) -> None:
        path = self._manifest_path(asset_id, version)
        payload = json.loads(path.read_text(encoding="utf-8"))
        if refresh_glb_sha:
            row = db.get_version(self.settings, asset_id, version)
            glb = Path(str(row["glb_path"]))
            sha = _sha256(glb)
            payload["glb"]["sha256"] = sha
            payload["glb"]["bytes"] = glb.stat().st_size
            for entry in payload.get("files", []):
                if isinstance(entry, dict) and entry.get("path") == glb.name:
                    entry["sha256"] = sha
                    entry["bytes"] = glb.stat().st_size
        mutate(payload)
        path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    def test_invalid_requests_return_409_without_jobs_versions_or_pointers(self) -> None:
        auth = {"Authorization": "Bearer was-p2-token"}
        with self.client() as client:
            asset_id = self.clone_asset("批次二前置正例", FIXTURES / "mannequin_rig.glb", confirmed=True)
            before = self._precondition_state(client, asset_id)
            detail = client.get(f"/api/assets/{asset_id}", headers=auth).json()
            preconditions = detail["preconditions"]
            self.assertTrue(preconditions["operations"]["rig"]["ok"], preconditions)
            self.assertTrue(preconditions["operations"]["bone_edit"]["ok"], preconditions)
            self.assertTrue(preconditions["operations"]["equip"]["ok"], preconditions)
            self.assertTrue(preconditions["operations"]["actions"]["ok"], preconditions)
            self.assertTrue(preconditions["actions"]["idle"]["ok"], preconditions)
            self.assertFalse(preconditions["actions"]["attack"]["ok"], preconditions["actions"]["attack"])

            invalid_cases = [
                ("equip", {"items": []}, "invalid_equipment"),
                ("equip", {"items": [{"slot": "hand.R", "equipment_id": "equipment.missing"}]}, "invalid_equipment"),
                ("actions", {"actions": []}, "no_actions_selected"),
                ("actions", {"actions": ["does.not.exist"]}, "unknown_action"),
                ("actions", {"actions": ["attack"]}, "action_equipment_missing"),
                ("actions", {"actions": ["idle"], "template_id": "standard_quadruped_14"}, "action_template_mismatch"),
                ("bone_edit", {"edits": []}, "invalid_bone_edit"),
                (
                    "bone_edit",
                    {"coordinate_space": "gltf_yup_world", "edits": [{"bone": "missing.bone", "tail": [0, 0, 0]}]},
                    "bone_not_found",
                ),
                ("weight_edit", {"strokes": []}, "invalid_weight_edit"),
                (
                    "weight_edit",
                    {
                        "strokes": [{
                            "bone": "missing.bone", "center": [0, 0, 0], "radius": 0.1,
                            "strength": 0.5, "mode": "add", "mesh": "",
                        }],
                    },
                    "missing_joint",
                ),
                (
                    "mesh_repair",
                    {"fill_holes": False, "recalc_normals": False, "decimate": False},
                    "invalid_mesh_repair",
                ),
            ]
            for job_type, params, expected_code in invalid_cases:
                with self.subTest(job_type=job_type, expected_code=expected_code):
                    response = client.post(
                        "/api/jobs",
                        headers=auth,
                        json={"type": job_type, "asset_id": asset_id, "params": params},
                    )
                    self.assertEqual(response.status_code, 409, response.text)
                    code = response.headers.get("X-WAS-Precondition-Code", "")
                    self.assertEqual(code, expected_code, response.text)
                    self.assertEqual(self._precondition_state(client, asset_id), before)

            # Batch precheck must use the same direct decision codes.
            attack_precheck = batch.precheck_row(
                self.settings,
                db.get_asset(self.settings, asset_id),
                "v0001",
                {"steps": {"action": True}, "actions": ["attack"], "skip_blocked": True},
                resources=batch._resources(self.settings),
            )
            attack_direct = batch.operation_precondition(
                self.settings, asset_id, "actions", {"actions": ["attack"]}, version_name="v0001"
            )
            self.assertEqual(attack_precheck["reason_code"], attack_direct["code"])
            self.assertEqual(attack_direct["code"], "action_equipment_missing")

            mount_id = self.clone_asset("四足动作模板错配", FIXTURES / "mannequin_rig.glb", kind="mount", confirmed=True)
            template_precheck = batch.precheck_row(
                self.settings,
                db.get_asset(self.settings, mount_id),
                "v0001",
                {
                    "steps": {"action": True}, "actions": ["idle"],
                    "rig_template_id": "standard_quadruped_14", "skip_blocked": True,
                },
                resources=batch._resources(self.settings),
            )
            self.assertEqual(template_precheck["reason_code"], "action_template_mismatch")

            # All no-equipment actions are valid without manufacturing fake gear.
            no_equipment_actions = ["idle", "run", "gather", "build", "hit", "death", "ranged_attack"]
            direct = batch.operation_precondition(
                self.settings, asset_id, "actions",
                {"actions": no_equipment_actions, "action_policy": "only_missing"},
                version_name="v0001",
            )
            self.assertTrue(direct["ok"], direct)
            action_precheck = batch.precheck_row(
                self.settings,
                db.get_asset(self.settings, asset_id),
                "v0001",
                {
                    "steps": {"action": True}, "actions": no_equipment_actions,
                    "action_policy": "only_missing", "skip_blocked": True,
                },
                resources=batch._resources(self.settings),
            )
            self.assertEqual(action_precheck["state"], "ready", action_precheck)

            # Static building bypass stays a positive path and does not create jobs.
            static = self.import_bytes(client, BASELINE / "static.glb", name="静态旁路", kind="building")
            static_id = static["id"]
            static_detail = client.get(f"/api/assets/{static_id}", headers=auth).json()
            self.assertEqual(
                static_detail["preconditions"]["operations"]["rig"]["code"],
                "static_asset_requires_static_export",
            )
            self.assertTrue(static_detail["preconditions"]["operations"]["static_export"]["ok"])
            static_precheck = batch.precheck_row(
                self.settings, db.get_asset(self.settings, static_id), "v0001",
                {"steps": {"rig": True, "equip": True, "action": True}, "skip_blocked": True},
                resources=batch._resources(self.settings),
            )
            self.assertEqual(static_precheck["state"], "skipped")
            self.assertEqual(static_precheck["reason_code"], "static_bypass")
            before_static = self._precondition_state(client, static_id)
            for job_type, params in (
                ("rig", {}),
                ("equip", {"items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}]}),
                ("actions", {"actions": ["idle"]}),
                ("bone_edit", {"coordinate_space": "gltf_yup_world", "edits": [{"bone": "hips", "tail": [0, 1, 0]}]}),
                ("weight_edit", {"strokes": [{"bone": "hips", "center": [0, 0, 0], "radius": 0.1, "strength": 0.5, "mode": "add", "mesh": ""}]}),
            ):
                response = client.post(
                    "/api/jobs", headers=auth,
                    json={"type": job_type, "asset_id": static_id, "params": params},
                )
                self.assertEqual(response.status_code, 409, response.text)
                self.assertEqual(self._precondition_state(client, static_id), before_static)

    def test_rest_candidate_manifest_superseded_and_terminal_gates(self) -> None:
        auth = {"Authorization": "Bearer was-p2-token"}
        with self.client() as client:
            # 1) Candidate state.
            asset_id = self.clone_asset("候选门禁", FIXTURES / "mannequin_rig.glb", confirmed=True)
            db.update_version(self.settings, asset_id, "v0001", state="candidate")
            self.assertEqual(
                batch.operation_precondition(self.settings, asset_id, "equip", {}, version_name="v0001", validate_params=False)["code"],
                "candidate_pending",
            )
            response = client.post(
                "/api/jobs", headers=auth,
                json={"type": "equip", "asset_id": asset_id, "params": {"source_version": "v0001", "items": [
                    {"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}
                ]}},
            )
            self.assertEqual(response.status_code, 409, response.text)
            self.assertEqual(response.headers.get("X-WAS-Precondition-Code"), "candidate_pending")
            db.update_version(self.settings, asset_id, "v0001", state="published")

            # 2) Estimated record not confirmed.
            self._rewrite_manifest(asset_id, "v0001", lambda payload: payload.update({
                "rest_confirmation_status": "pending",
                "rest_confirmation_required": True,
                "rest_estimated": True,
            }))
            estimated = batch.operation_precondition(
                self.settings, asset_id, "actions", {"actions": ["idle"]}, version_name="v0001"
            )
            self.assertEqual(estimated["code"], "estimated_unconfirmed", estimated)
            response = client.post(
                "/api/jobs", headers=auth,
                json={"type": "actions", "asset_id": asset_id, "params": {"source_version": "v0001", "actions": ["idle"]}},
            )
            self.assertEqual(response.status_code, 409, response.text)
            self.assertEqual(response.headers.get("X-WAS-Precondition-Code"), "estimated_unconfirmed")
            self._rewrite_manifest(asset_id, "v0001", lambda payload: payload.update({
                "rest_confirmation_status": "confirmed",
                "rest_confirmation_required": True,
                "rest_estimated": True,
            }))
            self.assertTrue(batch.operation_precondition(
                self.settings, asset_id, "actions", {"actions": ["idle"]}, version_name="v0001"
            )["ok"])

            # 3) Rest hash mismatch and corrupt manifest.
            original = self._manifest_path(asset_id, "v0001").read_text(encoding="utf-8")
            self._rewrite_manifest(asset_id, "v0001", lambda payload: payload.update({"rest_record_sha256": "0" * 64}))
            mismatch = batch.operation_precondition(self.settings, asset_id, "equip", {}, version_name="v0001", validate_params=False)
            self.assertEqual(mismatch["code"], "rest_record_mismatch", mismatch)
            response = client.post(
                "/api/jobs", headers=auth,
                json={"type": "equip", "asset_id": asset_id, "params": {"source_version": "v0001", "items": [
                    {"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}
                ]}},
            )
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.headers.get("X-WAS-Precondition-Code"), "rest_record_mismatch")
            self._manifest_path(asset_id, "v0001").write_text("{broken", encoding="utf-8")
            corrupt = batch.operation_precondition(self.settings, asset_id, "equip", {}, version_name="v0001", validate_params=False)
            self.assertEqual(corrupt["code"], "manifest_corrupt", corrupt)
            self._manifest_path(asset_id, "v0001").write_text(original, encoding="utf-8")

            # 4) Embedded signature corruption must be reported as invalid_rest_record.
            row = db.get_version(self.settings, asset_id, "v0001")
            glb_path = Path(str(row["glb_path"]))
            doc = _read_glb_json(glb_path)
            changed = False
            for node in doc.get("nodes", []):
                extras = node.get("extras") if isinstance(node.get("extras"), dict) else {}
                raw_record = extras.get("was_bone_rest")
                if raw_record:
                    record = json.loads(raw_record) if isinstance(raw_record, str) else raw_record
                    record["signature"] = "sha256:" + "f" * 64
                    extras["was_bone_rest"] = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
                    changed = True
                    break
            self.assertTrue(changed)
            _rewrite_glb_json(glb_path, glb_path, doc)
            new_sha = _sha256(glb_path)
            db.update_version(self.settings, asset_id, "v0001", artifact_sha256=new_sha)
            self._rewrite_manifest(asset_id, "v0001", lambda payload: None, refresh_glb_sha=True)
            signature = batch.operation_precondition(
                self.settings, asset_id, "equip", {}, version_name="v0001", validate_params=False
            )
            self.assertEqual(signature["code"], "invalid_rest_record", signature)

            # 5) Raw legacy skinned imports block downstream writers before jobs, while
            # rig/bone-edit remain explicit candidate-producing recovery paths.
            legacy_id = self.import_bytes(client, FIXTURES / "mannequin_rig.glb", name="旧蒙皮缺失 rest")["id"]
            before = self._precondition_state(client, legacy_id)
            for job_type, params in (
                ("equip", {"items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}]}),
                ("actions", {"actions": ["idle"]}),
                ("weight_edit", {"strokes": [{"bone": "forearm.R", "center": [0, 0, 0], "radius": 0.1, "strength": 0.5, "mode": "add", "mesh": ""}]}),
                ("mesh_repair", {"fill_holes": True}),
            ):
                response = client.post(
                    "/api/jobs", headers=auth,
                    json={"type": job_type, "asset_id": legacy_id, "params": {"source_version": "v0001", **params}},
                )
                self.assertEqual(response.status_code, 409, (job_type, response.text))
                self.assertEqual(response.headers.get("X-WAS-Precondition-Code"), "missing_rest_record")
                self.assertEqual(self._precondition_state(client, legacy_id), before)
            self.assertTrue(batch.operation_precondition(
                self.settings, legacy_id, "rig", {"template_id": "standard_humanoid_18"}, version_name="v0001"
            )["ok"])
            self.assertTrue(batch.operation_precondition(
                self.settings, legacy_id, "bone_edit",
                {"coordinate_space": "gltf_yup_world", "edits": [{"bone": "forearm.R", "head": [-0.4, 1.3, 0.0]}]},
                version_name="v0001",
            )["ok"])

            # 6) No source, no skeleton, and no rest metadata-free same armature behavior.
            bare = db.create_asset(self.settings, name="无源版本", kind="unit")
            self.assertEqual(
                batch.operation_precondition(self.settings, bare["id"], "rig", {})["code"],
                "missing_source",
            )
            unskinned_id = self.import_bytes(client, FIXTURES / "mannequin_static.glb", name="无骨架前置")["id"]
            for op in ("equip", "actions", "bone_edit", "weight_edit"):
                result = batch.operation_precondition(self.settings, unskinned_id, op, {}, version_name="v0001", validate_params=False)
                self.assertEqual(result["code"], "missing_skeleton", (op, result))
            self.assertTrue(batch.operation_precondition(
                self.settings, unskinned_id, "mesh_repair", {"fill_holes": True, "preview": True}, version_name="v0001"
            )["ok"])

            # 7) Synthetic unweighted report (inspector rejects such raw uploads, so
            # exercise the exact shared branch with an injected actual report).
            confirmed_again = self.clone_asset("未绑定顶点分支", FIXTURES / "mannequin_rig.glb", confirmed=True)
            synthetic = {
                "ok": True,
                "rig": {
                    "has_skin": True,
                    "unweighted_vertices": 2,
                    "invalid_weight_components": 0,
                    "invalid_weight_rows": 0,
                    "invalid_joint_references": 0,
                    "duplicate_joint_references": 0,
                    "terminal_multi_skin_assembly": False,
                    "joint_names": ["hips", "forearm.R"],
                },
            }
            with patch.object(batch, "_inspect_actual_glb", return_value=(synthetic, None)):
                result = batch.operation_precondition(
                    self.settings, confirmed_again, "equip", {}, version_name="v0001", validate_params=False
                )
                self.assertEqual(result["code"], "unweighted_vertices", result)
                before_synthetic = self._precondition_state(client, confirmed_again)
                response = client.post(
                    "/api/jobs", headers=auth,
                    json={"type": "equip", "asset_id": confirmed_again, "params": {
                        "source_version": "v0001", "items": [
                            {"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}
                        ]
                    }},
                )
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.headers.get("X-WAS-Precondition-Code"), "unweighted_vertices")
                self.assertEqual(self._precondition_state(client, confirmed_again), before_synthetic)

            # 8) True out-of-tree multi-armature combination is terminal for every writer.
            terminal_raw = self.root / "terminal_raw.glb"
            terminal = self.root / "terminal.glb"
            _unrecorded_second_skin_variant(FIXTURES / "mannequin_rig.glb", terminal_raw, joint_name="terminal_joint")
            _strip_rest_extras(terminal_raw, terminal)
            report = _inspect_glb(terminal)
            self.assertTrue(report.get("ok"), report.get("errors"))
            self.assertTrue((report.get("rig") or {}).get("terminal_multi_skin_assembly"))
            terminal_asset = self.import_bytes(client, terminal, name="终态多骨架", kind="chariot")
            terminal_id = terminal_asset["id"]
            terminal_before = self._precondition_state(client, terminal_id)
            terminal_cases = [
                ("rig", {"template_id": "vehicle_chassis_4"}),
                ("equip", {"items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}]}),
                ("actions", {"actions": ["idle"]}),
                ("action", {"actions": ["idle"]}),
                ("weight_edit", {"strokes": [{"bone": "hips", "center": [0, 0, 0], "radius": 0.1, "strength": 0.5, "mode": "add", "mesh": ""}]}),
                ("mesh_repair", {"fill_holes": True}),
                ("bone_edit", {"coordinate_space": "gltf_yup_world", "edits": [{"bone": "hips", "head": [0, 1, 0]}]}),
            ]
            for job_type, params in terminal_cases:
                response = client.post(
                    "/api/jobs", headers=auth,
                    json={"type": job_type, "asset_id": terminal_id, "params": {"source_version": "v0001", **params}},
                )
                self.assertEqual(response.status_code, 409, (job_type, response.text))
                self.assertEqual(response.headers.get("X-WAS-Precondition-Code"), "terminal_multi_armature")
                self.assertIn("终态", response.text)
                self.assertEqual(self._precondition_state(client, terminal_id), terminal_before)

            # 9) Same-armature multi-skin metadata-free input is recoverable pending,
            # not terminal, and can enter the explicit rig candidate path.
            base_confirmed = self.clone_asset("同骨架多 skin 基座", FIXTURES / "mannequin_rig.glb", confirmed=True)
            base_row = db.get_version(self.settings, base_confirmed, "v0001")
            same_raw = self.root / "same_multi_raw.glb"
            same = self.root / "same_multi.glb"
            _same_armature_second_skin_variant(Path(str(base_row["glb_path"])), same_raw, joint_subset=4)
            _strip_rest_extras(same_raw, same)
            same_report = _inspect_glb(same)
            self.assertTrue(same_report.get("ok"), same_report.get("errors"))
            same_rig = same_report.get("rig") or {}
            self.assertFalse(same_rig.get("terminal_multi_skin_assembly"), same_rig)
            self.assertEqual(same_rig.get("binding_mode"), "multi_skin")
            inferred, _armature = infer_rest_record_from_glb(
                same, template=pipeline.template_by_id("standard_humanoid_18")
            )
            self.assertTrue(inferred.get("estimated"))
            same_asset = self.import_bytes(client, same, name="同骨架多 skin", kind="unit")
            same_id = same_asset["id"]
            before_same = self._precondition_state(client, same_id)
            same_rig_precondition = batch.operation_precondition(
                self.settings, same_id, "rig", {"template_id": "standard_humanoid_18"}, version_name="v0001"
            )
            self.assertTrue(same_rig_precondition["ok"], same_rig_precondition)
            same_precheck = batch.precheck_row(
                self.settings, db.get_asset(self.settings, same_id), "v0001",
                {"steps": {"rig": True}, "rig_template_id": "standard_humanoid_18", "skip_blocked": True},
                resources=batch._resources(self.settings),
            )
            # Existing legacy rig reuse is a no-op in batch; the explicit
            # recovery path is a single rig/bone_edit job, never a silent write.
            self.assertEqual(same_precheck["state"], "skipped", same_precheck)
            rig_op = next(op for op in same_precheck["operations"] if op.get("step") == "rig")
            self.assertEqual(rig_op["action"], "reuse")
            self.assertEqual(self._precondition_state(client, same_id), before_same)

            # 10) Stale snapshot rows are invalidated when the asset switches versions.
            stale_id = self.clone_asset("换版失效", FIXTURES / "mannequin_rig.glb", confirmed=True)
            stale_snap = client.post(
                "/api/batches", headers=auth,
                json={
                    "name": "换版失效批次", "asset_ids": [stale_id], "selected_asset_ids": [stale_id],
                    "options": {"steps": {"rig": True, "equip": True}, "required_equipment_slots": ["hand.R"], "skip_blocked": True},
                    "row_overrides": {stale_id: {"equipment": {"hand.R": "equipment.bronze_sword"}}},
                },
            ).json()
            self.assertEqual(stale_snap["preflight_counts"]["ready"], 1)
            source = db.get_version(self.settings, stale_id, "v0001")
            source_dir = Path(str(source["glb_path"])).parent
            v2_dir = source_dir.parent / "v0002"
            v2_dir.mkdir()
            (v2_dir / "model.glb").write_bytes(Path(str(source["glb_path"])).read_bytes())
            manifest = json.loads(Path(str(source["manifest_path"])).read_text(encoding="utf-8"))
            manifest["version"] = "v0002"
            manifest["glb"]["path"] = "model.glb"
            manifest["glb"]["sha256"] = _sha256(v2_dir / "model.glb")
            manifest["glb"]["bytes"] = (v2_dir / "model.glb").stat().st_size
            for entry in manifest.get("files", []):
                if isinstance(entry, dict) and entry.get("path") == "source.glb":
                    entry["path"] = "model.glb"
                    entry["sha256"] = manifest["glb"]["sha256"]
                    entry["bytes"] = manifest["glb"]["bytes"]
            (v2_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            db.add_version(
                self.settings, asset_id=stale_id, version="v0002", operation="rig", state="published",
                source_sha256=str(source["source_sha256"]), artifact_sha256=_sha256(v2_dir / "model.glb"),
                glb_path=str(v2_dir / "model.glb"), manifest_path=str(v2_dir / "manifest.json"),
                report_path=str(v2_dir / "manifest.json"),
            )
            refreshed = client.get(f"/api/batches/{stale_snap['id']}", headers=auth).json()
            self.assertEqual(refreshed["rows"][0]["state"], "blocked")
            self.assertEqual(refreshed["rows"][0]["reason_code"], "source_version_superseded")
            self.assertEqual(refreshed["rows"][0]["recovery"]["action"], "refresh_precheck")
            jobs_before = len(client.get("/api/jobs", headers=auth).json())
            execute = client.post(
                f"/api/batches/{stale_snap['id']}/execute", headers=auth, json={"revision": refreshed["revision"]}
            )
            self.assertEqual(execute.status_code, 409, execute.text)
            self.assertEqual(len(client.get("/api/jobs", headers=auth).json()), jobs_before)
            fresh = client.post(
                "/api/batches", headers=auth,
                json={
                    "name": "换版新轮", "asset_ids": [stale_id], "selected_asset_ids": [stale_id],
                    "options": {"steps": {"rig": True, "equip": True}, "required_equipment_slots": ["hand.R"], "skip_blocked": True},
                    "row_overrides": {stale_id: {"equipment": {"hand.R": "equipment.bronze_sword"}}},
                },
            ).json()
            self.assertEqual(fresh["rows"][0]["asset_version"], "v0002")
            self.assertEqual(fresh["preflight_counts"]["ready"], 1, fresh["rows"][0]["precheck"])

    def test_batch_selection_checkpoint_filter_and_interrupted_recovery(self) -> None:
        auth = {"Authorization": "Bearer was-p2-token"}
        fixture = json.loads(BATCH_FIXTURE.read_text(encoding="utf-8"))
        rows = [{k: v for k, v in row.items() if k != "expected"} for row in fixture["rows"]]
        ids: list[str] = []
        overrides: dict[str, dict] = {}
        for row in rows:
            asset_id = self.clone_asset(row["name"], FIXTURES / "mannequin_rig.glb", confirmed=True)
            ids.append(asset_id)
            equipment = {}
            if row.get("right"):
                equipment["hand.R"] = EQUIPMENT_NAMES[row["right"]]
            if row.get("left"):
                equipment["hand.L"] = EQUIPMENT_NAMES[row["left"]]
            override: dict = {"equipment": equipment}
            if row["rig"] != "标准人形":
                override["rig_template_id"] = "standard_cavalry"
            overrides[asset_id] = override
        selected = [ids[i] for i, row in enumerate(rows) if row["selected"]]
        options = {
            "steps": {"rig": True, "equip": True, "action": False},
            "required_equipment_slots": ["hand.R", "hand.L"],
            "skip_blocked": True,
        }
        with self.client() as client:
            snap = client.post(
                "/api/batches", headers=auth,
                json={"name": "批次二六行", "asset_ids": ids, "selected_asset_ids": selected, "options": options, "row_overrides": overrides},
            ).json()
            self.assertEqual(snap["preflight_counts"], {
                "total": 6, "selected": 5, "excluded": 1, "ready": 3, "pending": 2, "not_applicable": 0,
            })
            roman_id = next(row["asset_id"] for row in snap["rows"] if row["asset"]["name"] == "罗马剑士")
            huaxia_id = next(row["asset_id"] for row in snap["rows"] if row["asset"]["name"] == "华夏剑士")
            # Exclude Roman: ready 3 -> 2, selection 5 -> 4, exclusion retained.
            selected_after = [asset_id for asset_id in selected if asset_id != roman_id]
            excluded_snap = client.put(
                f"/api/batches/{snap['id']}", headers=auth,
                json={"revision": snap["revision"], "selected_asset_ids": selected_after},
            ).json()
            self.assertEqual(excluded_snap["preflight_counts"]["selected"], 4)
            self.assertEqual(excluded_snap["preflight_counts"]["excluded"], 2)
            self.assertEqual(excluded_snap["preflight_counts"]["ready"], 2)
            by_id = {row["asset_id"]: row for row in excluded_snap["rows"]}
            self.assertEqual(by_id[roman_id]["state"], "excluded")
            # Switching the rig template must not revive excluded rows or add rig writes.
            switched = client.put(
                f"/api/batches/{snap['id']}", headers=auth,
                json={"revision": excluded_snap["revision"], "options": {**options, "rig_template_id": "standard_quadruped_14"}},
            ).json()
            by_id_switched = {row["asset_id"]: row for row in switched["rows"]}
            self.assertEqual(by_id_switched[roman_id]["state"], "excluded")
            for row in switched["rows"]:
                if row["asset_id"] == roman_id:
                    continue
                for op in row["precheck"].get("operations", []):
                    if op.get("step") == "rig":
                        self.assertNotIn(op.get("action"), {"create", "replace"}, row)
            restored = client.put(
                f"/api/batches/{snap['id']}", headers=auth,
                json={"revision": switched["revision"], "options": options},
            ).json()
            self.assertEqual(restored["preflight_counts"]["ready"], 2)
            # Changing only Huaxia's sword changes only Huaxia's effective config hash.
            before_hashes = {
                row["asset_id"]: row["precheck"]["effective"]["config_hash"]
                for row in restored["rows"] if row["selected"]
            }
            updated = client.put(
                f"/api/batches/{snap['id']}", headers=auth,
                json={
                    "revision": restored["revision"],
                    "row_overrides": {huaxia_id: {"equipment": {
                        "hand.R": "equipment.roman_sword", "hand.L": "equipment.wooden_shield",
                    }}},
                },
            ).json()
            after_hashes = {row["asset_id"]: row["precheck"]["effective"]["config_hash"] for row in updated["rows"]}
            self.assertNotEqual(after_hashes[huaxia_id], before_hashes[huaxia_id])
            for asset_id, old_hash in before_hashes.items():
                if asset_id != huaxia_id:
                    self.assertEqual(after_hashes[asset_id], old_hash, asset_id)

        # Selective retry checkpoint filter: changing equip invalidates equip/action
        # checkpoints but keeps completed rig output cached.
        asset_id = self.clone_asset("检查点过滤", FIXTURES / "mannequin_rig.glb", confirmed=True)
        snapshot = batch.create_snapshot(
            self.settings,
            name="检查点过滤批次",
            asset_ids=[asset_id],
            selected_asset_ids=[asset_id],
            options={
                "steps": {"rig": True, "equip": True, "action": True},
                "required_equipment_slots": ["hand.R"],
                "equipment_defaults": {"hand.R": "equipment.bronze_sword"},
                "actions": ["idle"], "action_policy": "only_missing", "skip_blocked": True,
            },
        )
        self.assertEqual(snapshot["rows"][0]["state"], "ready", snapshot["rows"][0]["precheck"])
        jobs, snapshot = batch.plan_jobs(self.settings, snapshot["id"], expected_revision=snapshot["revision"])
        job = jobs[0]
        checkpoint = {
            "completed": {
                "rig:reuse_existing_rig": {"version": "v0002", "outputs": []},
                "equip:inspect_result": {"outputs": []},
                "equip:godot_verify": {"outputs": []},
                "action:inspect_result": {"outputs": []},
                "action:godot_verify": {"outputs": []},
            },
            "data": {"rig:keep": "yes", "equip:drop": "yes", "action:drop": "yes"},
        }
        db.update_job(self.settings, job["id"], state="failed", checkpoint_json=json.dumps(checkpoint))
        db.finish_batch_row(self.settings, job_id=job["id"], state="failed", error="模拟装备阶段失败")
        row = db.get_batch_row(self.settings, snapshot["id"], asset_id)
        self.assertEqual(row["state"], "failed")
        versions_before = [(v["version"], v["state"]) for v in db.get_asset(self.settings, asset_id)["versions"]]
        snapshot_now = batch.update_snapshot(
            self.settings,
            snapshot["id"],
            row_overrides={asset_id: {"equipment": {"hand.R": "equipment.roman_sword"}}},
        )
        self.assertEqual(snapshot_now["rows"][0]["state"], "failed")
        retried_job, retried_snapshot = batch.retry_row(self.settings, snapshot["id"], asset_id)
        self.assertEqual(retried_job["state"], "queued")
        self.assertEqual(retried_job["attempt"], 2)
        new_checkpoint = retried_job.get("checkpoint") or {}
        completed = new_checkpoint.get("completed") or {}
        data = new_checkpoint.get("data") or {}
        self.assertIn("rig:reuse_existing_rig", completed)
        self.assertEqual(data.get("rig:keep"), "yes")
        self.assertFalse(any(str(key).startswith(("equip:", "action:")) for key in completed))
        self.assertFalse(any(str(key).startswith(("equip:", "action:")) for key in data))
        self.assertEqual(retried_snapshot["rows"][0]["state"], "queued")
        self.assertEqual(
            [(v["version"], v["state"]) for v in db.get_asset(self.settings, asset_id)["versions"]],
            versions_before,
        )
        db.cancel_job_transaction(self.settings, retried_job["id"])

        # Crash/restart recovery synchronizes job + row + snapshot and exposes the
        # same retry precondition used by the Tasks UI.
        interrupt_id = self.clone_asset("中断恢复", FIXTURES / "mannequin_rig.glb", confirmed=True)
        interrupt_snap = batch.create_snapshot(
            self.settings,
            name="中断恢复批次",
            asset_ids=[interrupt_id],
            selected_asset_ids=[interrupt_id],
            options={
                "steps": {"rig": True, "equip": True},
                "required_equipment_slots": ["hand.R"],
                "equipment_defaults": {"hand.R": "equipment.bronze_sword"},
                "skip_blocked": True,
            },
        )
        interrupt_jobs, _ = batch.plan_jobs(self.settings, interrupt_snap["id"], expected_revision=interrupt_snap["revision"])
        interrupt_job = interrupt_jobs[0]
        db.update_job(self.settings, interrupt_job["id"], state="running")
        db.update_batch_row(self.settings, interrupt_snap["id"], interrupt_id, state="running", job_id=interrupt_job["id"])
        self.assertEqual(db.recover_interrupted_jobs(self.settings), 1)
        recovered_job = db.get_job(self.settings, interrupt_job["id"])
        recovered_row = db.get_batch_row(self.settings, interrupt_snap["id"], interrupt_id)
        recovered_snap = batch.get_snapshot(self.settings, interrupt_snap["id"])
        self.assertEqual(recovered_job["state"], "interrupted")
        self.assertEqual(recovered_row["state"], "interrupted")
        self.assertEqual(recovered_snap["execution_counts"]["interrupted"], 1)
        self.assertEqual(recovered_snap["rows"][0]["recovery"]["action"], "retry_row")
        retry_gate = batch.retry_precondition(self.settings, recovered_job)
        self.assertTrue(retry_gate["ok"], retry_gate)
        with self.client() as client:
            api_job = client.get(f"/api/jobs/{interrupt_job['id']}", headers=auth).json()
            self.assertEqual(api_job["retry_precondition"]["ok"], True)

    def test_tool_dependencies_only_block_dependent_jobs(self) -> None:
        auth = {"Authorization": "Bearer was-p2-token"}
        with self.client() as client:
            building_id = self.import_bytes(client, BASELINE / "static.glb", name="工具依赖静态", kind="building")["id"]
            unit_id = self.clone_asset("工具依赖动态", FIXTURES / "mannequin_rig.glb", confirmed=True)

        calls: list[str] = []
        def fake_tool(settings, tool):
            calls.append(tool)
            return "godot missing" if tool == "godot" else ""
        with patch.object(batch, "_tool_runtime_error", side_effect=fake_tool):
            calls.clear()
            static_result = batch.operation_precondition(
                self.settings, building_id, "static_export", {}, version_name="v0001", check_tools=True
            )
            self.assertEqual(static_result["code"], "tool_unavailable")
            self.assertEqual(calls, ["godot"])
            calls.clear()
            inspect_result = batch.operation_precondition(
                self.settings, unit_id, "inspect", {}, version_name="v0001", check_tools=True
            )
            self.assertTrue(inspect_result["ok"], inspect_result)
            self.assertEqual(calls, [])

        # execute_job inspect never touches Blender/Godot.
        inspect_job = db.create_job(self.settings, asset_id=unit_id, type="inspect", params={})
        with patch.object(pipeline, "require_verified_blender_runtime", side_effect=AssertionError("blender called")), \
             patch.object(pipeline, "require_godot_runtime", side_effect=AssertionError("godot called")):
            result = pipeline.execute_job(self.settings, inspect_job, lambda *args, **kwargs: None)
        self.assertTrue(result["inspection"]["ok"])

        # static_export requires Godot but never Blender.
        static_job = {
            "id": "job-static-tool-gate", "asset_id": building_id, "type": "static_export",
            "params": {"source_version": "v0001"},
        }
        with patch.object(pipeline, "require_verified_blender_runtime", side_effect=AssertionError("blender called")), \
             patch.object(pipeline, "require_godot_runtime", side_effect=RuntimeError("GODOT_GATE")):
            with self.assertRaisesRegex(RuntimeError, "GODOT_GATE"):
                pipeline.execute_job(self.settings, static_job, lambda *args, **kwargs: None)

        # Dynamic production jobs still require both verified runtimes.
        rig_job = {
            "id": "job-rig-tool-gate", "asset_id": unit_id, "type": "rig",
            "params": {"source_version": "v0001"},
        }
        with patch.object(pipeline, "require_verified_blender_runtime", side_effect=RuntimeError("BLENDER_GATE")), \
             patch.object(pipeline, "require_godot_runtime", side_effect=AssertionError("godot called")):
            with self.assertRaisesRegex(RuntimeError, "BLENDER_GATE"):
                pipeline.execute_job(self.settings, rig_job, lambda *args, **kwargs: None)
        with patch.object(pipeline, "require_verified_blender_runtime", return_value="/Applications/Blender.app/Contents/MacOS/Blender"), \
             patch.object(pipeline, "require_godot_runtime", side_effect=RuntimeError("GODOT_GATE")):
            with self.assertRaisesRegex(RuntimeError, "GODOT_GATE"):
                pipeline.execute_job(self.settings, rig_job, lambda *args, **kwargs: None)

        # Import/browse works with deliberately invalid tool paths; only the
        # dependent operations report tool_unavailable in the UI bundle.
        bad = load_settings(
            repo_root=REPO,
            workspace_root=self.root / "bad-tool-workspace",
            api_token="was-p2-token",
            blender_path=str(self.root / "missing-blender"),
            godot_path=str(self.root / "missing-godot"),
        )
        with TestClient(create_app(bad)) as client:
            imported = client.post(
                "/api/assets/import",
                params={"filename": "static.glb", "name": "无工具导入", "kind": "building"},
                headers=auth,
                content=(BASELINE / "static.glb").read_bytes(),
            )
            self.assertEqual(imported.status_code, 200, imported.text)
            asset_id = imported.json()["asset"]["id"]
            self.assertEqual(client.get("/api/assets", headers=auth).status_code, 200)
            bundle = client.get(f"/api/assets/{asset_id}", headers=auth).json()["preconditions"]
            self.assertEqual(bundle["operations"]["static_export"]["code"], "tool_unavailable")
            self.assertFalse(bundle["tools"]["blender"] == "" and bundle["tools"]["godot"] == "")

    def test_route_template_selection_is_shared_by_bundle_and_single_gate(self) -> None:
        expected = {
            "mount": "standard_quadruped_14",
            "chariot": "vehicle_chassis_4",
        }
        with self.client():
            for kind, template_id in expected.items():
                asset_id = self.clone_asset(f"路线模板 {kind}", FIXTURES / "mannequin_rig.glb", kind=kind, confirmed=True)
                bundle = batch.precondition_bundle(self.settings, asset_id, check_tools=False)
                self.assertTrue(bundle["operations"]["rig"]["ok"], (kind, bundle["operations"]["rig"]))
                self.assertEqual(
                    bundle["operations"]["rig"]["details"]["rig_template_id"],
                    template_id,
                    (kind, bundle["operations"]["rig"]),
                )
                direct = batch.operation_precondition(
                    self.settings, asset_id, "rig", {},
                    version_name="v0001", check_tools=False,
                )
                self.assertTrue(direct["ok"], (kind, direct))
                self.assertEqual(direct["details"]["rig_template_id"], template_id)

    def test_retry_gate_invalidates_after_version_switch_and_manual_action_is_protected(self) -> None:
        with self.client():
            asset_id = self.clone_asset("换版重试门禁", FIXTURES / "mannequin_rig.glb", confirmed=True)
            job = db.create_job(
                self.settings,
                asset_id=asset_id,
                type="actions",
                params={"source_version": "v0001", "actions": ["idle"]},
            )
            db.update_job(self.settings, job["id"], state="failed", error_code="ProbeFailure", error_message="failed")
            source = db.get_version(self.settings, asset_id, "v0001")
            source_dir = Path(str(source["glb_path"])).parent
            v2_dir = source_dir.parent / "v0002"
            v2_dir.mkdir()
            (v2_dir / "model.glb").write_bytes(Path(str(source["glb_path"])).read_bytes())
            manifest = json.loads(Path(str(source["manifest_path"])).read_text(encoding="utf-8"))
            manifest["version"] = "v0002"
            manifest["glb"]["path"] = "model.glb"
            manifest["glb"]["sha256"] = _sha256(v2_dir / "model.glb")
            manifest["glb"]["bytes"] = (v2_dir / "model.glb").stat().st_size
            for entry in manifest.get("files", []):
                if isinstance(entry, dict) and entry.get("path") == "source.glb":
                    entry.update({
                        "path": "model.glb",
                        "sha256": manifest["glb"]["sha256"],
                        "bytes": manifest["glb"]["bytes"],
                    })
            (v2_dir / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
            )
            db.add_version(
                self.settings, asset_id=asset_id, version="v0002", operation="rig", state="published",
                source_sha256=str(source["source_sha256"]), artifact_sha256=_sha256(v2_dir / "model.glb"),
                glb_path=str(v2_dir / "model.glb"), manifest_path=str(v2_dir / "manifest.json"),
                report_path=str(v2_dir / "manifest.json"),
            )

            # A failed job frozen on v0001 is not retryable after latest moved to v0002.
            gate = batch.retry_precondition(self.settings, db.get_job(self.settings, job["id"]))
            self.assertFalse(gate["ok"], gate)
            self.assertEqual(gate["code"], "source_version_superseded")
            self.assertEqual(gate["recovery"]["route"], "/library")

            # Existing manual actions remain protected in batch planning even
            # when a replacement policy is requested without explicit permission.
            manual_id = self.clone_asset("手工动作保护", FIXTURES / "mannequin_rig.glb", confirmed=True)
            manifest_path = self._manifest_path(manual_id, "v0001")
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            payload["action_details"] = [{"id": "elbow_test", "source": "manual"}]
            manifest_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            precheck = batch.precheck_row(
                self.settings,
                db.get_asset(self.settings, manual_id),
                "v0001",
                {
                    "steps": {"action": True, "rig": False, "equip": False},
                    "actions": ["elbow_test"], "action_policy": "replace",
                    "allow_replace_manual": False, "skip_blocked": True,
                },
                resources=batch._resources(self.settings),
            )
            self.assertEqual(precheck["state"], "skipped", precheck)
            action_op = next(op for op in precheck["operations"] if op.get("step") == "action")
            self.assertEqual(action_op["action"], "reuse")
            self.assertEqual(action_op["reason_code"], "manual_protected")
            self.assertTrue(all(op.get("action") != "replace" for op in precheck["operations"]))

    def _stage_retry_fixture(self, *, external_glb: Path | None = None):
        asset_id = self.clone_asset("依赖指纹回归", FIXTURES / "mannequin_rig.glb", confirmed=True)
        equipment: object = "equipment.bronze_sword"
        if external_glb is not None:
            equipment = {"equipment_id": "equipment.bronze_sword", "glb_path": str(external_glb)}
        snapshot = batch.create_snapshot(
            self.settings,
            name="依赖指纹回归批次",
            asset_ids=[asset_id],
            selected_asset_ids=[asset_id],
            options={
                "steps": {"rig": True, "equip": True, "action": True},
                "keep_valid_rigs": False,
                "required_equipment_slots": ["hand.R"],
                "equipment_defaults": {"hand.R": equipment},
                "actions": ["idle"],
                "action_policy": "only_missing",
                "skip_blocked": True,
            },
        )
        self.assertEqual(snapshot["rows"][0]["state"], "ready", snapshot["rows"][0]["precheck"])
        jobs, snapshot = batch.plan_jobs(self.settings, snapshot["id"], expected_revision=snapshot["revision"])
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        checkpoint = {
            "completed": {
                "rig:bind": {"version": "v0002", "outputs": []},
                "equip:apply": {"version": "v0003", "outputs": []},
                "action:apply": {"version": "v0004", "outputs": []},
            },
            "data": {"rig:keep": "r", "equip:keep": "e", "action:keep": "a"},
        }
        db.update_job(
            self.settings,
            job["id"],
            state="failed",
            error_code="probe_failure",
            error_message="依赖指纹回归夹具失败",
            checkpoint_json=json.dumps(checkpoint, ensure_ascii=False, separators=(",", ":")),
        )
        db.finish_batch_row(self.settings, job_id=job["id"], state="failed", error="依赖指纹回归夹具失败")
        return asset_id, snapshot, db.get_job(self.settings, job["id"]), checkpoint

    def _retry_with_resources(
        self,
        *,
        resource_mutator=None,
        external_glb: Path | None = None,
        external_mutator=None,
    ):
        asset_id, snapshot, job, original_checkpoint = self._stage_retry_fixture(external_glb=external_glb)
        old_params = dict(job.get("params") or {})
        old_fp = dict(old_params.get("stage_fingerprints") or {})
        old_hash = str(old_params.get("config_hash") or "")
        old_dependencies = dict(old_params.get("dependency_fingerprints") or {})
        resources = copy.deepcopy(batch._resources(self.settings))
        if resource_mutator is not None:
            resource_mutator(resources)
        if external_mutator is not None:
            self.assertIsNotNone(external_glb)
            external_mutator(external_glb)
        with patch.object(batch, "_resources", return_value=resources):
            retried, _ = batch.retry_row(self.settings, snapshot["id"], asset_id)
        new_params = dict(retried.get("params") or {})
        result = {
            "old_fp": old_fp,
            "new_fp": dict(new_params.get("stage_fingerprints") or {}),
            "old_hash": old_hash,
            "new_hash": str(new_params.get("config_hash") or ""),
            "old_dependencies": old_dependencies,
            "new_dependencies": dict(new_params.get("dependency_fingerprints") or {}),
            "completed": dict((retried.get("checkpoint") or {}).get("completed") or {}),
            "data": dict((retried.get("checkpoint") or {}).get("data") or {}),
            "original_checkpoint": original_checkpoint,
            "job": retried,
        }
        db.cancel_job_transaction(self.settings, retried["id"])
        return result

    def test_stage_fingerprint_template_change_invalidates_rig_equip_action(self) -> None:
        def mutate_content(resources):
            resources["rigs"]["standard_humanoid_18"]["description"] = "dependency fingerprint probe content"

        def mutate_version(resources):
            resources["rigs"]["standard_humanoid_18"]["version"] = "9.9.9"

        for label, mutate in (("content", mutate_content), ("version", mutate_version)):
            with self.subTest(kind=label):
                result = self._retry_with_resources(resource_mutator=mutate)
                for stage in ("rig", "equip", "action"):
                    self.assertNotEqual(result["old_fp"].get(stage), result["new_fp"].get(stage), stage)
                old_dependency = result["old_dependencies"]["rig_template"]
                new_dependency = result["new_dependencies"]["rig_template"]
                self.assertNotEqual(old_dependency.get("content_sha256"), new_dependency.get("content_sha256"))
                if label == "content":
                    self.assertEqual(old_dependency.get("version"), new_dependency.get("version"))
                else:
                    self.assertNotEqual(old_dependency.get("version"), new_dependency.get("version"))
                self.assertEqual(result["completed"], {})
                self.assertEqual(result["data"], {})
                self.assertNotEqual(result["old_hash"], result["new_hash"])

    def test_stage_fingerprint_action_change_only_invalidates_action(self) -> None:
        def mutate_content(resources):
            resources["actions"]["idle"]["description"] = "dependency fingerprint probe content"

        def mutate_version(resources):
            resources["actions"]["idle"]["version"] = "9.9.9"

        for label, mutate in (("content", mutate_content), ("version", mutate_version)):
            with self.subTest(kind=label):
                result = self._retry_with_resources(resource_mutator=mutate)
                self.assertEqual(result["old_fp"].get("rig"), result["new_fp"].get("rig"))
                self.assertEqual(result["old_fp"].get("equip"), result["new_fp"].get("equip"))
                self.assertNotEqual(result["old_fp"].get("action"), result["new_fp"].get("action"))
                old_dependency = result["old_dependencies"]["actions"]["idle"]
                new_dependency = result["new_dependencies"]["actions"]["idle"]
                self.assertNotEqual(old_dependency.get("content_sha256"), new_dependency.get("content_sha256"))
                if label == "content":
                    self.assertEqual(old_dependency.get("version"), new_dependency.get("version"))
                else:
                    self.assertNotEqual(old_dependency.get("version"), new_dependency.get("version"))
                self.assertIn("rig:bind", result["completed"])
                self.assertIn("equip:apply", result["completed"])
                self.assertNotIn("action:apply", result["completed"])
                self.assertEqual(result["data"].get("rig:keep"), "r")
                self.assertEqual(result["data"].get("equip:keep"), "e")
                self.assertNotIn("action:keep", result["data"])
                self.assertNotEqual(result["old_hash"], result["new_hash"])

    def test_stage_fingerprint_equipment_socket_grip_change_invalidates_downstream(self) -> None:
        def mutate_definition(resources):
            resources["equipment"]["equipment.bronze_sword"]["description"] = "dependency fingerprint probe content"

        def mutate_socket(resources):
            resources["sockets"]["hand.R"]["local_transform"]["offset"][1] += 0.02

        def mutate_grip(resources):
            resources["equipment"]["equipment.bronze_sword"]["grip_transform"]["offset"][0] += 0.01

        cases = (
            ("definition", mutate_definition, "equipment_definition_sha256"),
            ("socket", mutate_socket, "socket_sha256"),
            ("grip", mutate_grip, "grip_transform_sha256"),
        )
        for label, mutate, changed_field in cases:
            with self.subTest(kind=label):
                result = self._retry_with_resources(resource_mutator=mutate)
                self.assertEqual(result["old_fp"].get("rig"), result["new_fp"].get("rig"))
                self.assertNotEqual(result["old_fp"].get("equip"), result["new_fp"].get("equip"))
                self.assertNotEqual(result["old_fp"].get("action"), result["new_fp"].get("action"))
                self.assertIn("rig:bind", result["completed"])
                self.assertNotIn("equip:apply", result["completed"])
                self.assertNotIn("action:apply", result["completed"])
                self.assertNotEqual(result["old_hash"], result["new_hash"])
                old_equipment = result["old_dependencies"].get("equipment", {}).get("hand.R", {})
                new_equipment = result["new_dependencies"].get("equipment", {}).get("hand.R", {})
                self.assertNotEqual(
                    old_equipment.get(changed_field),
                    new_equipment.get(changed_field),
                )
                self.assertNotEqual(
                    old_equipment.get("dependency_fingerprint"),
                    new_equipment.get("dependency_fingerprint"),
                )

    def test_stage_fingerprint_external_dependency_change_invalidates_downstream(self) -> None:
        external = self.root / "dependency_external.glb"
        shutil.copy2(BASELINE / "static.glb", external)

        def mutate_file(path: Path):
            path.write_bytes(path.read_bytes() + b"\x00")

        result = self._retry_with_resources(external_glb=external, external_mutator=mutate_file)
        self.assertEqual(result["old_fp"].get("rig"), result["new_fp"].get("rig"))
        self.assertNotEqual(result["old_fp"].get("equip"), result["new_fp"].get("equip"))
        self.assertNotEqual(result["old_fp"].get("action"), result["new_fp"].get("action"))
        self.assertIn("rig:bind", result["completed"])
        self.assertNotIn("equip:apply", result["completed"])
        self.assertNotIn("action:apply", result["completed"])
        old_ext = result["old_dependencies"]["equipment"]["hand.R"]["external_dependency"]
        new_ext = result["new_dependencies"]["equipment"]["hand.R"]["external_dependency"]
        self.assertNotEqual(old_ext, new_ext)
        self.assertNotEqual(result["old_hash"], result["new_hash"])

    def test_stage_fingerprint_unchanged_keeps_checkpoint_and_config_delta_fails_safe(self) -> None:
        unchanged = self._retry_with_resources()
        self.assertEqual(unchanged["old_fp"], unchanged["new_fp"])
        self.assertEqual(unchanged["old_hash"], unchanged["new_hash"])
        self.assertEqual(unchanged["completed"], unchanged["original_checkpoint"]["completed"])
        self.assertEqual(unchanged["data"], unchanged["original_checkpoint"]["data"])

        asset_id, snapshot, job, _checkpoint = self._stage_retry_fixture()
        params = copy.deepcopy(job.get("params") or {})
        params["config_hash"] = "0" * 64
        params["effective"]["config_hash"] = "0" * 64
        params["precheck"]["effective"]["config_hash"] = "0" * 64
        params["precheck"]["config_hash"] = "0" * 64
        db.update_job(
            self.settings,
            job["id"],
            params_json=json.dumps(params, ensure_ascii=False, separators=(",", ":")),
        )
        resources = copy.deepcopy(batch._resources(self.settings))
        with patch.object(batch, "_resources", return_value=resources):
            retried, _ = batch.retry_row(self.settings, snapshot["id"], asset_id)
        self.assertEqual((retried.get("checkpoint") or {}).get("completed"), {})
        self.assertEqual((retried.get("checkpoint") or {}).get("data"), {})
        self.assertIn("config_hash", str(db.job_events(self.settings, retried["id"])[-1].get("message") or ""))
        db.cancel_job_transaction(self.settings, retried["id"])

    def test_retry_busy_gate_queued_running_api_and_different_version(self) -> None:
        auth = {"Authorization": "Bearer was-p2-token"}
        asset_id = self.clone_asset("busy 门禁", FIXTURES / "mannequin_rig.glb", confirmed=True)
        active = db.create_job(
            self.settings,
            asset_id=asset_id,
            type="equip",
            params={
                "asset_version": "v0001", "source_version": "v0001",
                "items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}],
            },
        )
        failed = db.create_job(
            self.settings,
            asset_id=asset_id,
            type="actions",
            params={"asset_version": "v0001", "source_version": "v0001", "actions": ["idle"]},
        )
        db.update_job(self.settings, failed["id"], state="failed", error_code="probe_failure", error_message="busy fixture failed")
        render_failed = db.create_job(
            self.settings,
            asset_id=asset_id,
            type="render",
            params={"asset_version": "v0001", "source_version": "v0001", "action": "idle", "static": False},
        )
        db.update_job(self.settings, render_failed["id"], state="failed", error_code="probe_failure", error_message="render busy fixture failed")
        render_record = db.create_render_export(
            self.settings,
            asset_id=asset_id,
            source_version="v0001",
            action="idle",
            job_id=render_failed["id"],
            fps=12,
            frame_size=128,
            frame_count=4,
            direction_count=1,
            loop=False,
        )
        db.update_render_export(self.settings, render_record["id"], state="failed", error_message="render busy fixture failed")
        render_before = db.get_render_export(self.settings, render_record["id"])
        failed_before = db.get_job(self.settings, failed["id"])
        active_before = db.get_job(self.settings, active["id"])

        gate = batch.retry_precondition(self.settings, failed_before)
        self.assertFalse(gate["ok"], gate)
        self.assertEqual(gate["code"], "asset_version_busy")
        self.assertEqual(gate["recovery"]["route"], "/tasks")
        self.assertEqual(gate["recovery"]["action"], "wait_refresh")
        self.assertEqual(gate["details"]["busy_job_id"], active["id"])
        render_gate = batch.retry_precondition(self.settings, db.get_job(self.settings, render_failed["id"]))
        self.assertFalse(render_gate["ok"], render_gate)
        self.assertEqual(render_gate["code"], "asset_version_busy")
        self.assertIsNone(batch.active_asset_version_job(
            self.settings, asset_id, "v0001", exclude_job_id=active["id"]
        ))

        # Running tasks also block; the current job itself is excluded from the
        # shared helper and is reported as a different retry error if active.
        db.update_job(self.settings, active["id"], state="running")
        running_gate = batch.retry_precondition(self.settings, failed_before)
        self.assertEqual(running_gate["code"], "asset_version_busy")
        self.assertEqual(running_gate["details"]["busy_state"], "running")
        db.update_job(self.settings, active["id"], state="queued")

        # plan_jobs and retry_row use the same shared helper.
        options = {
            "steps": {"rig": False, "equip": True, "action": False},
            "required_equipment_slots": ["hand.R"],
            "equipment_defaults": {"hand.R": "equipment.bronze_sword"},
            "skip_blocked": True,
        }
        plan_snapshot = batch.create_snapshot(
            self.settings, name="plan busy", asset_ids=[asset_id], selected_asset_ids=[asset_id], options=options,
        )
        jobs_before = len(db.list_jobs(self.settings))
        with self.assertRaises(batch.BatchError) as ctx:
            batch.plan_jobs(self.settings, plan_snapshot["id"], expected_revision=plan_snapshot["revision"])
        self.assertEqual(ctx.exception.code, "asset_version_busy")
        self.assertEqual(len(db.list_jobs(self.settings)), jobs_before)

        row_snapshot = batch.create_snapshot(
            self.settings, name="row busy", asset_ids=[asset_id], selected_asset_ids=[asset_id], options=options,
        )
        row = row_snapshot["rows"][0]
        batch_job = db.create_job(
            self.settings, asset_id=asset_id, type="batch_item",
            params=batch._batch_job_params(row_snapshot, row, row["precheck"]),
        )
        db.update_job(self.settings, batch_job["id"], state="failed", error_code="probe_failure", error_message="row busy fixture failed")
        db.finish_batch_row(self.settings, job_id=batch_job["id"], state="failed", error="row busy fixture failed")
        row_before = db.get_batch_row(self.settings, row_snapshot["id"], asset_id)
        with self.assertRaises(batch.BatchError) as ctx:
            batch.retry_row(self.settings, row_snapshot["id"], asset_id)
        self.assertEqual(ctx.exception.code, "asset_version_busy")
        self.assertEqual(db.get_job(self.settings, batch_job["id"])["state"], "failed")
        row_after = db.get_batch_row(self.settings, row_snapshot["id"], asset_id)
        self.assertEqual(row_after["state"], row_before["state"])
        self.assertEqual(row_after["job_id"], row_before["job_id"])
        self.assertEqual(row_after["precheck"], row_before["precheck"])

        # API surfaces the same 409 code, recovery headers and no mutation.
        db.set_setting(self.settings, "queue_paused", True)
        try:
            with self.client() as client:
                api_jobs_before = len(client.get("/api/jobs", headers=auth).json())
                response = client.post(f"/api/jobs/{failed['id']}/retry", headers=auth)
                self.assertEqual(response.status_code, 409, response.text)
                self.assertEqual(response.headers.get("X-WAS-Precondition-Code"), "asset_version_busy")
                self.assertEqual(response.headers.get("X-WAS-Recovery-Route"), "/tasks")
                self.assertEqual(response.headers.get("X-WAS-Recovery-Action"), "wait_refresh")
                self.assertIn("等待当前任务完成或刷新后重试", response.json()["detail"])
                render_response = client.post(f"/api/jobs/{render_failed['id']}/retry", headers=auth)
                self.assertEqual(render_response.status_code, 409, render_response.text)
                self.assertEqual(render_response.headers.get("X-WAS-Precondition-Code"), "asset_version_busy")
                self.assertEqual(render_response.headers.get("X-WAS-Recovery-Route"), "/tasks")
                render_api = client.post(f"/api/renders/{render_record['id']}/retry", headers=auth)
                self.assertEqual(render_api.status_code, 409, render_api.text)
                self.assertEqual(render_api.headers.get("X-WAS-Precondition-Code"), "asset_version_busy")
                self.assertEqual(render_api.headers.get("X-WAS-Recovery-Route"), "/tasks")
                batch_response = client.post(
                    f"/api/batches/{row_snapshot['id']}/rows/{asset_id}/retry", headers=auth
                )
                self.assertEqual(batch_response.status_code, 409, batch_response.text)
                self.assertEqual(batch_response.headers.get("X-WAS-Precondition-Code"), "asset_version_busy")
                self.assertEqual(batch_response.headers.get("X-WAS-Recovery-Route"), "/tasks")
                body = batch_response.json()["detail"]
                self.assertEqual(body["code"], "asset_version_busy")
                self.assertEqual(body["details"]["recovery"]["action"], "wait_refresh")
                self.assertEqual(len(client.get("/api/jobs", headers=auth).json()), api_jobs_before)
                detail = client.get(f"/api/jobs/{failed['id']}", headers=auth).json()
                self.assertEqual(detail["retry_precondition"]["code"], "asset_version_busy")
                self.assertEqual(detail["retry_precondition"]["recovery"]["route"], "/tasks")
            self.assertEqual(db.get_job(self.settings, failed["id"])["state"], "failed")
            self.assertEqual(db.get_job(self.settings, render_failed["id"])["state"], "failed")
            self.assertEqual(db.get_job(self.settings, batch_job["id"])["state"], "failed")
            render_after = db.get_render_export(self.settings, render_record["id"])
            self.assertEqual(render_after["state"], render_before["state"])
            self.assertEqual(render_after["error_message"], render_before["error_message"])

            # Completed writer no longer blocks; a different asset version
            # remains allowed to run in parallel.
            db.update_job(self.settings, active["id"], state="passed")
            self.assertTrue(batch.retry_precondition(self.settings, db.get_job(self.settings, failed["id"]))["ok"])
            self.assertTrue(batch.retry_precondition(self.settings, db.get_job(self.settings, render_failed["id"]))["ok"])
            retried_same, _ = batch.retry_row(self.settings, row_snapshot["id"], asset_id)
            self.assertEqual(retried_same["state"], "queued")
            db.cancel_job_transaction(self.settings, retried_same["id"])
            other_version = db.create_job(
                self.settings, asset_id=asset_id, type="equip",
                params={
                    "asset_version": "v0002", "source_version": "v0002",
                    "items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword"}],
                },
            )
            self.assertTrue(batch.retry_precondition(self.settings, db.get_job(self.settings, failed["id"]))["ok"])
            retried_different, _ = batch.retry_row(self.settings, row_snapshot["id"], asset_id)
            self.assertEqual(retried_different["state"], "queued")
            db.cancel_job_transaction(self.settings, retried_different["id"])
            db.cancel_job_transaction(self.settings, other_version["id"])
        finally:
            db.set_setting(self.settings, "queue_paused", False)
