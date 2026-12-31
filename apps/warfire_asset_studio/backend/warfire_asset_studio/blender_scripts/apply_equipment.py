"""Blender 5.x background adapter: attach independent equipment to rig sockets.

Built-in test equipment is generated from project-owned procedural geometry;
external item GLBs are also supported when a calibrated grip transform exists.
All equipment meshes are rigidly weighted 100% to the destination bone so they
follow wrist/body animation without modifying the original asset files.
"""
from __future__ import annotations

import json
import math
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True

import bpy
from mathutils import Euler, Matrix, Vector


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python apply_equipment.py -- --config <json>")
    return Path(args[1]).resolve()


def choose_armature() -> bpy.types.Object:
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    if not arms:
        raise RuntimeError("输入 GLB 没有骨架；请先在 03 完成绑定")
    return max(arms, key=lambda o: len(o.data.bones))


def transform_matrix(transform: dict | None) -> Matrix:
    transform = transform or {}
    offset = transform.get("offset") or transform.get("location") or [0.0, 0.0, 0.0]
    rot = transform.get("rotation_deg") or transform.get("rotation") or [0.0, 0.0, 0.0]
    scale = transform.get("scale") or [1.0, 1.0, 1.0]
    if len(offset) != 3 or len(rot) != 3 or len(scale) != 3:
        raise ValueError("变换必须包含 3 分量 offset/rotation/scale")
    for value in [*offset, *rot, *scale]:
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError("变换包含非法数值")
    rot_m = Euler(tuple(math.radians(float(v)) for v in rot), "XYZ").to_matrix().to_4x4()
    scale_m = Matrix.Diagonal((float(scale[0]), float(scale[1]), float(scale[2]), 1.0))
    return Matrix.Translation(Vector(tuple(float(v) for v in offset))) @ rot_m @ scale_m


def add_box(verts: list, faces: list, center: tuple[float, float, float], size: tuple[float, float, float]) -> None:
    cx, cy, cz = center
    sx, sy, sz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
    base = len(verts)
    verts.extend([
        (cx - sx, cy - sy, cz - sz), (cx + sx, cy - sy, cz - sz),
        (cx + sx, cy + sy, cz - sz), (cx - sx, cy + sy, cz - sz),
        (cx - sx, cy - sy, cz + sz), (cx + sx, cy - sy, cz + sz),
        (cx + sx, cy + sy, cz + sz), (cx - sx, cy + sy, cz + sz),
    ])
    faces.extend([
        (base + 0, base + 3, base + 2, base + 1), (base + 4, base + 5, base + 6, base + 7),
        (base + 0, base + 1, base + 5, base + 4), (base + 1, base + 2, base + 6, base + 5),
        (base + 2, base + 3, base + 7, base + 6), (base + 3, base + 0, base + 4, base + 7),
    ])


def add_cylinder_y(verts: list, faces: list, center: tuple[float, float, float], radius: float, depth: float, segments: int = 16) -> None:
    cx, cy, cz = center
    base = len(verts)
    for side in (-0.5, 0.5):
        for i in range(segments):
            angle = 2.0 * math.pi * i / segments
            verts.append((cx + math.cos(angle) * radius, cy + side * depth, cz + math.sin(angle) * radius))
    for i in range(segments):
        nxt = (i + 1) % segments
        faces.append((base + i, base + nxt, base + segments + nxt, base + segments + i))
    # Caps as triangle fans around center vertices.
    c0 = len(verts)
    verts.append((cx, cy - depth * 0.5, cz))
    c1 = len(verts)
    verts.append((cx, cy + depth * 0.5, cz))
    for i in range(segments):
        nxt = (i + 1) % segments
        faces.append((c0, base + nxt, base + i))
        faces.append((c1, base + segments + i, base + segments + nxt))


