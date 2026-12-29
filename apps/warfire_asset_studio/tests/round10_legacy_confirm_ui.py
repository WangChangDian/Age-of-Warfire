#!/usr/bin/env python3
"""R10 UI regression: missing rest metadata creates a candidate and requires explicit confirmation."""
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
SOURCE = REPO / "WarfireAssetStudio" / "examples" / "mannequin_rig.glb"
TOKEN = "was-round10-legacy-confirm-ui-token"
API_PORT = int(os.environ.get("WAS_R10_CONFIRM_API_PORT", "8797"))
WEB_PORT = int(os.environ.get("WAS_R10_CONFIRM_WEB_PORT", "1457"))
CDP_PORT = int(os.environ.get("WAS_R10_CONFIRM_CDP_PORT", "9362"))
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def api_get(path: str) -> Any:
    request = urllib.request.Request(f"http://127.0.0.1:{API_PORT}{path}", headers=AUTH)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def import_asset(path: Path) -> str:
    query = urllib.parse.urlencode({"filename": path.name, "name": "R10 Legacy Confirm UI", "kind": "humanoid"})
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}/api/assets/import?{query}", data=path.read_bytes(), method="POST",
        headers={**AUTH, "Content-Type": "application/octet-stream"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))["asset"]["id"]


def js(driver: CDP, expression: str) -> Any:
    return driver.js(expression, await_promise=False)


