#!/usr/bin/env python3
"""Read-only static self-test for the Warfire M1B P0 art pipeline repository files."""

from __future__ import annotations

import json
import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPE = Path(__file__).resolve().parent


def require(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def main() -> int:
    errors: list[str] = []
    config_path = PIPE / "config" / "p0_egypt_age1.json"
    require(config_path.is_file(), "missing p0_egypt_age1.json", errors)
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    require(config.get("schema_version") == "m1b-p0-egypt-age1-config-v1", "unexpected config schema", errors)
    require(config.get("status") == "PROVISIONAL_P0_PROTOTYPE_NOT_CONTENT_PACK", "config must remain P0 provisional", errors)
    require(config.get("not_content_package") is True, "config must not be a content package", errors)
    cam = config.get("camera", {})
    require(cam.get("projection") == "ORTHOGRAPHIC", "camera projection must be orthographic", errors)
    require(cam.get("azimuth_yaw_deg") == 45.0, "yaw must be 45", errors)
    require(cam.get("elevation_deg") == 30.0, "elevation must be 30", errors)
    require(cam.get("tile_width_px") == 128 and cam.get("tile_height_px") == 64, "tile must be 128x64", errors)
    require(config.get("directions") == ["N", "NE", "E", "SE", "S", "SW", "W", "NW"], "direction order changed", errors)
    require(config.get("animations", {}).get("idle", {}).get("frames") == 6, "idle frame count must be 6", errors)
    require(config.get("animations", {}).get("walk", {}).get("frames") == 8, "walk frame count must be 8", errors)
    require(set(config.get("expected_assets", {})) == {"villager", "town_center", "palm_tree", "desert_shrub", "rock", "berry_bush", "gold_mine", "terrain"}, "expected asset set mismatch", errors)

    spec_names = ["villager", "town_center", "palm_tree", "desert_shrub", "rock", "berry_bush", "gold_mine", "terrain_samples"]
    for name in spec_names:
        path = PIPE / "p0_specs" / name / "asset_spec.md"
        require(path.is_file(), f"missing spec {name}", errors)
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            for heading in ("## 01 基础信息", "## 02 视觉设计", "## 03 建模要求", "## 04 动画要求", "## 05 渲染要求", "## 06 交付要求", "## 07 约束", "## 08 验收状态"):
                require(heading in text, f"{name}/asset_spec.md missing heading {heading}", errors)
            require("P0 PROVISIONAL" in text, f"{name}/asset_spec.md missing provisional marker", errors)
            require("原创" in text or "无外部" in text, f"{name}/asset_spec.md missing originality statement", errors)

    python_scripts = [
        PIPE / "blender_batch_render" / "camera_rig.py",
        PIPE / "blender_batch_render" / "mesh_helpers.py",
        PIPE / "blender_batch_render" / "character_egypt.py",
        PIPE / "blender_batch_render" / "assets_egypt.py",
        PIPE / "blender_batch_render" / "render_p0.py",
        PIPE / "atlas_builder" / "build_atlases.py",
        PIPE / "asset_validator" / "validate_assets.py",
        PIPE / "test_art_pipeline.py",
    ]
    for script in python_scripts:
        require(script.is_file(), f"missing script {script.relative_to(ROOT)}", errors)
        if script.is_file():
            try:
                py_compile.compile(str(script), doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"python syntax error {script.relative_to(ROOT)}: {exc}")
    for rel in (
        "godot_prototype/project.godot",
        "godot_prototype/main.tscn",
        "godot_prototype/main.gd",
        "godot_prototype/team_tint.gdshader",
        "run_godot_prototype.sh",
        "README.md",
    ):
        require((PIPE / rel).is_file(), f"missing {rel}", errors)
    shell = PIPE / "run_godot_prototype.sh"
    if shell.is_file() and subprocess.run(["zsh", "-n", str(shell)], capture_output=True).returncode != 0:
        errors.append("run_godot_prototype.sh zsh syntax error")

    # Guard: no large binary sources/renders accidentally placed inside tracked tools directory.
    for path in PIPE.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".blend", ".blend1", ".png", ".jpg", ".jpeg", ".mp4", ".wav"}:
            errors.append(f"unexpected binary asset in tools/art_pipeline: {path.relative_to(ROOT)}")

    if errors:
        for err in errors:
            print(f"ART_PIPELINE_SELFTEST_ERROR {err}", file=sys.stderr)
        print(f"ART_PIPELINE_SELFTEST_FAILED errors={len(errors)}", file=sys.stderr)
        return 1
    print("ART_PIPELINE_SELFTEST_OK checks=passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
