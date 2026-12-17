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
ATLAS_W = 2048
ATLAS_H = 1024
CELL = 128
ATLAS_COLS = ATLAS_W // CELL
ATLAS_ROWS = ATLAS_H // CELL
MAX_ATLAS_FRAMES = ATLAS_COLS * ATLAS_ROWS
PROFILE_VERSION = "temperate_v1"


def _diamond(fill: str, stroke: str = "#273220", stroke_width: float = 2.0, extra: str = "") -> str:
    return (
        f'<polygon points="64,0 128,32 64,64 0,32" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="{stroke_width}" stroke-opacity="0.0" stroke-linejoin="round" {extra}/>'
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



def _building_sprite(kind: str, state: str) -> str:
    p: list[str] = ['<ellipse cx="64" cy="113" rx="45" ry="11" fill="#061008" opacity=".34"/>']
    if state == "constructing":
        p.append('<polygon points="25,111 30,91 63,82 100,91 104,111" fill="#66675f" stroke="#2b2e29" stroke-width="2"/>')
        p.append('<polygon points="34,94 63,85 95,94" fill="none" stroke="#d1c39d" stroke-width="3"/>')
        for x, y, h in [(28, 62, 46), (98, 60, 48), (63, 48, 61), (45, 67, 39), (81, 66, 40)]:
            p.append(f'<rect x="{x}" y="{y}" width="4" height="{h}" fill="#8d673d" stroke="#3b2918" stroke-width="1.2"/>')
        p.append('<path d="M29 76 L63 64 L98 75 M40 92 L63 69 L88 92 M63 47 L63 106" stroke="#b08a59" stroke-width="3" fill="none" stroke-linecap="round"/>')
        p.append('<path d="M74 105 L91 106 L96 111 L74 111 Z" fill="#5a3b22" stroke="#2c1c10" stroke-width="1.4"/>')
        if kind == "main_base":
            p.append('<rect x="42" y="101" width="44" height="10" fill="#73756c" opacity=".75"/><path d="M50 103 h28 M56 108 h20" stroke="#30342f" stroke-width="1.5"/>')
        elif kind == "house":
            p.append('<rect x="41" y="101" width="34" height="10" fill="#8a7a61" opacity=".75"/>')
        elif kind == "tower":
            p.append('<polygon points="53,104 53,81 64,74 75,81 75,104" fill="url(#stoneGrad)" opacity=".72" stroke="#2d322c" stroke-width="1.5"/>')
            p.append('<rect x="58" y="78" width="12" height="10" fill="#30342f" opacity=".65"/>')
        elif kind == "stable":
            p.append('<path d="M22 104 L42 98 M22 109 L42 103" stroke="#9c7646" stroke-width="3" stroke-linecap="round"/><ellipse cx="30" cy="106" rx="10" ry="5" fill="#b9944d" stroke="#5f4725" stroke-width="1.2"/>')
        elif kind == "siege_workshop":
            p.append('<circle cx="35" cy="100" r="10" fill="#6b4c2e" stroke="#2c1e13" stroke-width="1.8"/><path d="M35 91 V109 M26 100 H44 M29 94 L41 106 M41 94 L29 106" stroke="#b18a59" stroke-width="1.5"/><path d="M40 95 L95 85 L97 92 L42 102 Z" fill="#7c5630" stroke="#2f2116" stroke-width="1.3"/>')
        else:
            p.append('<path d="M26 103 L42 94 L47 111 L29 111 Z" fill="#6c4d30" stroke="#302113" stroke-width="1.4"/>')
        return "".join(p)
    if kind == "main_base":
        p.append('<polygon points="20,111 20,79 43,68 64,74 85,68 108,79 108,111" fill="url(#stoneGrad)" stroke="#242a25" stroke-width="2.2"/>')
        p.append('<rect x="45" y="48" width="40" height="61" fill="#8a8a7d" stroke="#262b26" stroke-width="2"/>')
        for x in [24, 38, 86, 100]:
            p.append(f'<rect x="{x}" y="73" width="9" height="8" fill="#85867c" stroke="#2a2f29" stroke-width="1.3"/>')
        for x in [46, 58, 72]:
            p.append(f'<rect x="{x}" y="43" width="10" height="9" fill="#9a9a8c" stroke="#2a2f29" stroke-width="1.2"/>')
        p.append('<polygon points="41,51 65,27 89,51 82,57 48,57" fill="url(#slateGrad)" stroke="#202823" stroke-width="2"/>')
        p.append('<path d="M56,111 L56,92 Q64,82 72,92 L72,111 Z" fill="#4a321e" stroke="#1e160f" stroke-width="1.8"/>')
        p.append('<path d="M60,111 L60,94 M68,111 L68,94" stroke="#a77c4b" stroke-width="1.2" opacity=".65"/>')
        p.append('<rect x="31" y="90" width="10" height="12" fill="#d6b05e" stroke="#3a2c19" stroke-width="1.3"/><rect x="89" y="90" width="10" height="12" fill="#d6b05e" stroke="#3a2c19" stroke-width="1.3"/>')
        p.append('<path d="M66,31 L66,11 M66,11 L86,17 L66,24" stroke="#352a1d" stroke-width="2" fill="#8e9e9b"/>')
        p.append('<circle cx="64" cy="72" r="5" fill="#b88949" stroke="#4a301c" stroke-width="1.3"/>')
        if state == "damaged":
            p.append('<polygon points="68,34 84,50 77,58 64,48 58,52 54,44" fill="#1b211d" opacity=".72"/>')
            p.append('<path d="M31 79 L43 86 L37 96 L53 101 M82 72 L74 84 L90 94 M60 61 L55 72 L64 78" stroke="#29241f" stroke-width="2.2" fill="none"/>')
            p.append('<circle cx="93" cy="108" r="5" fill="#77786f"/><circle cx="101" cy="110" r="3.5" fill="#64675f"/>')
        return "".join(p)
    if kind == "house":
        p.append('<rect x="30" y="79" width="68" height="32" fill="#a39378" stroke="#332a20" stroke-width="2"/>')
        p.append('<path d="M20 82 L64 43 L108 82 L98 88 L64 59 L30 88 Z" fill="url(#roofGrad)" stroke="#2b2118" stroke-width="2"/>')
        p.append('<path d="M31 79 L31 111 M97 79 L97 111 M31 91 L97 91 M51 79 L51 111 M78 79 L78 111" stroke="#5d4229" stroke-width="2.3" fill="none"/>')
        p.append('<rect x="82" y="52" width="10" height="28" fill="#6f675b" stroke="#2d2c28" stroke-width="1.7"/>')
        p.append('<rect x="58" y="91" width="14" height="20" fill="#5a3b22" stroke="#2b1c11" stroke-width="1.7"/>')
        p.append('<rect x="39" y="88" width="11" height="11" fill="#d9b768" stroke="#3c2d19" stroke-width="1.3"/><rect x="79" y="88" width="11" height="11" fill="#d9b768" stroke="#3c2d19" stroke-width="1.3"/>')
        if state == "damaged":
            p.append('<polygon points="57,47 70,58 63,70 53,66 47,77 40,71" fill="#1c211d" opacity=".7"/>')
            p.append('<path d="M35 85 L46 94 L40 100 M82 83 L75 95 L88 101 M61 99 L68 106" stroke="#27211c" stroke-width="2" fill="none"/>')
            p.append('<circle cx="96" cy="109" r="4" fill="#77786f"/><circle cx="24" cy="110" r="3" fill="#66685f"/>')
        return "".join(p)
    if kind == "tower":
        p.append('<polygon points="40,111 43,90 85,90 88,111" fill="url(#stoneGrad)" stroke="#242a25" stroke-width="2.1"/>')
        p.append('<polygon points="48,94 48,51 64,40 80,51 80,94" fill="url(#stoneGrad)" stroke="#242a25" stroke-width="2"/>')
        p.append('<path d="M48 66 H80 M48 81 H80 M56 51 V40 M72 51 V40" stroke="#4a5149" stroke-width="1.2" opacity=".6"/>')
        p.append('<polygon points="43,53 64,40 85,53 80,59 48,59" fill="url(#slateGrad)" stroke="#202823" stroke-width="1.9"/>')
        for x in [45, 59, 73]:
            p.append(f'<rect x="{x}" y="39" width="10" height="10" fill="#909389" stroke="#2a2f29" stroke-width="1.2"/>')
        p.append('<path d="M64 59 L64 79" stroke="#33281d" stroke-width="2"/><path d="M64 61 L78 65 L64 71 Z" fill="#b78d45" stroke="#4a331c" stroke-width="1.4"/>')
        p.append('<path d="M56 111 L56 96 Q64 88 72 96 L72 111 Z" fill="#4a321e" stroke="#1e160f" stroke-width="1.7"/>')
        p.append('<rect x="61" y="70" width="6" height="13" rx="2" fill="#202823" stroke="#32362f" stroke-width="1.1"/>')
        p.append('<rect x="26" y="98" width="9" height="10" fill="#7f8178" stroke="#2a2f29" stroke-width="1.2"/><rect x="93" y="98" width="9" height="10" fill="#7f8178" stroke="#2a2f29" stroke-width="1.2"/>')
        if state == "damaged":
            p.append('<polygon points="59,39 70,40 68,50 61,53 57,47" fill="#1b211d" opacity=".8"/>')
            p.append('<path d="M50 56 L59 68 L52 77 L61 88 M76 63 L70 74 L82 82 M44 94 L54 99 L48 108" stroke="#28241f" stroke-width="2.2" fill="none"/>')
            p.append('<circle cx="98" cy="108" r="5" fill="#77786f"/><circle cx="24" cy="110" r="3.5" fill="#64675f"/>')
        return "".join(p)
    if kind == "stable":
        p.append('<rect x="18" y="82" width="92" height="28" fill="url(#woodGrad)" stroke="#2c2117" stroke-width="2"/>')
        p.append('<polygon points="15,84 64,50 113,84 104,91 64,64 24,91" fill="url(#roofGrad)" stroke="#2b2118" stroke-width="2"/>')
        p.append('<path d="M24 83 L64 58 L104 83 M46 70 V84 M82 70 V84" stroke="#5d4229" stroke-width="2" fill="none"/>')
        for x in [27, 49, 71]:
            p.append(f'<rect x="{x}" y="91" width="16" height="19" rx="3" fill="#2d2117" stroke="#8a6039" stroke-width="1.4"/>')
        p.append('<ellipse cx="27" cy="108" rx="10" ry="5" fill="#c79e52" stroke="#6c522a" stroke-width="1.3"/><path d="M22 106 L32 110 M22 110 L32 106" stroke="#e1bf70" stroke-width="1.1"/>')
        p.append('<rect x="56" y="61" width="16" height="15" fill="#4c3622" stroke="#2d2116" stroke-width="1.3"/>')
        p.append('<path d="M61 72 Q61 65 64 65 Q67 65 67 72" fill="none" stroke="#d6b05e" stroke-width="2.2" stroke-linecap="round"/>')
        p.append('<path d="M101 90 L101 110 M108 90 L108 110 M98 98 L112 96" stroke="#87603a" stroke-width="1.8" stroke-linecap="round"/>')
        p.append('<path d="M88 77 L88 55 M88 55 L103 60 L88 66" stroke="#33281d" stroke-width="2" fill="#8e9e9b"/>')
        if state == "damaged":
            p.append('<polygon points="52,57 67,61 62,72 51,67" fill="#1b211d" opacity=".75"/>')
            p.append('<path d="M35 87 L45 95 L39 102 M80 82 L73 93 L88 99 M49 99 L54 108" stroke="#27211c" stroke-width="2.1" fill="none"/>')
            p.append('<circle cx="100" cy="109" r="4.5" fill="#77786f"/><rect x="93" y="103" width="12" height="6" fill="#5e4329" transform="rotate(24 99 106)"/>')
        return "".join(p)
    if kind == "siege_workshop":
        p.append('<rect x="18" y="96" width="92" height="14" rx="2" fill="#6c5c49" stroke="#29241d" stroke-width="2"/>')
        p.append('<rect x="24" y="65" width="78" height="31" fill="#5c4630" stroke="#2d2116" stroke-width="1.8"/>')
        p.append('<polygon points="16,68 64,40 112,68 104,75 64,53 24,75" fill="url(#roofGrad)" stroke="#281d14" stroke-width="2"/>')
        p.append('<path d="M31 65 V96 M94 65 V96 M64 53 V67" stroke="#a1784a" stroke-width="2.6" fill="none"/>')
        p.append('<rect x="53" y="68" width="24" height="28" rx="2" fill="#2c1d14" stroke="#8e6339" stroke-width="1.5"/>')
        p.append('<path d="M59 91 Q64 77 69 91 Z" fill="#d68a3c" opacity=".85"/><path d="M61 92 Q64 84 67 92 Z" fill="#f1c96c" opacity=".85"/>')
        p.append('<circle cx="36" cy="91" r="14" fill="#6d4b2d" stroke="#2a1d12" stroke-width="2.2"/><circle cx="36" cy="91" r="5" fill="#3a2a1c"/>')
        p.append('<path d="M36 79 V103 M24 91 H48 M28 83 L44 99 M44 83 L28 99" stroke="#b18a59" stroke-width="2"/>')
        p.append('<path d="M70 89 L112 80 L114 88 L72 98 Z" fill="#7c5630" stroke="#2f2116" stroke-width="1.8"/><path d="M104 80 L115 78 L118 87 L107 89 Z" fill="#878c84" stroke="#3b413d" stroke-width="1.5"/>')
        p.append('<path d="M92 45 L92 25 L110 33" stroke="#352a1d" stroke-width="2.5" fill="none"/><path d="M108 33 L108 45 M103 47 Q108 51 113 47" stroke="#855e37" stroke-width="1.8" fill="none"/>')
        if state == "damaged":
            p.append('<polygon points="53,52 69,58 63,69 50,62" fill="#1b211c" opacity=".72"/>')
            p.append('<path d="M45 78 L54 88 L48 97 M82 67 L76 79 L91 88" stroke="#261f19" stroke-width="2.2" fill="none"/>')
            p.append('<circle cx="100" cy="108" r="5" fill="#77786f"/><rect x="22" y="103" width="14" height="7" fill="#5e4329" transform="rotate(18 29 106)"/>')
        return "".join(p)
    # barracks
    p.append('<rect x="18" y="86" width="92" height="24" fill="#6f532f" stroke="#2d2216" stroke-width="2"/>')
    for x in range(22, 108, 10):
        p.append(f'<path d="M{x} 87 L{x-1} 110" stroke="#b08550" stroke-width="2" opacity=".55"/>')
    p.append('<polygon points="31,85 31,61 64,47 97,61 97,86" fill="#826e58" stroke="#29251f" stroke-width="2"/>')
    p.append('<polygon points="22,63 64,35 106,63 98,68 64,47 30,68" fill="url(#roofGrad)" stroke="#2a2017" stroke-width="2"/>')
    p.append('<rect x="54" y="82" width="20" height="27" fill="#47311f" stroke="#26190f" stroke-width="1.7"/>')
    p.append('<path d="M76 86 L104 78 M78 93 L104 87 M78 100 L102 96" stroke="#c4c1ae" stroke-width="2.2"/><circle cx="103" cy="77" r="3" fill="#d4c16e"/>')
    p.append('<path d="M36 60 L36 27 M36 27 L54 33 L36 40" stroke="#33281d" stroke-width="2" fill="#8e9e9b"/>')
    if state == "damaged":
        p.append('<polygon points="49,47 61,53 66,65 53,61 42,70 34,58" fill="#1b211c" opacity=".7"/>')
        p.append('<path d="M39 77 L48 86 L43 98 M83 68 L73 79 L89 87 M62 91 L70 101" stroke="#28211b" stroke-width="2.1" fill="none"/>')
        p.append('<circle cx="23" cy="108" r="4.5" fill="#77796f"/><rect x="88" y="104" width="12" height="7" fill="#5e4329" transform="rotate(-18 94 107)"/>')
    return "".join(p)


def _unit_humanoid(kind: str, state: str, frame: int = 0) -> str:
    if kind in ("light_cavalry", "heavy_cavalry"):
        return _mounted_unit(kind, state)
    if kind == "siege_ram":
        return _siege_ram_sprite(state)
    shadow = '<ellipse cx="64" cy="111" rx="19" ry="6" fill="#061008" opacity=".32"/>'
    if state == "death":
        body = _unit_body(kind, "idle", 0)
        if kind == "swordsman":
            extra = '<path d="M86 105 L105 98" stroke="#b6bdbb" stroke-width="3" stroke-linecap="round"/>'
        elif kind == "archer":
            extra = '<path d="M91 103 Q103 96 104 108" stroke="#8e673f" stroke-width="2.3" fill="none"/>'
        elif kind == "spearman":
            extra = '<path d="M82 104 L110 93 M106 91 L114 91 L110 98" stroke="#c9c8b6" stroke-width="2.6" stroke-linecap="round" fill="none"/>'
        else:
            extra = '<path d="M85 104 L101 108" stroke="#765431" stroke-width="3" stroke-linecap="round"/>'
        return shadow + f'<g transform="rotate(68 64 103) translate(-2 7)">{body}</g>' + extra + '<circle cx="48" cy="113" r="3" fill="#8d8e85"/>'
    body = _unit_body(kind, state, frame)
    if frame > 0 and state in ("idle", "move", "attack"):
        phase = frame % 3
        if state == "idle":
            bob = -2 if phase == 1 else 1
            return shadow + f'<g transform="translate(0 {bob})">{body}</g>'
        if state == "move":
            tilt = -2 if phase == 1 else 2
            bob = -2 if phase == 1 else 0
            dust = '<ellipse cx="35" cy="111" rx="9" ry="3" fill="#b5a87d" opacity=".25"/>' if phase != 0 else ""
            return shadow + dust + f'<g transform="rotate({tilt} 64 102) translate(0 {bob})">{body}</g>'
        shift = 3 if phase == 1 else 5
        return shadow + f'<g transform="translate({shift} 0)">{body}</g>'
    return shadow + body


def _unit_body(kind: str, state: str, frame: int = 0) -> str:
    p: list[str] = []
    phase = frame % 3
    if state == "gather":
        p.append('<path d="M48 108 L40 94 L52 86" stroke="#4f3b29" stroke-width="6" stroke-linecap="round"/>')
        p.append('<path d="M64 97 L76 108" stroke="#5e4932" stroke-width="6" stroke-linecap="round"/>')
        p.append('<path d="M52 92 Q63 78 76 84 Q84 93 78 102 Q64 106 52 99 Z" fill="#8c6c45" stroke="#33261a" stroke-width="2"/>')
        p.append('<circle cx="78" cy="80" r="8" fill="#d1a173" stroke="#4a321f" stroke-width="1.7"/>')
        p.append('<path d="M75 73 Q84 71 87 79 L81 83 Z" fill="#6e5c38"/>')
        p.append('<path d="M83 82 L94 90 L103 82" stroke="#8b653d" stroke-width="3.5" fill="none" stroke-linecap="round"/>')
        p.append('<path d="M101 78 L109 85 L102 92 L95 85 Z" fill="#b9c0b7" stroke="#3d423d" stroke-width="1.4"/>')
        p.append('<circle cx="55" cy="94" r="10" fill="#65794d" opacity=".75"/>')
        return "".join(p)
    if state == "move":
        if phase == 1:
            p.append('<path d="M59 93 L57 109 L64 111 L66 96 M69 93 L72 109 L79 109 L74 93" fill="#59442f" stroke="#2b2118" stroke-width="1.7"/>')
        elif phase == 2:
            p.append('<path d="M59 93 L78 106 L85 102 L67 92 M69 93 L52 107 L46 111 L62 96" fill="#59442f" stroke="#2b2118" stroke-width="1.7"/>')
        else:
            p.append('<path d="M57 93 L48 109 L55 111 L64 96 M68 93 L78 106 L85 103 L73 91" fill="#59442f" stroke="#2b2118" stroke-width="1.7"/>')
    else:
        p.append('<path d="M56 92 L54 109 L61 110 L64 96 M68 92 L70 109 L77 108 L74 92" fill="#59442f" stroke="#2b2118" stroke-width="1.7"/>')
    tunic = {"worker": "#7a6547", "swordsman": "#737b78", "spearman": "#56656b", "archer": "#526d4f"}.get(kind, "#737b78")
    p.append(f'<path d="M53 75 Q64 68 77 75 L75 96 Q64 102 54 95 Z" fill="{tunic}" stroke="#29271f" stroke-width="2"/>')
    if kind == "swordsman":
        p.append('<path d="M54 76 Q64 72 76 76 L74 87 Q64 82 55 87 Z" fill="#9da5a3" stroke="#353b39" stroke-width="1.5"/>')
    elif kind == "spearman":
        p.append('<path d="M55 77 Q64 73 75 77 L73 90 Q64 86 56 90 Z" fill="#899394" stroke="#333b3b" stroke-width="1.4" opacity=".9"/><path d="M57 93 H75" stroke="#3a2b1d" stroke-width="2"/>')
    elif kind == "archer":
        p.append('<path d="M72 73 L80 80" stroke="#725234" stroke-width="3" stroke-linecap="round"/>')
    p.append('<circle cx="65" cy="62" r="10" fill="#d1a173" stroke="#4c3320" stroke-width="1.8"/>')
    if kind == "worker":
        p.append('<path d="M54 61 Q58 49 69 51 Q77 54 75 63 L67 58 L55 65 Z" fill="#6c5837" stroke="#332a1d" stroke-width="1.6"/>')
    elif kind == "swordsman":
        p.append('<path d="M54 62 Q56 49 67 49 Q77 51 77 62 L70 57 L56 59 Z" fill="#a6aeac" stroke="#363c3a" stroke-width="1.6"/>')
        p.append('<rect x="60" y="57" width="10" height="3" rx="1" fill="#3a403e"/>')
    elif kind == "spearman":
        p.append('<path d="M54 62 Q56 48 67 48 Q78 51 77 63 L70 57 L56 59 Z" fill="#98a3a3" stroke="#343c3c" stroke-width="1.6"/>')
        p.append('<path d="M57 51 Q66 41 76 50" stroke="#b88642" stroke-width="2.4" fill="none" stroke-linecap="round"/>')
        p.append('<rect x="60" y="57" width="10" height="3" rx="1" fill="#343c3c"/>')
    else:
        p.append('<path d="M53 63 Q54 48 67 49 Q79 52 78 65 L70 57 L55 61 Z" fill="#526b46" stroke="#273521" stroke-width="1.6"/>')
    if kind == "worker":
        if state == "attack":
            if phase == 1:
                p.append('<path d="M52 80 L68 77 M77 79 L89 78" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/>')
                p.append('<path d="M78 76 L106 68" stroke="#89643d" stroke-width="4" stroke-linecap="round"/><polygon points="105,63 117,68 108,75 103,69" fill="#b7c0b7" stroke="#3c423e" stroke-width="1.5"/>')
            elif phase == 2:
                p.append('<path d="M52 81 L68 83 M76 81 L90 86" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/>')
                p.append('<path d="M78 84 L108 92" stroke="#89643d" stroke-width="4" stroke-linecap="round"/><polygon points="107,86 118,94 108,99 103,92" fill="#b7c0b7" stroke="#3c423e" stroke-width="1.5"/>')
            else:
                p.append('<path d="M52 80 L67 76 M76 78 L86 70" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/>')
                p.append('<path d="M80 70 L104 46" stroke="#89643d" stroke-width="4" stroke-linecap="round"/><path d="M96 42 Q106 44 112 52 Q104 52 98 48 Z" fill="#b7c0b7" stroke="#3c423e" stroke-width="1.5"/>')
        else:
            p.append('<path d="M52 80 L42 91 M78 80 L88 87" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/>')
            p.append('<path d="M87 84 L96 44 M91 45 L104 52 L98 60 L88 52 Z" fill="#b7c0b7" stroke="#3c423e" stroke-width="1.6"/>')
    elif kind == "swordsman":
        p.append('<circle cx="45" cy="86" r="12" fill="#7d5c37" stroke="#302316" stroke-width="2"/><circle cx="45" cy="86" r="7" fill="#9da5a3" opacity=".55"/>')
        if state == "attack":
            if phase == 1:
                p.append('<path d="M75 81 L96 58 L103 62 L82 89 Z" fill="#c6cfcc" stroke="#3c4340" stroke-width="1.7"/><path d="M91 55 Q104 60 108 74" stroke="#f4df9e" stroke-width="3" fill="none" opacity=".8"/>')
            elif phase == 2:
                p.append('<path d="M80 84 L109 86 L109 94 L80 92 Z" fill="#c6cfcc" stroke="#3c4340" stroke-width="1.7"/><path d="M101 78 Q112 84 111 96" stroke="#f4df9e" stroke-width="3" fill="none" opacity=".8"/>')
            else:
                p.append('<path d="M76 82 L103 72 L108 78 L81 91 Z" fill="#c6cfcc" stroke="#3c4340" stroke-width="1.7"/><path d="M97 63 Q108 70 108 84" stroke="#f4df9e" stroke-width="3" fill="none" opacity=".8"/>')
        elif state == "hit":
            p.append('<path d="M76 82 L91 67 L97 72 L83 90 Z" fill="#c6cfcc" stroke="#3c4340" stroke-width="1.7"/>')
        else:
            p.append('<path d="M76 84 L94 51 L100 54 L82 90 Z" fill="#c6cfcc" stroke="#3c4340" stroke-width="1.7"/><path d="M90 52 L100 48" stroke="#d6d8c8" stroke-width="2.3"/>')
    elif kind == "spearman":
        p.append('<circle cx="46" cy="86" r="11" fill="#64533c" stroke="#2f2519" stroke-width="2"/><circle cx="46" cy="86" r="6" fill="#8e9894" opacity=".55"/>')
        if state == "attack":
            p.append('<path d="M73 82 L119 82" stroke="#8c653d" stroke-width="3.8" stroke-linecap="round"/><polygon points="118,77 128,82 118,87" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.4"/>')
            p.append('<path d="M74 79 L86 82" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M103 72 Q116 79 117 91" stroke="#f1dfa4" stroke-width="2.6" fill="none" opacity=".7"/>')
        elif state == "hit":
            p.append('<path d="M76 85 L97 48" stroke="#8c653d" stroke-width="3.8" stroke-linecap="round"/><polygon points="96,43 105,48 99,54 92,48" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.3"/>')
        elif state == "move":
            p.append('<path d="M77 86 L108 49" stroke="#8c653d" stroke-width="3.8" stroke-linecap="round"/><polygon points="107,43 117,49 110,56 102,50" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.4"/><path d="M106 50 L116 52 L108 59 Z" fill="#b78d45" stroke="#4a331c" stroke-width="1.1"/>')
        else:
            p.append('<path d="M77 87 L102 29" stroke="#8c653d" stroke-width="3.8" stroke-linecap="round"/><polygon points="101,22 111,29 104,36 96,30" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.4"/><path d="M101 34 L112 37 L103 43 Z" fill="#b78d45" stroke="#4a331c" stroke-width="1.1"/>')
    else:
        if state == "attack":
            if phase == 1:
                p.append('<path d="M75 82 L88 76" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M84 55 Q104 74 84 94" stroke="#9b6d3f" stroke-width="3" fill="none"/><path d="M84 55 L74 74 L84 94" stroke="#e4d6ae" stroke-width="1.5" fill="none"/><path d="M72 74 L97 74" stroke="#d7d7c6" stroke-width="2"/><polygon points="96,70 103,74 96,78" fill="#e4d6ae" stroke="#504a36" stroke-width="1"/>')
            elif phase == 2:
                p.append('<path d="M75 82 L88 76" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M87 56 Q103 74 88 94" stroke="#9b6d3f" stroke-width="3" fill="none"/><path d="M87 56 L88 94" stroke="#e4d6ae" stroke-width="1.5"/><path d="M91 73 L119 69" stroke="#d7d7c6" stroke-width="2.1"/><polygon points="118,65 127,69 118,73" fill="#e4d6ae" stroke="#504a36" stroke-width="1"/><path d="M90 78 L108 76 M92 67 L111 66" stroke="#e4d6ae" stroke-width="1.4" opacity=".65"/>')
            else:
                p.append('<path d="M75 82 L88 76" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M87 56 Q104 74 88 94" stroke="#9b6d3f" stroke-width="3" fill="none"/><path d="M87 56 L86 92 M86 74 L104 74 M102 71 L109 74 L102 78 Z" stroke="#e4d6ae" stroke-width="1.8" fill="#d7d7c6"/>')
        else:
            p.append('<path d="M75 82 L88 76" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M83 56 Q96 72 83 91" stroke="#9b6d3f" stroke-width="3" fill="none"/><rect x="79" y="67" width="5" height="20" fill="#8a623a" stroke="#36281a" stroke-width="1.2"/>')
    if state == "hit":
        p.append('<polygon points="44,66 51,72 43,79 37,72" fill="#f1b165" opacity=".9"/><circle cx="47" cy="72" r="4" fill="#fff0b0" opacity=".75"/>')
    return "".join(p)


def _mounted_fallen(kind: str) -> str:
    heavy = kind == "heavy_cavalry"
    horse = "#66594e" if heavy else "#97734d"
    tunic = "#687276" if heavy else "#617252"
    helmet = "#9da8a7" if heavy else "#7e8a85"
    p = [
        '<ellipse cx="64" cy="113" rx="47" ry="10" fill="#061008" opacity=".34"/>',
        '<ellipse cx="25" cy="108" rx="12" ry="4" fill="#b5a87d" opacity=".28"/>',
        '<path d="M36 101 L20 90 M48 106 L32 111 M79 103 L94 111 M88 97 L105 103" stroke="#49331f" stroke-width="5" stroke-linecap="round"/>',
        f'<ellipse cx="61" cy="100" rx="36" ry="13" fill="{horse}" stroke="#32261b" stroke-width="2"/>',
        f'<ellipse cx="100" cy="96" rx="13" ry="9" fill="{horse}" stroke="#32261b" stroke-width="2"/>',
        '<path d="M98 90 L103 84 L108 91" fill="#4f3b27"/>',
        '<path d="M28 98 Q18 102 20 109" stroke="#4b3928" stroke-width="4" fill="none" stroke-linecap="round"/>',
        f'<path d="M42 76 Q54 71 63 77 L61 89 Q50 91 42 86 Z" fill="{tunic}" stroke="#292a25" stroke-width="2"/>',
        '<circle cx="39" cy="76" r="8" fill="#d1a173" stroke="#4c3320" stroke-width="1.7"/>',
        f'<path d="M32 74 Q37 66 47 69 L44 78 Z" fill="{helmet}" stroke="#343a38" stroke-width="1.4"/>',
        '<circle cx="49" cy="112" r="3" fill="#8d8e85"/><circle cx="85" cy="111" r="2.5" fill="#7c7d75"/>',
    ]
    if heavy:
        p.append('<path d="M78 78 L112 66" stroke="#8c653d" stroke-width="4" stroke-linecap="round"/><polygon points="111,60 121,65 113,72 106,67" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.4"/>')
        p.append('<path d="M70 84 Q82 80 91 89 L86 96 Q76 94 68 91 Z" fill="#858d89" stroke="#333a38" stroke-width="1.4"/>')
    else:
        p.append('<path d="M84 76 L112 84" stroke="#aeb7b4" stroke-width="3" stroke-linecap="round"/>')
    return "".join(p)


def _mounted_unit(kind: str, state: str) -> str:
    if state == "death":
        return _mounted_fallen(kind)
    heavy = kind == "heavy_cavalry"
    horse = "#66594e" if heavy else "#97734d"
    horse_dark = "#443a32" if heavy else "#5d452d"
    tunic = "#687276" if heavy else "#617252"
    helmet = "#9da8a7" if heavy else "#7e8a85"
    shadow = '<ellipse cx="64" cy="112" rx="38" ry="9" fill="#061008" opacity=".32"/>'
    p: list[str] = []
    if state == "move":
        p.append('<ellipse cx="24" cy="111" rx="11" ry="3.5" fill="#b5a87d" opacity=".28"/><ellipse cx="35" cy="112" rx="8" ry="2.6" fill="#b5a87d" opacity=".2"/>')
        p.append('<path d="M42 96 L32 110 M50 96 L48 111 M80 96 L92 110 M88 96 L98 108" stroke="#49331f" stroke-width="5" stroke-linecap="round"/>')
    else:
        p.append('<path d="M43 96 L41 111 M51 96 L53 111 M80 96 L80 111 M89 96 L92 110" stroke="#49331f" stroke-width="5" stroke-linecap="round"/>')
    p.append('<path d="M38 81 Q22 84 24 101 Q31 96 41 92" stroke="#4b3928" stroke-width="5" fill="none" stroke-linecap="round"/>')
    p.append(f'<ellipse cx="64" cy="87" rx="31" ry="15" fill="{horse}" stroke="#32261b" stroke-width="2"/>')
    p.append(f'<path d="M82 82 Q90 68 99 59 L112 64 Q118 69 112 76 L101 86 Q96 95 88 98" fill="{horse}" stroke="#32261b" stroke-width="2"/>')
    p.append('<polygon points="98,60 100,52 105,60" fill="#4f3b27" stroke="#32261b" stroke-width="1.1"/><circle cx="108" cy="67" r="1.7" fill="#1c1712"/><path d="M92 62 Q84 70 82 82" stroke="#493524" stroke-width="2.4" fill="none"/>')
    p.append('<path d="M50 77 Q64 72 77 79 L75 93 Q63 97 52 92 Z" fill="#7a4433" stroke="#35251b" stroke-width="1.7"/>')
    if heavy:
        p.append('<path d="M68 78 Q83 78 92 87 L87 97 Q76 94 67 91 Z" fill="#858d89" stroke="#333a38" stroke-width="1.4"/><path d="M97 62 Q107 60 113 68 L109 75 L98 74 Z" fill="#8f9794" stroke="#373e3c" stroke-width="1.3"/>')
    p.append(f'<path d="M61 72 Q70 73 74 82 L83 90" stroke="#493624" stroke-width="5" stroke-linecap="round" fill="none"/><circle cx="83" cy="91" r="3" fill="#2d2319"/>')
    p.append(f'<path d="M57 50 Q64 45 72 51 L73 73 Q64 79 55 72 Z" fill="{tunic}" stroke="#292a25" stroke-width="2"/>')
    if heavy:
        p.append('<path d="M55 52 Q64 46 74 52 L73 62 Q64 58 55 62 Z" fill="#9da5a3" stroke="#353b39" stroke-width="1.6"/>')
    p.append('<circle cx="64" cy="38" r="8" fill="#d1a173" stroke="#4c3320" stroke-width="1.7"/>')
    p.append(f'<path d="M55 39 Q56 28 65 28 Q74 30 73 40 L68 36 L57 36 Z" fill="{helmet}" stroke="#343a38" stroke-width="1.5"/><rect x="60" y="35" width="9" height="2.5" rx="1" fill="#343a38"/>')
    if state == "attack":
        p.append('<path d="M72 62 L118 58" stroke="#8c653d" stroke-width="3.6" stroke-linecap="round"/><polygon points="117,53 128,58 117,63" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.3"/><path d="M68 57 L79 60" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/>')
        if heavy:
            p.append('<circle cx="52" cy="68" r="11" fill="#64533c" stroke="#2f2519" stroke-width="2"/><circle cx="52" cy="68" r="6" fill="#9da5a3" opacity=".55"/>')
        p.append('<path d="M23 67 L35 65 M24 73 L36 71 M25 79 L36 77" stroke="#f1dfa4" stroke-width="2.4" stroke-linecap="round" opacity=".72"/>')
    elif state == "hit":
        p.append('<path d="M73 60 L88 36" stroke="#aeb7b4" stroke-width="3" stroke-linecap="round"/>')
        if heavy:
            p.append('<circle cx="52" cy="68" r="11" fill="#64533c" stroke="#2f2519" stroke-width="2"/><circle cx="52" cy="68" r="6" fill="#9da5a3" opacity=".55"/>')
    else:
        if heavy:
            p.append('<path d="M75 66 L96 24" stroke="#8c653d" stroke-width="4" stroke-linecap="round"/><polygon points="95,18 106,24 98,31 90,25" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.4"/><path d="M96 30 L107 33 L98 39 Z" fill="#a77535" stroke="#47301b" stroke-width="1.1"/>')
            p.append('<circle cx="52" cy="68" r="11" fill="#64533c" stroke="#2f2519" stroke-width="2"/><circle cx="52" cy="68" r="6" fill="#9da5a3" opacity=".55"/>')
        else:
            p.append('<path d="M74 61 Q88 54 98 34" stroke="#aeb7b4" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M94 36 L102 32" stroke="#d6d8c8" stroke-width="2.3"/>')
    body = "".join(p)
    if state == "hit":
        return shadow + '<g transform="rotate(-4 64 98) translate(-2 0)">' + body + '</g><polygon points="28,58 37,64 29,72 21,65" fill="#f1b165" opacity=".9"/><circle cx="31" cy="64" r="4" fill="#fff0b0" opacity=".75"/>'
    return shadow + body


def _siege_ram_sprite(state: str) -> str:
    shadow = '<ellipse cx="64" cy="114" rx="48" ry="9" fill="#061008" opacity=".34"/>'
    if state == "death":
        p = [
            shadow,
            '<ellipse cx="24" cy="110" rx="13" ry="4" fill="#b5a87d" opacity=".28"/>',
            '<g transform="rotate(-11 62 100)">',
            '<path d="M22 106 L32 86 L96 86 L110 106 Z" fill="#594027" stroke="#2d2116" stroke-width="2"/>',
            '<polygon points="30,86 42,58 68,48 96,59 104,86" fill="#75522f" stroke="#2b1e14" stroke-width="2"/>',
            '<path d="M36 86 L46 61 M92 86 L82 61" stroke="#a07647" stroke-width="2" opacity=".6"/>',
            '</g>',
            '<circle cx="28" cy="109" r="8" fill="#5d442d" stroke="#2a1d12" stroke-width="2"/><circle cx="27" cy="85" r="7" fill="#5d442d" stroke="#2a1d12" stroke-width="2"/>',
            '<path d="M88 104 L113 91 L118 97 L94 111 Z" fill="#7c5630" stroke="#2f2116" stroke-width="1.8"/><polygon points="111,89 123,92 115,102" fill="#878c84" stroke="#3b413d" stroke-width="1.4"/>',
            '<circle cx="41" cy="112" r="3" fill="#8d8e85"/><circle cx="97" cy="109" r="2.5" fill="#7c7d75"/>',
        ]
        return "".join(p)
    p: list[str] = [shadow]
    if state == "move":
        p.append('<ellipse cx="21" cy="111" rx="12" ry="3.5" fill="#b5a87d" opacity=".28"/>')
        wheel_angle = 22
    else:
        wheel_angle = 0
    for x in [32, 50, 78, 96]:
        p.append(f'<circle cx="{x}" cy="103" r="10" fill="#6d4b2d" stroke="#2a1d12" stroke-width="2"/><g transform="rotate({wheel_angle} {x} 103)"><path d="M{x} 93 V113 M{x-10} 103 H{x+10} M{x-7} 96 L{x+7} 110 M{x+7} 96 L{x-7} 110" stroke="#b18a59" stroke-width="1.8"/></g><circle cx="{x}" cy="103" r="3.4" fill="#3a2a1c"/>')
    p.append('<path d="M20 104 L26 88 L100 88 L108 104 Z" fill="#5c4027" stroke="#2d2116" stroke-width="2"/>')
    p.append('<polygon points="24,88 36,50 64,40 92,50 104,88" fill="url(#roofGrad)" stroke="#281d14" stroke-width="2"/>')
    p.append('<path d="M36 50 L42 88 M64 40 V88 M92 50 L86 88 M31 66 L97 66" stroke="#9f784c" stroke-width="2.2" fill="none" opacity=".65"/>')
    log_start = 44 if state == "attack" else 38
    log_end = 119 if state == "attack" else 111
    p.append(f'<rect x="{log_start}" y="75" width="{log_end - log_start}" height="11" rx="3" fill="#7c5630" stroke="#2f2116" stroke-width="1.8"/><path d="M{log_start+8} 80 H{log_end-8}" stroke="#b18a59" stroke-width="2" opacity=".6"/>')
    p.append(f'<polygon points="{log_end-14},71 {log_end},76 {log_end-14},80 {log_end-7},76" fill="#878c84" stroke="#3b413d" stroke-width="1.4"/><polygon points="{log_end},71 {log_end+8},76 {log_end},81 {log_end-5},76" fill="#b3bab3" stroke="#3b413d" stroke-width="1.2"/>')
    p.append('<path d="M45 62 L49 77 M84 62 L82 77 M39 75 L54 87 M89 75 L75 87" stroke="#c1a16b" stroke-width="2" fill="none" stroke-linecap="round"/>')
    if state == "attack":
        p.append('<path d="M111 58 L123 54 M112 66 L126 64 M112 74 L122 78" stroke="#f1dfa4" stroke-width="2.4" stroke-linecap="round" opacity=".85"/>')
    elif state == "hit":
        p.append('<polygon points="47,46 58,52 51,61 42,55" fill="#f1b165" opacity=".9"/><circle cx="49" cy="54" r="4" fill="#fff0b0" opacity=".75"/>')
    body = "".join(p)
    if state == "hit":
        return '<g transform="rotate(-3 64 103) translate(-2 0)">' + body + '</g>'
    if state == "move":
        return '<g transform="translate(0 -1)">' + body + '</g>'
    return body


def _vfx_melee_hit() -> str:
    p = ['<circle cx="64" cy="64" r="24" fill="#f7d98c" opacity=".12"/>']
    p.append('<path d="M26 72 Q52 28 98 34" stroke="#fff1b2" stroke-width="5" fill="none" stroke-linecap="round"/>')
    p.append('<path d="M35 94 Q68 62 104 76" stroke="#e9b34f" stroke-width="4" fill="none" stroke-linecap="round"/>')
    p.append('<path d="M64 24 L71 55 L101 64 L71 73 L64 104 L57 73 L27 64 L57 55 Z" fill="#f6d271" opacity=".88"/>')
    p.append('<circle cx="64" cy="64" r="9" fill="#fff3c1" opacity=".85"/>')
    for x, y, r in [(27, 44, 3), (98, 96, 3.5), (101, 30, 2.4), (22, 91, 2.2)]:
        p.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#ffe9a6" opacity=".8"/>')
    return "".join(p)


def _vfx_arrow_flight() -> str:
    p = [
        '<path d="M10 64 H110" stroke="#d7c694" stroke-width="4" stroke-linecap="round"/>',
        '<path d="M103 64 L122 64 L113 57 L117 64 L113 71 Z" fill="#ecebd8" stroke="#4b5048" stroke-width="1.5"/>',
        '<path d="M18 64 L8 55 M18 64 L8 73 M28 64 L16 56 M28 64 L16 72" stroke="#b98247" stroke-width="3" stroke-linecap="round"/>',
        '<path d="M36 57 Q64 64 92 63" stroke="#fff3be" stroke-width="2" opacity=".45" fill="none"/>',
    ]
    return "".join(p)


def _vfx_arrow_hit() -> str:
    p = [
        '<circle cx="64" cy="64" r="25" fill="#f7d98c" opacity=".12"/>',
        '<circle cx="64" cy="64" r="17" fill="none" stroke="#f4d47e" stroke-width="3.2"/>',
        '<polygon points="64,38 70,56 89,48 76,64 91,80 70,73 64,91 58,73 37,80 52,64 39,48 58,56" fill="#f2cf72" opacity=".88"/>',
        '<circle cx="64" cy="64" r="7" fill="#fff2be" opacity=".9"/>',
        '<path d="M78 55 L112 40 M85 66 L115 64 M76 76 L102 92" stroke="#e6dfc1" stroke-width="2.6" stroke-linecap="round"/>',
        '<path d="M28 72 L45 82 L39 91" stroke="#9d7042" stroke-width="3" fill="none" stroke-linecap="round"/>',
    ]
    for x, y, r, c in [(32, 40, 3.2, "#ffe9a6"), (98, 94, 3.6, "#f3c66d"), (101, 29, 2.5, "#fff3c9"), (22, 96, 2.3, "#dba85a")]:
        p.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}" opacity=".86"/>')
    return "".join(p)


