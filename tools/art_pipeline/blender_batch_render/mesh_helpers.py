"""Small procedural mesh/material helpers for original Warfire P0 prototype assets."""

from __future__ import annotations

import math
import random
from typing import Iterable

import bpy
from mathutils import Vector

from camera_rig import hex_to_linear, srgb_to_linear

_MATERIALS: dict[str, bpy.types.Material] = {}


def _clear_cache() -> None:
    _MATERIALS.clear()


def _get_principled_node(mat: bpy.types.Material) -> bpy.types.Node:
    nt = mat.node_tree
    if nt is None:
        mat.use_nodes = True
        nt = mat.node_tree
    for node in nt.nodes:
        if node.bl_idname == "ShaderNodeBsdfPrincipled":
            return node
    raise RuntimeError(f"material {mat.name!r} has no Principled BSDF node")


def _set_input(node: bpy.types.Node, name: str, value) -> None:
    socket = node.inputs.get(name)
    if socket is not None:
        socket.default_value = value


def make_material(
    name: str,
    color: str | tuple[float, float, float],
    *,
    roughness: float = 0.78,
    metallic: float = 0.0,
    noise_scale: float | None = None,
    noise_strength: float = 0.12,
    noise_detail: float = 3.0,
    noise_offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
    emission_strength: float = 0.0,
    alpha: float = 1.0,
) -> bpy.types.Material:
    key = "|".join(
        [
            name,
            str(color),
            f"{roughness:.3f}",
            f"{metallic:.3f}",
            str(noise_scale),
            f"{noise_strength:.3f}",
            f"{noise_detail:.2f}",
            str(noise_offset),
            f"{emission_strength:.3f}",
            f"{alpha:.3f}",
        ]
    )
    cached = _MATERIALS.get(key)
    if cached is not None and cached.name in bpy.data.materials:
        return cached

    base = hex_to_linear(color) if isinstance(color, str) else srgb_to_linear(color)
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (base[0], base[1], base[2], alpha)
    mat.roughness = roughness
    mat.metallic = metallic
    principled = _get_principled_node(mat)
    _set_input(principled, "Base Color", (base[0], base[1], base[2], 1.0))
    _set_input(principled, "Roughness", roughness)
    _set_input(principled, "Metallic", metallic)
    _set_input(principled, "Alpha", alpha)
    if emission_strength > 0.0:
        _set_input(principled, "Emission Color", (base[0], base[1], base[2], 1.0))
        _set_input(principled, "Emission Strength", emission_strength)

    if noise_scale is not None:
        nt = mat.node_tree
        texcoord = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.noise_dimensions = "3D"
        _set_input(noise, "Scale", noise_scale)
        _set_input(noise, "Detail", noise_detail)
        _set_input(noise, "Roughness", 0.62)
        _set_input(noise, "Distortion", 0.15)
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.28
        ramp.color_ramp.elements[1].position = 0.72
        dark = tuple(max(0.0, c * (1.0 - noise_strength)) for c in base)
        light = tuple(min(1.0, c * (1.0 + noise_strength)) for c in base)
        ramp.color_ramp.elements[0].color = (dark[0], dark[1], dark[2], 1.0)
        ramp.color_ramp.elements[1].color = (light[0], light[1], light[2], 1.0)
        if noise_offset != (0.0, 0.0, 0.0):
            mapping = nt.nodes.new("ShaderNodeMapping")
            mapping.inputs["Location"].default_value = noise_offset
            nt.links.new(texcoord.outputs["Generated"], mapping.inputs["Vector"])
            nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
        else:
            nt.links.new(texcoord.outputs["Generated"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], principled.inputs["Base Color"])
        bump = nt.nodes.new("ShaderNodeBump")
        _set_input(bump, "Strength", min(0.35, noise_strength * 1.4))
        _set_input(bump, "Distance", 0.06)
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], principled.inputs["Normal"])

    if alpha < 1.0 and hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    _MATERIALS[key] = mat
    return mat


def make_emission_mask_material() -> bpy.types.Material:
    name = "P0_TeamMaskWhiteEmission"
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    if nt is None:
        mat.use_nodes = True
        nt = mat.node_tree
    nt.nodes.clear()
    emission = nt.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    emission.inputs["Strength"].default_value = 1.0
    output = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return mat


