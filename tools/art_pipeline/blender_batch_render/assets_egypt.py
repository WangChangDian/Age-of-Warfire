"""Original procedural P0 Ancient Egyptian building, vegetation, resource and terrain samples."""

from __future__ import annotations

import math
import random

import bpy
from mathutils import Vector

from camera_rig import hex_to_linear, srgb_to_linear
from mesh_helpers import (
    add_mesh_object,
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


def create_town_center() -> dict[str, object]:
    mudbrick = make_material("Town_Mudbrick", "#B88756", roughness=0.89, noise_scale=4.5, noise_strength=0.16)
    mudbrick_light = make_material("Town_MudbrickLight", "#D2AA72", roughness=0.88, noise_scale=5.5, noise_strength=0.14)
    mudbrick_dark = make_material("Town_MudbrickDark", "#7D5535", roughness=0.92, noise_scale=4.0, noise_strength=0.18)
    roof_clay = make_material("Town_RoofClay", "#D7C095", roughness=0.86, noise_scale=5.0, noise_strength=0.12)
    wood = make_material("Town_PalmWood", "#684228", roughness=0.82, noise_scale=6.0, noise_strength=0.20)
    wood_light = make_material("Town_PalmWoodLight", "#8A5C34", roughness=0.82, noise_scale=6.0, noise_strength=0.16)
    lapis = make_material("Town_LapisBlue", "#1D5D7A", roughness=0.62, noise_scale=5.0, noise_strength=0.10)
    turquoise = make_material("Town_Turquoise", "#2D8A8B", roughness=0.58, noise_scale=5.0, noise_strength=0.10)
    gold = make_material("Town_Gold", "#D0A13D", roughness=0.42, metallic=0.40)
    terracotta = make_material("Town_Terracotta", "#A85338", roughness=0.82, noise_scale=4.0, noise_strength=0.12)
    dark_door = make_material("Town_DoorDarkWood", "#3D281C", roughness=0.84, noise_scale=4.0, noise_strength=0.16)
    team_cloth = make_material("Town_TeamCloth_Base", "#D7DAD6", roughness=0.82, noise_scale=6.0, noise_strength=0.06)

    body: list[bpy.types.Object] = []
    team: list[bpy.types.Object] = []

    def add_body(obj: bpy.types.Object) -> bpy.types.Object:
        body.append(obj)
        return obj

    def add_team(obj: bpy.types.Object) -> bpy.types.Object:
        team.append(obj)
        return obj

    # Stepped plinth.
    add_body(create_box("Plinth_Lower", (0.0, 0.0, 0.10), (3.30, 3.30, 0.20), mudbrick_dark, bevel=0.07))
    add_body(create_box("Plinth_Upper", (0.0, 0.0, 0.25), (2.94, 2.94, 0.12), roof_clay, bevel=0.05))
    # Subtle gold and lapis inlay band around plinth front edges (thin strips rather than a full ring).
    add_body(create_box("Plinth_Inlay_Lapis_Front", (0.0, 1.525, 0.18), (2.55, 0.035, 0.06), lapis, bevel=0.008))
    add_body(create_box("Plinth_Inlay_Gold_Front", (0.0, 1.552, 0.12), (2.35, 0.028, 0.032), gold, bevel=0.006))
    add_body(create_box("Plinth_Inlay_Lapis_Right", (1.525, 0.0, 0.18), (0.035, 2.55, 0.06), lapis, bevel=0.008))

    # Low courtyard wall with a centered front gate opening on +Y.
    wall_h = 0.52
    wall_t = 0.16
    wall_z = 0.31 + wall_h * 0.5
    add_body(create_box("Wall_Back", (0.0, -1.46, wall_z), (2.92, wall_t, wall_h), mudbrick_light, bevel=0.035))
    add_body(create_box("Wall_Left", (-1.46, 0.0, wall_z), (wall_t, 2.92, wall_h), mudbrick, bevel=0.035))
    add_body(create_box("Wall_Right", (1.46, 0.0, wall_z), (wall_t, 2.92, wall_h), mudbrick, bevel=0.035))
    add_body(create_box("Wall_Front_L", (-0.93, 1.46, wall_z), (1.00, wall_t, wall_h), mudbrick_light, bevel=0.035))
    add_body(create_box("Wall_Front_R", (0.93, 1.46, wall_z), (1.00, wall_t, wall_h), mudbrick_light, bevel=0.035))
    # Wall cap stones / crenels on visible +X and +Y walls.
    for idx, x in enumerate([-1.15, -0.75, -0.35, 0.35, 0.75, 1.15]):
        add_body(create_box(f"GateWall_Cap_L_{idx}", (x, 1.46, 0.61), (0.19, 0.20, 0.10), roof_clay, bevel=0.02))
    for idx, y in enumerate([-1.0, -0.55, -0.10, 0.35, 0.80]):
        add_body(create_box(f"Wall_Cap_R_{idx}", (1.46, y, 0.61), (0.20, 0.22, 0.10), roof_clay, bevel=0.02))
    for idx, y in enumerate([-1.0, -0.55, -0.10, 0.35, 0.80]):
        add_body(create_box(f"Wall_Cap_L_{idx}", (-1.46, y, 0.61), (0.20, 0.22, 0.10), roof_clay, bevel=0.02))
    for idx, x in enumerate([-1.16, -0.78, -0.40, 0.0, 0.40, 0.78, 1.16]):
        add_body(create_box(f"Wall_Cap_Back_{idx}", (x, -1.46, 0.61), (0.19, 0.20, 0.10), roof_clay, bevel=0.02))

    # Main battered mudbrick hall.
    add_body(_battered_block("MainHall", (0.0, -0.28), 0.31, 1.69, 2.12, 1.62, mudbrick, bevel=0.04))
    add_body(create_box("MainHall_Frieze_Lapis", (0.0, -0.28, 1.60), (1.80, 1.66, 0.11), lapis, bevel=0.018))
    add_body(create_box("MainHall_Frieze_Gold", (0.0, -0.28, 1.665), (1.87, 1.73, 0.045), gold, bevel=0.012))
    add_body(create_box("MainHall_Frieze_Turquoise", (0.0, -0.28, 1.54), (1.82, 1.68, 0.04), turquoise, bevel=0.01))

    # Roof-level palm logs running across the hall.
    for idx, y in enumerate([-0.93, -0.69, -0.45, -0.21, 0.03, 0.27]):
        add_body(
            create_cone_between(
                f"PalmLog_Main_{idx}",
                (-1.17, y, 1.735),
                (1.17, y, 1.735),
                0.037,
                0.037,
                wood if idx % 2 == 0 else wood_light,
                vertices=8,
            )
        )

    # Upper roof room / tower.
    add_body(_battered_block("UpperRoom", (0.0, -0.29), 1.70, 2.22, 1.28, 1.04, mudbrick_light, bevel=0.035))
    add_body(create_box("UpperRoom_Frieze_Lapis", (0.0, -0.29, 2.13), (1.18, 1.01, 0.085), lapis, bevel=0.014))
    add_body(create_box("UpperRoom_Frieze_Gold", (0.0, -0.29, 2.182), (1.23, 1.06, 0.035), gold, bevel=0.009))
    add_body(create_box("UpperRoom_RoofSlab", (0.0, -0.29, 2.265), (1.14, 1.14, 0.09), roof_clay, bevel=0.025))
    for idx, y in enumerate([-0.68, -0.49, -0.30, -0.11, 0.08]):
        add_body(
            create_cone_between(
                f"PalmLog_Upper_{idx}",
                (-0.68, y, 2.325),
                (0.68, y, 2.325),
                0.028,
                0.028,
                wood_light if idx % 2 else wood,
                vertices=7,
            )
        )

    # Entrance door, lintel and gold solar disc on +Y face.
    add_body(create_box("Door", (0.0, 0.655, 0.70), (0.40, 0.085, 0.74), dark_door, bevel=0.03))
    add_body(create_box("Door_GoldStrip_L", (-0.235, 0.66, 0.70), (0.055, 0.095, 0.82), gold, bevel=0.01))
    add_body(create_box("Door_GoldStrip_R", (0.235, 0.66, 0.70), (0.055, 0.095, 0.82), gold, bevel=0.01))
    add_body(create_box("Door_Lintel_Lapis", (0.0, 0.66, 1.135), (0.56, 0.10, 0.11), lapis, bevel=0.018))
    add_body(create_box("Door_Lintel_Gold", (0.0, 0.672, 1.20), (0.63, 0.105, 0.036), gold, bevel=0.008))
    solar_disc = create_cone(
        "SolarDisc_Gold",
        (-0.0, 0.67, 1.36),
        0.145,
        0.145,
        0.046,
        gold,
        vertices=24,
        rotation=(math.pi * 0.5, 0.0, 0.0),
        smooth=True,
        bevel=0.0,
    )
    add_body(solar_disc)
    # Small twin obelisk-like wall ornaments flanking the disc.
    for side, x in (("L", -0.30), ("R", 0.30)):
        add_body(_battered_block(f"Wall_Pylon_{side}", (x, 0.64), 1.18, 1.52, 0.16, 0.095, mudbrick_dark, bevel=0.018))
        add_body(create_box(f"Wall_Pylon_Tip_{side}", (x, 0.64, 1.545), (0.075, 0.075, 0.06), gold, bevel=0.012))

    # Steps at entrance and through the front wall.
    add_body(create_box("Steps_Upper", (0.0, 0.88, 0.365), (0.72, 0.25, 0.075), roof_clay, bevel=0.018))
    add_body(create_box("Steps_Mid", (0.0, 1.05, 0.325), (0.96, 0.30, 0.065), roof_clay, bevel=0.018))
    add_body(create_box("Steps_Lower", (0.0, 1.22, 0.29), (1.18, 0.28, 0.055), roof_clay, bevel=0.018))

    # Porch posts, beams and striped blue/linen awning.
    for side, x in (("L", -0.73), ("R", 0.73)):
        add_body(create_cone_between(f"Porch_Post_{side}", (x, 0.74, 0.30), (x, 0.74, 1.47), 0.062, 0.052, wood, vertices=9))
        add_body(create_box(f"Porch_Capital_{side}", (x, 0.74, 1.46), (0.20, 0.20, 0.07), gold, bevel=0.015))
        add_body(create_box(f"Porch_Base_{side}", (x, 0.74, 0.335), (0.18, 0.18, 0.08), mudbrick_dark, bevel=0.018))
    add_body(create_cone_between("Porch_Crossbeam", (-0.86, 0.74, 1.50), (0.86, 0.74, 1.50), 0.045, 0.045, wood_light, vertices=8))
    awning_colors = [lapis, lead_linen := make_material("Town_AwningLinen", "#D9C79B", roughness=0.88), turquoise, lead_linen, terracotta]
    for idx, material in enumerate(awning_colors):
        x = -0.56 + idx * 0.28
        add_body(
            create_box(
                f"Porch_Awning_{idx}",
                (x, 0.73, 1.455 - abs(idx - 2) * 0.008),
                (0.265, 0.58, 0.035),
                material,
                rotation=(math.radians(-10.0), 0.0, 0.0),
                bevel=0.01,
            )
        )

    # Clay storage jars near the left wall for scale and courtyard life.
    for idx, (x, y, scale) in enumerate([(-0.92, 0.94, 1.0), (-0.68, 1.10, 0.82), (1.05, 0.92, 0.90)]):
        jar_body = create_uv_sphere(
            f"StorageJar_{idx}",
            (x, y, 0.42 + 0.06 * scale),
            (0.16 * scale, 0.16 * scale, 0.21 * scale),
            terracotta,
            segments=10,
            rings=7,
        )
        add_body(jar_body)
        jar_neck = create_cone(
            f"StorageJar_Neck_{idx}",
            (x, y, 0.64 + 0.06 * scale),
            0.085 * scale,
            0.065 * scale,
            0.12 * scale,
            turquoise if idx == 1 else mudbrick_dark,
            vertices=10,
            smooth=True,
        )
        add_body(jar_neck)

    # Local Team Color zones: two hanging banners under the porch and two roof pennants on poles.
    for idx, x in enumerate((-0.91, 0.91)):
        pole = create_cone_between(
            f"Banner_Pole_{idx}",
            (x, 0.78, 0.32),
            (x, 0.78, 1.50),
            0.035,
            0.03,
            wood,
            vertices=8,
        )
        add_body(pole)
        add_body(create_box(f"Banner_Bar_{idx}", (x, 0.78, 1.44), (0.30, 0.045, 0.045), wood_light, bevel=0.008))
        add_team(create_box(f"Team_Banner_{idx}", (x + (0.10 if idx == 0 else -0.10), 0.785, 1.23), (0.20, 0.034, 0.39), team_cloth, bevel=0.018))
        # Simple split-tail triangle below the rectangular banner.
        tail = add_mesh_object(
            f"Team_BannerTail_{idx}",
            [
                Vector((x + (0.10 if idx == 0 else -0.10) - 0.10, 0.783, 1.035)),
                Vector((x + (0.10 if idx == 0 else -0.10) + 0.10, 0.783, 1.035)),
                Vector((x + (0.10 if idx == 0 else -0.10), 0.783, 0.92)),
            ],
            [(0, 1, 2)],
            team_cloth,
        )
        add_team(tail)

    body_obj = join_objects(body, "TownCenter_Body", origin_to_cursor=True)
    team_obj = join_objects(team, "TownCenter_Team", origin_to_cursor=True)
    return {
        "body": body_obj,
        "team": team_obj,
        "height_world": 2.57,
    }


def create_palm_tree() -> dict[str, object]:
    wood = make_material("Palm_Trunk", "#7B5838", roughness=0.87, noise_scale=5.0, noise_strength=0.22)
    wood_dark = make_material("Palm_TrunkBand", "#4F3524", roughness=0.90, noise_scale=8.0, noise_strength=0.18)
    wood_light = make_material("Palm_Root", "#936B42", roughness=0.88, noise_scale=6.0, noise_strength=0.20)
    leaf_dark = make_material("Palm_LeafDark", "#315F37", roughness=0.74, noise_scale=7.0, noise_strength=0.16)
    leaf_mid = make_material("Palm_LeafMid", "#4F7A3D", roughness=0.74, noise_scale=7.0, noise_strength=0.18)
    leaf_light = make_material("Palm_LeafLight", "#77964A", roughness=0.72, noise_scale=7.0, noise_strength=0.15)
    date_mat = make_material("Palm_Dates", "#B96D2A", roughness=0.62, noise_scale=5.0, noise_strength=0.12)

    trunk_objs: list[bpy.types.Object] = []
    canopy_objs: list[bpy.types.Object] = []

    # Slightly curved, tapered segmented trunk with ring bands.
    levels = 10
    top_z = 3.0
    path: list[Vector] = []
    for idx in range(levels + 1):
        t = idx / float(levels)
        z = top_z * t
        x = 0.13 * math.sin(t * math.pi * 0.85) + 0.04 * t
        y = 0.05 * math.sin(t * math.pi * 1.15)
        path.append(Vector((x, y, z)))
    for idx in range(levels):
        t0 = idx / float(levels)
        t1 = (idx + 1) / float(levels)
        r0 = 0.17 - 0.075 * t0
        r1 = 0.17 - 0.075 * t1
        trunk_objs.append(
            create_cone_between(
                f"Trunk_Seg_{idx:02d}",
                path[idx],
                path[idx + 1],
                r0,
                r1,
                wood,
                vertices=12,
            )
        )
    for idx in range(2, levels, 2):
        t = idx / float(levels)
        p = path[idx]
        ring = create_torus(
            f"Trunk_Ring_{idx:02d}",
            p,
            0.158 - 0.065 * t,
            0.018,
            wood_dark,
            scale=(1.0, 1.0, 0.55),
            major_segments=12,
            minor_segments=5,
        )
        trunk_objs.append(ring)

    # Root flare around the base.
    root_angles = [math.radians(a) for a in (12, 72, 134, 198, 252, 318)]
    for idx, angle in enumerate(root_angles):
        dx, dy = math.cos(angle), math.sin(angle)
        root = create_cone_between(
            f"Root_{idx}",
            (0.02, 0.0, 0.22),
            (dx * 0.36, dy * 0.36, 0.035),
            0.085,
            0.03,
            wood_light if idx % 2 else wood,
            vertices=8,
        )
        trunk_objs.append(root)

    top = path[-1]
    crown_collar = create_uv_sphere(
        "Crown_Collar",
        (top.x, top.y, top.z + 0.02),
        (0.24, 0.24, 0.20),
        wood,
        segments=12,
        rings=7,
    )
    canopy_objs.append(crown_collar)

    def add_frond(idx: int, azimuth_deg: float, length: float, rise: float, droop: float, width: float, material: bpy.types.Material) -> None:
        az = math.radians(azimuth_deg)
        radial = Vector((math.cos(az), math.sin(az), 0.0))
        side = Vector((-math.sin(az), math.cos(az), 0.0))
        stations = 10
        verts: list[Vector] = []
        for s_idx in range(stations + 1):
            s = s_idx / float(stations)
            r = length * s
            z = top.z + 0.08 + rise * math.sin(s * math.pi * 0.78) - droop * (s ** 1.65)
            center = Vector((top.x, top.y, 0.0)) + radial * r + Vector((0.0, 0.0, z))
            w = width * (math.sin(math.pi * s) ** 0.72) + 0.018
            # Folded V cross-section so leaves catch the upper-left key light.
            left = center + side * w + Vector((0.0, 0.0, -0.045 * math.sin(math.pi * s)))
            right = center - side * w + Vector((0.0, 0.0, -0.045 * math.sin(math.pi * s)))
            rib = center + Vector((0.0, 0.0, 0.035 * math.sin(math.pi * s)))
            verts.extend([left, rib, right])
        faces: list[tuple[int, int, int, int]] = []
        for s_idx in range(stations):
            base = s_idx * 3
            nxt = (s_idx + 1) * 3
            faces.extend(
                [
                    (base, nxt, nxt + 1, base + 1),
                    (base + 1, nxt + 1, nxt + 2, base + 2),
                ]
            )
        frond = add_mesh_object(f"Frond_{idx:02d}", verts, faces, material)
        set_smooth(frond, True)
        canopy_objs.append(frond)

    # Two rings of arching fronds plus short upright center leaves.
    leaf_mats = [leaf_dark, leaf_mid, leaf_light]
    for idx in range(9):
        angle = -15 + idx * 42 + (5 if idx % 2 else -3)
        length = 1.28 + 0.12 * math.sin(idx * 1.7)
        add_frond(idx, angle, length, 0.42 + 0.06 * (idx % 2), 0.66 + 0.09 * ((idx + 1) % 2), 0.14, leaf_mats[idx % 3])
    for idx in range(6):
        angle = 30 + idx * 58
        add_frond(20 + idx, angle, 0.92 + 0.05 * (idx % 2), 0.70, 0.34 + 0.05 * (idx % 2), 0.115, leaf_mats[(idx + 1) % 3])
    # Short upward central shoots.
    for idx in range(3):
        angle = 75 + idx * 118
        add_frond(40 + idx, angle, 0.66, 0.68, 0.13, 0.085, leaf_light if idx % 2 else leaf_mid)

    # Date clusters hanging just below the crown collar.
    rng = random.Random(20261221)
    for cluster_idx in range(3):
        angle = math.radians(35 + cluster_idx * 130)
        cx = top.x + math.cos(angle) * 0.25
        cy = top.y + math.sin(angle) * 0.25
        cz = top.z - 0.12 - cluster_idx * 0.035
        for fruit_idx in range(7):
            ox = rng.uniform(-0.10, 0.10)
            oy = rng.uniform(-0.10, 0.10)
            oz = rng.uniform(-0.12, 0.06)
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
    shadow = create_radial_shadow("PalmTree_Shadow", (0.0, 0.0, 0.0), 0.95, 0.60, material=make_shadow_material(), rotation_z=math.radians(-12))
    return {
        "trunk": trunk_obj,
        "canopy": canopy_obj,
        "shadow": shadow,
        "height_world": 3.65,
    }


def create_desert_shrub() -> dict[str, object]:
    stem_a = make_material("Shrub_Stem", "#7A5934", roughness=0.90, noise_scale=8.0, noise_strength=0.18)
    stem_b = make_material("Shrub_StemDry", "#A07B4B", roughness=0.92, noise_scale=8.0, noise_strength=0.16)
    foliage = [
        make_material("Shrub_FoliageSage", "#74865A", roughness=0.80, noise_scale=8.0, noise_strength=0.18),
        make_material("Shrub_FoliageOlive", "#8E9657", roughness=0.80, noise_scale=8.0, noise_strength=0.16),
        make_material("Shrub_FoliageDry", "#AF9A5B", roughness=0.84, noise_scale=8.0, noise_strength=0.15),
    ]
    rng = random.Random(13)
    objs: list[bpy.types.Object] = []
    # Woody stems fan out from root base.
    for idx in range(7):
        angle = rng.uniform(0.0, 2.0 * math.pi)
        reach = rng.uniform(0.36, 0.58)
        tip = Vector((math.cos(angle) * reach, math.sin(angle) * reach, rng.uniform(0.62, 1.08)))
        objs.append(
            create_cone_between(
                f"Shrub_MainStem_{idx}",
                (rng.uniform(-0.06, 0.06), rng.uniform(-0.06, 0.06), 0.08),
                tip,
                rng.uniform(0.038, 0.052),
                0.014,
                stem_a if idx % 2 == 0 else stem_b,
                vertices=7,
            )
        )
        # two side twigs per main stem
        for twig_idx in range(2):
            mid = (tip * 0.52) + Vector((rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12), rng.uniform(-0.02, 0.08)))
            twig_tip = mid + Vector((rng.uniform(-0.28, 0.28), rng.uniform(-0.28, 0.28), rng.uniform(0.12, 0.34)))
            objs.append(
                create_cone_between(
                    f"Shrub_Twig_{idx}_{twig_idx}",
                    mid,
                    twig_tip,
                    0.026,
                    0.009,
                    stem_b if twig_idx else stem_a,
                    vertices=6,
                )
            )
            # leaf clusters on twig tips
            objs.append(
                create_ico_sphere(
                    f"Shrub_Leaves_{idx}_{twig_idx}",
                    twig_tip,
                    (rng.uniform(0.16, 0.24), rng.uniform(0.13, 0.20), rng.uniform(0.08, 0.13)),
                    foliage[(idx + twig_idx) % len(foliage)],
                    subdivisions=1,
                    irregular=0.12,
                    seed=100 + idx * 3 + twig_idx,
                    rotation=(rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0.0, 3.14)),
                    smooth=True,
                )
            )
        # top leaf fan
        objs.append(
            create_ico_sphere(
                f"Shrub_Crown_{idx}",
                tip + Vector((0.0, 0.0, 0.06)),
                (0.20, 0.16, 0.11),
                foliage[idx % len(foliage)],
                subdivisions=1,
                irregular=0.10,
                seed=200 + idx,
                rotation=(0.0, 0.0, rng.uniform(0.0, 3.14)),
                smooth=True,
            )
        )
    body = join_objects(objs, "DesertShrub_Body", origin_to_cursor=True)
    shadow = create_radial_shadow("DesertShrub_Shadow", (0, 0, 0), 0.68, 0.40, material=make_shadow_material(), rotation_z=math.radians(15))
    return {"body": body, "shadow": shadow, "height_world": 1.24}


