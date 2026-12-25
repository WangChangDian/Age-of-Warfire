from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# 18-bone humanoid template derived from the approved handoff mannequin fixture.
# Coordinates are semantic markers in a unit-height normalized model space; the
# Blender adapter maps them onto the imported mesh bounding box and records the
# resulting concrete joint positions in the run report.
STANDARD_HUMANOID_18: dict[str, Any] = {
    "id": "standard_humanoid_18",
    "name": "标准人形",
    "version": "1.0.0",
    "description": "18 骨标准人形模板（基础绑定/肘部回归；示例骨架，不替代正式游戏骨架）",
    "bones": [
        {"name": "hips", "head": [0.0, 0.0, 0.493], "tail": [0.0, 0.0, 0.617], "parent": None},
        {"name": "spine", "head": [0.0, 0.0, 0.617], "tail": [0.0, 0.0, 0.770], "parent": "hips"},
        {"name": "neck", "head": [0.0, 0.0, 0.770], "tail": [0.0, 0.0, 0.858], "parent": "spine"},
        {"name": "head", "head": [0.0, 0.0, 0.858], "tail": [0.0, 0.0, 1.000], "parent": "neck"},
        {"name": "clavicle.L", "head": [0.0, 0.0, 0.770], "tail": [0.244, 0.0, 0.770], "parent": "spine"},
        {"name": "upper_arm.L", "head": [0.244, 0.0, 0.770], "tail": [0.583, 0.0, 0.770], "parent": "clavicle.L"},
        {"name": "forearm.L", "head": [0.583, 0.0, 0.770], "tail": [0.881, 0.0, 0.770], "parent": "upper_arm.L"},
        {"name": "hand.L", "head": [0.881, 0.0, 0.770], "tail": [1.000, 0.0, 0.770], "parent": "forearm.L"},
        {"name": "clavicle.R", "head": [0.0, 0.0, 0.770], "tail": [-0.244, 0.0, 0.770], "parent": "spine"},
        {"name": "upper_arm.R", "head": [-0.244, 0.0, 0.770], "tail": [-0.583, 0.0, 0.770], "parent": "clavicle.R"},
        {"name": "forearm.R", "head": [-0.583, 0.0, 0.770], "tail": [-0.881, 0.0, 0.770], "parent": "upper_arm.R"},
        {"name": "hand.R", "head": [-0.881, 0.0, 0.770], "tail": [-1.000, 0.0, 0.770], "parent": "forearm.R"},
        {"name": "thigh.L", "head": [0.157, 0.0, 0.458], "tail": [0.179, 0.0, 0.239], "parent": "hips"},
        {"name": "shin.L", "head": [0.179, 0.0, 0.239], "tail": [0.208, 0.0, 0.013], "parent": "thigh.L"},
        {"name": "foot.L", "head": [0.208, 0.0, 0.013], "tail": [0.208, -0.78, 0.0], "parent": "shin.L"},
        {"name": "thigh.R", "head": [-0.157, 0.0, 0.458], "tail": [-0.179, 0.0, 0.239], "parent": "hips"},
        {"name": "shin.R", "head": [-0.179, 0.0, 0.239], "tail": [-0.208, 0.0, 0.013], "parent": "thigh.R"},
        {"name": "foot.R", "head": [-0.208, 0.0, 0.013], "tail": [-0.208, -0.78, 0.0], "parent": "shin.R"},
    ],
    "x_normalizer": 1.0,
    "y_normalizer": 1.0,
    "z_min_frac": 0.013,
}

ACTIONS: list[dict[str, Any]] = [
    {
        "id": "elbow_test",
        "name": "肘部测试",
        "label": "肘部测试",
        "duration_seconds": 1.0,
        "loop": False,
        "description": "右前臂 0.5s 屈曲 65° 的绑定回归动作",
    }
]

DEFAULT_RESOURCE_LIBRARY: dict[str, Any] = {
    "schema_version": 1,
    "rig_templates": [STANDARD_HUMANOID_18],
    "actions": ACTIONS,
    "static_categories": ["building", "static", "environment"],
    "humanoid_categories": ["humanoid", "unit", "character"],
}


def load_templates(path: Path | None = None) -> dict[str, Any]:
    if path and path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return DEFAULT_RESOURCE_LIBRARY


def template_by_id(template_id: str, path: Path | None = None) -> dict[str, Any]:
    data = load_templates(path)
    for item in data.get("rig_templates", []):
        if item.get("id") == template_id:
            return item
    raise KeyError(f"未知骨架模板: {template_id}")
