"""Original high-detail Ancient Egyptian Age I villager for M1B-R4-A.

M1B-R4-A replaces the former voxel-remeshed low-poly final surface with an original
procedural high-detail model built from Subdivision Surface lofts, Bevel/Solidify cloth,
Blender Curve lashings/handles, individual fingers/toes, layered regalia and a 28-bone
rig. Every rendered mesh carries a UVMap and every material uses project-original
Style Kit BaseColor/Roughness/Normal/AO Image Textures.

Direction vectors are kept in config/p0_egypt_age1.json only. All geometry, texture
data and animation are generated from code in this repository; no reference-image or
AI-generated pixels are loaded or embedded.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

import bpy
from mathutils import Vector

_PIPELINE_ROOT = Path(__file__).resolve().parents[1]
if str(_PIPELINE_ROOT) not in sys.path:
    sys.path.insert(0, str(_PIPELINE_ROOT))

from camera_rig import PX_PER_WORLD_UNIT, hex_to_linear  # noqa: E402
from style_kit.materials import make_material_library  # noqa: E402
from style_kit.modeling import (
    add_mesh_grid,
    backup_hidden_parts,
    cloth_grid,
    curve_tube,
    ellipsoid,
    ensure_uv_layer,
    join_mesh_objects,
    ring_loft_z,
    triangle_count,
    tube_loft,
    uv_coverage_audit,
)
from style_kit.textures import generate_texture_library

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "p0_egypt_age1.json"
DEFAULT_TEXTURE_ROOT = Path.home() / ".warfire" / "smoke" / "m1b-r4a-villager-20261222"
EXPECTED_CONFIG_SCHEMA = "m1b-p0-egypt-age1-config-v3"


def load_direction_table(config_path: Path | str | None = None) -> dict[str, dict]:
    """Load the single-source-of-truth direction table from the versioned config."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG
    cfg = json.loads(path.read_text(encoding="utf-8"))
    if cfg.get("schema_version") != EXPECTED_CONFIG_SCHEMA:
        raise ValueError(f"unexpected config schema_version: {cfg.get('schema_version')!r}")
    table: dict[str, dict] = {}
    for name in cfg["directions"]:
        entry = cfg["direction_table"][name]
        table[name] = {
            "grid_vector": [int(entry["grid_vector"][0]), int(entry["grid_vector"][1])],
            "blender_world_vector": [float(entry["blender_world_vector"][0]), float(entry["blender_world_vector"][1])],
            "screen_unit_vector": [float(entry["screen_unit_vector"][0]), float(entry["screen_unit_vector"][1])],
        }
    return table


def load_animation_spec(config_path: Path | str | None = None) -> dict[str, dict]:
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG
    cfg = json.loads(path.read_text(encoding="utf-8"))
    if cfg.get("schema_version") != EXPECTED_CONFIG_SCHEMA:
        raise ValueError(f"unexpected config schema_version: {cfg.get('schema_version')!r}")
    return {name: dict(data) for name, data in cfg["animations"].items()}


def _digit_layout(side: str, sx: float) -> dict[str, tuple[Vector, Vector, Vector]]:
    """A-Pose finger centreline points for a relaxed open hand (local +Y is forward)."""
    return {
        "index": (
            Vector((0.579 * sx, 0.105, 0.807)),
            Vector((0.593 * sx, 0.119, 0.772)),
            Vector((0.602 * sx, 0.136, 0.736)),
        ),
        "middle": (
            Vector((0.583 * sx, 0.136, 0.802)),
            Vector((0.598 * sx, 0.151, 0.766)),
            Vector((0.608 * sx, 0.168, 0.726)),
        ),
        "ring": (
            Vector((0.577 * sx, 0.168, 0.805)),
            Vector((0.588 * sx, 0.184, 0.773)),
            Vector((0.595 * sx, 0.201, 0.739)),
        ),
        "pinky": (
            Vector((0.564 * sx, 0.195, 0.812)),
            Vector((0.570 * sx, 0.210, 0.786)),
            Vector((0.575 * sx, 0.228, 0.758)),
        ),
        "thumb": (
            Vector((0.535 * sx, 0.092, 0.846)),
            Vector((0.510 * sx, 0.116, 0.827)),
            Vector((0.490 * sx, 0.143, 0.804)),
        ),
    }


