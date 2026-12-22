"""Original procedural P0 Ancient Egyptian building, vegetation, resource and terrain samples."""

from __future__ import annotations

import math
import random

import bpy
from mathutils import Vector

from camera_rig import hex_to_linear, srgb_to_linear
from mesh_helpers import (
    add_bevel,
    add_mesh_object,
    add_solidify,
    assign_material,
    create_box,
    create_cone,
    create_cone_between,
    create_ico_sphere,
    create_plane,
    create_radial_shadow,
    create_torus,
    create_uv_sphere,
    join_objects,
    make_emission_mask_material,
    make_material,
    make_shadow_material,
    set_smooth,
)


def _srgb_rgba(hex_color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    r, g, b = hex_to_linear(hex_color)
    return (r, g, b, alpha)


def _battered_block(
    name: str,
    center_xy: tuple[float, float],
    z_bottom: float,
    z_top: float,
    width_bottom: float,
    width_top: float,
    material: bpy.types.Material,
    *,
    bevel: float = 0.03,
) -> bpy.types.Object:
    height = z_top - z_bottom
    radius_bottom = width_bottom / math.sqrt(2.0)
    radius_top = width_top / math.sqrt(2.0)
    obj = create_cone(
        name,
        (center_xy[0], center_xy[1], (z_bottom + z_top) * 0.5),
        radius_bottom,
        radius_top,
        height,
        material,
        vertices=4,
        rotation=(0.0, 0.0, math.pi * 0.25),
        smooth=False,
        bevel=bevel,
    )
    return obj



def _finalize_mesh(
    name: str,
    verts: list[Vector],
    faces: list[tuple[int, ...]],
    material: bpy.types.Material,
    *,
    bevel: float = 0.0,
    smooth: bool = False,
) -> bpy.types.Object:
    obj = add_mesh_object(name, verts, faces, material)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    obj.select_set(False)
    set_smooth(obj, smooth)
    if bevel > 0.0:
        add_bevel(obj, bevel, 2)
    return obj


def _battered_wall_prism(
    name: str,
    center_xy: tuple[float, float],
    length: float,
    axis: str,
    thickness_bottom: float,
    thickness_top: float,
    z_bottom: float,
    z_top: float,
    material: bpy.types.Material,
    *,
    bevel: float = 0.012,
) -> bpy.types.Object:
    cx, cy = center_xy
    hb = thickness_bottom * 0.5
    ht = thickness_top * 0.5
    hl = length * 0.5
    if axis == "x":
        bottom = [(-hl, -hb), (hl, -hb), (hl, hb), (-hl, hb)]
        top = [(-hl * 0.985, -ht), (hl * 0.985, -ht), (hl * 0.985, ht), (-hl * 0.985, ht)]
    elif axis == "y":
        bottom = [(-hb, -hl), (hb, -hl), (hb, hl), (-hb, hl)]
        top = [(-ht, -hl * 0.985), (ht, -hl * 0.985), (ht, hl * 0.985), (-ht, hl * 0.985)]
    else:
        raise ValueError(axis)
    verts = [Vector((cx + x, cy + y, z_bottom)) for x, y in bottom]
    verts += [Vector((cx + x, cy + y, z_top)) for x, y in top]
    faces = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7), (3, 2, 1, 0)]
    return _finalize_mesh(name, verts, faces, material, bevel=bevel)


def _curved_cloth_grid(
    name: str,
    u_count: int,
    v_count: int,
    position_fn,
    material: bpy.types.Material,
    *,
    thickness: float = 0.008,
) -> bpy.types.Object:
    verts: list[Vector] = []
    for vi in range(v_count + 1):
        v = vi / float(v_count)
        for ui in range(u_count + 1):
            u = ui / float(u_count)
            verts.append(position_fn(u, v))
    stride = u_count + 1
    faces: list[tuple[int, ...]] = []
    for vi in range(v_count):
        for ui in range(u_count):
            a = vi * stride + ui
            faces.append((a, a + 1, a + stride + 1, a + stride))
    obj = _finalize_mesh(name, verts, faces, material, smooth=True)
    if thickness > 0.0:
        add_solidify(obj, thickness, 0.0)
    return obj


def create_town_center_materials() -> dict[str, bpy.types.Material]:
    """Project-original procedural material library shared by the town center and its material board."""
    mats = {
        "mudbrick": make_material("Town_Mudbrick", "#BD9568", roughness=0.92, noise_scale=4.6, noise_strength=0.22, noise_detail=4.5),
        "mudbrick_light": make_material("Town_MudbrickLight", "#D3B184", roughness=0.91, noise_scale=5.2, noise_strength=0.18, noise_detail=4.2),
        "mudbrick_dark": make_material("Town_MudbrickDark", "#8A6849", roughness=0.94, noise_scale=4.0, noise_strength=0.22, noise_detail=4.0),
        "mud_weather": make_material("Town_MudWeather", "#9E7C56", roughness=0.95, noise_scale=6.5, noise_strength=0.24, noise_detail=4.5),
        "plaster": make_material("Town_PlasterPatch", "#CEBA95", roughness=0.95, noise_scale=6.0, noise_strength=0.18, noise_detail=4.5),
        "plaster_light": make_material("Town_PlasterLight", "#D8C8A6", roughness=0.94, noise_scale=6.5, noise_strength=0.14, noise_detail=4.2),
        "courtyard": make_material("Town_CourtyardPackedEarth", "#CCB080", roughness=0.96, noise_scale=5.0, noise_strength=0.20, noise_detail=4.5),
        "roof_clay": make_material("Town_RoofClay", "#D2B88F", roughness=0.90, noise_scale=5.5, noise_strength=0.18, noise_detail=4.0),
        "wood": make_material("Town_PalmWood", "#62442E", roughness=0.83, noise_scale=7.0, noise_strength=0.22, noise_detail=3.8),
        "wood_light": make_material("Town_PalmWoodLight", "#86613F", roughness=0.85, noise_scale=7.5, noise_strength=0.18, noise_detail=3.5),
        "wood_dark": make_material("Town_PalmWoodDark", "#402D20", roughness=0.86, noise_scale=8.0, noise_strength=0.18),
        "lapis": make_material("Town_LapisBlue", "#315C79", roughness=0.74, noise_scale=6.5, noise_strength=0.10, noise_detail=3.5),
        "lapis_dark": make_material("Town_LapisDark", "#26465F", roughness=0.78, noise_scale=7.0, noise_strength=0.09),
        "turquoise": make_material("Town_TurquoiseMuted", "#487E7E", roughness=0.76, noise_scale=6.0, noise_strength=0.10),
        "terracotta": make_material("Town_Terracotta", "#8B4F3C", roughness=0.83, noise_scale=6.0, noise_strength=0.10),
        "gold": make_material("Town_SandstoneGold", "#B28B47", roughness=0.48, metallic=0.30, noise_scale=7.0, noise_strength=0.06),
        "cream_band": make_material("Town_CreamBand", "#D0BF9D", roughness=0.88, noise_scale=7.0, noise_strength=0.10),
        "dark_recess": make_material("Town_DarkInterior", "#1D1713", roughness=0.96),
        "door_wood": make_material("Town_DoorDarkWood", "#3B281C", roughness=0.87, noise_scale=8.0, noise_strength=0.18),
        "basket_mat": make_material("Town_BasketWeave", "#9E7E50", roughness=0.92, noise_scale=19.0, noise_strength=0.28, noise_detail=4.5),
        "sack_mat": make_material("Town_SackLinen", "#BFAE88", roughness=0.92, noise_scale=12.0, noise_strength=0.16, noise_detail=4.0),
        "team_cloth": make_material("Town_TeamCloth_Base", "#C8C7BC", roughness=0.90, noise_scale=10.0, noise_strength=0.075, noise_detail=3.8),
    }
    return mats