def create_rock_cluster() -> dict[str, object]:
    rock_a = make_material("Rock_Sandstone", "#9C8D76", roughness=0.91, noise_scale=4.0, noise_strength=0.18)
    rock_b = make_material("Rock_WarmTan", "#B59D7A", roughness=0.91, noise_scale=4.5, noise_strength=0.17)
    rock_c = make_material("Rock_DarkFace", "#756B5F", roughness=0.93, noise_scale=4.0, noise_strength=0.18)
    rng = random.Random(33)
    specs = [
        ((0.0, 0.0, 0.34), (0.46, 0.38, 0.37), rock_a),
        ((-0.36, 0.18, 0.24), (0.34, 0.28, 0.28), rock_b),
        ((0.34, 0.15, 0.22), (0.30, 0.26, 0.25), rock_c),
        ((0.08, -0.32, 0.20), (0.32, 0.25, 0.22), rock_b),
        ((-0.12, 0.34, 0.16), (0.24, 0.20, 0.18), rock_a),
    ]
    objs: list[bpy.types.Object] = []
    for idx, (loc, scale, mat) in enumerate(specs):
        objs.append(
            create_ico_sphere(
                f"Rock_Chunk_{idx}",
                loc,
                scale,
                mat,
                subdivisions=2,
                irregular=0.18,
                seed=500 + idx,
                rotation=(rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), rng.uniform(0, 3.14)),
                smooth=False,
            )
        )
    # small rubble
    for idx in range(4):
        objs.append(
            create_ico_sphere(
                f"Rock_Pebble_{idx}",
                (rng.uniform(-0.55, 0.55), rng.uniform(-0.48, 0.48), 0.07),
                (rng.uniform(0.09, 0.14), rng.uniform(0.08, 0.12), 0.08),
                rock_c if idx % 2 else rock_b,
                subdivisions=1,
                irregular=0.15,
                seed=600 + idx,
                smooth=False,
            )
        )
    body = join_objects(objs, "RockCluster_Body", origin_to_cursor=True)
    shadow = create_radial_shadow("RockCluster_Shadow", (0, 0, 0), 0.66, 0.40, material=make_shadow_material(), rotation_z=math.radians(-8))
    return {"body": body, "shadow": shadow, "height_world": 0.88}


