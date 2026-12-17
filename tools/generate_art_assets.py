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
ATLAS_H = 2048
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


TERRAIN_PALETTES = {
    0: {
        "grass_fill": "url(#grassGrad)", "grass_low": "url(#grassLow)",
        "patch_dark": "#3f5731", "patch_mid": "#526b3b", "patch_light": "#6a8450",
        "blade": "#8ea85e", "blade_light": "#b3c57d",
        "flower": "#e2cd7e", "flower_alt": "#d7a568",
        "dirt_main": "#7b6548", "dirt_light": "#9b8060", "dirt_dark": "#5a4934",
        "pebble": "#6c5b45", "road_fill": "url(#roadGrad)", "road_low": "url(#roadLow)",
        "road_track": "#c0a77d", "road_rut": "#3e3429", "road_stone": "#6c5b45",
        "rock_fill": "url(#rockGrad)", "rock_light": "#939286", "rock_mid": "#67675f",
        "rock_dark": "#4e504b", "rock_crack": "#272b27", "rock_lichen": "#77855e",
        "water_fill": "url(#waterGrad)", "water_inner": "#4d8385",
        "water_ripple": "#a9d6d0", "water_ripple_2": "#84bdc0", "water_glint": "#d4efdf",
        "shore_edge": "#b5a275", "shore_inner": "#d1c08d", "shore_grass": "#71885d",
        "shore_pebble": "#8c8775",
    },
    1: {
        "grass_fill": "url(#grassHighland)", "grass_low": "url(#grassHighlandLow)",
        "patch_dark": "#5d5932", "patch_mid": "#736d3d", "patch_light": "#92864e",
        "blade": "#b8a35f", "blade_light": "#d6c07f",
        "flower": "#ecd9a7", "flower_alt": "#c88c59",
        "dirt_main": "#8d6d4d", "dirt_light": "#b08a63", "dirt_dark": "#634b37",
        "pebble": "#806750", "road_fill": "url(#roadHighland)", "road_low": "url(#roadHighlandLow)",
        "road_track": "#d1aa79", "road_rut": "#503c2c", "road_stone": "#796044",
        "rock_fill": "url(#rockHighland)", "rock_light": "#a59784", "rock_mid": "#786d60",
        "rock_dark": "#574d44", "rock_crack": "#312b27", "rock_lichen": "#9a8b61",
        "water_fill": "url(#waterHighland)", "water_inner": "#5b8b93",
        "water_ripple": "#b8d7d1", "water_ripple_2": "#8eb9be", "water_glint": "#e2f0e7",
        "shore_edge": "#b8976d", "shore_inner": "#d6b686", "shore_grass": "#988855",
        "shore_pebble": "#93846e",
    },
}


def _grass_tile(style: str, low: bool = False, theme: int = 0) -> str:
    c = TERRAIN_PALETTES[theme % 2]
    fill = c["grass_low"] if low else c["grass_fill"]
    parts = [_diamond(fill)]
    if low:
        parts.append(f'<polygon points="64,8 113,32 64,56 15,32" fill="{c["patch_light"]}" opacity=".17"/>')
        parts.append(f'<path d="M17,33 Q43,20 63,10 M69,54 Q93,43 112,34" stroke="{c["blade"]}" stroke-width="2.2" opacity=".34" fill="none" stroke-linecap="round"/>')
        if theme == 1:
            parts.append('<path d="M31,28 q4 -7 8 -9 M48,39 q3 -6 8 -8 M81,27 q4 -5 9 -6" stroke="#d8c283" stroke-width="1.8" opacity=".30" fill="none" stroke-linecap="round"/>')
        return "".join(parts)
    parts.append(f'<path d="M11,32 Q38,19 64,9 Q87,19 117,32" stroke="{c["blade_light"]}" stroke-width="2.6" opacity=".22" fill="none" stroke-linecap="round"/>')
    parts.append(f'<path d="M14,37 Q44,52 64,57 Q86,51 114,36" stroke="{c["patch_dark"]}" stroke-width="4" opacity=".20" fill="none" stroke-linecap="round"/>')
    parts.append(f'<ellipse cx="64" cy="33" rx="31" ry="13" fill="{c["patch_mid"]}" opacity=".13"/>')
    if style == "a":
        parts.append(f'<ellipse cx="42" cy="29" rx="17" ry="7" fill="{c["patch_dark"]}" opacity=".48"/>')
        parts.append(f'<path d="M38 31 q-2 -8 3 -13 M44 31 q1 -8 6 -11 M51 32 q0 -6 5 -9" stroke="{c["blade"]}" stroke-width="2" fill="none" stroke-linecap="round"/>')
        parts.append(f'<circle cx="82" cy="37" r="2.8" fill="{c["flower"]}" opacity=".86"/><circle cx="78" cy="25" r="1.7" fill="{c["flower_alt"]}" opacity=".72"/>')
        parts.append(f'<ellipse cx="92" cy="28" rx="4" ry="1.8" fill="{c["patch_dark"]}" opacity=".34"/>')
    elif style == "b":
        parts.append(f'<ellipse cx="80" cy="29" rx="19" ry="7" fill="{c["patch_mid"]}" opacity=".44"/>')
        parts.append(f'<path d="M23 37 q4 -8 10 -4 M31 39 q3 -9 8 -11 M69 22 q4 -6 9 -8 M78 24 q4 -6 10 -7" stroke="{c["blade_light"]}" stroke-width="2" fill="none" stroke-linecap="round"/>')
        parts.append(f'<circle cx="46" cy="24" r="2.5" fill="{c["flower"]}" opacity=".82"/><circle cx="54" cy="41" r="1.8" fill="{c["flower_alt"]}" opacity=".68"/>')
    else:
        parts.append(f'<ellipse cx="64" cy="40" rx="23" ry="7" fill="{c["patch_dark"]}" opacity=".42"/>')
        parts.append(f'<path d="M55 38 q-3 -9 1 -13 M63 39 q0 -10 4 -14 M72 38 q3 -8 7 -9 M84 31 q4 -6 9 -7" stroke="{c["blade"]}" stroke-width="2" fill="none" stroke-linecap="round"/>')
        parts.append(f'<circle cx="39" cy="28" r="2.2" fill="{c["flower_alt"]}" opacity=".74"/><circle cx="95" cy="35" r="2.4" fill="{c["flower"]}" opacity=".78"/>')
    parts.append(f'<path d="M10,35 q13 7 22 11 M89,13 q13 7 27 20" stroke="{c["blade_light"]}" stroke-width="1.4" opacity=".24" fill="none"/>')
    parts.append(f'<path d="M18,36 q8 -6 16 -7 M83,47 q10 -4 20 -9" stroke="{c["patch_dark"]}" stroke-width="1.6" opacity=".20" fill="none"/>')
    return "".join(parts)


def _transition_tile(low: bool = False, theme: int = 0) -> str:
    c = TERRAIN_PALETTES[theme % 2]
    parts = [_diamond(c["grass_low"] if low else c["grass_fill"])]
    if low:
        parts.append(f'<polygon points="18,33 40,21 76,24 110,33 80,46 43,46" fill="{c["dirt_main"]}" opacity=".84"/>')
        parts.append(f'<polygon points="33,32 52,25 78,29 95,34 73,40 48,39" fill="{c["dirt_light"]}" opacity=".52"/>')
        parts.append(f'<path d="M25,42 q8 -4 17 -1 M79,19 q8 -4 16 0" stroke="{c["blade"]}" stroke-width="2.1" opacity=".45" fill="none" stroke-linecap="round"/>')
        return "".join(parts)
    parts.append(f'<path d="M15,33 Q34,18 56,21 Q82,26 113,33 Q88,47 63,46 Q36,45 15,33 Z" fill="{c["dirt_dark"]}" opacity=".56"/>')
    parts.append(f'<path d="M23,32 Q40,22 58,26 Q79,30 104,33 Q80,42 61,41 Q40,40 23,32 Z" fill="{c["dirt_main"]}" opacity=".88"/>')
    parts.append(f'<path d="M34,31 Q49,26 62,29 Q78,32 92,33 Q70,37 55,36 Q43,35 34,31 Z" fill="{c["dirt_light"]}" opacity=".64"/>')
    parts.append(f'<path d="M23,43 q6 -5 13 -2 M33,21 q6 -4 12 -1 M76,17 q7 -4 14 0 M96,41 q6 -4 12 -1" stroke="{c["blade"]}" stroke-width="2" opacity=".62" fill="none" stroke-linecap="round"/>')
    parts.append(f'<circle cx="80" cy="40" r="2.2" fill="{c["pebble"]}" opacity=".78"/><circle cx="47" cy="21" r="1.7" fill="{c["pebble"]}" opacity=".72"/><circle cx="102" cy="30" r="1.5" fill="{c["pebble"]}" opacity=".64"/>')
    parts.append(f'<path d="M48,35 l10 2 M71,25 l7 2" stroke="{c["dirt_dark"]}" stroke-width="1.4" opacity=".55" stroke-linecap="round"/>')
    return "".join(parts)


def _road_tile(low: bool = False, theme: int = 0) -> str:
    c = TERRAIN_PALETTES[theme % 2]
    fill = c["road_low"] if low else c["road_fill"]
    parts = [_diamond(fill)]
    if low:
        parts.append(f'<path d="M14,34 Q42,25 64,28 Q88,32 114,33" stroke="{c["road_track"]}" stroke-width="4.2" opacity=".27" fill="none" stroke-linecap="round"/>')
        parts.append(f'<path d="M25,39 Q64,34 102,37" stroke="{c["road_rut"]}" stroke-width="2" opacity=".36" fill="none"/>')
        return "".join(parts)
    parts.append(f'<path d="M8,34 Q31,24 48,28 Q68,33 86,34 Q106,36 121,31" stroke="{c["road_track"]}" stroke-width="4.5" opacity=".38" fill="none" stroke-linecap="round"/>')
    parts.append(f'<path d="M15,39 Q38,34 56,37 M70,27 Q93,25 114,27" stroke="{c["road_rut"]}" stroke-width="2.4" opacity=".50" fill="none" stroke-linecap="round"/>')
    parts.append(f'<path d="M10,30 Q24,29 34,31 M92,39 Q106,38 119,34" stroke="{c["road_track"]}" stroke-width="2" opacity=".28" fill="none"/>')
    parts.append(f'<ellipse cx="38" cy="35" rx="4.2" ry="2.1" fill="{c["road_stone"]}"/><ellipse cx="88" cy="37" rx="5.2" ry="2.3" fill="{c["road_stone"]}"/><ellipse cx="63" cy="25" rx="2.8" ry="1.5" fill="{c["road_stone"]}" opacity=".78"/>')
    parts.append(f'<circle cx="55" cy="22" r="2" fill="{c["road_track"]}" opacity=".62"/><circle cx="105" cy="30" r="1.8" fill="{c["road_track"]}" opacity=".58"/><circle cx="20" cy="38" r="1.6" fill="{c["road_rut"]}" opacity=".45"/>')
    parts.append(f'<path d="M27,44 q8 -3 15 -1 M82,19 q7 -3 15 0" stroke="{c["blade"]}" stroke-width="1.8" opacity=".34" fill="none" stroke-linecap="round"/>')
    return "".join(parts)


def _rock_tile(low: bool = False, theme: int = 0) -> str:
    c = TERRAIN_PALETTES[theme % 2]
    parts = [_diamond(c["rock_low"] if low else c["rock_fill"])] if "rock_low" in c else [_diamond(c["rock_fill"])]
    if low:
        parts.append(f'<polygon points="22,36 39,20 69,15 95,27 108,37 85,49 56,52 34,46" fill="{c["rock_mid"]}" opacity=".88"/>')
        parts.append(f'<polygon points="39,20 69,15 78,30 50,35 31,31" fill="{c["rock_light"]}" opacity=".58"/>')
        parts.append(f'<path d="M50,35 L62,44 L83,40" stroke="{c["rock_crack"]}" stroke-width="2" fill="none" opacity=".7"/>')
        return "".join(parts)
    parts.append(f'<polygon points="20,36 36,18 67,13 95,25 111,36 87,51 57,54 32,47" fill="{c["rock_mid"]}" opacity=".90"/>')
    parts.append(f'<polygon points="36,18 67,13 78,29 50,35 29,31" fill="{c["rock_light"]}" opacity=".58"/>')
    parts.append(f'<polygon points="67,13 95,25 87,40 78,29" fill="{c["rock_dark"]}" opacity=".62"/>')
    parts.append(f'<polygon points="29,31 50,35 44,49 24,42" fill="{c["rock_mid"]}" opacity=".76"/>')
    parts.append(f'<polygon points="78,29 87,40 98,45 96,26" fill="{c["rock_dark"]}" opacity=".38"/>')
    parts.append(f'<path d="M48,35 L59,45 L84,40 M67,14 L79,30 M37,22 L49,29 M58,49 L75,46" stroke="{c["rock_crack"]}" stroke-width="1.8" opacity=".76" fill="none" stroke-linecap="round"/>')
    parts.append(f'<circle cx="39" cy="38" r="4.1" fill="{c["rock_lichen"]}" opacity=".45"/><circle cx="89" cy="43" r="3.2" fill="{c["rock_lichen"]}" opacity=".40"/>')
    parts.append(f'<path d="M26,43 q10 4 20 4 M84,19 q9 4 15 9" stroke="{c["rock_light"]}" stroke-width="1.4" opacity=".35" fill="none"/>')
    return "".join(parts)