def create_town_center(include_groups: set[str] | None = None) -> dict[str, object]:
    mats = create_town_center_materials()
    mudbrick = mats["mudbrick"]
    mudbrick_light = mats["mudbrick_light"]
    mudbrick_dark = mats["mudbrick_dark"]
    mud_weather = mats["mud_weather"]
    plaster = mats["plaster"]
    plaster_light = mats["plaster_light"]
    courtyard = mats["courtyard"]
    roof_clay = mats["roof_clay"]
    wood = mats["wood"]
    wood_light = mats["wood_light"]
    wood_dark = mats["wood_dark"]
    lapis = mats["lapis"]
    lapis_dark = mats["lapis_dark"]
    turquoise = mats["turquoise"]
    terracotta = mats["terracotta"]
    gold = mats["gold"]
    cream_band = mats["cream_band"]
    dark_recess = mats["dark_recess"]
    door_wood = mats["door_wood"]
    basket_mat = mats["basket_mat"]
    sack_mat = mats["sack_mat"]
    team_cloth = mats["team_cloth"]

    body: list[bpy.types.Object] = []
    team: list[bpy.types.Object] = []

    def add_body(obj: bpy.types.Object) -> bpy.types.Object:
        body.append(obj)
        return obj

    def add_team(obj: bpy.types.Object) -> bpy.types.Object:
        team.append(obj)
        return obj

    # ---- 1. Ground-flush courtyard floor only (no display plinth/base slab) ----
    # The packed-earth floor stays inside the enclosure walls; building masses start at ground z=0 after normalization.
    add_body(create_box("Base_CourtyardFloor", (0.0, 0.0, 0.24), (2.50, 2.50, 0.10), courtyard, bevel=0.020))

    # ---- 2. Thick battered enclosure walls and corner bastions ----
    wall_z0, wall_z1 = 0.20, 0.88
    wall_tb, wall_tt = 0.28, 0.18
    wall_axis_pos = 1.18
    add_body(_battered_wall_prism("OuterWall_Back", (0.0, -wall_axis_pos), 2.44, "x", wall_tb, wall_tt, wall_z0, wall_z1, mudbrick))
    add_body(_battered_wall_prism("OuterWall_Left", (-wall_axis_pos, 0.0), 2.46, "y", wall_tb, wall_tt, wall_z0, wall_z1, mudbrick))
    add_body(_battered_wall_prism("OuterWall_Right", (wall_axis_pos, 0.0), 2.46, "y", wall_tb, wall_tt, wall_z0, wall_z1, mudbrick_light))
    # Short front wall fills between gate pylons and corner towers, complete with darker damp base.
    for side, sx in (("L", -1.0), ("R", 1.0)):
        add_body(_battered_wall_prism(f"OuterWall_Front_{side}", (0.91 * sx, wall_axis_pos), 0.58, "x", wall_tb, wall_tt, wall_z0, wall_z1, mudbrick_light))
        add_body(create_box(f"Wall_DampBase_Front_{side}", (0.91 * sx, 1.302, 0.30), (0.58, 0.025, 0.15), mud_weather, bevel=0.008))
    add_body(create_box("Wall_DampBase_Right", (1.302, 0.0, 0.30), (0.025, 2.18, 0.15), mud_weather, bevel=0.008))
    add_body(create_box("Wall_DampBase_Back", (0.0, -1.302, 0.30), (2.28, 0.025, 0.15), mud_weather, bevel=0.008))
    add_body(create_box("Wall_DampBase_Left", (-1.302, 0.0, 0.30), (0.025, 2.18, 0.15), mud_weather, bevel=0.008))

    # Plaster repair patches on the visible +X outer wall and exposed front faces.
    def outer_face_x(z: float) -> float:
        return wall_axis_pos + 0.5 * (wall_tb - (wall_tb - wall_tt) * (z - wall_z0) / (wall_z1 - wall_z0))

    def outer_face_y(z: float) -> float:
        return outer_face_x(z)

    wall_lean_x = -math.atan((wall_tb - wall_tt) * 0.5 / (wall_z1 - wall_z0))
    wall_lean_y = math.atan((wall_tb - wall_tt) * 0.5 / (wall_z1 - wall_z0))
    patches_x = [
        (-0.72, 0.56, 0.38, 0.20, plaster_light),
        (0.18, 0.63, 0.29, 0.16, plaster),
        (0.73, 0.49, 0.24, 0.19, mudbrick_light),
        (-0.12, 0.38, 0.15, 0.10, plaster_light),
    ]
    for idx, (py, pz, ly, lz, mat) in enumerate(patches_x):
        add_body(
            create_box(
                f"OuterWall_PlasterRight_{idx}",
                (outer_face_x(pz) + 0.008, py, pz),
                (0.018, ly, lz),
                mat,
                rotation=(0.0, wall_lean_x, 0.0),
                bevel=0.008,
            )
        )
    for side, sx in (("L", -1.0), ("R", 1.0)):
        pz = 0.56 if side == "R" else 0.52
        add_body(
            create_box(
                f"OuterWall_PlasterFront_{side}",
                (0.90 * sx, outer_face_y(pz) + 0.008, pz),
                (0.26 if side == "R" else 0.20, 0.018, 0.18),
                plaster if side == "R" else mudbrick_light,
                rotation=(wall_lean_y, 0.0, 0.0),
                bevel=0.008,
            )
        )

    # Continuous muted blue/cream/red frieze bands around the visible outer walls.
    for z, h, mat, name in [
        (0.735, 0.050, lapis, "Lapis"),
        (0.695, 0.020, cream_band, "Cream"),
        (0.660, 0.034, terracotta, "Terracotta"),
    ]:
        add_body(create_box(f"OuterWall_Frieze_{name}_Right", (outer_face_x(z) + 0.007, 0.0, z), (0.015, 1.72, h), mat, rotation=(0.0, wall_lean_x, 0.0), bevel=0.004))
        for side, sx in (("L", -1.0), ("R", 1.0)):
            add_body(
                create_box(
                    f"OuterWall_Frieze_{name}_Front_{side}",
                    (0.91 * sx, outer_face_y(z) + 0.007, z),
                    (0.48, 0.015, h),
                    mat,
                    rotation=(wall_lean_y, 0.0, 0.0),
                    bevel=0.004,
                )
            )

    # Wall-top crenellations on visible right/front outer edges.
    for idx, y in enumerate([-0.86, -0.52, -0.18, 0.18, 0.52, 0.86]):
        add_body(create_box(f"Wall_Crenel_Right_{idx}", (1.185, y, 0.925), (0.20, 0.22, 0.11), roof_clay if idx % 2 else mudbrick_light, bevel=0.018))
    for side, sx in (("L", -1.0), ("R", 1.0)):
        add_body(create_box(f"Wall_Crenel_Front_{side}", (0.91 * sx, 1.185, 0.925), (0.24, 0.20, 0.11), roof_clay, bevel=0.018))

    # Wooden beam ends protruding from outer wall and towers.
    for idx, (y, z) in enumerate([(-0.58, 0.78), (0.10, 0.79), (0.66, 0.80)]):
        add_body(create_cone_between(f"OuterWall_BeamEnd_Right_{idx}", (1.20, y, z), (1.37, y, z), 0.030, 0.026, wood_light if idx % 2 else wood, vertices=8))
    for idx, x in enumerate([-1.02, -0.68, 0.68, 1.02]):
        add_body(create_cone_between(f"OuterWall_BeamEnd_Front_{idx}", (x, 1.20, 0.79), (x, 1.37, 0.79), 0.028, 0.025, wood if idx % 2 else wood_light, vertices=8))

    # Four battered corner bastions with layered friezes, caps and crenellations.
    for ti, (tx, ty) in enumerate([(-1.12, -1.12), (1.12, -1.12), (-1.12, 1.12), (1.12, 1.12)]):
        add_body(_battered_block(f"CornerTower_{ti}", (tx, ty), 0.19, 1.25, 0.62, 0.44, mudbrick_light, bevel=0.035))
        # Dark damp/dirt skirt and plaster repair on the tower.
        add_body(create_box(f"CornerTower_DampSkirt_{ti}", (tx, ty, 0.28), (0.59, 0.59, 0.14), mud_weather, bevel=0.026))
        add_body(create_box(f"CornerTower_Plaster_{ti}", (tx + 0.015, ty + 0.280, 0.68), (0.18, 0.016, 0.15), plaster if ti % 2 else mudbrick_light, bevel=0.007))
        # Three colour bands near the top of the tower, close to the reference's painted mudbrick friezes.
        add_body(create_box(f"CornerTower_Frieze_Lapis_{ti}", (tx, ty, 0.945), (0.535, 0.535, 0.052), lapis, bevel=0.010))
        add_body(create_box(f"CornerTower_Frieze_Cream_{ti}", (tx, ty, 0.900), (0.548, 0.548, 0.024), cream_band, bevel=0.007))
        add_body(create_box(f"CornerTower_Frieze_Terracotta_{ti}", (tx, ty, 0.862), (0.558, 0.558, 0.032), terracotta, bevel=0.008))
        add_body(create_box(f"CornerTower_Cap_{ti}", (tx, ty, 1.290), (0.49, 0.49, 0.085), roof_clay, bevel=0.022))
        # Crenels: four corner posts plus front/right intercept blocks.
        for ci, (dx, dy) in enumerate([(-0.17, -0.17), (0.17, -0.17), (-0.17, 0.17), (0.17, 0.17)]):
            add_body(create_box(f"CornerTower_Crenel_{ti}_{ci}", (tx + dx, ty + dy, 1.385), (0.16, 0.16, 0.13), mudbrick_light if ci % 2 else roof_clay, bevel=0.018))
        add_body(create_cone_between(f"CornerTower_BeamEnd_{ti}", (tx - 0.26, ty + 0.10, 0.97), (tx - 0.39, ty + 0.10, 0.97), 0.025, 0.022, wood, vertices=7))

    # ---- 3. Central gate: thick pylons, recessed dark doorway, lintel, steps, small sun emblem ----
    gate_y = 1.15
    for side, sx in (("L", -1.0), ("R", 1.0)):
        px = 0.635 * sx
        add_body(_battered_block(f"GatePylon_{side}", (px, gate_y), 0.19, 1.26, 0.44, 0.31, mudbrick_light, bevel=0.032))
        add_body(create_box(f"GatePylon_Damp_{side}", (px, gate_y, 0.28), (0.425, 0.425, 0.14), mud_weather, bevel=0.020))
        add_body(create_box(f"GatePylon_Frieze_Lapis_{side}", (px, gate_y, 1.095), (0.365, 0.365, 0.050), lapis, bevel=0.009))
        add_body(create_box(f"GatePylon_Frieze_Cream_{side}", (px, gate_y, 1.055), (0.378, 0.378, 0.021), cream_band, bevel=0.006))
        add_body(create_box(f"GatePylon_Frieze_Terracotta_{side}", (px, gate_y, 1.018), (0.390, 0.390, 0.028), terracotta, bevel=0.007))
        add_body(create_box(f"GatePylon_Cap_{side}", (px, gate_y, 1.295), (0.35, 0.35, 0.070), roof_clay, bevel=0.020))
        add_body(create_box(f"GatePylon_Crenel_{side}", (px, gate_y, 1.365), (0.19, 0.18, 0.10), mudbrick_light, bevel=0.018))

    # Gate lintel block spanning the pylons.
    gate_lintel = _battered_wall_prism("GateLintel", (0.0, gate_y), 1.66, "x", 0.36, 0.30, 1.19, 1.48, mudbrick_light, bevel=0.025)
    add_body(gate_lintel)
    add_body(create_box("GateLintel_Frieze_Lapis", (0.0, 1.333, 1.395), (1.34, 0.018, 0.054), lapis, bevel=0.006))
    add_body(create_box("GateLintel_Frieze_Cream", (0.0, 1.334, 1.350), (1.40, 0.018, 0.022), cream_band, bevel=0.005))
    add_body(create_box("GateLintel_Frieze_Terracotta", (0.0, 1.324, 1.308), (1.34, 0.020, 0.034), terracotta, bevel=0.006))
    for idx, x in enumerate([-0.72, -0.48, -0.24, 0.0, 0.24, 0.48, 0.72]):
        add_body(create_box(f"GateLintel_Crenel_{idx}", (x, gate_y + 0.01, 1.535), (0.17, 0.20, 0.105), roof_clay if idx % 2 else mudbrick_light, bevel=0.018))
    # NOTE (M1B-R3-B): the solar-disc emblem from M1B-R3-A was removed for Age I; it belongs to later royal/temple imagery.

    # Recessed doorway with dark interior, timber jambs and open door leaves.
    add_body(create_box("Gate_DarkRecess", (0.0, 1.145, 0.68), (0.79, 0.10, 0.96), dark_recess, bevel=0.006))
    add_body(create_box("Gate_DoorLeaf_L", (-0.265, 1.215, 0.665), (0.17, 0.055, 0.86), door_wood, rotation=(0.0, 0.0, math.radians(28.0)), bevel=0.015))
    add_body(create_box("Gate_DoorLeaf_R", (0.265, 1.215, 0.665), (0.17, 0.055, 0.86), door_wood, rotation=(0.0, 0.0, math.radians(-28.0)), bevel=0.015))
    add_body(create_box("Gate_DoorJamb_L", (-0.405, 1.265, 0.68), (0.095, 0.10, 0.96), wood_dark, bevel=0.015))
    add_body(create_box("Gate_DoorJamb_R", (0.405, 1.265, 0.68), (0.095, 0.10, 0.96), wood_dark, bevel=0.015))
    add_body(create_box("Gate_DoorLintelWood", (0.0, 1.265, 1.165), (0.88, 0.12, 0.095), wood_dark, bevel=0.015))
    add_body(create_box("Gate_DoorMidBrace", (0.0, 1.225, 0.66), (0.76, 0.04, 0.07), wood_light, bevel=0.010))

    # Broad shallow entry steps.
    step_specs = [
        (0.0, 1.405, 0.065, 1.08, 0.19, roof_clay),
        (0.0, 1.505, 0.035, 1.27, 0.18, mudbrick_light),
        (0.0, 1.595, 0.018, 1.42, 0.16, roof_clay),
    ]
    for idx, (sx, sy, sz, sw, sd, mat) in enumerate(step_specs):
        # Step top z = 0.34, 0.295, 0.25; box extends down to plinth.
        top_z = 0.34 - idx * 0.045
        bottom_z = 0.17
        add_body(create_box(f"GateStep_{idx}", (sx, sy, (top_z + bottom_z) * 0.5), (sw, sd, top_z - bottom_z), mat, bevel=0.018))

    # Low stepped cheek walls beside the stairs.
    for side, sx in (("L", -1.0), ("R", 1.0)):
        add_body(_battered_block(f"GateStepCheek_{side}", (0.67 * sx, 1.38), 0.17, 0.52, 0.18, 0.13, mudbrick, bevel=0.018))
        add_body(create_box(f"GateStepCheekCap_{side}", (0.67 * sx, 1.38, 0.545), (0.17, 0.17, 0.055), roof_clay, bevel=0.012))

    # ---- 4. Central administrative hall: battered lower block, upper roof room, vents, beams ----
    hall_cy = -0.45
    hall_z0, hall_z1 = 0.20, 1.50
    hall_wb, hall_wt = 1.58, 1.34
    add_body(_battered_block("MainHall_Lower", (0.0, hall_cy), hall_z0, hall_z1, hall_wb, hall_wt, mudbrick, bevel=0.035))
    add_body(create_box("MainHall_DampSkirt", (0.0, hall_cy, 0.30), (1.56, 1.56, 0.17), mud_weather, bevel=0.028))
    # Horizontal painted frieze around the main hall.
    add_body(create_box("MainHall_Frieze_Lapis", (0.0, hall_cy, 1.405), (1.43, 1.43, 0.060), lapis, bevel=0.012))
    add_body(create_box("MainHall_Frieze_Cream", (0.0, hall_cy, 1.357), (1.45, 1.45, 0.025), cream_band, bevel=0.007))
    add_body(create_box("MainHall_Frieze_Terracotta", (0.0, hall_cy, 1.313), (1.47, 1.47, 0.038), terracotta, bevel=0.008))

    def hall_face_x(z: float) -> float:
        return 0.5 * (hall_wb - (hall_wb - hall_wt) * (z - hall_z0) / (hall_z1 - hall_z0))

    hall_lean_x = -math.atan((hall_wb - hall_wt) * 0.5 / (hall_z1 - hall_z0))
    hall_lean_y = math.atan((hall_wb - hall_wt) * 0.5 / (hall_z1 - hall_z0))
    # Repair plaster patches on the visible front (+Y) and right (+X) hall faces.
    for idx, (px, pz, lx, lz, mat) in enumerate([
        (-0.27, 0.77, 0.34, 0.26, plaster_light),
        (0.31, 1.02, 0.24, 0.18, plaster),
        (-0.44, 1.16, 0.18, 0.14, mudbrick_light),
        (0.08, 0.50, 0.20, 0.14, plaster),
    ]):
        add_body(
            create_box(
                f"MainHall_PlasterFront_{idx}",
                (px, hall_cy + hall_face_x(pz) + 0.008, pz),
                (lx, 0.018, lz),
                mat,
                rotation=(hall_lean_y, 0.0, 0.0),
                bevel=0.008,
            )
        )
    for idx, (py, pz, ly, lz, mat) in enumerate([
        (-0.72, 0.67, 0.24, 0.18, plaster),
        (-0.24, 1.10, 0.20, 0.15, plaster_light),
        (-0.82, 1.17, 0.14, 0.12, mudbrick_light),
    ]):
        add_body(
            create_box(
                f"MainHall_PlasterRight_{idx}",
                (hall_face_x(pz) + 0.008, hall_cy + py, pz),
                (0.018, ly, lz),
                mat,
                rotation=(0.0, hall_lean_x, 0.0),
                bevel=0.008,
            )
        )
    # Narrow dark ventilation slots with timber lintels on the hall's front and right faces.
    for idx, vx in enumerate([-0.37, 0.0, 0.37]):
        vz = 1.02
        add_body(create_box(f"MainHall_VentFront_{idx}", (vx, hall_cy + hall_face_x(vz) + 0.010, vz), (0.105, 0.025, 0.21), dark_recess, bevel=0.006))
        add_body(create_box(f"MainHall_VentLintel_{idx}", (vx, hall_cy + hall_face_x(vz + 0.12) + 0.012, vz + 0.13), (0.17, 0.035, 0.038), wood_dark, bevel=0.006))
    for idx, vy in enumerate([-0.46, 0.02]):
        vz = 0.84
        add_body(create_box(f"MainHall_VentRight_{idx}", (hall_face_x(vz) + 0.010, hall_cy + vy, vz), (0.025, 0.10, 0.20), dark_recess, bevel=0.006))
        add_body(create_box(f"MainHall_VentRightLintel_{idx}", (hall_face_x(vz + 0.12) + 0.012, hall_cy + vy, vz + 0.125), (0.035, 0.16, 0.036), wood_dark, bevel=0.006))

    # Roof-level palm logs around the lower hall.
    for idx, ly in enumerate([-0.98, -0.75, -0.52, -0.29, -0.06, 0.17]):
        add_body(create_cone_between(f"MainHall_RoofLog_{idx}", (-0.86, hall_cy + ly, 1.525), (0.86, hall_cy + ly, 1.525), 0.034, 0.032, wood if idx % 2 else wood_light, vertices=8))

    # Upper roof room.
    upper_cy = -0.47
    upper_z0, upper_z1 = 1.52, 2.22
    upper_wb, upper_wt = 1.14, 0.92
    add_body(_battered_block("MainHall_Upper", (0.0, upper_cy), upper_z0, upper_z1, upper_wb, upper_wt, mudbrick_light, bevel=0.030))
    add_body(create_box("UpperHall_Frieze_Lapis", (0.0, upper_cy, 2.13), (0.985, 0.985, 0.055), lapis, bevel=0.010))
    add_body(create_box("UpperHall_Frieze_Cream", (0.0, upper_cy, 2.085), (1.005, 1.005, 0.024), cream_band, bevel=0.006))
    add_body(create_box("UpperHall_Frieze_Terracotta", (0.0, upper_cy, 2.045), (1.025, 1.025, 0.032), terracotta, bevel=0.007))
    add_body(create_box("UpperHall_ParapetFront", (0.0, upper_cy + 0.44, 2.295), (0.94, 0.09, 0.14), mudbrick_light, bevel=0.018))
    add_body(create_box("UpperHall_ParapetRight", (0.44, upper_cy, 2.295), (0.09, 0.94, 0.14), mudbrick_light, bevel=0.018))
    add_body(create_box("UpperHall_RoofSlab", (0.0, upper_cy, 2.245), (1.00, 1.00, 0.08), roof_clay, bevel=0.022))
    for idx, ly in enumerate([-0.40, -0.19, 0.02, 0.23]):
        add_body(create_cone_between(f"UpperHall_RoofLog_{idx}", (-0.62, upper_cy + ly, 2.335), (0.62, upper_cy + ly, 2.335), 0.027, 0.025, wood_light if idx % 2 else wood, vertices=7))
    # Roof parapet crenels on the visible sides.
    for idx, lx in enumerate([-0.40, -0.13, 0.14, 0.40]):
        add_body(create_box(f"UpperHall_RoofCrenelFront_{idx}", (lx, upper_cy + 0.44, 2.405), (0.17, 0.11, 0.12), roof_clay if idx % 2 else mudbrick_light, bevel=0.016))
    for idx, ly in enumerate([-0.33, -0.04, 0.25]):
        add_body(create_box(f"UpperHall_RoofCrenelRight_{idx}", (0.44, upper_cy + ly, 2.405), (0.11, 0.17, 0.12), mudbrick_light if idx % 2 else roof_clay, bevel=0.016))

    # Small plaster repairs and vent slots on the upper room.
    for idx, (px, pz, lx, lz, mat) in enumerate([(-0.26, 1.80, 0.20, 0.17, plaster), (0.25, 1.95, 0.16, 0.13, plaster_light)]):
        add_body(create_box(f"UpperHall_PlasterFront_{idx}", (px, upper_cy + 0.45, pz), (lx, 0.016, lz), mat, rotation=(hall_lean_y * 0.6, 0.0, 0.0), bevel=0.007))
    for idx, vx in enumerate([-0.31, 0.0, 0.31]):
        vz = 1.82
        add_body(create_box(f"UpperHall_VentFront_{idx}", (vx, upper_cy + 0.468, vz), (0.075, 0.025, 0.14), dark_recess, bevel=0.005))
    for idx, vy in enumerate([-0.27, 0.04]):
        add_body(create_box(f"UpperHall_VentRight_{idx}", (0.465, upper_cy + vy, 1.80), (0.025, 0.075, 0.14), dark_recess, bevel=0.005))

    # ---- 5. Main hall door, timber porch, draped pergola and striped awning ----
    # Door set into the +Y face of the lower hall, under the awning.
    door_z = 0.72
    door_y = hall_cy + hall_face_x(door_z) + 0.018
    add_body(create_box("MainHall_Door", (0.0, door_y, door_z), (0.43, 0.07, 0.80), door_wood, bevel=0.022))
    add_body(create_box("MainHall_DoorJamb_L", (-0.255, door_y + 0.03, door_z), (0.06, 0.09, 0.90), gold, bevel=0.012))
    add_body(create_box("MainHall_DoorJamb_R", (0.255, door_y + 0.03, door_z), (0.06, 0.09, 0.90), gold, bevel=0.012))
    add_body(create_box("MainHall_DoorLintel", (0.0, door_y + 0.03, 1.15), (0.56, 0.10, 0.085), lapis, bevel=0.012))
    add_body(create_box("MainHall_DoorLintelTrim", (0.0, door_y + 0.04, 1.195), (0.62, 0.11, 0.032), gold, bevel=0.007))
    add_body(create_box("MainHall_DoorStepUpper", (0.0, door_y + 0.12, 0.33), (0.72, 0.22, 0.065), roof_clay, bevel=0.012))
    add_body(create_box("MainHall_DoorStepLower", (0.0, door_y + 0.29, 0.29), (0.96, 0.22, 0.050), roof_clay, bevel=0.012))
    # Door strap/stud details.
    add_body(create_box("MainHall_DoorMidBrace", (0.0, door_y + 0.043, 0.70), (0.38, 0.02, 0.045), wood_light, bevel=0.006))
    for idx, dz in enumerate([0.48, 0.92]):
        add_body(create_box(f"MainHall_DoorBrace_{idx}", (0.0, door_y + 0.044, dz), (0.423, 0.018, 0.035), wood_dark, bevel=0.005))

    # Pergola posts and roof beams in front of the hall.
    pergola_y0, pergola_y1 = 0.17, 0.93
    for side, sx in (("L", -1.0), ("R", 1.0)):
        px = 0.91 * sx
        add_body(create_cone_between(f"Pergola_Post_{side}", (px, 0.93, 0.20), (px, 0.93, 1.58), 0.055, 0.046, wood, vertices=10))
        add_body(create_box(f"Pergola_PostBase_{side}", (px, 0.93, 0.23), (0.18, 0.18, 0.07), mudbrick_dark, bevel=0.016))
        add_body(create_box(f"Pergola_PostCapital_{side}", (px, 0.93, 1.57), (0.16, 0.16, 0.065), wood_light, bevel=0.014))
    # Longitudinal beams running from the hall into the courtyard.
    for idx, px in enumerate([-0.91, -0.46, 0.0, 0.46, 0.91]):
        add_body(create_cone_between(f"Pergola_LongBeam_{idx}", (px, pergola_y0, 1.60), (px, pergola_y1 + 0.08, 1.60), 0.032, 0.030, wood_light if idx % 2 else wood, vertices=8))
    # Cross beams.
    for idx, py in enumerate([0.24, 0.43, 0.62, 0.81, 0.95]):
        add_body(create_cone_between(f"Pergola_CrossBeam_{idx}", (-0.98, py, 1.625), (0.98, py, 1.625), 0.028, 0.027, wood if idx % 2 else wood_light, vertices=8))

    # Draped striped awning: six sagging strips, alternating muted lapis and linen.
    awning_specs = [
        (-0.75, 0.28, lapis),
        (-0.47, 0.28, linen := make_material("Town_AwningLinen", "#DDD0AE", roughness=0.90, noise_scale=12.0, noise_strength=0.09)),
        (-0.19, 0.28, lapis_dark),
        (0.09, 0.28, linen),
        (0.37, 0.28, turquoise),
        (0.65, 0.28, linen),
    ]
    for idx, (px, width, mat) in enumerate(awning_specs):
        def awning_pos(u: float, v: float, cx=px, w=width, phase=float(idx)) -> Vector:
            x = cx + (u - 0.5) * w
            y = 0.22 + v * 0.66
            z = 1.610 - 0.105 * math.sin(math.pi * v) - 0.018 * math.sin(math.pi * u) + 0.006 * math.sin(v * 9.0 + u * 3.0 + phase)
            return Vector((x, y, z))
        add_body(_curved_cloth_grid(f"Pergola_AwningStrip_{idx}", 3, 8, awning_pos, mat, thickness=0.009))
    # Short hanging valance strips on the awning front edge.
    for idx, (px, width, mat) in enumerate(awning_specs):
        def valance_pos(u: float, v: float, cx=px, w=width) -> Vector:
            x = cx + (u - 0.5) * w
            y = 0.878 + 0.012 * math.sin(u * math.pi)
            z = 1.515 - v * 0.105 + 0.014 * math.sin(u * math.pi * 2.0)
            return Vector((x, y, z))
        add_body(_curved_cloth_grid(f"Pergola_Valance_{idx}", 2, 3, valance_pos, mat, thickness=0.007))

    # ---- 6. Teal/blue flagpoles with local Team Color Mask banners flanking the gate ----
    for idx, (fx, sy) in enumerate([(-0.97, 1.285), (0.97, 1.285)]):
        add_body(create_cone_between(f"GateFlagPole_{idx}", (fx, sy, 0.17), (fx, sy, 1.93), 0.032, 0.026, wood_dark, vertices=9))
        add_body(create_uv_sphere(f"GateFlagFinial_{idx}", (fx, sy, 1.95), (0.045, 0.045, 0.055), gold, segments=12, rings=7))
        cross_z = 1.80
        add_body(create_cone_between(f"GateFlagCrossbar_{idx}", (fx - 0.12, sy + 0.04, cross_z), (fx + 0.12, sy + 0.04, cross_z), 0.020, 0.018, wood_light, vertices=7))
        # Team cloth: narrow vertical banner only; no non-mask emblem overlays it.
        def banner_pos(u: float, v: float, cx=fx, y0=sy + 0.045, top_z=cross_z - 0.035) -> Vector:
            w = 0.195 - 0.012 * v
            x = cx + (u - 0.5) * w + 0.012 * math.sin(v * math.pi) * (1.0 if cx > 0 else -1.0)
            y = y0 + 0.014 * math.sin(u * math.pi) + 0.008 * math.sin(v * 8.0 + u * 2.0)
            z = top_z - v * 0.45
            return Vector((x, y, z))
        banner = _curved_cloth_grid(f"Team_GateBanner_{idx}", 3, 9, banner_pos, team_cloth, thickness=0.007)
        add_team(banner)
        # A muted gold hem strip below the cloth edge is a separate body piece and does not overlap the banner mask.
        add_body(create_box(f"GateFlagLowerTassel_{idx}", (fx, sy + 0.056, cross_z - 0.49), (0.13, 0.028, 0.035), terracotta, bevel=0.006))

    # ---- 7. Courtyard life: painted storage jars, woven baskets, linen sacks ----
    def add_jar(idx: int, x: float, y: float, scale: float = 1.0) -> None:
        base_z = 0.300
        body_center = (x, y, base_z + 0.21 * scale)
        add_body(create_uv_sphere(f"Courtyard_Jar_{idx}", body_center, (0.125 * scale, 0.125 * scale, 0.195 * scale), terracotta, segments=14, rings=9))
        add_body(create_cone(f"Courtyard_JarFoot_{idx}", (x, y, base_z + 0.045 * scale), 0.082 * scale, 0.108 * scale, 0.075 * scale, mudbrick_dark, vertices=14, smooth=True))
        add_body(create_cone(f"Courtyard_JarNeck_{idx}", (x, y, base_z + 0.39 * scale), 0.068 * scale, 0.056 * scale, 0.085 * scale, terracotta, vertices=14, smooth=True))
        add_body(create_torus(f"Courtyard_JarRim_{idx}", (x, y, base_z + 0.435 * scale), 0.068 * scale, 0.015 * scale, lapis, scale=(1.0, 1.0, 0.8), major_segments=14, minor_segments=5))
        add_body(create_torus(f"Courtyard_JarBandBlue_{idx}", (x, y, base_z + 0.225 * scale), 0.117 * scale, 0.009 * scale, lapis, scale=(1.0, 1.0, 0.70), major_segments=16, minor_segments=4))
        add_body(create_torus(f"Courtyard_JarBandCream_{idx}", (x, y, base_z + 0.295 * scale), 0.108 * scale, 0.008 * scale, cream_band, scale=(1.0, 1.0, 0.70), major_segments=16, minor_segments=4))
        add_body(create_cone(f"Courtyard_JarLid_{idx}", (x, y, base_z + 0.475 * scale), 0.052 * scale, 0.035 * scale, 0.026 * scale, mudbrick_dark, vertices=12, smooth=True))

    for idx, (jx, jy, js) in enumerate([
        (-0.82, 0.58, 0.90),
        (-0.57, 0.82, 0.72),
        (0.82, 0.57, 0.88),
        (0.62, 0.82, 0.70),
        (-0.76, -0.16, 1.00),
    ]):
        add_jar(idx, jx, jy, js)

    def add_basket(idx: int, x: float, y: float, scale: float = 1.0) -> None:
        base_z = 0.300
        add_body(create_cone(f"Courtyard_Basket_{idx}", (x, y, base_z + 0.085 * scale), 0.095 * scale, 0.125 * scale, 0.17 * scale, basket_mat, vertices=16, smooth=True))
        add_body(create_torus(f"Courtyard_BasketRim_{idx}", (x, y, base_z + 0.170 * scale), 0.125 * scale, 0.015 * scale, wood_light, scale=(1.0, 1.0, 0.75), major_segments=16, minor_segments=5))
        add_body(create_uv_sphere(f"Courtyard_BasketCloth_{idx}", (x, y, base_z + 0.175 * scale), (0.095 * scale, 0.085 * scale, 0.033 * scale), sack_mat, segments=12, rings=6))

    for idx, (bx, by, bs) in enumerate([(0.92, 0.40, 0.90), (-0.94, 0.42, 0.85), (0.42, 0.80, 0.72)]):
        add_basket(idx, bx, by, bs)

    # A few linen sacks stacked near the back-right courtyard wall.
    for idx, (sx, sy, sz, sc) in enumerate([
        (0.67, 0.14, 0.34, 0.85),
        (0.51, 0.20, 0.34, 0.72),
        (0.59, 0.07, 0.47, 0.70),
    ]):
        add_body(create_uv_sphere(f"Courtyard_Sack_{idx}", (sx, sy, sz), (0.14 * sc, 0.11 * sc, 0.13 * sc), sack_mat, segments=12, rings=7, rotation=(0.0, 0.0, 0.25 * idx)))

    # A small wooden bench/crate for courtyard scale.
    add_body(create_box("Courtyard_Crate", (-0.68, 0.28, 0.42), (0.28, 0.24, 0.25), wood_light, rotation=(0.0, 0.0, math.radians(8.0)), bevel=0.020))
    add_body(create_box("Courtyard_CrateLid", (-0.68, 0.28, 0.555), (0.30, 0.26, 0.035), wood, rotation=(0.0, 0.0, math.radians(8.0)), bevel=0.008))

    def _town_group(name: str) -> str:
        if name.startswith("Base_"):
            return "walls"
        if name.startswith("Courtyard_"):
            return "props"
        if "RoofLog" in name or "BeamEnd" in name:
            return "roof_beams"
        if name.startswith("Pergola_"):
            return "awning"
        if name.startswith(("OuterWall", "Wall_", "CornerTower")):
            return "walls"
        if name.startswith(("Gate", "Team_GateBanner")):
            return "gate"
        if name.startswith(("MainHall", "UpperHall")):
            return "main_hall"
        return "props"

    if include_groups is not None:
        kept_body = [obj for obj in body if _town_group(obj.name) in include_groups]
        kept_team = [obj for obj in team if _town_group(obj.name) in include_groups]
        if not kept_body:
            raise ValueError(f"no town center geometry matched groups {include_groups}")
        kept_ptrs = {obj.as_pointer() for obj in kept_body + kept_team}
        for obj in body + team:
            if obj.as_pointer() not in kept_ptrs:
                bpy.data.objects.remove(obj, do_unlink=True)
        body = kept_body
        team = kept_team

    # Normalize ground contact to z=0 (old plinth removed), then scale to the B v1.5 5x5 visual footprint baseline.
    ground_shift = -0.19
    scale_xy = 1.60
    scale_z = 1.62
    from mathutils import Matrix

    xform = Matrix.Diagonal((scale_xy, scale_xy, scale_z, 1.0)) @ Matrix.Translation((0.0, 0.0, ground_shift))
    for obj in body + team:
        obj.data.transform(obj.matrix_world)
        obj.matrix_world = Matrix.Identity(4)
        obj.data.transform(xform)

    body_obj = join_objects(body, "TownCenter_Body", origin_to_cursor=True)
    team_obj = join_objects(team, "TownCenter_Team", origin_to_cursor=True) if team else None
    height_world = round(max(float(vertex.co.z) for vertex in body_obj.data.vertices), 4)
    shadow = None
    if include_groups is None:
        shadow = create_radial_shadow(
            "TownCenter_Shadow",
            (0.0, 0.0, 0.0),
            2.35,
            2.08,
            material=make_shadow_material("#302219", 0.38),
            rotation_z=0.0,
        )
    return {
        "body": body_obj,
        "team": team_obj,
        "shadow": shadow,
        "height_world": height_world,
        "visual_footprint_cells": [5, 5],
        "visual_world_scale": [scale_xy, scale_xy, scale_z],
        "visual_footprint_status": "PROVISIONAL_VISUAL_REFERENCE_ONLY_NOT_LOGIC_DATA",
        "logical_footprint": "UNSET",
    }