def create_berry_bush() -> dict[str, object]:
    leaf_dark = make_material("BerryBush_LeafDark", "#355C35", roughness=0.78, noise_scale=8.0, noise_strength=0.18)
    leaf_mid = make_material("BerryBush_LeafMid", "#4C7840", roughness=0.78, noise_scale=8.0, noise_strength=0.17)
    leaf_light = make_material("BerryBush_LeafLight", "#6B904D", roughness=0.76, noise_scale=8.0, noise_strength=0.15)
    berry_red = make_material("Berry_Red", "#B72E35", roughness=0.50, noise_scale=8.0, noise_strength=0.08)
    berry_orange = make_material("Berry_OrangeRed", "#D45A2D", roughness=0.52, noise_scale=8.0, noise_strength=0.08)
    berry_purple = make_material("Berry_PurpleRed", "#772A42", roughness=0.52, noise_scale=8.0, noise_strength=0.08)
    rng = random.Random(77)
    objs: list[bpy.types.Object] = []
    # Dense rounded leafy shell.
    centers = [
        ((0.0, 0.0, 0.55), (0.46, 0.40, 0.36), leaf_mid),
        ((-0.30, 0.08, 0.50), (0.34, 0.30, 0.29), leaf_dark),
        ((0.31, 0.06, 0.47), (0.32, 0.30, 0.27), leaf_mid),
        ((0.02, -0.27, 0.45), (0.36, 0.28, 0.27), leaf_light),
        ((0.03, 0.27, 0.43), (0.30, 0.25, 0.24), leaf_dark),
        ((-0.16, -0.18, 0.75), (0.26, 0.23, 0.20), leaf_light),
        ((0.18, 0.15, 0.76), (0.25, 0.22, 0.20), leaf_mid),
    ]
    for idx, (loc, scale, mat) in enumerate(centers):
        objs.append(
            create_ico_sphere(
                f"BerryBush_LeafCluster_{idx}",
                loc,
                scale,
                mat,
                subdivisions=2,
                irregular=0.11,
                seed=700 + idx,
                rotation=(rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(0, 3.14)),
                smooth=True,
            )
        )
    # Red/orange berries distributed over visible shell.
    berry_mats = [berry_red, berry_orange, berry_purple]
    for idx in range(38):
        t = (idx + 0.5) / 38.0
        z = 0.28 + 0.53 * t
        # deterministic spiral around bush surface
        radius = 0.45 * math.sqrt(max(0.12, 1.0 - ((z - 0.53) / 0.54) ** 2))
        theta = idx * math.pi * (3.0 - math.sqrt(5.0))
        x = math.cos(theta) * radius * 1.0
        y = math.sin(theta) * radius * 0.90
        if z < 0.38:
            z = 0.38 + rng.uniform(-0.03, 0.03)
        objs.append(
            create_uv_sphere(
                f"Berry_{idx:02d}",
                (x, y, z),
                (0.055, 0.055, 0.060),
                berry_mats[idx % len(berry_mats)],
                segments=8,
                rings=5,
            )
        )
        # occasional paired berry
        if idx % 5 == 0:
            objs.append(
                create_uv_sphere(
                    f"BerryPair_{idx:02d}",
                    (x + 0.055, y - 0.02, z - 0.025),
                    (0.045, 0.045, 0.052),
                    berry_orange,
                    segments=8,
                    rings=5,
                )
            )
    body = join_objects(objs, "BerryBush_Body", origin_to_cursor=True)
    shadow = create_radial_shadow("BerryBush_Shadow", (0, 0, 0), 0.60, 0.36, material=make_shadow_material(), rotation_z=math.radians(11))
    return {"body": body, "shadow": shadow, "height_world": 0.98}


