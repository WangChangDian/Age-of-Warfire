#!/usr/bin/env python3
"""DUAL-MCP-01 GUI sculpt stroke recorder / replayer.

The same text stroke spec (JSON) is executed twice:
  * first pass: inside a visible Blender GUI Sculpt context (optionally attached to MCP);
  * replay: in a brand-new visible Blender GUI process without MCP.

Standalone usage (GUI Blender, no MCP required):
  /Applications/Blender.app/Contents/MacOS/Blender --factory-startup \
      --python tools/art_pipeline/live_preview/sculpt_replay.py -- \
      strokes.json result.json out.blend [--render out.png]

In-process usage (e.g. from an MCP `exec` timer callback):
  import sculpt_replay
  sculpt_replay.run_sculpt_session(spec)  # returns result dict, stores JSON in bpy.app.driver_namespace

The spec format (``dual-mcp-sculpt-strokes-v1``) records brush name, direction,
strength, size (as a ratio of the projected sphere radius) and the stroke point
sequence (as ratios of the projected sphere radius), so the same world-space
strokes can be reproduced regardless of window pixel size.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
import time
import traceback
from pathlib import Path

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Euler, Vector

SPEC_SCHEMA = "dual-mcp-sculpt-strokes-v1"
RESULT_SCHEMA = "dual-mcp-sculpt-result-v1"


def _find_gui_context():
    windows = list(bpy.context.window_manager.windows)
    if not windows:
        raise RuntimeError("no GUI window available (Blender must run in GUI mode, not --background)")
    win = windows[0]
    screen = win.screen
    area = next((a for a in screen.areas if a.type == "VIEW_3D"), None)
    if area is None:
        raise RuntimeError(f"no VIEW_3D area in GUI screen (areas={[a.type for a in screen.areas]})")
    region = next((r for r in area.regions if r.type == "WINDOW"), None)
    if region is None:
        raise RuntimeError("no WINDOW region in VIEW_3D area")
    return win, screen, area, region


def _clear_scene_objects():
    for ob in list(bpy.data.objects):
        try:
            bpy.data.objects.remove(ob, do_unlink=True)
        except Exception:
            pass


def _create_test_mesh(mesh_spec: dict):
    kind = mesh_spec.get("kind", "uv_sphere")
    name = mesh_spec.get("name", "SculptBase")
    radius = float(mesh_spec.get("radius", 1.0))
    bm = bmesh.new()
    if kind == "uv_sphere":
        bmesh.ops.create_uvsphere(
            bm,
            u_segments=int(mesh_spec.get("u_segments", 64)),
            v_segments=int(mesh_spec.get("v_segments", 32)),
            radius=radius,
        )
    elif kind == "ico_sphere":
        bmesh.ops.create_icosphere(bm, subdivisions=int(mesh_spec.get("subdivisions", 4)), radius=radius)
    else:
        raise ValueError(f"unsupported mesh kind: {kind}")
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    return obj, radius


def _vertex_snapshot(obj):
    return [v.co.copy() for v in obj.data.vertices]


def _diff_vertices(before, after):
    moved = 0
    max_d = 0.0
    total = 0.0
    for a, b in zip(before, after):
        d = (b - a).length
        if d > 1e-7:
            moved += 1
            total += d
        if d > max_d:
            max_d = d
    return {
        "moved_verts": moved,
        "max_disp": round(max_d, 7),
        "mean_moved_disp": round(total / moved, 7) if moved else 0.0,
    }


def _vertex_digest(vertices):
    rounded = [[round(c, 6) for c in v] for v in vertices]
    blob = json.dumps(rounded, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest(), rounded


def _set_front_ortho_view(area, view_spec: dict):
    rv = area.spaces.active.region_3d
    deg = view_spec.get("front_rotation_euler_deg", [90.0, 0.0, 0.0])
    rv.view_rotation = Euler((math.radians(deg[0]), math.radians(deg[1]), math.radians(deg[2])), "XYZ").to_quaternion()
    rv.view_location = (0.0, 0.0, 0.0)
    rv.view_distance = float(view_spec.get("view_distance", 2.5))
    rv.view_perspective = "ORTHO"
    try:
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)
    except Exception:
        pass


def run_sculpt_session(spec: dict, *, result_path: str | None = None, blend_path: str | None = None) -> dict:
    """Execute one sculpt session in the current GUI Blender process."""
    t_total = time.perf_counter()
    win, screen, area, region = _find_gui_context()
    mesh_spec = dict(spec.get("mesh", {}))
    view_spec = dict(spec.get("view", {}))
    brush_name = spec.get("brush", "Draw")
    strokes = list(spec.get("strokes", []))
    result: dict = {
        "schema_version": RESULT_SCHEMA,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "blender_version": bpy.app.version_string,
        "background": bool(bpy.app.background),
        "gui_context": {
            "area_types": [a.type for a in screen.areas],
            "area": area.type,
            "region": region.type,
            "area_size": [area.width, area.height],
            "region_size": [region.width, region.height],
        },
        "brush": brush_name,
        "strokes": [],
        "errors": [],
    }
    override = {"window": win, "screen": screen, "area": area, "region": region}
    try:
        _clear_scene_objects()
        obj, radius = _create_test_mesh(mesh_spec)
        _set_front_ortho_view(area, view_spec)
        bpy.context.view_layer.update()
        rv = area.spaces.active.region_3d
        c2 = location_3d_to_region_2d(region, rv, Vector((0.0, 0.0, 0.0)))
        px2 = location_3d_to_region_2d(region, rv, Vector((radius * 0.5, 0.0, 0.0)))
        pz2 = location_3d_to_region_2d(region, rv, Vector((0.0, 0.0, radius * 0.5)))
        if c2 is None or px2 is None or pz2 is None:
            raise RuntimeError("projection failed (region_2d is None)")
        px_per_world = ((px2.x - c2.x) ** 2 + (px2.y - c2.y) ** 2) ** 0.5 / (radius * 0.5)
        radius_px = max(20.0, px_per_world * radius)
        result["projection"] = {
            "center_px": [round(c2.x, 2), round(c2.y, 2)],
            "px_per_world": round(px_per_world, 3),
            "radius_px": round(radius_px, 2),
            "view_distance": float(rv.view_distance),
            "view_perspective": rv.view_perspective,
        }
        # enter GUI sculpt mode
        with bpy.context.temp_override(**override):
            r_mode = bpy.ops.object.mode_set(mode="SCULPT")
        result["mode_set"] = list(r_mode)
        result["mode_after_set"] = bpy.context.mode
        st = bpy.context.tool_settings.sculpt
        brush = st.brush
        if brush is None:
            raise RuntimeError("no active sculpt brush")
        if brush_name and brush.name != brush_name:
            result["errors"].append(f"active_brush={brush.name} expected={brush_name} (continuing with active brush)")
        try:
            st.use_symmetry_x = False
            st.use_symmetry_y = False
            st.use_symmetry_z = False
        except Exception:
            pass
        result["active_brush"] = brush.name
        result["symmetry"] = [bool(getattr(st, "use_symmetry_x", False)), bool(getattr(st, "use_symmetry_y", False)), bool(getattr(st, "use_symmetry_z", False))]
        before = _vertex_snapshot(obj)
        initial_digest, initial_verts = _vertex_digest(before)
        result["initial_vertex_digest_sha256"] = initial_digest
        result["vertex_count"] = len(obj.data.vertices)
        result["triangle_count"] = sum(len(p.vertices) - 2 for p in obj.data.polygons)
        for idx, stroke in enumerate(strokes):
            direction = stroke.get("direction", "ADD")
            size_px = max(8, int(round(float(stroke.get("size_ratio_of_radius", 0.4)) * radius_px)))
            strength = float(stroke.get("strength", 0.8))
            pressure = float(stroke.get("pressure", 1.0))
            repeat = max(1, int(stroke.get("repeat", 1)))
            try:
                brush.direction = direction
            except Exception as exc:
                result["errors"].append(f"direction:{exc}")
            brush.size = int(size_px)
            brush.strength = float(strength)
            pts = []
            for p in stroke.get("points", []):
                x = c2.x + float(p.get("x_ratio_of_radius", 0.0)) * radius_px
                y = c2.y + float(p.get("y_ratio_of_radius", 0.0)) * radius_px
                pts.append((x, y))
            stroke_elems = []
            for i, (x, y) in enumerate(pts):
                stroke_elems.append({
                    "name": "",
                    "location": (0.0, 0.0, 0.0),
                    "mouse": (float(x), float(y)),
                    "mouse_event": (float(x), float(y)),
                    "pressure": pressure,
                    "size": float(size_px),
                    "x_tilt": 0.0,
                    "y_tilt": 0.0,
                    "time": float(i) * 0.05,
                    "is_start": i == 0,
                })
            t0 = time.perf_counter()
            try:
                r = ()
                for _ in range(repeat):
                    with bpy.context.temp_override(**override):
                        r = bpy.ops.sculpt.brush_stroke(stroke=stroke_elems, override_location=True)
                after = _vertex_snapshot(obj)
                delta = _diff_vertices(before, after)
                result["strokes"].append({
                    "index": idx,
                    "id": stroke.get("id", f"stroke_{idx}"),
                    "brush": brush.name,
                    "direction": direction,
                    "size_ratio_of_radius": float(stroke.get("size_ratio_of_radius", 0.4)),
                    "size_px": size_px,
                    "strength": strength,
                    "pressure": pressure,
                    "repeat": repeat,
                    "point_count": len(pts),
                    "points_ratio_of_radius": [{"x": p.get("x_ratio_of_radius"), "y": p.get("y_ratio_of_radius")} for p in stroke.get("points", [])],
                    "points_px": [[round(x, 2), round(y, 2)] for x, y in pts],
                    "operator_result": list(r),
                    "elapsed_s": round(time.perf_counter() - t0, 4),
                    "delta": delta,
                })
                before = after
            except Exception as exc:
                result["strokes"].append({"index": idx, "id": stroke.get("id", f"stroke_{idx}"), "error": f"{type(exc).__name__}:{exc}", "tb": traceback.format_exc()[-500:]})
                result["errors"].append(f"stroke_{idx}:{exc}")
        bpy.context.view_layer.update()
        final_verts = _vertex_snapshot(obj)
        final_digest, final_rounded = _vertex_digest(final_verts)
        result["final_vertex_digest_sha256"] = final_digest
        result["vertices_rounded6"] = final_rounded
        result["final_bbox"] = [[round(c, 6) for c in Vector(corner)] for corner in (obj.bound_box[0], obj.bound_box[6])]
        if bpy.context.mode == "SCULPT":
            with bpy.context.temp_override(**override):
                bpy.ops.object.mode_set(mode="OBJECT")
        result["mode_after_finish"] = bpy.context.mode
        result["total_steps"] = len(strokes)
        result["total_moved_verts"] = sum(s.get("delta", {}).get("moved_verts", 0) for s in result["strokes"])
        # save sculpt result blend (not an authoritative source file)
        out_blend = blend_path or (spec.get("outputs") or {}).get("blend_path")
        if out_blend:
            Path(out_blend).expanduser().parent.mkdir(parents=True, exist_ok=True)
            bpy.ops.wm.save_as_mainfile(filepath=str(Path(out_blend).expanduser()), check_existing=False)
            result["saved_blend"] = str(out_blend)
            result["saved_blend_sha256"] = hashlib.sha256(Path(out_blend).expanduser().read_bytes()).hexdigest()
            result["saved_blend_bytes"] = Path(out_blend).expanduser().stat().st_size
    except Exception as exc:
        result["fatal"] = traceback.format_exc()
        result["errors"].append(f"fatal:{type(exc).__name__}:{exc}")
    result["elapsed_s"] = round(time.perf_counter() - t_total, 3)
    # persist JSON if a path was supplied; always publish in driver namespace for MCP retrieval
    try:
        bpy.app.driver_namespace["dual_mcp_sculpt_result"] = json.dumps(result, ensure_ascii=False)
    except Exception:
        pass
    try:
        if result_path:
            Path(result_path).expanduser().write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:
        result["errors"].append(f"result_write:{type(exc).__name__}:{exc}")
    return result


# ----------------------------------------------------------------------------
# Standalone GUI entry point: runs via timer once the GUI event loop exists.
# ----------------------------------------------------------------------------
def _standalone() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) < 3:
        print("usage: Blender --factory-startup --python sculpt_replay.py -- strokes.json result.json out.blend [--render out.png]", file=sys.stderr)
        return 2
    spec_path, result_path, blend_path = (Path(a) for a in argv[:3])
    render_path = None
    if "--render" in argv:
        render_path = Path(argv[argv.index("--render") + 1])
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    def _run():
        try:
            result = run_sculpt_session(spec, result_path=str(result_path), blend_path=str(blend_path))
            if render_path is not None and not result.get("fatal"):
                try:
                    # simple deterministic clay render of the sculpt result (camera + sun/area light)
                    scene = bpy.context.scene
                    scene.render.engine = "BLENDER_EEVEE"
                    scene.render.resolution_x = 640
                    scene.render.resolution_y = 640
                    scene.render.image_settings.file_format = "PNG"
                    scene.render.film_transparent = False
                    scene.render.filepath = str(render_path)
                    if scene.world is None:
                        world = bpy.data.worlds.new("SculptReviewWorld")
                        scene.world = world
                    scene.world.use_nodes = True
                    bg = scene.world.node_tree.nodes.get("Background")
                    if bg is not None:
                        bg.inputs[0].default_value = (0.045, 0.055, 0.065, 1.0)
                        bg.inputs[1].default_value = 0.7
                    cam_data = bpy.data.cameras.new("SculptReviewCam")
                    cam_data.type = "ORTHO"
                    cam_data.ortho_scale = 2.6
                    cam = bpy.data.objects.new("SculptReviewCam", cam_data)
                    scene.collection.objects.link(cam)
                    cam.location = (2.0, -5.0, 1.6)
                    cam.rotation_euler = (Vector((0, 0, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
                    scene.camera = cam
                    for name, loc, energy, color in (("Key", (-3, -4, 5), 3.0, (1.0, 0.86, 0.7)), ("Fill", (4, -2, 2), 1.1, (0.65, 0.8, 1.0))):
                        ld = bpy.data.lights.new(name, "AREA")
                        ld.energy = energy * 120
                        ld.color = color
                        ld.size = 4.0
                        lo = bpy.data.objects.new(name, ld)
                        scene.collection.objects.link(lo)
                        lo.location = loc
                        lo.rotation_euler = (Vector((0, 0, 0)) - lo.location).to_track_quat("-Z", "Y").to_euler()
                    # neutral clay override so geometry reads clearly
                    clay = bpy.data.materials.new("SculptReviewClay")
                    clay.use_nodes = True
                    bsdf = clay.node_tree.nodes.get("Principled BSDF")
                    if bsdf is not None:
                        bsdf.inputs["Base Color"].default_value = (0.46, 0.44, 0.41, 1.0)
                        bsdf.inputs["Roughness"].default_value = 0.62
                    for ob in list(scene.objects):
                        if ob.type == "MESH":
                            ob.data.materials.clear()
                            ob.data.materials.append(clay)
                    bpy.ops.render.render(write_still=True)
                    result["render_path"] = str(render_path)
                    print("SCULPT_RENDERED", render_path, flush=True)
                except Exception:
                    print("SCULPT_RENDER_ERROR", traceback.format_exc()[-800:], flush=True)
            print("SCULPT_REPLAY_RESULT:" + json.dumps({k: result.get(k) for k in ["schema_version", "background", "gui_context", "active_brush", "vertex_count", "triangle_count", "final_vertex_digest_sha256", "final_bbox", "total_steps", "total_moved_verts", "elapsed_s", "errors", "fatal"]}, ensure_ascii=False), flush=True)
        except Exception:
            traceback.print_exc()
            try:
                result_path.write_text(json.dumps({"fatal": traceback.format_exc()}, indent=2), encoding="utf-8")
            except Exception:
                pass
        finally:
            def _quit():
                try:
                    bpy.ops.wm.quit_blender()
                except Exception:
                    pass
                return None
            bpy.app.timers.register(_quit, first_interval=0.8)
        return None

    bpy.app.timers.register(_run, first_interval=1.0)
    return 0


if __name__ == "__main__":
    # NOTE: do not raise SystemExit here: inside GUI Blender it terminates the process before timers run.
    exit_code = _standalone()
