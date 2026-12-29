#!/usr/bin/env python3
"""R10 thick-clothing / overlapping-arm snap regression using a temp user copy.

The user-provided textured_mesh.glb is copied to an isolated temporary
workspace; its original SHA-256 is asserted unchanged at the end.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, choose_asset, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
USER_MESH = Path(os.environ.get("WAS_R5_TEXTURED_MESH") or "/Users/wangchangdian/Downloads/埃及模型/战士/textured_mesh.glb")
SCREEN_DIR = REPO / "build" / "warfire_asset_studio_ui" / "round10_snap"
TOKEN = "was-round10-thick-snap-ui-token"
API_PORT = int(os.environ.get("WAS_R10_SNAP_API_PORT", "8796"))
WEB_PORT = int(os.environ.get("WAS_R10_SNAP_WEB_PORT", "1456"))
CDP_PORT = int(os.environ.get("WAS_R10_SNAP_CDP_PORT", "9361"))
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def api_get(path: str) -> Any:
    request = urllib.request.Request(f"http://127.0.0.1:{API_PORT}{path}", headers=AUTH)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def api_post(path: str, body: dict[str, Any]) -> Any:
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}{path}", data=json.dumps(body).encode("utf-8"), method="POST",
        headers={**AUTH, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def import_asset(path: Path) -> str:
    query = urllib.parse.urlencode({"filename": "textured_mesh_isolated.glb", "name": "R10 Thick Snap UI", "kind": "humanoid"})
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}/api/assets/import?{query}", data=path.read_bytes(), method="POST",
        headers={**AUTH, "Content-Type": "application/octet-stream"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))["asset"]["id"]


def wait_job(job_id: str, timeout: float = 360.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = api_get(f"/api/jobs/{job_id}")
        if current.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
            if current.get("state") != "passed":
                raise RuntimeError(f"rig job failed: {current.get('error_message')}")
            result = current.get("result") or {}
            if result.get("candidate"):
                api_post(f"/api/assets/{current['asset_id']}/versions/{result['version']}/confirm", {
                    "actor": "r10-snap-ui", "reason": "confirm authored rig candidate for snap test",
                })
            return current
        time.sleep(0.25)
    raise TimeoutError(job_id)


def js(driver: CDP, expression: str) -> Any:
    return driver.js(expression, await_promise=False)


def parse2(value: str | None) -> list[float] | None:
    if not value:
        return None
    parts = [float(v) for v in value.split(",")]
    return parts if len(parts) == 2 else None


def harness_mouse(driver: CDP, kind: str, x: float, y: float, buttons: int) -> None:
    driver.send("Input.dispatchMouseEvent", {
        "type": kind, "x": x, "y": y, "button": "left", "buttons": buttons, "clickCount": 1,
    })


def main() -> int:
    if not USER_MESH.is_file():
        raise SystemExit(f"missing user mesh: {USER_MESH}")
    original_sha = sha256(USER_MESH)
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="was_r10_thick_snap_") as temp:
        root = Path(temp)
        workspace = root / "workspace"
        source = root / "textured_mesh_isolated.glb"
        source.write_bytes(USER_MESH.read_bytes())
        local_before = sha256(source)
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
            asset_id = import_asset(source)
            job = api_post("/api/jobs", {"type": "rig", "asset_id": asset_id, "params": {"template_id": "standard_humanoid_18", "auto_ground": True}})
            wait_job(job["id"])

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
            choose_asset(driver, "R10 Thick Snap UI")
            if not driver.click_text("button", "进入模型制作"):
                raise RuntimeError("enter model missing")
            driver.wait_hash("#/model/inspect", 20)
            if not driver.click_text("button", "进入骨骼绑定"):
                raise RuntimeError("enter rigging missing")
            driver.wait_hash("#/model/rigging", 20)
            driver.wait_selector(".rig-viewer-wrap .glb-viewer canvas", 25)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelectedReady") == "true", 30, "bone ready")

            enabled = js(driver, """(() => {
              const row = [...document.querySelectorAll('.form-row')]
                .find(el => (el.querySelector('label')?.textContent || '').trim() === '骨骼编辑');
              const toggle = row?.querySelector('button.toggle, [role=switch]');
              if (!toggle || toggle.disabled) return false;
              toggle.click(); return true;
            })()""")
            if not enabled:
                raise RuntimeError("bone edit toggle unavailable")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "true", 10, "bone edit enabled")

            def select_bone(name: str) -> None:
                selected = js(driver, f"""(() => {{
                  for (const select of document.querySelectorAll('.rig-inspector select')) {{
                    if ([...select.options].some(option => option.value === {json.dumps(name)})) {{
                      select.value = {json.dumps(name)};
                      select.dispatchEvent(new Event('change', {{bubbles: true}}));
                      return true;
                    }}
                  }}
                  return false;
                }})()""")
                if not selected:
                    raise RuntimeError(f"bone missing {name}")
                wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelected") == name, 8, f"selected {name}")
                time.sleep(0.2)

            def dataset() -> dict[str, str]:
                raw = js(driver, "(() => {const r=document.querySelector('.rig-viewer-wrap .glb-viewer'); return r?{...r.dataset}:{};})()")
                return {str(k): str(v) for k, v in (raw or {}).items()}

            def canvas_rect() -> dict[str, float]:
                rect = js(driver, """(() => {const c=document.querySelector('.rig-viewer-wrap .glb-viewer canvas'); const r=c?.getBoundingClientRect(); return r?{left:r.left,top:r.top,width:r.width,height:r.height}:null;})()""")
                if not rect:
                    raise RuntimeError("canvas rect missing")
                return {key: float(value) for key, value in rect.items()}

            def wheel(delta: int) -> None:
                rect = canvas_rect()
                driver.send("Input.dispatchMouseEvent", {
                    "type": "mouseWheel", "x": rect["left"] + rect["width"] * 0.5,
                    "y": rect["top"] + rect["height"] * 0.5, "deltaX": 0, "deltaY": delta,
                })
                time.sleep(0.45)

            select_bone("forearm.R")
            # Side view aligns the two arms along the ray; this is the overlap
            # failure case for center snapping and depth locking.
            if not driver.click_text(".view-row button", "右侧", exact=True):
                raise RuntimeError("right view missing")
            time.sleep(0.5)
            wheel(420)
            driver.screenshot(SCREEN_DIR / "01_thick_side_far_1440x900.png")
            wheel(-420)
            driver.screenshot(SCREEN_DIR / "02_thick_side_near_1440x900.png")

            wait_for(lambda: parse2(dataset().get("boneHeadScreen")) is not None, 8, "forearm projection")
            head_screen = parse2(dataset().get("boneHeadScreen"))
            rect = canvas_rect()
            start_x = rect["left"] + float(head_screen[0])
            start_y = rect["top"] + float(head_screen[1])
            harness_mouse(driver, "mousePressed", start_x, start_y, 1)
            time.sleep(0.08)
            harness_mouse(driver, "mouseMoved", start_x, start_y - 6.0, 1)
            time.sleep(0.3)
            first = dataset()
            if first.get("boneSnapToMesh") != "true":
                harness_mouse(driver, "mouseReleased", start_x, start_y - 6.0, 0)
                raise RuntimeError(f"mesh snap did not engage in side view: {first}")
            thickness = float(first.get("boneSnapThickness") or 0)
            candidates = int(first.get("boneSnapCandidates") or 0)
            ambiguous = first.get("boneSnapAmbiguous") == "true"
            depth_first = float(first.get("boneSnapDepth") or "nan")
            anchor_delta = float(first.get("boneSnapAnchorDepthDelta") or "nan")
            harness_mouse(driver, "mouseMoved", start_x, start_y - 12.0, 1)
            time.sleep(0.3)
            second = dataset()
            depth_second = float(second.get("boneSnapDepth") or "nan")
            harness_mouse(driver, "mouseReleased", start_x, start_y - 12.0, 0)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "true", 8, "bone dirty after snap drag")
            if thickness <= 0.01:
                raise RuntimeError(f"thick-clothing snap thickness implausible: {thickness}m")
            if candidates < 1:
                raise RuntimeError(f"snap returned no surface candidates: {first}")
            if anchor_delta > thickness + 0.05:
                raise RuntimeError(f"snap jumped away from selected limb depth: anchor_delta={anchor_delta:.4f}m thickness={thickness:.4f}m")
            if not ambiguous:
                raise RuntimeError(f"real overlap/thick-shell sample did not trigger ambiguity: {first}")
            if abs(depth_first - depth_second) > 1e-4:
                raise RuntimeError(f"ambiguous overlap did not lock depth: {depth_first} -> {depth_second}")
            head_after = parse2(dataset().get("boneHeadScreen"))
            if not head_after or ((head_after[0] - head_screen[0]) ** 2 + (head_after[1] - head_screen[1]) ** 2) ** 0.5 < 1.5:
                raise RuntimeError(f"snap drag did not move joint: {head_screen} -> {head_after}")
            driver.screenshot(SCREEN_DIR / "03_thick_side_snapped_1440x900.png")

            # One Ctrl/Cmd+Z restores the rest joint (single undo).
            driver.send("Input.dispatchKeyEvent", {
                "type": "keyDown", "key": "z", "code": "KeyZ", "modifiers": 4,
            })
            driver.send("Input.dispatchKeyEvent", {
                "type": "keyUp", "key": "z", "code": "KeyZ", "modifiers": 4,
            })
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "false", 8, "single undo after snap drag")
            driver.screenshot(SCREEN_DIR / "04_thick_side_undo_1440x900.png")

            if sha256(USER_MESH) != original_sha or sha256(source) != local_before:
                raise RuntimeError("user source GLB SHA changed during isolated copy test")
            if driver.errors:
                raise RuntimeError(f"browser errors: {driver.errors}")
            summary = {
                "asset_id": asset_id,
                "source_sha256": original_sha,
                "source_unchanged": True,
                "snap_thickness_m": thickness,
                "snap_candidates": candidates,
                "overlap_ambiguous": ambiguous,
                "snap_depth_first_m": depth_first,
                "snap_anchor_depth_delta_m": anchor_delta,
                "snap_depth_second_m": depth_second,
                "screen_before": head_screen,
                "screen_after": head_after,
                "screens": [str(p) for p in sorted(SCREEN_DIR.glob("0*.png"))],
            }
            print("ROUND10_THICK_SNAP_UI_OK " + json.dumps(summary, ensure_ascii=False))
            return 0
        finally:
            if driver:
                driver.close()
            kill_group(chrome)
            kill_group(vite)
            kill_group(backend)


if __name__ == "__main__":
    raise SystemExit(main())
