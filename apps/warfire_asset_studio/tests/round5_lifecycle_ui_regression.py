#!/usr/bin/env python3
"""Round-5 real-browser regression for R4-05 frontend async/KeepAlive fixes.

Covers GenerationView failure propagation and per-group patch sequencing/rollback,
BatchView await-after-deactivate guard, RiggingView onActivated/onDeactivated
global keydown pairing, and AnimationView stale timeline response handling.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
OUT_DIR = Path(os.environ.get("WAS_R5_LIFECYCLE_UI_OUTPUT_DIR", str(REPO / "build" / "warfire_asset_studio_ui" / "round5_lifecycle")))
TOKEN = "was-round5-lifecycle-ui-token"
API_PORT = int(os.environ.get("WAS_R5_LIFECYCLE_API_PORT", "8799"))
WEB_PORT = int(os.environ.get("WAS_R5_LIFECYCLE_WEB_PORT", "1439"))
CDP_PORT = int(os.environ.get("WAS_R5_LIFECYCLE_CDP_PORT", "9349"))


def api_request(path: str, *, method: str = "GET", payload: Any = None, raw: bytes | None = None) -> Any:
    url = f"http://127.0.0.1:{API_PORT}{path}"
    headers = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}
    data = raw
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else None


def wait_api_job(job_id: str, timeout: float = 240.0) -> dict[str, Any]:
    def poll() -> dict[str, Any] | None:
        job = api_request(f"/api/jobs/{job_id}")
        return job if job.get("state") in {"passed", "failed", "cancelled", "interrupted"} else None

    return wait_for(poll, timeout, f"backend job {job_id}", interval=0.4)


def import_glb(filename: str, name: str, kind: str) -> dict[str, Any]:
    path = REPO / "WarfireAssetStudio" / "examples" / filename
    if not path.is_file():
        path = REPO / "WarfireAssetStudio" / "baseline" / "cases" / filename
    query = urllib.parse.urlencode({"filename": path.name, "name": name, "kind": kind})
    return api_request(f"/api/assets/import?{query}", method="POST", raw=path.read_bytes())


def driver_js(driver: CDP, expression: str, await_promise: bool = False) -> Any:
    return driver.js(expression, await_promise=await_promise)


def wait_js(driver: CDP, expression: str, timeout: float, label: str) -> Any:
    return wait_for(lambda: driver_js(driver, expression), timeout, label, interval=0.1)


def probe_value(driver: CDP, field: str) -> Any:
    return driver_js(driver, f"window.__wasLifecycleProbe ? window.__wasLifecycleProbe.{field} : null")


def wait_new_toast(driver: CDP, before_count: int, substring: str, timeout: float = 20.0) -> list[str]:
    def check() -> list[str] | None:
        toasts = probe_value(driver, "toasts") or []
        if any(substring in item for item in toasts[before_count:]):
            return toasts
        return None

    return wait_for(check, timeout, f"toast contains {substring!r}", interval=0.15)


def keyboard_prevented(driver: CDP) -> bool:
    return bool(driver_js(driver, """!window.dispatchEvent(new KeyboardEvent('keydown', {
      key: 'z', code: 'KeyZ', ctrlKey: true, cancelable: true, bubbles: true,
    }))"""))


def make_probe_script(config: dict[str, Any]) -> str:
    template = r"""
