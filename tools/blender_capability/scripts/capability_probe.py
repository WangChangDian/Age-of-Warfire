#!/usr/bin/env python3
"""BLD-CAP-01 actual Blender 5.3.1 capability probe (run inside Blender --background).

Usage:
  Blender --background --factory-startup --python capability_probe.py -- <item> <evidence_dir>

The script performs the requested capability item with real Blender Python APIs,
writes evidence files under <evidence_dir>/matrix/, and prints one machine-readable
line starting with CAP_RESULT_JSON: at the end.  It never fabricates a pass:
each step records passed=false plus the exception text when the API/context fails.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
import traceback
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
ITEM = int(ARGS[0]) if ARGS else 0
EVIDENCE_DIR = Path(ARGS[1]).resolve() if len(ARGS) > 1 else Path("/tmp")
OUT = EVIDENCE_DIR / "matrix"
OUT.mkdir(parents=True, exist_ok=True)


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def add_camera_light(scene, ortho_scale=6.0, location=(6, 6, 5), light_energy=900.0):
    cam_data = bpy.data.cameras.new("ProbeCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ortho_scale
    cam = bpy.data.objects.new("ProbeCam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = location
    cam.rotation_euler = ((Vector((0, 0, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler())
    scene.camera = cam
    light_data = bpy.data.lights.new("ProbeLight", "AREA")
    light_data.energy = light_energy
    light_data.size = 5.0
    light = bpy.data.objects.new("ProbeLight", light_data)
    scene.collection.objects.link(light)
    light.location = (4, -4, 6)
    light.rotation_euler = ((Vector((0, 0, 0)) - light.location).to_track_quat("-Z", "Y").to_euler())
    return cam, light


def configure_small_render(scene, engine="BLENDER_EEVEE", width=96, height=96, samples=4, transparent=True):
    scene.render.engine = engine
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = transparent
    scene.render.use_file_extension = True
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        pass
    for look in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            scene.view_settings.look = look
            break
        except Exception:
            continue
    if engine == "BLENDER_EEVEE":
        scene.eevee.taa_render_samples = samples
    elif engine == "CYCLES":
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True


def save_blend(name):
    path = OUT / f"{name}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    return str(path)


def new_mesh_object(name, mesh):
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def eval_counts(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    eo = obj.evaluated_get(dg)
    me = eo.to_mesh()
    counts = {"verts": len(me.vertices), "edges": len(me.edges), "polys": len(me.polygons)}
    eo.to_mesh_clear()
    return counts


def mesh_metrics(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.edges.ensure_lookup_table()
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    try:
        volume = float(bm.calc_volume())
    except Exception:
        volume = None
    metrics = {
        "verts": len(bm.verts),
        "edges": len(bm.edges),
        "faces": len(bm.faces),
        "non_manifold_edges": non_manifold,
        "boundary_edges": boundary,
        "volume": round(volume, 6) if volume is not None else None,
    }
    bm.free()
    return metrics


def item_01():
    reset_scene()
    steps = []
    version = bpy.app.version_string
    pyver = sys.version.split()[0]
    steps.append({"name": "bpy_import_and_version", "passed": version.startswith("5.3.1"), "detail": {"blender": version, "python": pyver, "binary": bpy.app.binary_path}})
    steps.append({"name": "background_flag", "passed": bool(bpy.app.background), "detail": {"background": bool(bpy.app.background)}})
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8)
    obj = bpy.context.active_object
    counts = eval_counts(obj)
    steps.append({"name": "bpy_ops_and_depsgraph", "passed": counts["verts"] > 0, "detail": counts})
    path = save_blend("01_headless")
    steps.append({"name": "save_blend", "passed": Path(path).is_file() and Path(path).stat().st_size > 0, "detail": {"file": path, "bytes": Path(path).stat().st_size}})
    return steps, {"version": version, "python": pyver}, ["matrix/01_headless.blend"]


def item_02():
    reset_scene()
    steps = []
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.0, 2.0, 0.5))
    cube = bpy.context.active_object
    cube.rotation_euler = (0.2, 0.1, 0.4)
    cube.scale = (1.2, 0.8, 1.5)
    bpy.context.view_layer.update()
    loc = tuple(round(v, 4) for v in cube.location)
    scale = tuple(round(v, 4) for v in cube.scale)
    steps.append({"name": "mesh_primitive_and_transform", "passed": loc == (1.0, 2.0, 0.5) and scale == (1.2, 0.8, 1.5), "detail": {"location": loc, "scale": scale, "counts": eval_counts(cube)}})

    cu = bpy.data.curves.new("ProbeBezier", "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = 12
    cu.bevel_depth = 0.06
    cu.bevel_resolution = 2
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(2)
    pts = [(-1, 0, 0), (0, 0.8, 0.6), (1, 0, 0)]
    for bp, co in zip(sp.bezier_points, pts):
        bp.co = co
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    cobj = bpy.data.objects.new("ProbeCurve", cu)
    bpy.context.collection.objects.link(cobj)
    cobj.location = (0, 0, 0.4)
    cobj.rotation_euler = (0, 0, 0.3)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(cobj.evaluated_get(dg))
    steps.append({"name": "curve_create_and_evaluate", "passed": len(me.vertices) > 0 and len(me.polygons) > 0, "detail": {"curve_points": len(sp.bezier_points), "bevel_depth": cu.bevel_depth, "mesh_verts": len(me.vertices), "mesh_polys": len(me.polygons)}})
    path = save_blend("02_mesh_curve")
    steps.append({"name": "save_blend", "passed": Path(path).stat().st_size > 0, "detail": {"file": path}})
    return steps, {}, ["matrix/02_mesh_curve.blend"]


def item_03():
    reset_scene()
    steps = []
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.faces.ensure_lookup_table()
    top = max(bm.faces, key=lambda f: f.calc_center_median().z)
    ret = bmesh.ops.extrude_face_region(bm, geom=[top])
    new_verts = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=new_verts, vec=(0.0, 0.0, 0.5))
    counts_after_extrude = {"verts": len(bm.verts), "faces": len(bm.faces), "edges": len(bm.edges)}
    steps.append({"name": "bmesh_extrude_face_region", "passed": counts_after_extrude["verts"] > 8, "detail": counts_after_extrude})
    before_edges = len(bm.edges)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.03, offset_type="OFFSET", segments=2, profile=0.5, affect="EDGES", clamp_overlap=True)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    counts_after_bevel = {"verts": len(bm.verts), "faces": len(bm.faces), "edges": len(bm.edges)}
    steps.append({"name": "bmesh_bevel_edges", "passed": counts_after_bevel["verts"] > counts_after_extrude["verts"] and counts_after_bevel["faces"] > counts_after_extrude["faces"], "detail": {"before_edges": before_edges, **counts_after_bevel}})
    me = bpy.data.meshes.new("ProbeBMesh")
    bm.to_mesh(me)
    bm.free()
    obj = new_mesh_object("ProbeBMeshObj", me)
    steps.append({"name": "bmesh_to_mesh_object", "passed": len(me.vertices) == counts_after_bevel["verts"], "detail": {"verts": len(me.vertices), "polys": len(me.polygons), "volume": round(me_volume(me), 4)}})
    path = save_blend("03_bmesh")
    return steps, {}, ["matrix/03_bmesh.blend"]


def me_volume(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    try:
        return float(bm.calc_volume())
    finally:
        bm.free()


def item_04():
    reset_scene()
    steps = []
    mod_report = {}

    def make_cube(name, loc=(0, 0, 0), size=1.0):
        me = bpy.data.meshes.new(name + "Mesh")
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=size)
        bm.to_mesh(me)
        bm.free()
        obj = new_mesh_object(name, me)
        obj.location = loc
        return obj

    # Boolean
    try:
        a = make_cube("BoolA", (0, 0, 0), 1.0)
        b = make_cube("BoolB", (0.45, 0.45, 0.45), 0.8)
        m = a.modifiers.new("Bool", "BOOLEAN")
        m.operation = "DIFFERENCE"
        m.object = b
        try:
            m.solver = "EXACT"
        except Exception:
            pass
        counts = eval_counts(a)
        mod_report["boolean"] = counts
        steps.append({"name": "boolean_difference_eval", "passed": counts["polys"] > 6, "detail": counts})
    except Exception as exc:
        steps.append({"name": "boolean_difference_eval", "passed": False, "detail": {"error": repr(exc)}})

    for mod_type, kwargs in [
        ("SOLIDIFY", {"thickness": 0.08}),
        ("BEVEL", {"width": 0.06, "segments": 2}),
        ("SUBSURF", {"levels": 2}),
        ("DECIMATE", {"ratio": 0.5}),
        ("REMESH", {"mode": "VOXEL", "voxel_size": 0.2}),
    ]:
        try:
            reset_obj = make_cube("Mod" + mod_type)
            before = eval_counts(reset_obj)
            m = reset_obj.modifiers.new(mod_type, mod_type)
            for k, v in kwargs.items():
                setattr(m, k, v)
            after = eval_counts(reset_obj)
            changed = after != before
            mod_report[mod_type.lower()] = {"before": before, "after": after}
            steps.append({"name": f"{mod_type.lower()}_modifier_eval", "passed": changed and after["verts"] > 0, "detail": mod_report[mod_type.lower()]})
        except Exception as exc:
            steps.append({"name": f"{mod_type.lower()}_modifier_eval", "passed": False, "detail": {"error": repr(exc)}})

    try:
        combined = make_cube("Combined")
        m1 = combined.modifiers.new("Bevel", "BEVEL")
        m1.width = 0.04
        m1.segments = 1
        m2 = combined.modifiers.new("Solidify", "SOLIDIFY")
        m2.thickness = 0.05
        m3 = combined.modifiers.new("Subsurf", "SUBSURF")
        m3.levels = 1
        m4 = combined.modifiers.new("Decimate", "DECIMATE")
        m4.ratio = 0.7
        counts = eval_counts(combined)
        mod_report["combined_stack"] = counts
        steps.append({"name": "combined_modifier_stack_eval", "passed": counts["polys"] > 6, "detail": counts})
    except Exception as exc:
        steps.append({"name": "combined_modifier_stack_eval", "passed": False, "detail": {"error": repr(exc)}})
    path = save_blend("04_modifiers")
    return steps, {"modifiers": mod_report}, ["matrix/04_modifiers.blend"]


def item_05():
    reset_scene()
    steps = []
    ng = bpy.data.node_groups.new("CapGeometryNodes", "GeometryNodeTree")
    ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes = ng.nodes
    links = ng.links
    n_in = nodes.new("NodeGroupInput")
    n_out = nodes.new("NodeGroupOutput")
    n_cube = nodes.new("GeometryNodeMeshCube")
    try:
        n_cube.inputs["Size"].default_value = (1.0, 1.0, 2.0)
    except Exception:
        pass
    n_transform = nodes.new("GeometryNodeTransform")
    n_transform.inputs["Translation"].default_value = (0.0, 0.0, 0.5)
    links.new(n_in.outputs["Geometry"], n_cube.inputs["Mesh"] if "Mesh" in n_cube.inputs else n_cube.inputs[2])
    links.new(n_cube.outputs["Mesh"], n_transform.inputs["Geometry"])
    links.new(n_transform.outputs["Geometry"], n_out.inputs["Geometry"])
    steps.append({"name": "geometry_nodes_group_created", "passed": len(nodes) >= 4 and len(links) >= 3, "detail": {"nodes": [n.bl_idname for n in nodes], "links": len(links)}})

    obj = bpy.data.objects.new("GNProbeObject", bpy.data.meshes.new("GNBaseMesh"))
    bpy.context.collection.objects.link(obj)
    mod = obj.modifiers.new("GNModifier", "NODES")
    mod.node_group = ng
    bpy.context.view_layer.update()
    counts = eval_counts(obj)
    steps.append({"name": "geometry_nodes_evaluated", "passed": counts["verts"] >= 8 and counts["polys"] >= 6, "detail": counts})

    # Bake: apply Geometry Nodes modifier into real mesh data.
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    try:
        res = bpy.ops.object.modifier_apply(modifier=mod.name)
        baked = {"operator": list(res), "verts": len(obj.data.vertices), "polys": len(obj.data.polygons), "modifiers_left": len(obj.modifiers)}
        steps.append({"name": "geometry_nodes_baked_to_mesh", "passed": len(obj.modifiers) == 0 and len(obj.data.vertices) >= 8, "detail": baked})
    except Exception as exc:
        steps.append({"name": "geometry_nodes_baked_to_mesh", "passed": False, "detail": {"error": repr(exc)}})
    path = save_blend("05_geometry_nodes")
    return steps, {"node_group": ng.name}, ["matrix/05_geometry_nodes.blend"]


def item_06():
    reset_scene()
    steps = []
    mat = bpy.data.materials.new("ProbeShaderMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    if out is None:
        out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 9.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    img = bpy.data.images.new("ProbeGeneratedImage", width=32, height=32, alpha=True)
    px = [0.0] * (32 * 32 * 4)
    for y in range(32):
        for x in range(32):
            i = (y * 32 + x) * 4
            px[i : i + 4] = [x / 31.0, y / 31.0, 0.3 + 0.4 * ((x // 8 + y // 8) % 2), 1.0]
    img.pixels.foreach_set(px)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bsdf.inputs["Roughness"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.55
    if "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = 0.1
    steps.append({"name": "principled_and_texture_nodes", "passed": tex.image is not None and "Base Color" in bsdf.inputs, "detail": {"nodes": [n.bl_idname for n in nt.nodes], "links": len(nt.links), "bsdf_inputs": [i.name for i in bsdf.inputs][:12]}})
    steps.append({"name": "procedural_noise_bump_roughness", "passed": bump.outputs["Normal"].is_linked and noise.outputs["Fac"].is_linked, "detail": {"noise_scale": noise.inputs["Scale"].default_value, "bump_strength": bump.inputs["Strength"].default_value}})

    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, location=(0, 0, 0))
    sphere = bpy.context.active_object
    sphere.data.materials.append(mat)
    scene = bpy.context.scene
    configure_small_render(scene, "BLENDER_EEVEE", 96, 96, 4, transparent=True)
    add_camera_light(scene, ortho_scale=3.0)
    out_png = OUT / "06_material_render.png"
    scene.render.filepath = str(out_png)
    try:
        bpy.ops.render.render(write_still=True)
        steps.append({"name": "material_render_eevee", "passed": out_png.is_file() and out_png.stat().st_size > 0, "detail": {"file": str(out_png), "bytes": out_png.stat().st_size if out_png.is_file() else 0}})
    except Exception as exc:
        steps.append({"name": "material_render_eevee", "passed": False, "detail": {"error": repr(exc)}})
    path = save_blend("06_material")
    return steps, {}, ["matrix/06_material.blend", "matrix/06_material_render.png"]


def item_07():
    reset_scene()
    steps = []
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12)
    obj = bpy.context.active_object
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    r1 = bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.02)
    r2 = bpy.ops.uv.pack_islands(margin=0.01)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv_layer = obj.data.uv_layers.active
    us = [loop.uv[0] for loop in uv_layer.data]
    vs = [loop.uv[1] for loop in uv_layer.data]
    bounds = {"u_min": round(min(us), 6), "u_max": round(max(us), 6), "v_min": round(min(vs), 6), "v_max": round(max(vs), 6)}
    steps.append({"name": "uv_smart_project", "passed": r1 == {"FINISHED"} and len(uv_layer.data) > 0, "detail": {"operator": list(r1), "uv_layers": [l.name for l in obj.data.uv_layers]}})
    steps.append({"name": "uv_pack_islands", "passed": r2 == {"FINISHED"}, "detail": {"operator": list(r2), "bounds": bounds}})
    steps.append({"name": "uv_bounds_within_unit_square", "passed": bounds["u_min"] >= -1e-4 and bounds["u_max"] <= 1.0001 and bounds["v_min"] >= -1e-4 and bounds["v_max"] <= 1.0001, "detail": bounds})
    path = save_blend("07_uv")
    return steps, {"bounds": bounds}, ["matrix/07_uv.blend"]


def item_08_headless():
    reset_scene()
    steps = []
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12)
    obj = bpy.context.active_object
    mod = obj.modifiers.new("MultiRes", "MULTIRES")
    bpy.ops.object.multires_subdivide(modifier="MultiRes", mode="CATMULL_CLARK")
    steps.append({"name": "multires_subdivide", "passed": len(obj.modifiers) == 1, "detail": {"modifier": mod.name, "levels": mod.levels}})
    bpy.ops.object.mode_set(mode="SCULPT")
    sculpt_mode = bpy.context.mode
    brush = getattr(bpy.context.tool_settings.sculpt, "brush", None)
    steps.append({"name": "enter_sculpt_mode_headless", "passed": sculpt_mode == "SCULPT", "detail": {"mode": sculpt_mode, "brush": brush.name if brush else None}})
    stroke = [{"name": "", "location": (0.0, 0.0, 0.0), "mouse": (0.0, 0.0), "mouse_event": (0.0, 0.0), "x_tilt": 0.0, "y_tilt": 0.0, "size": 24.0, "pressure": 0.5, "time": 0.0, "is_start": True}]
    try:
        res = bpy.ops.sculpt.brush_stroke(stroke=stroke)
        steps.append({"name": "sculpt_brush_stroke_headless", "passed": res == {"FINISHED"}, "detail": {"operator": list(res)}})
    except Exception as exc:
        steps.append({"name": "sculpt_brush_stroke_headless", "passed": False, "detail": {"error": repr(exc), "exception_type": type(exc).__name__}})
    try:
        bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass
    path = save_blend("08_sculpt_headless")
    return steps, {"headless_only": True}, ["matrix/08_sculpt_headless.blend"]


def item_09():
    reset_scene()
    steps = []
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16)
    base = bpy.context.active_object
    base.name = "RetopoBase"
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    base_counts = eval_counts(base)
    steps.append({"name": "base_highres_mesh", "passed": base_counts["polys"] > 500, "detail": base_counts})

    def duplicate(name):
        o = base.copy()
        o.data = base.data.copy()
        o.name = name
        bpy.context.collection.objects.link(o)
        return o

    try:
        dec = duplicate("RetopoDecimate")
        m = dec.modifiers.new("Decimate", "DECIMATE")
        m.ratio = 0.2
        bpy.context.view_layer.objects.active = dec
        dec.select_set(True)
        bpy.ops.object.modifier_apply(modifier=m.name)
        metrics = mesh_metrics(dec.data)
        steps.append({"name": "decimate_ratio_0.2", "passed": 0 < metrics["verts"] < base_counts["verts"], "detail": metrics})
    except Exception as exc:
        steps.append({"name": "decimate_ratio_0.2", "passed": False, "detail": {"error": repr(exc)}})

    try:
        vox = duplicate("RetopoVoxel")
        m = vox.modifiers.new("Remesh", "REMESH")
        m.mode = "VOXEL"
        m.voxel_size = 0.12
        bpy.context.view_layer.objects.active = vox
        vox.select_set(True)
        bpy.ops.object.modifier_apply(modifier=m.name)
        metrics = mesh_metrics(vox.data)
        metrics["uv_layers"] = [l.name for l in vox.data.uv_layers]
        steps.append({"name": "voxel_remesh_0.12", "passed": metrics["verts"] > 0 and metrics["non_manifold_edges"] == 0, "detail": metrics})
    except Exception as exc:
        steps.append({"name": "voxel_remesh_0.12", "passed": False, "detail": {"error": repr(exc)}})

    try:
        quad = duplicate("RetopoQuadriFlow")
        bpy.ops.object.select_all(action="DESELECT")
        quad.select_set(True)
        bpy.context.view_layer.objects.active = quad
        res = bpy.ops.object.quadriflow_remesh(target_faces=400, use_mesh_symmetry=False, use_preserve_sharp=False, use_preserve_boundary=False, smooth_normals=False)
        metrics = mesh_metrics(quad.data)
        steps.append({"name": "quadriflow_remesh_headless", "passed": res == {"FINISHED"} and metrics["verts"] > 0, "detail": {"operator": list(res), **metrics}})
    except Exception as exc:
        steps.append({"name": "quadriflow_remesh_headless", "passed": False, "detail": {"error": repr(exc)}})
    path = save_blend("09_retopo")
    return steps, {"note": "automated topology counts are measured; production retopology/UV/seam quality still requires visual review"}, ["matrix/09_retopo.blend"]


def item_10():
    reset_scene()
    steps = []
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.35)
    mesh_obj = bpy.context.active_object
    mesh_obj.name = "SkinnedMesh"
    mesh_obj.scale = (1.0, 1.0, 2.0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    arm_data = bpy.data.armatures.new("ProbeArmature")
    arm_obj = bpy.data.objects.new("ProbeArmature", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    b0 = arm_data.edit_bones.new("root")
    b0.head = (0, 0, -1.0)
    b0.tail = (0, 0, 0.0)
    b1 = arm_data.edit_bones.new("spine")
    b1.head = (0, 0, 0.0)
    b1.tail = (0, 0, 1.0)
    b1.parent = b0
    bpy.ops.object.mode_set(mode="OBJECT")
    steps.append({"name": "armature_created", "passed": len(arm_data.bones) == 2, "detail": {"bones": [b.name for b in arm_data.bones]}})
    bpy.ops.object.select_all(action="DESELECT")
    mesh_obj.select_set(True)
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    res = bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    vg = [g.name for g in mesh_obj.vertex_groups]
    weighted = 0
    for v in mesh_obj.data.vertices:
        if any(g.weight > 0.0 for g in v.groups):
            weighted += 1
    steps.append({"name": "parent_armature_auto_weights", "passed": res == {"FINISHED"} and len(vg) >= 2 and weighted > 0, "detail": {"operator": list(res), "vertex_groups": vg, "weighted_verts": weighted, "total_verts": len(mesh_obj.data.vertices)}})

    def eval_positions():
        dg = bpy.context.evaluated_depsgraph_get()
        eo = mesh_obj.evaluated_get(dg)
        me = eo.to_mesh()
        pts = [v.co.copy() for v in me.vertices]
        eo.to_mesh_clear()
        return pts

    before = eval_positions()
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    arm_obj.pose.bones["spine"].rotation_mode = "XYZ"
    arm_obj.pose.bones["spine"].rotation_euler = (0.5, 0.0, 0.0)
    bpy.context.view_layer.update()
    after = eval_positions()
    max_delta = max((a - b).length for a, b in zip(after, before)) if len(after) == len(before) else 0.0
    steps.append({"name": "pose_deformation_evaluated", "passed": max_delta > 1e-4, "detail": {"max_vertex_delta": round(max_delta, 6)}})
    bpy.ops.object.mode_set(mode="OBJECT")
    path = save_blend("10_rig_skin")
    return steps, {}, ["matrix/10_rig_skin.blend"]


def item_11():
    reset_scene()
    steps = []
    arm_data = bpy.data.armatures.new("AnimArmature")
    arm_obj = bpy.data.objects.new("AnimArmature", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    bone = arm_data.edit_bones.new("bone")
    bone.head = (0, 0, 0)
    bone.tail = (0, 0, 1)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.mode_set(mode="POSE")
    pb = arm_obj.pose.bones["bone"]
    pb.rotation_mode = "XYZ"
    for frame, angle in [(1, 0.0), (10, 0.8), (20, 0.0)]:
        pb.rotation_euler = (angle, 0.0, 0.0)
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)
    bpy.context.view_layer.update()
    act = arm_obj.animation_data.action if arm_obj.animation_data else None
    steps.append({"name": "action_keyframes_created", "passed": act is not None and tuple(round(v) for v in act.frame_range) == (1, 20), "detail": {"action": act.name if act else None, "frame_range": list(act.frame_range) if act else None}})
    if act:
        try:
            fcurves = []
            layered_info = []
            if hasattr(act, "layers"):
                for layer in act.layers:
                    for strip in layer.strips:
                        bags = getattr(strip, "channelbags", [])
                        layered_info.append({"layer": layer.name, "strip_type": strip.type, "channelbags": len(bags)})
                        for bag in bags:
                            fcurves.extend(list(bag.fcurves))
            if not fcurves and hasattr(act, "fcurves"):
                fcurves = list(act.fcurves)
            steps.append({"name": "action_layered_fcurves_readable", "passed": len(fcurves) >= 1, "detail": {"fcurves": len(fcurves), "paths": [fc.data_path for fc in fcurves][:6], "layers": layered_info, "is_action_layered": bool(getattr(act, "is_action_layered", False)), "slots": [s.identifier for s in getattr(act, "slots", [])]}})
        except Exception as exc:
            steps.append({"name": "action_layered_fcurves_readable", "passed": False, "detail": {"error": repr(exc)}})
        try:
            act.asset_mark()
            steps.append({"name": "action_asset_mark_for_pose_library", "passed": act.asset_data is not None, "detail": {"asset_mark": act.asset_data is not None}})
        except Exception as exc:
            steps.append({"name": "action_asset_mark_for_pose_library", "passed": False, "detail": {"error": repr(exc)}})
        try:
            nla_res = None
            if arm_obj.animation_data:
                arm_obj.animation_data.action = None
            track = arm_obj.animation_data.nla_tracks.new()
            track.name = "CapNLATrack"
            strip = track.strips.new("CapStrip", 1, act)
            strip.action_frame_start = 1
            strip.action_frame_end = 20
            bpy.context.scene.frame_set(10)
            bpy.context.view_layer.update()
            nla_res = {"track": track.name, "strip": strip.name, "frame_start": strip.frame_start, "frame_end": strip.frame_end}
            steps.append({"name": "nla_strip_push_and_evaluate", "passed": strip.action is not None, "detail": nla_res})
        except Exception as exc:
            steps.append({"name": "nla_strip_push_and_evaluate", "passed": False, "detail": {"error": repr(exc)}})
    try:
        res = bpy.ops.poselib.apply_pose_asset()
        steps.append({"name": "poselib_apply_pose_asset_headless", "passed": res == {"FINISHED"}, "detail": {"operator": list(res)}})
    except Exception as exc:
        steps.append({"name": "poselib_apply_pose_asset_headless", "passed": False, "detail": {"error": repr(exc), "note": "modern pose-library apply uses the asset browser/UI context; Action asset_mark + manual action assignment work headlessly"}})
    bpy.ops.object.mode_set(mode="OBJECT")
    path = save_blend("11_animation")
    return steps, {"note": "modern pose library is Action asset metadata; interactive asset-browser apply is UI-side"}, ["matrix/11_animation.blend"]


def item_12():
    reset_scene()
    steps = []
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 12
    # Cloth
    try:
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=10, y_subdivisions=10, size=2.0, location=(0, 0, 2.0))
        cloth_obj = bpy.context.active_object
        cloth_mod = cloth_obj.modifiers.new("Cloth", "CLOTH")
        cloth_mod.settings.quality = 4
        cloth_mod.point_cache.frame_start = 1
        cloth_mod.point_cache.frame_end = 12
        scene.frame_set(1)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        eo = cloth_obj.evaluated_get(dg)
        me0 = eo.to_mesh()
        z0 = [v.co.z for v in me0.vertices]
        eo.to_mesh_clear()
        bake_ok = False
        bake_error = None
        try:
            r = bpy.ops.ptcache.bake_all(bake=True)
            bake_ok = r == {"FINISHED"}
        except Exception as exc:
            bake_error = repr(exc)
        scene.frame_set(12)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        eo = cloth_obj.evaluated_get(dg)
        me1 = eo.to_mesh()
        z1 = [v.co.z for v in me1.vertices]
        eo.to_mesh_clear()
        delta = max(z0) - max(z1) if z0 and z1 else 0.0
        steps.append({"name": "cloth_simulation_bake", "passed": bake_ok and delta > 1e-4, "detail": {"bake_ok": bake_ok, "bake_error": bake_error, "max_z_start": round(max(z0), 4) if z0 else None, "max_z_end": round(max(z1), 4) if z1 else None, "delta": round(delta, 4)}})
    except Exception as exc:
        steps.append({"name": "cloth_simulation_bake", "passed": False, "detail": {"error": repr(exc)}})

    # Hair particle system
    try:
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(3, 0, 0))
        scalp = bpy.context.active_object
        ps = scalp.modifiers.new("HairParticles", "PARTICLE_SYSTEM")
        psys = ps.particle_system
        psys.settings.type = "HAIR"
        psys.settings.count = 80
        psys.settings.hair_length = 0.6
        psys.settings.hair_step = 3
        steps.append({"name": "hair_particle_system_created", "passed": psys.settings.type == "HAIR" and psys.settings.count == 80, "detail": {"type": psys.settings.type, "count": psys.settings.count, "hair_length": psys.settings.hair_length}})
        try:
            psys.use_hair_dynamics = True
            psys.point_cache.frame_start = 1
            psys.point_cache.frame_end = 8
            hair_bake = bpy.ops.ptcache.bake_all(bake=True)
            scene.frame_set(8)
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            eo = scalp.evaluated_get(dg)
            hair_keys = len(eo.particle_systems[0].particles) if eo.particle_systems else 0
            steps.append({"name": "hair_dynamics_bake", "passed": hair_bake == {"FINISHED"} and hair_keys > 0, "detail": {"operator": list(hair_bake), "particles": hair_keys, "use_hair_dynamics": bool(psys.use_hair_dynamics)}})
        except Exception as exc:
            steps.append({"name": "hair_dynamics_bake", "passed": False, "detail": {"error": repr(exc)}})
    except Exception as exc:
        steps.append({"name": "hair_particle_system_created", "passed": False, "detail": {"error": repr(exc)}})

    # Particle emitter simulation
    try:
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(-3, 0, 0))
        emitter = bpy.context.active_object
        emitter.name = "ParticleEmitter"
        pmod = emitter.modifiers.new("EmitParticles", "PARTICLE_SYSTEM")
        eps = pmod.particle_system
        eps.settings.type = "EMITTER"
        eps.settings.count = 40
        eps.settings.frame_start = 1
        eps.settings.frame_end = 4
        eps.settings.lifetime = 6
        eps.settings.emit_from = "FACE"
        eps.settings.normal_factor = 1.0
        scene.frame_set(1)
        for f in range(1, 9):
            scene.frame_set(f)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        eo = emitter.evaluated_get(dg)
        particle_count = len(eo.particle_systems[0].particles) if eo.particle_systems else 0
        alive = sum(1 for p in eo.particle_systems[0].particles if p.alive_state == "ALIVE") if eo.particle_systems else 0
        steps.append({"name": "particle_emitter_simulation_evaluated", "passed": particle_count > 0 and alive > 0, "detail": {"particle_count": particle_count, "alive": alive, "type": eps.settings.type}})
    except Exception as exc:
        steps.append({"name": "particle_emitter_simulation_evaluated", "passed": False, "detail": {"error": repr(exc)}})

    # Rigid body physics
    try:
        bpy.ops.mesh.primitive_plane_add(size=4.0, location=(6, 0, 0))
        floor = bpy.context.active_object
        floor.name = "RBFloor"
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.3, location=(6, 0, 2.0))
        ball = bpy.context.active_object
        ball.name = "RBBall"
        scene.frame_set(1)
        try:
            bpy.ops.rigidbody.world_add()
        except Exception:
            pass
        rbw = scene.rigidbody_world
        if rbw is None:
            raise RuntimeError("rigidbody_world is None")
        rbw.point_cache.frame_start = 1
        rbw.point_cache.frame_end = 20
        ball.rigid_body_add() if hasattr(ball, "rigid_body_add") else None
        if ball.rigid_body is None:
            with bpy.context.temp_override(object=ball, active_object=ball, selected_objects=[ball]):
                bpy.ops.rigidbody.object_add()
        ball.rigid_body.type = "ACTIVE"
        floor.rigid_body_add() if hasattr(floor, "rigid_body_add") else None
        if floor.rigid_body is None:
            with bpy.context.temp_override(object=floor, active_object=floor, selected_objects=[floor]):
                bpy.ops.rigidbody.object_add()
        floor.rigid_body.type = "PASSIVE"
        for f in range(1, 16):
            scene.frame_set(f)
        bpy.context.view_layer.update()
        z_after = ball.matrix_world.translation.z
        steps.append({"name": "rigid_body_physics_evaluated", "passed": z_after < 1.999, "detail": {"z_after_15_frames": round(z_after, 4)}})
    except Exception as exc:
        steps.append({"name": "rigid_body_physics_evaluated", "passed": False, "detail": {"error": repr(exc)}})
    path = save_blend("12_simulation")
    return steps, {"note": "cloth bake, hair particle system and rigid-body stepping actually executed headless"}, ["matrix/12_simulation.blend"]


def item_13():
    reset_scene()
    steps = []
    # Curve to mesh
    cu = bpy.data.curves.new("CapCurve", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 0.05
    cu.bevel_resolution = 2
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(1)
    sp.bezier_points[0].co = (-0.5, 0, 0)
    sp.bezier_points[1].co = (0.5, 0.5, 0.3)
    for bp in sp.bezier_points:
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    cobj = bpy.data.objects.new("CapCurveObj", cu)
    bpy.context.collection.objects.link(cobj)
    bpy.context.view_layer.objects.active = cobj
    cobj.select_set(True)
    res = bpy.ops.object.convert(target="MESH")
    steps.append({"name": "bezier_curve_to_mesh", "passed": res == {"FINISHED"} and cobj.type == "MESH" and len(cobj.data.vertices) > 0, "detail": {"operator": list(res), "type": cobj.type, "verts": len(cobj.data.vertices), "polys": len(cobj.data.polygons)}})

    # Hair curves create, assign points, convert to mesh
    hair_res = None
    try:
        hc = bpy.data.hair_curves.new("CapHairCurves")
        hc.add_curves([3, 3])
        for i in range(len(hc.points)):
            hc.points[i].position = (0.2 * i, 0.5, 0.25 * (i % 3))
        hobj = bpy.data.objects.new("CapHairCurvesObj", hc)
        bpy.context.collection.objects.link(hobj)
        bpy.ops.object.select_all(action="DESELECT")
        hobj.select_set(True)
        bpy.context.view_layer.objects.active = hobj
        r = bpy.ops.object.convert(target="MESH")
        hair_res = {"operator": list(r), "type": hobj.type, "verts": len(hobj.data.vertices) if hobj.type == "MESH" else 0, "polys": len(hobj.data.polygons) if hobj.type == "MESH" else 0}
        steps.append({"name": "hair_curves_create_and_convert_to_mesh", "passed": r == {"FINISHED"} and hobj.type == "MESH" and hair_res["verts"] > 0, "detail": hair_res})
        try:
            bpy.ops.object.select_all(action="DESELECT")
            hobj.select_set(True)
            bpy.context.view_layer.objects.active = hobj
            rg = bpy.ops.export_scene.gltf(filepath=str(OUT / "13_hair_export.glb"), export_format="GLB", use_selection=True)
            hp = OUT / "13_hair_export.glb"
            steps.append({"name": "export_hair_curve_mesh_glb", "passed": rg == {"FINISHED"} and hp.is_file() and hp.stat().st_size > 0, "detail": {"operator": list(rg), "bytes": hp.stat().st_size if hp.is_file() else 0, "note": "hair curve mesh is edge/point geometry (0 polygons)"}})
        except Exception as exc:
            steps.append({"name": "export_hair_curve_mesh_glb", "passed": False, "detail": {"error": repr(exc)}})
    except Exception as exc:
        steps.append({"name": "hair_curves_create_and_convert_to_mesh", "passed": False, "detail": {"error": repr(exc)}})

    # Export mesh object (plus curve objects) to GLB / FBX / OBJ
    exports = {}
    bpy.ops.object.select_all(action="DESELECT")
    cobj.select_set(True)
    bpy.context.view_layer.objects.active = cobj
    for name, fn in [
        ("glb", lambda: bpy.ops.export_scene.gltf(filepath=str(OUT / "13_export.glb"), export_format="GLB", use_selection=True)),
        ("fbx", lambda: bpy.ops.export_scene.fbx(filepath=str(OUT / "13_export.fbx"), use_selection=True)),
        ("obj", lambda: bpy.ops.wm.obj_export(filepath=str(OUT / "13_export.obj"), export_selected_objects=True)),
    ]:
        try:
            r = fn()
            ext = {"glb": "glb", "fbx": "fbx", "obj": "obj"}[name]
            p = OUT / f"13_export.{ext}"
            exports[name] = {"operator": list(r), "file": str(p), "bytes": p.stat().st_size if p.is_file() else 0}
            steps.append({"name": f"export_{name}", "passed": p.is_file() and p.stat().st_size > 0, "detail": exports[name]})
        except Exception as exc:
            steps.append({"name": f"export_{name}", "passed": False, "detail": {"error": repr(exc)}})
    path = save_blend("13_curves_export")
    return steps, {"exports": exports, "hair": hair_res}, ["matrix/13_curves_export.blend", "matrix/13_export.glb", "matrix/13_export.fbx", "matrix/13_export.obj"]


def item_14():
    reset_scene()
    steps = []
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    world = bpy.data.worlds.new("CapWorld")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    bg = next((n for n in wnt.nodes if n.type == "BACKGROUND"), None)
    if bg is None:
        bg = wnt.nodes.new("ShaderNodeBackground")
    grad = wnt.nodes.new("ShaderNodeTexGradient")
    wnt.links.new(grad.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.7
    steps.append({"name": "world_nodes_gradient_background", "passed": len(wnt.links) >= 1, "detail": {"world_nodes": [n.bl_idname for n in wnt.nodes]}})
    lights = []
    for ltype, energy in [("AREA", 500.0), ("SUN", 3.0), ("POINT", 200.0)]:
        ld = bpy.data.lights.new("Cap" + ltype, ltype)
        ld.energy = energy
        lo = bpy.data.objects.new("Cap" + ltype, ld)
        scene.collection.objects.link(lo)
        lo.location = (3, -2, 5)
        lights.append({"type": ltype, "energy": energy})
    steps.append({"name": "multiple_light_types_created", "passed": len(lights) == 3, "detail": {"lights": lights}})
    view_transform_ok = False
    look_used = None
    try:
        scene.view_settings.view_transform = "AgX"
        view_transform_ok = True
    except Exception as exc:
        steps.append({"name": "color_management_agx", "passed": False, "detail": {"error": repr(exc)}})
    for look in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            scene.view_settings.look = look
            look_used = look
            break
        except Exception:
            pass
    display_ok = False
    try:
        scene.display_settings.display_device = "sRGB"
        display_ok = True
    except Exception:
        pass
    steps.append({"name": "color_management_agx_look_display", "passed": view_transform_ok and look_used is not None and display_ok, "detail": {"view_transform": scene.view_settings.view_transform, "look": scene.view_settings.look, "look_requested_accepted": look_used, "display_device": scene.display_settings.display_device}})
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12)
    configure_small_render(scene, "BLENDER_EEVEE", 96, 96, 4, transparent=True)
    add_camera_light(scene)
    out_png = OUT / "14_lighting_color.png"
    scene.render.filepath = str(out_png)
    try:
        bpy.ops.render.render(write_still=True)
        steps.append({"name": "lighting_color_render", "passed": out_png.is_file() and out_png.stat().st_size > 0, "detail": {"file": str(out_png), "bytes": out_png.stat().st_size if out_png.is_file() else 0}})
    except Exception as exc:
        steps.append({"name": "lighting_color_render", "passed": False, "detail": {"error": repr(exc)}})
    path = save_blend("14_lighting_color")
    return steps, {}, ["matrix/14_lighting_color.blend", "matrix/14_lighting_color.png"]


def item_15():
    reset_scene()
    steps = []
    scene = bpy.context.scene
    width, height = 1280, 720
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    px_per_unit = 64.0 * math.sqrt(2.0)
    cam_data = bpy.data.cameras.new("CapOrthoCam")
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.ortho_scale = width / px_per_unit
    cam = bpy.data.objects.new("CapOrthoCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    target = Vector((0.0, 0.0, 0.0))
    azimuth = math.radians(45.0)
    elevation = math.radians(30.0)
    direction = Vector((math.cos(elevation) * math.cos(azimuth), math.cos(elevation) * math.sin(azimuth), math.sin(elevation)))
    cam.location = target + direction * 24.0
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    from bpy_extras.object_utils import world_to_camera_view

    max_err = 0.0
    samples = 0
    for i in range(-5, 6):
        for j in range(-5, 6):
            world_pt = Vector((j, i, 0.0))  # project mapping: world_x = grid_j, world_y = grid_i
            co = world_to_camera_view(scene, cam, world_pt)
            sx = co.x * width
            sy = (1.0 - co.y) * height
            ex = width * 0.5 + (i - j) * 64.0
            ey = height * 0.5 + (i + j) * 32.0
            err = math.hypot(sx - ex, sy - ey)
            max_err = max(max_err, err)
            samples += 1
    steps.append({"name": "ortho_camera_created", "passed": cam_data.type == "ORTHO", "detail": {"ortho_scale": cam_data.ortho_scale, "px_per_world_unit": round(px_per_unit, 6), "yaw_deg": 45.0, "elevation_deg": 30.0}})
    steps.append({"name": "projection_grid_calibration", "passed": max_err < 0.05, "detail": {"samples": samples, "max_error_px": round(max_err, 9)}})
    path = save_blend("15_ortho_camera")
    return steps, {"max_error_px": round(max_err, 9), "samples": samples}, ["matrix/15_ortho_camera.blend"]


def item_16():
    reset_scene()
    steps = []
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0)
    sphere = bpy.context.active_object
    mat = bpy.data.materials.new("RenderProbeMat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.8, 0.45, 0.15, 1.0)
    sphere.data.materials.append(mat)
    add_camera_light(scene)
    results = {}
    for engine in ("BLENDER_EEVEE", "CYCLES"):
        try:
            configure_small_render(scene, engine, 96, 96, 4, transparent=True)
            if engine == "CYCLES":
                scene.cycles.device = "CPU"
                scene.cycles.use_denoising = True
                scene.cycles.max_bounces = 2
            out_png = OUT / f"16_render_{engine.lower()}.png"
            scene.render.filepath = str(out_png)
            t0 = time.time()
            res = bpy.ops.render.render(write_still=True)
            elapsed = round(time.time() - t0, 3)
            img = bpy.data.images.load(str(out_png), check_existing=False)
            alpha = list(img.pixels[3::4])
            alpha_min = min(alpha) if alpha else None
            alpha_max = max(alpha) if alpha else None
            bpy.data.images.remove(img)
            transparent_ok = alpha_min is not None and alpha_min <= 0.01 and alpha_max >= 0.99
            denoise_ok = True if engine == "BLENDER_EEVEE" else bool(scene.cycles.use_denoising)
            results[engine] = {"operator": list(res), "elapsed_s": elapsed, "bytes": out_png.stat().st_size, "alpha_min": round(alpha_min, 4), "alpha_max": round(alpha_max, 4), "transparent_ok": transparent_ok, "denoise_ok": denoise_ok, "file": str(out_png)}
            steps.append({"name": f"render_{engine.lower()}_rgba_transparent", "passed": out_png.is_file() and out_png.stat().st_size > 0 and transparent_ok, "detail": results[engine]})
        except Exception as exc:
            steps.append({"name": f"render_{engine.lower()}_rgba_transparent", "passed": False, "detail": {"error": repr(exc)}})
    try:
        configure_small_render(scene, "BLENDER_EEVEE", 64, 64, 2, transparent=True)
        batch_files = []
        for frame in (1, 2):
            scene.frame_set(frame)
            sphere.location.x = 0.0 if frame == 1 else 0.5
            p = OUT / f"16_batch_{frame:02d}.png"
            scene.render.filepath = str(p)
            bpy.ops.render.render(write_still=True)
            batch_files.append({"file": str(p), "bytes": p.stat().st_size})
        steps.append({"name": "batch_two_frame_render", "passed": all(x["bytes"] > 0 for x in batch_files), "detail": {"frames": batch_files}})
    except Exception as exc:
        steps.append({"name": "batch_two_frame_render", "passed": False, "detail": {"error": repr(exc)}})
    path = save_blend("16_render")
    return steps, {"engines": results}, ["matrix/16_render.blend", "matrix/16_render_blender_eevee.png", "matrix/16_render_cycles.png"]


def item_17():
    reset_scene()
    steps = []
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    obj = bpy.context.active_object
    # UV unwrap first
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")
    mat = bpy.data.materials.new("BakeMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.7, 0.35, 0.15, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.6
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.new("BakeTarget", width=128, height=128, alpha=True)
    tex.image = img
    nt.nodes.active = tex
    obj.data.materials.append(mat)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.render.bake.margin = 4
    scene.render.bake.use_pass_direct = False
    scene.render.bake.use_pass_indirect = False
    world = bpy.data.worlds.new("BakeWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.2, 0.2, 0.2, 1.0)
    bake_results = {}
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    for bake_type, pass_filter in [("NORMAL", set()), ("AO", set()), ("DIFFUSE", {"COLOR"})]:
        try:
            kwargs = {"type": bake_type}
            if pass_filter:
                kwargs["pass_filter"] = pass_filter
            # ensure target image node is active and selected
            for n in nt.nodes:
                n.select = False
            tex.select = True
            nt.nodes.active = tex
            res = bpy.ops.object.bake(**kwargs)
            out_png = OUT / f"17_bake_{bake_type.lower()}.png"
            img.filepath_raw = str(out_png)
            img.file_format = "PNG"
            img.save()
            pixels = list(img.pixels)
            rgb = pixels[0::4] + pixels[1::4] + pixels[2::4]
            mean = sum(rgb) / len(rgb) if rgb else 0.0
            spread = (max(rgb) - min(rgb)) if rgb else 0.0
            bake_results[bake_type] = {"operator": list(res), "file": str(out_png), "bytes": out_png.stat().st_size if out_png.is_file() else 0, "mean": round(mean, 4), "range": round(spread, 4)}
            steps.append({"name": f"bake_{bake_type.lower()}", "passed": res == {"FINISHED"} and out_png.is_file() and out_png.stat().st_size > 0 and spread > 1e-4, "detail": bake_results[bake_type]})
        except Exception as exc:
            steps.append({"name": f"bake_{bake_type.lower()}", "passed": False, "detail": {"error": repr(exc)}})
    path = save_blend("17_bake")
    return steps, {"bakes": bake_results}, ["matrix/17_bake.blend", "matrix/17_bake_normal.png", "matrix/17_bake_ao.png", "matrix/17_bake_diffuse.png"]


def item_18():
    reset_scene()
    steps = []
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    obj = bpy.context.active_object
    obj.name = "AssetCube"
    mat = bpy.data.materials.new("AssetMat")
    mat.use_nodes = True
    obj.data.materials.append(mat)
    obj.asset_mark()
    if obj.asset_data:
        obj.asset_data.description = "BLD-CAP asset mark test"
        obj.asset_data.author = "Warfire capability probe"
    steps.append({"name": "asset_mark_metadata", "passed": obj.asset_data is not None, "detail": {"asset_data": obj.asset_data is not None, "description": obj.asset_data.description if obj.asset_data else None}})
    src_blend = OUT / "18_asset_source.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(src_blend))
    steps.append({"name": "asset_source_blend_saved", "passed": src_blend.is_file() and src_blend.stat().st_size > 0, "detail": {"file": str(src_blend)}})

    # Asset library preferences registration using isolated config
    try:
        lib_dir = OUT / "asset_library"
        lib_dir.mkdir(parents=True, exist_ok=True)
        prefs_libs = bpy.context.preferences.filepaths.asset_libraries
        existing = [l.name for l in prefs_libs]
        lib = prefs_libs.new(name="CapProbeLibrary", directory=str(lib_dir))
        lib_path = getattr(lib, "path", None)
        steps.append({"name": "asset_library_pref_entry", "passed": lib.name == "CapProbeLibrary" and lib_path == str(lib_dir), "detail": {"name": lib.name, "path": lib_path, "existing_before": existing}})
        try:
            rr = bpy.ops.asset.library_refresh()
            steps.append({"name": "asset_library_refresh_headless", "passed": rr == {"FINISHED"}, "detail": {"operator": list(rr)}})
        except Exception as exc:
            steps.append({"name": "asset_library_refresh_headless", "passed": False, "detail": {"error": repr(exc)}})
        prefs_libs.remove(lib)
    except Exception as exc:
        steps.append({"name": "asset_library_pref_entry", "passed": False, "detail": {"error": repr(exc)}})

    # Append and link from the saved source blend
    reset_scene()
    try:
        bpy.ops.wm.append(filepath=str(src_blend), directory=str(src_blend) + "/Object/", filename="AssetCube")
        app = bpy.data.objects.get("AssetCube")
        steps.append({"name": "append_object_from_blend", "passed": app is not None and app.library is None, "detail": {"object": app.name if app else None, "library": str(app.library) if app and app.library else None}})
    except Exception as exc:
        steps.append({"name": "append_object_from_blend", "passed": False, "detail": {"error": repr(exc)}})
    try:
        reset_scene()
        with bpy.data.libraries.load(str(src_blend), link=True) as (data_from, data_to):
            data_to.objects = ["AssetCube"]
        linked = None
        for o in data_to.objects:
            if o is not None:
                bpy.context.collection.objects.link(o)
                linked = o
        steps.append({"name": "link_object_from_blend", "passed": linked is not None and linked.library is not None, "detail": {"object": linked.name if linked else None, "library": str(linked.library.filepath) if linked and linked.library else None}})
    except Exception as exc:
        steps.append({"name": "link_object_from_blend", "passed": False, "detail": {"error": repr(exc)}})

    # Exports need a local mesh object
    reset_scene()
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    exp_obj = bpy.context.active_object
    exp_obj.name = "ExportCube"
    bpy.ops.object.select_all(action="DESELECT")
    exp_obj.select_set(True)
    bpy.context.view_layer.objects.active = exp_obj
    export_results = {}
    for name, fn in [
        ("glb", lambda: bpy.ops.export_scene.gltf(filepath=str(OUT / "18_export.glb"), export_format="GLB", use_selection=True)),
        ("fbx", lambda: bpy.ops.export_scene.fbx(filepath=str(OUT / "18_export.fbx"), use_selection=True)),
        ("obj", lambda: bpy.ops.wm.obj_export(filepath=str(OUT / "18_export.obj"), export_selected_objects=True)),
    ]:
        try:
            r = fn()
            p = OUT / f"18_export.{name}"
            export_results[name] = {"operator": list(r), "bytes": p.stat().st_size if p.is_file() else 0}
            steps.append({"name": f"export_{name}", "passed": p.is_file() and p.stat().st_size > 0, "detail": export_results[name]})
        except Exception as exc:
            steps.append({"name": f"export_{name}", "passed": False, "detail": {"error": repr(exc)}})
    return steps, {"exports": export_results, "source_blend": str(src_blend)}, ["matrix/18_asset_source.blend", "matrix/18_export.glb", "matrix/18_export.fbx", "matrix/18_export.obj"]


def item_19():
    reset_scene()
    steps = []
    try:
        import numpy as np
        steps.append({"name": "numpy_available_in_blender", "passed": True, "detail": {"numpy": np.__version__}})
    except Exception as exc:
        steps.append({"name": "numpy_available_in_blender", "passed": False, "detail": {"error": repr(exc)}})
        return steps, {}, []
    try:
        # Build two synthetic 64x64 RGBA tiles via Blender image pixels, load them, compose a 2x2 atlas and a side-by-side comparison.
        tiles = []
        for idx, color in enumerate([(0.8, 0.3, 0.2, 1.0), (0.2, 0.7, 0.3, 1.0), (0.2, 0.4, 0.8, 1.0), (0.8, 0.7, 0.2, 1.0)]):
            img = bpy.data.images.new(f"CapTile{idx}", width=64, height=64, alpha=True)
            arr = np.zeros((64, 64, 4), dtype=np.float32)
            arr[:, :, 0] = color[0]
            arr[:, :, 1] = color[1]
            arr[:, :, 2] = color[2]
            arr[:, :, 3] = 1.0
            # checker detail
            yy, xx = np.mgrid[0:64, 0:64]
            arr[:, :, :3] *= (0.8 + 0.2 * ((xx // 8 + yy // 8) % 2))[..., None]
            img.pixels.foreach_set(arr.ravel())
            p = OUT / f"19_tile_{idx}.png"
            img.filepath_raw = str(p)
            img.file_format = "PNG"
            img.save()
            tiles.append((img, p, arr))
        # Compose 2x2 atlas via numpy and write with bpy image
        atlas = np.zeros((128, 128, 4), dtype=np.float32)
        atlas[0:64, 0:64] = tiles[0][2]
        atlas[0:64, 64:128] = tiles[1][2]
        atlas[64:128, 0:64] = tiles[2][2]
        atlas[64:128, 64:128] = tiles[3][2]
        atlas_img = bpy.data.images.new("CapAtlas", width=128, height=128, alpha=True)
        atlas_img.pixels.foreach_set(atlas.ravel())
        atlas_path = OUT / "19_atlas_2x2.png"
        atlas_img.filepath_raw = str(atlas_path)
        atlas_img.file_format = "PNG"
        atlas_img.save()
        # Comparison preview: side-by-side tiles with divider
        compare = np.zeros((64, 132, 4), dtype=np.float32)
        compare[:, 0:64] = tiles[0][2]
        compare[:, 64:68] = (0.9, 0.9, 0.9, 1.0)
        compare[:, 68:132] = tiles[1][2]
        compare_img = bpy.data.images.new("CapCompare", width=132, height=64, alpha=True)
        compare_img.pixels.foreach_set(compare.ravel())
        compare_path = OUT / "19_comparison.png"
        compare_img.filepath_raw = str(compare_path)
        compare_img.file_format = "PNG"
        compare_img.save()
        # Reload and verify dimensions / non-empty variance
        reloaded = bpy.data.images.load(str(atlas_path), check_existing=False)
        rp = np.empty(128 * 128 * 4, dtype=np.float32)
        reloaded.pixels.foreach_get(rp)
        rp = rp.reshape((128, 128, 4))
        steps.append({"name": "image_pixel_postprocess_atlas", "passed": atlas_path.is_file() and atlas_path.stat().st_size > 0 and float(rp[..., :3].std()) > 0.05, "detail": {"file": str(atlas_path), "bytes": atlas_path.stat().st_size, "size": [reloaded.size[0], reloaded.size[1]], "rgb_std": round(float(rp[..., :3].std()), 4)}})
        cmp_re = bpy.data.images.load(str(compare_path), check_existing=False)
        cmp_arr = np.empty(132 * 64 * 4, dtype=np.float32)
        cmp_re.pixels.foreach_get(cmp_arr)
        steps.append({"name": "comparison_preview_side_by_side", "passed": compare_path.is_file() and compare_path.stat().st_size > 0 and int(np.abs(cmp_re.size[0] - 132)) == 0, "detail": {"file": str(compare_path), "bytes": compare_path.stat().st_size, "size": [cmp_re.size[0], cmp_re.size[1]]}})
    except Exception as exc:
        steps.append({"name": "image_postprocess", "passed": False, "detail": {"error": repr(exc), "traceback": traceback.format_exc()[-600:]}})
    return steps, {"note": "pixel compositing/comparison works via bundled numpy + bpy images; text labels/annotated sheets still use external Pillow in art_pipeline"}, ["matrix/19_atlas_2x2.png", "matrix/19_comparison.png"]


ITEM_FUNCS = {
    1: item_01,
    2: item_02,
    3: item_03,
    4: item_04,
    5: item_05,
    6: item_06,
    7: item_07,
    8: item_08_headless,
    9: item_09,
    10: item_10,
    11: item_11,
    12: item_12,
    13: item_13,
    14: item_14,
    15: item_15,
    16: item_16,
    17: item_17,
    18: item_18,
    19: item_19,
}


def main():
    t0 = time.time()
    if ITEM not in ITEM_FUNCS:
        print("CAP_RESULT_JSON:", json.dumps({"item": ITEM, "passed": False, "error": "unknown_item"}))
        return
    steps = []
    meta = {}
    evidence = []
    error = None
    try:
        steps, meta, evidence = ITEM_FUNCS[ITEM]()
    except Exception as exc:
        error = {"error": repr(exc), "traceback": traceback.format_exc()[-1200:]}
        steps.append({"name": "unhandled_exception", "passed": False, "detail": error})
    elapsed = round(time.time() - t0, 3)
    result = {
        "item": ITEM,
        "blender_version": bpy.app.version_string,
        "python_version": sys.version.split()[0],
        "background": bool(bpy.app.background),
        "elapsed_internal_s": elapsed,
        "steps": steps,
        "all_steps_passed": all(s.get("passed") for s in steps) if steps else False,
        "steps_passed": sum(1 for s in steps if s.get("passed")),
        "steps_total": len(steps),
        "meta": meta,
        "evidence": evidence,
        "error": error,
    }
    print("CAP_RESULT_JSON:" + json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