def _water_tile(low: bool = False, theme: int = 0) -> str:
    c = TERRAIN_PALETTES[theme % 2]
    fill = c["water_low"] if low and "water_low" in c else c["water_fill"]
    parts = [_diamond(fill)]
    if low:
        parts.append(f'<polygon points="15,32 64,9 113,32 64,55" fill="{c["water_inner"]}" opacity=".22"/>')
        parts.append(f'<path d="M20,34 Q33,28 46,34 T73,34 T104,33" stroke="{c["water_ripple"]}" stroke-width="2.2" opacity=".52" fill="none" stroke-linecap="round"/>')
        parts.append(f'<path d="M34,42 q10 -4 20 0 M76,24 q8 -3 17 0" stroke="{c["water_ripple_2"]}" stroke-width="1.7" opacity=".40" fill="none"/>')
        return "".join(parts)
    parts.append(f'<polygon points="12,32 64,7 116,32 64,57" fill="{c["water_inner"]}" opacity=".26"/>')
    parts.append(f'<path d="M16,33 Q30,26 44,33 T72,33 T100,33 T114,31" stroke="{c["water_ripple"]}" stroke-width="2.2" opacity=".55" fill="none" stroke-linecap="round"/>')
    parts.append(f'<path d="M28,43 Q43,37 58,43 T86,43 M36,22 Q48,17 60,22 T88,21" stroke="{c["water_ripple_2"]}" stroke-width="1.8" opacity=".44" fill="none"/>')
    parts.append(f'<path d="M22,29 Q38,24 48,27 M73,49 Q88,45 104,40" stroke="{c["water_inner"]}" stroke-width="2" opacity=".42" fill="none"/>')
    parts.append(f'<circle cx="77" cy="37" r="2.1" fill="{c["water_glint"]}" opacity=".66"/><circle cx="39" cy="30" r="1.5" fill="{c["water_glint"]}" opacity=".54"/><circle cx="96" cy="27" r="1.4" fill="{c["water_glint"]}" opacity=".50"/>')
    return "".join(parts)


def _shore_tile(low: bool = False, theme: int = 0) -> str:
    c = TERRAIN_PALETTES[theme % 2]
    parts = [f'<polygon points="64,5 122,32 64,59 6,32" fill="none" stroke="{c["shore_edge"]}" stroke-width="{5.0 if low else 6.4}" opacity="{0.70 if low else 0.80}"/>']
    parts.append(f'<polygon points="64,11 112,32 64,53 16,32" fill="none" stroke="{c["shore_inner"]}" stroke-width="{1.8 if low else 2.3}" opacity=".72"/>')
    if low:
        parts.append(f'<path d="M24,38 q11 6 22 8 M82,15 q12 5 22 14" stroke="{c["shore_grass"]}" stroke-width="2.6" opacity=".46" fill="none" stroke-linecap="round"/>')
        return "".join(parts)
    parts.append(f'<path d="M15,36 q13 8 27 11 M82,11 q14 6 25 16 M22,26 q11 -7 22 -11" stroke="{c["shore_grass"]}" stroke-width="3.2" opacity=".66" fill="none" stroke-linecap="round"/>')
    parts.append(f'<path d="M18,35 Q34,25 45,31 M71,51 Q88,46 108,34" stroke="{c["water_ripple"]}" stroke-width="2.2" opacity=".50" fill="none" stroke-linecap="round"/>')
    parts.append(f'<circle cx="96" cy="41" r="2.5" fill="{c["shore_pebble"]}" opacity=".92"/><circle cx="34" cy="43" r="1.9" fill="{c["shore_pebble"]}" opacity=".86"/><circle cx="72" cy="18" r="1.6" fill="{c["shore_pebble"]}" opacity=".78"/>')
    parts.append(f'<circle cx="53" cy="29" r="1.6" fill="{c["water_glint"]}" opacity=".62"/><circle cx="89" cy="50" r="1.4" fill="{c["water_glint"]}" opacity=".55"/>')
    return "".join(parts)


def _tree(low: bool = False, depleted: bool = False, theme: int = 0) -> str:
    p: list[str] = []
    c = TERRAIN_PALETTES[theme % 2]
    if low and not depleted:
        p.append('<ellipse cx="64" cy="112" rx="32" ry="10" fill="#071008" opacity=".34"/>')
        p.append('<rect x="59" y="72" width="10" height="39" rx="4" fill="#53341f"/>')
        p.append('<polygon points="64,17 98,55 84,57 105,79 86,79 96,96 33,96 43,77 24,77 44,55 31,55" fill="#315136" stroke="#1c3022" stroke-width="2"/>')
        p.append('<polygon points="64,17 91,48 75,48 89,66 61,72 52,53 42,55" fill="#557647" opacity=".72"/>')
        return "".join(p)
    if low and depleted:
        p.append('<ellipse cx="62" cy="112" rx="31" ry="9" fill="#071008" opacity=".32"/>')
        p.append('<path d="M51,92 L49,111 Q62,117 75,111 L72,92 Z" fill="#5b3b23" stroke="#2d1c11" stroke-width="2"/>')
        p.append('<ellipse cx="62" cy="92" rx="12" ry="5" fill="#a0784e" stroke="#2d1c11" stroke-width="1.5"/>')
        p.append('<path d="M78,104 L101,97 L106,104 L81,111 Z" fill="#6b4528" stroke="#2d1c11" stroke-width="1.6"/>')
        return "".join(p)
    if depleted:
        p.append('<ellipse cx="62" cy="112" rx="36" ry="11" fill="#071008" opacity=".32"/>')
        p.append('<path d="M50,91 L48,111 Q62,118 77,111 L73,91 Z" fill="#5b3b23" stroke="#2d1c11" stroke-width="2"/>')
        p.append('<ellipse cx="62" cy="92" rx="13" ry="5.5" fill="#a0784e" stroke="#2d1c11" stroke-width="1.5"/>')
        p.append('<ellipse cx="62" cy="92" rx="7" ry="2.8" fill="none" stroke="#cfa36d" stroke-width="1.3" opacity=".8"/>')
        p.append('<path d="M76,103 L102,95 L108,104 L80,112 Z" fill="#6b4528" stroke="#2d1c11" stroke-width="1.7"/>')
        p.append('<ellipse cx="104" cy="99" rx="5" ry="7" fill="#9a7045" stroke="#2d1c11" stroke-width="1.5"/><ellipse cx="104" cy="99" rx="2.3" ry="3.4" fill="none" stroke="#cfa36d" stroke-width="1.1" opacity=".75"/>')
        p.append('<path d="M33,108 q8 -12 15 -5 M87,113 q5 -8 12 -5" stroke="#788750" stroke-width="2" fill="none" stroke-linecap="round"/>')
        p.append('<circle cx="42" cy="108" r="2.4" fill="#9c754a" opacity=".7"/><circle cx="86" cy="111" r="1.8" fill="#9c754a" opacity=".65"/>')
        return "".join(p)
    p.append('<ellipse cx="64" cy="111" rx="38" ry="12" fill="#061008" opacity=".36"/>')
    p.append('<path d="M57,76 Q54,94 55,110 L73,110 Q75,95 71,76 Z" fill="url(#woodGrad)" stroke="#2a1b10" stroke-width="2"/>')
    p.append('<path d="M61,79 L60,107 M67,82 L68,105" stroke="#b28659" stroke-width="1.8" opacity=".55"/>')
    p.append('<path d="M63,82 L46,58 M65,80 L80,54" stroke="#4c2f19" stroke-width="5" stroke-linecap="round"/>')
    canopy = [
        ('cx="64" cy="48" rx="36" ry="33"', "#2d4b31"),
        ('cx="47" cy="55" rx="25" ry="23"', "#365a36"),
        ('cx="83" cy="53" rx="26" ry="25"', "#223d2b"),
        ('cx="63" cy="35" rx="27" ry="22"', "#4b6d42"),
        ('cx="52" cy="36" rx="17" ry="16"', "#668854"),
        ('cx="75" cy="29" rx="15" ry="13"', "#58794a"),
        ('cx="86" cy="39" rx="12" ry="10"', "#46663f"),
    ]
    for attrs, fill in canopy:
        p.append(f'<ellipse {attrs} fill="{fill}" stroke="#1a2d20" stroke-width="1.5"/>')
    p.append('<path d="M29,54 q4 -12 14 -18 M47,28 q11 -7 24 -3 M82,36 q12 6 15 17" stroke="#98b377" stroke-width="2.3" opacity=".46" fill="none" stroke-linecap="round"/>')
    p.append('<path d="M38,49 q5 -7 12 -9 M66,27 q7 -3 13 2 M79,57 q6 -3 12 0" stroke="#b5cc8e" stroke-width="1.8" opacity=".42" fill="none" stroke-linecap="round"/>')
    p.append('<path d="M58,105 q7 5 14 0 M60,94 q5 3 10 0" stroke="#d1a676" stroke-width="1.6" opacity=".5" fill="none"/>')
    p.append('<path d="M76,104 L98,99 L101,106 L79,111 Z" fill="#6f492b" stroke="#2d1c11" stroke-width="1.6"/>')
    p.append('<ellipse cx="99" cy="102" rx="4.5" ry="6.5" fill="#a4794c" stroke="#2d1c11" stroke-width="1.4"/>')
    p.append('<path d="M35,109 q5 -10 11 -4 M87,113 q4 -7 9 -3" stroke="#7d8d55" stroke-width="2" fill="none" stroke-linecap="round"/>')
    p.append('<circle cx="45" cy="55" r="2.2" fill="#d1a65e" opacity=".55"/><circle cx="73" cy="43" r="1.8" fill="#d1a65e" opacity=".48"/>')
    return "".join(p)


def _food_bush(depleted: bool = False, low: bool = False, theme: int = 0) -> str:
    c = TERRAIN_PALETTES[theme % 2]
    p: list[str] = ['<ellipse cx="64" cy="108" rx="39" ry="11" fill="#061008" opacity=".32"/>']
    if low and not depleted:
        p.append('<path d="M34,99 Q27,78 46,65 Q60,52 78,62 Q99,64 104,84 Q111,102 90,106 Q66,114 34,99 Z" fill="#35583a" stroke="#1c3223" stroke-width="2.2"/>')
        for x, y in [(47, 82), (64, 72), (84, 84), (60, 96)]:
            p.append(f'<circle cx="{x}" cy="{y}" r="5" fill="#b83a2e" stroke="#5c1915" stroke-width="1.3"/>')
        return "".join(p)
    if depleted:
        if low:
            for x, y, rx, ry in [(45, 88, 20, 12), (72, 85, 24, 15)]:
                p.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="#5e5c3f" stroke="#302f24" stroke-width="1.7"/>')
            p.append('<path d="M37,90 L60,96 M74,79 L96,96 M53,104 L72,99" stroke="#3a3325" stroke-width="2.4" stroke-linecap="round"/>')
            return "".join(p)
        for x, y, rx, ry in [(43, 88, 19, 11), (69, 84, 23, 14), (88, 94, 18, 10)]:
            p.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="#655f42" stroke="#302f24" stroke-width="1.7"/>')
        p.append('<path d="M38,91 Q51,82 66,89 M73,77 Q87,82 97,95 M53,105 Q64,98 77,103" stroke="#9b8d62" stroke-width="2" opacity=".7" fill="none" stroke-linecap="round"/>')
        p.append('<path d="M48,106 L43,112 M78,107 L84,113" stroke="#4b3b29" stroke-width="1.8" stroke-linecap="round"/>')
        p.append('<ellipse cx="58" cy="110" rx="4" ry="2.3" fill="#b18a58" stroke="#5b4328" stroke-width="1"/><ellipse cx="91" cy="109" rx="3.3" ry="2" fill="#a67e50" stroke="#5b4328" stroke-width="1"/>')
        p.append('<path d="M35,100 q8 -12 15 -6 M87,104 q5 -8 12 -4" stroke="#7c8d55" stroke-width="2" fill="none" stroke-linecap="round"/>')
        return "".join(p)
    p.append('<path d="M36,99 Q28,79 46,67 Q58,53 76,61 Q96,61 103,82 Q112,101 92,105 Q66,114 36,99 Z" fill="#35583a" stroke="#1c3223" stroke-width="2"/>')
    p.append('<path d="M42,87 Q53,65 71,66 Q87,64 96,83 Q77,78 64,93 Q51,87 42,87 Z" fill="#507a49" opacity=".78"/>')
    p.append('<path d="M48,78 Q58,65 72,62 M69,91 Q85,81 98,86" stroke="#94bd72" stroke-width="2" opacity=".55" fill="none" stroke-linecap="round"/>')
    for x, y in [(47, 82), (62, 72), (78, 76), (89, 89), (58, 94), (74, 96), (42, 96), (94, 80)]:
        p.append(f'<circle cx="{x}" cy="{y}" r="5.4" fill="#b83a2e" stroke="#5c1915" stroke-width="1.4"/>')
        p.append(f'<circle cx="{x-1.6}" cy="{y-1.8}" r="1.5" fill="#f08d68" opacity=".78"/>')
    p.append('<path d="M38,91 q10 -14 23 -19 M62,66 q10 -4 19 2" stroke="#9cc57a" stroke-width="2" opacity=".5" fill="none" stroke-linecap="round"/>')
    p.append('<path d="M52,108 q10 -7 20 -2" stroke="#7c8d55" stroke-width="2" fill="none"/>')
    return "".join(p)


