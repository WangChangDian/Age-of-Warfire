"""Blender background adapter for previewed mesh repair and safe decimation.

The adapter never edits the input GLB. It records real before/after topology
metrics and only reports success when the requested operations changed
geometry without breaking materials, UV layers, or existing skin weights.
"""
from __future__ import annotations

import json
import math
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True

import bmesh
import bpy


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python mesh_repair.py -- --config <json>")
    return Path(args[1]).resolve()


def _mesh_metrics(obj: bpy.types.Object) -> dict:
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        # GLB hard-normal/UV seams split vertices. Report topology after a
        # position weld, matching the project GLB inspector's boundary count.
        position_edges: dict[tuple[tuple[float, float, float], tuple[float, float, float]], int] = {}
        for edge in bm.edges:
            coords = sorted(
                tuple(round(float(c), 6) for c in vert.co)
                for vert in edge.verts
            )
            key = (coords[0], coords[1])
            position_edges[key] = position_edges.get(key, 0) + len(edge.link_faces)
        boundary_count = sum(1 for count in position_edges.values() if count == 1)
        non_manifold_count = sum(1 for count in position_edges.values() if count > 2)
        degenerate = 0
        for face in bm.faces:
            if face.calc_area() <= 1e-12:
                degenerate += 1
        obj.data.calc_loop_triangles()
        return {
            "vertices": len(bm.verts),
            "edges": len(bm.edges),
            "faces": len(bm.faces),
            "triangles": len(obj.data.loop_triangles),
            "boundary_edges": boundary_count,
            "non_manifold_edges": non_manifold_count,
            "degenerate_faces": degenerate,
            "materials": len(obj.data.materials),
            "uv_layers": len(obj.data.uv_layers),
        }
    finally:
        bm.free()


def _connected_boundary_loops(bm: bmesh.types.BMesh) -> list[list[bmesh.types.BMEdge]]:
    boundary = {edge for edge in bm.edges if edge.is_boundary and edge.link_faces}
    loops: list[list[bmesh.types.BMEdge]] = []
    while boundary:
        seed = boundary.pop()
        component = {seed}
        stack = [seed]
        while stack:
            edge = stack.pop()
            for vert in edge.verts:
                for linked in vert.link_edges:
                    if linked in boundary:
                        boundary.remove(linked)
                        component.add(linked)
                        stack.append(linked)
        loops.append(list(component))
    return loops


def _fill_small_holes(obj: bpy.types.Object, max_hole_edges: int) -> dict:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    boundary_vertices = []
    for edge in bm.edges:
        if edge.is_boundary and edge.link_faces:
            boundary_vertices.extend(edge.verts)
    if boundary_vertices:
        # Split-normal imports duplicate rim vertices, so connect coincident
        # boundary vertices before asking Blender to fill a closed loop.
        bmesh.ops.remove_doubles(bm, verts=list(set(boundary_vertices)), dist=1e-6)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
    loops = _connected_boundary_loops(bm)
    fillable: list[list[bmesh.types.BMEdge]] = []
    skipped: list[int] = []
    for loop in sorted(loops, key=len):
        degrees: dict[int, int] = {}
        for edge in loop:
            for vert in edge.verts:
                degrees[vert.index] = degrees.get(vert.index, 0) + 1
        is_closed_loop = len(loop) >= 3 and all(value == 2 for value in degrees.values())
        if is_closed_loop and len(loop) <= max_hole_edges:
            fillable.append(loop)
        else:
            skipped.append(len(loop))
    added_faces = 0
    filled_loops: list[int] = []
    for loop in fillable:
        before_faces = set(bm.faces)
        try:
            result = bmesh.ops.holes_fill(bm, edges=loop, sides=0)
            created = [face for face in result.get("faces", []) if face not in before_faces]
        except Exception:
            created = []
        if not created:
            # Explicit triangle fill keeps small planar holes recoverable even
            # when the general fill operator declines an irregular loop.
            try:
                result = bmesh.ops.triangle_fill(
                    bm,
                    edges=loop,
                    use_beauty=True,
                    use_dissolve=False,
                )
                created = [face for face in result.get("faces", []) if face not in before_faces and isinstance(face, bmesh.types.BMFace)]
            except Exception:
                created = []
        if created:
            added_faces += len(created)
            filled_loops.append(len(loop))
    if added_faces:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()
    return {
        "boundary_loops_found": len(loops),
        "fillable_loops": len(fillable),
        "filled_loops": filled_loops,
        "skipped_loop_sizes": skipped,
        "added_faces": added_faces,
        "texture_recheck_required": added_faces > 0,
        "max_hole_edges": max_hole_edges,
    }


