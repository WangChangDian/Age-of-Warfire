#!/usr/bin/env python3
"""Generate original procedural vector-art sources, PNG atlas and manifests.

Requires `rsvg-convert` (librsvg) to rasterize the SVG atlas. All artwork is
original vector geometry created by this script; no external images are used.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART_DIR = ROOT / "game/godot/assets/art"
SOURCE_DIR = ART_DIR / "source"
EXPORT_DIR = ART_DIR / "export"
SVG_NAME = "temperate_terrain_resources.svg"
PNG_NAME = "temperate_terrain_resources.png"
ATLAS_ID = "temperate_terrain_resources"
ATLAS_W = 1024
ATLAS_H = 768
CELL = 128
PROFILE_VERSION = "temperate_v1"


def _diamond(fill: str, stroke: str = "#273220", stroke_width: float = 2.0, extra: str = "") -> str:
    return (
        f'<polygon points="64,2 126,32 64,62 2,32" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="{stroke_width}" stroke-opacity="0.32" stroke-linejoin="round" {extra}/>'
    )


def _grass_tile(style: str, low: bool = False) -> str:
    fill = "url(#grassLow)" if low else "url(#grassGrad)"
    parts = [_diamond(fill, "#263322", 2.2)]
    if low:
        parts.append('<polygon points="64,8 113,32 64,56 15,32" fill="#5b6e40" opacity=".22"/>')
        parts.append('<path d="M18,33 L63,9" stroke="#a7b978" stroke-width="2" opacity=".28"/>')
        return "".join(parts)
    parts.append('<path d="M16,31 L63,8" stroke="#b5c783" stroke-width="3" opacity=".28" stroke-linecap="round"/>')
    parts.append('<path d="M68,58 L115,34" stroke="#172419" stroke-width="4" opacity=".25" stroke-linecap="round"/>')
    if style == "a":
        parts.append('<ellipse cx="42" cy="28" rx="17" ry="7" fill="#475e34" opacity=".55"/>')
        parts.append('<path d="M40 30 q-2 -8 2 -12 M45 30 q1 -7 5 -10 M51 31 q0 -6 4 -8" stroke="#91a85f" stroke-width="2" fill="none" stroke-linecap="round"/>')
        parts.append('<circle cx="82" cy="37" r="3" fill="#d7c478" opacity=".8"/>')
    elif style == "b":
        parts.append('<ellipse cx="80" cy="29" rx="18" ry="7" fill="#50683a" opacity=".48"/>')
        parts.append('<path d="M26 37 q4 -7 10 -3 M35 39 q2 -8 7 -10" stroke="#99af67" stroke-width="2" fill="none" stroke-linecap="round"/>')
        parts.append('<circle cx="46" cy="24" r="2.5" fill="#e2cf86" opacity=".75"/>')
    else:
        parts.append('<ellipse cx="64" cy="40" rx="22" ry="7" fill="#3e5631" opacity=".45"/>')
        parts.append('<path d="M57 37 q-3 -8 0 -12 M64 38 q0 -9 4 -13 M72 37 q3 -7 6 -8" stroke="#a2b871" stroke-width="2" fill="none" stroke-linecap="round"/>')
    parts.append('<path d="M13,40 q12 8 23 12 M88,12 q12 6 25 20" stroke="#c4d095" stroke-width="1.3" opacity=".25" fill="none"/>')
    return "".join(parts)


def _transition_tile() -> str:
    parts = [_diamond("url(#grassGrad)", "#283421", 2.2)]
    parts.append('<path d="M19,32 Q38,17 58,22 Q83,28 109,32 Q84,46 62,45 Q38,43 19,32 Z" fill="#7b6548" opacity=".82"/>')
    parts.append('<path d="M31,30 Q46,23 58,27 Q76,31 93,32 Q72,39 53,37 Q39,35 31,30 Z" fill="#9b8060" opacity=".7"/>')
    parts.append('<path d="M27,43 q6 -4 12 -1 M77,16 q6 -3 11 0" stroke="#9cb06b" stroke-width="2" opacity=".6" fill="none" stroke-linecap="round"/>')
    parts.append('<circle cx="80" cy="40" r="2.2" fill="#574735" opacity=".7"/><circle cx="47" cy="21" r="1.7" fill="#5d4a35" opacity=".7"/>')
    return "".join(parts)


def _road_tile(low: bool = False) -> str:
    fill = "url(#roadLow)" if low else "url(#roadGrad)"
    parts = [_diamond(fill, "#352e25", 2.2)]
    if not low:
        parts.append('<path d="M8,34 Q32,24 49,28 Q68,33 85,34 Q106,36 121,31" stroke="#c0a77d" stroke-width="4" opacity=".35" fill="none"/>')
        parts.append('<path d="M17,38 Q39,34 57,36 M72,27 Q94,25 113,27" stroke="#3e3429" stroke-width="2.3" opacity=".5" fill="none"/>')
        parts.append('<ellipse cx="38" cy="35" rx="4" ry="2" fill="#6c5b45"/><ellipse cx="88" cy="37" rx="5" ry="2.2" fill="#6c5b45"/>')
        parts.append('<circle cx="55" cy="23" r="2" fill="#d0b78a" opacity=".55"/><circle cx="104" cy="30" r="1.8" fill="#d0b78a" opacity=".5"/>')
    else:
        parts.append('<path d="M17,35 Q64,23 112,34" stroke="#c4aa7d" stroke-width="3" opacity=".25" fill="none"/>')
    return "".join(parts)


def _rock_tile() -> str:
    parts = [_diamond("url(#rockGrad)", "#262a25", 2.2)]
    parts.append('<polygon points="23,36 39,19 68,14 94,26 108,36 86,50 58,53 35,47" fill="#67675f" opacity=".85"/>')
    parts.append('<polygon points="39,19 68,14 77,30 50,35 31,31" fill="#939286" opacity=".52"/>')
    parts.append('<polygon points="68,14 94,26 86,40 77,30" fill="#4e504b" opacity=".58"/>')
    parts.append('<polygon points="31,31 50,35 43,48 25,41" fill="#5a5b54" opacity=".72"/>')
    parts.append('<path d="M48,35 L58,44 L82,40 M67,15 L78,30" stroke="#272b27" stroke-width="1.8" opacity=".75" fill="none"/>')
    return "".join(parts)


def _water_tile() -> str:
    parts = [_diamond("url(#waterGrad)", "#1d3940", 2.4)]
    parts.append('<polygon points="14,32 64,8 114,32 64,56" fill="#4d8385" opacity=".24"/>')
    parts.append('<path d="M18,33 Q31,27 44,33 T71,33 T99,33 T111,32" stroke="#a9d6d0" stroke-width="2" opacity=".55" fill="none"/>')
    parts.append('<path d="M30,42 Q44,37 58,42 T85,42 M39,23 Q49,19 59,23" stroke="#84bdc0" stroke-width="1.6" opacity=".45" fill="none"/>')
    parts.append('<circle cx="77" cy="37" r="2" fill="#d4efdf" opacity=".6"/><circle cx="39" cy="30" r="1.4" fill="#cce9df" opacity=".5"/>')
    return "".join(parts)


def _shore_tile() -> str:
    parts = ['<polygon points="64,5 122,32 64,59 6,32" fill="none" stroke="#b5a275" stroke-width="6" opacity=".78"/>']
    parts.append('<polygon points="64,11 112,32 64,53 16,32" fill="none" stroke="#d1c08d" stroke-width="2" opacity=".75"/>')
    parts.append('<path d="M20,36 q12 6 23 9 M86,12 q11 5 20 13 M33,23 q10 -7 20 -10" stroke="#71885d" stroke-width="3" opacity=".6" fill="none" stroke-linecap="round"/>')
    parts.append('<circle cx="96" cy="41" r="2.4" fill="#8c8775" opacity=".9"/><circle cx="34" cy="43" r="1.8" fill="#8c8775" opacity=".85"/>')
    return "".join(parts)


def _tree(low: bool = False, depleted: bool = False) -> str:
    p: list[str] = []
    if low and not depleted:
        p.append('<ellipse cx="64" cy="112" rx="32" ry="10" fill="#071008" opacity=".34"/>')
        p.append('<rect x="59" y="72" width="10" height="39" rx="4" fill="#53341f"/>')
        p.append('<polygon points="64,17 98,55 84,57 105,79 86,79 96,96 33,96 43,77 24,77 44,55 31,55" fill="#315136" stroke="#1c3022" stroke-width="2"/>')
        p.append('<polygon points="64,17 91,48 75,48 89,66 61,72 52,53 42,55" fill="#557647" opacity=".72"/>')
        return "".join(p)
    if depleted:
        p.append('<ellipse cx="62" cy="112" rx="36" ry="11" fill="#071008" opacity=".32"/>')
        p.append('<path d="M51,92 L49,111 Q62,117 75,111 L72,92 Z" fill="#5b3b23" stroke="#2d1c11" stroke-width="2"/>')
        p.append('<ellipse cx="62" cy="92" rx="12" ry="5" fill="#a0784e" stroke="#2d1c11" stroke-width="1.5"/>')
        p.append('<path d="M52,92 Q63,86 72,92 M58,94 Q62,98 67,94" stroke="#c79968" stroke-width="1.4" fill="none" opacity=".8"/>')
        p.append('<path d="M76,103 L101,96 L106,104 L80,111 Z" fill="#6b4528" stroke="#2d1c11" stroke-width="1.7"/>')
        p.append('<ellipse cx="101" cy="100" rx="5" ry="7" fill="#9a7045" stroke="#2d1c11" stroke-width="1.5"/>')
        p.append('<path d="M35,108 q8 -12 14 -6 M87,112 q5 -8 11 -5" stroke="#788750" stroke-width="2" fill="none" stroke-linecap="round"/>')
        return "".join(p)
    p.append('<ellipse cx="64" cy="111" rx="38" ry="12" fill="#061008" opacity=".36"/>')
    p.append('<path d="M57,76 Q54,94 55,110 L73,110 Q75,95 71,76 Z" fill="url(#woodGrad)" stroke="#2a1b10" stroke-width="2"/>')
    p.append('<path d="M61,79 L60,107" stroke="#b28659" stroke-width="2.2" opacity=".55"/>')
    p.append('<path d="M63,82 L46,58 M65,80 L80,54" stroke="#4c2f19" stroke-width="5" stroke-linecap="round"/>')
    canopy = [
        ("cx=\"64\" cy=\"48\" rx=\"36\" ry=\"33\"", "#2d4b31"),
        ("cx=\"47\" cy=\"55\" rx=\"25\" ry=\"23\"", "#365a36"),
        ("cx=\"83\" cy=\"53\" rx=\"26\" ry=\"25\"", "#223d2b"),
        ("cx=\"63\" cy=\"35\" rx=\"27\" ry=\"22\"", "#4b6d42"),
        ("cx=\"52\" cy=\"36\" rx=\"17\" ry=\"16\"", "#668854"),
        ("cx=\"75\" cy=\"29\" rx=\"15\" ry=\"13\"", "#58794a"),
    ]
    for attrs, fill in canopy:
        p.append(f'<ellipse {attrs} fill="{fill}" stroke="#1a2d20" stroke-width="1.6"/>')
    p.append('<path d="M30,54 q4 -12 14 -18 M47,28 q11 -7 24 -3 M82,36 q12 6 15 17" stroke="#98b377" stroke-width="2.3" opacity=".46" fill="none" stroke-linecap="round"/>')
    p.append('<path d="M58,105 q7 5 14 0 M60,94 q5 3 10 0" stroke="#d1a676" stroke-width="1.6" opacity=".5" fill="none"/>')
    p.append('<path d="M76,104 L98,99 L101,106 L79,111 Z" fill="#6f492b" stroke="#2d1c11" stroke-width="1.6"/>')
    p.append('<ellipse cx="99" cy="102" rx="4.5" ry="6.5" fill="#a4794c" stroke="#2d1c11" stroke-width="1.4"/>')
    p.append('<path d="M35,109 q5 -10 11 -4 M87,113 q4 -7 9 -3" stroke="#7d8d55" stroke-width="2" fill="none" stroke-linecap="round"/>')
    return "".join(p)


def _food_bush(depleted: bool = False) -> str:
    p: list[str] = ['<ellipse cx="64" cy="108" rx="39" ry="11" fill="#061008" opacity=".32"/>']
    if depleted:
        for x, y, rx, ry in [(45, 87, 20, 12), (70, 83, 24, 15), (88, 93, 17, 10)]:
            p.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="#5e5c3f" stroke="#302f24" stroke-width="1.7"/>')
        p.append('<path d="M37,89 L58,96 M74,79 L96,96 M53,104 L72,99" stroke="#3a3325" stroke-width="2.4" stroke-linecap="round"/>')
        p.append('<path d="M45,90 q12 -8 24 -2 M69,94 q9 -7 17 -2" stroke="#9b875d" stroke-width="2" opacity=".65" fill="none"/>')
        return "".join(p)
    p.append('<path d="M36,99 Q28,79 46,67 Q58,53 76,61 Q96,61 103,82 Q112,101 92,105 Q66,114 36,99 Z" fill="#35583a" stroke="#1c3223" stroke-width="2"/>')
    p.append('<path d="M42,87 Q53,65 71,66 Q87,64 96,83 Q77,78 64,93 Q51,87 42,87 Z" fill="#507a49" opacity=".78"/>')
    for x, y in [(47, 82), (62, 72), (78, 76), (89, 89), (58, 94), (74, 96), (42, 96)]:
        p.append(f'<circle cx="{x}" cy="{y}" r="5.5" fill="#b83a2e" stroke="#5c1915" stroke-width="1.4"/>')
        p.append(f'<circle cx="{x-1.6}" cy="{y-1.8}" r="1.5" fill="#f08d68" opacity=".75"/>')
    p.append('<path d="M38,91 q10 -14 23 -19 M62,66 q10 -4 19 2" stroke="#9cc57a" stroke-width="2" opacity=".5" fill="none" stroke-linecap="round"/>')
    p.append('<path d="M52,108 q10 -7 20 -2" stroke="#7c8d55" stroke-width="2" fill="none"/>')
    return "".join(p)


def _gold_mine(low: bool = False, depleted: bool = False) -> str:
    p: list[str] = ['<ellipse cx="64" cy="111" rx="45" ry="12" fill="#061008" opacity=".35"/>']
    if low:
        p.append('<polygon points="26,102 40,62 66,42 91,58 108,100 83,112 48,113" fill="#565952" stroke="#252824" stroke-width="2.4"/>')
        if not depleted:
            p.append('<polygon points="53,60 68,51 76,70 63,82 51,75" fill="#d5a83f"/><polygon points="82,76 93,83 90,100 77,96" fill="#b5852e"/>')
        return "".join(p)
    p.append('<polygon points="20,102 38,68 57,54 76,62 91,49 111,89 97,112 55,117 32,111" fill="#5c5e57" stroke="#252824" stroke-width="2.2"/>')
    p.append('<polygon points="38,68 57,54 70,73 54,88 32,88" fill="#86877d" opacity=".75"/>')
    p.append('<polygon points="91,49 111,89 94,98 80,72 76,62" fill="#454943" opacity=".76"/>')
    p.append('<polygon points="32,91 55,88 66,105 45,113 26,104" fill="#6d6f66" opacity=".72"/>')
    if depleted:
        p.append('<path d="M47,70 L58,78 L75,68 M70,92 L86,84 M38,100 L55,105" stroke="#30342f" stroke-width="2" fill="none" opacity=".8"/>')
        p.append('<circle cx="64" cy="86" r="2.5" fill="#8e7a52" opacity=".45"/>')
    else:
        for pts in ["50,65 63,58 69,73 58,82 47,77", "78,75 89,72 94,87 82,94 74,87", "39,95 51,90 57,104 44,108", "86,100 97,94 103,105 91,111"]:
            p.append(f'<polygon points="{pts}" fill="#d7aa42" stroke="#654a1d" stroke-width="1.5"/>')
            p.append(f'<polygon points="{pts}" fill="#f4d374" opacity=".32" transform="translate(-2 -2) scale(.55)"/>')
        p.append('<path d="M38,72 L57,58 M82,63 L99,84" stroke="#d0b270" stroke-width="2" opacity=".55"/>')
    return "".join(p)


def _natural_rock(large: bool = False) -> str:
    p: list[str] = ['<ellipse cx="64" cy="111" rx="40" ry="10" fill="#061008" opacity=".32"/>']
    if large:
        p.append('<polygon points="17,105 36,62 62,38 87,52 113,103 88,117 42,118" fill="#5b5e57" stroke="#252925" stroke-width="2.2"/>')
        p.append('<polygon points="36,62 62,38 73,62 56,79 31,80" fill="#8a8b81" opacity=".72"/>')
        p.append('<polygon points="87,52 113,103 92,108 72,72" fill="#444945" opacity=".78"/>')
        p.append('<path d="M55,78 L68,94 L91,90" stroke="#292e2a" stroke-width="2" fill="none"/>')
    else:
        p.append('<ellipse cx="65" cy="102" rx="39" ry="20" fill="#585b54" stroke="#252925" stroke-width="2"/>')
        p.append('<ellipse cx="54" cy="91" rx="25" ry="15" fill="#81827a" opacity=".68"/>')
        p.append('<ellipse cx="83" cy="105" rx="21" ry="12" fill="#444944" opacity=".78"/>')
        p.append('<path d="M42,99 Q55,92 67,99 M72,90 Q82,86 91,92" stroke="#adb0a4" stroke-width="1.8" opacity=".45" fill="none"/>')
    for x, y, r in [(29, 108, 7), (96, 113, 5), (82, 116, 4)]:
        p.append(f'<ellipse cx="{x}" cy="{y}" rx="{r}" ry="{r*0.55}" fill="#64675f" stroke="#2c302c" stroke-width="1.4"/>')
    return "".join(p)


def _gather_spark() -> str:
    p = ['<circle cx="48" cy="32" r="24" fill="none" stroke="#f4d26f" stroke-width="3" opacity=".85"/>']
    p.append('<circle cx="48" cy="32" r="16" fill="none" stroke="#fff2b2" stroke-width="1.6" opacity=".62"/>')
    for cx, cy, r in [(48, 7, 3.2), (70, 20, 2.3), (78, 39, 2), (27, 17, 2.2), (19, 39, 1.8)]:
        p.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#ffe38a" opacity=".9"/>')
    p.append('<path d="M48 19 L51 29 L61 32 L51 35 L48 45 L45 35 L35 32 L45 29 Z" fill="#ffe58c" opacity=".9"/>')
    return "".join(p)


def _decor_tuft() -> str:
    return (
        '<ellipse cx="48" cy="55" rx="23" ry="6" fill="#0b160c" opacity=".2"/>'
        '<path d="M34 54 Q31 40 37 29 M46 54 Q45 35 50 22 M57 54 Q60 39 66 30 '
        'M42 54 Q40 43 43 35 M54 54 Q56 43 60 37" stroke="#8ea65e" stroke-width="3" '
        'fill="none" stroke-linecap="round"/>'
        '<circle cx="37" cy="25" r="2.2" fill="#d3bd78"/><circle cx="51" cy="19" r="2" fill="#d3bd78"/>'
    )


def _decor_pebbles() -> str:
    return (
        '<ellipse cx="48" cy="50" rx="37" ry="9" fill="#0b160c" opacity=".2"/>'
        '<ellipse cx="34" cy="42" rx="13" ry="8" fill="#77786f" stroke="#353831" stroke-width="1.5"/>'
        '<ellipse cx="60" cy="45" rx="16" ry="9" fill="#656860" stroke="#353831" stroke-width="1.5"/>'
        '<ellipse cx="48" cy="51" rx="9" ry="5" fill="#8a8a80"/>'
        '<path d="M28 39 Q34 35 41 38 M54 41 Q61 38 68 42" stroke="#b0b0a3" stroke-width="1.3" opacity=".55" fill="none"/>'
    )


def _decor_flowers() -> str:
    p: list[str] = ['<path d="M26 55 Q30 42 34 34 M47 56 Q48 41 50 28 M68 55 Q72 42 76 36" stroke="#6c8d4e" stroke-width="2.2" fill="none" stroke-linecap="round"/>']
    for x, y, c in [(34, 31, "#e6c86c"), (50, 25, "#e8dda8"), (76, 33, "#d99272")]:
        for dx, dy in [(-4, 0), (4, 0), (0, -4), (0, 4)]:
            p.append(f'<ellipse cx="{x+dx}" cy="{y+dy}" rx="3.2" ry="2.5" fill="{c}"/>')
        p.append(f'<circle cx="{x}" cy="{y}" r="2.2" fill="#7a5324"/>')
    return "".join(p)


def _manifest_asset(asset_id: str, kind: str, col: int, row: int, w: int, h: int, x_off: int, y_off: int, anchor: list[float], **extra: object) -> dict:
    record: dict[str, object] = {
        "asset_id": asset_id,
        "source_group_id": asset_id,
        "kind": kind,
        "frame": {"atlas_id": ATLAS_ID, "x": col * CELL + x_off, "y": row * CELL + y_off, "w": w, "h": h},
        "render_anchor": anchor,
        "ground_anchor_px": [round(w * anchor[0]), round(h * anchor[1])],
        "display_scale": 1.0,
        "source_file": f"res://assets/art/source/{SVG_NAME}",
        "source_type": "project_original_procedural_vector",
        "author": "Age of Warfire project",
        "license_id": "project_original_procedural_vector",
        "hash_scope": "atlas_png",
        "lod": {tier: asset_id for tier in ("low", "medium", "high")},
    }
    record.update(extra)
    return record


def build_svg() -> tuple[str, list[dict]]:
    assets: list[dict] = []
    groups: list[str] = []
    def add_group(asset_id: str, col: int, row: int, w: int, h: int, x_off: int, y_off: int, body: str, anchor: list[float], **extra: object) -> None:
        assets.append(_manifest_asset(asset_id, str(extra.pop("kind", "terrain")), col, row, w, h, x_off, y_off, anchor, **extra))
        x = col * CELL + x_off
        y = row * CELL + y_off
        groups.append(f'<g id="{asset_id}" transform="translate({x},{y})">{body}</g>')

    terrain_anchor = [0.5, 0.5]
    for col, (aid, st) in enumerate([("terrain.grass.a", "a"), ("terrain.grass.b", "b"), ("terrain.grass.c", "c")]):
        add_group(aid, col, 0, 128, 64, 0, 32, _grass_tile(st), terrain_anchor, kind="terrain", terrain_role="grass", display_scale=0.25)
    add_group("terrain.transition.dirt", 3, 0, 128, 64, 0, 32, _transition_tile(), terrain_anchor, kind="terrain", terrain_role="transition", display_scale=0.25)
    add_group("terrain.road", 4, 0, 128, 64, 0, 32, _road_tile(), terrain_anchor, kind="terrain", terrain_role="road", display_scale=0.25)
    add_group("terrain.rock", 5, 0, 128, 64, 0, 32, _rock_tile(), terrain_anchor, kind="terrain", terrain_role="rock", display_scale=0.25)
    add_group("terrain.water.shallow", 6, 0, 128, 64, 0, 32, _water_tile(), terrain_anchor, kind="terrain", terrain_role="water", display_scale=0.25)
    add_group("terrain.shore", 7, 0, 128, 64, 0, 32, _shore_tile(), terrain_anchor, kind="terrain", terrain_role="shore", display_scale=0.25)

    res_anchor = [0.5, 0.88]
    add_group("resource.wood.tree", 0, 1, 128, 128, 0, 0, _tree(False, False), res_anchor, kind="resource", display_scale=0.64, content_tags=["tag.resource.wood"], render_state="normal", depleted_asset_id="resource.wood.tree.depleted")
    add_group("resource.food.bush", 1, 1, 128, 128, 0, 0, _food_bush(False), res_anchor, kind="resource", display_scale=0.56, content_tags=["tag.resource.food"], render_state="normal", depleted_asset_id="resource.food.bush.depleted")
    add_group("resource.gold.mine", 2, 1, 128, 128, 0, 0, _gold_mine(False, False), res_anchor, kind="resource", display_scale=0.68, content_tags=["tag.resource.gold"], render_state="normal", depleted_asset_id="resource.gold.mine.depleted")
    add_group("natural.rock", 3, 1, 128, 128, 0, 0, _natural_rock(False), [0.5, 0.86], kind="natural", display_scale=0.58, content_tags=["tag.natural.rock"], render_state="normal")
    add_group("resource.wood.tree.depleted", 4, 1, 128, 128, 0, 0, _tree(False, True), res_anchor, kind="resource", display_scale=0.64, content_tags=["tag.resource.wood"], render_state="depleted")
    add_group("resource.food.bush.depleted", 5, 1, 128, 128, 0, 0, _food_bush(True), res_anchor, kind="resource", display_scale=0.56, content_tags=["tag.resource.food"], render_state="depleted")
    add_group("resource.gold.mine.depleted", 6, 1, 128, 128, 0, 0, _gold_mine(False, True), res_anchor, kind="resource", display_scale=0.68, content_tags=["tag.resource.gold"], render_state="depleted")
    add_group("resource.gather.spark", 7, 1, 96, 64, 16, 32, _gather_spark(), [0.5, 0.5], kind="fx", render_state="active")

    add_group("terrain.grass.low", 0, 2, 128, 64, 0, 32, _grass_tile("a", True), terrain_anchor, kind="terrain", terrain_role="grass", render_state="low", display_scale=0.25)
    add_group("terrain.road.low", 1, 2, 128, 64, 0, 32, _road_tile(True), terrain_anchor, kind="terrain", terrain_role="road", render_state="low", display_scale=0.25)
    add_group("resource.wood.tree.low", 2, 2, 128, 128, 0, 0, _tree(True, False), res_anchor, kind="resource", display_scale=0.64, content_tags=["tag.resource.wood"], render_state="low")
    add_group("resource.gold.mine.low", 3, 2, 128, 128, 0, 0, _gold_mine(True, False), res_anchor, kind="resource", display_scale=0.68, content_tags=["tag.resource.gold"], render_state="low")
    add_group("decor.grass.tuft", 4, 2, 96, 64, 16, 32, _decor_tuft(), [0.5, 0.86], kind="decor")
    add_group("decor.pebbles", 5, 2, 96, 64, 16, 32, _decor_pebbles(), [0.5, 0.8], kind="decor")
    add_group("decor.flowers", 6, 2, 96, 64, 16, 32, _decor_flowers(), [0.5, 0.86], kind="decor")
    add_group("natural.rock.large", 7, 2, 128, 128, 0, 0, _natural_rock(True), [0.5, 0.88], kind="natural", display_scale=0.72, render_state="large")

    # LOD mappings: low uses simplified frames where available; medium/high share full frames.
    by_id = {a["asset_id"]: a for a in assets}
    for aid, low_id in {
        "terrain.grass.a": "terrain.grass.low",
        "terrain.grass.b": "terrain.grass.low",
        "terrain.grass.c": "terrain.grass.low",
        "terrain.road": "terrain.road.low",
        "resource.wood.tree": "resource.wood.tree.low",
        "resource.gold.mine": "resource.gold.mine.low",
    }.items():
        if aid in by_id and low_id in by_id:
            by_id[aid]["lod"] = {"low": low_id, "medium": aid, "high": aid}
    for asset in assets:
        if asset["asset_id"] in ("resource.wood.tree.low", "resource.gold.mine.low", "terrain.grass.low", "terrain.road.low"):
            asset["lod"] = {"low": asset["asset_id"], "medium": asset["asset_id"], "high": asset["asset_id"]}

    defs = """
    <defs>
      <linearGradient id="grassGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#758850"/><stop offset=".52" stop-color="#52683d"/><stop offset="1" stop-color="#344b2f"/></linearGradient>
      <linearGradient id="grassLow" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#687d49"/><stop offset="1" stop-color="#3b5232"/></linearGradient>
      <linearGradient id="roadGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a58c64"/><stop offset=".55" stop-color="#766245"/><stop offset="1" stop-color="#4d4030"/></linearGradient>
      <linearGradient id="roadLow" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8e7957"/><stop offset="1" stop-color="#554735"/></linearGradient>
      <linearGradient id="rockGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#85847a"/><stop offset=".55" stop-color="#5a5c55"/><stop offset="1" stop-color="#343832"/></linearGradient>
      <linearGradient id="waterGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6da0a0"/><stop offset=".5" stop-color="#407478"/><stop offset="1" stop-color="#244b57"/></linearGradient>
      <linearGradient id="woodGrad" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#8a5e37"/><stop offset=".5" stop-color="#5d3c21"/><stop offset="1" stop-color="#342114"/></linearGradient>
    </defs>
    """
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{ATLAS_W}" height="{ATLAS_H}" viewBox="0 0 {ATLAS_W} {ATLAS_H}">'
        f'{defs}<rect width="{ATLAS_W}" height="{ATLAS_H}" fill="#000000" fill-opacity="0"/>'
        + "".join(groups)
        + "</svg>"
    )
    return svg, assets


def main() -> int:
    if shutil.which("rsvg-convert") is None:
        raise SystemExit("ART GENERATION FAILED: rsvg-convert is required")
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    svg, assets = build_svg()
    svg_path = SOURCE_DIR / SVG_NAME
    png_path = EXPORT_DIR / PNG_NAME
    svg_path.write_text(svg, encoding="utf-8")
    subprocess.run(["rsvg-convert", "--width", str(ATLAS_W), "--height", str(ATLAS_H), "-o", str(png_path), str(svg_path)], check=True)
    atlas_sha = hashlib.sha256(png_path.read_bytes()).hexdigest()
    source_sha = hashlib.sha256(svg_path.read_bytes()).hexdigest()
    for asset in assets:
        asset["sha256"] = atlas_sha
        asset["source_sha256"] = source_sha
    manifest = {
        "schema_version": 1,
        "art_profile_version": PROFILE_VERSION,
        "source_type": "project_original_procedural_vector",
        "author": "Age of Warfire project",
        "generator": "tools/generate_art_assets.py",
        "generator_dependency": "rsvg-convert",
        "license_manifest": "res://assets/art/ART_LICENSES.json",
        "atlases": [{
            "atlas_id": ATLAS_ID,
            "file": f"res://assets/art/export/{PNG_NAME}",
            "source_file": f"res://assets/art/source/{SVG_NAME}",
            "size": [ATLAS_W, ATLAS_H],
            "sha256": atlas_sha,
            "source_sha256": source_sha,
            "format": "PNG/RGBA8",
        }],
        "assets": assets,
    }
    (ART_DIR / "ART_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    licenses = {
        "schema_version": 1,
        "licenses": [{
            "license_id": "project_original_procedural_vector",
            "source_type": "project_original",
            "author": "Age of Warfire project",
            "commercial_use_allowed": True,
            "attribution_required": False,
            "modification_allowed": True,
            "generator": "tools/generate_art_assets.py",
            "description": "Original procedural vector artwork generated for Age of Warfire; no external images or third-party assets.",
        }],
        "assets": [{
            "asset_id": a["asset_id"],
            "source_file": a["source_file"],
            "atlas_id": ATLAS_ID,
            "source_sha256": source_sha,
            "atlas_sha256": atlas_sha,
            "license_id": "project_original_procedural_vector",
        } for a in assets],
    }
    (ART_DIR / "ART_LICENSES.json").write_text(json.dumps(licenses, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"generated_art_frames={len(assets)} atlas={png_path} size={ATLAS_W}x{ATLAS_H} sha256={atlas_sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
