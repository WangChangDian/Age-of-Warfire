"""Reusable Blender-side high-detail procedural modeling helpers for the Style Kit."""

from __future__ import annotations

import math
from typing import Callable, Iterable, Sequence

import bmesh
import bpy
from mathutils import Euler, Vector


def activate(obj: bpy.types.Object) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def apply_modifier(obj: bpy.types.Object, modifier: bpy.types.Modifier) -> None:
    activate(obj)
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def finalize_modifiers(
    obj: bpy.types.Object,
    *,
    solidify: float = 0.0,
    bevel: float = 0.0,
    bevel_segments: int = 2,
    subsurf: int = 0,
    shade_smooth: bool = True,
) -> bpy.types.Object:
    """Apply an inspectable, recorded modifier stack and keep mesh UV layers intact."""
    stack: list[str] = []
    if solidify > 0.0:
        mod = obj.modifiers.new("R4A_Solidify", "SOLIDIFY")
        mod.thickness = float(solidify)
        mod.offset = 0.0
        mod.use_even_offset = True
        apply_modifier(obj, mod)
        stack.append(f"Solidify(thickness={solidify:.4f})")
    if bevel > 0.0:
        mod = obj.modifiers.new("R4A_Bevel", "BEVEL")
        mod.width = float(bevel)
        mod.segments = int(bevel_segments)
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(28.0)
        apply_modifier(obj, mod)
        stack.append(f"Bevel(width={bevel:.4f},segments={bevel_segments})")
    if subsurf > 0:
        mod = obj.modifiers.new("R4A_Subdivision", "SUBSURF")
        mod.subdivision_type = "CATMULL_CLARK"
        mod.levels = int(subsurf)
        mod.render_levels = int(subsurf)
        mod.show_only_control_edges = False
        apply_modifier(obj, mod)
        stack.append(f"SubdivisionSurface(levels={subsurf})")
    if shade_smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True
    obj["r4a_applied_modifier_stack"] = " -> ".join(stack) if stack else "none"
    return obj


def _assign_vertex_uvs(mesh: bpy.types.Mesh, vertex_uvs: Sequence[tuple[float, float]] | None) -> None:
    if not vertex_uvs:
        return
    uv_layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")
    uv_data = uv_layer.data
    for poly in mesh.polygons:
        for loop_index in poly.loop_indices:
            vi = mesh.loops[loop_index].vertex_index
            uv = vertex_uvs[vi] if vi < len(vertex_uvs) else (0.0, 0.0)
            uv_data[loop_index].uv = (float(uv[0]), float(uv[1]))


def ensure_uv_layer(obj: bpy.types.Object, *, smart_project: bool = False) -> bpy.types.Object:
    mesh = obj.data
    if len(mesh.uv_layers) == 0:
        mesh.uv_layers.new(name="UVMap")
    for idx, layer in enumerate(mesh.uv_layers):
        if layer.name != "UVMap" and idx == 0:
            if mesh.uv_layers.get("UVMap") is None:
                layer.name = "UVMap"
    if smart_project:
        activate(obj)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        try:
            bpy.ops.uv.smart_project(
                angle_limit=math.radians(66.0),
                island_margin=0.015,
                area_weight=0.0,
                correct_aspect=True,
                scale_to_bounds=False,
            )
        except TypeError:
            bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.015)
        bpy.ops.object.mode_set(mode="OBJECT")
    return obj


def add_mesh_grid(
    name: str,
    vertices: Sequence[Vector],
    faces: Sequence[Sequence[int]],
    material: bpy.types.Material,
    *,
    vertex_uvs: Sequence[tuple[float, float]] | None = None,
    smooth: bool = True,
    solidify: float = 0.0,
    bevel: float = 0.0,
    bevel_segments: int = 2,
    subsurf: int = 0,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in vertices], [], [tuple(f) for f in faces])
    mesh.update(calc_edges=True)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    if bm.faces:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
    bm.free()
    mesh.update(calc_edges=True)
    obj = bpy.data.objects.new(name, mesh)
    (collection or bpy.context.collection).objects.link(obj)
    mesh.materials.append(material)
    _assign_vertex_uvs(mesh, vertex_uvs)
    finalize_modifiers(
        obj,
        solidify=solidify,
        bevel=bevel,
        bevel_segments=bevel_segments,
        subsurf=subsurf,
        shade_smooth=smooth,
    )
    if not obj.data.uv_layers:
        ensure_uv_layer(obj, smart_project=True)
    return obj


