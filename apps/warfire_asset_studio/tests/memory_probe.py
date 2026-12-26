#!/usr/bin/env python3
"""Five-tab, twenty-switch real-browser memory/lifecycle probe.

Uses Chrome CDP Runtime.getHeapUsage plus the app's read-only lifecycle
counters. It records a report and only asserts observable lifecycle bounds and
a conservative post-GC heap growth budget; it does not claim GPU VRAM values.
"""
from __future__ import annotations

import json
import os
import platform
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
OUT_DIR = REPO / "build" / "warfire_asset_studio_ui"
TOKEN = "was-memory-probe-token"
API_PORT = int(os.environ.get("WAS_MEMORY_API_PORT", "8775"))
WEB_PORT = int(os.environ.get("WAS_MEMORY_WEB_PORT", "1434"))
CDP_PORT = int(os.environ.get("WAS_MEMORY_CDP_PORT", "9338"))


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


def import_asset(path: Path, name: str, kind: str) -> str:
    query = urllib.parse.urlencode({"filename": path.name, "name": name, "kind": kind})
    response = api_request(f"/api/assets/import?{query}", method="POST", raw=path.read_bytes())
    return str(response["asset"]["id"])


def lifecycle(driver: CDP) -> dict[str, Any]:
    value = driver.js("window.__WAS_LIFECYCLE__ || {}", await_promise=False)
    return value if isinstance(value, dict) else {}


def heap_usage(driver: CDP) -> dict[str, int]:
    driver.send("HeapProfiler.collectGarbage")
    usage = driver.send("Runtime.getHeapUsage")
    return {"used": int(usage.get("usedSize", 0)), "total": int(usage.get("totalSize", 0))}


def sysctl_value(name: str) -> str:
    try:
        return subprocess.check_output(["sysctl", "-n", name], text=True, timeout=3).strip()
    except Exception:
        return ""


def process_group_rss_mb(pgid: int | None) -> float:
    if not pgid:
        return 0.0
    try:
        raw = subprocess.check_output(["ps", "-axo", "pgid=,rss="], text=True, timeout=5)
    except Exception:
        return 0.0
    total_kb = 0
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        try:
            group_id, rss_kb = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        if group_id == int(pgid):
            total_kb += rss_kb
    return round(total_kb / 1024.0, 2)