def shape_geometry(shape: str) -> tuple[list, list]:
    verts: list = []
    faces: list = []
    if shape in {"sword", "saber"}:
        add_box(verts, faces, (0.0, 0.0, -0.09), (0.04, 0.04, 0.18))
        add_box(verts, faces, (0.0, 0.0, 0.015), (0.17, 0.045, 0.035))
        if shape == "saber":
            add_box(verts, faces, (0.015, 0.0, 0.18), (0.06, 0.02, 0.32))
            add_box(verts, faces, (0.08, 0.0, 0.40), (0.06, 0.02, 0.20))
            add_box(verts, faces, (0.15, 0.0, 0.53), (0.055, 0.02, 0.10))
        else:
            add_box(verts, faces, (0.0, 0.0, 0.29), (0.06, 0.02, 0.52))
            add_box(verts, faces, (0.0, 0.0, 0.57), (0.035, 0.02, 0.10))
    elif shape == "round_shield":
        add_cylinder_y(verts, faces, (0.0, 0.0, 0.0), 0.23, 0.045)
        add_cylinder_y(verts, faces, (0.0, 0.0, 0.0), 0.075, 0.07)
    elif shape == "long_shield":
        add_box(verts, faces, (0.0, 0.0, 0.12), (0.34, 0.055, 0.62))
        add_box(verts, faces, (0.0, -0.04, 0.12), (0.12, 0.04, 0.28))
    elif shape == "spear":
        add_box(verts, faces, (0.0, 0.0, 0.35), (0.032, 0.032, 1.10))
        add_box(verts, faces, (0.0, 0.0, 0.96), (0.075, 0.03, 0.18))
    else:
        add_box(verts, faces, (0.0, 0.0, 0.10), (0.08, 0.08, 0.20))
    return verts, faces


def import_external_equipment(source_glb: Path, desired_local: Matrix, arm: bpy.types.Object, slot: str) -> tuple[bpy.types.Object, int]:
    """Import a static equipment GLB and rigid-bind it to an armature bone."""
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(source_glb))
    new_objects = [obj for obj in bpy.context.scene.objects if obj not in before]
    meshes = [obj for obj in new_objects if obj.type == "MESH"]
    armatures = [obj for obj in new_objects if obj.type == "ARMATURE"]
    if armatures or any(any(mod.type == "ARMATURE" for mod in obj.modifiers) for obj in meshes):
        for obj in new_objects:
            bpy.data.objects.remove(obj, do_unlink=True)
        raise RuntimeError("装备源 GLB 必须是静态网格，不能内嵌骨架/蒙皮")
    if not meshes:
        for obj in new_objects:
            bpy.data.objects.remove(obj, do_unlink=True)
        raise RuntimeError(f"装备源 GLB 不含网格: {source_glb}")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    world_matrix = obj.matrix_world.copy()
    # Bake world + calibrated socket/grip correction into armature-local vertices;
    # UVs and material slots stay on the joined mesh.
    for vertex in obj.data.vertices:
        vertex.co = desired_local @ (world_matrix @ vertex.co)
    obj.data.update()
    obj.parent = arm
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.matrix_local = Matrix.Identity(4)
    obj.matrix_world = arm.matrix_world.copy()
    for extra in [candidate for candidate in new_objects if candidate != obj and candidate.name in bpy.data.objects]:
        bpy.data.objects.remove(extra, do_unlink=True)
    if not obj.data.materials:
        obj.data.materials.append(make_material(str(source_glb.stem), None))
    return obj, len(obj.data.vertices)


def make_material(name: str, rgba: list | None) -> bpy.types.Material:
    mat = bpy.data.materials.new(f"WAS_Equip_{name}")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
    if bsdf and isinstance(rgba, list) and len(rgba) >= 3:
        bsdf.inputs["Base Color"].default_value = (float(rgba[0]), float(rgba[1]), float(rgba[2]), float(rgba[3]) if len(rgba) > 3 else 1.0)
        bsdf.inputs["Metallic"].default_value = 0.65
        bsdf.inputs["Roughness"].default_value = 0.32
    return mat


