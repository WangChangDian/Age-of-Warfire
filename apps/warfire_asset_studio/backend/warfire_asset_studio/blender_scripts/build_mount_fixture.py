"""Generate repeatable project-owned mount/vehicle fixtures for P5 testing.

These are explicitly development fixtures (not formal art). They exercise a
separate quadruped rig, vehicle wheel rig, seat sockets and non-humanoid clips.
"""
from __future__ import annotations

import json
import math
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True

import bpy
from mathutils import Vector


QUAD_BONES = [
    ("root", (0, 0, 0), (0, 0, 0.1), None),
    ("spine", (0, 0.6, 0.9), (0, -0.6, 0.9), "root"),
    ("neck", (0, -0.6, 0.9), (0, -1.0, 1.3), "spine"),
    ("head", (0, -1.0, 1.3), (0, -1.35, 1.15), "neck"),
    ("tail_0", (0, 0.6, 0.9), (0, 0.9, 0.85), "spine"),
    ("tail_1", (0, 0.9, 0.85), (0, 1.15, 0.7), "tail_0"),
    ("leg_FL_upper", (-0.28, -0.45, 0.85), (-0.28, -0.45, 0.45), "spine"),
    ("leg_FL_lower", (-0.28, -0.45, 0.45), (-0.28, -0.45, 0.05), "leg_FL_upper"),
    ("leg_FR_upper", (0.28, -0.45, 0.85), (0.28, -0.45, 0.45), "spine"),
    ("leg_FR_lower", (0.28, -0.45, 0.45), (0.28, -0.45, 0.05), "leg_FR_upper"),
    ("leg_BL_upper", (-0.28, 0.45, 0.85), (-0.28, 0.45, 0.45), "spine"),
    ("leg_BL_lower", (-0.28, 0.45, 0.45), (-0.28, 0.45, 0.05), "leg_BL_upper"),
    ("leg_BR_upper", (0.28, 0.45, 0.85), (0.28, 0.45, 0.45), "spine"),
    ("leg_BR_lower", (0.28, 0.45, 0.45), (0.28, 0.45, 0.05), "leg_BR_upper"),
]

VEHICLE_BONES = [
    ("root", (0, 0, 0), (0, 0, 0.1), None),
    ("chassis", (0, 0.4, 0.35), (0, -0.4, 0.35), "root"),
    ("wheel_L", (-0.78, 0.0, 0.38), (-0.98, 0.0, 0.38), "root"),
    ("wheel_R", (0.78, 0.0, 0.38), (0.98, 0.0, 0.38), "root"),
]


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python build_mount_fixture.py -- --config <json>")
    return Path(args[1]).resolve()


def make_material(name: str, color: tuple[float, float, float, float]) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = 0.65
    return mat


def make_box(name: str, center: tuple[float, float, float], size: tuple[float, float, float], bone: str, material: bpy.types.Material) -> bpy.types.Object:
    cx, cy, cz = center
    sx, sy, sz = (v * 0.5 for v in size)
    verts = [
        (cx - sx, cy - sy, cz - sz), (cx + sx, cy - sy, cz - sz), (cx + sx, cy + sy, cz - sz), (cx - sx, cy + sy, cz - sz),
        (cx - sx, cy - sy, cz + sz), (cx + sx, cy - sy, cz + sz), (cx + sx, cy + sy, cz + sz), (cx - sx, cy + sy, cz + sz),
    ]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    vg = obj.vertex_groups.new(name=bone)
    vg.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
    return obj


def make_cylinder(name: str, center: tuple[float, float, float], radius: float, depth: float, bone: str, material: bpy.types.Material, rotation=(0, 0, 0)) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=radius, depth=depth, location=center, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    obj.data.materials.append(material)
    vg = obj.vertex_groups.new(name=bone)
    vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
    return obj