def make_shadow_material(color_hex: str = "#3E2A1E", opacity: float = 0.42) -> bpy.types.Material:
    name = "P0_SoftShadowRadial"
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    base = hex_to_linear(color_hex)
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    if nt is None:
        mat.use_nodes = True
        nt = mat.node_tree
    nt.nodes.clear()
    texcoord = nt.nodes.new("ShaderNodeTexCoord")
    gradient = nt.nodes.new("ShaderNodeTexGradient")
    gradient.gradient_type = "SPHERICAL"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[1].position = 0.86
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    emission = nt.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (base[0], base[1], base[2], 1.0)
    emission.inputs["Strength"].default_value = 0.55
    transparent = nt.nodes.new("ShaderNodeBsdfTransparent")
    multiply = nt.nodes.new("ShaderNodeMath")
    multiply.operation = "MULTIPLY"
    multiply.inputs[1].default_value = opacity
    mix = nt.nodes.new("ShaderNodeMixShader")
    output = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(texcoord.outputs["Generated"], gradient.inputs["Vector"])
    nt.links.new(gradient.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], multiply.inputs[0])
    nt.links.new(multiply.outputs[0], mix.inputs[0])
    nt.links.new(transparent.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emission.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], output.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    return mat


def assign_material(obj: bpy.types.Object, material: bpy.types.Material) -> None:
    obj.data.materials.clear()
    obj.data.materials.append(material)


def set_smooth(obj: bpy.types.Object, smooth: bool = True) -> None:
    if not hasattr(obj.data, "polygons"):
        return
    for poly in obj.data.polygons:
        poly.use_smooth = smooth


def apply_rotation_and_scale(obj: bpy.types.Object) -> None:
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    obj.select_set(False)