def create_palm_tree(variant: int = 0) -> dict[str, object]:
    """Original Nile date palm with layered trunk/canopy, articulated fronds and 2 deterministic variants."""
    variant = int(variant) % 2
    seed = 20261222 + variant * 997
    rng = random.Random(seed)
    wood = make_material("Palm_Trunk", "#7B5735", roughness=0.86, noise_scale=8.5, noise_strength=0.24, noise_detail=4.0)
    wood_dark = make_material("Palm_TrunkRing", "#463020", roughness=0.90, noise_scale=11.0, noise_strength=0.22)
    wood_light = make_material("Palm_Sheath", "#9A7346", roughness=0.86, noise_scale=9.0, noise_strength=0.20)
    leaf_dark = make_material("Palm_LeafDark", "#2E5A34", roughness=0.70, noise_scale=9.0, noise_strength=0.18)
    leaf_mid = make_material("Palm_LeafMid", "#4C783C", roughness=0.70, noise_scale=9.0, noise_strength=0.18)
    leaf_light = make_material("Palm_LeafLight", "#7C9A4C", roughness=0.68, noise_scale=9.0, noise_strength=0.16)
    date_mat = make_material("Palm_Dates", "#B96D2A", roughness=0.58, noise_scale=6.0, noise_strength=0.12)

    trunk_objs: list[bpy.types.Object] = []
    canopy_objs: list[bpy.types.Object] = []

    levels = 14
    top_z = 3.0 + 0.05 * variant
    lean_x = 0.13 + 0.025 * variant
    path: list[Vector] = []
    for idx in range(levels + 1):
        t = idx / float(levels)
        z = top_z * t
        x = lean_x * math.sin(t * math.pi * (0.82 + 0.05 * variant)) + 0.04 * t
        y = 0.055 * math.sin(t * math.pi * (1.10 + 0.12 * variant)) + 0.02 * variant * t
        path.append(Vector((x, y, z)))
    for idx in range(levels):
        t0 = idx / float(levels)
        t1 = (idx + 1) / float(levels)
        r0 = 0.175 - 0.078 * t0
        r1 = 0.175 - 0.078 * t1
        trunk_objs.append(create_cone_between(f"Trunk_Seg_{idx:02d}", path[idx], path[idx + 1], r0, r1, wood if idx % 3 else wood_light, vertices=14))
    # Raised leaf-scar rings with alternating thickness and slight irregularity (readable at game scale).
    for idx in range(1, levels):
        t = idx / float(levels)
        p = path[idx]
        major = 0.162 - 0.072 * t
        ring = create_torus(
            f"Trunk_Ring_{idx:02d}",
            p,
            major,
            0.017 + 0.006 * (idx % 2),
            wood_dark if idx % 2 else wood_light,
            scale=(1.0, 1.0, 0.52),
            rotation=(math.radians(4.0 * math.sin(idx * 1.7)), math.radians(3.0 * math.cos(idx * 1.1)), 0.0),
            major_segments=14,
            minor_segments=5,
        )
        trunk_objs.append(ring)
    # Fibrous leaf-base collar under the crown.
    for idx in range(6):
        ang = idx * math.tau / 6.0 + 0.3 * variant
        start = path[-1] + Vector((math.cos(ang) * 0.10, math.sin(ang) * 0.10, 0.06))
        end = path[-1] + Vector((math.cos(ang) * 0.22, math.sin(ang) * 0.22, 0.24))
        trunk_objs.append(create_cone_between(f"Crown_Sheath_{idx}", start, end, 0.055, 0.022, wood_light if idx % 2 else wood_dark, vertices=7))

    root_angles = [math.radians(a + 6.0 * variant) for a in (8, 64, 122, 194, 246, 300, 340)]
    for idx, angle in enumerate(root_angles):
        dx, dy = math.cos(angle), math.sin(angle)
        root = create_cone_between(
            f"Root_{idx}",
            (0.02, 0.0, 0.24),
            (dx * (0.34 + 0.03 * (idx % 2)), dy * (0.34 + 0.03 * (idx % 2)), 0.035),
            0.085,
            0.028,
            wood_light if idx % 2 else wood,
            vertices=9,
        )
        trunk_objs.append(root)

    top = path[-1]
    crown_collar = create_uv_sphere("Crown_Collar", (top.x, top.y, top.z + 0.02), (0.24, 0.24, 0.20), wood, segments=14, rings=8)
    canopy_objs.append(crown_collar)

    def add_frond(idx: int, azimuth_deg: float, length: float, rise: float, droop: float, width: float, material: bpy.types.Material, twist: float = 0.0) -> None:
        az = math.radians(azimuth_deg)
        radial = Vector((math.cos(az), math.sin(az), 0.0))
        side = Vector((-math.sin(az), math.cos(az), 0.0))
        stations = 14
        verts: list[Vector] = []
        for s_idx in range(stations + 1):
            s = s_idx / float(stations)
            r = length * s
            z = top.z + 0.08 + rise * math.sin(s * math.pi * 0.80) - droop * (s ** 1.70)
            center = Vector((top.x, top.y, 0.0)) + radial * r + Vector((0.0, 0.0, z))
            # Serrated palm-leaflet silhouette + folded V cross-section and gentle twist.
            serration = 1.0 + 0.16 * math.sin(s * stations * 3.4 + idx * 0.8)
            w = width * (math.sin(math.pi * s) ** 0.68) * serration + 0.014
            fold = 0.052 * math.sin(math.pi * s)
            tw = twist * s
            side_w = side * math.cos(tw) + Vector((0.0, 0.0, 0.0)) + radial * math.sin(tw) * 0.18
            left = center + side_w * w + Vector((0.0, 0.0, -fold))
            right = center - side_w * w + Vector((0.0, 0.0, -fold))
            rib = center + Vector((0.0, 0.0, 0.040 * math.sin(math.pi * s)))
            verts.extend([left, rib, right])
        faces: list[tuple[int, ...]] = []
        for s_idx in range(stations):
            base = s_idx * 3
            nxt = (s_idx + 1) * 3
            faces.extend([(base, nxt, nxt + 1, base + 1), (base + 1, nxt + 1, nxt + 2, base + 2)])
        frond = add_mesh_object(f"Frond_{idx:02d}", verts, faces, material)
        set_smooth(frond, True)
        add_solidify(frond, 0.006, 0.0)
        canopy_objs.append(frond)

    leaf_mats = [leaf_dark, leaf_mid, leaf_light]
    # Outer arching ring (10), middle ring (7), upper inner crown (4) for layered depth.
    for idx in range(10):
        angle = -18 + idx * 36 + (4 if idx % 2 else -3) + variant * 7
        length = 1.24 + 0.11 * math.sin(idx * 1.7 + variant * 0.9)
        add_frond(idx, angle, length, 0.40 + 0.06 * (idx % 2), 0.70 + 0.08 * ((idx + 1) % 2), 0.135, leaf_mats[idx % 3], twist=0.18 * (idx % 2))
    for idx in range(7):
        angle = 18 + idx * 51.4 + variant * 9
        length = 0.96 + 0.07 * math.sin(idx * 2.1 + variant)
        add_frond(20 + idx, angle, length, 0.68 + 0.05 * (idx % 2), 0.40 + 0.05 * (idx % 2), 0.118, leaf_mats[(idx + 1) % 3], twist=-0.14 * (idx % 2))
    for idx in range(4):
        angle = 60 + idx * 90 + variant * 11
        length = 0.68 + 0.04 * (idx % 2)
        add_frond(40 + idx, angle, length, 0.72, 0.16, 0.085, leaf_light if idx % 2 else leaf_mid)

    # Hanging date clusters below the crown.
    for cluster_idx in range(4):
        angle = math.radians(25 + cluster_idx * 95 + variant * 12)
        cx = top.x + math.cos(angle) * 0.25
        cy = top.y + math.sin(angle) * 0.25
        cz = top.z - 0.12 - cluster_idx * 0.03
        for fruit_idx in range(8):
            ox = rng.uniform(-0.10, 0.10)
            oy = rng.uniform(-0.10, 0.10)
            oz = rng.uniform(-0.14, 0.06)
            fruit = create_uv_sphere(
                f"Date_{cluster_idx}_{fruit_idx}",
                (cx + ox, cy + oy, cz + oz),
                (0.045, 0.045, 0.055),
                date_mat,
                segments=8,
                rings=5,
            )
            canopy_objs.append(fruit)

    trunk_obj = join_objects(trunk_objs, "PalmTree_Trunk", origin_to_cursor=True)
    canopy_obj = join_objects(canopy_objs, "PalmTree_Canopy", origin_to_cursor=True)
    shadow = create_radial_shadow("PalmTree_Shadow", (0.0, 0.0, 0.0), 0.98, 0.62, material=make_shadow_material(), rotation_z=math.radians(-12))
    return {
        "trunk": trunk_obj,
        "canopy": canopy_obj,
        "shadow": shadow,
        "height_world": round(top_z, 3),
        "variant": variant,
        "palette": [
            ("palm trunk", wood),
            ("scar ring", wood_dark),
            ("sheath/root", wood_light),
            ("leaf dark", leaf_dark),
            ("leaf mid", leaf_mid),
            ("leaf light", leaf_light),
            ("dates", date_mat),
        ],
    }