def _vfx_building_destroyed() -> str:
    p = [
        '<circle cx="64" cy="68" r="31" fill="#5f5040" opacity=".42"/>',
        '<circle cx="42" cy="72" r="17" fill="#77705f" opacity=".55"/><circle cx="87" cy="70" r="20" fill="#6a6253" opacity=".52"/>',
        '<circle cx="64" cy="50" r="19" fill="#8a7f69" opacity=".42"/><circle cx="65" cy="88" r="16" fill="#8a7358" opacity=".36"/>',
        '<path d="M64 34 L72 58 L97 66 L73 76 L64 101 L55 76 L32 66 L56 58 Z" fill="#e5a044" opacity=".72"/>',
        '<path d="M64 48 L69 63 L82 68 L69 73 L64 86 L59 73 L46 68 L59 63 Z" fill="#ffd983" opacity=".85"/>',
        '<path d="M28 56 L47 44 L53 51 L34 63 Z M77 40 L100 51 L95 59 L73 47 Z M78 88 L105 80 L108 89 L82 97 Z" fill="#9a6b3e" stroke="#3e2b19" stroke-width="1.6"/>',
        '<path d="M35 88 L51 95 L55 88 L39 81 Z M88 34 L99 38 L96 45 L85 41 Z" fill="#8c8d84" stroke="#3e433e" stroke-width="1.4"/>',
    ]
    for x, y, r in [(24, 70, 3), (101, 71, 3.2), (45, 26, 2.4), (82, 106, 2.6)]:
        p.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#d5b06d" opacity=".75"/>')
    return "".join(p)