def add_bevel(obj: bpy.types.Object, width: float = 0.03, segments: int = 2) -> None:
    if width <= 0.0:
        return
    mod = obj.modifiers.new(name="P0_Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    obj.select_set(False)


def create_box(
    name: str,
    location: tuple[float, float, float] | Vector,
    dimensions: tuple[float, float, float],
    material: bpy.types.Material,
    *,
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel: float = 0.025,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.scale = Vector(dimensions)
    apply_rotation_and_scale(obj)
    assign_material(obj, material)
    add_bevel(obj, bevel, 2)
    return obj


def create_uv_sphere(
    name: str,
    location: tuple[float, float, float] | Vector,
    scale: tuple[float, float, float],
    material: bpy.types.Material,
    *,
    segments: int = 12,
    rings: int = 8,
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    smooth: bool = True,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=segments,
        ring_count=rings,
        radius=1.0,
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.object
    obj.name = name
    obj.scale = Vector(scale)
    apply_rotation_and_scale(obj)
    assign_material(obj, material)
    set_smooth(obj, smooth)
    return obj


def create_ico_sphere(
    name: str,
    location: tuple[float, float, float] | Vector,
    scale: tuple[float, float, float],
    material: bpy.types.Material,
    *,
    subdivisions: int = 2,
    irregular: float = 0.0,
    seed: int = 0,
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    smooth: bool = False,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_ico_sphere_add(
        subdivisions=subdivisions,
        radius=1.0,
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.object
    obj.name = name
    obj.scale = Vector(scale)
    apply_rotation_and_scale(obj)
    if irregular > 0.0:
        rng = random.Random(seed)
        for vert in obj.data.vertices:
            vert.co *= 1.0 + rng.uniform(-irregular, irregular)
    assign_material(obj, material)
    set_smooth(obj, smooth)
    return obj


def create_cone(
    name: str,
    location: tuple[float, float, float] | Vector,
    radius_bottom: float,
    radius_top: float,
    depth: float,
    material: bpy.types.Material,
    *,
    vertices: int = 12,
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    smooth: bool = True,
    bevel: float = 0.0,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cone_add(
        vertices=vertices,
        radius1=radius_bottom,
        radius2=radius_top,
        depth=depth,
        end_fill_type="NGON",
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.object
    obj.name = name
    apply_rotation_and_scale(obj)
    assign_material(obj, material)
    set_smooth(obj, smooth)
    if bevel > 0.0:
        add_bevel(obj, bevel, 1)
    return obj


def create_cone_between(
    name: str,
    start: tuple[float, float, float] | Vector,
    end: tuple[float, float, float] | Vector,
    radius_start: float,
    radius_end: float,
    material: bpy.types.Material,
    *,
    vertices: int = 10,
    smooth: bool = True,
) -> bpy.types.Object:
    p0 = Vector(start)
    p1 = Vector(end)
    delta = p1 - p0
    length = delta.length
    if length <= 1e-6:
        raise ValueError(f"cone_between zero length for {name}")
    midpoint = (p0 + p1) * 0.5
    bpy.ops.mesh.primitive_cone_add(
        vertices=vertices,
        radius1=radius_start,
        radius2=radius_end,
        depth=length,
        end_fill_type="NGON",
        location=midpoint,
    )
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = Vector((0.0, 0.0, 1.0)).rotation_difference(delta.normalized()).to_euler()
    apply_rotation_and_scale(obj)
    assign_material(obj, material)
    set_smooth(obj, smooth)
    return obj


def create_torus(
    name: str,
    location: tuple[float, float, float] | Vector,
    major_radius: float,
    minor_radius: float,
    material: bpy.types.Material,
    *,
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    major_segments: int = 16,
    minor_segments: int = 6,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_torus_add(
        major_radius=major_radius,
        minor_radius=minor_radius,
        major_segments=major_segments,
        minor_segments=minor_segments,
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.object
    obj.name = name
    obj.scale = Vector(scale)
    apply_rotation_and_scale(obj)
    assign_material(obj, material)
    set_smooth(obj, True)
    return obj


def create_plane(
    name: str,
    location: tuple[float, float, float] | Vector,
    size: float,
    material: bpy.types.Material,
    *,
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_plane_add(size=size, location=location, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    apply_rotation_and_scale(obj)
    assign_material(obj, material)
    return obj


def assign_bone_group(obj: bpy.types.Object, bone_name: str) -> None:
    group = obj.vertex_groups.get(bone_name) or obj.vertex_groups.new(name=bone_name)
    group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")


def join_objects(objs: list[bpy.types.Object], name: str, *, origin_to_cursor: bool = True) -> bpy.types.Object:
    if not objs:
        raise ValueError(f"no objects to join for {name}")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)
    active = objs[0]
    bpy.context.view_layer.objects.active = active
    bpy.ops.object.join()
    result = bpy.context.object
    result.name = name
    if origin_to_cursor:
        bpy.context.scene.cursor.location = (0.0, 0.0, 0.0)
        bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
    result.select_set(False)
    return result


def add_mesh_object(name: str, vertices: list[Vector], faces: list[tuple[int, ...]], material: bpy.types.Material) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in vertices], [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    assign_material(obj, material)
    return obj


def create_radial_shadow(
    name: str,
    center: tuple[float, float, float] | Vector,
    radius_x: float,
    radius_y: float,
    *,
    material: bpy.types.Material | None = None,
    rotation_z: float = 0.0,
) -> bpy.types.Object:
    mat = material or make_shadow_material()
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(center[0], center[1], 0.015), rotation=(0.0, 0.0, rotation_z))
    obj = bpy.context.object
    obj.name = name
    obj.scale = Vector((radius_x * 2.0, radius_y * 2.0, 1.0))
    apply_rotation_and_scale(obj)
    assign_material(obj, mat)
    return obj

def add_solidify(obj: bpy.types.Object, thickness: float = 0.01, offset: float = 0.0) -> None:
    mod = obj.modifiers.new(name="P0_Solidify", type="SOLIDIFY")
    mod.thickness = thickness
    mod.offset = offset
    mod.use_even_offset = True
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    obj.select_set(False)


def join_and_voxel_remesh(
    objs: list[bpy.types.Object],
    name: str,
    *,
    voxel_size: float = 0.02,
    smooth_iterations: int = 2,
    smooth_factor: float = 0.18,
) -> bpy.types.Object:
    """Fuse overlapping organic volumes into one continuous watertight low-poly mesh."""
    obj = join_objects(objs, name, origin_to_cursor=True)
    remesh = obj.modifiers.new(name="P0_VoxelRemesh", type="REMESH")
    remesh.mode = "VOXEL"
    remesh.voxel_size = voxel_size
    remesh.use_remove_disconnected = False
    remesh.use_smooth_shade = True
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=remesh.name)
    if smooth_iterations > 0:
        smooth = obj.modifiers.new(name="P0_Smooth", type="SMOOTH")
        smooth.factor = smooth_factor
        smooth.iterations = smooth_iterations
        bpy.ops.object.modifier_apply(modifier=smooth.name)
    obj.select_set(False)
    set_smooth(obj, True)
    return obj
