"""DUAL-MCP-01 GUI-side preview listener (runs inside a Blender GUI session).

The listener is a ``bpy.app.timers`` callback installed in the GUI process
(typically via MCP ``exec`` after ``session launch headless=false``).  It polls
an inbox directory at a low frequency, validates versioned snapshot manifests
(``preview_bridge`` format), appends the newest valid snapshot's objects into a
dedicated read-only-by-convention scene ``PREVIEW_SCENE`` and writes status /
loaded receipts to an outbox directory.

It never saves into the inbox or overrides an authoritative source .blend.
"""
from __future__ import annotations

import json
import math
import sys
import time
import traceback
from pathlib import Path

import bpy

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import preview_bridge as pb  # noqa: E402

STATUS_SCHEMA = "dual-mcp-preview-status-v1"
LOADED_SCHEMA = "dual-mcp-preview-loaded-v1"


def _ensure_preview_scene(scene_name: str):
    scene = bpy.data.scenes.get(scene_name)
    if scene is None:
        scene = bpy.data.scenes.new(scene_name)
    if scene.world is None:
        world = bpy.data.worlds.get("PREVIEW_WORLD")
        if world is None:
            world = bpy.data.worlds.new("PREVIEW_WORLD")
        try:
            world.use_nodes = True
            bg = world.node_tree.nodes.get("Background") if world.node_tree else None
            if bg is not None:
                bg.inputs[0].default_value = (0.045, 0.055, 0.065, 1.0)
                bg.inputs[1].default_value = 0.6
        except Exception:
            pass
        scene.world = world
    try:
        scene.render.engine = "BLENDER_EEVEE"
        scene.render.resolution_x = 640
        scene.render.resolution_y = 640
        scene.render.image_settings.file_format = "PNG"
    except Exception:
        pass
    return scene


def _find_view3d(window):
    screen = window.screen
    area = next((a for a in screen.areas if a.type == "VIEW_3D"), None)
    region = next((r for r in area.regions if r.type == "WINDOW"), None) if area is not None else None
    return screen, area, region


def _set_preview_view(area, preview_center_z: float = 0.9):
    try:
        rv = area.spaces.active.region_3d
        rv.view_rotation = __import__("mathutils").Euler((math.radians(62.0), 0.0, math.radians(28.0)), "XYZ").to_quaternion()
        rv.view_location = (0.0, 0.0, preview_center_z)
        rv.view_distance = 5.5
        rv.view_perspective = "PERSP"
    except Exception:
        pass