def evaluated_world_coords(obj: bpy.types.Object) -> list[Vector]:
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    return [ev.matrix_world @ v.co for v in ev.data.vertices]


def follow_check(arm: bpy.types.Object, obj: bpy.types.Object, bone_name: str) -> float:
    old_action = arm.animation_data.action if arm.animation_data else None
    old_slot = getattr(arm.animation_data, "action_slot", None) if arm.animation_data else None
    saved_modes = {pb.name: pb.rotation_mode for pb in arm.pose.bones}
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    rest = evaluated_world_coords(obj)
    pb = arm.pose.bones.get(bone_name)
    if pb is None:
        max_disp = 0.0
    else:
        saved_mode = pb.rotation_mode
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (math.radians(25.0), 0.0, 0.0)
        bpy.context.view_layer.update()
        posed = evaluated_world_coords(obj)
        max_disp = max(((a - b).length for a, b in zip(rest, posed)), default=0.0)
        pb.rotation_euler = (0, 0, 0)
        pb.rotation_mode = saved_mode
        bpy.context.view_layer.update()
    for candidate in arm.pose.bones:
        if candidate.name in saved_modes:
            candidate.rotation_mode = saved_modes[candidate.name]
    if arm.animation_data:
        arm.animation_data.action = old_action
        try:
            if old_slot is not None:
                arm.animation_data.action_slot = old_slot
        except Exception:  # noqa: BLE001
            pass
    bpy.context.view_layer.update()
    return max_disp


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict = {"ok": False, "tool": "blender_apply_equipment", "blender_version": bpy.app.version_string}
    try:
        input_glb = Path(cfg["input_glb"]).resolve()
        output_glb = Path(cfg["output_glb"]).resolve()
        output_glb.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        source_blend = Path(cfg["source_blend"]).resolve() if cfg.get("source_blend") else None
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(input_glb))
        scene = bpy.context.scene
        arm = choose_armature()
        if arm.animation_data is None:
            arm.animation_data_create()
        old_action = arm.animation_data.action
        old_slot = getattr(arm.animation_data, "action_slot", None)
        # Remove previously exported WAS equipment objects by stable name/property.
        for obj in list(scene.objects):
            if obj.type == "MESH" and (str(obj.get("was_equipment_slot", "")) or obj.name.startswith("WAS_Equip_")):
                bpy.data.objects.remove(obj, do_unlink=True)
        arm.animation_data.action = None
        for pb in arm.pose.bones:
            pb.location = (0, 0, 0)
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.rotation_euler = (0, 0, 0)
            pb.scale = (1, 1, 1)
        bpy.context.view_layer.update()
        built: list[dict] = []
        for item in cfg.get("items") or []:
            slot = str(item.get("slot") or "")
            socket = item.get("socket") or {}
            bone_name = str(socket.get("bone") or "")
            bone = arm.data.bones.get(bone_name)
            if bone is None:
                raise RuntimeError(f"挂点 {slot} 需要骨骼 {bone_name}，当前模型缺失")
            equip_id = str(item.get("equipment_id") or "")
            shape = str(item.get("mesh_shape") or "sword")
            definition = item.get("definition") or {}
            if not definition.get("grip_calibrated") or not isinstance(definition.get("grip_transform"), dict):
                raise RuntimeError(f"装备 {equip_id} 握持点未校准")
            socket_matrix = transform_matrix(socket.get("local_transform"))
            correction_matrix = transform_matrix(item.get("correction"))
            grip_matrix = transform_matrix(definition.get("grip_transform"))
            # armature-local item transform = bone rest × socket × assembly × grip^-1
            desired_local = bone.matrix_local @ socket_matrix @ correction_matrix @ grip_matrix.inverted()
            mesh_name = f"WAS_Equip_{slot.replace('.', '_')}_{equip_id.split('.')[-1]}"
            source_glb = item.get("source_glb")
            if source_glb:
                obj, vertex_count = import_external_equipment(Path(str(source_glb)).resolve(), desired_local, arm, slot)
                obj.name = mesh_name
                obj.data.name = mesh_name + "_mesh"
            else:
                verts, faces = shape_geometry(shape)
                transformed = [tuple(desired_local @ Vector(v)) for v in verts]
                mesh = bpy.data.meshes.new(mesh_name + "_mesh")
                mesh.from_pydata(transformed, [], faces)
                mesh.update()
                obj = bpy.data.objects.new(mesh_name, mesh)
                scene.collection.objects.link(obj)
                # Store vertices in armature object space and match armature world transform.
                obj.parent = arm
                obj.matrix_parent_inverse = Matrix.Identity(4)
                obj.matrix_local = Matrix.Identity(4)
                obj.matrix_world = arm.matrix_world.copy()
                mat = make_material(equip_id.split(".")[-1], definition.get("material_color"))
                mesh.materials.append(mat)
                vertex_count = len(mesh.vertices)
            vg = obj.vertex_groups.new(name=bone_name)
            vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
            mod = obj.modifiers.new("WAS_EquipArmature", "ARMATURE")
            mod.object = arm
            extra_matrix = correction_matrix @ grip_matrix.inverted()
            obj["was_equipment_slot"] = slot
            obj["was_equipment_id"] = equip_id
            obj["was_grip_calibrated"] = True
            # Persist the calibrated local offset so action baking can keep
            # this item fixed to the hand and later align it to a sheath socket.
            obj["was_equipment_extra_matrix"] = [
                float(extra_matrix[row][column])
                for row in range(4)
                for column in range(4)
            ]
            bpy.context.view_layer.update()
            disp = follow_check(arm, obj, bone_name)
            if disp <= 0.005:
                raise RuntimeError(f"装备 {equip_id} 未随骨骼 {bone_name} 运动（位移 {disp:.6f}）")
            built.append({
                "slot": slot,
                "equipment_id": equip_id,
                "name": definition.get("name", equip_id),
                "equipment_type": definition.get("equipment_type"),
                "bone": bone_name,
                "mesh_object": obj.name,
                "vertices": vertex_count,
                "source_glb": source_glb,
                "follow_displacement": round(disp, 6),
                "correction": item.get("correction") or {},
                "socket_id": socket.get("id"),
            })
        if not built and not bool(cfg.get("allow_empty")):
            raise RuntimeError("没有可装配的装备")
        if arm.animation_data:
            arm.animation_data.action = old_action
            try:
                if old_slot is not None:
                    arm.animation_data.action_slot = old_slot
            except Exception:  # noqa: BLE001
                pass
        scene.frame_set(0)
        bpy.context.view_layer.update()
        if source_blend:
            try:
                bpy.ops.file.pack_all()
            except Exception:  # noqa: BLE001
                pass
            bpy.ops.wm.save_as_mainfile(filepath=str(source_blend), check_existing=False)
        bpy.ops.export_scene.gltf(
            filepath=str(output_glb),
            export_format="GLB",
            export_skins=True,
            export_animations=True,
            export_animation_mode="ACTIONS",
            export_nla_strips=True,
            export_texcoords=True,
            export_normals=True,
            export_materials="EXPORT",
            export_extras=True,
        )
        report.update({
            "ok": True,
            "input_glb": str(input_glb),
            "output_glb": str(output_glb),
            "source_blend": str(source_blend) if source_blend else None,
            "armature": arm.name,
            "items": built,
            "follow_checks_passed": all(i["follow_displacement"] > 0.005 for i in built),
        })
    except Exception as exc:  # noqa: BLE001
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-4000:]})
        print("WAS_BLENDER_EQUIP_ERROR", str(exc), flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_BLENDER_EQUIP_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