def create_desert_shrub() -> dict[str, object]:
    stem = make_material("Shrub_Stem", "#755634", roughness=0.90, noise_scale=9.0, noise_strength=0.20)
    stem_dry = make_material("Shrub_StemDry", "#A17C4C", roughness=0.92, noise_scale=9.0, noise_strength=0.18)
    foliage = [
        make_material("Shrub_FoliageSage", "#6E8254", roughness=0.78, noise_scale=9.0, noise_strength=0.18),
        make_material("Shrub_FoliageOlive", "#8B9555", roughness=0.78, noise_scale=9.0, noise_strength=0.16),
        make_material("Shrub_FoliageDry", "#AD9755", roughness=0.83, noise_scale=9.0, noise_strength=0.15),
        make_material("Shrub_FoliageDeep", "#4E6946", roughness=0.80, noise_scale=9.0, noise_strength=0.17),
    ]
    rng = random.Random(131)
    objs: list[bpy.types.Object] = []
    for branch_idx in range(9):
        angle = branch_idx * math.tau / 9.0 + rng.uniform(-0.28, 0.28)
        reach = rng.uniform(0.34, 0.62)
        tip = Vector((math.cos(angle) * reach, math.sin(angle) * reach, rng.uniform(0.62, 1.12)))
        base = Vector((rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), 0.06))
        objs.append(create_cone_between(f"Shrub_MainStem_{branch_idx}", base, tip, rng.uniform(0.034, 0.046), 0.012, stem if branch_idx % 2 == 0 else stem_dry, vertices=7))
        # side twigs along each main branch with leaf sprays
        for twig_idx in range(3):
            frac = 0.42 + 0.24 * twig_idx
            node = base.lerp(tip, frac)
            twig_dir = Vector((rng.uniform(-0.30, 0.30), rng.uniform(-0.30, 0.30), rng.uniform(0.12, 0.30)))
            twig_tip = node + twig_dir
            objs.append(create_cone_between(f"Shrub_Twig_{branch_idx}_{twig_idx}", node, twig_tip, 0.021, 0.007, stem_dry if twig_idx % 2 else stem, vertices=6))
            # Several shaped leaves around each twig node (no blocky clusters).
            for leaf_idx in range(4):
                la = rng.uniform(0.0, math.tau)
                spread = rng.uniform(0.08, 0.20)
                pos = twig_tip + Vector((math.cos(la) * spread * 0.6, math.sin(la) * spread * 0.6, rng.uniform(-0.05, 0.07)))
                sx = rng.uniform(0.095, 0.145)
                sy = rng.uniform(0.050, 0.080)
                sz = rng.uniform(0.022, 0.038)
                leaf = create_uv_sphere(
                    f"Shrub_Leaf_{branch_idx}_{twig_idx}_{leaf_idx}",
                    pos,
                    (sx, sy, sz),
                    foliage[(branch_idx + twig_idx + leaf_idx) % len(foliage)],
                    segments=8,
                    rings=5,
                    rotation=(rng.uniform(-0.7, 0.7), rng.uniform(-0.6, 0.6), la),
                )
                objs.append(leaf)
            # small crown tuft at the twig tip
            objs.append(
                create_uv_sphere(
                    f"Shrub_Tuft_{branch_idx}_{twig_idx}",
                    twig_tip + Vector((0.0, 0.0, 0.035)),
                    (rng.uniform(0.09, 0.13), rng.uniform(0.08, 0.11), rng.uniform(0.04, 0.065)),
                    foliage[(branch_idx + twig_idx + 1) % len(foliage)],
                    segments=8,
                    rings=5,
                    rotation=(rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(0, 3.14)),
                )
            )
    # A few dry seed stalks rising above the canopy.
    for idx in range(4):
        a = rng.uniform(0, math.tau)
        objs.append(create_cone_between(f"Shrub_DryStalk_{idx}", (0.0, 0.0, 0.15), (math.cos(a) * 0.34, math.sin(a) * 0.34, 1.22 + 0.04 * idx), 0.014, 0.004, stem_dry, vertices=5))
    body = join_objects(objs, "DesertShrub_Body", origin_to_cursor=True)
    shadow = create_radial_shadow("DesertShrub_Shadow", (0, 0, 0), 0.70, 0.42, material=make_shadow_material(), rotation_z=math.radians(15))
    return {
        "body": body,
        "shadow": shadow,
        "height_world": 1.24,
        "palette": [
            ("stem", stem),
            ("dry stem", stem_dry),
            ("foliage sage", foliage[0]),
            ("foliage olive", foliage[1]),
            ("foliage dry", foliage[2]),
            ("foliage deep", foliage[3]),
        ],
    }