def _recalculate_normals(obj: bpy.types.Object) -> dict:
    before: list[tuple[float, float, float]] = []
    for poly in obj.data.polygons:
        before.append((float(poly.normal.x), float(poly.normal.y), float(poly.normal.z)))
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    changed = 0
    for idx, poly in enumerate(obj.data.polygons):
        if idx >= len(before):
            changed += 1
            continue
        dot = before[idx][0] * poly.normal.x + before[idx][1] * poly.normal.y + before[idx][2] * poly.normal.z
        if dot < 0.999:
            changed += 1
    return {"faces_checked": len(obj.data.polygons), "normals_changed": changed}


def _decimate(obj: bpy.types.Object, ratio: float) -> dict:
    before = _mesh_metrics(obj)
    if obj.data.shape_keys is not None:
        raise RuntimeError(f"{obj.name} 含形态键，首版不自动减面")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    modifier = obj.modifiers.new("WAS_SafeDecimate", "DECIMATE")
    modifier.decimate_type = "COLLAPSE"
    modifier.ratio = ratio
    modifier.use_collapse_triangulate = True
    try:
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    except Exception as exc:
        if modifier.name in obj.modifiers:
            obj.modifiers.remove(modifier)
        raise RuntimeError(f"{obj.name} 减面应用失败: {exc}") from exc
    obj.data.update()
    after = _mesh_metrics(obj)
    return {
        "ratio_requested": ratio,
        "triangles_before": before["triangles"],
        "triangles_after": after["triangles"],
        "reduced_triangles": before["triangles"] - after["triangles"],
        "vertices_before": before["vertices"],
        "vertices_after": after["vertices"],
    }


