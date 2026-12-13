#!/usr/bin/env python3
"""Verify that runtime/test launch-config hashes match the committed content pack."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "game/godot/data/content_packs/core.base/manifest.json"
PAGE = ROOT / "apps/mobile/pages/index/index.uvue"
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

    page_source = PAGE.read_text(encoding="utf-8")
    page_match = re.search(
        r"CONTENT_CATALOG_HASH\s*=\s*['\"](sha256:[0-9a-f]{64})['\"]",
        page_source,
    )
    if page_match is None:
        return fail(f"{PAGE} does not declare CONTENT_CATALOG_HASH")
    if page_match.group(1) != expected:
        return fail(
            f"{PAGE} hash {page_match.group(1)} != manifest {expected}"
        )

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
