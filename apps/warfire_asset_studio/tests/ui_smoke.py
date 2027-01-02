#!/usr/bin/env python3
"""P1 real-browser smoke: imports a GLB via the UI, binds, previews and exports."""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image
from websockets.sync.client import connect

APP_DIR = Path(__file__).resolve().parents[1]
REPO = APP_DIR.parents[1]
SCREEN_DIR = REPO / "build" / "warfire_asset_studio_ui" / "screens"
CHROME = os.environ.get("WAS_CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
NODE_BIN = os.environ.get("WAS_NODE_BIN", str(Path.home() / ".nvm/versions/node/v24.15.0/bin"))
TOKEN = "was-ui-smoke-token"
API_PORT = int(os.environ.get("WAS_UI_API_PORT", "8771"))
WEB_PORT = int(os.environ.get("WAS_UI_WEB_PORT", "1430"))
CDP_PORT = int(os.environ.get("WAS_UI_CDP_PORT", "9334"))


def wait_for(predicate, timeout: float, label: str, interval: float = 0.2):
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            value = predicate()
            if value:
                return value
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        time.sleep(interval)
    raise TimeoutError(f"timeout waiting for {label}: {last_error}")


def fetch_json(url: str, token: str | None = None) -> Any:
    req = urllib.request.Request(url)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=3) as response:
        return json.loads(response.read().decode("utf-8"))