def _build_bone_definitions() -> list[tuple[str, tuple[float, float, float], tuple[float, float, float], str | None]]:
    defs: list[tuple[str, tuple[float, float, float], tuple[float, float, float], str | None]] = [
        ("root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.12), None),
        ("pelvis", (0.0, 0.0, 0.84), (0.0, 0.0, 1.04), "root"),
        ("spine", (0.0, 0.0, 1.04), (0.0, 0.0, 1.36), "pelvis"),
        ("head", (0.0, 0.0, 1.38), (0.0, 0.0, 1.79), "spine"),
        ("upper_arm_L", (0.245, 0.0, 1.325), (0.405, 0.030, 1.105), "spine"),
        ("lower_arm_L", (0.405, 0.030, 1.105), (0.525, 0.105, 0.930), "upper_arm_L"),
        ("hand_L", (0.525, 0.105, 0.930), (0.568, 0.145, 0.830), "lower_arm_L"),
        ("upper_arm_R", (-0.245, 0.0, 1.325), (-0.405, 0.030, 1.105), "spine"),
        ("lower_arm_R", (-0.405, 0.030, 1.105), (-0.525, 0.105, 0.930), "upper_arm_R"),
        ("hand_R", (-0.525, 0.105, 0.930), (-0.568, 0.145, 0.830), "lower_arm_R"),
        ("thigh_L", (0.105, 0.0, 0.850), (0.110, 0.022, 0.480), "pelvis"),
        ("shin_L", (0.110, 0.022, 0.480), (0.110, 0.008, 0.110), "thigh_L"),
        ("foot_L", (0.110, 0.008, 0.110), (0.110, 0.195, 0.045), "shin_L"),
        ("thigh_R", (-0.105, 0.0, 0.850), (-0.110, 0.022, 0.480), "pelvis"),
        ("shin_R", (-0.110, 0.022, 0.480), (-0.110, 0.008, 0.110), "thigh_R"),
        ("foot_R", (-0.110, 0.008, 0.110), (-0.110, 0.195, 0.045), "shin_R"),
        ("cloth_sash", (0.125, 0.155, 1.005), (0.137, 0.180, 0.720), "pelvis"),
        ("cloth_back", (0.0, -0.160, 1.005), (0.0, -0.185, 0.680), "pelvis"),
    ]
    for side, sx in (("L", 1.0), ("R", -1.0)):
        for digit, points in _digit_layout(side, sx).items():
            head = points[0]
            tail = points[-1]
            defs.append(
                (
                    f"{digit}_{side}",
                    (float(head.x), float(head.y), float(head.z)),
                    (float(tail.x), float(tail.y), float(tail.z)),
                    f"hand_{side}",
                )
            )
    return defs


BONE_DEFINITIONS = _build_bone_definitions()


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _smoothstep(a: float, b: float, x: float) -> float:
    t = _clamp01((x - a) / (b - a))
    return t * t * (3.0 - 2.0 * t)


def _dist_point_segment(point: Vector, head: Vector, tail: Vector) -> float:
    ab = tail - head
    denom = ab.length_squared
    if denom <= 1e-12:
        return (point - head).length
    t = max(0.0, min(1.0, (point - head).dot(ab) / denom))
    return (point - (head + ab * t)).length


def _create_villager_armature() -> bpy.types.Object:
    arm_data = bpy.data.armatures.new("EgyptVillagerRig")
    rig = bpy.data.objects.new("EgyptVillagerRig", arm_data)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = arm_data.edit_bones
    for name, head, tail, parent_name in BONE_DEFINITIONS:
        bone = edit_bones.new(name)
        bone.head = head
        bone.tail = tail
        if parent_name:
            bone.parent = edit_bones[parent_name]
            bone.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.show_in_front = True
    arm_data.display_type = "OCTAHEDRAL"
    rig["r4a_bone_count"] = len(BONE_DEFINITIONS)
    rig["r4a_bone_contract"] = "16 core locomotion bones + 10 finger bones + 2 cloth helper bones"
    return rig


def _core_weight_bones() -> list[str]:
    return [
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


def _assign_smooth_body_weights(body: bpy.types.Object) -> None:
    """Smooth proximity weights across core joints; fingers and cloth helpers stay explicit."""
    core_names = _core_weight_bones()
    bone_lookup = {name: (Vector(head), Vector(tail)) for name, head, tail, _ in BONE_DEFINITIONS if name in core_names}
    groups = {name: body.vertex_groups.new(name=name) for name in core_names}
    buckets: dict[tuple[str, float], list[int]] = {}

    for vert in body.data.vertices:
        p = Vector(vert.co)
        ax = abs(p.x)
        weights: dict[str, float] = {}

        def add_candidates(names: Iterable[str], sigma: float, power: float = 4.0) -> None:
            vals: dict[str, float] = {}
            for name in names:
                if name not in bone_lookup:
                    continue
                h, t = bone_lookup[name]
                d = _dist_point_segment(p, h, t)
                if d < sigma * 2.8:
                    vals[name] = 1.0 / ((d / max(1e-4, sigma)) ** power + 1e-3)
            if vals:
                total = sum(vals.values())
                for name, value in vals.items():
                    weights[name] = weights.get(name, 0.0) + value / total

        # Arms: shoulder -> elbow -> wrist -> palm; include torso blend near shoulder.
        if ax > 0.185 and 0.70 < p.z < 1.43:
            side = "L" if p.x >= 0.0 else "R"
            arm_names = [f"upper_arm_{side}", f"lower_arm_{side}", f"hand_{side}"]
            if p.z > 1.22:
                arm_names.append("spine")
            add_candidates(arm_names, 0.095)
        # Legs and feet: thigh -> knee -> ankle -> foot, with pelvis blend near hip.
        elif p.z < 0.98 and (ax > 0.015 or p.z < 0.78):
            side = "L" if p.x >= 0.0 else "R"
            names = [f"thigh_{side}", f"shin_{side}", f"foot_{side}"]
            if p.z > 0.78:
                names.append("pelvis")
            add_candidates(names, 0.100)
        # Head and neck transition to spine.
        elif p.z > 1.36 and ax < 0.190:
            if p.z >= 1.47:
                weights["head"] = 1.0
            elif p.z >= 1.34:
                t = _smoothstep(1.34, 1.47, p.z)
                weights["head"] = t
                weights["spine"] = 1.0 - t
            else:
                weights["spine"] = 1.0
        # Torso: pelvis/spine/head by anatomical height.
        else:
            if p.z < 0.98:
                t = _smoothstep(0.84, 0.98, p.z)
                weights["pelvis"] = 1.0 - 0.25 * t
                weights["spine"] = 0.25 * t
            elif p.z < 1.33:
                t = _smoothstep(0.98, 1.22, p.z)
                weights["pelvis"] = 0.18 * (1.0 - t)
                weights["spine"] = 1.0 - 0.18 * (1.0 - t)
            else:
                t = _smoothstep(1.33, 1.47, p.z)
                weights["spine"] = 1.0 - 0.65 * t
                weights["head"] = 0.65 * t

        if not weights:
            weights = {"spine": 1.0}
        total = sum(max(0.0, w) for w in weights.values())
        for name, weight in weights.items():
            w = max(0.0, weight) / total if total > 1e-9 else 0.0
            if w < 0.002:
                continue
            rounded = round(w, 3)
            buckets.setdefault((name, rounded), []).append(vert.index)

    for (name, weight), indices in buckets.items():
        groups[name].add(indices, weight, "REPLACE")


def _create_actions(rig: bpy.types.Object, animation_spec: dict[str, dict]) -> dict[str, bpy.types.Action]:
    animated_names = [name for name, _, _, _ in BONE_DEFINITIONS]
    if rig.animation_data is None:
        rig.animation_data_create()
    actions: dict[str, bpy.types.Action] = {}
    finger_names = [name for name in animated_names if any(name.startswith(d) for d in ("index_", "middle_", "ring_", "pinky_", "thumb_"))]
    cloth_names = ["cloth_sash", "cloth_back"]

    for action_name, spec in animation_spec.items():
        count = int(spec["frames"])
        action = bpy.data.actions.new(f"EgyptVillager_{action_name.capitalize()}")
        rig.animation_data.action = action
        for pb in rig.pose.bones:
            pb.rotation_mode = "XYZ"
            pb.location = (0.0, 0.0, 0.0)
            pb.scale = (1.0, 1.0, 1.0)

        for frame in range(count + 1):
            t = (frame % count) / float(count)
            phase = math.tau * t
            rotations: dict[str, tuple[float, float, float]] = {name: (0.0, 0.0, 0.0) for name in animated_names}
            locations: dict[str, tuple[float, float, float]] = {name: (0.0, 0.0, 0.0) for name in animated_names}
            scales: dict[str, tuple[float, float, float]] = {name: (1.0, 1.0, 1.0) for name in animated_names}

            if action_name == "idle":
                breathe = math.sin(phase)
                sway = math.sin(phase + 0.8)
                drift = math.cos(phase)
                rotations["pelvis"] = (0.008 + 0.006 * breathe, 0.020 * sway, 0.012 * sway)
                rotations["spine"] = (0.018 + 0.012 * breathe, -0.028 * sway, -0.012 * sway)
                scales["spine"] = (1.0 + 0.010 * (0.5 + 0.5 * breathe), 1.0 + 0.004 * breathe, 1.0 + 0.008 * (0.5 + 0.5 * breathe))
                rotations["head"] = (-0.014 * sway, 0.055 * sway + 0.015 * drift, 0.010 * breathe)
                rotations["upper_arm_L"] = (0.040 + 0.022 * sway, 0.0, 0.016 * sway)
                rotations["lower_arm_L"] = (0.090 + 0.020 * breathe, 0.0, 0.0)
                rotations["hand_L"] = (0.015 * sway, 0.0, 0.0)
                rotations["upper_arm_R"] = (0.052 - 0.018 * sway, 0.0, -0.010 * sway)
                rotations["lower_arm_R"] = (0.105 + 0.016 * breathe, 0.0, 0.0)
                rotations["hand_R"] = (0.012 * sway, 0.0, 0.0)
                rotations["thigh_L"] = (0.004 * sway, 0.0, 0.0)
                rotations["thigh_R"] = (-0.004 * sway, 0.0, 0.0)
                rotations["foot_L"] = (-0.003 * sway, 0.0, 0.0)
                rotations["foot_R"] = (0.003 * sway, 0.0, 0.0)
                for idx, name in enumerate(finger_names):
                    side = name[-1]
                    if side == "R":
                        rotations[name] = (0.26 + 0.035 * breathe, 0.0, 0.0)
                    else:
                        rotations[name] = (0.08 + 0.018 * math.sin(phase + idx * 0.25), 0.0, 0.0)
                rotations["cloth_sash"] = (0.035 * sway, 0.020 * math.sin(phase + 0.4), 0.018 * sway)
                rotations["cloth_back"] = (-0.025 * sway, 0.0, 0.012 * breathe)
            elif action_name == "walk":
                stride = math.sin(phase)
                cos_phase = math.cos(phase)
                cos2 = math.cos(2.0 * phase)
                left_lead = max(0.0, stride)
                right_lead = max(0.0, -stride)
                left_trail = max(0.0, -stride)
                right_trail = max(0.0, stride)
                bob = 0.012 * cos2 * cos2
                locations["root"] = (0.0, bob, 0.0)
                rotations["pelvis"] = (0.028 + 0.010 * cos_phase, 0.050 * stride, 0.026 * stride)
                rotations["spine"] = (0.064 + 0.015 * cos2, -0.072 * stride, -0.024 * stride)
                rotations["head"] = (-0.025, 0.036 * stride, 0.010 * stride)
                rotations["thigh_L"] = (0.44 * stride + 0.02, 0.0, 0.0)
                rotations["thigh_R"] = (-0.44 * stride + 0.02, 0.0, 0.0)
                rotations["shin_L"] = (-0.66 * left_trail - 0.035, 0.0, 0.0)
                rotations["shin_R"] = (-0.66 * right_trail - 0.035, 0.0, 0.0)
                rotations["foot_L"] = (0.16 * left_lead - 0.20 * left_trail, 0.0, 0.0)
                rotations["foot_R"] = (0.16 * right_lead - 0.20 * right_trail, 0.0, 0.0)
                rotations["upper_arm_L"] = (-0.30 * stride + 0.05, 0.0, -0.025)
                rotations["lower_arm_L"] = (0.20 + 0.11 * left_lead, 0.0, 0.0)
                rotations["hand_L"] = (0.040 * stride, 0.0, 0.0)
                rotations["upper_arm_R"] = (0.14 * stride + 0.075, 0.0, 0.018)
                rotations["lower_arm_R"] = (0.18 + 0.04 * right_lead, 0.0, 0.0)
                rotations["hand_R"] = (-0.020 * stride, 0.0, 0.0)
                for name in finger_names:
                    side = name[-1]
                    if side == "R":
                        rotations[name] = (0.34 + 0.025 * right_lead, 0.0, 0.0)
                    else:
                        rotations[name] = (0.10 + 0.025 * left_lead, 0.0, 0.0)
                rotations["cloth_sash"] = (0.16 * stride + 0.035, 0.025 * cos_phase, -0.07 * stride)
                rotations["cloth_back"] = (-0.11 * stride, 0.0, 0.028 * cos_phase)
            elif action_name == "gather":
                lift = 0.5 - 0.5 * math.cos(phase)
                swing = math.sin(phase)
                locations["root"] = (0.0, 0.0, 0.0)
                rotations["pelvis"] = (0.040 + 0.018 * lift, 0.025 * swing, 0.015 * swing)
                rotations["spine"] = (0.130 + 0.045 * lift, -0.060 * swing, -0.075 + 0.055 * lift)
                rotations["head"] = (0.050 + 0.020 * lift, 0.045 * swing, 0.012 * swing)
                rotations["thigh_L"] = (0.080 + 0.022 * lift, 0.0, 0.0)
                rotations["thigh_R"] = (-0.02 + 0.018 * lift, 0.0, 0.0)
                rotations["shin_L"] = (-0.105 - 0.030 * lift, 0.0, 0.0)
                rotations["shin_R"] = (-0.04 - 0.020 * lift, 0.0, 0.0)
                rotations["foot_L"] = (0.045 + 0.012 * lift, 0.0, 0.0)
                rotations["foot_R"] = (0.018 + 0.008 * lift, 0.0, 0.0)
                rotations["upper_arm_R"] = (0.04 + 0.28 * lift + 0.035 * swing, 0.0, -0.050)
                rotations["lower_arm_R"] = (0.04 + 0.20 * lift + 0.025 * swing, 0.0, 0.0)
                rotations["hand_R"] = (0.02 + 0.10 * lift, 0.0, 0.0)
                rotations["upper_arm_L"] = (0.10 + 0.07 * lift - 0.025 * swing, 0.0, 0.145)
                rotations["lower_arm_L"] = (0.34 + 0.14 * lift, 0.0, 0.0)
                rotations["hand_L"] = (0.04 + 0.05 * lift, 0.0, 0.0)
                for name in finger_names:
                    side = name[-1]
                    rotations[name] = ((0.30 + 0.06 * lift) if side == "R" else (0.11 + 0.03 * lift), 0.0, 0.0)
                rotations["cloth_sash"] = (0.035 + 0.055 * lift, 0.030 * swing, 0.04 * swing)
                rotations["cloth_back"] = (0.020 + 0.040 * lift, 0.0, -0.025 * swing)
            elif action_name == "build":
                lift = 0.5 - 0.5 * math.cos(phase)
                swing = math.sin(phase)
                locations["root"] = (0.0, 0.0, 0.0)
                rotations["pelvis"] = (0.035 + 0.020 * lift, 0.025 * swing, -0.045 + 0.060 * lift)
                rotations["spine"] = (0.115 + 0.060 * lift, -0.060 * swing, -0.090 + 0.125 * lift)
                rotations["head"] = (0.050 + 0.025 * lift, 0.045 * swing, 0.025 * swing)
                rotations["thigh_L"] = (0.08 + 0.025 * lift, 0.0, 0.0)
                rotations["thigh_R"] = (-0.02 + 0.020 * lift, 0.0, 0.0)
                rotations["shin_L"] = (-0.12 - 0.040 * lift, 0.0, 0.0)
                rotations["shin_R"] = (-0.04 - 0.025 * lift, 0.0, 0.0)
                rotations["foot_L"] = (0.045 + 0.015 * lift, 0.0, 0.0)
                rotations["foot_R"] = (0.016 + 0.010 * lift, 0.0, 0.0)
                rotations["upper_arm_R"] = (0.10 + 0.12 * lift + 0.025 * swing, 0.0, -0.055)
                rotations["lower_arm_R"] = (0.12 + 0.07 * lift + 0.018 * swing, 0.0, 0.0)
                rotations["hand_R"] = (0.035 + 0.05 * lift, 0.0, 0.0)
                rotations["upper_arm_L"] = (0.10 + 0.065 * lift - 0.030 * swing, 0.0, 0.160)
                rotations["lower_arm_L"] = (0.39 + 0.12 * lift, 0.0, 0.0)
                rotations["hand_L"] = (0.05, 0.0, 0.0)
                for name in finger_names:
                    side = name[-1]
                    rotations[name] = ((0.32 + 0.05 * lift) if side == "R" else (0.12 + 0.03 * lift), 0.0, 0.0)
                rotations["cloth_sash"] = (0.025 + 0.045 * lift, 0.025 * swing, 0.035 * swing)
                rotations["cloth_back"] = (0.015 + 0.030 * lift, 0.0, -0.020 * swing)
            else:
                raise ValueError(f"unknown villager action: {action_name}")

            for name in animated_names:
                pb = rig.pose.bones[name]
                pb.rotation_euler = rotations[name]
                pb.location = locations[name]
                pb.scale = scales[name]
                pb.keyframe_insert(data_path="rotation_euler", frame=frame)
                if name == "root":
                    pb.keyframe_insert(data_path="location", frame=frame)
                if name == "spine":
                    pb.keyframe_insert(data_path="scale", frame=frame)
        actions[action_name] = action

    rig.animation_data.action = actions["idle"]
    bpy.context.scene.frame_set(0)
    bpy.context.view_layer.update()
    return actions


def _ground_action_frames(rig: bpy.types.Object, mesh_obj: bpy.types.Object, actions: dict[str, bpy.types.Action], counts: dict[str, int]) -> None:
    """Auto-ground the root per frame so no animated frame penetrates or floats.

    This is an animation-authoring helper only; it never writes gameplay logic or moves
    logical entity positions. The static sprite anchor remains (128, 208).
    """
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for action_name, action in actions.items():
        rig.animation_data.action = action
        count = int(counts[action_name])
        for frame in range(count):
            bpy.context.scene.frame_set(frame)
            bpy.context.view_layer.update()
            depsgraph.update()
            eval_obj = mesh_obj.evaluated_get(depsgraph)
            mesh = eval_obj.to_mesh()
            min_z = min((eval_obj.matrix_world @ vertex.co).z for vertex in mesh.vertices) if mesh.vertices else 0.0
            eval_obj.to_mesh_clear()
            root = rig.pose.bones.get("root")
            if root is not None and abs(min_z) > 1e-6:
                # Root bone local +Y follows world +Z in this rest-armature convention.
                current = root.location.y
                root.location.y = current - min_z
                root.keyframe_insert(data_path="location", frame=frame)
                bpy.context.view_layer.update()
    rig.animation_data.action = actions["idle"]
    bpy.context.scene.frame_set(0)
    bpy.context.view_layer.update()


def _limb_band(
    name: str,
    center: Vector,
    axis: Vector,
    basis_hint: Vector,
    rx: float,
    ry: float,
    width: float,
    material: bpy.types.Material,
    *,
    thickness: float = 0.007,
    segments: int = 36,
) -> bpy.types.Object:
    tan = axis.normalized()
    u_axis = (basis_hint - tan * basis_hint.dot(tan))
    if u_axis.length < 1e-5:
        u_axis = Vector((0.0, 0.0, 1.0)) - tan * tan.z
    u_axis.normalize()
    v_axis = tan.cross(u_axis).normalized()

    def pos(u: float, v: float) -> Vector:
        a = math.tau * u
        return center + u_axis * math.cos(a) * rx + v_axis * math.sin(a) * ry + tan * ((v - 0.5) * width)

    return cloth_grid(name, segments, 1, pos, material, thickness=thickness, subsurf=0)


def _build_basket_parts(mats: dict[str, bpy.types.Material], cx: float = 0.275, cy: float = -0.020) -> list[tuple[bpy.types.Object, str]]:
    """Woven left-hip basket: open woven wall, rim, warp/weft ribs, arched handle and cloth."""
    parts: list[tuple[bpy.types.Object, str]] = []
    weave = mats["basket_weave"]
    rope = mats["rope"]
    wood = mats["wood"]
    wood_dark = mats["wood_dark"]
    linen = mats["linen_light"]

    def wall_pos(u: float, v: float) -> Vector:
        a = math.tau * u
        z = 0.700 + 0.245 * v
        rx = 0.078 + 0.052 * v + 0.004 * math.sin(a * 12.0 + v * 4.0)
        ry = 0.070 + 0.045 * v + 0.004 * math.cos(a * 12.0)
        return Vector((cx + rx * math.cos(a), cy + ry * math.sin(a), z + 0.005 * math.sin(a * 16.0 + v * 3.0)))

    body = cloth_grid("Villager_Basket_Body", 40, 10, wall_pos, weave, thickness=0.010, subsurf=0)
    parts.append((body, "pelvis"))
    bottom = ellipsoid("Villager_Basket_Bottom", (cx, cy, 0.702), (0.080, 0.072, 0.012), weave, segments=28, rings=8)
    parts.append((bottom, "pelvis"))
    interior = ellipsoid("Villager_Basket_InteriorShadow", (cx, cy, 0.932), (0.116, 0.100, 0.012), mats["wood_dark"], segments=28, rings=8)
    parts.append((interior, "pelvis"))

    rim_points = [Vector((cx + 0.131 * math.cos(math.tau * i / 32.0), cy + 0.116 * math.sin(math.tau * i / 32.0), 0.956)) for i in range(32)]
    rim = curve_tube("Villager_Basket_RopeRim", rim_points, 0.010, rope, bevel_resolution=3, cyclic=True)
    parts.append((rim, "pelvis"))

    # Real warp ribs + horizontal weft hoops read as weaving rather than painted stripes.
    for idx in range(16):
        a = math.tau * idx / 16.0
        pts: list[Vector] = []
        for j in range(8):
            v = j / 7.0
            z = 0.706 + 0.242 * v
            rx = 0.083 + 0.052 * v
            ry = 0.074 + 0.045 * v
            pts.append(Vector((cx + rx * math.cos(a), cy + ry * math.sin(a), z)))
        rib = curve_tube(f"Villager_Basket_Warp_{idx:02d}", pts, 0.0042, wood_dark, bevel_resolution=1)
        parts.append((rib, "pelvis"))
    for idx, v in enumerate((0.18, 0.38, 0.58, 0.78, 0.96)):
        z = 0.700 + 0.245 * v
        rx = 0.078 + 0.052 * v
        ry = 0.070 + 0.045 * v
        pts = [Vector((cx + rx * math.cos(math.tau * i / 32.0), cy + ry * math.sin(math.tau * i / 32.0), z)) for i in range(32)]
        weft = curve_tube(f"Villager_Basket_Weft_{idx}", pts, 0.0050, rope if idx % 2 else wood, bevel_resolution=1, cyclic=True)
        parts.append((weft, "pelvis"))

    handle_points = [
        Vector((cx - 0.115, cy, 0.945)),
        Vector((cx - 0.102, cy, 1.020)),
        Vector((cx - 0.040, cy, 1.078)),
        Vector((cx + 0.040, cy, 1.082)),
        Vector((cx + 0.105, cy, 1.025)),
        Vector((cx + 0.118, cy, 0.945)),
    ]
    handle = curve_tube("Villager_Basket_Handle", handle_points, 0.010, wood, radii=[1.0, 1.0, 0.95, 0.95, 1.0, 1.0], bevel_resolution=3)
    parts.append((handle, "pelvis"))
    for idx, xoff in enumerate((-0.095, 0.095)):
        wrap = ellipsoid(
            f"Villager_Basket_HandleWrap_{idx}",
            (cx + xoff, cy, 0.968),
            (0.024, 0.023, 0.030),
            rope,
            segments=12,
            rings=6,
        )
        parts.append((wrap, "pelvis"))

    cloth_roll = tube_loft(
        "Villager_Basket_ClothRoll",
        [
            (Vector((cx - 0.070, cy, 0.945)), 0.027, 0.020),
            (Vector((cx, cy - 0.008, 0.952)), 0.032, 0.025),
            (Vector((cx + 0.075, cy, 0.944)), 0.026, 0.019),
        ],
        linen,
        segments=16,
        subsurf=1,
    )
    parts.append((cloth_roll, "pelvis"))
    return parts


def _build_hoe_parts(
    mats: dict[str, bpy.types.Material],
    handle_start: Vector | None = None,
    handle_end: Vector | None = None,
) -> list[tuple[bpy.types.Object, str]]:
    """Wooden bronze-bladed Egyptian hoe with carved handle, bronze socket, edge and rope lashings."""
    start = handle_start or Vector((-0.555, 0.152, 0.858))
    end = handle_end or Vector((-0.548, 0.276, 0.342))
    wood = mats["wood"]
    wood_dark = mats["wood_dark"]
    bronze = mats["bronze"]
    gold = mats["gold"]
    rope = mats["rope"]
    leather = mats["leather"]
    parts: list[tuple[bpy.types.Object, str]] = []

    mid1 = start.lerp(end, 0.28) + Vector((0.006, 0.004, 0.0))
    mid2 = start.lerp(end, 0.58) + Vector((-0.008, 0.010, 0.0))
    mid3 = start.lerp(end, 0.82) + Vector((0.004, 0.004, 0.0))
    handle = tube_loft(
        "Villager_Hoe_Handle",
        [(start, 0.022, 0.022), (mid1, 0.021, 0.020), (mid2, 0.019, 0.019), (mid3, 0.020, 0.019), (end, 0.017, 0.017)],
        wood,
        segments=14,
        subsurf=1,
    )
    parts.append((handle, "hand_R"))

    # Carved grip rings near the palm and fibrous palm texture are actual geometry.
    tangent = (end - start).normalized()
    for idx, t in enumerate((0.10, 0.17, 0.24)):
        c = start.lerp(end, t)
        ring_pts = []
        axis_u = Vector((1.0, 0.0, 0.0))
        axis_v = tangent.cross(axis_u).normalized()
        for j in range(16):
            a = math.tau * j / 16.0
            ring_pts.append(c + axis_u * math.cos(a) * 0.024 + axis_v * math.sin(a) * 0.024)
        grip = curve_tube(f"Villager_Hoe_GripWrap_{idx}", ring_pts, 0.0046, leather if idx != 1 else rope, bevel_resolution=1, cyclic=True)
        parts.append((grip, "hand_R"))

    socket = ellipsoid("Villager_Hoe_BronzeSocket", end + Vector((0.0, 0.004, 0.018)), (0.031, 0.030, 0.071), bronze, segments=16, rings=9)
    parts.append((socket, "hand_R"))

    # Lashing rope coils joining bronze blade to wooden handle.
    for idx, t in enumerate((0.86, 0.89, 0.92)):
        c = start.lerp(end, t)
        axis_u = Vector((1.0, 0.0, 0.0))
        axis_v = tangent.cross(axis_u).normalized()
        ring = curve_tube(
            f"Villager_Hoe_Lashing_{idx}",
            [c + axis_u * math.cos(math.tau * j / 18.0) * 0.029 + axis_v * math.sin(math.tau * j / 18.0) * 0.029 for j in range(18)],
            0.0048,
            rope,
            bevel_resolution=1,
            cyclic=True,
        )
        parts.append((ring, "hand_R"))

    # Curved trapezoidal blade, forged central rib and brighter cutting edge.
    def blade_pos(u: float, v: float) -> Vector:
        # u lateral across blade, v from socket toward cutting edge (+Y / down)
        x = end.x + (u - 0.5) * (0.094 + 0.066 * v)
        y = end.y + 0.012 + 0.118 * v + 0.010 * math.sin(math.pi * u)
        z = end.z + 0.004 - 0.050 * v - 0.012 * math.sin(math.pi * u) + 0.007 * math.sin(v * math.pi)
        return Vector((x, y, z))

    blade = cloth_grid("Villager_Hoe_BronzeBlade", 10, 8, blade_pos, bronze, thickness=0.018, bevel=0.003, subsurf=1)
    parts.append((blade, "hand_R"))
    edge = cloth_grid(
        "Villager_Hoe_CuttingEdge",
        10,
        2,
        lambda u, v: blade_pos(u, 0.89 + 0.11 * v) + Vector((0.0, 0.002, -0.004 - 0.003 * v)),
        gold,
        thickness=0.012,
        bevel=0.002,
        subsurf=0,
    )
    parts.append((edge, "hand_R"))
    rib = curve_tube(
        "Villager_Hoe_ForgedRib",
        [blade_pos(0.5, 0.08) + Vector((0, 0.018, 0.0)), blade_pos(0.5, 0.45) + Vector((0, 0.021, 0.0)), blade_pos(0.5, 0.86) + Vector((0, 0.018, 0.0))],
        0.007,
        bronze,
        bevel_resolution=2,
    )
    parts.append((rib, "hand_R"))
    return parts


def _create_materials(
    texture_root: Path | str | None = None,
    texture_manifest: dict[str, Any] | None = None,
    materials: dict[str, bpy.types.Material] | None = None,
) -> tuple[dict[str, bpy.types.Material], dict[str, Any], Path]:
    root = Path(texture_root).resolve() if texture_root is not None else DEFAULT_TEXTURE_ROOT
    if materials is not None:
        manifest = texture_manifest or generate_texture_library(root, force=False)
        return materials, manifest, root
    manifest = texture_manifest or generate_texture_library(root, force=False)
    return make_material_library(root, manifest), manifest, root


def create_villager_materials(
    texture_root: Path | str | None = None,
    texture_manifest: dict[str, Any] | None = None,
) -> dict[str, bpy.types.Material]:
    mats, _, _ = _create_materials(texture_root, texture_manifest)
    return mats


def _material_nodes_audit(materials: Iterable[bpy.types.Material]) -> list[dict[str, Any]]:
    audit: list[dict[str, Any]] = []
    seen: set[str] = set()
    for mat in materials:
        if mat is None or mat.name in seen:
            continue
        seen.add(mat.name)
        image_nodes = []
        if mat.node_tree is not None:
            for node in mat.node_tree.nodes:
                if node.bl_idname == "ShaderNodeTexImage" and node.image is not None:
                    image_name = Path(node.image.filepath).name
                    image_nodes.append(f"textures/{image_name}" if image_name else "")
        audit.append(
            {
                "name": mat.name,
                "style_kit_key": mat.get("warfire_style_kit_key", ""),
                "image_texture_node_count": len(image_nodes),
                "image_textures": sorted(image_nodes),
            }
        )
    return audit


def create_villager(
    config_path: Path | str | None = None,
    *,
    texture_root: Path | str | None = None,
    texture_manifest: dict[str, Any] | None = None,
    materials: dict[str, bpy.types.Material] | None = None,
) -> dict[str, object]:
    animation_spec = load_animation_spec(config_path)
    mats, tex_manifest, tex_root = _create_materials(texture_root, texture_manifest, materials)
    skin = mats["skin"]
    skin_shadow = mats["skin_shadow"]
    linen = mats["linen"]
    linen_light = mats["linen_light"]
    linen_dark = mats["linen_dark"]
    team_cloth = mats["team_cloth"]
    headcloth = mats["headcloth"]
    lapis = mats["lapis"]
    lapis_dark = mats["lapis_dark"]
    terracotta = mats["terracotta"]
    sandstone_gold = mats["sandstone_gold"]
    gold = mats["gold"]
    bronze = mats["bronze"]
    wood = mats["wood"]
    wood_dark = mats["wood_dark"]
    leather = mats["leather"]
    eye_white = mats["eye_white"]
    iris = mats["iris"]
    eye_dark = mats["eye_dark"]
    mouth_mat = mats["mouth"]

    body_parts: list[bpy.types.Object] = []
    team_parts: list[bpy.types.Object] = []
    source_keep: list[bpy.types.Object] = []
    head_group_objects: list[bpy.types.Object] = []
    part_records: list[dict[str, Any]] = []

    def record(obj: bpy.types.Object, role: str, *, source: bool = False) -> bpy.types.Object:
        part_records.append(
            {
                "name": obj.name,
                "role": role,
                "vertices": len(obj.data.vertices) if isinstance(obj.data, bpy.types.Mesh) else 0,
                "triangles": triangle_count(obj),
                "modifier_stack": str(obj.get("r4a_applied_modifier_stack", "none")),
                "material_slots": [slot.material.name if slot.material else "" for slot in obj.material_slots],
            }
        )
        if source:
            source_keep.append(obj)
        return obj

    def rigid(obj: bpy.types.Object, bone: str, role: str, *, source: bool = False) -> bpy.types.Object:
        group = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
        group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        body_parts.append(obj)
        if bone == "head":
            head_group_objects.append(obj)
        return record(obj, role, source=source)

    def team_piece(obj: bpy.types.Object, bone: str, role: str, *, source: bool = False) -> bpy.types.Object:
        group = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
        group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        team_parts.append(obj)
        if bone == "head":
            head_group_objects.append(obj)
        return record(obj, role, source=source)

    # ------------------------------------------------------------------ skin core
    skin_core_parts: list[bpy.types.Object] = []

    def skin_part(obj: bpy.types.Object, role: str = "skin_core", *head_group: bool) -> bpy.types.Object:
        skin_core_parts.append(obj)
        return record(obj, role)

    def torso_radial(a: float, z: float, rx: float, ry: float) -> float:
        front = max(0.0, math.sin(a))
        side = abs(math.cos(a))
        chest = 0.010 * math.exp(-((z - 1.270) / 0.062) ** 2) * front * (0.62 + 0.38 * side)
        abs_mass = 0.0
        for zc in (1.188, 1.132, 1.076):
            abs_mass += 0.0048 * math.exp(-((z - zc) / 0.028) ** 2) * front * math.exp(-((math.cos(a)) / 0.38) ** 2)
        obliques = 0.006 * math.exp(-((z - 1.105) / 0.095) ** 2) * abs(math.sin(a)) * (0.45 + 0.55 * side)
        return chest + abs_mass + obliques

    torso_rings = [
        (0.810, 0.0, 0.000, 0.184, 0.132),
        (0.870, 0.0, 0.000, 0.201, 0.145),
        (0.940, 0.0, 0.002, 0.197, 0.142),
        (1.000, 0.0, 0.004, 0.184, 0.131),
        (1.050, 0.0, 0.006, 0.181, 0.130),
        (1.105, 0.0, 0.010, 0.191, 0.138),
        (1.160, 0.0, 0.014, 0.208, 0.150),
        (1.215, 0.0, 0.014, 0.229, 0.162),
        (1.265, 0.0, 0.010, 0.247, 0.172),
        (1.305, 0.0, 0.005, 0.253, 0.169),
        (1.340, 0.0, 0.001, 0.245, 0.156),
        (1.370, 0.0, 0.000, 0.211, 0.132),
        (1.395, 0.0, 0.002, 0.150, 0.104),
    ]
    torso = ring_loft_z(
        "Villager_Torso",
        torso_rings,
        skin,
        segments=40,
        radial_fn=torso_radial,
        subsurf=1,
    )
    skin_part(torso, "torso_anatomy")
    neck = ring_loft_z(
        "Villager_Neck",
        [
            (1.345, 0.0, 0.000, 0.081, 0.076),
            (1.395, 0.0, 0.003, 0.071, 0.067),
            (1.440, 0.0, 0.008, 0.066, 0.064),
            (1.475, 0.0, 0.012, 0.067, 0.064),
        ],
        skin,
        segments=26,
        subsurf=1,
    )
    skin_part(neck, "neck_anatomy")
    head_rings = [
        (1.438, 0.0, 0.028, 0.051, 0.051),
        (1.468, 0.0, 0.034, 0.072, 0.067),
        (1.505, 0.0, 0.036, 0.091, 0.081),
        (1.550, 0.0, 0.032, 0.108, 0.095),
        (1.600, 0.0, 0.022, 0.122, 0.107),
        (1.650, 0.0, 0.012, 0.132, 0.119),
        (1.700, 0.0, 0.002, 0.135, 0.125),
        (1.750, 0.0, -0.006, 0.120, 0.112),
        (1.790, 0.0, -0.010, 0.082, 0.079),
        (1.817, 0.0, -0.010, 0.025, 0.024),
    ]
    head = ring_loft_z("Villager_Head", head_rings, skin, segments=36, subsurf=1)
    skin_part(head, "head_anatomy", True)

    # Subtle facial planes and ears (kept flush so they do not read as separate balls).
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ear = ellipsoid(
            f"Villager_Ear_{side}",
            (0.140 * sx, 0.006, 1.617),
            (0.021, 0.031, 0.046),
            skin,
            segments=18,
            rings=10,
            rotation=(0.0, 0.0, math.radians(-8 * sx)),
        )
        skin_part(ear, "ear_anatomy", True)

    # Nose bridge, tip and nostril wings (actual geometry, gently projected).
    nose_bridge = tube_loft(
        "Villager_NoseBridge",
        [
            (Vector((0.0, 0.119, 1.662)), 0.011, 0.009),
            (Vector((0.0, 0.139, 1.625)), 0.013, 0.011),
            (Vector((0.0, 0.164, 1.586)), 0.017, 0.014),
        ],
        skin,
        segments=14,
        subsurf=1,
    )
    skin_part(nose_bridge, "nose_anatomy", True)
    skin_part(ellipsoid("Villager_NoseTip", (0.0, 0.174, 1.578), (0.018, 0.018, 0.015), skin, segments=18, rings=10), "nose_anatomy", True)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        skin_part(ellipsoid(f"Villager_NostrilWing_{side}", (0.017 * sx, 0.164, 1.569), (0.010, 0.012, 0.008), skin, segments=14, rings=8), "nose_anatomy", True)

    # Arms: one continuous A-Pose loft per side with deltoid, biceps, elbow and forearm rhythm.
    for side, sx in (("L", 1.0), ("R", -1.0)):
        arm_samples = [
            (Vector((0.235 * sx, 0.000, 1.332)), 0.064, 0.064),
            (Vector((0.252 * sx, 0.002, 1.316)), 0.074, 0.069),
            (Vector((0.282 * sx, 0.009, 1.276)), 0.072, 0.068),
            (Vector((0.318 * sx, 0.017, 1.222)), 0.066, 0.063),
            (Vector((0.355 * sx, 0.024, 1.164)), 0.058, 0.056),
            (Vector((0.386 * sx, 0.028, 1.122)), 0.054, 0.053),
            (Vector((0.405 * sx, 0.030, 1.105)), 0.054, 0.054),
            (Vector((0.432 * sx, 0.044, 1.068)), 0.061, 0.057),
            (Vector((0.462 * sx, 0.061, 1.024)), 0.057, 0.054),
            (Vector((0.492 * sx, 0.081, 0.980)), 0.047, 0.047),
            (Vector((0.520 * sx, 0.102, 0.935)), 0.040, 0.041),
        ]
        arm = tube_loft(f"Villager_Arm_{side}", arm_samples, skin, segments=24, subsurf=1)
        skin_part(arm, f"arm_anatomy_{side}")
        palm = tube_loft(
            f"Villager_Palm_{side}",
            [
                (Vector((0.520 * sx, 0.102, 0.935)), 0.040, 0.041),
                (Vector((0.541 * sx, 0.121, 0.888)), 0.046, 0.036),
                (Vector((0.557 * sx, 0.139, 0.845)), 0.049, 0.031),
                (Vector((0.568 * sx, 0.150, 0.816)), 0.043, 0.026),
            ],
            skin,
            segments=18,
            subsurf=1,
        )
        skin_part(palm, f"palm_{side}")
        for digit, points in _digit_layout(side, sx).items():
            radii = 0.0130 if digit == "thumb" else (0.0110 if digit in ("middle", "ring") else 0.0102)
            samples = [
                (points[0], radii * 1.10, radii * 1.04),
                (points[1], radii, radii * 0.96),
                (points[2], radii * 0.70, radii * 0.66),
            ]
            finger = tube_loft(f"Villager_{digit}_{side}", samples, skin, segments=10, subsurf=1)
            bone = f"{digit}_{side}"
            group = finger.vertex_groups.new(name=bone)
            group.add(list(range(len(finger.data.vertices))), 1.0, "REPLACE")
            body_parts.append(finger)
            record(finger, f"finger_{digit}_{side}")
            knuckle = ellipsoid(
                f"Villager_{digit}Knuckle_{side}",
                points[0],
                (radii * 1.22, radii * 1.08, radii * 1.28),
                skin,
                segments=12,
                rings=7,
            )
            kg = knuckle.vertex_groups.new(name=bone)
            kg.add(list(range(len(knuckle.data.vertices))), 1.0, "REPLACE")
            body_parts.append(knuckle)
            record(knuckle, f"finger_knuckle_{digit}_{side}")

    # Legs: one continuous loft from hip through knee, calf and ankle; separate sculpted foot/toes.
    for side, sx in (("L", 1.0), ("R", -1.0)):
        x0 = 0.108 * sx
        leg_samples = [
            (Vector((x0 * 0.97, 0.000, 0.875)), 0.092, 0.105),
            (Vector((x0, 0.004, 0.800)), 0.101, 0.114),
            (Vector((x0 * 1.01, 0.012, 0.700)), 0.098, 0.110),
            (Vector((x0 * 1.01, 0.022, 0.600)), 0.086, 0.096),
            (Vector((x0 * 1.02, 0.030, 0.525)), 0.078, 0.086),
            (Vector((x0 * 1.02, 0.026, 0.480)), 0.074, 0.081),
            (Vector((x0 * 1.02, 0.020, 0.435)), 0.077, 0.086),
            (Vector((x0, 0.008, 0.365)), 0.086, 0.096),
            (Vector((x0, -0.002, 0.290)), 0.080, 0.088),
            (Vector((x0, 0.002, 0.210)), 0.060, 0.066),
            (Vector((x0, 0.005, 0.135)), 0.047, 0.051),
            (Vector((x0, 0.008, 0.092)), 0.044, 0.046),
        ]
        leg = tube_loft(f"Villager_Leg_{side}", leg_samples, skin, segments=24, subsurf=1)
        skin_part(leg, f"leg_anatomy_{side}")
        foot = tube_loft(
            f"Villager_Foot_{side}",
            [
                (Vector((x0, -0.060, 0.050)), 0.044, 0.039),
                (Vector((x0, 0.000, 0.052)), 0.054, 0.046),
                (Vector((x0, 0.078, 0.046)), 0.058, 0.040),
                (Vector((x0, 0.155, 0.038)), 0.060, 0.030),
                (Vector((x0, 0.205, 0.032)), 0.052, 0.024),
            ],
            skin,
            segments=20,
            subsurf=1,
        )
        skin_part(foot, f"foot_{side}")
        for idx, (dx, length, width) in enumerate(((-0.041, 0.034, 0.019), (-0.020, 0.032, 0.017), (0.000, 0.029, 0.016), (0.019, 0.025, 0.015), (0.037, 0.022, 0.014))):
            toe = ellipsoid(
                f"Villager_Toe_{side}_{idx}",
                (x0 + dx * sx, 0.224 + idx * 0.006, 0.034),
                (width, length, 0.019),
                skin,
                segments=12,
                rings=7,
            )
            skin_part(toe, "toe")

    skin_core = join_mesh_objects(skin_core_parts, "Villager_SkinCore")
    # Proportion-refine the head/face/neck smoothly on the joined skin core.
    for vert in skin_core.data.vertices:
        z = float(vert.co.z)
        w = _smoothstep(1.365, 1.435, z)
        if w > 1e-6:
            vert.co.x *= 1.0 - 0.18 * w
            vert.co.y *= 1.0 - 0.18 * w
            vert.co.z = 1.435 + (z - 1.435) * (1.0 - 0.20 * w)
    skin_core.data.update()
    _assign_smooth_body_weights(skin_core)
    body_parts.append(skin_core)
    record(skin_core, "skin_core_high_detail")
    source_keep.append(torso)
    # Keep an unjoined editable copy of the torso before it disappeared? The backup below
    # captures surviving named parts; the full high-detail final mesh is the audit source.

    # ------------------------------------------------------- face / eyes / expressions
    for side, sx in (("L", 1.0), ("R", -1.0)):
        sclera = ellipsoid(f"Villager_EyeWhite_{side}", (0.050 * sx, 0.131, 1.632), (0.018, 0.010, 0.009), eye_white, segments=20, rings=10)
        rigid(sclera, "head", "face_eye_white")
        iris_obj = ellipsoid(f"Villager_Iris_{side}", (0.050 * sx, 0.140, 1.632), (0.0072, 0.0038, 0.0072), iris, segments=16, rings=8)
        rigid(iris_obj, "head", "face_iris")
        pupil = ellipsoid(f"Villager_Pupil_{side}", (0.050 * sx, 0.143, 1.632), (0.0030, 0.0020, 0.0034), eye_dark, segments=12, rings=6)
        rigid(pupil, "head", "face_pupil")
        upper_lid = curve_tube(
            f"Villager_UpperLid_{side}",
            [
                Vector((0.033 * sx, 0.132, 1.636)),
                Vector((0.047 * sx, 0.140, 1.642)),
                Vector((0.065 * sx, 0.136, 1.638)),
                Vector((0.074 * sx, 0.129, 1.632)),
            ],
            0.0025,
            skin,
            bevel_resolution=2,
        )
        rigid(upper_lid, "head", "face_eyelid")
        lower_lid = curve_tube(
            f"Villager_LowerLid_{side}",
            [
                Vector((0.033 * sx, 0.132, 1.628)),
                Vector((0.050 * sx, 0.139, 1.624)),
                Vector((0.067 * sx, 0.134, 1.626)),
                Vector((0.074 * sx, 0.129, 1.630)),
            ],
            0.0021,
            skin_shadow,
            bevel_resolution=2,
        )
        rigid(lower_lid, "head", "face_eyelid")
        kohl = curve_tube(
            f"Villager_Kohl_{side}",
            [Vector((0.028 * sx, 0.133, 1.635)), Vector((0.050 * sx, 0.143, 1.643)), Vector((0.076 * sx, 0.133, 1.636)), Vector((0.089 * sx, 0.123, 1.632))],
            0.0020,
            eye_dark,
            bevel_resolution=2,
        )
        rigid(kohl, "head", "face_kohl")
        brow = curve_tube(
            f"Villager_Brow_{side}",
            [Vector((0.026 * sx, 0.126, 1.662)), Vector((0.054 * sx, 0.135, 1.668)), Vector((0.084 * sx, 0.120, 1.662))],
            0.0032,
            eye_dark,
            radii=[1.0, 1.25, 0.72],
            bevel_resolution=2,
        )
        rigid(brow, "head", "face_brow")
        nostril = ellipsoid(f"Villager_Nostril_{side}", (0.009 * sx, 0.173, 1.565), (0.0032, 0.0025, 0.0028), eye_dark, segments=10, rings=6)
        rigid(nostril, "head", "face_nostril")
        inner_ear = ellipsoid(f"Villager_EarInner_{side}", (0.151 * sx, 0.024, 1.620), (0.010, 0.017, 0.029), skin_shadow, segments=12, rings=7)
        rigid(inner_ear, "head", "face_ear_inner")

    upper_lip = tube_loft(
        "Villager_UpperLip",
        [(Vector((-0.036, 0.139, 1.532)), 0.0062, 0.0050), (Vector((-0.012, 0.141, 1.537)), 0.0074, 0.0058), (Vector((0.0, 0.143, 1.535)), 0.0068, 0.0054), (Vector((0.012, 0.141, 1.537)), 0.0074, 0.0058), (Vector((0.036, 0.139, 1.532)), 0.0062, 0.0050)],
        mouth_mat,
        segments=10,
        subsurf=1,
    )
    rigid(upper_lip, "head", "face_lip")
    lower_lip = tube_loft(
        "Villager_LowerLip",
        [(Vector((-0.035, 0.139, 1.522)), 0.0064, 0.0052), (Vector((-0.012, 0.142, 1.517)), 0.0082, 0.0066), (Vector((0.012, 0.142, 1.517)), 0.0082, 0.0066), (Vector((0.035, 0.139, 1.522)), 0.0064, 0.0052)],
        mouth_mat,
        segments=10,
        subsurf=1,
    )
    rigid(lower_lip, "head", "face_lip")
    mouth_line = curve_tube(
        "Villager_MouthLine",
        [Vector((-0.036, 0.143, 1.526)), Vector((-0.016, 0.144, 1.525)), Vector((0.0, 0.145, 1.524)), Vector((0.016, 0.144, 1.525)), Vector((0.036, 0.143, 1.526))],
        0.0020,
        eye_dark,
        bevel_resolution=2,
    )
    rigid(mouth_line, "head", "face_mouth_line")

    # --------------------------------------------------------------- kilt / garments
    def kilt_radial(a: float, z: float, rx: float, ry: float) -> float:
        t = _clamp01((1.025 - z) / 0.330)
        return (0.011 * math.sin(a * 24.0 + z * 4.0) + 0.007 * math.sin(a * 12.0 - z * 8.0)) * (0.35 + 0.65 * t)

    kilt = ring_loft_z(
        "Villager_PleatedKilt",
        [
            (0.690, 0.0, 0.004, 0.248, 0.176),
            (0.750, 0.0, 0.003, 0.239, 0.168),
            (0.820, 0.0, 0.002, 0.226, 0.160),
            (0.880, 0.0, 0.002, 0.214, 0.153),
            (0.940, 0.0, 0.004, 0.203, 0.146),
            (0.990, 0.0, 0.004, 0.198, 0.143),
            (1.030, 0.0, 0.002, 0.200, 0.144),
        ],
        linen,
        segments=80,
        radial_fn=kilt_radial,
        subsurf=0,
    )
    rigid(kilt, "pelvis", "kilt_pleated", source=True)

    def kilt_front_pos(u: float, v: float) -> Vector:
        z = 1.005 - v * 0.330
        t = _clamp01((1.030 - z) / 0.340)
        width = 0.235 + 0.055 * t
        x = (-0.5 + u) * width
        rx = 0.200 + 0.050 * t
        ry = 0.145 + 0.030 * t
        y = 0.002 + ry * 0.94 + 0.014 * math.sin(math.pi * u) + 0.010 * math.sin(u * math.pi * 14.0 + v * 3.0) + 0.004 * math.sin(u * 10.0 + v * 6.0)
        z += 0.008 * math.sin(u * 8.0 + v * 2.0) * v
        return Vector((x, y, z))

    front_panel = cloth_grid("Villager_KiltFrontPanel", 10, 12, kilt_front_pos, linen_light, thickness=0.009, subsurf=1)
    rigid(front_panel, "pelvis", "kilt_front_panel", source=True)
    front_border = cloth_grid(
        "Villager_KiltFrontBorder",
        10,
        2,
        lambda u, v: kilt_front_pos(u, 0.90 + 0.10 * v) + Vector((0.0, 0.006, -0.002)),
        terracotta,
        thickness=0.006,
        subsurf=0,
    )
    rigid(front_border, "pelvis", "kilt_border")
    front_hem = cloth_grid(
        "Villager_KiltFrontHem",
        10,
        2,
        lambda u, v: kilt_front_pos(u, 0.985) + Vector((0.0, 0.008, -0.012 - v * 0.022)),
        sandstone_gold,
        thickness=0.005,
        subsurf=0,
    )
    rigid(front_hem, "pelvis", "kilt_hem")
    for trim_idx, u0 in enumerate((0.045, 0.955)):
        trim = cloth_grid(
            f"Villager_KiltLapisTrim_{trim_idx}",
            2,
            10,
            lambda u, v, u0=u0: kilt_front_pos(u0 + (u - 0.5) * 0.105, 0.035 + 0.895 * v) + Vector((0.0, 0.010, 0.0)),
            lapis_dark,
            thickness=0.006,
            subsurf=0,
        )
        rigid(trim, "pelvis", "kilt_lapis_trim")

    def kilt_side_pos(u: float, v: float) -> Vector:
        a = 0.18 + 1.14 * u
        z = 1.006 - 0.300 * v
        t = _clamp01((1.030 - z) / 0.330)
        rx = 0.204 + 0.047 * t
        ry = 0.148 + 0.029 * t
        r = 0.008 * math.sin(u * math.pi * 6.0 + v * 4.0) * (0.35 + 0.65 * v)
        return Vector(((rx + r) * math.sin(a), 0.002 + (ry + r) * math.cos(a), z + 0.009 * math.sin(u * 5.0) * v))

    side_wrap = cloth_grid("Villager_KiltSideWrap", 12, 10, kilt_side_pos, linen_dark, thickness=0.010, subsurf=1)
    rigid(side_wrap, "pelvis", "kilt_side_wrap", source=True)

    def back_panel_pos(u: float, v: float) -> Vector:
        z = 1.000 - 0.300 * v
        t = _clamp01((1.030 - z) / 0.330)
        width = 0.195 + 0.040 * t
        x = (-0.5 + u) * width
        y = -(0.146 + 0.035 * t) * 0.94 + 0.006 * math.sin(u * 11.0 + v * 5.0)
        return Vector((x, y, z))

    back_panel = cloth_grid("Villager_KiltBackPanel", 8, 10, back_panel_pos, linen_dark, thickness=0.009, subsurf=1)
    rigid(back_panel, "cloth_back", "kilt_back_helper_panel", source=True)

    # Fitted waist sash / hanging side sash are local Team Color Mask pieces.
    def waist_pos(u: float, v: float) -> Vector:
        a = math.tau * u
        rx = 0.207 + 0.007 * math.sin(a * 3.0)
        ry = 0.152 + 0.005 * math.cos(a * 4.0)
        z = 1.026 - v * 0.009 - 0.0009 * math.cos(a)
        return Vector((rx * math.sin(a), 0.002 + ry * math.cos(a), z))

    waist_sash = cloth_grid("Team_WaistSash", 56, 2, waist_pos, team_cloth, thickness=0.010, subsurf=1)
    team_piece(waist_sash, "pelvis", "team_waist_sash", source=True)

    def hanging_sash_pos(u: float, v: float) -> Vector:
        z = 1.004 - v * 0.047
        x = 0.108 + u * 0.010 + 0.0022 * v
        y = 0.163 + 0.014 * math.sin(math.pi * u) + 0.007 * math.sin(v * 9.0 + u * 3.0) + 0.010 * v
        return Vector((x, y, z))

    hanging_sash = cloth_grid("Team_HangingSash", 5, 12, hanging_sash_pos, team_cloth, thickness=0.008, subsurf=1)
    team_piece(hanging_sash, "cloth_sash", "team_hanging_sash", source=True)
    hanging_tail = cloth_grid(
        "Team_HangingSashTail",
        5,
        3,
        lambda u, v: hanging_sash_pos(u, 0.96) + Vector(((u - 0.5) * 0.0045 * (1.0 - v), 0.0025, -v * 0.008)),
        team_cloth,
        thickness=0.007,
        subsurf=1,
    )
    team_piece(hanging_tail, "cloth_sash", "team_sash_tail")

    # --------------------------------------------------------------- usekh collar
    def _collar_map(radius: float, theta: float) -> tuple[float, float, float]:
        u = _clamp01((radius - 0.073) / (0.329 - 0.073))
        x = math.sin(theta) * radius
        c = math.cos(theta)
        # Keep every layer outside the chest/back silhouette so all four bands read clearly.
        if c >= 0.0:
            depth = 0.166 + 0.050 * u
            front_dip = 0.062 * (c ** 1.35)
        else:
            depth = 0.148 + 0.060 * u
            front_dip = 0.0
        y = 0.008 + c * depth
        z = 1.406 - 0.115 * u - front_dip + 0.010 * max(0.0, -c)
        return x, y, z

    def collar_band(name: str, r0: float, r1: float, material: bpy.types.Material) -> bpy.types.Object:
        def pos(u: float, v: float) -> Vector:
            theta = math.tau * u
            rr = r0 + (r1 - r0) * v
            x, y, z = _collar_map(rr, theta)
            z += 0.003 * math.sin(theta * 5.0 + v * 4.0)
            return Vector((x, y, z))

        return cloth_grid(name, 80, 2, pos, material, thickness=0.0075, subsurf=1)

    collar_specs = [
        ("Collar_InnerGold", 0.073, 0.114, gold),
        ("Collar_LapisLayer", 0.112, 0.177, lapis),
        ("Collar_TerracottaLayer", 0.175, 0.243, terracotta),
        ("Collar_OuterLapis", 0.241, 0.305, lapis_dark),
        ("Collar_OuterGoldEdge", 0.299, 0.329, gold),
    ]
    collar_objects: list[bpy.types.Object] = []
    for idx, (name, r0, r1, mat) in enumerate(collar_specs):
        band = collar_band(f"Villager_{name}", r0, r1, mat)
        rigid(band, "spine", "usekh_collar_layer", source=idx in (0, 3))
        collar_objects.append(band)

    # Actual bead rows and edge piping follow the same draped surface.
    bead_specs = [
        (0.116, gold, 0.012, 0.0),
        (0.178, terracotta, 0.011, 0.15),
        (0.244, lapis_dark, 0.011, 0.30),
        (0.319, terracotta, 0.009, 0.45),
    ]
    for row_idx, (radius, mat, bead_r, phase) in enumerate(bead_specs):
        count = 28 if row_idx < 3 else 34
        for idx in range(count):
            a = math.tau * idx / count + phase
            x, y, z = _collar_map(radius, a)
            z += 0.004
            bead_mat = gold if idx % 4 == 0 else (lapis if idx % 4 == 1 else (terracotta if idx % 4 == 2 else mat))
            bead = ellipsoid(
                f"Villager_CollarBead_R{row_idx}_{idx:02d}",
                (x, y, z),
                (bead_r * 0.86, bead_r * 0.72, bead_r),
                bead_mat,
                segments=10,
                rings=6,
            )
            rigid(bead, "spine", "usekh_collar_bead")
    for edge_idx, radius in enumerate((0.073, 0.329)):
        pts = []
        for i in range(44):
            a = math.tau * i / 44.0
            x, y, z = _collar_map(radius, a)
            pts.append(Vector((x, y, z + 0.003)))
        piping = curve_tube(f"Villager_CollarEdgePiping_{edge_idx}", pts, 0.0055, gold, bevel_resolution=2, cyclic=True)
        rigid(piping, "spine", "usekh_collar_piping")

    # -------------------------------------------------------------- headcloth / wig
    def headcloth_hood_pos(u: float, v: float) -> Vector:
        theta = math.tau * u
        # Front forehead edge higher; sides/ears and back nape lower.
        phi_max = 1.055 + 0.855 * (0.5 - 0.5 * math.cos(theta))
        phi = 0.10 + (phi_max - 0.10) * v
        rx, ry, rz = 0.147, 0.145, 0.166
        fold = 0.0045 * math.sin(theta * 12.0 + phi * 3.5) * math.sin(math.pi * v) + 0.0022 * math.sin(theta * 24.0 - phi * 2.0)
        x = (rx + fold) * math.sin(phi) * math.sin(theta)
        y = 0.004 + (ry + fold) * math.sin(phi) * math.cos(theta)
        z = 1.672 + (rz + fold * 0.5) * math.cos(phi)
        return Vector((x, y, z))

    hood = cloth_grid("Villager_Headcloth_Hood", 56, 12, headcloth_hood_pos, headcloth, thickness=0.008, subsurf=1, uv_scale=(1.0, 1.8))
    rigid(hood, "head", "headcloth_hood", source=True)
    crown = ellipsoid("Villager_Headcloth_Crown", (0.0, -0.006, 1.788), (0.111, 0.107, 0.068), headcloth, segments=26, rings=12, uv_scale=(1.0, 1.35))
    rigid(crown, "head", "headcloth_crown")

    # Team-color forehead headband wrapping the fitted cap.
    def headband_pos(u: float, v: float) -> Vector:
        theta = math.tau * u
        rx, ry = 0.147, 0.145
        z_top = 1.716 - 0.010 * math.cos(theta)
        z = z_top - v * 0.0075
        rlift = 0.004 + 0.002 * math.sin(theta * 8.0 + v * 3.0)
        return Vector(((rx + rlift) * math.sin(theta), 0.002 + (ry + rlift) * math.cos(theta), z))

    headband = cloth_grid("Team_Headband", 56, 2, headband_pos, team_cloth, thickness=0.009, subsurf=1)
    team_piece(headband, "head", "team_headband", source=True)

    # Striped lappets at both temples, with layered cloth folds.
    for side, sx in (("L", 1.0), ("R", -1.0)):
        def lappet_pos(u: float, v: float, sx=sx) -> Vector:
            x = sx * (0.145 + u * (0.071 + 0.022 * v) + 0.010 * math.sin(v * 4.0))
            y = 0.094 + 0.009 * math.sin(v * 8.0 + u * 2.0) + 0.007 * math.sin(u * math.pi * 3.0)
            z = 1.702 - v * 0.330
            return Vector((x, y, z))

        lappet = cloth_grid(f"Villager_Headcloth_Lappet_{side}", 7, 12, lappet_pos, headcloth, thickness=0.011, subsurf=1, uv_scale=(1.0, 1.55))
        rigid(lappet, "head", f"headcloth_lappet_{side}", source=(side == "L"))
        trim_pts = [
            Vector((sx * (0.190 + 0.020 * v), 0.102 + 0.006 * math.sin(v * 4.0), 1.676 - 0.300 * v))
            for v in (0.0, 0.25, 0.5, 0.75, 1.0)
        ]
        trim = curve_tube(f"Villager_Headcloth_LappetTrim_{side}", trim_pts, 0.0052, gold, bevel_resolution=2)
        rigid(trim, "head", f"headcloth_lappet_trim_{side}")

    # Back drape/shawl and knot with tails.
    def back_drape_pos(u: float, v: float) -> Vector:
        a = math.pi - 0.92 + 1.84 * u
        rx = 0.154 + 0.015 * v
        ry = 0.146 + 0.018 * v
        fold = 0.007 * math.sin(u * math.pi * 7.0) * math.sin(math.pi * v * 0.85 + 0.2)
        return Vector(((rx + fold) * math.sin(a), 0.004 + (ry + fold) * math.cos(a), 1.688 - 0.300 * v - 0.012 * math.sin(math.pi * u) * v))

    back_drape = cloth_grid("Villager_Headcloth_BackDrape", 18, 11, back_drape_pos, headcloth, thickness=0.009, subsurf=1, uv_scale=(1.0, 1.7))
    rigid(back_drape, "head", "headcloth_back_drape", source=True)
    knot = ellipsoid("Villager_Headcloth_Knot", (0.0, -0.168, 1.606), (0.043, 0.031, 0.041), headcloth, segments=18, rings=10)
    rigid(knot, "head", "headcloth_knot")
    knot_band = curve_tube(
        "Villager_Headcloth_KnotBand",
        [Vector((-0.031, -0.194, 1.622)), Vector((0.0, -0.201, 1.614)), Vector((0.031, -0.194, 1.622))],
        0.0065,
        lapis,
        bevel_resolution=2,
    )
    rigid(knot_band, "head", "headcloth_knot")
    for side, sx in (("L", 1.0), ("R", -1.0)):
        tail = cloth_grid(
            f"Villager_Headcloth_Tail_{side}",
            4,
            8,
            lambda u, v, sx=sx: Vector((sx * (0.020 + u * 0.045 + 0.008 * v), -0.177 - 0.010 * v - 0.006 * math.sin(v * 6.0 + u * 3.0), 1.583 - v * 0.205)),
            headcloth,
            thickness=0.009,
            subsurf=1,
            uv_scale=(1.0, 1.4),
        )
        rigid(tail, "head", f"headcloth_tail_{side}")

    # ---------------------------------------------------------------- sandals / feet
    for side, sx in (("L", 1.0), ("R", -1.0)):
        x0 = 0.108 * sx
        sole = tube_loft(
            f"Villager_SandalSole_{side}",
            [
                (Vector((x0, -0.072, 0.018)), 0.048, 0.013),
                (Vector((x0, -0.010, 0.018)), 0.060, 0.014),
                (Vector((x0, 0.070, 0.017)), 0.062, 0.013),
                (Vector((x0, 0.150, 0.018)), 0.057, 0.012),
                (Vector((x0, 0.214, 0.021)), 0.045, 0.011),
            ],
            leather,
            segments=18,
            subsurf=0,
        )
        rigid(sole, f"foot_{side}", f"sandal_sole_{side}", source=True)
        for strap_idx, y in enumerate((0.094, 0.155)):
            pts = [
                Vector((x0 - 0.064, y - 0.008, 0.045)),
                Vector((x0 - 0.045, y, 0.078)),
                Vector((x0, y + 0.006, 0.104)),
                Vector((x0 + 0.045, y, 0.078)),
                Vector((x0 + 0.064, y - 0.008, 0.045)),
            ]
            strap = curve_tube(f"Villager_SandalStrap_{side}_{strap_idx}", pts, 0.008, leather, bevel_resolution=2)
            rigid(strap, f"foot_{side}", f"sandal_strap_{side}")
        toe_bar = curve_tube(
            f"Villager_SandalToeBar_{side}",
            [Vector((x0 - 0.050, 0.216, 0.045)), Vector((x0, 0.232, 0.058)), Vector((x0 + 0.050, 0.216, 0.045))],
            0.0065,
            leather,
            bevel_resolution=2,
        )
        rigid(toe_bar, f"foot_{side}", f"sandal_toe_bar_{side}")
        ankle_pts = [Vector((x0 + 0.061 * math.cos(math.tau * i / 24.0), 0.004 + 0.056 * math.sin(math.tau * i / 24.0), 0.128 + 0.006 * math.cos(math.tau * i / 24.0))) for i in range(24)]
        ankle_band = curve_tube(f"Villager_SandalAnkleBand_{side}", ankle_pts, 0.009, leather, bevel_resolution=2, cyclic=True)
        rigid(ankle_band, f"foot_{side}", f"sandal_ankle_{side}")
        buckle = ellipsoid(f"Villager_SandalBuckle_{side}", (x0 + 0.060 * sx, 0.090, 0.092), (0.013, 0.016, 0.012), gold, segments=12, rings=7)
        rigid(buckle, f"foot_{side}", f"sandal_buckle_{side}")

    # --------------------------------------------------------------- Team arm bands
    upper_axis = Vector((0.405 - 0.245, 0.030 - 0.000, 1.105 - 1.325)).normalized()
    upper_band = _limb_band(
        "Team_UpperArmBand_L",
        Vector((0.321, 0.014, 1.204)),
        upper_axis,
        Vector((0.0, 1.0, 0.0)),
        0.081,
        0.079,
        0.0075,
        team_cloth,
        thickness=0.008,
    )
    team_piece(upper_band, "upper_arm_L", "team_upper_arm_band", source=True)
    gold_armlet = _limb_band(
        "Villager_UpperArmlet_L",
        Vector((0.292, 0.010, 1.258)),
        upper_axis,
        Vector((0.0, 1.0, 0.0)),
        0.090,
        0.087,
        0.022,
        gold,
        thickness=0.006,
    )
    rigid(gold_armlet, "upper_arm_L", "decorative_armlet")

    lower_axis = Vector((-0.525 - -0.405, 0.105 - 0.030, 0.930 - 1.105)).normalized()
    wrist_band = _limb_band(
        "Team_WristBand_R",
        Vector((-0.500, 0.087, 0.963)),
        lower_axis,
        Vector((0.0, 0.0, 1.0)),
        0.051,
        0.052,
        0.0075,
        team_cloth,
        thickness=0.007,
    )
    team_piece(wrist_band, "lower_arm_R", "team_wrist_band", source=True)
    gold_wrist = _limb_band(
        "Villager_WristBracelet_R",
        Vector((-0.478, 0.069, 1.003)),
        lower_axis,
        Vector((0.0, 0.0, 1.0)),
        0.064,
        0.062,
        0.022,
        gold,
        thickness=0.006,
    )
    rigid(gold_wrist, "lower_arm_R", "decorative_bracelet")

    # ---------------------------------------------------------------- basket and hoe
    basket_parts = _build_basket_parts(mats)
    for obj, bone in basket_parts:
        rigid(obj, bone, "basket_component", source=obj.name in {"Villager_Basket_Body", "Villager_Basket_RopeRim"})
    hoe_parts = _build_hoe_parts(mats)
    for obj, bone in hoe_parts:
        rigid(obj, bone, "hoe_component", source=obj.name in {"Villager_Hoe_Handle", "Villager_Hoe_BronzeBlade"})

    # Proportion pass: adult heroic ~6-head ratio while keeping the A-Pose anchor and bone rig.
    head_pivot = Vector((0.0, 0.0, 1.435))
    for obj in list(dict.fromkeys(head_group_objects)):
        mesh = obj.data
        if not isinstance(mesh, bpy.types.Mesh):
            continue
        for vert in mesh.vertices:
            vert.co.x = head_pivot.x + (vert.co.x - head_pivot.x) * 0.82
            vert.co.y = head_pivot.y + (vert.co.y - head_pivot.y) * 0.82
            vert.co.z = head_pivot.z + (vert.co.z - head_pivot.z) * 0.80
        mesh.update()

    # Keep a hidden editable source collection before final joins.
    backup_hidden_parts(source_keep, "R4A_SOURCE_PARTS")

    body_obj = join_mesh_objects(body_parts, "Villager_Body")
    team_obj = join_mesh_objects(team_parts, "Villager_Team")
    for obj in (body_obj, team_obj):
        ensure_uv_layer(obj, smart_project=False)

    height_world = max(float(v.co.z) for v in body_obj.data.vertices)
    rig = _create_villager_armature()
    for mesh in (body_obj, team_obj):
        modifier = mesh.modifiers.new(name="VillagerArmature", type="ARMATURE")
        modifier.object = rig
        mesh.parent = rig
    actions = _create_actions(rig, animation_spec)
    _ground_action_frames(rig, body_obj, actions, {name: int(spec["frames"]) for name, spec in animation_spec.items()})

    body_uv = uv_coverage_audit(body_obj)
    team_uv = uv_coverage_audit(team_obj)
    unique_mats: list[bpy.types.Material] = []
    seen_mat_names: set[str] = set()
    for mat in list(body_obj.data.materials) + list(team_obj.data.materials):
        if mat is not None and mat.name not in seen_mat_names:
            seen_mat_names.add(mat.name)
            unique_mats.append(mat)
    material_audit = _material_nodes_audit(unique_mats)
    geometry_audit = {
        "schema_version": "m1b-r4a-geometry-audit-v1",
        "no_voxel_remesh_final_surface": True,
        "source_mode": "Blender 5.3.1 bpy procedural high-detail Subdivision/Bevel/Solidify/Cloth-grid/Curve workflow; no Voxel Remesh final surface",
        "source_part_count": len(part_records),
        "source_parts": part_records,
        "final_body_vertices": len(body_obj.data.vertices),
        "final_body_polygons": len(body_obj.data.polygons),
        "final_body_triangles": triangle_count(body_obj),
        "final_team_vertices": len(team_obj.data.vertices),
        "final_team_triangles": triangle_count(team_obj),
        "total_final_vertices": len(body_obj.data.vertices) + len(team_obj.data.vertices),
        "total_final_triangles": triangle_count(body_obj) + triangle_count(team_obj),
        "bone_count": len(BONE_DEFINITIONS),
        "bones": [name for name, _, _, _ in BONE_DEFINITIONS],
        "bone_contract": "16 core bones + 10 individual finger bones + 2 cloth helper bones",
        "applied_modeling_operations": [
            "Subdivision Surface (Catmull-Clark)",
            "Bevel",
            "Solidify",
            "Parametric cloth grid with folds/pleats",
            "Blender Curve tubes for lashings, ropes, piping, facial contours and straps",
            "Individual finger/toe geometry",
        ],
        "body_uv": body_uv,
        "team_uv": team_uv,
        "materials": material_audit,
    }
    return {
        "rig": rig,
        "body": body_obj,
        "team": team_obj,
        "actions": actions,
        "height_world": round(height_world, 4),
        "animation_spec": animation_spec,
        "materials": mats,
        "texture_root": str(tex_root),
        "texture_manifest": tex_manifest,
        "geometry_audit": geometry_audit,
    }


def create_villager_props_preview(
    materials: dict[str, bpy.types.Material] | None = None,
    texture_root: Path | str | None = None,
    texture_manifest: dict[str, Any] | None = None,
) -> dict[str, object]:
    """Create isolated basket + hoe meshes using the exact same builders and materials."""
    mats, _, _ = _create_materials(texture_root, texture_manifest, materials)
    objects: list[bpy.types.Object] = []
    for obj, _bone in _build_basket_parts(mats, cx=0.255, cy=-0.020):
        objects.append(obj)
    for obj, _bone in _build_hoe_parts(
        mats,
        handle_start=Vector((-0.400, 0.145, 0.880)),
        handle_end=Vector((-0.400, 0.270, 0.365)),
    ):
        objects.append(obj)
    return {"objects": objects, "materials": mats}


def create_villager_palette_entries(
    materials: dict[str, bpy.types.Material] | None = None,
    texture_root: Path | str | None = None,
    texture_manifest: dict[str, Any] | None = None,
) -> list[tuple[str, bpy.types.Material]]:
    mats, _, _ = _create_materials(texture_root, texture_manifest, materials)
    return [
        ("skin", mats["skin"]),
        ("linen", mats["linen"]),
        ("linen light", mats["linen_light"]),
        ("linen shadow", mats["linen_dark"]),
        ("team cloth", mats["team_cloth"]),
        ("headcloth", mats["headcloth"]),
        ("lapis", mats["lapis"]),
        ("terracotta", mats["terracotta"]),
        ("sandstone gold", mats["sandstone_gold"]),
        ("gold", mats["gold"]),
        ("bronze", mats["bronze"]),
        ("palm wood", mats["wood"]),
        ("wood dark", mats["wood_dark"]),
        ("leather", mats["leather"]),
        ("basket weave", mats["basket_weave"]),
        ("rope", mats["rope"]),
    ]


def set_villager_direction(rig: bpy.types.Object, direction: str, direction_table: dict[str, dict]) -> None:
    """Rotate the rig so its local +Y forward matches the configured world direction."""
    dx, dy = direction_table[direction]["blender_world_vector"]
    length = math.hypot(dx, dy)
    if length <= 1e-9:
        raise ValueError(f"invalid blender_world_vector for {direction}: {(dx, dy)}")
    dx /= length
    dy /= length
    rig.rotation_euler[0] = 0.0
    rig.rotation_euler[1] = 0.0
    rig.rotation_euler[2] = math.atan2(-dx, dy)


def set_villager_action_frame(
    rig: bpy.types.Object,
    actions: dict[str, bpy.types.Action],
    action_name: str,
    frame: int,
) -> None:
    rig.animation_data.action = actions[action_name]
    bpy.context.scene.frame_set(int(frame))
    bpy.context.view_layer.update()
