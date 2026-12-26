#!/usr/bin/env python3
"""Targeted browser assertions for WAS-003/010/011/012 and WS ticket auth.

Uses a temporary workspace and the local mock/simulated backend only. It does not
call paid providers or inspect memory usage; lifecycle assertions are based on
observable render-loop/audio/object-URL counters exposed by the frontend.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, choose_asset, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
SCREEN_DIR = REPO / "build" / "warfire_asset_studio_ui" / "remediation"
TOKEN = "was-remediation-ui-token"
API_PORT = int(os.environ.get("WAS_REMEDIATION_API_PORT", "8773"))
WEB_PORT = int(os.environ.get("WAS_REMEDIATION_WEB_PORT", "1432"))
CDP_PORT = int(os.environ.get("WAS_REMEDIATION_CDP_PORT", "9336"))


def api_request(path: str, *, method: str = "GET", payload: Any = None, raw: bytes | None = None) -> Any:
    url = f"http://127.0.0.1:{API_PORT}{path}"
    headers = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}
    data = raw
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=20) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else None


def import_fixture(filename: str, name: str, kind: str) -> dict[str, Any]:
    path = REPO / "WarfireAssetStudio" / "examples" / filename
    query = urllib.parse.urlencode({"filename": filename, "name": name, "kind": kind})
    return api_request(f"/api/assets/import?{query}", method="POST", raw=path.read_bytes())


def wait_api_job(job_id: str, timeout: float = 45.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = api_request(f"/api/jobs/{job_id}")
        if job.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
            return job
        time.sleep(0.15)
    raise TimeoutError(job_id)


def wait_js(driver: CDP, expression: str, timeout: float, label: str) -> Any:
    return wait_for(lambda: driver.js(expression, await_promise=False), timeout, label, interval=0.08)


def lifecycle(driver: CDP) -> dict[str, Any]:
    value = driver.js("window.__WAS_LIFECYCLE__ || {}", await_promise=False)
    return value if isinstance(value, dict) else {}


def mask_hash(driver: CDP) -> int:
    value = driver.js("""(() => {
      const c = document.querySelector('.mask-canvas');
      if (!c || !c.width) return 0;
      const d = c.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, c.width, c.height).data;
      let h = 2166136261;
      for (let i = 0; i < d.length; i += 1) h = Math.imul(h ^ d[i], 16777619);
      return h >>> 0;
    })()""", await_promise=False)
    return int(value or 0)


def paint_mask_stroke(driver: CDP, pointer_id: int = 27) -> dict[str, Any]:
    return driver.js(f"""(async () => {{
      const c = document.querySelector('.mask-canvas');
      if (!c || !c.width) return {{ ok: false, reason: 'missing-canvas' }};
      const ctx = c.getContext('2d', {{ willReadFrequently: true }});
      const img = ctx.getImageData(0, 0, c.width, c.height);
      let px = -1, py = -1;
      for (let y = 0; y < c.height && py < 0; y += 1) {{
        for (let x = 0; x < c.width; x += 1) {{
          const idx = (y * c.width + x) * 4;
          if (img.data[idx + 3] > 180 && img.data[idx] < 250) {{ px = x; py = y; break; }}
        }}
      }}
      if (px < 0) {{
        for (let y = 0; y < c.height && py < 0; y += 1) {{
          for (let x = 0; x < c.width; x += 1) {{
            if (img.data[(y * c.width + x) * 4 + 3] > 180) {{ px = x; py = y; break; }}
          }}
        }}
      }}
      if (px < 0) return {{ ok: false, reason: 'no-mask-coverage' }};
      const rect = c.getBoundingClientRect();
      const cx = rect.left + (px + 0.5) / c.width * rect.width;
      const cy = rect.top + (py + 0.5) / c.height * rect.height;
      c.dispatchEvent(new PointerEvent('pointerdown', {{ clientX: cx, clientY: cy, pointerId: {pointer_id}, bubbles: true, pointerType: 'mouse' }}));
      c.dispatchEvent(new PointerEvent('pointermove', {{ clientX: cx + Math.max(1, rect.width / c.width), clientY: cy, pointerId: {pointer_id}, bubbles: true, pointerType: 'mouse' }}));
      c.dispatchEvent(new PointerEvent('pointerup', {{ clientX: cx + Math.max(1, rect.width / c.width), clientY: cy, pointerId: {pointer_id}, bubbles: true, pointerType: 'mouse' }}));
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const after = ctx.getImageData(0, 0, c.width, c.height).data;
      let changed = 0;
      for (let i = 0; i < after.length; i += 1) if (after[i] !== img.data[i]) changed += 1;
      let h = 2166136261;
      for (let i = 0; i < after.length; i += 1) h = Math.imul(h ^ after[i], 16777619);
      const undo = [...document.querySelectorAll('.team-inspector button')].find(b => (b.textContent || '').includes('撤销'));
      return {{ ok: changed > 0, changed, hash: h >>> 0, undoText: undo?.textContent || '' }};
    }})()""", await_promise=True)


def parse_rgb(value: str) -> tuple[int, int, int] | None:
    import re
    match = re.search(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", value or "")
    return tuple(int(match.group(i)) for i in (1, 2, 3)) if match else None  # type: ignore[return-value]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-workspace", action="store_true")
    args = parser.parse_args()

    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="was_frontend_remediation_"))
    workspace = temp_dir / "workspace"
    chrome_profile = temp_dir / "chrome-profile"
    backend: subprocess.Popen | None = None
    vite: subprocess.Popen | None = None
    chrome_proc: subprocess.Popen | None = None
    driver: CDP | None = None
    try:
        env_backend = os.environ.copy()
        env_backend.update({
            "WAS_PORT": str(API_PORT),
            "WAS_API_TOKEN": TOKEN,
            "WAS_WORKSPACE": str(workspace),
            "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT},tauri://localhost,http://tauri.localhost,https://tauri.localhost",
        })
        backend = subprocess.Popen(
            [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health", TOKEN).get("ok") is True, 25, "backend health")

        rig_import = import_fixture("mannequin_rig.glb", "Remediation Rig", "humanoid")
        static_import = import_fixture("mannequin_static.glb", "Remediation Static", "humanoid")
        rig_id = rig_import["asset"]["id"]
        static_id = static_import["asset"]["id"]
        version_source = REPO / "WarfireAssetStudio" / "baseline" / "cases" / "static.glb"
        version_query = urllib.parse.urlencode({"filename": version_source.name, "name": "Remediation Versioned", "kind": "building"})
        version_asset = api_request(f"/api/assets/import?{version_query}", method="POST", raw=version_source.read_bytes())["asset"]
        version_id = version_asset["id"]
        static_export_job = api_request("/api/jobs", method="POST", payload={"type": "static_export", "asset_id": version_id, "params": {}})
        static_export_done = wait_api_job(static_export_job["id"])
        if static_export_done.get("state") != "passed":
            raise RuntimeError(f"versioned fixture static export failed: {static_export_done}")
        version_detail = api_request(f"/api/assets/{version_id}")
        render_response = api_request(
            f"/api/assets/{version_id}/renders",
            method="POST",
            payload={
                "source_version": version_detail["latest_version"],
                "action": "static",
                "fps": 1,
                "frame_size": 32,
                "supersample": 1,
                "loop": False,
                "directions": ["S"],
                "mask_mode": "combined",
                "mask_material_indices": [],
                "mask_z_min_frac": 0.34,
                "mask_z_max_frac": 0.68,
                "samples": 1,
            },
        )
        render_job = wait_api_job(render_response["job"]["id"], 90.0)
        if render_job.get("state") != "passed":
            raise RuntimeError(f"32px team-color render fixture failed: {render_job}")
        render_id = render_response["render"]["id"]
        timeline = api_request(f"/api/assets/{rig_id}/versions/v0001/timeline?action=elbow_test")
        sounds = timeline.get("sounds") or []
        if not sounds:
            raise RuntimeError("expected at least one local sound fixture for lifecycle audio assertion")
        api_request(
            f"/api/assets/{rig_id}/versions/v0001/timeline",
            method="PUT",
            payload={
                "action": "elbow_test",
                "events": [{
                    "time_seconds": 0.25,
                    "event_type": "step",
                    "label": "remediation life-cycle probe",
                    "sound_id": sounds[0]["id"],
                    "target": {},
                }],
            },
        )

        env_vite = os.environ.copy()
        env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
        env_vite.update({
            "VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}",
            "VITE_WAS_TOKEN": TOKEN,
        })
        vite = subprocess.Popen(
            ["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"], cwd=str(APP_DIR / "frontend"),
            env=env_vite, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 25, "vite dev")

        chrome_proc = subprocess.Popen([
            CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
            f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={chrome_profile}", "--window-size=1440,900",
            f"http://127.0.0.1:{WEB_PORT}/#/library",
        ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(
            lambda: next((t for t in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if t.get("type") == "page"), None),
            20, "chrome page",
        )
        driver = CDP(page["webSocketDebuggerUrl"])
        driver.wait_selector(".app-shell", 20)
        driver.wait_selector(".asset-card", 20, 2)

        # Verify the browser opens the event stream with a one-time ticket, never a long-lived token query.
        driver.send("Page.addScriptToEvaluateOnNewDocument", {
            "source": """
              (() => {
                const Original = window.WebSocket;
                window.__wasWsUrls = [];
                class TrackingWebSocket extends Original {
                  constructor(url, protocols) {
                    window.__wasWsUrls.push(String(url));
                    super(url, protocols);
                  }
                }
                Object.setPrototypeOf(TrackingWebSocket, Original);
                window.WebSocket = TrackingWebSocket;
              })();
            """,
        })
        driver.send("Page.reload", {})
        driver.wait_selector(".app-shell", 20)
        driver.wait_selector(".asset-card", 20, 2)
        wait_js(driver, "document.body.innerText.includes('事件已连接')", 12, "ticketed websocket connected")
        ws_urls = driver.js("window.__wasWsUrls || []", await_promise=False) or []
        api_ws = [url for url in ws_urls if "/api/ws?" in str(url) or str(url).endswith("/api/ws")]
        if not api_ws:
            raise RuntimeError(f"no /api/ws URL observed: {ws_urls}")
        if any("token=" in url for url in api_ws):
            raise RuntimeError(f"long-lived token leaked into WebSocket URL: {api_ws}")
        if not any("ticket=" in url for url in api_ws):
            raise RuntimeError(f"WebSocket URL did not use ticket query: {api_ws}")

        # WAS-003: disabled top-bar save and Ctrl/Cmd+S must not fabricate persistence or issue a request.
        save_state = driver.js("""(() => {
          const b = document.querySelector('.titlebar button[aria-label^="保存"]');
          return b ? { disabled: b.disabled, title: b.title, label: b.getAttribute('aria-label') } : null;
        })()""", await_promise=False)
        if not save_state or not save_state.get("disabled") or "已持久化" in str(save_state):
            raise RuntimeError(f"top-bar save is not safely disabled: {save_state}")
        driver.js("""(() => {
          window.__wasFetchCount = 0;
          window.__wasSaveFetchDelta = 0;
          const original = window.fetch.bind(window);
          window.fetch = (...args) => { window.__wasFetchCount += 1; return original(...args); };
          const before = window.__wasFetchCount;
          window.dispatchEvent(new KeyboardEvent('keydown', { key: 's', metaKey: true, bubbles: true }));
          window.__wasSaveFetchDelta = window.__wasFetchCount - before;
        })()""", await_promise=False)
        time.sleep(0.35)
        save_probe = driver.js("({saveFetchDelta: window.__wasSaveFetchDelta, fetchCount: window.__wasFetchCount, text: document.querySelector('.toast-stack')?.innerText || ''})", await_promise=False)
        if save_probe.get("saveFetchDelta") != 0 or "已持久化" in str(save_probe.get("text")) or "写入本地 SQLite" in str(save_probe.get("text")):
            raise RuntimeError(f"Ctrl+S still fakes persistence or makes a request: {save_probe}")

        # Select the rigged fixture for model/animation pages.
        choose_asset(driver, "Remediation Rig")
        wait_js(driver, "(document.querySelector('.library-preview')?.innerText || '').includes('Remediation Rig')", 8, "rig preview selected")

        # WAS-048 equipment draft joins the same asset-tab guard and multi-save path.
        driver.js("location.hash = '#/model/equipment'", await_promise=False)
        driver.wait_selector(".phase-model-page", 15)
        driver.wait_selector(".equipment-tile", 15)
        if not driver.click_text(".equipment-tile", "青铜短剑"):
            raise RuntimeError("equipment tile missing for unsaved-guard probe")
        wait_js(driver, "document.querySelectorAll('.assembly-item').length >= 1", 8, "equipment draft changed")
        wait_js(driver, "!!document.querySelector('.app-tab.active .tab-dirty')", 6, "equipment draft dirty marker")
        if not driver.js("(() => { const c = document.querySelector('.app-tab.active .tab-close'); if (!c) return false; c.click(); return true })()", await_promise=False):
            raise RuntimeError("active equipment tab close button missing")
        driver.wait_selector(".unsaved-modal", 8)
        equipment_guard_text = str(driver.js("document.querySelector('.unsaved-modal')?.innerText || ''", await_promise=False))
        if "装备装配草稿" not in equipment_guard_text:
            raise RuntimeError(f"equipment guard missing from unsaved modal: {equipment_guard_text}")
        if not driver.click_text(".unsaved-modal button", "取消"):
            raise RuntimeError("equipment guard cancel button missing")
        wait_js(driver, "!document.querySelector('.unsaved-modal') && !!document.querySelector('.app-tab.active .tab-dirty')", 6, "equipment cancel preserved dirty tab")

        # SUP2-05/SUP2-07/WAS-011: a second asset tab must not overwrite the first tab's bound asset or draft.
        driver.wait_selector(".phase-viewer .glb-viewer", 20)
        wait_js(driver, "!document.querySelector('.phase-viewer .glb-overlay')", 20, "rig equipment viewer loaded")
        driver.js("""(() => {
          window.__wasNetworkLog = [];
          window.__wasFetchTrackerBase = window.fetch.bind(window);
          window.fetch = (...args) => {
            const input = args[0];
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            window.__wasNetworkLog.push({ url, method: String((args[1] && args[1].method) || 'GET').toUpperCase() });
            return window.__wasFetchTrackerBase(...args);
          };
        })()""", await_promise=False)
        if not driver.click_text(".app-tab", "资产库"):
            raise RuntimeError("library tab missing for multi-asset isolation probe")
        driver.wait_hash("#/library", 10)
        driver.wait_selector(".library-page", 15)
        choose_asset(driver, "Remediation Static")
        wait_js(driver, "(document.querySelector('.library-preview')?.innerText || '').includes('Remediation Static')", 8, "second asset selected")
        if not driver.click_text(".library-preview button", "进入模型制作"):
            raise RuntimeError("second asset enter-model button missing")
        driver.wait_hash("#/model/inspect", 10)
        driver.wait_selector(".inspect-page", 15)
        driver.js("location.hash = '#/model/equipment'", await_promise=False)
        driver.wait_hash("#/model/equipment", 10)
        driver.wait_selector(".phase-model-page", 15)
        wait_js(driver, "(document.querySelector('.phase-center .badge')?.innerText || '').includes('Remediation Static')", 10, "second equipment tab displays its bound asset")
        wait_js(driver, "!document.querySelector('.phase-viewer .glb-overlay')", 20, "second equipment viewer loaded")
        guards = driver.js("window.__WAS_TAB_GUARDS__ || []", await_promise=False) or []
        equipment_guards = [item for item in guards if isinstance(item, dict) and item.get("path") == "/model/equipment"]
        equipment_keys = [item.get("key") for item in equipment_guards]
        equipment_asset_ids = {item.get("assetId") for item in equipment_guards}
        if len(equipment_guards) < 2 or len(equipment_keys) != len(set(equipment_keys)) or not {rig_id, static_id}.issubset(equipment_asset_ids):
            raise RuntimeError(f"multi-asset equipment guards missing or colliding: {equipment_guards}")
        rig_guard = next((item for item in equipment_guards if item.get("assetId") == rig_id), None)
        if not rig_guard or not rig_guard.get("dirty"):
            raise RuntimeError(f"background rig draft was cleared by choosing another asset: {equipment_guards}")
        before_reactivate = lifecycle(driver)
        driver.js("window.__wasNetworkLog = []", await_promise=False)
        if not driver.click_text(".app-tab", "Remediation Rig"):
            raise RuntimeError("rig tab missing after multi-asset switch")
        driver.wait_hash("#/model/equipment", 10)
        wait_js(driver, "(document.querySelector('.app-tab.active')?.innerText || '').includes('Remediation Rig')", 8, "rig tab reactivated")
        wait_js(driver, "document.querySelectorAll('.assembly-item').length >= 1", 8, "rig equipment draft preserved after switching asset tabs")
        wait_js(driver, "!!document.querySelector('.app-tab.active .tab-dirty')", 6, "rig dirty marker preserved")
        wait_for(lambda: lifecycle(driver).get("activeRenderLoops", 0) >= 1, 8, "reactivated rig equipment viewer")
        after_reactivate = lifecycle(driver)
        if int(after_reactivate.get("blobUrlsCreated", 0)) != int(before_reactivate.get("blobUrlsCreated", 0)):
            raise RuntimeError(f"reactivating cached rig tab re-downloaded/rebuilt its model: before={before_reactivate} after={after_reactivate}")
        network = driver.js("window.__wasNetworkLog || []", await_promise=False) or []
        rig_model_requests = [item for item in network if f"/api/assets/{rig_id}/versions/" in str(item.get("url")) and "/file" in str(item.get("url"))]
        if rig_model_requests:
            raise RuntimeError(f"background rig GLB was re-requested on tab switch: {rig_model_requests}")
        # WAS-011 residual: exercise >8 cached views without pre-visiting routes
        # that later probes require fresh (rig Animation/Inspect/Export and the
        # context pages). Existing cached views: library, rig Equipment, static
        # Inspect, static Equipment. Add rig rigging/mounts/team-color, then
        # switch to the static tab and add five static-only views. With the old
        # fixed KeepAlive :max=8 the earliest rig Equipment view would be
        # LRU-evicted and its unsaved draft lost; the dynamic limit keeps it.
        for route, selector in (
            ("/model/rigging", ".rig-page"),
            ("/model/mounts", ".mounts-page"),
            ("/render/team-color", ".team-page"),
        ):
            driver.js(f"location.hash = '#{route}'", await_promise=False)
            driver.wait_selector(selector, 20)
        if not driver.click_text(".app-tab", "Remediation Static"):
            raise RuntimeError("static tab missing for >8 KeepAlive pressure probe")
        driver.wait_hash("#/model/equipment", 10)
        driver.wait_selector(".phase-model-page", 20)
        wait_js(driver, "(document.querySelector('.phase-center .badge')?.innerText || '').includes('Remediation Static')", 10, "static equipment active for KeepAlive pressure probe")
        for route, selector in (
            ("/model/rigging", ".rig-page"),
            ("/model/mounts", ".mounts-page"),
            ("/animation", ".animation-page"),
            ("/render/team-color", ".team-page"),
            ("/render/export", ".export-page"),
        ):
            driver.js(f"location.hash = '#{route}'", await_promise=False)
            driver.wait_selector(selector, 20)
        if not driver.click_text(".app-tab", "Remediation Rig"):
            raise RuntimeError("rig tab missing after >8 KeepAlive pressure probe")
        # Wait for the rig tab's remembered route push to land (current static
        # route is /render/export, rig's is /render/team-color), proving
        # activateTab has finished before navigating to Equipment.
        driver.wait_hash("#/render/team-color", 10)
        driver.wait_selector(".team-page", 20)
        wait_js(driver, "(document.querySelector('.app-tab.active')?.innerText || '').includes('Remediation Rig')", 10, "rig tab active after KeepAlive pressure probe")
        driver.js("location.hash = '#/model/equipment'", await_promise=False)
        driver.wait_hash("#/model/equipment", 10)
        driver.wait_selector(".phase-model-page", 20)
        wait_js(driver, "(document.querySelector('.phase-center .badge')?.innerText || '').includes('Remediation Rig')", 10, "rig equipment view restored after >8 cached views")
        wait_js(driver, "document.querySelectorAll('.assembly-item').length >= 1 && !!document.querySelector('.app-tab.active .tab-dirty')", 10, "rig equipment draft survived >8 KeepAlive cache pressure")

        keepalive_before_close = driver.js("window.__WAS_KEEP_ALIVE__ || null", await_promise=False)
        disposed_before_close = lifecycle(driver).get("disposedModels", 0)
        closed_extra_tab = driver.js("""(() => {
          const tab = [...document.querySelectorAll('.app-tab')].find(t => (t.textContent || '').includes('Remediation Static'));
          const close = tab?.querySelector('.tab-close');
          if (!close) return false;
          close.click();
          return true;
        })()""", await_promise=False)
        if not closed_extra_tab:
            raise RuntimeError("could not close the temporary second asset tab")
        wait_js(driver, "![...document.querySelectorAll('.app-tab')].find(t => (t.textContent || '').includes('Remediation Static'))", 8, "temporary second asset tab closed")
        pruned_keepalive = wait_js(driver, f"""(() => {{
          const ka = window.__WAS_KEEP_ALIVE__;
          if (!ka) return null;
          const live = ka.liveKeys || [];
          const staticKey = {json.dumps(static_id)};
          const rigKey = {json.dumps(rig_id)};
          const staticGone = !live.some(key => String(key).endsWith(':' + staticKey));
          const rigAlive = live.some(key => String(key).endsWith(':' + rigKey));
          return staticGone && rigAlive ? {{ live, unmounted: ka.unmountedCounts || {{}} }} : null;
        }})()""", 10, "closing static tab pruned only its KeepAlive views")
        if not isinstance(pruned_keepalive, dict) or not any(str(key).endswith(':' + static_id) for key in (pruned_keepalive.get('unmounted') or {})):
            raise RuntimeError(f"closed static tab KeepAlive instances were not unmounted: before={keepalive_before_close} after={pruned_keepalive}")
        wait_for(lambda: lifecycle(driver).get("disposedModels", 0) > disposed_before_close, 8, "closed static tab GLB/WebGL resources disposed")
        wait_js(driver, "document.querySelectorAll('.assembly-item').length >= 1 && !!document.querySelector('.app-tab.active .tab-dirty')", 6, "still-open rig draft preserved after static tab prune")

        # SUP2-05: Equipment apply must remain busy through draft save + queued job, and reject duplicate submits/edits.
        driver.js(f"""(() => {{
          window.__wasSlowApplyBase = window.fetch;
          window.__wasSlowApplyPostCount = 0;
          window.__wasSlowApplyRelease = null;
          window.__wasSlowApplyReleased = false;
          window.fetch = async (...args) => {{
            const input = args[0];
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            const method = String((args[1] && args[1].method) || 'GET').toUpperCase();
            if (url.includes('/api/assets/{rig_id}/assembly/apply') && method === 'POST') {{
              window.__wasSlowApplyPostCount += 1;
              await new Promise(resolve => {{ window.__wasSlowApplyRelease = () => {{ window.__wasSlowApplyReleased = true; resolve(null); }}; }});
              return new Response(JSON.stringify({{ id: 'slow-apply-forced-job', asset_id: '{rig_id}', type: 'equip', state: 'queued', progress: 0 }}), {{ status: 201, headers: {{ 'Content-Type': 'application/json' }} }});
            }}
            if (url.includes('/api/jobs/slow-apply-forced-job') && method === 'GET') {{
              return new Response(JSON.stringify({{
                id: 'slow-apply-forced-job', asset_id: '{rig_id}', type: 'equip', state: 'failed', progress: 100,
                params: {{}}, result: {{}}, error_code: 'regression', error_message: 'slow-apply-forced-failure',
                created_at: new Date().toISOString(), attempt: 1,
              }}), {{ status: 200, headers: {{ 'Content-Type': 'application/json' }} }});
            }}
            return window.__wasSlowApplyBase(...args);
          }};
        }})()""", await_promise=False)
        if not driver.click_text(".phase-footer button", "应用并复验装配"):
            raise RuntimeError("assembly apply button missing for slow-response probe")
        wait_js(driver, "window.__wasSlowApplyPostCount === 1 && window.__wasSlowApplyReleased === false", 12, "slow apply request entered pending state")
        wait_js(driver, "(() => { const b = document.querySelector('.phase-footer .btn-primary'); return !!b && b.disabled && b.textContent.includes('处理中'); })()", 6, "apply button stays busy during pending job")
        wait_js(driver, "[...document.querySelectorAll('.equipment-tile')].every(b => b.disabled)", 6, "equipment tiles locked during apply")
        item_count_during_apply = int(driver.js("document.querySelectorAll('.assembly-item').length", await_promise=False) or 0)
        driver.js("document.querySelector('.phase-footer .btn-primary')?.click()", await_promise=False)
        wait_js(driver, "window.__wasSlowApplyPostCount === 1", 3, "duplicate apply click rejected")
        driver.js("window.__wasSlowApplyRelease && window.__wasSlowApplyRelease()", await_promise=False)
        wait_js(driver, "window.__wasSlowApplyReleased === true", 5, "slow apply released")
        wait_js(driver, "document.querySelector('.phase-model-page .phase-banner.error')?.innerText.includes('slow-apply-forced-failure')", 10, "apply failure surfaced without success")
        wait_js(driver, "(() => { const b = document.querySelector('.phase-footer .btn-primary'); return !!b && !b.disabled && !b.textContent.includes('处理中'); })()", 10, "apply busy released after terminal failure")
        failed_apply_toasts = str(driver.js("document.querySelector('.toast-stack')?.innerText || ''", await_promise=False))
        if "已完成并复验" in failed_apply_toasts or int(driver.js("window.__wasSlowApplyPostCount", await_promise=False) or 0) != 1:
            raise RuntimeError(f"failed assembly apply fabricated success or duplicated submit: {failed_apply_toasts}")
        if int(driver.js("document.querySelectorAll('.assembly-item').length", await_promise=False) or 0) != item_count_during_apply:
            raise RuntimeError("equipment draft changed while apply was busy")
        driver.js("window.fetch = window.__wasSlowApplyBase", await_promise=False)
        # Re-dirty the draft after the failed apply persisted the first item; the later save-and-close guard still needs to exercise both guards.
        if not driver.click_text(".equipment-tile", "木盾"):
            raise RuntimeError("wood shield tile missing after slow apply probe")
        wait_js(driver, "document.querySelectorAll('.assembly-item').length >= 2 && !!document.querySelector('.app-tab.active .tab-dirty')", 8, "equipment draft dirty again after failed apply probe")

        # WAS-010 / SUP2-05: a failed timeline load must clear stale events and not leave a savable old timeline.
        driver.js("""(() => {
          window.__wasTimelineFailBase = window.fetch;
          window.__wasTimelineFailPending = true;
          window.fetch = async (...args) => {
            const input = args[0];
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            const method = String((args[1] && args[1].method) || 'GET').toUpperCase();
            if (window.__wasTimelineFailPending && method === 'GET' && url.includes('/timeline?')) {
              window.__wasTimelineFailPending = false;
              return new Response(JSON.stringify({ detail: 'timeline-load-forced-failure' }), {
                status: 500,
                headers: { 'Content-Type': 'application/json' },
              });
            }
            return window.__wasTimelineFailBase(...args);
          };
        })()""", await_promise=False)
        driver.js("location.hash = '#/animation'", await_promise=False)
        driver.wait_selector(".animation-page", 15)
        driver.wait_selector(".animation-stage .glb-viewer", 15)
        wait_js(driver, "document.querySelector('.animation-props .phase-banner.error')?.innerText.includes('timeline-load-forced-failure')", 10, "failed timeline load surfaced")
        wait_js(driver, "document.querySelectorAll('.animation-props .event-item').length === 0", 6, "failed timeline switch cleared old events")
        driver.js("window.fetch = window.__wasTimelineFailBase", await_promise=False)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) >= 1", 8, "animation render loop")
        animation_buttons = driver.js("""[...document.querySelectorAll('.animation-page button')].map(b => ({text: (b.textContent || '').trim(), disabled: b.disabled}))""", await_promise=False) or []
        apply_button = next((b for b in animation_buttons if "应用" in b["text"] and "动作" in b["text"]), None)
        if not apply_button or not apply_button["disabled"] or "未开放" not in apply_button["text"]:
            raise RuntimeError(f"fake animation apply button is not disabled with reason: {apply_button}")
        save_timeline = next((b for b in animation_buttons if "保存事件与音效" in b["text"]), None)
        if not save_timeline or save_timeline["disabled"]:
            raise RuntimeError(f"real timeline save button unexpectedly disabled: {save_timeline}")

        driver.js("location.hash = '#/model/inspect'", await_promise=False)
        driver.wait_selector(".inspect-page", 15)
        inspect_buttons = driver.js("""[...document.querySelectorAll('.inspect-page button')].map(b => ({text: (b.textContent || '').trim(), disabled: b.disabled}))""", await_promise=False) or []
        locate = next((b for b in inspect_buttons if "定位" in b["text"]), None)
        center = next((b for b in inspect_buttons if "居中" in b["text"]), None)
        if not locate or not locate["disabled"] or not center or not center["disabled"]:
            raise RuntimeError(f"inspect fake controls must be disabled: locate={locate}, center={center}")
        inspect_text = driver.js("document.querySelector('.inspect-page')?.innerText || ''", await_promise=False)
        if "修复前后对比" in inspect_text or "定位问题" in inspect_text:
            raise RuntimeError("inspect page still claims unavailable comparison/localization")

        # SUP2-05: a failed inspect job must never produce the success toast or refresh-success path.
        had_inspect_success_before = "模型检查已更新" in str(driver.js("document.querySelector('.toast-stack')?.innerText || ''", await_promise=False))
        driver.js(f"""(() => {{
          window.__wasInspectFailBase = window.fetch;
          window.__wasInspectFailJobId = '';
          window.__wasInspectFailCaptured = false;
          window.fetch = async (...args) => {{
            const input = args[0];
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            const method = String((args[1] && args[1].method) || 'GET').toUpperCase();
            const response = await window.__wasInspectFailBase(...args);
            if (url.endsWith('/api/jobs') && method === 'POST') {{
              try {{
                const body = JSON.parse(String((args[1] && args[1].body) || '{{}}'));
                if (body.type === 'inspect') {{
                  const data = await response.clone().json();
                  window.__wasInspectFailJobId = data.id || '';
                }}
              }} catch {{}}
            }} else if (window.__wasInspectFailJobId && url.includes('/api/jobs/' + window.__wasInspectFailJobId) && method === 'GET' && !window.__wasInspectFailCaptured) {{
              window.__wasInspectFailCaptured = true;
              try {{
                const data = await response.clone().json();
                data.state = 'failed';
                data.error_code = 'regression_inspect_failure';
                data.error_message = 'inspect-forced-failure';
                return new Response(JSON.stringify(data), {{ status: 200, headers: {{ 'Content-Type': 'application/json' }} }});
              }} catch {{}}
            }}
            return response;
          }};
        }})()""", await_promise=False)
        if not driver.click_text(".inspect-settings button", "重新检测"):
            raise RuntimeError("inspect recheck button missing for failure probe")
        wait_js(driver, "document.querySelector('.toast-stack')?.innerText.includes('inspect-forced-failure')", 10, "inspect failure toast")
        wait_js(driver, "(() => { const b = [...document.querySelectorAll('.inspect-settings button')].find(x => x.textContent.includes('重新检测')); return !!b && !b.disabled && !b.textContent.includes('正在'); })()", 8, "inspect busy released after failure")
        inspect_toast_text = str(driver.js("document.querySelector('.toast-stack')?.innerText || ''", await_promise=False))
        if not had_inspect_success_before and "模型检查已更新" in inspect_toast_text:
            raise RuntimeError(f"failed inspect job still showed success toast: {inspect_toast_text}")
        driver.js("window.fetch = window.__wasInspectFailBase", await_promise=False)

        driver.js("location.hash = '#/render/export'", await_promise=False)
        driver.wait_selector(".export-page", 15)
        export_state = driver.js("""(() => {
          const selects = [...document.querySelectorAll('.export-settings select')];
          const toggles = [...document.querySelectorAll('.export-settings .toggle')];
          const preview = [...document.querySelectorAll('.export-page button')].find(b => (b.textContent || '').includes('预览图集'));
          return {
            fixedSelectsDisabled: selects.slice(0, 2).every(s => s.disabled),
            fixedTogglesDisabled: toggles.slice(0, 3).every(t => t.disabled),
            previewEnabled: !!preview && !preview.disabled,
            text: document.querySelector('.export-page')?.innerText || '',
          };
        })()""", await_promise=False)
        if not export_state or not export_state.get("fixedSelectsDisabled") or not export_state.get("fixedTogglesDisabled"):
            raise RuntimeError(f"export non-consumed controls remain editable: {export_state}")
        if not export_state.get("previewEnabled"):
            raise RuntimeError(f"real atlas preview API entry was incorrectly disabled: {export_state}")
        if "P3" in str(export_state.get("text")):
            raise RuntimeError("export page still contains contradictory P3 stage claim")

        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        tool_buttons = driver.js("""[...document.querySelectorAll('.settings-page .tool-configure')].map(b => ({text: (b.textContent || '').trim(), disabled: b.disabled, title: b.title}))""", await_promise=False) or []
        enabled_configs = [b["text"] for b in tool_buttons if not b["disabled"]]
        disabled_configs = [b for b in tool_buttons if b["disabled"]]
        if enabled_configs.count("配置路径") != 2 or enabled_configs.count("配置清单") != 2:
            raise RuntimeError(f"configurable core/optional tool entries missing: {tool_buttons}")
        if len(disabled_configs) < 2 or not all(b["title"] for b in disabled_configs):
            raise RuntimeError(f"prohibited tool entries must stay disabled with reasons: {disabled_configs}")
        if not driver.click_text(".settings-page .tool-configure:not([disabled])", "配置路径"):
            raise RuntimeError("Blender/Godot path configuration button missing")
        driver.wait_selector(".tool-config-modal", 8)
        config_modal_text = str(driver.js("document.querySelector('.tool-config-modal')?.innerText || ''", await_promise=False))
        if "只保存本工作区的路径覆盖" not in config_modal_text or "我确认" not in config_modal_text:
            raise RuntimeError(f"tool path confirmation copy missing: {config_modal_text}")
        if not driver.click_text(".tool-config-modal button", "取消"):
            raise RuntimeError("tool config modal cancel button missing")
        wait_js(driver, "!document.querySelector('.tool-config-modal')", 6, "tool config modal closed")
        settings_text = driver.js("document.querySelector('.settings-page')?.innerText || ''", await_promise=False)
        if "P0–P5 已实现" in settings_text or "P2 接入" in settings_text:
            raise RuntimeError("settings page still contains contradictory completion copy")

        # Settings recheck must surface sub-probe failures instead of claiming refresh succeeded.
        driver.js("document.querySelectorAll('.toast-close').forEach(b => b.click())", await_promise=False)
        wait_js(driver, "document.querySelectorAll('.toast').length === 0", 5, "toasts cleared before settings recheck failure probe")
        driver.js("""(() => {
          window.__wasRecheckBase = window.fetch;
          window.__wasRecheckFailed = false;
          window.fetch = async (...args) => {
            const input = args[0];
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            if (url.includes('/api/generation/providers')) {
              window.__wasRecheckFailed = true;
              return new Response(JSON.stringify({ detail: 'recheck-provider-forced-failure' }), {
                status: 500,
                headers: { 'Content-Type': 'application/json' },
              });
            }
            return window.__wasRecheckBase(...args);
          };
        })()""", await_promise=False)
        if not driver.click_text(".settings-page button", "重新检测"):
            raise RuntimeError("settings recheck button missing for failure probe")
        wait_js(driver, "window.__wasRecheckFailed === true && document.querySelector('.toast-stack')?.innerText.includes('recheck-provider-forced-failure')", 10, "settings recheck surfaced provider failure")
        wait_js(driver, "(() => { const b = [...document.querySelectorAll('.settings-page button')].find(x => x.textContent.includes('重新检测')); return !!b && !b.disabled && !b.textContent.includes('检测中'); })()", 8, "settings recheck busy released after failure")
        recheck_toast = str(driver.js("document.querySelector('.toast-stack')?.innerText || ''", await_promise=False))
        if "环境检测已刷新" in recheck_toast:
            raise RuntimeError(f"settings recheck still claimed success after failure: {recheck_toast}")
        driver.js("window.fetch = window.__wasRecheckBase; document.querySelectorAll('.toast-close').forEach(b => b.click())", await_promise=False)

        # WAS-011: audio + render loop stop on deactivation, resume state when returning.
        driver.js("location.hash = '#/animation'", await_promise=False)
        driver.wait_selector(".animation-stage .glb-viewer", 15)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) >= 1", 8, "reactivated render loop")
        ruler_clicked = driver.js("""(() => {
          const r = document.querySelector('.ruler');
          if (!r) return false;
          const b = r.getBoundingClientRect();
          r.dispatchEvent(new MouseEvent('click', { clientX: b.left + b.width * 0.5, clientY: b.top + 10, bubbles: true }));
          return true;
        })()""", await_promise=False)
        if not ruler_clicked:
            raise RuntimeError("timeline ruler not found")
        time.sleep(0.25)
        timeline_time = str(driver.js("document.querySelector('.timeline-time')?.textContent || ''", await_promise=False))
        if not timeline_time or "0.00" in timeline_time and "0.00 / 0.00" in timeline_time:
            raise RuntimeError(f"timeline seek did not change time: {timeline_time}")

        # SUP2-05: a sound blob resolving after tab deactivation must not create/play an Audio object.
        deferred_audio_before = lifecycle(driver)
        deferred_clicked = driver.js("""(() => {
          window.__wasDeferredSoundFetch = window.fetch;
          window.__wasDeferredSoundStarted = false;
          window.__wasDeferredSoundFinished = false;
          window.__wasDeferredSoundRelease = null;
          window.__wasDeferredSoundPlayCalls = 0;
          window.__wasDeferredSoundOriginalPlay = HTMLMediaElement.prototype.play;
          HTMLMediaElement.prototype.play = function () { window.__wasDeferredSoundPlayCalls += 1; return new Promise(() => {}); };
          window.fetch = (...args) => {
            const input = args[0];
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            if (url.includes('/api/sounds/') && url.includes('/file')) {
              window.__wasDeferredSoundStarted = true;
              return new Promise(resolve => {
                window.__wasDeferredSoundRelease = () => {
                  window.__wasDeferredSoundFinished = true;
                  resolve(new Response(new Uint8Array([82, 73, 70, 70, 36, 0, 0, 0, 87, 65, 86, 69]), {
                    status: 200, headers: { 'Content-Type': 'audio/wav' },
                  }));
                };
              });
            }
            return window.__wasDeferredSoundFetch(...args);
          };
          const b = [...document.querySelectorAll('.animation-page button')].find(x => (x.textContent || '').includes('试听') && !x.disabled);
          if (!b) return false;
          b.click();
          return true;
        })()""", await_promise=False)
        if not deferred_clicked:
            raise RuntimeError("audio preview button missing for deferred-fetch probe")
        wait_js(driver, "window.__wasDeferredSoundStarted === true", 6, "deferred sound fetch started")
        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) === 0", 8, "animation deactivated before sound response")
        driver.js("window.__wasDeferredSoundRelease && window.__wasDeferredSoundRelease()", await_promise=False)
        wait_js(driver, "window.__wasDeferredSoundFinished === true", 6, "deferred sound response released")
        driver.js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))", await_promise=True)
        deferred_audio_snapshot = driver.js("""(() => ({
          playCalls: window.__wasDeferredSoundPlayCalls || 0,
          activeAudio: window.__WAS_LIFECYCLE__?.activeAudio || 0,
          blobCreated: window.__WAS_LIFECYCLE__?.blobUrlsCreated || 0,
        }))()""", await_promise=False)
        if deferred_audio_snapshot.get("playCalls") != 0 or deferred_audio_snapshot.get("activeAudio") != 0 or int(deferred_audio_snapshot.get("blobCreated", 0)) != int(deferred_audio_before.get("blobUrlsCreated", 0)):
            raise RuntimeError(f"stale sound fetch leaked/played after deactivation: before={deferred_audio_before} after={deferred_audio_snapshot}")
        driver.js("""(() => {
          window.fetch = window.__wasDeferredSoundFetch;
          HTMLMediaElement.prototype.play = window.__wasDeferredSoundOriginalPlay;
        })()""", await_promise=False)
        if not driver.click_text(".app-tab", "Remediation Rig"):
            raise RuntimeError("rig tab missing after deferred sound probe")
        driver.wait_hash("#/animation", 10)
        driver.wait_selector(".animation-page", 10)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) >= 1", 8, "render loop resumed after deferred sound probe")

        driver.js("""(() => {
          window.__wasOriginalPlay = HTMLMediaElement.prototype.play;
          HTMLMediaElement.prototype.play = function () { window.__wasPlayCalled = this; return new Promise(() => {}); };
          const b = [...document.querySelectorAll('.animation-page button')].find(x => (x.textContent || '').includes('试听') && !x.disabled);
          if (!b) return false;
          b.click();
          return true;
        })()""", await_promise=False)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeAudio || 0) >= 1", 5, "audio marked active")

        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) === 0 && (window.__WAS_LIFECYCLE__?.activeAudio || 0) === 0", 8, "deactivated viewer/audio stopped")
        driver.js("if (window.__wasOriginalPlay) HTMLMediaElement.prototype.play = window.__wasOriginalPlay", await_promise=False)

        if not driver.click_text(".app-tab", "Remediation Rig"):
            raise RuntimeError("asset tab missing after deactivation")
        driver.wait_hash("#/animation", 10)
        driver.wait_selector(".animation-page", 10)
        wait_js(driver, "!document.querySelector('.animation-props .phase-banner.error') && document.querySelectorAll('.animation-props .event-item').length >= 1", 10, "timeline retried after reactivation")
        restored_time = str(driver.js("document.querySelector('.timeline-time')?.textContent || ''", await_promise=False))
        if restored_time != timeline_time:
            raise RuntimeError(f"tab timeline state was not preserved: before={timeline_time!r} after={restored_time!r}")
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) >= 1", 8, "render loop resumed after tab return")

        # document.hidden must stop the loop.
        driver.js("""(() => {
          Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
          document.dispatchEvent(new Event('visibilitychange'));
        })()""", await_promise=False)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) === 0", 6, "document.hidden stops RAF")
        driver.js("""(() => {
          delete document.hidden;
          document.dispatchEvent(new Event('visibilitychange'));
        })()""", await_promise=False)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) >= 1", 6, "visibility restored RAF")

        # IntersectionObserver: moving the viewer outside the viewport must stop RAF; returning resumes.
        driver.js("document.querySelector('.animation-viewer').style.transform = 'translateY(3000px)'", await_promise=False)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) === 0", 8, "offscreen viewer stops RAF")
        driver.js("document.querySelector('.animation-viewer').style.transform = ''", await_promise=False)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) >= 1", 8, "onscreen viewer resumes RAF")

        # WAS-048: editing creates a dirty marker; closing asks save/discard/cancel.
        before_events = int(driver.js("document.querySelectorAll('.animation-props .event-item').length", await_promise=False) or 0)
        if not driver.click_text(".animation-props button", "新增"):
            raise RuntimeError("timeline event add button missing")
        wait_js(driver, "document.querySelectorAll('.animation-props .event-item').length > " + str(before_events), 6, "timeline event added")
        # WAS-018: drag the selected event marker to a new timeline position.
        drag_result = driver.js("""(() => {
          const marker = document.querySelector('.timeline-event.frame-event.active');
          const track = marker?.closest('.event-track');
          if (!marker || !track) return { ok: false, reason: 'active-unknown' };
          const before = Number(marker.dataset.eventTime || 0);
          const rect = track.getBoundingClientRect();
          const y = rect.top + rect.height / 2;
          const fromX = rect.left + rect.width * 0.15;
          const toX = rect.left + rect.width * 0.88;
          marker.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, clientX: fromX, clientY: y, button: 0, pointerId: 41, pointerType: 'mouse' }));
          window.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: toX, clientY: y, button: 0, pointerId: 41, pointerType: 'mouse' }));
          window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, clientX: toX, clientY: y, button: 0, pointerId: 41, pointerType: 'mouse' }));
          window.__wasTimelineBeforeDrag = before;
          return { ok: true, before };
        })()""", await_promise=False)
        if not drag_result or not drag_result.get("ok"):
            raise RuntimeError(f"timeline marker drag could not start: {drag_result}")
        wait_js(driver, "Number(document.querySelector('.timeline-event.frame-event.active')?.dataset.eventTime || 0) > window.__wasTimelineBeforeDrag + 0.05", 6, "timeline event dragged to new time")
        dragged_time = float(driver.js("Number(document.querySelector('.timeline-event.frame-event.active')?.dataset.eventTime || 0)", await_promise=False) or 0)
        wait_js(driver, "!!document.querySelector('.app-tab .tab-dirty')", 6, "dirty tab marker shown")
        close_rig_tab = """(() => {
          const tab = [...document.querySelectorAll('.app-tab')].find(t => (t.textContent || '').includes('Remediation Rig'));
          const close = tab?.querySelector('.tab-close');
          if (!close) return false;
          close.click();
          return true;
        })()"""
        if not driver.js(close_rig_tab, await_promise=False):
            raise RuntimeError("rig tab close control missing")
        driver.wait_selector(".unsaved-modal", 8)
        unsaved_text = str(driver.js("document.querySelector('.unsaved-modal')?.innerText || ''", await_promise=False))
        if not all(label in unsaved_text for label in ("取消", "放弃更改并关闭", "保存并关闭", "动画事件与音效", "装备装配草稿")):
            raise RuntimeError(f"unsaved close modal is incomplete: {unsaved_text}")
        if not driver.click_text(".unsaved-modal button", "取消"):
            raise RuntimeError("unsaved modal cancel button missing")
        wait_js(driver, "!document.querySelector('.unsaved-modal')", 6, "unsaved modal closed by cancel")
        if not driver.js("!![...document.querySelectorAll('.app-tab')].find(t => (t.textContent || '').includes('Remediation Rig'))", await_promise=False):
            raise RuntimeError("cancel closed the dirty tab")
        if int(driver.js("document.querySelectorAll('.animation-props .event-item').length", await_promise=False) or 0) <= before_events:
            raise RuntimeError("cancel discarded the unsaved timeline edit")
        preserved_time = float(driver.js("Number(document.querySelector('.timeline-event.frame-event.active')?.dataset.eventTime || 0)", await_promise=False) or 0)
        if abs(preserved_time - dragged_time) > 0.011:
            raise RuntimeError(f"cancel lost dragged event time: before={dragged_time} after={preserved_time}")
        if not driver.js(close_rig_tab, await_promise=False):
            raise RuntimeError("rig tab close control missing on second attempt")
        driver.wait_selector(".unsaved-modal", 8)
        if not driver.click_text(".unsaved-modal button", "保存并关闭"):
            raise RuntimeError("unsaved modal save-and-close button missing")
        wait_js(driver, "!document.querySelector('.unsaved-modal')", 8, "save-and-close modal closed")
        wait_js(driver, "![...document.querySelectorAll('.app-tab')].find(t => (t.textContent || '').includes('Remediation Rig'))", 8, "saved tab closed")
        saved_timeline = api_request(f"/api/assets/{rig_id}/versions/v0001/timeline?action=elbow_test")
        saved_new = next((event for event in saved_timeline.get("events") or [] if (event.get("label") or "") == "新事件"), None)
        if saved_new is None:
            raise RuntimeError(f"save-and-close did not persist timeline event: {saved_timeline}")
        if abs(float(saved_new.get("time_seconds") or 0) - dragged_time) > 0.02:
            raise RuntimeError(f"dragged event time was not persisted: dom={dragged_time} api={saved_new}")
        saved_assembly = api_request(f"/api/assets/{rig_id}/assembly")
        if not any(item.get("equipment_id") == "equipment.bronze_sword" for item in saved_assembly.get("items") or []):
            raise RuntimeError(f"save-and-close did not persist equipment draft guard: {saved_assembly}")

        # Switching glbUrl releases the prior cached blob lease.
        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector(".library-page", 15)
        before_release = lifecycle(driver).get("blobLeasesReleased", 0)
        choose_asset(driver, "Remediation Static")
        choose_asset(driver, "Remediation Rig")
        wait_for(lambda: lifecycle(driver).get("blobLeasesReleased", 0) > before_release, 6, "stale blob lease released")
        after_release = lifecycle(driver)
        if after_release.get("activeBlobUrls", 0) > 12:
            raise RuntimeError(f"active blob URL count grew unexpectedly during two-asset switch: {after_release}")

        # R3-12: Compare focused window switches via keyboard while offscreen performance sampling stays paused.
        driver.js("location.hash = '#/compare'", await_promise=False)
        driver.wait_selector(".compare-page", 15)
        driver.wait_selector(".compare-pane .glb-viewer", 15, 2)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) >= 2", 10, "compare viewers running")
        sync_play_off = driver.js("""(() => {
          const label = [...document.querySelectorAll('.compare-head .head-check')].find(item => (item.textContent || '').includes('同步播放'));
          const input = label?.querySelector('input[type=checkbox]');
          if (!input) return null;
          if (input.checked) input.click();
          return { checked: input.checked };
        })()""", await_promise=False)
        if not sync_play_off or sync_play_off.get("checked"):
            raise RuntimeError(f"could not disable Compare sync playback for focus-window probe: {sync_play_off}")
        driver.js("document.querySelector('.compare-pane[data-slot=\"A\"]')?.focus()", await_promise=False)
        wait_js(driver, "document.activeElement?.dataset.slot === 'A' && document.querySelector('.compare-pane[data-slot=\"A\"]')?.dataset.focused === 'true'", 5, "compare focus window A")
        driver.js("document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true }))", await_promise=False)
        wait_js(driver, "document.activeElement?.dataset.slot === 'B' && document.querySelector('.compare-pane[data-slot=\"B\"]')?.dataset.focused === 'true' && document.querySelector('.compare-pane[data-slot=\"A\"]')?.dataset.focused === 'false'", 5, "compare keyboard ArrowRight focuses B")
        driver.js("document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true, cancelable: true }))", await_promise=False)
        wait_js(driver, "document.activeElement?.dataset.slot === 'A'", 5, "compare keyboard ArrowLeft focuses A")
        if not driver.click_text(".window-mode-switch button", "4 窗"):
            raise RuntimeError("compare 4-window switch missing")
        wait_js(driver, "document.querySelector('.compare-page')?.dataset.windowCount === '4' || !!document.querySelector('[data-perf-degraded]')", 8, "compare 4-window switch resolved")
        four_windows_active = bool(driver.js("document.querySelector('.compare-page')?.dataset.windowCount === '4'", await_promise=False))
        compare_perf_kept_paused = False
        if four_windows_active:
            driver.wait_selector(".compare-pane", 8, 4)
            driver.js("document.querySelector('.compare-pane[data-slot=\"A\"]')?.focus()", await_promise=False)
            driver.js("document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true, cancelable: true }))", await_promise=False)
            wait_js(driver, "document.activeElement?.dataset.slot === 'C' && document.querySelector('.compare-pane[data-slot=\"C\"]')?.dataset.focused === 'true'", 5, "compare 4-window ArrowDown focuses C")
            driver.js("document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true }))", await_promise=False)
            wait_js(driver, "document.activeElement?.dataset.slot === 'D'", 5, "compare 4-window ArrowRight focuses D")
            driver.js("document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp', bubbles: true, cancelable: true }))", await_promise=False)
            wait_js(driver, "document.activeElement?.dataset.slot === 'B'", 5, "compare 4-window ArrowUp focuses B")
            driver.js("document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true, cancelable: true }))", await_promise=False)
            wait_js(driver, "document.activeElement?.dataset.slot === 'A'", 5, "compare 4-window ArrowLeft focuses A")
            wait_js(driver, "['warmup', 'sampling', 'ok', 'slow'].includes(document.querySelector('.perf-panel')?.dataset.perfStatus || '')", 8, "compare four-window sampling started")
            driver.js("document.querySelector('.compare-pane[data-slot=\"D\"]').style.transform = 'translateY(3000px)'", await_promise=False)
            wait_js(driver, "document.querySelector('.perf-panel')?.dataset.perfStatus === 'paused-offscreen'", 8, "compare offscreen pane pauses sampling")
            driver.js("document.querySelector('.compare-pane[data-slot=\"A\"]')?.focus()", await_promise=False)
            driver.js("document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true }))", await_promise=False)
            wait_js(driver, "document.activeElement?.dataset.slot === 'B'", 5, "compare keyboard switch while sampling paused")
            driver.js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))", await_promise=True)
            paused_status = str(driver.js("document.querySelector('.perf-panel')?.dataset.perfStatus || ''", await_promise=False))
            if paused_status != "paused-offscreen":
                raise RuntimeError(f"keyboard window switch resumed offscreen performance sampling: {paused_status}")
            compare_perf_kept_paused = True
            driver.js("document.querySelector('.compare-pane[data-slot=\"D\"]').style.transform = ''; window.dispatchEvent(new Event('resize')); window.dispatchEvent(new Event('scroll'))", await_promise=False)
            driver.click_text(".window-mode-switch button", "2 窗")
            wait_js(driver, "document.querySelectorAll('.compare-pane').length === 2", 6, "compare returned to two windows")
        else:
            driver.click_text(".window-mode-switch button", "2 窗")
            wait_js(driver, "document.querySelectorAll('.compare-pane').length === 2", 6, "compare stayed in two windows")
        compare_disposed_before = int(lifecycle(driver).get("disposedModels", 0))
        closed_compare_tab = driver.js("""(() => {
          const tab = [...document.querySelectorAll('.app-tab')].find(t => (t.textContent || '').includes('模型对比'));
          const close = tab?.querySelector('.tab-close');
          if (!close) return false;
          close.click();
          return true;
        })()""", await_promise=False)
        if not closed_compare_tab:
            raise RuntimeError("compare context tab close control missing")
        driver.wait_selector(".library-page", 15)
        wait_js(driver, "!document.querySelector('.compare-page') && ![...document.querySelectorAll('.app-tab')].some(t => (t.textContent || '').includes('模型对比'))", 8, "compare context tab closed")
        wait_js(driver, "(() => { const ka = window.__WAS_KEEP_ALIVE__; return !!ka && !(ka.liveKeys || []).includes('/compare'); })()", 8, "compare context KeepAlive view pruned")
        wait_for(lambda: int(lifecycle(driver).get("disposedModels", 0)) >= compare_disposed_before + 2, 8, "compare context GLB/WebGL contexts disposed")

        # R3-12: TasksView leaving while refreshAll is pending must not reattach background polling.
        driver.js("""(() => {
          const baseFetch = window.fetch.bind(window);
          const originalSetInterval = window.setInterval;
          const originalClearInterval = window.clearInterval;
          window.__wasTaskRaceBaseFetch = window.fetch;
          window.__wasTaskRaceOriginalSetInterval = originalSetInterval;
          window.__wasTaskRaceOriginalClearInterval = originalClearInterval;
          window.__wasTaskRaceIntervals = new Set();
          window.__wasTaskRaceWaiters = [];
          window.__wasTaskRacePending = false;
          window.__wasTaskRaceReleased = false;
          window.__wasTaskRaceGenerationDone = false;
          window.__wasTaskRaceDetailDone = false;
          window.__wasTaskRaceRelease = () => {
            window.__wasTaskRaceReleased = true;
            const waiters = window.__wasTaskRaceWaiters.splice(0);
            for (const resolve of waiters) resolve();
          };
          window.setInterval = function (fn, ms, ...rest) {
            const id = originalSetInterval.call(window, fn, ms, ...rest);
            if (ms === 1600) window.__wasTaskRaceIntervals.add(id);
            return id;
          };
          window.clearInterval = function (id) {
            window.__wasTaskRaceIntervals.delete(id);
            return originalClearInterval.call(window, id);
          };
          window.fetch = async (...args) => {
            const input = args[0];
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            const method = String((args[1] && args[1].method) || 'GET').toUpperCase();
            if (!window.__wasTaskRaceReleased && method === 'GET' && /\\/api\\/jobs(?:\\?|$)/.test(url)) {
              window.__wasTaskRacePending = true;
              await new Promise(resolve => window.__wasTaskRaceWaiters.push(resolve));
            }
            if (method === 'GET' && url.includes('/api/generation/items')) {
              const response = await baseFetch(...args);
              window.__wasTaskRaceGenerationDone = true;
              return response;
            }
            if (window.__wasTaskRaceReleased && method === 'GET' && /\\/api\\/jobs\\/[^/?]+/.test(url)) {
              const response = await baseFetch(...args);
              window.__wasTaskRaceDetailDone = true;
              return response;
            }
            return baseFetch(...args);
          };
        })()""", await_promise=False)
        driver.js("location.hash = '#/tasks'", await_promise=False)
        driver.wait_selector(".tasks-page", 15)
        wait_js(driver, "window.__wasTaskRacePending === true && window.__wasTaskRaceIntervals.size === 1", 8, "tasks poller active while refresh pending")
        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        wait_js(driver, "window.__wasTaskRaceIntervals.size === 0", 6, "tasks poller detached on leave")
        driver.js("window.__wasTaskRaceRelease && window.__wasTaskRaceRelease()", await_promise=False)
        wait_js(driver, "window.__wasTaskRaceGenerationDone === true", 8, "pending tasks refresh generation completed")
        wait_js(driver, "window.__wasTaskRaceDetailDone === true", 8, "pending tasks selected job refresh completed")
        driver.js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))", await_promise=True)
        task_intervals_after_leave = int(driver.js("window.__wasTaskRaceIntervals.size", await_promise=False) or 0)
        if task_intervals_after_leave != 0:
            raise RuntimeError(f"TasksView reattached polling after leaving during refreshAll: active_intervals={task_intervals_after_leave}")
        driver.js("""(() => {
          window.fetch = window.__wasTaskRaceBaseFetch;
          window.setInterval = window.__wasTaskRaceOriginalSetInterval;
          window.clearInterval = window.__wasTaskRaceOriginalClearInterval;
          if (window.__wasTaskRaceIntervals) {
            for (const id of window.__wasTaskRaceIntervals) window.__wasTaskRaceOriginalClearInterval(id);
            window.__wasTaskRaceIntervals.clear();
          }
        })()""", await_promise=False)
        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector(".library-page", 15)

        # SUP2-05: TeamColor frame reload/save failure must preserve dirty pixels and undo state; Ctrl+Z inside inputs is ignored.
        driver.js("""(() => {
          if (window.__wasBitmapClosePatched) return true;
          window.__wasBitmapClosePatched = true;
          window.__wasBitmapCloseCount = 0;
          const original = ImageBitmap.prototype.close;
          window.__wasBitmapCloseOriginal = original;
          ImageBitmap.prototype.close = function () {
            window.__wasBitmapCloseCount += 1;
            return original.call(this);
          };
          return true;
        })()""", await_promise=False)
        choose_asset(driver, "Remediation Versioned")
        wait_js(driver, "document.querySelector('.library-preview')?.innerText.includes('Remediation Versioned')", 8, "team-color fixture selected")
        driver.js("location.hash = '#/render/team-color'", await_promise=False)
        driver.wait_selector(".team-page", 20)
        wait_js(driver, "!!document.querySelector('.mask-canvas') && !document.querySelector('.canvas-loading') && document.querySelector('.mask-canvas').width > 0", 20, "team-color render frame loaded")
        paint_result = driver.js("""(async () => {
          const c = document.querySelector('.mask-canvas');
          if (!c) return { ok: false, reason: 'missing-canvas' };
          const ctx = c.getContext('2d', { willReadFrequently: true });
          const img = ctx.getImageData(0, 0, c.width, c.height);
          let px = -1, py = -1;
          for (let y = 0; y < c.height && py < 0; y += 1) {
            for (let x = 0; x < c.width; x += 1) {
              if (img.data[(y * c.width + x) * 4 + 3] > 180) { px = x; py = y; break; }
            }
          }
          if (px < 0) return { ok: false, reason: 'no-mask-coverage' };
          const rect = c.getBoundingClientRect();
          const cx = rect.left + (px + 0.5) / c.width * rect.width;
          const cy = rect.top + (py + 0.5) / c.height * rect.height;
          c.dispatchEvent(new PointerEvent('pointerdown', { clientX: cx, clientY: cy, pointerId: 17, bubbles: true, pointerType: 'mouse' }));
          c.dispatchEvent(new PointerEvent('pointermove', { clientX: cx + Math.max(1, rect.width / c.width), clientY: cy, pointerId: 17, bubbles: true, pointerType: 'mouse' }));
          c.dispatchEvent(new PointerEvent('pointerup', { clientX: cx + Math.max(1, rect.width / c.width), clientY: cy, pointerId: 17, bubbles: true, pointerType: 'mouse' }));
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
          const after = ctx.getImageData(0, 0, c.width, c.height).data;
          let changed = 0;
          for (let i = 0; i < after.length; i += 1) if (after[i] !== img.data[i]) changed += 1;
          window.__wasTeamHash = (() => { let h = 2166136261; for (let i = 0; i < after.length; i += 1) h = Math.imul(h ^ after[i], 16777619); return h >>> 0; })();
          return { ok: changed > 0, changed, px, py, hash: window.__wasTeamHash };
        })()""", await_promise=True)
        if not paint_result or not paint_result.get("ok"):
            raise RuntimeError(f"team-color mask paint probe failed: {paint_result}")
        wait_js(driver, "[...document.querySelectorAll('.team-inspector button')].some(b => b.textContent.includes('保存遮罩并重打包') && !b.disabled) && !!document.querySelector('.app-tab.active .tab-dirty')", 8, "team-color dirty after paint")
        undo_text = driver.js("""(async () => {
          const input = document.querySelector('.team-inspector input[type="range"]');
          if (!input) return 'missing-input';
          input.focus();
          input.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', ctrlKey: true, bubbles: true, cancelable: true }));
          await new Promise(resolve => requestAnimationFrame(resolve));
          return [...document.querySelectorAll('.team-inspector button')].find(b => (b.textContent || '').includes('撤销'))?.textContent || '';
        })()""", await_promise=True)
        if "撤销（1）" not in str(undo_text):
            raise RuntimeError(f"Ctrl+Z inside an input mutated mask history: {undo_text}")
        mask_before_modal_undo = mask_hash(driver)
        driver.js("document.querySelector('.help-button')?.click()", await_promise=False)
        driver.wait_selector(".help-modal", 6)
        driver.js("document.querySelector('.help-modal button')?.focus()", await_promise=False)
        driver.js("document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', ctrlKey: true, bubbles: true, cancelable: true }))", await_promise=False)
        wait_js(driver, "document.activeElement?.closest('.help-modal') !== null && [...document.querySelectorAll('.team-inspector button')].some(b => (b.textContent || '').includes('撤销（1）'))", 4, "TeamColor Ctrl+Z excluded while modal open")
        if mask_hash(driver) != mask_before_modal_undo:
            raise RuntimeError("TeamColor Ctrl+Z mutated mask while a modal dialog was open")
        driver.press_key("Escape")
        wait_js(driver, "!document.querySelector('.help-modal')", 5, "help modal closed after TeamColor Ctrl+Z exclusion probe")
        driver.js(f"""(() => {{
          window.__wasTeamFrameBase = window.fetch;
          window.fetch = async (...args) => {{
            const input = args[0];
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            const method = String((args[1] && args[1].method) || 'GET').toUpperCase();
            if (method === 'GET' && url.includes('/api/renders/{render_id}/file')) {{
              return new Response(JSON.stringify({{ detail: 'team-frame-reload-forced-failure' }}), {{ status: 500, headers: {{ 'Content-Type': 'application/json' }} }});
            }}
            if (method === 'PUT' && url.includes('/api/renders/{render_id}/mask')) {{
              return new Response(JSON.stringify({{ detail: 'team-mask-save-forced-failure' }}), {{ status: 500, headers: {{ 'Content-Type': 'application/json' }} }});
            }}
            return window.__wasTeamFrameBase(...args);
          }};
        }})()""", await_promise=False)
        if not driver.click_text(".team-inspector button", "重新载入该帧"):
            raise RuntimeError("team-color reload frame button missing")
        wait_js(driver, "document.querySelector('.team-center .canvas-error')?.innerText.includes('team-frame-reload-forced-failure')", 8, "team-color reload failure shown")
        wait_js(driver, "!document.querySelector('.team-inspector button:disabled') || [...document.querySelectorAll('.team-inspector button')].some(b => b.textContent.includes('保存遮罩并重打包') && !b.disabled)", 5, "team-color dirty preserved after reload failure")
        if not driver.click_text(".team-inspector button", "保存遮罩并重打包"):
            raise RuntimeError("team-color save mask button missing")
        wait_js(driver, "document.querySelector('.team-center .canvas-error')?.innerText.includes('team-mask-save-forced-failure')", 8, "team-color save failure shown")
        hash_after_failures = int(driver.js("""(() => { const c = document.querySelector('.mask-canvas'); const d = c.getContext('2d', {willReadFrequently: true}).getImageData(0, 0, c.width, c.height).data; let h = 2166136261; for (let i = 0; i < d.length; i += 1) h = Math.imul(h ^ d[i], 16777619); return h >>> 0; })()""", await_promise=False) or 0)
        if hash_after_failures != int(paint_result.get("hash", 0)):
            raise RuntimeError(f"failed team-color reload/save mutated edited pixels: before={paint_result.get('hash')} after={hash_after_failures}")
        if not driver.js("!!document.querySelector('.team-inspector button:not([disabled])') && [...document.querySelectorAll('.team-inspector button')].some(b => b.textContent.includes('保存遮罩并重打包') && !b.disabled)", await_promise=False):
            raise RuntimeError("team-color dirty state was cleared after failed reload/save")
        driver.js("window.fetch = window.__wasTeamFrameBase", await_promise=False)
        if not driver.click_text(".team-inspector button", "重新载入该帧"):
            raise RuntimeError("team-color reload button missing after restore")
        wait_js(driver, "!document.querySelector('.canvas-loading') && [...document.querySelectorAll('.team-inspector button')].some(b => b.textContent.includes('保存遮罩并重打包') && b.disabled)", 10, "team-color restored clean after successful reload")

        # R3-12: During save Undo/Redo are disabled, same-task/rapid undo and Ctrl+Z are rejected,
        # and the post-save frame reload never overwrites a local edit. Then a clean close prunes
        # the TeamColor bitmap/undo cache instead of merely removing the tab from openAssetIds.
        repaint_for_save = paint_mask_stroke(driver, 31)
        if not repaint_for_save or not repaint_for_save.get("ok"):
            raise RuntimeError(f"team-color repaint for deferred save probe failed: {repaint_for_save}")
        wait_js(driver, "[...document.querySelectorAll('.team-inspector button')].some(b => (b.textContent || '').includes('撤销（1）')) && [...document.querySelectorAll('.team-footer button')].some(b => (b.textContent || '').includes('保存遮罩并重打包') && !b.disabled)", 8, "team-color dirty before deferred save")
        painted_before_save = mask_hash(driver)
        driver.js(f"""(() => {{
          const base = window.fetch.bind(window);
          window.__wasTeamSaveFetchBase = window.fetch;
          window.__wasTeamSavePutStarted = false;
          window.__wasTeamSavePutDone = false;
          window.__wasTeamSavePutRelease = null;
          window.__wasTeamSaveGetStarted = false;
          window.__wasTeamSaveGetWaiters = [];
          window.__wasTeamSaveGetRelease = () => {{
            const waiters = window.__wasTeamSaveGetWaiters.splice(0);
            for (const resolve of waiters) resolve();
          }};
          window.fetch = async (...args) => {{
            const input = args[0];
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            const method = String((args[1] && args[1].method) || 'GET').toUpperCase();
            if (method === 'PUT' && url.includes('/api/renders/{render_id}/mask')) {{
              window.__wasTeamSavePutStarted = true;
              const responsePromise = base(...args);
              await new Promise(resolve => {{ window.__wasTeamSavePutRelease = resolve; }});
              const response = await responsePromise;
              window.__wasTeamSavePutDone = true;
              return response;
            }}
            if (method === 'GET' && window.__wasTeamSavePutDone && url.includes('/api/renders/{render_id}/file')) {{
              window.__wasTeamSaveGetStarted = true;
              await new Promise(resolve => window.__wasTeamSaveGetWaiters.push(resolve));
            }}
            return base(...args);
          }};
        }})()""", await_promise=False)
        if not driver.js("""(() => {
          const save = [...document.querySelectorAll('.team-footer button')].find(b => (b.textContent || '').includes('保存遮罩并重打包'));
          const undo = [...document.querySelectorAll('.team-inspector button')].find(b => (b.textContent || '').includes('撤销'));
          if (!save || !undo) return false;
          save.click();
          undo.click();
          return true;
        })()""", await_promise=False):
            raise RuntimeError("team-color save/undo controls missing for deferred save probe")
        wait_js(driver, "window.__wasTeamSavePutStarted === true", 8, "deferred team-color save request started")
        history_locked = driver.js("""(() => {
          const buttons = [...document.querySelectorAll('.team-inspector button')];
          const undo = buttons.find(b => (b.textContent || '').includes('撤销'));
          const redo = buttons.find(b => (b.textContent || '').includes('重做'));
          return { undoDisabled: undo?.disabled, redoDisabled: redo?.disabled, undoText: undo?.textContent || '', redoText: redo?.textContent || '' };
        })()""", await_promise=False)
        if not history_locked or not history_locked.get("undoDisabled") or not history_locked.get("redoDisabled") or "撤销（1）" not in history_locked.get("undoText", ""):
            raise RuntimeError(f"TeamColor undo/redo not disabled during pending save: {history_locked}")
        if mask_hash(driver) != painted_before_save:
            raise RuntimeError("same-task undo click during TeamColor save mutated mask pixels")
        driver.js("document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', ctrlKey: true, bubbles: true, cancelable: true }))", await_promise=False)
        driver.js("new Promise(resolve => requestAnimationFrame(resolve))", await_promise=True)
        if mask_hash(driver) != painted_before_save:
            raise RuntimeError("Ctrl+Z during pending TeamColor save mutated mask pixels")
        driver.js("window.__wasTeamSavePutRelease && window.__wasTeamSavePutRelease()", await_promise=False)
        wait_js(driver, "window.__wasTeamSaveGetStarted === true", 8, "team-color save reload started after response")
        reload_locked = driver.js("""(() => {
          const save = [...document.querySelectorAll('.team-footer button')].find(b => (b.textContent || '').includes('保存'));
          const buttons = [...document.querySelectorAll('.team-inspector button')];
          const undo = buttons.find(b => (b.textContent || '').includes('撤销'));
          const redo = buttons.find(b => (b.textContent || '').includes('重做'));
          return { saveDisabled: save?.disabled, saveText: save?.textContent || '', undoDisabled: undo?.disabled, redoDisabled: redo?.disabled, undoText: undo?.textContent || '' };
        })()""", await_promise=False)
        if not reload_locked or not reload_locked.get("saveDisabled") or not reload_locked.get("undoDisabled") or not reload_locked.get("redoDisabled") or "撤销（1）" not in reload_locked.get("undoText", ""):
            raise RuntimeError(f"TeamColor history/controls unlocked during post-save reload: {reload_locked}")
        driver.js("document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', ctrlKey: true, bubbles: true, cancelable: true }))", await_promise=False)
        if mask_hash(driver) != painted_before_save:
            raise RuntimeError("Ctrl+Z during post-save TeamColor reload mutated mask pixels")
        driver.js("window.__wasTeamSaveGetRelease && window.__wasTeamSaveGetRelease()", await_promise=False)
        wait_js(driver, """!document.querySelector('.canvas-loading')
          && [...document.querySelectorAll('.team-footer button')].some(b => b.textContent.includes('保存遮罩并重打包') && b.disabled)
          && [...document.querySelectorAll('.team-inspector button')].some(b => b.textContent.includes('撤销（0）'))
          && [...document.querySelectorAll('.team-inspector button')].some(b => b.textContent.includes('重做（0）'))
          && (document.querySelector('.toast-stack')?.innerText || '').includes('遮罩帧已保存')""", 12, "deferred team-color save completed cleanly")
        driver.js("window.fetch = window.__wasTeamSaveFetchBase", await_promise=False)

        redo_paint = paint_mask_stroke(driver, 33)
        if not redo_paint or not redo_paint.get("ok"):
            raise RuntimeError(f"team-color repaint for prune probe failed: {redo_paint}")
        wait_js(driver, "[...document.querySelectorAll('.team-inspector button')].some(b => (b.textContent || '').includes('撤销（1）'))", 8, "team-color dirty before undo/close prune probe")
        if not driver.click_text(".team-inspector .history-actions button", "撤销"):
            raise RuntimeError("team-color undo button missing before prune probe")
        wait_js(driver, "[...document.querySelectorAll('.team-inspector button')].some(b => b.textContent.includes('重做（1）')) && [...document.querySelectorAll('.team-footer button')].some(b => b.textContent.includes('保存遮罩并重打包') && b.disabled)", 8, "team-color clean with redo history before close")
        bitmap_closes_before_prune = int(driver.js("window.__wasBitmapCloseCount || 0", await_promise=False) or 0)
        team_view_key = f"/render/team-color:{version_id}"
        team_unmounted_before = int(((driver.js("window.__WAS_KEEP_ALIVE__?.unmountedCounts || {}", await_promise=False) or {}).get(team_view_key, 0)))
        if not driver.js("""(() => {
          const tab = [...document.querySelectorAll('.app-tab')].find(t => (t.textContent || '').includes('Remediation Versioned'));
          const close = tab?.querySelector('.tab-close');
          if (!close) return false;
          close.click();
          return true;
        })()""", await_promise=False):
            raise RuntimeError("Versioned TeamColor tab close control missing for prune probe")
        driver.wait_selector(".library-page", 15)
        wait_js(driver, f"""(() => {{
          const ka = window.__WAS_KEEP_ALIVE__;
          if (!ka) return false;
          return !(ka.liveKeys || []).includes({json.dumps(team_view_key)});
        }})()""", 8, "TeamColor KeepAlive cache pruned on close")
        wait_js(driver, f"((window.__WAS_KEEP_ALIVE__?.unmountedCounts || {{}})[{json.dumps(team_view_key)}] || 0) > {team_unmounted_before}", 6, "TeamColor wrapper unmounted on close")
        wait_for(lambda: int(driver.js("window.__wasBitmapCloseCount || 0", await_promise=False) or 0) > bitmap_closes_before_prune, 6, "TeamColor bitmap closed during KeepAlive prune")

        # Reopening the same asset tab must build a fresh TeamColor instance (no stale redo stack/bitmap).
        driver.js("location.hash = '#/render/team-color'", await_promise=False)
        driver.wait_selector(".team-page", 20)
        wait_js(driver, "!document.querySelector('.canvas-loading') && (document.querySelector('.mask-canvas')?.width || 0) > 0", 20, "fresh TeamColor frame loaded after prune")
        fresh_team_state = driver.js("""(() => {
          const buttons = [...document.querySelectorAll('.team-inspector button')];
          const save = [...document.querySelectorAll('.team-footer button')].find(b => (b.textContent || '').includes('保存遮罩并重打包'));
          return {
            undo: buttons.find(b => (b.textContent || '').includes('撤销'))?.textContent || '',
            redo: buttons.find(b => (b.textContent || '').includes('重做'))?.textContent || '',
            saveDisabled: save?.disabled,
          };
        })()""", await_promise=False)
        if not fresh_team_state or "撤销（0）" not in fresh_team_state.get("undo", "") or "重做（0）" not in fresh_team_state.get("redo", "") or fresh_team_state.get("saveDisabled") is not True:
            raise RuntimeError(f"reopened TeamColor reused stale pruned cache state: {fresh_team_state}")
        driver.js("""(() => {
          const tab = [...document.querySelectorAll('.app-tab')].find(t => (t.textContent || '').includes('Remediation Versioned'));
          tab?.querySelector('.tab-close')?.click();
        })()""", await_promise=False)
        driver.wait_selector(".library-page", 15)

        # WAS-015: version management dialog rolls back only after explicit confirmation.
        choose_asset(driver, "Remediation Versioned")
        wait_js(driver, "document.querySelector('.library-preview')?.innerText.includes('Remediation Versioned')", 8, "versioned asset selected")
        if not driver.click_text(".library-preview button", "版本管理与回滚"):
            raise RuntimeError("version management entry missing from asset preview")
        driver.wait_selector(".version-modal", 10)
        if not driver.click_text(".version-row button", "回滚到此版本"):
            raise RuntimeError("published historical version has no rollback action")
        driver.wait_selector(".version-confirm", 8)
        confirm_text = driver.js("document.querySelector('.version-confirm')?.innerText || ''", await_promise=False)
        if "确认回滚" not in str(confirm_text) or "历史文件不会被覆盖" not in str(confirm_text):
            raise RuntimeError(f"rollback confirmation copy is incomplete: {confirm_text}")
        if not driver.click_text(".version-confirm button", "确认回滚"):
            raise RuntimeError("rollback confirm button missing")
        wait_for(lambda: api_request(f"/api/assets/{version_id}").get("latest_version") == "v0001", 12, "rollback switched latest pointer")
        wait_js(driver, "!document.querySelector('.version-modal')", 8, "version dialog closed after rollback")

        # Prepare a real batch snapshot so the 480px batch step panel is testable rather than an empty state.
        driver.js("""(() => {
          const card = [...document.querySelectorAll('.asset-card')].find(c => (c.textContent || '').includes('Remediation Rig'));
          card?.querySelector('.asset-check')?.click();
        })()""", await_promise=False)
        wait_js(driver, "document.body.innerText.includes('批量制作 1 项')", 6, "batch selection")
        if not driver.click_text("button", "批量制作 1 项"):
            raise RuntimeError("batch entry button missing")
        driver.wait_selector(".batch-steps", 15)

        # Light-theme legibility: hard-coded dark surfaces must follow semantic light tokens.
        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        if not driver.click_text("button", "通用设置"):
            raise RuntimeError("general settings section missing")
        driver.wait_selector(".setting-card .toggle", 8)
        driver.js("document.querySelector('.setting-card .toggle').click()", await_promise=False)
        wait_js(driver, "document.documentElement.dataset.theme === 'light'", 8, "light theme applied")
        time.sleep(0.35)

        driver.js("location.hash = '#/generation'", await_promise=False)
        driver.wait_selector(".generation-page", 15)
        if not driver.js("!!document.querySelector('.reference-slot')", await_promise=False):
            if not driver.click_text("button", "新建资产组"):
                raise RuntimeError("generation group create button missing during light-theme probe")
            driver.wait_selector(".reference-slot", 10)
        if not driver.click_text(".gen-center button", "添加 HTTPS 图片 URL"):
            raise RuntimeError("generation HTTPS reference URL entry missing")
        driver.wait_selector(".reference-url-modal", 8)
        url_modal_text = str(driver.js("document.querySelector('.reference-url-modal')?.innerText || ''", await_promise=False))
        if "公网 HTTPS" not in url_modal_text or "API Key" not in url_modal_text:
            raise RuntimeError(f"reference URL safety copy missing: {url_modal_text}")
        if not driver.click_text(".reference-url-modal button", "取消"):
            raise RuntimeError("reference URL modal cancel button missing")
        wait_js(driver, "!document.querySelector('.reference-url-modal')", 6, "reference URL modal closed")

        surface_samples: list[tuple[str, str, str]] = [
            ("#/library", ".asset-card", "asset card"),
            ("#/model/inspect", ".viewer-frame", "inspect viewer"),
            ("#/animation", ".animation-stage", "animation stage"),
            ("#/generation", ".reference-slot", "generation reference"),
            ("#/tasks", ".task-preview, .tasks-page .panel", "task surface"),
        ]
        for hash_value, selector, label in surface_samples:
            driver.js(f"location.hash = '{hash_value}'", await_promise=False)
            wait_js(driver, f"!!document.querySelector({json.dumps(selector)})", 15, f"light surface {label}")
            probe_expr = f"""(() => {{
              const el = document.querySelector({json.dumps(selector)});
              const s = getComputedStyle(el);
              return {{ bg: s.backgroundColor, bgImage: s.backgroundImage, cardVar: getComputedStyle(document.documentElement).getPropertyValue('--surface-card').trim(), theme: document.documentElement.dataset.theme, hash: location.hash, tag: el?.tagName, cls: el?.className }};
            }})()"""
            def light_probe():
                probe = driver.js(probe_expr, await_promise=False)
                rgb = parse_rgb(str((probe or {}).get("bg", "")))
                return probe if rgb and sum(rgb) >= 500 else None
            try:
                wait_for(light_probe, 4, f"light surface {label}")
            except TimeoutError as exc:
                final_probe = driver.js(probe_expr, await_promise=False)
                raise RuntimeError(f"light theme surface {label} still transparent/dark: {final_probe}") from exc
        driver.set_viewport(480, 800)
        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector(".library-page", 15)
        time.sleep(0.3)
        driver.screenshot(SCREEN_DIR / "light_480_library.png")
        driver.js("location.hash = '#/generation'", await_promise=False)
        driver.wait_selector(".generation-page", 15)
        time.sleep(0.3)
        driver.screenshot(SCREEN_DIR / "light_480_generation.png")

        # Restore dark theme through the real settings toggle.
        driver.set_viewport(1440, 900)
        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        driver.click_text("button", "通用设置")
        driver.wait_selector(".setting-card .toggle", 8)
        driver.js("document.querySelector('.setting-card .toggle').click()", await_promise=False)
        wait_js(driver, "document.documentElement.dataset.theme !== 'light'", 8, "dark theme restored")

        # WAS-012: 480px drawer + all page panels remain reachable without document/workspace overflow.
        driver.set_viewport(480, 800)
        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector(".library-page", 15)
        time.sleep(0.25)
        drawer_before = driver.js("""(() => {
          const toggle = document.querySelector('.drawer-toggle');
          const rail = document.querySelector('.rail');
          if (!toggle || !rail) return null;
          const tr = toggle.getBoundingClientRect();
          const rr = rail.getBoundingClientRect();
          return { toggleVisible: tr.width > 0 && tr.height > 0, railLeft: rr.left, railRight: rr.right, position: getComputedStyle(rail).position };
        })()""", await_promise=False)
        if not drawer_before or not drawer_before.get("toggleVisible") or drawer_before.get("position") != "fixed" or drawer_before.get("railRight", 999) > 1:
            raise RuntimeError(f"480px navigation drawer is not off-canvas with visible toggle: {drawer_before}")
        driver.js("document.querySelector('.drawer-toggle').click()", await_promise=False)
        wait_js(driver, """(() => {
          const rail = document.querySelector('.rail.open');
          if (!rail || !document.querySelector('.drawer-backdrop')) return false;
          const r = rail.getBoundingClientRect();
          return r.left >= -1 && r.right <= 250 && r.width >= 180;
        })()""", 5, "drawer opens and settles")
        drawer_open = driver.js("""(() => { const r = document.querySelector('.rail.open').getBoundingClientRect(); return {left: r.left, right: r.right, width: r.width}; })()""", await_promise=False)
        if drawer_open["left"] < -1 or drawer_open["right"] > 250 or drawer_open["width"] < 180:
            raise RuntimeError(f"drawer geometry invalid: {drawer_open}")
        driver.js("document.querySelector('.drawer-backdrop').click()", await_promise=False)
        wait_js(driver, """(() => {
          const rail = document.querySelector('.rail');
          return !!rail && !rail.classList.contains('open') && rail.getBoundingClientRect().right <= 0;
        })()""", 5, "drawer closes and settles")
        time.sleep(0.1)
        driver.screenshot(SCREEN_DIR / "responsive_480_library.png")

        routes = [
            ("#/library", ".library-page", [".library-tree", ".library-center", ".library-preview"]),
            ("#/generation", ".generation-page", [".gen-groups", ".gen-center", ".gen-params"]),
            ("#/model/inspect", ".inspect-page", [".inspect-checks", ".inspect-center", ".inspect-settings"]),
            ("#/model/rigging", ".rig-page", [".rig-tree", ".rig-center", ".rig-inspector"]),
            ("#/model/equipment", ".phase-model-page", [".phase-side", ".phase-center", ".phase-inspector"]),
            ("#/model/mounts", ".mounts-page", [".mounts-left", ".mounts-center", ".mounts-right"]),
            ("#/compare", ".compare-page", [".compare-main", ".compare-settings"]),
            ("#/animation", ".animation-page", [".animation-library", ".animation-center", ".animation-props"]),
            ("#/render/team-color", ".team-page", [".team-regions", ".team-center", ".team-inspector"]),
            ("#/render/export", ".export-page", [".export-actions", ".export-center", ".export-settings"]),
            ("#/batch", ".batch-page", [".batch-center", ".batch-steps"]),
            ("#/tasks", ".tasks-page", [".tasks-main", ".task-detail"]),
            ("#/settings", ".settings-page", [".settings-nav", ".settings-main"]),
        ]
        for hash_value, page_selector, panel_selectors in routes:
            driver.js(f"location.hash = '{hash_value}'", await_promise=False)
            driver.wait_selector(page_selector, 15)
            time.sleep(0.25)
            metrics = driver.js(f"""(() => {{
              const page = document.querySelector({json.dumps(page_selector)});
              const panels = {json.dumps(panel_selectors)}.map(sel => {{
                const el = document.querySelector(sel);
                if (!el) return {{ sel, exists: false }};
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return {{ sel, exists: true, visible: s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0, left: r.left, right: r.right, width: r.width }};
              }});
              const ws = document.querySelector('.workspace-scroll');
              const pr = page?.getBoundingClientRect();
              const offenders = [...document.querySelectorAll('body *')].map(el => {{
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return {{ tag: el.tagName, cls: String(el.className || '').slice(0, 70), left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width), pos: s.position, overflowX: s.overflowX }};
              }}).filter(x => x.width > 0 && (x.right > window.innerWidth + 2 || x.left < -1)).slice(0, 12);
              return {{
                vw: window.innerWidth,
                docW: document.documentElement.scrollWidth,
                bodyW: document.body.scrollWidth,
                wsW: ws?.scrollWidth || 0,
                wsCW: ws?.clientWidth || 0,
                pageRight: pr?.right || 0,
                panels,
                offenders,
              }};
            }})()""", await_promise=False)
            if metrics["docW"] > metrics["vw"] + 2 or metrics["bodyW"] > metrics["vw"] + 2 or metrics["wsW"] > metrics["wsCW"] + 2 or metrics["pageRight"] > metrics["vw"] + 2:
                raise RuntimeError(f"480px horizontal overflow at {hash_value}: {metrics}")
            bad_panels = [p for p in metrics["panels"] if not p.get("visible") or p.get("right", 0) > metrics["vw"] + 2 or p.get("left", 0) < -1]
            if bad_panels:
                raise RuntimeError(f"480px panels hidden or out of bounds at {hash_value}: {bad_panels}; metrics={metrics}")
            if hash_value in ("#/generation", "#/settings", "#/render/export"):
                driver.screenshot(SCREEN_DIR / f"responsive_480_{hash_value.strip('#/').replace('/', '_')}.png")

        # R3-12: reload probes verify async init/leave guards and empty-URL GlbViewer RAF suppression.
        lifecycle_before_reload_probes = lifecycle(driver)
        driver.set_viewport(1440, 900)
        reload_probe_script = """
          (() => {
            const baseFetch = window.fetch.bind(window);
            const flagOn = (name) => { try { return localStorage.getItem(name) === '1'; } catch { return false; } };
            const stripId = () => { try { return localStorage.getItem('was-test-strip-glb-asset') || ''; } catch { return ''; } };
            window.fetch = async (...args) => {
              const input = args[0];
              const url = typeof input === 'string' ? input : (input && input.url) || '';
              const method = String((args[1] && args[1].method) || 'GET').toUpperCase();
              const path = url.split('?')[0];
              if (!window.__wasInitReleased && flagOn('was-test-delay-init') && path.endsWith('/api/environment')) {
                window.__wasInitPending = true;
                if (!window.__wasInitGate) {
                  window.__wasInitGate = new Promise(resolve => {
                    window.__wasInitRelease = () => {
                      window.__wasInitReleased = true;
                      try { localStorage.removeItem('was-test-delay-init'); } catch {}
                      resolve();
                    };
                  });
                }
                await window.__wasInitGate;
                window.__wasInitPending = false;
              }
              if (window.__wasInitReleased && url.includes('/timeline?')) window.__wasTimelineAfterInit = true;
              let response = await baseFetch(...args);
              if (window.__wasInitReleased) {
                if (method === 'GET' && path.endsWith('/api/jobs')) window.__wasInitJobsDone = true;
                if (method === 'POST' && path.endsWith('/api/ws/ticket')) window.__wasInitSettled = true;
              }
              const currentStripId = stripId();
              if (currentStripId && method === 'GET' && response.ok && (path.endsWith('/api/assets') || path.endsWith('/api/assets/' + currentStripId))) {
                try {
                  const data = await response.clone().json();
                  const strip = (asset) => {
                    if (!asset || typeof asset !== 'object' || asset.id !== currentStripId) return;
                    if (asset.latest && typeof asset.latest === 'object') asset.latest.glb_url = null;
                    if (Array.isArray(asset.versions)) {
                      for (const version of asset.versions) {
                        if (version && typeof version === 'object') version.glb_url = null;
                      }
                    }
                  };
                  if (Array.isArray(data)) data.forEach(strip);
                  else if (data && typeof data === 'object') {
                    if (data.asset) strip(data.asset);
                    else strip(data);
                  }
                  response = new Response(JSON.stringify(data), {
                    status: response.status,
                    statusText: response.statusText,
                    headers: { 'Content-Type': 'application/json' },
                  });
                } catch {}
              }
              return response;
            };
          })();
        """
        driver.send("Page.addScriptToEvaluateOnNewDocument", {"source": reload_probe_script})

        # Animation awaiting initializeStore must not reopen its asset tab or fetch timeline after leaving.
        driver.js(f"""(() => {{
          localStorage.setItem('was-selected-asset', {json.dumps(rig_id)});
          localStorage.setItem('was-open-assets', '[]');
          localStorage.setItem('was-open-context-tabs', '[]');
          localStorage.removeItem('was-test-strip-glb-asset');
          localStorage.setItem('was-test-delay-init', '1');
        }})()""", await_promise=False)
        driver.send("Page.navigate", {"url": f"http://127.0.0.1:{WEB_PORT}/?probe=animation#/animation"})
        wait_js(driver, "window.__wasInitPending === true", 15, "Animation initializeStore request held")
        driver.wait_selector(".animation-page", 15)
        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        wait_js(driver, "window.__wasInitPending === true && !window.__wasInitReleased", 5, "Animation left before initializeStore resolved")
        driver.js("window.__wasInitRelease && window.__wasInitRelease()", await_promise=False)
        wait_js(driver, "window.__wasInitReleased === true && window.__wasInitSettled === true", 15, "initializeStore completed after leaving Animation")
        driver.js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))", await_promise=True)
        animation_race_state = driver.js("""(() => ({
          timelineAfterInit: window.__wasTimelineAfterInit === true,
          activeRenderLoops: window.__WAS_LIFECYCLE__?.activeRenderLoops ?? -1,
        }))()""", await_promise=False)
        if not animation_race_state or animation_race_state.get("timelineAfterInit") or int(animation_race_state.get("activeRenderLoops", -1)) != 0:
            raise RuntimeError(f"Animation post-await continuation activated/loaded timeline after leaving: {animation_race_state}")

        # GlbViewer mounted with an empty URL must not keep an active RAF loop.
        driver.js(f"""(() => {{
          localStorage.setItem('was-selected-asset', {json.dumps(rig_id)});
          localStorage.setItem('was-open-assets', JSON.stringify([{json.dumps(rig_id)}]));
          localStorage.setItem('was-open-context-tabs', '[]');
          localStorage.setItem('was-test-strip-glb-asset', {json.dumps(rig_id)});
          localStorage.removeItem('was-test-delay-init');
        }})()""", await_promise=False)
        driver.send("Page.navigate", {"url": f"http://127.0.0.1:{WEB_PORT}/?probe=glb#/model/inspect"})
        driver.wait_selector(".inspect-page", 15)
        driver.wait_selector(".inspect-page .glb-viewer", 15)
        wait_js(driver, f"(document.querySelector('.inspect-file')?.innerText || '').includes({json.dumps(rig_id)})", 15, "Inspect loaded stripped-GLB asset")
        driver.js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))", await_promise=True)
        empty_glb_state = driver.js("""(() => {
          const viewer = document.querySelector('.inspect-page .glb-viewer');
          return {
            rafActive: viewer?.dataset.rafActive,
            lifecycleState: viewer?.dataset.lifecycle,
            activeRenderLoops: window.__WAS_LIFECYCLE__?.activeRenderLoops ?? -1,
          };
        })()""", await_promise=False)
        if not empty_glb_state or empty_glb_state.get("rafActive") != "false" or empty_glb_state.get("lifecycleState") != "idle" or int(empty_glb_state.get("activeRenderLoops", -1)) != 0:
            raise RuntimeError(f"empty-URL GlbViewer kept a RAF loop active: {empty_glb_state}")
        driver.js("localStorage.removeItem('was-test-strip-glb-asset')", await_promise=False)

        if driver.errors:
            raise RuntimeError("browser errors: " + " | ".join(driver.errors[:8]))

        print("FRONTEND_REMEDIATION_UI_OK", json.dumps({
            "screens": [str(p) for p in sorted(SCREEN_DIR.glob("*.png"))],
            "ws_urls": api_ws,
            "compare_perf_paused_keyboard": compare_perf_kept_paused,
            "lifecycle_before_reload_probes": lifecycle_before_reload_probes,
            "lifecycle": lifecycle(driver),
            "routes_checked_at_480": len(routes),
            "browser_errors": driver.errors,
        }, ensure_ascii=False))
        return 0
    finally:
        if driver:
            driver.close()
        kill_group(chrome_proc)
        kill_group(vite)
        kill_group(backend)
        if not args.keep_workspace:
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
