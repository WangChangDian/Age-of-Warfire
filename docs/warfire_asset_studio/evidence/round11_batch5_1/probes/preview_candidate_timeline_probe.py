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
            asset_id = test.clone_asset("B5 preview timeline probe", FIXTURES / "mannequin_rig.glb", confirmed=True)
            client.put(
                f"/api/assets/{asset_id}/versions/v0001/timeline", headers=AUTH,
                json={"action": "elbow_test", "events": [{
                    "time_seconds": 0.5, "event_type": "handwritten_peak",
                    "label": "E-preview-source", "sound_id": None, "target": {"v": 1},
                }]},
            )
            equip = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "equip", "asset_id": asset_id, "params": {
                    "source_version": "v0001",
                    "items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}}],
                }},
            )
            equip_done = test.wait_job(client, equip.json()["id"], timeout=240)
            equip_version = str(equip_done["result"]["version"])
            preview = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "actions", "asset_id": asset_id, "params": {
                    "source_version": equip_version, "template_id": "standard_humanoid_18",
                    "actions": ["idle"], "action_policy": "only_missing", "preview": True,
                }},
            )
            preview_done = test.wait_job(client, preview.json()["id"], timeout=240)
            preview_version = str(preview_done["result"]["version"])
            def timeline(v: str) -> dict:
                body = client.get(
                    f"/api/assets/{asset_id}/versions/{v}/timeline?action=elbow_test",
                    headers=AUTH,
                ).json()
                return {
                    "source": body.get("source"),
                    "revision": body.get("revision"),
                    "events": [{"label": e.get("label"), "target": e.get("target")} for e in body.get("events", [])],
                }
            out = {
                "source_timeline": timeline(equip_version),
                "candidate": {
                    "state": preview_done["state"], "version": preview_version,
                    "candidate": preview_done["result"].get("candidate"),
                    "timeline": timeline(preview_version),
                },
            }
            confirm = client.post(
                f"/api/assets/{asset_id}/versions/{preview_version}/confirm", headers=AUTH,
                json={"actor": "probe", "reason": "confirm candidate for timeline probe"},
            )
            out["confirm"] = {"status": confirm.status_code}
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            row = next((v for v in detail.get("versions", []) if v.get("version") == preview_version), {})
            out["after_confirm"] = {
                "state": row.get("state"), "latest_version": detail.get("latest_version"),
                "timeline": timeline(preview_version),
            }
            print(json.dumps(out, ensure_ascii=False, indent=2))
            (OUT_DIR / "preview_candidate_timeline_probe.json").write_text(
                json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    finally:
        test.tearDown()


if __name__ == "__main__":
    main()
