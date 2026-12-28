"""Generate parametric watertight humanoid GLBs for R9 anatomical-fit tests.

This helper is executed by Blender in a temporary directory. Variants change
height, proportions, arm angle and elbow bend; nothing is production artwork.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

import bpy
from mathutils import Vector


def _segment(p1: Vector, p2: Vector, r1: float, r2: float) -> None:
    vector = p2 - p1
    length = vector.length
    bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=r1, radius2=r2, depth=length, location=(p1 + p2) * 0.5)
    obj = bpy.context.object
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((0.0, 0.0, 1.0)).rotation_difference(vector.normalized())
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)


def _ellipsoid(center: tuple[float, float, float], radii: tuple[float, float, float]) -> None:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=1.0, location=center)
    obj = bpy.context.object
    obj.scale = radii
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)


def _build(variant: str) -> float:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if variant == "incomplete_blob":
        # No limbs or arm/leg branch profiles: the fitter must request manual
        # review rather than silently stretching the 18-bone template.
        _ellipsoid((0.0, 0.0, 0.92), (0.45, 0.30, 0.90))
        return 1.8
    if variant == "tall_slim_tpose":
        h = 2.10
        shoulder = (0.125, 0.78)
        upper_len, upper_deg = 0.165, 0.0
        fore_len, fore_deg = 0.140, 0.0
        hand_len, hand_deg = 0.060, 0.0
        hip = (0.075, 0.478)
        knee = (0.085, 0.278)
        ankle = (0.100, 0.078)
        toe_y = -0.105
        torso_rx, torso_ry = 0.095, 0.055
        arm_scale, leg_scale = 0.80, 0.85
    elif variant == "short_broad_apose":
        h = 1.55
        shoulder = (0.150, 0.76)
        upper_len, upper_deg = 0.180, 45.0
        fore_len, fore_deg = 0.160, 56.0
        hand_len, hand_deg = 0.095, 65.0
        hip = (0.118, 0.478)
        knee = (0.130, 0.270)
        ankle = (0.140, 0.080)
        toe_y = -0.110
        torso_rx, torso_ry = 0.135, 0.075
        arm_scale, leg_scale = 1.28, 1.25
    elif variant == "bent_elbow_wide_stance":
        h = 1.82
        shoulder = (0.130, 0.76)
        upper_len, upper_deg = 0.170, 40.0
        fore_len, fore_deg = 0.155, 62.0
        hand_len, hand_deg = 0.090, 70.0
        hip = (0.082, 0.478)
        knee = (0.108, 0.274)
        ankle = (0.127, 0.082)
        toe_y = -0.108
        torso_rx, torso_ry = 0.105, 0.062
        arm_scale, leg_scale = 1.0, 1.05
    else:
        raise SystemExit(f"unknown variant: {variant}")

    # Torso, pelvis, neck and head.
    _ellipsoid((0.0, 0.0, 0.605 * h), (torso_rx * h, torso_ry * h, 0.195 * h))
    _ellipsoid((0.0, 0.0, 0.455 * h), (0.110 * h, 0.070 * h, 0.105 * h))
    _ellipsoid((0.0, 0.0, 0.86 * h), (0.040 * h, 0.040 * h, 0.070 * h))
    _ellipsoid((0.0, 0.0, 0.935 * h), (0.068 * h, 0.066 * h, 0.070 * h))

    for sign in (1.0, -1.0):
        sx, sz = shoulder
        shoulder_p = Vector((sign * sx * h, 0.0, sz * h))
        elbow_p = shoulder_p + Vector((sign * math.cos(math.radians(upper_deg)), 0.0, -math.sin(math.radians(upper_deg)))) * upper_len * h
        wrist_p = elbow_p + Vector((sign * math.cos(math.radians(fore_deg)), 0.0, -math.sin(math.radians(fore_deg)))) * fore_len * h
        tip_p = wrist_p + Vector((sign * math.cos(math.radians(hand_deg)), 0.0, -math.sin(math.radians(hand_deg)))) * hand_len * h
        _ellipsoid(tuple(shoulder_p), (0.055 * arm_scale * h, 0.050 * arm_scale * h, 0.055 * arm_scale * h))
        _segment(shoulder_p, elbow_p, 0.050 * arm_scale * h, 0.040 * arm_scale * h)
        _ellipsoid(tuple(elbow_p), (0.041 * arm_scale * h, 0.041 * arm_scale * h, 0.041 * arm_scale * h))
        _segment(elbow_p, wrist_p, 0.043 * arm_scale * h, 0.024 * arm_scale * h)
        _ellipsoid(tuple(wrist_p), (0.024 * arm_scale * h, 0.024 * arm_scale * h, 0.024 * arm_scale * h))
        _segment(wrist_p, tip_p, 0.025 * arm_scale * h, 0.035 * arm_scale * h)
        palm = wrist_p.lerp(tip_p, 0.58)
        _ellipsoid(tuple(palm), (0.040 * arm_scale * h, 0.032 * arm_scale * h, 0.045 * arm_scale * h))

        hip_p = Vector((sign * hip[0] * h, 0.0, hip[1] * h))
        knee_p = Vector((sign * knee[0] * h, 0.0, knee[1] * h))
        ankle_p = Vector((sign * ankle[0] * h, 0.0, ankle[1] * h))
        toe_p = Vector((sign * ankle[0] * h, toe_y * h, 0.018 * h))
        _ellipsoid(tuple(hip_p), (0.060 * leg_scale * h, 0.060 * leg_scale * h, 0.060 * leg_scale * h))
        _segment(hip_p, knee_p, 0.065 * leg_scale * h, 0.047 * leg_scale * h)
        _ellipsoid(tuple(knee_p), (0.049 * leg_scale * h, 0.049 * leg_scale * h, 0.049 * leg_scale * h))
        calf = knee_p.lerp(ankle_p, 0.42)
        _ellipsoid(tuple(calf), (0.047 * leg_scale * h, 0.050 * leg_scale * h, 0.085 * leg_scale * h))
        _segment(knee_p, ankle_p, 0.043 * leg_scale * h, 0.027 * leg_scale * h)
        _ellipsoid(tuple(ankle_p), (0.030 * leg_scale * h, 0.030 * leg_scale * h, 0.030 * leg_scale * h))
        foot_mid = ankle_p.lerp(toe_p, 0.56)
        _ellipsoid(tuple(foot_mid), (0.042 * leg_scale * h, 0.075 * leg_scale * h, 0.033 * leg_scale * h))

    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    body = bpy.context.object
    body.name = "R9_ProceduralHumanoid"
    remesh = body.modifiers.new("R9_VoxelUnion", "REMESH")
    remesh.mode = "VOXEL"
    remesh.voxel_size = max(0.012, h / 75.0)
    remesh.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier=remesh.name)
    body.data.name = "R9_ProceduralHumanoidMesh"
    return h


def main() -> int:
    variant = os.environ["WAS_R9_VARIANT"]
    output = Path(os.environ["WAS_R9_OUTPUT"]).resolve()
    _build(variant)
    output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(output), export_format="GLB", export_materials="NONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
