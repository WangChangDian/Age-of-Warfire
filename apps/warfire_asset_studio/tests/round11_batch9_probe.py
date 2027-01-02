#!/usr/bin/env python3
"""Real Mac + Chrome lifecycle/performance probe for R11 batch 9.

Covers the real 56MB building / 2.45M-triangle input, the 40k-triangle
textured character, five-view tab switching, background draw/audio stop,
camera/draft/time restore, cache eviction/recovery, and failure/cancel cleanup.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from memory_probe import process_group_rss_mb, sysctl_value
from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
BIG_BUILDING = REPO / "WarfireAssetStudio" / "测试GLB模型" / "古埃及" / "建筑" / "white_mesh (4).glb"
TEXTURED_CHARACTER = REPO / "WarfireAssetStudio" / "测试GLB模型" / "古埃及" / "士兵" / "textured_mesh.glb"
USER_TEXTURED = Path("/Users/wangchangdian/Downloads/埃及模型/战士/textured_mesh.glb")
USER_WHITE = Path("/Users/wangchangdian/Downloads/埃及模型/战士/white_mesh.glb")
LEDGER = APP_DIR / "resources" / "test_asset_ledger.json"
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
EXAMPLES = REPO / "WarfireAssetStudio" / "examples"
TOKEN = "was-round11-batch9-probe"
API_PORT = int(os.environ.get("WAS_R11_B9_API_PORT", "8819"))
WEB_PORT = int(os.environ.get("WAS_R11_B9_WEB_PORT", "1451"))
CDP_PORT = int(os.environ.get("WAS_R11_B9_CDP_PORT", "9359"))
OUT_DIR = Path(os.environ.get(
    "WAS_R11_B9_EVIDENCE_DIR",
    str(REPO / "docs" / "warfire_asset_studio" / "evidence" / "round11_batch9"),
))
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_only_hashes() -> dict[str, dict[str, Any]]:
    paths = {
        "big_building_56mb": BIG_BUILDING,
        "textured_character_40k": TEXTURED_CHARACTER,
        "user_textured_mesh": USER_TEXTURED,
        "user_white_mesh": USER_WHITE,
        "mannequin_rig": EXAMPLES / "mannequin_rig.glb",
        "mannequin_static": EXAMPLES / "mannequin_static.glb",
        "static_fixture": BASELINE / "static.glb",
        "test_asset_ledger": LEDGER,
    }
    return {
        name: {"path": str(path), "exists": path.is_file(), "bytes": path.stat().st_size if path.is_file() else 0,
               "sha256": sha256_file(path) if path.is_file() else None}
        for name, path in paths.items()
    }


def api_request(path: str, *, method: str = "GET", payload: Any = None, raw: bytes | None = None, timeout: float = 180.0) -> Any:
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}{path}",
        data=raw if raw is not None else (json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None),
        method=method,
        headers={**AUTH, **({"Content-Type": "application/json"} if payload is not None else {"Content-Type": "application/octet-stream"})},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else None


def import_asset(path: Path, name: str, kind: str) -> dict[str, Any]:
    query = urllib.parse.urlencode({"filename": path.name, "name": name, "kind": kind})
    t0 = time.monotonic()
    response = api_request(f"/api/assets/import?{query}", method="POST", raw=path.read_bytes(), timeout=180)
    return {"asset": response, "wall_seconds": round(time.monotonic() - t0, 3)}


def import_with_peak(backend: subprocess.Popen, path: Path, name: str, kind: str) -> dict[str, Any]:
    peak = [0.0]
    stop = threading.Event()

    def sampler() -> None:
        while not stop.is_set():
            peak[0] = max(peak[0], process_group_rss_mb(backend.pid))
            time.sleep(0.04)

    thread = threading.Thread(target=sampler, daemon=True)
    thread.start()
    try:
        result = import_asset(path, name, kind)
    finally:
        stop.set()
        thread.join(timeout=2)
    result["peak_backend_group_rss_mb"] = peak[0]
    return result


def js(driver: CDP, expression: str) -> Any:
    return driver.js(expression, await_promise=False)


def wait_js(driver: CDP, expression: str, timeout: float, label: str) -> Any:
    return wait_for(lambda: js(driver, expression), timeout, label, interval=0.08)


def lifecycle(driver: CDP) -> dict[str, Any]:
    value = js(driver, "window.__WAS_LIFECYCLE__ || {}")
    return value if isinstance(value, dict) else {}


def model_cache(driver: CDP) -> dict[str, Any]:
    value = js(driver, "window.__WAS_MODEL_CACHE__ || {}")
    return value if isinstance(value, dict) else {}


def metrics_snapshot(driver: CDP, chrome: subprocess.Popen, backend: subprocess.Popen, *, gc: bool = False) -> dict[str, Any]:
    if gc:
        driver.send("HeapProfiler.collectGarbage")
    heap = driver.send("Runtime.getHeapUsage")
    perf_raw = driver.send("Performance.getMetrics")
    perf = {str(item.get("name")): float(item.get("value") or 0.0) for item in (perf_raw.get("metrics") or [])}
    cpu_raw = subprocess.check_output(["ps", "-axo", "pgid=,%cpu="], text=True, timeout=5)
    cpu_by_group: dict[int, float] = {}
    for line in cpu_raw.splitlines():
        parts = line.split()
        if len(parts) == 2:
            try:
                group_id, cpu = int(parts[0]), float(parts[1])
            except ValueError:
                continue
            cpu_by_group[group_id] = cpu_by_group.get(group_id, 0.0) + cpu
    return {
        "heap_used_bytes": int(heap.get("usedSize", 0)),
        "heap_total_bytes": int(heap.get("totalSize", 0)),
        "dom_nodes": int(perf.get("Nodes", 0)),
        "js_listeners": int(perf.get("JSEventListeners", 0)),
        "task_duration_s": round(pred := float(perf.get("TaskDuration", 0.0)), 6),
        "chrome_group_rss_mb": process_group_rss_mb(chrome.pid),
        "backend_group_rss_mb": process_group_rss_mb(backend.pid),
        "chrome_group_cpu_percent": round(cpu_by_group.get(chrome.pid, 0.0), 2),
        "backend_group_cpu_percent": round(cpu_by_group.get(backend.pid, 0.0), 2),
        "lifecycle": lifecycle(driver),
        "model_cache": model_cache(driver),
    }


def click_tab(driver: CDP, name: str) -> bool:
    result = js(driver, f"""(() => {{
      const wanted = {json.dumps(name, ensure_ascii=False)};
      const tabs = [...document.querySelectorAll('.app-tab')];
      const tab = tabs.find(t => (t.textContent || '').includes(wanted));
      if (!tab) return false;
      tab.click();
      return true;
    }})()""")
    if not result:
        raise RuntimeError(f"app tab not found: {name}")
    wait_js(driver, f"(document.querySelector('.app-tab.active')?.textContent || '').includes({json.dumps(name, ensure_ascii=False)})", 15, f"active tab {name}")
    return True


def go_library(driver: CDP, minimum_cards: int) -> None:
    click_tab(driver, "资产库")
    driver.wait_selector(".library-page", 20)
    wait_js(driver, f"document.querySelectorAll('.asset-card').length >= {minimum_cards}", 20, "asset cards")


def select_card(driver: CDP, name: str) -> None:
    old_loaded = js(driver, "document.querySelector('.library-preview .glb-viewer')?.dataset.modelLoadedAt || ''")
    clicked = js(driver, f"""(() => {{
      const wanted = {json.dumps(name, ensure_ascii=False)};
      const card = [...document.querySelectorAll('.asset-card')].find(c => (c.textContent || '').includes(wanted));
      if (!card) return false;
      card.click();
      return true;
    }})()""")
    if not clicked:
        raise RuntimeError(f"asset card not found: {name}")
    wait_js(driver, f"(document.querySelector('.library-preview h2')?.textContent || '').includes({json.dumps(name, ensure_ascii=False)})", 10, f"selected preview {name}")
    wait_js(driver, "document.querySelector('.library-preview .glb-viewer')?.dataset.hasModel === 'true' && "
                    "Number(document.querySelector('.library-preview .glb-viewer')?.dataset.modelLoadedAt || 0) > 0 && "
                    f"document.querySelector('.library-preview .glb-viewer')?.dataset.modelLoadedAt !== {json.dumps(old_loaded)}", 120, f"preview model {name}")


def enter_inspect_from_library(driver: CDP, name: str) -> float:
    t0 = time.monotonic()
    clicked = js(driver, """(() => {
      const button = document.querySelector('.library-preview button[title="进入模型制作"]');
      if (!button || button.disabled) return false;
      button.click(); return true;
    })()""")
    if not clicked:
        raise RuntimeError(f"enter model button missing for {name}")
    driver.wait_hash("#/model/inspect", 20)
    wait_js(driver, f"(document.querySelector('.app-tab.active')?.textContent || '').includes({json.dumps(name, ensure_ascii=False)})", 15, f"inspect tab {name}")
    wait_js(driver, "document.querySelector('.inspect-page .glb-viewer')?.dataset.hasModel === 'true'", 120, f"inspect model {name}")
    return round((time.monotonic() - t0) * 1000.0, 2)


def open_asset_inspect(driver: CDP, name: str, minimum_cards: int) -> float:
    go_library(driver, minimum_cards)
    select_card(driver, name)
    return enter_inspect_from_library(driver, name)


def wait_viewer_ready(driver: CDP, selector: str, timeout: float = 120.0) -> None:
    wait_js(driver, f"document.querySelector({json.dumps(selector)})?.dataset.hasModel === 'true'", timeout, f"viewer model {selector}")
    wait_js(driver, f"Number(document.querySelector({json.dumps(selector)})?.dataset.firstFrameAt || 0) > 0", timeout, f"first frame {selector}")


def wait_frames_settled(driver: CDP, selector: str, timeout: float = 8.0) -> int:
    wait_viewer_ready(driver, selector, timeout)
    prior = int(lifecycle(driver).get("renderedFrames") or 0)
    stable = 0
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(0.15)
        current = int(lifecycle(driver).get("renderedFrames") or 0)
        if current == prior:
            stable += 1
            if stable >= 3:
                return current
        else:
            prior = current
            stable = 0
    return int(lifecycle(driver).get("renderedFrames") or 0)


def drag_canvas(driver: CDP, selector: str, *, dx: float = 75.0, dy: float = -28.0) -> dict[str, Any]:
    rect = js(driver, f"""(() => {{
      const c = document.querySelector({json.dumps(selector)} + ' canvas');
      if (!c) return null;
      const r = c.getBoundingClientRect();
      return {{x: r.left + r.width * 0.5, y: r.top + r.height * 0.5, width: r.width, height: r.height}};
    }})()""")
    if not rect or float(rect.get("width") or 0) < 20:
        raise RuntimeError(f"canvas not interactable: {selector}")
    x, y = float(rect["x"]), float(rect["y"])
    before = js(driver, f"({{yaw: Number(document.querySelector({json.dumps(selector)})?.dataset.cameraYawDeg || 0), elevation: Number(document.querySelector({json.dumps(selector)})?.dataset.cameraElevationDeg || 0)}})")
    t0 = time.monotonic()
    driver.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1})
    for step in range(1, 7):
        driver.send("Input.dispatchMouseEvent", {
            "type": "mouseMoved", "x": x + dx * step / 6.0, "y": y + dy * step / 6.0,
            "button": "left", "buttons": 1,
        })
    driver.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x + dx, "y": y + dy, "button": "left", "buttons": 0, "clickCount": 1})
    wait_for(
        lambda: abs(float((js(driver, f"document.querySelector({json.dumps(selector)})?.dataset.cameraYawDeg || 0") or 0)) - float(before["yaw"])) > 0.5
        or abs(float((js(driver, f"document.querySelector({json.dumps(selector)})?.dataset.cameraElevationDeg || 0") or 0)) - float(before["elevation"])) > 0.5,
        5, "camera drag response", interval=0.05,
    )
    after = js(driver, f"({{yaw: Number(document.querySelector({json.dumps(selector)})?.dataset.cameraYawDeg || 0), elevation: Number(document.querySelector({json.dumps(selector)})?.dataset.cameraElevationDeg || 0)}})")
    return {"before": before, "after": after, "latency_ms": round((time.monotonic() - t0) * 1000.0, 2)}


def set_theme(driver: CDP, want_light: bool) -> None:
    js(driver, "location.hash = '#/settings'")
    driver.wait_selector(".settings-page", 20)
    if not driver.click_text("button", "通用设置"):
        raise RuntimeError("general settings tab missing")
    driver.wait_selector(".setting-card .toggle", 10)
    current = str(js(driver, "document.documentElement.dataset.theme || 'dark'"))
    if (current == "light") != want_light:
        js(driver, "document.querySelector('.setting-card .toggle')?.click()")
    wait_js(driver, f"document.documentElement.dataset.theme === {json.dumps('light' if want_light else 'dark')}", 8, f"theme {want_light}")


def toggle_theme_and_return(driver: CDP, tab_name: str, route_selector: str, want_light: bool) -> None:
    set_theme(driver, want_light)
    click_tab(driver, tab_name)
    driver.wait_selector(route_selector, 20)
    wait_viewer_ready(driver, f"{route_selector} .glb-viewer" if "glb-viewer" not in route_selector else route_selector, 60)


def switch_visibility(driver: CDP, hidden: bool) -> None:
    if hidden:
        js(driver, "Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); document.dispatchEvent(new Event('visibilitychange'))")
    else:
        js(driver, "delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))")


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    if not rows:
        return
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default=str(OUT_DIR))
    args = parser.parse_args()
    out_dir = Path(args.output_dir).resolve()
    screenshot_dir = out_dir / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    before = read_only_hashes()
    payload: dict[str, Any] = {
        "schema_version": 1,
        "status": "pending_supervisor_review",
        "ok": False,
        "environment": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "hardware_model": sysctl_value("hw.model"),
            "cpu": sysctl_value("machdep.cpu.brand_string"),
            "unified_memory_bytes": int(sysctl_value("hw.memsize") or 0),
            "blender": os.environ.get("WAS_BLENDER_PATH", "/Applications/Blender.app/Contents/MacOS/Blender"),
            "godot": os.environ.get("WAS_GODOT_PATH", "/Applications/Godot.app/Contents/MacOS/Godot"),
            "chrome": CHROME,
        },
        "read_only_before": before,
        "files": {},
        "backend": {},
        "browser": {"screenshots": []},
        "switches": {"count": 20, "samples": []},
        "lifecycle": {},
        "limitations": [
            "GPU/VRAM is not exposed to the Chrome browser sandbox; Chrome process-group RSS, JS heap, DOM nodes and lifecycle resource counters are recorded instead.",
            "The 56MB building and 40k character are read-only performance inputs, not formal authorized art samples.",
        ],
    }
    payload["browser"]["gpu_memory_measurement"] = "unavailable_to_chrome_browser_sandbox"
    payload["browser"]["cpu_observation"] = "Chrome/backend process-group CPU percent and CDP TaskDuration are sampled per stage; no fixed CPU/RSS threshold is asserted."
    temp_dir = Path(tempfile.mkdtemp(prefix="was_r11_b9_probe_"))
    workspace = temp_dir / "workspace"
    chrome_profile = temp_dir / "chrome-profile"
    backend = vite = chrome_proc = None
    driver: CDP | None = None
    try:
        env_backend = os.environ.copy()
        env_backend.update({
            "WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace),
            "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT}",
        })
        env_backend.pop("WAS_ALLOW_PAID_GENERATION", None)
        backend = subprocess.Popen([str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
                                   text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health").get("ok") is True, 30, "backend health")
        backend_base = process_group_rss_mb(backend.pid)

        asset_specs = [
            ("B9 大建筑", BIG_BUILDING, "building"),
            ("B9 贴图战士", TEXTURED_CHARACTER, "humanoid"),
            ("Memory C", BASELINE / "static.glb", "building"),
            ("Memory D", BASELINE / "bob_static.glb", "static"),
            ("Memory E", BASELINE / "geo_rig.glb", "unit"),
            ("B9 动画绑定夹具", EXAMPLES / "mannequin_rig.glb", "humanoid"),
            ("B9 静态角色夹具", EXAMPLES / "mannequin_static.glb", "humanoid"),
        ]
        asset_ids: dict[str, str] = {}
        import_results = []
        backend_peak = backend_base
        for name, path, kind in asset_specs:
            imported = import_with_peak(backend, path, name, kind)
            backend_peak = max(backend_peak, float(imported["peak_backend_group_rss_mb"]))
            body = imported["asset"]["asset"]
            asset_ids[name] = str(imported["asset"]["asset"]["id"])
            import_results.append({
                "name": name, "kind": kind, "bytes": path.stat().st_size, "sha256": sha256_file(path),
                "wall_seconds": imported["wall_seconds"], "peak_backend_group_rss_mb": imported["peak_backend_group_rss_mb"],
                "deduplicated": bool(imported["asset"].get("deduplicated")),
                "inspection": (imported["asset"].get("inspection") or {}),
            })
            if name == "B9 大建筑":
                payload["files"]["big_building_56mb"] = {
                    "path": str(path), "bytes": path.stat().st_size, "sha256": sha256_file(path),
                    "geometry": (imported["asset"].get("inspection") or {}).get("summary"),
                    "topology": (imported["asset"].get("inspection") or {}).get("topology"),
                    "rig": (imported["asset"].get("inspection") or {}).get("rig"),
                }
            if name == "B9 贴图战士":
                payload["files"]["textured_character_40k"] = {
                    "path": str(path), "bytes": path.stat().st_size, "sha256": sha256_file(path),
                    "geometry": (imported["asset"].get("inspection") or {}).get("summary"),
                    "materials": (imported["asset"].get("inspection") or {}).get("materials"),
                }
        duplicate_big = import_with_peak(backend, BIG_BUILDING, "B9 大建筑重复", "building")
        payload["backend"] = {
            "base_group_rss_mb": backend_base,
            "peak_group_rss_mb": backend_peak,
            "imports": import_results,
            "duplicate_big_import": {"wall_seconds": duplicate_big["wall_seconds"], "deduplicated": duplicate_big["asset"].get("deduplicated"), "peak_group_rss_mb": duplicate_big["peak_backend_group_rss_mb"]},
        }
        big_id = asset_ids["B9 大建筑"]
        t0 = time.monotonic(); detail_first = api_request(f"/api/assets/{big_id}"); detail_first_s = round(time.monotonic() - t0, 3)
        t0 = time.monotonic(); detail_second = api_request(f"/api/assets/{big_id}"); detail_second_s = round(time.monotonic() - t0, 3)
        payload["backend"].update({"asset_detail_first_s": detail_first_s, "asset_detail_cached_s": detail_second_s})

        rig_id = asset_ids["B9 动画绑定夹具"]
        timeline_response = api_request(
            f"/api/assets/{rig_id}/versions/v0001/timeline", method="PUT",
            payload={"action": "elbow_test", "events": [{"time_seconds": 0.15, "event_type": "footstep", "label": "B9 音效", "sound_id": "sound.hit_metal"}]},
        )
        if not isinstance(timeline_response, dict) or not timeline_response.get("events"):
            raise RuntimeError(f"timeline setup failed: {timeline_response}")

        env_vite = os.environ.copy()
        env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
        env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
        vite = subprocess.Popen(["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"], cwd=str(APP_DIR / "frontend"), env=env_vite, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 30, "vite dev")

        chrome_proc = subprocess.Popen([
            CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
            "--autoplay-policy=no-user-gesture-required", "--js-flags=--expose-gc", f"--remote-debugging-port={CDP_PORT}",
            f"--user-data-dir={chrome_profile}", "--window-size=1440,849", "about:blank",
        ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(lambda: next((t for t in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if t.get("type") == "page"), None), 20, "chrome page")
        driver = CDP(page["webSocketDebuggerUrl"])
        driver.send("Page.enable")
        driver.send("Network.enable")
        driver.send("Performance.enable")
        driver.set_viewport(1440, 849)
        time.sleep(1.0)
        blank_metrics = metrics_snapshot(driver, chrome_proc, backend, gc=True)
        payload["browser"]["blank_chrome_group_rss_mb"] = blank_metrics["chrome_group_rss_mb"]

        # Warm the app shell first, then select the real large building with a
        # short network throttle so its genuine loading overlay is observable.
        driver.send("Page.navigate", {"url": f"http://127.0.0.1:{WEB_PORT}/#/library"})
        driver.wait_selector(".app-shell", 30)
        wait_js(driver, f"document.querySelectorAll('.asset-card').length >= {len(asset_specs)}", 60, "library cards")
        wait_js(driver, "Boolean(document.querySelector('.library-preview h2')?.textContent)", 20, "initial preview title")
        initial_title = str(js(driver, "document.querySelector('.library-preview h2')?.textContent || ''") or "")
        select_card(driver, "Memory D" if "Memory C" in initial_title else "Memory C")
        old_loaded = js(driver, "document.querySelector('.library-preview .glb-viewer')?.dataset.modelLoadedAt || ''")
        driver.send("Network.emulateNetworkConditions", {
            "offline": False, "latency": 40, "downloadThroughput": 24 * 1024 * 1024,
            "uploadThroughput": 24 * 1024 * 1024, "connectionType": "wifi",
        })
        select_start = time.monotonic()
        js(driver, """(() => { const c=[...document.querySelectorAll('.asset-card')].find(x=>(x.textContent||'').includes('B9 大建筑')); c?.click(); return !!c; })()""")
        wait_js(driver, "(document.querySelector('.library-preview h2')?.textContent || '').includes('B9 大建筑')", 10, "big preview selected")
        loading_caught = False
        try:
            wait_js(driver, "Boolean(document.querySelector('.library-preview .glb-viewer.is-loading, .library-preview .glb-overlay'))", 8, "loading overlay")
            time.sleep(0.15)
            loading_path = screenshot_dir / "was_round11_batch9_loading_1440x849.png"
            driver.screenshot(loading_path)
            payload["browser"]["screenshots"].append(str(loading_path))
            loading_caught = True
        except Exception:
            pass
        driver.send("Network.emulateNetworkConditions", {
            "offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1, "connectionType": "wifi",
        })
        wait_js(driver, f"document.querySelector('.library-preview .glb-viewer')?.dataset.hasModel === 'true' && document.querySelector('.library-preview .glb-viewer')?.dataset.modelLoadedAt !== {json.dumps(old_loaded)}", 120, "big preview model")
        wait_js(driver, "Number(document.querySelector('.library-preview .glb-viewer')?.dataset.firstFrameAt || 0) > 0", 120, "big preview first frame")
        preview_wall_ms = round((time.monotonic() - select_start) * 1000.0, 2)
        preview_data = js(driver, """(() => { const v=document.querySelector('.library-preview .glb-viewer'); return {modelLoadedAt:Number(v?.dataset.modelLoadedAt||0), firstFrameAt:Number(v?.dataset.firstFrameAt||0), hasModel:v?.dataset.hasModel}; })()""")
        payload["browser"]["cold_preview"] = {
            "loading_screenshot_captured": loading_caught,
            "wall_ms_from_selection_to_first_frame_with_throttle": preview_wall_ms,
            "model_loaded_at_ms": preview_data.get("modelLoadedAt"),
            "first_frame_at_ms": preview_data.get("firstFrameAt"),
        }
        wait_frames_settled(driver, ".library-preview .glb-viewer")
        idle_before = int(lifecycle(driver).get("renderedFrames") or 0)
        time.sleep(0.7)
        idle_after = int(lifecycle(driver).get("renderedFrames") or 0)
        payload["lifecycle"]["active_idle_render_delta"] = idle_after - idle_before
        drag_preview = drag_canvas(driver, ".library-preview .glb-viewer")
        payload["browser"]["camera_interaction"] = drag_preview
        wait_frames_settled(driver, ".library-preview .glb-viewer")

        # Enter Inspect for the large building and capture responsive/light states.
        inspect_big_open_ms = enter_inspect_from_library(driver, "B9 大建筑")
        wait_frames_settled(driver, ".inspect-page .glb-viewer")
        shot = screenshot_dir / "was_round11_batch9_big_inspect_1440x849.png"
        driver.screenshot(shot); payload["browser"]["screenshots"].append(str(shot))
        driver.set_viewport(480, 849); time.sleep(0.25)
        no_overflow = bool(js(driver, "document.documentElement.scrollWidth <= innerWidth + 2"))
        shot = screenshot_dir / "was_round11_batch9_big_inspect_480x849.png"
        driver.screenshot(shot); payload["browser"]["screenshots"].append(str(shot))
        driver.set_viewport(1440, 849); time.sleep(0.25)
        payload["browser"]["inspect_big_open_ms"] = inspect_big_open_ms
        payload["browser"]["responsive_480_no_horizontal_overflow"] = no_overflow

        # Actual settings toggle -> light theme -> return to big Inspect.
        set_theme(driver, True)
        click_tab(driver, "B9 大建筑")
        driver.wait_selector(".inspect-page", 20)
        wait_viewer_ready(driver, ".inspect-page .glb-viewer", 60)
        time.sleep(0.3)
        shot = screenshot_dir / "was_round11_batch9_big_inspect_light_1440x849.png"
        driver.screenshot(shot); payload["browser"]["screenshots"].append(str(shot))
        set_theme(driver, False)
        click_tab(driver, "B9 大建筑")
        driver.wait_selector(".inspect-page", 20)
        wait_frames_settled(driver, ".inspect-page .glb-viewer", 60)

        # Hidden-tab background stop check on the large model.
        frames_before_hidden = int(lifecycle(driver).get("renderedFrames") or 0)
        switch_visibility(driver, True)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) === 0", 8, "hidden stops render loop")
        time.sleep(0.6)
        frames_after_hidden = int(lifecycle(driver).get("renderedFrames") or 0)
        hidden_state = lifecycle(driver)
        switch_visibility(driver, False)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) >= 1", 8, "visible resumes render loop")
        payload["lifecycle"]["hidden_background"] = {
            "active_render_loops_while_hidden": hidden_state.get("activeRenderLoops"),
            "rendered_frames_delta_while_hidden": frames_after_hidden - frames_before_hidden,
        }

        big_camera = drag_canvas(driver, ".inspect-page .glb-viewer")
        wait_frames_settled(driver, ".inspect-page .glb-viewer", 8)
        big_camera["after"] = js(driver, """(() => { const v=document.querySelector('.inspect-page .glb-viewer'); return {yaw:Number(v?.dataset.cameraYawDeg||0), elevation:Number(v?.dataset.cameraElevationDeg||0)}; })()""")
        payload["lifecycle"]["big_camera_before_switches"] = big_camera["after"]
        payload["browser"]["inspect_camera_interaction"] = big_camera

        # Open the other four primary working tabs.
        primary_names = [name for name, _path, _kind in asset_specs[:5]]
        primary_open_ms: dict[str, float] = {"B9 大建筑": inspect_big_open_ms}
        for name in primary_names[1:]:
            primary_open_ms[name] = open_asset_inspect(driver, name, len(asset_specs))
        payload["browser"]["primary_open_ms"] = primary_open_ms

        # Animation/audio/draft/camera/playhead restore check on the real rig.
        go_library(driver, len(asset_specs))
        select_card(driver, "B9 动画绑定夹具")
        enter_inspect_from_library(driver, "B9 动画绑定夹具")
        js(driver, "location.hash = '#/animation'")
        driver.wait_selector(".animation-page", 20)
        wait_viewer_ready(driver, ".animation-stage .glb-viewer", 60)
        wait_js(driver, "document.querySelectorAll('.animation-props .event-item').length >= 1", 12, "timeline event loaded")
        anim_camera = drag_canvas(driver, ".animation-stage .glb-viewer")
        wait_frames_settled(driver, ".animation-stage .glb-viewer", 8)
        before_events = int(js(driver, "Number(document.querySelector('.animation-page')?.dataset.eventCount || 0)") or 0)
        if not driver.click_text(".animation-props button", "新增"):
            raise RuntimeError("animation add event button missing")
        wait_js(driver, f"Number(document.querySelector('.animation-page')?.dataset.eventCount || 0) > {before_events}", 8, "draft event added")
        wait_js(driver, "Boolean(document.querySelector('.timeline-play') && !document.querySelector('.timeline-play').disabled)", 10, "timeline play enabled")
        js(driver, "document.querySelector('.timeline-play')?.click()")
        wait_js(driver, "document.querySelector('.animation-page')?.dataset.playing === 'true'", 10, "animation playing")
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeAudio || 0) >= 1", 8, "event audio active")
        anim_state_before = js(driver, """(() => { const p=document.querySelector('.animation-page'); return {clip:p?.dataset.activeClip||'', eventCount:Number(p?.dataset.eventCount||0), playhead:Number(p?.dataset.playhead||0), yaw:Number(document.querySelector('.animation-stage .glb-viewer')?.dataset.cameraYawDeg||0), elevation:Number(document.querySelector('.animation-stage .glb-viewer')?.dataset.cameraElevationDeg||0)}; })()""")
        anim_bg_before = lifecycle(driver)
        click_tab(driver, "B9 贴图战士")
        driver.wait_selector(".inspect-page", 20)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeAudio || 0) === 0", 8, "audio stopped on deactivation")
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) <= 1", 8, "background render loop bounded")
        time.sleep(0.35)
        anim_bg_after = lifecycle(driver)
        click_tab(driver, "B9 动画绑定夹具")
        driver.wait_selector(".animation-page", 20)
        wait_viewer_ready(driver, ".animation-stage .glb-viewer", 60)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) >= 1", 8, "animation viewer resumed")
        anim_state_after = js(driver, """(() => { const p=document.querySelector('.animation-page'); return {clip:p?.dataset.activeClip||'', eventCount:Number(p?.dataset.eventCount||0), playhead:Number(p?.dataset.playhead||0), yaw:Number(document.querySelector('.animation-stage .glb-viewer')?.dataset.cameraYawDeg||0), elevation:Number(document.querySelector('.animation-stage .glb-viewer')?.dataset.cameraElevationDeg||0), playing:p?.dataset.playing||''}; })()""")
        payload["lifecycle"]["animation_restore"] = {
            "before": anim_state_before, "after": anim_state_after,
            "audio_stops_delta": int(anim_bg_after.get("audioStops") or 0) - int(anim_bg_before.get("audioStops") or 0),
            "camera_drag": anim_camera,
        }
        shot = screenshot_dir / "was_round11_batch9_animation_1440x849.png"
        driver.screenshot(shot); payload["browser"]["screenshots"].append(str(shot))

        # Open a seventh asset tab to exercise the explicit resident-view budget.
        evictions_before = int(model_cache(driver).get("evictions") or 0)
        static_open_ms = open_asset_inspect(driver, "B9 静态角色夹具", len(asset_specs))
        payload["browser"]["seventh_tab_open_ms"] = static_open_ms
        wait_frames_settled(driver, ".inspect-page .glb-viewer", 60)
        cache_after_seven = model_cache(driver)
        payload["lifecycle"]["cache_after_seven_tabs"] = cache_after_seven
        payload["lifecycle"]["cache_evictions_before_seven"] = evictions_before

        # Verify the big building tab comes back with camera state even if it was evicted.
        click_tab(driver, "B9 大建筑")
        driver.wait_selector(".inspect-page", 20)
        wait_viewer_ready(driver, ".inspect-page .glb-viewer", 120)
        time.sleep(0.25)
        restored_big = js(driver, """(() => { const v=document.querySelector('.inspect-page .glb-viewer'); return {yaw:Number(v?.dataset.cameraYawDeg||0), elevation:Number(v?.dataset.cameraElevationDeg||0)}; })()""")
        payload["lifecycle"]["big_camera_after_eviction"] = restored_big

        # Five primary tabs, twenty real clicks, with a curve sample per switch.
        switch_samples: list[dict[str, Any]] = []
        switch_blob_before = int(lifecycle(driver).get("blobUrlsCreated") or 0)
        for index in range(20):
            name = primary_names[index % len(primary_names)]
            t0 = time.monotonic()
            click_tab(driver, name)
            driver.wait_selector(".inspect-page", 20)
            wait_viewer_ready(driver, ".inspect-page .glb-viewer", 120)
            latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
            time.sleep(0.12)
            snap = metrics_snapshot(driver, chrome_proc, backend, gc=(index % 5 == 4))
            loop_count = int((snap["lifecycle"] or {}).get("activeRenderLoops") or 0)
            if loop_count > 1:
                raise RuntimeError(f"background RAF accumulated on switch {index + 1}: {snap['lifecycle']}")
            if int((snap["lifecycle"] or {}).get("activeAudio") or 0) != 0:
                raise RuntimeError(f"audio remained active on switch {index + 1}: {snap['lifecycle']}")
            row = {
                "switch": index + 1, "asset": name, "latency_ms": latency_ms,
                **snap,
            }
            # Flatten nested diagnostics for CSV while keeping JSON nested.
            row["active_render_loops"] = loop_count
            row["active_renderers"] = int((snap["lifecycle"] or {}).get("activeRenderers") or 0)
            row["resident_model_views"] = int((snap["model_cache"] or {}).get("residentViews") or 0)
            row["suspended_model_views"] = int((snap["model_cache"] or {}).get("suspendedViews") or 0)
            row["model_cache_evictions"] = int((snap["model_cache"] or {}).get("evictions") or 0)
            row["blob_urls_created"] = int((snap["lifecycle"] or {}).get("blobUrlsCreated") or 0)
            row["rendered_frames"] = int((snap["lifecycle"] or {}).get("renderedFrames") or 0)
            row["animation_updates"] = int((snap["lifecycle"] or {}).get("animationUpdates") or 0)
            row["websocket_opened"] = int((snap["lifecycle"] or {}).get("websocketOpened") or 0)
            row["active_websockets"] = int((snap["lifecycle"] or {}).get("activeWebSockets") or 0)
            switch_samples.append(row)
        switch_blob_after = int(lifecycle(driver).get("blobUrlsCreated") or 0)
        payload["switches"] = {
            "count": 20, "assets": primary_names, "samples": switch_samples,
            "blob_urls_created_before": switch_blob_before, "blob_urls_created_after": switch_blob_after,
            "latency_ms": {
                "average": round(sum(float(row["latency_ms"]) for row in switch_samples) / len(switch_samples), 2),
                "max": max(float(row["latency_ms"]) for row in switch_samples),
            },
        }

        # Final deactivation / loop balance / websocket listener check.
        js(driver, "location.hash = '#/settings'")
        driver.wait_selector(".settings-page", 20)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) === 0", 10, "final render loops stopped")
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeAudio || 0) === 0", 8, "final audio stopped")
        final_metrics = metrics_snapshot(driver, chrome_proc, backend, gc=True)
        payload["lifecycle"]["final"] = final_metrics
        payload["lifecycle"]["render_loop_counts"] = {
            "starts": int((final_metrics["lifecycle"] or {}).get("renderLoopStarts") or 0),
            "stops": int((final_metrics["lifecycle"] or {}).get("renderLoopStops") or 0),
        }

        # Page refresh must restore open tabs/selection and reconnect one websocket.
        driver.send("Page.reload", {"ignoreCache": False})
        driver.wait_selector(".app-shell", 30)
        wait_js(driver, "document.querySelectorAll('.app-tab').length >= 6", 20, "tabs restored after refresh")
        click_tab(driver, "资产库")
        driver.wait_selector(".library-page", 20)
        wait_js(driver, f"document.querySelectorAll('.asset-card').length >= {len(asset_specs)}", 60, "cards after refresh")
        refresh_state = {
            "tabs": int(js(driver, "document.querySelectorAll('.app-tab').length") or 0),
            "selected_asset": str(js(driver, "localStorage.getItem('was-selected-asset') || ''") or ""),
            "lifecycle": lifecycle(driver),
            "browser_errors": list(driver.errors),
        }
        payload["lifecycle"]["refresh_restore"] = refresh_state

        # Failure state: delete only a temporary workspace copy of a tiny fixture.
        error_import = import_with_peak(backend, BIG_BUILDING, "B9 错误态", "vehicle")
        error_id = str(error_import["asset"]["asset"]["id"])
        error_detail = api_request(f"/api/assets/{error_id}")
        error_glb = Path(str(((error_detail.get("versions") or [{}])[0]).get("glb_path") or ""))
        if error_glb.is_file() and workspace.resolve() in error_glb.resolve().parents:
            error_glb.unlink()
        else:
            raise RuntimeError(f"error fixture path not isolated in temp workspace: {error_glb}")
        driver.send("Page.reload", {"ignoreCache": False})
        driver.wait_selector(".app-shell", 30)
        wait_js(driver, f"document.querySelectorAll('.asset-card').length >= {len(asset_specs) + 1}", 60, "error fixture card")
        error_logs_start = len(driver.errors)
        go_library(driver, len(asset_specs) + 1)
        js(driver, f"""(() => {{ const card=[...document.querySelectorAll('.asset-card')].find(c=>(c.textContent||'').includes('B9 错误态')); card?.click(); return !!card; }})()""")
        driver.wait_selector(".library-preview .glb-overlay.is-error", 30)
        error_state = js(driver, "({error: document.querySelector('.library-preview .glb-overlay.is-error')?.textContent || '', hasModel: document.querySelector('.library-preview .glb-viewer')?.dataset.hasModel || '', lifecycle: window.__WAS_LIFECYCLE__, cache: window.__WAS_MODEL_CACHE__})")
        shot = screenshot_dir / "was_round11_batch9_error_1440x849.png"
        driver.screenshot(shot); payload["browser"]["screenshots"].append(str(shot))
        time.sleep(0.35)
        payload["lifecycle"]["error_state"] = error_state
        payload["lifecycle"]["intentional_error_entries"] = driver.errors[error_logs_start:]
        del driver.errors[error_logs_start:]
        js(driver, f"localStorage.setItem('was-selected-asset', {json.dumps(asset_ids['Memory C'])})")

        # Cancel an in-flight large-file load by leaving the library while Throttled.
        cancel_import = import_with_peak(backend, BIG_BUILDING, "B9 取消加载大建筑", "environment")
        cancel_id = str(cancel_import["asset"]["asset"]["id"])
        driver.send("Page.reload", {"ignoreCache": False})
        driver.wait_selector(".app-shell", 30)
        wait_js(driver, f"document.querySelectorAll('.asset-card').length >= {len(asset_specs) + 2}", 60, "cancel fixture card")
        driver.send("Network.emulateNetworkConditions", {
            "offline": False, "latency": 40, "downloadThroughput": 8 * 1024 * 1024,
            "uploadThroughput": 8 * 1024 * 1024, "connectionType": "wifi",
        })
        js(driver, f"""(() => {{ const card=[...document.querySelectorAll('.asset-card')].find(c=>(c.textContent||'').includes('B9 取消加载大建筑')); card?.click(); return !!card; }})()""")
        wait_js(driver, "document.querySelector('.library-preview .glb-viewer')?.classList.contains('is-loading') || Boolean(document.querySelector('.library-preview .glb-overlay'))", 20, "throttled loading state")
        cancel_before = lifecycle(driver)
        cancel_started = time.monotonic()
        js(driver, "location.hash = '#/settings'")
        driver.wait_selector(".settings-page", 10)
        wait_js(driver, "(window.__WAS_LIFECYCLE__?.activeRenderLoops || 0) === 0", 10, "canceled load render loop stopped")
        cancel_after = lifecycle(driver)
        driver.send("Network.emulateNetworkConditions", {
            "offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1, "connectionType": "wifi",
        })
        payload["lifecycle"]["cancel_in_flight"] = {
            "before": cancel_before, "after": cancel_after,
            "cancel_wall_ms": round((time.monotonic() - cancel_started) * 1000.0, 2),
            "blob_leases_released_delta": int(cancel_after.get("blobLeasesReleased") or 0) - int(cancel_before.get("blobLeasesReleased") or 0),
            "active_renderers_delta": int(cancel_after.get("activeRenderers") or 0) - int(cancel_before.get("activeRenderers") or 0),
        }

        after = read_only_hashes()
        payload["read_only_after"] = after
        payload["read_only_unchanged"] = before == after
        payload["browser"]["browser_errors"] = list(driver.errors)
        payload["browser"]["intentional_error_count"] = len(payload["lifecycle"]["intentional_error_entries"])
        payload["browser"]["final_lifecycle"] = lifecycle(driver)
        payload["browser"]["final_model_cache"] = model_cache(driver)

        checks = {
            "read_only_unchanged": payload["read_only_unchanged"],
            "loading_overlay_captured": loading_caught,
            "big_preview_first_frame": bool(preview_data.get("firstFrameAt")),
            "active_idle_no_redraw": payload["lifecycle"]["active_idle_render_delta"] == 0,
            "hidden_stops_drawing": payload["lifecycle"]["hidden_background"]["active_render_loops_while_hidden"] == 0
                and payload["lifecycle"]["hidden_background"]["rendered_frames_delta_while_hidden"] == 0,
            "animation_draft_restored": anim_state_after.get("eventCount") == anim_state_before.get("eventCount") and anim_state_after.get("clip") == anim_state_before.get("clip"),
            "animation_audio_stopped": int(anim_bg_before.get("activeAudio") or 0) >= 1
                and int(anim_bg_after.get("audioStops") or 0) - int(anim_bg_before.get("audioStops") or 0) >= 1
                and anim_bg_after.get("activeAudio") == 0,
            "animation_time_not_reset": float(anim_state_after.get("playhead") or 0) > 0.0,
            "animation_playhead_restored": abs(float(anim_state_after.get("playhead") or 0) - float(anim_state_before.get("playhead") or 0)) <= 0.15,
            "camera_restore": abs(float(restored_big.get("yaw") or 0) - float(big_camera["after"]["yaw"])) < 1.0
                and abs(float(restored_big.get("elevation") or 0) - float(big_camera["after"]["elevation"])) < 1.0,
            "cache_eviction_observed": int(cache_after_seven.get("evictions") or 0) > evictions_before,
            "switch_blob_urls_not_recreated": switch_blob_after == switch_blob_before,
            "switch_loops_bounded": all(int(row.get("active_render_loops") or 0) <= 1 for row in switch_samples),
            "switch_audio_zero": all(int(row.get("lifecycle", {}).get("activeAudio") or 0) == 0 for row in switch_samples),
            "websocket_single": int((final_metrics["lifecycle"] or {}).get("websocketOpened") or 0) == 1
                and int((final_metrics["lifecycle"] or {}).get("activeWebSockets") or 0) <= 1,
            "render_loop_balance": int((final_metrics["lifecycle"] or {}).get("renderLoopStarts") or 0) == int((final_metrics["lifecycle"] or {}).get("renderLoopStops") or 0),
            "error_overlay_visible": bool(error_state.get("error")) and error_state.get("hasModel") != "true",
            "cancel_released_lease": int(payload["lifecycle"]["cancel_in_flight"]["blob_leases_released_delta"] or 0) >= 1,
            "cancel_no_half_loaded_model": int(payload["lifecycle"]["cancel_in_flight"]["active_renderers_delta"] or 0) <= 0,
            "refresh_restores_tabs": refresh_state["tabs"] >= 6 and bool(refresh_state["selected_asset"]),
            "browser_errors_empty": not payload["browser"]["browser_errors"],
        }
        payload["checks"] = checks
        payload["ok"] = all(bool(value) for value in checks.values())
        payload["switches"]["summary"] = {
            "latency_ms": payload["switches"]["latency_ms"],
            "final_heap_growth_bytes": int(final_metrics["heap_used_bytes"]) - int(switch_samples[0]["heap_used_bytes"]),
            "peak_chrome_group_rss_mb": max([float(row["chrome_group_rss_mb"]) for row in switch_samples] + [float(final_metrics["chrome_group_rss_mb"])]),
            "final_chrome_group_rss_mb": float(final_metrics["chrome_group_rss_mb"]),
            "final_backend_group_rss_mb": float(final_metrics["backend_group_rss_mb"]),
            "note": "No absolute latency/RSS product threshold is declared; RSS includes the headless Chrome group and is sampled for trend/invariant review. Existing conservative JS heap and lifecycle invariants are checked.",
        }
        write_csv(switch_samples, out_dir / "performance_samples.csv")
        write_csv([
            {"stage": "cold_preview", **payload["browser"]["cold_preview"]},
            {"stage": "inspect_big", "open_ms": inspect_big_open_ms},
            {"stage": "backend_detail_first", "seconds": detail_first_s},
            {"stage": "backend_detail_cached", "seconds": detail_second_s},
        ], out_dir / "stage_samples.csv")
        report_path = out_dir / "probe.json"
        report_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("ROUND11_BATCH9_REAL_PROBE_OK" if payload["ok"] else "ROUND11_BATCH9_REAL_PROBE_FAILED", json.dumps({
            "ok": payload["ok"], "checks": checks, "big_bytes": BIG_BUILDING.stat().st_size,
            "big_sha256": before["big_building_56mb"]["sha256"],
            "switches": len(switch_samples), "report": str(report_path),
            "chrome_rss_peak_mb": payload["switches"]["summary"]["peak_chrome_group_rss_mb"],
        }, ensure_ascii=False))
        return 0 if payload["ok"] else 1
    finally:
        if driver:
            driver.close()
        kill_group(chrome_proc)
        kill_group(vite)
        kill_group(backend)
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