def _gold_mine(low: bool = False, depleted: bool = False, theme: int = 0) -> str:
    p: list[str] = ['<ellipse cx="64" cy="111" rx="45" ry="12" fill="#061008" opacity=".35"/>']
    if low:
        p.append('<polygon points="26,102 40,62 66,42 91,58 108,100 83,112 48,113" fill="#565952" stroke="#252824" stroke-width="2.4"/>')
        if not depleted:
            p.append('<polygon points="53,60 68,51 76,70 63,82 51,75" fill="#d5a83f"/><polygon points="82,76 93,83 90,100 77,96" fill="#b5852e"/>')
        else:
            p.append('<path d="M49,66 L62,78 L75,68 M70,94 L88,87" stroke="#30342f" stroke-width="2" fill="none"/>')
        return "".join(p)
    p.append('<polygon points="20,102 38,68 57,54 76,62 91,49 111,89 97,112 55,117 32,111" fill="#5c5e57" stroke="#252824" stroke-width="2.2"/>')
    p.append('<polygon points="38,68 57,54 70,73 54,88 32,88" fill="#86877d" opacity=".75"/>')
    p.append('<polygon points="91,49 111,89 97,112 87,96 80,72 76,62" fill="#454943" opacity=".76"/>')
    p.append('<polygon points="32,91 55,88 66,105 45,113 26,104" fill="#6d6f66" opacity=".72"/>')
    if depleted:
        p.append('<path d="M42,68 L57,79 L75,67 M69,93 L86,84 M38,101 L56,107 M83,72 L94,88" stroke="#30342f" stroke-width="2.2" fill="none" opacity=".86"/>')
        p.append('<path d="M48,87 l9 -4 M76,99 l8 -4" stroke="#8a7b65" stroke-width="2" opacity=".65"/>')
        p.append('<circle cx="64" cy="86" r="2.6" fill="#8e7a52" opacity=".5"/><circle cx="94" cy="101" r="2" fill="#8e7a52" opacity=".5"/>')
        p.append('<circle cx="29" cy="108" r="2.2" fill="#7c5f3b" opacity=".65"/><circle cx="97" cy="111" r="1.8" fill="#7c5f3b" opacity=".6"/>')
    else:
        for pts in ["50,65 63,58 69,73 58,82 47,77", "78,75 89,72 94,87 82,94 74,87", "39,95 51,90 57,104 44,108", "86,100 97,94 103,105 91,111"]:
            p.append(f'<polygon points="{pts}" fill="#d7aa42" stroke="#654a1d" stroke-width="1.5"/>')
            p.append(f'<polygon points="{pts}" fill="#f4d374" opacity=".34" transform="translate(-2 -2) scale(.55)"/>')
        p.append('<path d="M38,72 L57,58 M82,63 L99,84" stroke="#d0b270" stroke-width="2" opacity=".55"/>')
        p.append('<circle cx="61" cy="65" r="2.2" fill="#fff0a2" opacity=".72"/><circle cx="87" cy="82" r="2" fill="#fff0a2" opacity=".65"/><circle cx="51" cy="98" r="1.7" fill="#fff0a2" opacity=".6"/>')
    return "".join(p)


def _natural_rock(large: bool = False, low: bool = False, theme: int = 0) -> str:
    c = TERRAIN_PALETTES[theme % 2]
    p: list[str] = ['<ellipse cx="64" cy="111" rx="40" ry="10" fill="#061008" opacity=".32"/>']
    rock_mid = c["rock_mid"] if theme == 0 else "#7a6d5d"
    rock_light = c["rock_light"] if theme == 0 else "#a7957d"
    rock_dark = c["rock_dark"] if theme == 0 else "#564b40"
    if low:
        p.append(f'<polygon points="20,105 38,63 63,40 88,55 111,103 83,115 45,116" fill="{rock_mid}" stroke="#252925" stroke-width="2.2"/>')
        p.append(f'<polygon points="38,63 63,40 72,65 52,79 32,78" fill="{rock_light}" opacity=".62"/>')
        return "".join(p)
    if large:
        p.append(f'<polygon points="14,104 33,62 61,35 88,50 115,101 90,117 43,119" fill="{rock_mid}" stroke="#252925" stroke-width="2.2"/>')
        p.append(f'<polygon points="33,62 61,35 73,61 55,80 29,80" fill="{rock_light}" opacity=".72"/>')
        p.append(f'<polygon points="88,50 115,101 93,108 72,71" fill="{rock_dark}" opacity=".78"/>')
        p.append(f'<path d="M54,79 L68,95 L92,90 M37,86 L48,83 M62,48 L72,62" stroke="{c["rock_crack"]}" stroke-width="2.1" fill="none"/>')
        if theme == 1:
            p.append('<path d="M27,92 L50,85 M76,61 L100,79 M41,102 L68,108" stroke="#d2b27f" stroke-width="2" opacity=".42" fill="none" stroke-linecap="round"/>')
            p.append('<path d="M48,119 q8 -12 15 -5 M88,116 q5 -7 11 -4" stroke="#a08f5e" stroke-width="2" fill="none" stroke-linecap="round"/>')
        else:
            p.append('<circle cx="39" cy="86" r="7" fill="#77865d" opacity=".46"/><circle cx="92" cy="97" r="6" fill="#677a52" opacity=".42"/><path d="M43,117 q8 -11 16 -5 M87,114 q5 -7 11 -4" stroke="#7b8e59" stroke-width="2" fill="none" stroke-linecap="round"/>')
    else:
        p.append(f'<ellipse cx="65" cy="102" rx="39" ry="20" fill="{rock_mid}" stroke="#252925" stroke-width="2"/>')
        p.append(f'<ellipse cx="54" cy="91" rx="25" ry="15" fill="{rock_light}" opacity=".66"/>')
        p.append(f'<ellipse cx="83" cy="105" rx="21" ry="12" fill="{rock_dark}" opacity=".76"/>')
        p.append(f'<path d="M42,99 Q55,92 67,99 M72,90 Q82,86 91,92" stroke="{c["rock_crack"]}" stroke-width="1.8" opacity=".45" fill="none"/>')
        if theme == 1:
            p.append('<path d="M33,101 Q55,94 78,101 M48,109 Q67,103 87,110" stroke="#d2b27f" stroke-width="1.8" opacity=".38" fill="none" stroke-linecap="round"/>')
        else:
            p.append('<ellipse cx="42" cy="99" rx="8" ry="4" fill="#74845b" opacity=".5"/><ellipse cx="89" cy="103" rx="7" ry="3.5" fill="#65764e" opacity=".44"/>')
    for x, y, r in [(29, 108, 7), (96, 113, 5), (82, 116, 4)]:
        p.append(f'<ellipse cx="{x}" cy="{y}" rx="{r}" ry="{r*0.55}" fill="{c["pebble"]}" stroke="#2c302c" stroke-width="1.4"/>')
    return "".join(p)


def _gather_spark() -> str:
    p = ['<circle cx="48" cy="32" r="24" fill="none" stroke="#f4d26f" stroke-width="3" opacity=".85"/>']
    p.append('<circle cx="48" cy="32" r="16" fill="none" stroke="#fff2b2" stroke-width="1.6" opacity=".62"/>')
    p.append('<circle cx="48" cy="32" r="26" fill="#f8da73" opacity=".08"/>')
    for cx, cy, r in [(48, 7, 3.2), (70, 20, 2.3), (78, 39, 2), (27, 17, 2.2), (19, 39, 1.8), (67, 52, 1.8)]:
        p.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#ffe38a" opacity=".9"/>')
    p.append('<path d="M48 19 L51 29 L61 32 L51 35 L48 45 L45 35 L35 32 L45 29 Z" fill="#ffe58c" opacity=".9"/>')
    p.append('<path d="M48 14 L50 25 M18 32 L29 32 M67 32 L78 32 M48 39 L48 50" stroke="#fff5c2" stroke-width="1.6" stroke-linecap="round" opacity=".72"/>')
    return "".join(p)


def _decor_tuft() -> str:
    return (
        '<ellipse cx="48" cy="55" rx="25" ry="6" fill="#0b160c" opacity=".22"/>'
        '<path d="M30 54 Q27 39 34 27 M40 54 Q38 34 44 20 M48 54 Q48 35 53 19 M57 54 Q61 38 67 28 '
        'M38 54 Q36 42 39 33 M53 54 Q56 42 61 34" stroke="#8ea65e" stroke-width="2.8" '
        'fill="none" stroke-linecap="round"/>'
        '<path d="M34 29 Q39 24 43 25 M53 22 Q58 18 62 20" stroke="#b9cb83" stroke-width="1.8" fill="none" stroke-linecap="round" opacity=".7"/>'
        '<circle cx="34" cy="25" r="2.2" fill="#d3bd78"/><circle cx="52" cy="18" r="2" fill="#d3bd78"/><circle cx="67" cy="26" r="1.7" fill="#d3bd78" opacity=".85"/>'
    )


def _decor_pebbles() -> str:
    return (
        '<ellipse cx="48" cy="50" rx="38" ry="9" fill="#0b160c" opacity=".20"/>'
        '<ellipse cx="32" cy="42" rx="14" ry="8.5" fill="#77786f" stroke="#353831" stroke-width="1.5"/>'
        '<ellipse cx="59" cy="45" rx="17" ry="9.5" fill="#656860" stroke="#353831" stroke-width="1.5"/>'
        '<ellipse cx="48" cy="52" rx="9" ry="5" fill="#8a8a80"/>'
        '<ellipse cx="75" cy="39" rx="6" ry="4" fill="#818278" stroke="#3d4039" stroke-width="1.1"/>'
        '<path d="M25 39 Q32 35 40 38 M53 41 Q61 37 69 42" stroke="#b0b0a3" stroke-width="1.3" opacity=".55" fill="none"/>'
        '<path d="M24 53 q5 -6 11 -2 M61 54 q5 -5 11 -2" stroke="#778757" stroke-width="1.8" fill="none" stroke-linecap="round"/>'
    )


def _decor_flowers() -> str:
    p: list[str] = ['<ellipse cx="48" cy="55" rx="30" ry="6" fill="#0b160c" opacity=".18"/>']
    p.append('<path d="M24 55 Q28 42 33 32 M46 56 Q47 41 50 27 M68 55 Q72 42 77 35" stroke="#6c8d4e" stroke-width="2.2" fill="none" stroke-linecap="round"/>')
    p.append('<path d="M34 43 Q27 39 24 43 M50 40 Q57 35 62 38 M76 44 Q82 40 88 43" stroke="#7d9f5d" stroke-width="1.8" fill="none" stroke-linecap="round"/>')
    for x, y, col in [(33, 30, "#e6c86c"), (50, 24, "#e8dda8"), (77, 32, "#d99272"), (61, 43, "#dfbd72")]:
        for dx, dy in [(-4, 0), (4, 0), (0, -4), (0, 4)]:
            p.append(f'<ellipse cx="{x+dx}" cy="{y+dy}" rx="3.0" ry="2.4" fill="{col}"/>')
        p.append(f'<circle cx="{x}" cy="{y}" r="2.1" fill="#7a5324"/>')
    return "".join(p)


