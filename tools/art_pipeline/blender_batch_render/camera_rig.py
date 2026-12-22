"""Reusable Blender 5.3.1 camera, lighting and alpha-render helpers for Warfire P0 art."""

from __future__ import annotations

import math
from typing import Iterable

import bpy
from mathutils import Vector

TILE_WIDTH_PX = 128.0
TILE_HEIGHT_PX = 64.0
PX_PER_WORLD_UNIT = 64.0 * math.sqrt(2.0)


def srgb_channel_to_linear(value: float) -> float:
    if value <= 0.04045:
        return value / 12.92
    return ((value + 0.055) / 1.055) ** 2.4


def srgb_to_linear(rgb: Iterable[float]) -> tuple[float, float, float]:
    values = [max(0.0, min(1.0, float(c))) for c in rgb]
    return tuple(srgb_channel_to_linear(v) for v in values)  # type: ignore[return-value]


def hex_to_linear(value: str) -> tuple[float, float, float]:
    text = value.strip().lstrip("#")
    if len(text) != 6:
        raise ValueError(f"expected 6-digit hex color, got {value!r}")
    rgb = [int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return srgb_to_linear(rgb)


def configure_render_scene(
    scene: bpy.types.Scene,
    width: int,
    height: int,
    engine: str = "BLENDER_EEVEE",
    samples: int = 32,
    transparent: bool = True,
) -> None:
    scene.render.engine = engine
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 30
    scene.render.film_transparent = transparent
    scene.render.use_file_extension = True

    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    scene.display_settings.display_device = "sRGB"
    scene.view_settings.view_transform = "AgX"

    if engine == "BLENDER_EEVEE":
        eevee = scene.eevee
        eevee.taa_render_samples = int(samples)
        if hasattr(eevee, "use_shadows"):
            eevee.use_shadows = True
        if hasattr(eevee, "use_raytracing"):
            eevee.use_raytracing = False
    elif engine == "CYCLES":
        scene.cycles.samples = int(samples)
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 2
        scene.cycles.transparent_max_bounces = 8


def camera_target_for_anchor(
    width: int,
    height: int,
    anchor_x: float,
    anchor_y: float,
    tile_width_px: float = TILE_WIDTH_PX,
    tile_height_px: float = TILE_HEIGHT_PX,
) -> Vector:
    """Return the world target whose projected image is the render center, so grid (0,0) lands on anchor.

    Blender world mapping used by the pipeline:
      world_x = grid_j, world_y = grid_i
      screen_x = origin_x + (i - j) * tile_width / 2
      screen_y = origin_y + (i + j) * tile_height / 2  (y down, image space)
    """

    half_w = tile_width_px * 0.5
    half_h = tile_height_px * 0.5
    offset_x_cells = (anchor_x - width * 0.5) / half_w
    offset_y_cells = (anchor_y - height * 0.5) / half_h
    # Solve -target_i + target_j = offset_x_cells and -target_i - target_j = offset_y_cells.
    target_j = (offset_x_cells - offset_y_cells) * 0.5
    target_i = -(offset_x_cells + offset_y_cells) * 0.5
    return Vector((target_j, target_i, 0.0))


def create_standard_camera(
    scene: bpy.types.Scene,
    width: int,
    height: int,
    anchor_x: float,
    anchor_y: float,
    yaw_deg: float = 45.0,
    elevation_deg: float = 30.0,
    distance: float = 24.0,
    name: str = "P0_StandardCamera",
) -> bpy.types.Object:
    cam_data = bpy.data.cameras.new(name)
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.ortho_scale = width / PX_PER_WORLD_UNIT
    cam_data.clip_start = 0.05
    cam_data.clip_end = 100.0
    cam = bpy.data.objects.new(name, cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    target = camera_target_for_anchor(width, height, anchor_x, anchor_y)
    azimuth = math.radians(yaw_deg)
    elevation = math.radians(elevation_deg)
    direction = Vector(
        (
            math.cos(elevation) * math.cos(azimuth),
            math.cos(elevation) * math.sin(azimuth),
            math.sin(elevation),
        )
    )
    cam.location = target + direction * distance
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    return cam


def create_control_orthographic_camera(
    scene: bpy.types.Scene,
    width: int,
    height: int,
    view: str,
    center: Vector | None = None,
    ortho_scale: float | None = None,
    name: str | None = None,
) -> bpy.types.Object:
    """Create a strict orthographic control view: front elevation or plan."""

    if center is None:
        center = Vector((0.0, 0.0, 1.0))
    if ortho_scale is None:
        ortho_scale = max(width, height) / PX_PER_WORLD_UNIT * 1.25
    cam_name = name or f"P0_ControlCamera_{view}"
    cam_data = bpy.data.cameras.new(cam_name)
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.ortho_scale = float(ortho_scale)
    cam_data.clip_start = 0.05
    cam_data.clip_end = 100.0
    cam = bpy.data.objects.new(cam_name, cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    if view == "front":
        # Camera on +Y looking toward -Y: sees the local +Y front elevation.
        cam.location = center + Vector((0.0, 20.0, 0.0))
        cam.rotation_euler = (math.radians(90.0), 0.0, math.radians(180.0))
    elif view == "back":
        cam.location = center + Vector((0.0, -20.0, 0.0))
        cam.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    elif view == "left":
        # Camera on +X looking toward -X: sees the character's local +X (left) side.
        cam.location = center + Vector((20.0, 0.0, 0.0))
        cam.rotation_euler = (math.radians(90.0), 0.0, math.radians(90.0))
    elif view == "right":
        # Camera on -X looking toward +X: sees the character's local -X (right) side.
        cam.location = center + Vector((-20.0, 0.0, 0.0))
        cam.rotation_euler = (math.radians(90.0), 0.0, math.radians(-90.0))
    elif view == "plan":
        cam.location = center + Vector((0.0, 0.0, 20.0))
        cam.rotation_euler = (0.0, 0.0, 0.0)
    else:
        raise ValueError(f"unsupported control view: {view}")
    bpy.context.view_layer.update()
    return cam


def _ensure_world(scene: bpy.types.Scene) -> bpy.types.World:
    world = bpy.data.worlds.get("M1B_NeutralAmbient")
    if world is None:
        world = bpy.data.worlds.new("M1B_NeutralAmbient")
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg is not None:
            bg.inputs["Color"].default_value = (0.20, 0.25, 0.31, 1.0)
            bg.inputs["Strength"].default_value = 0.55
    scene.world = world
    return world


def _add_sun(
    scene: bpy.types.Scene,
    name: str,
    toward_light: Vector,
    color: tuple[float, float, float],
    energy: float,
    angle_deg: float,
) -> bpy.types.Object:
    data = bpy.data.lights.new(name, type="SUN")
    data.color = color
    data.energy = energy
    data.angle = math.radians(angle_deg)
    data.use_shadow = True
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    direction_from_scene = (-toward_light).normalized()
    obj.rotation_euler = direction_from_scene.to_track_quat("-Z", "Y").to_euler()
    return obj


def create_standard_lighting(scene: bpy.types.Scene, camera: bpy.types.Object) -> dict[str, bpy.types.Object]:
    """Create consistent warm upper-left key, cool fill and soft rim lights in camera-relative space."""

    _ensure_world(scene)
    for name in ("M1B_Key_WarmUpperLeft", "M1B_Fill_CoolRight", "M1B_Rim_SoftBack"):
        old = bpy.data.objects.get(name)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)

    rot = camera.matrix_world.to_quaternion()
    right = rot @ Vector((1.0, 0.0, 0.0))
    up = rot @ Vector((0.0, 1.0, 0.0))
    back = rot @ Vector((0.0, 0.0, 1.0))

    # Image-left is -right. Camera back is toward camera so this key reads as front upper-left.
    key_dir = (-right * 0.80 + up * 1.15 + back * 0.75).normalized()
    fill_dir = (right * 0.90 + up * 0.15 + back * 0.65).normalized()
    rim_dir = (-back * 0.85 + up * 0.55 - right * 0.25).normalized()

    key = _add_sun(scene, "M1B_Key_WarmUpperLeft", key_dir, (1.0, 0.83, 0.64), 2.55, 12.0)
    fill = _add_sun(scene, "M1B_Fill_CoolRight", fill_dir, (0.58, 0.76, 1.0), 0.85, 24.0)
    rim = _add_sun(scene, "M1B_Rim_SoftBack", rim_dir, (0.86, 0.91, 1.0), 0.70, 30.0)
    return {"key": key, "fill": fill, "rim": rim}


def clear_scene_objects_except_camera(keep_names: Iterable[str] = ()) -> None:
    keep = set(keep_names)
    for obj in list(bpy.data.objects):
        if obj.name not in keep:
            bpy.data.objects.remove(obj, do_unlink=True)


def remove_all_objects() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def set_standard_render(scene: bpy.types.Scene, filepath: str, engine: str = "BLENDER_EEVEE", samples: int = 32) -> None:
    scene.render.engine = engine
    if engine == "BLENDER_EEVEE":
        scene.eevee.taa_render_samples = samples
    elif engine == "CYCLES":
        scene.cycles.samples = samples
    scene.render.filepath = filepath
