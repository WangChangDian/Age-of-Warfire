#!/usr/bin/env python3
"""Deterministic project-original PBR texture synthesis for the Warfire Style Kit.

The module intentionally depends only on NumPy and the Python standard library so it
can run inside Blender's bundled Python (which has NumPy) as well as on the
workstation's system Python. It writes straight PNG files without Pillow.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
import zlib
from pathlib import Path
from typing import Any

import numpy as np

TEXTURE_SCHEMA_VERSION = "m1b-r4a-style-kit-textures-v2"
TEXTURE_SIZE = 1024

# Every entry is an original material recipe authored for this project. Colors are sRGB
# stops; synthesis converts them to normalized float arrays only for deterministic mixing.
TEXTURE_SPECS: dict[str, dict[str, Any]] = {
    "skin": {
        "display_name": "Egypt warm sun-weathered skin",
        "base": "#A86443",
        "dark": "#82482F",
        "light": "#C47E56",
        "accent": "#9B523B",
        "roughness": 0.60,
        "metallic": 0.0,
        "pattern": "skin_pores",
        "rough_var": 0.10,
        "normal_strength": 4.0,
        "seams": False,
    },
    "skin_shadow": {
        "display_name": "Egypt skin crevice shadow",
        "base": "#7D442D",
        "dark": "#62331F",
        "light": "#975739",
        "accent": "#703923",
        "roughness": 0.68,
        "metallic": 0.0,
        "pattern": "skin_pores",
        "rough_var": 0.09,
        "normal_strength": 3.4,
        "seams": False,
    },
    "linen": {
        "display_name": "Unbleached Nile linen",
        "base": "#D7C6A1",
        "dark": "#BBA67E",
        "light": "#EEE0BE",
        "accent": "#C9B48B",
        "roughness": 0.88,
        "metallic": 0.0,
        "pattern": "linen_weave",
        "rough_var": 0.08,
        "normal_strength": 7.0,
        "seams": True,
    },
    "linen_light": {
        "display_name": "Bleached linen light",
        "base": "#E8DDBF",
        "dark": "#CFC19E",
        "light": "#F5ECD5",
        "accent": "#DDD0AE",
        "roughness": 0.91,
        "metallic": 0.0,
        "pattern": "linen_weave",
        "rough_var": 0.07,
        "normal_strength": 6.2,
        "seams": True,
    },
    "linen_dark": {
        "display_name": "Linen shadow / coarse weave",
        "base": "#A99A7B",
        "dark": "#87785E",
        "light": "#C1B393",
        "accent": "#9A896C",
        "roughness": 0.90,
        "metallic": 0.0,
        "pattern": "linen_weave_coarse",
        "rough_var": 0.08,
        "normal_strength": 8.0,
        "seams": True,
    },
    "team_cloth": {
        "display_name": "Team-color-dyeable neutral linen",
        "base": "#D6D0C3",
        "dark": "#B6AF9E",
        "light": "#ECE7DB",
        "accent": "#C7BFB0",
        "roughness": 0.90,
        "metallic": 0.0,
        "pattern": "team_weave",
        "rough_var": 0.07,
        "normal_strength": 6.4,
        "seams": True,
    },
    "headcloth": {
        "display_name": "Egypt stripe-dyed headcloth (Age I)",
        "base": "#D9C9A5",
        "dark": "#1C425B",
        "light": "#EADBB8",
        "accent": "#234D68",
        "roughness": 0.86,
        "metallic": 0.0,
        "pattern": "headcloth_stripes",
        "rough_var": 0.08,
        "normal_strength": 6.5,
        "seams": True,
    },
    "lapis": {
        "display_name": "Lapis blue bead / dyed stone",
        "base": "#214D6B",
        "dark": "#16364F",
        "light": "#3A6E8F",
        "accent": "#B89A53",
        "roughness": 0.62,
        "metallic": 0.12,
        "pattern": "lapis_flecks",
        "rough_var": 0.09,
        "normal_strength": 4.5,
        "seams": True,
    },
    "lapis_dark": {
        "display_name": "Deep lapis shadow bead",
        "base": "#15374F",
        "dark": "#0D2538",
        "light": "#24516F",
        "accent": "#8EA4A0",
        "roughness": 0.68,
        "metallic": 0.08,
        "pattern": "lapis_flecks",
        "rough_var": 0.08,
        "normal_strength": 3.8,
        "seams": True,
    },
    "terracotta": {
        "display_name": "Egypt red-ochre terracotta",
        "base": "#994B35",
        "dark": "#763626",
        "light": "#B76749",
        "accent": "#A85A40",
        "roughness": 0.80,
        "metallic": 0.0,
        "pattern": "clay_grain",
        "rough_var": 0.09,
        "normal_strength": 6.0,
        "seams": True,
    },
    "sandstone_gold": {
        "display_name": "Warm sandstone-gold metalwork",
        "base": "#C29650",
        "dark": "#92713B",
        "light": "#E4C37A",
        "accent": "#D3AC63",
        "roughness": 0.45,
        "metallic": 0.28,
        "pattern": "hammered_gold",
        "rough_var": 0.08,
        "normal_strength": 4.0,
        "seams": True,
    },
    "gold": {
        "display_name": "Egyptian gold foil / electrum",
        "base": "#D6A63C",
        "dark": "#A87B25",
        "light": "#F2D47E",
        "accent": "#E2BC5A",
        "roughness": 0.28,
        "metallic": 0.84,
        "pattern": "hammered_gold",
        "rough_var": 0.06,
        "normal_strength": 3.2,
        "seams": True,
    },
    "bronze": {
        "display_name": "Aged Egyptian bronze",
        "base": "#9E7339",
        "dark": "#654A27",
        "light": "#C4964D",
        "accent": "#60705A",
        "roughness": 0.36,
        "metallic": 0.72,
        "pattern": "bronze_patina",
        "rough_var": 0.10,
        "normal_strength": 5.0,
        "seams": True,
    },
    "wood": {
        "display_name": "Palm wood grain",
        "base": "#60412B",
        "dark": "#3E281B",
        "light": "#8E6540",
        "accent": "#735033",
        "roughness": 0.84,
        "metallic": 0.0,
        "pattern": "palm_wood",
        "rough_var": 0.09,
        "normal_strength": 7.5,
        "seams": True,
    },
    "wood_dark": {
        "display_name": "Dark palm wood / carbonized binding",
        "base": "#432D1E",
        "dark": "#2B1C13",
        "light": "#684B33",
        "accent": "#513824",
        "roughness": 0.87,
        "metallic": 0.0,
        "pattern": "palm_wood",
        "rough_var": 0.08,
        "normal_strength": 7.0,
        "seams": True,
    },
    "leather": {
        "display_name": "Sandals and lashings leather",
        "base": "#4E3526",
        "dark": "#302117",
        "light": "#75553C",
        "accent": "#5C3F2B",
        "roughness": 0.86,
        "metallic": 0.0,
        "pattern": "leather_grain",
        "rough_var": 0.08,
        "normal_strength": 6.0,
        "seams": True,
    },
    "basket_weave": {
        "display_name": "Woven reed basket fibre",
        "base": "#A78550",
        "dark": "#72532E",
        "light": "#D0AF6D",
        "accent": "#B59056",
        "roughness": 0.90,
        "metallic": 0.0,
        "pattern": "basket_weave",
        "rough_var": 0.08,
        "normal_strength": 12.0,
        "seams": True,
    },
    "rope": {
        "display_name": "Twisted palm-fibre rope",
        "base": "#B08A55",
        "dark": "#73552F",
        "light": "#D1B37A",
        "accent": "#9C7947",
        "roughness": 0.92,
        "metallic": 0.0,
        "pattern": "rope_twist",
        "rough_var": 0.07,
        "normal_strength": 11.0,
        "seams": True,
    },
    "eye_white": {
        "display_name": "Eye sclera (warm ivory)",
        "base": "#DDD2B9",
        "dark": "#B9AB91",
        "light": "#F2E8D4",
        "accent": "#C8BDA5",
        "roughness": 0.30,
        "metallic": 0.0,
        "pattern": "eye_ivory",
        "rough_var": 0.04,
        "normal_strength": 1.5,
        "seams": False,
    },
    "iris": {
        "display_name": "Dark brown iris",
        "base": "#3A2518",
        "dark": "#1C100A",
        "light": "#694728",
        "accent": "#52331E",
        "roughness": 0.24,
        "metallic": 0.0,
        "pattern": "iris_radial",
        "rough_var": 0.04,
        "normal_strength": 2.0,
        "seams": False,
    },
    "eye_dark": {
        "display_name": "Kohl / pupil / brow dark pigment",
        "base": "#1B120E",
        "dark": "#0B0705",
        "light": "#30231B",
        "accent": "#231712",
        "roughness": 0.48,
        "metallic": 0.0,
        "pattern": "pigment_grain",
        "rough_var": 0.05,
        "normal_strength": 2.0,
        "seams": False,
    },
    "mouth": {
        "display_name": "Muted lip ochre",
        "base": "#703B31",
        "dark": "#51261F",
        "light": "#8F5144",
        "accent": "#7B4337",
        "roughness": 0.56,
        "metallic": 0.0,
        "pattern": "lip_grain",
        "rough_var": 0.05,
        "normal_strength": 2.0,
        "seams": False,
    },
}


def _hex_rgb(value: str) -> np.ndarray:
    text = value.strip().lstrip("#")
    return np.array([int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)


def _mix(a: np.ndarray, b: np.ndarray, t: np.ndarray | float) -> np.ndarray:
    t = np.asarray(t, dtype=np.float32)
    if t.ndim == 2 and a.ndim == 3:
        t = t[:, :, None]
    elif t.ndim == 2 and a.ndim == 1 and b.ndim == 1:
        tt = t[:, :, None]
        return a[None, None, :] * (1.0 - tt) + b[None, None, :] * tt
    elif t.ndim == 4 and a.ndim == 1 and b.ndim == 1:
        pass
    return a * (1.0 - t) + b * t


def _smooth(t: np.ndarray) -> np.ndarray:
    return t * t * (3.0 - 2.0 * t)


def _value_noise(size: int, cells_y: int, cells_x: int, seed: int) -> np.ndarray:
    """Periodic bilinear value noise with independently configurable X/Y cells."""
    rng = np.random.default_rng(seed & 0xFFFFFFFF)
    grid = rng.random((max(1, cells_y), max(1, cells_x)), dtype=np.float32)
    ys = np.arange(size, dtype=np.float32) * (cells_y / float(size))
    xs = np.arange(size, dtype=np.float32) * (cells_x / float(size))
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    fy = _smooth(ys - y0)
    fx = _smooth(xs - x0)
    y0 %= cells_y
    x0 %= cells_x
    y1 = (y0 + 1) % cells_y
    x1 = (x0 + 1) % cells_x
    v00 = grid[y0[:, None], x0[None, :]]
    v10 = grid[y0[:, None], x1[None, :]]
    v01 = grid[y1[:, None], x0[None, :]]
    v11 = grid[y1[:, None], x1[None, :]]
    top = v00 * (1.0 - fx[None, :]) + v10 * fx[None, :]
    bot = v01 * (1.0 - fx[None, :]) + v11 * fx[None, :]
    return (top * (1.0 - fy[:, None]) + bot * fy[:, None]).astype(np.float32)


def _fbm(size: int, cells_y: int, cells_x: int, seed: int, octaves: int = 4, gain: float = 0.5) -> np.ndarray:
    out = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    for idx in range(octaves):
        cy = cells_y * (2**idx)
        cx = cells_x * (2**idx)
        out += _value_noise(size, cy, cx, seed + idx * 7919) * amp
        norm += amp
        amp *= gain
    return np.clip(out / max(norm, 1e-6), 0.0, 1.0)


def _box_blur_periodic(arr: np.ndarray, passes: int = 1) -> np.ndarray:
    out = arr.astype(np.float32)
    for _ in range(passes):
        out = (
            out
            + np.roll(out, 1, 0)
            + np.roll(out, -1, 0)
            + np.roll(out, 1, 1)
            + np.roll(out, -1, 1)
        ) / 5.0
    return out


def _normal_map(height: np.ndarray, strength: float) -> np.ndarray:
    gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * strength
    gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * strength
    nz = np.ones_like(height)
    inv_len = 1.0 / np.sqrt(gx * gx + gy * gy + nz * nz)
    out = np.stack([-gx * inv_len, -gy * inv_len, nz * inv_len], axis=-1)
    return np.clip(out * 0.5 + 0.5, 0.0, 1.0)


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)


def write_png_rgb(path: Path, arr: np.ndarray) -> None:
    """Write an 8-bit RGB PNG from a (H, W, 3) array in [0, 1]."""
    data = np.clip(np.rint(arr * 255.0), 0, 255).astype(np.uint8)
    height, width, channels = data.shape
    if channels != 3:
        raise ValueError("write_png_rgb expects HxWx3")
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(data[y].tobytes())
    png = bytearray(b"\x89PNG\r\n\x1a\n")
    png.extend(_png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)))
    png.extend(_png_chunk(b"IDAT", zlib.compress(bytes(raw), level=6)))
    png.extend(_png_chunk(b"IEND", b""))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(png))


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pattern_fields(pattern: str, size: int, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (color_mix, height, micro_detail) arrays for a named material recipe."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    low = _fbm(size, 4, 4, seed, octaves=4)
    mid = _fbm(size, 14, 14, seed + 101, octaves=3)
    fine = _fbm(size, 56, 56, seed + 211, octaves=2)
    height = np.full((size, size), 0.5, dtype=np.float32)

    if pattern in ("skin_pores", "pigment_grain", "lip_grain", "eye_ivory"):
        pores = _fbm(size, 140, 140, seed + 311, octaves=2)
        height = 0.48 + (mid - 0.5) * 0.28 + (pores - 0.5) * 0.26
        tone = np.clip(0.5 + (low - 0.5) * 0.70 + (mid - 0.5) * 0.22, 0.0, 1.0)
        micro = pores
    elif pattern in ("linen_weave", "linen_weave_coarse", "team_weave"):
        threads = 112 if pattern != "linen_weave_coarse" else 72
        warp = np.sin(x * math.tau * threads) * 0.5 + 0.5
        weft = np.sin(y * math.tau * threads * 0.95) * 0.5 + 0.5
        slub = _fbm(size, 14, 2, seed + 401, octaves=2) * 0.22 + _fbm(size, 2, 14, seed + 431, octaves=2) * 0.18
        weave = np.clip(0.5 + (warp - 0.5) * 0.25 + (weft - 0.5) * 0.25 + (slub - 0.5) * 0.50, 0.0, 1.0)
        height = 0.25 + weave * 0.55 + (fine - 0.5) * 0.08
        tone = np.clip(0.50 + (low - 0.5) * 0.28 + (weave - 0.5) * 0.42, 0.0, 1.0)
        micro = weave
    elif pattern == "headcloth_stripes":
        threads = 112
        warp = np.sin(x * math.tau * threads) * 0.5 + 0.5
        weft = np.sin(y * math.tau * threads) * 0.5 + 0.5
        # Horizontal blue bands with gently irregular hand-dyed edges; periodic in Y.
        wave = (_fbm(size, 4, 6, seed + 501, octaves=3) - 0.5) * 0.035
        band = np.sin((y + wave) * math.tau * 6.0)
        stripe = _smooth(np.clip((band + 0.10) / 0.30, 0.0, 1.0))
        weave = 0.5 + (warp - 0.5) * 0.25 + (weft - 0.5) * 0.25
        height = 0.25 + weave * 0.55 + (fine - 0.5) * 0.08
        # The third return channel is reused as a stripe mask via micro detail.
        return np.clip(stripe * 0.92 + (low - 0.5) * 0.10, 0.0, 1.0), height, weave
    elif pattern == "lapis_flecks":
        n1 = _fbm(size, 26, 26, seed + 601, octaves=3)
        n2 = _fbm(size, 110, 110, seed + 631, octaves=2)
        fleck = np.clip((n2 - 0.76) * 8.5 + (n1 - 0.62) * 2.2, 0.0, 1.0)
        height = 0.44 + (mid - 0.5) * 0.25 + fleck * 0.20
        tone = np.clip(0.46 + (low - 0.5) * 0.36 + fleck * 0.35, 0.0, 1.0)
        micro = fleck
    elif pattern in ("clay_grain", "hammered_gold", "bronze_patina"):
        pits = _box_blur_periodic(_fbm(size, 70, 70, seed + 701, octaves=2), 2)
        height = 0.48 + (mid - 0.5) * 0.36 - np.clip(pits - 0.62, 0.0, 1.0) * 0.90
        if pattern == "bronze_patina":
            patina = np.clip((low - 0.55) * 1.8 + (fine - 0.55) * 0.9, 0.0, 1.0)
            tone = np.clip(0.52 + (mid - 0.5) * 0.34 + (fine - 0.5) * 0.10, 0.0, 1.0)
            micro = patina
        elif pattern == "hammered_gold":
            hammer = np.sin(x * math.tau * 18.0 + low * 2.2) * np.sin(y * math.tau * 18.0 + mid * 1.8)
            height = 0.48 + (mid - 0.5) * 0.22 + hammer * 0.10
            tone = np.clip(0.52 + (low - 0.5) * 0.26 + hammer * 0.12, 0.0, 1.0)
            micro = np.clip(hammer * 0.5 + 0.5, 0.0, 1.0)
        else:
            tone = np.clip(0.50 + (low - 0.5) * 0.40 + (fine - 0.5) * 0.12, 0.0, 1.0)
            micro = pits
    elif pattern == "palm_wood":
        warped = x * 5.0 + (low - 0.5) * 0.75 + (mid - 0.5) * 0.22
        grain = np.sin((y * 3.0 + warped) * math.tau * 4.0) * 0.5 + 0.5
        knot = np.clip((1.0 - np.sqrt((x - 0.64) ** 2 * 5.0 + (y - 0.31) ** 2 * 8.0)) * 4.0, 0.0, 1.0)
        height = 0.42 + grain * 0.28 + (fine - 0.5) * 0.12 - knot * 0.16
        tone = np.clip(0.46 + (grain - 0.5) * 0.55 + (low - 0.5) * 0.25 - knot * 0.25, 0.0, 1.0)
        micro = grain
    elif pattern == "leather_grain":
        crease = _fbm(size, 36, 36, seed + 801, octaves=3)
        crease = np.abs(crease - 0.5) * 2.0
        pores = _fbm(size, 96, 96, seed + 831, octaves=2)
        height = 0.46 - crease * 0.22 + (pores - 0.5) * 0.20
        tone = np.clip(0.48 + (low - 0.5) * 0.30 + (1.0 - crease) * 0.18, 0.0, 1.0)
        micro = crease
    elif pattern == "basket_weave":
        warp = np.sin(x * math.tau * 16.0 + np.sin(y * math.tau * 8.0) * 0.8) * 0.5 + 0.5
        weft = np.sin(y * math.tau * 35.0 + np.sin(x * math.tau * 16.0) * 0.6) * 0.5 + 0.5
        over_under = ((np.floor(x * 16.0) + np.floor(y * 35.0)) % 2.0)
        weave = np.where(over_under > 0.5, warp, weft)
        height = 0.20 + weave * 0.66 + (fine - 0.5) * 0.08
        tone = np.clip(0.42 + weave * 0.42 + (low - 0.5) * 0.15, 0.0, 1.0)
        micro = weave
    elif pattern == "rope_twist":
        braid = np.sin((x * 15.0 + y * 26.0) * math.tau) * 0.5 + 0.5
        braid2 = np.sin((x * 15.0 - y * 26.0) * math.tau) * 0.5 + 0.5
        weave = np.clip(braid * 0.60 + braid2 * 0.40, 0.0, 1.0)
        height = 0.18 + weave * 0.68 + (fine - 0.5) * 0.10
        tone = np.clip(0.42 + weave * 0.42 + (low - 0.5) * 0.12, 0.0, 1.0)
        micro = weave
    elif pattern == "iris_radial":
        radial = np.sin(np.sqrt((x - 0.5) ** 2 + (y - 0.5) ** 2) * math.tau * 26.0) * 0.5 + 0.5
        height = 0.46 + (radial - 0.5) * 0.24 + (fine - 0.5) * 0.08
        tone = np.clip(0.46 + (radial - 0.5) * 0.28 + (low - 0.5) * 0.20, 0.0, 1.0)
        micro = radial
    else:
        height = 0.46 + (mid - 0.5) * 0.30 + (fine - 0.5) * 0.12
        tone = np.clip(0.50 + (low - 0.5) * 0.45 + (mid - 0.5) * 0.20, 0.0, 1.0)
        micro = fine

    return np.clip(tone, 0.0, 1.0), np.clip(height, 0.0, 1.0), np.clip(micro, 0.0, 1.0)


def _synthesize_material(key: str, spec: dict[str, Any], size: int) -> dict[str, np.ndarray]:
    seed = int.from_bytes(hashlib.sha256(f"warfire-m1b-r4a:{key}".encode("utf-8")).digest()[:8], "big")
    base = _hex_rgb(spec["base"])
    dark = _hex_rgb(spec["dark"])
    light = _hex_rgb(spec["light"])
    accent = _hex_rgb(spec["accent"])
    tone, height, micro = _pattern_fields(spec["pattern"], size, seed)
    rgb = np.empty((size, size, 3), dtype=np.float32)
    if spec["pattern"] == "headcloth_stripes":
        # `tone` is the dyed-blue stripe mask; `micro` is the weave factor.
        stripe = np.clip((tone - 0.5) * 1.15 + 0.5, 0.0, 1.0)
        cream = _mix(base, light, np.clip(0.35 + (micro - 0.5) * 0.80, 0.0, 1.0))
        blue = _mix(dark, accent, np.clip(micro, 0.0, 1.0))
        rgb[:] = _mix(cream, blue, stripe)
        # Fine weave shading remains visible on both dyed and undyed yarns.
        shade = 0.84 + micro * 0.28 + (np.clip((0.5 - micro) * 2.0, 0.0, 1.0)) * 0.035
        rgb = np.clip(rgb * shade[:, :, None], 0.0, 1.0)
        height = 0.20 + micro * 0.62 + (height - 0.45) * 0.18
    else:
        low_mask = np.clip((0.5 - tone) * 2.0, 0.0, 1.0)
        high_mask = np.clip((tone - 0.5) * 2.0, 0.0, 1.0)
        rgb[:] = base
        rgb = _mix(rgb, dark, low_mask * 0.72)
        rgb = _mix(rgb, light, high_mask * 0.62)
        accent_mask = np.clip((micro - 0.66) * 2.6, 0.0, 1.0)
        rgb = _mix(rgb, accent, accent_mask * 0.34)
        if spec["pattern"] == "lapis_flecks":
            rgb = _mix(rgb, accent, accent_mask * 0.58)
        if spec["pattern"] == "bronze_patina":
            rgb = _mix(rgb, accent, accent_mask * 0.42)
        rgb = np.clip(rgb, 0.0, 1.0)

    rough = np.clip(spec["roughness"] + (0.5 - tone) * spec["rough_var"] + (micro - 0.5) * 0.05, 0.08, 0.98)
    rough_rgb = np.repeat(rough[:, :, None], 3, axis=2)
    normal = _normal_map(height, float(spec["normal_strength"]))
    cavity = np.clip((_box_blur_periodic(height, 3) - height) * 3.2, 0.0, 0.58)
    ao = np.clip(1.0 - cavity - (1.0 - tone) * 0.055, 0.45, 1.0)
    ao_rgb = np.repeat(ao[:, :, None], 3, axis=2)
    return {"basecolor": rgb, "roughness": rough_rgb, "normal": normal, "ao": ao_rgb}


def _texture_rel(key: str, map_name: str) -> str:
    return f"textures/{key}_{map_name}.png"


def generate_texture_library(render_dir: Path, size: int = TEXTURE_SIZE, force: bool = False) -> dict[str, Any]:
    """Generate and write the complete original Style Kit texture library.

    Returns a JSON-serializable manifest including every file path, pixel size, byte size,
    and SHA-256. Existing valid output is reused for iterative renders unless `force` is true.
    """
    render_dir = Path(render_dir).resolve()
    texture_dir = render_dir / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = texture_dir / "texture_manifest.json"
    if manifest_path.is_file() and not force:
        try:
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
            if existing.get("schema_version") == TEXTURE_SCHEMA_VERSION and int(existing.get("texture_size_px", 0)) == int(size):
                all_present = True
                for entry in existing.get("materials", {}).values():
                    for map_name in ("basecolor", "roughness", "normal", "ao"):
                        rel = entry.get(map_name, {}).get("path")
                        if not rel or not (render_dir / rel).is_file():
                            all_present = False
                            break
                    if not all_present:
                        break
                if all_present:
                    return existing
        except (OSError, ValueError, TypeError):
            pass

    materials: dict[str, Any] = {}
    for key, spec in TEXTURE_SPECS.items():
        maps = _synthesize_material(key, spec, size)
        entry: dict[str, Any] = {
            "display_name": spec["display_name"],
            "pattern": spec["pattern"],
            "palette_srgb": {k: spec[k] for k in ("base", "dark", "light", "accent")},
            "roughness_base": spec["roughness"],
            "metallic": spec["metallic"],
            "normal_strength": spec["normal_strength"],
            "image_texture_node_count": 4,
            "uv_map": "UVMap",
            "maps": {},
        }
        for map_name in ("basecolor", "roughness", "normal", "ao"):
            rel = _texture_rel(key, map_name)
            path = render_dir / rel
            write_png_rgb(path, maps[map_name])
            entry[map_name] = {
                "path": rel,
                "sha256": _hash_file(path),
                "bytes": path.stat().st_size,
                "size_px": [size, size],
                "colorspace": "sRGB" if map_name == "basecolor" else "Non-Color",
            }
            entry["maps"][map_name] = rel
        materials[key] = entry

    payload: dict[str, Any] = {
        "schema_version": TEXTURE_SCHEMA_VERSION,
        "generated_by": "tools/art_pipeline/style_kit/textures.py",
        "generator": "deterministic project-original procedural PBR synthesis",
        "texture_size_px": int(size),
        "maps_per_material": ["basecolor", "roughness", "normal", "ao"],
        "original_work": True,
        "external_pixels_used": False,
        "ai_generated_images_used": False,
        "reference_images_sampled": False,
        "materials": materials,
    }
    manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload
