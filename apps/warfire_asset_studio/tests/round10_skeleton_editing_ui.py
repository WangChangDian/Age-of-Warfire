#!/usr/bin/env python3
"""Round 10 browser regression: shared joints and explicit bone topology.

Runs the real FastAPI backend, Vite frontend and headless Chrome against a
temporary copy of the shipped mannequin rig. No original fixture is modified.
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
TOKEN = "was-round10-topology-ui-token"
API_PORT = int(os.environ.get("WAS_R10_TOPOLOGY_API_PORT", "8794"))
WEB_PORT = int(os.environ.get("WAS_R10_TOPOLOGY_WEB_PORT", "1454"))
CDP_PORT = int(os.environ.get("WAS_R10_TOPOLOGY_CDP_PORT", "9359"))
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def import_rig(path: Path) -> str:
    query = urllib.parse.urlencode({"filename": path.name, "name": "R10 Topology UI", "kind": "humanoid"})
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
    with tempfile.TemporaryDirectory(prefix="was_r10_topology_ui_") as temp:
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
            run_rig_job(asset_id)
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
            choose_asset(driver, "R10 Topology UI")
            if not driver.click_text("button", "进入模型制作"):
                raise RuntimeError("enter model button missing")
            driver.wait_hash("#/model/inspect", 20)
            if not driver.click_text("button", "进入骨骼绑定"):
                raise RuntimeError("enter rigging button missing")
            driver.wait_hash("#/model/rigging", 20)
            driver.wait_selector(".rig-viewer-wrap .glb-viewer canvas", 20)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelectedReady") == "true", 25, "bone rest ready")

            toggled = js(driver, """(() => {
              const row = [...document.querySelectorAll('.form-row')]
                .find(el => (el.querySelector('label')?.textContent || '').trim() === '骨骼编辑');
              const toggle = row?.querySelector('button.toggle, [role=switch]');
              if (!toggle || toggle.disabled) return false;
              toggle.click(); return true;
            })()""")
            if not toggled:
                raise RuntimeError("bone edit toggle unavailable")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "true", 12, "bone edit mode")

            def select_bone(name: str) -> None:
                changed = js(driver, f"""(() => {{
                  for (const select of document.querySelectorAll('.rig-inspector select')) {{
                    if ([...select.options].some(option => option.value === {json.dumps(name)})) {{
                      select.value = {json.dumps(name)};
                      select.dispatchEvent(new Event('change', {{bubbles: true}}));
                      return true;
                    }}
                  }}
                  return false;
                }})()""")
                if not changed:
                    raise RuntimeError(f"bone selector missing {name}")
                wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelected") == name, 8, f"select {name}")
                time.sleep(0.3)
                wait_for(lambda: len(screen_pair().get("head", [])) == 2, 8, f"projection for {name}")

            def screen_pair() -> dict[str, list[float]]:
                raw = js(driver, """(() => {
                  const root = document.querySelector('.rig-viewer-wrap .glb-viewer');
                  const parse = value => (value || '').split(',').map(Number);
                  return {head: parse(root?.dataset.boneHeadScreen), tail: parse(root?.dataset.boneTailScreen)};
                })()""")
                return {"head": [float(v) for v in raw.get("head", [])], "tail": [float(v) for v in raw.get("tail", [])]}

            def canvas_rect() -> dict[str, float]:
                return js(driver, """(() => {
                  const canvas = document.querySelector('.rig-viewer-wrap .glb-viewer canvas');
                  const rect = canvas?.getBoundingClientRect();
                  return rect ? {left: rect.left, top: rect.top, width: rect.width, height: rect.height} : null;
                })()""")

            def mouse(kind: str, x: float, y: float, buttons: int) -> None:
                driver.send("Input.dispatchMouseEvent", {
                    "type": kind, "x": x, "y": y, "button": "left", "buttons": buttons, "clickCount": 1,
                })

            def drag_screen_point(point: list[float], dx: float, dy: float) -> None:
                rect = canvas_rect()
                x = float(rect["left"]) + float(point[0])
                y = float(rect["top"]) + float(point[1])
                mouse("mousePressed", x, y, 1)
                time.sleep(0.08)
                for step in range(1, 5):
                    mouse("mouseMoved", x + dx * step / 4, y + dy * step / 4, 1)
                    time.sleep(0.04)
                mouse("mouseReleased", x + dx, y + dy, 0)
                wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "true", 8, "bone dirty after drag")

            def reset_bone_edit() -> None:
                if js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "true":
                    if not driver.click_text(".bone-edit-actions button", "重置"):
                        raise RuntimeError("reset button unavailable")
                    wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "false", 8, "reset dirty state")

            def distance(a: list[float], b: list[float]) -> float:
                return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


            def visual_metrics() -> dict[str, Any]:
                return js(driver, """(() => {
                  const root = document.querySelector('.rig-viewer-wrap .glb-viewer');
                  return {
                    restStatus: root?.dataset.boneRestStatus || '',
                    jointDiameter: Number(root?.dataset.boneJointDiameter || 0),
                    segmentDiameter: Number(root?.dataset.boneSegmentDiameter || 0),
                    pickDiameter: Number(root?.dataset.bonePickDiameter || 0),
                    jointVisuals: Number(root?.dataset.boneJointVisualCount || 0),
                    endpoints: Number(root?.dataset.boneEndpointCount || 0),
                    offsetBranches: Number(root?.dataset.boneOffsetBranchCount || 0),
                    pickTargets: Number(root?.dataset.bonePickTargetCount || 0),
                  };
                })()""")

            def click_canvas_point(point: list[float], dx: float = 0.0, dy: float = 0.0) -> None:
                rect = canvas_rect()
                x = float(rect["left"]) + float(point[0]) + dx
                y = float(rect["top"]) + float(point[1]) + dy
                mouse("mousePressed", x, y, 1)
                time.sleep(0.08)
                mouse("mouseReleased", x, y, 0)
                time.sleep(0.35)

            def set_subtree_move(enabled: bool) -> None:
                changed = js(driver, f"""(() => {{
                  const row = [...document.querySelectorAll('.bone-edit-panel .snap-row')]
                    .find(el => (el.textContent || '').includes('移动子树'));
                  const input = row?.querySelector('input[type=checkbox]');
                  if (!input) return false;
                  if (Boolean(input.checked) !== {str(enabled).lower()}) input.click();
                  return Boolean(input.checked) === {str(enabled).lower()};
                }})()""")
                if not changed:
                    raise RuntimeError(f"could not set 移动子树={enabled}")
                time.sleep(0.15)

            def toggle_form(label: str) -> None:
                clicked = js(driver, f"""(() => {{
                  const row = [...document.querySelectorAll('.form-row')]
                    .find(el => (el.querySelector('label')?.textContent || '').trim() === {json.dumps(label)});
                  const toggle = row?.querySelector('button.toggle, [role=switch]');
                  if (!toggle || toggle.disabled) return false;
                  toggle.click();
                  return true;
                }})()""")
                if not clicked:
                    raise RuntimeError(f"toggle unavailable: {label}")

            def wheel_zoom(delta_y: int) -> None:
                rect = canvas_rect()
                driver.send("Input.dispatchMouseEvent", {
                    "type": "mouseWheel",
                    "x": float(rect["left"]) + float(rect["width"]) * 0.5,
                    "y": float(rect["top"]) + float(rect["height"]) * 0.5,
                    "deltaX": 0,
                    "deltaY": delta_y,
                })
                time.sleep(0.45)

            # T0: Esc cancels an in-flight bone drag without committing history.
            select_bone("hand.R")
            cancel_before = screen_pair()["head"]
            rect = canvas_rect()
            cx = float(rect["left"]) + float(cancel_before[0])
            cy = float(rect["top"]) + float(cancel_before[1])
            mouse("mousePressed", cx, cy, 1)
            time.sleep(0.08)
            mouse("mouseMoved", cx + 20.0, cy - 4.0, 1)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "true", 8, "drag active before cancel")
            driver.send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape"})
            driver.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape"})
            mouse("mouseReleased", cx + 20.0, cy - 4.0, 0)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "false", 8, "Esc canceled drag")
            time.sleep(0.2)
            if distance(screen_pair()["head"], cancel_before) > 1.0:
                raise RuntimeError(f"Esc cancel did not restore joint: {cancel_before} -> {screen_pair()['head']}")

            # Pointercancel must roll back the active drag just like Esc.
            select_bone("hand.R")
            cancel_before = screen_pair()["head"]
            rect = canvas_rect()
            px = float(rect["left"]) + float(cancel_before[0])
            py = float(rect["top"]) + float(cancel_before[1])
            js(driver, f"""(() => {{
              const canvas = document.querySelector('.rig-viewer-wrap .glb-viewer canvas');
              if (!canvas) return;
              const init = (type) => new PointerEvent(type, {{pointerId: 77, pointerType: 'mouse', isPrimary: true, bubbles: true, cancelable: true, clientX: {px}, clientY: {py}, button: 0, buttons: 1}});
              canvas.dispatchEvent(init('pointerdown'));
              canvas.dispatchEvent(new PointerEvent('pointermove', {{pointerId: 77, pointerType: 'mouse', isPrimary: true, bubbles: true, cancelable: true, clientX: {px + 18}, clientY: {py - 4}, button: 0, buttons: 1}}));
              canvas.dispatchEvent(new PointerEvent('pointercancel', {{pointerId: 77, pointerType: 'mouse', isPrimary: true, bubbles: true, cancelable: true, clientX: {px + 18}, clientY: {py - 4}, button: 0, buttons: 0}}));
            }})()""")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "false", 8, "pointercancel restored draft")
            if distance(screen_pair()["head"], cancel_before) > 1.0:
                raise RuntimeError(f"pointercancel did not restore joint: {cancel_before} -> {screen_pair()['head']}")

            # T4: v2 rest metadata + unique shared handles + pixel-clamped sizing.
            select_bone("forearm.R")
            wait_for(lambda: visual_metrics().get("restStatus") == "valid_v2", 8, "valid v2 rest metadata")
            metric_base = visual_metrics()
            if metric_base["jointVisuals"] != 21 or metric_base["endpoints"] != 36 or metric_base["offsetBranches"] != 2:
                raise RuntimeError(f"shared joint topology was not deduplicated: {metric_base}")
            if not (9.0 <= metric_base["jointDiameter"] <= 12.5):
                raise RuntimeError(f"selected joint visual diameter outside 10-12 px target: {metric_base}")
            if not (18.0 <= metric_base["pickDiameter"] <= 24.5):
                raise RuntimeError(f"joint pick proxy diameter outside 18-24 px target: {metric_base}")
            if not (3.0 <= metric_base["segmentDiameter"] <= 9.0):
                raise RuntimeError(f"segment diameter outside readable range: {metric_base}")
            wheel_zoom(-500)
            metric_zoomed = visual_metrics()
            if not (9.0 <= metric_zoomed["jointDiameter"] <= 12.5) or not (18.0 <= metric_zoomed["pickDiameter"] <= 24.5):
                raise RuntimeError(f"screen-space joint radius lost after zoom-in: {metric_zoomed}")
            wheel_zoom(500)
            # T1: dragging the shared neck root must move both clavicle heads.
            select_bone("clavicle.L")
            clavicle_before = screen_pair()["head"]
            select_bone("neck")
            neck_before = screen_pair()["head"]
            drag_screen_point(neck_before, 32.0, 0.0)
            select_bone("clavicle.L")
            clavicle_after = screen_pair()["head"]
            neck_clavicle_shift = distance(clavicle_before, clavicle_after)
            if neck_clavicle_shift < 12.0:
                raise RuntimeError(
                    f"neck joint drag did not update shared clavicle.L invariant: "
                    f"{clavicle_before} -> {clavicle_after}"
                )
            reset_bone_edit()

            # T2: dragging hips bone body must translate both endpoints, not only the tail.
            select_bone("hips")
            hips_before = screen_pair()
            segment_mid = [
                (hips_before["head"][0] + hips_before["tail"][0]) * 0.5,
                (hips_before["head"][1] + hips_before["tail"][1]) * 0.5,
            ]
            drag_screen_point(segment_mid, 28.0, 0.0)
            select_bone("hips")
            hips_after = screen_pair()
            hips_head_shift = distance(hips_before["head"], hips_after["head"])
            hips_tail_shift = distance(hips_before["tail"], hips_after["tail"])
            if hips_head_shift < 10.0 or hips_tail_shift < 10.0:
                raise RuntimeError(
                    f"hips body drag must translate both endpoints: head_shift={hips_head_shift:.2f}, tail_shift={hips_tail_shift:.2f}"
                )
            reset_bone_edit()

            # T3: moving the pelvis must carry both offset thigh branches while preserving width.
            select_bone("thigh.L")
            thigh_l_before = screen_pair()["head"]
            select_bone("thigh.R")
            thigh_r_before = screen_pair()["head"]
            select_bone("hips")
            hips_joint_before = screen_pair()["head"]
            drag_screen_point(hips_joint_before, 26.0, 0.0)
            select_bone("thigh.L")
            thigh_l_after = screen_pair()["head"]
            select_bone("thigh.R")
            thigh_r_after = screen_pair()["head"]
            thigh_l_shift = distance(thigh_l_before, thigh_l_after)
            thigh_r_shift = distance(thigh_r_before, thigh_r_after)
            if thigh_l_shift < 10.0 or thigh_r_shift < 10.0:
                raise RuntimeError(
                    f"hips joint drag did not carry offset thigh branches: "
                    f"L={thigh_l_before}->{thigh_l_after}, R={thigh_r_before}->{thigh_r_after}"
                )
            width_before = distance(thigh_l_before, thigh_r_before)
            width_after = distance(thigh_l_after, thigh_r_after)
            if abs(width_before - width_after) > 1.5:
                raise RuntimeError(f"hip width changed during pelvis move: {width_before:.2f} -> {width_after:.2f}")

            reset_bone_edit()

            # T5: explicit subtree move translates the selected bone and descendants.
            select_bone("hand.R")
            hand_before = screen_pair()
            select_bone("forearm.R")
            forearm_joint = screen_pair()["head"]
            set_subtree_move(True)
            drag_screen_point(forearm_joint, 18.0, 0.0)
            select_bone("hand.R")
            hand_after = screen_pair()
            subtree_head_shift = distance(hand_before["head"], hand_after["head"])
            subtree_tail_shift = distance(hand_before["tail"], hand_after["tail"])
            if subtree_head_shift < 8.0 or subtree_tail_shift < 8.0:
                raise RuntimeError(f"subtree move did not translate descendant hand: {hand_before} -> {hand_after}")
            reset_bone_edit()
            set_subtree_move(False)

            # T5b: X-axis mirror applies to the opposite subtree, and each step
            # is a single undo (first removes the mirror, second removes the drag).
            select_bone("forearm.L")
            left_before = screen_pair()
            drag_screen_point(left_before["head"], 0.0, -18.0)
            left_after_drag = screen_pair()
            select_bone("forearm.R")
            right_before = screen_pair()
            select_bone("forearm.L")
            if not driver.click_text(".bone-edit-actions button", "镜像"):
                raise RuntimeError("mirror button missing")
            select_bone("forearm.R")
            right_after_mirror = screen_pair()
            mirror_shift = distance(right_before["head"], right_after_mirror["head"])
            if mirror_shift < 5.0:
                raise RuntimeError(f"mirror did not update opposite subtree: {right_before} -> {right_after_mirror}")
            if not driver.click_text(".bone-edit-actions button", "撤销"):
                raise RuntimeError("mirror undo unavailable")
            wait_for(lambda: distance(screen_pair()["head"], right_before["head"]) < 1.5, 8, "single undo restored mirrored side")
            if not driver.click_text(".bone-edit-actions button", "撤销"):
                raise RuntimeError("second undo unavailable")
            select_bone("forearm.L")
            wait_for(lambda: distance(screen_pair()["head"], left_before["head"]) < 1.5, 8, "second undo restored edited side")
            if not driver.click_text(".bone-edit-actions button", "重做"):
                raise RuntimeError("redo after second undo unavailable")
            select_bone("forearm.L")
            wait_for(lambda: distance(screen_pair()["head"], left_after_drag["head"]) < 1.5, 8, "redo restored edited side")
            if not driver.click_text(".bone-edit-actions button", "撤销"):
                raise RuntimeError("undo after redo unavailable")
            wait_for(lambda: distance(screen_pair()["head"], left_before["head"]) < 1.5, 8, "undo after redo restored base")
            reset_bone_edit()

            # T6: hidden pick proxy accepts an 8 px off-center click and rejects 28 px.
            select_bone("head")
            head_tip = screen_pair()["tail"]
            select_bone("hand.R")
            click_canvas_point(head_tip, 8.0, 0.0)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelected") == "head", 5, "8px pick proxy hit")
            select_bone("hand.R")
            click_canvas_point(head_tip, 28.0, 0.0)
            if js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelected") != "hand.R":
                raise RuntimeError("28px click unexpectedly hit the hidden pick proxy")

            # T7: three orthographic-style views and focus camera remain usable.
            select_bone("hand.R")
            front_projection = screen_pair()["head"]
            if not driver.click_text(".view-row button", "右侧", exact=True):
                raise RuntimeError("right view button missing")
            wait_for(lambda: distance(front_projection, screen_pair()["head"]) > 2.0, 8, "right view projection changed")
            side_projection = screen_pair()["head"]
            if not driver.click_text(".view-row button", "背视", exact=True):
                raise RuntimeError("back view button missing")
            wait_for(lambda: distance(side_projection, screen_pair()["head"]) > 2.0, 8, "back view projection changed")
            if not driver.click_text(".view-row button", "正视", exact=True):
                raise RuntimeError("front view button missing")
            wait_for(lambda: distance(front_projection, screen_pair()["head"]) < 1.5, 8, "front view restored")
            distance_before_focus = float(js(driver, "Number(document.querySelector('.rig-viewer-wrap .glb-viewer')?.dataset.cameraDistance || 0)"))
            if not driver.click_text(".view-row button", "聚焦当前骨"):
                raise RuntimeError("focus camera button missing")
            wait_for(lambda: abs(float(js(driver, "Number(document.querySelector('.rig-viewer-wrap .glb-viewer')?.dataset.cameraDistance || 0)")) - distance_before_focus) > 0.05, 8, "focus camera distance changed")
            distance_after_focus = float(js(driver, "Number(document.querySelector('.rig-viewer-wrap .glb-viewer')?.dataset.cameraDistance || 0)"))
            if not driver.click_text(".viewer-toolbar button", "重置视角"):
                raise RuntimeError("viewer reset button missing")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelectedReady") == "true", 12, "viewer reset before dirty edit tests")
            time.sleep(0.3)

            # T8: dirty rest drafts cannot be closed silently; policy/locks reset
            # on close and version changes; X-ray off blocks torso occlusion;
            # pose preview disables weight brush without hidden state.
            select_bone("forearm.L")
            select_bone("forearm.L")
            js(driver, "(() => { const s=document.querySelector('#bone-weight-policy'); if (s) { s.value='full'; s.dispatchEvent(new Event('change',{bubbles:true})); } })()")
            if not driver.click_text(".weight-lock-row button", "锁定当前骨附近"):
                raise RuntimeError("lock button missing")
            set_subtree_move(True)
            js(driver, "(() => { const r=[...document.querySelectorAll('.bone-control-row')].find(e=>(e.textContent||'').includes('局部隔离')); const i=r?.querySelector('input'); if(i&&!i.checked)i.click(); })()")
            wait_for(lambda: js(driver, "Number(document.querySelector('.rig-viewer-wrap .glb-viewer')?.dataset.boneIsolatedCount || 0)") == 2, 8, "isolated forearm subtree before dirty drag")
            time.sleep(0.25)
            state_before_drag = screen_pair()
            drag_screen_point(state_before_drag["head"], 10.0, 0.0)
            toggle_form("骨骼编辑")
            time.sleep(0.2)
            if js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") != "true" or js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") != "true":
                raise RuntimeError("dirty rest draft was closed without confirmation/reset")
            if not driver.click_text(".bone-edit-actions button", "重置"):
                raise RuntimeError("reset dirty draft missing")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "false", 8, "reset before close")
            toggle_form("骨骼编辑")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "false", 8, "clean bone edit closed")
            closed_state = js(driver, """(() => {
              const policy = document.querySelector('#bone-weight-policy');
              const lock = document.querySelector('.weight-lock-row')?.textContent || '';
              const iso = [...document.querySelectorAll('.bone-control-row')].find(e=>(e.textContent||'').includes('局部隔离'))?.querySelector('input');
              return {
                policy: policy?.value || '', lock, isolate: Boolean(iso?.checked),
                draftCount: Number(document.querySelector('.rig-shell')?.dataset.boneDraftCount || 0),
              };
            })()""")
            if int(closed_state.get("draftCount") or 0) != 0:
                raise RuntimeError(f"closed edit session retained draft/base/history state: {closed_state}")
            # policy/subtree/history must all be fresh on the next edit session.
            toggle_form("骨骼编辑")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "true", 8, "reopen bone edit")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelectedReady") == "true", 8, "reopen bone rest ready")
            reopened = js(driver, """(() => ({
              policy: document.querySelector('#bone-weight-policy')?.value || '',
              lock: document.querySelector('.weight-lock-row')?.textContent || '',
              isolate: Boolean([...document.querySelectorAll('.bone-control-row')].find(e=>(e.textContent||'').includes('局部隔离'))?.querySelector('input')?.checked),
              subtree: Boolean([...document.querySelectorAll('.bone-control-row')].find(e=>(e.textContent||'').includes('移动子树'))?.querySelector('input')?.checked),
              draftCount: Number(document.querySelector('.rig-shell')?.dataset.boneDraftCount || 0),
              undoDisabled: Boolean([...document.querySelectorAll('.bone-edit-actions button')].find(b=>(b.textContent||'').includes('撤销'))?.disabled),
              redoDisabled: Boolean([...document.querySelectorAll('.bone-edit-actions button')].find(b=>(b.textContent||'').includes('重做'))?.disabled),
            }))()""")
            if reopened["policy"] != "preserve" or "已锁定 0 处" not in reopened["lock"] or reopened["isolate"] or reopened["subtree"] or reopened["draftCount"] < 18 or not reopened["undoDisabled"] or not reopened["redoDisabled"]:
                raise RuntimeError(f"edit policy/locks/subtree/history leaked across close: {reopened} {closed_state}")
            # version switch must reset too (v0001 and v0002 both exist)
            js(driver, "(() => { const s=document.querySelector('.rig-footer-line select'); if (s) { s.value='v0001'; s.dispatchEvent(new Event('change',{bubbles:true})); } })()")
            wait_for(lambda: js(driver, "document.querySelector('.rig-footer-line select')?.value") == "v0001", 12, "version switched to v0001")
            time.sleep(0.5)
            js(driver, "(() => { const s=document.querySelector('.rig-footer-line select'); if (s) { s.value='v0002'; s.dispatchEvent(new Event('change',{bubbles:true})); } })()")
            wait_for(lambda: js(driver, "document.querySelector('.rig-footer-line select')?.value") == "v0002", 12, "version switched back to v0002")
            time.sleep(0.5)
            toggle_form("骨骼编辑")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "true", 8, "reopen after version switch")
            version_state = js(driver, """(() => ({
              policy: document.querySelector('#bone-weight-policy')?.value || '',
              lock: document.querySelector('.weight-lock-row')?.textContent || '',
              isolate: Boolean([...document.querySelectorAll('.bone-control-row')].find(e=>(e.textContent||'').includes('局部隔离'))?.querySelector('input')?.checked),
              subtree: Boolean([...document.querySelectorAll('.bone-control-row')].find(e=>(e.textContent||'').includes('移动子树'))?.querySelector('input')?.checked),
              undoDisabled: Boolean([...document.querySelectorAll('.bone-edit-actions button')].find(b=>(b.textContent||'').includes('撤销'))?.disabled),
            }))()""")
            if version_state["policy"] != "preserve" or "已锁定 0 处" not in version_state["lock"] or version_state["isolate"] or version_state["subtree"] or not version_state["undoDisabled"]:
                raise RuntimeError(f"edit policy/locks/subtree/history leaked across version: {version_state}")
            # X-ray on can pick torso joint; X-ray off blocks it behind the chest.
            # Keep bone edit open while sampling projected endpoint diagnostics.
            select_bone("spine")
            spine_screen = screen_pair()["head"]
            select_bone("hand.R")
            click_canvas_point(spine_screen, 0.0, 0.0)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelected") in {"spine", "hips"}, 8, "xray picks torso joint")
            select_bone("hand.R")
            if not driver.click_text(".rig-toolbar button", "X-ray"):
                raise RuntimeError("xray toolbar button missing")
            time.sleep(0.25)
            click_canvas_point(spine_screen, 0.0, 0.0)
            if js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelected") in {"spine", "hips"}:
                raise RuntimeError("xray off still picked occluded torso joint")
            if not driver.click_text(".rig-toolbar button", "X-ray"):
                raise RuntimeError("xray restore button missing")
            toggle_form("骨骼编辑")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "false", 8, "close clean edit before pose preview")
            # Pose preview disables the brush switch and never turns it on secretly.
            toggle_form("姿态预览")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.posePreview") == "true", 10, "pose preview for brush state")
            brush_state = js(driver, """(() => {
              const row = [...document.querySelectorAll('.form-row')].find(el => (el.querySelector('label')?.textContent || '').trim() === '权重笔刷');
              const btn = row?.querySelector('button.toggle, [role=switch]');
              if (btn && !btn.disabled) btn.click();
              return {disabled: Boolean(btn?.disabled), checked: btn?.getAttribute('aria-checked')};
            })()""")
            if not brush_state["disabled"] or brush_state["checked"] != "false":
                raise RuntimeError(f"weight brush state leaked during pose preview: {brush_state}")
            toggle_form("姿态预览")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.posePreview") == "false", 8, "pose preview off after brush state")
            brush_after = js(driver, """(() => {
              const btn = [...document.querySelectorAll('.form-row')].find(el => (el.querySelector('label')?.textContent || '').trim() === '权重笔刷')?.querySelector('button.toggle, [role=switch]');
              return {disabled: Boolean(btn?.disabled), checked: btn?.getAttribute('aria-checked')};
            })()""")
            if brush_after["checked"] != "false":
                raise RuntimeError(f"weight brush auto-enabled after pose preview: {brush_after}")

            if driver.errors:
                raise RuntimeError(f"browser errors: {driver.errors}")
            print("ROUND10_SKELETON_EDITING_UI_OK " + json.dumps({
                "asset_id": asset_id,
                "neck_shared_shift_px": round(neck_clavicle_shift, 2),
                "hips_body_head_shift_px": round(hips_head_shift, 2),
                "hips_body_tail_shift_px": round(hips_tail_shift, 2),
                "hips_offset_thigh_shifts_px": [round(thigh_l_shift, 2), round(thigh_r_shift, 2)],
                "hip_width_px": [round(width_before, 2), round(width_after, 2)],
                "visual_metrics": {"base": metric_base, "zoomed": metric_zoomed},
                "subtree_hand_shift_px": [round(subtree_head_shift, 2), round(subtree_tail_shift, 2)],
                "mirror_shift_px": round(mirror_shift, 2),
                "redo_and_pointercancel": True,
                "state_leak_and_xray_occlusion": True,
                "left_edit_shift_px": round(distance(left_before["head"], left_after_drag["head"]), 2),
                "pick_proxy_px": {"hit_offset": 8, "miss_offset": 28},
                "view_focus": {"front": front_projection, "side": side_projection, "focus_distance": [distance_before_focus, distance_after_focus]},
            }, ensure_ascii=False))
            return 0
        finally:
            if driver:
                driver.close()
            kill_group(chrome)
            kill_group(vite)
            kill_group(backend)


def run_rig_job(asset_id: str) -> dict[str, Any]:
    body = json.dumps({
        "type": "rig",
        "asset_id": asset_id,
        "params": {"template_id": "standard_humanoid_18", "auto_ground": True},
    }).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}/api/jobs",
        data=body,
        method="POST",
        headers={**AUTH, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        job = json.loads(response.read().decode("utf-8"))
    job_id = job["id"]
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        with urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{API_PORT}/api/jobs/{job_id}", headers=AUTH,
        ), timeout=10) as response:
            current = json.loads(response.read().decode("utf-8"))
        if current.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
            if current.get("state") != "passed":
                raise RuntimeError(f"rig job failed: {current.get('error_message')}")
            result = current.get("result") or {}
            if result.get("candidate"):
                confirm = urllib.request.Request(
                    f"http://127.0.0.1:{API_PORT}/api/assets/{asset_id}/versions/{result['version']}/confirm",
                    data=json.dumps({"actor": "r10-ui", "reason": "confirm candidate for UI editing"}).encode("utf-8"),
                    method="POST",
                    headers={**AUTH, "Content-Type": "application/json"},
                )
                with urllib.request.urlopen(confirm, timeout=30) as response:
                    response.read()
            return current
        time.sleep(0.2)
    raise TimeoutError(f"rig job timeout: {job_id}")


if __name__ == "__main__":
    raise SystemExit(main())
