#!/usr/bin/env python3
"""DUAL-MCP-01 GUI preview session bootstrap (run inside Blender GUI, not headless).

Typical launch (bridge bootstrap + this script):

  HOME=<isolated> BLENDER_USER_CONFIG=<isolated> BLENDER_USER_SCRIPTS=<isolated> \
  BLENDER_USER_EXTENSIONS=<isolated> BMCP_TCP_LISTEN=127.0.0.1:19876 \
  /Applications/Blender.app/Contents/MacOS/Blender --factory-startup \
    --python-expr "import sys; sys.path.insert(0, '<bridge_dir>'); __import__('bmcp_bridge').start()" \
    --python tools/art_pipeline/live_preview/gui_preview_session.py -- \
    --inbox <smoke>/preview_bridge/inbox --outbox <smoke>/preview_bridge/outbox \
    [--sculpt-first-pass <strokes.json> <first_pass_result.json> <first_pass.blend>]

The script registers a timer once the GUI event loop exists, optionally runs a
deterministic GUI Sculpt first pass, then starts the read-only preview listener
(``gui_listener.start_listener``) and writes ``gui_session_info.json`` to the
outbox.  It never writes to the inbox or any authoritative source .blend.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gui_listener  # noqa: E402
import preview_bridge as pb  # noqa: E402
import sculpt_replay  # noqa: E402


def _parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", required=True)
    ap.add_argument("--outbox", required=True)
    ap.add_argument("--poll-interval", type=float, default=0.75)
    ap.add_argument("--scene-name", default="PREVIEW_SCENE")
    ap.add_argument("--sculpt-first-pass", nargs=3, metavar=("SPEC", "RESULT_JSON", "OUT_BLEND"))
    return ap.parse_args(argv)


ARGS = _parse_args()
OUTBOX = Path(ARGS.outbox).expanduser().resolve()
OUTBOX.mkdir(parents=True, exist_ok=True)
INFO_PATH = OUTBOX / "gui_session_info.json"


def _start():
    info = {
        "schema_version": "dual-mcp-gui-session-v1",
        "pid": os.getpid(),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "background": bool(bpy.app.background),
        "blender_version": bpy.app.version_string,
        "workspace": str(HERE),
        "bridge_tcp_env": os.environ.get("BMCP_TCP_LISTEN", ""),
    }
    wins = list(bpy.context.window_manager.windows)
    if wins:
        w = wins[0]
        info["window"] = {
            "width": w.width,
            "height": w.height,
            "screen": w.screen.name if w.screen else None,
            "areas": [a.type for a in w.screen.areas] if w.screen else [],
        }
    try:
        if ARGS.sculpt_first_pass:
            spec_path, result_path, blend_path = ARGS.sculpt_first_pass
            spec = json.loads(Path(spec_path).expanduser().read_text(encoding="utf-8"))
            t0 = time.time()
            res = sculpt_replay.run_sculpt_session(spec, result_path=str(Path(result_path).expanduser()), blend_path=str(Path(blend_path).expanduser()))
            info["sculpt_first_pass"] = {
                "elapsed_s": round(time.time() - t0, 3),
                "result_path": str(Path(result_path).expanduser()),
                "blend_path": str(Path(blend_path).expanduser()),
                "background": res.get("background"),
                "gui_area": (res.get("gui_context") or {}).get("area"),
                "vertex_count": res.get("vertex_count"),
                "triangle_count": res.get("triangle_count"),
                "final_vertex_digest_sha256": res.get("final_vertex_digest_sha256"),
                "total_moved_verts": res.get("total_moved_verts"),
                "errors": res.get("errors"),
                "fatal": res.get("fatal"),
                "strokes": [{"id": s.get("id"), "brush": s.get("brush"), "direction": s.get("direction"), "size_px": s.get("size_px"), "strength": s.get("strength"), "repeat": s.get("repeat"), "delta": s.get("delta"), "operator_result": s.get("operator_result")} for s in res.get("strokes", [])],
            }
        state = gui_listener.start_listener(
            ARGS.inbox,
            ARGS.outbox,
            poll_interval=ARGS.poll_interval,
            scene_name=ARGS.scene_name,
            do_screenshots=True,
        )
        info["listener"] = {"poll_interval_s": ARGS.poll_interval, "scene_name": ARGS.scene_name, "started": True, "state_keys": sorted(state.keys())}
    except Exception:
        info["error"] = traceback.format_exc()
    pb.atomic_write_json(INFO_PATH, info)
    print("DUAL_MCP_GUI_SESSION_READY", json.dumps({k: info.get(k) for k in ["pid", "background", "window", "sculpt_first_pass", "listener", "error"]}, ensure_ascii=False, default=str), flush=True)
    return None


bpy.app.timers.register(_start, first_interval=1.0)