def create_rock_cluster() -> dict[str, object]:
    rock_a = make_material("Rock_Sandstone", "#9A8A73", roughness=0.91, noise_scale=5.5, noise_strength=0.22, noise_detail=4.2)
    rock_b = make_material("Rock_WarmTan", "#B29A77", roughness=0.90, noise_scale=5.0, noise_strength=0.20, noise_detail=4.0)
    rock_c = make_material("Rock_ShadowFace", "#6B6054", roughness=0.94, noise_scale=5.5, noise_strength=0.22, noise_detail=4.0)
    rock_d = make_material("Rock_WeatheredTop", "#C1AD8B", roughness=0.88, noise_scale=6.5, noise_strength=0.18)
    rng = random.Random(307)
    objs: list[bpy.types.Object] = []
    main = [
        ((0.02, 0.02, 0.34), (0.50, 0.42, 0.40), rock_a, 3),
        ((-0.40, 0.16, 0.25), (0.36, 0.30, 0.30), rock_b, 2),
        ((0.38, 0.14, 0.22), (0.31, 0.27, 0.26), rock_c, 2),
        ((0.10, -0.35, 0.19), (0.33, 0.26, 0.22), rock_b, 2),
        ((-0.16, 0.32, 0.15), (0.25, 0.21, 0.18), rock_a, 2),
        ((0.24, -0.10, 0.46), (0.28, 0.26, 0.20), rock_d, 2),
    ]
    for idx, (loc, scale, mat, subdiv) in enumerate(main):
        objs.append(
            create_ico_sphere(
                f"Rock_Chunk_{idx}",
                loc,
                scale,
                mat,
                subdivisions=subdiv,
                irregular=0.24 if idx == 0 else 0.19,
                seed=500 + idx,
                rotation=(rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), rng.uniform(0, 3.14)),
                smooth=idx == 0,
            )
        )
    # Weathered chips/rubble at the base.
    for idx in range(7):
        ang = idx * math.tau / 7.0 + rng.uniform(-0.2, 0.2)
        rad = rng.uniform(0.48, 0.66)
        objs.append(
            create_ico_sphere(
                f"Rock_Pebble_{idx}",
                (math.cos(ang) * rad, math.sin(ang) * rad, 0.07),
                (rng.uniform(0.08, 0.15), rng.uniform(0.07, 0.12), rng.uniform(0.06, 0.09)),
                rock_c if idx % 2 else rock_b,
                subdivisions=1,
                irregular=0.22,
                seed=600 + idx,
                rotation=(rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 3.14)),
                smooth=False,
            )
        )
    body = join_objects(objs, "RockCluster_Body", origin_to_cursor=True)
    shadow = create_radial_shadow("RockCluster_Shadow", (0, 0, 0), 0.68, 0.42, material=make_shadow_material(), rotation_z=math.radians(-8))
    return {
        "body": body,
        "shadow": shadow,
        "height_world": 0.88,
        "palette": [
            ("sandstone", rock_a),
            ("warm tan", rock_b),
            ("shadow face", rock_c),
            ("weathered top", rock_d),
        ],
    }


