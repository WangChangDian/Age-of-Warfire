#!/usr/bin/env python3
"""Generate deterministic logic grids for the P1 prototype map.

The generated JSON files are committed content and referenced by the map
definition. Re-running this tool must produce byte-identical output.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAP_DIR = ROOT / "game/godot/data/content_packs/core.base/content/maps/warfire_crossroads"
SIZE = 48
SPAWNS = ((8, 8), (39, 39))
RESOURCE_CELLS = (
    (13, 8), (8, 13), (5, 11), (11, 5), (14, 14),
    (34, 39), (39, 34), (42, 36), (36, 42), (33, 33),
)


def mirror(cell: tuple[int, int]) -> tuple[int, int]:
    return SIZE - 1 - cell[0], SIZE - 1 - cell[1]


def rectangle(x0: int, y0: int, x1: int, y1: int) -> set[tuple[int, int]]:
    return {(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)}


def protected(cell: tuple[int, int]) -> bool:
    x, y = cell
    if any(max(abs(x - sx), abs(y - sy)) <= 6 for sx, sy in SPAWNS):
        return True
    if any(max(abs(x - rx), abs(y - ry)) <= 2 for rx, ry in RESOURCE_CELLS):
        return True
    return False


def symmetric_cells(source: set[tuple[int, int]]) -> set[tuple[int, int]]:
    result: set[tuple[int, int]] = set()
    for cell in source:
        result.add(cell)
        result.add(mirror(cell))
    return result


def build_grids() -> tuple[list[list[int]], list[list[int]]]:
    blockers = symmetric_cells(
        rectangle(20, 7, 23, 10)
        | rectangle(5, 24, 8, 27)
        | rectangle(24, 18, 25, 19)
    )
    blockers = {cell for cell in blockers if not protected(cell)}

    forest_cost = symmetric_cells(
        rectangle(16, 5, 19, 8)
        | rectangle(9, 17, 12, 20)
        | rectangle(27, 14, 30, 17)
        | rectangle(14, 27, 17, 30)
    )
    forest_cost = {cell for cell in forest_cost if not protected(cell)}

    blocker_values = [
        [1 if (x, y) in blockers else 0 for x in range(SIZE)]
        for y in range(SIZE)
    ]
    cost_values = []
    for y in range(SIZE):
        row: list[int] = []
        for x in range(SIZE):
            if (x, y) in blockers:
                row.append(3)
            elif (x, y) in forest_cost:
                row.append(2)
            else:
                row.append(1)
        cost_values.append(row)
    return blocker_values, cost_values


def write_grid(path: Path, values: list[list[int]], kind: str) -> None:
    data = {
        "schema_version": 1,
        "kind": kind,
        "size_cells": [SIZE, SIZE],
        "values": values,
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    MAP_DIR.mkdir(parents=True, exist_ok=True)
    blockers, costs = build_grids()
    write_grid(MAP_DIR / "blockers.json", blockers, "blocker_grid")
    write_grid(MAP_DIR / "move_cost.json", costs, "move_cost_grid")
    print(f"generated {SIZE}x{SIZE} map grids in {MAP_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
