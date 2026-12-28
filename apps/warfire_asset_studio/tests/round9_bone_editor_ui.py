#!/usr/bin/env python3
"""R9-02 real-browser regression for entity bone display and rest editing.

Uses a temporary workspace and a temporary copy of the shipped mannequin rig.
The backend, Blender and Godot work is real; no API responses are mocked.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, choose_asset, fetch_json, kill_group, wait_for


APP_DIR = REPO / "apps" / "warfire_asset_studio"
SCREEN_DIR = REPO / "build" / "warfire_asset_studio_ui" / "round9_bone"
TOKEN = "was-round9-bone-editor-ui-token"
API_PORT = int(os.environ.get("WAS_R9_BONE_API_PORT", "8792"))
WEB_PORT = int(os.environ.get("WAS_R9_BONE_WEB_PORT", "1452"))
CDP_PORT = int(os.environ.get("WAS_R9_BONE_CDP_PORT", "9357"))
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def api_get(path: str) -> Any:
    request = urllib.request.Request(f"http://127.0.0.1:{API_PORT}{path}", headers=AUTH)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def import_rig(path: Path) -> str:
    query = urllib.parse.urlencode({"filename": path.name, "name": "R9 Bone Editor UI", "kind": "humanoid"})
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}/api/assets/import?{query}",
        data=path.read_bytes(),
        method="POST",
        headers={**AUTH, "Content-Type": "application/octet-stream"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))["asset"]["id"]


def js(driver: CDP, expression: str) -> Any:
    return driver.js(expression, await_promise=False)


def main() -> int:
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="was_r9_bone_ui_") as temp:
        root = Path(temp)
        workspace = root / "workspace"
        source = root / "character.glb"
        source.write_bytes((REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb").read_bytes())
        backend = vite = chrome = None
        driver: CDP | None = None
        try:
            env_backend = os.environ.copy()
            env_backend.update({
                "WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace),
                "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT}",
            })
            backend = subprocess.Popen(
                [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
            )
            wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health").get("ok") is True, 30, "backend health")
            asset_id = import_rig(source)
            env_vite = os.environ.copy()
            env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
            env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
            vite = subprocess.Popen(
                ["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"],
                cwd=str(APP_DIR / "frontend"), env=env_vite, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
            )
            wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 30, "vite")
            chrome = subprocess.Popen([
                CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check",
                f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={root / 'chrome'}",
                "--window-size=1440,900", f"http://127.0.0.1:{WEB_PORT}/#/library",
            ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            page = wait_for(
                lambda: next((tab for tab in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if tab.get("type") == "page"), None),
                20, "chrome page",
            )
            driver = CDP(page["webSocketDebuggerUrl"])
            driver.wait_selector(".library-page", 25)
            driver.wait_selector(".asset-card", 20)
            choose_asset(driver, "R9 Bone Editor UI")
            if not driver.click_text("button", "进入模型制作"):
                raise RuntimeError("enter model button missing")
            driver.wait_hash("#/model/inspect", 20)
            if not driver.click_text("button", "进入骨骼绑定"):
                raise RuntimeError("enter rigging button missing")
            driver.wait_hash("#/model/rigging", 20)
            driver.wait_selector(".rig-viewer-wrap .glb-viewer canvas", 20)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelectedReady") == "true", 25, "bone rest ready")

            def bottom_stack_layout() -> dict[str, Any]:
                return js(driver, """(() => {
                  const canvas = document.querySelector('.rig-viewer-wrap .glb-viewer canvas')?.getBoundingClientRect();
                  const toolbar = document.querySelector('.rig-toolbar')?.getBoundingClientRect();
                  const legend = document.querySelector('.weight-legend')?.getBoundingClientRect();
                  if (!canvas || !toolbar || !legend) return {missing: true};
                  const overlaps = (a, b) => !(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom);
                  const buttons = [...document.querySelectorAll('.rig-toolbar button')].map(button => button.getBoundingClientRect());
                  return {
                    missing: false,
                    canvas: {left: canvas.left, top: canvas.top, right: canvas.right, bottom: canvas.bottom},
                    toolbar: {left: toolbar.left, top: toolbar.top, right: toolbar.right, bottom: toolbar.bottom},
                    legend: {left: legend.left, top: legend.top, right: legend.right, bottom: legend.bottom},
                    below: legend.top >= toolbar.bottom - 0.5,
                    overlap: overlaps(toolbar, legend),
                    buttonOverlap: buttons.filter(rect => overlaps(rect, legend)).length,
                    legendInside: legend.left >= canvas.left - 1 && legend.right <= canvas.right + 1 && legend.top >= canvas.top - 1 && legend.bottom <= canvas.bottom + 1,
                    toolbarInside: toolbar.left >= canvas.left - 1 && toolbar.right <= canvas.right + 1 && toolbar.top >= canvas.top - 1 && toolbar.bottom <= canvas.bottom + 1,
                  };
                })()""")

            layout_initial = bottom_stack_layout()
            if layout_initial.get("missing") or not layout_initial.get("below") or layout_initial.get("overlap") or layout_initial.get("buttonOverlap") or not layout_initial.get("legendInside") or not layout_initial.get("toolbarInside"):
                raise RuntimeError(f"weight hint overlaps toolbar at rest: {layout_initial}")
            time.sleep(1.2)
            driver.screenshot(SCREEN_DIR / "01_entity_bones_1440x900.png")

            toggled = js(driver, """(() => {
              const row = [...document.querySelectorAll('.rig-viewer-side .form-row, .rig-side .form-row, .form-row')]
                .find(el => (el.querySelector('label')?.textContent || '').trim() === '骨骼编辑');
              const toggle = row?.querySelector('button.toggle, [role=switch]');
              if (!toggle || toggle.disabled) return false;
              toggle.click(); return true;
            })()""")
            if not toggled:
                raise RuntimeError("bone edit toggle unavailable")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "true" and js(driver, "!!document.querySelector('[data-bone-edit-panel]')"), 12, "bone edit mode")
            time.sleep(0.5)
            layout_edit = bottom_stack_layout()
            if layout_edit.get("missing") or not layout_edit.get("below") or layout_edit.get("overlap") or layout_edit.get("buttonOverlap") or not layout_edit.get("legendInside") or not layout_edit.get("toolbarInside"):
                raise RuntimeError(f"bone-edit hint overlaps toolbar: {layout_edit}")
            driver.screenshot(SCREEN_DIR / "02_bone_edit_1440x900.png")
            js(driver, "(() => { const p = document.querySelector('.rig-inspector .panel-body'); if (p) p.scrollTop = 250; })()")
            time.sleep(0.25)
            driver.screenshot(SCREEN_DIR / "02b_bone_controls_1440x900.png")
            js(driver, "(() => { const p = document.querySelector('.rig-inspector .panel-body'); if (p) p.scrollTop = 0; })()")

            def canvas_rect() -> dict[str, Any]:
                return js(driver, """(() => {
                  const canvas = document.querySelector('.rig-viewer-wrap .glb-viewer canvas');
                  const rect = canvas?.getBoundingClientRect();
                  return rect ? {left: rect.left, top: rect.top, width: rect.width, height: rect.height} : null;
                })()""")

            def project_screen() -> dict[str, list[float]]:
                raw = js(driver, """(() => {
                  const root = document.querySelector('.rig-viewer-wrap .glb-viewer');
                  const parse = value => (value || '').split(',').map(Number);
                  return {head: parse(root?.dataset.boneHeadScreen), tail: parse(root?.dataset.boneTailScreen)};
                })()""")
                return {"head": [float(v) for v in raw.get("head", [])], "tail": [float(v) for v in raw.get("tail", [])]}

            def label_metrics() -> dict[str, Any]:
                raw = js(driver, """(() => {
                  const root = document.querySelector('.rig-viewer-wrap .glb-viewer');
                  return {
                    text: root?.dataset.boneLabelText || '',
                    width: Number(root?.dataset.boneLabelScreenWidth || 0),
                    height: Number(root?.dataset.boneLabelScreenHeight || 0),
                    distance: Number(root?.dataset.cameraDistance || 0),
                  };
                })()""")
                return {
                    "text": str(raw.get("text", "")),
                    "width": float(raw.get("width", 0)),
                    "height": float(raw.get("height", 0)),
                    "distance": float(raw.get("distance", 0)),
                }

            def callout_metrics() -> dict[str, Any]:
                raw = js(driver, """(() => {
                  const root = document.querySelector('.rig-viewer-wrap .glb-viewer');
                  const parse = value => (value || '').split(',').map(Number);
                  const canvas = root?.querySelector('canvas')?.getBoundingClientRect();
                  return {
                    text: root?.dataset.boneLabelText || '',
                    label: parse(root?.dataset.boneLabelScreenCenter),
                    width: Number(root?.dataset.boneLabelScreenWidth || 0),
                    height: Number(root?.dataset.boneLabelScreenHeight || 0),
                    modelCenter: parse(root?.dataset.boneModelCenterScreen),
                    modelRadius: Number(root?.dataset.boneModelRadiusScreen || 0),
                    visible: root?.dataset.boneCalloutVisible === 'true',
                    start: parse(root?.dataset.boneCalloutStart),
                    end: parse(root?.dataset.boneCalloutEnd),
                    canvas: canvas ? {width: canvas.width, height: canvas.height} : null,
                  };
                })()""")
                return {
                    "text": str(raw.get("text", "")),
                    "label": [float(v) for v in raw.get("label", [])],
                    "width": float(raw.get("width", 0)),
                    "height": float(raw.get("height", 0)),
                    "modelCenter": [float(v) for v in raw.get("modelCenter", [])],
                    "modelRadius": float(raw.get("modelRadius", 0)),
                    "visible": bool(raw.get("visible")),
                    "start": [float(v) for v in raw.get("start", [])],
                    "end": [float(v) for v in raw.get("end", [])],
                    "canvas": raw.get("canvas") or {},
                }

            def mouse(kind: str, x: float, y: float, buttons: int) -> None:
                driver.send("Input.dispatchMouseEvent", {
                    "type": kind, "x": x, "y": y, "button": "left", "buttons": buttons, "clickCount": 1,
                })

            wait_for(lambda: callout_metrics().get("visible") is True, 10, "selected-bone callout arrow")
            callout_before = callout_metrics()
            canvas_before = callout_before.get("canvas") or {}
            label_center = callout_before.get("label", [])
            model_center = callout_before.get("modelCenter", [])
            callout_start = callout_before.get("start", [])
            callout_end = callout_before.get("end", [])
            if len(label_center) != 2 or len(model_center) != 2 or len(callout_start) != 2 or len(callout_end) != 2:
                raise RuntimeError(f"incomplete bone callout diagnostics: {callout_before}")
            label_half_width = float(callout_before["width"]) * 0.5
            label_half_height = float(callout_before["height"]) * 0.5
            lateral_distance = abs(label_center[0] - model_center[0])
            if lateral_distance < max(60.0, float(callout_before["modelRadius"]) * 0.65):
                raise RuntimeError(f"selected bone label is not outside model: {callout_before}")
            if lateral_distance < label_half_width + 18:
                raise RuntimeError(f"selected bone label still sits on the bone: {callout_before}")
            canvas_width = float(canvas_before.get("width", 0))
            canvas_height = float(canvas_before.get("height", 0))
            if label_center[0] - label_half_width < 0 or label_center[0] + label_half_width > canvas_width or label_center[1] - label_half_height < 0 or label_center[1] + label_half_height > canvas_height:
                raise RuntimeError(f"selected bone label is clipped by viewport: {callout_before}")
            arrow_length = ((callout_end[0] - callout_start[0]) ** 2 + (callout_end[1] - callout_start[1]) ** 2) ** 0.5
            if arrow_length < 32:
                raise RuntimeError(f"bone callout arrow is too short: {callout_before}")
            head, tail = project_screen()["head"], project_screen()["tail"]
            midpoint = [(head[0] + tail[0]) * 0.5, (head[1] + tail[1]) * 0.5]
            if ((callout_start[0] - midpoint[0]) ** 2 + (callout_start[1] - midpoint[1]) ** 2) ** 0.5 > 8:
                raise RuntimeError(f"callout arrow does not start at selected bone: start={callout_start}, midpoint={midpoint}")
            edge_dx = abs(callout_end[0] - label_center[0])
            edge_dy = abs(callout_end[1] - label_center[1])
            if edge_dx > label_half_width + 4 or edge_dy > label_half_height + 4 or (abs(edge_dx - label_half_width) > 4 and abs(edge_dy - label_half_height) > 4):
                raise RuntimeError(f"callout arrow does not terminate on label edge: {callout_before}")
            arrow_dx = callout_end[0] - callout_start[0]
            arrow_dy = callout_end[1] - callout_start[1]
            label_dx = label_center[0] - callout_start[0]
            label_dy = label_center[1] - callout_start[1]
            if arrow_dx * label_dx + arrow_dy * label_dy <= 0:
                raise RuntimeError(f"callout arrow points away from label: {callout_before}")

            wait_for(lambda: label_metrics().get("text") == "右前臂", 10, "Chinese selected-bone label")
            label_before = label_metrics()
            if label_before["height"] < 24 or label_before["width"] < 44:
                raise RuntimeError(f"bone label is still too small: {label_before}")
            zoom_rect = canvas_rect()
            zoom_x = float(zoom_rect["left"]) + float(zoom_rect["width"]) * 0.5
            zoom_y = float(zoom_rect["top"]) + float(zoom_rect["height"]) * 0.5
            driver.send("Input.dispatchMouseEvent", {
                "type": "mouseWheel", "x": zoom_x, "y": zoom_y, "deltaX": 0, "deltaY": -500,
            })
            wait_for(lambda: label_metrics().get("height", 0) > label_before["height"] * 1.15, 8, "bone label grows with view zoom")
            label_zoomed = label_metrics()
            if label_zoomed["width"] <= label_before["width"] * 1.15:
                raise RuntimeError(f"label did not follow camera zoom: {label_before} -> {label_zoomed}")
            callout_zoomed = callout_metrics()
            if not callout_zoomed.get("visible"):
                raise RuntimeError(f"callout disappeared after zoom: {callout_zoomed}")
            time.sleep(0.25)
            driver.screenshot(SCREEN_DIR / "02a_bone_labels_zoom_1440x900.png")
            driver.send("Input.dispatchMouseEvent", {
                "type": "mouseWheel", "x": zoom_x, "y": zoom_y, "deltaX": 0, "deltaY": 500,
            })
            wait_for(lambda: abs(label_metrics().get("height", 0) - label_before["height"]) <= label_before["height"] * 0.04, 8, "bone label zoom restored")

            wait_for(lambda: len(project_screen().get("head", [])) == 2, 12, "selected bone screen projection")
            rect = canvas_rect()
            projection_before = project_screen()
            panel_before = js(driver, """(() => [...document.querySelectorAll('.bone-coordinate-grid .bone-number-field input')].map(input => Number(input.value)))()""")
            start_x = float(rect["left"]) + projection_before["head"][0]
            start_y = float(rect["top"]) + projection_before["head"][1]
            mouse("mousePressed", start_x, start_y, 1)
            time.sleep(0.1)
            for step in range(1, 5):
                mouse("mouseMoved", start_x + step * 8, start_y + step * 4, 1)
                time.sleep(0.05)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "true", 8, "joint drag updates draft")
            panel_during_drag = js(driver, """(() => [...document.querySelectorAll('.bone-coordinate-grid .bone-number-field input')].map(input => Number(input.value)))()""")
            if panel_during_drag == panel_before:
                raise RuntimeError(f"panel did not update during joint drag: {panel_before} -> {panel_during_drag}")
            mouse("mouseReleased", start_x + 32, start_y + 16, 0)
            time.sleep(0.25)
            projection_after_drag = project_screen()
            if not driver.click_text(".bone-edit-actions button", "撤销"):
                raise RuntimeError("drag undo unavailable")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "false", 8, "single undo restored joint drag")
            panel_after_undo = js(driver, """(() => [...document.querySelectorAll('.bone-coordinate-grid .bone-number-field input')].map(input => Number(input.value)))()""")
            if any(abs(float(a) - float(b)) > 0.001 for a, b in zip(panel_before, panel_after_undo)):
                raise RuntimeError(f"undo did not restore dragged joint: {panel_before} -> {panel_after_undo}")

            editor_meta = js(driver, """(() => {
              const panel = document.querySelector('[data-bone-edit-panel]');
              const first = panel?.querySelector('.bone-coordinate-grid .bone-number-field');
              const snapRow = [...(panel?.querySelectorAll('.snap-row') || [])].find(row => (row.textContent || '').includes('贴合模型'));
              const snapInput = snapRow?.querySelector('input[type=checkbox]');
              return {
                fields: panel?.querySelectorAll('.bone-number-field').length || 0,
                nativeNumbers: panel?.querySelectorAll('input[type=number]').length || 0,
                inputType: first?.querySelector('input')?.type || '',
                up: !!first?.querySelector('.bone-step-up'),
                down: !!first?.querySelector('.bone-step-down'),
                meshSnap: Boolean(snapInput?.checked),
                axisButtons: [...(panel?.querySelectorAll('button') || [])].filter(button => ['屏幕', 'X', 'Y', 'Z'].includes((button.textContent || '').trim())).length,
              };
            })()""")
            if editor_meta.get("fields") != 8 or editor_meta.get("nativeNumbers") != 0 or editor_meta.get("inputType") != "text" or not editor_meta.get("up") or not editor_meta.get("down") or not editor_meta.get("meshSnap") or editor_meta.get("axisButtons") != 0:
                raise RuntimeError(f"bone editor controls missing or unsafe: {editor_meta}")

            step_before = float(js(driver, "Number(document.querySelector('.bone-coordinate-grid .bone-number-field input').value)"))
            if not js(driver, "(() => { const b = document.querySelector('.bone-coordinate-grid .bone-step-up'); if (!b || b.disabled) return false; b.click(); return true; })()"):
                raise RuntimeError("custom bone step-up button unavailable")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "true", 8, "step-up changed bone")
            time.sleep(0.35)
            step_mid = float(js(driver, "Number(document.querySelector('.bone-coordinate-grid .bone-number-field input').value)"))
            time.sleep(0.55)
            step_after = float(js(driver, "Number(document.querySelector('.bone-coordinate-grid .bone-number-field input').value)"))
            if abs(step_after - step_mid) > 1e-8 or abs((step_after - step_before) - 0.01) > 0.001:
                raise RuntimeError(f"custom step control ran away: before={step_before}, mid={step_mid}, after={step_after}")
            if not js(driver, "(() => { const b = document.querySelector('.bone-coordinate-grid .bone-step-down'); if (!b || b.disabled) return false; b.click(); return true; })()"):
                raise RuntimeError("custom bone step-down button unavailable")
            time.sleep(0.4)
            step_down_state = js(driver, "({value: Number(document.querySelector('.bone-coordinate-grid .bone-number-field input').value), dirty: document.querySelector('.rig-shell')?.dataset.boneDirty})")
            step_down = float(step_down_state.get("value"))
            if abs(step_down - step_before) > 0.001 or step_down_state.get("dirty") != "false":
                raise RuntimeError(f"step-down did not restore original: before={step_before}, down={step_down_state}")

            original = js(driver, "({value: Number(document.querySelector('.bone-coordinate-grid input')?.value), dirty: document.querySelector('.rig-shell')?.dataset.boneDirty})")
            changed = js(driver, """(() => {
              const input = document.querySelector('.bone-coordinate-grid input');
              if (!input) return null;
              const next = Number(input.value) + 0.02;
              input.value = String(next);
              input.dispatchEvent(new Event('change', {bubbles: true}));
              return next;
            })()""")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "true", 8, "bone dirty after numeric edit")
            if not driver.click_text(".bone-edit-actions button", "撤销"):
                raise RuntimeError("undo unavailable")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "false", 8, "undo restored rest")
            if not driver.click_text(".bone-edit-actions button", "重做"):
                raise RuntimeError("redo unavailable")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "true", 8, "redo reapplied rest")
            if not driver.click_text(".bone-edit-actions button", "重置"):
                raise RuntimeError("reset unavailable")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "false", 8, "reset restored base")

            js(driver, """(() => {
              const input = document.querySelector('.bone-coordinate-grid input');
              const next = Number(input.value) + 0.02;
              input.value = String(next);
              input.dispatchEvent(new Event('change', {bubbles: true}));
            })()""")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "true", 8, "bone dirty for save")
            if not driver.click_text("button", "保存为待确认候选"):
                raise RuntimeError("save bone candidate unavailable")
            wait_for(lambda: js(driver, "document.body.innerText.includes('候选') && document.body.innerText.includes('待人工确认')"), 300, "bone candidate complete")
            asset = api_get(f"/api/assets/{asset_id}")
            if asset.get("latest_version") != "v0001" or not any(v.get("operation") == "bone_edit" and v.get("state") == "candidate" for v in asset.get("versions", [])):
                raise RuntimeError(f"bone edit candidate did not stay pending: {asset.get('latest_version')} {asset.get('versions')}")
            driver.screenshot(SCREEN_DIR / "03_bone_candidate_1440x900.png")

            js(driver, "location.reload()")
            driver.wait_selector(".rig-page", 25)
            driver.wait_selector(".rig-viewer-wrap .glb-viewer canvas", 25)
            time.sleep(1.0)
            version_selected = js(driver, """(() => {
              const selects = [...document.querySelectorAll('select')];
              for (const select of selects) {
                const option = [...select.options].find(item => item.value === 'v0002');
                if (option) { select.value = 'v0002'; select.dispatchEvent(new Event('change', {bubbles: true})); return true; }
              }
              return false;
            })()""")
            if version_selected:
                wait_for(lambda: js(driver, "document.body.innerText.includes('骨骼候选') || document.body.innerText.includes('待人工确认')"), 12, "candidate visible after reload")
            time.sleep(0.8)
            driver.screenshot(SCREEN_DIR / "04_reloaded_candidate_1440x900.png")

            js(driver, "location.hash = '#/animation'")
            driver.wait_hash("#/animation", 20)
            driver.wait_selector(".animation-stage .glb-viewer canvas", 25)
            if not js(driver, """(() => { const b = document.querySelector('[data-action=toggle-animation-skeleton]'); if (!b || b.disabled) return false; b.click(); return true; })()"""):
                raise RuntimeError("animation skeleton toggle unavailable")
            wait_for(lambda: js(driver, "document.querySelector('[data-action=toggle-animation-skeleton]')?.classList.contains('active')"), 8, "animation skeleton enabled")
            time.sleep(0.8)
            driver.screenshot(SCREEN_DIR / "07_animation_bones_1440x900.png")
            js(driver, "location.hash = '#/model/rigging'")
            driver.wait_hash("#/model/rigging", 15)
            driver.wait_selector(".rig-viewer-wrap .glb-viewer canvas", 20)
            time.sleep(0.8)

            driver.set_viewport(480, 800)
            time.sleep(0.6)
            overflow = js(driver, "({doc: document.documentElement.scrollWidth, viewport: window.innerWidth, panel: !!document.querySelector('.rig-page'), root: document.querySelector('.rig-shell')?.getBoundingClientRect().width})")
            if overflow.get("doc", 0) > overflow.get("viewport", 0) + 2:
                raise RuntimeError(f"480px rig page horizontal overflow: {overflow}")
            layout_480 = bottom_stack_layout()
            if layout_480.get("missing") or not layout_480.get("below") or layout_480.get("overlap") or layout_480.get("buttonOverlap") or not layout_480.get("legendInside") or not layout_480.get("toolbarInside"):
                raise RuntimeError(f"480px weight hint overlaps toolbar: {layout_480}")
            driver.screenshot(SCREEN_DIR / "05_bone_page_480x800.png")
            js(driver, "document.documentElement.dataset.theme = 'light'")
            time.sleep(0.5)
            driver.screenshot(SCREEN_DIR / "06_bone_page_480x800_light.png")

            driver.set_viewport(1440, 900)
            js(driver, "window.scrollTo(0, 0); document.querySelector('.workspace-scroll')?.scrollTo(0, 0)")
            time.sleep(0.5)
            if js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") != "true":
                entered = js(driver, """(() => {
                  const row = [...document.querySelectorAll('.form-row')].find(el => (el.querySelector('label')?.textContent || '').trim() === '骨骼编辑');
                  const toggle = row?.querySelector('button.toggle, [role=switch]');
                  if (!toggle || toggle.disabled) return false;
                  toggle.click(); return true;
                })()""")
                if not entered:
                    raise RuntimeError("could not re-enter bone edit for orbit check")
                wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "true", 10, "bone edit re-entered")
            wait_for(lambda: len(project_screen().get("head", [])) == 2, 12, "projection before orbit")
            orbit_rect = canvas_rect()
            orbit_before = project_screen()["head"]
            empty_x = float(orbit_rect["left"]) + float(orbit_rect["width"]) * 0.12
            empty_y = float(orbit_rect["top"]) + float(orbit_rect["height"]) * 0.18
            mouse("mousePressed", empty_x, empty_y, 1)
            for step in range(1, 7):
                mouse("mouseMoved", empty_x + step * 10, empty_y, 1)
                time.sleep(0.04)
            mouse("mouseReleased", empty_x + 60, empty_y, 0)
            time.sleep(0.7)
            orbit_after = project_screen()["head"]
            orbit_delta = ((orbit_after[0] - orbit_before[0]) ** 2 + (orbit_after[1] - orbit_before[1]) ** 2) ** 0.5
            if orbit_delta < 1.0:
                raise RuntimeError(f"empty-space drag did not rotate view: {orbit_before} -> {orbit_after}")
            if driver.errors:
                raise RuntimeError(f"browser errors: {driver.errors}")
            print("ROUND9_BONE_EDITOR_UI_OK " + json.dumps({
                "asset_id": asset_id, "original": original, "changed": changed,
                "editor": editor_meta, "stepper": {"before": step_before, "mid": step_mid, "after": step_after, "down": step_down},
                "drag": {"before": panel_before, "during": panel_during_drag, "after_undo": panel_after_undo, "projection_before": projection_before["head"], "projection_after": projection_after_drag["head"]},
                "bone_label": {"text": label_before["text"], "before": label_before, "zoomed": label_zoomed},
                "bone_callout": {"before": callout_before, "zoomed": callout_zoomed, "arrow_length": round(arrow_length, 2)},
                "bottom_stack": {"initial": layout_initial, "edit": layout_edit, "narrow": layout_480},
                "orbit": {"before": orbit_before, "after": orbit_after, "delta_px": round(orbit_delta, 2)},
                "latest_version": asset.get("latest_version"), "versions": [v.get("version") for v in asset.get("versions", [])],
                "overflow": overflow, "screens": [str(p) for p in sorted(SCREEN_DIR.glob("0*.png"))],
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
