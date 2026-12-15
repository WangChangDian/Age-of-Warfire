#!/usr/bin/env python3
"""Verify content pack hashes used by the legacy bridge compatibility fixture."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "game/godot/data/content_packs/core.base/manifest.json"
BRIDGE_TEST = ROOT / "game/godot/tests/run_godot_runtime_bridge_tests.gd"

HASH_RE = re.compile(r"sha256:[0-9a-f]{64}")


def fail(message: str) -> int:
    print(f"RUNTIME CONTENT HASH FAILED: {message}", file=sys.stderr)
    return 1


def main() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    expected = str(manifest.get("root_hash", ""))
    if not HASH_RE.fullmatch(expected):
        return fail(f"{MANIFEST} has invalid root_hash: {expected!r}")

    test_source = BRIDGE_TEST.read_text(encoding="utf-8")
    test_hashes = HASH_RE.findall(test_source)
    if not test_hashes:
        return fail(f"{BRIDGE_TEST} has no contentCatalogHash fixture")
    stale = sorted({value for value in test_hashes if value != expected})
    if stale:
        return fail(f"{BRIDGE_TEST} has stale hashes: {', '.join(stale)}")

    print(f"RUNTIME CONTENT HASH PASSED: {expected}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
