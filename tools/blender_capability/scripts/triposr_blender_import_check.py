#!/usr/bin/env python3
"""BLD-CAP-03: import TripoSR outputs into Blender and test post-process/binding readiness.

Run inside Blender 5.3.1:
  Blender --background --factory-startup --python triposr_blender_import_check.py -- \
      <triposr_output_dir> <blender_evidence_dir>
"""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
SRC = Path(ARGS[0]).resolve() if ARGS else Path(".")
OUT = Path(ARGS[1]).resolve() if len(ARGS) > 1 else Path("/tmp")
OUT.mkdir(parents=True, exist_ok=True)


def inspect_obj(obj):
    me = obj.data
    mats = [m.name if m else None for m in me.materials]
    uv_layers = [l.name for l in me.uv_layers]
    color_attrs = [a.name for a in me.color_attributes] if hasattr(me, "color_attributes") else []
    bounds = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [v.x for v in bounds]
    ys = [v.y for v in bounds]
    zs = [v.z for v in bounds]
    return {
        "name": obj.name,
        "type": obj.type,
        "vertices": len(me.vertices),
        "edges": len(me.edges),
        "polygons": len(me.polygons),
        "triangles_est": sum(max(1, len(p.vertices) - 2) for p in me.polygons),
        "materials": mats,
        "uv_layers": uv_layers,
        "color_attributes": color_attrs,
        "world_bounds_min": [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)],
        "world_bounds_max": [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)],
        "world_extents": [round(max(xs) - min(xs), 4), round(max(ys) - min(ys), 4), round(max(zs) - min(zs), 4)],
    }


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_path(path: Path):
    if path.suffix.lower() == ".obj":
        bpy.ops.wm.obj_import(filepath=str(path))
    elif path.suffix.lower() == ".glb":
        bpy.ops.import_scene.gltf(filepath=str(path))
    else:
        raise ValueError(f"unsupported {path}")
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def main():
    result = {
        "schema_version": "bld-cap-03-triposr-blender-import-v1",
        "blender_version": bpy.app.version_string,
        "source_dir": str(SRC),
        "imports": {},
        "postprocess": {},
        "binding_test": {},
    }
    obj_path = SRC / "triposr_mesh.obj"
    glb_path = SRC / "triposr_mesh.glb"

    for label, path in [("obj", obj_path), ("glb", glb_path)]:
        if not path.is_file():
            result["imports"][label] = {"error": "missing"}
            continue
        try:
            t0 = time.time()
            reset()
            meshes = import_path(path)
            infos = [inspect_obj(o) for o in meshes]
            result["imports"][label] = {"ok": bool(meshes), "elapsed_s": round(time.time() - t0, 3), "mesh_objects": len(meshes), "objects": infos}
        except Exception as exc:
            result["imports"][label] = {"ok": False, "error": repr(exc)}

    # Post-process and binding test on the OBJ import (the primary TripoSR deliverable).
    try:
        reset()
        meshes = import_path(obj_path)
        if not meshes:
            raise RuntimeError("no mesh imported")
        obj = max(meshes, key=lambda o: len(o.data.vertices))
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        # Decimate test
        dec = obj.modifiers.new("CapDecimate", "DECIMATE")
        dec.ratio = 0.25
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        eo = obj.evaluated_get(dg)
        ev_mesh = eo.to_mesh()
        dec_verts = len(ev_mesh.vertices)
        dec_polys = len(ev_mesh.polygons)
        eo.to_mesh_clear()
        result["postprocess"]["decimate_ratio_0.25"] = {"passthrough": dec_verts < len(obj.data.vertices), "verts_before": len(obj.data.vertices), "verts_after": dec_verts, "faces_after": dec_polys}
        obj.modifiers.remove(dec)
        # UV layer state
        result["postprocess"]["uv_layers_before"] = [l.name for l in obj.data.uv_layers]
        result["postprocess"]["color_attributes_before"] = [a.name for a in obj.data.color_attributes]

        # Binding test: simple 2-bone armature + automatic weights (no manual cleanup).
        arm_data = bpy.data.armatures.new("TripoSRProbeArmature")
        arm_obj = bpy.data.objects.new("TripoSRProbeArmature", arm_data)
        bpy.context.scene.collection.objects.link(arm_obj)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode="EDIT")
        b1 = arm_data.edit_bones.new("root")
        b1.head = (0, 0, 0.0)
        b1.tail = (0, 0, 0.45)
        b2 = arm_data.edit_bones.new("top")
        b2.head = (0, 0, 0.45)
        b2.tail = (0, 0, 0.95)
        b2.parent = b1
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        arm_obj.select_set(True)
        bpy.context.view_layer.objects.active = arm_obj
        t0 = time.time()
        auto_ok = False
        auto_error = None
        try:
            res = bpy.ops.object.parent_set(type="ARMATURE_AUTO")
            auto_ok = res == {"FINISHED"}
        except Exception as exc:
            auto_error = repr(exc)
        weighted = 0
        for v in obj.data.vertices:
            if any(g.weight > 0.0 for g in v.groups):
                weighted += 1
        result["binding_test"] = {
            "operator_finished": auto_ok,
            "error": auto_error,
            "elapsed_s": round(time.time() - t0, 3),
            "vertex_groups": [g.name for g in obj.vertex_groups],
            "weighted_vertices": weighted,
            "total_vertices": len(obj.data.vertices),
            "weighted_ratio": round(weighted / max(1, len(obj.data.vertices)), 4),
            "note": "uncleaned TripoSR marching-cubes mesh; direct auto-weight test only, production binding requires retopology/cleanup/UV",
        }
        # Render a preview of the OBJ import with vertex colors/standard lighting.
        reset()
        meshes = import_path(obj_path)
        obj = max(meshes, key=lambda o: len(o.data.vertices))
        # Normalize location/scale for preview only (not modifying exported files)
        b = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        center = Vector(((min(v.x for v in b) + max(v.x for v in b)) / 2, (min(v.y for v in b) + max(v.y for v in b)) / 2, (min(v.z for v in b) + max(v.z for v in b)) / 2))
        ext = max((max(v[i] for v in b) - min(v[i] for v in b)) for i in range(3))
        obj.location -= center
        obj.scale = (2.2 / max(ext, 1e-6),) * 3
        # Give neutral clay-like material if importer created none/vertex color material.
        if not obj.data.materials:
            mat = bpy.data.materials.new("TripoSRPreviewClay")
            mat.use_nodes = True
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (0.72, 0.55, 0.34, 1.0)
                bsdf.inputs["Roughness"].default_value = 0.75
            obj.data.materials.append(mat)
        scene = bpy.context.scene
        scene.render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = 16
        scene.render.resolution_x = 512
        scene.render.resolution_y = 512
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.view_settings.view_transform = "AgX"
        try:
            scene.view_settings.look = "Medium High Contrast"
        except Exception:
            pass
        world = bpy.data.worlds.new("TripoSRPreviewWorld")
        scene.world = world
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs["Color"].default_value = (0.14, 0.17, 0.18, 1.0)
        # Ortho iso camera
        cam_data = bpy.data.cameras.new("TripoSRPreviewCam")
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = 3.0
        cam = bpy.data.objects.new("TripoSRPreviewCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam
        target = Vector((0, 0, 0))
        az = math.radians(45)
        el = math.radians(28)
        direction = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
        cam.location = target + direction * 12.0
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        for name, loc, energy, color, size in [
            ("Key", (-3.5, -3.5, 5.0), 900.0, (1.0, 0.86, 0.7), 4.0),
            ("Fill", (4.5, -1.5, 3.0), 400.0, (0.55, 0.72, 1.0), 5.0),
            ("Rim", (1.0, 4.5, 4.0), 700.0, (1.0, 0.74, 0.5), 3.0),
        ]:
            ld = bpy.data.lights.new("TripoSRPreview" + name, "AREA")
            ld.energy = energy
            ld.color = color
            ld.size = size
            lo = bpy.data.objects.new("TripoSRPreview" + name, ld)
            scene.collection.objects.link(lo)
            lo.location = loc
            lo.rotation_euler = (target - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        out_png = OUT / "triposr_import_preview.png"
        scene.render.filepath = str(out_png)
        bpy.ops.render.render(write_still=True)
        result["preview"] = {"file": str(out_png), "bytes": out_png.stat().st_size if out_png.is_file() else 0, "note": "preview only; mesh scaled/centered for review, source export unchanged"}
    except Exception as exc:
        import traceback
        result["postprocess"]["error"] = repr(exc)
        result["postprocess"]["traceback"] = traceback.format_exc()[-1200:]

    out_json = OUT / "triposr_blender_import_check.json"
    out_json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("TRIPOSR_BLENDER_IMPORT_OK " + json.dumps({"imports": {k: bool(v.get("ok")) for k, v in result["imports"].items()}, "preview_exists": (OUT / "triposr_import_preview.png").is_file(), "weighted_ratio": result.get("binding_test", {}).get("weighted_ratio")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