def _skin_validation(scene: bpy.types.Scene, arm: bpy.types.Object | None) -> dict:
    if arm is None:
        return {"skinned_meshes": 0, "unweighted_vertices": 0, "max_influences": 0, "invalid_groups": 0}
    bone_names = {bone.name for bone in arm.data.bones}
    mesh_objects = [obj for obj in scene.objects if obj.type == "MESH"]
    skinned = [
        obj for obj in mesh_objects
        if any(mod.type == "ARMATURE" and mod.object == arm for mod in obj.modifiers)
    ]
    if not skinned:
        return {"skinned_meshes": 0, "unweighted_vertices": 0, "max_influences": 0, "invalid_groups": 0}
    unweighted = 0
    max_influences = 0
    invalid_groups = 0
    for obj in skinned:
        group_names = {group.index: group.name for group in obj.vertex_groups}
        valid_indices = {
            index for index, name in group_names.items()
            if name in bone_names or name.startswith("WAS_Bake_")
        }
        invalid_groups += sum(1 for name in group_names.values() if name not in bone_names and not name.startswith("WAS_Bake_"))
        for vert in obj.data.vertices:
            weights = [group.weight for group in vert.groups if group.weight > 1e-8 and group.group in valid_indices]
            if not weights:
                unweighted += 1
            max_influences = max(max_influences, len(weights))
    return {
        "skinned_meshes": len(skinned),
        "unweighted_vertices": unweighted,
        "max_influences": max_influences,
        "invalid_groups": invalid_groups,
    }


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict = {
        "ok": False,
        "tool": "blender_mesh_repair",
        "blender_version": bpy.app.version_string,
        "operations": [],
        "warnings": [],
    }
    try:
        input_glb = Path(cfg["input_glb"]).resolve()
        output_glb = Path(cfg["output_glb"]).resolve()
        output_glb.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        source_blend = Path(cfg["source_blend"]).resolve() if cfg.get("source_blend") else None
        fill_holes = bool(cfg.get("fill_holes", False))
        recalc_normals = bool(cfg.get("recalc_normals", False))
        decimate = bool(cfg.get("decimate", False))
        if not (fill_holes or recalc_normals or decimate):
            raise RuntimeError("至少选择一种网格修复或减面操作")
        decimate_ratio = float(cfg.get("decimate_ratio", 0.5))
        if not math.isfinite(decimate_ratio) or decimate_ratio < 0.05 or decimate_ratio > 0.95:
            raise ValueError("减面比例必须在 0.05–0.95 之间")
        max_hole_edges = int(cfg.get("max_hole_edges", 64))
        if max_hole_edges < 3 or max_hole_edges > 512:
            raise ValueError("max_hole_edges 必须在 3–512 之间")

        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(input_glb))
        scene = bpy.context.scene
        mesh_objects = [obj for obj in scene.objects if obj.type == "MESH"]
        if not mesh_objects:
            raise RuntimeError("输入 GLB 不含网格对象")
        armatures = [obj for obj in scene.objects if obj.type == "ARMATURE"]
        arm = max(armatures, key=lambda obj: len(obj.data.bones)) if armatures else None

        per_mesh: list[dict] = []
        total_added_faces = 0
        total_normals_changed = 0
        total_reduced = 0
        total_filled_loops = 0
        for obj in mesh_objects:
            before = _mesh_metrics(obj)
            entry: dict = {
                "mesh_object": obj.name,
                "before": before,
                "fill": None,
                "normals": None,
                "decimate": None,
            }
            if fill_holes:
                fill_result = _fill_small_holes(obj, max_hole_edges)
                entry["fill"] = fill_result
                total_added_faces += int(fill_result["added_faces"])
                total_filled_loops += len(fill_result["filled_loops"])
            if recalc_normals:
                normal_result = _recalculate_normals(obj)
                entry["normals"] = normal_result
                total_normals_changed += int(normal_result["normals_changed"])
            if decimate:
                decimate_result = _decimate(obj, decimate_ratio)
                entry["decimate"] = decimate_result
                total_reduced += int(decimate_result["reduced_triangles"])
            entry["after"] = _mesh_metrics(obj)
            if entry["after"]["materials"] < before["materials"]:
                raise RuntimeError(f"{obj.name} 修复后材质槽数量减少")
            if entry["after"]["uv_layers"] < before["uv_layers"]:
                raise RuntimeError(f"{obj.name} 修复后 UV 层丢失")
            per_mesh.append(entry)

        changed = total_added_faces > 0 or total_normals_changed > 0 or total_reduced > 0
        if fill_holes and total_added_faces > 0:
            report["operations"].append("fill_holes")
            report["warnings"].append("已生成新面，贴图 UV 需要目视复查")
        if recalc_normals and total_normals_changed > 0:
            report["operations"].append("recalc_normals")
        if decimate and total_reduced > 0:
            report["operations"].append("decimate")
            report["warnings"].append("安全减面仅改变新版本，不覆盖原始文件；请复检轮廓和蒙皮")
        if not changed:
            raise RuntimeError("所选操作没有产生可验证的网格变化，未创建新版本")
        if decimate and total_reduced <= 0:
            raise RuntimeError("减面未减少任何三角面")
        if fill_holes and total_added_faces <= 0:
            report["warnings"].append("未找到符合上限的闭合小孔洞")

        skin = _skin_validation(scene, arm) if arm else {
            "skinned_meshes": 0,
            "unweighted_vertices": 0,
            "max_influences": 0,
            "invalid_groups": 0,
        }
        if skin["unweighted_vertices"] > 0 or skin["invalid_groups"] > 0:
            raise RuntimeError(
                f"修复后蒙皮校验失败：未绑定顶点 {skin['unweighted_vertices']}，非法权重组 {skin['invalid_groups']}"
            )
        if skin["max_influences"] > 4:
            raise RuntimeError(f"修复后最大权重影响数超过 4：{skin['max_influences']}")

        if source_blend:
            try:
                bpy.ops.file.pack_all()
            except Exception:
                pass
            bpy.ops.wm.save_as_mainfile(filepath=str(source_blend), check_existing=False)
        bpy.ops.export_scene.gltf(
            filepath=str(output_glb),
            export_format="GLB",
            export_skins=True,
            export_animations=True,
            export_animation_mode="ACTIONS",
            export_nla_strips=True,
            export_texcoords=True,
            export_normals=True,
            export_materials="EXPORT",
            export_extras=True,
        )
        report.update({
            "ok": True,
            "input_glb": str(input_glb),
            "output_glb": str(output_glb),
            "source_blend": str(source_blend) if source_blend else None,
            "per_mesh": per_mesh,
            "changes": {
                "added_faces": total_added_faces,
                "filled_loops": total_filled_loops,
                "normals_changed": total_normals_changed,
                "reduced_triangles": total_reduced,
            },
            "skin_validation": skin,
        })
    except Exception as exc:  # noqa: BLE001
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-4000:]})
        print("WAS_BLENDER_REPAIR_ERROR", str(exc), flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BLENDER_REPAIR_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