def main() -> int:
    original_sha = sha256(SOURCE)
    with tempfile.TemporaryDirectory(prefix="was_r10_legacy_confirm_") as temp:
        root = Path(temp)
        workspace = root / "workspace"
        local = root / "mannequin_rig_isolated.glb"
        local.write_bytes(SOURCE.read_bytes())
        local_sha = sha256(local)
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
            asset_id = import_asset(local)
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
            choose_asset(driver, "R10 Legacy Confirm UI")
            if not driver.click_text("button", "进入模型制作"):
                raise RuntimeError("enter model missing")
            driver.wait_hash("#/model/inspect", 20)
            if not driver.click_text("button", "进入骨骼绑定"):
                raise RuntimeError("enter rigging missing")
            driver.wait_hash("#/model/rigging", 20)
            driver.wait_selector(".rig-viewer-wrap .glb-viewer canvas", 20)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelectedReady") == "true", 25, "bone ready")

            if not driver.click_text(".inspector-footer button", "保存绑定"):
                raise RuntimeError("bind button missing")
            wait_for(lambda: js(driver, "Boolean(document.querySelector('.bone-candidate-box'))"), 60, "estimated rest candidate box")
            candidate_text = js(driver, "document.querySelector('.bone-candidate-box')?.innerText || ''")
            if "估算 rest 绑定候选" not in candidate_text or "待人工确认" not in candidate_text:
                raise RuntimeError(f"candidate box text is not explicit: {candidate_text}")
            before = api_get(f"/api/assets/{asset_id}")
            if before.get("latest_version") != "v0001":
                raise RuntimeError(f"candidate was silently activated: {before.get('latest_version')}")
            candidate_row = next(v for v in before["versions"] if v["version"] == "v0002")
            if candidate_row.get("state") != "candidate" or not candidate_row["manifest"].get("rest_estimated"):
                raise RuntimeError("candidate row/manifest is not estimated/pending")
            option_text = js(driver, """(() => {
              const select = [...document.querySelectorAll('.rig-footer-line select')][0];
              return select ? [...select.options].map(o => o.textContent || '').join(' | ') : '';
            })()""")
            if "rest 待确认" not in option_text:
                raise RuntimeError(f"version picker does not expose pending rest candidate: {option_text}")

            # A dirty rest draft must block candidate confirmation until it is
            # explicitly reset (or saved as its own candidate).
            toggled_edit = js(driver, """(() => {
              const row = [...document.querySelectorAll('.form-row')].find(el => (el.querySelector('label')?.textContent || '').trim() === '骨骼编辑');
              const toggle = row?.querySelector('button.toggle, [role=switch]');
              if (!toggle || toggle.disabled) return false;
              toggle.click();
              return true;
            })()""")
            if not toggled_edit:
                raise RuntimeError("bone edit toggle unavailable before dirty confirm check")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "true", 10, "bone edit on for dirty confirm")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelectedReady") == "true", 10, "bone rest ready for dirty confirm")
            time.sleep(0.3)
            screen = js(driver, """(() => {
              const root = document.querySelector('.rig-viewer-wrap .glb-viewer');
              const canvas = root?.querySelector('canvas');
              const rect = canvas?.getBoundingClientRect();
              const point = (root?.dataset.boneHeadScreen || '').split(',').map(Number);
              return rect && point.length === 2 && point.every(Number.isFinite)
                ? {x: rect.left + point[0], y: rect.top + point[1]} : null;
            })()""")
            if not screen:
                raise RuntimeError("missing projected bone endpoint for dirty confirm test")
            driver.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": screen["x"], "y": screen["y"], "button": "left", "buttons": 1, "clickCount": 1})
            time.sleep(0.08)
            for step in range(1, 5):
                driver.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": screen["x"] + 2.5 * step, "y": screen["y"], "button": "left", "buttons": 1})
                time.sleep(0.04)
            driver.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": screen["x"] + 10, "y": screen["y"], "button": "left", "buttons": 0, "clickCount": 1})
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "true", 8, "dirty rest draft before confirm")
            dirty_confirm = js(driver, """(() => {
              const btn = [...document.querySelectorAll('.bone-candidate-box button')].find(b => (b.textContent || '').includes('人工确认并设为当前'));
              if (!btn) return null;
              const before = {disabled: Boolean(btn.disabled)};
              btn.click();
              return before;
            })()""")
            if not dirty_confirm or not dirty_confirm.get("disabled"):
                raise RuntimeError(f"dirty rest draft did not disable candidate confirmation: {dirty_confirm}")
            time.sleep(0.3)
            if api_get(f"/api/assets/{asset_id}").get("latest_version") != "v0001":
                raise RuntimeError("dirty draft confirmation mutated latest version")
            if not driver.click_text(".bone-edit-actions button", "重置"):
                raise RuntimeError("bone edit reset button missing in dirty confirm test")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") == "false", 8, "reset dirty draft before confirm")
            # Close the clean edit session so no old draft/undo history survives confirmation.
            toggled_edit = js(driver, """(() => {
              const row = [...document.querySelectorAll('.form-row')].find(el => (el.querySelector('label')?.textContent || '').trim() === '骨骼编辑');
              const toggle = row?.querySelector('button.toggle, [role=switch]');
              if (!toggle || toggle.disabled) return false;
              toggle.click();
              return true;
            })()""")
            if not toggled_edit:
                raise RuntimeError("bone edit toggle unavailable after reset")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "false", 8, "clean edit closed before confirm")
            wait_for(lambda: js(driver, "Number(document.querySelector('.rig-shell')?.dataset.boneDraftCount || 0)") == 0, 8, "draft cleared before confirm")

            if not driver.click_text(".bone-candidate-box button", "人工确认并设为当前"):
                raise RuntimeError("manual confirm button missing")
            wait_for(lambda: api_get(f"/api/assets/{asset_id}").get("latest_version") == "v0002", 15, "confirmed latest")
            wait_for(lambda: not js(driver, "Boolean(document.querySelector('.bone-candidate-box'))"), 12, "candidate box dismissed")
            after = api_get(f"/api/assets/{asset_id}")
            published = next(v for v in after["versions"] if v["version"] == "v0002")
            if published.get("state") != "published" or published["manifest"].get("rest_confirmation_status") != "confirmed":
                raise RuntimeError(f"confirmation was not recorded: {published.get('state')} {published['manifest'].get('rest_confirmation_status')}")
            if sha256(SOURCE) != original_sha or sha256(local) != local_sha:
                raise RuntimeError("original or isolated GLB SHA changed")
            if driver.errors:
                raise RuntimeError(f"browser errors: {driver.errors}")
            print("ROUND10_LEGACY_CONFIRM_UI_OK " + json.dumps({
                "asset_id": asset_id,
                "candidate_before": "v0002/candidate/estimated",
                "latest_before": before["latest_version"],
                "latest_after": after["latest_version"],
                "rest_confirmation": published["manifest"].get("rest_confirmation"),
                "source_sha256": original_sha,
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