def create_armature(specs: list[tuple], scale: float) -> bpy.types.Object:
    arm_data = bpy.data.armatures.new("WAS_MountRig")
    arm = bpy.data.objects.new("WAS_MountRig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    created = {}
    for name, head, tail, parent in specs:
        eb = arm_data.edit_bones.new(name)
        eb.head = Vector(head) * scale
        eb.tail = Vector(tail) * scale
        eb.use_connect = False
        created[name] = eb
    for name, _head, _tail, parent in specs:
        if parent:
            created[name].parent = created[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


def clear_pose(arm: bpy.types.Object) -> None:
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.location = (0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.scale = (1, 1, 1)


def make_action(arm: bpy.types.Object, name: str, frames_deg: dict[str, list[tuple[int, tuple[float, float, float]]]], frame_end: int = 12) -> bpy.types.Action:
    if arm.animation_data is None:
        arm.animation_data_create()
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    arm.animation_data.action = action
    clear_pose(arm)
    for bone_name, keys in frames_deg.items():
        bone = arm.pose.bones.get(bone_name)
        if bone is None:
            raise RuntimeError(f"action {name} missing bone {bone_name}")
        bone.rotation_mode = "XYZ"
        for frame, rot in keys:
            bone.rotation_euler = tuple(math.radians(v) for v in rot)
            bone.keyframe_insert(data_path="rotation_euler", frame=frame)
    try:
        if hasattr(arm.animation_data, "action_slot") and arm.animation_data.action_slot is None and len(action.slots):
            arm.animation_data.action_slot = action.slots[0]
    except Exception:  # noqa: BLE001
        pass
    return action


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict = {"ok": False, "tool": "blender_build_mount_fixture", "blender_version": bpy.app.version_string}
    try:
        mount_type = str(cfg["mount_type"])
        output_glb = Path(cfg["output_glb"]).resolve()
        output_glb.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.render.fps = 12
        is_vehicle = mount_type == "chariot"
        scale = 1.48 if mount_type == "elephant" else 1.0
        specs = VEHICLE_BONES if is_vehicle else QUAD_BONES
        arm = create_armature(specs, scale)
        body_mat = make_material("WAS_MountBody", (0.47, 0.31, 0.17, 1.0) if mount_type == "horse" else ((0.46, 0.46, 0.48, 1.0) if mount_type == "elephant" else (0.43, 0.24, 0.12, 1.0)))
        accent_mat = make_material("WAS_MountAccent", (0.18, 0.20, 0.24, 1.0) if mount_type != "elephant" else (0.62, 0.52, 0.35, 1.0))
        pieces: list[bpy.types.Object] = []
        if is_vehicle:
            pieces.append(make_box("Chassis", (0, 0, 0.42 * scale), (1.15, 1.35, 0.22), "chassis", body_mat))
            pieces.append(make_box("FrontBoard", (0, -0.60, 0.68), (1.10, 0.10, 0.55), "chassis", accent_mat))
            pieces.append(make_box("Axle", (0, 0, 0.38), (1.75, 0.10, 0.10), "chassis", accent_mat))
            for side, x, bone in (("L", -0.78, "wheel_L"), ("R", 0.78, "wheel_R")):
                pieces.append(make_cylinder(f"Wheel_{side}", (x, 0, 0.38), 0.38, 0.14, bone, accent_mat, rotation=(0, math.pi / 2, 0)))
        else:
            bx = 0.84 if mount_type == "elephant" else 0.55
            by = 1.42 if mount_type == "elephant" else 1.22
            bz = 0.78 if mount_type == "elephant" else 0.52
            body_z = (1.38 if mount_type == "elephant" else 0.94)
            pieces.append(make_box("Body", (0, 0, body_z), (bx, by, bz), "spine", body_mat))
            pieces.append(make_box("Neck", (0, -0.66 * scale, 1.22 * scale), (0.34 * scale, 0.36 * scale, 0.58 * scale), "neck", body_mat))
            pieces.append(make_box("Head", (0, -1.02 * scale, 1.36 * scale), (0.34 * scale, 0.52 * scale, 0.34 * scale), "head", accent_mat if mount_type == "elephant" else body_mat))
            if mount_type == "elephant":
                pieces.append(make_box("TrunkA", (0, -1.34 * scale, 1.18 * scale), (0.24 * scale, 0.28 * scale, 0.36 * scale), "head", body_mat))
                pieces.append(make_box("TrunkB", (0, -1.44 * scale, 0.92 * scale), (0.20 * scale, 0.24 * scale, 0.36 * scale), "head", body_mat))
                pieces.append(make_box("Ear_L", (-0.46 * scale, -0.92 * scale, 1.38 * scale), (0.10 * scale, 0.38 * scale, 0.44 * scale), "head", accent_mat))
                pieces.append(make_box("Ear_R", (0.46 * scale, -0.92 * scale, 1.38 * scale), (0.10 * scale, 0.38 * scale, 0.44 * scale), "head", accent_mat))
            pieces.append(make_box("Tail0", (0, 0.72 * scale, 0.88 * scale), (0.10 * scale, 0.42 * scale, 0.10 * scale), "tail_0", accent_mat))
            pieces.append(make_box("Tail1", (0, 1.04 * scale, 0.74 * scale), (0.08 * scale, 0.32 * scale, 0.08 * scale), "tail_1", accent_mat))
            leg_x = (0.52 if mount_type == "elephant" else 0.28) * scale
            leg_y = (0.62 if mount_type == "elephant" else 0.45) * scale
            leg_w = (0.18 if mount_type == "elephant" else 0.13) * scale
            for prefix, x, y in (("FL", -leg_x, -leg_y), ("FR", leg_x, -leg_y), ("BL", -leg_x, leg_y), ("BR", leg_x, leg_y)):
                pieces.append(make_box(f"Leg_{prefix}_Upper", (x, y, 0.63 * scale), (leg_w, leg_w, 0.44 * scale), f"leg_{prefix}_upper", body_mat))
                pieces.append(make_box(f"Leg_{prefix}_Lower", (x, y, 0.24 * scale), (leg_w * 0.86, leg_w * 0.86, 0.40 * scale), f"leg_{prefix}_lower", accent_mat))
        bpy.ops.object.select_all(action="DESELECT")
        for piece in pieces:
            piece.select_set(True)
        bpy.context.view_layer.objects.active = pieces[0]
        bpy.ops.object.join()
        mesh_obj = bpy.context.view_layer.objects.active
        mesh_obj.name = "WAS_MountMesh"
        mesh_obj.parent = arm
        mod = mesh_obj.modifiers.new("WAS_MountArmature", "ARMATURE")
        mod.object = arm
        # Create separate library clips. Root bone is never translated -> no duplicate root motion.
        actions = []
        if is_vehicle:
            idle = make_action(arm, "chariot_idle", {"chassis": [(0, (0, 0, 0)), (6, (0, 0, 1.2)), (12, (0, 0, 0))]})
            roll = make_action(arm, "chariot_roll", {"wheel_L": [(0, (0, 0, 0)), (12, (360, 0, 0))], "wheel_R": [(0, (0, 0, 0)), (12, (360, 0, 0))]})
            actions = [idle, roll]
            rig_template = "vehicle_chassis_4"
            seats = [
                {"id": "seat_0", "name": "驾驶员/弓箭手位", "bone": "chassis", "offset": [0.0, -0.10, 0.55], "rotation_deg": [0, 0, 0], "pose": "standing_chariot"},
                {"id": "seat_1", "name": "乘员位", "bone": "chassis", "offset": [0.0, 0.38, 0.55], "rotation_deg": [0, 0, 0], "pose": "standing_chariot"},
            ]
            wheels = [{"bone": "wheel_L", "side": "L"}, {"bone": "wheel_R", "side": "R"}]
        else:
            idle = make_action(arm, "quadruped_idle", {"spine": [(0, (0, 0, 0)), (6, (0, 0, 1.5)), (12, (0, 0, 0))], "head": [(0, (0, 0, 0)), (6, (2, 0, 0)), (12, (0, 0, 0))]})
            walk = make_action(arm, "quadruped_walk", {
                "leg_FL_upper": [(0, (18, 0, 0)), (6, (-18, 0, 0)), (12, (18, 0, 0))],
                "leg_BR_upper": [(0, (18, 0, 0)), (6, (-18, 0, 0)), (12, (18, 0, 0))],
                "leg_FR_upper": [(0, (-18, 0, 0)), (6, (18, 0, 0)), (12, (-18, 0, 0))],
                "leg_BL_upper": [(0, (-18, 0, 0)), (6, (18, 0, 0)), (12, (-18, 0, 0))],
            })
            actions = [idle, walk]
            rig_template = "standard_quadruped_14"
            if mount_type == "elephant":
                seats = [
                    {"id": "seat_0", "name": "驭手位", "bone": "spine", "offset": [0.0, -0.25, 0.48], "rotation_deg": [0, 0, 0], "pose": "seated_elephant"},
                    {"id": "seat_1", "name": "乘员位", "bone": "spine", "offset": [0.0, 0.28, 0.48], "rotation_deg": [0, 0, 0], "pose": "seated_elephant"},
                ]
            else:
                seats = [
                    {"id": "seat_0", "name": "骑手位", "bone": "spine", "offset": [0.0, 0.0, 0.46], "rotation_deg": [0, 0, 0], "pose": "cross_saddle"},
                ]
            wheels = []
        # Active action for deterministic import.
        arm.animation_data.action = actions[0]
        try:
            if hasattr(arm.animation_data, "action_slot") and len(actions[0].slots):
                arm.animation_data.action_slot = actions[0].slots[0]
        except Exception:  # noqa: BLE001
            pass
        scene.frame_set(0)
        bpy.context.view_layer.update()
        bpy.ops.export_scene.gltf(
            filepath=str(output_glb), export_format="GLB", export_skins=True, export_animations=True,
            export_animation_mode="ACTIONS", export_nla_strips=True, export_normals=True,
            export_materials="EXPORT", export_extras=True,
        )
        bounds_min = [round(min((mesh_obj.matrix_world @ v.co)[i] for v in mesh_obj.data.vertices), 5) for i in range(3)]
        bounds_max = [round(max((mesh_obj.matrix_world @ v.co)[i] for v in mesh_obj.data.vertices), 5) for i in range(3)]
        report.update({
            "ok": True, "mount_type": mount_type, "output_glb": str(output_glb), "rig_template_id": rig_template,
            "bones": [b[0] for b in specs], "bone_count": len(specs),
            "actions": [a.name for a in actions], "seats": seats, "wheels": wheels,
            "root_bone": "root", "root_motion_in_clips": False, "root_motion_suppressed": True,
            "bounds_min": bounds_min, "bounds_max": bounds_max,
            "fixture": True, "data_grade": "development_fixture", "origin": "WAS 项目自有 procedural fixture",
            "license": "项目自有开发夹具，不是正式游戏美术资产",
            "limitations": ["象鼻不承诺自动可动骨骼控制"] if mount_type == "elephant" else [],
        })
    except Exception as exc:  # noqa: BLE001
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-4000:]})
        print("WAS_BUILD_MOUNT_ERROR", str(exc), flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BUILD_MOUNT_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
