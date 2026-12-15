#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${1:-$ROOT/game/godot/build/ios/release-qa-$(date +%Y%m%d-%H%M%S)}"

echo "Building iOS Release-configuration QA package (Development signing; not a release submission)"
WARFIRE_IOS_BUILD_CONFIGURATION=Release \
WARFIRE_IOS_GODOT_EXPORT_MODE=release \
WARFIRE_IOS_LOCAL_ONLY="${WARFIRE_IOS_LOCAL_ONLY:-1}" \
exec "$ROOT/tools/build_ios_debug_ipa.sh" "$OUT_DIR"
