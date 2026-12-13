#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
AAR_OUT="$ROOT/game/godot/build/android/warfire.aar"
PLUGIN_LIBS="$ROOT/apps/mobile/uni_modules/godot-runtime/utssdk/app-android/libs"

export JAVA_HOME="${JAVA_HOME:-$(/usr/libexec/java_home -v 17)}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
export ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-$ANDROID_HOME}"

mkdir -p "$(dirname "$AAR_OUT")" "$PLUGIN_LIBS"

"$GODOT_BIN" --headless --path "$ROOT/game/godot" \
  --export-release "Android AAR" "$AAR_OUT"
python3 "$ROOT/tools/patch_android_aar_manifest.py" "$AAR_OUT"

cp "$AAR_OUT" "$PLUGIN_LIBS/warfire.aar"
echo "Godot AAR exported to: $PLUGIN_LIBS/warfire.aar"
