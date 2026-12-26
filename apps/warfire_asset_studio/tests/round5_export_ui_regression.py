#!/usr/bin/env python3
"""Round-5 real-browser regression for ExportView (R5-04/05/06/07).

Starts the real backend, imports real GLB fixtures, runs the real action job,
and drives the real Vite UI in headless Chrome. Render POST/job/detail/file
responses are intercepted in-page so request bodies, task binding, refresh
failure, hash verification, deterministic ordering and downloaded files can be
asserted deterministically without waiting on Blender/Godot render jobs.
"""
from __future__ import annotations

import base64
import hashlib
import io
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

from PIL import Image

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
OUT_DIR = Path(os.environ.get("WAS_R5_EXPORT_UI_OUTPUT_DIR", str(REPO / "build" / "warfire_asset_studio_ui" / "round5_export")))
TOKEN = "was-round5-export-ui-token"
API_PORT = int(os.environ.get("WAS_R5_EXPORT_API_PORT", "8798"))
WEB_PORT = int(os.environ.get("WAS_R5_EXPORT_WEB_PORT", "1438"))
CDP_PORT = int(os.environ.get("WAS_R5_EXPORT_CDP_PORT", "9348"))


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


def find_dom_children_js(label: str, wanted: bool | None = None) -> str:
    return """(() => {
      const rows = [...document.querySelectorAll('.export-check-row')];
      return rows.map((row) => {
        const input = row.querySelector('input');
        return { label: (row.innerText || '').replace(/\\s+/g, ' ').trim(), checked: Boolean(input && input.checked), disabled: Boolean(input && input.disabled) };
      });
    })()"""


def checkbox_states(driver: CDP) -> list[dict[str, Any]]:
    return driver_js(driver, find_dom_children_js("", None)) or []


def set_checkbox(driver: CDP, label: str, wanted: bool) -> dict[str, Any]:
    script = """((label, wanted) => {
      const row = [...document.querySelectorAll('.export-check-row')].find((item) => (item.innerText || '').includes(label));
      if (!row) return { found: false };
      const input = row.querySelector('input');
      if (!input) return { found: false };
      if (input.checked !== wanted) input.click();
      return { found: true, checked: input.checked, disabled: input.disabled };
    })(%s, %s)""" % (json.dumps(label, ensure_ascii=False), "true" if wanted else "false")
    return driver_js(driver, script) or {}


def select_action(driver: CDP, name: str) -> None:
    script = """((name) => {
      const row = [...document.querySelectorAll('.export-clip-row')].find((item) => (item.textContent || '').includes(name));
      if (!row) return false;
      row.click();
      return true;
    })(%s)""" % json.dumps(name, ensure_ascii=False)
    if not driver_js(driver, script):
        raise RuntimeError(f"export clip row not found: {name}")


def set_loop_override(driver: CDP, value: str) -> None:
    script = """((value) => {
      const select = document.querySelector('#export-loop-mode');
      if (!select) return false;
      select.value = value;
      select.dispatchEvent(new Event('change', { bubbles: true }));
      return select.value === value;
    })(%s)""" % json.dumps(value)
    if not driver_js(driver, script):
        raise RuntimeError(f"loop select failed: {value}")


def set_frame_size(driver: CDP, value: str) -> None:
    script = """((value) => {
      const rows = [...document.querySelectorAll('.export-settings .form-row')];
      const row = rows.find((item) => (item.innerText || '').includes('单帧尺寸'));
      const select = row && row.querySelector('select');
      if (!select) return false;
      select.value = value;
      select.dispatchEvent(new Event('change', { bubbles: true }));
      return select.value === value;
    })(%s)""" % json.dumps(value)
    if not driver_js(driver, script):
        raise RuntimeError(f"frame size select failed: {value}")


def button_state(driver: CDP) -> dict[str, Any]:
    return driver_js(driver, """(() => {
      const primary = document.querySelector('.export-buttons .btn-primary');
      const preview = document.querySelector('.export-buttons .btn:not(.btn-primary)');
      return {
        primaryText: ((primary && primary.innerText) || '').trim(),
        primaryDisabled: Boolean(primary && primary.disabled),
        previewDisabled: Boolean(preview && preview.disabled),
      };
    })()""") or {}


def wait_idle(driver: CDP, timeout: float = 20.0) -> dict[str, Any]:
    def check() -> dict[str, Any] | None:
        state = button_state(driver)
        return state if state.get("primaryText") == "渲染并导出" else None

    return wait_for(check, timeout, "export primary button idle", interval=0.1)


def click_primary(driver: CDP) -> None:
    clicked = driver_js(driver, """(() => {
      const button = document.querySelector('.export-buttons .btn-primary');
      if (!button || button.disabled) return false;
      button.click();
      return true;
    })()""")
    if not clicked:
        raise RuntimeError("primary export button missing or disabled")


def probe_value(driver: CDP, field: str) -> Any:
    return driver_js(driver, f"window.__wasExportProbe ? window.__wasExportProbe.{field} : null")


