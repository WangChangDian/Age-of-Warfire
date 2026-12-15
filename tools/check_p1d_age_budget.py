#!/usr/bin/env python3
"""Audit P1-D age/economy budgets from content definitions.

This script is read-only. It does not modify maps, content packs, or balance
thresholds. Default mode reports feasibility and exits 0; --strict exits 1 when
the supplied scenario exceeds available resources.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PACK = ROOT / "game/godot/data/content_packs/core.base"
DEFAULT_SCENARIO = ROOT / "tools/fixtures/p1d_age_budget_scenario.json"


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def load_pack_definitions(pack_root: Path) -> dict[str, dict[str, dict[str, Any]]]:
    manifest = load_json(pack_root / "manifest.json")
    definitions: dict[str, dict[str, dict[str, Any]]] = {
        "ages": {},
        "technologies": {},
        "buildings": {},
        "units": {},
        "starting": {},
        "ai_profiles": {},
        "maps": {},
        "technology_trees": {},
    }
    for entry in manifest.get("files", []):
        rel = str(entry.get("path", ""))
        if not rel.endswith(".json"):
            continue
        path = pack_root / rel
        data = load_json(path)
        def_id = str(data.get("id", ""))
        if not def_id:
            continue
        if rel.startswith("content/ages/"):
            definitions["ages"][def_id] = data
        elif rel.startswith("content/technologies/"):
            definitions["technologies"][def_id] = data
        elif rel.startswith("content/buildings/"):
            definitions["buildings"][def_id] = data
        elif rel.startswith("content/units/"):
            definitions["units"][def_id] = data
        elif rel.startswith("content/starting/"):
            definitions["starting"][def_id] = data
        elif rel.startswith("content/profiles/") and data.get("difficulty"):
            definitions["ai_profiles"][def_id] = data
        elif rel.startswith("content/maps/") and rel.endswith("/map.json"):
            definitions["maps"][def_id] = data
        elif rel.startswith("content/technology_trees/"):
            definitions["technology_trees"][def_id] = data
    return definitions


def add_cost(target: dict[str, int], cost: dict[str, Any], multiplier: int = 1) -> None:
    for resource_id, amount in cost.items():
        target[str(resource_id)] = target.get(str(resource_id), 0) + int(amount) * multiplier


def aggregate_cost(items: list[dict[str, Any]]) -> dict[str, int]:
    result: dict[str, int] = {}
    for item in items:
        add_cost(result, item.get("cost", {}))
    return result


def resource_ids_from(*costs: dict[str, int]) -> list[str]:
    ids: set[str] = set()
    for cost in costs:
        ids.update(cost.keys())
    return sorted(ids)


def sorted_cost(cost: dict[str, int]) -> dict[str, int]:
    return {key: cost[key] for key in sorted(cost)}


def age_chain(definitions: dict[str, dict[str, dict[str, Any]]], start_age_id: str, target_age_id: str) -> list[dict[str, Any]]:
    ages = definitions["ages"]
    if start_age_id not in ages or target_age_id not in ages:
        raise ValueError(f"Missing age definition: {start_age_id} -> {target_age_id}")
    chain: list[dict[str, Any]] = []
    current = target_age_id
    seen: set[str] = set()
    while current != start_age_id:
        if current in seen:
            raise ValueError(f"Cycle in age prerequisites at {current}")
        seen.add(current)
        age = ages.get(current)
        if age is None:
            raise ValueError(f"Missing age definition: {current}")
        chain.append(age)
        previous = age.get("prerequisite_age_id")
        if not previous:
            raise ValueError(f"Age {current} does not chain back to {start_age_id}")
        current = str(previous)
    chain.reverse()
    return chain


def technology_route(
    definitions: dict[str, dict[str, dict[str, Any]]],
    tree_id: str,
    ages_in_route: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    trees = definitions["technology_trees"]
    tree = trees.get(tree_id)
    if tree is None:
        raise ValueError(f"Missing technology tree: {tree_id}")
    nodes_by_age = {
        str(node.get("age_id", "")): node
        for node in tree.get("nodes", [])
        if isinstance(node, dict)
    }
    required_ids: list[str] = []

    def add_required(tech_id: str) -> None:
        tech_id = str(tech_id)
        if tech_id in required_ids:
            return
        tech = definitions["technologies"].get(tech_id)
        if tech is None:
            raise ValueError(f"Technology tree references unknown technology: {tech_id}")
        for prerequisite in tech.get("prerequisite_ids", []):
            add_required(str(prerequisite))
        required_ids.append(tech_id)

    required_building_ids: list[str] = []
    for age in ages_in_route:
        node = nodes_by_age.get(str(age["id"]))
        if node is None:
            raise ValueError(f"Technology tree {tree_id} has no node for {age['id']}")
        for tech_id in node.get("required_technology_ids", []):
            add_required(str(tech_id))
        for building_id in node.get("required_building_ids", []):
            building_id = str(building_id)
            if building_id not in required_building_ids:
                required_building_ids.append(building_id)
    for tech_id in required_ids:
        if tech_id not in definitions["technologies"]:
            raise ValueError(f"Unknown technology on route: {tech_id}")
    return [definitions["technologies"][tech_id] for tech_id in required_ids]


def resolve_required_buildings(
    definitions: dict[str, dict[str, dict[str, Any]]],
    route_building_ids: list[str],
    scenario_building_ids: list[str],
) -> list[dict[str, Any]]:
    ids: list[str] = []
    for building_id in [*route_building_ids, *scenario_building_ids]:
        building_id = str(building_id)
        building = definitions["buildings"].get(building_id)
        if building is None:
            raise ValueError(f"Unknown building requirement: {building_id}")
        if building_id not in ids:
            ids.append(building_id)
    return [definitions["buildings"][building_id] for building_id in ids]


def round_up(value: int, quantum: int) -> int:
    if quantum <= 1:
        return value
    return int(math.ceil(value / quantum) * quantum)


def build_report(pack_root: Path, scenario_path: Path) -> dict[str, Any]:
    scenario = load_json(scenario_path)
    definitions = load_pack_definitions(pack_root)
    manifest = load_json(pack_root / "manifest.json")

    players = int(scenario.get("players", 2))
    if players <= 0:
        raise ValueError("players must be positive")
    target_age_id = str(scenario.get("target_age_id", "age.4"))
    starting_id = str(scenario.get("starting_profile_id", "starting.core.standard"))
    ai_id = str(scenario.get("ai_profile_id", "ai.normal"))
    map_id = str(scenario.get("map_id", "map.warfire_crossroads"))
    tree_id = str(scenario.get("technology_tree_id", "technology_tree.core.warfire"))

    starting = definitions["starting"].get(starting_id)
    ai_profile = definitions["ai_profiles"].get(ai_id)
    map_data = definitions["maps"].get(map_id)
    if starting is None:
        raise ValueError(f"Unknown starting profile: {starting_id}")
    if ai_profile is None:
        raise ValueError(f"Unknown AI profile: {ai_id}")
    if map_data is None:
        raise ValueError(f"Unknown map: {map_id}")

    initial_age_id = str(starting.get("initial_age_id", "age.1"))
    age_route = age_chain(definitions, initial_age_id, target_age_id)
    technology_route_defs = technology_route(definitions, tree_id, age_route)

    worker_unit_id = str(ai_profile.get("economy_unit_id", "unit.core.villager"))
    worker_unit = definitions["units"].get(worker_unit_id)
    if worker_unit is None:
        raise ValueError(f"Unknown economy unit: {worker_unit_id}")
    initial_workers = int(starting.get("initial_worker_count", 0))
    target_workers = int(ai_profile.get("target_worker_count", initial_workers))
    additional_workers = max(0, target_workers - initial_workers)

    population_building_id = str(
        scenario.get("population_building_id", ai_profile.get("population_building_id", "building.core.house"))
    )
    population_building_count = int(scenario.get("population_building_count_per_player", 2))
    defensive_unit_id = str(scenario.get("defensive_unit_id", "unit.core.swordsman"))
    defensive_unit_count = int(scenario.get("defensive_unit_count_per_player", 6))
    required_units = scenario.get("required_units_per_player", {})
    if not isinstance(required_units, dict):
        raise ValueError("required_units_per_player must be an object")

    route_building_ids = []
    tree = definitions["technology_trees"].get(tree_id, {})
    for node in tree.get("nodes", []):
        if str(node.get("age_id", "")) in {str(age["id"]) for age in age_route}:
            route_building_ids.extend(str(item) for item in node.get("required_building_ids", []))
    scenario_buildings = [
        str(item)
        for item in scenario.get("required_buildings_per_player", [])
    ]
    buildings = resolve_required_buildings(definitions, route_building_ids, scenario_buildings)

    population_building = definitions["buildings"].get(population_building_id)
    defensive_unit = definitions["units"].get(defensive_unit_id)
    if population_building is None:
        raise ValueError(f"Unknown population building: {population_building_id}")
    if defensive_unit is None:
        raise ValueError(f"Unknown defensive unit: {defensive_unit_id}")

    line_items: list[dict[str, Any]] = []
    for age in age_route:
        line_items.append({
            "category": "age_upgrade",
            "id": age["id"],
            "count": 1,
            "cost": age.get("upgrade_cost", {}),
            "time_ticks": int(age.get("upgrade_time_ticks", 0)),
        })
    for tech in technology_route_defs:
        line_items.append({
            "category": "required_technology",
            "id": tech["id"],
            "count": 1,
            "cost": tech.get("cost", {}),
            "time_ticks": int(tech.get("research_time_ticks", 0)),
        })
    line_items.append({
        "category": "economy_unit",
        "id": worker_unit_id,
        "count": additional_workers,
        "cost": worker_unit.get("cost", {}),
        "time_ticks": 0,
    })
    line_items.append({
        "category": "population_building",
        "id": population_building_id,
        "count": population_building_count,
        "cost": population_building.get("cost", {}),
        "time_ticks": int(population_building.get("construction_time_ticks", 0)) * population_building_count,
    })
    line_items.append({
        "category": "defensive_unit",
        "id": defensive_unit_id,
        "count": defensive_unit_count,
        "cost": defensive_unit.get("cost", {}),
        "time_ticks": 0,
    })
    for unit_id, count in sorted(required_units.items()):
        unit = definitions["units"].get(str(unit_id))
        if unit is None:
            raise ValueError(f"Unknown required unit: {unit_id}")
        count_int = int(count)
        if count_int < 0:
            raise ValueError(f"Negative required unit count: {unit_id}")
        line_items.append({
            "category": "required_unit",
            "id": str(unit_id),
            "count": count_int,
            "cost": unit.get("cost", {}),
            "time_ticks": 0,
        })
    for building in buildings:
        line_items.append({
            "category": "required_building",
            "id": building["id"],
            "count": 1,
            "cost": building.get("cost", {}),
            "time_ticks": int(building.get("construction_time_ticks", 0)),
        })

    per_player_cost: dict[str, int] = {}
    research_and_upgrade_ticks = 0
    for item in line_items:
        add_cost(per_player_cost, item.get("cost", {}), int(item["count"]))
        if item["category"] in {"age_upgrade", "required_technology"}:
            research_and_upgrade_ticks += int(item.get("time_ticks", 0))

    starting_resources = {
        str(key): int(value)
        for key, value in starting.get("initial_resources", {}).items()
    }
    starting_total = {
        resource_id: amount * players for resource_id, amount in starting_resources.items()
    }
    map_supply: dict[str, int] = {}
    node_counts: dict[str, int] = {}
    for node in map_data.get("resource_nodes", []):
        resource_id = str(node.get("resource_type_id", ""))
        if not resource_id:
            continue
        map_supply[resource_id] = map_supply.get(resource_id, 0) + int(node.get("initial_amount", 0))
        node_counts[resource_id] = node_counts.get(resource_id, 0) + 1

    resources = resource_ids_from(per_player_cost, starting_total, map_supply)
    two_player_cost = {rid: per_player_cost.get(rid, 0) * players for rid in resources}
    margin_rate = float(scenario.get("margin_rate", 0.18))
    if not (0.0 <= margin_rate <= 1.0):
        raise ValueError("margin_rate must be between 0 and 1")
    total_required_with_margin = {
        rid: int(math.ceil(two_player_cost.get(rid, 0) * (1.0 + margin_rate)))
        for rid in resources
    }
    required_map_supply = {
        rid: max(0, total_required_with_margin.get(rid, 0) - starting_total.get(rid, 0))
        for rid in resources
    }
    surplus = {
        rid: map_supply.get(rid, 0) - required_map_supply.get(rid, 0)
        for rid in resources
    }
    feasible = all(value >= 0 for value in surplus.values())

    rounding = int(scenario.get("round_supply_to", 50))
    suggested_map_supply = {
        rid: round_up(max(map_supply.get(rid, 0), required_map_supply.get(rid, 0)), rounding)
        for rid in resources
    }
    suggested_per_node = {
        rid: round_up(
            int(math.ceil(suggested_map_supply.get(rid, 0) / max(1, node_counts.get(rid, 0)))),
            rounding,
        )
        for rid in resources
    }

    return {
        "pack_id": manifest.get("pack_id", ""),
        "content_version": manifest.get("content_version", ""),
        "catalog_hash": manifest.get("root_hash", ""),
        "map_id": map_id,
        "ai_profile_id": ai_id,
        "starting_profile_id": starting_id,
        "target_age_id": target_age_id,
        "players": players,
        "age_route": [str(age["id"]) for age in age_route],
        "required_technology_ids": [str(tech["id"]) for tech in technology_route_defs],
        "required_building_ids": [str(building["id"]) for building in buildings],
        "line_items": [
            {
                "category": item["category"],
                "id": item["id"],
                "count": int(item["count"]),
                "cost": sorted_cost({str(k): int(v) for k, v in item.get("cost", {}).items()}),
                "time_ticks": int(item.get("time_ticks", 0)),
            }
            for item in line_items
        ],
        "per_player_cost": sorted_cost(per_player_cost),
        "players_total_cost": sorted_cost(two_player_cost),
        "starting_resources_per_player": sorted_cost(starting_resources),
        "starting_total": sorted_cost(starting_total),
        "map_supply": sorted_cost(map_supply),
        "node_counts": {rid: node_counts.get(rid, 0) for rid in resources},
        "margin_rate": margin_rate,
        "players_total_required_with_margin": sorted_cost(total_required_with_margin),
        "required_map_supply_with_margin": sorted_cost(required_map_supply),
        "surplus_or_deficit_with_margin": {rid: surplus[rid] for rid in resources},
        "feasible_with_margin": feasible,
        "suggested_minimum_map_supply": sorted_cost(suggested_map_supply),
        "suggested_per_node_amount_if_uniform": sorted_cost(suggested_per_node),
        "research_and_upgrade_ticks": research_and_upgrade_ticks,
    }


def print_report_text(report: dict[str, Any]) -> None:
    print("P1D AGE BUDGET AUDIT")
    print(
        f"pack={report['pack_id']} version={report['content_version']} "
        f"catalog_hash={report['catalog_hash']}"
    )
    print(
        f"map={report['map_id']} players={report['players']} "
        f"target={report['target_age_id']} ai={report['ai_profile_id']}"
    )
    print(f"ages={','.join(report['age_route'])}")
    print(f"required_technologies={','.join(report['required_technology_ids'])}")
    print(f"required_buildings={','.join(report['required_building_ids'])}")
    print("-- line_items --")
    for item in report["line_items"]:
        print(
            f"{item['category']:22s} {item['id']:34s} x{item['count']:<3d} "
            f"cost={json.dumps(item['cost'], sort_keys=True, separators=(',', ':'))} "
            f"time_ticks={item['time_ticks']}"
        )
    print(f"per_player_cost={json.dumps(report['per_player_cost'], sort_keys=True)}")
    print(f"players_total_cost={json.dumps(report['players_total_cost'], sort_keys=True)}")
    print(f"starting_total={json.dumps(report['starting_total'], sort_keys=True)}")
    print(f"map_supply={json.dumps(report['map_supply'], sort_keys=True)}")
    print(f"margin_rate={report['margin_rate']:.2f}")
    print(
        "players_total_required_with_margin="
        + json.dumps(report["players_total_required_with_margin"], sort_keys=True)
    )
    print(
        "required_map_supply_with_margin="
        + json.dumps(report["required_map_supply_with_margin"], sort_keys=True)
    )
    print(
        "surplus_or_deficit_with_margin="
        + json.dumps(report["surplus_or_deficit_with_margin"], sort_keys=True)
    )
    print(f"feasible_with_margin={str(report['feasible_with_margin']).lower()}")
    print(
        "suggested_minimum_map_supply="
        + json.dumps(report["suggested_minimum_map_supply"], sort_keys=True)
    )
    print(
        "suggested_per_node_amount_if_uniform="
        + json.dumps(report["suggested_per_node_amount_if_uniform"], sort_keys=True)
    )
    print(f"research_and_upgrade_ticks={report['research_and_upgrade_ticks']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=DEFAULT_PACK)
    parser.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO)
    parser.add_argument("--json", action="store_true", help="Print JSON instead of text")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero when the scenario exceeds current resources",
    )
    args = parser.parse_args()
    report = build_report(args.pack.resolve(), args.scenario.resolve())
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print_report_text(report)
    if args.strict and not report["feasible_with_margin"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