def create_gold_mine() -> dict[str, object]:
    rock_dark = make_material("GoldMine_RockDark", "#5D554C", roughness=0.90, noise_scale=4.0, noise_strength=0.20)
    rock_mid = make_material("GoldMine_RockOchre", "#8C7354", roughness=0.90, noise_scale=4.5, noise_strength=0.18)
    quartz = make_material("GoldMine_Quartz", "#B6ADA2", roughness=0.72, noise_scale=5.0, noise_strength=0.14)
    gold = make_material("GoldMine_Nugget", "#E1B541", roughness=0.34, metallic=0.62, noise_scale=6.0, noise_strength=0.10, emission_strength=0.10)
    rng = random.Random(101)
    objs: list[bpy.types.Object] = []
    chunks = [
        ((0.0, 0.0, 0.34), (0.48, 0.40, 0.39), rock_dark),
        ((-0.37, 0.12, 0.26), (0.34, 0.30, 0.30), rock_mid),
        ((0.35, 0.15, 0.25), (0.32, 0.28, 0.28), rock_dark),
        ((0.08, -0.32, 0.24), (0.34, 0.26, 0.25), rock_mid),
        ((-0.14, 0.30, 0.18), (0.24, 0.20, 0.20), quartz),
        ((0.34, -0.22, 0.19), (0.20, 0.19, 0.18), quartz),
    ]
    for idx, (loc, scale, mat) in enumerate(chunks):
        objs.append(
            create_ico_sphere(
                f"GoldMine_Chunk_{idx}",
                loc,
                scale,
                mat,
                subdivisions=2,
                irregular=0.16,
                seed=800 + idx,
                rotation=(rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 3.14)),
                smooth=False,
            )
        )
    # Bright visible gold nuggets and vein shards across the upper/front surface.
    nugget_specs = [
        (-0.20, 0.08, 0.64, 0.13),
        (0.10, -0.10, 0.67, 0.15),
        (0.30, 0.12, 0.52, 0.11),
        (-0.38, 0.19, 0.45, 0.10),
        (0.04, 0.28, 0.38, 0.10),
        (0.22, -0.25, 0.41, 0.095),
        (-0.10, -0.33, 0.39, 0.085),
        (0.33, 0.22, 0.33, 0.08),
        (-0.27, -0.14, 0.47, 0.085),
        (0.12, 0.05, 0.76, 0.09),
    ]
    for idx, (x, y, z, size) in enumerate(nugget_specs):
        objs.append(
            create_ico_sphere(
                f"GoldNugget_{idx}",
                (x, y, z),
                (size, size * rng.uniform(0.75, 1.1), size * rng.uniform(0.70, 1.0)),
                gold,
                subdivisions=1,
                irregular=0.16,
                seed=900 + idx,
                rotation=(rng.uniform(0, 1.5), rng.uniform(0, 1.5), rng.uniform(0, 3.1)),
                smooth=False,
            )
        )
    # Thin gold vein plates for readable resource distinction at game scale.
    for idx, (loc, dims, rot) in enumerate(
        [
            ((-0.08, 0.265, 0.57), (0.30, 0.045, 0.08), (0.45, 0.15, 0.25)),
            ((0.27, 0.02, 0.55), (0.22, 0.04, 0.07), (-0.2, 0.6, 0.5)),
            ((-0.30, 0.0, 0.42), (0.18, 0.04, 0.06), (0.3, -0.4, 0.4)),
        ]
    ):
        objs.append(create_box(f"GoldVein_{idx}", loc, dims, gold, rotation=rot, bevel=0.012))
    body = join_objects(objs, "GoldMine_Body", origin_to_cursor=True)
    shadow = create_radial_shadow("GoldMine_Shadow", (0, 0, 0), 0.64, 0.38, material=make_shadow_material(), rotation_z=math.radians(-10))
    return {"body": body, "shadow": shadow, "height_world": 1.0}


