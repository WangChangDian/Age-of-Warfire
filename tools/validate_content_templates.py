#!/usr/bin/env python3
"""Validate Warfire v1 JSON templates against Draft 2020-12 schemas.

Requires: python -m pip install jsonschema referencing
Run from repository root: python tools/validate_content_templates.py
"""
from __future__ import annotations
import json
from pathlib import Path
import sys

try:
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource
except ImportError:
    print("Missing dependencies: pip install jsonschema referencing", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "game/godot/schemas/v1"
TEMPLATES = ROOT / "docs/templates"
TEMPLATE_MAP = {
    "map.template.json": "map.schema.json",
    "unit.template.json": "unit.schema.json",
    "building.template.json": "building.schema.json",
    "attack-profile.template.json": "attack-profile.schema.json",
    "formation-profile.template.json": "formation-profile.schema.json",
    "balance-profile.template.json": "balance-profile.schema.json",
    "ai-profile.template.json": "ai-profile.schema.json",
    "civilization.template.json": "civilization.schema.json",
    "ability.template.json": "ability.schema.json",
    "gather-profile.template.json": "gather-profile.schema.json",
    "production-profile.template.json": "production-profile.schema.json",
    "repair-profile.template.json": "repair-profile.schema.json",
    "starting-profile.template.json": "starting-profile.schema.json",
    "technology.template.json": "technology.schema.json",
    "technology-tree.template.json": "technology-tree.schema.json",
    "content-manifest.template.json": "content-pack.schema.json",
}

schema_data = {}
registry = Registry()
for path in sorted(SCHEMAS.glob("*.schema.json")):
    data = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(data)
    schema_data[path.name] = data
    registry = registry.with_resource(data["$id"], Resource.from_contents(data))

errors: list[str] = []
for template_name, schema_name in TEMPLATE_MAP.items():
    template_path = TEMPLATES / template_name
    schema = schema_data.get(schema_name)
    if not template_path.exists() or schema is None:
        errors.append(f"Missing template/schema: {template_name} -> {schema_name}")
        continue
    instance = json.loads(template_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, registry=registry)
    for err in validator.iter_errors(instance):
        pointer = "/" + "/".join(str(x) for x in err.absolute_path)
        errors.append(f"{template_name}{pointer}: {err.message}")

# Minimal negative checks ensure important contract boundaries actually reject invalid input.
negative_cases = [
    ("unit.schema.json", {"id": "Unit.Bad", "schema_version": 1}, "uppercase/short invalid Unit ID"),
    ("ability.schema.json", {"id": "ability.test.invalid_scope", "schema_version": 1, "content_version": "1.0.0", "trigger": "UNIT_CREATED", "conditions": [], "target_selector": {"scope": "OWNER_UNIT"}, "effects": [{"operation": "ATTRIBUTE_MULTIPLY", "attribute": "attack", "value": 1.1}]}, "legacy OWNER_UNIT scope must be rejected"),
    ("effect.schema.json", {"operation": "RUN_SCRIPT", "script": "print(1)"}, "unknown executable effect must be rejected"),
    ("ai-profile.schema.json", {"id": "ai.test.invalid", "schema_version": 1, "content_version": "0.1.0", "difficulty": "nightmare", "decision_interval_ticks": 40, "target_worker_count": 10, "minimum_population_buildings": 0, "minimum_defense_units": 0, "prioritize_age_progression": False, "prefer_latest_age_units": False, "min_attack_units": 5, "first_attack_tick": 300, "attack_interval_ticks": 240, "scout_retry_ticks": 60}, "unsupported AI difficulty must be rejected"),
    ("technology-tree.schema.json", {"id": "technology_tree.test.invalid", "schema_version": 1, "content_version": "0.1.0", "root_node_ids": [], "nodes": []}, "technology tree missing roots/nodes must be rejected"),
]
for schema_name, instance, label in negative_cases:
    validator = Draft202012Validator(schema_data[schema_name], registry=registry)
    if validator.is_valid(instance):
        errors.append(f"Negative test unexpectedly passed: {label}")

if errors:
    print("SCHEMA VALIDATION FAILED")
    for item in errors:
        print(" -", item)
    raise SystemExit(1)
print(f"SCHEMA VALIDATION PASSED: {len(schema_data)} schemas, {len(TEMPLATE_MAP)} templates, {len(negative_cases)} negative cases")