def _decor_dry_grass() -> str:
    p: list[str] = ['<ellipse cx="48" cy="56" rx="27" ry="5.5" fill="#0b1009" opacity=".20"/>']
    p.append('<path d="M27 55 Q24 38 31 24 M37 55 Q35 33 43 18 M48 55 Q49 34 55 20 M59 55 Q64 38 71 27 M42 55 Q42 42 46 32 M56 54 Q59 42 65 34" stroke="#b6a05d" stroke-width="2.6" fill="none" stroke-linecap="round"/>')
    p.append('<path d="M31 26 Q36 21 40 23 M44 20 Q49 17 54 20 M70 28 Q75 25 79 28" stroke="#d8c17b" stroke-width="1.8" fill="none" stroke-linecap="round" opacity=".8"/>')
    p.append('<circle cx="31" cy="23" r="2.2" fill="#dcc783"/><circle cx="48" cy="17" r="2.1" fill="#dcc783"/><circle cx="70" cy="25" r="1.9" fill="#dcc783"/>')
    p.append('<ellipse cx="65" cy="53" rx="6" ry="3" fill="#8a775c" stroke="#3c3429" stroke-width="1.2"/>')
    return "".join(p)


def _decor_shrubs() -> str:
    p: list[str] = ['<ellipse cx="48" cy="56" rx="33" ry="7" fill="#0b1009" opacity=".20"/>']
    p.append('<ellipse cx="31" cy="46" rx="16" ry="10" fill="#5b6038" stroke="#2d321f" stroke-width="1.8"/>')
    p.append('<ellipse cx="61" cy="44" rx="20" ry="13" fill="#676c3e" stroke="#2d321f" stroke-width="1.8"/>')
    p.append('<ellipse cx="48" cy="36" rx="15" ry="10" fill="#7b7d47" stroke="#303420" stroke-width="1.6"/>')
    p.append('<path d="M22 46 Q31 39 41 43 M50 37 Q62 31 74 39 M42 51 Q54 46 66 50" stroke="#a6a262" stroke-width="1.9" fill="none" stroke-linecap="round" opacity=".7"/>')
    p.append('<path d="M34 55 L29 60 M58 56 L63 61 M47 50 L45 58" stroke="#594a31" stroke-width="2" fill="none" stroke-linecap="round"/>')
    p.append('<circle cx="31" cy="41" r="2.2" fill="#bf784f" opacity=".8"/><circle cx="62" cy="36" r="2" fill="#c18756" opacity=".8"/><circle cx="72" cy="47" r="1.7" fill="#bf784f" opacity=".72"/>')
    return "".join(p)


def _building_sprite_base(kind: str, state: str) -> str:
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


def _building_normal_polish(kind: str) -> str:
    p: list[str] = [
        '<path d="M18,111 Q64,123 110,111" stroke="#d6bf86" stroke-width="1.6" opacity=".22" fill="none" stroke-linecap="round"/>',
    ]
    highlight = {
        "main_base": '<path d="M45,49 L65,29 L85,49" stroke="#d2d8c9" stroke-width="1.5" opacity=".24" fill="none"/><path d="M57,92 V109" stroke="#d7b16e" stroke-width="1.2" opacity=".28"/>',
        "house": '<path d="M24,80 L64,45 L104,80" stroke="#d7b07b" stroke-width="1.5" opacity=".25" fill="none"/><circle cx="66" cy="100" r="2.2" fill="#e9c979" opacity=".45"/>',
        "barracks": '<path d="M25,62 L64,38 L103,62" stroke="#d7b07b" stroke-width="1.5" opacity=".26" fill="none"/><path d="M79,87 L101,81" stroke="#e4d7b4" stroke-width="1.2" opacity=".32"/>',
        "tower": '<path d="M46,52 L64,42 L82,52" stroke="#cfd8cb" stroke-width="1.4" opacity=".28" fill="none"/><path d="M50,66 V88" stroke="#d7b16e" stroke-width="1.2" opacity=".25"/>',
        "stable": '<path d="M27,64 L64,41 L101,64" stroke="#d9b17a" stroke-width="1.5" opacity=".25" fill="none"/><path d="M41,92 q4 -5 9 -1 M80,91 q4 -5 9 -1" stroke="#d9c184" stroke-width="1.6" opacity=".38" fill="none" stroke-linecap="round"/>',
        "siege_workshop": '<path d="M21,67 L64,42 L107,67" stroke="#d6ae78" stroke-width="1.5" opacity=".25" fill="none"/><circle cx="61" cy="86" r="2.1" fill="#ffd27b" opacity=".55"/>',
    }
    p.append(highlight.get(kind, ""))
    return "".join(p)


def _building_damage_fx(kind: str) -> str:
    p: list[str] = [
        '<path d="M30,78 L39,86 L34,95 L45,100 M84,70 L76,81 L88,89" stroke="#241f19" stroke-width="2.3" fill="none" stroke-linecap="round"/>',
        '<path d="M24,109 L34,101 L45,106 L53,102 L60,111 L24,111 Z" fill="#6e685c" opacity=".76"/>',
        '<circle cx="27" cy="108" r="4.4" fill="#77786f"/><polygon points="96,104 106,100 112,108 99,113" fill="#5e4329" stroke="#2c1e13" stroke-width="1.3"/>',
        '<path d="M40,74 l7 6 -3 7 8 4 M83,76 l-5 7 6 5" stroke="#2d251e" stroke-width="1.4" opacity=".72" fill="none"/>',
    ]
    effects = {
        "main_base": '<polygon points="65,27 79,38 72,50 62,45 55,39" fill="#1b211d" opacity=".78"/><path d="M77,37 Q85,27 82,18 Q91,25 89,38 Q96,30 99,20" stroke="#8d897d" stroke-width="4" opacity=".30" fill="none" stroke-linecap="round"/><circle cx="79" cy="39" r="3.2" fill="#f2a34f" opacity=".82"/><circle cx="72" cy="45" r="2.2" fill="#ffd17d" opacity=".78"/>',
        "house": '<polygon points="55,52 71,56 65,68 54,63" fill="#1c211d" opacity=".76"/><path d="M70,48 Q79,38 76,28 Q84,34 83,48 Q90,40 91,33" stroke="#938b7e" stroke-width="3.6" opacity=".30" fill="none" stroke-linecap="round"/><path d="M88,91 L101,96 L97,105 L85,99 Z" fill="#6c4b2f" stroke="#2b1d12" stroke-width="1.3"/><circle cx="71" cy="52" r="2.8" fill="#f2a34f" opacity=".8"/>',
        "barracks": '<polygon points="47,50 61,53 66,66 55,61 43,68 38,58" fill="#1b211d" opacity=".75"/><path d="M54,47 Q62,35 59,25 Q68,31 66,45 Q73,39 75,31" stroke="#918a7d" stroke-width="3.6" opacity=".30" fill="none" stroke-linecap="round"/><path d="M36,27 L54,33 L48,42 L39,39 Z" fill="#6f3d2d" stroke="#3a2018" stroke-width="1.2"/><circle cx="60" cy="50" r="2.6" fill="#f2a34f" opacity=".8"/>',
        "tower": '<polygon points="65,39 82,49 78,58 68,51 59,53" fill="#1b211d" opacity=".78"/><path d="M74,42 Q82,32 80,23 Q88,29 87,43 Q94,36 96,29" stroke="#938d80" stroke-width="3.6" opacity=".30" fill="none" stroke-linecap="round"/><circle cx="76" cy="45" r="2.8" fill="#f2a34f" opacity=".82"/>',
        "stable": '<polygon points="51,56 68,60 63,70 50,65" fill="#1b211d" opacity=".70"/><path d="M76,44 Q84,34 81,25 Q89,31 88,45 Q95,39 96,32" stroke="#958d7d" stroke-width="3.4" opacity=".28" fill="none" stroke-linecap="round"/><path d="M45,100 L58,94 M42,105 L58,99" stroke="#9c7646" stroke-width="3" stroke-linecap="round"/><circle cx="71" cy="55" r="2.5" fill="#f2a34f" opacity=".78"/>',
        "siege_workshop": '<polygon points="52,50 68,56 63,67 50,61" fill="#1b211d" opacity=".76"/><path d="M90,39 L94,25 L99,25 L97,40" fill="#777265" stroke="#34312b" stroke-width="1.3"/><path d="M94,23 Q100,16 97,9 Q106,15 103,25" stroke="#918b7f" stroke-width="3.6" opacity=".31" fill="none" stroke-linecap="round"/><circle cx="74" cy="53" r="2.6" fill="#f2a34f" opacity=".82"/><path d="M29,92 l8 -4 4 7 -8 4 Z" fill="#80613d" opacity=".8"/>',
    }
    p.append(effects.get(kind, ""))
    return "".join(p)


def _building_construct_fx(kind: str) -> str:
    p: list[str] = [
        '<path d="M31,101 L62,91 L98,101" stroke="#d8c69a" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
        '<path d="M39,91 L47,87 M79,86 L88,90" stroke="#a47e4e" stroke-width="2" stroke-linecap="round"/>',
        '<rect x="21" y="103" width="26" height="5" rx="1.5" fill="#8d673d" stroke="#3b2918" stroke-width="1.1"/>',
        '<rect x="83" y="105" width="24" height="5" rx="1.5" fill="#6f4e2f" stroke="#352516" stroke-width="1.1"/>',
        '<circle cx="28" cy="102" r="2.1" fill="#e7c982" opacity=".7"/><circle cx="95" cy="104" r="1.7" fill="#e7c982" opacity=".65"/>',
        '<path d="M64,56 L64,86 M58,60 L70,60" stroke="#caa66e" stroke-width="1.8" opacity=".8" fill="none" stroke-linecap="round"/>',
        '<path d="M63,70 L58,65 L68,65 Z" fill="#d3b173" stroke="#5a4226" stroke-width="1.1"/>',
    ]
    per_kind = {
        "main_base": '<path d="M23,59 L23,104 M105,58 L105,104 M24,73 L64,49 L104,73 M24,86 L104,86" stroke="#b58b58" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
        "house": '<path d="M29,69 L48,59 M28,82 L49,70 M89,67 L104,75 M88,80 L104,89" stroke="#b58b58" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
        "barracks": '<path d="M27,79 L55,63 M26,92 L57,74 M78,65 L101,76 M76,80 L101,92" stroke="#b58b58" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
        "tower": '<path d="M45,78 L45,107 M84,78 L84,107 M45,87 L64,76 L84,87 M45,97 L84,97" stroke="#b58b58" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
        "stable": '<path d="M25,75 L49,63 M25,88 L49,75 M85,68 L104,78 M84,82 L104,93" stroke="#b58b58" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
        "siege_workshop": '<path d="M25,74 L53,61 M25,88 L54,73 M80,64 L103,76 M80,80 L104,92" stroke="#b58b58" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
    }
    p.append(per_kind.get(kind, ""))
    return "".join(p)


def _building_sprite(kind: str, state: str) -> str:
    body = _building_sprite_base(kind, state)
    if state == "damaged":
        body += _building_damage_fx(kind)
    elif state == "constructing":
        body += _building_construct_fx(kind)
    else:
        body += _building_normal_polish(kind)
    return body