def create_berry_bush() -> dict[str, object]:
    leaf_dark = make_material("BerryBush_LeafDark", "#2E552F", roughness=0.78, noise_scale=9.0, noise_strength=0.18)
    leaf_mid = make_material("BerryBush_LeafMid", "#44713B", roughness=0.78, noise_scale=9.0, noise_strength=0.17)
    leaf_light = make_material("BerryBush_LeafLight", "#658C49", roughness=0.76, noise_scale=9.0, noise_strength=0.15)
    berry_red = make_material("Berry_Red", "#C42A32", roughness=0.42, noise_scale=8.0, noise_strength=0.07)
    berry_orange = make_material("Berry_OrangeRed", "#E0652C", roughness=0.44, noise_scale=8.0, noise_strength=0.07)
    berry_purple = make_material("Berry_PurpleRed", "#7E2845", roughness=0.46, noise_scale=8.0, noise_strength=0.07)
    rng = random.Random(771)
    objs: list[bpy.types.Object] = []
    # Layered flattened leaves around the bush volume.
    for idx in range(26):
        t = idx / 26.0
        z = 0.26 + 0.62 * t
        radius = 0.48 * math.sqrt(max(0.10, 1.0 - ((z - 0.54) / 0.56) ** 2))
        theta = idx * math.pi * (3.0 - math.sqrt(5.0))
        x = math.cos(theta) * radius * rng.uniform(0.75, 1.0)
        y = math.sin(theta) * radius * 0.88 * rng.uniform(0.75, 1.0)
        objs.append(
            create_uv_sphere(
                f"BerryBush_LeafSpray_{idx:02d}",
                (x, y, z),
                (rng.uniform(0.16, 0.22), rng.uniform(0.10, 0.14), rng.uniform(0.045, 0.075)),
                [leaf_dark, leaf_mid, leaf_light][idx % 3],
                segments=10,
                rings=6,
                rotation=(rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), theta),
            )
        )
    # Dense green core lobes (smaller so leaf sprays define the silhouette).
    for idx, (loc, scale, mat) in enumerate([
        ((0.0, 0.0, 0.52), (0.34, 0.30, 0.29), leaf_dark),
        ((-0.24, 0.08, 0.46), (0.25, 0.22, 0.22), leaf_dark),
        ((0.25, 0.05, 0.44), (0.24, 0.22, 0.21), leaf_mid),
        ((0.02, -0.22, 0.42), (0.27, 0.21, 0.21), leaf_mid),
    ]):
        objs.append(create_uv_sphere(f"BerryBush_Core_{idx}", loc, scale, mat, segments=14, rings=8))
    # Prominent red/orange berries readable at game scale.
    berry_mats = [berry_red, berry_orange, berry_red, berry_purple, berry_orange]
    for idx in range(56):
        t = (idx + 0.5) / 56.0
        z = 0.26 + 0.56 * t
        radius = 0.47 * math.sqrt(max(0.12, 1.0 - ((z - 0.52) / 0.56) ** 2))
        theta = idx * math.pi * (3.0 - math.sqrt(5.0)) + 0.4
        x = math.cos(theta) * radius * 1.02
        y = math.sin(theta) * radius * 0.90
        objs.append(
            create_uv_sphere(
                f"Berry_{idx:02d}",
                (x, y, z),
                (0.062, 0.062, 0.066),
                berry_mats[idx % len(berry_mats)],
                segments=10,
                rings=6,
            )
        )
        if idx % 4 == 0:
            objs.append(
                create_uv_sphere(
                    f"BerryPair_{idx:02d}",
                    (x + 0.065, y - 0.03, z - 0.03),
                    (0.052, 0.052, 0.056),
                    berry_orange if idx % 8 else berry_red,
                    segments=9,
                    rings=5,
                )
            )
    body = join_objects(objs, "BerryBush_Body", origin_to_cursor=True)
    shadow = create_radial_shadow("BerryBush_Shadow", (0, 0, 0), 0.62, 0.38, material=make_shadow_material(), rotation_z=math.radians(11))
    return {
        "body": body,
        "shadow": shadow,
        "height_world": 0.98,
        "palette": [
            ("leaf dark", leaf_dark),
            ("leaf mid", leaf_mid),
            ("leaf light", leaf_light),
            ("berry red", berry_red),
            ("berry orange", berry_orange),
            ("berry purple", berry_purple),
        ],
    }


