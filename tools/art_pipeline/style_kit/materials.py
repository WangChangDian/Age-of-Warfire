"""Blender-side material factory for the original Warfire Style Kit textures."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import bpy

# Material key -> (Blender display name, metallic override/NULL, emission?)
MATERIAL_NAMES: dict[str, str] = {
    "skin": "Egypt_Skin_Weathered",
    "skin_shadow": "Egypt_Skin_Crease",
    "linen": "Egypt_Linen_Weave",
    "linen_light": "Egypt_Linen_Light",
    "linen_dark": "Egypt_Linen_Shadow",
    "team_cloth": "Egypt_TeamCloth_Dyeable",
    "headcloth": "Egypt_Headcloth_Striped",
    "lapis": "Egypt_Lapis_Blue",
    "lapis_dark": "Egypt_Lapis_Deep",
    "terracotta": "Egypt_Terracotta_Ochre",
    "sandstone_gold": "Egypt_SandstoneGold",
    "gold": "Egypt_Gold",
    "bronze": "Egypt_Bronze_Aged",
    "wood": "Egypt_PalmWood",
    "wood_dark": "Egypt_PalmWood_Dark",
    "leather": "Egypt_Leather_Sandal",
    "basket_weave": "Egypt_Basket_Weave",
    "rope": "Egypt_Rope_PalmFibre",
    "eye_white": "Egypt_Eye_Sclera",
    "iris": "Egypt_Eye_Iris",
    "eye_dark": "Egypt_Eye_Kohl",
    "mouth": "Egypt_Mouth_Lip",
}


def _load_image(path: Path, *, non_color: bool) -> bpy.types.Image:
    image = bpy.data.images.load(str(path), check_existing=True)
    try:
        image.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
    except Exception:
        pass
    return image


def _new_tex_node(nt: bpy.types.NodeTree, image: bpy.types.Image, label: str, location: tuple[float, float]) -> bpy.types.Node:
    node = nt.nodes.new("ShaderNodeTexImage")
    node.name = label
    node.label = label
    node.image = image
    node.interpolation = "Linear"
    node.extension = "REPEAT"
    node.location = location
    return node


def make_textured_material(key: str, texture_entry: dict[str, Any], render_dir: Path) -> bpy.types.Material:
    """Create a Principled material whose BaseColor/Roughness/Normal/AO all read Image Textures."""
    name = MATERIAL_NAMES.get(key, f"Egypt_{key}")
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (700, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (360, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    base_img = _load_image(render_dir / texture_entry["basecolor"]["path"], non_color=False)
    rough_img = _load_image(render_dir / texture_entry["roughness"]["path"], non_color=True)
    normal_img = _load_image(render_dir / texture_entry["normal"]["path"], non_color=True)
    ao_img = _load_image(render_dir / texture_entry["ao"]["path"], non_color=True)

    tex_base = _new_tex_node(nt, base_img, f"{name}_BaseColor_Image", (-700, 260))
    tex_ao = _new_tex_node(nt, ao_img, f"{name}_AO_Image", (-700, 20))
    tex_rough = _new_tex_node(nt, rough_img, f"{name}_Roughness_Image", (-700, -220))
    tex_normal = _new_tex_node(nt, normal_img, f"{name}_Normal_Image", (-700, -460))

    # BaseColor * AO feeds Principled Base Color; otherwise AO would be unused.
    ao_bw = nt.nodes.new("ShaderNodeRGBToBW")
    ao_bw.location = (-380, 20)
    nt.links.new(tex_ao.outputs["Color"], ao_bw.inputs["Color"])
    base_mul = nt.nodes.new("ShaderNodeMixRGB")
    base_mul.name = f"{name}_BaseColorAO_Multiply"
    base_mul.blend_type = "MULTIPLY"
    base_mul.inputs[0].default_value = 1.0
    base_mul.location = (-120, 180)
    nt.links.new(tex_base.outputs["Color"], base_mul.inputs[1])
    nt.links.new(ao_bw.outputs["Val"], base_mul.inputs[2])
    nt.links.new(base_mul.outputs["Color"], bsdf.inputs["Base Color"])

    rough_bw = nt.nodes.new("ShaderNodeRGBToBW")
    rough_bw.location = (-380, -220)
    nt.links.new(tex_rough.outputs["Color"], rough_bw.inputs["Color"])
    nt.links.new(rough_bw.outputs["Val"], bsdf.inputs["Roughness"])

    normal_map = nt.nodes.new("ShaderNodeNormalMap")
    normal_map.name = f"{name}_TangentNormal"
    normal_map.space = "TANGENT"
    normal_map.inputs["Strength"].default_value = 0.85
    normal_map.location = (-120, -420)
    nt.links.new(tex_normal.outputs["Color"], normal_map.inputs["Color"])
    nt.links.new(normal_map.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = float(texture_entry.get("metallic", 0.0))
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = 1.46
    mat.diffuse_color = (0.55, 0.40, 0.28, 1.0)
    mat.roughness = float(texture_entry.get("roughness_base", 0.7))
    mat.metallic = float(texture_entry.get("metallic", 0.0))
    mat["warfire_style_kit_key"] = key
    mat["warfire_texture_node_count"] = 4
    mat["warfire_texture_original"] = True
    return mat


def make_material_library(render_dir: Path, texture_manifest: dict[str, Any]) -> dict[str, bpy.types.Material]:
    mats: dict[str, bpy.types.Material] = {}
    for key, entry in texture_manifest["materials"].items():
        mats[key] = make_textured_material(key, entry, render_dir)
    return mats