def _make_base_terrain_material(name: str, base_hex: str, variant: int, *, water: bool = False) -> bpy.types.Material:
    # Each variant shifts the 3D noise coordinate, preventing identical repeat tiles.
    offsets = [(0.0, 0.0, 0.0), (1.37, 0.61, 0.0), (2.71, 1.93, 0.0)]
    if water:
        return make_material(
            name,
            base_hex,
            roughness=0.32,
            metallic=0.0,
            noise_scale=5.5 + variant * 0.35,
            noise_strength=0.24,
            noise_detail=4.5,
            noise_offset=offsets[variant % 3],
        )
    return make_material(
        name,
        base_hex,
        roughness=0.92,
        metallic=0.0,
        noise_scale=7.0 + variant * 0.7,
        noise_strength=0.22 if not water else 0.24,
        noise_detail=4.5,
        noise_offset=offsets[variant % 3],
    )


def _make_transition_material(name: str, kind: str) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    nt = bpy.data.materials.new(name).node_tree
    if nt is None:
        raise RuntimeError("new material unexpectedly has no node tree")
    nt.nodes.clear()

    if kind == "sand_grass":
        # x=0 (lower grid-j side) is grass; x=1 (higher grid-j side) is sand so tile bands connect without hard seams.
        colors = ["#87964F", "#6F8746", "#CDAE70", "#D6BC80"]
        stops = [0.0, 0.39, 0.58, 1.0]
    elif kind == "sand_water":
        colors = ["#D6BC80", "#BFA66F", "#6C7B51", "#4D9BA0", "#8EC7BF"]
        stops = [0.0, 0.38, 0.49, 0.58, 1.0]
    else:
        raise ValueError(kind)

    texcoord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(texcoord.outputs["Generated"], sep.inputs["Vector"])

    # Low-frequency boundary noise keeps the transition organic inside the diamond.
    boundary_noise = nt.nodes.new("ShaderNodeTexNoise")
    boundary_noise.noise_dimensions = "3D"
    boundary_noise.inputs["Scale"].default_value = 5.2
    boundary_noise.inputs["Detail"].default_value = 3.2
    boundary_noise.inputs["Roughness"].default_value = 0.58
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (0.8 if kind == "sand_grass" else 2.4, 0.4, 0.0)
    nt.links.new(texcoord.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], boundary_noise.inputs["Vector"])

    centered = nt.nodes.new("ShaderNodeMath")
    centered.operation = "SUBTRACT"
    centered.inputs[1].default_value = 0.5
    nt.links.new(boundary_noise.outputs["Fac"], centered.inputs[0])
    scale_noise = nt.nodes.new("ShaderNodeMath")
    scale_noise.operation = "MULTIPLY"
    scale_noise.inputs[1].default_value = 0.30
    nt.links.new(centered.outputs[0], scale_noise.inputs[0])
    mix_x = nt.nodes.new("ShaderNodeMath")
    mix_x.operation = "ADD"
    nt.links.new(sep.outputs["X"], mix_x.inputs[0])
    nt.links.new(scale_noise.outputs[0], mix_x.inputs[1])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    # Rebuild stops.
    elements = ramp.color_ramp.elements
    while len(elements) > 1:
        elements.remove(elements[-1])
    elements[0].position = stops[0]
    elements[0].color = _srgb_rgba(colors[0])
    for pos, color in zip(stops[1:], colors[1:]):
        el = elements.new(pos)
        el.color = _srgb_rgba(color)
    nt.links.new(mix_x.outputs[0], ramp.inputs["Fac"])

    # Fine texture variation multiplied into the palette.
    detail_noise = nt.nodes.new("ShaderNodeTexNoise")
    detail_noise.noise_dimensions = "3D"
    detail_noise.inputs["Scale"].default_value = 13.0
    detail_noise.inputs["Detail"].default_value = 4.0
    detail_noise.inputs["Roughness"].default_value = 0.65
    nt.links.new(texcoord.outputs["Generated"], detail_noise.inputs["Vector"])
    detail_ramp = nt.nodes.new("ShaderNodeValToRGB")
    detail_ramp.color_ramp.elements[0].position = 0.25
    detail_ramp.color_ramp.elements[0].color = (0.72, 0.72, 0.72, 1.0)
    detail_ramp.color_ramp.elements[1].position = 0.78
    detail_ramp.color_ramp.elements[1].color = (1.14, 1.14, 1.14, 1.0)
    nt.links.new(detail_noise.outputs["Fac"], detail_ramp.inputs["Fac"])

    multiply = nt.nodes.new("ShaderNodeMixRGB")
    multiply.blend_type = "MULTIPLY"
    multiply.inputs["Fac"].default_value = 1.0
    nt.links.new(ramp.outputs["Color"], multiply.inputs["Color1"])
    nt.links.new(detail_ramp.outputs["Color"], multiply.inputs["Color2"])

    principled = nt.nodes.new("ShaderNodeBsdfPrincipled")
    principled.inputs["Roughness"].default_value = 0.42 if kind == "sand_water" else 0.90
    nt.links.new(multiply.outputs["Color"], principled.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.06
    bump.inputs["Distance"].default_value = 0.04
    nt.links.new(detail_noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], principled.inputs["Normal"])
    output = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
    return bpy.data.materials[name]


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
    if tile_key.startswith("sand_") and tile_key not in ("sand_grass_transition", "sand_water_transition"):
        variant = int(tile_key.split("_")[1])
        mat = _make_base_terrain_material(f"Terrain_{tile_key}", "#D2B474", variant)
    elif tile_key.startswith("grass_"):
        variant = int(tile_key.split("_")[1])
        mat = _make_base_terrain_material(f"Terrain_{tile_key}", "#82924D", variant)
    elif tile_key.startswith("shallow_water_"):
        variant = int(tile_key.split("_")[-1])
        mat = _make_base_terrain_material(f"Terrain_{tile_key}", "#4D9BA0", variant, water=True)
    elif tile_key == "sand_grass_transition":
        mat = _make_transition_material(f"Terrain_{tile_key}", "sand_grass")
    elif tile_key == "sand_water_transition":
        mat = _make_transition_material(f"Terrain_{tile_key}", "sand_water")
    else:
        raise ValueError(f"unknown tile key: {tile_key}")
    plane = create_plane(f"TerrainTile_{tile_key}", (0.0, 0.0, 0.0), 1.002, mat)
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
