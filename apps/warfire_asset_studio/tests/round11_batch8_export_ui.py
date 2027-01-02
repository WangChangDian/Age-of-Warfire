#!/usr/bin/env python3
"""Real Chrome validation for R11 batch 8 same-version dual artifact export."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
BASELINE_STATIC = REPO / "WarfireAssetStudio" / "baseline" / "cases" / "static.glb"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch8-export-ui-token"
API_PORT = int(os.environ.get("WAS_R11_B8_UI_API_PORT", "8821"))
WEB_PORT = int(os.environ.get("WAS_R11_B8_UI_WEB_PORT", "1471"))
CDP_PORT = int(os.environ.get("WAS_R11_B8_UI_CDP_PORT", "9371"))
OUT_DIR = Path(os.environ.get("WAS_R11_B8_EVIDENCE_DIR", "/tmp"))
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def api_call(method: str, path: str, payload: dict[str, Any] | None = None) -> tuple[int, Any, dict[str, str]]:
    headers = dict(AUTH)
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(f"http://127.0.0.1:{API_PORT}{path}", data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read().decode("utf-8")), dict(response.headers)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            body = json.loads(raw)
        except Exception:  # noqa: BLE001
            body = raw
        return exc.code, body, dict(exc.headers)


def api_get(path: str) -> Any:
    status, body, _ = api_call("GET", path)
    assert status == 200, (path, status, body)
    return body


def import_glb(path: Path, name: str, kind: str) -> str:
    query = urllib.parse.urlencode({"filename": path.name, "name": name, "kind": kind})
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}/api/assets/import?{query}",
        data=path.read_bytes(), method="POST", headers={**AUTH, "Content-Type": "application/octet-stream"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return str(json.loads(response.read().decode("utf-8"))["asset"]["id"])


def js(driver: CDP, expression: str) -> Any:
    return driver.js(expression, await_promise=False)


def wait_job(job_id: str, timeout: float = 120.0) -> dict[str, Any]:
    def poll() -> dict[str, Any] | None:
        status, body, _ = api_call("GET", f"/api/jobs/{job_id}")
        assert status == 200, body
        return body if body.get("state") in {"passed", "failed", "interrupted", "cancelled"} else None
    return wait_for(poll, timeout, f"job {job_id}", interval=0.3)


def clear_downloads(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True, exist_ok=True)


def downloads_snapshot(path: Path) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    if not path.exists():
        return result
    for item in sorted(path.iterdir()):
        if item.is_file() and not item.name.endswith(".crdownload"):
            result.append({"name": item.name, "bytes": item.stat().st_size, "sha256": sha256(item), "path": str(item)})
    return result


def open_route(driver: CDP, route: str, asset_id: str) -> None:
    js(driver, (
        f"localStorage.setItem('was-selected-asset', {json.dumps(asset_id)});"
        f"localStorage.setItem('was-open-assets', JSON.stringify([{json.dumps(asset_id)}]));"
        f"location.hash = {json.dumps(route)}; location.reload();"
    ))


def main() -> int:
    out_dir = OUT_DIR.resolve()
    screen_dir = out_dir / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    screen_dir.mkdir(parents=True, exist_ok=True)
    original_static_sha = sha256(BASELINE_STATIC)
    payload: dict[str, Any] = {"ok": False, "checks": {}, "screenshots": [], "browser_errors": []}
    with tempfile.TemporaryDirectory(prefix="was_r11_b8_export_ui_") as temp_dir_name:
        root = Path(temp_dir_name)
        workspace = root / "workspace"
        download_dir = root / "downloads"
        backend = vite = chrome = None
        driver: CDP | None = None
        backend_log = vite_log = None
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
            wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health", TOKEN).get("ok") is True, 35, "backend health")
            asset_id = import_glb(BASELINE_STATIC, "B8 Chrome 静态双产物", "building")
            status, timeline, _ = api_call("PUT", f"/api/assets/{asset_id}/versions/v0001/timeline", {
                "action": "static",
                "events": [{"time_seconds": 0.0, "event_type": "step", "label": "静态落点", "sound_id": "sound.step"}],
            })
            assert status == 200, timeline
            status, created, _ = api_call("POST", f"/api/assets/{asset_id}/renders", {
                "source_version": "v0001", "action": "static", "fps": 1, "frame_size": 32,
                "supersample": 1, "loop": False, "mask_mode": "combined", "samples": 2,
            })
            assert status == 200, created
            render_id, job_id = str(created["render"]["id"]), str(created["job"]["id"])
            done = wait_job(job_id, 150)
            assert done["state"] == "passed", done.get("error_message")
            detail = api_get(f"/api/renders/{render_id}")
            manifest = detail["manifest"]
            source_path = Path(detail["manifest_path"]).parent / "model.glb"
            source_sha = sha256(source_path)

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
                "--window-size=1440,849", f"http://127.0.0.1:{WEB_PORT}/#/render/export",
            ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            page = wait_for(
                lambda: next((tab for tab in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if tab.get("type") == "page"), None),
                20, "chrome page",
            )
            driver = CDP(page["webSocketDebuggerUrl"])
            driver.set_viewport(1440, 849)
            driver.wait_selector(".app-shell", 25)
            open_route(driver, "#/render/export", asset_id)
            driver.wait_selector(".export-page", 25)
            wait_for(lambda: js(driver, "Boolean(document.querySelector('.dual-export-panel[data-dual-state=\"ready\"]'))"), 30, "dual export panel ready")
            time.sleep(0.5)
            page_text = str(js(driver, "document.body.innerText || ''"))
            assert "仅导出散件" in page_text and "不包含 Godot 工程或验收配置" in page_text, "loose-file scope copy missing"
            assert "同版本双产物" in page_text and "同版本绑定通过" in page_text, page_text[-1600:]
            dual_text = str(js(driver, "document.querySelector('.dual-export-panel')?.innerText || ''"))
            assert "版本 v0001" in dual_text and "静态单帧" in dual_text, dual_text
            assert "godot-sprite-atlas-v2" in dual_text, dual_text
            assert "godot-animation-coverage-v3" in dual_text, dual_text
            assert render_id in str(js(driver, "document.querySelector('.render-record-card')?.innerText || ''"))
            payload["checks"]["dual_panel"] = dual_text

            if not driver.click_text(".export-buttons button", "预览图集"):
                raise RuntimeError("preview atlas button missing")
            wait_for(lambda: js(driver, "document.querySelectorAll('.atlas-preview-grid .atlas-preview-card img').length === 2"), 20, "atlas and mask previews")
            wait_for(lambda: js(driver, "[...document.querySelectorAll('.atlas-preview-grid .atlas-preview-card img')].every(i => i.complete && i.naturalWidth > 0)"), 20, "atlas images loaded")
            time.sleep(0.35)
            shot_1440 = screen_dir / "was_round11_batch8_export_1440x849.png"
            driver.screenshot(shot_1440)
            payload["screenshots"].append(str(shot_1440))

            driver.set_viewport(480, 849)
            wait_for(lambda: js(driver, "innerWidth === 480 && innerHeight === 849"), 10, "480 viewport")
            time.sleep(0.35)
            assert js(driver, "document.documentElement.scrollWidth <= innerWidth + 2"), "480 horizontal overflow"
            shot_480 = screen_dir / "was_round11_batch8_export_480x849.png"
            driver.screenshot(shot_480)
            payload["screenshots"].append(str(shot_480))
            driver.set_viewport(1440, 849)
            wait_for(lambda: js(driver, "innerWidth === 1440 && innerHeight === 849"), 10, "restore 1440")

            # Light theme through the actual settings toggle.
            js(driver, "location.hash = '#/settings'")
            driver.wait_selector(".settings-page", 20)
            if not driver.click_text("button", "通用设置"):
                raise RuntimeError("general settings tab missing")
            driver.wait_selector(".setting-card .toggle", 10)
            if js(driver, "document.documentElement.dataset.theme !== 'light'"):
                js(driver, "document.querySelector('.setting-card .toggle')?.click()")
            wait_for(lambda: js(driver, "document.documentElement.dataset.theme === 'light'"), 8, "light theme")
            js(driver, "location.hash = '#/render/export'")
            driver.wait_selector(".export-page", 20)
            wait_for(lambda: js(driver, "Boolean(document.querySelector('.dual-export-panel[data-dual-state=\"ready\"]'))"), 20, "light export panel")
            time.sleep(0.35)
            shot_light = screen_dir / "was_round11_batch8_export_light_1440x849.png"
            driver.screenshot(shot_light)
            payload["screenshots"].append(str(shot_light))
            js(driver, "document.documentElement.dataset.theme = 'dark'")

            # Team color page uses the same render's beauty/mask outputs and exposes 8 faction chips.
            js(driver, "location.hash = '#/render/team-color'")
            driver.wait_selector(".team-page", 20)
            wait_for(lambda: js(driver, "document.querySelector('.mask-canvas')?.width > 0 && document.querySelectorAll('.faction-chip').length === 8"), 25, "team color mask and 8 chips")
            js(driver, "document.querySelectorAll('.faction-chip')[1]?.click()")
            wait_for(lambda: js(driver, "document.querySelectorAll('.faction-chip.active').length === 1 && document.body.innerText.includes('阵营效果预览')"), 10, "team color switch")
            shot_team = screen_dir / "was_round11_batch8_team_color_1440x849.png"
            driver.screenshot(shot_team)
            payload["screenshots"].append(str(shot_team))

            # Download the full same-version dual package from the real UI.
            js(driver, "location.hash = '#/render/export'")
            driver.wait_selector(".export-page", 20)
            wait_for(lambda: js(driver, "Boolean(document.querySelector('.dual-export-panel[data-dual-state=\"ready\"]'))"), 20, "export page ready for download")
            try:
                driver.send("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(download_dir)})
            except Exception:
                pass
            clear_downloads(download_dir)
            if not js(driver, "(() => { const b = document.querySelector('[data-dual-export-button]'); if (!b || b.disabled) return false; b.click(); return true; })()"):
                raise RuntimeError("dual export button missing/disabled")
            wait_for(lambda: len(downloads_snapshot(download_dir)) >= 6, 30, "dual artifact downloads")
            downloads = downloads_snapshot(download_dir)
            names = {item["name"]: item for item in downloads}
            def find_suffix(suffix: str) -> dict[str, Any]:
                found = next((item for name, item in names.items() if name.endswith(suffix)), None)
                if not found:
                    raise RuntimeError(f"download missing suffix {suffix}: {list(names)}")
                return found
            manifest_dl = find_suffix("_manifest.json")
            glb_dl = find_suffix("_model.glb")
            atlas_dl = find_suffix("_atlas.png")
            mask_dl = next((item for name, item in names.items() if name.endswith("_mask_atlas.png")), None)
            events_dl = find_suffix("_events.json")
            sound_dl = next((item for name, item in names.items() if name.endswith(".wav")), None)
            if not mask_dl or not sound_dl:
                raise RuntimeError(f"dual mask/sound download missing: {list(names)}")
            downloaded_manifest = json.loads(Path(manifest_dl["path"]).read_text(encoding="utf-8"))
            assert downloaded_manifest["dual_export"]["complete"] is True
            assert glb_dl["sha256"] == source_sha == downloaded_manifest["source_glb"]["sha256"]
            assert atlas_dl["sha256"] == downloaded_manifest["atlas"]["sha256"]
            assert mask_dl["sha256"] == downloaded_manifest["mask_atlas"]["sha256"]
            assert events_dl["sha256"] == downloaded_manifest["events_manifest_sha256"]
            assert sound_dl["sha256"] == downloaded_manifest["sounds"][0]["sha256"]
            wait_for(lambda: js(driver, "document.body.innerText.includes('已导出同版本双产物')"), 15, "dual export success toast")
            payload["checks"]["downloads"] = [{"name": i["name"], "bytes": i["bytes"], "sha256": i["sha256"]} for i in downloads]
            payload["checks"]["manifest_sha256"] = manifest_dl["sha256"]

            # Failure reason and recovery entry: corrupt the packaged GLB, UI shows direct cause and no download;
            # restore the artifact and the same button recovers.
            original_model = source_path.read_bytes()
            os.chmod(source_path, 0o644)
            source_path.write_bytes(original_model + b"tampered-ui-probe")
            clear_downloads(download_dir)
            js(driver, "document.querySelector('[data-dual-export-button]')?.click()")
            wait_for(lambda: js(driver, "Boolean(document.querySelector('[data-dual-export-error=\"true\"]'))"), 20, "dual export direct failure")
            failure_text = str(js(driver, "document.querySelector('[data-dual-export-error]')?.innerText || ''"))
            assert "双产物校验失败" in failure_text and ("glb" in failure_text.lower() or "GLB" in failure_text or "model.glb" in failure_text), failure_text
            assert not downloads_snapshot(download_dir), "failed dual export must not download stale files"
            shot_fail = screen_dir / "was_round11_batch8_export_failure_1440x849.png"
            driver.screenshot(shot_fail)
            payload["screenshots"].append(str(shot_fail))
            source_path.write_bytes(original_model)
            os.chmod(source_path, 0o444)
            restored_status = api_get(f"/api/renders/{render_id}/dual-export")
            assert restored_status.get("ok") is True, restored_status.get("errors")
            clear_downloads(download_dir)
            try:
                driver.send("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(download_dir)})
            except Exception:
                pass
            wait_for(lambda: js(driver, "document.querySelector('[data-dual-export-button]')?.disabled === false"), 10, "dual button re-enabled")
            toast_count_before = int(js(driver, "(document.body.innerText.split('已导出同版本双产物').length - 1)") or 0)
            if not js(driver, "(() => { const b = document.querySelector('[data-dual-export-button]'); if (!b || b.disabled) return false; b.click(); return true; })()"):
                raise RuntimeError("dual export recovery button not clickable")
            wait_for(lambda: js(driver, "!document.querySelector('[data-dual-export-error]')"), 15, "dual export error cleared")
            wait_for(lambda: int(js(driver, "(document.body.innerText.split('已导出同版本双产物').length - 1)") or 0) > toast_count_before, 20, "dual export recovery toast")
            time.sleep(1.5)
            payload["checks"]["failure_text"] = failure_text
            payload["checks"]["recovered_downloads"] = len(downloads_snapshot(download_dir))

            assert not driver.errors, driver.errors
            payload["browser_errors"] = driver.errors
            payload["source_fixture_sha_unchanged"] = sha256(BASELINE_STATIC) == original_static_sha
            payload["ok"] = bool(payload["source_fixture_sha_unchanged"] and not driver.errors)
            output = out_dir / "round11_batch8_export_ui.json"
            output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("ROUND11_BATCH8_EXPORT_UI_OK" if payload["ok"] else "ROUND11_BATCH8_EXPORT_UI_FAILED", json.dumps(payload, ensure_ascii=False))
            return 0 if payload["ok"] else 1
        finally:
            if driver:
                driver.close()
            kill_group(chrome)
            kill_group(vite)
            kill_group(backend)
            if backend_log:
                backend_log.close()
            if vite_log:
                vite_log.close()


if __name__ == "__main__":
    raise SystemExit(main())
