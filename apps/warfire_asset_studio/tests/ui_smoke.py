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
        self.ws = connect(ws_url, max_size=None)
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
        wait_for(lambda: driver.js("document.body.innerText.includes('已绑定') && [...document.querySelectorAll('button')].some(b => b.textContent.includes('生成新绑定版本'))", await_promise=False), 75, "rig job complete")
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

        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector(".asset-card", 15)
        summary = driver.js("({cards: document.querySelectorAll('.asset-card').length, status: document.body.innerText.includes('本地就绪')})", await_promise=False)
        if not summary or summary.get("cards", 0) < 1 or not summary.get("status"):
            raise RuntimeError(f"library DOM check failed: {summary}")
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
