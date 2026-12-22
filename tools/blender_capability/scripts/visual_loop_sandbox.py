#!/usr/bin/env python3
"""BLD-CAP-03 independent CAP sandbox scene for the AI visual feedback loop.

Run inside Blender 5.3.1:
  Blender --background --factory-startup --python visual_loop_sandbox.py -- \
      <before|round1|after> <output_png> [<output_json>]

This script does NOT touch tools/art_pipeline assets or committed M1B-R3
evidence.  It builds a self-contained diorama (Egyptian-inspired guard, small
wayside shrine, palm, rocks, ground patches) whose quality toggles reproduce
the defects found in the round-1 visual audit and the fixes made in CAP
sandbox rounds 1 and 2.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
STAGE = ARGS[0] if ARGS else "before"
OUT_PNG = Path(ARGS[1]).resolve() if len(ARGS) > 1 else Path("/tmp/visual_loop.png")
OUT_JSON = Path(ARGS[2]).resolve() if len(ARGS) > 2 else None

PROFILES = {
    "before": {
        "head_scale": 1.28,
        "torso_h": 0.60,
        "leg_len": 0.58,
        "arm_len": 0.62,
        "shoulder_w": 0.36,
        "hand_scale": 1.25,
        "headdress_stripes": 3,
        "collar": False,
        "kilt_pleats": False,
        "material_detail": False,
        "roughness_variation": False,
        "lighting": "flat_sun",
        "contact_shadows": False,
        "team_sat": 0.35,
        "team_area": "small",
        "composition": "cluttered",
        "ortho_scale": 14.0,
        "camera_target": (-0.4, 0.4, 1.0),
        "exposure": 0.0,
        "look": "None",
        "background_sat": 1.0,
        "character_spacing": "tight",
    },
    "round1": {
        "head_scale": 0.94,
        "torso_h": 0.66,
        "leg_len": 0.78,
        "arm_len": 0.72,
        "shoulder_w": 0.44,
        "hand_scale": 0.95,
        "headdress_stripes": 7,
        "collar": True,
        "kilt_pleats": True,
        "material_detail": True,
        "roughness_variation": True,
        "lighting": "three_point",
        "contact_shadows": True,
        "team_sat": 0.95,
        "team_area": "medium",
        "composition": "clear",
        "ortho_scale": 11.8,
        "camera_target": (0.0, 0.0, 1.02),
        "exposure": 0.15,
        "look": "Medium High Contrast",
        "background_sat": 0.88,
        "character_spacing": "clear",
    },
    "after": {
        "head_scale": 0.90,
        "torso_h": 0.68,
        "leg_len": 0.82,
        "arm_len": 0.74,
        "shoulder_w": 0.45,
        "hand_scale": 0.92,
        "headdress_stripes": 8,
        "collar": True,
        "kilt_pleats": True,
        "material_detail": True,
        "roughness_variation": True,
        "lighting": "three_point_v2",
        "contact_shadows": True,
        "team_sat": 1.0,
        "team_area": "medium",
        "composition": "clear",
        "ortho_scale": 11.8,
        "camera_target": (-0.05, -0.05, 1.02),
        "exposure": 0.18,
        "look": "High Contrast",
        "background_sat": 0.72,
        "character_spacing": "clear",
        "round2": True,
    },
}


def srgb(hex_value):
    text = hex_value.lstrip("#")
    vals = [int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return tuple(lin(v) for v in vals) + (1.0,)


def saturate_color(rgba, factor):
    r, g, b, a = rgba
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return (max(0.0, min(1.0, lum + (r - lum) * factor)), max(0.0, min(1.0, lum + (g - lum) * factor)), max(0.0, min(1.0, lum + (b - lum) * factor)), a)


def make_material(name, color, roughness=0.7, metallic=0.0, noise_scale=8.0, bump=0.0, detail=True, specular=0.35, emission=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular
    if emission > 0 and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = color
        bsdf.inputs["Emission Strength"].default_value = emission
    if detail and bump > 0:
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = noise_scale
        noise.inputs["Detail"].default_value = 4.0
        noise.inputs["Roughness"].default_value = 0.62
        bump_node = nodes.new("ShaderNodeBump")
        bump_node.inputs["Strength"].default_value = bump
        bump_node.inputs["Distance"].default_value = 0.08
        links.new(noise.outputs["Fac"], bump_node.inputs["Height"])
        links.new(bump_node.outputs["Normal"], bsdf.inputs["Normal"])
        if detail:
            ramp = nodes.new("ShaderNodeValToRGB")
            base = color
            ramp.color_ramp.elements[0].position = 0.25
            ramp.color_ramp.elements[1].position = 0.75
            ramp.color_ramp.elements[0].color = (base[0] * 0.72, base[1] * 0.72, base[2] * 0.72, 1.0)
            ramp.color_ramp.elements[1].color = (min(1.0, base[0] * 1.12), min(1.0, base[1] * 1.12), min(1.0, base[2] * 1.12), 1.0)
            links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
            links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        if roughness > 0:
            # subtle roughness variation to avoid plastic uniformity
            rr = nodes.new("ShaderNodeMapRange")
            rr.inputs["From Min"].default_value = 0.0
            rr.inputs["From Max"].default_value = 1.0
            rr.inputs["To Min"].default_value = max(0.05, roughness - 0.12)
            rr.inputs["To Max"].default_value = min(1.0, roughness + 0.12)
            links.new(noise.outputs["Fac"], rr.inputs["Value"])
            links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])
    return mat


def add_mesh_obj(name, mesh, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), mat=None, smooth=True, bevel=0.0):
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rot
    obj.scale = scale
    if mat is not None:
        if len(obj.data.materials) == 0:
            obj.data.materials.append(mat)
        else:
            obj.data.materials[0] = mat
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        mod.limit_method = "ANGLE"
    return obj


def cube_obj(name, size, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), mat=None, bevel=0.03, smooth=False):
    bpy.ops.mesh.primitive_cube_add(size=size)
    obj = bpy.context.active_object
    obj.name = name
    obj.location = loc
    obj.scale = scale
    obj.rotation_euler = rot
    if mat:
        obj.data.materials.append(mat)
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


def sphere_obj(name, radius=1.0, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), mat=None, segs=24, rings=12):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=rings, radius=radius)
    obj = bpy.context.active_object
    obj.name = name
    obj.location = loc
    obj.scale = scale
    obj.rotation_euler = rot
    if mat:
        obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def cyl_obj(name, radius=1.0, depth=1.0, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), mat=None, verts=24, smooth=True):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth)
    obj = bpy.context.active_object
    obj.name = name
    obj.location = loc
    obj.scale = scale
    obj.rotation_euler = rot
    if mat:
        obj.data.materials.append(mat)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


def cone_obj(name, r1=1.0, r2=0.0, depth=1.0, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), mat=None, verts=24, smooth=True):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth)
    obj = bpy.context.active_object
    obj.name = name
    obj.location = loc
    obj.scale = scale
    obj.rotation_euler = rot
    if mat:
        obj.data.materials.append(mat)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


def torus_obj(name, major=1.0, minor=0.2, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), mat=None):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor, major_segments=28, minor_segments=8)
    obj = bpy.context.active_object
    obj.name = name
    obj.location = loc
    obj.scale = scale
    obj.rotation_euler = rot
    if mat:
        obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def make_ground_contact_shadow(loc, scale, strength=0.65):
    mat = bpy.data.materials.new("ContactShadow")
    mat.use_nodes = True
    mat.surface_render_method = "DITHERED"
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.035, 0.028, 0.025, 1.0)
    bsdf.inputs["Roughness"].default_value = 1.0
    tex = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.0, 1.0, 1.0)
    grad = nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (1, 1, 1, 1)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0, 0, 0, 1)
    links.new(tex.outputs["Object"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], grad.inputs["Vector"])
    links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Alpha"])
    bsdf.inputs["Alpha"].default_value = strength
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bpy.ops.mesh.primitive_plane_add(size=1.0)
    obj = bpy.context.active_object
    obj.name = "ContactShadowMesh"
    obj.location = (loc[0], loc[1], 0.012)
    obj.scale = (scale[0] * 2.2, scale[1] * 2.2, 1.0)
    obj.data.materials.append(mat)
    return obj


def build_scene(profile):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    detail = profile["material_detail"]

    # Palette (original procedural materials, Egyptian-inspired sandstone/lapis/terracotta/linen)
    m_sand = make_material("Sand", srgb("#C8AA70"), 0.88, noise_scale=18.0, bump=0.18 if detail else 0.0, detail=detail)
    m_sand_dark = make_material("SandDark", srgb("#B8965E"), 0.9, noise_scale=14.0, bump=0.15 if detail else 0.0, detail=detail)
    m_grass = make_material("Grass", srgb("#6F7F49"), 0.86, noise_scale=12.0, bump=0.12 if detail else 0.0, detail=detail)
    m_water = make_material("Water", srgb("#4A8486"), 0.22, noise_scale=16.0, bump=0.1 if detail else 0.0, detail=detail, specular=0.55)
    m_brick = make_material("Mudbrick", srgb("#B89B70"), 0.86, noise_scale=11.0, bump=0.22 if detail else 0.0, detail=detail)
    m_brick_dark = make_material("BrickDark", srgb("#8F7552"), 0.9, noise_scale=9.0, bump=0.2 if detail else 0.0, detail=detail)
    m_stone_trim = make_material("StoneTrim", srgb("#D2BC91"), 0.78, noise_scale=10.0, bump=0.12 if detail else 0.0, detail=detail)
    m_wood = make_material("PalmWood", srgb("#6E4829"), 0.72, noise_scale=20.0, bump=0.16 if detail else 0.0, detail=detail)
    m_leaf = make_material("PalmLeaf", srgb("#4D7A3A"), 0.66, noise_scale=6.0, bump=0.06 if detail else 0.0, detail=detail)
    m_leaf_light = make_material("PalmLeafLight", srgb("#6E9A49"), 0.62, noise_scale=5.0, bump=0.05 if detail else 0.0, detail=detail)
    r2 = bool(profile.get("round2"))
    m_skin = make_material("Skin", srgb("#9E6038" if r2 else "#A8663B"), 0.64 if r2 else 0.58, noise_scale=9.0, bump=0.13 if detail else 0.0, detail=detail)
    m_linen = make_material("Linen", srgb("#DED2B0" if r2 else "#E4D8B8"), 0.86 if r2 else 0.82, noise_scale=22.0, bump=0.14 if detail else 0.0, detail=detail)
    m_linen_shadow = make_material("LinenShade", srgb("#BFB18E"), 0.85, noise_scale=16.0, bump=0.08 if detail else 0.0, detail=detail)
    m_gold = make_material("Gold", srgb("#D8A744"), 0.34, metallic=0.75, noise_scale=8.0, bump=0.04 if detail else 0.0, detail=detail)
    m_bronze = make_material("Bronze", srgb("#8A6236"), 0.42, metallic=0.6, noise_scale=10.0, bump=0.04 if detail else 0.0, detail=detail)
    m_terracotta = make_material("Terracotta", srgb("#A95532"), 0.72, noise_scale=10.0, bump=0.1 if detail else 0.0, detail=detail)
    m_lapis = make_material("Lapis", srgb("#1E4E7A"), 0.55, noise_scale=8.0, bump=0.04 if detail else 0.0, detail=detail)
    m_cream = make_material("Cream", srgb("#EFE4C8"), 0.74, noise_scale=12.0, bump=0.04 if detail else 0.0, detail=detail)
    m_eye = make_material("Eye", srgb("#1B1512"), 0.35)
    m_team_blue = make_material("TeamBlue", saturate_color(srgb("#2877C8"), profile["team_sat"]), 0.55, noise_scale=8.0, detail=detail)
    m_team_red = make_material("TeamRed", saturate_color(srgb("#C43C2E"), profile["team_sat"]), 0.58, noise_scale=8.0, detail=detail)
    # Background saturation control by rgba scaling
    if profile["background_sat"] != 1.0:
        for mat in (m_sand, m_sand_dark, m_grass, m_water):
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            base = bsdf.inputs["Base Color"]
            orig = tuple(base.default_value)
            # neutral grey blend (desaturate) for background separation
            lum = 0.2126 * orig[0] + 0.7152 * orig[1] + 0.0722 * orig[2]
            f = profile["background_sat"]
            base.default_value = (lum + (orig[0] - lum) * f, lum + (orig[1] - lum) * f, lum + (orig[2] - lum) * f, 1.0)
            # If a ColorRamp is linked to Base Color, also desaturate its ends
            for link in list(mat.node_tree.links):
                if link.to_socket == base and link.from_node.type == "VALTORGB":
                    ramp = link.from_node
                    for el in ramp.color_ramp.elements:
                        c = tuple(el.color)
                        l2 = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
                        el.color = (l2 + (c[0] - l2) * f, l2 + (c[1] - l2) * f, l2 + (c[2] - l2) * f, 1.0)

    # Ground diorama: neutral base + sand/grass/water strips (simple original tiles)
    base_mat = make_material("Backdrop", srgb("#233A3B") if detail else srgb("#1E2628"), 0.95, detail=False)
    cube_obj("BackdropFloor", 1.0, loc=(0, 0, -0.10), scale=(18.0, 18.0, 0.08), mat=base_mat, bevel=0.0)
    # Main sand pad
    cube_obj("SandPad", 1.0, loc=(0, 0, 0.0), scale=(8.6, 7.2, 0.08), mat=m_sand, bevel=0.06)
    cube_obj("GrassPatch", 1.0, loc=(-2.2, -1.6, 0.045), scale=(3.8, 3.0, 0.05), mat=m_grass, bevel=0.05)
    cube_obj("WaterStrip", 1.0, loc=(2.9, 2.35, 0.035), scale=(3.2, 2.0, 0.045), mat=m_water, bevel=0.03)
    cube_obj("SandRidge", 1.0, loc=(-3.4, 2.2, 0.065), scale=(1.8, 1.4, 0.05), mat=m_sand_dark, bevel=0.05)

    # Small wayside shrine / pylon gate at back-right
    sx, sy = 2.0, 1.25
    cube_obj("ShrineBase", 1.0, loc=(sx, sy, 0.20), scale=(2.5, 1.6, 0.32), mat=m_brick_dark, bevel=0.05)
    cube_obj("ShrineStep", 1.0, loc=(sx, sy - 0.25, 0.44), scale=(1.9, 1.1, 0.16), mat=m_stone_trim, bevel=0.04)
    # two battered towers
    for side, dx in (("Left", -0.72), ("Right", 0.72)):
        cube_obj(f"Pylon{side}", 1.0, loc=(sx + dx, sy, 1.32), scale=(0.82, 0.82, 1.45), rot=(0, 0.07 * (-1 if dx < 0 else 1), 0), mat=m_brick, bevel=0.06)
        cube_obj(f"Pylon{side}Cornice", 1.0, loc=(sx + dx, sy, 2.12), scale=(0.96, 0.96, 0.18), mat=m_stone_trim, bevel=0.04)
        cube_obj(f"Pylon{side}Frieze", 1.0, loc=(sx + dx, sy - 0.425, 1.82), scale=(0.68, 0.06, 0.13), mat=m_lapis, bevel=0.02)
        cube_obj(f"Pylon{side}Band", 1.0, loc=(sx + dx, sy - 0.425, 1.18), scale=(0.68, 0.05, 0.09), mat=m_terracotta, bevel=0.015)
    cube_obj("ShrineDoor", 1.0, loc=(sx, sy - 0.36, 1.04), scale=(0.57, 0.16, 1.08), mat=m_brick_dark, bevel=0.03)
    cube_obj("ShrineLintel", 1.0, loc=(sx, sy - 0.47, 1.63), scale=(1.24, 0.12, 0.16), mat=m_stone_trim, bevel=0.03)
    cube_obj("ShrineRoofBeamL", 1.0, loc=(sx - 1.12, sy, 2.30), scale=(0.12, 1.75, 0.12), mat=m_wood, bevel=0.02)
    cube_obj("ShrineRoofBeamR", 1.0, loc=(sx + 1.12, sy, 2.30), scale=(0.12, 1.75, 0.12), mat=m_wood, bevel=0.02)
    for k in range(3):
        cube_obj(f"RoofSlat{k}", 1.0, loc=(sx, sy + 0.45 - k * 0.32, 2.36), scale=(1.8, 0.08, 0.07), mat=m_wood, bevel=0.02)
    # gate banners (team-color-ish lapis/terracotta)
    for side, dx in (("L", -0.50), ("R", 0.50)):
        cube_obj(f"Banner{side}", 1.0, loc=(sx + dx, sy - 0.48, 1.72), scale=(0.16, 0.035, 0.52), mat=m_terracotta if side == "L" else m_lapis, bevel=0.01)

    # Palm tree at left-back
    px, py = -2.55, 1.35
    trunk_pts = [(px, py, 0.0), (px + 0.10, py - 0.05, 0.62), (px + 0.26, py - 0.08, 1.25), (px + 0.40, py - 0.04, 1.88), (px + 0.46, py + 0.02, 2.45)]
    for idx in range(len(trunk_pts) - 1):
        p0 = Vector(trunk_pts[idx])
        p1 = Vector(trunk_pts[idx + 1])
        mid = (p0 + p1) * 0.5
        vec = p1 - p0
        rot = vec.to_track_quat("Z", "Y").to_euler()
        r_bottom = 0.20 - idx * 0.024
        cone_obj(f"PalmTrunk{idx}", r_bottom, max(0.10, r_bottom - 0.035), vec.length + 0.04, loc=tuple(mid), rot=tuple(rot), mat=m_wood, verts=16)
        torus_obj(f"PalmRing{idx}", major=r_bottom + 0.005, minor=0.022, loc=tuple(mid + Vector((0, 0, 0.01))), rot=tuple(rot), mat=m_brick_dark)
    crown = Vector(trunk_pts[-1])
    if r2:
        # Round-2 fix: replace flat plank-like fronds with tapered arched leaf blades (CAP sandbox geometry only).
        def make_frond(name, ang, length, width, droop, mat):
            segs = 8
            verts = []
            faces = []
            for k in range(segs + 1):
                t = k / segs
                x = length * t
                zshape = 0.38 * math.sin(math.pi * min(1.0, t * 1.15)) - droop * (t ** 2)
                half_w = width * (math.sin(math.pi * min(1.0, t * 1.05)) ** 0.55) * (1.0 - 0.45 * t) + 0.015
                # slight diamond cross-section for a blade with thickness
                verts.extend([(x, -half_w, zshape), (x, 0.0, zshape + 0.035), (x, half_w, zshape), (x, 0.0, zshape - 0.02)])
            for k in range(segs):
                b0 = k * 4
                b1 = (k + 1) * 4
                for q in range(4):
                    faces.append((b0 + q, b0 + (q + 1) % 4, b1 + (q + 1) % 4, b1 + q))
            faces.append((0, 1, 2, 3))
            tip = segs * 4
            faces.append((tip, tip + 3, tip + 2, tip + 1))
            me = bpy.data.meshes.new(name + "Mesh")
            me.from_pydata(verts, [], faces)
            me.update()
            obj = bpy.data.objects.new(name, me)
            bpy.context.collection.objects.link(obj)
            obj.location = (crown.x, crown.y, crown.z)
            obj.rotation_euler = (0.10, 0.0, ang)
            me.materials.append(mat)
            for p in me.polygons:
                p.use_smooth = True
            return obj

        for fi in range(11):
            ang = fi * math.tau / 11.0
            length = 1.55 + 0.18 * (fi % 3)
            width = 0.20 + 0.03 * (fi % 2)
            droop = 0.58 + 0.10 * (fi % 3)
            make_frond(f"Frond{fi}", ang, length, width, droop, m_leaf if fi % 2 == 0 else m_leaf_light)
    else:
        for fi in range(9):
            ang = fi * math.tau / 9.0
            tilt = 0.65 + 0.15 * (fi % 3)
            length = 1.45 + 0.15 * (fi % 2)
            dir_vec = Vector((math.cos(ang) * 0.8, math.sin(ang) * 0.8, 0.55))
            leaf = cube_obj(f"Frond{fi}", 1.0, loc=tuple(crown + dir_vec * (length * 0.45)), scale=(length, 0.24, 0.055), rot=(0.25, -tilt, ang), mat=m_leaf if fi % 2 == 0 else m_leaf_light, bevel=0.05, smooth=True)
            leaf.scale.y = 0.24
    # palm dates cluster
    for di in range(7):
        a = di * math.tau / 7
        sphere_obj(f"Date{di}", 0.10, loc=(crown.x + math.cos(a) * 0.30, crown.y + math.sin(a) * 0.30, crown.z - 0.30), mat=m_terracotta, segs=12, rings=6)
    # date cluster under crown
    torus_obj("DateBunch", major=0.28, minor=0.075, loc=(crown.x, crown.y, crown.z - 0.30), mat=m_terracotta)

    # Rocks at front left
    for ri, (rx, ry, rs) in enumerate([(-3.1, -1.35, 0.42), (-2.35, -1.85, 0.30), (-3.55, -1.75, 0.26)]):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rs)
        rock = bpy.context.active_object
        rock.name = f"Rock{ri}"
        rock.location = (rx, ry, rs * 0.62)
        rock.scale = (1.25, 0.95, 0.72)
        rock.rotation_euler = (0.2 * ri, 0.3, 0.8 * ri)
        rock.data.materials.append(m_brick if ri != 1 else m_brick_dark)
        for p in rock.data.polygons:
            p.use_smooth = False
        mod = rock.modifiers.new("Bevel", "BEVEL")
        mod.width = 0.025
        mod.segments = 1

    # Character builder
    def build_guard(name, origin, team_mat, scale=1.0, spear_angle=0.15, facing=0.0):
        ox, oy, oz = origin
        head_scale = profile["head_scale"]
        torso_h = profile["torso_h"]
        leg_len = profile["leg_len"]
        arm_len = profile["arm_len"]
        shoulder_w = profile["shoulder_w"]
        # Feet / sandals
        for side, sx in (("L", -0.17), ("R", 0.17)):
            cube_obj(f"{name}_Foot{side}", 1.0, loc=(ox + sx * scale, oy - 0.06 * scale, oz + 0.07 * scale), scale=(0.18 * scale, 0.36 * scale, 0.09 * scale), mat=m_bronze if detail else m_skin, bevel=0.08, smooth=True)
            cube_obj(f"{name}_SandalStrap{side}", 1.0, loc=(ox + sx * scale, oy - 0.04 * scale, oz + 0.115 * scale), scale=(0.15 * scale, 0.12 * scale, 0.03 * scale), mat=m_gold if detail else m_bronze, bevel=0.03)
        # Legs
        leg_top = oz + leg_len
        for side, sx in (("L", -0.155), ("R", 0.155)):
            cyl_obj(f"{name}_Leg{side}", 0.115 * scale, leg_len, loc=(ox + sx * scale, oy, oz + leg_len * 0.5 + 0.12), scale=(scale, scale, 1.0), mat=m_skin)
            sphere_obj(f"{name}_Knee{side}", 0.12 * scale, loc=(ox + sx * scale, oy - 0.02, oz + 0.12 + leg_len * 0.5), mat=m_skin, segs=16, rings=8)
        # Kilt (linen) with optional pleats and blue front panel
        kilt_top = leg_top + 0.06
        kilt_h = 0.48 + 0.08 * (1 if profile["kilt_pleats"] else 0)
        cyl_obj(f"{name}_Kilt", 0.30 * scale, 0.40 * scale, loc=(ox, oy, kilt_top), scale=(1.0, 0.82, 1.0), mat=m_linen, verts=28)
        cone_obj(f"{name}_KiltSkirt", 0.42 * scale, 0.31 * scale, kilt_h * scale, loc=(ox, oy, kilt_top - kilt_h * 0.32), scale=(1.0, 0.82, 1.0), mat=m_linen, verts=28)
        if profile["kilt_pleats"]:
            for k in range(7):
                ang = -0.95 + k * 0.32
                pxk = ox + math.sin(ang) * 0.35 * scale
                pyk = oy - math.cos(ang) * 0.30 * scale
                cube_obj(f"{name}_Pleat{k}", 1.0, loc=(pxk, pyk, kilt_top - kilt_h * 0.30), scale=(0.045 * scale, 0.04 * scale, kilt_h * 0.72 * scale), rot=(0, 0, ang), mat=m_linen_shadow, bevel=0.02, smooth=True)
        # Front panel and belt
        cube_obj(f"{name}_KiltPanel", 1.0, loc=(ox, oy - 0.30 * scale, kilt_top - kilt_h * 0.25), scale=(0.20 * scale, 0.05 * scale, kilt_h * 0.75 * scale), mat=m_lapis if detail else m_linen_shadow, bevel=0.03)
        if r2:
            cube_obj(f"{name}_KiltPanelTrim", 1.0, loc=(ox, oy - 0.328 * scale, kilt_top - kilt_h * 0.25), scale=(0.055 * scale, 0.02 * scale, kilt_h * 0.72 * scale), mat=m_gold, bevel=0.015)
            cube_obj(f"{name}_KiltHem", 1.0, loc=(ox, oy, kilt_top - kilt_h * 0.72), scale=(0.66 * scale, 0.52 * scale, 0.055 * scale), mat=m_linen_shadow, bevel=0.04)
        cube_obj(f"{name}_Belt", 1.0, loc=(ox, oy, kilt_top + 0.11 * scale), scale=(0.56 * scale, 0.46 * scale, 0.10 * scale), mat=team_mat if profile["team_area"] == "medium" else m_linen_shadow, bevel=0.04)
        if profile["team_area"] == "medium":
            cube_obj(f"{name}_Sash", 1.0, loc=(ox + 0.29 * scale, oy - 0.04 * scale, kilt_top - 0.13 * scale), scale=(0.10 * scale, 0.10 * scale, 0.62 * scale), mat=team_mat, bevel=0.03)
        # Torso
        torso_bottom = kilt_top + 0.16 * scale
        torso_center = torso_bottom + torso_h * scale * 0.5
        cone_obj(f"{name}_Torso", 0.32 * scale, 0.43 * scale, torso_h * scale, loc=(ox, oy, torso_center), scale=(1.0, 0.72, 1.0), mat=m_skin, verts=28)
        sphere_obj(f"{name}_Chest", 0.37 * scale, loc=(ox, oy - 0.02 * scale, torso_bottom + torso_h * scale * 0.72), scale=(1.0, 0.68, 0.85), mat=m_skin, segs=24, rings=12)
        # Shoulders
        shoulder_z = torso_bottom + torso_h * scale * 0.88
        for side, sx in (("L", -1), ("R", 1)):
            sphere_obj(f"{name}_Shoulder{side}", 0.16 * scale, loc=(ox + sx * shoulder_w * 0.72 * scale, oy, shoulder_z), mat=m_skin, segs=18, rings=10)
        # Broad collar (usekh) concentric rings
        if profile["collar"]:
            if r2:
                # Round-2 fix: layered usekh collar plate hugging shoulders instead of floating hoops.
                collar_layers = [(0.37, 0.25, 0.055, m_gold), (0.27, 0.185, 0.05, m_lapis), (0.195, 0.125, 0.045, m_terracotta), (0.13, 0.085, 0.04, m_cream)]
                for ci, (r1, r2c, dep, matc) in enumerate(collar_layers):
                    cone_obj(f"{name}_Collar{ci}", r1 * scale, r2c * scale, dep * scale, loc=(ox, oy - 0.035 * scale, shoulder_z + 0.115 * scale - ci * 0.022 * scale), scale=(1.0, 0.78, 1.0), rot=(math.radians(18), 0, 0), mat=matc, verts=32)
                torus_obj(f"{name}_CollarGoldBead", major=0.16 * scale, minor=0.028 * scale, loc=(ox, oy - 0.04 * scale, shoulder_z + 0.06 * scale), scale=(1.0, 0.78, 1.0), rot=(math.radians(18), 0, 0), mat=m_gold)
            else:
                for ci, (rad, minor, matc) in enumerate([(0.36, 0.055, m_gold), (0.29, 0.05, m_lapis), (0.22, 0.045, m_terracotta), (0.155, 0.04, m_cream)]):
                    torus_obj(f"{name}_Collar{ci}", major=rad * scale, minor=minor * scale, loc=(ox, oy - 0.02 * scale, shoulder_z + 0.08 * scale - ci * 0.018 * scale), scale=(1.0, 0.78, 1.0), rot=(math.radians(16), 0, 0), mat=matc)
        # Neck & head
        neck_z = shoulder_z + 0.14 * scale
        cyl_obj(f"{name}_Neck", 0.105 * scale, 0.16 * scale, loc=(ox, oy, neck_z), mat=m_skin)
        head_center = Vector((ox, oy - 0.015 * scale, neck_z + 0.23 * scale * head_scale))
        sphere_obj(f"{name}_Head", 0.235 * scale * head_scale, loc=tuple(head_center), scale=(0.88, 0.92, 1.04), mat=m_skin, segs=28, rings=14)
        # nose
        sphere_obj(f"{name}_Nose", 0.055 * scale, loc=(ox, oy - 0.225 * scale * head_scale, head_center.z - 0.02), scale=(0.7, 1.0, 1.3), mat=m_skin, segs=12, rings=8)
        # eyes
        for side, ex in (("L", -0.085), ("R", 0.085)):
            sphere_obj(f"{name}_Eye{side}", 0.028 * scale, loc=(ox + ex * scale, oy - 0.195 * scale * head_scale, head_center.z + 0.035 * scale), scale=(1.2, 0.55, 0.8), mat=m_eye, segs=12, rings=8)
        # Headdress (nemes): striped dome/cap and side lappets
        stripes = profile["headdress_stripes"]
        cap_z = head_center.z + 0.09 * scale
        sphere_obj(f"{name}_HeaddressCap", 0.265 * scale * head_scale, loc=(ox, oy + 0.01 * scale, cap_z + 0.04 * scale), scale=(0.95, 0.95, 0.78), mat=m_lapis if detail else m_cream, segs=28, rings=14)
        for si in range(stripes):
            t = si / max(1, stripes - 1)
            z = cap_z + 0.04 * scale + (0.10 - t * 0.24) * scale * head_scale
            rad = (0.272 - 0.055 * t * t) * scale * head_scale
            mat_stripe = m_cream if si % 2 == 0 else m_lapis
            if not detail:
                mat_stripe = team_mat if si == 1 else m_cream
            torus_obj(f"{name}_HeadStripe{si}", major=rad, minor=0.026 * scale, loc=(ox, oy + 0.01 * scale, z), scale=(0.95, 0.95, 1.0), mat=mat_stripe)
        # side lappets
        for side, sx in (("L", -1), ("R", 1)):
            cube_obj(f"{name}_Lappet{side}", 1.0, loc=(ox + sx * 0.255 * scale * head_scale, oy - 0.03 * scale, head_center.z - 0.12 * scale), scale=(0.11 * scale, 0.16 * scale, 0.44 * scale), rot=(0, 0.18 * sx, 0), mat=m_lapis if detail else m_cream, bevel=0.04, smooth=True)
            if detail:
                for li in range(2):
                    cube_obj(f"{name}_LappetStripe{side}{li}", 1.0, loc=(ox + sx * 0.26 * scale * head_scale, oy - 0.105 * scale, head_center.z - 0.04 * scale - li * 0.13 * scale), scale=(0.12 * scale, 0.035 * scale, 0.055 * scale), rot=(0, 0.18 * sx, 0), mat=m_cream, bevel=0.015)
        # team-color headband (local mask)
        torus_obj(f"{name}_Headband", major=0.245 * scale * head_scale, minor=0.035 * scale, loc=(ox, oy + 0.01 * scale, cap_z - 0.06 * scale), scale=(0.97, 0.97, 0.9), mat=team_mat)
        if r2:
            torus_obj(f"{name}_BrowBand", major=0.235 * scale * head_scale, minor=0.024 * scale, loc=(ox, oy - 0.02 * scale, cap_z - 0.015 * scale), scale=(0.97, 0.97, 0.85), mat=m_gold)
            cone_obj(f"{name}_Uraeus", 0.045 * scale, 0.0, 0.16 * scale, loc=(ox, oy - 0.235 * scale * head_scale, cap_z + 0.04 * scale), rot=(math.radians(-72), 0, 0), mat=m_gold, verts=10)
        # Arms (bent slightly at elbow) + hands + armbands
        for side, sx in (("L", -1), ("R", 1)):
            sh = Vector((ox + sx * shoulder_w * scale, oy, shoulder_z))
            if sx < 0:
                elbow = Vector((sh.x - 0.22 * scale, sh.y - 0.16 * scale, sh.z - arm_len * 0.42 * scale))
                hand = Vector((elbow.x + 0.04 * scale, elbow.y - 0.26 * scale, elbow.z - arm_len * 0.30 * scale))
            else:
                elbow = Vector((sh.x + 0.25 * scale, sh.y - 0.10 * scale, sh.z - arm_len * 0.40 * scale))
                hand = Vector((elbow.x + 0.03 * scale, elbow.y - 0.25 * scale, elbow.z - arm_len * 0.24 * scale))
            for seg, (a, b, r) in enumerate([(sh, elbow, 0.10), (elbow, hand, 0.085)]):
                v = b - a
                mid = (a + b) * 0.5
                rot = v.to_track_quat("Z", "Y").to_euler()
                cyl_obj(f"{name}_Arm{side}{seg}", r * scale, v.length + 0.06 * scale, loc=tuple(mid), rot=tuple(rot), mat=m_skin)
            sphere_obj(f"{name}_Elbow{side}", 0.11 * scale, loc=tuple(elbow), mat=m_skin, segs=16, rings=8)
            sphere_obj(f"{name}_Hand{side}", 0.105 * scale * profile["hand_scale"], loc=tuple(hand), scale=(0.9, 0.85, 1.15), mat=m_skin, segs=16, rings=8)
            # armband (local team color)
            if profile["team_area"] == "medium":
                above = sh.lerp(elbow, 0.28)
                torus_obj(f"{name}_Armband{side}", major=0.105 * scale, minor=0.024 * scale, loc=tuple(above), rot=tuple((elbow - sh).to_track_quat("Z", "Y").to_euler()), mat=team_mat)
        # Spear (right hand) + shield (left arm)
        right_hand = Vector((ox + shoulder_w * scale + 0.28 * scale, oy - 0.36 * scale, shoulder_z - arm_len * 0.62 * scale))
        shaft_top = right_hand + Vector((0.10 * scale, 0.0, 1.82 * scale))
        shaft_bottom = right_hand + Vector((-0.04 * scale, 0.0, -0.95 * scale))
        v = shaft_top - shaft_bottom
        rot = v.to_track_quat("Z", "Y").to_euler()
        cyl_obj(f"{name}_SpearShaft", 0.030 * scale, v.length, loc=tuple((shaft_top + shaft_bottom) * 0.5), rot=tuple(rot), mat=m_wood, verts=12)
        cone_obj(f"{name}_SpearTip", 0.075 * scale, 0.0, 0.28 * scale, loc=tuple(shaft_top + v.normalized() * 0.14 * scale), rot=tuple(rot), mat=m_bronze if not detail else m_gold, verts=12)
        # oval shield on left arm
        shield_center = Vector((ox - shoulder_w * scale - 0.10 * scale, oy - 0.32 * scale, shoulder_z - arm_len * 0.52 * scale))
        cyl_obj(f"{name}_Shield", 0.34 * scale, 0.07 * scale, loc=tuple(shield_center), rot=(math.radians(75), 0, math.radians(20)), scale=(0.80, 1.12, 1.0), mat=m_brick if detail else m_brick_dark, verts=28)
        if profile["team_area"] == "medium":
            torus_obj(f"{name}_ShieldRim", major=0.31 * scale, minor=0.045 * scale, loc=tuple(shield_center + Vector((0.0, -0.03, 0.0))), rot=(math.radians(75), 0, math.radians(20)), scale=(0.80, 1.12, 1.0), mat=team_mat)
            sphere_obj(f"{name}_ShieldBoss", 0.10 * scale, loc=tuple(shield_center + Vector((0.0, -0.06, 0.0))), mat=m_gold, segs=16, rings=8)
        # team-color headband knot/tail at back for local accent
        cube_obj(f"{name}_HeadTail", 1.0, loc=(ox + 0.02 * scale, oy + 0.24 * scale, head_center.z - 0.18 * scale), rot=(0.3, 0, 0), scale=(0.10 * scale, 0.06 * scale, 0.38 * scale), mat=team_mat, bevel=0.03, smooth=True)

    if profile["composition"] == "cluttered":
        # before: character overlaps palm/shadow, smaller in frame, no contact shadow
        build_guard("GuardBlue", (-1.15, -0.95, 0.06), m_team_blue, scale=0.98)
        build_guard("GuardRed", (0.55, -0.65, 0.06), m_team_red, scale=0.82, spear_angle=0.0)
    else:
        if r2:
            # Round-2 fix: move guards clear of the shrine roof beams and separate silhouettes.
            build_guard("GuardBlue", (-1.35, -1.45, 0.06), m_team_blue, scale=1.06)
            build_guard("GuardRed", (0.95, -1.55, 0.06), m_team_red, scale=0.94)
        else:
            build_guard("GuardBlue", (0.75, -1.15, 0.06), m_team_blue, scale=1.06)
            build_guard("GuardRed", (-0.85, -0.75, 0.06), m_team_red, scale=0.90)
        if profile["contact_shadows"]:
            if r2:
                def contact_disc(name, loc, rx, ry, alpha=0.55):
                    mat = bpy.data.materials.new(name + "Mat")
                    mat.use_nodes = True
                    mat.surface_render_method = "DITHERED"
                    nodes = mat.node_tree.nodes
                    links = mat.node_tree.links
                    bs = nodes.get("Principled BSDF")
                    bs.inputs["Base Color"].default_value = (0.030, 0.024, 0.020, 1.0)
                    bs.inputs["Roughness"].default_value = 1.0
                    # Radial falloff: opaque-ish center fading to transparent edge (soft contact shadow).
                    tc = nodes.new("ShaderNodeTexCoord")
                    vm = nodes.new("ShaderNodeVectorMath")
                    vm.operation = "LENGTH"
                    mr = nodes.new("ShaderNodeMapRange")
                    mr.inputs["From Min"].default_value = 0.0
                    mr.inputs["From Max"].default_value = 1.0
                    mr.inputs["To Min"].default_value = alpha
                    mr.inputs["To Max"].default_value = 0.0
                    links.new(tc.outputs["Object"], vm.inputs[0])
                    links.new(vm.outputs["Value"], mr.inputs["Value"])
                    links.new(mr.outputs["Result"], bs.inputs["Alpha"])
                    bpy.ops.mesh.primitive_circle_add(vertices=64, radius=1.0, fill_type="NGON")
                    o = bpy.context.active_object
                    o.name = name
                    o.location = (loc[0], loc[1], 0.066)
                    o.scale = (rx, ry, 1.0)
                    o.data.materials.append(mat)
                    return o
                contact_disc("ContactBlue", (-1.35, -1.45), 0.78, 0.60, 0.58)
                contact_disc("ContactRed", (0.95, -1.55), 0.68, 0.54, 0.55)
                contact_disc("ContactShrine", (sx, sy), 2.05, 1.45, 0.55)
                contact_disc("ContactPalm", (px + 0.45, py), 0.95, 0.80, 0.52)
                contact_disc("ContactRocks", (-3.0, -1.6), 0.95, 0.68, 0.45)
            else:
                make_ground_contact_shadow((0.75, -1.15), (0.85, 0.70), 0.8)
                make_ground_contact_shadow((-0.85, -0.75), (0.72, 0.60), 0.78)
                make_ground_contact_shadow((sx, sy), (2.1, 1.5), 0.85)
                make_ground_contact_shadow((px + 0.45, py), (1.1, 0.95), 0.72)
                make_ground_contact_shadow((-3.0, -1.6), (1.0, 0.75), 0.65)
    # a small offering table with pottery near the shrine
    cyl_obj("OfferingTable", 0.35, 0.12, loc=(0.75, 0.65, 0.44), mat=m_wood, verts=24)
    for i, (oxx, oyy, r, matc) in enumerate([(0.58, 0.72, 0.16, m_terracotta), (0.86, 0.58, 0.13, m_brick_dark), (0.90, 0.78, 0.11, m_cream)]):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=10, radius=r)
        pot = bpy.context.active_object
        pot.name = f"Pot{i}"
        pot.location = (oxx, oyy, 0.56)
        pot.scale = (1.0, 1.0, 0.9)
        pot.data.materials.append(matc)
        for p in pot.data.polygons:
            p.use_smooth = True
        cyl_obj(f"Pot{i}Neck", r * 0.45, r * 0.45, loc=(oxx, oyy, 0.56 + r * 0.8), mat=matc, verts=16)

    # World + lights
    world = bpy.data.worlds.new("CapVisualWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if profile["lighting"] == "flat_sun":
        bg.inputs["Color"].default_value = (0.08, 0.10, 0.11, 1.0)
        bg.inputs["Strength"].default_value = 0.55
    else:
        bg.inputs["Color"].default_value = (0.06, 0.09, 0.11, 1.0)
        bg.inputs["Strength"].default_value = 0.42

    def add_light(name, ltype, energy, color, loc, size=5.0, angle=None):
        ld = bpy.data.lights.new(name, ltype)
        ld.energy = energy
        ld.color = color
        if ltype == "AREA":
            ld.size = size
        if ltype == "SUN" and angle is not None:
            ld.angle = angle
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        target = Vector((0.3, 0.2, 0.8))
        lo.rotation_euler = (target - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        return lo

    if profile["lighting"] == "flat_sun":
        add_light("FlatSun", "SUN", 3.6, (1.0, 0.94, 0.82), (4, -4, 8), angle=0.35)
    elif profile["lighting"] == "three_point":
        add_light("WarmKey", "AREA", 1250.0, (1.0, 0.84, 0.66), (-3.8, -4.2, 6.6), size=4.5)
        add_light("CoolFill", "AREA", 520.0, (0.55, 0.72, 1.0), (5.5, -2.0, 4.2), size=6.0)
        add_light("RimLight", "AREA", 880.0, (1.0, 0.74, 0.48), (1.5, 5.8, 5.2), size=3.5)
    else:
        add_light("WarmKey", "AREA", 1500.0, (1.0, 0.83, 0.62), (-4.2, -4.6, 7.0), size=3.8)
        add_light("CoolFill", "AREA", 380.0, (0.48, 0.68, 1.0), (5.8, -1.4, 4.0), size=6.0)
        add_light("RimLight", "AREA", 1150.0, (1.0, 0.70, 0.42), (1.0, 6.2, 5.6), size=3.0)

    # Camera
    width, height = 1280, 720
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 32
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "AgX"
    scene.display_settings.display_device = "sRGB"
    try:
        scene.view_settings.look = profile["look"]
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = profile["exposure"]
    scene.view_settings.gamma = 1.0
    cam_data = bpy.data.cameras.new("CapSandboxCam")
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.ortho_scale = profile["ortho_scale"]
    cam_data.clip_start = 0.05
    cam_data.clip_end = 100.0
    cam = bpy.data.objects.new("CapSandboxCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    target = Vector(profile["camera_target"])
    azimuth = math.radians(45.0)
    elevation = math.radians(30.0)
    direction = Vector((math.cos(elevation) * math.cos(azimuth), math.cos(elevation) * math.sin(azimuth), math.sin(elevation)))
    cam.location = target + direction * 24.0
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    return scene, profile


def main():
    profile = PROFILES.get(STAGE, PROFILES["before"])
    scene, profile = build_scene(profile)
    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(OUT_PNG)
    bpy.ops.render.render(write_still=True)
    info = {
        "stage": STAGE,
        "blender_version": bpy.app.version_string,
        "output": str(OUT_PNG),
        "bytes": OUT_PNG.stat().st_size if OUT_PNG.is_file() else 0,
        "profile": profile,
        "note": "CAP sandbox only; not a runtime/formal asset and does not modify M1B-R3 evidence",
    }
    if OUT_JSON:
        OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
        OUT_JSON.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print("VISUAL_LOOP_RENDER_OK " + json.dumps({"stage": STAGE, "output": str(OUT_PNG), "bytes": info["bytes"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
