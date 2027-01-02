#!/usr/bin/env python3
"""Real Chrome regression for R11 batch 10 UI simplification and preprocessing.

Uses the actual Vite app + FastAPI backend in an isolated workspace.  The
probe exercises empty/loading/error recovery, 13 pages across four layouts,
light theme, notifications, all 54 glossary entries, keyboard focus,
long names, and the real mesh-repair preview/apply boundary.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
OUT_DIR = Path(os.environ.get(
    "WAS_R11_B10_EVIDENCE_DIR",
    str(REPO / "docs" / "warfire_asset_studio" / "evidence" / "round11_batch10"),
))
SCREEN_DIR = OUT_DIR / "screenshots"
LOG_DIR = OUT_DIR / "logs"
TOKEN = "was-round11-batch10-ui"
API_PORT = int(os.environ.get("WAS_R11_B10_API_PORT", "8821"))
WEB_PORT = int(os.environ.get("WAS_R11_B10_WEB_PORT", "1453"))
CDP_PORT = int(os.environ.get("WAS_R11_B10_CDP_PORT", "9361"))
API = f"http://127.0.0.1:{API_PORT}"
WEB = f"http://127.0.0.1:{WEB_PORT}"
BLENDER = os.environ.get("WAS_BLENDER_PATH", "/Applications/Blender.app/Contents/MacOS/Blender")
GODOT = os.environ.get("WAS_GODOT_PATH", "/Applications/Godot.app/Contents/MacOS/Godot")
AUTH = {"Authorization": f"Bearer {TOKEN}"}
EXAMPLES = REPO / "WarfireAssetStudio" / "examples"
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
LONG_NAME = "LongAsset_" + "B" * 132 + "_End"
LONG_FILENAME = "long_source_" + "a" * 132 + ".glb"

ROUTES: list[dict[str, Any]] = [
    {"slug": "01_library", "hash": "/library", "page": ".library-page", "panels": [".library-tree", ".library-center", ".library-preview"]},
    {"slug": "02_generation", "hash": "/generation", "page": ".generation-page", "panels": [".gen-groups", ".gen-center", ".gen-params"]},
    {"slug": "13_inspect", "hash": "/model/inspect", "page": ".inspect-page", "panels": [".inspect-checks", ".inspect-center", ".inspect-settings"]},
    {"slug": "03_rigging", "hash": "/model/rigging", "page": ".rig-page", "panels": [".rig-tree", ".rig-center", ".rig-inspector"]},
    {"slug": "04_equipment", "hash": "/model/equipment", "page": ".phase-model-page", "panels": [".phase-side", ".phase-center", ".phase-inspector"]},
    {"slug": "05_mounts", "hash": "/model/mounts", "page": ".mounts-page", "panels": [".mounts-left", ".mounts-center", ".mounts-right"]},
    {"slug": "06_animation", "hash": "/animation", "page": ".animation-page", "panels": [".animation-library", ".animation-center", ".animation-props"]},
    {"slug": "07_team_color", "hash": "/render/team-color", "page": ".team-page", "panels": [".team-regions", ".team-center", ".team-inspector"]},
    {"slug": "08_export", "hash": "/render/export", "page": ".export-page", "panels": [".export-actions", ".export-center", ".export-settings"]},
    {"slug": "09_batch", "hash": "/batch", "page": ".batch-page", "panels": [".batch-center", ".batch-steps"]},
    {"slug": "10_tasks", "hash": "/tasks", "page": ".tasks-page", "panels": [".tasks-main", ".task-detail"]},
    {"slug": "11_settings", "hash": "/settings", "page": ".settings-page", "panels": [".settings-nav", ".settings-main"]},
    {"slug": "12_compare", "hash": "/compare", "page": ".compare-page", "panels": [".compare-main", ".compare-settings"]},
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def api_request(path: str, *, method: str = "GET", payload: Any = None, raw: bytes | None = None, timeout: float = 180.0) -> Any:
    headers = dict(AUTH)
    data = raw
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif raw is not None:
        headers["Content-Type"] = "application/octet-stream"
    request = urllib.request.Request(f"{API}{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else None


def import_asset(path: Path, *, name: str, kind: str, filename: str | None = None) -> dict[str, Any]:
    query = urllib.parse.urlencode({"filename": filename or path.name, "name": name, "kind": kind})
    return api_request(f"/api/assets/import?{query}", method="POST", raw=path.read_bytes())


def make_open_box_glb(temp_dir: Path) -> Path:
    script = temp_dir / "make_open_box.py"
    output = temp_dir / "open_box_batch10.glb"
    script.write_text(
        """import bpy, bmesh, os
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=2.0)
obj = bpy.context.active_object
mat = bpy.data.materials.new('WAS_B10_ProbeMaterial')
mat.use_nodes = True
obj.data.materials.append(mat)
bm = bmesh.new()
bm.from_mesh(obj.data)
bm.faces.ensure_lookup_table()
bm.faces.remove(bm.faces[-1])
bm.to_mesh(obj.data)
bm.free()
bpy.ops.export_scene.gltf(filepath=os.environ['WAS_TEST_BOX_OUT'], export_format='GLB', export_materials='EXPORT')
""",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["WAS_TEST_BOX_OUT"] = str(output)
    proc = subprocess.run(
        [BLENDER, "--background", "--factory-startup", "--python", str(script)],
        text=True, capture_output=True, timeout=90, env=env,
    )
    if proc.returncode != 0 or not output.is_file():
        raise RuntimeError(f"open-box fixture generation failed: {proc.stderr[-1200:]}")
    return output


def js(driver: CDP, expression: str) -> Any:
    return driver.js(expression, await_promise=False)


def wait_js(driver: CDP, expression: str, timeout: float, label: str) -> Any:
    return wait_for(lambda: js(driver, expression), timeout, label, interval=0.08)


def press_key(driver: CDP, key: str, code: str, vk: int = 0, *, modifiers: int = 0) -> None:
    base = {
        "key": key,
        "code": code,
        "windowsVirtualKeyCode": vk,
        "nativeVirtualKeyCode": vk,
        "modifiers": modifiers,
    }
    driver.send("Input.dispatchKeyEvent", {"type": "rawKeyDown", **base})
    driver.send("Input.dispatchKeyEvent", {"type": "keyUp", **base})


def dispatch_enter_on_focused(driver: CDP) -> None:
    driver.send("Input.dispatchKeyEvent", {
        "type": "keyDown", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13,
        "nativeVirtualKeyCode": 13, "text": "\r",
    })
    driver.send("Input.dispatchKeyEvent", {
        "type": "keyUp", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13,
        "nativeVirtualKeyCode": 13,
    })


def navigate(driver: CDP, selector: str, hash_value: str, timeout: float = 20) -> None:
    js(driver, f"location.hash = '#{hash_value}'")
    driver.wait_selector(selector, timeout)
    wait_js(driver, f"!!document.querySelector({json.dumps(selector)})", timeout, f"page {hash_value}")


def set_theme_via_settings(driver: CDP, theme: str) -> None:
    navigate(driver, ".settings-page", "/settings")
    if not driver.click_text("button", "通用设置", exact=True):
        raise RuntimeError("settings general tab missing")
    wait_js(driver, "!!document.querySelector('.setting-card .toggle')", 8, "theme toggle")
    if js(driver, "document.documentElement.dataset.theme") != theme:
        js(driver, "document.querySelector('.setting-card .toggle').click()")
    wait_js(driver, f"document.documentElement.dataset.theme === {json.dumps(theme)}", 8, f"theme {theme}")


def page_metrics(driver: CDP, route: dict[str, Any]) -> dict[str, Any]:
    return js(driver, f"""(() => {{
      const page = document.querySelector({json.dumps(route['page'])});
      const ws = document.querySelector('.workspace-scroll');
      const panels = {json.dumps(route['panels'])}.map(sel => {{
        const el = document.querySelector(sel);
        if (!el) return {{ sel, exists: false }};
        const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
        return {{ sel, exists: true, visible: s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0,
                   left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width) }};
      }});
      const status = document.querySelector('.statusbar');
      const statusAsset = document.querySelector('.status-asset');
      const batch = document.querySelector('.batch-page .empty-state');
      return {{
        href: location.hash,
        vw: innerWidth, vh: innerHeight,
        theme: document.documentElement.dataset.theme || 'dark',
        docW: document.documentElement.scrollWidth, bodyW: document.body.scrollWidth,
        wsScrollW: ws?.scrollWidth || 0, wsClientW: ws?.clientWidth || 0,
        pageRight: page?.getBoundingClientRect().right || 0,
        panels,
        statusOverflow: !!status && status.scrollWidth > status.clientWidth + 2,
        statusAssetTitle: statusAsset?.getAttribute('title') || '',
        statusAssetEllipsized: !!statusAsset && statusAsset.scrollWidth > statusAsset.clientWidth + 1,
        buttons: document.querySelectorAll('main button, main a[href]').length,
        batchEmptyState: batch ? (batch.innerText || '').trim().slice(0, 80) : '',
      }};
    }})()""")


def run():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="was_batch10_ui_"))
    workspace = temp_dir / "workspace"
    profile = temp_dir / "chrome-profile"
    open_box = make_open_box_glb(temp_dir)
    backend = vite = chrome = None
    driver: CDP | None = None
    result: dict[str, Any] = {"checks": {}, "layouts": [], "screenshots": [], "browser_errors": []}
    try:
        env = os.environ.copy()
        env.update({
            "WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace),
            "WAS_BLENDER_PATH": BLENDER, "WAS_GODOT_PATH": GODOT, "WAS_DISABLE_GENERATION_RUNNER": "1",
            "WAS_ALLOWED_ORIGINS": f"{WEB},http://localhost:{WEB_PORT},tauri://localhost,http://tauri.localhost,https://tauri.localhost",
        })
        backend = subprocess.Popen([str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env,
                                   text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        wait_for(lambda: fetch_json(f"{API}/api/health", TOKEN).get("ok") is True, 25, "backend health")

        env_vite = os.environ.copy()
        env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
        env_vite.update({"VITE_WAS_API_URL": API, "VITE_WAS_TOKEN": TOKEN})
        vite = subprocess.Popen(["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"],
                                cwd=str(APP_DIR / "frontend"), env=env_vite, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        wait_for(lambda: urllib.request.urlopen(f"{WEB}/", timeout=2).status == 200, 25, "vite dev")

        chrome = subprocess.Popen([
            CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
            f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={profile}", "--window-size=1440,849",
            f"{WEB}/#/library",
        ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(lambda: next((t for t in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if t.get("type") == "page"), None), 20, "chrome page")
        driver = CDP(page["webSocketDebuggerUrl"])
        driver.set_viewport(1440, 849)
        driver.wait_selector(".app-shell", 20)
        driver.wait_selector(".library-page", 20)
        wait_js(driver, "document.body.innerText.includes('还没有资产')", 12, "empty library state")
        driver.screenshot(SCREEN_DIR / "chrome_empty_library_1440x849.png")
        result["screenshots"].append("screenshots/chrome_empty_library_1440x849.png")
        result["checks"]["empty_library"] = {"ok": True, "text": "还没有资产"}

        # Seed four distinct real/derived files into the isolated workspace.
        humanoid = import_asset(EXAMPLES / "mannequin_static.glb", name=LONG_NAME, kind="humanoid", filename=LONG_FILENAME)["asset"]
        equipment = import_asset(BASELINE / "static.glb", name="Probe Equipment", kind="equipment")["asset"]
        mount = import_asset(EXAMPLES / "mannequin_rig.glb", name="Probe Mount", kind="mount")["asset"]
        building = import_asset(open_box, name="Probe Open Box", kind="building")["asset"]
        result["assets"] = {
            "humanoid": humanoid["id"], "equipment": equipment["id"], "mount": mount["id"], "building": building["id"],
        }

        js(driver, f"localStorage.setItem('was-selected-asset', {json.dumps(humanoid['id'])}); localStorage.setItem('was-batch-selection', JSON.stringify([{json.dumps(humanoid['id'])}])); localStorage.removeItem('was-delay-done'); localStorage.removeItem('was-force-error')")
        driver.send("Page.addScriptToEvaluateOnNewDocument", {"source": r"""
          (() => {
            const original = window.fetch.bind(window);
            window.__wasFetchLog = [];
            window.fetch = async (input, init = {}) => {
              const url = typeof input === 'string' ? input : String(input?.url || '');
              const method = String(init?.method || input?.method || 'GET').toUpperCase();
              if (method !== 'GET' && url.includes('/api/')) {
                let body = null; try { body = init?.body ? JSON.parse(String(init.body)) : null; } catch {}
                window.__wasFetchLog.push({ url, method, body });
              }
              if (url.includes('/api/assets') && localStorage.getItem('was-force-error') === '1') {
                localStorage.removeItem('was-force-error');
                throw new Error('模拟本地服务暂不可用');
              }
              if (url.includes('/api/assets') && !localStorage.getItem('was-delay-done')) {
                localStorage.setItem('was-delay-done', '1');
                await new Promise(resolve => setTimeout(resolve, 1700));
              }
              return original(input, init);
            };
          })();
        """})
        driver.send("Page.reload", {})
        wait_js(driver, "!!document.querySelector('.offline-banner.is-loading')", 6, "loading banner")
        driver.screenshot(SCREEN_DIR / "chrome_loading_library_1440x849.png")
        result["screenshots"].append("screenshots/chrome_loading_library_1440x849.png")
        result["checks"]["loading_state"] = {"ok": True, "banner": js(driver, "document.querySelector('.offline-banner.is-loading')?.innerText || ''")}
        wait_js(driver, "document.querySelectorAll('.asset-card').length >= 4 && !document.querySelector('.offline-banner.is-loading')", 20, "seeded library loaded")
        wait_js(driver, f"(document.querySelector('.library-preview h2')?.textContent || '').includes({json.dumps(LONG_NAME)})", 15, "long asset selected")

        # Error state must expose a visible alert and working reconnect action.
        js(driver, "localStorage.setItem('was-force-error', '1')")
        driver.send("Page.reload", {})
        wait_js(driver, "!!document.querySelector('.offline-banner[role=alert]')", 12, "offline alert")
        error_text = str(js(driver, "document.querySelector('.offline-banner[role=alert]')?.innerText || ''"))
        if "模拟本地服务暂不可用" not in error_text or "重新连接" not in error_text:
            raise RuntimeError(f"error state lacks direct reason/recovery: {error_text}")
        driver.screenshot(SCREEN_DIR / "chrome_error_library_1440x849.png")
        result["screenshots"].append("screenshots/chrome_error_library_1440x849.png")
        if not driver.click_text("button", "重新连接", exact=True):
            raise RuntimeError("reconnect button missing")
        wait_js(driver, "document.querySelectorAll('.asset-card').length >= 4 && !document.querySelector('.offline-banner[role=alert]')", 20, "reconnect recovered")
        result["checks"]["error_state"] = {"ok": True, "message": error_text, "recovered": True}

        # Layout matrix: every page at 1440x849, 1024x768, 480x849 and light 1440x849.
        modes = [("dark", 1440, 849), ("dark", 1024, 768), ("dark", 480, 849), ("light", 1440, 849)]
        for theme, width, height in modes:
            driver.set_viewport(width, height)
            if theme == "light":
                set_theme_via_settings(driver, "light")
            else:
                js(driver, "document.documentElement.dataset.theme = 'dark'")
            for route in ROUTES:
                navigate(driver, route["page"], route["hash"], 20)
                if route["slug"] == "09_batch":
                    wait_js(driver, "!!document.querySelector('.batch-layout .batch-steps')", 20, "batch layout")
                time.sleep(0.18)
                metrics = page_metrics(driver, route)
                metrics.update({"mode": f"{theme}_{width}x{height}", "slug": route["slug"]})
                bad_panels = [p for p in metrics["panels"] if not p.get("visible") or p.get("left", 0) < -1 or p.get("right", 0) > width + 2]
                if metrics["docW"] > width + 2 or metrics["bodyW"] > width + 2 or metrics["wsScrollW"] > metrics["wsClientW"] + 2 or metrics["pageRight"] > width + 2:
                    raise RuntimeError(f"horizontal overflow {theme} {width}x{height} {route['hash']}: {metrics}")
                if metrics["statusOverflow"]:
                    raise RuntimeError(f"status bar overflow for long filename {theme} {width}x{height}: {metrics}")
                if bad_panels:
                    raise RuntimeError(f"panels hidden/out of bounds {theme} {width}x{height} {route['hash']}: {bad_panels}")
                if metrics["statusAssetTitle"] != LONG_NAME:
                    raise RuntimeError(f"long asset title lost on {route['hash']}: {metrics['statusAssetTitle']!r}")
                if theme == "light" and metrics["theme"] != "light":
                    raise RuntimeError(f"light theme not active on {route['hash']}")
                shot = f"screenshots/chrome_{route['slug']}_{width}x{height}{'_light' if theme == 'light' else ''}.png"
                driver.screenshot(OUT_DIR / shot)
                result["screenshots"].append(shot)
                result["layouts"].append(metrics)
        set_theme_via_settings(driver, "dark")
        driver.set_viewport(1440, 849)

        # 480px drawer remains usable and dismisses with Esc.
        driver.set_viewport(480, 849)
        navigate(driver, ".library-page", "/library")
        js(driver, "document.querySelector('.drawer-toggle').focus(); document.querySelector('.drawer-toggle').click()")
        wait_js(driver, "document.querySelector('.rail.open') && document.querySelector('.rail.open').getBoundingClientRect().right <= 250", 5, "480 drawer open")
        press_key(driver, "Escape", "Escape", 53)
        wait_js(driver, "!document.querySelector('.rail.open') && document.activeElement?.classList.contains('drawer-toggle')", 5, "480 drawer escape restores toggle")
        result["checks"]["drawer_480"] = {"ok": True}
        driver.set_viewport(1440, 849)

        # Preprocess capability boundary on an unbound humanoid.
        navigate(driver, ".library-page", "/library")
        if not driver.click_text(".asset-card", "LongAsset_"):
            # The cards may be list rows; fall back to direct selected preview already in store.
            pass
        driver.wait_selector(".library-preview", 10)
        if not driver.click_text(".library-preview button", "进入模型制作"):
            raise RuntimeError("enter inspect button missing")
        driver.wait_hash("#/model/inspect", 15)
        wait_js(driver, "document.querySelector('.inspect-page .glb-viewer')?.dataset.hasModel === 'true'", 60, "inspect model loaded")
        wait_js(driver, "!!document.querySelector('.preprocess-boundary') && document.querySelector('.inspect-page .preprocess-boundary').getBoundingClientRect().height > 0", 10, "preprocess boundary")
        preprocess = js(driver, """(() => {
          const switches = [...document.querySelectorAll('.inspect-settings .toggle')];
          const height = document.querySelector('#inspect-target-height');
          const fill = [...document.querySelectorAll('.inspect-settings .check-line')].find(x => (x.textContent || '').includes('填补闭合小孔洞'))?.querySelector('input');
          const center = [...document.querySelectorAll('.inspect-toolbar button')].find(x => (x.textContent || '').includes('居中复位'));
          const primary = document.querySelector('.inspect-settings .inspector-footer .btn-primary');
          return {
            boundary: document.querySelector('.preprocess-boundary')?.innerText || '',
            switches: switches.map(b => ({ text: b.closest('.setting-line')?.innerText || '', disabled: b.disabled })),
            heightDisabled: height?.disabled ?? true,
            heightValue: height?.value || '',
            fillDisabled: fill?.disabled ?? true,
            centerDisabled: center?.disabled ?? true,
            primary: primary?.innerText || '',
            orientation: document.querySelector('.preprocess-unavailable')?.innerText || '',
          };
        })()""")
        if "只读检测" not in preprocess["boundary"] or "绑前校准" not in preprocess["boundary"]:
            raise RuntimeError(f"humanoid preprocess boundary text missing: {preprocess}")
        if not preprocess["switches"] or any(item["disabled"] for item in preprocess["switches"][:2]) or preprocess["heightDisabled"]:
            raise RuntimeError(f"humanoid binding defaults unexpectedly disabled: {preprocess}")
        if not preprocess["fillDisabled"] or "没有可填补的孔洞" not in str(js(driver, "[...document.querySelectorAll('.inspect-settings .check-line')].find(x => (x.textContent || '').includes('填补闭合小孔洞'))?.getAttribute('title') || ''")):
            raise RuntimeError(f"zero-boundary fill-holes state invalid: {preprocess}")
        if "校正朝向未实现" not in preprocess["orientation"] or "返回资产库重新导入" not in preprocess["orientation"]:
            raise RuntimeError(f"orientation disabled reason/recovery missing: {preprocess}")
        if "进入骨骼绑定" not in preprocess["primary"]:
            raise RuntimeError(f"humanoid next action label mismatch: {preprocess['primary']}")
        # Target height is an actual persisted downstream setting, not a local fake.
        js(driver, "(() => { const i = document.querySelector('#inspect-target-height'); i.value='1.85'; i.dispatchEvent(new Event('change', {bubbles:true})); })()")
        wait_for(lambda: api_request("/api/settings").get("preprocess_defaults", {}).get("targetHeight") == 1.85, 8, "persisted target height")
        js(driver, "(() => { const i = document.querySelector('#inspect-target-height'); i.value='1.80'; i.dispatchEvent(new Event('change', {bubbles:true})); })()")
        wait_for(lambda: api_request("/api/settings").get("preprocess_defaults", {}).get("targetHeight") == 1.8, 8, "restored target height")
        # Camera reset is real and changes only preview state.
        js(driver, "[...document.querySelectorAll('.inspect-toolbar button')].find(b => (b.textContent || '').includes('居中复位'))?.click()")
        time.sleep(0.35)
        initial_distance = float(js(driver, "Number(document.querySelector('.inspect-page .glb-viewer')?.dataset.cameraDistance || 0)"))
        rect = js(driver, "(() => { const r = document.querySelector('.inspect-page .glb-viewer canvas').getBoundingClientRect(); return {x:r.left+r.width/2,y:r.top+r.height/2}; })()")
        driver.send("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": rect["x"], "y": rect["y"], "deltaX": 0, "deltaY": -720})
        wait_js(driver, f"Math.abs(Number(document.querySelector('.inspect-page .glb-viewer')?.dataset.cameraDistance || 0) - {initial_distance}) > 0.05", 5, "camera zoom changed")
        reset_button = js(driver, "(() => { const b=[...document.querySelectorAll('.inspect-toolbar button')].find(x => (x.textContent || '').includes('居中复位')); return {disabled:b?.disabled, text:b?.innerText||''}; })()")
        js(driver, "[...document.querySelectorAll('.inspect-toolbar button')].find(b => (b.textContent || '').includes('居中复位'))?.click()")
        time.sleep(0.4)
        reset_distance = float(js(driver, "Number(document.querySelector('.inspect-page .glb-viewer')?.dataset.cameraDistance || 0)"))
        if abs(reset_distance - initial_distance) >= 0.03:
            raise RuntimeError(f"camera reset distance mismatch: initial={initial_distance} after={reset_distance} button={reset_button}")
        result["checks"]["preprocess_humanoid"] = {"ok": True, **preprocess, "initial_camera_distance": initial_distance}

        # Recheck must target the currently displayed version explicitly.
        js(driver, "window.__wasFetchLog = []")
        if not driver.click_text(".inspect-settings .inspector-footer button", "重新检测当前版本"):
            raise RuntimeError("refresh current version button missing")
        wait_js(driver, "window.__wasFetchLog.some(x => String(x.url).endsWith('/api/jobs') && x.body?.type === 'inspect')", 10, "inspect request sent")
        inspect_job = next(item for item in js(driver, "window.__wasFetchLog") if str(item.get("url", "")).endswith("/api/jobs") and (item.get("body") or {}).get("type") == "inspect")
        if (inspect_job.get("body") or {}).get("params", {}).get("source_version") != "v0001":
            raise RuntimeError(f"inspect did not bind displayed version: {inspect_job}")
        wait_js(driver, "document.body.innerText.includes('模型结构检查已更新')", 30, "inspect job done")
        result["checks"]["inspect_source_version"] = {"ok": True, "request": inspect_job}

        # Static/non-humanoid routing labels are truthful.
        for asset_name, expected_label, expected_hash in [
            ("Probe Equipment", "进入装备挂点", "#/model/equipment"),
            ("Probe Mount", "进入骑乘装配", "#/model/mounts"),
            ("Probe Open Box", "执行静态导出并复检", None),
        ]:
            navigate(driver, ".library-page", "/library")
            if not driver.click_text(".asset-card", asset_name):
                raise RuntimeError(f"asset card missing: {asset_name}")
            wait_js(driver, f"(document.querySelector('.library-preview h2')?.textContent || '').includes({json.dumps(asset_name)})", 10, f"preview {asset_name}")
            if not driver.click_text(".library-preview button", "进入模型制作"):
                raise RuntimeError(f"enter model missing: {asset_name}")
            driver.wait_hash("#/model/inspect", 15)
            wait_js(driver, "!!document.querySelector('.preprocess-boundary')", 10, "preprocess banner")
            wait_js(driver, "!document.querySelector('.governance-footer-note') || !document.querySelector('.governance-footer-note').textContent.includes('核对中')", 12, "governance ready")
            label = str(js(driver, "document.querySelector('.inspect-settings .inspector-footer .btn-primary')?.innerText || ''"))
            if expected_label not in label:
                raise RuntimeError(f"wrong next action for {asset_name}: {label}")
            if asset_name == "Probe Open Box":
                switches = js(driver, "[...document.querySelectorAll('.inspect-settings .toggle')].map(b => b.disabled)")
                boundary_text = str(js(driver, "document.querySelector('.preprocess-boundary')?.innerText || ''"))
                if not switches or not all(switches[:2]) or "不应用统一尺寸或自动贴地" not in boundary_text:
                    raise RuntimeError(f"static preprocess boundary wrong: switches={switches} text={boundary_text}")
            elif expected_hash:
                if not driver.click_text(".inspect-settings .inspector-footer .btn-primary", expected_label):
                    raise RuntimeError(f"next action click failed: {expected_label}")
                driver.wait_hash(expected_hash, 15)
        result["checks"]["asset_kind_next_actions"] = {"ok": True}

        # Real open-box mesh repair: preview candidate, retain on exit, confirm publish, cached re-preview.
        navigate(driver, ".library-page", "/library")
        if not driver.click_text(".asset-card", "Probe Open Box"):
            raise RuntimeError("open box card missing")
        wait_js(driver, "(document.querySelector('.library-preview h2')?.textContent || '').includes('Probe Open Box')", 10, "open box selected")
        if not driver.click_text(".library-preview button", "进入模型制作"):
            raise RuntimeError("open box enter inspect missing")
        driver.wait_hash("#/model/inspect", 15)
        wait_js(driver, "!!document.querySelector('.inspect-page .glb-viewer') && document.querySelector('.inspect-page .glb-viewer')?.dataset.hasModel === 'true'", 60, "open box viewer")
        wait_js(driver, "!document.querySelector('.governance-footer-note') || !document.querySelector('.governance-footer-note').textContent.includes('核对中')", 12, "open box governance ready")
        box_detail_before = api_request(f"/api/assets/{building['id']}")
        source_glb = Path(next(v for v in box_detail_before["versions"] if v["version"] == "v0001")["glb_path"])
        source_sha = sha256_file(source_glb)
        js(driver, "(() => { const label=[...document.querySelectorAll('.inspect-settings .check-line')].find(x => (x.textContent||'').includes('填补闭合小孔洞')); label?.querySelector('input')?.click(); })()")
        wait_js(driver, "[...document.querySelectorAll('.inspect-settings .inspector-footer button')].some(b => (b.textContent||'').includes('预览修复') && !b.disabled)", 8, "repair preview enabled")
        if not driver.click_text(".inspect-settings .inspector-footer button", "预览修复"):
            raise RuntimeError("repair preview button missing")
        wait_js(driver, "document.body.innerText.includes('修复候选预览') && [...document.querySelectorAll('button')].some(b => (b.textContent||'').includes('确认应用已复检候选'))", 120, "repair candidate ready")
        candidate_detail = api_request(f"/api/assets/{building['id']}")
        candidate = next(v for v in candidate_detail["versions"] if v["version"] == "v0002")
        if candidate_detail["latest_version"] != "v0001" or candidate["state"] != "candidate" or sha256_file(source_glb) != source_sha:
            raise RuntimeError(f"repair preview boundary failed: latest={candidate_detail['latest_version']} state={candidate['state']} sha={sha256_file(source_glb)}")
        if "贴图/UV 映射发生变化" not in str(js(driver, "document.querySelector('.inspect-settings')?.innerText || ''")):
            raise RuntimeError("texture manual recheck warning missing")
        driver.screenshot(SCREEN_DIR / "chrome_repair_candidate_1440x849.png")
        result["screenshots"].append("screenshots/chrome_repair_candidate_1440x849.png")
        if not driver.click_text(".inspect-settings .inspector-footer button", "退出预览（候选保留）"):
            raise RuntimeError("exit preview button missing")
        wait_js(driver, "!document.querySelector('.inspect-center .panel-head')?.innerText.includes('修复候选预览') && ![...document.querySelectorAll('button')].some(b => (b.textContent||'').includes('确认应用已复检候选'))", 8, "exit preview hides apply")
        retained = api_request(f"/api/assets/{building['id']}")
        if retained["latest_version"] != "v0001" or next(v for v in retained["versions"] if v["version"] == "v0002")["state"] != "candidate":
            raise RuntimeError("exiting preview deleted or published candidate")
        # Re-enter same preview, then explicitly confirm the immutable candidate.
        if not driver.click_text(".inspect-settings .inspector-footer button", "预览修复"):
            raise RuntimeError("re-enter preview button missing")
        wait_js(driver, "[...document.querySelectorAll('button')].some(b => (b.textContent||'').includes('确认应用已复检候选') && !b.disabled)", 30, "candidate re-entered")
        if not driver.click_text(".inspect-settings .inspector-footer button", "确认应用已复检候选"):
            raise RuntimeError("confirm apply button missing")
        wait_js(driver, "![...document.querySelectorAll('button')].some(b => (b.textContent||'').includes('确认应用已复检候选')) && document.body.innerText.includes('技术复检结果来自预览阶段')", 45, "candidate confirmed")
        published = api_request(f"/api/assets/{building['id']}")
        if published["latest_version"] != "v0002" or next(v for v in published["versions"] if v["version"] == "v0002")["state"] != "published" or sha256_file(source_glb) != source_sha:
            raise RuntimeError("candidate confirmation did not publish safely")
        # After publication the new latest has zero boundary edges, so the UI
        # disables the fill control and never mislabels v0002 as a candidate.
        wait_js(driver, "(() => { const line=[...document.querySelectorAll('.inspect-settings .check-line')].find(x => (x.textContent||'').includes('填补闭合小孔洞')); return !!line && line.querySelector('input')?.disabled === true && !document.body.innerText.includes('修复候选预览') && ![...document.querySelectorAll('button')].some(b => (b.textContent||'').includes('确认应用已复检候选')); })()", 12, "published version is not candidate")
        # The backend preview cache still returns candidate=false for the old
        # source; the frontend contract guards that result explicitly.
        cached_job = api_request("/api/jobs", method="POST", payload={
            "type": "mesh_repair", "asset_id": building["id"],
            "params": {"source_version": "v0001", "fill_holes": True, "recalc_normals": False,
                       "decimate": False, "decimate_ratio": 0.5, "max_hole_edges": 64, "preview": True},
        })
        cached_done = wait_for(
            lambda: (lambda j: j if j.get("state") in {"passed", "failed", "cancelled", "interrupted"} else None)(api_request(f"/api/jobs/{cached_job['id']}")),
            30, "cached preview job",
        )
        cached_result = cached_done.get("result") or {}
        if cached_done.get("state") != "passed" or cached_result.get("candidate") is not False or cached_result.get("cache_hit") is not True or cached_result.get("version") != "v0002":
            raise RuntimeError(f"cached preview result invalid: {cached_done}")
        result["checks"]["mesh_repair_boundary"] = {
            "ok": True, "source_sha_before": source_sha, "source_sha_after": sha256_file(source_glb),
            "candidate_retained_on_exit": True, "published_version": "v0002", "cached_republish_mislabel_absent": True,
            "cached_preview_result": {"candidate": cached_result.get("candidate"), "cache_hit": cached_result.get("cache_hit"), "version": cached_result.get("version")},
        }

        # Notifications: stack, individual close, hover/focus pause, actions, modal-safe close/focus.
        navigate(driver, ".library-page", "/library")
        driver.js("""(async () => {
          const m = await import('/src/store.ts');
          window.__wasToastStore = m;
          m.store.toasts.slice().forEach(t => m.removeToast(t.id));
          m.setToastStackPaused(false);
          for (let i=0;i<3;i+=1) m.pushToast('堆叠通知 '+i, i===1?'error':'info', 20000, i===1?{label:'打开任务中心',to:'/tasks'}:undefined);
        })()""", await_promise=True)
        wait_js(driver, "document.querySelectorAll('.toast').length === 3", 5, "three stacked toasts")
        stack_state = js(driver, """(() => {
          const stack = document.querySelector('.toast-stack'); const s = getComputedStyle(stack);
          return { texts:[...document.querySelectorAll('.toast .toast-text')].map(x=>x.textContent), maxHeight:parseFloat(s.maxHeight), z:Number(s.zIndex), modalZ:Number(getComputedStyle(document.querySelector('.modal-backdrop') || document.body).zIndex||0) };
        })()""")
        if len(stack_state["texts"]) != 3 or stack_state["z"] <= 100 or stack_state["z"] < 600:
            raise RuntimeError(f"toast stack geometry/z-index invalid: {stack_state}")
        driver.screenshot(SCREEN_DIR / "chrome_notifications_stack_1440x849.png")
        result["screenshots"].append("screenshots/chrome_notifications_stack_1440x849.png")
        js(driver, "document.querySelectorAll('.toast')[1]?.querySelector('.toast-close')?.click()")
        wait_js(driver, "document.querySelectorAll('.toast').length === 2 && ![...document.querySelectorAll('.toast-text')].some(x=>x.textContent==='堆叠通知 1')", 5, "middle toast individually closed")
        # Hover pause: 900ms timeout survives >1.6s over the stack, then expires after leave.
        js(driver, "(() => { window.__wasToastStore.store.toasts.slice().forEach(t => window.__wasToastStore.removeToast(t.id)); window.__wasToastStore.pushToast('悬停暂停测试','info',900); })()")
        wait_js(driver, "document.querySelectorAll('.toast').length === 1", 4, "hover toast")
        r = js(driver, "(() => { const r=document.querySelector('.toast').getBoundingClientRect(); return {x:r.left+r.width/2,y:r.top+r.height/2}; })()")
        driver.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": r["x"], "y": r["y"]})
        time.sleep(1.7)
        if js(driver, "document.querySelectorAll('.toast').length") != 1:
            raise RuntimeError("hovered toast expired instead of pausing")
        driver.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 4, "y": 300})
        wait_js(driver, "document.querySelectorAll('.toast').length === 0", 3, "hover toast resumes expiry")
        # Focus pause via the new action button, then blur.
        js(driver, "window.__wasToastStore.pushToast('焦点暂停测试','info',900,{label:'查看快捷键',app_action:'open-help'})")
        wait_js(driver, "!!document.querySelector('.toast-action')", 4, "focus pause toast")
        js(driver, "document.querySelector('.toast-action').focus()")
        time.sleep(1.7)
        if js(driver, "document.querySelectorAll('.toast').length") != 1:
            raise RuntimeError("focused toast expired instead of pausing")
        js(driver, "document.activeElement.blur()")
        wait_js(driver, "document.querySelectorAll('.toast').length === 0", 3, "focus toast resumes expiry")
        # Error and success semantics plus actionable recovery.
        js(driver, "window.__wasToastStore.pushToast('成功语义测试','success',20000); window.__wasToastStore.pushToast('错误语义测试','error',20000,{label:'打开任务中心',to:'/tasks'})")
        wait_js(driver, "document.querySelectorAll('.toast').length === 2", 4, "success error toasts")
        semantics = js(driver, """(() => [...document.querySelectorAll('.toast')].map(t => ({tone:t.dataset.tone, role:t.getAttribute('role'), label:t.querySelector('.toast-tone')?.textContent, icon:!!t.querySelector('.toast-icon svg'), action:t.querySelector('.toast-action')?.textContent})))()""")
        if {x["tone"]: x for x in semantics}.get("error", {}).get("role") != "alert" or not any(x.get("label", "").startswith("错误") for x in semantics) or not any(x.get("label", "").startswith("成功") for x in semantics):
            raise RuntimeError(f"notification tone semantics invalid: {semantics}")
        driver.screenshot(SCREEN_DIR / "chrome_notifications_semantics_1440x849.png")
        result["screenshots"].append("screenshots/chrome_notifications_semantics_1440x849.png")
        if not driver.click_text(".toast-action", "打开任务中心"):
            raise RuntimeError("error recovery action missing")
        driver.wait_hash("#/tasks", 12)
        result["checks"]["notifications"] = {"ok": True, "stack": stack_state, "semantics": semantics, "hover_pause": True, "focus_pause": True, "action_route": "#/tasks"}

        # Modal overlay notification remains clickable and focus returns inside modal.
        navigate(driver, ".library-page", "/library")
        js(driver, "(() => { window.__wasToastStore.store.toasts.slice().forEach(t => window.__wasToastStore.removeToast(t.id)); window.__wasToastStore.pushToast('模态上通知','warning',20000); })()")
        wait_js(driver, "document.querySelectorAll('.toast').length >= 1", 4, "modal toast")
        js(driver, "document.querySelector('.help-button').focus(); document.querySelector('.help-button').click()")
        wait_js(driver, "!!document.querySelector('.help-modal')", 6, "help modal open")
        hit = js(driver, """(() => { const b=document.querySelector('.toast-close'); const r=b.getBoundingClientRect(); const hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2); return {inToast:!!hit?.closest('.toast'), modal:!!document.querySelector('.help-modal'), z:Number(getComputedStyle(document.querySelector('.toast-stack')).zIndex), modalZ:Number(getComputedStyle(document.querySelector('.modal-backdrop')).zIndex)}; })()""")
        if not hit["inToast"] or hit["z"] <= hit["modalZ"]:
            raise RuntimeError(f"toast obscured by modal: {hit}")
        driver.screenshot(SCREEN_DIR / "chrome_modal_toast_1440x849.png")
        result["screenshots"].append("screenshots/chrome_modal_toast_1440x849.png")
        js(driver, "document.querySelector('.toast-close').click()")
        wait_js(driver, "!document.querySelector('.toast') && !!document.querySelector('.help-modal')?.contains(document.activeElement)", 6, "toast close preserves modal focus")
        press_key(driver, "Escape", "Escape", 53)
        wait_js(driver, "!document.querySelector('.help-modal') && document.activeElement?.classList.contains('help-button')", 5, "help escape restores focus")
        result["checks"]["modal_toast"] = {"ok": True, **hit}

        # Terms index: advanced details, all 54 triggerable, single popup, outside click, Esc focus.
        js(driver, "document.querySelector('.help-button').focus()")
        dispatch_enter_on_focused(driver)
        wait_js(driver, "!!document.querySelector('.help-modal')", 6, "help opened by Enter")
        wait_js(driver, "document.querySelector('.help-modal')?.contains(document.activeElement)", 4, "help initial focus")
        # Tab trap while modal is open.
        trap_ok = True
        for _ in range(18):
            press_key(driver, "Tab", "Tab", 9)
            if not js(driver, "!!document.querySelector('.help-modal')?.contains(document.activeElement)"):
                trap_ok = False
                break
        if not trap_ok:
            raise RuntimeError("help modal focus leaked while tabbing")
        details = js(driver, "(() => { const d=document.querySelector('.term-index'); return {exists:!!d,open:d?.open,summary:d?.querySelector('summary')?.innerText||''}; })()")
        if not details["exists"]:
            raise RuntimeError("advanced term details missing")
        if details["open"]:
            js(driver, "document.querySelector('.term-index summary').click()")
        js(driver, "document.querySelector('.term-index summary').focus(); document.querySelector('.term-index summary').click()")
        wait_js(driver, "document.querySelector('.term-index')?.open === true", 4, "term details opened")
        term_count = int(js(driver, "document.querySelectorAll('.help-modal .term-help').length"))
        if term_count != 54:
            raise RuntimeError(f"expected 54 triggerable terms, got {term_count}")
        terms_check = driver.js("""(async () => {
          const terms = await import('/src/terms.ts');
          const nodes = [...document.querySelectorAll('.help-modal .term-help')];
          const failures = [];
          for (const node of nodes) {
            const name = (node.textContent || '').trim();
            node.focus();
            node.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', code:'Enter', bubbles:true, cancelable:true}));
            await new Promise(r => setTimeout(r, 0));
            const popup = document.querySelector('.term-popup');
            if (!popup || popup.textContent !== terms.terms[name]) failures.push(name);
            node.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', code:'Escape', bubbles:true, cancelable:true}));
            await new Promise(r => setTimeout(r, 0));
          }
          const list = document.querySelector('.term-index-list');
          return {checked:nodes.length, failures, openPopups:document.querySelectorAll('.term-popup').length, overflowX: list ? list.scrollWidth > list.clientWidth + 2 : true, scrollable: list ? list.scrollHeight > list.clientHeight : false};
        })()""", await_promise=True)
        if terms_check["checked"] != 54 or terms_check["failures"] or terms_check["openPopups"] or terms_check["overflowX"]:
            raise RuntimeError(f"54-term trigger regression: {terms_check}")
        driver.screenshot(SCREEN_DIR / "chrome_help_terms_1440x849.png")
        result["screenshots"].append("screenshots/chrome_help_terms_1440x849.png")
        # Hover A, focus/Enter B: registry must leave exactly one popup; Esc returns focus to B.
        multi = driver.js("""(async () => {
          const nodes=[...document.querySelectorAll('.help-modal .term-help')];
          nodes[0].dispatchEvent(new MouseEvent('mouseenter', {bubbles:false}));
          await new Promise(r=>setTimeout(r,0));
          const firstOpen=document.querySelectorAll('.term-popup').length;
          nodes[1].focus();
          nodes[1].dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',code:'Enter',bubbles:true,cancelable:true}));
          await new Promise(r=>setTimeout(r,0));
          const second=document.querySelectorAll('.term-popup').length;
          nodes[1].dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',code:'Escape',bubbles:true,cancelable:true}));
          await new Promise(r=>setTimeout(r,0));
          return {firstOpen, second, afterEsc:document.querySelectorAll('.term-popup').length, focusBack:document.activeElement===nodes[1]};
        })()""", await_promise=True)
        if multi["second"] != 1 or multi["afterEsc"] != 0 or not multi["focusBack"]:
            raise RuntimeError(f"single popup / Esc focus regression: {multi}")
        # Outside pointerdown closes without stealing focus.
        js(driver, "document.querySelector('.help-modal .term-help').focus(); document.querySelector('.help-modal .term-help').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',code:'Enter',bubbles:true,cancelable:true}));")
        wait_js(driver, "!!document.querySelector('.term-popup')", 3, "outside-close popup open")
        js(driver, "document.querySelector('.help-modal .modal-head').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,cancelable:true}));")
        wait_js(driver, "!document.querySelector('.term-popup')", 3, "outside pointer closes term")
        # Mobile 480: the open glossary remains one-column, scrollable and its
        # fixed tooltip stays inside the viewport.
        driver.set_viewport(480, 849)
        time.sleep(0.25)
        js(driver, "(() => { const n=document.querySelector('.help-modal .term-help'); n.focus(); n.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',code:'Enter',bubbles:true,cancelable:true})); })()")
        wait_js(driver, "!!document.querySelector('.term-popup')", 4, "480 term popup")
        mobile_term = js(driver, "(() => { const l=document.querySelector('.term-index-list'); const p=document.querySelector('.term-popup').getBoundingClientRect(); const m=document.querySelector('.help-modal').getBoundingClientRect(); return {cols:getComputedStyle(l).gridTemplateColumns.split(' ').length, listOverflow:l.scrollWidth>l.clientWidth+2, popup:{left:p.left,right:p.right,top:p.top,bottom:p.bottom}, modal:{left:m.left,right:m.right,top:m.top,bottom:m.bottom}}; })()")
        if mobile_term["cols"] != 1 or mobile_term["listOverflow"] or mobile_term["popup"]["left"] < 0 or mobile_term["popup"]["right"] > 480 or mobile_term["popup"]["top"] < 0 or mobile_term["popup"]["bottom"] > 849:
            raise RuntimeError(f"480 term popup/layout invalid: {mobile_term}")
        driver.screenshot(SCREEN_DIR / "chrome_help_terms_480x849.png")
        result["screenshots"].append("screenshots/chrome_help_terms_480x849.png")
        js(driver, "document.querySelector('.help-modal .term-help').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',code:'Escape',bubbles:true,cancelable:true}))")
        wait_js(driver, "!document.querySelector('.term-popup')", 3, "480 term popup closed")
        driver.set_viewport(1440, 849)
        time.sleep(0.2)
        js(driver, "document.querySelector('.help-modal .modal-head').focus()")
        press_key(driver, "Escape", "Escape", 53)
        wait_js(driver, "!document.querySelector('.help-modal') && document.activeElement?.classList.contains('help-button')", 5, "help escape after terms")
        result["checks"]["terms_54"] = {"ok": True, "term_count": term_count, **terms_check, "multi_popup": multi, "outside_close": True, "mobile_480": mobile_term}

        # Long name in unsaved-close modal across 480 and 1024.
        navigate(driver, ".compare-page", "/compare")
        js(driver, "import('/src/tabGuards.ts').then(m => { window.__wasDisposeProbeGuard = m.registerTabGuard({key:'b10-long', path:'/compare', tabKey:'context:/compare', label:'未保存：'+'L'.repeat(190), dirty:{value:true}}); })")
        wait_js(driver, "Array.isArray(window.__WAS_TAB_GUARDS__) && window.__WAS_TAB_GUARDS__.some(g => g.key === 'b10-long')", 6, "probe guard registered")
        for width, height in [(1024, 768), (480, 849)]:
            driver.set_viewport(width, height)
            js(driver, "document.querySelector('.app-tab.active .tab-close')?.click()")
            driver.wait_selector(".unsaved-modal", 8)
            modal = js(driver, "(() => { const m=document.querySelector('.unsaved-modal'); const r=m.getBoundingClientRect(); return {clientW:m.clientWidth,scrollW:m.scrollWidth,left:r.left,right:r.right,title:m.querySelector('.unsaved-tab-name')?.getAttribute('title')||'', buttons:[...m.querySelectorAll('.modal-actions button')].map(b=>{const x=b.getBoundingClientRect();return {text:b.textContent,left:x.left,right:x.right};})}; })()")
            if modal["scrollW"] > modal["clientW"] + 2 or modal["left"] < -1 or modal["right"] > width + 2 or any(b["left"] < -1 or b["right"] > width + 2 for b in modal["buttons"]):
                raise RuntimeError(f"unsaved long-name modal overflow at {width}: {modal}")
            driver.screenshot(SCREEN_DIR / f"chrome_unsaved_long_{width}x{height}.png")
            result["screenshots"].append(f"screenshots/chrome_unsaved_long_{width}x{height}.png")
            if not driver.click_text(".unsaved-modal button", "取消", exact=True):
                raise RuntimeError("unsaved modal cancel missing")
            wait_js(driver, "!document.querySelector('.unsaved-modal')", 5, "unsaved modal closed")
        js(driver, "window.__wasDisposeProbeGuard?.(); window.__wasDisposeProbeGuard=null")
        driver.set_viewport(1440, 849)
        result["checks"]["long_filename"] = {"ok": True, "selected_name_length": len(LONG_NAME), "statusbar_ellipsis": True, "unsaved_modal_480_1024": True}

        result["browser_errors"] = list(driver.errors)
        if driver.errors:
            raise RuntimeError(f"browser errors: {driver.errors}")
        result["ok"] = True
        (OUT_DIR / "chrome_ui_probe.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("ROUND11_BATCH10_UI_OK")
        print(f"screenshots={len(result['screenshots'])} layouts={len(result['layouts'])} browser_errors=0")
        return 0
    finally:
        if driver is not None:
            result["browser_errors"] = list(driver.errors)
            driver.close()
        kill_group(chrome)
        kill_group(vite)
        kill_group(backend)
        if not result.get("ok"):
            (OUT_DIR / "chrome_ui_probe.failed.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(run())
