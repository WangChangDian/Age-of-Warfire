#!/usr/bin/env python3
"""Local performance probe for Warfire Asset Studio (free local tools only)."""
from __future__ import annotations

import json
import os
import platform
import signal
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

APP = Path(__file__).resolve().parents[1]
REPO = APP.parents[1]
TOKEN = "was-perf-token"
PORT = 8793


def request(method: str, path: str, body: bytes | None = None, content_type: str | None = None) -> Any:
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=body, method=method)
    req.add_header("Authorization", f"Bearer {TOKEN}")
    if content_type:
        req.add_header("Content-Type", content_type)
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
        if resp.headers.get_content_type() == "application/json":
            return json.loads(data.decode("utf-8"))
        return data


def wait_job(job_id: str, timeout: float = 180.0) -> tuple[dict, float]:
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        job = request("GET", f"/api/jobs/{job_id}")
        if job["state"] in {"passed", "failed", "interrupted", "cancelled"}:
            return job, time.monotonic() - started
        time.sleep(0.15)
    raise TimeoutError(job_id)


def rss_mb(pid: int) -> float:
    try:
        out = subprocess.check_output(["ps", "-o", "rss=", "-p", str(pid)], text=True).strip()
        return round(int(out) / 1024.0, 1) if out else 0.0
    except Exception:
        return 0.0


def kill_group(proc: subprocess.Popen | None) -> None:
    if not proc or proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=5)
    except Exception:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            pass


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="was_perf_"))
    workspace = tmp / "workspace"
    env = os.environ.copy()
    env.update({"WAS_PORT": str(PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace), "WAS_ALLOWED_ORIGINS": "http://127.0.0.1:1420"})
    backend: subprocess.Popen | None = None
    peak = [0.0]
    stop = [False]
    try:
        t0 = time.monotonic()
        backend = subprocess.Popen([str(APP / "scripts" / "run_backend.sh")], cwd=str(APP), env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        def sampler() -> None:
            while not stop[0]:
                peak[0] = max(peak[0], rss_mb(backend.pid))
                time.sleep(0.08)
        thread = threading.Thread(target=sampler, daemon=True); thread.start()
        while True:
            try:
                request("GET", "/api/health")
                break
            except Exception:
                if time.monotonic() - t0 > 25:
                    raise RuntimeError("backend startup timeout")
                time.sleep(0.08)
        startup_s = time.monotonic() - t0
        result: dict[str, Any] = {
            "machine": {"model": "Apple M5", "platform": platform.platform(), "memory": "24 GB", "python": platform.python_version()},
            "backend_startup_seconds": round(startup_s, 3),
            "timings": {},
        }
        mannequin = (REPO / "WarfireAssetStudio/examples/mannequin_static.glb").read_bytes()
        t = time.monotonic()
        imported = request("POST", "/api/assets/import?filename=mannequin_static.glb&name=Perf%20Mannequin&kind=humanoid", mannequin, "model/gltf-binary")
        result["timings"]["import_inspect_seconds"] = round(time.monotonic() - t, 3)
        asset_id = imported["asset"]["id"]
        rig_job = request("POST", "/api/jobs", json.dumps({"type": "rig", "asset_id": asset_id, "params": {"template_id": "standard_humanoid_18", "auto_ground": True}}).encode(), "application/json")
        rig_done, rig_s = wait_job(rig_job["id"], 120)
        result["timings"]["rig_blender_godot_seconds"] = round(rig_s, 3)
        result["rig_state"] = rig_done["state"]
        action_job = request("POST", "/api/jobs", json.dumps({"type": "actions", "asset_id": asset_id, "params": {"actions": ["idle", "attack"], "action_policy": "only_missing"}}).encode(), "application/json")
        action_done, action_s = wait_job(action_job["id"], 120)
        result["timings"]["actions_blender_godot_seconds"] = round(action_s, 3)
        result["actions_state"] = action_done["state"]
        version = request("GET", f"/api/assets/{asset_id}")["latest_version"]
        # 96-frame dynamic dual-output render at 64px for repeatable CI measurement.
        render = request("POST", f"/api/assets/{asset_id}/renders", json.dumps({
            "source_version": version, "action": "idle", "fps": 12, "frame_size": 64, "supersample": 1,
            "loop": True, "mask_mode": "z_band", "samples": 4,
        }).encode(), "application/json")
        render_done, render_s = wait_job(render["job"]["id"], 180)
        result["timings"]["render_8dir_12frames_64px_seconds"] = round(render_s, 3)
        result["render_state"] = render_done["state"]
        result["render_profile"] = {"frames": 96, "beauty_plus_mask_files": 192, "frame_size": 64, "directions": 8}
        # P5 two-seat chariot composition.
        catalog = request("POST", "/api/mounts/bootstrap-fixtures", b"{}", "application/json")
        chariot = next(m for m in catalog["mounts"] if m["mount_type"] == "chariot")
        rider = catalog["riders"][0]
        combo = request("POST", "/api/mounts/combinations", json.dumps({
            "name": "Perf Chariot", "mount_asset_id": chariot["asset_id"],
            "riders": [
                {"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
                {"seat_id": "seat_1", "asset_id": rider["asset_id"], "action": "elbow_test", "pose": "standing_chariot"},
            ],
        }).encode(), "application/json")
        compose = request("POST", f"/api/mounts/combinations/{combo['id']}/compose", b"{}", "application/json")
        compose_done, compose_s = wait_job(compose["job"]["id"], 120)
        result["timings"]["chariot_two_rider_compose_seconds"] = round(compose_s, 3)
        result["compose_state"] = compose_done["state"]
        stop[0] = True; thread.join(timeout=1)
        result["backend_peak_rss_mb"] = peak[0]
        result["workspace_temp"] = str(workspace)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        out = REPO / "build" / "warfire_asset_studio_performance.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    finally:
        stop[0] = True
        kill_group(backend)


if __name__ == "__main__":
    raise SystemExit(main())