def _unit_humanoid(kind: str, state: str, frame: int = 0) -> str:
    if kind in ("light_cavalry", "heavy_cavalry"):
        return _mounted_unit(kind, state, frame)
    if kind == "siege_ram":
        return _siege_ram_sprite(state, frame)
    shadow = '<ellipse cx="64" cy="111" rx="19" ry="6" fill="#061008" opacity=".32"/>'
    if state == "death":
        body = _unit_body(kind, "idle", 0)
        fallen_gear = {
            "swordsman": '<path d="M88 106 L111 96" stroke="#b6bdbb" stroke-width="3" stroke-linecap="round"/><polygon points="109,92 118,98 111,103 104,98" fill="#d6d8c8"/>',
            "archer": '<path d="M90 104 Q105 96 108 110" stroke="#8e673f" stroke-width="2.4" fill="none"/><path d="M102 106 L115 101" stroke="#d7d7c6" stroke-width="1.7"/>',
            "spearman": '<path d="M83 105 L113 93 M108 91 L117 91 L112 99" stroke="#c9c8b6" stroke-width="2.8" stroke-linecap="round" fill="none"/>',
            "worker": '<path d="M89 105 L106 99" stroke="#89643d" stroke-width="3.2" stroke-linecap="round"/><polygon points="104,95 114,99 107,105" fill="#b7c0b7"/>',
        }.get(kind, '<path d="M88 106 L104 110" stroke="#765431" stroke-width="3" stroke-linecap="round"/>')
        death_angle_0 = -32 if kind == "spearman" else 34
        death_angle_1 = -68 if kind == "spearman" else 70
        death_shift_0 = "0 1" if kind == "spearman" else "-3 2"
        death_shift_1 = "0 1" if kind == "spearman" else "-4 1"
        if frame <= 0:
            return shadow + '<ellipse cx="46" cy="110" rx="12" ry="3" fill="#b5a87d" opacity=".22"/>' + f'<g transform="rotate({death_angle_0} 66 101) translate({death_shift_0})">{body}</g>' + fallen_gear + '<circle cx="48" cy="113" r="2.5" fill="#8d8e85"/>'
        return shadow + '<ellipse cx="42" cy="111" rx="16" ry="4" fill="#b5a87d" opacity=".26"/>' + f'<g transform="rotate({death_angle_1} 62 101) translate({death_shift_1})">{body}</g>' + fallen_gear + '<circle cx="46" cy="113" r="3" fill="#8d8e85"/><circle cx="86" cy="114" r="2" fill="#77796f"/>'
    body = _unit_body(kind, state, frame)
    phase = frame % 3
    if state == "hit":
        if frame <= 0:
            return shadow + '<g transform="rotate(-5 64 100) translate(-2 0)">' + body + '</g><polygon points="25,55 34,62 26,70 18,63" fill="#f1b165" opacity=".90"/><circle cx="28" cy="62" r="4" fill="#fff0b0" opacity=".78"/>'
        return shadow + '<ellipse cx="43" cy="111" rx="12" ry="3" fill="#b5a87d" opacity=".22"/><g transform="rotate(4 64 100) translate(2 1)">' + body + '</g><polygon points="38,46 47,52 40,60 32,53" fill="#f1b165" opacity=".88"/><circle cx="41" cy="53" r="3.5" fill="#fff0b0" opacity=".76"/>'
    if state == "idle" and frame > 0:
        bob = -2 if phase == 1 else 1
        return shadow + f'<g transform="translate(0 {bob})">{body}</g>'
    if state == "move":
        if phase == 0:
            return shadow + f'<g transform="rotate(1.5 64 102)">{body}</g>'
        if phase == 1:
            return shadow + '<ellipse cx="31" cy="111" rx="10" ry="3.2" fill="#b5a87d" opacity=".28"/>' + f'<g transform="rotate(-3 64 102) translate(0 -2)">{body}</g>'
        return shadow + '<ellipse cx="94" cy="111" rx="9" ry="3" fill="#b5a87d" opacity=".22"/>' + f'<g transform="rotate(3 64 102) translate(0 0)">{body}</g>'
    if state == "attack":
        shift = [0.0, 3.0, 1.0][phase]
        tilt = [0.0, 1.5, -1.0][phase]
        return shadow + f'<g transform="translate({shift} 0) rotate({tilt} 64 102)">{body}</g>'
    if state == "gather":
        shift = [0.0, -2.0, 2.0][phase]
        tilt = [0.0, -3.0, 4.0][phase]
        return shadow + f'<g transform="translate({shift} 0) rotate({tilt} 64 104)">{body}</g>'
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
        if phase == 0:
            p.append('<path d="M83 82 L94 90 L103 82" stroke="#8b653d" stroke-width="3.5" fill="none" stroke-linecap="round"/>')
            p.append('<path d="M101 78 L109 85 L102 92 L95 85 Z" fill="#b9c0b7" stroke="#3d423d" stroke-width="1.4"/>')
        elif phase == 1:
            p.append('<path d="M83 82 Q96 78 106 78" stroke="#8b653d" stroke-width="3.5" fill="none" stroke-linecap="round"/>')
            p.append('<path d="M104 73 L114 79 L108 87 L99 82 Z" fill="#c4ccc3" stroke="#3d423d" stroke-width="1.4"/>')
            p.append('<path d="M99 68 Q106 73 107 80" stroke="#f4df9e" stroke-width="2.1" fill="none" opacity=".72"/>')
        else:
            p.append('<path d="M83 82 Q95 88 102 96" stroke="#8b653d" stroke-width="3.5" fill="none" stroke-linecap="round"/>')
            p.append('<path d="M99 94 L108 100 L101 108 L92 101 Z" fill="#c4ccc3" stroke="#3d423d" stroke-width="1.4"/>')
            p.append('<circle cx="94" cy="107" r="2" fill="#d6b46a" opacity=".75"/><circle cx="104" cy="105" r="1.5" fill="#a8be6e" opacity=".75"/>')
        p.append('<circle cx="55" cy="94" r="10" fill="#65794d" opacity=".75"/>')
        if phase == 2:
            p.append('<path d="M98 110 q5 -5 10 -1" stroke="#c5a968" stroke-width="1.8" fill="none" stroke-linecap="round" opacity=".75"/>')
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
            if phase == 1:
                p.append('<path d="M73 82 L112 82" stroke="#8c653d" stroke-width="3.8" stroke-linecap="round"/><polygon points="111,77 121,82 111,87" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.4"/>')
                p.append('<path d="M74 79 L86 82" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M100 72 Q112 79 112 91" stroke="#f1dfa4" stroke-width="2.6" fill="none" opacity=".78"/>')
            elif phase == 2:
                p.append('<path d="M74 85 L104 89" stroke="#8c653d" stroke-width="3.8" stroke-linecap="round"/><polygon points="103,84 113,89 104,95" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.4"/>')
                p.append('<path d="M75 82 L86 85" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M99 82 Q108 88 106 98" stroke="#f1dfa4" stroke-width="2.2" fill="none" opacity=".62"/>')
                p.append('<circle cx="98" cy="99" r="2.1" fill="#d4b36e" opacity=".62"/>')
            else:
                p.append('<path d="M74 83 L106 65" stroke="#8c653d" stroke-width="3.8" stroke-linecap="round"/><polygon points="104,60 115,62 108,70 99,67" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.4"/>')
                p.append('<path d="M75 80 L87 79" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M98 66 Q108 73 109 84" stroke="#f1dfa4" stroke-width="2.2" fill="none" opacity=".55"/>')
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
                p.append('<path d="M75 82 L88 76" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M87 56 Q103 74 88 94" stroke="#9b6d3f" stroke-width="3" fill="none"/><path d="M87 56 L88 94" stroke="#e4d6ae" stroke-width="1.5"/><path d="M91 73 L112 69" stroke="#d7d7c6" stroke-width="2.1"/><polygon points="111,65 120,69 111,73" fill="#e4d6ae" stroke="#504a36" stroke-width="1"/><path d="M90 78 L106 76 M92 67 L108 66" stroke="#e4d6ae" stroke-width="1.4" opacity=".65"/>')
            else:
                p.append('<path d="M75 82 L88 76" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M87 56 Q104 74 88 94" stroke="#9b6d3f" stroke-width="3" fill="none"/><path d="M87 56 L86 92 M86 74 L104 74 M102 71 L109 74 L102 78 Z" stroke="#e4d6ae" stroke-width="1.8" fill="#d7d7c6"/>')
        else:
            p.append('<path d="M75 82 L88 76" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/><path d="M83 56 Q96 72 83 91" stroke="#9b6d3f" stroke-width="3" fill="none"/><rect x="79" y="67" width="5" height="20" fill="#8a623a" stroke="#36281a" stroke-width="1.2"/>')
    if state == "hit":
        p.append('<polygon points="44,66 51,72 43,79 37,72" fill="#f1b165" opacity=".9"/><circle cx="47" cy="72" r="4" fill="#fff0b0" opacity=".75"/>')
    return "".join(p)


def _mounted_fallen(kind: str, frame: int = 0) -> str:
    heavy = kind == "heavy_cavalry"
    horse = "#66594e" if heavy else "#97734d"
    tunic = "#687276" if heavy else "#617252"
    helmet = "#9da8a7" if heavy else "#7e8a85"
    shadow = '<ellipse cx="64" cy="113" rx="47" ry="10" fill="#061008" opacity=".34"/>'
    p = [
        '<path d="M36 101 L20 90 M48 106 L32 111 M79 103 L94 111 M88 97 L105 103" stroke="#49331f" stroke-width="5" stroke-linecap="round"/>',
        f'<ellipse cx="61" cy="100" rx="36" ry="13" fill="{horse}" stroke="#32261b" stroke-width="2"/>',
        f'<ellipse cx="100" cy="96" rx="13" ry="9" fill="{horse}" stroke="#32261b" stroke-width="2"/>',
        '<path d="M98 90 L103 84 L108 91" fill="#4f3b27"/>',
        '<path d="M28 98 Q18 102 20 109" stroke="#4b3928" stroke-width="4" fill="none" stroke-linecap="round"/>',
        f'<path d="M42 76 Q54 71 63 77 L61 89 Q50 91 42 86 Z" fill="{tunic}" stroke="#292a25" stroke-width="2"/>',
        '<circle cx="39" cy="76" r="8" fill="#d1a173" stroke="#4c3320" stroke-width="1.7"/>',
        f'<path d="M32 74 Q37 66 47 69 L44 78 Z" fill="{helmet}" stroke="#343a38" stroke-width="1.4"/>',
    ]
    if heavy:
        p.append('<path d="M78 78 L112 66" stroke="#8c653d" stroke-width="4" stroke-linecap="round"/><polygon points="111,60 121,65 113,72 106,67" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.4"/>')
        p.append('<path d="M70 84 Q82 80 91 89 L86 96 Q76 94 68 91 Z" fill="#858d89" stroke="#333a38" stroke-width="1.4"/>')
    else:
        p.append('<path d="M84 76 Q101 74 112 84" stroke="#aeb7b4" stroke-width="3" fill="none" stroke-linecap="round"/>')
    if frame <= 0:
        return shadow + '<ellipse cx="27" cy="108" rx="12" ry="4" fill="#b5a87d" opacity=".24"/>' + f'<g transform="rotate(-5 64 99) translate(-2 1)">{"".join(p)}</g><circle cx="49" cy="112" r="3" fill="#8d8e85"/>'
    return shadow + '<ellipse cx="27" cy="109" rx="16" ry="4.5" fill="#b5a87d" opacity=".28"/>' + f'<g transform="rotate(-13 62 102) translate(-5 4)">{"".join(p)}</g><path d="M85 96 L113 84" stroke="#aeb7b4" stroke-width="3" stroke-linecap="round"/><circle cx="48" cy="113" r="3.2" fill="#8d8e85"/><circle cx="98" cy="112" r="2.2" fill="#77796f"/>'