def start_listener(
    inbox_dir,
    outbox_dir,
    poll_interval: float = 0.75,
    scene_name: str = "PREVIEW_SCENE",
    do_screenshots: bool = True,
):
    """Install the preview listener timer in the current GUI Blender session."""
    inbox = Path(inbox_dir).expanduser().resolve()
    outbox = Path(outbox_dir).expanduser().resolve()
    inbox.mkdir(parents=True, exist_ok=True)
    outbox.mkdir(parents=True, exist_ok=True)

    state = {
        "inbox": str(inbox),
        "outbox": str(outbox),
        "poll_interval_s": float(poll_interval),
        "scene_name": scene_name,
        "start_epoch": round(time.time(), 3),
        "poll_count": 0,
        "last_poll_epoch": None,
        "last_loaded_version": 0,
        "loaded_versions": [],
        "rejected": [],
        "loaded_objects": [],
        "screenshot_paths": [],
        "errors": [],
        "stopped": False,
        "timer_id": None,
    }
    preview_scene = _ensure_preview_scene(scene_name)
    # Keep the current GUI scene visible until the first snapshot actually loads
    # (e.g. the sculpt first-pass scene remains on screen for MCP inspection).

    def write_status():
        payload = {"schema_version": STATUS_SCHEMA, **state}
        pb.atomic_write_json(outbox / "gui_status.json", payload)

    def load_snapshot(manifest: dict):
        blend = inbox / manifest["file"]
        ver = int(manifest["version"])
        # 1) remove previous preview objects
        for name in list(state["loaded_objects"]):
            ob = bpy.data.objects.get(name)
            if ob is not None:
                try:
                    bpy.data.objects.remove(ob, do_unlink=True)
                except Exception:
                    pass
        state["loaded_objects"] = []
        # 2) append snapshot objects (copy; never linked back to source file)
        with bpy.data.libraries.load(str(blend), link=False) as (data_from, data_to):
            data_to.objects = list(data_from.objects)
        loaded = [ob for ob in data_to.objects if ob is not None]
        # 3) link into dedicated preview scene
        for ob in loaded:
            try:
                if not ob.users_collection:
                    preview_scene.collection.objects.link(ob)
                else:
                    # appended objects can land in their original collections; re-link to preview scene collection too
                    try:
                        preview_scene.collection.objects.link(ob)
                    except RuntimeError:
                        pass
            except Exception:
                state["errors"].append(f"link:{ob.name}")
        state["loaded_objects"] = [ob.name for ob in loaded]
        cam = next((o for o in loaded if o.type == "CAMERA"), None)
        if cam is not None:
            preview_scene.camera = cam
        # 4) drop orphan datablocks left behind by the previous snapshot
        try:
            if hasattr(bpy.data, "orphans_purge"):
                bpy.data.orphans_purge(do_recursive=True)
        except Exception:
            pass
        # 5) show preview scene in the GUI window and position view
        win = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
        screen = area = region = None
        if win is not None:
            try:
                win.scene = preview_scene
            except Exception:
                pass
            screen, area, region = _find_view3d(win)
            if area is not None:
                _set_preview_view(area)
                area.tag_redraw()
        try:
            bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)
        except Exception:
            pass
        # 6) optional GUI window screenshot (proves what the desktop shows)
        shot_path = None
        if do_screenshots and win is not None and screen is not None and area is not None and region is not None:
            shot_path = outbox / f"preview_v{ver:04d}.png"
            try:
                with bpy.context.temp_override(window=win, screen=screen, area=area, region=region):
                    bpy.ops.screen.screenshot(filepath=str(shot_path), check_existing=False)
                if shot_path.is_file() and shot_path.stat().st_size > 0:
                    state["screenshot_paths"].append(str(shot_path))
                else:
                    shot_path = None
            except Exception as exc:
                state["errors"].append(f"screenshot:{type(exc).__name__}:{exc}")
                shot_path = None
        return loaded, (str(shot_path) if shot_path else None)

    def poll():
        if state.get("stopped"):
            return None
        state["poll_count"] += 1
        state["last_poll_epoch"] = round(time.time(), 3)
        try:
            entries = pb.list_manifests(inbox)
            candidates = []
            for ver, mpath in entries:
                if ver <= state["last_loaded_version"]:
                    continue
                ok, man, reason = pb.validate_manifest(inbox, mpath)
                if ok and man is not None:
                    candidates.append((ver, man))
                else:
                    rec = {"version": ver, "path": mpath.name, "reason": reason, "at": round(time.time(), 3)}
                    if not any(r.get("version") == ver and r.get("path") == mpath.name and r.get("reason") == reason for r in state["rejected"]):
                        state["rejected"].append(rec)
            if candidates:
                candidates.sort(key=lambda item: item[0])
                ver, man = candidates[-1]
                t0 = time.perf_counter()
                try:
                    loaded, shot = load_snapshot(man)
                    elapsed = round(time.perf_counter() - t0, 3)
                    state["last_loaded_version"] = ver
                    record = {
                        "version": ver,
                        "label": man.get("label"),
                        "sha256": man.get("sha256"),
                        "objects": len(loaded),
                        "object_names": [o.name for o in loaded],
                        "load_seconds": elapsed,
                        "screenshot": shot,
                        "at": round(time.time(), 3),
                    }
                    state["loaded_versions"].append(record)
                    pb.atomic_write_json(outbox / f"gui_loaded_v{ver:04d}.json", {"schema_version": LOADED_SCHEMA, **record})
                except Exception as exc:
                    rec = {"version": ver, "path": f"v{ver:04d}.json", "reason": f"load_error:{type(exc).__name__}:{exc}", "at": round(time.time(), 3)}
                    state["rejected"].append(rec)
                    state["errors"].append(traceback.format_exc()[-400:])
        except Exception as exc:
            state["errors"].append(f"poll_error:{type(exc).__name__}:{exc}")
        write_status()
        return float(poll_interval)

    state["timer_id"] = "dual_mcp_preview_listener"
    bpy.app.timers.register(poll, first_interval=0.2, persistent=True)

    def stop_listener():
        state["stopped"] = True
        try:
            if bpy.app.timers.is_registered(poll):
                bpy.app.timers.unregister(poll)
        except Exception:
            pass
        write_status()

    bpy.app.driver_namespace["dual_mcp_preview_listener_state"] = state
    bpy.app.driver_namespace["dual_mcp_preview_listener_stop"] = stop_listener
    write_status()
    return state