def create_gold_mine() -> dict[str, object]:
    rock_dark = make_material("GoldMine_RockDark", "#4D453E", roughness=0.90, noise_scale=5.5, noise_strength=0.24, noise_detail=4.2)
    rock_mid = make_material("GoldMine_RockOchre", "#7A654D", roughness=0.90, noise_scale=5.0, noise_strength=0.20)
    quartz = make_material("GoldMine_Quartz", "#C6BCAF", roughness=0.64, noise_scale=7.0, noise_strength=0.13)
    gold = make_material("GoldMine_Nugget", "#F2C34D", roughness=0.28, metallic=0.80, noise_scale=6.0, noise_strength=0.08, emission_strength=0.16)
    rng = random.Random(1013)
    objs: list[bpy.types.Object] = []
    chunks = [
        ((0.0, 0.0, 0.34), (0.50, 0.42, 0.40), rock_dark, 3),
        ((-0.39, 0.12, 0.26), (0.35, 0.30, 0.30), rock_mid, 2),
        ((0.36, 0.15, 0.25), (0.33, 0.28, 0.28), rock_dark, 2),
        ((0.08, -0.34, 0.23), (0.35, 0.26, 0.25), rock_mid, 2),
        ((-0.14, 0.30, 0.18), (0.25, 0.21, 0.20), quartz, 2),
        ((0.34, -0.23, 0.19), (0.21, 0.20, 0.19), quartz, 2),
        ((0.18, 0.28, 0.28), (0.24, 0.20, 0.22), rock_dark, 2),
    ]
    for idx, (loc, scale, mat, subdiv) in enumerate(chunks):
        objs.append(
            create_ico_sphere(
                f"GoldMine_Chunk_{idx}",
                loc,
                scale,
                mat,
                subdivisions=subdiv,
                irregular=0.20 if idx == 0 else 0.17,
                seed=800 + idx,
                rotation=(rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 3.14)),
                smooth=idx == 0,
            )
        )
    # Quartz veins + bright gold nuggets and vein plates across the visible upper/front surface.
    for idx, (loc, dims, rot) in enumerate([
        ((-0.20, 0.30, 0.45), (0.30, 0.05, 0.10), (0.25, 0.20, 0.30)),
        ((0.22, 0.28, 0.44), (0.20, 0.05, 0.09), (-0.2, 0.5, -0.3)),
        ((-0.27, -0.10, 0.42), (0.16, 0.05, 0.10), (0.3, -0.4, 0.4)),
        ((0.15, -0.26, 0.36), (0.18, 0.05, 0.08), (-0.2, 0.3, -0.4)),
    ]):
        objs.append(create_box(f"GoldMine_QuartzVein_{idx}", loc, dims, quartz, rotation=rot, bevel=0.010))
    nugget_specs = [
        (-0.20, 0.10, 0.67, 0.145),
        (0.10, -0.10, 0.70, 0.165),
        (0.31, 0.12, 0.54, 0.125),
        (-0.40, 0.19, 0.47, 0.115),
        (0.04, 0.30, 0.40, 0.115),
        (0.23, -0.25, 0.44, 0.105),
        (-0.11, -0.34, 0.41, 0.095),
        (0.34, 0.22, 0.35, 0.092),
        (-0.27, -0.14, 0.50, 0.098),
        (0.14, 0.06, 0.78, 0.105),
        (-0.06, 0.20, 0.58, 0.085),
        (0.18, 0.34, 0.30, 0.085),
        (-0.32, 0.06, 0.34, 0.080),
        (0.03, -0.20, 0.55, 0.090),
    ]
    for idx, (x, y, z, size) in enumerate(nugget_specs):
        objs.append(
            create_ico_sphere(
                f"GoldNugget_{idx}",
                (x, y, z),
                (size, size * rng.uniform(0.75, 1.10), size * rng.uniform(0.70, 1.0)),
                gold,
                subdivisions=1,
                irregular=0.16,
                seed=900 + idx,
                rotation=(rng.uniform(0, 1.5), rng.uniform(0, 1.5), rng.uniform(0, 3.1)),
                smooth=False,
            )
        )
    for idx, (loc, dims, rot) in enumerate([
        ((-0.08, 0.27, 0.59), (0.32, 0.045, 0.085), (0.45, 0.15, 0.25)),
        ((0.27, 0.03, 0.57), (0.24, 0.04, 0.075), (-0.2, 0.6, 0.5)),
        ((-0.30, 0.00, 0.44), (0.20, 0.04, 0.065), (0.3, -0.4, 0.4)),
        ((0.10, -0.32, 0.45), (0.18, 0.04, 0.060), (-0.3, 0.2, -0.2)),
    ]):
        objs.append(create_box(f"GoldVein_{idx}", loc, dims, gold, rotation=rot, bevel=0.012))
    body = join_objects(objs, "GoldMine_Body", origin_to_cursor=True)
    shadow = create_radial_shadow("GoldMine_Shadow", (0, 0, 0), 0.66, 0.40, material=make_shadow_material(), rotation_z=math.radians(-10))
    return {
        "body": body,
        "shadow": shadow,
        "height_world": 1.0,
        "palette": [
            ("dark rock", rock_dark),
            ("ochre rock", rock_mid),
            ("quartz vein", quartz),
            ("gold nugget", gold),
        ],
    }


def _math_node(nt, op: str, a=None, b=None):
    node = nt.nodes.new("ShaderNodeMath")
    node.operation = op
    if isinstance(a, (int, float)):
        node.inputs[0].default_value = float(a)
    elif a is not None:
        nt.links.new(a, node.inputs[0])
    if isinstance(b, (int, float)):
        node.inputs[1].default_value = float(b)
    elif b is not None:
        nt.links.new(b, node.inputs[1])
    return node.outputs[0]


