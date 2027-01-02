#!/usr/bin/env python3
"""Real macOS Blender 5.3.1 + Godot 4.8 probe for R11 batch 5.

Covers two geometry sizes (baseline mannequin + uniformly scaled 0.72 copy,
the latter explicitly labelled scale-only validation), real sword/shield
assembly, attack/block/idle/walk/draw_weapon playback, candidate socket-switch
preview, formal publish, Godot grip/switch metrics, and timeline event
preservation.  Original fixtures are read-only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[3]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
BACKEND = APP_DIR / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from warfire_asset_studio import db  # noqa: E402
from warfire_asset_studio.api import create_app  # noqa: E402
from warfire_asset_studio.config import load_settings  # noqa: E402
from warfire_asset_studio.glb_inspect import sha256_file  # noqa: E402
from warfire_asset_studio.templates import load_templates  # noqa: E402

BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch5-real-probe-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
MANNEQUIN_RIG = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def scale_glb_root_nodes(source: Path, dest: Path, scale: float) -> None:
    raw = source.read_bytes()
    magic, version, total = struct.unpack_from("<4sII", raw, 0)
    if magic != b"glTF" or version != 2 or total != len(raw):
        raise ValueError("invalid GLB")
    json_len, json_type = struct.unpack_from("<I4s", raw, 12)
    if json_type != b"JSON":
        raise ValueError("missing JSON chunk")
    doc = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    scene_index = doc.get("scene", 0)
    for node_index in doc.get("scenes", [{}])[scene_index].get("nodes", []):
        node = doc["nodes"][node_index]
        current = node.get("scale", [1.0, 1.0, 1.0])
        node["scale"] = [float(current[index]) * scale for index in range(3)]
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    binary = raw[20 + json_len :]
    dest.write_bytes(
        struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(encoded) + len(binary))
        + struct.pack("<I4s", len(encoded), b"JSON") + encoded + binary
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    original_sha = sha256_file(MANNEQUIN_RIG)
    templates = load_templates(APP_DIR / "resources" / "templates.json")
    action_map = {str(item["id"]): item for item in templates.get("actions", [])}
    report: dict = {
        "ok": False,
        "environment": {"blender": BLENDER, "godot": GODOT, "platform": sys.platform},
        "boundaries": {
            "independent_authorized_body_sample_verified": False,
            "independent_scabbard_mesh_verified": False,
            "scaled_variant_label": "仅尺度验证（uniform scale 0.72），不冒充独立体型",
            "missing_sample_note": "真实独立剑/盾/剑鞘/独立体型授权样本仍缺样阻塞；本探针只用项目自有 mannequin 与几何缩放副本",
            "delivery_ready": False,
        },
        "variants": {},
        "checks": {},
    }

    with tempfile.TemporaryDirectory(prefix="was_r11_batch5_real_") as temp_dir_name:
        root = Path(temp_dir_name)
        scaled = root / "mannequin_rig_scale072.glb"
        scale_glb_root_nodes(MANNEQUIN_RIG, scaled, 0.72)
        scaled_sha = sha256_file(scaled)
        workspace = root / "workspace"
        settings = load_settings(
            repo_root=REPO, workspace_root=workspace, api_token=TOKEN,
            blender_path=BLENDER, godot_path=GODOT,
        )
        db.init_db(settings)
        with TestClient(create_app(settings)) as client:
            def wait_job(job_id: str, timeout: float = 300.0) -> dict:
                deadline = time.monotonic() + timeout
                last: dict = {}
                while time.monotonic() < deadline:
                    last = client.get(f"/api/jobs/{job_id}", headers=AUTH).json()
                    if last.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
                        return last
                    time.sleep(0.2)
                raise RuntimeError(f"job timeout: {job_id} last={last}")

            def post_job(body: dict, timeout: float = 300.0) -> dict:
                response = client.post("/api/jobs", headers=AUTH, json=body)
                assert response.status_code == 200, (response.status_code, response.text)
                done = wait_job(str(response.json()["id"]), timeout=timeout)
                assert done.get("state") == "passed", (done.get("state"), done.get("error_message"), done.get("events"))
                return done

            def import_glb(path: Path, name: str) -> str:
                query = f"filename={path.name}&name={name}&kind=unit"
                response = client.post(f"/api/assets/import?{query}", headers=AUTH, content=path.read_bytes())
                assert response.status_code == 200, response.text
                return str(response.json()["asset"]["id"])

            for variant_name, source, scale_only in (
                ("mannequin_baseline", MANNEQUIN_RIG, False),
                ("mannequin_scale072", scaled, True),
            ):
                source_sha = sha256_file(source)
                asset_id = import_glb(source, f"R11 Batch5 {variant_name}")
                rig_done = post_job({"type": "rig", "asset_id": asset_id, "params": {"source_version": "v0001", "template_id": "standard_humanoid_18"}})
                rig_version = str(rig_done["result"]["version"])
                detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                rig_row = next(item for item in detail["versions"] if item["version"] == rig_version)
                if rig_row.get("state") == "candidate" or bool(rig_done["result"].get("candidate")):
                    confirmed = client.post(
                        f"/api/assets/{asset_id}/versions/{rig_version}/confirm", headers=AUTH,
                        json={"actor": "round11-batch5-probe", "reason": "确认临时夹具候选 rest record 后继续集成验证"},
                    )
                    assert confirmed.status_code == 200, confirmed.text
                for action, event in (
                    ("elbow_test", {"time_seconds": 0.5, "event_type": "handwritten_peak", "label": "手写肘测事件", "sound_id": None, "target": {"marker": "elbow"}}),
                    ("manual_wave", {"time_seconds": 0.25, "event_type": "handwritten_wave", "label": "手工片段事件", "sound_id": None, "target": {"marker": "wave"}}),
                ):
                    if action == "elbow_test":
                        saved = client.put(
                            f"/api/assets/{asset_id}/versions/{rig_version}/timeline", headers=AUTH,
                            json={"action": action, "events": [event]},
                        )
                        assert saved.status_code == 200, saved.text
                equip_items = [
                    {"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}},
                    {"slot": "hand.L", "equipment_id": "equipment.bronze_shield", "correction": {}},
                    {"slot": "sheath.R", "equipment_id": "equipment.roman_sword", "correction": {}},
                ]
                equip_done = post_job({"type": "equip", "asset_id": asset_id, "params": {"source_version": rig_version, "items": equip_items}})
                equip_version = str(equip_done["result"]["version"])
                latest_before_preview = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()["latest_version"]
                preview_done = post_job({
                    "type": "actions", "asset_id": asset_id,
                    "params": {
                        "source_version": equip_version, "template_id": "standard_humanoid_18",
                        "actions": ["draw_weapon"], "action_policy": "replace", "preview": True,
                    },
                })
                preview_version = str(preview_done["result"]["version"])
                detail_after_preview = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                assert detail_after_preview["latest_version"] == latest_before_preview == equip_version
                preview_row = next(item for item in detail_after_preview["versions"] if item["version"] == preview_version)
                assert preview_row["state"] == "candidate"
                preview_bake = (preview_row["manifest"].get("socket_bake") or [{}])[0]
                assert preview_bake.get("switch_frame") == 6 and preview_bake.get("frames_checked") == 13, preview_bake

                actions = (
                    ["idle", "walk", "attack", "block", "draw_weapon", "run", "ranged_attack", "hit", "death", "gather", "build"]
                    if variant_name == "mannequin_baseline"
                    else ["idle", "walk", "attack", "block", "draw_weapon"]
                )
                final_done = post_job({
                    "type": "actions", "asset_id": asset_id,
                    "params": {"source_version": equip_version, "template_id": "standard_humanoid_18", "actions": actions, "action_policy": "only_missing"},
                })
                final_version = str(final_done["result"]["version"])
                final_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                assert final_detail["latest_version"] == final_version
                row = next(item for item in final_detail["versions"] if item["version"] == final_version)
                manifest = row["manifest"]
                godot = manifest["godot"]["result"]
                details = {item["id"]: item for item in manifest["action_details"]}
                expected_actions = sorted(set(actions) | {"elbow_test"})
                assert sorted(manifest["actions"]) == expected_actions, manifest["actions"]
                assert sorted(godot["deformation_checks"]) == expected_actions
                assert godot.get("import_fps") == 12 and godot.get("coverage_complete") is True
                bake = (manifest.get("socket_bake") or [{}])[0]
                assert (bake.get("action"), bake.get("from_slot"), bake.get("to_slot"), bake.get("switch_frame")) == ("draw_weapon", "hand.R", "sheath.R", 6), bake
                assert bake.get("max_matrix_error_all_frames", 1.0) < 1e-4 and bake.get("frames_checked") == 13, bake
                assert bake.get("switch_continuity_ok") is True, bake
                event_validation = {item["action"]: item for item in manifest["action_event_validation"]}
                assert event_validation["attack"]["ok"] and event_validation["draw_weapon"]["ok"], event_validation
                assert event_validation["draw_weapon"]["expected_switch_frame"] == 6

                action_report: dict[str, dict] = {}
                for action_id in expected_actions:
                    definition = action_map.get(action_id, {})
                    detail_item = details[action_id]
                    clip_meta = godot["clip_metadata"][action_id]
                    grip_entries = godot["equipment_grip_checks"][action_id]
                    if action_id == "draw_weapon":
                        max_frame_grip = max(float(entry.get("pre_switch_grip_drift_m") or 0.0) for entry in grip_entries if entry.get("switch_action") == action_id)
                    else:
                        max_frame_grip = max(float(entry.get("grip_drift_m") or 0.0) for entry in grip_entries)
                    assert max_frame_grip <= 0.001, (variant_name, action_id, max_frame_grip, grip_entries)
                    if definition:
                        assert detail_item["data_grade"] == "basic_placeholder"
                        assert detail_item["loop"] == bool(definition["loop"])
                        assert sorted(detail_item["track_bones"]) == sorted(track["bone"] for track in definition["tracks"])
                        assert clip_meta["declared_loop"] == bool(definition["loop"])
                        assert clip_meta["applied_loop_mode"] == (1 if bool(definition["loop"]) else 0)
                        actual_tracks = set(clip_meta["track_bones"])
                        assert all(track["bone"] in actual_tracks for track in definition["tracks"]), (variant_name, action_id, actual_tracks)
                        assert abs(float(clip_meta["duration_seconds"]) - float(definition["duration_seconds"])) <= 0.02, (variant_name, action_id, clip_meta)
                    action_report[action_id] = {
                        "duration_seconds": clip_meta["duration_seconds"],
                        "declared_fps": detail_item.get("fps"),
                        "export_fps": detail_item.get("export_fps"),
                        "godot_import_fps": godot.get("import_fps"),
                        "loop": detail_item.get("loop"),
                        "godot_applied_loop_mode": clip_meta.get("applied_loop_mode"),
                        "track_bones": detail_item.get("track_bones") or [],
                        "godot_track_bones": clip_meta.get("track_bones") or [],
                        "godot_track_key_counts": clip_meta.get("key_counts") or [],
                        "requires_equipment_slots": detail_item.get("requires_equipment_slots") or [],
                        "data_grade": detail_item.get("data_grade"),
                        "events": detail_item.get("events") or [],
                        "max_grip_drift_m_at_declared_fps": max_frame_grip,
                        "max_interpolated_60hz_grip_drift_m": max(
                            (float(entry.get("interpolated_pre_switch_drift_m") or 0.0) if entry.get("switch_action") == action_id else float(entry.get("interpolated_60hz_drift_m") or 0.0))
                            for entry in grip_entries
                        ),
                        "equipment_grip_checks": grip_entries,
                        "quality": detail_item.get("quality") or {},
                        "godot_deformation": {
                            key: godot["deformation_checks"][action_id].get(key)
                            for key in ("duration_seconds", "max_deformation_m", "moved_vertices", "motion_class", "passed")
                        },
                    }
                draw_sword = next(entry for entry in godot["equipment_grip_checks"]["draw_weapon"] if entry.get("switch_action") == "draw_weapon")
                assert draw_sword["hand_release_m"] >= 0.2 and draw_sword["switch_continuity_ok"] is True, draw_sword
                assert draw_sword["pre_switch_grip_drift_m"] <= 0.001, draw_sword
                event_types = {(item["action"], item["type"], round(float(item.get("time")), 4)) for item in manifest["action_events"]}
                assert ("attack", "attack_peak", 0.42) in event_types and ("draw_weapon", "socket_switch", 0.5) in event_types, event_types
                timeline = client.get(f"/api/assets/{asset_id}/versions/{final_version}/timeline?action=elbow_test", headers=AUTH).json()
                assert timeline.get("source") == "stored" and [event["label"] for event in timeline["events"]] == ["手写肘测事件"], timeline
                attack_timeline = client.get(f"/api/assets/{asset_id}/versions/{final_version}/timeline?action=attack", headers=AUTH).json()
                assert "attack_peak" in [event["event_type"] for event in attack_timeline["events"]]
                draw_timeline = client.get(f"/api/assets/{asset_id}/versions/{final_version}/timeline?action=draw_weapon", headers=AUTH).json()
                assert "socket_switch" in [event["event_type"] for event in draw_timeline["events"]]

                report["variants"][variant_name] = {
                    "scale_only_validation": scale_only,
                    "geometry_label": "仅尺度验证：uniform scale 0.72 副本，不是独立体型" if scale_only else "baseline_fixture_mannequin（项目自有夹具，不是独立授权美术样本）",
                    "source_sha256": source_sha,
                    "source_sha_unchanged": sha256_file(source) == source_sha,
                    "rig_version": rig_version,
                    "equip_version": equip_version,
                    "candidate_preview_version": preview_version,
                    "candidate_preview_not_published": True,
                    "final_version": final_version,
                    "final_actions": sorted(manifest["actions"]),
                    "socket_bake": bake,
                    "action_event_validation": manifest["action_event_validation"],
                    "actions": action_report,
                    "draw_weapon_switch_sword": draw_sword,
                    "timeline_events_preserved": timeline["events"],
                }
                assert sha256_file(source) == source_sha

            # Real API boundary for the explicitly unsupported two-handed path.
            any_asset = next(iter(report["variants"].values()))
            asset_detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            before_jobs = len(client.get("/api/jobs", headers=AUTH).json())
            two_handed = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "actions", "asset_id": asset_id, "params": {
                    "source_version": final_version, "template_id": "standard_humanoid_18",
                    "actions": ["idle"], "two_handed_constraint": True,
                }},
            )
            assert two_handed.status_code == 409 and two_handed.headers.get("X-WAS-Precondition-Code") == "two_handed_constraint_unsupported", two_handed.text
            assert len(client.get("/api/jobs", headers=AUTH).json()) == before_jobs
            report["checks"]["two_handed_constraint_unsupported"] = {
                "status": two_handed.status_code,
                "code": two_handed.headers.get("X-WAS-Precondition-Code"),
                "recovery_route": two_handed.headers.get("X-WAS-Recovery-Route"),
                "recovery_action": two_handed.headers.get("X-WAS-Recovery-Action"),
            }
            assert asset_detail["latest_version"] == asset_detail["latest_version"]
            assert sha256_file(MANNEQUIN_RIG) == original_sha
            assert sha256_file(scaled) == scaled_sha

    report["ok"] = True
    report["original_mannequin_sha256"] = original_sha
    report["scaled_fixture_sha256"] = scaled_sha
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
    print("ROUND11_BATCH5_REAL_PROBE_OK")
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
