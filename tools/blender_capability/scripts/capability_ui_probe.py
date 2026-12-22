#!/usr/bin/env python3
"""BLD-CAP-01 UI-side attempt probe (run inside an interactive Blender GUI window).

Usage:
  BLENDER_USER_CONFIG=... BLENDER_USER_SCRIPTS=... Blender --factory-startup \
      --python capability_ui_probe.py -- <sculpt|gui_inject> <result_json> <evidence_dir>

The script runs from a timer after the window/event loop exists, records whether
GUI context is available, tries the requested operation, writes a JSON result,
and schedules Blender to quit.  Calling code must still use a process timeout.
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path

import bpy

ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
MODE = ARGS[0] if ARGS else "gui_inject"
RESULT_PATH = Path(ARGS[1]).resolve() if len(ARGS) > 1 else Path("/tmp/ui_probe_result.json")
EVIDENCE_DIR = Path(ARGS[2]).resolve() if len(ARGS) > 2 else Path("/tmp")
OUT = EVIDENCE_DIR / "matrix"
OUT.mkdir(parents=True, exist_ok=True)


def find_window_area():
    win = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
    screen = win.screen if win else None
    areas = list(screen.areas) if screen else []
    view3d = next((a for a in areas if a.type == "VIEW_3D"), None)
    area = bpy.context.area or view3d or (areas[0] if areas else None)
    region = None
    if area and area.regions:
        region = next((r for r in area.regions if r.type == "WINDOW"), area.regions[0])
    return win, screen, area, region, [a.type for a in areas]


def do_work():
    t0 = time.time()
    result = {
        "mode": MODE,
        "blender_version": bpy.app.version_string,
        "background": bool(bpy.app.background),
        "steps": [],
        "elapsed_s": None,
    }
    win, screen, area, region, area_types = find_window_area()
    ctx = {
        "has_window": win is not None,
        "has_screen": screen is not None,
        "has_area": area is not None,
        "area_type": area.type if area else None,
        "has_region": region is not None,
        "region_type": region.type if region else None,
        "area_types": area_types,
        "window_event_simulate_available": bool(win and hasattr(win, "event_simulate")),
    }
    result["gui_context"] = ctx

    if MODE == "sculpt":
        try:
            for obj in list(bpy.data.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            mesh = bpy.data.meshes.new("UISculptMesh")
            bm_ops_ok = True
            import bmesh

            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
            bm.to_mesh(mesh)
            bm.free()
            obj = bpy.data.objects.new("UISculptMeshObj", mesh)
            bpy.context.scene.collection.objects.link(obj)
            bpy.context.view_layer.objects.active = obj
            obj.select_set(True)
            mod = obj.modifiers.new("MultiRes", "MULTIRES")
            override_kwargs = {}
            if win is not None:
                override_kwargs["window"] = win
            if screen is not None:
                override_kwargs["screen"] = screen
            if area is not None:
                override_kwargs["area"] = area
            if region is not None:
                override_kwargs["region"] = region
            with bpy.context.temp_override(**override_kwargs):
                r_sub = bpy.ops.object.multires_subdivide(modifier="MultiRes", mode="CATMULL_CLARK")
                r_mode = bpy.ops.object.mode_set(mode="SCULPT")
            mode_after = bpy.context.mode
            brush = getattr(bpy.context.tool_settings.sculpt, "brush", None)
            result["steps"].append({"name": "gui_multires_and_sculpt_mode", "passed": mode_after == "SCULPT", "detail": {"subdivide": list(r_sub), "mode_set": list(r_mode), "mode": mode_after, "brush": brush.name if brush else None}})
            stroke = [{"name": "", "location": (0.0, 0.0, 0.0), "mouse": (0.0, 0.0), "mouse_event": (0.0, 0.0), "x_tilt": 0.0, "y_tilt": 0.0, "size": 30.0, "pressure": 0.5, "time": 0.0, "is_start": True}]
            try:
                with bpy.context.temp_override(**override_kwargs):
                    r_stroke = bpy.ops.sculpt.brush_stroke(stroke=stroke)
                result["steps"].append({"name": "gui_sculpt_brush_stroke", "passed": r_stroke == {"FINISHED"}, "detail": {"operator": list(r_stroke)}})
            except Exception as exc:
                result["steps"].append({"name": "gui_sculpt_brush_stroke", "passed": False, "detail": {"error": repr(exc), "exception_type": type(exc).__name__}})
            try:
                with bpy.context.temp_override(**override_kwargs):
                    bpy.ops.object.mode_set(mode="OBJECT")
            except Exception:
                pass
            try:
                bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "08_sculpt_ui.blend"))
            except Exception:
                pass
        except Exception as exc:
            result["steps"].append({"name": "gui_sculpt_setup", "passed": False, "detail": {"error": repr(exc), "traceback": traceback.format_exc()[-800:]}})
    else:
        result["steps"].append({"name": "gui_script_injection_via_cli_python", "passed": win is not None and screen is not None, "detail": {"note": "this probe itself was injected with Blender --factory-startup --python in GUI mode", **ctx}})
        # Try window-level event simulation API if exposed, plus a no-op operator in GUI context.
        try:
            sim = getattr(win, "event_simulate", None)
            if sim is None:
                result["steps"].append({"name": "gui_event_simulation_api", "passed": False, "detail": {"error": "Window.event_simulate is not exposed"}})
            else:
                sim(type="MOUSEMOVE", value="NOTHING", x=10, y=10)
                result["steps"].append({"name": "gui_event_simulation_api", "passed": True, "detail": {"note": "event_simulate(MOUSEMOVE) accepted"}})
        except Exception as exc:
            result["steps"].append({"name": "gui_event_simulation_api", "passed": False, "detail": {"error": repr(exc)}})
        try:
            with bpy.context.temp_override(window=win, screen=screen, area=area, region=region):
                r = bpy.ops.wm.window_new()
            result["steps"].append({"name": "gui_context_operator_window_new", "passed": r == {"FINISHED"}, "detail": {"operator": list(r), "window_count": len(bpy.context.window_manager.windows)}})
        except Exception as exc:
            result["steps"].append({"name": "gui_context_operator_window_new", "passed": False, "detail": {"error": repr(exc)}})
        try:
            with bpy.context.temp_override(window=win, screen=screen, area=area, region=region):
                r = bpy.ops.poselib.apply_pose_asset()
            result["steps"].append({"name": "gui_poselib_apply_pose_asset_attempt", "passed": r == {"FINISHED"}, "detail": {"operator": list(r)}})
        except Exception as exc:
            result["steps"].append({"name": "gui_poselib_apply_pose_asset_attempt", "passed": False, "detail": {"error": repr(exc)}})
        try:
            r = bpy.ops.asset.library_refresh()
            result["steps"].append({"name": "gui_asset_library_refresh", "passed": r == {"FINISHED"}, "detail": {"operator": list(r)}})
        except Exception as exc:
            result["steps"].append({"name": "gui_asset_library_refresh", "passed": False, "detail": {"error": repr(exc)}})

    result["elapsed_s"] = round(time.time() - t0, 3)
    result["all_steps_passed"] = all(s.get("passed") for s in result["steps"]) if result["steps"] else False
    result["steps_passed"] = sum(1 for s in result["steps"] if s.get("passed"))
    result["steps_total"] = len(result["steps"])
    RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("UI_CAP_RESULT_JSON:" + json.dumps(result, ensure_ascii=False), flush=True)

    def _quit():
        try:
            bpy.ops.wm.quit_blender()
        except Exception:
            pass
        return None

    bpy.app.timers.register(_quit, first_interval=0.8)
    return None


def _start():
    try:
        do_work()
    except Exception:
        traceback.print_exc()
        try:
            RESULT_PATH.write_text(json.dumps({"mode": MODE, "error": traceback.format_exc()}, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    return None


bpy.app.timers.register(_start, first_interval=0.8)