def _mounted_unit(kind: str, state: str, frame: int = 0) -> str:
    if state == "death":
        return _mounted_fallen(kind, frame)
    heavy = kind == "heavy_cavalry"
    horse = "#66594e" if heavy else "#97734d"
    tunic = "#687276" if heavy else "#617252"
    helmet = "#9da8a7" if heavy else "#7e8a85"
    shadow = '<ellipse cx="64" cy="112" rx="38" ry="9" fill="#061008" opacity=".32"/>'
    phase = frame % 3
    p: list[str] = []
    if state == "move":
        stride_sets = [
            ((42, 96, 32, 110), (50, 96, 48, 111), (80, 96, 92, 110), (88, 96, 98, 108)),
            ((42, 96, 27, 108), (50, 96, 46, 112), (80, 96, 96, 108), (88, 96, 104, 104)),
            ((42, 96, 49, 111), (50, 96, 39, 109), (80, 96, 76, 111), (88, 96, 100, 107)),
        ]
        legs = stride_sets[phase]
        for x0, y0, x1, y1 in legs:
            p.append(f'<path d="M{x0} {y0} L{x1} {y1}" stroke="#49331f" stroke-width="5" stroke-linecap="round"/>')
        dust_x = 22 if phase == 0 else (16 if phase == 1 else 96)
        p.append(f'<ellipse cx="{dust_x}" cy="111" rx="12" ry="3.5" fill="#b5a87d" opacity=".26"/>')
    else:
        p.append('<path d="M43 96 L41 111 M51 96 L53 111 M80 96 L80 111 M89 96 L92 110" stroke="#49331f" stroke-width="5" stroke-linecap="round"/>')
    p.append('<path d="M38 81 Q22 84 24 101 Q31 96 41 92" stroke="#4b3928" stroke-width="5" fill="none" stroke-linecap="round"/>')
    p.append(f'<ellipse cx="64" cy="87" rx="31" ry="15" fill="{horse}" stroke="#32261b" stroke-width="2"/>')
    p.append(f'<path d="M82 82 Q90 68 99 59 L112 64 Q118 69 112 76 L101 86 Q96 95 88 98" fill="{horse}" stroke="#32261b" stroke-width="2"/>')
    p.append('<polygon points="98,60 100,52 105,60" fill="#4f3b27" stroke="#32261b" stroke-width="1.1"/><circle cx="108" cy="67" r="1.7" fill="#1c1712"/><path d="M92 62 Q84 70 82 82" stroke="#493524" stroke-width="2.4" fill="none"/>')
    p.append('<path d="M50 77 Q64 72 77 79 L75 93 Q63 97 52 92 Z" fill="#7a4433" stroke="#35251b" stroke-width="1.7"/>')
    if heavy:
        p.append('<path d="M68 78 Q83 78 92 87 L87 97 Q76 94 67 91 Z" fill="#858d89" stroke="#333a38" stroke-width="1.4"/><path d="M97 62 Q107 60 113 68 L109 75 L98 74 Z" fill="#8f9794" stroke="#373e3c" stroke-width="1.3"/>')
    p.append('<path d="M61 72 Q70 73 74 82 L83 90" stroke="#493624" stroke-width="5" stroke-linecap="round" fill="none"/><circle cx="83" cy="91" r="3" fill="#2d2319"/>')
    p.append(f'<path d="M57 50 Q64 45 72 51 L73 73 Q64 79 55 72 Z" fill="{tunic}" stroke="#292a25" stroke-width="2"/>')
    if heavy:
        p.append('<path d="M55 52 Q64 46 74 52 L73 62 Q64 58 55 62 Z" fill="#9da5a3" stroke="#353b39" stroke-width="1.6"/>')
    p.append('<circle cx="64" cy="38" r="8" fill="#d1a173" stroke="#4c3320" stroke-width="1.7"/>')
    p.append(f'<path d="M55 39 Q56 28 65 28 Q74 30 73 40 L68 36 L57 36 Z" fill="{helmet}" stroke="#343a38" stroke-width="1.5"/><rect x="60" y="35" width="9" height="2.5" rx="1" fill="#343a38"/>')
    if state == "attack":
        if heavy:
            endpoints = [(106, 52), (117, 62), (111, 73)][phase]
            p.append(f'<path d="M72 62 L{endpoints[0]} {endpoints[1]}" stroke="#8c653d" stroke-width="3.8" stroke-linecap="round"/><polygon points="{endpoints[0]-7},{endpoints[1]-5} {endpoints[0]+2},{endpoints[1]} {endpoints[0]-6},{endpoints[1]+6}" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.3"/><path d="M68 57 L79 60" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/>')
            p.append('<circle cx="52" cy="68" r="11" fill="#64533c" stroke="#2f2519" stroke-width="2"/><circle cx="52" cy="68" r="6" fill="#9da5a3" opacity=".55"/>')
            p.append('<path d="M90 49 L101 45 M92 72 L103 74" stroke="#f1dfa4" stroke-width="2.2" stroke-linecap="round" opacity=".72"/>')
        else:
            if phase == 0:
                p.append('<path d="M72 61 Q94 43 110 54" stroke="#aeb7b4" stroke-width="3.2" fill="none" stroke-linecap="round"/><path d="M106 51 L116 57" stroke="#d6d8c8" stroke-width="2.2"/>')
            elif phase == 1:
                p.append('<path d="M72 63 Q96 55 114 67" stroke="#aeb7b4" stroke-width="3.2" fill="none" stroke-linecap="round"/><path d="M111 65 L122 70" stroke="#d6d8c8" stroke-width="2.2"/><path d="M94 58 Q105 61 111 68" stroke="#f1dfa4" stroke-width="2" fill="none" opacity=".7"/>')
            else:
                p.append('<path d="M72 65 Q93 68 109 79" stroke="#aeb7b4" stroke-width="3.2" fill="none" stroke-linecap="round"/><path d="M107 77 L117 84" stroke="#d6d8c8" stroke-width="2.2"/>')
            p.append('<path d="M68 57 L79 60" stroke="#c99a6d" stroke-width="5" stroke-linecap="round"/>')
    elif state == "hit":
        p.append('<path d="M73 60 L88 36" stroke="#aeb7b4" stroke-width="3" stroke-linecap="round"/>')
        if heavy:
            p.append('<circle cx="52" cy="68" r="11" fill="#64533c" stroke="#2f2519" stroke-width="2"/><circle cx="52" cy="68" r="6" fill="#9da5a3" opacity=".55"/>')
    else:
        if heavy:
            sway = [0.0, 3.0, -2.0][phase]
            p.append(f'<path d="M75 66 L{96 + sway} 24" stroke="#8c653d" stroke-width="4" stroke-linecap="round"/><polygon points="{95 + sway},18 {106 + sway},24 {98 + sway},31 {90 + sway},25" fill="#cdd4cd" stroke="#3f4642" stroke-width="1.4"/><path d="M96 30 L107 33 L98 39 Z" fill="#a77535" stroke="#47301b" stroke-width="1.1"/>')
            p.append('<circle cx="52" cy="68" r="11" fill="#64533c" stroke="#2f2519" stroke-width="2"/><circle cx="52" cy="68" r="6" fill="#9da5a3" opacity=".55"/>')
        else:
            sway = [0.0, 2.0, -1.0][phase]
            p.append(f'<path d="M74 61 Q88 {54 + sway} 98 {34 + sway}" stroke="#aeb7b4" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M94 {36 + sway} L102 {32 + sway}" stroke="#d6d8c8" stroke-width="2.3"/>')
    body = "".join(p)
    if state == "hit":
        if frame <= 0:
            return shadow + '<g transform="rotate(-5 64 98) translate(-2 0)">' + body + '</g><polygon points="25,55 34,62 26,70 18,63" fill="#f1b165" opacity=".9"/><circle cx="28" cy="62" r="4" fill="#fff0b0" opacity=".76"/>'
        return shadow + '<ellipse cx="29" cy="111" rx="13" ry="3.5" fill="#b5a87d" opacity=".24"/><g transform="rotate(4 64 98) translate(2 1)">' + body + '</g><polygon points="84,45 93,51 86,59 78,52" fill="#f1b165" opacity=".88"/><circle cx="87" cy="52" r="3.5" fill="#fff0b0" opacity=".74"/>'
    if state == "attack":
        shift = [0.0, 2.0, 3.0][phase]
        tilt = [0.0, 1.2, -0.8][phase]
        return shadow + f'<g transform="translate({shift} 0) rotate({tilt} 64 100)">{body}</g>'
    if state == "move":
        tilt = -2.5 if phase == 1 else (2.2 if phase == 2 else 0.8)
        bob = -2.0 if phase == 1 else (0.0 if phase == 2 else -0.5)
        return shadow + f'<g transform="rotate({tilt} 64 104) translate(0 {bob})">{body}</g>'
    bob = [-0.5, -1.8, 0.8][phase]
    return shadow + f'<g transform="translate(0 {bob})">{body}</g>'


def _siege_ram_sprite(state: str, frame: int = 0) -> str:
    shadow = '<ellipse cx="64" cy="114" rx="48" ry="9" fill="#061008" opacity=".34"/>'
    phase = frame % 3
    if state == "death":
        p = [
            '<g transform="rotate(-11 62 100)">',
            '<path d="M22 106 L32 86 L96 86 L110 106 Z" fill="#594027" stroke="#2d2116" stroke-width="2"/>',
            '<polygon points="30,86 42,58 68,48 96,59 104,86" fill="#75522f" stroke="#2b1e14" stroke-width="2"/>',
            '<path d="M36 86 L46 61 M92 86 L82 61" stroke="#a07647" stroke-width="2" opacity=".6"/>',
            '</g>',
            '<circle cx="28" cy="109" r="8" fill="#5d442d" stroke="#2a1d12" stroke-width="2"/><circle cx="27" cy="85" r="7" fill="#5d442d" stroke="#2a1d12" stroke-width="2"/>',
            '<path d="M88 104 L113 91 L118 97 L94 111 Z" fill="#7c5630" stroke="#2f2116" stroke-width="1.8"/><polygon points="111,89 123,92 115,102" fill="#878c84" stroke="#3b413d" stroke-width="1.4"/>',
        ]
        if frame <= 0:
            return shadow + '<ellipse cx="24" cy="110" rx="13" ry="4" fill="#b5a87d" opacity=".28"/>' + "".join(p) + '<circle cx="41" cy="112" r="3" fill="#8d8e85"/>'
        return shadow + '<ellipse cx="22" cy="111" rx="18" ry="4.5" fill="#b5a87d" opacity=".32"/>' + '<g transform="rotate(-10 56 103) translate(-4 0)">' + "".join(p) + '</g><path d="M75 84 L111 76" stroke="#8c653d" stroke-width="3.4" stroke-linecap="round"/><circle cx="41" cy="112" r="3.2" fill="#8d8e85"/><circle cx="101" cy="112" r="2.3" fill="#77796f"/>'
    p: list[str] = []
    if state == "move":
        dust_x = [24, 17, 102][phase]
        p.append(f'<ellipse cx="{dust_x}" cy="112" rx="13" ry="3.8" fill="#b5a87d" opacity=".28"/><ellipse cx="{dust_x + 13}" cy="113" rx="8" ry="2.7" fill="#b5a87d" opacity=".20"/>')
        wheel_angle = [12, 26, 40][phase]
    elif state == "idle":
        wheel_angle = [0, 8, -8][phase]
    elif state == "hit":
        wheel_angle = [18, 34][frame % 2]
    else:
        wheel_angle = [0, 10, -6][phase]
    for x in [32, 50, 78, 96]:
        p.append(f'<circle cx="{x}" cy="103" r="10" fill="#6d4b2d" stroke="#2a1d12" stroke-width="2"/><g transform="rotate({wheel_angle} {x} 103)"><path d="M{x} 93 V113 M{x-10} 103 H{x+10} M{x-7} 96 L{x+7} 110 M{x+7} 96 L{x-7} 110" stroke="#b18a59" stroke-width="1.8"/></g><circle cx="{x}" cy="103" r="3.4" fill="#3a2a1c"/>')
    p.append('<path d="M20 104 L26 88 L100 88 L108 104 Z" fill="#5c4027" stroke="#2d2116" stroke-width="2"/>')
    p.append('<polygon points="24,88 36,50 64,40 92,50 104,88" fill="url(#roofGrad)" stroke="#281d14" stroke-width="2"/>')
    p.append('<path d="M36 50 L42 88 M64 40 V88 M92 50 L86 88 M31 66 L97 66" stroke="#9f784c" stroke-width="2.2" fill="none" opacity=".65"/>')
    if state == "attack":
        log_start = [46, 44, 45][phase]
        log_end = [104, 113, 109][phase]
    else:
        log_start = 38
        log_end = 111
    p.append(f'<rect x="{log_start}" y="75" width="{log_end - log_start}" height="11" rx="3" fill="#7c5630" stroke="#2f2116" stroke-width="1.8"/><path d="M{log_start+8} 80 H{log_end-8}" stroke="#b18a59" stroke-width="2" opacity=".6"/>')
    p.append(f'<polygon points="{log_end-14},71 {log_end},76 {log_end-14},80 {log_end-7},76" fill="#878c84" stroke="#3b413d" stroke-width="1.4"/><polygon points="{log_end},71 {log_end+8},76 {log_end},81 {log_end-5},76" fill="#b3bab3" stroke="#3b413d" stroke-width="1.2"/>')
    p.append('<path d="M45 62 L49 77 M84 62 L82 77 M39 75 L54 87 M89 75 L75 87" stroke="#c1a16b" stroke-width="2" fill="none" stroke-linecap="round"/>')
    if state == "attack":
        if phase == 1:
            p.append('<path d="M108 55 L120 51 M110 64 L120 62 M110 73 L119 77" stroke="#f1dfa4" stroke-width="2.4" stroke-linecap="round" opacity=".90"/>')
            p.append('<circle cx="115" cy="64" r="3.2" fill="#ffe6a2" opacity=".78"/>')
        elif phase == 2:
            p.append('<path d="M104 57 L115 52 M106 67 L117 68" stroke="#f1dfa4" stroke-width="2.2" stroke-linecap="round" opacity=".72"/><circle cx="110" cy="76" r="2.4" fill="#d9b06b" opacity=".68"/>')
        else:
            p.append('<path d="M93 57 L103 52" stroke="#f1dfa4" stroke-width="2.2" stroke-linecap="round" opacity=".64"/>')
    elif state == "hit":
        p.append('<polygon points="47,46 58,52 51,61 42,55" fill="#f1b165" opacity=".9"/><circle cx="49" cy="54" r="4" fill="#fff0b0" opacity=".75"/>')
    body = "".join(p)
    if state == "hit":
        if frame <= 0:
            return shadow + '<g transform="rotate(-3 64 103) translate(-2 0)">' + body + '</g>'
        return shadow + '<ellipse cx="27" cy="112" rx="14" ry="3.5" fill="#b5a87d" opacity=".26"/><g transform="rotate(3 64 103) translate(2 1)">' + body + '</g><polygon points="83,53 92,59 85,67 77,60" fill="#f1b165" opacity=".86"/><circle cx="86" cy="60" r="3.2" fill="#fff0b0" opacity=".72"/>'
    if state == "attack":
        shift = [0.0, 3.0, 5.0][phase]
        return shadow + f'<g transform="translate({shift} 0) rotate({[0.0, 1.5, -1.0][phase]} 64 103)">{body}</g>'
    if state == "move":
        tilt = [-1.5, -3.0, 2.0][phase]
        bob = [0.0, -2.0, 0.0][phase]
        return shadow + f'<g transform="rotate({tilt} 64 104) translate(0 {bob})">{body}</g>'
    bob = [0.0, -1.4, 0.8][phase]
    return shadow + f'<g transform="translate(0 {bob})">{body}</g>'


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


