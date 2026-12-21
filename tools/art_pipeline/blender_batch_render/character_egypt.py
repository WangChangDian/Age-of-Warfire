"""Original low-poly Ancient Egyptian Age I villager P0 rig and Idle/Walk actions."""

from __future__ import annotations

import math

import bpy
from mathutils import Vector

from mesh_helpers import (
    assign_bone_group,
    create_box,
    create_cone,
    create_cone_between,
    create_torus,
    create_uv_sphere,
    join_objects,
    make_material,
)

DIRECTION_VECTORS = {
    "N": (0.0, 1.0),
    "NE": (1.0, 1.0),
    "E": (1.0, 0.0),
    "SE": (1.0, -1.0),
    "S": (0.0, -1.0),
    "SW": (-1.0, -1.0),
    "W": (-1.0, 0.0),
    "NW": (-1.0, 1.0),
}

ANIMATION_FRAME_COUNTS = {"idle": 6, "walk": 8}


def _scale_y(obj: bpy.types.Object, factor: float) -> bpy.types.Object:
    obj.scale.y *= factor
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    obj.select_set(False)
    return obj


def _create_villager_armature() -> bpy.types.Object:
    arm_data = bpy.data.armatures.new("EgyptVillagerRig")
    rig = bpy.data.objects.new("EgyptVillagerRig", arm_data)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = arm_data.edit_bones

    definitions = [
        ("root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.20), None),
        ("pelvis", (0.0, 0.0, 0.78), (0.0, 0.0, 1.02), "root"),
        ("spine", (0.0, 0.0, 1.02), (0.0, 0.0, 1.32), "pelvis"),
        ("head", (0.0, 0.0, 1.34), (0.0, 0.0, 1.72), "spine"),
        ("upper_arm_L", (0.23, 0.0, 1.29), (0.34, 0.02, 1.10), "spine"),
        ("lower_arm_L", (0.34, 0.02, 1.10), (0.38, 0.05, 0.89), "upper_arm_L"),
        ("hand_L", (0.38, 0.05, 0.89), (0.40, 0.08, 0.79), "lower_arm_L"),
        ("upper_arm_R", (-0.23, 0.0, 1.29), (-0.34, 0.02, 1.10), "spine"),
        ("lower_arm_R", (-0.34, 0.02, 1.10), (-0.38, 0.05, 0.89), "upper_arm_R"),
        ("hand_R", (-0.38, 0.05, 0.89), (-0.40, 0.08, 0.79), "lower_arm_R"),
        ("thigh_L", (0.11, 0.0, 0.80), (0.11, 0.0, 0.46), "pelvis"),
        ("shin_L", (0.11, 0.0, 0.46), (0.11, 0.015, 0.10), "thigh_L"),
        ("foot_L", (0.11, 0.015, 0.10), (0.11, 0.19, 0.06), "shin_L"),
        ("thigh_R", (-0.11, 0.0, 0.80), (-0.11, 0.0, 0.46), "pelvis"),
        ("shin_R", (-0.11, 0.0, 0.46), (-0.11, 0.015, 0.10), "thigh_R"),
        ("foot_R", (-0.11, 0.015, 0.10), (-0.11, 0.19, 0.06), "shin_R"),
    ]
    for name, head, tail, parent_name in definitions:
        bone = edit_bones.new(name)
        bone.head = head
        bone.tail = tail
        if parent_name:
            bone.parent = edit_bones[parent_name]
            bone.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.show_in_front = True
    arm_data.display_type = "OCTAHEDRAL"
    return rig


def _create_actions(rig: bpy.types.Object) -> dict[str, bpy.types.Action]:
    animated_names = [
        "root",
        "pelvis",
        "spine",
        "head",
        "upper_arm_L",
        "lower_arm_L",
        "hand_L",
        "upper_arm_R",
        "lower_arm_R",
        "hand_R",
        "thigh_L",
        "shin_L",
        "foot_L",
        "thigh_R",
        "shin_R",
        "foot_R",
    ]
    if rig.animation_data is None:
        rig.animation_data_create()

    actions: dict[str, bpy.types.Action] = {}
    for action_name, count in ANIMATION_FRAME_COUNTS.items():
        action = bpy.data.actions.new(f"EgyptVillager_{action_name.capitalize()}")
        rig.animation_data.action = action
        for pose_bone in rig.pose.bones:
            pose_bone.rotation_mode = "XYZ"

        # Key the final frame to frame 0 as well so loops are seamless.
        for frame in range(count + 1):
            t = (frame % count) / float(count)
            phase = 2.0 * math.pi * t
            poses: dict[str, tuple[float, float, float]] = {name: (0.0, 0.0, 0.0) for name in animated_names}
            locations: dict[str, tuple[float, float, float]] = {name: (0.0, 0.0, 0.0) for name in animated_names}

            if action_name == "idle":
                breathe = math.sin(phase)
                second = math.sin(phase + math.pi * 0.45)
                locations["root"] = (0.0, 0.012 * breathe, 0.0)
                poses["spine"] = (0.018 * breathe, 0.025 * second, 0.018 * second)
                poses["head"] = (0.012 * second, 0.065 * second, 0.0)
                poses["upper_arm_L"] = (0.035 * second, 0.0, -0.02 * breathe)
                poses["lower_arm_L"] = (0.07 + 0.025 * breathe, 0.0, 0.0)
                poses["upper_arm_R"] = (-0.025 * second, 0.0, 0.015 * breathe)
                poses["lower_arm_R"] = (0.05 + 0.015 * breathe, 0.0, 0.0)
                poses["hand_R"] = (0.02 * second, 0.0, 0.0)
                poses["thigh_L"] = (0.015 * breathe, 0.0, -0.012)
                poses["thigh_R"] = (-0.015 * breathe, 0.0, 0.012)
                poses["shin_L"] = (-0.015 * max(0.0, breathe), 0.0, 0.0)
                poses["shin_R"] = (-0.015 * max(0.0, -breathe), 0.0, 0.0)
            else:
                stride = math.sin(phase)
                left_forward = max(0.0, stride)
                right_forward = max(0.0, -stride)
                bob = 0.018 * math.cos(phase * 2.0)
                locations["root"] = (0.0, bob, 0.0)
                poses["pelvis"] = (0.0, 0.04 * stride, 0.025 * stride)
                poses["spine"] = (0.035, -0.06 * stride, -0.025 * stride)
                poses["head"] = (-0.02, 0.025 * stride, 0.015 * stride)
                poses["thigh_L"] = (0.44 * stride, 0.0, 0.0)
                poses["thigh_R"] = (-0.44 * stride, 0.0, 0.0)
                poses["shin_L"] = (-0.58 * max(0.0, -stride) - 0.06 * right_forward, 0.0, 0.0)
                poses["shin_R"] = (-0.58 * max(0.0, stride) - 0.06 * left_forward, 0.0, 0.0)
                poses["foot_L"] = (0.10 * left_forward, 0.0, 0.0)
                poses["foot_R"] = (0.10 * right_forward, 0.0, 0.0)
                poses["upper_arm_L"] = (-0.28 * stride, 0.0, -0.03)
                poses["lower_arm_L"] = (0.13 + 0.08 * left_forward, 0.0, 0.0)
                poses["upper_arm_R"] = (0.10 * stride, 0.0, 0.02)
                poses["lower_arm_R"] = (0.10 + 0.03 * right_forward, 0.0, 0.0)
                poses["hand_R"] = (-0.02 * stride, 0.0, 0.0)

            for name in animated_names:
                pose_bone = rig.pose.bones[name]
                pose_bone.rotation_euler = poses[name]
                pose_bone.location = locations[name]
                pose_bone.keyframe_insert(data_path="rotation_euler", frame=frame)
                if name == "root":
                    pose_bone.keyframe_insert(data_path="location", frame=frame)
        actions[action_name] = action

    rig.animation_data.action = actions["idle"]
    bpy.context.scene.frame_set(0)
    bpy.context.view_layer.update()
    return actions


def create_villager() -> dict[str, object]:
    skin = make_material("Egypt_Skin_Tan", "#A9653A", roughness=0.74, noise_scale=6.0, noise_strength=0.10)
    skin_shadow = make_material("Egypt_Skin_Shadow", "#7D4729", roughness=0.78)
    linen = make_material("Egypt_Linen", "#D8C79F", roughness=0.86, noise_scale=8.0, noise_strength=0.09)
    linen_light = make_material("Egypt_Linen_Light", "#EEE1BD", roughness=0.88, noise_scale=7.0, noise_strength=0.06)
    team_cloth = make_material("Egypt_TeamCloth_Base", "#D7DAD6", roughness=0.82, noise_scale=7.0, noise_strength=0.05)
    lapis = make_material("Egypt_LapisBlue", "#1E607C", roughness=0.55, noise_scale=5.0, noise_strength=0.10)
    terracotta = make_material("Egypt_Terracotta", "#9A4D34", roughness=0.78)
    gold = make_material("Egypt_Gold", "#C99A3D", roughness=0.46, metallic=0.35)
    wood = make_material("Egypt_PalmWood", "#6B4629", roughness=0.82, noise_scale=7.0, noise_strength=0.16)
    bronze = make_material("Egypt_Bronze", "#9B6A30", roughness=0.42, metallic=0.48)
    dark_eye = make_material("Egypt_EyeDark", "#1C1714", roughness=0.58)
    leather = make_material("Egypt_Leather", "#573B29", roughness=0.84)

    body_parts: list[bpy.types.Object] = []
    team_parts: list[bpy.types.Object] = []

    def add_body(obj: bpy.types.Object, bone: str) -> None:
        assign_bone_group(obj, bone)
        body_parts.append(obj)

    def add_team(obj: bpy.types.Object, bone: str) -> None:
        assign_bone_group(obj, bone)
        team_parts.append(obj)

    # Feet, shins and thighs.
    for side, x in (("L", 0.11), ("R", -0.11)):
        foot = create_uv_sphere(
            f"Foot_{side}",
            (x, 0.055, 0.065),
            (0.095, 0.18, 0.06),
            leather,
            segments=12,
            rings=6,
        )
        add_body(foot, f"foot_{side}")
        shin = create_cone_between(
            f"Shin_{side}",
            (x, 0.0, 0.11),
            (x, 0.0, 0.46),
            0.068,
            0.085,
            skin,
            vertices=10,
        )
        add_body(shin, f"shin_{side}")
        thigh = create_cone_between(
            f"Thigh_{side}",
            (x, 0.0, 0.46),
            (x, 0.0, 0.80),
            0.095,
            0.115,
            skin,
            vertices=10,
        )
        add_body(thigh, f"thigh_{side}")

    # Linen kilt with front pleat.
    kilt = create_cone(
        "Kilt",
        (0.0, 0.0, 0.91),
        0.30,
        0.225,
        0.31,
        linen,
        vertices=14,
        smooth=True,
    )
    _scale_y(kilt, 0.78)
    add_body(kilt, "pelvis")
    pleat = create_box(
        "Kilt_FrontPleat",
        (0.0, 0.215, 0.88),
        (0.13, 0.028, 0.34),
        linen_light,
        rotation=(math.radians(-5.0), 0.0, 0.0),
        bevel=0.018,
    )
    add_body(pleat, "pelvis")

    # Torso.
    torso = create_cone(
        "Torso",
        (0.0, 0.0, 1.17),
        0.195,
        0.245,
        0.31,
        skin,
        vertices=12,
        smooth=True,
    )
    _scale_y(torso, 0.66)
    add_body(torso, "spine")

    # Broad collar: lapis ring with gold outer rim.
    collar_gold = create_torus(
        "BroadCollar_GoldRim",
        (0.0, 0.0, 1.325),
        0.265,
        0.036,
        gold,
        scale=(1.0, 0.72, 0.68),
        major_segments=18,
        minor_segments=6,
    )
    add_body(collar_gold, "spine")
    collar_blue = create_torus(
        "BroadCollar_Lapis",
        (0.0, 0.0, 1.318),
        0.225,
        0.044,
        lapis,
        scale=(1.0, 0.70, 0.68),
        major_segments=18,
        minor_segments=6,
    )
    add_body(collar_blue, "spine")
    collar_red = create_torus(
        "BroadCollar_Terracotta",
        (0.0, 0.0, 1.309),
        0.186,
        0.024,
        terracotta,
        scale=(1.0, 0.68, 0.70),
        major_segments=16,
        minor_segments=5,
    )
    add_body(collar_red, "spine")

    neck = create_cone_between("Neck", (0.0, 0.0, 1.29), (0.0, 0.0, 1.42), 0.075, 0.072, skin, vertices=10)
    add_body(neck, "head")

    # Head and face.
    head = create_uv_sphere("Head", (0.0, 0.015, 1.535), (0.172, 0.153, 0.198), skin, segments=14, rings=9)
    add_body(head, "head")
    jaw = create_uv_sphere("Jaw", (0.0, 0.055, 1.455), (0.125, 0.105, 0.11), skin_shadow, segments=12, rings=7)
    add_body(jaw, "head")
    nose = create_cone_between(
        "Nose",
        (0.0, 0.148, 1.545),
        (0.0, 0.235, 1.512),
        0.036,
        0.014,
        skin_shadow,
        vertices=8,
    )
    add_body(nose, "head")
    for side, x in (("L", 0.062), ("R", -0.062)):
        eye = create_uv_sphere(
            f"Eye_{side}",
            (x, 0.153, 1.575),
            (0.020, 0.013, 0.013),
            dark_eye,
            segments=8,
            rings=5,
        )
        add_body(eye, "head")
        brow = create_box(
            f"Brow_{side}",
            (x, 0.151, 1.605),
            (0.062, 0.018, 0.012),
            dark_eye,
            rotation=(0.0, 0.0, math.radians(-4.0 if side == "L" else 4.0)),
            bevel=0.004,
        )
        add_body(brow, "head")
        ear = create_uv_sphere(
            f"Ear_{side}",
            (0.168 if side == "L" else -0.168, 0.012, 1.535),
            (0.032, 0.038, 0.055),
            skin_shadow,
            segments=8,
            rings=5,
        )
        add_body(ear, "head")

    # Linen headcloth cap and side flaps.
    headcloth = create_uv_sphere(
        "Headcloth_Cap",
        (0.0, -0.032, 1.625),
        (0.208, 0.176, 0.145),
        linen,
        segments=14,
        rings=8,
    )
    add_body(headcloth, "head")
    for side, x in (("L", 0.169), ("R", -0.169)):
        flap = create_box(
            f"Headcloth_Flap_{side}",
            (x, 0.036, 1.485),
            (0.07, 0.105, 0.29),
            linen_light,
            rotation=(0.0, math.radians(4.0 if side == "L" else -4.0), 0.0),
            bevel=0.025,
        )
        add_body(flap, "head")
    back_drape = create_box(
        "Headcloth_Back",
        (0.0, -0.125, 1.43),
        (0.31, 0.05, 0.31),
        linen_light,
        rotation=(math.radians(-5.0), 0.0, 0.0),
        bevel=0.035,
    )
    add_body(back_drape, "head")

    # Team colour zones: narrow headband, belt and hanging sash.
    headband = create_torus(
        "Team_Headband",
        (0.0, -0.006, 1.642),
        0.194,
        0.027,
        team_cloth,
        scale=(1.0, 0.88, 0.74),
        major_segments=18,
        minor_segments=6,
    )
    add_team(headband, "head")
    belt = create_torus(
        "Team_Belt",
        (0.0, 0.0, 1.03),
        0.238,
        0.034,
        team_cloth,
        scale=(1.0, 0.76, 0.72),
        major_segments=18,
        minor_segments=6,
    )
    add_team(belt, "pelvis")
    sash = create_box(
        "Team_Sash",
        (0.135, 0.202, 0.862),
        (0.065, 0.035, 0.34),
        team_cloth,
        rotation=(math.radians(-4.0), math.radians(-5.0), math.radians(-3.0)),
        bevel=0.016,
    )
    add_team(sash, "pelvis")

    # Arms, hands and joints.
    arm_definitions = [
        ("L", 0.23, 0.34, 0.38, 0.40),
        ("R", -0.23, -0.34, -0.38, -0.40),
    ]
    for side, sx, ex, wx, hx in arm_definitions:
        upper = create_cone_between(
            f"UpperArm_{side}",
            (sx, 0.0, 1.285),
            (ex, 0.02, 1.10),
            0.072,
            0.060,
            skin,
            vertices=9,
        )
        add_body(upper, f"upper_arm_{side}")
        elbow = create_uv_sphere(
            f"Elbow_{side}",
            (ex, 0.02, 1.10),
            (0.068, 0.065, 0.068),
            skin_shadow,
            segments=10,
            rings=6,
        )
        add_body(elbow, f"lower_arm_{side}")
        lower = create_cone_between(
            f"LowerArm_{side}",
            (ex, 0.02, 1.10),
            (wx, 0.05, 0.89),
            0.058,
            0.050,
            skin,
            vertices=9,
        )
        add_body(lower, f"lower_arm_{side}")
        hand = create_uv_sphere(
            f"Hand_{side}",
            (hx, 0.075, 0.835),
            (0.064, 0.068, 0.078),
            skin_shadow,
            segments=10,
            rings=6,
        )
        add_body(hand, f"hand_{side}")
        wrist_band = create_torus(
            f"WristBand_{side}",
            (wx * 0.985, 0.053, 0.90),
            0.057,
            0.014,
            lapis if side == "L" else terracotta,
            scale=(1.0, 1.0, 0.65),
            major_segments=12,
            minor_segments=5,
        )
        add_body(wrist_band, f"lower_arm_{side}")

    # Simple wooden hoe with bronze blade carried in right hand.
    tool_handle = create_cone_between(
        "Tool_Handle",
        (-0.425, 0.085, 0.12),
        (-0.438, 0.060, 1.37),
        0.026,
        0.022,
        wood,
        vertices=8,
    )
    add_body(tool_handle, "hand_R")
    tool_blade = create_box(
        "Tool_Blade",
        (-0.438, 0.175, 0.18),
        (0.19, 0.24, 0.052),
        bronze,
        rotation=(math.radians(12.0), 0.0, 0.0),
        bevel=0.025,
    )
    add_body(tool_blade, "hand_R")
    tool_binding = create_torus(
        "Tool_Binding",
        (-0.432, 0.075, 0.82),
        0.042,
        0.012,
        leather,
        scale=(1.0, 1.0, 0.8),
        major_segments=12,
        minor_segments=5,
    )
    add_body(tool_binding, "hand_R")

    body = join_objects(body_parts, "Villager_Body")
    team = join_objects(team_parts, "Villager_Team")
    rig = _create_villager_armature()
    for mesh in (body, team):
        modifier = mesh.modifiers.new(name="VillagerArmature", type="ARMATURE")
        modifier.object = rig
        mesh.parent = rig

    actions = _create_actions(rig)
    return {
        "rig": rig,
        "body": body,
        "team": team,
        "actions": actions,
        "height_world": 1.755,
    }


def set_villager_direction(rig: bpy.types.Object, direction: str) -> None:
    dx, dy = DIRECTION_VECTORS[direction]
    length = math.hypot(dx, dy)
    dx /= length
    dy /= length
    # Rest model faces local +Y. Rotation around Z maps +Y to (dx, dy).
    rig.rotation_euler[0] = 0.0
    rig.rotation_euler[1] = 0.0
    rig.rotation_euler[2] = math.atan2(-dx, dy)


def set_villager_action_frame(rig: bpy.types.Object, actions: dict[str, bpy.types.Action], action_name: str, frame: int) -> None:
    rig.animation_data.action = actions[action_name]
    bpy.context.scene.frame_set(int(frame))
    bpy.context.view_layer.update()
