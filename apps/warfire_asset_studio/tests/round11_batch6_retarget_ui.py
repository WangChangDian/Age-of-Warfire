#!/usr/bin/env python3
"""Real Chrome validation for R11 batch 6 heterogeneous skeleton retarget preview."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
MESHY_52 = REPO / "WarfireAssetStudio" / "测试GLB模型" / "古埃及" / "士兵" / "Meshy_AI_textured_mesh_20261228_animate.glb"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch6-retarget-ui-token"
API_PORT = int(os.environ.get("WAS_R11_B6_UI_API_PORT", "8801"))
WEB_PORT = int(os.environ.get("WAS_R11_B6_UI_WEB_PORT", "1451"))
CDP_PORT = int(os.environ.get("WAS_R11_B6_UI_CDP_PORT", "9351"))
SCREEN_DIR = Path(os.environ.get("WAS_R11_B6_SCREEN_DIR", "/tmp"))
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def api_request(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
    headers = dict(AUTH)
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(f"http://127.0.0.1:{API_PORT}{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def api_get(path: str) -> Any:
    return api_request("GET", path)


def import_glb(path: Path, name: str, kind: str = "unit") -> str:
    query = urllib.parse.urlencode({"filename": path.name, "name": name, "kind": kind})
    headers = dict(AUTH)
    headers["Content-Type"] = "application/octet-stream"
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}/api/assets/import?{query}", data=path.read_bytes(), method="POST", headers=headers,
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return str(json.loads(response.read().decode("utf-8"))["asset"]["id"])


def write_missing_bone_variant(source: Path, out: Path) -> Path:
    raw = source.read_bytes()
    magic, version, _total, json_len, json_type = struct.unpack_from("<4sIII4s", raw, 0)
    assert magic == b"glTF" and version == 2 and json_type == b"JSON"
    doc = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    for node in doc.get("nodes", []):
        if node.get("name") == "mixamorig:LeftForeArm":
            node["name"] = "mixamorig:LeftForeArmRemoved"
    binary = raw[20 + json_len :]
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    total = 12 + 8 + len(encoded) + len(binary)
    out.write_bytes(struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(encoded), b"JSON") + encoded + binary)
    return out


def js(driver: CDP, expression: str) -> Any:
    return driver.js(expression, await_promise=False)


def open_route(driver: CDP, route: str, asset_id: str) -> None:
    script = (
        "(() => { localStorage.setItem('was-selected-asset', " + json.dumps(asset_id) + ");"
        " localStorage.setItem('was-open-assets', JSON.stringify(" + json.dumps([asset_id]) + "));"
        " location.hash = " + json.dumps(route) + "; location.reload(); })()"
    )
    js(driver, script)


def element_text(driver: CDP, selector: str) -> str:
    return str(js(driver, "document.querySelector(" + json.dumps(selector) + ")?.innerText || ''"))


def panel_diag(driver: CDP) -> dict[str, str]:
    return js(driver, """(() => {
      const el = document.querySelector('[data-retarget-panel]');
      const page = document.querySelector('.animation-page');
      return {
        ...(el ? el.dataset : {}),
        activeClip: page?.dataset.activeClip || '',
        previewCandidate: page?.dataset.previewCandidate || '',
        mappingStatePage: page?.dataset.retargetMappingState || '',
        statusPage: page?.dataset.retargetStatus || '',
        timelineReadonly: page?.dataset.timelineReadonly || '',
        timelineVersion: page?.dataset.timelineVersion || '',
      };
    })()""") or {}


def viewer_diag(driver: CDP) -> dict[str, str]:
    return js(driver, """(() => {
      const el = document.querySelector('.glb-viewer');
      return el ? {...el.dataset} : {};
    })()""") or {}


def clip_names(driver: CDP) -> list[str]:
    return list(js(driver, "[...document.querySelectorAll('.action-row')].map(r => r.querySelector('.action-copy small.mono')?.textContent || r.textContent || '')") or [])


def main() -> int:
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    original_sha = sha256(MESHY_52)
    with tempfile.TemporaryDirectory(prefix="was_r11_b6_retarget_ui_") as temp_dir_name:
        root = Path(temp_dir_name)
        workspace = root / "workspace"
        positive = root / "meshy52_isolated.glb"
        shutil.copy2(MESHY_52, positive)
        negative = write_missing_bone_variant(MESHY_52, root / "meshy52_missing_forearm.glb")
        backend = vite = chrome = None
        driver: CDP | None = None
        try:
            env_backend = os.environ.copy()
            env_backend.update({
                "WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace),
                "WAS_BLENDER_PATH": BLENDER, "WAS_GODOT_PATH": GODOT,
                "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT}",
            })
            backend_log = (root / "backend.log").open("w", encoding="utf-8")
            backend = subprocess.Popen(
                [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
                text=True, stdout=backend_log, stderr=subprocess.STDOUT, start_new_session=True,
            )
            wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health", TOKEN).get("ok") is True, 30, "backend health")

            asset_id = import_glb(positive, "R11 B6 Chrome 52 骨正例")
            blocked_asset_id = import_glb(negative, "R11 B6 Chrome 缺前臂负例")

            env_vite = os.environ.copy()
            env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
            env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
            vite_log = (root / "vite.log").open("w", encoding="utf-8")
            vite = subprocess.Popen(
                ["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"],
                cwd=str(APP_DIR / "frontend"), env=env_vite, text=True,
                stdout=vite_log, stderr=subprocess.STDOUT, start_new_session=True,
            )
            wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 30, "vite")
            chrome = subprocess.Popen([
                CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check",
                f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={root / 'chrome'}",
                "--window-size=1440,849", f"http://127.0.0.1:{WEB_PORT}/#/library",
            ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            page = wait_for(
                lambda: next((tab for tab in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if tab.get("type") == "page"), None),
                20, "chrome page",
            )
            driver = CDP(page["webSocketDebuggerUrl"])
            driver.set_viewport(1440, 849)
            wait_for(lambda: js(driver, "innerWidth === 1440 && innerHeight === 849"), 10, "1440x849 viewport")
            driver.wait_selector(".app-shell", 25)

            # ---------- positive: 52-bone mapping panel -> save -> retarget preview -> Three.js playback ----------
            open_route(driver, "#/animation", asset_id)
            driver.wait_selector(".animation-page", 25)
            driver.wait_selector("[data-retarget-panel]", 25)
            wait_for(lambda: panel_diag(driver).get("retargetStatus") == "mapped", 25, "retarget panel mapped")
            diag = panel_diag(driver)
            assert diag.get("retargetMapped") == "18", diag
            assert diag.get("retargetTotal") == "18", diag
            assert diag.get("retargetMappingState") == "missing", diag
            summary = element_text(driver, "[data-retarget-summary]")
            assert "18/18" in summary and "34" in summary, summary
            correction_text = element_text(driver, "[data-retarget-correction]")
            assert "1.9" in correction_text and "0.947" in correction_text and "rest-delta-conjugation-v1" in correction_text, correction_text
            unmapped_text = element_text(driver, "[data-retarget-unmapped]")
            assert "34" in unmapped_text and "finger" in unmapped_text, unmapped_text
            initial_clips = clip_names(driver)
            assert any("Running" in c or "跑步" in c for c in initial_clips), initial_clips
            assert any("Walking" in c or "行走" in c for c in initial_clips), initial_clips
            assert not js(driver, "!!document.querySelector('[data-retarget-preview-action=\"walk\"]')"), "preview button must be hidden before mapping saved"
            js(driver, "document.querySelector('[data-retarget-panel]')?.scrollIntoView({block: 'center'})")
            time.sleep(0.3)
            driver.screenshot(SCREEN_DIR / "was_round11_batch6_mapping_missing_1440x849.png")

            assert js(driver, "(() => { const b = document.querySelector('[data-retarget-save]'); if (!b || b.disabled) return false; b.click(); return true; })()"), "save mapping button not clickable"
            wait_for(lambda: panel_diag(driver).get("retargetMappingState") == "current", 30, "mapping saved -> current")
            wait_for(lambda: js(driver, "!!document.querySelector('[data-retarget-preview-action=\"walk\"]')"), 15, "preview buttons appear")
            saved_status = api_get(f"/api/assets/{asset_id}/retarget")
            assert saved_status["mapping_state"] == "current" and saved_status["record"]["revision"] == 1, saved_status.get("record")
            saved_analysis = saved_status["analysis"]
            assert saved_analysis["mapped_count"] == 18 and saved_analysis["unmapped_count"] == 34, saved_analysis

            assert js(driver, "(() => { const b = document.querySelector('[data-retarget-preview-action=\"walk\"]'); if (!b || b.disabled) return false; b.click(); return true; })()"), "walk preview button not clickable"
            wait_for(lambda: bool(js(driver, "!!document.querySelector('[data-retarget-candidate-panel]')")), 150, "retarget preview candidate created")
            candidate_meta = panel_diag(driver)
            candidate_version = candidate_meta.get("retargetCandidate")
            assert candidate_version and candidate_meta.get("retargetCandidateState") == "candidate", candidate_meta
            # The UI auto-opens the candidate in the real Three.js viewer.
            wait_for(lambda: panel_diag(driver).get("previewCandidate") == candidate_version, 40, "candidate loaded in viewer")
            wait_for(lambda: str(viewer_diag(driver).get("animationClip", "")).startswith("was_retarget_"), 60, "retargeted clip playing in Three.js viewer")
            clip = str(viewer_diag(driver).get("animationClip", ""))
            assert clip == "was_retarget_walk", clip
            # Real-time playback in the Three.js mixer: poll a few frames (headless rAF is
            # driven while the CDP session is active) and require the playhead to advance.
            time_samples: list[float] = []
            lifecycle_samples: list[str] = []
            clip_samples: list[str] = []
            sample_b: dict[str, str] = {}
            for _ in range(8):
                sample_b = viewer_diag(driver)
                time_samples.append(float(sample_b.get("animationTime") or 0.0))
                lifecycle_samples.append(str(sample_b.get("lifecycle") or ""))
                clip_samples.append(str(sample_b.get("animationClip") or ""))
                time.sleep(0.25)
            time_a = time_samples[0]
            time_b = time_samples[-1]
            assert len(set(time_samples)) >= 3, time_samples
            assert max(time_samples) > 0.2, time_samples
            assert set(clip_samples) == {"was_retarget_walk"}, clip_samples
            assert "running" in lifecycle_samples, lifecycle_samples
            assert float(sample_b.get("animationNonRootRotationDeg") or 0.0) > 0.5, sample_b
            # Corrected geometry is really evaluated by the Three.js scene graph.
            viewer_world_height = float(sample_b.get("modelWorldHeight") or 0.0)
            viewer_root_world_y = float(sample_b.get("animationRootWorldY") or 0.0)
            assert 1.78 <= viewer_world_height <= 1.82, sample_b
            assert abs(viewer_root_world_y - 0.907031) <= 0.01, sample_b
            correction_applied_text = element_text(driver, "[data-retarget-correction-applied]")
            assert "WAS_RetargetCorrection" in correction_applied_text and "0.947" in correction_applied_text, correction_applied_text
            assert "1.79" in correction_applied_text and "0.907" in correction_applied_text, correction_applied_text
            candidate_clips = clip_names(driver)
            assert any("Running" in c or "跑步" in c for c in candidate_clips), candidate_clips
            assert any("Walking" in c or "行走" in c for c in candidate_clips), candidate_clips
            assert any("was_retarget_walk" in c for c in candidate_clips), candidate_clips
            notice = element_text(driver, "[data-retarget-notice]")
            assert "未发布" in notice, notice
            js(driver, "window.scrollTo(0, 0)")
            time.sleep(0.2)
            driver.screenshot(SCREEN_DIR / "was_round11_batch6_candidate_play_walk_1440x849.png")

            detail = api_get(f"/api/assets/{asset_id}")
            assert detail["latest_version"] == "v0001", detail["latest_version"]
            row = next(v for v in detail["versions"] if v["version"] == candidate_version)
            assert row["state"] == "candidate" and row["operation"] == "retarget_preview", row["state"]
            retarget = row["manifest"]["retarget"]
            assert retarget["validation"]["ok"] and retarget["preservation"]["ok"]
            assert set(retarget["godot_deformation"]) == {"Running", "Walking", "was_retarget_walk"}, retarget["godot_deformation"].keys()
            assert retarget["preview_actions"] == ["was_retarget_walk"]
            assert all(item["passed"] for item in retarget["godot_deformation"].values())
            assert not (workspace / "published" / asset_id / "current.json").exists()

            # Candidate preview timeline is strictly read-only: no event controls, no save, and the
            # candidate-only clip cannot be written into the original v0001 timeline via the API.
            page_during_candidate = panel_diag(driver)
            assert page_during_candidate.get("timelineReadonly") == "true", page_during_candidate
            assert page_during_candidate.get("timelineVersion") == "", page_during_candidate
            assert js(driver, "document.querySelector('[data-save-timeline]')?.disabled === true"), "save timeline must be disabled during candidate preview"
            assert js(driver, "document.querySelector('.event-heading button[data-candidate-disabled]')?.disabled === true"), "add event must be disabled during candidate preview"
            notice_text = element_text(driver, "[data-candidate-timeline-notice]")
            assert "候选预览只读" in notice_text and "未发布" in notice_text, notice_text
            orig_timeline_before = api_get(f"/api/assets/{asset_id}/versions/v0001/timeline?action=was_retarget_walk")
            assert orig_timeline_before.get("events") == [] and orig_timeline_before.get("revision") == 0, orig_timeline_before
            try:
                api_request("PUT", f"/api/assets/{asset_id}/versions/v0001/timeline", {
                    "action": "was_retarget_walk",
                    "events": [{"time_seconds": 0.5, "event_type": "candidate_preview_event", "label": "x"}],
                })
                raise AssertionError("PUT candidate-only clip on original version unexpectedly succeeded")
            except urllib.error.HTTPError as exc:
                assert exc.code == 409, exc.code
                body = json.loads(exc.read().decode("utf-8"))
                assert body["detail"]["code"] == "timeline_action_not_found", body
            orig_timeline_after = api_get(f"/api/assets/{asset_id}/versions/v0001/timeline?action=was_retarget_walk")
            assert orig_timeline_after.get("events") == [] and orig_timeline_after.get("revision") == 0, orig_timeline_after

            # Exit candidate preview: original clips stay playable on the published/import version.
            assert js(driver, "(() => { const b = document.querySelector('[data-retarget-keep-original]'); if (!b) return false; b.click(); return true; })()"), "keep original button missing"
            wait_for(lambda: panel_diag(driver).get("previewCandidate") == "", 20, "candidate preview closed")
            wait_for(lambda: not any("was_retarget_" in c for c in clip_names(driver)), 20, "original clips only after exit")
            assert js(driver, """(() => {
              const row = [...document.querySelectorAll('.action-row')].find(r => (r.textContent || '').includes('Walking'));
              const button = row?.querySelector('.action-play');
              if (!button) return false; button.click(); return true;
            })()"""), "original Walking clip play button missing"
            wait_for(lambda: viewer_diag(driver).get("animationClip") == "Walking", 25, "original Walking selected after exit")
            # Selecting a different clip resets play state; press the timeline play toggle to really play it.
            assert js(driver, "(() => { const b = document.querySelector('.timeline-play'); if (!b || b.disabled) return false; b.click(); return true; })()"), "timeline play toggle not clickable"
            original_times: list[float] = []
            for _ in range(8):
                original_times.append(float(viewer_diag(driver).get("animationTime") or 0.0))
                time.sleep(0.25)
            assert len(set(original_times)) >= 3, original_times
            assert max(original_times) > 0.2, original_times
            js(driver, "document.querySelector('.timeline-play')?.click()")
            # Exiting the candidate restores normal editing for the original version timeline.
            wait_for(lambda: panel_diag(driver).get("timelineReadonly") == "false", 15, "timeline editing restored after exit")
            assert panel_diag(driver).get("timelineVersion") == "v0001", panel_diag(driver)
            wait_for(lambda: js(driver, "document.querySelector('[data-save-timeline]')?.disabled === false"), 15, "save timeline enabled after exit")
            assert js(driver, "(() => { const b = document.querySelector('.event-heading button'); if (!b || b.disabled) return false; b.click(); return true; })()"), "add event button not clickable after exiting candidate"
            wait_for(lambda: js(driver, "document.querySelectorAll('.event-item').length >= 1"), 10, "event draft added after exit")
            assert js(driver, "(() => { const b = document.querySelector('[data-save-timeline]'); if (!b || b.disabled) return false; b.click(); return true; })()"), "save timeline not clickable after exit"
            wait_for(lambda: len((api_get(f"/api/assets/{asset_id}/versions/v0001/timeline?action=Walking") or {}).get("events") or []) >= 1, 25, "timeline event saved to original version after exit")
            saved_walking_timeline = api_get(f"/api/assets/{asset_id}/versions/v0001/timeline?action=Walking")
            assert saved_walking_timeline.get("source") == "stored" and saved_walking_timeline.get("revision") == 1, saved_walking_timeline
            assert [e.get("event_type") for e in saved_walking_timeline.get("events") or []] == ["event"], saved_walking_timeline
            # Candidate-only clip on the original version is still untouched (no events, revision 0).
            untouched = api_get(f"/api/assets/{asset_id}/versions/v0001/timeline?action=was_retarget_walk")
            assert untouched.get("events") == [] and untouched.get("revision") == 0, untouched

            # ---------- negative: missing key bone -> blocked panel, standard actions disabled, originals playable ----------
            open_route(driver, "#/animation", blocked_asset_id)
            driver.wait_selector("[data-retarget-panel]", 25)
            wait_for(lambda: panel_diag(driver).get("retargetStatus") == "blocked", 25, "blocked retarget panel")
            blocked_diag = panel_diag(driver)
            assert blocked_diag.get("retargetMappingState") == "blocked", blocked_diag
            blockers = js(driver, """[...document.querySelectorAll('[data-retarget-blocker]')].map(li => ({role: li.dataset.role, status: li.dataset.status, text: li.innerText}))""") or []
            assert any(item["role"] == "forearm.L" and "missing" in str(item["status"]) for item in blockers), blockers
            assert any("缺少核心角色" in str(item["text"]) for item in blockers), blockers
            blocked_summary = element_text(driver, "[data-retarget-blocked-summary]")
            assert "无法自动适配" in blocked_summary and "保留原动作" in blocked_summary, blocked_summary
            assert not js(driver, "!!document.querySelector('[data-retarget-preview-action]')"), "blocked skeleton must not expose preview buttons"
            assert not js(driver, "!!document.querySelector('[data-retarget-candidate-panel]')"), "blocked skeleton must not have a candidate"
            disabled_inputs = js(driver, "[...document.querySelectorAll('.template-option input')].map(i => i.disabled)") or []
            assert disabled_inputs and all(disabled_inputs), disabled_inputs
            blocked_clips = clip_names(driver)
            assert any("Running" in c or "跑步" in c for c in blocked_clips), blocked_clips
            assert any("Walking" in c or "行走" in c for c in blocked_clips), blocked_clips
            assert js(driver, """(() => {
              const row = [...document.querySelectorAll('.action-row')].find(r => (r.textContent || '').includes('Walking'));
              const button = row?.querySelector('.action-play');
              if (!button) return false; button.click(); return true;
            })()"""), "blocked asset original Walking play button missing"
            wait_for(lambda: viewer_diag(driver).get("animationClip") == "Walking", 25, "blocked asset original clip selected")
            assert js(driver, "(() => { const b = document.querySelector('.timeline-play'); if (!b || b.disabled) return false; b.click(); return true; })()"), "blocked asset timeline play toggle unavailable"
            blocked_times: list[float] = []
            for _ in range(6):
                blocked_times.append(float(viewer_diag(driver).get("animationTime") or 0.0))
                time.sleep(0.25)
            assert len(set(blocked_times)) >= 3, blocked_times
            assert max(blocked_times) > 0.2, blocked_times
            js(driver, "document.querySelector('.timeline-play')?.click()")
            js(driver, "document.querySelector('[data-retarget-panel]')?.scrollIntoView({block: 'center'})")
            time.sleep(0.3)
            driver.screenshot(SCREEN_DIR / "was_round11_batch6_blocked_missing_forearm_1440x849.png")
            blocked_detail = api_get(f"/api/assets/{blocked_asset_id}")
            assert sorted(v["version"] for v in blocked_detail["versions"]) == ["v0001"], blocked_detail["versions"]
            assert not (workspace / "published" / blocked_asset_id / "current.json").exists()
            blocked_jobs = [j for j in api_get(f"/api/jobs?asset_id={blocked_asset_id}") if j.get("type") == "retarget_preview"]
            assert blocked_jobs == [], blocked_jobs

            # 480px responsive + light theme capture of the retarget panel.
            open_route(driver, "#/animation", asset_id)
            driver.wait_selector("[data-retarget-panel]", 25)
            wait_for(lambda: panel_diag(driver).get("retargetStatus") == "mapped", 25, "retarget panel remounted")
            driver.set_viewport(480, 849)
            wait_for(lambda: js(driver, "innerWidth === 480"), 10, "480 viewport")
            time.sleep(0.3)
            assert js(driver, "document.documentElement.scrollWidth <= innerWidth + 2"), "480 horizontal overflow"
            js(driver, "document.querySelector('[data-retarget-panel]')?.scrollIntoView({block: 'start'})")
            time.sleep(0.3)
            driver.screenshot(SCREEN_DIR / "was_round11_batch6_retarget_panel_480x849.png")
            js(driver, "document.documentElement.dataset.theme = 'light'")
            time.sleep(0.25)
            driver.screenshot(SCREEN_DIR / "was_round11_batch6_retarget_panel_480x849_light.png")
            js(driver, "document.documentElement.dataset.theme = 'dark'")
            driver.set_viewport(1440, 849)
            wait_for(lambda: js(driver, "innerWidth === 1440"), 10, "restore 1440")

            assert sha256(MESHY_52) == original_sha
            assert sha256(positive) == original_sha
            assert not driver.errors, driver.errors
            print("ROUND11_BATCH6_RETARGET_UI_OK " + json.dumps({
                "asset_id": asset_id,
                "blind_asset_id": blocked_asset_id,
                "candidate_version": candidate_version,
                "latest_version": detail["latest_version"],
                "candidate_state": row["state"],
                "preview_actions": retarget["preview_actions"],
                "original_actions": retarget["original_actions"],
                "godot_deformation": retarget["godot_deformation"],
                "correction": retarget["correction"],
                "mapped": saved_analysis["mapped_count"],
                "unmapped": saved_analysis["unmapped_count"],
                "viewer_clip": clip,
                "viewer_time_samples": time_samples,
                "viewer_lifecycle": lifecycle_samples[-1],
                "viewer_model_world_height": viewer_world_height,
                "viewer_root_world_y": viewer_root_world_y,
                "candidate_timeline_readonly": page_during_candidate.get("timelineReadonly"),
                "candidate_timeline_notice": notice_text,
                "original_was_retarget_timeline_after": untouched,
                "original_walking_timeline_after_edit": saved_walking_timeline,
                "correction_applied_text": correction_applied_text,
                "correction_applied": retarget.get("correction_applied"),
                "godot_geometry": retarget.get("godot_geometry"),
                "original_walking_time_samples": original_times,
                "blocked_original_time_samples": blocked_times,
                "non_root_rotation_deg": sample_b.get("animationNonRootRotationDeg"),
                "blocked_roles": [item["role"] for item in blockers],
                "original_fixture_sha256": original_sha,
                "screenshots": sorted(str(path) for path in SCREEN_DIR.glob("was_round11_batch6_*.png")),
            }, ensure_ascii=False))
            return 0
        finally:
            if driver:
                driver.close()
            kill_group(chrome)
            kill_group(vite)
            kill_group(backend)


if __name__ == "__main__":
    raise SystemExit(main())