def ring_loft_z(
    name: str,
    rings: Sequence[tuple[float, float, float, float, float]],
    material: bpy.types.Material,
    *,
    segments: int = 28,
    radial_fn: Callable[[float, float, float, float], float] | None = None,
    uv_scale: tuple[float, float] = (1.0, 1.0),
    solidify: float = 0.0,
    bevel: float = 0.0,
    subsurf: int = 0,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """Closed elliptical loft along Z with explicit seam-safe UVs."""
    verts: list[Vector] = []
    uvs: list[tuple[float, float]] = []
    nrings = len(rings)
    for ridx, (z, cx, cy, rx, ry) in enumerate(rings):
        v = ridx / float(max(1, nrings - 1))
        for s in range(segments):
            a = math.tau * s / float(segments)
            r = radial_fn(a, z, rx, ry) if radial_fn else 0.0
            verts.append(Vector((cx + math.cos(a) * (rx + r), cy + math.sin(a) * (ry + r), z)))
            uvs.append((s / float(segments) * uv_scale[0], v * uv_scale[1]))
    faces: list[tuple[int, ...]] = []
    for ridx in range(nrings - 1):
        base = ridx * segments
        nxt = (ridx + 1) * segments
        for s in range(segments):
            s2 = (s + 1) % segments
            faces.append((base + s, base + s2, nxt + s2, nxt + s))
    # End caps share ring coordinates in UV (small cap islands are acceptable for subtle grain).
    for ridx, reverse in ((0, True), (nrings - 1, False)):
        z, cx, cy, rx, ry = rings[ridx]
        center_idx = len(verts)
        verts.append(Vector((cx, cy, z)))
        uvs.append((0.5 * uv_scale[0], (0.5 if ridx == 0 else 0.99) * uv_scale[1]))
        base = ridx * segments
        for s in range(segments):
            s2 = (s + 1) % segments
            faces.append((center_idx, base + s2, base + s) if reverse else (center_idx, base + s, base + s2))
    return add_mesh_grid(
        name,
        verts,
        faces,
        material,
        vertex_uvs=uvs,
        solidify=solidify,
        bevel=bevel,
        subsurf=subsurf,
        collection=collection,
    )


def tube_loft(
    name: str,
    samples: Sequence[tuple[Vector, float, float]],
    material: bpy.types.Material,
    *,
    segments: int = 16,
    radial_fn: Callable[[float, float, float], float] | None = None,
    uv_scale: tuple[float, float] = (1.0, 1.0),
    solidify: float = 0.0,
    bevel: float = 0.0,
    subsurf: int = 0,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """Closed variable-radius tube along an arbitrary path with stable parallel frames."""
    if len(samples) < 2:
        raise ValueError("tube_loft requires at least two samples")
    centers = [Vector(sample[0]) for sample in samples]
    tangents: list[Vector] = []
    for idx in range(len(centers)):
        if idx == 0:
            tan = centers[1] - centers[0]
        elif idx == len(centers) - 1:
            tan = centers[-1] - centers[-2]
        else:
            tan = centers[idx + 1] - centers[idx - 1]
        tangents.append(tan.normalized())

    first_tan = tangents[0]
    ref = Vector((1.0, 0.0, 0.0)) if abs(first_tan.dot(Vector((1.0, 0.0, 0.0)))) < 0.9 else Vector((0.0, 1.0, 0.0))
    frames: list[tuple[Vector, Vector]] = []
    u_prev = (ref - first_tan * ref.dot(first_tan)).normalized()
    for tan in tangents:
        u = (u_prev - tan * u_prev.dot(tan)).normalized()
        v = tan.cross(u).normalized()
        frames.append((u, v))
        u_prev = u

    verts: list[Vector] = []
    uvs: list[tuple[float, float]] = []
    n = len(samples)
    for idx, ((center, rx, ry), (u_axis, v_axis)) in enumerate(zip(samples, frames)):
        c = Vector(center)
        vcoord = idx / float(n - 1)
        for s in range(segments):
            a = math.tau * s / float(segments)
            r = radial_fn(a, idx / float(max(1, n - 1)), rx) if radial_fn else 0.0
            verts.append(c + u_axis * math.cos(a) * (rx + r) + v_axis * math.sin(a) * (ry + r))
            uvs.append((s / float(segments) * uv_scale[0], vcoord * uv_scale[1]))
    faces: list[tuple[int, ...]] = []
    for idx in range(n - 1):
        base = idx * segments
        nxt = (idx + 1) * segments
        for s in range(segments):
            s2 = (s + 1) % segments
            faces.append((base + s, base + s2, nxt + s2, nxt + s))
    for idx, reverse in ((0, True), (n - 1, False)):
        c = Vector(samples[idx][0])
        ci = len(verts)
        verts.append(c)
        uvs.append((0.5 * uv_scale[0], 0.01 if idx == 0 else 0.99 * uv_scale[1]))
        base = idx * segments
        for s in range(segments):
            s2 = (s + 1) % segments
            faces.append((ci, base + s2, base + s) if reverse else (ci, base + s, base + s2))
    return add_mesh_grid(
        name,
        verts,
        faces,
        material,
        vertex_uvs=uvs,
        solidify=solidify,
        bevel=bevel,
        subsurf=subsurf,
        collection=collection,
    )


def ellipsoid(
    name: str,
    center: Sequence[float] | Vector,
    radii: Sequence[float] | Vector,
    material: bpy.types.Material,
    *,
    segments: int = 24,
    rings: int = 14,
    rotation: Sequence[float] | Euler | None = None,
    uv_scale: tuple[float, float] = (1.0, 1.0),
    subsurf: int = 0,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    c = Vector(center)
    rx, ry, rz = float(radii[0]), float(radii[1]), float(radii[2])
    rot = rotation.to_matrix() if isinstance(rotation, Euler) else Euler(rotation or (0.0, 0.0, 0.0), "XYZ").to_matrix()
    verts: list[Vector] = []
    uvs: list[tuple[float, float]] = []
    for r in range(rings + 1):
        v = r / float(rings)
        phi = math.pi * v
        z = math.cos(phi)
        radial = math.sin(phi)
        for s in range(segments):
            u = s / float(segments)
            theta = math.tau * u
            local = Vector((rx * radial * math.cos(theta), ry * radial * math.sin(theta), rz * z))
            verts.append(c + rot @ local)
            uvs.append((u * uv_scale[0], (1.0 - v) * uv_scale[1]))
    faces: list[tuple[int, ...]] = []
    for r in range(rings):
        row = r * segments
        nxt = (r + 1) * segments
        for s in range(segments):
            s2 = (s + 1) % segments
            if r == 0:
                faces.append((row + s, nxt + s, nxt + s2))
            elif r == rings - 1:
                faces.append((row + s, nxt + s, row + s2))
            else:
                faces.append((row + s, nxt + s, nxt + s2, row + s2))
    return add_mesh_grid(
        name,
        verts,
        faces,
        material,
        vertex_uvs=uvs,
        subsurf=subsurf,
        collection=collection,
    )


def cloth_grid(
    name: str,
    u_count: int,
    v_count: int,
    position_fn: Callable[[float, float], Vector],
    material: bpy.types.Material,
    *,
    thickness: float = 0.008,
    uv_scale: tuple[float, float] = (1.0, 1.0),
    bevel: float = 0.0,
    subsurf: int = 0,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    verts: list[Vector] = []
    uvs: list[tuple[float, float]] = []
    for vi in range(v_count + 1):
        v = vi / float(v_count)
        for ui in range(u_count + 1):
            u = ui / float(u_count)
            verts.append(Vector(position_fn(u, v)))
            uvs.append((u * uv_scale[0], v * uv_scale[1]))
    stride = u_count + 1
    faces: list[tuple[int, ...]] = []
    for vi in range(v_count):
        for ui in range(u_count):
            a = vi * stride + ui
            faces.append((a, a + 1, a + stride + 1, a + stride))
    return add_mesh_grid(
        name,
        verts,
        faces,
        material,
        vertex_uvs=uvs,
        solidify=thickness,
        bevel=bevel,
        subsurf=subsurf,
        collection=collection,
    )


def curve_tube(
    name: str,
    points: Sequence[Sequence[float] | Vector],
    radius: float,
    material: bpy.types.Material,
    *,
    radii: Sequence[float] | None = None,
    resolution_u: int = 4,
    bevel_resolution: int = 3,
    cyclic: bool = False,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """Create a textile/rope/lashing tube with Blender Curve objects, then freeze to mesh."""
    curve = bpy.data.curves.new(name + "_Curve", "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = int(resolution_u)
    curve.bevel_depth = float(radius)
    curve.bevel_resolution = int(bevel_resolution)
    curve.use_fill_caps = True
    spline = curve.splines.new("NURBS")
    spline.points.add(len(points) - 1)
    for idx, point in enumerate(points):
        p = Vector(point)
        spline.points[idx].co = (p.x, p.y, p.z, 1.0)
        if radii is not None and idx < len(radii):
            spline.points[idx].radius = float(radii[idx])
    spline.order_u = min(4, len(points))
    spline.use_endpoint_u = not cyclic
    spline.use_cyclic_u = cyclic
    obj = bpy.data.objects.new(name, curve)
    (collection or bpy.context.collection).objects.link(obj)
    activate(obj)
    bpy.ops.object.convert(target="MESH")
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.clear()
    obj.data.materials.append(material)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    ensure_uv_layer(obj, smart_project=True)
    obj["r4a_applied_modifier_stack"] = f"Curve(bevel_depth={radius:.4f},resolution_u={resolution_u},bevel_res={bevel_resolution}) -> Mesh"
    return obj


def join_mesh_objects(objects: Sequence[bpy.types.Object], name: str) -> bpy.types.Object:
    if not objects:
        raise ValueError(f"no objects to join for {name}")
    for obj in objects:
        ensure_uv_layer(obj, smart_project=False)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    active = objects[0]
    bpy.context.view_layer.objects.active = active
    bpy.ops.object.join()
    result = bpy.context.object
    result.name = name
    result.data.name = name + "_Mesh"
    bpy.context.scene.cursor.location = (0.0, 0.0, 0.0)
    bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
    result.select_set(False)
    ensure_uv_layer(result, smart_project=False)
    return result


def backup_hidden_parts(objects: Sequence[bpy.types.Object], collection_name: str = "R4A_SOURCE_PARTS") -> bpy.types.Collection:
    """Keep unjoined editable source parts in a hidden collection inside the .blend."""
    source_coll = bpy.data.collections.get(collection_name)
    if source_coll is None:
        source_coll = bpy.data.collections.new(collection_name)
        bpy.context.scene.collection.children.link(source_coll)
    source_coll.hide_render = True
    source_coll.hide_viewport = True
    for src in objects:
        copied = src.copy()
        copied.data = src.data.copy()
        copied.name = "SRC_" + src.name
        copied.animation_data_clear()
        source_coll.objects.link(copied)
        copied.hide_render = True
        try:
            copied.hide_set(True)
        except RuntimeError:
            pass
    return source_coll


def triangle_count(obj: bpy.types.Object) -> int:
    mesh = obj.data
    if not isinstance(mesh, bpy.types.Mesh):
        return 0
    return int(sum(max(0, len(poly.vertices) - 2) for poly in mesh.polygons))


def uv_coverage_audit(obj: bpy.types.Object) -> dict[str, object]:
    mesh = obj.data
    layers = [layer.name for layer in mesh.uv_layers]
    if not mesh.uv_layers or not mesh.loops:
        return {"layer_names": layers, "loop_count": len(mesh.loops), "mapped_loops": 0, "coverage": 0.0, "uv_min": None, "uv_max": None, "nondegenerate_faces": 0}
    uv_layer = mesh.uv_layers.active or mesh.uv_layers[0]
    mapped = 0
    min_u = min_v = 1e9
    max_u = max_v = -1e9
    for loop in mesh.loops:
        uv = uv_layer.data[loop.index].uv
        u, v = float(uv.x), float(uv.y)
        if math.isfinite(u) and math.isfinite(v):
            mapped += 1
            min_u = min(min_u, u)
            max_u = max(max_u, u)
            min_v = min(min_v, v)
            max_v = max(max_v, v)
    nondeg = 0
    for poly in mesh.polygons:
        loop_ids = list(poly.loop_indices)
        if len(loop_ids) < 3:
            continue
        area2 = 0.0
        p0 = uv_layer.data[loop_ids[0]].uv
        for idx in range(1, len(loop_ids) - 1):
            p1 = uv_layer.data[loop_ids[idx]].uv
            p2 = uv_layer.data[loop_ids[idx + 1]].uv
            area2 += abs((p1.x - p0.x) * (p2.y - p0.y) - (p1.y - p0.y) * (p2.x - p0.x))
        if area2 > 1e-10:
            nondeg += 1
    return {
        "layer_names": layers,
        "loop_count": len(mesh.loops),
        "mapped_loops": mapped,
        "coverage": round(mapped / float(max(1, len(mesh.loops))), 6),
        "uv_min": [round(min_u, 5), round(min_v, 5)] if mapped else None,
        "uv_max": [round(max_u, 5), round(max_v, 5)] if mapped else None,
        "nondegenerate_faces": nondeg,
    }
