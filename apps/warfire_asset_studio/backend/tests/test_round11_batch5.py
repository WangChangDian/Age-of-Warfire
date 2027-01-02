"""Round 11 batch 5: action library loop, grip/socket switch and preview boundaries."""
from __future__ import annotations

import copy
import hashlib
import json
import struct
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from warfire_asset_studio import batch, db, pipeline
from warfire_asset_studio.glb_inspect import inspect_glb, sha256_file
from warfire_asset_studio.templates import load_templates

try:  # unittest discover -s backend/tests
    from test_p2_batch import AUTH, FIXTURES, P2BatchBase, REPO
except ImportError:  # package-style execution
    from .test_p2_batch import AUTH, FIXTURES, P2BatchBase, REPO


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _append_manual_clip(raw: bytes, name: str = "manual_wave") -> bytes:
    """Duplicate the first animation clip under a new name without touching geometry/rest."""
    magic, version, _total, json_len, json_type = struct.unpack_from("<4sIII4s", raw, 0)
    if magic != b"glTF" or version != 2 or json_type != b"JSON":
        raise AssertionError("fixture is not a GLB")
    doc = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    binary = raw[20 + json_len :]
    animations = doc.get("animations") or []
    if not animations:
        raise AssertionError("fixture has no animation to duplicate")
    manual = copy.deepcopy(animations[0])
    manual["name"] = name
    doc["animations"].append(manual)
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    total = 12 + 8 + len(encoded) + len(binary)
    return struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(encoded), b"JSON") + encoded + binary