def _vfx_command_move() -> str:
    p = [
        '<circle cx="64" cy="64" r="30" fill="#58a8e8" opacity=".10"/>',
        '<circle cx="64" cy="64" r="27" fill="none" stroke="#8dc7f2" stroke-width="2.4" opacity=".72"/>',
        '<path d="M32 79 L64 51 L96 79" stroke="#bfe2ff" stroke-width="6" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
        '<path d="M40 92 L64 71 L88 92" stroke="#70b7ec" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round" opacity=".68"/>',
        '<path d="M64 30 L67 40 L77 43 L67 46 L64 56 L61 46 L51 43 L61 40 Z" fill="#d9efff" opacity=".82"/>',
    ]
    return "".join(p)


def _vfx_command_attack() -> str:
    p = [
        '<circle cx="64" cy="64" r="30" fill="#e95f45" opacity=".09"/>',
        '<circle cx="64" cy="64" r="26" fill="none" stroke="#ff9a73" stroke-width="2.6" opacity=".82"/>',
        '<circle cx="64" cy="64" r="17" fill="none" stroke="#ffd0a8" stroke-width="1.6" opacity=".70"/>',
        '<path d="M64 28 V47 M64 81 V100 M28 64 H47 M81 64 H100" stroke="#ffd0a8" stroke-width="2.8" stroke-linecap="round" opacity=".85"/>',
        '<path d="M38 87 L83 42 L91 50 L46 95 Z" fill="#e7e9dc" stroke="#5b4235" stroke-width="1.6"/>',
        '<path d="M90 41 L82 45 L87 50 Z" fill="#fff2c4"/><path d="M90 87 L45 42 L37 50 L82 95 Z" fill="#d2d8d0" stroke="#4d3a31" stroke-width="1.6" opacity=".82"/>',
        '<circle cx="64" cy="64" r="5" fill="#ffe7aa" opacity=".92"/>',
        '<circle cx="96" cy="28" r="2.4" fill="#ffd28d" opacity=".82"/><circle cx="27" cy="98" r="2" fill="#ffd28d" opacity=".74"/>',
    ]
    return "".join(p)


def _vfx_attack_move() -> str:
    p = [
        '<circle cx="64" cy="64" r="29" fill="#f0a94a" opacity=".10"/>',
        '<circle cx="64" cy="64" r="26" fill="none" stroke="#ffd077" stroke-width="2.5" opacity=".82"/>',
        '<path d="M34 58 L64 37 L94 58 M34 74 L64 53 L94 74" stroke="#fff0b1" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
        '<path d="M64 34 V48 M64 80 V94 M34 64 H48 M80 64 H94" stroke="#efb65d" stroke-width="2.4" stroke-linecap="round" opacity=".80"/>',
        '<path d="M50 60 L64 50 L78 60 L64 78 Z" fill="#ffe6a0" stroke="#7e5825" stroke-width="1.5" opacity=".9"/>',
        '<circle cx="97" cy="32" r="2.2" fill="#ffe1a0" opacity=".82"/><circle cx="29" cy="91" r="1.9" fill="#ffe1a0" opacity=".75"/>',
    ]
    return "".join(p)


def _vfx_repair_spark() -> str:
    p = [
        '<circle cx="64" cy="64" r="29" fill="#67c9b3" opacity=".09"/>',
        '<path d="M39 78 A27 27 0 1 1 86 84" fill="none" stroke="#9be3d2" stroke-width="2.5" opacity=".78" stroke-linecap="round"/>',
        '<path d="M43 83 L76 50" stroke="#d5f6eb" stroke-width="7" stroke-linecap="round"/>',
        '<path d="M72 46 Q83 39 86 50 L81 55 Q77 49 74 52 Q73 56 80 58 L89 59 Q93 49 82 42 Z" fill="#d7efe4" stroke="#3c6258" stroke-width="1.5"/>',
        '<path d="M43 83 L35 91 Q31 96 36 100 Q41 104 46 99 L53 90 Z" fill="#c2ddd3" stroke="#3c6258" stroke-width="1.5"/>',
        '<path d="M35 42 L38 52 L48 55 L38 58 L35 68 L32 58 L22 55 L32 52 Z" fill="#e8fff4" opacity=".88"/>',
        '<circle cx="92" cy="72" r="2.6" fill="#d7f6e9" opacity=".84"/><circle cx="90" cy="90" r="2" fill="#d7f6e9" opacity=".76"/><circle cx="36" cy="30" r="1.9" fill="#d7f6e9" opacity=".72"/>',
    ]
    return "".join(p)


def _vfx_building_completed() -> str:
    p = [
        '<circle cx="64" cy="64" r="31" fill="#6fcf83" opacity=".09"/>',
        '<circle cx="64" cy="64" r="27" fill="none" stroke="#a8e6a9" stroke-width="2.5" opacity=".82"/>',
        '<path d="M37 72 L64 51 L91 72" stroke="#d5f5c7" stroke-width="4.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
        '<path d="M44 70 V86 H84 V70 M55 86 V75 H73 V86" stroke="#e1e6c5" stroke-width="2.5" fill="none" stroke-linejoin="round"/>',
        '<path d="M64 29 V42 M50 34 L55 43 M78 34 L73 43" stroke="#fff0a6" stroke-width="2.6" stroke-linecap="round"/>',
        '<path d="M26 64 L36 60 M92 64 L102 60 M34 88 L41 81 M94 88 L87 81" stroke="#f7df8b" stroke-width="2.4" stroke-linecap="round" opacity=".82"/>',
        '<circle cx="64" cy="35" r="3" fill="#fff2b0" opacity=".9"/><circle cx="95" cy="36" r="2.3" fill="#fff2b0" opacity=".78"/><circle cx="31" cy="43" r="2" fill="#fff2b0" opacity=".76"/>',
    ]
    return "".join(p)


def _vfx_age_researched() -> str:
    p = [
        '<circle cx="64" cy="64" r="32" fill="#f3c95c" opacity=".12"/>',
        '<path d="M64 15 L70 33 L89 38 L74 50 L78 70 L64 59 L50 70 L54 50 L39 38 L58 33 Z" fill="#f5d36f" opacity=".34"/>',
        '<circle cx="64" cy="64" r="27" fill="none" stroke="#ffe091" stroke-width="2.6" opacity=".86"/>',
        '<path d="M43 81 L46 52 L57 63 L64 45 L71 63 L82 52 L85 81 Z" fill="#f8d56f" stroke="#6a4c20" stroke-width="1.9"/>',
        '<rect x="43" y="80" width="42" height="8" rx="3" fill="#d39a3e" stroke="#5a3d1b" stroke-width="1.5"/>',
        '<circle cx="46" cy="50" r="3.1" fill="#ffe8a3" stroke="#6a4c20" stroke-width="1.2"/><circle cx="64" cy="43" r="3.2" fill="#fff0b5" stroke="#6a4c20" stroke-width="1.2"/><circle cx="82" cy="50" r="3.1" fill="#ffe8a3" stroke="#6a4c20" stroke-width="1.2"/>',
        '<path d="M27 62 L37 58 M91 62 L101 58 M31 86 L42 81 M97 86 L86 81 M64 25 V36" stroke="#fff0a8" stroke-width="2.6" stroke-linecap="round" opacity=".86"/>',
        '<circle cx="96" cy="33" r="2.4" fill="#fff3b8" opacity=".84"/><circle cx="29" cy="38" r="2.1" fill="#fff3b8" opacity=".78"/>',
    ]
    return "".join(p)


def _vfx_tech_researched() -> str:
    p = [
        '<circle cx="64" cy="64" r="31" fill="#6dbce8" opacity=".10"/>',
        '<circle cx="64" cy="64" r="25" fill="none" stroke="#9bd8f5" stroke-width="2.5" opacity=".80"/>',
    ]
    # Gear teeth are drawn with explicit simple polygons to keep the vector output deterministic.
    teeth = [
        "64,29 70,34 64,40 58,34", "64,88 70,94 64,100 58,94",
        "29,64 34,58 40,64 34,70", "88,64 94,58 100,64 94,70",
        "39,39 47,40 46,48 38,48", "89,39 91,48 83,48 82,40",
        "39,89 46,83 48,91 41,96", "89,89 87,81 95,82 97,89",
    ]
    for pts in teeth:
        p.append(f'<polygon points="{pts}" fill="#8fd3f0" stroke="#34556a" stroke-width="1.2" opacity=".86"/>')
    p.append('<path d="M45 47 H82 V79 Q73 87 64 81 Q55 87 45 79 Z" fill="#e4f5f8" stroke="#385a6b" stroke-width="1.8"/>')
    p.append('<path d="M51 54 H76 M51 62 H72 M51 70 H68" stroke="#5b8ba1" stroke-width="2.2" stroke-linecap="round"/>')
    p.append('<path d="M64 63 L72 71 L64 79 L56 71 Z" fill="#9fe5ff" stroke="#34556a" stroke-width="1.5"/>')
    p.append('<path d="M27 76 L37 70 M92 48 L101 42 M89 91 L98 84" stroke="#b5e9ff" stroke-width="2.5" stroke-linecap="round" opacity=".84"/>')
    p.append('<circle cx="96" cy="31" r="2.4" fill="#caf2ff" opacity=".84"/><circle cx="31" cy="88" r="2" fill="#caf2ff" opacity=".75"/>')
    return "".join(p)