(() => {
  const cfg = __CONFIG__;
  if (!localStorage.getItem('was-selected-asset')) localStorage.setItem('was-selected-asset', cfg.assetId);
  if (!localStorage.getItem('was-active-batch')) localStorage.setItem('was-active-batch', cfg.batchId);
  const probe = {
    cfg,
    groupGets: [],
    groupPuts: [],
    groupPutResolvers: [],
    failGroupList: 0,
    putGroupMode: 'pass',
    batchGets: [],
    batchGetResolvers: [],
    holdBatchGet: 0,
    timelineGets: [],
    timelineGetResolvers: [],
    holdTimelineGet: 0,
    toasts: [],
  };
  window.__wasLifecycleProbe = probe;
  const realFetch = window.fetch.bind(window);
  const jsonResponse = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json' } });
  probe.resolveGroupPut = (index, payload) => {
    const item = probe.groupPutResolvers[index];
    if (!item || item.settled) return false;
    item.settled = true;
    item.resolve(jsonResponse(payload));
    return true;
  };
  probe.resolveBatchGet = (index, payload) => {
    const item = probe.batchGetResolvers[index];
    if (!item || item.settled) return false;
    item.settled = true;
    item.resolve(jsonResponse(payload));
    return true;
  };
  probe.rejectLatestTimeline = (message) => {
    const item = [...probe.timelineGetResolvers].reverse().find((entry) => !entry.settled);
    if (!item) return false;
    item.settled = true;
    item.reject(new TypeError(message || 'injected timeline failure'));
    return true;
  };
  window.fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input.url;
    const method = String((init && init.method) || (typeof input !== 'string' && input.method) || 'GET').toUpperCase();
    const parsed = new URL(url, location.origin);
    if (method === 'GET' && parsed.pathname === '/api/generation/groups') {
      probe.groupGets.push(url);
      if (probe.failGroupList > 0) {
        probe.failGroupList -= 1;
        return Promise.reject(new TypeError('Failed to fetch'));
      }
    }
    let m = parsed.pathname.match(/^\/api\/generation\/groups\/([^/]+)$/);
    if (m && method === 'PUT') {
      const body = JSON.parse(String((init && init.body) || '{}'));
      probe.groupPuts.push({ id: m[1], body });
      if (probe.putGroupMode === 'fail') return jsonResponse({ detail: 'injected group patch failure' }, 500);
      if (probe.putGroupMode === 'hold') {
        return new Promise((resolve) => {
          probe.groupPutResolvers.push({ resolve, body, id: m[1], settled: false });
        });
      }
    }
    m = parsed.pathname.match(/^\/api\/batches\/([^/]+)$/);
    if (m && method === 'GET') {
      probe.batchGets.push(url);
      if (probe.holdBatchGet > 0) {
        probe.holdBatchGet -= 1;
        return new Promise((resolve, reject) => {
          probe.batchGetResolvers.push({ resolve, reject, settled: false });
        });
      }
    }
    m = parsed.pathname.match(/^\/api\/assets\/([^/]+)\/versions\/([^/]+)\/timeline$/);
    if (m && method === 'GET') {
      probe.timelineGets.push(url);
      if (probe.holdTimelineGet > 0) {
        probe.holdTimelineGet -= 1;
        return new Promise((resolve, reject) => {
          probe.timelineGetResolvers.push({ resolve, reject, settled: false });
        });
      }
    }
    return realFetch(input, init);
  };
  const seenToastNodes = new WeakSet();
  setInterval(() => {
    for (const node of document.querySelectorAll('.toast')) {
      if (seenToastNodes.has(node)) continue;
      seenToastNodes.add(node);
      const text = (node.querySelector('.toast-text')?.textContent || '').trim();
      if (text) probe.toasts.push(text);
    }
  }, 50);
})();
"""
    return template.replace("__CONFIG__", json.dumps(config, ensure_ascii=False))


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="was_round5_lifecycle_ui_"))
    workspace = run_dir / "workspace"
    chrome_profile = run_dir / "chrome-profile"
    backend_log = (OUT_DIR / "backend.log").open("w", encoding="utf-8")
    vite_log = (OUT_DIR / "vite.log").open("w", encoding="utf-8")
    backend: subprocess.Popen | None = None
    vite: subprocess.Popen | None = None
    chrome: subprocess.Popen | None = None
    driver: CDP | None = None
    report: dict[str, Any] = {"checks": {}}
    try:
        env_backend = os.environ.copy()
        env_backend.update({
            "WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace),
            "WAS_BACKEND_PYTHON": str(APP_DIR / "backend" / ".venv" / "bin" / "python"),
            "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT}",
            "PYTHONDONTWRITEBYTECODE": "1",
        })
        backend = subprocess.Popen([str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend, text=True, stdout=backend_log, stderr=subprocess.STDOUT, start_new_session=True)
        wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health").get("ok") is True, 30, "backend health")

        imported = import_glb("mannequin_rig.glb", "R5 生命周期测试", "humanoid")
        asset_id = imported["asset"]["id"]
        action_job = api_request("/api/jobs", method="POST", payload={
            "type": "actions", "asset_id": asset_id,
            "params": {"actions": ["idle", "walk"], "action_policy": "only_missing"},
        })
        action_done = wait_api_job(action_job["id"])
        if action_done.get("state") != "passed":
            raise RuntimeError(f"fixture action job failed: {action_done.get('error_message')}")

        batch = api_request("/api/batches", method="POST", payload={
            "name": "生命周期批量快照",
            "asset_ids": [asset_id],
            "selected_asset_ids": [asset_id],
            "options": {
                "steps": {"rig": False, "equip": False, "action": False},
                "rig_template_id": "standard_humanoid_18",
                "keep_valid_rigs": True,
                "required_equipment_slots": [],
                "equipment_defaults": {},
                "actions": [],
                "action_policy": "only_missing",
                "skip_blocked": True,
            },
        })
        batch_id = batch["id"]
        report["fixture"] = {"asset_id": asset_id, "batch_id": batch_id}

        env_vite = os.environ.copy()
        env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
        env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
        vite = subprocess.Popen(["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"], cwd=str(APP_DIR / "frontend"), env=env_vite, text=True, stdout=vite_log, stderr=subprocess.STDOUT, start_new_session=True)
        wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 30, "vite dev")

        chrome = subprocess.Popen([
            CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
            f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={chrome_profile}", "--window-size=1440,900",
            "about:blank",
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(lambda: next((tab for tab in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if tab.get("type") == "page"), None), 25, "chrome page")
        driver = CDP(page["webSocketDebuggerUrl"])
        driver.send("Page.addScriptToEvaluateOnNewDocument", {"source": make_probe_script({"assetId": asset_id, "batchId": batch_id})})
        driver.send("Page.navigate", {"url": f"http://127.0.0.1:{WEB_PORT}/#/library"})
        driver.wait_selector(".library-page", 30)
        wait_js(driver, "document.querySelector('.library-page')?.dataset.storeReady === 'true'", 25, "store ready")

        # --- A. Generation loadGroups failure must not produce a success toast ---
        driver_js(driver, "location.hash = '#/generation'; true")
        driver.wait_selector(".generation-page", 20)
        wait_js(driver, "document.querySelector('.generation-page')?.dataset.generationReady === 'true' && document.querySelector('.generation-page')?.dataset.groupsLoading === 'false'", 25, "generation ready")
        groups_before = api_request("/api/generation/groups")
        driver_js(driver, "window.__wasLifecycleProbe.failGroupList = 1; true")
        toasts_before = len(probe_value(driver, "toasts") or [])
        driver_js(driver, "document.querySelector('.gen-groups .btn-primary')?.click(); true")
        toasts_after_failure = wait_new_toast(driver, toasts_before, "分组已创建，但列表刷新失败", 20)
        new_toasts = toasts_after_failure[toasts_before:]
        if any("已创建参考图分组" in item for item in new_toasts):
            raise RuntimeError(f"group creation refresh failure still produced success toast: {new_toasts}")
        error_banner = driver_js(driver, "document.querySelector('.gen-error')?.innerText || ''") or ""
        if not error_banner.strip():
            raise RuntimeError("group refresh failure did not show an error banner")
        groups_after = api_request("/api/generation/groups")
        if len(groups_after) != len(groups_before) + 1:
            raise RuntimeError(f"group was not created server-side: before={len(groups_before)} after={len(groups_after)}")
        report["checks"]["generation_load_failure"] = {"toasts": new_toasts, "error": error_banner, "groups": len(groups_after)}

        # Leave and re-enter: onActivated must refresh pending groups.
        driver_js(driver, "location.hash = '#/library'; true")
        driver.wait_selector(".library-page", 20)
        driver_js(driver, "location.hash = '#/generation'; true")
        driver.wait_selector(".generation-page", 20)
        wait_js(driver, f"document.querySelectorAll('.gen-group-row').length === {len(groups_after)} && document.querySelector('.generation-page')?.dataset.generationReady === 'true'", 25, "generation groups refreshed after reactivation")

        # --- B. Per-group patch ordering and failure rollback ---
        group_data = groups_after[0]
        group_id = group_data["id"]
        initial_selected = bool(group_data.get("selected"))
        original_name = str(group_data.get("name") or "")
        row_selector_js = """(() => {
          const rows = [...document.querySelectorAll('.gen-group-row')];
          const row = rows.find((item) => (item.innerText || '').includes(%s));
          return row || rows[0] || null;
        })()""" % json.dumps(original_name, ensure_ascii=False)
        checked_now = driver_js(driver, f"(() => {{ const row = {row_selector_js}; const input = row && row.querySelector('input[type=checkbox]'); return input ? input.checked : null; }})()")
        if checked_now != initial_selected:
            raise RuntimeError(f"group checkbox state mismatch before patch test: {checked_now} != {initial_selected}")

        driver_js(driver, "window.__wasLifecycleProbe.putGroupMode = 'hold'; true")
        puts_before = len(probe_value(driver, "groupPuts") or [])
        driver_js(driver, f"(() => {{ const row = {row_selector_js}; const input = row && row.querySelector('input[type=checkbox]'); if (!input) return false; input.click(); input.click(); return true; }})()")
        wait_js(driver, f"window.__wasLifecycleProbe.groupPuts.length >= {puts_before + 2}", 10, "two held group patches")
        put_bodies = [item["body"] for item in (probe_value(driver, "groupPuts") or [])[puts_before:puts_before + 2]]
        if put_bodies != [{"selected": not initial_selected}, {"selected": initial_selected}]:
            raise RuntimeError(f"unexpected queued group patch bodies: {put_bodies}")
        second_payload = {**group_data, "selected": initial_selected}
        first_stale_payload = {**group_data, "selected": not initial_selected}
        driver_js(driver, "window.__wasLifecycleProbe.resolveGroupPut(%d, %s)" % (puts_before + 1, json.dumps(second_payload, ensure_ascii=False)))
        time.sleep(0.25)
        driver_js(driver, "window.__wasLifecycleProbe.resolveGroupPut(%d, %s)" % (puts_before, json.dumps(first_stale_payload, ensure_ascii=False)))
        time.sleep(0.5)
        checked_after_out_of_order = driver_js(driver, f"(() => {{ const row = {row_selector_js}; const input = row && row.querySelector('input[type=checkbox]'); return input ? input.checked : null; }})()")
        if checked_after_out_of_order != initial_selected:
            raise RuntimeError(f"stale PUT response overwrote newer group selected state: {checked_after_out_of_order} != {initial_selected}")

        driver_js(driver, "window.__wasLifecycleProbe.putGroupMode = 'fail'; true")
        driver_js(driver, f"(() => {{ const row = {row_selector_js}; const input = row && row.querySelector('input[type=checkbox]'); if (!input) return false; input.click(); return true; }})()")
        wait_js(driver, "document.querySelector('.gen-error')?.innerText.includes('injected group patch failure')", 10, "group patch failure error")
        time.sleep(0.4)
        checked_after_failure = driver_js(driver, f"(() => {{ const row = {row_selector_js}; const input = row && row.querySelector('input[type=checkbox]'); return input ? input.checked : null; }})()")
        if checked_after_failure != initial_selected:
            raise RuntimeError(f"failed optimistic group selection was not rolled back: {checked_after_failure} != {initial_selected}")

        # patchActive failure rollback for the active group name.
        driver_js(driver, "(() => { const input = document.querySelector('.gen-name-input'); if (!input) return false; input.value = '临时改名测试'; input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true })); return true; })()")
        wait_js(driver, f"document.querySelector('.gen-name-input')?.value === {json.dumps(original_name, ensure_ascii=False)}", 10, "active group name rollback after failed patch")
        report["checks"]["generation_patch_sequence"] = {
            "put_bodies": put_bodies,
            "out_of_order_checked": checked_after_out_of_order,
            "rollback_checked": checked_after_failure,
            "name_rollback": driver_js(driver, "document.querySelector('.gen-name-input')?.value || ''"),
        }
        driver_js(driver, "window.__wasLifecycleProbe.putGroupMode = 'pass'; true")

        # --- C. BatchView: deactivate during held initialize -> no reload while inactive ---
        batch_detail = api_request(f"/api/batches/{batch_id}")
        driver_js(driver, "window.__wasLifecycleProbe.holdBatchGet = 1; true")
        driver_js(driver, "location.hash = '#/batch'; true")
        driver.wait_selector(".batch-page", 20)
        wait_js(driver, "window.__wasLifecycleProbe.batchGets.length >= 1 && window.__wasLifecycleProbe.batchGetResolvers.filter((item) => !item.settled).length >= 1", 15, "batch initialize GET held")
        driver_js(driver, "location.hash = '#/library'; true")
        driver.wait_selector(".library-page", 20)
        driver_js(driver, "window.__wasLifecycleProbe.resolveBatchGet(0, %s)" % json.dumps(batch_detail, ensure_ascii=False))
        time.sleep(1.2)
        batch_gets_inactive = len(probe_value(driver, "batchGets") or [])
        if batch_gets_inactive != 1:
            raise RuntimeError(f"deactivated BatchView kept reloading after initialize resolved: {batch_gets_inactive} GETs")
        driver_js(driver, "location.hash = '#/batch'; true")
        driver.wait_selector(".batch-page", 20)
        try:
            wait_js(driver, "document.querySelector('.batch-page')?.dataset.runtimeActive === 'true' && document.querySelector('.batch-page')?.innerText.includes(%s)" % json.dumps(str(batch_detail.get("id") or ""), ensure_ascii=False), 20, "batch reactivated and refreshed")
        except TimeoutError as exc:
            raise RuntimeError(
                "batch reactivation diagnostic: " + json.dumps({
                    "runtimeActive": driver_js(driver, "document.querySelector('.batch-page')?.dataset.runtimeActive || ''"),
                    "batchGets": probe_value(driver, "batchGets"),
                    "pageText": (driver_js(driver, "document.querySelector('.batch-page')?.innerText || ''") or "")[:1200],
                    "errors": list(driver.errors),
                }, ensure_ascii=False)
            ) from exc
        wait_js(driver, "window.__wasLifecycleProbe.batchGets.length >= 2", 15, "batch refresh GET after reactivation")
        report["checks"]["batch_deactivate_initialize"] = {
            "gets_while_inactive": batch_gets_inactive,
            "gets_after_reactivation": len(probe_value(driver, "batchGets") or []),
            "runtime_active": driver_js(driver, "document.querySelector('.batch-page')?.dataset.runtimeActive || ''"),
        }

        # --- D. RiggingView: global Ctrl/Cmd+Z only active while the tab is activated ---
        driver_js(driver, "location.hash = '#/model/rigging'; true")
        driver.wait_selector(".rig-shell", 20)
        wait_js(driver, "document.querySelector('.rig-shell')?.dataset.keydownActive === 'true'", 15, "rigging keydown attached")
        active_prevented = keyboard_prevented(driver)
        driver_js(driver, "location.hash = '#/library'; true")
        driver.wait_selector(".library-page", 20)
        inactive_prevented = keyboard_prevented(driver)
        driver_js(driver, "location.hash = '#/model/rigging'; true")
        driver.wait_selector(".rig-shell", 20)
        wait_js(driver, "document.querySelector('.rig-shell')?.dataset.keydownActive === 'true'", 15, "rigging keydown reattached")
        reactivated_prevented = keyboard_prevented(driver)
        if not active_prevented or inactive_prevented or not reactivated_prevented:
            raise RuntimeError(f"rigging keydown lifecycle mismatch: active={active_prevented} inactive={inactive_prevented} reactivated={reactivated_prevented}")
        report["checks"]["rigging_keydown_lifecycle"] = {
            "active_prevented": active_prevented, "inactive_prevented": inactive_prevented, "reactivated_prevented": reactivated_prevented,
        }

        # --- E. AnimationView: stale timeline response while inactive is discarded and refreshed ---
        driver_js(driver, "window.__wasLifecycleProbe.holdTimelineGet = 1; true")
        driver_js(driver, "location.hash = '#/animation'; true")
        driver.wait_selector(".animation-page", 20)
        wait_js(driver, "window.__wasLifecycleProbe.timelineGets.length >= 1 && window.__wasLifecycleProbe.timelineGetResolvers.filter((item) => !item.settled).length >= 1", 20, "timeline initialize GET held")
        driver_js(driver, "location.hash = '#/library'; true")
        driver.wait_selector(".library-page", 20)
        stale_timeline = {
            "events": [{"action": "elbow_test", "time_seconds": 0.42, "event_type": "event", "label": "STALE_INACTIVE_EVENT", "sound_id": None, "target": {}}],
            "sounds": [], "source": "stale_test",
        }
        driver_js(driver, "window.__wasLifecycleProbe.timelineGetResolvers[0].settled = true; window.__wasLifecycleProbe.timelineGetResolvers[0].resolve(new Response(%s, {status: 200, headers: {'Content-Type': 'application/json'}})); true" % json.dumps(json.dumps(stale_timeline, ensure_ascii=False)))
        time.sleep(1.0)
        timeline_gets_inactive = len(probe_value(driver, "timelineGets") or [])
        if timeline_gets_inactive != 1:
            raise RuntimeError(f"deactivated AnimationView reloaded timeline while inactive: {timeline_gets_inactive} GETs")
        driver_js(driver, "location.hash = '#/animation'; true")
        driver.wait_selector(".animation-page", 20)
        wait_js(driver, "window.__wasLifecycleProbe.timelineGets.length >= 2", 20, "timeline refreshed after reactivation")
        time.sleep(0.6)
        stale_visible = driver_js(driver, "document.querySelector('.animation-page')?.innerText.includes('STALE_INACTIVE_EVENT')")
        if stale_visible:
            raise RuntimeError("stale timeline response written while inactive remained visible after reactivation")
        report["checks"]["animation_stale_timeline"] = {
            "gets_while_inactive": timeline_gets_inactive,
            "gets_after_reactivation": len(probe_value(driver, "timelineGets") or []),
            "stale_visible": bool(stale_visible),
        }

        # Error path: reject a held timeline request while inactive, then reactivate and reload cleanly.
        driver_js(driver, "window.__wasLifecycleProbe.holdTimelineGet = 1; true")
        clicked_idle = driver_js(driver, """(() => {
          const row = [...document.querySelectorAll('.animation-page .action-row')].find((item) => (item.innerText || '').includes('idle'));
          const button = row && row.querySelector('.action-select');
          if (!button) return false;
          button.click();
          return true;
        })()""")
        if not clicked_idle:
            raise RuntimeError("idle action row not found in animation view")
        wait_js(driver, "window.__wasLifecycleProbe.timelineGetResolvers.filter((item) => !item.settled).length >= 1", 15, "idle timeline GET held")
        driver_js(driver, "location.hash = '#/library'; true")
        driver.wait_selector(".library-page", 20)
        driver_js(driver, "window.__wasLifecycleProbe.rejectLatestTimeline('injected timeline failure'); true")
        time.sleep(0.7)
        gets_before_error_reactivation = len(probe_value(driver, "timelineGets") or [])
        driver_js(driver, "location.hash = '#/animation'; true")
        driver.wait_selector(".animation-page", 20)
        wait_js(driver, f"window.__wasLifecycleProbe.timelineGets.length >= {gets_before_error_reactivation + 1}", 20, "timeline refreshed after inactive error")
        time.sleep(0.5)
        stale_error = driver_js(driver, "document.querySelector('.animation-page .phase-banner.error')?.innerText || ''") or ""
        if "injected timeline failure" in stale_error:
            raise RuntimeError(f"inactive timeline error leaked after reactivation: {stale_error!r}")
        report["checks"]["animation_inactive_error"] = {
            "gets_after_reactivation": len(probe_value(driver, "timelineGets") or []),
            "error_banner": stale_error,
        }

        report["all_toasts"] = probe_value(driver, "toasts") or []
        report["browser_errors"] = list(driver.errors)
        (OUT_DIR / "round5_lifecycle_ui_result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("ROUND5_LIFECYCLE_UI_OK", json.dumps({"checks": {key: True for key in report["checks"]}, "details": report["checks"]}, ensure_ascii=False), flush=True)
        return 0
    finally:
        if driver is not None:
            driver.close()
        kill_group(chrome)
        kill_group(vite)
        kill_group(backend)
        backend_log.close()
        vite_log.close()
        shutil.rmtree(run_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
