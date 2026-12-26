from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import struct
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from warfire_asset_studio import batch, db, pipeline, render_events
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb, sha256_file
from warfire_asset_studio.templates import load_templates

REPO = Path(__file__).resolve().parents[4]
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
TOKEN = "round3-core-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
STATIC_EXPORT_PAYLOAD = {
    "inspection": {"ok": True, "checks": [], "summary": {}, "rig": {}},
    "rig_skipped": True,
}


def _glb_bytes(document: dict, blob: bytes = b"") -> bytes:
    encoded = json.dumps(document, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    chunks = struct.pack("<I4s", len(encoded), b"JSON") + encoded
    if blob:
        binary = blob + b"\x00" * ((4 - len(blob) % 4) % 4)
        chunks += struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def _triangle_doc() -> tuple[dict, bytes]:
    positions = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 2, 0)
    normals = struct.pack("<9f", 0, 0, 1, 0, 0, 1, 0, 0, 1)
    indices = struct.pack("<3H", 0, 1, 2)
    blob = positions + normals + indices
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2, "material": 0}]}],
        "materials": [{"name": "M"}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [1, 2, 0]},
            {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5123, "count": 3, "type": "SCALAR"},
        ],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(positions)},
            {"buffer": 0, "byteOffset": len(positions), "byteLength": len(normals)},
            {"buffer": 0, "byteOffset": len(positions) + len(normals), "byteLength": len(indices)},
        ],
        "buffers": [{"byteLength": len(blob)}],
    }
    return doc, blob