def main() -> int:
    temp_dir = Path(tempfile.mkdtemp(prefix="was_memory_probe_"))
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
            "WAS_ALLOWED_ORIGINS": (
                f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT},"
                "tauri://localhost,http://tauri.localhost,https://tauri.localhost"
            ),
        })
        env_backend.pop("WAS_ALLOW_PAID_GENERATION", None)
        backend = subprocess.Popen(
            [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health").get("ok") is True, 25, "backend health")

        fixtures = [
            ("Memory A", "WarfireAssetStudio/examples/mannequin_static.glb", "humanoid"),
            ("Memory B", "WarfireAssetStudio/examples/mannequin_rig.glb", "humanoid"),
            ("Memory C", "WarfireAssetStudio/baseline/cases/static.glb", "building"),
            ("Memory D", "WarfireAssetStudio/baseline/cases/bob_static.glb", "static"),
            ("Memory E", "WarfireAssetStudio/baseline/cases/geo_rig.glb", "unit"),
        ]
        names: list[str] = []
        for name, relative, kind in fixtures:
            import_asset(REPO / relative, name, kind)
            names.append(name)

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
            f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={chrome_profile}",
            "--window-size=1440,900", "--js-flags=--expose-gc", f"http://127.0.0.1:{WEB_PORT}/#/library",
        ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(
            lambda: next((t for t in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if t.get("type") == "page"), None),
            20, "chrome page",
        )
        driver = CDP(page["webSocketDebuggerUrl"])
        driver.wait_selector(".app-shell", 20)
        driver.wait_selector(".asset-card", 20, 5)

        # Materialize five distinct KeepAlive model views once, then keep them cached.
        for name in names:
            choose_asset(driver, name)
            if not driver.click_text(".library-preview button", "进入模型制作"):
                raise RuntimeError(f"could not open model tab for {name}")
            wait_for(lambda: driver.js("location.hash", await_promise=False) == "#/model/inspect", 10, f"inspect route {name}")
            driver.wait_selector(".inspect-page .glb-viewer", 15)
            wait_for(lambda: driver.js("document.querySelectorAll('.glb-canvas-host canvas').length >= 1", await_promise=False), 15, f"GLB canvas {name}")
            driver.js("location.hash = '#/library'", await_promise=False)
            driver.wait_selector(".library-page", 10)
            driver.wait_selector(".asset-card", 10, 5)

        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        wait_for(lambda: lifecycle(driver).get("activeRenderLoops", 0) == 0, 10, "all views deactivated")
        baseline_heap = heap_usage(driver)
        baseline_lifecycle = lifecycle(driver)
        baseline_rss = {
            "chrome_group_mb": process_group_rss_mb(chrome_proc.pid),
            "backend_group_mb": process_group_rss_mb(backend.pid),
        }
        baseline_viewport = driver.js("({width: window.innerWidth, height: window.innerHeight, devicePixelRatio: window.devicePixelRatio})", await_promise=False)

        samples: list[dict[str, Any]] = []
        switch_latencies_ms: list[float] = []
        chrome_rss_peak_mb = baseline_rss["chrome_group_mb"]
        backend_rss_peak_mb = baseline_rss["backend_group_mb"]
        order = [names[index % len(names)] for index in range(20)]
        for switch_index, name in enumerate(order, start=1):
            switch_started = time.monotonic()
            clicked = driver.js(f"""(() => {{
              const wanted = {json.dumps(name, ensure_ascii=False)};
              const tab = [...document.querySelectorAll('.app-tab')].find(t => (t.textContent || '').includes(wanted));
              if (!tab) return false;
              tab.click();
              return true;
            }})()""", await_promise=False)
            if not clicked:
                raise RuntimeError(f"asset tab missing: {name}")
            wait_for(lambda: driver.js(
                f"(document.querySelector('.app-tab.active')?.textContent || '').includes({json.dumps(name, ensure_ascii=False)})",
                await_promise=False,
            ), 10, f"active tab {name}")
            driver.wait_selector(".inspect-page .glb-viewer", 15)
            switch_latencies_ms.append(round((time.monotonic() - switch_started) * 1000.0, 2))
            time.sleep(0.18)
            state = lifecycle(driver)
            if int(state.get("activeRenderLoops") or 0) > 1:
                raise RuntimeError(f"background RAF loops accumulated after switch {switch_index}: {state}")
            if int(state.get("activeAudio") or 0) != 0:
                raise RuntimeError(f"audio remained active after switch {switch_index}: {state}")
            if int(state.get("activeBlobUrls") or 0) > 8:
                raise RuntimeError(f"blob URLs grew unbounded after switch {switch_index}: {state}")
            if switch_index % 5 == 0:
                heap = heap_usage(driver)
                chrome_rss = process_group_rss_mb(chrome_proc.pid)
                backend_rss = process_group_rss_mb(backend.pid)
                chrome_rss_peak_mb = max(chrome_rss_peak_mb, chrome_rss)
                backend_rss_peak_mb = max(backend_rss_peak_mb, backend_rss)
                samples.append({
                    "switch": switch_index,
                    "asset": name,
                    "heap_used_bytes": heap["used"],
                    "heap_total_bytes": heap["total"],
                    "heap_growth_bytes": heap["used"] - baseline_heap["used"],
                    "chrome_group_rss_mb": chrome_rss,
                    "backend_group_rss_mb": backend_rss,
                    "lifecycle": lifecycle(driver),
                })

        driver.js("location.hash = '#/settings'", await_promise=False)
        driver.wait_selector(".settings-page", 15)
        wait_for(lambda: lifecycle(driver).get("activeRenderLoops", 0) == 0, 10, "final deactivation")
        wait_for(lambda: lifecycle(driver).get("activeAudio", 0) == 0, 5, "final audio stop")
        final_heap = heap_usage(driver)
        final_lifecycle = lifecycle(driver)
        final_rss = {
            "chrome_group_mb": process_group_rss_mb(chrome_proc.pid),
            "backend_group_mb": process_group_rss_mb(backend.pid),
        }
        chrome_rss_peak_mb = max(chrome_rss_peak_mb, final_rss["chrome_group_mb"])
        backend_rss_peak_mb = max(backend_rss_peak_mb, final_rss["backend_group_mb"])
        final_growth = final_heap["used"] - baseline_heap["used"]
        max_growth = max([0] + [sample["heap_growth_bytes"] for sample in samples] + [final_growth])
        if int(final_lifecycle.get("activeRenderLoops") or 0) != 0:
            raise RuntimeError(f"RAF active after final deactivation: {final_lifecycle}")
        if int(final_lifecycle.get("renderLoopStarts") or 0) != int(final_lifecycle.get("renderLoopStops") or 0):
            raise RuntimeError(f"render loop starts/stops unbalanced: {final_lifecycle}")
        if int(final_lifecycle.get("audioStarts") or 0) != int(final_lifecycle.get("audioStops") or 0):
            raise RuntimeError(f"audio starts/stops unbalanced: {final_lifecycle}")
        if int(final_lifecycle.get("activeBlobUrls") or 0) > 8:
            raise RuntimeError(f"active blob URLs unbounded at end: {final_lifecycle}")
        if final_lifecycle.get("blobUrlsCreated", 0) > 12:
            raise RuntimeError(f"switching recreated blob URLs instead of reusing leases: {final_lifecycle}")
        if max_growth > 64 * 1024 * 1024 or final_growth > 48 * 1024 * 1024:
            raise RuntimeError(f"post-GC heap growth exceeded conservative bound: max={max_growth}, final={final_growth}")
        if driver.errors:
            raise RuntimeError("browser errors: " + " | ".join(driver.errors[:8]))

        report = {
            "schema_version": 1,
            "machine": {
                "platform": platform.platform(),
                "architecture": platform.machine(),
                "hardware_model": sysctl_value("hw.model"),
                "cpu": sysctl_value("machdep.cpu.brand_string"),
                "unified_memory_bytes": int(sysctl_value("hw.memsize") or 0),
            },
            "viewport": baseline_viewport,
            "tab_count": len(names),
            "switch_count": len(order),
            "switch_latency_ms": {
                "average": round(sum(switch_latencies_ms) / max(1, len(switch_latencies_ms)), 2),
                "max": max(switch_latencies_ms) if switch_latencies_ms else 0.0,
                "samples": switch_latencies_ms,
            },
            "baseline_heap": baseline_heap,
            "final_heap": final_heap,
            "final_growth_bytes": final_growth,
            "max_growth_bytes": max_growth,
            "baseline_rss": baseline_rss,
            "final_rss": final_rss,
            "chrome_group_rss_peak_mb": chrome_rss_peak_mb,
            "backend_group_rss_peak_mb": backend_rss_peak_mb,
            "samples": samples,
            "baseline_lifecycle": baseline_lifecycle,
            "final_lifecycle": final_lifecycle,
            "limits": {"max_final_growth_bytes": 48 * 1024 * 1024, "max_any_growth_bytes": 64 * 1024 * 1024},
            "gpu_memory_measurement": "unavailable_to_chrome_browser_sandbox",
            "browser_errors": driver.errors,
            "note": "Apple Silicon uses unified memory. Chrome JS heap and process-group RSS are measured; per-process GPU allocation is not exposed to the browser sandbox and RSS may include shared pages.",
        }
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        report_path = OUT_DIR / "memory_probe.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("MEMORY_PROBE_OK", json.dumps({
            "report": str(report_path),
            "tabs": len(names),
            "switches": len(order),
            "baseline_heap_used": baseline_heap["used"],
            "final_heap_used": final_heap["used"],
            "final_growth_bytes": final_growth,
            "max_growth_bytes": max_growth,
            "final_lifecycle": final_lifecycle,
        }, ensure_ascii=False))
        return 0
    finally:
        if driver:
            driver.close()
        kill_group(chrome_proc)
        kill_group(vite)
        kill_group(backend)
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