def wait_new_toast(driver: CDP, before_count: int, substring: str, timeout: float = 25.0) -> list[str]:
    def check() -> list[str] | None:
        toasts = probe_value(driver, "toasts") or []
        if any(substring in item for item in toasts[before_count:]):
            return toasts
        return None

    return wait_for(check, timeout, f"toast contains {substring!r}", interval=0.15)


def clear_downloads(path: Path) -> None:
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)
        return
    for item in path.iterdir():
        if item.is_file():
            item.unlink()


def download_snapshot(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for item in sorted(path.iterdir()):
        if item.is_file() and not item.name.endswith(".crdownload"):
            payload = item.read_bytes()
            rows.append({"name": item.name, "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()})
    return rows


def is_atlas_name(name: str) -> bool:
    return "_mask_atlas" not in name and (name.endswith("_atlas.png") or ("_atlas (" in name and name.endswith(".png")))


def is_mask_name(name: str) -> bool:
    return "_mask_atlas" in name and name.endswith(".png")


def wait_downloads(path: Path, predicate: Callable[[list[dict[str, Any]]], bool], timeout: float, label: str) -> list[dict[str, Any]]:
    def check() -> list[dict[str, Any]] | None:
        rows = download_snapshot(path)
        if rows and predicate(rows):
            return rows
        return None

    return wait_for(check, timeout, label, interval=0.25)


def make_probe_script(config: dict[str, Any], png_b64: str) -> str:
    template = r"""
(() => {
  const cfg = __CONFIG__;
  const pngB64 = "__PNG_B64__";
  if (!localStorage.getItem('was-selected-asset')) localStorage.setItem('was-selected-asset', cfg.initialAssetId);
  const probe = {
    cfg,
    renderPosts: [],
    renderOrder: [],
    renders: {},
    blobs: {},
    jobs: {},
    fileRequests: [],
    renderListCalls: [],
    detailCalls: [],
    failRenderList: 0,
    nextRenderPlans: [],
    toasts: [],
    seq: 0,
  };
  window.__wasExportProbe = probe;
  const realFetch = window.fetch.bind(window);
  const encoder = new TextEncoder();
  const jsonResponse = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json' } });
  async function sha256Hex(bytes) {
    const digest = await crypto.subtle.digest('SHA-256', bytes);
    return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, '0')).join('');
  }
  function pngBytes(tag) {
    const raw = atob(pngB64);
    const prefix = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i += 1) prefix[i] = raw.charCodeAt(i);
    const extra = encoder.encode(tag);
    const out = new Uint8Array(prefix.length + extra.length);
    out.set(prefix, 0);
    out.set(extra, prefix.length);
    return out;
  }
  function expectedFrames(body) {
    if (body.action === 'static') return 1;
    const duration = Number((cfg.durations || {})[body.action] ?? 1.0);
    const fps = Number(body.fps || 12);
    return body.loop ? Math.max(2, Math.round(duration * fps)) : Math.max(2, Math.round(duration * fps) + 1);
  }
  async function buildDetail(record, plan) {
    const frameCount = Number(record.frame_count);
    const detailFrameSize = Number(plan.detailFrameSize ?? record.frame_size);
    const frameLoop = plan.detailLoop === undefined ? Boolean(record.loop) : Boolean(plan.detailLoop);
    const directions = record.action === 'static' ? ['S'] : ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
    const atlasBytes = pngBytes(`atlas:${record.id}:${detailFrameSize}:${frameCount}`);
    const maskBytes = pngBytes(`mask:${record.id}:${detailFrameSize}:${frameCount}`);
    const frameBytes = pngBytes(`frame:${record.id}`);
    probe.blobs[record.id] = { atlas: atlasBytes, mask_atlas: maskBytes, frame: frameBytes, mask_frame: maskBytes };
    const atlasHash = await sha256Hex(atlasBytes);
    const maskHash = await sha256Hex(maskBytes);
    const width = detailFrameSize * frameCount;
    const height = detailFrameSize * directions.length;
    return {
      ...record,
      id: plan.detailId || record.id,
      state: 'passed',
      quality: { ok: true },
      godot: { ok: true, result: { mode: frameLoop ? 'loop' : 'once' } },
      profile: { loop: frameLoop, fps: record.fps, frame_size: detailFrameSize, frame_count: frameCount, direction_count: directions.length, directions },
      manifest: {
        schema_version: 1,
        render_id: plan.detailId || record.id,
        asset_id: record.asset_id,
        source_version: record.source_version,
        action: record.action,
        profile: { loop: frameLoop, fps: record.fps, frame_size: detailFrameSize, frame_count: frameCount, direction_count: directions.length, directions },
        atlas: { sha256: atlasHash, bytes: atlasBytes.length, width, height },
        mask_atlas: { sha256: maskHash, bytes: maskBytes.length, width, height },
        quality: { ok: true },
        godot: { ok: true, result: { mode: frameLoop ? 'loop' : 'once' } },
      },
    };
  }
  window.fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input.url;
    const method = String((init && init.method) || (typeof input !== 'string' && input.method) || 'GET').toUpperCase();
    const parsed = new URL(url, location.origin);
    let m = parsed.pathname.match(/^\/api\/assets\/([^/]+)\/renders$/);
    if (m && method === 'POST') {
      const body = JSON.parse(String((init && init.body) || '{}'));
      probe.renderPosts.push({ url, body });
      const plan = probe.nextRenderPlans.shift() || {};
      if (plan.httpStatus && plan.httpStatus >= 400) return jsonResponse({ detail: plan.detail || 'injected render failure' }, plan.httpStatus);
      probe.seq += 1;
      const id = plan.id || `render_${String(probe.seq).padStart(6, '0')}`;
      const jobId = plan.jobId || `job_${String(probe.seq).padStart(6, '0')}`;
      const frameCount = Number(plan.frame_count || expectedFrames(body));
      const record = {
        id, asset_id: m[1], source_version: body.source_version, action: body.action, job_id: jobId,
        state: 'queued', frame_size: Number(body.frame_size), fps: Number(body.fps), frame_count: frameCount,
        direction_count: body.action === 'static' ? 1 : 8, loop: Boolean(body.loop),
        created_at: '2026-12-26T00:00:00Z', updated_at: '2026-12-26T00:00:00Z',
      };
      probe.renders[id] = await buildDetail(record, plan);
      probe.jobs[jobId] = { id: jobId, state: plan.jobState || 'passed', asset_id: m[1], error_message: plan.jobError || null, result: { render_id: id } };
      probe.renderOrder.push(id);
      return jsonResponse({ render: record, job: { id: jobId } });
    }
    m = parsed.pathname.match(/^\/api\/jobs\/([^/]+)$/);
    if (m && method === 'GET' && probe.jobs[m[1]]) return jsonResponse(probe.jobs[m[1]]);
    m = parsed.pathname.match(/^\/api\/renders\/([^/]+)$/);
    if (m && method === 'GET') {
      probe.detailCalls.push(m[1]);
      const detail = probe.renders[m[1]];
      if (!detail) return jsonResponse({ detail: 'mock render not found' }, 404);
      return jsonResponse(detail);
    }
    m = parsed.pathname.match(/^\/api\/renders\/([^/]+)\/file$/);
    if (m && probe.blobs[m[1]]) {
      const kind = parsed.searchParams.get('kind') || 'atlas';
      probe.fileRequests.push({ id: m[1], kind, url });
      const blob = probe.blobs[m[1]][kind] || probe.blobs[m[1]].atlas;
      return new Response(blob, { status: 200, headers: { 'Content-Type': 'image/png' } });
    }
    m = parsed.pathname.match(/^\/api\/assets\/([^/]+)\/renders$/);
    if (m && method === 'GET') {
      probe.renderListCalls.push(url);
      if (probe.failRenderList > 0) {
        probe.failRenderList -= 1;
        return Promise.reject(new TypeError('Failed to fetch'));
      }
      const action = parsed.searchParams.get('action') || '';
      const sourceVersion = parsed.searchParams.get('source_version') || '';
      const rows = Object.values(probe.renders).filter((row) => row.asset_id === m[1]
        && (!sourceVersion || row.source_version === sourceVersion)
        && (!action || row.action === action));
      // Deliberately return insertion order; created_at ties must be resolved by the frontend's id sort.
      return jsonResponse(rows.map((row) => ({ ...row, manifest: undefined })));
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
    return template.replace("__CONFIG__", json.dumps(config, ensure_ascii=False)).replace("__PNG_B64__", png_b64)


def png_base64() -> str:
    buffer = io.BytesIO()
    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def asset_version_durations(asset_id: str) -> dict[str, float]:
    detail = api_request(f"/api/assets/{asset_id}")
    version = next((item for item in detail.get("versions", []) if item.get("version") == detail.get("latest_version")), None)
    inspection = ((version or {}).get("inspection") or {})
    durations: dict[str, float] = {}
    for item in (inspection.get("animations") or {}).get("items") or []:
        durations[str(item.get("name"))] = float(item.get("duration_seconds") or 1.0)
    return durations


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="was_round5_export_ui_"))
    workspace = run_dir / "workspace"
    download_dir = OUT_DIR / "downloads"
    clear_downloads(download_dir)
    chrome_profile = run_dir / "chrome-profile"
    backend_log = (OUT_DIR / "backend.log").open("w", encoding="utf-8")
    vite_log = (OUT_DIR / "vite.log").open("w", encoding="utf-8")
    backend: subprocess.Popen | None = None
    vite: subprocess.Popen | None = None
    chrome: subprocess.Popen | None = None
    driver: CDP | None = None
    report: dict[str, Any] = {"checks": {}, "toasts": []}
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

        cycle_asset = import_glb("mannequin_rig.glb", "R5 循环测试", "humanoid")
        cycle_id = cycle_asset["asset"]["id"]
        action_job = api_request("/api/jobs", method="POST", payload={
            "type": "actions", "asset_id": cycle_id,
            "params": {"actions": ["idle", "attack", "walk", "draw_weapon"], "action_policy": "only_missing"},
        })
        action_done = wait_api_job(action_job["id"])
        if action_done.get("state") != "passed":
            raise RuntimeError(f"fixture action job failed: {action_done.get('error_message')}")
        cycle_version = str((action_done.get("result") or {}).get("version") or "")
        cycle_durations = asset_version_durations(cycle_id)
        for required in ("attack", "walk", "draw_weapon"):
            if required not in cycle_durations:
                raise RuntimeError(f"fixture missing action {required}: {cycle_durations}")

        unknown_asset = import_glb("geo_rig.glb", "R5 未知动作测试", "humanoid")
        unknown_id = unknown_asset["asset"]["id"]
        unknown_durations = asset_version_durations(unknown_id)
        if "bend" not in unknown_durations:
            raise RuntimeError(f"unknown fixture missing bend clip: {unknown_durations}")

        static_asset = import_glb("static.glb", "R5 静态测试", "building")
        static_id = static_asset["asset"]["id"]
        static_job = api_request("/api/jobs", method="POST", payload={"type": "static_export", "asset_id": static_id, "params": {}})
        static_done = wait_api_job(static_job["id"])
        if static_done.get("state") != "passed":
            raise RuntimeError(f"static fixture export failed: {static_done.get('error_message')}")
        report["fixture"] = {
            "cycle_asset_id": cycle_id, "cycle_version": cycle_version, "cycle_durations": cycle_durations,
            "unknown_asset_id": unknown_id, "unknown_durations": unknown_durations,
            "static_asset_id": static_id,
        }

        env_vite = os.environ.copy()
        env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
        env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
        vite = subprocess.Popen(["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"], cwd=str(APP_DIR / "frontend"), env=env_vite, text=True, stdout=vite_log, stderr=subprocess.STDOUT, start_new_session=True)
        wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 30, "vite dev")

        chrome = subprocess.Popen([
            CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
            f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={chrome_profile}", "--window-size=1586,992",
            "about:blank",
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(lambda: next((tab for tab in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if tab.get("type") == "page"), None), 25, "chrome page")
        driver = CDP(page["webSocketDebuggerUrl"])
        try:
            driver.send("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(download_dir)})
        except Exception as exc:  # noqa: BLE001
            report["download_behavior_error"] = str(exc)
        config = {
            "initialAssetId": cycle_id,
            "durations": {**cycle_durations, **unknown_durations},
        }
        driver.send("Page.addScriptToEvaluateOnNewDocument", {"source": make_probe_script(config, png_base64())})
        driver.send("Page.navigate", {"url": f"http://127.0.0.1:{WEB_PORT}/#/render/export"})
        driver.wait_selector(".export-page", 30)
        wait_js(driver, "document.querySelectorAll('.export-clip-row').length >= 4 && document.body.innerText.includes('R5 循环测试')", 25, "export view with cycle asset")

        page_text = driver_js(driver, "document.body.innerText") or ""
        if "Godot 导入验收配置" in page_text or "完整包" in page_text:
            raise RuntimeError("export view still advertises an unimplemented Godot package/config")
        if "仅导出散件" not in page_text or "不包含 Godot 工程或验收配置" not in page_text:
            raise RuntimeError("export view missing loose-file delivery scope copy")

        # --- R5-05: atlas off -> mask cleared, summary GLB only, zero /renders ---
        select_action(driver, "attack")
        wait_js(driver, "document.querySelector('.export-loop-hint')?.innerText.includes('单次')", 10, "attack inherits non-loop profile")
        defaults = checkbox_states(driver)
        set_checkbox(driver, "精灵图集", False)
        wait_js(driver, "(() => { const rows=[...document.querySelectorAll('.export-check-row')]; const mask=rows.find(r=>(r.innerText||'').includes('阵营色同位遮罩')); const input=mask?.querySelector('input'); return !!input && !input.checked && input.disabled; })()", 8, "mask cleared when atlas disabled")
        states_after_atlas_off = checkbox_states(driver)
        summary_after_atlas_off = driver_js(driver, "document.querySelector('.export-summary')?.innerText || ''")
        if "GLB" not in summary_after_atlas_off or "遮罩" in summary_after_atlas_off:
            raise RuntimeError(f"summary still includes mask when atlas is off: {summary_after_atlas_off!r}")
        report["checks"]["r5_05_atlas_off"] = {"defaults": defaults, "after": states_after_atlas_off, "summary": summary_after_atlas_off}

        clear_downloads(download_dir)
        posts_before = len(probe_value(driver, "renderPosts") or [])
        toasts_before = len(probe_value(driver, "toasts") or [])
        click_primary(driver)
        wait_idle(driver, 20)
        glb_downloads = wait_downloads(download_dir, lambda rows: len(rows) == 1 and rows[0]["name"].endswith(".glb"), 15, "GLB-only download")
        toasts_after_glb = wait_new_toast(driver, toasts_before, "已导出散件：GLB", 15)
        posts_after = len(probe_value(driver, "renderPosts") or [])
        if posts_after != posts_before:
            raise RuntimeError("GLB-only export still posted to /renders")
        new_toasts = toasts_after_glb[toasts_before:]
        if any("遮罩" in item or "图集" in item for item in new_toasts):
            raise RuntimeError(f"GLB-only toast mentions atlas/mask: {new_toasts}")
        report["checks"]["r5_05_glb_only"] = {"downloads": glb_downloads, "toasts": new_toasts, "render_posts": posts_after - posts_before}

        # Empty selection: uncheck the remaining GLB output -> button disabled.
        set_checkbox(driver, "动态/静态 GLB", False)
        wait_js(driver, "document.querySelector('.export-buttons .btn-primary')?.disabled === true", 8, "empty selection disables primary")
        empty_state = button_state(driver)
        empty_summary = driver_js(driver, "document.querySelector('.export-summary')?.innerText || ''")
        if "未选择" not in empty_summary or not empty_state.get("previewDisabled"):
            raise RuntimeError(f"empty selection state incorrect: {empty_state} / {empty_summary!r}")
        report["checks"]["r5_05_empty"] = {"button": empty_state, "summary": empty_summary}

        # --- R5-04/R5-05: atlas-only attack sends loop=false and downloads only atlas ---
        set_checkbox(driver, "精灵图集", True)
        wait_js(driver, "document.querySelector('.export-summary')?.innerText.includes('图集') && !document.querySelector('.export-summary')?.innerText.includes('遮罩')", 8, "atlas-only summary")
        clear_downloads(download_dir)
        posts_before = len(probe_value(driver, "renderPosts") or [])
        toasts_before = len(probe_value(driver, "toasts") or [])
        click_primary(driver)
        wait_idle(driver, 25)
        atlas_downloads = wait_downloads(download_dir, lambda rows: len(rows) == 1 and is_atlas_name(rows[0]["name"]), 15, "attack atlas-only download")
        toasts_after_attack = wait_new_toast(driver, toasts_before, "已导出散件：精灵图集", 20)
        posts = probe_value(driver, "renderPosts") or []
        attack_post = posts[posts_before:]
        if len(attack_post) != 1 or attack_post[0]["body"].get("loop") is not False:
            raise RuntimeError(f"attack render POST did not send loop=false: {attack_post}")
        latest_attack_id = (probe_value(driver, "renderOrder") or [])[-1]
        attack_record = (probe_value(driver, "renders") or {}).get(latest_attack_id)
        if not attack_record:
            raise RuntimeError("attack mock render detail missing")
        if attack_record["manifest"]["profile"].get("loop") is not False or attack_record["manifest"]["profile"].get("frame_count") != 10:
            raise RuntimeError(f"attack effective profile incorrect: {attack_record['manifest']['profile']}")
        if atlas_downloads[0]["sha256"] != attack_record["manifest"]["atlas"]["sha256"]:
            raise RuntimeError("attack atlas download SHA does not match bound manifest")
        new_toasts = toasts_after_attack[toasts_before:]
        if any("遮罩" in item for item in new_toasts):
            raise RuntimeError(f"atlas-only toast mentions mask: {new_toasts}")
        card_text = driver_js(driver, "document.querySelector('.render-record-card')?.innerText || ''") or ""
        if attack_record["id"] not in card_text:
            raise RuntimeError(f"render card does not show bound render id: {card_text!r}")
        report["checks"]["r5_04_attack"] = {"body": attack_post[0]["body"], "profile": attack_record["manifest"]["profile"], "downloads": atlas_downloads, "toasts": new_toasts}

        # --- R5-04: walk remains loop=true; draw_weapon is non-loop ---
        walk_results: dict[str, Any] = {}
        for action_name, expected_loop, expected_frames in (("walk", True, 12), ("draw_weapon", False, 13)):
            select_action(driver, action_name)
            hint = "循环" if expected_loop else "单次"
            wait_js(driver, f"document.querySelector('.export-loop-hint')?.innerText.includes('{hint}')", 10, f"{action_name} loop profile")
            clear_downloads(download_dir)
            posts_before = len(probe_value(driver, "renderPosts") or [])
            toasts_before = len(probe_value(driver, "toasts") or [])
            click_primary(driver)
            wait_idle(driver, 25)
            wait_downloads(download_dir, lambda rows: len(rows) == 1 and is_atlas_name(rows[0]["name"]), 15, f"{action_name} atlas download")
            wait_new_toast(driver, toasts_before, "已导出散件：精灵图集", 20)
            posts = probe_value(driver, "renderPosts") or []
            post_body = posts[posts_before]["body"]
            render_order = probe_value(driver, "renderOrder") or []
            detail = (probe_value(driver, "renders") or {}).get(render_order[-1])
            profile = detail["manifest"]["profile"]
            if post_body.get("loop") is not expected_loop or profile.get("loop") is not expected_loop or profile.get("frame_count") != expected_frames:
                raise RuntimeError(f"{action_name} loop/frame profile mismatch: body={post_body} profile={profile}")
            walk_results[action_name] = {"body": post_body, "profile": profile}
        report["checks"]["r5_04_walk_draw"] = walk_results

        # --- R5-06: same created_at tie must sort deterministically by id desc ---
        # A second walk render is newest; switching away and back must show the newest walk id.
        select_action(driver, "walk")
        wait_js(driver, "document.querySelector('.export-loop-hint')?.innerText.includes('循环')", 10, "walk selected again")
        clear_downloads(download_dir)
        toasts_before = len(probe_value(driver, "toasts") or [])
        click_primary(driver)
        wait_idle(driver, 25)
        wait_downloads(download_dir, lambda rows: len(rows) == 1, 15, "second walk download")
        wait_new_toast(driver, toasts_before, "已导出散件：精灵图集", 20)
        order = probe_value(driver, "renderOrder") or []
        newest_walk_id = order[-1]
        select_action(driver, "draw_weapon")
        wait_js(driver, "document.querySelector('.export-loop-hint')?.innerText.includes('单次')", 10, "draw_weapon selected for sort check")
        select_action(driver, "walk")
        wait_js(driver, f"(document.querySelector('.render-record-card')?.innerText || '').includes('{newest_walk_id}')", 15, "deterministic newest walk render card")
        report["checks"]["r5_06_deterministic_sort"] = {"newest_walk_id": newest_walk_id, "card": driver_js(driver, "document.querySelector('.render-record-card')?.innerText || ''")}

        # --- R5-06: refresh failure stops before any file request, no success toast ---
        select_action(driver, "attack")
        wait_js(driver, "document.querySelector('.export-loop-hint')?.innerText.includes('单次')", 10, "attack selected for refresh failure")
        set_frame_size(driver, "256x256")
        time.sleep(0.3)
        driver_js(driver, "window.__wasExportProbe.failRenderList = 1; window.__wasExportProbe.nextRenderPlans.push({id: 'render_001001', jobId: 'job_001001'}); true")
        clear_downloads(download_dir)
        posts_before = len(probe_value(driver, "renderPosts") or [])
        toasts_before = len(probe_value(driver, "toasts") or [])
        files_before = len(probe_value(driver, "fileRequests") or [])
        click_primary(driver)
        wait_idle(driver, 25)
        wait_js(driver, "Boolean(document.querySelector('.export-settings .phase-banner.error'))", 15, "refresh failure error banner")
        time.sleep(0.6)
        posts = probe_value(driver, "renderPosts") or []
        file_requests = probe_value(driver, "fileRequests") or []
        toasts = probe_value(driver, "toasts") or []
        new_toasts = toasts[toasts_before:]
        if any("已导出散件" in item for item in new_toasts):
            raise RuntimeError(f"refresh failure still produced a success toast: {new_toasts}")
        if len(file_requests) != files_before:
            raise RuntimeError(f"refresh failure triggered file requests: {file_requests[files_before:]}")
        if download_snapshot(download_dir):
            raise RuntimeError(f"refresh failure downloaded stale files: {download_snapshot(download_dir)}")
        if len(posts) != posts_before + 1 or posts[-1]["body"].get("frame_size") != 256 or posts[-1]["body"].get("loop") is not False:
            raise RuntimeError(f"refresh-failure render POST incorrect: {posts[posts_before:]}")
        card_after_failure = driver_js(driver, "document.querySelector('.render-record-card')?.innerText || ''") or ""
        if card_after_failure:
            raise RuntimeError(f"stale render card survived refresh failure: {card_after_failure!r}")
        error_banner = driver_js(driver, "document.querySelector('.export-settings .phase-banner.error')?.innerText || ''") or ""
        retry_button = button_state(driver)
        report["checks"]["r5_06_refresh_failure"] = {
            "toasts": new_toasts, "file_requests": file_requests[files_before:], "error": error_banner, "button": retry_button,
        }

        # Retry after network recovery delivers the bound render id and matching SHA.
        driver_js(driver, "window.__wasExportProbe.nextRenderPlans.push({id: 'render_001002', jobId: 'job_001002'}); true")
        clear_downloads(download_dir)
        toasts_before = len(probe_value(driver, "toasts") or [])
        files_before = len(probe_value(driver, "fileRequests") or [])
        click_primary(driver)
        wait_idle(driver, 25)
        retry_downloads = wait_downloads(download_dir, lambda rows: len(rows) == 1 and is_atlas_name(rows[0]["name"]), 15, "retry atlas download")
        toasts_after_retry = wait_new_toast(driver, toasts_before, "已导出散件：精灵图集", 20)
        retry_detail = (probe_value(driver, "renders") or {}).get("render_001002")
        if not retry_detail or retry_downloads[0]["sha256"] != retry_detail["manifest"]["atlas"]["sha256"]:
            raise RuntimeError("retry atlas download does not match bound render_001002 manifest")
        retry_file_requests = (probe_value(driver, "fileRequests") or [])[files_before:]
        if not any(item["id"] == "render_001002" and item["kind"] == "atlas" for item in retry_file_requests):
            raise RuntimeError(f"retry did not fetch bound render id: {retry_file_requests}")
        retry_card = driver_js(driver, "document.querySelector('.render-record-card')?.innerText || ''") or ""
        if "render_001002" not in retry_card or retry_detail["manifest"]["profile"].get("frame_count") != 10:
            raise RuntimeError(f"retry render card/profile incorrect: {retry_card!r}")
        report["checks"]["r5_06_retry"] = {"downloads": retry_downloads, "file_requests": retry_file_requests, "toasts": toasts_after_retry[toasts_before:]}

        # Detail response from another render id/size must be rejected before download.
        driver_js(driver, "window.__wasExportProbe.nextRenderPlans.push({id: 'render_001003', jobId: 'job_001003', detailFrameSize: 128}); true")
        clear_downloads(download_dir)
        toasts_before = len(probe_value(driver, "toasts") or [])
        files_before = len(probe_value(driver, "fileRequests") or [])
        click_primary(driver)
        wait_idle(driver, 25)
        wait_js(driver, "Boolean(document.querySelector('.export-settings .phase-banner.error'))", 15, "detail mismatch error")
        time.sleep(0.5)
        if download_snapshot(download_dir):
            raise RuntimeError("detail mismatch still downloaded a file")
        if len(probe_value(driver, "fileRequests") or []) != files_before:
            raise RuntimeError("detail mismatch triggered file requests")
        mismatch_toasts = (probe_value(driver, "toasts") or [])[toasts_before:]
        if any("已导出散件" in item for item in mismatch_toasts):
            raise RuntimeError(f"detail mismatch produced success toast: {mismatch_toasts}")
        report["checks"]["r5_06_detail_mismatch"] = {
            "toasts": mismatch_toasts,
            "error": driver_js(driver, "document.querySelector('.export-settings .phase-banner.error')?.innerText || ''"),
        }

        # Atlas + mask both selected: toast/report/downloads follow the effective output list and hashes.
        set_checkbox(driver, "阵营色同位遮罩", True)
        wait_js(driver, "document.querySelector('.export-summary')?.innerText.includes('遮罩')", 8, "atlas+mask summary")
        driver_js(driver, "window.__wasExportProbe.nextRenderPlans.push({id: 'render_001004', jobId: 'job_001004'}); true")
        clear_downloads(download_dir)
        toasts_before = len(probe_value(driver, "toasts") or [])
        click_primary(driver)
        wait_idle(driver, 25)
        both_downloads = wait_downloads(download_dir, lambda rows: len(rows) == 2, 15, "atlas+mask downloads")
        both_toasts = wait_new_toast(driver, toasts_before, "阵营色遮罩", 20)
        both_detail = (probe_value(driver, "renders") or {}).get("render_001004")
        by_name = {item["name"]: item for item in both_downloads}
        atlas_item = next((v for k, v in by_name.items() if is_atlas_name(k)), None)
        mask_item = next((v for k, v in by_name.items() if is_mask_name(k)), None)
        if not atlas_item or not mask_item or not both_detail:
            raise RuntimeError(f"atlas+mask downloads incomplete: {both_downloads}")
        if atlas_item["sha256"] != both_detail["manifest"]["atlas"]["sha256"] or mask_item["sha256"] != both_detail["manifest"]["mask_atlas"]["sha256"]:
            raise RuntimeError("atlas+mask SHA verification mismatch")
        new_both_toasts = both_toasts[toasts_before:]
        if not any("已导出散件" in item and "精灵图集" in item and "阵营色遮罩" in item for item in new_both_toasts):
            raise RuntimeError(f"atlas+mask toast does not reflect downloads: {both_toasts[toasts_before:]}")
        if any(Path(item["name"]).suffix.lower() not in {".png", ".glb"} for item in both_downloads):
            raise RuntimeError(f"loose export unexpectedly delivered non-loose files: {both_downloads}")
        report["checks"]["r5_05_atlas_mask"] = {"downloads": both_downloads, "toasts": new_both_toasts}

        # --- R5-04: unknown GLB action requires explicit loop override ---
        driver_js(driver, f"localStorage.setItem('was-selected-asset', '{unknown_id}'); location.reload(); true")
        wait_js(driver, "document.body.innerText.includes('R5 未知动作测试') && document.querySelectorAll('.export-clip-row').length >= 1", 25, "unknown asset reloaded")
        select_action(driver, "bend")
        wait_js(driver, "document.querySelector('.export-loop-hint')?.innerText.includes('待显式选择')", 10, "unknown loop unresolved")
        unresolved_button = button_state(driver)
        unresolved_select = driver_js(driver, "(() => { const s=document.querySelector('#export-loop-mode'); return s ? { value: s.value, inheritDisabled: s.querySelector('option[value=inherit]')?.disabled } : null; })()")
        if not unresolved_button.get("primaryDisabled") or not unresolved_button.get("previewDisabled") or not unresolved_select or not unresolved_select.get("inheritDisabled"):
            raise RuntimeError(f"unknown GLB was not gated on explicit loop choice: {unresolved_button} {unresolved_select}")
        report["checks"]["r5_04_unknown_gate"] = {"button": unresolved_button, "select": unresolved_select}

        set_loop_override(driver, "loop")
        wait_js(driver, "document.querySelector('.export-loop-hint')?.innerText.includes('循环') && document.querySelector('.export-summary')?.innerText.includes('手动覆盖')", 8, "unknown loop override loop")
        # Keep only atlas selected for the explicit override POST checks.
        set_checkbox(driver, "动态/静态 GLB", False)
        set_checkbox(driver, "阵营色同位遮罩", False)
        clear_downloads(download_dir)
        posts_before = len(probe_value(driver, "renderPosts") or [])
        toasts_before = len(probe_value(driver, "toasts") or [])
        click_primary(driver)
        wait_idle(driver, 25)
        wait_downloads(download_dir, lambda rows: len(rows) == 1 and is_atlas_name(rows[0]["name"]), 15, "unknown loop atlas")
        wait_new_toast(driver, toasts_before, "已导出散件：精灵图集", 20)
        posts = probe_value(driver, "renderPosts") or []
        if posts[posts_before]["body"].get("loop") is not True or posts[posts_before]["body"].get("action") != "bend":
            raise RuntimeError(f"unknown loop=true override not sent: {posts[posts_before:]}")

        set_loop_override(driver, "once")
        wait_js(driver, "document.querySelector('.export-summary')?.innerText.includes('单次')", 8, "unknown loop override once")
        clear_downloads(download_dir)
        posts_before = len(probe_value(driver, "renderPosts") or [])
        toasts_before = len(probe_value(driver, "toasts") or [])
        click_primary(driver)
        wait_idle(driver, 25)
        wait_downloads(download_dir, lambda rows: len(rows) == 1 and is_atlas_name(rows[0]["name"]), 15, "unknown once atlas")
        wait_new_toast(driver, toasts_before, "已导出散件：精灵图集", 20)
        posts = probe_value(driver, "renderPosts") or []
        render_order = probe_value(driver, "renderOrder") or []
        once_detail = (probe_value(driver, "renders") or {}).get(render_order[-1])
        if posts[posts_before]["body"].get("loop") is not False or once_detail["manifest"]["profile"].get("loop") is not False:
            raise RuntimeError(f"unknown loop=false override not sent/applied: {posts[posts_before:]}")
        report["checks"]["r5_04_unknown_override"] = {
            "loop_true_body": posts[posts_before - 1]["body"] if len(posts) > posts_before else None,
            "loop_false_body": posts[posts_before]["body"],
            "loop_false_profile": once_detail["manifest"]["profile"],
        }

        # --- Static asset: action=static, fps=1, loop=false, frame_count=1 ---
        driver_js(driver, f"localStorage.setItem('was-selected-asset', '{static_id}'); location.reload(); true")
        wait_js(driver, "document.body.innerText.includes('R5 静态测试') && document.querySelector('.export-loop-field select')?.disabled === true", 25, "static asset reloaded")
        set_checkbox(driver, "动态/静态 GLB", False)
        set_checkbox(driver, "阵营色同位遮罩", False)
        wait_js(driver, "document.querySelector('.export-summary')?.innerText.includes('图集')", 8, "static atlas-only summary")
        static_buttons = button_state(driver)
        if static_buttons.get("primaryDisabled") or static_buttons.get("previewDisabled"):
            raise RuntimeError(f"static atlas export controls unexpectedly disabled: {static_buttons}")
        clear_downloads(download_dir)
        toasts_before = len(probe_value(driver, "toasts") or [])
        click_primary(driver)
        wait_idle(driver, 25)
        static_downloads = wait_downloads(download_dir, lambda rows: len(rows) == 1 and is_atlas_name(rows[0]["name"]), 15, "static atlas download")
        wait_new_toast(driver, toasts_before, "已导出散件：精灵图集", 20)
        static_posts = probe_value(driver, "renderPosts") or []
        static_body = static_posts[-1]["body"] if static_posts else {}
        static_render_order = probe_value(driver, "renderOrder") or []
        static_detail = (probe_value(driver, "renders") or {}).get(static_render_order[-1]) if static_render_order else None
        static_profile = (static_detail or {}).get("manifest", {}).get("profile", {})
        if static_body.get("action") != "static" or static_body.get("fps") != 1 or static_body.get("loop") is not False:
            raise RuntimeError(f"static render POST incorrect: {static_body}")
        if static_profile.get("loop") is not False or static_profile.get("fps") != 1 or static_profile.get("frame_count") != 1 or static_profile.get("direction_count") != 1:
            raise RuntimeError(f"static manifest profile incorrect: {static_profile}")
        if static_downloads[0]["sha256"] != static_detail["manifest"]["atlas"]["sha256"]:
            raise RuntimeError("static atlas download SHA mismatch")
        report["checks"]["r5_04_static"] = {"body": static_body, "profile": static_profile, "downloads": static_downloads}

        report["all_toasts"] = probe_value(driver, "toasts") or []
        report["browser_errors"] = list(driver.errors)
        (OUT_DIR / "round5_export_ui_result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("ROUND5_EXPORT_UI_OK", json.dumps({
            "checks": {key: True for key in report["checks"]},
            "attack_body": report["checks"]["r5_04_attack"]["body"],
            "walk": report["checks"]["r5_04_walk_draw"]["walk"]["body"],
            "draw_weapon": report["checks"]["r5_04_walk_draw"]["draw_weapon"]["body"],
            "unknown_gate": report["checks"]["r5_04_unknown_gate"],
            "r5_05_glb_only": report["checks"]["r5_05_glb_only"],
            "r5_06_refresh_failure": report["checks"]["r5_06_refresh_failure"],
        }, ensure_ascii=False), flush=True)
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
