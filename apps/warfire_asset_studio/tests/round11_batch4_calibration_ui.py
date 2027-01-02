#!/usr/bin/env python3
"""Real Chrome validation of pre-bind calibration, low-confidence gating and recovery."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
FIXTURE = REPO / "WarfireAssetStudio" / "examples" / "mannequin_static.glb"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch4-calibration-ui-token"
API_PORT = int(os.environ.get("WAS_R11_B4_UI_API_PORT", "8798"))
WEB_PORT = int(os.environ.get("WAS_R11_B4_UI_WEB_PORT", "1448"))
CDP_PORT = int(os.environ.get("WAS_R11_B4_UI_CDP_PORT", "9348"))
SCREEN_DIR = Path(os.environ.get("WAS_R11_B4_SCREEN_DIR", "/tmp"))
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
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def api_get(path: str) -> Any:
    return api_request("GET", path)


def import_asset(path: Path, name: str) -> str:
    query = urllib.parse.urlencode({"filename": path.name, "name": name, "kind": "unit"})
    result = api_request("POST", f"/api/assets/import?{query}", raw=path.read_bytes())
    return str(result["asset"]["id"])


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


def click_in(driver: CDP, selector: str, text: str) -> bool:
    script = f"""(() => {{
      const nodes = [...document.querySelectorAll({json.dumps(selector)})];
      const node = nodes.find(n => (n.textContent || '').includes({json.dumps(text)}) && !n.disabled);
      if (!node) return false;
      node.click();
      return true;
    }})()"""
    return bool(js(driver, script))


def set_field(driver: CDP, name: str, value: object) -> bool:
    script = f"""(() => {{
      const el = document.querySelector('[name={json.dumps(name)}]');
      if (!el || el.disabled) return false;
      if (el.type === 'checkbox') el.checked = {json.dumps(bool(value))};
      else el.value = {json.dumps(str(value))};
      el.dispatchEvent(new Event('input', {{ bubbles: true }}));
      el.dispatchEvent(new Event('change', {{ bubbles: true }}));
      return true;
    }})()"""
    return bool(js(driver, script))


def overlay_layout(driver: CDP) -> dict[str, Any]:
    return js(driver, """(() => {
      const overlay = document.querySelector('.calibration-overlay');
      const card = overlay?.querySelector('.calibration-card');
      const wrap = document.querySelector('.rig-viewer-wrap');
      const svg = overlay?.querySelector('.calibration-svg');
      if (!overlay || !card || !wrap) return {open: false};
      const o = overlay.getBoundingClientRect();
      const c = card.getBoundingClientRect();
      const w = wrap.getBoundingClientRect();
      const cs = getComputedStyle(card);
      const before = {top: c.top, bottom: c.bottom, left: c.left, right: c.right};
      card.scrollTop = card.scrollHeight;
      const footer = card.querySelector('.calibration-footer-actions .btn-primary');
      const f = footer?.getBoundingClientRect();
      const footerVisibleAfterScroll = !!f && f.top >= c.top - 1 && f.bottom <= c.bottom + 1 && f.bottom <= innerHeight + 1;
      card.scrollTop = 0;
      return {
        open: true,
        viewport: {width: innerWidth, height: innerHeight},
        overlay: {top:o.top,bottom:o.bottom,left:o.left,right:o.right,width:o.width,height:o.height},
        wrap: {top:w.top,bottom:w.bottom,left:w.left,right:w.right,width:w.width,height:w.height},
        card: {...before, width:c.width, height:c.height},
        cardWithinViewport: c.top >= -1 && c.left >= -1 && c.right <= innerWidth + 1 && c.bottom <= innerHeight + 1,
        cardWithinWrap: c.top >= w.top - 3 && c.bottom <= w.bottom + 3,
        noHorizontalOverflow: card.scrollWidth <= card.clientWidth + 2 && document.documentElement.scrollWidth <= innerWidth + 2,
        overflowY: cs.overflowY,
        scrollHeight: card.scrollHeight,
        clientHeight: card.clientHeight,
        scrollable: card.scrollHeight >= card.clientHeight && ['auto','scroll'].includes(cs.overflowY),
        footerVisibleAfterScroll,
        svgCount: overlay.querySelectorAll('.calibration-svg').length,
        autoPointCount: overlay.querySelectorAll('.calibration-auto-point').length,
        markerPointCount: overlay.querySelectorAll('.calibration-marker-point').length,
        silhouetteRunCount: overlay.querySelectorAll('.calibration-silhouette-run').length,
        markerInputCount: overlay.querySelectorAll('[data-calibration-markers] input[type=number]').length,
        cardBg: cs.backgroundColor,
        svgBg: svg ? getComputedStyle(svg).backgroundColor : '',
      };
    })()""")


def main() -> int:
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    fixture_sha = sha256(FIXTURE)
    with tempfile.TemporaryDirectory(prefix="was_r11_b4_calibration_ui_") as temp_dir_name:
        root = Path(temp_dir_name)
        workspace = root / "workspace"
        local = root / "mannequin_static_isolated.glb"
        local.write_bytes(FIXTURE.read_bytes())
        local_sha = sha256(local)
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
            asset_id = import_asset(local, "R11 Batch4 绑前校准 UI")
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
            open_route(driver, "#/model/rigging", asset_id)
            driver.wait_selector(".rig-viewer-wrap canvas", 25)
            driver.wait_selector(".inspector-footer .btn-primary", 15)
            wait_for(lambda: "保存绑定" in element_text(driver, ".inspector-footer .btn-primary"), 15, "rig bind button ready")
            wait_for(lambda: js(driver, "(() => { const b=document.querySelector('.inspector-footer .btn-primary'); return !!b && !b.disabled && (b.textContent || '').includes('保存绑定'); })()"), 15, "rig bind button enabled after preconditions load")

            before = api_get(f"/api/assets/{asset_id}")
            assert before["latest_version"] == "v0001" and len(before["versions"]) == 1, before
            assert len(api_get("/api/jobs")) == 0
            # Default "保存绑定" must first open the reviewable calibration
            # overlay. It must not auto-accept auto markers or publish anything.
            assert click_in(driver, ".inspector-footer .btn-primary", "保存绑定"), "default save-bind button missing"
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay') !== null"), 40, "default save-bind opened calibration overlay")
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay')?.dataset.status") == "ready", 15, "calibration ready")
            default_draft = api_get(f"/api/assets/{asset_id}/rig-calibration?version_name=v0001")["drafts"][0]
            assert not default_draft["user_confirmed"] and default_draft["views_reviewed"] == [], default_draft
            assert len(api_get(f"/api/assets/{asset_id}")["versions"]) == 1 and len(api_get("/api/jobs")) == 0
            ready_layout = overlay_layout(driver)
            assert ready_layout["open"] and ready_layout["cardWithinViewport"], ready_layout
            assert ready_layout["noHorizontalOverflow"], ready_layout
            assert ready_layout["svgCount"] == 2 and ready_layout["markerInputCount"] == 48, ready_layout
            assert ready_layout["autoPointCount"] >= 32 and ready_layout["markerPointCount"] >= 32, ready_layout
            assert ready_layout["silhouetteRunCount"] >= 20, ready_layout
            assert "试行参考线" in element_text(driver, ".calibration-footer"), element_text(driver, ".calibration-footer")
            assert "不是" in element_text(driver, ".calibration-footer")
            driver.screenshot(SCREEN_DIR / "was_round11_batch4_calibration_ready_1440x849.png")

            # Facing is a real reversible annotation-view switch: the front
            # projection mirrors horizontally and persists without re-running Blender.
            front_left_cx = float(js(driver, "document.querySelector('.calibration-view-card:first-child .calibration-marker-point.side-L')?.cx.baseVal.value"))
            assert front_left_cx > 50.0, front_left_cx
            assert set_field(driver, "calibration-facing", "back"), "facing switch unavailable"
            wait_for(lambda: api_get(f"/api/assets/{asset_id}/rig-calibration?version_name=v0001")["drafts"][0]["options"]["facing"] == "back", 15, "back facing persisted")
            back_left_cx = float(js(driver, "document.querySelector('.calibration-view-card:first-child .calibration-marker-point.side-L')?.cx.baseVal.value"))
            assert back_left_cx < 50.0 < front_left_cx, (front_left_cx, back_left_cx)
            assert js(driver, "document.querySelector('.calibration-overlay')?.dataset.status") == "ready"
            assert set_field(driver, "calibration-facing", "front"), "front facing switch unavailable"
            wait_for(lambda: api_get(f"/api/assets/{asset_id}/rig-calibration?version_name=v0001")["drafts"][0]["options"]["facing"] == "front", 15, "front facing persisted")
            wait_for(lambda: js(driver, "document.querySelector('[name=cal-L-elbow-y]')?.disabled === false"), 15, "facing save settled")

            # Swap left/right -> explicit Chinese blocker; undo/redo recover the markers.
            assert click_in(driver, ".calibration-options button", "交换左右标记"), "swap button missing"
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay')?.dataset.status") == "blocked", 15, "swapped markers blocked")
            wait_for(lambda: "左右侧标记疑似颠倒" in element_text(driver, ".calibration-reasons"), 15, "left right reason visible")
            reason_box = js(driver, """(() => { const r=document.querySelector('.calibration-reasons')?.getBoundingClientRect(); return r ? {height:r.height,width:r.width,top:r.top,bottom:r.bottom,viewport:innerHeight} : null; })()""")
            assert reason_box and reason_box["height"] >= 40 and reason_box["top"] >= 0 and reason_box["bottom"] <= reason_box["viewport"], reason_box
            assert float(js(driver, "document.querySelector('[name=cal-L-shoulder-x]').value")) < 0.0
            blocked_layout = overlay_layout(driver)
            assert blocked_layout["cardWithinViewport"] and blocked_layout["noHorizontalOverflow"], blocked_layout
            driver.screenshot(SCREEN_DIR / "was_round11_batch4_calibration_blocked_1440x849.png")

            assert click_in(driver, ".calibration-marker-toolbar button", "撤销"), "undo button missing"
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay')?.dataset.status") == "ready", 15, "undo restores ready")
            assert js(driver, "document.querySelector('[data-calibration-can-bind]')?.dataset.calibrationCanBind") == "false"
            assert js(driver, "document.querySelector('.calibration-footer-actions .btn-primary')?.disabled === true")
            assert click_in(driver, ".calibration-marker-toolbar button", "重做"), "redo button missing"
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay')?.dataset.status") == "blocked", 15, "redo blocks again")
            assert click_in(driver, ".calibration-marker-toolbar button", "撤销"), "second undo missing"
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay')?.dataset.status") == "ready", 15, "second undo restores ready")

            # Cancel returns to preview without jobs, versions or pointer changes.
            assert click_in(driver, ".calibration-head button", "取消并返回预览"), "cancel calibration missing"
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay') === null"), 15, "overlay closed after cancel")
            after_cancel = api_get(f"/api/assets/{asset_id}")
            assert after_cancel["latest_version"] == "v0001" and len(after_cancel["versions"]) == 1, after_cancel
            assert len(api_get("/api/jobs")) == 0
            drafts = api_get(f"/api/assets/{asset_id}/rig-calibration?version_name=v0001")["drafts"]
            assert drafts == [], drafts

            # Reopen and make a manual marker edit: no silent bind before review/confirm.
            assert click_in(driver, ".inspector-footer button", "绑前校准 / 关节标记"), "reopen calibration missing"
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay')?.dataset.status") == "ready", 40, "second calibration ready")
            js(driver, "document.querySelector('.toast-close')?.click()")
            wait_for(lambda: js(driver, "document.querySelector('.toast-stack .toast') === null"), 8, "toast dismissed before screenshots")
            elbow_y = float(js(driver, "document.querySelector('[name=cal-L-elbow-y]').value"))
            assert set_field(driver, "cal-L-elbow-y", round(elbow_y + 0.004, 6)), "edit elbow marker failed"
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay')?.dataset.status") == "needs_confirmation", 15, "manual edit needs confirmation")
            wait_for(lambda: "尚未核对正面与侧面视图" in element_text(driver, ".calibration-reasons"), 15, "missing views reason visible")
            assert js(driver, "document.querySelector('.calibration-footer-actions .btn-primary')?.disabled === true")
            assert js(driver, "!!document.querySelector('[data-calibration-reasons] .calibration-reason.block') === false")

            # Review both front and side projections; the confirm checkbox is still required.
            assert js(driver, "(() => { const b=document.querySelectorAll('.calibration-view-head button')[0]; if(!b||b.disabled) return false; b.click(); return true; })()")
            wait_for(lambda: js(driver, "document.querySelectorAll('.calibration-view-head button')[0]?.textContent.includes('已核对') && !document.querySelector('[name=cal-L-elbow-y]').disabled"), 15, "front view marked reviewed")
            assert js(driver, "(() => { const b=document.querySelectorAll('.calibration-view-head button')[1]; if(!b||b.disabled) return false; b.click(); return true; })()")
            wait_for(lambda: js(driver, "document.querySelectorAll('.calibration-view-head button')[1]?.textContent.includes('已核对') && !document.querySelector('[name=cal-L-elbow-y]').disabled"), 15, "side view marked reviewed")
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay')?.dataset.status") == "ready", 15, "reviewed markers ready")
            assert js(driver, "document.querySelector('.calibration-footer-actions .btn-primary')?.disabled === true"), "unchecked confirmation must not bind"
            assert set_field(driver, "calibration-confirm", True), "confirm checkbox unavailable"
            wait_for(lambda: js(driver, "document.querySelector('.calibration-footer-actions .btn-primary')?.disabled === false"), 10, "confirm button enabled")
            pending_confirm = api_get(f"/api/assets/{asset_id}/rig-calibration?version_name=v0001")["drafts"][0]
            assert not pending_confirm["user_confirmed"], pending_confirm
            assert len(api_get(f"/api/assets/{asset_id}")["versions"]) == 1 and len(api_get("/api/jobs")) == 0
            driver.screenshot(SCREEN_DIR / "was_round11_batch4_calibration_confirmed_1440x849.png")
            assert len(api_get(f"/api/assets/{asset_id}")["versions"]) == 1 and len(api_get("/api/jobs")) == 0

            # 480px dark and light layouts: visible card, internal scroll, footer reachable.
            driver.set_viewport(480, 849)
            wait_for(lambda: js(driver, "innerWidth") == 480, 10, "480 viewport")
            time.sleep(0.35)
            small_dark = overlay_layout(driver)
            assert small_dark["cardWithinViewport"] and not small_dark["cardWithinWrap"], small_dark
            assert small_dark["noHorizontalOverflow"] and small_dark["footerVisibleAfterScroll"], small_dark
            driver.screenshot(SCREEN_DIR / "was_round11_batch4_calibration_480x849.png")
            js(driver, "document.documentElement.dataset.theme = 'light'")
            time.sleep(0.25)
            small_light = overlay_layout(driver)
            assert small_light["cardWithinViewport"] and small_light["noHorizontalOverflow"] and small_light["footerVisibleAfterScroll"], small_light
            rgb = [int(v) for v in re.findall(r"\d+", small_light["cardBg"])[:3]]
            assert sum(rgb) >= 600, small_light
            driver.screenshot(SCREEN_DIR / "was_round11_batch4_calibration_480x849_light.png")
            js(driver, "document.documentElement.dataset.theme = 'dark'")
            driver.set_viewport(1440, 849)
            wait_for(lambda: js(driver, "innerWidth") == 1440, 10, "restore 1440 viewport")
            time.sleep(0.3)

            # Explicit confirm performs the real Blender 5.3.1 + Godot 4.8 bind.
            assert click_in(driver, ".calibration-footer-actions button", "确认标记并绑定"), "confirm and bind missing"
            wait_for(lambda: js(driver, "document.querySelector('.calibration-overlay') === null && [...document.querySelectorAll('button')].some(b => (b.textContent || '').includes('生成新绑定版本'))"), 120, "confirmed calibration bind completed")
            detail = api_get(f"/api/assets/{asset_id}")
            assert detail["latest_version"] == "v0002", detail.get("latest_version")
            versions = {item["version"]: item for item in detail["versions"]}
            assert set(versions) == {"v0001", "v0002"}, versions.keys()
            rig_row = versions["v0002"]
            manifest = rig_row.get("manifest") or {}
            rig = manifest.get("rig") or {}
            assert rig.get("calibration_markers_applied") is True, rig
            assert rig.get("pre_bind_calibration", {}).get("status") == "confirmed", rig.get("pre_bind_calibration")
            assert rig.get("pre_bind_calibration", {}).get("manual_markers_changed") is True
            assert rig.get("pre_bind_calibration", {}).get("user_confirmed") is True
            assert rig.get("pre_bind_calibration", {}).get("auto_accepted") is False
            assert rig.get("pre_bind_calibration", {}).get("views_reviewed") == ["front", "side"]
            assert rig.get("user_confirmed") is True and rig.get("auto_accepted") is False
            assert rig.get("pre_bind_calibration", {}).get("provisional_reference", {}).get("is_gate") is False
            jobs = api_get("/api/jobs")
            assert len(jobs) == 1 and jobs[0]["type"] == "rig" and jobs[0]["state"] == "passed", jobs
            driver.screenshot(SCREEN_DIR / "was_round11_batch4_rig_bound_1440x849.png")
            assert sha256(FIXTURE) == fixture_sha
            assert sha256(local) == local_sha
            assert not driver.errors, driver.errors
            print("ROUND11_BATCH4_CALIBRATION_UI_OK " + json.dumps({
                "latest_version": detail["latest_version"],
                "original_fixture_sha256": fixture_sha,
                "workspace_source_sha256": local_sha,
                "ready_layout": ready_layout,
                "blocked_layout": blocked_layout,
                "small_dark": small_dark,
                "small_light": small_light,
                "pre_bind_calibration": rig.get("pre_bind_calibration"),
                "screenshots": sorted(str(path) for path in SCREEN_DIR.glob("was_round11_batch4_*.png")),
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
