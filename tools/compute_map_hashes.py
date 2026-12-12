#!/usr/bin/env python3
"""Compute deterministic Warfire map hashes from a validated content pack.

The hash contract is intentionally closed: every MapDefinition top-level field
must be classified as logical, presentation, or root-only. Adding a field
without updating this tool fails closed instead of silently escaping a hash.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

HASH_CONTRACT_VERSION = 1
LOGICAL_FIELDS = {
    "id",
    "schema_version",
    "content_version",
    "size_cells",
    "navigation",
    "building_zones",
    "player_spawns",
    "resource_nodes",
    "balance_profile_id",
}
PRESENTATION_FIELDS = {
    "name_key",
    "description_key",
    "projection",
    "biome_id",
    "decoration_seed",
    "terrain_layers",
    "decorations",
    "environment_profile_id",
}
ROOT_ONLY_FIELDS = {"metadata"}
ALL_MAP_FIELDS = LOGICAL_FIELDS | PRESENTATION_FIELDS | ROOT_ONLY_FIELDS
EXPECTED_MAP_FILE = "map.json"


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def compute_map_hashes(map_root: Path) -> dict[str, Any]:
    map_path = map_root / EXPECTED_MAP_FILE
    if not map_path.is_file():
        raise ValueError(f"missing {map_path}")
    definition = load_json(map_path)
    if not isinstance(definition, dict):
        raise ValueError("map.json must contain an object")

    map_fields = set(definition)
    unknown = sorted(map_fields - ALL_MAP_FIELDS)
    missing = sorted(ALL_MAP_FIELDS - map_fields)
    if unknown:
        raise ValueError(
            "unclassified MapDefinition field(s): " + ", ".join(unknown)
            + "; update compute_map_hashes.py hash contract"
        )
    # Optional fields may be absent, but no semantic field may be both
    # logical and presentation. The current v1 contract requires the full set.
    if missing:
        raise ValueError("missing MapDefinition field(s): " + ", ".join(missing))

    navigation = definition.get("navigation")
    if not isinstance(navigation, dict):
        raise ValueError("navigation must be an object")
    blocker_ref = navigation.get("blocker_ref")
    cost_ref = navigation.get("cost_ref")
    if not isinstance(blocker_ref, str) or not isinstance(cost_ref, str):
        raise ValueError("navigation.blocker_ref and navigation.cost_ref are required")

    pack_root = map_root.parents[2]
    blocker_path = (pack_root / blocker_ref).resolve()
    cost_path = (pack_root / cost_ref).resolve()
    for referenced_path in (blocker_path, cost_path):
        if pack_root.resolve() not in referenced_path.parents:
            raise ValueError(f"navigation reference escapes pack root: {referenced_path}")
        if not referenced_path.is_file():
            raise ValueError(f"navigation reference is missing: {referenced_path}")

    logical_definition = {key: definition[key] for key in LOGICAL_FIELDS if key != "navigation"}
    logical_definition["navigation"] = {
        **navigation,
        "blockers": load_json(blocker_path),
        "move_cost": load_json(cost_path),
    }
    presentation_definition = {key: definition[key] for key in PRESENTATION_FIELDS}

    official_files = sorted(
        (path for path in map_root.rglob("*") if path.is_file()),
        key=lambda path: path.relative_to(map_root).as_posix(),
    )
    file_entries = [
        {
            "path": path.relative_to(map_root).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in official_files
    ]
    root_digest = hashlib.sha256()
    for entry in file_entries:
        root_digest.update(
            f"{entry['path']}\0{entry['size_bytes']}\0{entry['sha256']}\n".encode("utf-8")
        )

    return {
        "hash_contract_version": HASH_CONTRACT_VERSION,
        "map_id": definition["id"],
        "content_version": definition["content_version"],
        "sha256": sha256_file(map_path),
        "logical_map_hash": sha256_bytes(canonical_json(logical_definition)),
        "presentation_hash": sha256_bytes(canonical_json(presentation_definition)),
        "map_root_hash": root_digest.hexdigest(),
        "files": file_entries,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("map_root", type=Path)
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()
    result = compute_map_hashes(args.map_root.resolve())
    if args.compact:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