def kill_group(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:  # noqa: BLE001
            pass


class CDP:
    def __init__(self, ws_url: str):
        self.ws = connect(ws_url, max_size=None, legacy=True)
        self.serial = 0
        self.errors: list[str] = []
        self.send("Page.enable")
        self.send("Runtime.enable")
        self.send("DOM.enable")
        self.send("Log.enable")

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001
            pass

    def send(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.serial += 1
        msg_id = self.serial
        self.ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
        while True:
            data = json.loads(self.ws.recv())
            if data.get("id") == msg_id:
                if "error" in data:
                    raise RuntimeError(f"CDP {method} error: {data['error']}")
                return data.get("result", {})
            self._record_event(data)

    def _record_event(self, data: dict[str, Any]) -> None:
        method = data.get("method")
        if method == "Runtime.exceptionThrown":
            text = data.get("params", {}).get("exceptionDetails", {}).get("text") or "Runtime exception"
            self.errors.append(text)
        elif method == "Log.entryAdded":
            entry = data.get("params", {}).get("entry", {})
            if entry.get("level") == "error":
                self.errors.append(str(entry.get("text", "log error")))

    def js(self, expression: str, await_promise: bool = True):
        result = self.send("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": await_promise,
            "userGesture": True,
        })
        if "exceptionDetails" in result:
            raise RuntimeError(f"JS exception: {result['exceptionDetails']}")
        return result.get("result", {}).get("value")

    def click_text(self, selector: str, text: str, *, exact: bool = False) -> bool:
        payload = json.dumps(text, ensure_ascii=False)
        script = f"""(() => {{
          const nodes = [...document.querySelectorAll({json.dumps(selector)})];
          const wanted = {payload};
          const node = nodes.find(n => {{
            const t = (n.textContent || '').replace(/\\s+/g, ' ').trim();
            return {'t === wanted' if exact else 't.includes(wanted)'} && !n.disabled;
          }});
          if (!node) return false;
          node.click();
          return true;
        }})()"""
        return bool(self.js(script))

    def wait_selector(self, selector: str, timeout: float = 20, count: int = 1) -> Any:
        return wait_for(lambda: self.js(f"document.querySelectorAll({json.dumps(selector)}).length >= {count}", await_promise=False), timeout, f"selector {selector} x{count}")

    def wait_hash(self, expected: str, timeout: float = 20) -> None:
        wait_for(lambda: self.js("location.hash", await_promise=False) == expected, timeout, f"hash {expected}")

    def screenshot(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = self.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        path.write_bytes(base64.b64decode(data["data"]))

    def press_key(self, key: str, code: str | None = None) -> None:
        key_codes = {"Enter": 13, "Escape": 27, "Tab": 9, " ": 32}
        vk = key_codes.get(key, 0)
        base = {"key": key, "code": code or key, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}
        down_type = "keyDown" if key == "Enter" else "rawKeyDown"
        self.send("Input.dispatchKeyEvent", {"type": down_type, **base, **({"text": "\r"} if key == "Enter" else {})})
        self.send("Input.dispatchKeyEvent", {"type": "keyUp", **base})

    def set_viewport(self, width: int, height: int) -> None:
        self.send("Emulation.setDeviceMetricsOverride", {
            "width": width, "height": height, "deviceScaleFactor": 1, "mobile": False,
        })


def choose_asset(driver: CDP, name_contains: str) -> None:
    script = f"""(() => {{
      const cards = [...document.querySelectorAll('.asset-card')];
      const card = cards.find(c => (c.textContent || '').includes({json.dumps(name_contains, ensure_ascii=False)}));
      if (!card) return false;
      card.click(); return true;
    }})()"""
    if not driver.js(script):
        raise RuntimeError(f"asset card not found: {name_contains}")
    time.sleep(0.4)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-workspace", action="store_true")
    args = parser.parse_args()
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="was_ui_smoke_"))
    workspace = temp_dir / "workspace"
    probe_png = temp_dir / "generation_probe.png"
    Image.new("RGB", (96, 96), (196, 132, 72)).save(probe_png, format="PNG")
    chrome_profile = temp_dir / "chrome-profile"
    backend: subprocess.Popen | None = None
    vite: subprocess.Popen | None = None
    chrome_proc: subprocess.Popen | None = None
    driver: CDP | None = None
    try:
        env_backend = os.environ.copy()
        env_backend.update({"WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace), "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT},tauri://localhost,http://tauri.localhost,https://tauri.localhost"})
        backend = subprocess.Popen(
            [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health", TOKEN).get("ok") is True, 25, "backend health")

        env_vite = os.environ.copy()
        env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
        env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
        vite = subprocess.Popen(
            ["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"], cwd=str(APP_DIR / "frontend"),
            env=env_vite, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 25, "vite dev")

        chrome_proc = subprocess.Popen([
            CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
            f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={chrome_profile}", "--window-size=1586,992",
            f"http://127.0.0.1:{WEB_PORT}/#/library",
        ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(lambda: next((t for t in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if t.get("type") == "page"), None), 20, "chrome page")
        driver = CDP(page["webSocketDebuggerUrl"])
        driver.wait_selector(".app-shell", 20)
        driver.wait_selector(".library-page", 20)
        wait_for(lambda: driver.js("document.querySelectorAll('.asset-card').length", await_promise=False) is not None, 10, "library mount")

        mannequin = str(REPO / "WarfireAssetStudio" / "examples" / "mannequin_static.glb")
        doc = driver.send("DOM.getDocument", {"depth": 1})
        node = driver.send("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "input[type=file]"})
        if not node.get("nodeId"):
            raise RuntimeError("file input not found")
        driver.send("DOM.setFileInputFiles", {"nodeId": node["nodeId"], "files": [mannequin]})
        driver.wait_selector(".import-modal", 8)
        if not driver.click_text("button", "导入并检查"):
            raise RuntimeError("导入并检查 button not found")
        wait_for(lambda: driver.js("document.querySelectorAll('.asset-card').length >= 1 && !document.querySelector('.import-modal')", await_promise=False), 30, "import complete")
        choose_asset(driver, "mannequin_static")
        if not driver.click_text("button", "进入模型制作"):
            raise RuntimeError("进入模型制作 button not found")
        driver.wait_hash("#/model/inspect", 20)
        driver.wait_selector(".inspect-checks .check-item", 10, 4)
        driver.screenshot(SCREEN_DIR / "13_inspect.png")

        if not driver.click_text("button", "进入骨骼绑定"):
            raise RuntimeError("进入骨骼绑定 button not found")
        driver.wait_hash("#/model/rigging", 20)
        driver.wait_selector(".rig-viewer-wrap .glb-viewer", 10)
        time.sleep(0.5)
        if not driver.click_text("button", "保存绑定"):
            raise RuntimeError("保存绑定 button not found")
        # R11-B4.1: default save-bind opens the reviewable calibration overlay
        # and never auto-publishes before an explicit human confirmation.
        wait_for(lambda: driver.js("document.querySelector('.calibration-overlay') !== null", await_promise=False), 30, "calibration overlay after default save")
        wait_for(lambda: driver.js("document.querySelector('.calibration-overlay')?.dataset.status === 'ready' && document.querySelector('[name=calibration-confirm]') && !document.querySelector('[name=calibration-confirm]').disabled", await_promise=False), 15, "calibration review ready")
        smoke_asset_id = str(driver.js("localStorage.getItem('was-selected-asset') || ''", await_promise=False) or "")
        if not smoke_asset_id:
            raise RuntimeError("selected asset id missing during calibration UI smoke")
        before_confirm = fetch_json(f"http://127.0.0.1:{API_PORT}/api/assets/{smoke_asset_id}", TOKEN)
        if before_confirm.get("latest_version") != "v0001":
            raise RuntimeError(f"default save-bind published before confirmation: {before_confirm.get('latest_version')}")
        confirmed_box = driver.js("""(() => {
          const el = document.querySelector('[name=calibration-confirm]');
          if (!el || el.disabled) return false;
          el.checked = true;
          el.dispatchEvent(new Event('change', { bubbles: true }));
          return true;
        })()""", await_promise=False)
        if not confirmed_box:
            raise RuntimeError("calibration confirmation checkbox unavailable")
        wait_for(lambda: driver.js("[...document.querySelectorAll('.calibration-footer-actions button')].some(b => (b.textContent || '').includes('确认标记并绑定') && !b.disabled)", await_promise=False), 10, "calibration confirm button enabled")
        if not driver.click_text(".calibration-footer-actions button", "确认标记并绑定"):
            raise RuntimeError("确认标记并绑定 button not found")
        wait_for(lambda: driver.js("document.body.innerText.includes('已绑定') && [...document.querySelectorAll('button')].some(b => b.textContent.includes('生成新绑定版本'))", await_promise=False), 90, "rig job complete")
        driver.screenshot(SCREEN_DIR / "03_rigging.png")

        if not driver.click_text("button", "进入动画制作"):
            raise RuntimeError("进入动画制作 button not found")
        driver.wait_hash("#/animation", 20)
        driver.wait_selector(".animation-page", 10)
        driver.wait_selector(".animation-stage .glb-viewer", 15)
        time.sleep(0.7)
        driver.click_text("button.timeline-play", "", exact=False)
        time.sleep(0.8)
        driver.screenshot(SCREEN_DIR / "06_animation.png")

        driver.js("location.hash = '#/render/export'", await_promise=False)
        driver.wait_selector(".export-page", 15)
        driver.wait_selector(".direction-grid .direction-cell", 15, 8)
        time.sleep(1.4)
        driver.screenshot(SCREEN_DIR / "08_export.png")

        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector(".library-page", 15)
        driver.wait_selector(".asset-card", 15)
        time.sleep(0.8)
        driver.screenshot(SCREEN_DIR / "01_library.png")

        driver.js("location.hash = '#/tasks'", await_promise=False)
        driver.wait_selector(".tasks-page", 15)
        driver.wait_selector(".jobs-table tbody tr", 15)
        time.sleep(0.8)
        driver.screenshot(SCREEN_DIR / "10_tasks.png")

        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        driver.wait_selector(".tool-table .tool-row", 15, 4)
        time.sleep(0.5)
        driver.screenshot(SCREEN_DIR / "11_settings.png")

        # P2: library cross-filter selection -> batch preflight -> real preview/execute.
        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector(".asset-card", 15)
        driver.js("document.querySelector('.asset-card .asset-check').click()", await_promise=False)
        time.sleep(0.25)
        if not driver.click_text("button", "批量制作"):
            raise RuntimeError("批量制作 button not found")
        driver.wait_hash("#/batch", 20)
        driver.wait_selector(".batch-page .batch-table tbody tr", 10)
        driver.wait_selector(".batch-steps .step-card", 3)
        # Enable equipment and action steps; wait for each server precheck refresh.
        driver.js("""(() => { const c = document.querySelectorAll('.batch-steps .step-card'); c[1].querySelector('.step-head input').click(); })()""", await_promise=False)
        time.sleep(0.6)
        driver.js("""(() => { const c = document.querySelectorAll('.batch-steps .step-card'); c[2].querySelector('.step-head input').click(); })()""", await_promise=False)
        time.sleep(0.6)

        def set_select(selector_js: str, value: str):
            driver.js(f"""(() => {{ const s = {selector_js}; if (!s) return false; s.value = {json.dumps(value)}; s.dispatchEvent(new Event('change', {{bubbles: true}})); return true; }})()""", await_promise=False)
            time.sleep(0.65)

        set_select("document.querySelectorAll('.batch-steps .step-card')[1].querySelectorAll('select')[0]", "equipment.bronze_sword")
        set_select("document.querySelectorAll('.batch-steps .step-card')[1].querySelectorAll('select')[1]", "equipment.bronze_shield")
        for label in ("待机", "攻击"):
            if not driver.click_text(".action-chip", label, exact=True):
                raise RuntimeError(f"action chip not found: {label}")
            time.sleep(0.65)
        wait_for(lambda: driver.js("document.body.innerText.includes('就绪 1') && [...document.querySelectorAll('button')].some(b => b.textContent.includes('执行 1 项'))", await_promise=False), 15, "P2 preflight ready")
        batch_guard = driver.js("""(() => {
          const s = document.querySelector('.row-override .override-grid select');
          if (!s) return null;
          const original = s.value;
          const alternate = [...s.options].find(o => o.value && o.value !== original);
          if (!alternate) return null;
          s.value = alternate.value;
          s.dispatchEvent(new Event('change', { bubbles: true }));
          return { original, alternate: alternate.value };
        })()""", await_promise=False)
        if not batch_guard:
            raise RuntimeError("batch row override selector missing for guard probe")
        wait_for(lambda: driver.js("!!document.querySelector('.app-tab.active .tab-dirty')", await_promise=False), 6, "batch draft dirty marker")
        if not driver.js("(() => { const c = document.querySelector('.app-tab.active .tab-close'); if (!c) return false; c.click(); return true })()", await_promise=False):
            raise RuntimeError("active batch tab close button missing")
        driver.wait_selector(".unsaved-modal", 8)
        batch_guard_text = str(driver.js("document.querySelector('.unsaved-modal')?.innerText || ''", await_promise=False))
        if "批量参数/单行覆盖草稿" not in batch_guard_text:
            raise RuntimeError(f"batch guard missing from unsaved modal: {batch_guard_text}")
        if not driver.click_text(".unsaved-modal button", "取消"):
            raise RuntimeError("batch guard cancel button missing")
        wait_for(lambda: driver.js("!document.querySelector('.unsaved-modal')", await_promise=False), 6, "batch guard modal closed")
        driver.js(f"""(() => {{ const s = document.querySelector('.row-override .override-grid select'); if (!s) return false; s.value = {json.dumps(batch_guard['original'])}; s.dispatchEvent(new Event('change', {{bubbles: true}})); return true; }})()""", await_promise=False)
        wait_for(lambda: driver.js("!document.querySelector('.app-tab.active .tab-dirty')", await_promise=False), 6, "batch draft restored clean")
        driver.screenshot(SCREEN_DIR / "09_batch.png")

        if not driver.click_text("button", "预览首个角色"):
            raise RuntimeError("preview batch button not found")
        wait_for(lambda: driver.js("document.body.innerText.includes('首件已预览')", await_promise=False), 90, "batch preview protected")
        wait_for(lambda: driver.js("[...document.querySelectorAll('button')].some(b => b.textContent.includes('执行 1 项') && !b.disabled)", await_promise=False), 90, "batch execute enabled")
        if not driver.click_text("button", "执行 1 项"):
            raise RuntimeError("execute batch button not found")
        wait_for(lambda: driver.js("document.body.innerText.includes('已通过') && document.querySelectorAll('.batch-table tbody tr.failed').length === 0", await_promise=False), 90, "batch execute complete")

        driver.js("location.hash = '#/model/equipment'", await_promise=False)
        driver.wait_selector(".phase-model-page", 15)
        driver.wait_selector(".equipment-tile", 15, 6)
        driver.wait_selector(".phase-model-page .glb-viewer", 15)
        wait_for(lambda: driver.js("document.querySelectorAll('.assembly-item').length >= 2", await_promise=False), 10, "equipment draft loaded")
        time.sleep(0.8)
        driver.screenshot(SCREEN_DIR / "04_equipment.png")

        driver.js("location.hash = '#/compare'", await_promise=False)
        driver.wait_selector(".compare-page", 15)
        driver.wait_selector(".compare-pane .glb-viewer", 15, 2)
        align_state = driver.js("[...document.querySelectorAll('.compare-pane .glb-viewer')].map(el => el.dataset.alignFeet)", await_promise=False)
        if align_state != ["true", "true"]:
            raise RuntimeError(f"compare foot alignment not enabled: {align_state}")
        if not driver.js("(() => { const el = document.querySelector('.compare-settings input[aria-label=\"真实世界比例\"]'); if (!el || el.disabled) return false; el.click(); return true })()", await_promise=False):
            raise RuntimeError("real-world scale toggle missing")
        wait_for(lambda: driver.js("""(() => {
          const ds = [...document.querySelectorAll('.compare-pane .glb-viewer')].map(el => Number(el.dataset.cameraDistance));
          return ds.length === 2 && ds[0] > 0.5 && Math.abs(ds[0] - ds[1]) < 0.001;
        })()""", await_promise=False), 10, "shared real-world scale camera distance")
        height_note = str(driver.js("document.querySelector('.compare-settings')?.innerText || ''", await_promise=False))
        if "A " not in height_note or "m · B " not in height_note:
            raise RuntimeError(f"compare height summary missing: {height_note}")
        time.sleep(1.0)
        driver.screenshot(SCREEN_DIR / "12_compare.png")

        # P3: real 8-direction/12fps dual render -> atlas preview.
        driver.js("location.hash = '#/render/export'", await_promise=False)
        driver.wait_selector(".export-page", 15)
        driver.wait_selector(".direction-grid .direction-cell", 15, 8)
        time.sleep(1.0)
        driver.screenshot(SCREEN_DIR / "08_export.png")
        if not driver.click_text("button", "预览图集"):
            raise RuntimeError("preview atlas button not found")
        try:
            driver.wait_selector(".atlas-preview-grid .atlas-preview-card img", 90, 2)
        except Exception as exc:
            debug = driver.js("({href: location.href, head: document.querySelector('.export-center-head')?.innerText, text: document.body.innerText.slice(0, 2400)})", await_promise=False)
            raise RuntimeError(f"atlas preview wait failed: {exc}; debug={debug}") from exc
        time.sleep(0.8)
        driver.screenshot(SCREEN_DIR / "08_export_atlas.png")

        # P3: real mask pixel editing and re-pack.
        driver.js("location.hash = '#/render/team-color'", await_promise=False)
        driver.wait_selector(".team-page", 15)
        driver.wait_selector(".mask-canvas", 15)
        wait_for(lambda: driver.js("!document.querySelector('.canvas-loading') && document.querySelector('.mask-canvas')?.width > 0", await_promise=False), 20, "mask frame loaded")
        painted = driver.js("""(() => {
          const c = document.querySelector('.mask-canvas');
          const ctx = c.getContext('2d', {willReadFrequently: true});
          const img = ctx.getImageData(0, 0, c.width, c.height);
          const hash = (data) => { let h = 2166136261; for (let i = 0; i < data.length; i += 1) h = Math.imul(h ^ data[i], 16777619); return h >>> 0; };
          window.__maskBeforeHash = hash(img.data);
          let px = -1, py = -1;
          for (let y = 0; y < c.height && py < 0; y += 2) {
            for (let x = 0; x < c.width; x += 2) {
              if (img.data[(y * c.width + x) * 4 + 3] > 180) { px = x; py = y; break; }
            }
          }
          if (px < 0) return {ok: false, reason: 'no covered pixel'};
          const rect = c.getBoundingClientRect();
          const cx = rect.left + (px + 0.5) / c.width * rect.width;
          const cy = rect.top + (py + 0.5) / c.height * rect.height;
          c.dispatchEvent(new PointerEvent('pointerdown', {clientX: cx, clientY: cy, pointerId: 1, bubbles: true, pointerType: 'mouse'}));
          c.dispatchEvent(new PointerEvent('pointermove', {clientX: cx + 6, clientY: cy + 2, pointerId: 1, bubbles: true, pointerType: 'mouse'}));
          c.dispatchEvent(new PointerEvent('pointerup', {clientX: cx + 6, clientY: cy + 2, pointerId: 1, bubbles: true, pointerType: 'mouse'}));
          window.__maskAfterPaintHash = hash(ctx.getImageData(0, 0, c.width, c.height).data);
          return {ok: true, px, py, before: window.__maskBeforeHash, after: window.__maskAfterPaintHash};
        })()""")
        if not painted or not painted.get("ok"):
            raise RuntimeError(f"mask paint failed: {painted}")
        if painted.get("before") == painted.get("after"):
            raise RuntimeError(f"mask paint did not change pixels: {painted}")
        wait_for(lambda: driver.js("[...document.querySelectorAll('button')].some(b => b.textContent.includes('保存遮罩并重打包') && !b.disabled)", await_promise=False), 10, "mask edit dirty")
        hash_expr = "(() => { const c = document.querySelector('.mask-canvas'); const data = c.getContext('2d', {willReadFrequently: true}).getImageData(0, 0, c.width, c.height).data; let h = 2166136261; for (let i = 0; i < data.length; i += 1) h = Math.imul(h ^ data[i], 16777619); return h >>> 0; })()"
        # Button undo restores the exact pre-stroke pixels and clears dirty state.
        if not driver.click_text(".team-inspector button", "撤销"):
            raise RuntimeError("mask undo button missing")
        wait_for(lambda: driver.js(hash_expr, await_promise=False) == painted.get("before"), 8, "mask undo restored pixels")
        wait_for(lambda: driver.js("[...document.querySelectorAll('button')].some(b => b.textContent.includes('保存遮罩并重打包') && b.disabled)", await_promise=False), 8, "mask undo cleared dirty state")
        # Button redo restores the painted mask.
        if not driver.click_text(".team-inspector button", "重做"):
            raise RuntimeError("mask redo button missing")
        wait_for(lambda: driver.js(hash_expr, await_promise=False) == painted.get("after"), 8, "mask redo restored painted pixels")
        # Keyboard Ctrl/Cmd+Z and Shift+Ctrl/Cmd+Z use the same real history.
        driver.js("window.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', metaKey: true, bubbles: true }))", await_promise=False)
        wait_for(lambda: driver.js(hash_expr, await_promise=False) == painted.get("before"), 8, "mask keyboard undo")
        driver.js("window.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', metaKey: true, shiftKey: true, bubbles: true }))", await_promise=False)
        wait_for(lambda: driver.js(hash_expr, await_promise=False) == painted.get("after"), 8, "mask keyboard redo")
        wait_for(lambda: driver.js("[...document.querySelectorAll('button')].some(b => b.textContent.includes('保存遮罩并重打包') && !b.disabled)", await_promise=False), 8, "mask redo dirty state")
        if not driver.click_text("button", "保存遮罩并重打包"):
            raise RuntimeError("save mask button not found")
        wait_for(lambda: driver.js("document.body.innerText.includes('遮罩帧已保存') || document.body.innerText.includes('遮罩帧已保存并重新打包')", await_promise=False), 25, "mask save complete")
        time.sleep(0.8)
        driver.screenshot(SCREEN_DIR / "07_team_color.png")

        # P3: real timeline event/sound persistence, no rerender.
        driver.js("location.hash = '#/animation'", await_promise=False)
        driver.wait_selector(".animation-page", 15)
        driver.wait_selector(".action-row", 15)
        driver.js("""(() => { const row = [...document.querySelectorAll('.action-row')].find(r => (r.textContent || '').includes('待机')); if (row) row.click(); return !!row; })()""", await_promise=False)
        time.sleep(0.8)
        if not driver.click_text("button", "新增"):
            raise RuntimeError("add timeline event button not found")
        time.sleep(0.3)
        driver.js("""(() => {
          const selects = [...document.querySelectorAll('.animation-props select')];
          const s = selects.find(x => [...x.options].some(o => o.value === 'sound.step'));
          if (!s) return false;
          s.value = 'sound.step'; s.dispatchEvent(new Event('change', {bubbles: true}));
          const nums = [...document.querySelectorAll('.animation-props input[type=number]')];
          if (nums[0]) { nums[0].value = '0.5'; nums[0].dispatchEvent(new Event('input', {bubbles: true})); }
          return true;
        })()""", await_promise=False)
        time.sleep(0.3)
        if not driver.click_text("button", "保存事件与音效"):
            raise RuntimeError("save timeline button not found")
        wait_for(lambda: driver.js("document.body.innerText.includes('事件与音效已保存')", await_promise=False), 15, "timeline save complete")
        time.sleep(0.5)
        driver.screenshot(SCREEN_DIR / "06_animation.png")

        # P4: real group/reference UI + local simulated static generation, no network/paid request.
        driver.js("location.hash = '#/generation'", await_promise=False)
        driver.wait_selector(".generation-page", 15)
        if not driver.click_text("button", "新建资产组"):
            raise RuntimeError("new generation group button not found")
        driver.wait_selector(".gen-group-row", 10)
        doc_img = driver.send("DOM.getDocument", {"depth": 1})
        img_input = driver.send("DOM.querySelector", {"nodeId": doc_img["root"]["nodeId"], "selector": "input[type=file][accept^='image']"})
        if not img_input.get("nodeId"):
            raise RuntimeError("generation image input not found")
        driver.send("DOM.setFileInputFiles", {"nodeId": img_input["nodeId"], "files": [str(probe_png)]})
        driver.wait_selector(".reference-slot img", 15)
        # Fill the Ark provider prompt and confirm the explicitly simulated batch.
        driver.js("""(() => { const t = document.querySelector('.gen-params textarea'); if (!t) return false; t.value = 'orange and black armored quadrupedal mech robot'; t.dispatchEvent(new Event('input', {bubbles: true})); t.dispatchEvent(new Event('change', {bubbles: true})); t.dispatchEvent(new Event('blur', {bubbles: true})); return true; })()""", await_promise=False)
        time.sleep(0.5)
        if not driver.click_text("button", "生成 1 个模型"):
            raise RuntimeError("generate 1 model button not found")
        driver.wait_selector(".gen-confirm-modal", 10)
        time.sleep(0.3)
        confirm_text = driver.js("document.querySelector('.gen-confirm-modal')?.innerText || ''", await_promise=False)
        if "本地模拟" not in str(confirm_text) or "不发网" not in str(confirm_text):
            raise RuntimeError(f"generation confirmation does not show simulated mode: {confirm_text}")
        driver.screenshot(SCREEN_DIR / "02_generation_confirm.png")
        if not driver.click_text("button", "确认生成 1 个模型"):
            raise RuntimeError("confirm generation button not found")
        wait_for(lambda: driver.js("[...document.querySelectorAll('.batch-result .status-pill')].some(x => (x.textContent || '').includes('可进入检查'))", await_promise=False), 40, "simulated generation complete")
        time.sleep(0.7)
        driver.screenshot(SCREEN_DIR / "02_generation.png")
        if not driver.click_text("button", "打开模型检查"):
            raise RuntimeError("open generated asset button not found")
        driver.wait_hash("#/model/inspect", 20)
        driver.wait_selector(".inspect-checks .check-item", 20)
        driver.js("location.hash = '#/tasks'", await_promise=False)
        driver.wait_selector(".tasks-page", 15)
        driver.wait_selector(".generation-panel .generation-row", 15)
        time.sleep(0.7)
        driver.screenshot(SCREEN_DIR / "10_tasks.png")

        # P5: real mount/vehicle fixture registration, two-seat chariot, capacity gate and composed preview.
        driver.js("location.hash = '#/model/mounts'", await_promise=False)
        driver.wait_selector(".mounts-page", 15)
        if driver.js("document.querySelectorAll('.mount-row').length === 0", await_promise=False):
            if not driver.click_text("button", "注册开发夹具"):
                raise RuntimeError("bootstrap mount fixtures button not found")
        driver.wait_selector(".mount-row", 30, 3)
        driver.js("""(() => { const rows = [...document.querySelectorAll('.mount-row')]; const row = rows.find(r => (r.textContent || '').includes('战车')); if (row) row.click(); return !!row; })()""", await_promise=False)
        time.sleep(0.3)
        driver.js("""(() => { const n = document.querySelector('.mounts-right input[type=text]'); if (!n) return false; n.value = '两人战车验收'; n.dispatchEvent(new Event('input', {bubbles: true})); n.dispatchEvent(new Event('change', {bubbles: true})); return true; })()""", await_promise=False)
        for _ in range(2):
            if not driver.click_text("button", "放置骑手"):
                raise RuntimeError("place rider button not found for chariot seat")
            time.sleep(0.35)
        wait_for(lambda: driver.js("document.querySelectorAll('.seat-card .badge-accent').length === 2 && document.body.innerText.includes('已满员')", await_promise=False), 10, "two chariot seats occupied")
        wait_for(lambda: driver.js("!!document.querySelector('.app-tab.active .tab-dirty')", await_promise=False), 6, "mount draft dirty marker")
        if not driver.js("(() => { const c = document.querySelector('.app-tab.active .tab-close'); if (!c) return false; c.click(); return true })()", await_promise=False):
            raise RuntimeError("active mount tab close button missing")
        driver.wait_selector(".unsaved-modal", 8)
        mount_guard_text = str(driver.js("document.querySelector('.unsaved-modal')?.innerText || ''", await_promise=False))
        if "骑乘/载具组合草稿" not in mount_guard_text:
            raise RuntimeError(f"mount guard missing from unsaved modal: {mount_guard_text}")
        if not driver.click_text(".unsaved-modal button", "取消"):
            raise RuntimeError("mount guard cancel button missing")
        wait_for(lambda: driver.js("!document.querySelector('.unsaved-modal')", await_promise=False), 6, "mount guard modal closed")
        if not driver.click_text("button", "保存组合"):
            raise RuntimeError("save mount combination button not found")
        wait_for(lambda: driver.js("document.querySelectorAll('.combo-row').length >= 1", await_promise=False), 15, "mount combination saved")
        if not driver.click_text("button", "合成并验证"):
            raise RuntimeError("compose mount combination button not found")
        try:
            wait_for(
                lambda: driver.js(
                    "document.body.innerText.includes('组合预览来自已通过的发布产物') && "
                    "Boolean(document.querySelector('.mount-stage .glb-viewer')) && "
                    "Boolean(document.querySelector('[data-terminal-boundary=\"true\"]')) && "
                    "document.body.innerText.includes('终态多骨架产物')",
                    await_promise=False,
                ),
                90,
                "mount composition passed with terminal boundary notice",
            )
        except Exception as exc:
            dbg = driver.js("({hash: location.hash, text: document.body.innerText.slice(-1800)})", await_promise=False)
            raise RuntimeError(f"mount compose UI wait failed: {exc}; debug={dbg}") from exc
        time.sleep(0.8)
        driver.screenshot(SCREEN_DIR / "05_mounts.png")

        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector(".asset-card", 15)
        summary = driver.js("({cards: document.querySelectorAll('.asset-card').length, status: document.body.innerText.includes('本地就绪')})", await_promise=False)
        if not summary or summary.get("cards", 0) < 1 or not summary.get("status"):
            raise RuntimeError(f"library DOM check failed: {summary}")
        # P6: accessible help dialog with Enter/Esc and focus restoration.
        driver.js("document.querySelector('.help-button')?.focus()", await_promise=False)
        driver.press_key("Enter")
        driver.wait_selector(".help-modal", 8)
        driver.press_key("Escape")
        wait_for(lambda: driver.js("!document.querySelector('.help-modal') && document.activeElement?.classList.contains('help-button')", await_promise=False), 8, "help esc focus restore")

        # P6: multi-tab KeepAlive preserves animation time and deactivated views stop render loops/audio.
        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector(".asset-card", 15)
        choose_asset(driver, "mannequin_static")
        driver.js("location.hash = '#/animation'", await_promise=False)
        driver.wait_selector(".animation-page", 15)
        driver.wait_selector(".action-row", 15)
        driver.js("""(() => { const row = [...document.querySelectorAll('.action-row')].find(r => (r.textContent || '').includes('待机')); if (row) row.click(); return !!row; })()""", await_promise=False)
        time.sleep(0.6)
        driver.js("""(() => { const r = document.querySelector('.ruler'); if (!r) return false; const b = r.getBoundingClientRect(); r.dispatchEvent(new MouseEvent('click', {clientX: b.left + b.width * 0.5, clientY: b.top + 10, bubbles: true})); return true; })()""", await_promise=False)
        time.sleep(0.3)
        before_time = driver.js("document.querySelector('.timeline-time')?.textContent || ''", await_promise=False)
        if "0.50" not in str(before_time):
            raise RuntimeError(f"timeline seek did not reach 0.50s: {before_time}")
        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        wait_for(lambda: driver.js("(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) === 0 && (window.__WAS_LIFECYCLE__?.activeAudio || 0) === 0", await_promise=False), 8, "deactivated lifecycle stop")
        if not driver.click_text(".app-tab", "mannequin_static"):
            raise RuntimeError("asset tab not found for state restore")
        driver.wait_hash("#/animation", 10)
        driver.wait_selector(".animation-page", 10)
        after_time = driver.js("document.querySelector('.timeline-time')?.textContent || ''", await_promise=False)
        if "0.50" not in str(after_time):
            raise RuntimeError(f"tab state not restored: before={before_time} after={after_time}")

        # P6: light theme legibility screenshot and restore dark.
        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        driver.click_text("button", "通用设置")
        driver.wait_selector(".setting-card .toggle", 8)
        driver.js("document.querySelector('.setting-card .toggle').click()", await_promise=False)
        wait_for(lambda: driver.js("document.documentElement.dataset.theme === 'light'", await_promise=False), 8, "light theme")
        time.sleep(0.4)
        driver.screenshot(SCREEN_DIR / "light_theme_settings.png")
        driver.js("document.querySelector('.setting-card .toggle').click()", await_promise=False)
        wait_for(lambda: driver.js("document.documentElement.dataset.theme !== 'light'", await_promise=False), 8, "dark theme restore")

        # P6: three target window sizes and responsive overflow checks.
        for width, height in ((1280, 800), (1440, 900), (1920, 1080)):
            driver.set_viewport(width, height)
            driver.js("location.hash = '#/library'", await_promise=False)
            driver.wait_selector(".library-page", 15)
            time.sleep(0.35)
            metrics = driver.js("({vw: window.innerWidth, vh: window.innerHeight, docW: document.documentElement.scrollWidth, rail: document.querySelector('.rail')?.getBoundingClientRect().width || 0, cards: document.querySelectorAll('.asset-card').length})", await_promise=False)
            if not metrics or metrics.get("docW", 99999) > metrics.get("vw", 0) + 2 or metrics.get("rail", 0) < 50 or metrics.get("cards", 0) < 1:
                raise RuntimeError(f"responsive check failed at {width}x{height}: {metrics}")
            if width in (1280, 1920):
                driver.screenshot(SCREEN_DIR / f"responsive_{width}x{height}.png")
        driver.set_viewport(1586, 992)
        time.sleep(0.3)
        if driver.errors:
            raise RuntimeError("browser errors: " + " | ".join(driver.errors[:5]))
        print("UI_SMOKE_OK", json.dumps({"screens": [str(p) for p in sorted(SCREEN_DIR.glob('*.png'))], "cards": summary.get("cards"), "browser_errors": driver.errors}, ensure_ascii=False))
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
