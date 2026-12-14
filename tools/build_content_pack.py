#!/usr/bin/env python3
"""Build deterministic manifest hashes for a Warfire content pack."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

DEFINITION_DIRS = {
    "resources": "ResourceDefinition",
    "profiles": "ProfileDefinition",
    "units": "UnitDefinition",
    "buildings": "BuildingDefinition",
    "starting": "StartingProfile",
    "civilizations": "CivilizationDefinition",
    "ages": "AgeDefinition",
    "technologies": "TechnologyDefinition",
    "technology_trees": "TechnologyTreeDefinition",
    "abilities": "AbilityDefinition",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def definition_files(pack_root: Path) -> list[Path]:
    content_root = pack_root / "content"
    entries: list[Path] = []
    for directory in DEFINITION_DIRS:
        entries.extend((content_root / directory).glob("*.json"))
    entries.extend((content_root / "maps").glob("*/map.json"))
    return sorted(entries, key=lambda path: path.relative_to(pack_root).as_posix())


def all_files(pack_root: Path) -> list[Path]:
    return sorted(
        (
            path
            for path in pack_root.rglob("*")
            if path.is_file()
            and path.name != "manifest.json"
            and "reports" not in path.relative_to(pack_root).parts
        ),
        key=lambda path: path.relative_to(pack_root).as_posix(),
    )


def compute_root_hash(files: list[dict[str, object]]) -> str:
    digest = hashlib.sha256()
    for item in files:
        line = f"{item['path']}\0{item['size_bytes']}\0{item['sha256']}\n"
        digest.update(line.encode("utf-8"))
    return f"sha256:{digest.hexdigest()}"


def build(pack_root: Path) -> dict[str, object]:
    manifest_path = pack_root / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {
            "schema_version": 1,
            "pack_id": pack_root.name,
            "pack_type": "content_bundle",
            "content_version": "0.1.0",
            "min_game_version": "0.1.0",
            "max_game_version": None,
            "dependencies": [],
            "entry_definitions": [],
            "files": [],
            "root_hash": "sha256:" + "0" * 64,
            "authoring_tool_version": "warfire-tools-0.1.0",
            "art_profile_version": "art.isometric_prototype.1",
            "license_manifest_ref": "license_manifest.json",
        }

    manifest["entry_definitions"] = [
        path.relative_to(pack_root).as_posix() for path in definition_files(pack_root)
    ]
    files = []
    for path in all_files(pack_root):
        relative = path.relative_to(pack_root).as_posix()
        files.append(
            {
                "path": relative,
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "media_type": "application/json" if path.suffix == ".json" else "application/octet-stream",
            }
        )
    manifest["files"] = files
    manifest["root_hash"] = compute_root_hash(files)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pack_root", type=Path)
    args = parser.parse_args()
    pack_root = args.pack_root.resolve()
    manifest = build(pack_root)
    print(f"built {manifest['pack_id']} {manifest['content_version']}")
    print(f"files={len(manifest['files'])} root_hash={manifest['root_hash']}")


if __name__ == "__main__":
    main()
