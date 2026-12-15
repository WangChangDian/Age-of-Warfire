#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
AAR_OUT="$ROOT/game/godot/build/android/warfire.aar"
LEGACY_PLUGIN_LIBS="${WARFIRE_LEGACY_PLUGIN_LIBS:-}"

export JAVA_HOME="${JAVA_HOME:-$(/usr/libexec/java_home -v 17)}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
export ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-$ANDROID_HOME}"

mkdir -p "$(dirname "$AAR_OUT")"

"$GODOT_BIN" --headless --path "$ROOT/game/godot" \
  --export-release "Android AAR" "$AAR_OUT"
python3 "$ROOT/tools/patch_android_aar_manifest.py" "$AAR_OUT"

echo "LEGACY: Android AAR is only for archived native-smoke compatibility (ADR-0013)."
if [[ -n "$LEGACY_PLUGIN_LIBS" ]]; then
  mkdir -p "$LEGACY_PLUGIN_LIBS"
  cp "$AAR_OUT" "$LEGACY_PLUGIN_LIBS/warfire.aar"
  echo "Legacy Godot AAR copied to: $LEGACY_PLUGIN_LIBS/warfire.aar"
else
  echo "Godot AAR exported to: $AAR_OUT"
fi
