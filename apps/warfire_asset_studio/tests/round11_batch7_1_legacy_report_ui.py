#!/usr/bin/env python3
"""Real Chrome regression: legacy mount report must show unmeasured, not zero.

The temp workspace composes a real new report, emulates an old persisted
compose_report.json by removing only the two batch-7 rotation fields, verifies
the legacy UI, then uses the UI's real 合成并验证 recovery entry to create a
new report with the fields restored. Source fixtures and user GLBs are read-only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from round11_batch7_mounts_ui import (
    API_PORT,
    APP_DIR,
    CDP,
    CDP_PORT,
    CHROME,
    NODE_BIN,
    TOKEN,
    WEB_PORT,
    api_call,
    api_get,
    fetch_json,
    import_glb,
    js,
    kill_group,
    make_turn_fixture,
    sha256,
    wait_for,
)


def evidence_text(driver: CDP) -> str:
    return str(js(driver, "document.querySelector('[data-mount-evidence]')?.innerText || ''"))


def scroll_evidence(driver: CDP) -> None:
    js(driver, "document.querySelector('[data-mount-evidence]')?.scrollIntoView({block: 'center'})")
    time.sleep(0.3)


def main() -> int:
    out_dir = Path(os.environ.get("WAS_R11_B7_1_EVIDENCE_DIR", "/tmp"))
    prefix = os.environ.get("WAS_R11_B7_1_PREFIX", "legacy_report")
    out_dir.mkdir(parents=True, exist_ok=True)
    original_fixture = APP_DIR / "resources" / "mount_fixtures" / "chariot.glb"
    original_fixture_sha = sha256(original_fixture)
    payload: dict[str, Any] = {"ok": False, "prefix": prefix, "browser_errors": [], "screenshots": {}}
    with tempfile.TemporaryDirectory(prefix="was_r11_b7_1_legacy_ui_") as temp_dir_name:
        root = Path(temp_dir_name)
        workspace = root / "workspace"
        backend = vite = chrome = None
        driver: CDP | None = None
        backend_log = vite_log = None
        try:
            backend_log = (root / "backend.log").open("w", encoding="utf-8")
            env_backend = os.environ.copy()
            env_backend.update({
                "WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace),
                "WAS_BLENDER_PATH": os.environ.get("WAS_BLENDER_PATH", "/Applications/Blender.app/Contents/MacOS/Blender"),
                "WAS_GODOT_PATH": os.environ.get("WAS_GODOT_PATH", "/Applications/Godot.app/Contents/MacOS/Godot"),
                "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT}",
            })
            backend = subprocess.Popen(
                [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
                text=True, stdout=backend_log, stderr=subprocess.STDOUT, start_new_session=True,
            )
            wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health", TOKEN).get("ok") is True, 35, "backend health")

            status, catalog, _ = api_call("POST", "/api/mounts/bootstrap-fixtures")
            assert status == 200, catalog
            base_chariot = next(item for item in catalog["mounts"] if item["mount_type"] == "chariot")
            rider = catalog["riders"][0]
            turn_fixture = make_turn_fixture(root)
            mount_id = import_glb(turn_fixture, "旧报告兼容探针战车", "chariot")
            status, body, _ = api_call("POST", "/api/mounts/profiles", {
                "asset_id": mount_id, "mount_type": "chariot", "rig_template_id": "vehicle_chassis_4",
                "root_bone": "root", "seats": base_chariot["seats"], "wheels": base_chariot["wheels"],
            })
            assert status == 200, body
            status, combo, _ = api_call("POST", "/api/mounts/combinations", {
                "name": "旧报告兼容探针", "mount_asset_id": mount_id,
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                    {"seat_id": "seat_1", "asset_id": rider["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                ],
            })
            assert status == 200, combo
            combo_id = combo["id"]
            status, created, _ = api_call("POST", f"/api/mounts/combinations/{combo_id}/compose")
            assert status == 200, created
            job_id = created["job"]["id"]

            def terminal_job() -> dict[str, Any] | None:
                _status, body, _headers = api_call("GET", f"/api/jobs/{job_id}")
                return body if body.get("state") in {"passed", "failed", "interrupted", "cancelled"} else None

            done = wait_for(terminal_job, 180, "compose finished")
            assert done["state"] == "passed", done.get("error_message")

            report_before = api_get(f"/api/mounts/combinations/{combo_id}/report")
            before_seats = report_before["seat_verification"]["seats"]
            before_fields = {sid: sorted(k for k in seat if "rotation" in k and not k.endswith("quaternion")) for sid, seat in before_seats.items()}

            vite_log = (root / "vite.log").open("w", encoding="utf-8")
            env_vite = os.environ.copy()
            env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
            env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
            vite = subprocess.Popen(
                ["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"],
                cwd=str(APP_DIR / "frontend"), env=env_vite, text=True,
                stdout=vite_log, stderr=subprocess.STDOUT, start_new_session=True,
            )
            wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 30, "vite")
            chrome = subprocess.Popen([
                CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check",
                f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={root / 'chrome'}",
                "--window-size=1440,849", f"http://127.0.0.1:{WEB_PORT}/#/model/mounts",
            ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            page = wait_for(
                lambda: next((tab for tab in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if tab.get("type") == "page"), None),
                20, "chrome page",
            )
            driver = CDP(page["webSocketDebuggerUrl"])
            driver.set_viewport(1440, 849)
            driver.wait_selector(".mounts-page", 25)
            driver.wait_selector(".combo-row", 25)
            time.sleep(1.4)
            if not js(driver, "Boolean(document.querySelector('[data-mount-evidence]'))"):
                js(driver, """(() => { const row = [...document.querySelectorAll('.combo-row')].find(r => (r.innerText || '').includes('旧报告兼容探针')); if (row) row.click(); })()""")
            wait_for(lambda: js(driver, "Boolean(document.querySelector('[data-mount-evidence]'))"), 25, "new report evidence panel")
            time.sleep(0.5)
            new_text = evidence_text(driver)
            new_shot = out_dir / f"{prefix}_new_report_evidence_1440x849.png"
            scroll_evidence(driver)
            driver.screenshot(new_shot)
            payload["screenshots"]["new_report"] = str(new_shot)

            # Emulate the pre-batch-7 persisted report schema in the isolated
            # temp workspace only; source reports and originals stay untouched.
            mutated: list[str] = []
            for path in sorted(workspace.rglob("*.json")):
                try:
                    doc = json.loads(path.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    continue
                if not isinstance(doc, dict) or not isinstance(doc.get("seat_verification"), dict):
                    continue
                changed = False
                for seat in (doc["seat_verification"].get("seats") or {}).values():
                    if isinstance(seat, dict):
                        for key in ("max_travel_rotation_deg", "hips_rotation_follow_error_deg"):
                            if key in seat:
                                seat.pop(key)
                                changed = True
                if changed:
                    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    mutated.append(str(path.relative_to(workspace)))
            assert mutated, "no persisted compose report with seat_verification found"
            report_legacy = api_get(f"/api/mounts/combinations/{combo_id}/report")
            legacy_seats = report_legacy["seat_verification"]["seats"]
            after_fields = {sid: sorted(k for k in seat if "rotation" in k and not k.endswith("quaternion")) for sid, seat in legacy_seats.items()}
            assert all("hips_rotation_follow_error_deg" not in seat and "max_travel_rotation_deg" not in seat for seat in legacy_seats.values())

            js(driver, "location.reload()")
            driver.wait_selector(".mounts-page", 25)
            driver.wait_selector(".combo-row", 25)
            wait_for(lambda: js(driver, "Boolean(document.querySelector('[data-mount-evidence]'))"), 25, "legacy report evidence panel")
            time.sleep(0.5)
            legacy_text = evidence_text(driver)
            legacy_warning = bool(js(driver, "Boolean(document.querySelector('[data-evidence-unmeasured-warning=\"true\"]'))"))
            legacy_shot = out_dir / f"{prefix}_legacy_report_evidence_1440x849.png"
            scroll_evidence(driver)
            driver.screenshot(legacy_shot)
            payload["screenshots"]["legacy_report"] = str(legacy_shot)

            # Also remove the other measurement fields that older/incomplete
            # persisted reports may lack; the UI must mark each as unmeasured
            # instead of treating missing values as measured zero/false.
            incomplete_mutated: list[str] = []
            for path in sorted(workspace.rglob("*.json")):
                try:
                    doc = json.loads(path.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    continue
                if not isinstance(doc, dict) or not isinstance(doc.get("seat_verification"), dict):
                    continue
                changed = False
                for seat in (doc["seat_verification"].get("seats") or {}).values():
                    if isinstance(seat, dict):
                        for key in ("hips_follow_error_m", "max_travel_m"):
                            if key in seat:
                                seat.pop(key)
                                changed = True
                for key in ("root_motion_channels", "root_motion_channels_removed", "duplicate_root_motion"):
                    if key in doc:
                        doc.pop(key)
                        changed = True
                if changed:
                    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    incomplete_mutated.append(str(path.relative_to(workspace)))
            assert incomplete_mutated, "no persisted compose report for incomplete-schema probe"
            js(driver, "location.reload()")
            driver.wait_selector(".mounts-page", 25)
            driver.wait_selector(".combo-row", 25)
            wait_for(lambda: js(driver, "Boolean(document.querySelector('[data-mount-evidence]'))"), 25, "incomplete report evidence panel")
            time.sleep(0.5)
            incomplete_text = evidence_text(driver)
            incomplete_warning = bool(js(driver, "Boolean(document.querySelector('[data-evidence-unmeasured-warning=\"true\"]'))"))
            incomplete_shot = out_dir / f"{prefix}_incomplete_report_evidence_1440x849.png"
            scroll_evidence(driver)
            driver.screenshot(incomplete_shot)
            payload["screenshots"]["incomplete_report"] = str(incomplete_shot)

            # Recovery entry: clicking the existing compose button must create a
            # fresh new-schema report and restore measured numeric values.
            clicked_compose = bool(driver.click_text("button", "合成并验证"))
            if clicked_compose:
                wait_for(
                    lambda: "1.73e-5°" in evidence_text(driver) and "45.00°" in evidence_text(driver) and "未测量" not in evidence_text(driver),
                    180, "resynthesized new report numbers restored",
                )
                time.sleep(0.5)
            resynth_text = evidence_text(driver)
            resynth_report = api_get(f"/api/mounts/combinations/{combo_id}/report")
            resynth_fields = {
                sid: sorted(k for k in seat if "rotation" in k and not k.endswith("quaternion"))
                for sid, seat in resynth_report["seat_verification"]["seats"].items()
            }
            resynth_shot = out_dir / f"{prefix}_resynthesized_report_evidence_1440x849.png"
            scroll_evidence(driver)
            driver.screenshot(resynth_shot)
            payload["screenshots"]["resynthesized_report"] = str(resynth_shot)

            measured_zero_legacy = (
                "转向跟随误差 0.000°" in legacy_text and "转向 0.00°" in legacy_text
            )
            labels_unmeasured = any(token in legacy_text for token in ("未测量", "旧报告", "重新合成"))
            preserved_measured = all(
                token in legacy_text for token in ("位置跟随误差 0.0000m", "残留根通道 0（已移除 6）", "wheel_L 360.0°", "wheel_R 360.0°")
            )
            incomplete_marks_unmeasured = all(
                token in incomplete_text
                for token in (
                    "位置跟随误差 未测量", "最大位移 未测量", "转向 未测量",
                    "残留根通道 未测量（已移除 未测量）", "乘员重复根位移 未测量",
                )
            ) and not any(
                token in incomplete_text
                for token in ("位置跟随误差 0.0000m", "最大位移 0.637m", "残留根通道 0", "乘员重复根位移 否")
            )
            new_numbers = "1.73e-5°" in new_text and "45.00°" in new_text
            resynth_ok = clicked_compose and all(
                "hips_rotation_follow_error_deg" in fields and "max_travel_rotation_deg" in fields
                for fields in resynth_fields.values()
            ) and "1.73e-5°" in resynth_text and "45.00°" in resynth_text
            payload.update({
                "combo_id": combo_id,
                "report_before_rotation_fields": before_fields,
                "report_after_rotation_fields": after_fields,
                "resynthesized_rotation_fields": resynth_fields,
                "mutated_report_files": mutated,
                "new_report_evidence_text": new_text,
                "legacy_evidence_text": legacy_text,
                "incomplete_evidence_text": incomplete_text,
                "resynthesized_evidence_text": resynth_text,
                "legacy_warning_attribute": legacy_warning,
                "incomplete_warning_attribute": incomplete_warning,
                "ui_displays_measured_zero_for_missing_fields": measured_zero_legacy,
                "ui_labels_legacy_missing_as_unmeasured": labels_unmeasured,
                "legacy_preserves_measured_fields": preserved_measured,
                "ui_marks_missing_other_fields_unmeasured": incomplete_marks_unmeasured,
                "new_report_numbers_ok": new_numbers,
                "compose_recovery_clicked": clicked_compose,
                "resynthesized_report_restored": resynth_ok,
                "browser_errors": driver.errors,
                "fixture_sha_unchanged": sha256(original_fixture) == original_fixture_sha,
            })
            payload["ok"] = bool(
                not measured_zero_legacy
                and labels_unmeasured
                and preserved_measured
                and incomplete_marks_unmeasured
                and new_numbers
                and resynth_ok
                and not driver.errors
                and payload["fixture_sha_unchanged"]
            )
        finally:
            if driver:
                driver.close()
            kill_group(chrome)
            kill_group(vite)
            kill_group(backend)
            if backend_log:
                backend_log.close()
            if vite_log:
                vite_log.close()
    json_path = out_dir / f"{prefix}_legacy_report_ui.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tag = "ROUND11_BATCH7_1_LEGACY_UI_OK" if payload["ok"] else "ROUND11_BATCH7_1_LEGACY_UI_FAILED"
    print(tag + " " + json.dumps(payload, ensure_ascii=False))
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
