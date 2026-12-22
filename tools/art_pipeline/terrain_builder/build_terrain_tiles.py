#!/usr/bin/env python3
"""M1B-R3-C procedural terrain generator: seamless topdown masters -> 2:1 isometric 128x64 tiles.

Requires Pillow + NumPy (/usr/bin/python3 on the project workstation). Called by render_p0.py
for `--mode assets --asset terrain`, or directly:

    /usr/bin/python3 tools/art_pipeline/terrain_builder/build_terrain_tiles.py \
        --render-dir ~/.warfire/smoke/m1b-r3-work-20261222

The topdown masters are periodic (integer-frequency sinusoid fields) so every edge wraps
seamlessly.  Each 128x64 diamond samples the topdown master in a 4x4-cell macro layout
(16 variant tiles per base terrain) and connection tiles blend a higher-priority overlay
terrain into masked cell edges with a continuous wavy mask (one-sided blending => the
overlay edge is identical to the neighbouring pure overlay tile).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "p0_egypt_age1.json"
MASTER_NAMES = {"sand": "sand", "grass": "grass", "water": "shallow_water"}
MASTER_KEY = {"sand": "sand", "grass": "grass", "water": "water", "shallow_water": "water"}
TILE_W, TILE_H = 128, 64
MASTER_SIZE = 512


def _sin_field(size: int, terms: list[tuple[int, int, float]], rng: np.random.Generator) -> np.ndarray:
    yy, xx = np.mgrid[0:size, 0:size]
    u = xx / float(size)
    v = yy / float(size)
    field = np.zeros((size, size), dtype=np.float64)
    for kx, ky, amp in terms:
        phase = float(rng.uniform(0.0, math.tau))
        field += amp * np.sin(math.tau * (kx * u + ky * v) + phase)
    lo, hi = float(field.min()), float(field.max())
    if hi - lo < 1e-9:
        return np.full((size, size), 0.5)
    return (field - lo) / (hi - lo)


def _colorize(field: np.ndarray, stops: list[tuple[int, int, int]]) -> np.ndarray:
    positions = np.linspace(0.0, 1.0, len(stops))
    channels = []
    for channel in range(3):
        values = [stop[channel] for stop in stops]
        channels.append(np.interp(field, positions, values))
    return np.stack(channels, axis=-1)


def make_topdown_master(kind: str, size: int = MASTER_SIZE) -> np.ndarray:
    """Create a seamless (periodic) topdown master RGB uint8 image."""
    seed = {"sand": 20261222, "grass": 20261223, "water": 20261224}[kind]
    rng = np.random.default_rng(seed)
    if kind == "sand":
        low = _sin_field(size, [(1, 0, 1.0), (0, 1, 0.85), (1, 1, 0.55), (2, -1, 0.4), (1, -2, 0.3)], rng)
        mid = _sin_field(size, [(3, 2, 1.0), (2, -3, 0.8), (4, 1, 0.6), (5, -2, 0.45)], rng)
        grain = _sin_field(size, [(17, 13, 1.0), (23, -11, 0.8), (29, 17, 0.6), (31, -19, 0.5)], rng)
        field = 0.46 * low + 0.30 * mid + 0.24 * grain
        field = np.clip((field - 0.5) * 0.72 + 0.5, 0.0, 1.0)
        rgb = _colorize(field, [(188, 158, 103), (202, 172, 114), (212, 184, 124), (222, 198, 142)])
        speck = (grain > 0.80).astype(np.float64)
        rgb -= speck[..., None] * 12.0
    elif kind == "grass":
        low = _sin_field(size, [(1, 1, 1.0), (2, 0, 0.8), (0, 2, 0.7), (2, -2, 0.45)], rng)
        mid = _sin_field(size, [(4, 3, 1.0), (3, -4, 0.8), (6, 1, 0.6), (5, 5, 0.45)], rng)
        blades = _sin_field(size, [(9, 31, 1.0), (13, -27, 0.85), (21, 19, 0.6), (29, 11, 0.5), (37, -9, 0.4)], rng)
        field = 0.34 * low + 0.34 * mid + 0.32 * blades
        field = np.clip((field - 0.5) * 0.78 + 0.5, 0.0, 1.0)
        rgb = _colorize(field, [(100, 120, 66), (113, 132, 74), (126, 143, 84), (144, 155, 98), (160, 154, 99)])
        dry = _sin_field(size, [(2, 1, 1.0), (1, -2, 0.7), (3, 2, 0.4)], rng)
        dry_mask = np.clip((dry - 0.68) * 3.2, 0.0, 1.0)
        rgb = rgb * (1.0 - 0.30 * dry_mask[..., None]) + np.array([164, 148, 96]) * (0.30 * dry_mask[..., None])
    elif kind == "water":
        low = _sin_field(size, [(1, 1, 1.0), (1, 2, 0.8), (2, -1, 0.55), (0, 3, 0.4)], rng)
        ripples = _sin_field(size, [(1, 6, 1.0), (2, -9, 0.85), (3, 11, 0.65), (5, -14, 0.5), (4, 17, 0.4)], rng)
        glint = _sin_field(size, [(11, 23, 1.0), (13, -19, 0.8), (17, 29, 0.6)], rng)
        field = 0.36 * low + 0.42 * ripples + 0.22 * glint
        field = np.clip((field - 0.5) * 0.76 + 0.5, 0.0, 1.0)
        rgb = _colorize(field, [(62, 116, 120), (75, 137, 137), (91, 156, 153), (111, 173, 168)])
        sparkle = np.clip((glint - 0.80) * 5.0, 0.0, 1.0)
        rgb += sparkle[..., None] * 18.0
    else:
        raise ValueError(kind)
    return np.clip(rgb, 0.0, 255.0).astype(np.uint8)


def _sample_master(master: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    height, width, _ = master.shape
    fx = (u % 1.0) * width
    fy = (v % 1.0) * height
    x0 = np.floor(fx).astype(np.int64) % width
    y0 = np.floor(fy).astype(np.int64) % height
    x1 = (x0 + 1) % width
    y1 = (y0 + 1) % height
    tx = (fx - np.floor(fx))[..., None]
    ty = (fy - np.floor(fy))[..., None]
    c00 = master[y0, x0].astype(np.float64)
    c10 = master[y0, x1].astype(np.float64)
    c01 = master[y1, x0].astype(np.float64)
    c11 = master[y1, x1].astype(np.float64)
    top = c00 * (1.0 - tx) + c10 * tx
    bottom = c01 * (1.0 - tx) + c11 * tx
    return top * (1.0 - ty) + bottom * ty


def _smoothstep(edge0: float, edge1: float, value: np.ndarray) -> np.ndarray:
    t = np.clip((value - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _tile_geometry() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    xs = np.arange(TILE_W, dtype=np.float64) + 0.5 - TILE_W * 0.5
    ys = np.arange(TILE_H, dtype=np.float64) + 0.5 - TILE_H * 0.5
    dx = xs[None, :]
    dy = ys[:, None]
    di = 0.5 * (dx / 64.0 + dy / 32.0)
    dj = 0.5 * (dy / 32.0 - dx / 64.0)
    diamond = np.abs(dx) / 64.0 + np.abs(dy) / 32.0
    alpha = np.clip((1.030 - diamond) / 0.022, 0.0, 1.0)
    return di, dj, dx, dy, alpha


def _base_uv(di: np.ndarray, dj: np.ndarray, macro: int, pi: int, pj: int) -> tuple[np.ndarray, np.ndarray]:
    u = (pj + dj + 0.5) / float(macro)
    v = (pi + di + 0.5) / float(macro)
    return u, v


def _wave_noise(u: np.ndarray, v: np.ndarray, phase: float) -> np.ndarray:
    # periodic in u/v (integer frequencies) and only used inside the continuous blend mask
    n = 0.5 + 0.5 * (
        0.55 * np.sin(math.tau * (2.0 * u + 1.0 * v) + phase)
        + 0.30 * np.sin(math.tau * (3.0 * u - 2.0 * v) + phase * 1.7)
        + 0.15 * np.sin(math.tau * (5.0 * u + 4.0 * v) + phase * 2.3)
    )
    return np.clip(n, 0.0, 1.0)


def _save_tile(rgb: np.ndarray, alpha: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rgba = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), np.clip(alpha * 255.0, 0, 255).astype(np.uint8)])
    Image.fromarray(rgba).save(path, format="PNG", optimize=False)


def build(render_dir: Path, config_path: Path, master_size: int = MASTER_SIZE) -> int:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    terrain_cfg = config["expected_assets"]["terrain"]
    macro = int(terrain_cfg.get("macro_cells", 4))
    master_dir = render_dir / "raw" / "terrain_topdown"
    tile_dir = render_dir / "raw" / "terrain"
    master_dir.mkdir(parents=True, exist_ok=True)
    tile_dir.mkdir(parents=True, exist_ok=True)

    masters = {
        "sand": make_topdown_master("sand", master_size),
        "grass": make_topdown_master("grass", master_size),
        "water": make_topdown_master("water", master_size),
    }
    for key, arr in masters.items():
        Image.fromarray(arr).save(master_dir / f"{MASTER_NAMES[key]}.png", format="PNG", optimize=False)
        # report seam continuity (wrap-around edge step vs adjacent interior step)
        seam_h = float(np.abs(arr[:, 0, :].astype(float) - arr[:, -1, :].astype(float)).mean())
        inner_h = float(np.abs(arr[:, 1:, :].astype(float) - arr[:, :-1, :].astype(float)).mean())
        seam_v = float(np.abs(arr[0, :, :].astype(float) - arr[-1, :, :].astype(float)).mean())
        inner_v = float(np.abs(arr[1:, :, :].astype(float) - arr[:-1, :, :].astype(float)).mean())
        print(f"[TERRAIN] master={MASTER_NAMES[key]} size={master_size} seam_h={seam_h:.3f} inner_h={inner_h:.3f} seam_v={seam_v:.3f} inner_v={inner_v:.3f}")

    di, dj, dx, dy, alpha = _tile_geometry()
    # Fixed macro phase used by transitions (matches base variant pi=1,pj=1 exactly; other variants differ only in gentle low-frequency phase).
    fixed_u, fixed_v = _base_uv(di, dj, macro, 1, 1)
    color_cache = {key: _sample_master(arr, np.zeros((1, 1)), np.zeros((1, 1))) for key, arr in masters.items()}
    del color_cache

    # base tile names: kind_XX where XX = pi*4 + pj
    base_lookup: dict[str, tuple[str, int]] = {}
    for kind, names in terrain_cfg["base_tiles"].items():
        for idx, name in enumerate(names):
            base_lookup[name] = (kind, idx)

    written = 0
    tile_order = terrain_cfg["tile_order"]
    legacy_keys = set(terrain_cfg.get("legacy_transition_tiles", []))
    triple_key = terrain_cfg.get("triple_junction_tile", "triple_junction_sand_grass_water")
    pair_tiles: dict[str, tuple[str, str, int]] = {}
    for pair_name, pdef in terrain_cfg["connection_pairs"].items():
        for name in pdef["tiles"]:
            mask = int(name.rsplit("_", 1)[1])
            pair_tiles[name] = (pdef["center"], pdef["overlay"], mask)

    for key in tile_order:
        if key in base_lookup:
            kind, variant = base_lookup[key]
            pj = variant % macro
            pi = (variant // macro) % macro
            u, v = _base_uv(di, dj, macro, pi, pj)
            rgb = _sample_master(masters[MASTER_KEY[kind]], u, v)
        elif key in legacy_keys:
            if key == "sand_grass_transition":
                left_key, right_key = "sand", "grass"
            elif key == "sand_water_transition":
                left_key, right_key = "sand", "water"
            else:
                raise ValueError(f"unknown legacy transition tile: {key}")
            left = _sample_master(masters[MASTER_KEY[left_key]], fixed_u, fixed_v)
            right = _sample_master(masters[MASTER_KEY[right_key]], fixed_u, fixed_v)
            screen_x = (np.arange(TILE_W, dtype=np.float64) + 0.5) / float(TILE_W)
            wave = _wave_noise(fixed_u, fixed_v, 1.3)
            factor = np.broadcast_to(screen_x[None, :], (TILE_H, TILE_W))
            t = _smoothstep(0.34, 0.66, factor + (wave - 0.5) * 0.10)
            rgb = left * (1.0 - t[..., None]) + right * t[..., None]
        elif key in pair_tiles:
            center, overlay, mask = pair_tiles[key]
            low = _sample_master(masters[MASTER_KEY[center]], fixed_u, fixed_v)
            high = _sample_master(masters[MASTER_KEY[overlay]], fixed_u, fixed_v)
            edge_width = 0.24
            wave = _wave_noise(fixed_u, fixed_v, 0.7 + 0.19 * mask)
            product = np.ones((TILE_H, TILE_W), dtype=np.float64)
            edges = []
            if mask & 1:
                edges.append(di + 0.5)
            if mask & 2:
                edges.append(dj + 0.5)
            if mask & 4:
                edges.append(0.5 - di)
            if mask & 8:
                edges.append(0.5 - dj)
            for dist in edges:
                # distortion vanishes at the edge (dist=0 -> weight=1) so masked edges match the pure overlay neighbour.
                d_wavy = dist * (0.72 + 0.56 * wave)
                weight = 1.0 - _smoothstep(0.0, edge_width, d_wavy)
                product *= (1.0 - weight)
            total = 1.0 - product
            rgb = low * (1.0 - total[..., None]) + high * total[..., None]
        elif key == triple_key:
            sand = _sample_master(masters["sand"], fixed_u, fixed_v)
            grass = _sample_master(masters["grass"], fixed_u, fixed_v)
            water = _sample_master(masters["water"], fixed_u, fixed_v)
            ang = np.arctan2(dy, dx)  # 3 sectors meeting around the tile centre
            zone = (ang + math.pi) / math.tau  # 0..1
            # smooth triangular partition weights
            w_sand = np.clip(1.0 - np.abs(zone - 0.00) * 4.5, 0.0, 1.0)
            w_grass = np.clip(1.0 - np.abs(zone - 0.34) * 4.5, 0.0, 1.0)
            w_water = np.clip(1.0 - np.abs(zone - 0.68) * 4.5, 0.0, 1.0)
            w_sand = np.where(zone < 0.17, np.clip(1.0 - zone * 7.0, 0.0, 1.0), w_sand)
            w_water = np.where(zone > 0.84, np.clip((zone - 0.84) * 7.0, 0.0, 1.0), w_water)
            total_w = np.maximum(1e-6, w_sand + w_grass + w_water)
            w_sand = w_sand / total_w
            w_grass = w_grass / total_w
            w_water = w_water / total_w
            rgb = sand * w_sand[..., None] + grass * w_grass[..., None] + water * w_water[..., None]
        else:
            raise ValueError(f"unknown terrain tile key: {key}")
        _save_tile(rgb, alpha, tile_dir / f"{key}.png")
        written += 1

    print(f"TERRAIN_BUILD_OK tiles={written} masters=3 tile_size={TILE_W}x{TILE_H} master_size={master_size}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Warfire seamless topdown masters and 2:1 isometric terrain tiles")
    parser.add_argument("--render-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--master-size", type=int, default=MASTER_SIZE)
    args = parser.parse_args()
    return build(args.render_dir.resolve(), args.config.resolve(), args.master_size)


if __name__ == "__main__":
    raise SystemExit(main())
