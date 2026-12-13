#!/usr/bin/env python3
"""Validate a Warfire content pack, references, hashes, and P1 map invariants."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "game/godot/schemas/v1"

PREFIX_SCHEMA = {
    "resource.": "resource.schema.json",
    "movement.": "movement-profile.schema.json",
    "formation.": "formation-profile.schema.json",
    "balance.": "balance-profile.schema.json",
    "attack.": "attack-profile.schema.json",
    "gather.": "gather-profile.schema.json",
    "production.": "production-profile.schema.json",
    "repair.": "repair-profile.schema.json",
    "unit.": "unit.schema.json",
    "building.": "building.schema.json",
    "starting.": "starting-profile.schema.json",
    "civ.": "civilization.schema.json",
    "age.": "age.schema.json",
    "tech.": "technology.schema.json",
    "ability.": "ability.schema.json",
    "effect.": "effect.schema.json",
    "map.": "map.schema.json",
}


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def root_hash(files: list[dict[str, object]]) -> str:
    digest = hashlib.sha256()
    for item in files:
        digest.update(f"{item['path']}\0{item['size_bytes']}\0{item['sha256']}\n".encode("utf-8"))
    return f"sha256:{digest.hexdigest()}"


def schema_validator(name: str, registry: Registry) -> Draft202012Validator:
    data = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    return Draft202012Validator(data, registry=registry)


def validate_pack(pack_root: Path) -> list[str]:
    errors: list[str] = []
    registry = Registry()
    schemas: dict[str, dict[str, object]] = {}
    for path in sorted(SCHEMAS.glob("*.schema.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(data)
        schemas[path.name] = data
        registry = registry.with_resource(data["$id"], Resource.from_contents(data))

    manifest_path = pack_root / "manifest.json"
    if not manifest_path.exists():
        return [f"missing manifest: {manifest_path}"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for error in schema_validator("content-pack.schema.json", registry).iter_errors(manifest):
        fail(errors, f"manifest/{'/'.join(map(str, error.absolute_path))}: {error.message}")

    files = manifest.get("files", [])
    listed_paths = {item["path"] for item in files}
    actual_paths = {
        path.relative_to(pack_root).as_posix()
        for path in pack_root.rglob("*")
        if path.is_file()
        and path.name != "manifest.json"
        and "reports" not in path.relative_to(pack_root).parts
    }
    if listed_paths != actual_paths:
        fail(errors, f"manifest file list mismatch missing={sorted(actual_paths - listed_paths)} extra={sorted(listed_paths - actual_paths)}")
    for item in files:
        path = pack_root / item["path"]
        if not path.exists():
            continue
        if path.stat().st_size != item["size_bytes"]:
            fail(errors, f"{item['path']}: size mismatch")
        if sha256_file(path) != item["sha256"]:
            fail(errors, f"{item['path']}: sha256 mismatch")
    if root_hash(files) != manifest.get("root_hash"):
        fail(errors, "manifest root_hash mismatch")

    definitions: dict[str, dict[str, object]] = {}
    definition_paths: dict[str, Path] = {}
    for relative in manifest.get("entry_definitions", []):
        path = pack_root / relative
        if not path.exists():
            fail(errors, f"missing entry definition: {relative}")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        content_id = data.get("id")
        if not content_id:
            fail(errors, f"{relative}: missing id")
            continue
        if content_id in definitions:
            fail(errors, f"{relative}: duplicate id {content_id}")
            continue
        schema_name = next((schema for prefix, schema in PREFIX_SCHEMA.items() if content_id.startswith(prefix)), None)
        if schema_name is None:
            fail(errors, f"{relative}: unknown definition prefix for {content_id}")
            continue
        for error in schema_validator(schema_name, registry).iter_errors(data):
            fail(errors, f"{relative}/{ '/'.join(map(str, error.absolute_path)) }: {error.message}")
        definitions[content_id] = data
        definition_paths[content_id] = path

    resources = {key for key in definitions if key.startswith("resource.")}

    def require(reference: object, owner: str, label: str) -> None:
        if reference is None:
            return
        if reference not in definitions:
            fail(errors, f"{owner}: missing {label} reference {reference}")

    for content_id, data in definitions.items():
        if content_id.startswith("movement."):
            require(data.get("formation_profile_id"), content_id, "formation_profile_id")
        elif content_id.startswith("unit."):
            for field in ("attack_profile_id", "movement_profile_id"):
                require(data.get(field), content_id, field)
            for resource_id in data.get("cost", {}):
                if resource_id not in resources:
                    fail(errors, f"{content_id}: unknown cost resource {resource_id}")
        elif content_id.startswith("building."):
            for field in ("production_profile_id", "attack_profile_id"):
                require(data.get(field), content_id, field)
            for resource_id in data.get("cost", {}):
                if resource_id not in resources:
                    fail(errors, f"{content_id}: unknown cost resource {resource_id}")
        elif content_id.startswith("production."):
            for entry in data.get("entries", []):
                require(entry.get("unit_id"), content_id, "unit_id")
        elif content_id.startswith("gather."):
            for resource_id in data.get("resource_ids", []):
                if resource_id not in resources:
                    fail(errors, f"{content_id}: unknown resource {resource_id}")
        elif content_id.startswith("balance."):
            military_values = data.get("military_unit_values", {})
            for unit_id in military_values:
                require(unit_id, content_id, "military_unit_id")
            for unit_id, unit in definitions.items():
                if unit_id.startswith("unit.") and "tag.worker" not in unit.get("tags", []) \
                        and unit_id not in military_values:
                    fail(errors, f"{content_id}: missing military value for {unit_id}")
        elif content_id.startswith("starting."):
            require(data.get("initial_age_id"), content_id, "initial_age_id")
            require(data.get("main_base_building_id"), content_id, "main_base_building_id")
            require(data.get("repair_profile_id"), content_id, "repair_profile_id")
            for unit_id in data.get("initial_unit_ids", []):
                require(unit_id, content_id, "initial_unit_id")
            for building_id in data.get("initial_building_ids", []):
                require(building_id, content_id, "initial_building_id")
            for resource_id in data.get("initial_resources", {}):
                if resource_id not in resources:
                    fail(errors, f"{content_id}: unknown initial resource {resource_id}")
        elif content_id.startswith("civ."):
            require(data.get("starting_profile_id"), content_id, "starting_profile_id")
            for field in ("unit_roster", "building_roster", "passive_ability_ids"):
                for reference in data.get(field, []):
                    require(reference, content_id, field)
        elif content_id.startswith("age."):
            for field in ("unlock_unit_ids", "unlock_building_ids", "unlock_technology_ids"):
                for reference in data.get(field, []):
                    require(reference, content_id, field)
        elif content_id.startswith("tech."):
            require(data.get("age_id"), content_id, "age_id")
            for prerequisite in data.get("prerequisite_ids", []):
                require(prerequisite, content_id, "prerequisite_id")

    for content_id, data in definitions.items():
        if not content_id.startswith("map."):
            continue
        require(data.get("balance_profile_id"), content_id, "balance_profile_id")
        size = data.get("size_cells")
        nav = data.get("navigation", {})
        grids: dict[str, list[list[int]]] = {}
        for label, ref in (("blocker", nav.get("blocker_ref")), ("cost", nav.get("cost_ref"))):
            path = pack_root / ref
            if not path.exists():
                fail(errors, f"{content_id}: missing {label} grid {ref}")
                continue
            grid = json.loads(path.read_text(encoding="utf-8"))
            if grid.get("size_cells") != size:
                fail(errors, f"{content_id}: {label} grid size mismatch")
            values = grid.get("values", [])
            if len(values) != size[1] or any(len(row) != size[0] for row in values):
                fail(errors, f"{content_id}: {label} grid dimensions mismatch")
            grids[label] = values
        for node in data.get("resource_nodes", []):
            require(node.get("resource_type_id"), content_id, "resource_type_id")
            require(node.get("gather_profile_id"), content_id, "gather_profile_id")
            x, y = node.get("cell", (-1, -1))
            if not (0 <= x < size[0] and 0 <= y < size[1]):
                fail(errors, f"{content_id}: resource node out of bounds {node.get('resource_node_id')}")
            elif grids.get("blocker") and grids["blocker"][y][x] != 0:
                fail(errors, f"{content_id}: resource node on blocked cell {node.get('resource_node_id')}")
        for spawn in data.get("player_spawns", []):
            x, y = spawn.get("cell", (-1, -1))
            if not (0 <= x < size[0] and 0 <= y < size[1]):
                fail(errors, f"{content_id}: spawn out of bounds {spawn.get('spawn_id')}")
            elif grids.get("blocker") and grids["blocker"][y][x] != 0:
                fail(errors, f"{content_id}: spawn on blocked cell {spawn.get('spawn_id')}")
        metadata = data.get("metadata", {})
        if metadata.get("symmetry_profile_id") == "symmetry.rotational_180":
            width, height = size
            for label in ("blocker", "cost"):
                values = grids.get(label, [])
                for y in range(height):
                    for x in range(width):
                        if values[y][x] != values[height - 1 - y][width - 1 - x]:
                            fail(errors, f"{content_id}: {label} grid is not rotational-symmetric at {(x, y)}")
                            break
                    else:
                        continue
                    break
            nodes = {node.get("resource_node_id"): node for node in data.get("resource_nodes", [])}
            for node in nodes.values():
                width, height = size
                x, y = node.get("cell", (-1, -1))
                mirror_cell = (width - 1 - x, height - 1 - y)
                matches = [
                    other for other in nodes.values()
                    if tuple(other.get("cell", (-1, -1))) == mirror_cell
                    and other.get("resource_type_id") == node.get("resource_type_id")
                    and other.get("initial_amount") == node.get("initial_amount")
                ]
                if not matches:
                    fail(errors, f"{content_id}: resource node {node.get('resource_node_id')} has no mirrored pair")

    for relative in manifest.get("entry_definitions", []):
        path = pack_root / relative
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for marker in ("TODO", "PLACEHOLDER", "sha256:" + "0" * 64):
            if marker in text:
                fail(errors, f"{relative}: forbidden placeholder marker {marker}")

    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pack_root", type=Path)
    args = parser.parse_args()
    errors = validate_pack(args.pack_root.resolve())
    if errors:
        print("CONTENT PACK VALIDATION FAILED")
        for error in errors:
            print(" -", error)
        raise SystemExit(1)
    print("CONTENT PACK VALIDATION PASSED")


if __name__ == "__main__":
    main()