class Round3CoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_round3_core_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            api_token=TOKEN,
            blender_path="/Applications/Blender.app/Contents/MacOS/Blender",
            godot_path="/Applications/Godot.app/Contents/MacOS/Godot",
        )
        db.init_db(self.settings)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _seed_asset(self, *, name: str = "Round3 Asset", kind: str = "static") -> tuple[dict, dict, Path]:
        asset = db.create_asset(self.settings, name=name, kind=kind)
        staged = self.root / f"{asset['id']}-source.glb"
        shutil.copy2(BASELINE / "static.glb", staged)
        db.add_version(
            self.settings,
            asset_id=asset["id"],
            version="v0001",
            operation="import",
            state="imported",
            source_sha256=sha256_file(staged),
            artifact_sha256=sha256_file(staged),
            glb_path=str(staged),
        )
        return asset, db.get_version(self.settings, asset["id"], "v0001") or {}, staged

    def _publish_static(self, asset: dict, source: dict, staged: Path, cache_key: str, job_id: str, *, preview: bool = False) -> dict:
        return pipeline._publish_version(
            self.settings,
            asset=asset,
            source_version=source,
            operation="static_export",
            cache_key=cache_key,
            job_id=job_id,
            staged_glb=staged,
            manifest_payload=copy.deepcopy(STATIC_EXPORT_PAYLOAD),
            artifacts={},
            preview=preview,
        )

    # ------------------------------------------------------------------
    # R3-03 render cache validation
    # ------------------------------------------------------------------
    def _render_cache_fixture(self) -> tuple[Path, dict, dict]:
        out = self.workspace / "render_cache_case"
        (out / "atlases").mkdir(parents=True)
        (out / "frames" / "static" / "S").mkdir(parents=True)
        (out / "sounds").mkdir(parents=True)
        atlas = out / "atlases" / "static_atlas.png"
        mask_atlas = out / "atlases" / "static_mask_atlas.png"
        beauty = out / "frames" / "static" / "S" / "frame_000.png"
        mask = out / "frames" / "static" / "S" / "frame_000_mask.png"
        sound = out / "sounds" / "sound_step.wav"
        atlas.write_bytes(b"atlas-bytes")
        mask_atlas.write_bytes(b"mask-atlas-bytes")
        beauty.write_bytes(b"beauty-frame")
        mask.write_bytes(b"mask-frame")
        sound.write_bytes(b"RIFFsound")
        events_path = out / "events.json"
        events_path.write_text(json.dumps({"schema_version": 1, "action": "static", "events": []}) + "\n", encoding="utf-8")
        manifest_path = out / "manifest.json"
        report_path = out / "godot_sprite_report.json"
        report_payload = {
            "ok": True,
            "errors": [],
            "source_manifest": str(manifest_path.resolve()),
            "render_id": "render_cached",
            "godot_result": {"ok": True, "cells_checked": 1},
        }
        report_path.write_text(json.dumps(report_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        dependency_sha256 = "b" * 64
        manifest = {
            "schema_version": 1,
            "render_id": "render_cached",
            "asset_id": "asset_cache_case",
            "source_version": "v0001",
            "operation": "sprite_render",
            "action": "static",
            "static": True,
            "profile": {
                "fps": 1, "frame_size": 32, "frame_count": 1, "direction_count": 1,
                "directions": ["S"], "loop": False, "supersample": 1.0,
            },
            "atlas": {
                "path": "atlases/static_atlas.png", "sha256": sha256_file(atlas), "bytes": atlas.stat().st_size,
                "width": 32, "height": 32, "cell": 32, "columns": 1, "rows": 1,
            },
            "mask_atlas": {
                "path": "atlases/static_mask_atlas.png", "sha256": sha256_file(mask_atlas), "bytes": mask_atlas.stat().st_size,
                "width": 32, "height": 32, "cell": 32, "columns": 1, "rows": 1,
            },
            "frames": {
                "S": [{
                    "frame": 0, "time_seconds": 0.0,
                    "beauty": {"path": "frames/static/S/frame_000.png", "sha256": sha256_file(beauty), "bytes": beauty.stat().st_size},
                    "mask": {"path": "frames/static/S/frame_000_mask.png", "sha256": sha256_file(mask), "bytes": mask.stat().st_size},
                }]
            },
            "events": [],
            "events_manifest": "events.json",
            "events_manifest_sha256": sha256_file(events_path),
            "render_dependencies_sha256": dependency_sha256,
            "sounds": [{"id": "sound.step", "path": "sounds/sound_step.wav", "sha256": sha256_file(sound), "bytes": sound.stat().st_size}],
            "quality": {"ok": True, "checks": [{"id": "dimensions", "status": "pass", "detail": "ok"}]},
            "godot": {
                "ok": True,
                "report": "godot_sprite_report.json",
                "report_sha256": sha256_file(report_path),
                "result": {"ok": True, "cells_checked": 1},
            },
            "files": [],
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report_payload["source_manifest"] = str(manifest_path.resolve())
        report_path.write_text(json.dumps(report_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        manifest["godot"]["report_sha256"] = sha256_file(report_path)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        cached = {
            "id": "render_cached", "state": "passed", "source_version": "v0001", "action": "static",
            "fps": 1, "frame_size": 32, "frame_count": 1, "direction_count": 1, "loop": False,
            "manifest_path": str(manifest_path), "atlas_path": str(atlas), "mask_atlas_path": str(mask_atlas),
            "report_path": str(report_path),
        }
        return manifest_path, manifest, cached

    def test_render_cache_validator_rejects_quality_godot_and_artifact_tampering(self) -> None:
        manifest_path, manifest, cached = self._render_cache_fixture()
        original_manifest = copy.deepcopy(manifest)

        def validate(record: dict | None = None) -> tuple[bool, dict | None, str]:
            return pipeline._validate_render_cache_candidate(
                self.settings,
                cached=copy.deepcopy(record or cached),
                asset_id="asset_cache_case",
                source_version={"version": "v0001"},
                action="static", static=True, fps=1, frame_size=32, loop=False,
                directions=["S"], supersample=1, dependency_sha256="b" * 64,
            )

        ok, _manifest, reason = validate()
        self.assertTrue(ok, reason)

        bad_record = copy.deepcopy(cached)
        bad_record["state"] = "failed"
        self.assertFalse(validate(bad_record)[0])
        bad_record = copy.deepcopy(cached)
        bad_record["source_version"] = "v9999"
        self.assertFalse(validate(bad_record)[0])

        mutations = [
            ("quality_ok_false", lambda m: m["quality"].update({"ok": False}), "quality_not_passed"),
            ("quality_check_fail", lambda m: m["quality"]["checks"][0].update({"status": "fail"}), "quality_checks_not_all_pass"),
            ("godot_ok_false", lambda m: m["godot"].update({"ok": False}), "godot_not_passed"),
            ("profile_fps", lambda m: m["profile"].update({"fps": 12}), "profile_fps_mismatch"),
            ("profile_directions", lambda m: m["profile"].update({"directions": ["N"]}), "profile_directions_mismatch"),
            ("manifest_action", lambda m: m.update({"action": "idle"}), "manifest_action_mismatch"),
            ("manifest_source", lambda m: m.update({"source_version": "v0002"}), "manifest_source_version_mismatch"),
            ("frames_missing", lambda m: m["frames"].update({"S": []}), "frames_count_mismatch"),
            ("atlas_traversal", lambda m: m["atlas"].update({"path": "../escape.png"}), "atlas_artifact_outside_output_dir"),
            ("events_sha", lambda m: m.update({"events_manifest_sha256": "0" * 64}), "events_manifest_sha256_mismatch"),
            ("events_sha_missing", lambda m: m.pop("events_manifest_sha256", None), "events_manifest_sha256_missing"),
            ("dependencies", lambda m: m.update({"render_dependencies_sha256": "c" * 64}), "render_dependencies_mismatch"),
            ("godot_report_sha", lambda m: m["godot"].update({"report_sha256": "d" * 64}), "godot_report_sha256_mismatch"),
            ("godot_result", lambda m: m["godot"].update({"result": {"ok": True, "cells_checked": 2}}), "godot_report_result_mismatch"),
            ("sound_bytes_type", lambda m: m["sounds"][0].update({"bytes": "not-int"}), "sound_artifact_bytes_invalid"),
        ]
        for label, mutate, expected_reason in mutations:
            with self.subTest(label=label):
                mutated = copy.deepcopy(original_manifest)
                mutate(mutated)
                manifest_path.write_text(json.dumps(mutated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                ok, _payload, reason = validate()
                self.assertFalse(ok, label)
                self.assertIn(expected_reason, reason)

        manifest_path.write_text(json.dumps(original_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # File-level tampering and missing artifacts.
        atlas = Path(cached["atlas_path"])
        atlas.write_bytes(b"ATLAS-BYTES")  # same length, different sha
        ok, _payload, reason = validate()
        self.assertFalse(ok)
        self.assertIn("atlas_artifact_sha256_mismatch", reason)
        atlas.write_bytes(b"atlas-bytes")
        out_dir = Path(cached["manifest_path"]).parent
        mask_frame = out_dir / "frames" / "static" / "S" / "frame_000_mask.png"
        mask_frame.write_bytes(b"mask-framX")
        ok, _payload, reason = validate()
        self.assertFalse(ok)
        self.assertIn("frame_mask_artifact_sha256_mismatch", reason)
        mask_frame.write_bytes(b"mask-frame")
        events_path = out_dir / "events.json"
        events_path.write_text("{broken", encoding="utf-8")
        ok, _payload, reason = validate()
        self.assertFalse(ok)
        self.assertIn("events_manifest", reason)
        events_path.write_text(json.dumps({"schema_version": 1, "action": "static", "events": []}) + "\n", encoding="utf-8")
        # A different, syntactically valid events.json must not reuse the cache.
        events_path.write_text(
            json.dumps({"schema_version": 1, "action": "static", "events": [{"event_type": "audio_step"}]}) + "\n",
            encoding="utf-8",
        )
        ok, _payload, reason = validate()
        self.assertFalse(ok)
        self.assertIn("events_manifest_sha256_mismatch", reason)
        events_path.write_text(json.dumps({"schema_version": 1, "action": "static", "events": []}) + "\n", encoding="utf-8")
        # Even a forged matching file hash must match manifest.events and action.
        tampered_manifest = copy.deepcopy(original_manifest)
        events_payload = {"schema_version": 1, "action": "static", "events": [{"event_type": "audio_step"}]}
        events_path.write_text(json.dumps(events_payload) + "\n", encoding="utf-8")
        tampered_manifest["events_manifest_sha256"] = sha256_file(events_path)
        manifest_path.write_text(json.dumps(tampered_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        ok, _payload, reason = validate()
        self.assertFalse(ok)
        self.assertIn("events_manifest_payload_mismatch", reason)
        manifest_path.write_text(json.dumps(original_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        events_path.write_text(json.dumps({"schema_version": 1, "action": "static", "events": []}) + "\n", encoding="utf-8")
        # Valid JSON report that says ok=false is rejected even if its SHA matches.
        report = Path(cached["report_path"])
        bad_report = {"ok": False, "errors": ["forged"], "source_manifest": str(manifest_path.resolve()), "godot_result": {"ok": False}}
        report.write_text(json.dumps(bad_report) + "\n", encoding="utf-8")
        forged_manifest = copy.deepcopy(original_manifest)
        forged_manifest["godot"]["report_sha256"] = sha256_file(report)
        manifest_path.write_text(json.dumps(forged_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        ok, _payload, reason = validate()
        self.assertFalse(ok)
        self.assertIn("godot_report_not_ok", reason)
        manifest_path.write_text(json.dumps(original_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report.unlink()
        ok, _payload, reason = validate()
        self.assertFalse(ok)
        self.assertEqual(reason, "godot_report_mismatch")

    def test_render_dependency_fingerprint_tracks_templates_and_sound_bytes(self) -> None:
        fake_repo = self.root / "fake_render_dependencies"
        resources = fake_repo / "apps" / "warfire_asset_studio" / "resources"
        (resources / "sounds").mkdir(parents=True)
        shutil.copy2(REPO / "apps" / "warfire_asset_studio" / "resources" / "templates.json", resources / "templates.json")
        for source in (REPO / "apps" / "warfire_asset_studio" / "resources" / "sounds").glob("*.wav"):
            shutil.copy2(source, resources / "sounds" / source.name)
        settings = load_settings(
            repo_root=fake_repo,
            workspace_root=self.root / "dependency_ws",
            api_token=TOKEN,
            blender_path="/Applications/Blender.app/Contents/MacOS/Blender",
            godot_path="/Applications/Godot.app/Contents/MacOS/Godot",
        )
        db.init_db(settings)
        events = [{
            "id": "evt_dependency", "action": "idle", "time_seconds": 0.25,
            "event_type": "audio_step", "label": "依赖测试", "sound_id": "sound.step", "target": {},
        }]
        first, sounds = pipeline._render_cache_dependencies(settings, events)
        self.assertTrue(sounds)
        same, _ = pipeline._render_cache_dependencies(settings, events)
        self.assertEqual(first["sha256"], same["sha256"])
        sound_file = resources / "sounds" / "step.wav"
        sound_file.write_bytes(sound_file.read_bytes() + b"\x00")
        changed_sound, _ = pipeline._render_cache_dependencies(settings, events)
        self.assertNotEqual(first["sha256"], changed_sound["sha256"])
        shutil.copy2(REPO / "apps" / "warfire_asset_studio" / "resources" / "sounds" / "hit_metal.wav", sound_file)
        document = json.loads((resources / "templates.json").read_text(encoding="utf-8"))
        document["actions"][0]["description"] = "依赖指纹变化测试"
        (resources / "templates.json").write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        changed_template, _ = pipeline._render_cache_dependencies(settings, events)
        self.assertNotEqual(changed_sound["sha256"], changed_template["sha256"])

    # ------------------------------------------------------------------
    # R3-07 concurrent activation / aborted outbox
    # ------------------------------------------------------------------
    def test_concurrent_activation_is_serialized_and_pointer_matches_db(self) -> None:
        asset, source, staged = self._seed_asset(name="并发激活件")
        v2 = self._publish_static(asset, source, staged, "conc-v2", "job_conc_v2")
        v3 = self._publish_static(asset, source, staged, "conc-v3", "job_conc_v3")
        rows = {v: db.get_version(self.settings, asset["id"], v) or {} for v in (v2["version"], v3["version"])}
        barrier = threading.Barrier(2)
        errors: list[BaseException] = []
        original_activate = db.activate_version

        def slow_activate(*args, **kwargs):
            time.sleep(0.05)
            return original_activate(*args, **kwargs)

        def activate(version: str) -> None:
            row = rows[version]
            try:
                barrier.wait(timeout=5)
                pipeline._activate_version_consistent(
                    self.settings,
                    asset_id=asset["id"],
                    version=version,
                    glb_path=row.get("glb_path"),
                    manifest_path=row.get("manifest_path"),
                    glb_sha256=sha256_file(Path(str(row["glb_path"]))),
                    action="promote",
                    actor="concurrency-test",
                    reason="parallel activation",
                )
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        with patch.object(db, "activate_version", side_effect=slow_activate):
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(activate, [v2["version"], v3["version"]]))
        self.assertEqual(errors, [])
        latest = (db.get_asset(self.settings, asset["id"]) or {}).get("latest_version")
        pointer_path = self.workspace / "published" / asset["id"] / "current.json"
        pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
        self.assertIn(latest, {v2["version"], v3["version"]})
        self.assertEqual(pointer["version"], latest)
        self.assertTrue(all(row.get("status") == "completed" for row in db.list_activation_outbox(self.settings, asset_id=asset["id"])))
        self.assertEqual(list(pointer_path.parent.glob("*.tmp")), [])
        self.assertEqual(list(pointer_path.parent.glob(".*.tmp")), [])

    def test_aborted_outbox_never_auto_activates_on_restart(self) -> None:
        asset, source, staged = self._seed_asset(name="aborted 不自动发布件")
        candidate = self._publish_static(asset, source, staged, "aborted-cache", "job_aborted_candidate", preview=True)
        version = candidate["version"]
        db.update_version(self.settings, asset["id"], version, state="publishing")
        pointer = pipeline._published_pointer_payload(
            asset_id=asset["id"], version=version,
            glb_path=candidate["glb_path"], manifest_path=candidate["manifest_path"],
            glb_sha256=sha256_file(Path(candidate["glb_path"])),
        )
        outbox = db.create_activation_outbox(
            self.settings, asset_id=asset["id"], version=version, pointer=pointer,
            previous_pointer=None, action="publish", actor="test", reason="aborted",
        )
        db.update_activation_outbox(self.settings, int(outbox["id"]), status="aborted", error_message="injected abort")
        for _ in range(2):
            pipeline.reconcile_workspace_state(self.settings, asset["id"])
        self.assertEqual((db.get_asset(self.settings, asset["id"]) or {}).get("latest_version"), "v0001")
        self.assertIsNone(db.get_version(self.settings, asset["id"], version))
        self.assertFalse(Path(str(candidate["version_dir"])).exists())
        self.assertFalse((self.workspace / "published" / asset["id"] / "current.json").exists())

    # ------------------------------------------------------------------
    # R3-08 action cache / equipment / manifest / glTF extensions
    # ------------------------------------------------------------------
    def test_action_cache_key_and_manifest_include_manual_protection(self) -> None:
        base = {
            "actions": ["idle"], "action_policy": "replace", "allow_replace_manual": False,
            "template_id": "standard_humanoid_18", "definitions": [{"id": "idle"}], "sockets": [],
            "manual_ids": [], "source_actions": [], "source_action_metadata": [],
        }
        key_a = pipeline.make_cache_key("actions", "a" * 64, base, parent_version="v0001")
        manual = dict(base, manual_ids=["idle"])
        key_b = pipeline.make_cache_key("actions", "a" * 64, manual, parent_version="v0001")
        meta = dict(base, source_action_metadata=[{"id": "idle", "source": "manual", "name": "Manual idle"}])
        key_c = pipeline.make_cache_key("actions", "a" * 64, meta, parent_version="v0001")
        self.assertNotEqual(key_a, key_b)
        self.assertNotEqual(key_a, key_c)
        manifest = {
            "action_policy": "replace", "allow_replace_manual": False, "manual_action_ids": ["idle"],
            "actions": ["idle"], "action_details": [{"id": "idle", "source": "manual"}],
        }
        self.assertTrue(pipeline._action_cache_manifest_matches(
            manifest, action_ids=["idle"], manual_ids={"idle"},
            source_action_metadata=[{"id": "idle", "source": "manual"}],
            policy="replace", allow_manual=False,
        ))
        bad = copy.deepcopy(manifest)
        bad["action_details"][0]["source"] = "generated"
        self.assertFalse(pipeline._action_cache_manifest_matches(
            bad, action_ids=["idle"], manual_ids={"idle"},
            source_action_metadata=[{"id": "idle", "source": "manual"}],
            policy="replace", allow_manual=False,
        ))
        bad_policy = copy.deepcopy(manifest)
        bad_policy["action_policy"] = "only_missing"
        self.assertFalse(pipeline._action_cache_manifest_matches(
            bad_policy, action_ids=["idle"], manual_ids={"idle"},
            source_action_metadata=[{"id": "idle", "source": "manual"}],
            policy="replace", allow_manual=False,
        ))

    def test_external_equipment_replacement_alias_and_manifest_edge_checks(self) -> None:
        templates = load_templates(self.settings.templates_path)
        resources = {
            "equipment": {str(item["id"]): item for item in templates.get("equipment", [])},
            "sockets": {str(item["slot"]): item for item in templates.get("sockets", [])},
        }
        existing_manifest = {
            "assembly": {"items": [{
                "slot": "hand.R", "id": "equipment.bronze_sword",
                "source_glb": "/old/weapon.glb", "source_glb_sha256": "a" * 64,
                "source_glb_relpath": "reports/old_weapon.glb",
            }]}
        }
        existing = batch._existing_equipment(existing_manifest)
        self.assertEqual(existing["hand.R"]["equipment_id"], "equipment.bronze_sword")
        merged, blockers, _ops = batch._resolve_requested_equipment(
            resources,
            {"equipment": {"hand.R": {"equipment_id": "equipment.bronze_sword"}}, "required_equipment_slots": []},
            existing,
        )
        self.assertEqual(blockers, [])
        self.assertEqual(merged["hand.R"]["source_glb_relpath"], "reports/old_weapon.glb")
        self.assertEqual(merged["hand.R"]["source_glb_sha256"], "a" * 64)
        replaced, blockers, _ops = batch._resolve_requested_equipment(
            resources,
            {"equipment": {"hand.R": {"equipment_id": "equipment.bronze_sword", "glb_path": "/new/weapon.glb"}}, "required_equipment_slots": []},
            existing,
        )
        self.assertEqual(blockers, [])
        self.assertNotIn("source_glb_sha256", replaced["hand.R"])
        self.assertNotIn("source_glb_relpath", replaced["hand.R"])

        old_file = self.root / "old_weapon.glb"
        new_file = self.root / "new_weapon.glb"
        shutil.copy2(BASELINE / "static.glb", old_file)
        shutil.copy2(FIXTURES / "mannequin_static.glb", new_file)
        resolved = pipeline._resolve_equipment_items(
            self.settings,
            {"items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "glb_path": str(new_file)}]},
            allow_empty=False,
        )
        self.assertEqual(resolved[0]["source_glb_sha256"], sha256_file(new_file))
        self.assertNotEqual(resolved[0]["source_glb_sha256"], sha256_file(old_file))

        # Strict derived manifest identity/rig/bytes/dependency validation.
        asset = db.create_asset(self.settings, name="Manifest 语义件", kind="humanoid")
        source_glb = self.root / "rig-source.glb"
        shutil.copy2(FIXTURES / "mannequin_rig.glb", source_glb)
        db.add_version(
            self.settings, asset_id=asset["id"], version="v0001", operation="import", state="imported",
            source_sha256=sha256_file(source_glb), artifact_sha256=sha256_file(source_glb), glb_path=str(source_glb),
        )
        report_file = self.root / "rig_report.json"
        report_file.write_text('{"ok": true}\n', encoding="utf-8")
        published = pipeline._publish_version(
            self.settings, asset=asset, source_version=db.get_version(self.settings, asset["id"], "v0001") or {},
            operation="rig", cache_key="manifest-rig", job_id="job_manifest_rig", staged_glb=source_glb,
            manifest_payload={
                "inspection": {"ok": True, "checks": [], "summary": {}, "rig": {"has_skin": True}},
                "rig": {"bones": 18, "template_id": "standard_humanoid_18"},
                "actions": [],
            },
            artifacts={"inspect_report": report_file},
        )
        manifest_path = Path(published["manifest_path"])
        original_text = manifest_path.read_text(encoding="utf-8")
        version_row = db.get_version(self.settings, asset["id"], published["version"]) or {}

        def assert_corrupt(label: str, mutate) -> None:
            with self.subTest(label=label):
                payload = json.loads(original_text)
                mutate(payload)
                manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                _version, result = batch._read_manifest(self.settings, asset["id"], published["version"])
                self.assertEqual(result.get("error_code"), "manifest_corrupt", label)
                self.assertFalse(pipeline._manifest_matches_version(version_row, payload), label)
        try:
            assert_corrupt("missing_rig", lambda m: m.pop("rig"))
            assert_corrupt("missing_version", lambda m: m.pop("version"))
            assert_corrupt("missing_asset_id", lambda m: m.pop("asset_id"))
            assert_corrupt("missing_operation", lambda m: m.pop("operation"))
            assert_corrupt("files_bytes_type", lambda m: m["files"][0].update({"bytes": "abc"}))
            assert_corrupt(
                "assembly_missing_dependency",
                lambda m: m.update({"assembly": {"items": [{
                    "slot": "hand.R", "equipment_id": "equipment.bronze_sword",
                    "source_glb_relpath": "reports/not_there.glb", "source_glb_sha256": "b" * 64,
                }]}}),
            )
        finally:
            manifest_path.write_text(original_text, encoding="utf-8")

    def test_gltf_extension_indices_are_validated(self) -> None:
        base_doc, blob = _triangle_doc()
        cases: list[tuple[str, object, str]] = []

        def texture_ext(doc: dict) -> None:
            doc["textures"] = [{"extensions": {"KHR_texture_basisu": {"source": 99}}}]
            doc["images"] = []
        cases.append(("texture_extension_source", texture_ext, "textures[0].extensions.KHR_texture_basisu.source"))

        def draco_bufferview(doc: dict) -> None:
            doc["meshes"][0]["primitives"][0]["extensions"] = {
                "KHR_draco_mesh_compression": {"bufferView": 99, "attributes": {"POSITION": 0}}
            }
        cases.append(("draco_bufferview", draco_bufferview, "KHR_draco_mesh_compression.bufferView"))

        def draco_attribute(doc: dict) -> None:
            doc["meshes"][0]["primitives"][0]["extensions"] = {
                "KHR_draco_mesh_compression": {"bufferView": 0, "attributes": {"POSITION": 99}}
            }
        cases.append(("draco_attribute", draco_attribute, "KHR_draco_mesh_compression.attributes.POSITION"))

        def variants_material(doc: dict) -> None:
            doc["extensions"] = {"KHR_materials_variants": {"variants": [{"name": "A"}]}}
            doc["meshes"][0]["primitives"][0]["extensions"] = {
                "KHR_materials_variants": {"mappings": [{"material": 99, "variants": [0]}]}
            }
        cases.append(("materials_variants_material", variants_material, "KHR_materials_variants.mappings[0].material"))

        def variants_index(doc: dict) -> None:
            doc["extensions"] = {"KHR_materials_variants": {"variants": [{"name": "A"}]}}
            doc["meshes"][0]["primitives"][0]["extensions"] = {
                "KHR_materials_variants": {"mappings": [{"material": 0, "variants": [5]}]}
            }
        cases.append(("materials_variants_variant", variants_index, "KHR_materials_variants.mappings[0].variants[0]"))

        def gpu_instancing(doc: dict) -> None:
            doc["nodes"][0]["extensions"] = {"EXT_mesh_gpu_instancing": {"attributes": {"TRANSLATION": 99}}}
        cases.append(("gpu_instancing_attribute", gpu_instancing, "EXT_mesh_gpu_instancing.attributes.TRANSLATION"))

        def lights_punctual(doc: dict) -> None:
            doc["extensions"] = {"KHR_lights_punctual": {"lights": [{"type": "point"}]}}
            doc["nodes"][0]["extensions"] = {"KHR_lights_punctual": {"light": 99}}
        cases.append(("lights_punctual_index", lights_punctual, "KHR_lights_punctual.light"))

        for label, mutate, expected in cases:
            with self.subTest(label=label):
                doc = copy.deepcopy(base_doc)
                mutate(doc)
                path = self.root / f"{label}.glb"
                path.write_bytes(_glb_bytes(doc, blob))
                report = inspect_glb(path)
                self.assertFalse(report["ok"], label)
                self.assertTrue(any(expected in str(error) for error in report.get("errors", [])), report.get("errors"))

    def test_mount_profile_api_rejects_empty_wheel_config_for_vehicle(self) -> None:
        vehicle = db.create_asset(self.settings, name="空轮轴战车", kind="chariot")
        with TestClient(create_app(self.settings)) as client:
            empty = client.post("/api/mounts/profiles", headers=AUTH, json={
                "asset_id": vehicle["id"], "mount_type": "chariot", "wheels": [],
            })
            self.assertEqual(empty.status_code, 409, empty.text)
            self.assertEqual(empty.json()["detail"]["code"], "wheel_config_required")
            missing_bone = client.post("/api/mounts/profiles", headers=AUTH, json={
                "asset_id": vehicle["id"], "mount_type": "chariot", "wheels": [{"side": "L"}],
            })
            self.assertEqual(missing_bone.status_code, 409, missing_bone.text)
            self.assertEqual(missing_bone.json()["detail"]["code"], "invalid_wheel_config")
            duplicate = client.post("/api/mounts/profiles", headers=AUTH, json={
                "asset_id": vehicle["id"], "mount_type": "chariot",
                "wheels": [{"bone": "wheel_L"}, {"bone": "wheel_L"}],
            })
            self.assertEqual(duplicate.status_code, 409, duplicate.text)
            self.assertEqual(duplicate.json()["detail"]["code"], "duplicate_wheel_bone")
            valid = client.post("/api/mounts/profiles", headers=AUTH, json={
                "asset_id": vehicle["id"], "mount_type": "chariot", "wheels": [{"bone": "wheel_L", "side": "L"}],
            })
            self.assertEqual(valid.status_code, 200, valid.text)

    # ------------------------------------------------------------------
    # R3-10 template sound synchronization
    # ------------------------------------------------------------------
    def test_template_sound_change_syncs_sound_file_and_timeline_library(self) -> None:
        fake_repo = self.root / "fake_repo_sounds"
        app_dir = fake_repo / "apps" / "warfire_asset_studio"
        resources = app_dir / "resources"
        (resources / "sounds").mkdir(parents=True)
        shutil.copy2(REPO / "apps" / "warfire_asset_studio" / "resources" / "templates.json", resources / "templates.json")
        for source in (REPO / "apps" / "warfire_asset_studio" / "resources" / "sounds").glob("*.wav"):
            shutil.copy2(source, resources / "sounds" / source.name)
        settings = load_settings(
            repo_root=fake_repo, workspace_root=self.root / "sound_ws", api_token=TOKEN,
            blender_path="/Applications/Blender.app/Contents/MacOS/Blender",
            godot_path="/Applications/Godot.app/Contents/MacOS/Godot",
        )
        db.init_db(settings)
        document = json.loads((resources / "templates.json").read_text(encoding="utf-8"))
        step = next(item for item in document["sounds"] if item["id"] == "sound.step")
        step["path"] = "resources/sounds/hit_metal.wav"
        (resources / "templates.json").write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        expected_bytes = (resources / "sounds" / "hit_metal.wav").read_bytes()
        with TestClient(create_app(settings)) as client:
            response = client.get("/api/sounds/sound.step/file", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.content, expected_bytes, "sound route must sync template changes before serving")
            rows = [row for row in db.list_library(settings, "sound") if row.get("id") == "sound:sound.step"]
            self.assertEqual(rows[0]["path"], "resources/sounds/hit_metal.wav")
            asset = db.create_asset(settings, name="Timeline 音效同步", kind="building")
            source = self.root / "timeline-source.glb"
            shutil.copy2(BASELINE / "static.glb", source)
            db.add_version(
                settings, asset_id=asset["id"], version="v0001", operation="import", state="imported",
                source_sha256=sha256_file(source), glb_path=str(source), artifact_sha256=sha256_file(source),
            )
            timeline = client.get(
                f"/api/assets/{asset['id']}/versions/v0001/timeline?action=idle", headers=AUTH,
            )
            self.assertEqual(timeline.status_code, 200, timeline.text)
            sound_entry = next(item for item in timeline.json()["sounds"] if item["id"] == "sound.step")
            self.assertEqual(sound_entry["path"], "resources/sounds/hit_metal.wav")

        # Missing/unknown sound must be a hard render timeline packaging error,
        # never silently skipped.
        step["path"] = "resources/sounds/missing-file.wav"
        (resources / "templates.json").write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        with self.assertRaises(render_events.RenderTimelineError) as missing:
            render_events._build_sound_entries(settings, [{"sound_id": "sound.step"}])
        self.assertEqual(missing.exception.code, "sound_missing")
        with self.assertRaises(render_events.RenderTimelineError) as unknown:
            render_events._build_sound_entries(settings, [{"sound_id": "sound.not_found"}])
        self.assertEqual(unknown.exception.code, "sound_unknown")


if __name__ == "__main__":
    unittest.main()