class Round11Batch5ActionLibraryTests(P2BatchBase):
    def _published_files(self, asset_id: str) -> tuple:
        root = self.workspace / "published" / asset_id
        if not root.is_dir():
            return ()
        return tuple(
            (str(path.relative_to(self.workspace)), _sha256(path))
            for path in sorted(root.rglob("*")) if path.is_file()
        )

    @staticmethod
    def _handwritten_event(label: str, marker: int, time_seconds: float = 0.5) -> dict:
        return {
            "time_seconds": time_seconds,
            "event_type": "handwritten_peak",
            "label": label,
            "sound_id": None,
            "target": {"marker": marker},
        }

    def _put_timeline(
        self, client: TestClient, asset_id: str, version: str, events: list[dict], action: str = "elbow_test",
    ) -> dict:
        saved = client.put(
            f"/api/assets/{asset_id}/versions/{version}/timeline", headers=AUTH,
            json={"action": action, "events": events},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        return saved.json()

    def _timeline(
        self, client: TestClient, asset_id: str, version: str, action: str = "elbow_test",
    ) -> dict:
        response = client.get(
            f"/api/assets/{asset_id}/versions/{version}/timeline?action={action}", headers=AUTH,
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def _run_b5_job(self, client: TestClient, payload: dict, timeout: float = 240.0) -> dict:
        created = client.post("/api/jobs", headers=AUTH, json=payload)
        self.assertEqual(created.status_code, 200, created.text)
        done = self.wait_job(client, created.json()["id"], timeout=timeout)
        self.assertEqual(done["state"], "passed", done.get("error_message"))
        return done

    def _seed_stored_timeline_event(self, asset_id: str, version: str, action: str, label: str, marker: int) -> None:
        """Seed a legacy stored event for an action the version does not own.

        The public timeline API now rejects clips that are not part of the version
        (candidate/retarget clips must never land on the original version), so the
        stale-event cache isolation scenario is seeded directly into storage to
        emulate pre-existing legacy rows.
        """
        db.replace_timeline_events(
            self.settings, asset_id=asset_id, version=version, action=action,
            events=[{
                "time_seconds": 0.5, "event_type": "handwritten_peak", "label": label,
                "sound_id": None, "target": {"marker": marker},
            }],
            expected_revision=db.get_timeline_revision(self.settings, asset_id, version, action),
        )

    def _wipe_version_timeline(self, asset_id: str, version: str) -> None:
        """Emulate a crash between publish and the timeline copy side effect."""
        with db.get_conn(self.settings) as conn:
            conn.execute("DELETE FROM timeline_events WHERE asset_id=? AND version=?", (asset_id, version))
            conn.execute("DELETE FROM timeline_revisions WHERE asset_id=? AND version=?", (asset_id, version))
            conn.commit()

    def test_action_library_quality_metadata_and_two_handed_boundary(self) -> None:
        templates = load_templates(REPO / "apps/warfire_asset_studio/resources/templates.json")
        humanoid = [item for item in templates["actions"] if "standard_humanoid_18" in (item.get("rig_templates") or [])]
        self.assertEqual(len(humanoid), 12)
        names = {str(item["id"]) for item in humanoid}
        self.assertEqual(names, {
            "elbow_test", "idle", "walk", "attack", "block", "draw_weapon", "run",
            "ranged_attack", "hit", "death", "gather", "build",
        })
        for item in humanoid:
            self.assertEqual(item.get("data_grade"), "basic_placeholder", item["id"])
            quality = item.get("quality") or {}
            for key in ("grip", "foot_slide", "loop", "events", "limitations"):
                self.assertTrue(quality.get(key), (item["id"], key))
            self.assertIsInstance(quality.get("limitations"), list, item["id"])
        attack = next(item for item in humanoid if item["id"] == "attack")
        block = next(item for item in humanoid if item["id"] == "block")
        draw = next(item for item in humanoid if item["id"] == "draw_weapon")
        self.assertEqual(attack.get("requires_equipment_slots"), ["hand.R"])
        self.assertEqual(block.get("requires_equipment_slots"), ["hand.L"])
        self.assertEqual(draw.get("requires_equipment_slots"), ["hand.R"])
        self.assertEqual([(e["type"], e["time"]) for e in attack.get("events")], [("attack_peak", 0.42)])
        self.assertEqual(
            [(e["type"], e["time"], e["from"], e["to"]) for e in draw.get("events")],
            [("socket_switch", 0.5, "hand.R", "sheath.R")],
        )
        capability = templates["action_capabilities"]["two_handed_constraint"]
        self.assertIs(capability["supported"], False)
        self.assertIn("双手约束请求会被明确拒绝", capability["reason"])
        self.assertIsNone(templates["action_quality_policy"].get("hard_foot_slide_threshold"))

        with self.client() as client:
            asset_id = self.clone_asset("B5 动作入口边界", FIXTURES / "mannequin_rig.glb", confirmed=True)
            jobs_before = len(db.list_jobs(self.settings))
            versions_before = len(client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["versions"])
            pointers_before = self._published_files(asset_id)
            rejected = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "actions", "asset_id": asset_id, "params": {
                    "source_version": "v0001", "template_id": "standard_humanoid_18",
                    "actions": ["idle"], "two_handed_constraint": True,
                }},
            )
            self.assertEqual(rejected.status_code, 409, rejected.text)
            self.assertEqual(rejected.headers.get("X-WAS-Precondition-Code"), "two_handed_constraint_unsupported")
            self.assertEqual(rejected.headers.get("X-WAS-Recovery-Route"), "/model/equipment")
            self.assertEqual(rejected.headers.get("X-WAS-Recovery-Action"), "open_equipment")
            self.assertIn("不支持双手约束", rejected.text)
            self.assertEqual(len(db.list_jobs(self.settings)), jobs_before)
            self.assertEqual(len(client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["versions"]), versions_before)
            self.assertEqual(self._published_files(asset_id), pointers_before)

            direct = batch.operation_precondition(
                self.settings, asset_id, "actions",
                {"actions": ["idle"], "two_handed_constraint": True},
                version_name="v0001", check_tools=False,
            )
            self.assertFalse(direct["ok"], direct)
            self.assertEqual(direct["code"], "two_handed_constraint_unsupported")
            self.assertEqual(direct["recovery"]["route"], "/model/equipment")
            allowed = batch.operation_precondition(
                self.settings, asset_id, "actions",
                {"actions": ["idle"], "two_handed_constraint": False},
                version_name="v0001", check_tools=False,
            )
            self.assertTrue(allowed["ok"], allowed)
            self.assertEqual(batch.two_handed_constraint_requested({"two_handed_constraint": False}), False)
            self.assertEqual(batch.two_handed_constraint_requested({"two_handed_constraint": True}), True)
            precheck = batch.precheck_row(
                self.settings, db.get_asset(self.settings, asset_id), "v0001",
                {
                    "steps": {"action": True, "rig": False, "equip": False},
                    "actions": ["idle"], "two_handed_constraint": True, "skip_blocked": True,
                },
                resources=batch._resources(self.settings),
            )
            self.assertEqual(precheck["state"], "blocked", precheck)
            self.assertEqual(precheck["reason_code"], "two_handed_constraint_unsupported")

            # Direct precondition matrix for empty/unknown/equipment/template/missing-bone negatives.
            for params, expected_code in (
                ({"actions": []}, "no_actions_selected"),
                ({"actions": ["nope"]}, "unknown_action"),
                ({"actions": ["attack"]}, "action_equipment_missing"),
                ({"actions": ["idle"], "template_id": "standard_quadruped_14"}, "action_template_mismatch"),
            ):
                result = batch.operation_precondition(
                    self.settings, asset_id, "actions", params, version_name="v0001", check_tools=False,
                )
                self.assertFalse(result["ok"], (params, result))
                self.assertEqual(result["code"], expected_code, (params, result))
                self.assertTrue(result.get("recovery"), (params, result))
            idle_definition = next(item for item in humanoid if item["id"] == "idle")
            missing_bone = batch.action_precondition(
                idle_definition,
                {"has_skin": True, "joint_names": ["hips", "spine"]},
                {},
                rig_template_id="standard_humanoid_18",
            )
            self.assertFalse(missing_bone["ok"], missing_bone)
            self.assertEqual(missing_bone["code"], "missing_joint")
            self.assertTrue(missing_bone.get("recovery"))

    def test_action_multiselect_chain_preserves_manual_clip_events_grip_and_switch(self) -> None:
        original = FIXTURES / "mannequin_rig.glb"
        original_sha = sha256_file(original)
        manual_variant = self.root / "mannequin_manual_wave.glb"
        manual_variant.write_bytes(_append_manual_clip(original.read_bytes(), "manual_wave"))
        self.assertTrue(inspect_glb(manual_variant)["ok"])
        variant_sha = sha256_file(manual_variant)

        with self.client() as client:
            asset_id = self.clone_asset("B5 多选动作与手工片段", manual_variant, confirmed=True)
            # User-authored timeline events on the source version for both an existing
            # template clip and a preserved manual/imported clip.
            for action, event in (
                ("elbow_test", {
                    "time_seconds": 0.5, "event_type": "handwritten_peak", "label": "手写肘测事件",
                    "sound_id": None, "target": {"source": "handwritten", "marker": "elbow"},
                }),
                ("manual_wave", {
                    "time_seconds": 0.25, "event_type": "handwritten_wave", "label": "手工片段事件",
                    "sound_id": None, "target": {"source": "manual", "marker": "wave"},
                }),
            ):
                saved = client.put(
                    f"/api/assets/{asset_id}/versions/v0001/timeline", headers=AUTH,
                    json={"action": action, "events": [event]},
                )
                self.assertEqual(saved.status_code, 200, saved.text)

            equip_items = [
                {"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}},
                {"slot": "hand.L", "equipment_id": "equipment.bronze_shield", "correction": {}},
                {"slot": "sheath.R", "equipment_id": "equipment.roman_sword", "correction": {}},
            ]
            equip_created = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "equip", "asset_id": asset_id, "params": {"source_version": "v0001", "items": equip_items}},
            )
            self.assertEqual(equip_created.status_code, 200, equip_created.text)
            equip_done = self.wait_job(client, equip_created.json()["id"], timeout=240)
            self.assertEqual(equip_done["state"], "passed", equip_done.get("error_message"))
            equip_version = str(equip_done["result"]["version"])
            # Equip (a derived, action-preserving operation) copies handwritten events.
            for action, expected_label in (("elbow_test", "手写肘测事件"), ("manual_wave", "手工片段事件")):
                timeline = client.get(
                    f"/api/assets/{asset_id}/versions/{equip_version}/timeline?action={action}", headers=AUTH,
                ).json()
                self.assertEqual(timeline["source"], "stored", (action, timeline))
                self.assertEqual([e["label"] for e in timeline["events"]], [expected_label])

            # Candidate preview must never publish or switch latest.
            detail_before_preview = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            pointers_before_preview = self._published_files(asset_id)
            preview = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "actions", "asset_id": asset_id, "params": {
                    "source_version": equip_version, "template_id": "standard_humanoid_18",
                    "actions": ["draw_weapon"], "action_policy": "replace", "preview": True,
                }},
            )
            self.assertEqual(preview.status_code, 200, preview.text)
            preview_done = self.wait_job(client, preview.json()["id"], timeout=240)
            self.assertEqual(preview_done["state"], "passed", preview_done.get("error_message"))
            self.assertTrue(preview_done["result"]["candidate"])
            preview_version = str(preview_done["result"]["version"])
            detail_after_preview = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail_after_preview["latest_version"], equip_version)
            self.assertEqual(self._published_files(asset_id), pointers_before_preview)
            preview_row = next(v for v in detail_after_preview["versions"] if v["version"] == preview_version)
            self.assertEqual(preview_row["state"], "candidate")
            preview_manifest = preview_row["manifest"]
            preview_bakes = preview_manifest.get("socket_bake") or []
            self.assertEqual(len(preview_bakes), 1)
            self.assertEqual(preview_bakes[0]["switch_frame"], 6)
            self.assertLess(preview_bakes[0]["max_matrix_error_all_frames"], 1e-4)
            self.assertEqual(preview_bakes[0]["frames_checked"], 13)
            self.assertTrue(preview_bakes[0]["switch_continuity_ok"])

            # Formal five-action application on the equipped source.
            applied = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "actions", "asset_id": asset_id, "params": {
                    "source_version": equip_version, "template_id": "standard_humanoid_18",
                    "actions": ["idle", "walk", "attack", "block", "draw_weapon"],
                    "action_policy": "only_missing",
                }},
            )
            self.assertEqual(applied.status_code, 200, applied.text)
            applied_done = self.wait_job(client, applied.json()["id"], timeout=300)
            self.assertEqual(applied_done["state"], "passed", applied_done.get("error_message"))
            final_version = str(applied_done["result"]["version"])
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], final_version)
            manifest = next(v for v in detail["versions"] if v["version"] == final_version)["manifest"]
            expected_actions = {"elbow_test", "manual_wave", "idle", "walk", "attack", "block", "draw_weapon"}
            self.assertEqual(set(manifest["actions"]), expected_actions)
            self.assertEqual(set(manifest["godot"]["result"]["deformation_checks"]), expected_actions)
            self.assertEqual(set(manifest["godot"]["result"]["loaded_clips"]), expected_actions)

            templates = load_templates(self.settings.templates_path)
            by_id = {item["id"]: item for item in templates["actions"]}
            details = {item["id"]: item for item in manifest["action_details"]}
            self.assertEqual(set(details), expected_actions)
            for action_id in ("idle", "walk", "attack", "block", "draw_weapon"):
                detail_item = details[action_id]
                definition = by_id[action_id]
                self.assertEqual(detail_item["source"], "generated")
                self.assertEqual(detail_item["data_grade"], "basic_placeholder")
                self.assertEqual(detail_item["fps"], 12)
                self.assertEqual(detail_item["export_fps"], 12)
                self.assertEqual(detail_item["loop"], bool(definition["loop"]))
                self.assertEqual(detail_item["track_bones"], [track["bone"] for track in definition["tracks"]])
                self.assertEqual(detail_item["requires_equipment_slots"], list(definition.get("requires_equipment_slots") or []))
                self.assertTrue(detail_item["quality"]["limitations"])
            self.assertEqual(details["manual_wave"]["data_grade"], "preserved_unclassified")
            self.assertEqual(details["elbow_test"]["data_grade"], "basic_placeholder")

            events = manifest["action_events"]
            self.assertIn(
                {"action": "attack", "time": 0.42, "type": "attack_peak", "label": "挥击峰值"}, events,
            )
            self.assertIn(
                {"action": "draw_weapon", "time": 0.5, "type": "socket_switch", "label": "手部→剑鞘",
                 "from": "hand.R", "to": "sheath.R"}, events,
            )
            validation = {item["action"]: item for item in manifest["action_event_validation"]}
            self.assertTrue(validation["attack"]["ok"], validation)
            self.assertTrue(validation["draw_weapon"]["ok"], validation)
            self.assertEqual(validation["draw_weapon"]["expected_switch_frame"], 6)
            self.assertEqual(validation["draw_weapon"]["bake_switch_frame"], 6)

            bakes = manifest["socket_bake"]
            self.assertEqual(len(bakes), 1)
            bake = bakes[0]
            self.assertEqual((bake["action"], bake["from_slot"], bake["to_slot"], bake["switch_frame"]),
                             ("draw_weapon", "hand.R", "sheath.R", 6))
            self.assertLess(bake["max_matrix_error_all_frames"], 1e-4)
            self.assertEqual(bake["frames_checked"], 13)
            self.assertTrue(bake["switch_continuity_ok"])
            self.assertGreater(bake["step_into_switch"], 0.0)
            self.assertGreater(bake["step_out_of_switch"], 0.0)
            self.assertLessEqual(bake["step_into_switch"], max(0.05, 2.0 * bake["max_pre_switch_step"]))

            godot = manifest["godot"]["result"]
            self.assertEqual(godot["rule_version"], "godot-animation-coverage-v3")
            self.assertEqual(godot["import_fps"], 12)
            self.assertTrue(godot["coverage_complete"])
            clip_metadata = godot["clip_metadata"]
            for action_id in expected_actions:
                self.assertIn(action_id, clip_metadata)
                self.assertAlmostEqual(float(clip_metadata[action_id]["duration_seconds"]),
                                       float(by_id[action_id]["duration_seconds"]) if action_id in by_id else 1.0, delta=0.02)
                if action_id in by_id:
                    actual_bones = set(clip_metadata[action_id]["track_bones"])
                    for bone in [track["bone"] for track in by_id[action_id]["tracks"]]:
                        self.assertIn(bone, actual_bones, (action_id, bone, actual_bones))
                    self.assertEqual(clip_metadata[action_id]["declared_loop"], bool(by_id[action_id]["loop"]))
                    expected_mode = 1 if bool(by_id[action_id]["loop"]) else 0
                    self.assertEqual(clip_metadata[action_id]["applied_loop_mode"], expected_mode)
            grip_checks = godot["equipment_grip_checks"]
            for action_id in ("attack", "block", "idle", "walk"):
                entries = grip_checks[action_id]
                self.assertEqual(len(entries), 3, action_id)
                for entry in entries:
                    self.assertTrue(entry["mesh_found"], (action_id, entry))
                    self.assertLessEqual(entry["grip_drift_m"], 0.001, (action_id, entry))
                    self.assertLessEqual(entry["interpolated_60hz_drift_m"], 0.2, (action_id, entry))
            draw_entries = {entry["mesh_node"]: entry for entry in grip_checks["draw_weapon"]}
            sword = draw_entries["WAS_Equip_hand_R_bronze_sword"]
            self.assertTrue(sword["mesh_found"])
            self.assertEqual(sword["switch_action"], "draw_weapon")
            self.assertLessEqual(sword["pre_switch_grip_drift_m"], 0.001)
            self.assertGreaterEqual(sword["hand_release_m"], 0.2)
            self.assertTrue(sword["switch_continuity_ok"], sword)
            self.assertGreater(sword["interpolated_pre_switch_drift_m"], 0.0)
            for mesh_node in ("WAS_Equip_hand_L_bronze_shield", "WAS_Equip_sheath_R_roman_sword"):
                self.assertTrue(draw_entries[mesh_node]["mesh_found"])
                self.assertLessEqual(draw_entries[mesh_node]["grip_drift_m"], 0.001)

            # Handwritten events survive on the final version and template events are exposed.
            for action, expected_label in (("elbow_test", "手写肘测事件"), ("manual_wave", "手工片段事件")):
                timeline = client.get(
                    f"/api/assets/{asset_id}/versions/{final_version}/timeline?action={action}", headers=AUTH,
                ).json()
                self.assertEqual(timeline["source"], "stored", (action, timeline))
                self.assertEqual([e["label"] for e in timeline["events"]], [expected_label])
                self.assertEqual(timeline["events"][0]["target"].get("source"),
                                 "manual" if action == "manual_wave" else "handwritten")
            attack_timeline = client.get(
                f"/api/assets/{asset_id}/versions/{final_version}/timeline?action=attack", headers=AUTH,
            ).json()
            self.assertEqual(attack_timeline["source"], "manifest_default")
            self.assertIn("attack_peak", [e["event_type"] for e in attack_timeline["events"]])
            draw_timeline = client.get(
                f"/api/assets/{asset_id}/versions/{final_version}/timeline?action=draw_weapon", headers=AUTH,
            ).json()
            self.assertIn("socket_switch", [e["event_type"] for e in draw_timeline["events"]])

            # A second identical only_missing request reuses the published cache and adds nothing.
            cached = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "actions", "asset_id": asset_id, "params": {
                    "source_version": equip_version, "template_id": "standard_humanoid_18",
                    "actions": ["idle", "walk", "attack", "block", "draw_weapon"],
                    "action_policy": "only_missing",
                }},
            )
            self.assertEqual(cached.status_code, 200, cached.text)
            cached_done = self.wait_job(client, cached.json()["id"], timeout=120)
            self.assertEqual(cached_done["state"], "passed", cached_done.get("error_message"))
            self.assertTrue(cached_done["result"]["cache_hit"])
            self.assertEqual(cached_done["result"]["version"], final_version)
            final_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(final_detail["latest_version"], final_version)
            self.assertEqual({v["version"] for v in final_detail["versions"]}, {"v0001", equip_version, preview_version, final_version})

        self.assertEqual(sha256_file(original), original_sha)
        self.assertEqual(sha256_file(manual_variant), variant_sha)

    def test_equip_timeline_event_cache_invalidation_and_recovery(self) -> None:
        """R11-B5-01-R1: equip cache identity must track preserved source timeline events."""
        with self.client() as client:
            asset_id = self.clone_asset("B5 equip 时间轴缓存", FIXTURES / "mannequin_rig.glb", confirmed=True)
            self._put_timeline(client, asset_id, "v0001", [self._handwritten_event("E1-equip-source", 1)])
            payload = {
                "type": "equip", "asset_id": asset_id,
                "params": {
                    "source_version": "v0001",
                    "items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}}],
                },
            }
            first = self._run_b5_job(client, payload)
            self.assertFalse(first["result"].get("cache_hit"))
            v2 = str(first["result"]["version"])
            self.assertEqual(
                [e["label"] for e in self._timeline(client, asset_id, v2)["events"]], ["E1-equip-source"],
            )

            # Unchanged source timeline: identical request reuses the published cache.
            again = self._run_b5_job(client, payload)
            self.assertTrue(again["result"].get("cache_hit"), again)
            self.assertEqual(again["result"]["version"], v2)
            self.assertEqual(len(self._timeline(client, asset_id, v2)["events"]), 1)

            # Crash between publish and event copy: the cache-hit retry must repair it.
            self._wipe_version_timeline(asset_id, v2)
            self.assertEqual(self._timeline(client, asset_id, v2)["source"], "manifest_default")
            recovered = self._run_b5_job(client, payload)
            self.assertTrue(recovered["result"].get("cache_hit"), recovered)
            self.assertEqual(recovered["result"]["version"], v2)
            repaired = self._timeline(client, asset_id, v2)
            self.assertEqual(repaired["source"], "stored", repaired)
            self.assertEqual([e["label"] for e in repaired["events"]], ["E1-equip-source"])
            repeat = self._run_b5_job(client, payload)
            self.assertTrue(repeat["result"].get("cache_hit"), repeat)
            self.assertEqual(len(self._timeline(client, asset_id, v2)["events"]), 1)

            # An independent edit on the derived version is never overwritten by a cache hit.
            self._put_timeline(client, asset_id, v2, [self._handwritten_event("user-equip-target-edit", 9)])
            protected = self._run_b5_job(client, payload)
            self.assertTrue(protected["result"].get("cache_hit"), protected)
            self.assertEqual(protected["result"]["version"], v2)
            self.assertEqual(
                [e["label"] for e in self._timeline(client, asset_id, v2)["events"]],
                ["user-equip-target-edit"],
            )

            # E1 -> E2 on the source invalidates the cache and publishes a new version.
            self._put_timeline(client, asset_id, "v0001", [self._handwritten_event("E2-equip-source-edited", 2)])
            second = self._run_b5_job(client, payload)
            self.assertFalse(second["result"].get("cache_hit"), second)
            v3 = str(second["result"]["version"])
            self.assertNotEqual(v3, v2)
            self.assertEqual([e["label"] for e in self._timeline(client, asset_id, v3)["events"]], ["E2-equip-source-edited"])
            self.assertEqual([e["target"] for e in self._timeline(client, asset_id, v3)["events"]], [{"marker": 2}])
            # The older derived version keeps its own timeline untouched.
            self.assertEqual(
                [e["label"] for e in self._timeline(client, asset_id, v2)["events"]],
                ["user-equip-target-edit"],
            )

            # Deleting the source event invalidates the cache and carries no stored events.
            self._put_timeline(client, asset_id, "v0001", [])
            third = self._run_b5_job(client, payload)
            self.assertFalse(third["result"].get("cache_hit"), third)
            v4 = str(third["result"]["version"])
            cleared = self._timeline(client, asset_id, v4)
            self.assertEqual(cleared["source"], "manifest_default", cleared)
            self.assertEqual(cleared["events"], [])
            self.assertEqual(cleared["revision"], 0)

            # Re-adding an event after deletion is another fresh invalidation.
            self._put_timeline(client, asset_id, "v0001", [self._handwritten_event("E3-equip-reborn", 3)])
            fourth = self._run_b5_job(client, payload)
            self.assertFalse(fourth["result"].get("cache_hit"), fourth)
            v5 = str(fourth["result"]["version"])
            self.assertEqual([e["label"] for e in self._timeline(client, asset_id, v5)["events"]], ["E3-equip-reborn"])
            stable = self._run_b5_job(client, payload)
            self.assertTrue(stable["result"].get("cache_hit"), stable)
            self.assertEqual(stable["result"]["version"], v5)
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(detail["latest_version"], v5)
            self.assertEqual(sorted(v["version"] for v in detail["versions"]), ["v0001", v2, v3, v4, v5])

    def test_actions_timeline_event_cache_invalidation_and_recovery(self) -> None:
        """R11-B5-01-R1: actions cache identity tracks only preserved source timeline events."""
        with self.client() as client:
            asset_id = self.clone_asset("B5 actions 时间轴缓存", FIXTURES / "mannequin_rig.glb", confirmed=True)
            self._put_timeline(client, asset_id, "v0001", [self._handwritten_event("E1-source", 1)])
            equip = self._run_b5_job(client, {
                "type": "equip", "asset_id": asset_id,
                "params": {
                    "source_version": "v0001",
                    "items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}}],
                },
            })
            equip_version = str(equip["result"]["version"])
            self.assertEqual([e["label"] for e in self._timeline(client, asset_id, equip_version)["events"]], ["E1-source"])
            # A stored event for an action this request will *generate* must not be
            # copied into the derived version nor become part of its cache identity.
            self._seed_stored_timeline_event(asset_id, equip_version, "idle", "stale-idle-source-event", 91)
            payload = {
                "type": "actions", "asset_id": asset_id,
                "params": {
                    "source_version": equip_version, "template_id": "standard_humanoid_18",
                    "actions": ["idle"], "action_policy": "only_missing",
                },
            }
            first = self._run_b5_job(client, payload)
            self.assertFalse(first["result"].get("cache_hit"), first)
            v3 = str(first["result"]["version"])
            copied = self._timeline(client, asset_id, v3)
            self.assertEqual(copied["source"], "stored", copied)
            self.assertEqual([e["label"] for e in copied["events"]], ["E1-source"])
            generated = self._timeline(client, asset_id, v3, "idle")
            self.assertEqual(generated["source"], "manifest_default", generated)
            self.assertEqual(generated["events"], [])

            # Crash between publish and event copy: the cache-hit retry must repair it.
            self._wipe_version_timeline(asset_id, v3)
            self.assertEqual(self._timeline(client, asset_id, v3)["source"], "manifest_default")
            recovered = self._run_b5_job(client, payload)
            self.assertTrue(recovered["result"].get("cache_hit"), recovered)
            self.assertEqual(recovered["result"]["version"], v3)
            repaired = self._timeline(client, asset_id, v3)
            self.assertEqual(repaired["source"], "stored", repaired)
            self.assertEqual([e["label"] for e in repaired["events"]], ["E1-source"])
            repeat = self._run_b5_job(client, payload)
            self.assertTrue(repeat["result"].get("cache_hit"), repeat)
            self.assertEqual(repeat["result"]["version"], v3)
            self.assertEqual(len(self._timeline(client, asset_id, v3)["events"]), 1)

            # Editing the source event of a *generated* action must not invalidate this cache.
            self._seed_stored_timeline_event(asset_id, equip_version, "idle", "stale-idle-source-edit", 92)
            unaffected = self._run_b5_job(client, payload)
            self.assertTrue(unaffected["result"].get("cache_hit"), unaffected)
            self.assertEqual(unaffected["result"]["version"], v3)

            # E1 -> E2 on the preserved source action invalidates and republishes.
            self._put_timeline(client, asset_id, equip_version, [self._handwritten_event("E2-source-edited", 2)])
            second = self._run_b5_job(client, payload)
            self.assertFalse(second["result"].get("cache_hit"), second)
            v4 = str(second["result"]["version"])
            self.assertNotEqual(v4, v3)
            self.assertEqual([e["label"] for e in self._timeline(client, asset_id, v4)["events"]], ["E2-source-edited"])
            self.assertEqual([e["label"] for e in self._timeline(client, asset_id, v3)["events"]], ["E1-source"])
            stable = self._run_b5_job(client, payload)
            self.assertTrue(stable["result"].get("cache_hit"), stable)
            self.assertEqual(stable["result"]["version"], v4)

            # Deleting the source event invalidates the cache and carries no stored events.
            self._put_timeline(client, asset_id, equip_version, [])
            third = self._run_b5_job(client, payload)
            self.assertFalse(third["result"].get("cache_hit"), third)
            v5 = str(third["result"]["version"])
            cleared = self._timeline(client, asset_id, v5)
            self.assertEqual(cleared["source"], "manifest_default", cleared)
            self.assertEqual(cleared["events"], [])
            self.assertEqual(cleared["revision"], 0)

            # Re-adding an event after deletion is another fresh invalidation.
            self._put_timeline(client, asset_id, equip_version, [self._handwritten_event("E3-source-reborn", 3)])
            fourth = self._run_b5_job(client, payload)
            self.assertFalse(fourth["result"].get("cache_hit"), fourth)
            v6 = str(fourth["result"]["version"])
            self.assertEqual([e["label"] for e in self._timeline(client, asset_id, v6)["events"]], ["E3-source-reborn"])
            final_cached = self._run_b5_job(client, payload)
            self.assertTrue(final_cached["result"].get("cache_hit"), final_cached)
            self.assertEqual(final_cached["result"]["version"], v6)

            # Fixed preview boundary: a candidate never copies handwritten events and
            # cannot be confirmed in place; only a formal (non-preview) rerun publishes
            # it, and that path must then carry the preserved source events.
            preview = self._run_b5_job(client, {
                "type": "actions", "asset_id": asset_id,
                "params": {
                    "source_version": equip_version, "template_id": "standard_humanoid_18",
                    "actions": ["walk"], "action_policy": "only_missing", "preview": True,
                },
            })
            self.assertTrue(preview["result"].get("candidate"), preview)
            candidate_version = str(preview["result"]["version"])
            candidate_timeline = self._timeline(client, asset_id, candidate_version)
            self.assertEqual(candidate_timeline["source"], "manifest_default", candidate_timeline)
            self.assertEqual(candidate_timeline["events"], [])
            confirm = client.post(
                f"/api/assets/{asset_id}/versions/{candidate_version}/confirm", headers=AUTH,
                json={"actor": "b5-test", "reason": "preview candidate must not be silently published"},
            )
            self.assertEqual(confirm.status_code, 409, confirm.text)
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            candidate_row = next(v for v in detail["versions"] if v["version"] == candidate_version)
            self.assertEqual(candidate_row["state"], "candidate")
            self.assertEqual(detail["latest_version"], v6)
            formal = self._run_b5_job(client, {
                "type": "actions", "asset_id": asset_id,
                "params": {
                    "source_version": equip_version, "template_id": "standard_humanoid_18",
                    "actions": ["walk"], "action_policy": "only_missing",
                },
            })
            self.assertEqual(formal["result"]["version"], candidate_version)
            self.assertFalse(formal["result"].get("candidate"))
            formal_timeline = self._timeline(client, asset_id, candidate_version)
            self.assertEqual(formal_timeline["source"], "stored", formal_timeline)
            self.assertEqual([e["label"] for e in formal_timeline["events"]], ["E3-source-reborn"])
            final_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(final_detail["latest_version"], candidate_version)
            published_row = next(v for v in final_detail["versions"] if v["version"] == candidate_version)
            self.assertEqual(published_row["state"], "published")


if __name__ == "__main__":
    unittest.main()