def _periodic_noise_socket(
    nt: bpy.types.NodeTree,
    sep,
    *,
    freq_x: float,
    freq_y: float,
    scale: float,
    detail: float = 2.6,
    roughness: float = 0.56,
    w_offset: float = 0.0,
):
    """Map Generated 0..1 coordinates onto a 4D torus so the texture wraps seamlessly on all tile edges."""
    two_pi = math.tau
    ax = _math_node(nt, "MULTIPLY", sep.outputs["X"], two_pi * freq_x)
    ay = _math_node(nt, "MULTIPLY", sep.outputs["Y"], two_pi * freq_y)
    cos_x = _math_node(nt, "COSINE", ax)
    sin_x = _math_node(nt, "SINE", ax)
    cos_y = _math_node(nt, "COSINE", ay)
    sin_y = _math_node(nt, "SINE", ay)
    radius = 1.25
    cx = _math_node(nt, "MULTIPLY", cos_x, radius)
    sx = _math_node(nt, "MULTIPLY", sin_x, radius)
    cy = _math_node(nt, "MULTIPLY", cos_y, radius)
    sy = _math_node(nt, "MULTIPLY", sin_y, radius)
    if abs(w_offset) > 1e-9:
        sy = _math_node(nt, "ADD", sy, w_offset)
    combine = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(cx, combine.inputs["X"])
    nt.links.new(sx, combine.inputs["Y"])
    nt.links.new(cy, combine.inputs["Z"])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = detail
    noise.inputs["Roughness"].default_value = roughness
    noise.inputs["Distortion"].default_value = 0.0
    nt.links.new(combine.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(sy, noise.inputs["W"])
    return noise.outputs["Fac"]


def _color_ramp_socket(nt: bpy.types.NodeTree, fac_socket, colors: list[str], positions: list[float]):
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    elements = ramp.color_ramp.elements
    while len(elements) > 1:
        elements.remove(elements[-1])
    elements[0].position = positions[0]
    elements[0].color = _srgb_rgba(colors[0])
    for pos, color in zip(positions[1:], colors[1:]):
        el = elements.new(pos)
        el.color = _srgb_rgba(color)
    nt.links.new(fac_socket, ramp.inputs["Fac"])
    return ramp.outputs["Color"]


def _periodic_colored_field(
    nt: bpy.types.NodeTree,
    sep,
    palette: list[str],
    *,
    freq_x: float = 1.0,
    freq_y: float = 1.0,
    scale: float = 1.35,
    detail: float = 2.7,
    detail_w_offset: float = 0.0,
    micro_strength: float = 0.045,
):
    """Return a seamless periodic colour field and a periodic bump factor."""
    base_fac = _periodic_noise_socket(
        nt, sep, freq_x=freq_x, freq_y=freq_y, scale=scale, detail=detail, roughness=0.58, w_offset=0.0
    )
    base_color = _color_ramp_socket(nt, base_fac, palette, [0.24, 0.50, 0.78])
    micro_fac = _periodic_noise_socket(
        nt,
        sep,
        freq_x=freq_x,
        freq_y=freq_y,
        scale=scale * 3.1,
        detail=1.6,
        roughness=0.50,
        w_offset=0.61 + detail_w_offset,
    )
    micro_ramp = _color_ramp_socket(
        nt,
        micro_fac,
        ["#000000", "#808080", "#FFFFFF"],
        [0.20, 0.50, 0.80],
    )
    # Subtle multiplicative weave/grain while keeping the same low-frequency field on every variant.
    bright = _math_node(nt, "MULTIPLY", micro_ramp, micro_strength)
    add = _math_node(nt, "ADD", bright, 1.0 - micro_strength)
    # Convert grayscale scalar to RGB via a MixRGB multiply with white-ish factor.
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = 1.0
    nt.links.new(base_color, mix.inputs["Color1"])
    gray_rgb = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(add, gray_rgb.inputs["Red"])
    nt.links.new(add, gray_rgb.inputs["Green"])
    nt.links.new(add, gray_rgb.inputs["Blue"])
    nt.links.new(gray_rgb.outputs["Color"], mix.inputs["Color2"])
    return mix.outputs["Color"], base_fac


def _finish_periodic_material(
    name: str,
    color_socket,
    bump_fac,
    *,
    roughness: float,
    bump_strength: float = 0.10,
    bump_distance: float = 0.025,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is None:
        raise RuntimeError(f"periodic terrain material {name!r} was not initialized")
    nt = mat.node_tree
    principled = nt.nodes.new("ShaderNodeBsdfPrincipled")
    principled.inputs["Roughness"].default_value = roughness
    nt.links.new(color_socket, principled.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = bump_distance
    nt.links.new(bump_fac, bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], principled.inputs["Normal"])
    output = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
    return mat


TERRAIN_PALETTES = {
    "sand": ["#C8AA70", "#D2B67A", "#DCC48B"],
    "grass": ["#73824B", "#839053", "#949D5D"],
    "water": ["#477D7F", "#559393", "#67A5A2"],
}
WET_BANK_PALETTE = ["#696853", "#77735C", "#858064"]


def _make_base_terrain_material(name: str, kind: str, variant: int) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    palette = TERRAIN_PALETTES[kind]
    if kind == "sand":
        color, bump = _periodic_colored_field(nt, sep, palette, freq_x=1.0, freq_y=1.0, scale=1.18, detail=2.8, detail_w_offset=variant * 0.83)
        return _finish_periodic_material(name, color, bump, roughness=0.93, bump_strength=0.09, bump_distance=0.025)
    if kind == "grass":
        color, bump = _periodic_colored_field(nt, sep, palette, freq_x=1.0, freq_y=1.0, scale=1.42, detail=3.0, detail_w_offset=variant * 0.91)
        return _finish_periodic_material(name, color, bump, roughness=0.92, bump_strength=0.11, bump_distance=0.026)
    if kind == "water":
        # Two gentle anisotropic waves across the tile, still seamless on every edge.
        color, bump = _periodic_colored_field(nt, sep, palette, freq_x=1.0, freq_y=2.0, scale=1.55, detail=2.0, detail_w_offset=variant * 1.07, micro_strength=0.055)
        return _finish_periodic_material(name, color, bump, roughness=0.48, bump_strength=0.075, bump_distance=0.018)
    raise ValueError(kind)


def _make_transition_material(name: str, kind: str) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    x_socket = sep.outputs["X"]
    one_minus_x = _math_node(nt, "SUBTRACT", 1.0, x_socket)
    edge_mask = _math_node(nt, "MULTIPLY", x_socket, one_minus_x)
    edge_mask = _math_node(nt, "MULTIPLY", edge_mask, 4.0)
    boundary_fac = _periodic_noise_socket(nt, sep, freq_x=1.0, freq_y=2.0, scale=1.75, detail=2.0, roughness=0.55, w_offset=2.37)
    centered = _math_node(nt, "SUBTRACT", boundary_fac, 0.5)
    modulated = _math_node(nt, "MULTIPLY", centered, 0.42)
    modulated = _math_node(nt, "MULTIPLY", modulated, edge_mask)
    position = _math_node(nt, "ADD", x_socket, modulated)

    if kind == "sand_grass":
        grass_color, grass_bump = _periodic_colored_field(
            nt, sep, TERRAIN_PALETTES["grass"], freq_x=1.0, freq_y=1.0, scale=1.42, detail=3.0, detail_w_offset=0.0
        )
        sand_color, sand_bump = _periodic_colored_field(
            nt, sep, TERRAIN_PALETTES["sand"], freq_x=1.0, freq_y=1.0, scale=1.18, detail=2.8, detail_w_offset=0.0
        )
        factor_color = _color_ramp_socket(nt, position, ["#000000", "#FFFFFF"], [0.34, 0.66])
        factor_gray = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(factor_color, factor_gray.inputs["Color"])
        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MIX"
        mix.inputs["Fac"].default_value = 1.0
        nt.links.new(grass_color, mix.inputs["Color1"])
        nt.links.new(sand_color, mix.inputs["Color2"])
        nt.links.new(factor_gray.outputs["Val"], mix.inputs["Fac"])
        bump_mix = nt.nodes.new("ShaderNodeMixRGB")
        bump_mix.blend_type = "MIX"
        nt.links.new(grass_bump, bump_mix.inputs["Color1"])
        nt.links.new(sand_bump, bump_mix.inputs["Color2"])
        nt.links.new(factor_gray.outputs["Val"], bump_mix.inputs["Fac"])
        return _finish_periodic_material(name, mix.outputs["Color"], bump_mix.outputs["Color"], roughness=0.92, bump_strength=0.10, bump_distance=0.025)

    if kind == "sand_water":
        sand_color, sand_bump = _periodic_colored_field(
            nt, sep, TERRAIN_PALETTES["sand"], freq_x=1.0, freq_y=1.0, scale=1.18, detail=2.8, detail_w_offset=0.0
        )
        water_color, water_bump = _periodic_colored_field(
            nt, sep, TERRAIN_PALETTES["water"], freq_x=1.0, freq_y=2.0, scale=1.55, detail=2.0, detail_w_offset=0.0, micro_strength=0.055
        )
        wet_color, _ = _periodic_colored_field(
            nt, sep, WET_BANK_PALETTE, freq_x=1.0, freq_y=1.0, scale=1.9, detail=2.2, detail_w_offset=0.0
        )
        to_wet_gray = _color_ramp_socket(nt, position, ["#000000", "#FFFFFF"], [0.30, 0.54])
        to_wet = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(to_wet_gray, to_wet.inputs["Color"])
        to_water_gray = _color_ramp_socket(nt, position, ["#000000", "#FFFFFF"], [0.52, 0.74])
        to_water = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(to_water_gray, to_water.inputs["Color"])
        mix_wet = nt.nodes.new("ShaderNodeMixRGB")
        mix_wet.blend_type = "MIX"
        nt.links.new(sand_color, mix_wet.inputs["Color1"])
        nt.links.new(wet_color, mix_wet.inputs["Color2"])
        nt.links.new(to_wet.outputs["Val"], mix_wet.inputs["Fac"])
        mix_water = nt.nodes.new("ShaderNodeMixRGB")
        mix_water.blend_type = "MIX"
        nt.links.new(mix_wet.outputs["Color"], mix_water.inputs["Color1"])
        nt.links.new(water_color, mix_water.inputs["Color2"])
        nt.links.new(to_water.outputs["Val"], mix_water.inputs["Fac"])
        bump_mix = nt.nodes.new("ShaderNodeMixRGB")
        bump_mix.blend_type = "MIX"
        nt.links.new(sand_bump, bump_mix.inputs["Color1"])
        nt.links.new(water_bump, bump_mix.inputs["Color2"])
        nt.links.new(to_water.outputs["Val"], bump_mix.inputs["Fac"])
        return _finish_periodic_material(name, mix_water.outputs["Color"], bump_mix.outputs["Color"], roughness=0.78, bump_strength=0.075, bump_distance=0.022)
    raise ValueError(kind)


TERRAIN_TILES: list[tuple[str, str, int]] = [
    ("sand_00", "sand", 0),
    ("sand_01", "sand", 1),
    ("sand_02", "sand", 2),
    ("grass_00", "grass", 0),
    ("grass_01", "grass", 1),
    ("grass_02", "grass", 2),
    ("shallow_water_00", "water", 0),
    ("shallow_water_01", "water", 1),
    ("sand_grass_transition", "sand_grass", 0),
    ("sand_water_transition", "sand_water", 0),
]


def create_terrain_tile(tile_key: str) -> tuple[bpy.types.Object, bpy.types.Material]:
    lookup = {key: (kind, variant) for key, kind, variant in TERRAIN_TILES}
    if tile_key not in lookup:
        raise ValueError(f"unknown tile key: {tile_key}")
    kind, variant = lookup[tile_key]
    if kind in ("sand", "grass", "water"):
        mat = _make_base_terrain_material(f"Terrain_{tile_key}", kind, variant)
    else:
        mat = _make_transition_material(f"Terrain_{tile_key}", kind)
    # Slightly oversized world plane fills the diamond corners; runtime cleanup expands alpha by one pixel.
    plane = create_plane(f"TerrainTile_{tile_key}", (0.0, 0.0, 0.0), 1.008, mat)
    return plane, mat

def set_mask_materials(team_obj: bpy.types.Object) -> list[bpy.types.Material | None]:
    original = []
    mask_mat = make_emission_mask_material()
    for idx in range(len(team_obj.material_slots)):
        original.append(team_obj.material_slots[idx].material)
        team_obj.material_slots[idx].material = mask_mat
    return original


def restore_materials(obj: bpy.types.Object, original: list[bpy.types.Material | None]) -> None:
    for idx, material in enumerate(original):
        if idx < len(obj.material_slots):
            obj.material_slots[idx].material = material