def _vfx_gather_pulse() -> str:
    p = [
        '<circle cx="64" cy="64" r="22" fill="none" stroke="#e7d184" stroke-width="2.6" opacity=".75"/>',
        '<path d="M31 72 Q50 54 69 58 Q84 64 99 56" stroke="#edf1c2" stroke-width="2.4" fill="none" opacity=".62"/>',
        '<path d="M49 43 L65 34 L73 45 L57 54 Z" fill="#9fca70" stroke="#3e5d33" stroke-width="1.6"/>',
        '<path d="M75 73 L91 65 L98 76 L82 84 Z" fill="#d7ae53" stroke="#604a22" stroke-width="1.6"/>',
        '<path d="M38 86 L50 79 L55 88 L43 95 Z" fill="#b8c4a0" stroke="#4f5b46" stroke-width="1.4"/>',
        '<path d="M62 82 L67 91 M89 48 L96 55 M42 48 L48 54" stroke="#f6e8a7" stroke-width="2.2" stroke-linecap="round" opacity=".8"/>',
    ]
    return "".join(p)


def _vfx_build_hammer() -> str:
    p = [
        '<circle cx="62" cy="66" r="23" fill="#f3d588" opacity=".1"/>',
        '<path d="M34 95 L84 45" stroke="#8a6037" stroke-width="6" stroke-linecap="round"/>',
        '<path d="M73 39 L94 48 L84 62 L63 51 Z" fill="#a5afac" stroke="#3b423f" stroke-width="1.8"/>',
        '<path d="M84 35 Q96 44 96 57 M92 76 L108 66 M43 72 L54 64 M66 24 L69 39" stroke="#ffe6a2" stroke-width="2.6" stroke-linecap="round" opacity=".82"/>',
        '<path d="M24 102 L39 96 L44 104 L29 110 Z M82 98 L98 91 L102 99 L87 106 Z" fill="#b28a59" stroke="#513b23" stroke-width="1.3"/>',
        '<circle cx="67" cy="57" r="4.5" fill="#fff1b4" opacity=".88"/><circle cx="94" cy="83" r="2.8" fill="#f1c668" opacity=".85"/>',
    ]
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

    def add_group(
        asset_id: str,
        w: int,
        h: int,
        x_off: int,
        y_off: int,
        body: str,
        anchor: list[float],
        **extra: object,
    ) -> None:
        slot = len(assets)
        if slot >= MAX_ATLAS_FRAMES:
            raise RuntimeError(f"atlas capacity exceeded at {asset_id}: {MAX_ATLAS_FRAMES} slots")
        col = slot % ATLAS_COLS
        row = slot // ATLAS_COLS
        assets.append(_manifest_asset(asset_id, str(extra.pop("kind", "terrain")), col, row, w, h, x_off, y_off, anchor, **extra))
        x = col * CELL + x_off
        y = row * CELL + y_off
        groups.append(f'<g id="{asset_id}" transform="translate({x},{y})">{body}</g>')

    terrain_anchor = [0.5, 0.5]
    for aid, st in [("terrain.grass.a", "a"), ("terrain.grass.b", "b"), ("terrain.grass.c", "c")]:
        add_group(aid, 128, 64, 0, 32, _grass_tile(st), terrain_anchor, kind="terrain", terrain_role="grass", display_scale=0.25)
    add_group("terrain.transition.dirt", 128, 64, 0, 32, _transition_tile(), terrain_anchor, kind="terrain", terrain_role="transition", display_scale=0.25)
    add_group("terrain.road", 128, 64, 0, 32, _road_tile(), terrain_anchor, kind="terrain", terrain_role="road", display_scale=0.25)
    add_group("terrain.rock", 128, 64, 0, 32, _rock_tile(), terrain_anchor, kind="terrain", terrain_role="rock", display_scale=0.25)
    add_group("terrain.water.shallow", 128, 64, 0, 32, _water_tile(), terrain_anchor, kind="terrain", terrain_role="water", display_scale=0.25)
    add_group("terrain.shore", 128, 64, 0, 32, _shore_tile(), terrain_anchor, kind="terrain", terrain_role="shore", display_scale=0.25)

    res_anchor = [0.5, 0.88]
    add_group("resource.wood.tree", 128, 128, 0, 0, _tree(False, False), res_anchor, kind="resource", display_scale=0.64, content_tags=["tag.resource.wood"], render_state="normal", depleted_asset_id="resource.wood.tree.depleted")
    add_group("resource.food.bush", 128, 128, 0, 0, _food_bush(False), res_anchor, kind="resource", display_scale=0.56, content_tags=["tag.resource.food"], render_state="normal", depleted_asset_id="resource.food.bush.depleted")
    add_group("resource.gold.mine", 128, 128, 0, 0, _gold_mine(False, False), res_anchor, kind="resource", display_scale=0.68, content_tags=["tag.resource.gold"], render_state="normal", depleted_asset_id="resource.gold.mine.depleted")
    add_group("natural.rock", 128, 128, 0, 0, _natural_rock(False), [0.5, 0.86], kind="natural", display_scale=0.58, content_tags=["tag.natural.rock"], render_state="normal")
    add_group("resource.wood.tree.depleted", 128, 128, 0, 0, _tree(False, True), res_anchor, kind="resource", display_scale=0.64, content_tags=["tag.resource.wood"], render_state="depleted")
    add_group("resource.food.bush.depleted", 128, 128, 0, 0, _food_bush(True), res_anchor, kind="resource", display_scale=0.56, content_tags=["tag.resource.food"], render_state="depleted")
    add_group("resource.gold.mine.depleted", 128, 128, 0, 0, _gold_mine(False, True), res_anchor, kind="resource", display_scale=0.68, content_tags=["tag.resource.gold"], render_state="depleted")
    add_group("resource.gather.spark", 96, 64, 16, 32, _gather_spark(), [0.5, 0.5], kind="fx", render_state="active")

    add_group("terrain.grass.low", 128, 64, 0, 32, _grass_tile("a", True), terrain_anchor, kind="terrain", terrain_role="grass", render_state="low", display_scale=0.25)
    add_group("terrain.road.low", 128, 64, 0, 32, _road_tile(True), terrain_anchor, kind="terrain", terrain_role="road", render_state="low", display_scale=0.25)
    add_group("resource.wood.tree.low", 128, 128, 0, 0, _tree(True, False), res_anchor, kind="resource", display_scale=0.64, content_tags=["tag.resource.wood"], render_state="low")
    add_group("resource.gold.mine.low", 128, 128, 0, 0, _gold_mine(True, False), res_anchor, kind="resource", display_scale=0.68, content_tags=["tag.resource.gold"], render_state="low")
    add_group("decor.grass.tuft", 96, 64, 16, 32, _decor_tuft(), [0.5, 0.86], kind="decor")
    add_group("decor.pebbles", 96, 64, 16, 32, _decor_pebbles(), [0.5, 0.8], kind="decor")
    add_group("decor.flowers", 96, 64, 16, 32, _decor_flowers(), [0.5, 0.86], kind="decor")
    add_group("natural.rock.large", 128, 128, 0, 0, _natural_rock(True), [0.5, 0.88], kind="natural", display_scale=0.72, render_state="large")

    b_anchor = [0.5, 0.88]
    building_specs = [
        ("main_base", "building.main_base", "visual.building.core.main_base", 0.54),
        ("house", "building.house", "visual.building.core.house", 0.40),
        ("barracks", "building.barracks", "visual.building.core.barracks", 0.52),
        ("tower", "building.tower", "visual.building.core.tower", 0.50),
        ("stable", "building.stable", "visual.building.core.stable", 0.54),
        ("siege_workshop", "building.siege_workshop", "visual.building.core.siege_workshop", 0.55),
    ]
    for kind, prefix, profile_id, display_scale in building_specs:
        for state in ("normal", "damaged", "constructing"):
            add_group(
                f"{prefix}.{state}", 128, 128, 0, 0, _building_sprite(kind, state), b_anchor,
                kind="building", render_state=state, visual_profile_id=profile_id, display_scale=display_scale,
            )

    u_anchor = [0.5, 0.88]
    unit_durations_ms = {"idle": 380, "move": 150, "attack": 120}
    key_unit_specs = [
        ("worker", "unit.worker", "visual.unit.core.villager", 0.52, ["idle", "move", "attack", "gather", "death"]),
        ("swordsman", "unit.swordsman", "visual.unit.core.swordsman", 0.52, ["idle", "move", "attack", "hit", "death"]),
        ("archer", "unit.archer", "visual.unit.core.archer", 0.52, ["idle", "move", "attack", "hit", "death"]),
    ]
    for kind, prefix, profile_id, display_scale, states in key_unit_specs:
        for state in states:
            extra: dict[str, object] = {}
            if state in unit_durations_ms:
                extra = {
                    "animation_group_id": f"{prefix}.{state}",
                    "animation_frame": 0,
                    "frame_duration_ms": unit_durations_ms[state],
                }
            add_group(
                f"{prefix}.{state}", 128, 128, 0, 0, _unit_humanoid(kind, state, 0), u_anchor,
                kind="unit", render_state=state, visual_profile_id=profile_id, display_scale=display_scale, **extra,
            )

    new_unit_specs = [
        ("spearman", "unit.spearman", "visual.unit.core.spearman", 0.52),
        ("light_cavalry", "unit.light_cavalry", "visual.unit.core.light_cavalry", 0.56),
        ("heavy_cavalry", "unit.heavy_cavalry", "visual.unit.core.heavy_cavalry", 0.60),
        ("siege_ram", "unit.siege_ram", "visual.unit.core.siege_ram", 0.64),
    ]
    for kind, prefix, profile_id, display_scale in new_unit_specs:
        for state in ("idle", "move", "attack", "hit", "death"):
            add_group(
                f"{prefix}.{state}", 128, 128, 0, 0, _unit_humanoid(kind, state, 0), u_anchor,
                kind="unit", render_state=state, visual_profile_id=profile_id, display_scale=display_scale,
            )

    for kind, prefix, profile_id, display_scale, _states in key_unit_specs:
        for state in ("idle", "move", "attack"):
            duration = unit_durations_ms[state]
            for suffix, frame_index in (("b", 1), ("c", 2)):
                add_group(
                    f"{prefix}.{state}.{suffix}", 128, 128, 0, 0, _unit_humanoid(kind, state, frame_index), u_anchor,
                    kind="unit", render_state=state, visual_profile_id=profile_id, display_scale=display_scale,
                    animation_group_id=f"{prefix}.{state}", animation_frame=frame_index, frame_duration_ms=duration,
                )

    fx_anchor = [0.5, 0.5]
    add_group("vfx.melee_hit", 128, 128, 0, 0, _vfx_melee_hit(), fx_anchor, kind="fx", render_state="active", display_scale=0.46)
    add_group("vfx.arrow_flight", 128, 128, 0, 0, _vfx_arrow_flight(), fx_anchor, kind="fx", render_state="active", display_scale=0.38)
    add_group("vfx.arrow_hit", 128, 128, 0, 0, _vfx_arrow_hit(), fx_anchor, kind="fx", render_state="active", display_scale=0.46)
    add_group("vfx.building_destroyed", 128, 128, 0, 0, _vfx_building_destroyed(), fx_anchor, kind="fx", render_state="active", display_scale=0.76)
    add_group("vfx.gather_pulse", 128, 128, 0, 0, _vfx_gather_pulse(), fx_anchor, kind="fx", render_state="active", display_scale=0.45)
    add_group("vfx.build_hammer", 128, 128, 0, 0, _vfx_build_hammer(), fx_anchor, kind="fx", render_state="active", display_scale=0.46)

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
      <linearGradient id="grassGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#637b49"/><stop offset=".52" stop-color="#5b7243"/><stop offset="1" stop-color="#52693e"/></linearGradient>
      <linearGradient id="grassLow" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5f7747"/><stop offset="1" stop-color="#536a3f"/></linearGradient>
      <linearGradient id="roadGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#857050"/><stop offset=".55" stop-color="#786348"/><stop offset="1" stop-color="#6d5941"/></linearGradient>
      <linearGradient id="roadLow" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7b674b"/><stop offset="1" stop-color="#6f5c43"/></linearGradient>
      <linearGradient id="rockGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6d6e66"/><stop offset=".55" stop-color="#63645d"/><stop offset="1" stop-color="#595b54"/></linearGradient>
      <linearGradient id="waterGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5a9294"/><stop offset=".5" stop-color="#4e8387"/><stop offset="1" stop-color="#47777f"/></linearGradient>
      <linearGradient id="woodGrad" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#8a5e37"/><stop offset=".5" stop-color="#5d3c21"/><stop offset="1" stop-color="#342114"/></linearGradient>
      <linearGradient id="stoneGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#aaa99b"/><stop offset=".55" stop-color="#777970"/><stop offset="1" stop-color="#434840"/></linearGradient>
      <linearGradient id="roofGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8b6946"/><stop offset="1" stop-color="#4a3322"/></linearGradient>
      <linearGradient id="slateGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#73827e"/><stop offset="1" stop-color="#354747"/></linearGradient>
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
        "atlas_grid": {
            "columns": ATLAS_COLS,
            "rows": ATLAS_ROWS,
            "cell_size": CELL,
            "total_slots": MAX_ATLAS_FRAMES,
            "used_slots": len(assets),
        },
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
