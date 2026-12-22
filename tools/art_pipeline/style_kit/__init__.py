"""Warfire original procedural Style Kit for M1B-R4 high-fidelity P0 assets.

The kit is text-only source. It produces deterministic, project-original PBR texture
maps (BaseColor, Roughness, Normal, AO) at runtime and provides Blender-side material
helpers. No external, downloaded, AI-generated, or reference-image pixels are used.
"""

from .textures import (
    TEXTURE_SCHEMA_VERSION,
    TEXTURE_SPECS,
    TEXTURE_SIZE,
    generate_texture_library,
)

__all__ = [
    "TEXTURE_SCHEMA_VERSION",
    "TEXTURE_SPECS",
    "TEXTURE_SIZE",
    "generate_texture_library",
]
