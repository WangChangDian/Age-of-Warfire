#!/usr/bin/env python3
"""Generate the deterministic 4V4 Grand Frontier map fixture."""
from __future__ import annotations

import json
from pathlib import Path

SIZE = 64
MAP_ROOT = Path("game/godot/data/content_packs/core.base/content/maps/warfire_grand_frontier")
SPAWNS = [
    ("spawn.warfire.team1.slot1", "team.one", 1, (8, 8), 2),
    ("spawn.warfire.team1.slot2", "team.one", 2, (19, 8), 2),
    ("spawn.warfire.team1.slot3", "team.one", 3, (8, 19), 2),
    ("spawn.warfire.team1.slot4", "team.one", 4, (19, 19), 2),
    ("spawn.warfire.team2.slot1", "team.two", 1, (55, 55), 6),
    ("spawn.warfire.team2.slot2", "team.two", 2, (44, 55), 6),
    ("spawn.warfire.team2.slot3", "team.two", 3, (55, 44), 6),
    ("spawn.warfire.team2.slot4", "team.two", 4, (44, 44), 6),
]
RESOURCE_OFFSETS = [
    ("food", "a", "resource.food", (-4, 0), 650),
    ("food", "b", "resource.food", (3, 3), 650),
    ("wood", "a", "resource.wood", (3, 0), 550),
    ("wood", "b", "resource.wood", (-4, 3), 550),
    ("gold", "a", "resource.gold", (0, -4), 450),
]


def dump(value: object, path: Path) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def mirror_rect(rect: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    x, y, w, h = rect
    return (SIZE - x - w, SIZE - y - h, w, h)


def main() -> None:
    MAP_ROOT.mkdir(parents=True, exist_ok=True)
    blockers = [[0 for _ in range(SIZE)] for _ in range(SIZE)]
    # Four symmetric rock shelves frame a central open arena and leave broad
    # lanes between the two team settlements.
    rectangles = [
        (22, 24, 6, 5),
        (36, 24, 6, 5),
        (22, 35, 6, 5),
        (36, 35, 6, 5),
        (30, 30, 4, 4),
    ]
    for rect in rectangles:
        for target in (rect, mirror_rect(rect)):
            x, y, w, h = target
            for row in range(y, y + h):
                for col in range(x, x + w):
                    blockers[row][col] = 1
    move_cost = [[1 for _ in range(SIZE)] for _ in range(SIZE)]
    dump({"schema_version": 1, "kind": "blocker_grid", "size_cells": [SIZE, SIZE], "values": blockers}, MAP_ROOT / "blockers.json")
    dump({"schema_version": 1, "kind": "move_cost_grid", "size_cells": [SIZE, SIZE], "values": move_cost}, MAP_ROOT / "move_cost.json")

    spawns = []
    for spawn_id, team_id, team_slot, cell, facing in SPAWNS:
        spawns.append({
            "spawn_id": spawn_id,
            "team_id": team_id,
            "team_slot": team_slot,
            "cell": list(cell),
            "facing": facing,
            "safe_radius_cells": 3,
        })

    resources = []
    for spawn_id, team_id, team_slot, (x, y), _facing in SPAWNS:
        if team_id != "team.one":
            continue
        for kind, suffix, resource_type, (dx, dy), amount in RESOURCE_OFFSETS:
            resources.append({
                "resource_node_id": f"resource_node.warfire.t1.s{team_slot}.{kind}.{suffix}",
                "resource_type_id": resource_type,
                "cell": [x + dx, y + dy],
                "initial_amount": amount,
                "gather_profile_id": "gather.core.basic",
            })
            resources.append({
                "resource_node_id": f"resource_node.warfire.t2.s{team_slot}.{kind}.{suffix}",
                "resource_type_id": resource_type,
                "cell": [SIZE - 1 - (x + dx), SIZE - 1 - (y + dy)],
                "initial_amount": amount,
                "gather_profile_id": "gather.core.basic",
            })
    # Keep the resource list sorted by stable IDs after mirroring/team expansion.
    resources.sort(key=lambda item: item["resource_node_id"])
    definition = {
        "id": "map.warfire_grand_frontier",
        "schema_version": 1,
        "content_version": "0.1.0",
        "name_key": "map.warfire_grand_frontier.name",
        "description_key": "map.warfire_grand_frontier.description",
        "projection": {"type": "ISOMETRIC_2_1", "cell_world_size": [128, 64], "origin": [0, 0]},
        "size_cells": [SIZE, SIZE],
        "biome_id": "biome.temperate_grassland",
        "decoration_seed": 20261214,
        "terrain_layers": [],
        "navigation": {
            "profile_id": "navigation.rts_default",
            "blocker_ref": "content/maps/warfire_grand_frontier/blockers.json",
            "cost_ref": "content/maps/warfire_grand_frontier/move_cost.json",
        },
        "building_zones": [],
        "player_spawns": spawns,
        "resource_nodes": resources,
        "decorations": [],
        "environment_profile_id": "environment.clear_day",
        "balance_profile_id": "balance.4v4.prototype",
        "metadata": {
            "author": "Warfire project",
            "license_ref": "license_manifest.json",
            "tags": ["prototype", "4v4", "rotational_symmetry"],
            "symmetry_profile_id": "symmetry.rotational_180",
        },
    }
    dump(definition, MAP_ROOT / "map.json")
    print(f"generated {MAP_ROOT} spawns={len(spawns)} resources={len(resources)}")


if __name__ == "__main__":
    main()