def _vfx_unit_died() -> str:
    p = [
        '<circle cx="64" cy="65" r="29" fill="#5c564c" opacity=".26"/>',
        '<circle cx="45" cy="72" r="17" fill="#777065" opacity=".48"/><circle cx="83" cy="72" r="19" fill="#686257" opacity=".46"/><circle cx="64" cy="54" r="16" fill="#8b8172" opacity=".44"/>',
        '<circle cx="65" cy="87" r="14" fill="#8b745d" opacity=".35"/>',
        '<circle cx="64" cy="64" r="27" fill="none" stroke="#c9b798" stroke-width="2.3" opacity=".62"/>',
        '<path d="M39 88 L75 78 L81 86 L45 96 Z" fill="#77665a" stroke="#332a24" stroke-width="1.7"/>',
        '<path d="M70 64 L103 44" stroke="#b7b4a4" stroke-width="3.2" stroke-linecap="round"/><polygon points="101,39 111,39 106,47 98,45" fill="#d2d0c0" stroke="#403f39" stroke-width="1.2"/>',
        '<path d="M33 45 Q43 39 53 45 M74 35 Q82 31 90 35 M92 86 L106 78" stroke="#d7c9a7" stroke-width="2.2" fill="none" stroke-linecap="round" opacity=".62"/>',
        '<circle cx="31" cy="77" r="2.2" fill="#c7b58e" opacity=".70"/><circle cx="96" cy="61" r="2" fill="#c7b58e" opacity=".66"/><circle cx="53" cy="29" r="1.8" fill="#c7b58e" opacity=".60"/>',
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
    animation_body_hashes: dict[str, dict[int, str]] = {}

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
        body_digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        group_id = str(extra.get("animation_group_id", ""))
        if group_id:
            frame_index = int(extra.get("animation_frame", -1))
            if frame_index < 0:
                raise RuntimeError(f"animation frame index missing for {asset_id}")
            frame_map = animation_body_hashes.setdefault(group_id, {})
            if frame_index in frame_map:
                raise RuntimeError(f"duplicate animation frame index {frame_index} in group {group_id}")
            frame_map[frame_index] = body_digest
        col = slot % ATLAS_COLS
        row = slot // ATLAS_COLS
        assets.append(_manifest_asset(
            asset_id,
            str(extra.pop("kind", "terrain")),
            col,
            row,
            w,
            h,
            x_off,
            y_off,
            anchor,
            vector_body_sha256=body_digest,
            **extra,
        ))
        x = col * CELL + x_off
        y = row * CELL + y_off
        groups.append(f'<g id="{asset_id}" transform="translate({x},{y})"><g clip-path="url(#slotClip)">{body}</g></g>')

    # Terrain: two deterministic palette themes, each with full and low-detail
    # frames for all roles used by the gameplay maps. Theme selection derives
    # from existing decoration_seed data rather than map ids.
    terrain_anchor = [0.5, 0.5]
    for theme, prefix in ((0, "terrain"), (1, "terrain.highland")):
        for suffix, style in (("a", "a"), ("b", "b"), ("c", "c")):
            add_group(
                f"{prefix}.grass.{suffix}", 128, 64, 0, 32, _grass_tile(style, False, theme), terrain_anchor,
                kind="terrain", terrain_role="grass", display_scale=0.25, render_state="normal",
            )
        for role_id, role, body in (
            ("transition.dirt", "transition", _transition_tile(False, theme)),
            ("road", "road", _road_tile(False, theme)),
            ("rock", "rock", _rock_tile(False, theme)),
            ("water.shallow", "water", _water_tile(False, theme)),
            ("shore", "shore", _shore_tile(False, theme)),
        ):
            add_group(
                f"{prefix}.{role_id}", 128, 64, 0, 32, body, terrain_anchor,
                kind="terrain", terrain_role=role, display_scale=0.25, render_state="normal",
            )
        for role_id, role, body in (
            ("grass.low", "grass", _grass_tile("a", True, theme)),
            ("transition.dirt.low", "transition", _transition_tile(True, theme)),
            ("road.low", "road", _road_tile(True, theme)),
            ("rock.low", "rock", _rock_tile(True, theme)),
            ("water.shallow.low", "water", _water_tile(True, theme)),
            ("shore.low", "shore", _shore_tile(True, theme)),
        ):
            add_group(
                f"{prefix}.{role_id}", 128, 64, 0, 32, body, terrain_anchor,
                kind="terrain", terrain_role=role, display_scale=0.25, render_state="low",
            )

    # Resources and natural props.
    res_anchor = [0.5, 0.88]
    add_group(
        "resource.wood.tree", 128, 128, 0, 0, _tree(False, False), res_anchor,
        kind="resource", display_scale=0.64, content_tags=["tag.resource.wood"], render_state="normal",
        depleted_asset_id="resource.wood.tree.depleted",
    )
    add_group(
        "resource.food.bush", 128, 128, 0, 0, _food_bush(False, False), res_anchor,
        kind="resource", display_scale=0.56, content_tags=["tag.resource.food"], render_state="normal",
        depleted_asset_id="resource.food.bush.depleted",
    )
    add_group(
        "resource.gold.mine", 128, 128, 0, 0, _gold_mine(False, False), res_anchor,
        kind="resource", display_scale=0.68, content_tags=["tag.resource.gold"], render_state="normal",
        depleted_asset_id="resource.gold.mine.depleted",
    )
    add_group(
        "resource.wood.tree.depleted", 128, 128, 0, 0, _tree(False, True), res_anchor,
        kind="resource", display_scale=0.64, content_tags=["tag.resource.wood"], render_state="depleted",
    )
    add_group(
        "resource.food.bush.depleted", 128, 128, 0, 0, _food_bush(True, False), res_anchor,
        kind="resource", display_scale=0.56, content_tags=["tag.resource.food"], render_state="depleted",
    )
    add_group(
        "resource.gold.mine.depleted", 128, 128, 0, 0, _gold_mine(False, True), res_anchor,
        kind="resource", display_scale=0.68, content_tags=["tag.resource.gold"], render_state="depleted",
    )
    add_group(
        "resource.wood.tree.low", 128, 128, 0, 0, _tree(True, False), res_anchor,
        kind="resource", display_scale=0.64, content_tags=["tag.resource.wood"], render_state="low",
    )
    add_group(
        "resource.food.bush.low", 128, 128, 0, 0, _food_bush(False, True), res_anchor,
        kind="resource", display_scale=0.56, content_tags=["tag.resource.food"], render_state="low",
    )
    add_group(
        "resource.gold.mine.low", 128, 128, 0, 0, _gold_mine(True, False), res_anchor,
        kind="resource", display_scale=0.68, content_tags=["tag.resource.gold"], render_state="low",
    )
    fx_anchor = [0.5, 0.5]
    add_group(
        "resource.gather.spark", 96, 64, 16, 32, _gather_spark(), fx_anchor,
        kind="fx", render_state="active",
    )
    add_group(
        "natural.rock", 128, 128, 0, 0, _natural_rock(False, False, 0), [0.5, 0.86],
        kind="natural", display_scale=0.58, content_tags=["tag.natural.rock"], render_state="normal",
    )
    add_group(
        "natural.rock.large", 128, 128, 0, 0, _natural_rock(True, False, 0), [0.5, 0.88],
        kind="natural", display_scale=0.72, content_tags=["tag.natural.rock"], render_state="large",
    )
    add_group(
        "natural.rock.highland", 128, 128, 0, 0, _natural_rock(False, False, 1), [0.5, 0.86],
        kind="natural", display_scale=0.58, content_tags=["tag.natural.rock"], render_state="normal",
    )
    add_group(
        "natural.rock.highland.large", 128, 128, 0, 0, _natural_rock(True, False, 1), [0.5, 0.88],
        kind="natural", display_scale=0.72, content_tags=["tag.natural.rock"], render_state="large",
    )
    add_group("decor.grass.tuft", 96, 64, 16, 32, _decor_tuft(), [0.5, 0.86], kind="decor", display_scale=0.44)
    add_group("decor.pebbles", 96, 64, 16, 32, _decor_pebbles(), [0.5, 0.8], kind="decor", display_scale=0.34)
    add_group("decor.flowers", 96, 64, 16, 32, _decor_flowers(), [0.5, 0.86], kind="decor", display_scale=0.42)
    add_group("decor.dry_grass", 96, 64, 16, 32, _decor_dry_grass(), [0.5, 0.86], kind="decor", display_scale=0.44)
    add_group("decor.shrubs", 96, 64, 16, 32, _decor_shrubs(), [0.5, 0.84], kind="decor", display_scale=0.46)

    # Buildings: all six structures share the same formal three-state contract.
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

    # Units: every current unit receives complete idle/move/attack sequences,
    # two-frame hit/death states, and the villager receives a three-frame gather sequence.
    u_anchor = [0.5, 0.88]
    unit_state_frames = {"idle": 3, "move": 3, "attack": 3, "gather": 3, "hit": 2, "death": 2}
    unit_durations_ms = {"idle": 380, "move": 150, "attack": 120, "gather": 220, "hit": 140, "death": 260}
    unit_specs = [
        ("worker", "unit.worker", "visual.unit.core.villager", 0.52, ["idle", "move", "attack", "gather", "hit", "death"]),
        ("swordsman", "unit.swordsman", "visual.unit.core.swordsman", 0.52, ["idle", "move", "attack", "hit", "death"]),
        ("archer", "unit.archer", "visual.unit.core.archer", 0.52, ["idle", "move", "attack", "hit", "death"]),
        ("spearman", "unit.spearman", "visual.unit.core.spearman", 0.52, ["idle", "move", "attack", "hit", "death"]),
        ("light_cavalry", "unit.light_cavalry", "visual.unit.core.light_cavalry", 0.56, ["idle", "move", "attack", "hit", "death"]),
        ("heavy_cavalry", "unit.heavy_cavalry", "visual.unit.core.heavy_cavalry", 0.60, ["idle", "move", "attack", "hit", "death"]),
        ("siege_ram", "unit.siege_ram", "visual.unit.core.siege_ram", 0.64, ["idle", "move", "attack", "hit", "death"]),
    ]
    for kind, prefix, profile_id, display_scale, states in unit_specs:
        for state in states:
            duration = unit_durations_ms[state]
            for frame_index in range(unit_state_frames[state]):
                suffix = "" if frame_index == 0 else (".b" if frame_index == 1 else ".c")
                add_group(
                    f"{prefix}.{state}{suffix}", 128, 128, 0, 0, _unit_humanoid(kind, state, frame_index), u_anchor,
                    kind="unit", render_state=state, visual_profile_id=profile_id, display_scale=display_scale,
                    animation_group_id=f"{prefix}.{state}", animation_frame=frame_index, frame_duration_ms=duration,
                )

    # VFX atlas frames: combat, construction, upgrade, gather, damage, repair and command feedback.
    vfx_specs = [
        ("vfx.melee_hit", _vfx_melee_hit(), 0.46),
        ("vfx.arrow_flight", _vfx_arrow_flight(), 0.38),
        ("vfx.arrow_hit", _vfx_arrow_hit(), 0.46),
        ("vfx.building_destroyed", _vfx_building_destroyed(), 0.76),
        ("vfx.gather_pulse", _vfx_gather_pulse(), 0.45),
        ("vfx.build_hammer", _vfx_build_hammer(), 0.46),
        ("vfx.command_move", _vfx_command_move(), 0.42),
        ("vfx.command_attack", _vfx_command_attack(), 0.42),
        ("vfx.attack_move", _vfx_attack_move(), 0.42),
        ("vfx.repair_spark", _vfx_repair_spark(), 0.42),
        ("vfx.building_completed", _vfx_building_completed(), 0.66),
        ("vfx.age_researched", _vfx_age_researched(), 0.72),
        ("vfx.tech_researched", _vfx_tech_researched(), 0.64),
        ("vfx.unit_died", _vfx_unit_died(), 0.58),
    ]
    for asset_id, body, display_scale in vfx_specs:
        add_group(
            asset_id, 128, 128, 0, 0, body, fx_anchor,
            kind="fx", render_state="active", display_scale=display_scale,
        )

    for group_id, frame_map in animation_body_hashes.items():
        expected_frames = list(range(len(frame_map)))
        if sorted(frame_map.keys()) != expected_frames:
            raise RuntimeError(f"animation group {group_id} is missing contiguous frame indices")
        if len(set(frame_map.values())) != len(frame_map):
            raise RuntimeError(f"animation group {group_id} contains duplicate frame artwork")

    # LOD mappings: every terrain role has a low-detail frame in both themes;
    # medium/high share the full frames. Resource normal frames have low variants.
    by_id = {a["asset_id"]: a for a in assets}
    lod_pairs = [
        ("terrain.grass.a", "terrain.grass.low"),
        ("terrain.grass.b", "terrain.grass.low"),
        ("terrain.grass.c", "terrain.grass.low"),
        ("terrain.transition.dirt", "terrain.transition.dirt.low"),
        ("terrain.road", "terrain.road.low"),
        ("terrain.rock", "terrain.rock.low"),
        ("terrain.water.shallow", "terrain.water.shallow.low"),
        ("terrain.shore", "terrain.shore.low"),
        ("terrain.highland.grass.a", "terrain.highland.grass.low"),
        ("terrain.highland.grass.b", "terrain.highland.grass.low"),
        ("terrain.highland.grass.c", "terrain.highland.grass.low"),
        ("terrain.highland.transition.dirt", "terrain.highland.transition.dirt.low"),
        ("terrain.highland.road", "terrain.highland.road.low"),
        ("terrain.highland.rock", "terrain.highland.rock.low"),
        ("terrain.highland.water.shallow", "terrain.highland.water.shallow.low"),
        ("terrain.highland.shore", "terrain.highland.shore.low"),
        ("resource.wood.tree", "resource.wood.tree.low"),
        ("resource.food.bush", "resource.food.bush.low"),
        ("resource.gold.mine", "resource.gold.mine.low"),
    ]
    for high_id, low_id in lod_pairs:
        if high_id not in by_id or low_id not in by_id:
            raise RuntimeError(f"LOD target missing: {high_id} -> {low_id}")
        by_id[high_id]["lod"] = {"low": low_id, "medium": high_id, "high": high_id}
    for asset in assets:
        if str(asset.get("render_state", "")) == "low":
            asset["lod"] = {"low": asset["asset_id"], "medium": asset["asset_id"], "high": asset["asset_id"]}

    defs = """
    <defs>
      <clipPath id="slotClip"><rect x="0" y="0" width="128" height="128"/></clipPath>
      <linearGradient id="grassGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#637b49"/><stop offset=".52" stop-color="#5b7243"/><stop offset="1" stop-color="#52693e"/></linearGradient>
      <linearGradient id="grassLow" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5f7747"/><stop offset="1" stop-color="#536a3f"/></linearGradient>
      <linearGradient id="grassHighland" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#877d49"/><stop offset=".52" stop-color="#7a7243"/><stop offset="1" stop-color="#6b663c"/></linearGradient>
      <linearGradient id="grassHighlandLow" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#857a48"/><stop offset="1" stop-color="#756c41"/></linearGradient>
      <linearGradient id="roadGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#857050"/><stop offset=".55" stop-color="#786348"/><stop offset="1" stop-color="#6d5941"/></linearGradient>
      <linearGradient id="roadLow" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7b674b"/><stop offset="1" stop-color="#6f5c43"/></linearGradient>
      <linearGradient id="roadHighland" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a4825b"/><stop offset=".55" stop-color="#8d6e4e"/><stop offset="1" stop-color="#795b40"/></linearGradient>
      <linearGradient id="roadHighlandLow" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#967653"/><stop offset="1" stop-color="#826548"/></linearGradient>
      <linearGradient id="rockGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6d6e66"/><stop offset=".55" stop-color="#63645d"/><stop offset="1" stop-color="#595b54"/></linearGradient>
      <linearGradient id="rockHighland" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7d7163"/><stop offset=".55" stop-color="#6e6357"/><stop offset="1" stop-color="#5a5148"/></linearGradient>
      <linearGradient id="waterGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5a9294"/><stop offset=".5" stop-color="#4e8387"/><stop offset="1" stop-color="#47777f"/></linearGradient>
      <linearGradient id="waterHighland" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6498a3"/><stop offset=".5" stop-color="#4f818f"/><stop offset="1" stop-color="#416d7e"/></linearGradient>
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
