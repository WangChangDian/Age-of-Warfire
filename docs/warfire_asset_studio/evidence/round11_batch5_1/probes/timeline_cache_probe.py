from __future__ import annotations

import json
from pathlib import Path

from test_p2_batch import AUTH, FIXTURES
from test_round11_batch5 import Round11Batch5ActionLibraryTests

OUT_DIR = Path(__file__).resolve().parent


def main() -> None:
    test = Round11Batch5ActionLibraryTests(
        "test_action_library_quality_metadata_and_two_handed_boundary"
    )
    test.setUp()
    out = {}
    try:
        with test.client() as client:
            asset_id = test.clone_asset("B5 timeline cache probe", FIXTURES / "mannequin_rig.glb", confirmed=True)
            saved = client.put(
                f"/api/assets/{asset_id}/versions/v0001/timeline",
                headers=AUTH,
                json={
                    "action": "elbow_test",
                    "events": [{
                        "time_seconds": 0.5, "event_type": "handwritten_peak",
                        "label": "E1-source", "sound_id": None, "target": {"v": 1},
                    }],
                },
            )
            out["source_event_saved"] = saved.status_code
            equip = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "equip", "asset_id": asset_id, "params": {
                    "source_version": "v0001",
                    "items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}}],
                }},
            )
            equip_done = test.wait_job(client, equip.json()["id"], timeout=240)
            equip_version = str(equip_done["result"]["version"])
            out["equip"] = {"state": equip_done["state"], "version": equip_version}
            actions = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "actions", "asset_id": asset_id, "params": {
                    "source_version": equip_version, "template_id": "standard_humanoid_18",
                    "actions": ["idle"], "action_policy": "only_missing",
                }},
            )
            actions_done = test.wait_job(client, actions.json()["id"], timeout=240)
            final_version = str(actions_done["result"]["version"])
            out["first_actions"] = {
                "state": actions_done["state"], "version": final_version,
                "cache_hit": actions_done["result"].get("cache_hit"),
            }

            def timeline(version: str) -> dict:
                return client.get(
                    f"/api/assets/{asset_id}/versions/{version}/timeline?action=elbow_test",
                    headers=AUTH,
                ).json()

            out["timeline_v1_before_edit"] = timeline("v0001")
            out["timeline_source_before_edit"] = timeline(equip_version)
            out["timeline_derived_before_edit"] = timeline(final_version)

            changed = client.put(
                f"/api/assets/{asset_id}/versions/{equip_version}/timeline",
                headers=AUTH,
                json={
                    "action": "elbow_test",
                    "events": [{
                        "time_seconds": 0.5, "event_type": "handwritten_peak",
                        "label": "E2-source-edited", "sound_id": None, "target": {"v": 2},
                    }],
                },
            )
            out["source_edit_status"] = changed.status_code
            out["timeline_source_after_edit"] = timeline(equip_version)

            rerun = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "actions", "asset_id": asset_id, "params": {
                    "source_version": equip_version, "template_id": "standard_humanoid_18",
                    "actions": ["idle"], "action_policy": "only_missing",
                }},
            )
            rerun_done = test.wait_job(client, rerun.json()["id"], timeout=240)
            out["rerun_after_source_event_edit"] = {
                "state": rerun_done["state"],
                "version": rerun_done["result"].get("version"),
                "cache_hit": rerun_done["result"].get("cache_hit"),
            }
            out["timeline_derived_after_rerun"] = timeline(str(rerun_done["result"].get("version") or final_version))
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            out["latest_version"] = detail.get("latest_version")
            out["versions"] = [(v["version"], v.get("operation"), v.get("state")) for v in detail.get("versions", [])]
    finally:
        test.tearDown()
    print(json.dumps(out, ensure_ascii=False, indent=2))
    (OUT_DIR / "timeline_cache_probe.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
