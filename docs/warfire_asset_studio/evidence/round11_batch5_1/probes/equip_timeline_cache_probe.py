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
    try:
        with test.client() as client:
            asset_id = test.clone_asset("B5 equip timeline cache probe", FIXTURES / "mannequin_rig.glb", confirmed=True)
            client.put(
                f"/api/assets/{asset_id}/versions/v0001/timeline", headers=AUTH,
                json={"action": "elbow_test", "events": [{
                    "time_seconds": 0.5, "event_type": "handwritten_peak",
                    "label": "E1-equip-source", "sound_id": None, "target": {"v": 1},
                }]},
            )
            payload = {
                "type": "equip", "asset_id": asset_id,
                "params": {
                    "source_version": "v0001",
                    "items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}}],
                },
            }
            first = client.post("/api/jobs", headers=AUTH, json=payload)
            first_done = test.wait_job(client, first.json()["id"], timeout=240)
            out = {"first": {"state": first_done["state"], "version": first_done["result"].get("version"), "cache_hit": first_done["result"].get("cache_hit")}}
            target = str(first_done["result"].get("version"))
            def timeline(version: str) -> list:
                return [
                    {"label": e.get("label"), "target": e.get("target")}
                    for e in client.get(
                        f"/api/assets/{asset_id}/versions/{version}/timeline?action=elbow_test",
                        headers=AUTH,
                    ).json().get("events", [])
                ]
            out["target_before_edit"] = timeline(target)
            client.put(
                f"/api/assets/{asset_id}/versions/v0001/timeline", headers=AUTH,
                json={"action": "elbow_test", "events": [{
                    "time_seconds": 0.5, "event_type": "handwritten_peak",
                    "label": "E2-equip-source-edited", "sound_id": None, "target": {"v": 2},
                }]},
            )
            out["source_after_edit"] = timeline("v0001")
            second = client.post("/api/jobs", headers=AUTH, json=payload)
            second_done = test.wait_job(client, second.json()["id"], timeout=240)
            out["rerun"] = {
                "state": second_done["state"], "version": second_done["result"].get("version"),
                "cache_hit": second_done["result"].get("cache_hit"),
            }
            out["target_after_rerun"] = timeline(str(second_done["result"].get("version") or target))
    finally:
        test.tearDown()
    print(json.dumps(out, ensure_ascii=False, indent=2))
    (OUT_DIR / "equip_timeline_cache_probe.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
