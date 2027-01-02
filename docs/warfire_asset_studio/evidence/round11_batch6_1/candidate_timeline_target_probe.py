from __future__ import annotations

import json
from pathlib import Path

from test_p2_batch import AUTH
from test_round11_batch6 import MESHY_52, Round11Batch6RetargetTests

OUT_DIR = Path(__file__).resolve().parent


def main() -> None:
    test = Round11Batch6RetargetTests(
        "test_standard_humanoid_18_bone_rig_maps_cleanly_and_keeps_normal_path"
    )
    test.setUp()
    try:
        with test.client() as client:
            asset_id = test._import_meshy(client, MESHY_52, "B6 candidate timeline target probe")
            # While a retarget preview candidate is open, the UI still calls
            # timeline PUT against version.value.version (the original
            # published/imported version) with selectedClip from the candidate.
            saved = client.put(
                f"/api/assets/{asset_id}/versions/v0001/timeline",
                headers=AUTH,
                json={
                    "action": "was_retarget_walk",
                    "events": [{
                        "time_seconds": 0.5,
                        "event_type": "candidate_preview_event",
                        "label": "written while candidate preview open",
                        "sound_id": None,
                        "target": {"probe": True},
                    }],
                },
            )
            fetched = client.get(
                f"/api/assets/{asset_id}/versions/v0001/timeline?action=was_retarget_walk",
                headers=AUTH,
            )
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            out = {
                "original_version_put_status": saved.status_code,
                "original_version_timeline": {
                    "source": fetched.json().get("source"),
                    "events": [
                        {"event_type": e.get("event_type"), "label": e.get("label")}
                        for e in fetched.json().get("events", [])
                    ],
                },
                "latest_version": detail.get("latest_version"),
                "versions": [v.get("version") for v in detail.get("versions", [])],
                "ui_binding": {
                    "timelineKey_uses": "version.value.version (original latest), not previewCandidateVersion",
                    "saveTimeline_targets": "/api/assets/{id}/versions/{version.value.version}/timeline",
                    "candidate_save_button_disabled": False,
                },
            }
            print(json.dumps(out, ensure_ascii=False, indent=2))
            (OUT_DIR / "candidate_timeline_target_probe.json").write_text(
                json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    finally:
        test.tearDown()


if __name__ == "__main__":
    main()
