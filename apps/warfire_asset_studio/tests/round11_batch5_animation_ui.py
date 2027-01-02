#!/usr/bin/env python3
"""Real Chrome validation for R11 batch 5 action library / preview / switch flow."""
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
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
MANNEQUIN_RIG = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch5-animation-ui-token"
API_PORT = int(os.environ.get("WAS_R11_B5_UI_API_PORT", "8799"))
WEB_PORT = int(os.environ.get("WAS_R11_B5_UI_WEB_PORT", "1449"))
CDP_PORT = int(os.environ.get("WAS_R11_B5_UI_CDP_PORT", "9349"))
SCREEN_DIR = Path(os.environ.get("WAS_R11_B5_SCREEN_DIR", "/tmp"))
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def api_request(method: str, path: str, payload: dict[str, Any] | None = None, *, raw: bytes | None = None) -> Any:
    headers = dict(AUTH)
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if raw is not None:
        data = raw
        headers["Content-Type"] = "application/octet-stream"
    request = urllib.request.Request(f"http://127.0.0.1:{API_PORT}{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def api_get(path: str) -> Any:
    return api_request("GET", path)


def wait_api_job(job_id: str, timeout: float = 240.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        last = api_get(f"/api/jobs/{job_id}")
        if last.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
            return last
        time.sleep(0.2)
    raise AssertionError(f"job timeout: {job_id} last={last}")


def import_glb(path: Path, name: str, kind: str = "unit") -> str:
    query = urllib.parse.urlencode({"filename": path.name, "name": name, "kind": kind})
    return str(api_request("POST", f"/api/assets/import?{query}", raw=path.read_bytes())["asset"]["id"])


def confirm_candidate_if_needed(asset_id: str, version: str, job: dict[str, Any]) -> None:
    detail = api_get(f"/api/assets/{asset_id}")
    row = next((item for item in detail.get("versions", []) if item.get("version") == version), {})
    if row.get("state") == "candidate" or bool((job.get("result") or {}).get("candidate")):
        api_request(
            "POST", f"/api/assets/{asset_id}/versions/{version}/confirm",
            {"actor": "round11-batch5-ui", "reason": "确认临时夹具 rest record 后继续集成验证"},
        )


def run_rig_job(asset_id: str) -> str:
    created = api_request(
        "POST", "/api/jobs",
        {"type": "rig", "asset_id": asset_id, "params": {"source_version": "v0001", "template_id": "standard_humanoid_18"}},
    )
    done = wait_api_job(str(created["id"]), timeout=240)
    assert done.get("state") == "passed", done
    version = str(done["result"]["version"])
    confirm_candidate_if_needed(asset_id, version, done)
    return version


def append_manual_clip(raw: bytes, name: str = "manual_wave") -> bytes:
    magic, version, _total, json_len, json_type = struct.unpack_from("<4sIII4s", raw, 0)
    assert magic == b"glTF" and version == 2 and json_type == b"JSON"
    doc = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    binary = raw[20 + json_len :]
    manual = copy.deepcopy(doc["animations"][0])
    manual["name"] = name
    doc["animations"].append(manual)
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    total = 12 + 8 + len(encoded) + len(binary)
    return struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(encoded), b"JSON") + encoded + binary


def build_root_motion_fixture(output: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="was_b5_rootmotion_script_") as temp_dir:
        script_path = Path(temp_dir) / "build_root_motion.py"
        script_path.write_text(
            """import sys, bpy
args = sys.argv[sys.argv.index('--') + 1:]
source, output = args[0], args[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 12
bpy.ops.import_scene.gltf(filepath=source)
arm = next(obj for obj in scene.objects if obj.type == 'ARMATURE')
base = bpy.data.actions.get('elbow_test')
action = base.copy()
action.name = 'root_motion_test'
action.use_fake_user = True
ad = arm.animation_data
ad.action = action
if hasattr(ad, 'action_slot') and len(action.slots):
    ad.action_slot = action.slots[0]
hips = arm.pose.bones['hips']
hips.rotation_mode = 'QUATERNION'
for frame, location in ((0, (0.0, 0.0, 0.0)), (6, (1.0, 0.0, 0.0)), (12, (0.0, 0.0, 0.0))):
    scene.frame_set(frame)
    hips.location = location
    hips.keyframe_insert(data_path='location', frame=frame)
scene.frame_set(0)
bpy.ops.export_scene.gltf(
    filepath=output, export_format='GLB', export_skins=True, export_animations=True,
    export_animation_mode='ACTIONS', export_nla_strips=True, export_normals=True,
    export_materials='EXPORT', export_extras=True,
)
""",
            encoding="utf-8",
        )
        proc = subprocess.run(
            [BLENDER, "--background", "--factory-startup", "--python", str(script_path), "--", str(MANNEQUIN_RIG), str(output)],
            text=True, capture_output=True, timeout=180,
        )
        assert proc.returncode == 0, (proc.stderr[-2000:], proc.stdout[-1000:])


def js(driver: CDP, expression: str) -> Any:
    return driver.js(expression, await_promise=False)


def open_route(driver: CDP, route: str, asset_id: str) -> None:
    script = f"""(() => {{
      localStorage.setItem('was-selected-asset', {json.dumps(asset_id)});
      localStorage.setItem('was-open-assets', JSON.stringify({json.dumps([asset_id])}));
      location.hash = {json.dumps(route)};
      location.reload();
    }})()"""
    js(driver, script)


def element_text(driver: CDP, selector: str) -> str:
    return str(js(driver, f"document.querySelector({json.dumps(selector)})?.innerText || ''"))


def click_text(driver: CDP, selector: str, text: str) -> bool:
    script = f"""(() => {{
      const nodes = [...document.querySelectorAll({json.dumps(selector)})];
      const node = nodes.find(n => (n.textContent || '').includes({json.dumps(text)}) && !n.disabled);
      if (!node) return false;
      node.click();
      return true;
    }})()"""
    return bool(js(driver, script))


def viewer_diag(driver: CDP) -> dict[str, str]:
    return js(driver, """(() => {
      const el = document.querySelector('.glb-viewer');
      return el ? {...el.dataset} : {};
    })()""") or {}


def main() -> int:
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    original_sha = sha256(MANNEQUIN_RIG)
    with tempfile.TemporaryDirectory(prefix="was_r11_b5_animation_ui_") as temp_dir_name:
        root = Path(temp_dir_name)
        workspace = root / "workspace"
        manual_variant = root / "mannequin_manual_wave.glb"
        manual_variant.write_bytes(append_manual_clip(MANNEQUIN_RIG.read_bytes()))
        manual_sha = sha256(manual_variant)
        root_motion_glb = root / "mannequin_root_motion.glb"
        build_root_motion_fixture(root_motion_glb)
        root_motion_sha = sha256(root_motion_glb)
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

            # Asset A: preserved existing/manual clips + equipment + 5 action library entries.
            asset_id = import_glb(manual_variant, "R11 Batch5 动作闭环")
            rig_version = run_rig_job(asset_id)
            rig_detail = api_get(f"/api/assets/{asset_id}")
            rig_row = next(item for item in rig_detail["versions"] if item["version"] == rig_version)
            assert {"elbow_test", "manual_wave"} <= set((rig_row.get("inspection") or {}).get("animations", {}).get("names") or []), rig_row.get("inspection")
            for action, event in (
                ("elbow_test", {"time_seconds": 0.5, "event_type": "handwritten_peak", "label": "手写肘测事件", "sound_id": None, "target": {"marker": "elbow"}}),
                ("manual_wave", {"time_seconds": 0.25, "event_type": "handwritten_wave", "label": "手工片段事件", "sound_id": None, "target": {"marker": "wave"}}),
            ):
                api_request("PUT", f"/api/assets/{asset_id}/versions/{rig_version}/timeline", {"action": action, "events": [event]})
            equip_items = [
                {"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}},
                {"slot": "hand.L", "equipment_id": "equipment.bronze_shield", "correction": {}},
                {"slot": "sheath.R", "equipment_id": "equipment.roman_sword", "correction": {}},
            ]
            equip_job = wait_api_job(str(api_request(
                "POST", "/api/jobs",
                {"type": "equip", "asset_id": asset_id, "params": {"source_version": rig_version, "items": equip_items}},
            )["id"]), timeout=240)
            assert equip_job.get("state") == "passed", equip_job
            equip_version = str(equip_job["result"]["version"])
            for action in ("elbow_test", "manual_wave"):
                timeline = api_get(f"/api/assets/{asset_id}/versions/{equip_version}/timeline?action={action}")
                assert timeline.get("source") == "stored", (action, timeline)

            # Asset B: controlled real root-motion fixture for in-place preview.
            root_asset_id = import_glb(root_motion_glb, "R11 Batch5 原地预览")
            root_rig_version = run_rig_job(root_asset_id)
            root_detail = api_get(f"/api/assets/{root_asset_id}")
            root_row = next(item for item in root_detail["versions"] if item["version"] == root_rig_version)
            assert "root_motion_test" in ((root_row.get("inspection") or {}).get("animations", {}).get("names") or []), root_row.get("inspection")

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

            open_route(driver, "#/animation", asset_id)
            driver.wait_selector(".animation-page", 25)
            driver.wait_selector(".template-option", 25, count=12)
            driver.wait_selector(".animation-stage canvas", 25)
            wait_for(lambda: js(driver, "document.querySelectorAll('.action-row').length >= 2"), 20, "existing clips listed")
            wait_for(lambda: "基础/占位" in element_text(driver, "[data-action-quality-note]"), 15, "action quality note")
            assert "不是正式战斗动作" in element_text(driver, "[data-action-quality-note]")
            assert js(driver, "document.querySelector('[data-setting=\"two-handed-constraint\"]')?.dataset.supported") == "false"
            assert js(driver, "document.querySelector('[data-setting=\"two-handed-constraint\"] .toggle')?.disabled") is True
            two_handed_reason = element_text(driver, "[data-two-handed-reason]")
            assert "双手" in two_handed_reason and "拒绝" in two_handed_reason, two_handed_reason
            # elbow_test has no root translation: in-place control must be disabled with explanation.
            wait_for(lambda: "没有根骨骼水平位移" in element_text(driver, "[data-in-place-note]"), 15, "in-place unavailable for elbow_test")
            assert js(driver, "document.querySelector('.animation-page')?.dataset.inPlaceAvailable") == "false"
            assert js(driver, "document.querySelector('[data-setting=\"in-place-preview\"] .toggle')?.disabled") is True
            assert "没有根骨骼水平位移" in element_text(driver, "[data-in-place-note]")

            template_ids = sorted(js(driver, "[...document.querySelectorAll('.template-option')].map(n => n.dataset.templateId)") or [])
            assert template_ids == sorted(["elbow_test", "idle", "walk", "attack", "block", "draw_weapon", "run", "ranged_attack", "hit", "death", "gather", "build"]), template_ids
            # Template rows render from the action library before the asset's
            # authoritative precondition bundle arrives; until then the checkbox is
            # (correctly) disabled with "正在读取服务端前置条件".  Wait for that
            # response so the selection clicks never race the network.
            wait_for(
                lambda: js(driver, "(() => { const input = document.querySelector('[data-template-id=\"idle\"] input'); return !!input && input.disabled === false; })()"),
                20, "served action preconditions loaded for selection",
            )
            chosen = ["idle", "walk", "attack", "block", "draw_weapon"]
            for index, action_id in enumerate(chosen):
                clicked = js(driver, f"""(() => {{
                  const input = document.querySelector('[data-template-id="{action_id}"] input');
                  if (!input || input.disabled) return false;
                  if (!input.checked) input.click();
                  return true;
                }})()""")
                assert clicked is True, action_id
                wait_for(
                    lambda: js(driver, "[...document.querySelectorAll('.template-option input:checked')].length") == index + 1,
                    5, f"selected {index + 1} actions",
                )
            wait_for(lambda: js(driver, "document.querySelector('.animation-page')?.dataset.selectedActionCount") == "5", 10, "5 actions selected")
            wait_for(lambda: "添加选中的 5 个动作" in element_text(driver, ".action-footer .btn-primary"), 10, "apply 5 button")
            driver.screenshot(SCREEN_DIR / "was_round11_batch5_actions_selected_1440x849.png")

            # Preview another existing clip while the selected set stays unchanged.
            assert js(driver, """(() => {
              const row = [...document.querySelectorAll('.action-row')].find(r => (r.textContent || '').includes('elbow_test'));
              const button = row?.querySelector('.action-play');
              if (!button) return false; button.click(); return true;
            })()"""), "elbow_test preview button missing"
            wait_for(lambda: (js(driver, "document.querySelector('.animation-viewer-head .badge')?.textContent || ''").strip() == "elbow_test"), 15, "elbow_test preview selected")
            assert js(driver, "document.querySelector('.animation-page')?.dataset.selectedActionCount") == "5"
            assert js(driver, "[...document.querySelectorAll('.template-option input:checked')].length") == 5

            assert js(driver, "(() => { const b=document.querySelector('.action-footer .btn-primary'); if(!b || b.disabled) return false; b.click(); return true; })()"), "apply button not clickable"
            wait_for(lambda: api_get(f"/api/assets/{asset_id}")["latest_version"] != equip_version, 180, "actions job published")
            final_detail = api_get(f"/api/assets/{asset_id}")
            final_version = final_detail["latest_version"]
            final_row = next(item for item in final_detail["versions"] if item["version"] == final_version)
            manifest = final_row["manifest"]
            expected_actions = {"elbow_test", "manual_wave", "idle", "walk", "attack", "block", "draw_weapon"}
            assert set(manifest["actions"]) == expected_actions, manifest["actions"]
            godot = manifest["godot"]["result"]
            assert godot["coverage_complete"] is True and godot["import_fps"] == 12, godot.get("import_fps")
            assert set(godot["deformation_checks"]) == expected_actions
            assert set(godot["clip_metadata"]) == expected_actions
            details = {item["id"]: item for item in manifest["action_details"]}
            for action_id in chosen:
                assert details[action_id]["data_grade"] == "basic_placeholder"
                assert details[action_id]["fps"] == 12 and details[action_id]["export_fps"] == 12
                assert details[action_id]["quality"]["limitations"]
                assert godot["clip_metadata"][action_id]["declared_loop"] == bool(details[action_id]["loop"])
            assert details["manual_wave"]["data_grade"] == "preserved_unclassified"
            assert details["elbow_test"]["data_grade"] == "basic_placeholder"
            event_types = {(item["action"], item["type"], round(float(item.get("time")), 4)) for item in manifest["action_events"]}
            assert ("attack", "attack_peak", 0.42) in event_types, event_types
            assert ("draw_weapon", "socket_switch", 0.5) in event_types, event_types
            validation = {item["action"]: item for item in manifest["action_event_validation"]}
            assert validation["attack"]["ok"] and validation["draw_weapon"]["ok"]
            assert validation["draw_weapon"]["expected_switch_frame"] == 6
            bake = manifest["socket_bake"][0]
            assert bake["action"] == "draw_weapon" and bake["switch_frame"] == 6 and bake["frames_checked"] == 13
            assert bake["max_matrix_error_all_frames"] < 1e-4 and bake["switch_continuity_ok"] is True
            for action_id in ("attack", "block", "idle", "walk"):
                grip = godot["equipment_grip_checks"][action_id]
                assert len(grip) == 3 and all(entry["mesh_found"] for entry in grip)
                assert max(entry["grip_drift_m"] for entry in grip) <= 0.001, (action_id, grip)
            draw_sword = next(entry for entry in godot["equipment_grip_checks"]["draw_weapon"] if entry["mesh_node"] == "WAS_Equip_hand_R_bronze_sword")
            assert draw_sword["switch_action"] == "draw_weapon"
            assert draw_sword["pre_switch_grip_drift_m"] <= 0.001
            assert draw_sword["hand_release_m"] >= 0.2 and draw_sword["switch_continuity_ok"] is True
            for action, label in (("elbow_test", "手写肘测事件"), ("manual_wave", "手工片段事件")):
                timeline = api_get(f"/api/assets/{asset_id}/versions/{final_version}/timeline?action={action}")
                assert timeline["source"] == "stored" and [e["label"] for e in timeline["events"]] == [label], timeline

            # Reopen the page and verify all seven clips are still listed.
            wait_for(lambda: js(driver, "document.querySelectorAll('.action-row').length >= 7"), 30, "new clips reloaded")
            open_route(driver, "#/animation", asset_id)
            driver.wait_selector(".animation-page", 25)
            wait_for(lambda: js(driver, "document.querySelectorAll('.action-row').length >= 7"), 25, "reopened clips listed")
            row_text = js(driver, "[...document.querySelectorAll('.action-row')].map(r => (r.textContent || '').trim())")
            joined = "\n".join(row_text or [])
            for name in expected_actions:
                assert name in joined, (name, row_text)
            assert "基础/占位" in joined, row_text
            assert "既有/手工片段（未重新评估）" in joined, row_text
            driver.screenshot(SCREEN_DIR / "was_round11_batch5_actions_reopened_1440x849.png")

            # Asset B: missing equipment action row shows a direct reason and recovery,
            # and in-place preview works with real root motion while source stays read-only.
            open_route(driver, "#/animation", root_asset_id)
            driver.wait_selector(".animation-page", 25)
            driver.wait_selector(".template-option", 25, count=12)
            wait_for(lambda: js(driver, "document.querySelectorAll('.action-row').length >= 2"), 20, "root asset clips listed")
            wait_for(lambda: "需要先在装备挂点中装好右手装备" in str(js(driver, "document.querySelector('[data-template-id=\"attack\"]')?.textContent || ''")), 20, "attack missing equipment reason")
            attack_option = js(driver, """(() => {
              const row = document.querySelector('[data-template-id=\"attack\"]');
              const input = row?.querySelector('input');
              return row ? {text: (row.textContent || '').trim(), disabled: !!input?.disabled} : null;
            })()""")
            assert attack_option and attack_option["disabled"] is True and "需要先在装备挂点中装好右手装备" in attack_option["text"], attack_option
            wait_for(lambda: "去装备挂点补充" in element_text(driver, ".action-footer"), 15, "equipment recovery button")

            assert js(driver, """(() => {
              const row = [...document.querySelectorAll('.action-row')].find(r => (r.textContent || '').includes('root_motion_test'));
              const button = row?.querySelector('.action-select');
              if (!button) return false; button.click(); return true;
            })()"""), "root_motion_test row missing"
            wait_for(lambda: (js(driver, "document.querySelector('.animation-viewer-head .badge')?.textContent || ''").strip() == "root_motion_test"), 15, "root motion clip selected")
            wait_for(lambda: js(driver, "document.querySelector('.animation-page')?.dataset.inPlaceAvailable") == "true", 15, "in-place available")
            assert js(driver, "document.querySelector('[data-setting=\"in-place-preview\"] .toggle')?.disabled") is False
            assert "仅预览，不改文件" in element_text(driver, "[data-in-place-note]")
            for _ in range(7):
                js(driver, "document.querySelector('button[title=\"下一帧\"]')?.click()")
            wait_for(lambda: 0.5 < float(js(driver, "document.querySelector('.glb-viewer')?.dataset.animationTime || 0")) < 0.9, 10, "root motion seek 7 frames")
            wait_for(lambda: float(viewer_diag(driver).get("animationRootHorizontalDelta", "0") or 0) > 0.5, 10, "root horizontal motion visible")
            off_diag = viewer_diag(driver)
            assert float(off_diag.get("animationRootHorizontalMax", "0")) > 0.5, off_diag
            assert float(off_diag.get("animationNonRootRotationDeg", "0")) > 10.0, off_diag
            before_toggle = api_get(f"/api/assets/{root_asset_id}")
            jobs_before = len(api_get("/api/jobs"))
            driver.screenshot(SCREEN_DIR / "was_round11_batch5_in_place_off_1440x849.png")

            assert js(driver, "(() => { const b=document.querySelector('[data-setting=\"in-place-preview\"] .toggle'); if(!b || b.disabled) return false; b.click(); return true; })()"), "in-place toggle click failed"
            wait_for(lambda: js(driver, "document.querySelector('.animation-page')?.dataset.inPlace") == "true", 10, "in-place on")
            wait_for(lambda: viewer_diag(driver).get("animationInPlaceApplied") == "true", 10, "in-place applied")
            wait_for(lambda: float(viewer_diag(driver).get("animationRootHorizontalDelta", "1") or 1) < 0.05, 10, "root horizontal removed")
            on_diag = viewer_diag(driver)
            assert float(on_diag.get("animationRootHorizontalEffective", "1")) < 0.05, on_diag
            assert float(on_diag.get("animationNonRootRotationDeg", "0")) > 10.0, on_diag
            assert abs(float(on_diag.get("animationNonRootRotationDeg", "0")) - float(off_diag.get("animationNonRootRotationDeg", "0"))) < 1.0, (off_diag, on_diag)
            after_on = api_get(f"/api/assets/{root_asset_id}")
            assert after_on["latest_version"] == before_toggle["latest_version"]
            assert [(v["version"], v["state"], v.get("artifact_sha256")) for v in after_on["versions"]] == [
                (v["version"], v["state"], v.get("artifact_sha256")) for v in before_toggle["versions"]
            ]
            assert len(api_get("/api/jobs")) == jobs_before
            assert sha256(root_motion_glb) == root_motion_sha
            driver.screenshot(SCREEN_DIR / "was_round11_batch5_in_place_on_1440x849.png")

            assert js(driver, "(() => { const b=document.querySelector('[data-setting=\"in-place-preview\"] .toggle'); if(!b || b.disabled) return false; b.click(); return true; })()")
            wait_for(lambda: js(driver, "document.querySelector('.animation-page')?.dataset.inPlace") == "false", 10, "in-place off")
            wait_for(lambda: float(viewer_diag(driver).get("animationRootHorizontalDelta", "0") or 0) > 0.5, 10, "root motion restored")
            restored = viewer_diag(driver)
            assert float(restored.get("animationNonRootRotationDeg", "0")) > 10.0, restored
            assert len(api_get("/api/jobs")) == jobs_before
            assert sha256(root_motion_glb) == root_motion_sha

            # Responsive + light theme capture for the new controls.
            driver.set_viewport(480, 849)
            wait_for(lambda: js(driver, "innerWidth === 480"), 10, "480 viewport")
            time.sleep(0.3)
            assert js(driver, "document.documentElement.scrollWidth <= innerWidth + 2"), "480 horizontal overflow"
            driver.screenshot(SCREEN_DIR / "was_round11_batch5_animation_480x849.png")
            js(driver, "document.documentElement.dataset.theme = 'light'")
            time.sleep(0.25)
            driver.screenshot(SCREEN_DIR / "was_round11_batch5_animation_480x849_light.png")
            js(driver, "document.documentElement.dataset.theme = 'dark'")
            driver.set_viewport(1440, 849)
            wait_for(lambda: js(driver, "innerWidth === 1440"), 10, "restore 1440")

            assert sha256(MANNEQUIN_RIG) == original_sha
            assert sha256(manual_variant) == manual_sha
            assert sha256(root_motion_glb) == root_motion_sha
            assert not driver.errors, driver.errors
            print("ROUND11_BATCH5_ANIMATION_UI_OK " + json.dumps({
                "asset_id": asset_id,
                "final_version": final_version,
                "actions": sorted(expected_actions),
                "selected_actions": chosen,
                "action_events": manifest["action_events"],
                "action_event_validation": manifest["action_event_validation"],
                "socket_bake": manifest["socket_bake"],
                "equipment_grip_checks": {
                    name: godot["equipment_grip_checks"].get(name)
                    for name in ("attack", "block", "idle", "walk", "draw_weapon")
                },
                "root_asset_id": root_asset_id,
                "root_rig_version": root_rig_version,
                "in_place_off": {k: off_diag.get(k) for k in (
                    "animationRootHorizontalMax", "animationRootHorizontalEffective", "animationRootHorizontalDelta",
                    "animationNonRootRotationDeg", "animationRootTranslationTracks", "animationRootRotationTracks",
                )},
                "in_place_on": {k: on_diag.get(k) for k in (
                    "animationRootHorizontalMax", "animationRootHorizontalEffective", "animationRootHorizontalDelta",
                    "animationNonRootRotationDeg", "animationInPlaceApplied",
                )},
                "original_fixture_sha256": original_sha,
                "manual_fixture_sha256": manual_sha,
                "root_motion_fixture_sha256": root_motion_sha,
                "screenshots": sorted(str(path) for path in SCREEN_DIR.glob("was_round11_batch5_*.png")),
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
