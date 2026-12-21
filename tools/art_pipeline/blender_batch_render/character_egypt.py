"""Original low-poly Ancient Egyptian Age I villager (M1B-R visual rework).

The body is fused from overlapping anatomical volumes into one continuous voxel-remeshed
skin mesh and weighted smoothly across the existing 16-bone rig. Clothing, headcloth,
collar, sandals, basket and farm tool are modelled as separate layered pieces and joined
onto the skinned character while local Team Color Mask parts stay in a separate mesh.
"""

from __future__ import annotations

import math
from typing import Callable

import bpy
from mathutils import Vector

from camera_rig import hex_to_linear, srgb_to_linear
from mesh_helpers import (
    add_solidify,
    assign_bone_group,
    create_cone_between,
    create_torus,
    create_uv_sphere,
    join_and_voxel_remesh,
    join_objects,
    make_material,
    set_smooth,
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

# Existing 16-bone rig contract, with rest positions matched to the reworked anatomy.
BONE_DEFINITIONS = [
    ("root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.18), None),
    ("pelvis", (0.0, 0.0, 0.80), (0.0, 0.0, 1.03), "root"),
    ("spine", (0.0, 0.0, 1.03), (0.0, 0.0, 1.32), "pelvis"),
    ("head", (0.0, 0.0, 1.35), (0.0, 0.0, 1.72), "spine"),
    ("upper_arm_L", (0.245, 0.0, 1.30), (0.342, 0.025, 1.08), "spine"),
    ("lower_arm_L", (0.342, 0.025, 1.08), (0.385, 0.10, 0.88), "upper_arm_L"),
    ("hand_L", (0.385, 0.10, 0.88), (0.395, 0.125, 0.79), "lower_arm_L"),
    ("upper_arm_R", (-0.245, 0.0, 1.30), (-0.342, 0.025, 1.08), "spine"),
    ("lower_arm_R", (-0.342, 0.025, 1.08), (-0.385, 0.10, 0.88), "upper_arm_R"),
    ("hand_R", (-0.385, 0.10, 0.88), (-0.395, 0.125, 0.79), "lower_arm_R"),
    ("thigh_L", (0.105, 0.0, 0.84), (0.110, 0.030, 0.47), "pelvis"),
    ("shin_L", (0.110, 0.030, 0.47), (0.110, 0.010, 0.10), "thigh_L"),
    ("foot_L", (0.110, 0.010, 0.10), (0.110, 0.18, 0.055), "shin_L"),
    ("thigh_R", (-0.105, 0.0, 0.84), (-0.110, 0.030, 0.47), "pelvis"),
    ("shin_R", (-0.110, 0.030, 0.47), (-0.110, 0.010, 0.10), "thigh_R"),
    ("foot_R", (-0.110, 0.010, 0.10), (-0.110, 0.18, 0.055), "shin_R"),
]


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def _smoothstep(a: float, b: float, x: float) -> float:
    t = _clamp01((x - a) / (b - a))
    return t * t * (3.0 - 2.0 * t)


def _linear_color(hex_value: str) -> tuple[float, float, float]:
    return hex_to_linear(hex_value)


def _recalc_normals(obj: bpy.types.Object) -> None:
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    obj.select_set(False)


def _add_grid_mesh(
    name: str,
    vertices: list[Vector],
    faces: list[tuple[int, ...]],
    material: bpy.types.Material,
    *,
    thickness: float = 0.0,
    smooth: bool = True,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in vertices], [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material)
    _recalc_normals(obj)
    set_smooth(obj, smooth)
    if thickness > 0.0:
        add_solidify(obj, thickness, 0.0)
    return obj


def _horizontal_loft(
    name: str,
    rings: list[tuple[float, float, float, float, float]],
    material: bpy.types.Material,
    *,
    segments: int = 16,
    radial_fn: Callable[[float, float], float] | None = None,
    thickness: float = 0.0,
) -> bpy.types.Object:
    """Create a closed horizontal ring loft.

    rings: (z, center_x, center_y, radius_x, radius_y)
    Angles use +X at 0 and +Y (character front) at pi/2.
    """
    verts: list[Vector] = []
    for z, cx, cy, rx, ry in rings:
        for s in range(segments):
            a = math.tau * s / segments
            r = radial_fn(a, z) if radial_fn else 0.0
            verts.append(Vector((cx + math.cos(a) * (rx + r), cy + math.sin(a) * (ry + r), z)))
    faces: list[tuple[int, ...]] = []
    for ring_idx in range(len(rings) - 1):
        base = ring_idx * segments
        nxt = (ring_idx + 1) * segments
        for s in range(segments):
            s2 = (s + 1) % segments
            faces.append((base + s, base + s2, nxt + s2, nxt + s))
    faces.append(tuple(reversed(range(segments))))
    top_start = (len(rings) - 1) * segments
    faces.append(tuple(top_start + s for s in range(segments)))
    return _add_grid_mesh(name, verts, faces, material, thickness=thickness)


def _y_loft(
    name: str,
    rings: list[tuple[float, float, float, float, float]],
    material: bpy.types.Material,
    *,
    segments: int = 14,
) -> bpy.types.Object:
    """Create a closed loft along +Y for sculpted feet; rings=(y,cx,cz,rx,rz)."""
    verts: list[Vector] = []
    for y, cx, cz, rx, rz in rings:
        for s in range(segments):
            a = math.tau * s / segments
            verts.append(Vector((cx + math.cos(a) * rx, y, cz + math.sin(a) * rz)))
    faces: list[tuple[int, ...]] = []
    for ring_idx in range(len(rings) - 1):
        base = ring_idx * segments
        nxt = (ring_idx + 1) * segments
        for s in range(segments):
            s2 = (s + 1) % segments
            faces.append((base + s, base + s2, nxt + s2, nxt + s))
    faces.append(tuple(reversed(range(segments))))
    last = (len(rings) - 1) * segments
    faces.append(tuple(last + s for s in range(segments)))
    return _add_grid_mesh(name, verts, faces, material)


def _cloth_grid(
    name: str,
    u_count: int,
    v_count: int,
    position_fn: Callable[[float, float], Vector],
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
    faces: list[tuple[int, ...]] = []
    stride = u_count + 1
    for vi in range(v_count):
        for ui in range(u_count):
            a = vi * stride + ui
            b = a + 1
            c = a + stride + 1
            d = a + stride
            faces.append((a, b, c, d))
    return _add_grid_mesh(name, verts, faces, material, thickness=thickness)


def _arc_band(
    name: str,
    center: tuple[float, float, float],
    rx: float,
    ry: float,
    half_height: float,
    material: bpy.types.Material,
    *,
    arc_start: float = 0.0,
    arc_end: float = math.tau,
    segments: int = 28,
    thickness: float = 0.007,
    y_shift: float = 0.0,
) -> bpy.types.Object:
    """Thin curved cloth/band surface that hugs an elliptical cross-section."""
    cx, cy, cz = center
    verts: list[Vector] = []
    for zsign in (-1.0, 1.0):
        for i in range(segments + 1):
            a = arc_start + (arc_end - arc_start) * i / segments
            verts.append(
                Vector(
                    (
                        cx + math.sin(a) * rx,
                        cy + y_shift + math.cos(a) * ry,
                        cz + zsign * half_height,
                    )
                )
            )
    faces: list[tuple[int, ...]] = []
    stride = segments + 1
    for i in range(segments):
        faces.append((i, i + 1, stride + i + 1, stride + i))
    return _add_grid_mesh(name, verts, faces, material, thickness=thickness)


def _striped_cloth_material(
    name: str,
    color_a_hex: str,
    color_b_hex: str,
    frequency_z: float = 7.4,
    *,
    roughness: float = 0.86,
) -> bpy.types.Material:
    """Create a project-original woven striped cloth material using object-space Z bands."""
    key = f"STRIPED|{name}|{color_a_hex}|{color_b_hex}|{frequency_z}|{roughness}"
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    if nt is None:
        mat.use_nodes = True
        nt = mat.node_tree
    nt.nodes.clear()
    color_a = _linear_color(color_a_hex)
    color_b = _linear_color(color_b_hex)

    texcoord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(texcoord.outputs["Object"], sep.inputs["Vector"])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = frequency_z
    nt.links.new(sep.outputs["Z"], mul.inputs[0])
    frac = nt.nodes.new("ShaderNodeMath")
    frac.operation = "FRACT"
    nt.links.new(mul.outputs[0], frac.inputs[0])
    gt = nt.nodes.new("ShaderNodeMath")
    gt.operation = "GREATER_THAN"
    gt.inputs[1].default_value = 0.5
    nt.links.new(frac.outputs[0], gt.inputs[0])

    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MIX"
    mix.inputs["Color1"].default_value = (*color_a, 1.0)
    mix.inputs["Color2"].default_value = (*color_b, 1.0)
    nt.links.new(gt.outputs[0], mix.inputs["Fac"])

    # Woven micro-variation and bump using a small 3D noise field.
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.noise_dimensions = "3D"
    noise.inputs["Scale"].default_value = 24.0
    noise.inputs["Detail"].default_value = 3.0
    noise.inputs["Roughness"].default_value = 0.6
    nt.links.new(texcoord.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (0.78, 0.78, 0.78, 1.0)
    ramp.color_ramp.elements[1].position = 0.76
    ramp.color_ramp.elements[1].color = (1.10, 1.10, 1.10, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    multiply = nt.nodes.new("ShaderNodeMixRGB")
    multiply.blend_type = "MULTIPLY"
    multiply.inputs["Fac"].default_value = 1.0
    nt.links.new(mix.outputs["Color"], multiply.inputs["Color1"])
    nt.links.new(ramp.outputs["Color"], multiply.inputs["Color2"])

    principled = nt.nodes.new("ShaderNodeBsdfPrincipled")
    principled.inputs["Roughness"].default_value = roughness
    nt.links.new(multiply.outputs["Color"], principled.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], principled.inputs["Normal"])
    output = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
    return mat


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
    return rig


def _assign_smooth_body_weights(body: bpy.types.Object) -> None:
    deform_bones = [name for name, _, _, _ in BONE_DEFINITIONS if name != "root"]
    groups = {name: body.vertex_groups.new(name=name) for name in deform_bones}
    weighted: dict[tuple[str, float], list[int]] = {}

    for vert in body.data.vertices:
        x, y, z = float(vert.co.x), float(vert.co.y), float(vert.co.z)
        weights: dict[str, float] = {}

        if z > 1.35 and abs(x) < 0.175:
            t = _smoothstep(1.36, 1.48, z)
            weights = {"head": t, "spine": 1.0 - t}
        else:
            arm_threshold = 0.285 if z < 1.10 else 0.285 - 0.060 * _smoothstep(1.10, 1.31, z)
            in_arm_band = z > 0.72 and abs(x) > arm_threshold and z < 1.38
            in_hip_zone = z < 0.92 and not in_arm_band
            if in_hip_zone and z >= 0.72:
                # Keep central pelvis/waist vertices on the torso; only thigh-side hip verts use leg weighting.
                d_leg = math.hypot(abs(x) - 0.11, y * 0.78)
                if d_leg > 0.185:
                    t = _smoothstep(0.84, 0.94, z)
                    weights = {"pelvis": 0.55 + 0.35 * t, "spine": 0.10 + 0.10 * t}
                    in_hip_zone = False
            if in_arm_band:
                side = "L" if x >= 0.0 else "R"
                if z > 1.15:
                    chain = {f"upper_arm_{side}": 1.0}
                elif z > 1.02:
                    t = _smoothstep(1.02, 1.15, z)
                    chain = {f"upper_arm_{side}": t, f"lower_arm_{side}": 1.0 - t}
                elif z > 0.94:
                    chain = {f"lower_arm_{side}": 1.0}
                elif z > 0.81:
                    t = _smoothstep(0.81, 0.94, z)
                    chain = {f"lower_arm_{side}": t, f"hand_{side}": 1.0 - t}
                else:
                    chain = {f"hand_{side}": 1.0}
                if z > 1.15:
                    arm_factor = _smoothstep(0.23, 0.315, abs(x))
                    weights = {k: v * arm_factor for k, v in chain.items()}
                    if arm_factor < 0.999:
                        weights["spine"] = weights.get("spine", 0.0) + (1.0 - arm_factor)
                else:
                    weights = chain
            elif z < 0.92:
                side = "L" if x >= 0.0 else "R"
                if z >= 0.82:
                    t = _smoothstep(0.80, 0.92, z)
                    weights = {"pelvis": t, f"thigh_{side}": 1.0 - t}
                elif z >= 0.55:
                    weights = {f"thigh_{side}": 1.0}
                elif z >= 0.39:
                    t = _smoothstep(0.39, 0.55, z)
                    weights = {f"thigh_{side}": t, f"shin_{side}": 1.0 - t}
                elif z >= 0.16:
                    weights = {f"shin_{side}": 1.0}
                elif z >= 0.065:
                    t = _smoothstep(0.065, 0.16, z)
                    weights = {f"shin_{side}": t, f"foot_{side}": 1.0 - t}
                else:
                    weights = {f"foot_{side}": 1.0}
            else:
                t = _smoothstep(0.86, 1.08, z)
                weights = {"pelvis": 1.0 - t, "spine": t}

        if not weights:
            weights = {"spine": 1.0}
        total = sum(max(0.0, w) for w in weights.values())
        if total <= 1e-8:
            weights = {"spine": 1.0}
            total = 1.0
        for bone, weight in weights.items():
            w = max(0.0, weight) / total
            if w < 0.002:
                continue
            rounded = round(w, 3)
            weighted.setdefault((bone, rounded), []).append(vert.index)

    for (bone, weight), indices in weighted.items():
        groups[bone].add(indices, weight, "REPLACE")


def _create_actions(rig: bpy.types.Object) -> dict[str, bpy.types.Action]:
    animated_names = [name for name, _, _, _ in BONE_DEFINITIONS]
    if rig.animation_data is None:
        rig.animation_data_create()

    actions: dict[str, bpy.types.Action] = {}
    for action_name, count in ANIMATION_FRAME_COUNTS.items():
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
                sway = math.sin(phase + 0.9)
                # Planted feet; subtle torso breathing, shoulder settle and head scan.
                rotations["pelvis"] = (0.0, 0.018 * sway, 0.010 * sway)
                rotations["spine"] = (0.012 * (0.5 + 0.5 * breathe), -0.030 * sway, -0.012 * sway)
                scales["spine"] = (1.0 + 0.010 * (0.5 + 0.5 * breathe), 1.0 + 0.005 * breathe, 1.0 + 0.008 * (0.5 + 0.5 * breathe))
                rotations["head"] = (-0.012 * sway, 0.075 * sway, 0.006 * breathe)
                rotations["upper_arm_L"] = (0.030 * sway, 0.0, -0.018 * sway)
                rotations["lower_arm_L"] = (0.055 + 0.020 * breathe, 0.0, 0.0)
                rotations["hand_L"] = (0.015 * sway, 0.0, 0.0)
                rotations["upper_arm_R"] = (-0.022 * sway, 0.0, 0.014 * sway)
                rotations["lower_arm_R"] = (0.045 + 0.010 * breathe, 0.0, 0.0)
                rotations["hand_R"] = (0.008 * sway, 0.0, 0.0)
            else:
                stride = math.sin(phase)
                cos_phase = math.cos(phase)
                left_lead = max(0.0, stride)
                right_lead = max(0.0, -stride)
                left_trail = max(0.0, -stride)
                right_trail = max(0.0, stride)
                bob = 0.010 * cos_phase * cos_phase - 0.003
                locations["root"] = (0.0, bob, 0.0)
                rotations["pelvis"] = (0.025, 0.045 * stride, 0.025 * stride)
                rotations["spine"] = (0.055 + 0.012 * cos_phase, -0.070 * stride, -0.022 * stride)
                scales["spine"] = (1.0, 1.0, 1.0)
                rotations["head"] = (-0.035, 0.030 * stride, 0.010 * stride)
                # Natural gait: forward swing, trailing knee bend and lifted heel.
                rotations["thigh_L"] = (0.50 * stride, 0.0, 0.0)
                rotations["thigh_R"] = (-0.50 * stride, 0.0, 0.0)
                rotations["shin_L"] = (-0.72 * left_trail, 0.0, 0.0)
                rotations["shin_R"] = (-0.72 * right_trail, 0.0, 0.0)
                rotations["foot_L"] = (0.16 * left_lead - 0.20 * left_trail, 0.0, 0.0)
                rotations["foot_R"] = (0.16 * right_lead - 0.20 * right_trail, 0.0, 0.0)
                # Opposite arm swing; tool arm is restrained.
                rotations["upper_arm_L"] = (-0.38 * stride, 0.0, -0.03)
                rotations["lower_arm_L"] = (0.20 + 0.10 * left_lead, 0.0, 0.0)
                rotations["hand_L"] = (0.04 * stride, 0.0, 0.0)
                rotations["upper_arm_R"] = (0.14 * stride, 0.0, 0.02)
                rotations["lower_arm_R"] = (0.16 + 0.03 * right_lead, 0.0, 0.0)
                rotations["hand_R"] = (-0.02 * stride, 0.0, 0.0)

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


def create_villager() -> dict[str, object]:
    skin = make_material(
        "Egypt_Skin_Tan", "#AD6A43", roughness=0.67, noise_scale=13.0, noise_strength=0.075, noise_detail=3.2
    )
    skin_shadow = make_material("Egypt_Skin_Shadow", "#7F492E", roughness=0.72, noise_scale=11.0, noise_strength=0.06)
    linen = make_material("Egypt_Linen", "#D4C5A4", roughness=0.88, noise_scale=13.0, noise_strength=0.09, noise_detail=3.5)
    linen_light = make_material("Egypt_Linen_Light", "#E3D8BC", roughness=0.90, noise_scale=15.0, noise_strength=0.065, noise_detail=3.5)
    linen_dark = make_material("Egypt_Linen_Shadow", "#A89C82", roughness=0.90, noise_scale=12.0, noise_strength=0.08)
    lapis = make_material("Egypt_LapisBlue", "#274D66", roughness=0.72, noise_scale=10.0, noise_strength=0.085, noise_detail=3.0)
    lapis_dark = make_material("Egypt_LapisDark", "#1C374B", roughness=0.76, noise_scale=10.0, noise_strength=0.08)
    terracotta = make_material("Egypt_Terracotta", "#8F4F3B", roughness=0.80, noise_scale=11.0, noise_strength=0.08)
    sandstone_gold = make_material("Egypt_SandstoneGold", "#B38B4C", roughness=0.52, metallic=0.25, noise_scale=12.0, noise_strength=0.06)
    bronze = make_material("Egypt_Bronze", "#926B33", roughness=0.42, metallic=0.55, noise_scale=12.0, noise_strength=0.06)
    wood = make_material("Egypt_PalmWood", "#67472E", roughness=0.83, noise_scale=11.0, noise_strength=0.16, noise_detail=3.3)
    wood_dark = make_material("Egypt_PalmWoodDark", "#4C3424", roughness=0.86, noise_scale=12.0, noise_strength=0.14)
    leather = make_material("Egypt_SandalLeather", "#513A2A", roughness=0.86, noise_scale=14.0, noise_strength=0.12)
    dark_eye = make_material("Egypt_EyeDark", "#1E1713", roughness=0.55)
    basket_weave = _striped_cloth_material("Egypt_BasketWeave", "#9D7E4D", "#C3A66D", frequency_z=28.0, roughness=0.9)
    headcloth = _striped_cloth_material("Egypt_HeadclothStriped", "#294C66", "#D8C8A4", frequency_z=7.8, roughness=0.87)
    headcloth_dark = _striped_cloth_material("Egypt_HeadclothShadowStripe", "#1F3A50", "#BCAE8C", frequency_z=9.4, roughness=0.9)
    team_cloth = make_material("Egypt_TeamCloth_Base", "#CEC9BC", roughness=0.90, noise_scale=15.0, noise_strength=0.055)

    body_parts: list[bpy.types.Object] = []
    team_parts: list[bpy.types.Object] = []

    def rigid(obj: bpy.types.Object, bone: str) -> bpy.types.Object:
        assign_bone_group(obj, bone)
        body_parts.append(obj)
        return obj

    def team_piece(obj: bpy.types.Object, bone: str) -> bpy.types.Object:
        assign_bone_group(obj, bone)
        team_parts.append(obj)
        return obj

    # ---- 1. Continuous sculpted skin mesh via voxel union of anatomical masses ----
    organic: list[bpy.types.Object] = []

    torso_rings = [
        (0.80, 0.0, 0.0, 0.205, 0.150),
        (0.88, 0.0, 0.0, 0.205, 0.148),
        (0.97, 0.0, 0.0, 0.188, 0.133),
        (1.04, 0.0, 0.006, 0.186, 0.133),
        (1.12, 0.0, 0.012, 0.215, 0.150),
        (1.20, 0.0, 0.016, 0.244, 0.168),
        (1.27, 0.0, 0.010, 0.268, 0.178),
        (1.32, 0.0, 0.000, 0.252, 0.155),
        (1.35, 0.0, -0.005, 0.105, 0.088),
    ]
    organic.append(_horizontal_loft("Skin_Torso", torso_rings, skin, segments=18))

    neck = _horizontal_loft(
        "Skin_Neck",
        [
            (1.31, 0.0, -0.005, 0.082, 0.076),
            (1.38, 0.0, 0.0, 0.074, 0.070),
            (1.46, 0.0, 0.005, 0.070, 0.068),
        ],
        skin,
        segments=16,
    )
    organic.append(neck)

    # Legs (continuous thigh-knee-calf volume; ankle merges into sculpted foot).
    for side, sx in (("L", 1.0), ("R", -1.0)):
        x0 = 0.110 * sx
        leg_rings = [
            (0.090, x0, 0.010, 0.058, 0.062),
            (0.160, x0, 0.004, 0.070, 0.078),
            (0.250, x0, -0.005, 0.096, 0.112),
            (0.330, x0, 0.002, 0.103, 0.117),
            (0.410, x0, 0.020, 0.090, 0.100),
            (0.470, x0, 0.033, 0.086, 0.094),
            (0.540, x0, 0.026, 0.098, 0.108),
            (0.650, x0, 0.010, 0.120, 0.132),
            (0.750, x0 * 0.96, 0.004, 0.134, 0.143),
            (0.840, x0 * 0.95, 0.000, 0.132, 0.145),
            (0.900, x0 * 0.94, 0.000, 0.115, 0.133),
        ]
        organic.append(_horizontal_loft(f"Skin_Leg_{side}", leg_rings, skin, segments=14))
        foot_rings = [
            (-0.060, x0, 0.066, 0.052, 0.052),
            (-0.015, x0, 0.070, 0.070, 0.060),
            (0.050, x0, 0.065, 0.080, 0.055),
            (0.125, x0, 0.055, 0.086, 0.045),
            (0.190, x0, 0.044, 0.078, 0.028),
        ]
        organic.append(_y_loft(f"Skin_Foot_{side}", foot_rings, skin, segments=12))

    # Arms, hands, deltoids and simplified thumb/finger silhouette.
    for side, sx in (("L", 1.0), ("R", -1.0)):
        arm_rings = [
            (0.850, 0.382 * sx, 0.104, 0.046, 0.046),
            (0.930, 0.370 * sx, 0.070, 0.061, 0.060),
            (1.010, 0.352 * sx, 0.040, 0.071, 0.068),
            (1.080, 0.342 * sx, 0.025, 0.066, 0.065),
            (1.150, 0.308 * sx, 0.010, 0.082, 0.077),
            (1.225, 0.282 * sx, 0.000, 0.087, 0.081),
            (1.290, 0.252 * sx, 0.000, 0.090, 0.085),
            (1.335, 0.236 * sx, 0.000, 0.060, 0.072),
        ]
        organic.append(_horizontal_loft(f"Skin_Arm_{side}", arm_rings, skin, segments=14))
        palm = create_uv_sphere(
            f"Skin_Palm_{side}",
            (0.392 * sx, 0.125, 0.807),
            (0.050, 0.040, 0.072),
            skin,
            segments=12,
            rings=7,
        )
        organic.append(palm)
        fingers = create_uv_sphere(
            f"Skin_Fingers_{side}",
            (0.398 * sx, 0.132, 0.754),
            (0.040, 0.032, 0.038),
            skin,
            segments=10,
            rings=6,
            rotation=(math.radians(-8.0), 0.0, 0.0),
        )
        organic.append(fingers)
        thumb = create_uv_sphere(
            f"Skin_Thumb_{side}",
            (0.354 * sx, 0.145, 0.815),
            (0.023, 0.026, 0.040),
            skin,
            segments=9,
            rings=6,
            rotation=(0.0, math.radians(20.0 * sx), 0.0),
        )
        organic.append(thumb)
        deltoid = create_uv_sphere(
            f"Skin_Deltoid_{side}",
            (0.250 * sx, 0.004, 1.300),
            (0.098, 0.089, 0.085),
            skin,
            segments=14,
            rings=8,
        )
        organic.append(deltoid)

    # Sculpted head volumes (all fused into the single skin mesh).
    organic.extend(
        [
            create_uv_sphere("Skin_Cranium", (0.0, 0.004, 1.598), (0.145, 0.139, 0.180), skin, segments=20, rings=12),
            create_uv_sphere("Skin_Jaw", (0.0, 0.034, 1.515), (0.124, 0.118, 0.125), skin, segments=16, rings=10),
            create_uv_sphere("Skin_Chin", (0.0, 0.078, 1.452), (0.072, 0.066, 0.060), skin, segments=14, rings=8),
            create_uv_sphere("Skin_Cheek_L", (0.063, 0.073, 1.535), (0.064, 0.052, 0.060), skin, segments=12, rings=8),
            create_uv_sphere("Skin_Cheek_R", (-0.063, 0.073, 1.535), (0.064, 0.052, 0.060), skin, segments=12, rings=8),
            create_uv_sphere("Skin_Ear_L", (0.150, 0.002, 1.565), (0.029, 0.035, 0.052), skin, segments=10, rings=6),
            create_uv_sphere("Skin_Ear_R", (-0.150, 0.002, 1.565), (0.029, 0.035, 0.052), skin, segments=10, rings=6),
            create_cone_between("Skin_Nose", (0.0, 0.118, 1.585), (0.0, 0.202, 1.548), 0.030, 0.012, skin, vertices=10),
        ]
    )

    body = join_and_voxel_remesh(
        organic,
        "Villager_SkinVolume",
        voxel_size=0.0175,
        smooth_iterations=2,
        smooth_factor=0.16,
    )
    assign_material_safe = body.data.materials.clear()
    body.data.materials.append(skin)
    _assign_smooth_body_weights(body)
    body_parts.append(body)

    # ---- 2. Facial features (separate, clean dark accents) ----
    for side, sx in (("L", 1.0), ("R", -1.0)):
        eye = create_uv_sphere(
            f"Villager_Eye_{side}",
            (0.058 * sx, 0.137, 1.598),
            (0.018, 0.013, 0.011),
            dark_eye,
            segments=10,
            rings=6,
        )
        rigid(eye, "head")
        brow = create_cone_between(
            f"Villager_Brow_{side}",
            (0.025 * sx, 0.143, 1.624),
            (0.100 * sx, 0.130, 1.618),
            0.0075,
            0.0060,
            dark_eye,
            vertices=6,
        )
        rigid(brow, "head")
    mouth = create_cone_between(
        "Villager_MouthLine",
        (-0.045, 0.139, 1.486),
        (0.045, 0.139, 1.486),
        0.0065,
        0.0065,
        dark_eye,
        vertices=6,
    )
    rigid(mouth, "head")

    # ---- 3. Linen kilt: flared, pleated shell plus overlapping front apron ----
    def kilt_radial(a: float, z: float) -> float:
        t = _clamp01((1.03 - z) / 0.32)
        return t * (0.007 * math.sin(a * 15.0 + z * 5.0) + 0.005 * math.sin(a * 7.0 - z * 9.0))

    kilt_rings = [
        (0.725, 0.0, 0.0, 0.250, 0.164),
        (0.790, 0.0, 0.004, 0.239, 0.160),
        (0.855, 0.0, 0.007, 0.226, 0.154),
        (0.925, 0.0, 0.007, 0.214, 0.148),
        (0.985, 0.0, 0.004, 0.206, 0.143),
        (1.035, 0.0, 0.0, 0.198, 0.139),
    ]
    kilt = _horizontal_loft("Villager_Kilt", kilt_rings, linen, segments=22, radial_fn=kilt_radial, thickness=0.012)
    rigid(kilt, "pelvis")

    def apron_position(u: float, v: float) -> Vector:
        z = 1.025 - v * 0.335
        t = _clamp01((1.035 - z) / 0.33)
        rx = 0.198 + 0.052 * t
        ry = 0.139 + 0.025 * t
        x = (-0.165 + 0.335 * u) * (0.96 + 0.08 * v)
        # Slight diagonal wrap and pleat ridges.
        x += 0.025 * (1.0 - v)
        z += 0.028 * (u - 0.45) * v
        y_norm = math.sqrt(max(0.05, 1.0 - (x / rx) ** 2))
        y = 0.004 + ry * y_norm + 0.010 + 0.012 * math.sin(u * 17.0 + v * 6.0) * (0.3 + 0.7 * v)
        return Vector((x, y, z))

    apron = _cloth_grid("Villager_KiltWrap", 12, 8, apron_position, linen_light, thickness=0.010)
    rigid(apron, "pelvis")

    # Subtle decorative hem bands/seams on kilt (fixed linen shadow tone).
    hem = _cloth_grid(
        "Villager_KiltHem",
        14,
        2,
        lambda u, v: Vector(
            (
                (-0.230 + 0.46 * u),
                0.012 + 0.165 * math.sqrt(max(0.05, 1.0 - ((-0.230 + 0.46 * u) / 0.250) ** 2)),
                0.736 + v * 0.030 + 0.016 * (u - 0.5) * (1.0 - v),
            )
        ),
        linen_dark,
        thickness=0.007,
    )
    rigid(hem, "pelvis")

    # Fixed deep-blue ceremonial front panel with muted gold bands and fringe.
    def front_panel_position(u: float, v: float) -> Vector:
        z = 1.010 - v * 0.305
        x = -0.072 + 0.144 * u + 0.012 * (v - 0.5) * math.sin(u * math.pi)
        # Follow kilt front surface + small offset.
        t = _clamp01((1.035 - z) / 0.33)
        rx = 0.198 + 0.052 * t
        ry = 0.139 + 0.025 * t
        y = 0.006 + ry * math.sqrt(max(0.08, 1.0 - (x / rx) ** 2)) + 0.020
        y += 0.006 * math.sin(v * 10.0 + u * 3.0) * (0.4 + 0.6 * v)
        return Vector((x, y, z))

    front_panel = _cloth_grid("Villager_BlueFrontPanel", 5, 12, front_panel_position, lapis, thickness=0.010)
    rigid(front_panel, "pelvis")
    for band_idx, zpos in enumerate((0.930, 0.845, 0.760)):
        band = _cloth_grid(
            f"Villager_FrontPanelBand_{band_idx}",
            5,
            1,
            lambda u, v, zp=zpos: front_panel_position(u, (1.010 - zp) / 0.305) + Vector((0.0, 0.006, (v - 0.5) * 0.025)),
            sandstone_gold if band_idx != 1 else terracotta,
            thickness=0.006,
        )
        rigid(band, "pelvis")
    fringe = _cloth_grid(
        "Villager_FrontPanelFringe",
        5,
        2,
        lambda u, v: front_panel_position(u, 0.97) + Vector((0.0, 0.004, -v * 0.055)),
        terracotta,
        thickness=0.006,
    )
    rigid(fringe, "pelvis")

    # ---- 4. Broad collar: fitted, layered curved bands hugging shoulders and chest ----
    def collar_band(name: str, s0: float, s1: float, material: bpy.types.Material, z_lift: float) -> bpy.types.Object:
        segments = 28
        verts: list[Vector] = []
        for s in (s0, s1):
            rx = 0.095 + (0.282 - 0.095) * s
            ry = 0.082 + (0.186 - 0.082) * s
            z = 1.360 - 0.140 * s + z_lift
            for i in range(segments + 1):
                a = math.tau * i / segments
                # Center slightly forward to drape over chest; back also closed.
                cy = 0.010 + 0.012 * s
                y = cy + math.cos(a) * ry
                x = math.sin(a) * rx
                zz = z + 0.012 * (1.0 - math.cos(a)) * 0.5  # a touch lower on back
                verts.append(Vector((x, y, zz)))
        faces: list[tuple[int, ...]] = []
        stride = segments + 1
        for i in range(segments):
            faces.append((i, i + 1, stride + i + 1, stride + i))
        return _add_grid_mesh(name, verts, faces, material, thickness=0.011, smooth=True)

    rigid(collar_band("Villager_Collar_Lapis", 0.00, 0.34, lapis_dark, 0.004), "spine")
    rigid(collar_band("Villager_Collar_Gold", 0.33, 0.67, sandstone_gold, 0.001), "spine")
    rigid(collar_band("Villager_Collar_OuterBlue", 0.66, 1.00, lapis, 0.0), "spine")
    # Small beaded accents around collar front.
    for idx in range(7):
        a = -0.85 + idx * (1.70 / 6.0)
        bx = math.sin(a) * 0.230
        by = 0.020 + math.cos(a) * 0.160 + 0.006
        bead = create_uv_sphere(
            f"Villager_CollarBead_{idx}",
            (bx, by, 1.278 - 0.01 * abs(idx - 3) / 3.0),
            (0.016, 0.012, 0.015),
            terracotta if idx % 2 else sandstone_gold,
            segments=8,
            rings=5,
        )
        rigid(bead, "spine")

    # ---- 5. Striped linen/blue headcloth (soft cap + back drape + side lappets; no bucket halo) ----
    cloth_cap = create_uv_sphere(
        "Headcloth_Cap",
        (0.0, -0.025, 1.690),
        (0.186, 0.164, 0.115),
        headcloth,
        segments=20,
        rings=11,
    )
    cloth_back = create_uv_sphere(
        "Headcloth_BackDrape",
        (0.0, -0.132, 1.505),
        (0.146, 0.062, 0.165),
        headcloth,
        segments=16,
        rings=9,
    )
    cloth_parts = [cloth_cap, cloth_back]
    for side, sx in (("L", 1.0), ("R", -1.0)):
        lappet = _horizontal_loft(
            f"Headcloth_Lappet_{side}",
            [
                (1.345, 0.170 * sx, 0.070, 0.043, 0.072),
                (1.405, 0.178 * sx, 0.062, 0.046, 0.072),
                (1.500, 0.178 * sx, 0.043, 0.044, 0.075),
                (1.585, 0.175 * sx, 0.024, 0.038, 0.078),
                (1.640, 0.163 * sx, 0.010, 0.030, 0.066),
            ],
            headcloth,
            segments=12,
            thickness=0.008,
        )
        cloth_parts.append(lappet)
    headcloth_obj = join_objects(cloth_parts, "Villager_Headcloth", origin_to_cursor=True)
    # Ensure the woven striped material uses the joined headcloth object's object-space Z.
    headcloth_obj.data.materials.clear()
    headcloth_obj.data.materials.append(headcloth)
    rigid(headcloth_obj, "head")

    # ---- 6. Sandals (sole, instep strap, ankle strap) ----
    for side, sx in (("L", 1.0), ("R", -1.0)):
        x0 = 0.110 * sx
        sole_rings = [
            (-0.070, x0, 0.032, 0.058, 0.021),
            (-0.015, x0, 0.028, 0.079, 0.024),
            (0.055, x0, 0.026, 0.090, 0.024),
            (0.135, x0, 0.026, 0.096, 0.023),
            (0.205, x0, 0.028, 0.082, 0.020),
        ]
        sole = _y_loft(f"Villager_SandalSole_{side}", sole_rings, leather, segments=14)
        rigid(sole, f"foot_{side}")
        instep = _cloth_grid(
            f"Villager_SandalInstep_{side}",
            10,
            2,
            lambda u, v, foot_x=x0: Vector(
                (
                    foot_x + (-0.086 + 0.172 * u),
                    0.062 + (v - 0.5) * 0.038,
                    0.030 + 0.060 * math.sqrt(max(0.0, 1.0 - ((-0.086 + 0.172 * u) / 0.088) ** 2)),
                )
            ),
            leather,
            thickness=0.007,
        )
        rigid(instep, f"foot_{side}")
        ankle = _arc_band(
            f"Villager_SandalAnkle_{side}",
            (x0, 0.010, 0.135),
            0.062,
            0.066,
            0.019,
            leather,
            segments=18,
            thickness=0.006,
        )
        rigid(ankle, f"foot_{side}")

    # ---- 7. Basket on left hip and simple wooden/bronze hoe in right hand ----
    basket_cx, basket_cy = 0.245, -0.060
    basket_body = _horizontal_loft(
        "Villager_Basket",
        [
            (0.770, basket_cx, basket_cy, 0.082, 0.080),
            (0.835, basket_cx, basket_cy, 0.104, 0.100),
            (0.915, basket_cx, basket_cy, 0.118, 0.112),
        ],
        basket_weave,
        segments=16,
        thickness=0.012,
    )
    rigid(basket_body, "pelvis")
    basket_rim = create_torus(
        "Villager_BasketRim",
        (basket_cx, basket_cy, 0.920),
        0.117,
        0.014,
        wood_dark,
        scale=(1.0, 0.95, 0.7),
        major_segments=18,
        minor_segments=5,
    )
    rigid(basket_rim, "pelvis")
    basket_handle = create_torus(
        "Villager_BasketHandle",
        (basket_cx, basket_cy - 0.005, 0.995),
        0.112,
        0.010,
        wood,
        scale=(1.0, 1.0, 1.12),
        rotation=(math.pi * 0.5, 0.0, 0.0),
        major_segments=18,
        minor_segments=5,
    )
    rigid(basket_handle, "pelvis")
    # A folded linen cloth visible at the basket mouth.
    cloth_roll = create_uv_sphere(
        "Villager_BasketCloth",
        (basket_cx - 0.015, basket_cy, 0.924),
        (0.082, 0.074, 0.026),
        linen_light,
        segments=12,
        rings=6,
    )
    rigid(cloth_roll, "pelvis")

    # Short-handled hoe held in right hand.
    handle_start = Vector((-0.402, 0.148, 0.875))
    handle_end = Vector((-0.400, 0.300, 0.420))
    tool_handle = create_cone_between("Villager_HoeHandle", handle_start, handle_end, 0.023, 0.019, wood, vertices=10)
    rigid(tool_handle, "hand_R")
    grip = create_cone_between(
        "Villager_HoeGrip",
        handle_start + Vector((0.0, -0.055, 0.010)),
        handle_start + Vector((0.0, 0.075, -0.035)),
        0.027,
        0.026,
        leather,
        vertices=9,
    )
    rigid(grip, "hand_R")
    # Bronze blade at lower end, long axis forward/down.
    blade = _cloth_grid(
        "Villager_HoeBlade",
        3,
        5,
        lambda u, v: handle_end + Vector(
            (
                (u - 0.5) * (0.085 + 0.05 * v),
                0.10 * v + 0.015 * math.sin(v * math.pi),
                -0.045 * v + 0.020 * math.sin(u * math.pi) * v,
            )
        ),
        bronze,
        thickness=0.020,
    )
    rigid(blade, "hand_R")
    binding = create_torus(
        "Villager_HoeBinding",
        handle_end + Vector((0.0, 0.010, 0.022)),
        0.029,
        0.010,
        leather,
        scale=(1.0, 1.0, 0.8),
        major_segments=12,
        minor_segments=5,
    )
    rigid(binding, "hand_R")

    # ---- 8. Local Team Color Mask pieces: narrow, fitted cloth zones only ----
    # Headband: frontal/side arc only, hugging the headcloth; no full floating ring.
    headband = _arc_band(
        "Team_Headband",
        (0.0, -0.008, 1.665),
        0.182,
        0.158,
        0.0050,
        team_cloth,
        arc_start=-math.radians(100.0),
        arc_end=math.radians(100.0),
        segments=24,
        thickness=0.008,
    )
    team_piece(headband, "head")

    # Fitted waistband/sash around the linen kilt.
    waistband = _arc_band(
        "Team_WaistSash",
        (0.0, 0.0, 1.020),
        0.209,
        0.149,
        0.0055,
        team_cloth,
        arc_start=-math.pi,
        arc_end=math.pi,
        segments=28,
        thickness=0.007,
    )
    team_piece(waistband, "pelvis")

    # Narrow hanging side sash (front-right/visible side) with a split tail.
    # M1B-R2: narrowed along with the waistband/headband heights so every frame stays within the tightened 3%-10% mask threshold.
    def team_sash_position(u: float, v: float) -> Vector:
        z = 1.005 - v * 0.165
        x = 0.133 + 0.0120 * u + 0.008 * v
        t = _clamp01((1.035 - z) / 0.33)
        rx = 0.198 + 0.052 * t
        ry = 0.139 + 0.025 * t
        y = 0.008 + ry * math.sqrt(max(0.08, 1.0 - (x / rx) ** 2)) + 0.022
        y += 0.006 * math.sin(v * 9.0 + u * 4.0)
        return Vector((x, y, z))

    team_sash = _cloth_grid("Team_HangingSash", 3, 10, team_sash_position, team_cloth, thickness=0.008)
    team_piece(team_sash, "pelvis")
    # Split-tail pointed end.
    tail = _cloth_grid(
        "Team_HangingSashTail",
        3,
        3,
        lambda u, v: team_sash_position(u, 0.93) + Vector(((u - 0.5) * 0.015 * (1.0 - v) * 0.35, 0.004, -v * 0.036)),
        team_cloth,
        thickness=0.007,
    )
    team_piece(tail, "pelvis")

    # Narrow arm bands on opposite arms; fitted to the arm cross-section at the chosen height.
    upper_band = _arc_band(
        "Team_UpperArmBand_L",
        (0.295, 0.006, 1.185),
        0.078,
        0.074,
        0.0045,
        team_cloth,
        arc_start=-math.pi,
        arc_end=math.pi,
        segments=20,
        thickness=0.006,
    )
    team_piece(upper_band, "upper_arm_L")
    wrist_band = _arc_band(
        "Team_WristBand_R",
        (-0.372, 0.074, 0.944),
        0.054,
        0.054,
        0.0045,
        team_cloth,
        arc_start=-math.pi,
        arc_end=math.pi,
        segments=18,
        thickness=0.006,
    )
    team_piece(wrist_band, "lower_arm_R")

    # Join all non-mask meshes into the body object; group weights were assigned per part.
    body_obj = join_objects(body_parts, "Villager_Body", origin_to_cursor=True)
    team_obj = join_objects(team_parts, "Villager_Team", origin_to_cursor=True)
    rig = _create_villager_armature()
    for mesh in (body_obj, team_obj):
        modifier = mesh.modifiers.new(name="VillagerArmature", type="ARMATURE")
        modifier.object = rig
        mesh.parent = rig
    actions = _create_actions(rig)
    return {
        "rig": rig,
        "body": body_obj,
        "team": team_obj,
        "actions": actions,
        "height_world": 1.805,
    }


def set_villager_direction(rig: bpy.types.Object, direction: str) -> None:
    dx, dy = DIRECTION_VECTORS[direction]
    length = math.hypot(dx, dy)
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
