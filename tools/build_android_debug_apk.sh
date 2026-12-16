#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${1:-$ROOT/game/godot/build/android/lobby-$(date +%Y%m%d-%H%M%S)}"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
EXPECTED_PACKAGE="${WARFIRE_ANDROID_PACKAGE:-com.warfire.game}"
EXPECTED_VERSION_CODE="${WARFIRE_ANDROID_VERSION_CODE:-1}"
ANDROID_SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$HOME/Library/Android/sdk}}"

if [[ ! -x "$GODOT_BIN" ]]; then
  GODOT_BIN="$(command -v godot || true)"
fi
if [[ -z "$GODOT_BIN" || ! -x "$GODOT_BIN" ]]; then
  echo "ANDROID BUILD FAILED: Godot binary not found; set GODOT_BIN" >&2
  exit 1
fi
if ! "$GODOT_BIN" --version | grep -q '^4\.8\.'; then
  echo "ANDROID BUILD FAILED: Godot 4.8 is required" >&2
  "$GODOT_BIN" --version >&2
  exit 1
fi

if [[ ! -d "$ANDROID_SDK" ]]; then
  echo "ANDROID BUILD FAILED: Android SDK not found: $ANDROID_SDK" >&2
  exit 1
fi
BUILD_TOOLS_DIR="${ANDROID_BUILD_TOOLS_DIR:-}"
if [[ -z "$BUILD_TOOLS_DIR" ]]; then
  BUILD_TOOLS_DIR="$(find "$ANDROID_SDK/build-tools" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | sort -V | tail -1)"
fi
AAPT="$BUILD_TOOLS_DIR/aapt"
APKSIGNER="$BUILD_TOOLS_DIR/apksigner"
if [[ ! -x "$AAPT" || ! -x "$APKSIGNER" ]]; then
  echo "ANDROID BUILD FAILED: aapt/apksigner not found in Android build-tools" >&2
  exit 1
fi

APK="$OUT_DIR/Warfire.apk"
if [[ -e "$APK" ]]; then
  echo "ANDROID BUILD FAILED: output already exists: $APK" >&2
  exit 1
fi
mkdir -p "$OUT_DIR"

"$GODOT_BIN" --headless --path "$ROOT/game/godot" \
  --export-debug "Android" "$APK"

if [[ ! -s "$APK" ]]; then
  echo "ANDROID BUILD FAILED: APK missing or empty: $APK" >&2
  exit 1
fi

"$APKSIGNER" verify "$APK"

BADGING="$("$AAPT" dump badging "$APK")"
PACKAGE_NAME="$(printf '%s\n' "$BADGING" | sed -n "s/^package: name='\([^']*\)'.*/\1/p" | head -1)"
VERSION_CODE="$(printf '%s\n' "$BADGING" | sed -n "s/^package: name='[^']*' versionCode='\([^']*\)'.*/\1/p" | head -1)"
if [[ "$PACKAGE_NAME" != "$EXPECTED_PACKAGE" ]]; then
  echo "ANDROID BUILD FAILED: package $PACKAGE_NAME != $EXPECTED_PACKAGE" >&2
  exit 1
fi
if [[ "$VERSION_CODE" != "$EXPECTED_VERSION_CODE" ]]; then
  echo "ANDROID BUILD FAILED: versionCode $VERSION_CODE != $EXPECTED_VERSION_CODE" >&2
  exit 1
fi
PERMISSIONS="$("$AAPT" dump permissions "$APK")"
if ! grep -Fq "android.permission.INTERNET" <<<"$PERMISSIONS"; then
  echo "ANDROID BUILD FAILED: android.permission.INTERNET missing from APK manifest" >&2
  exit 1
fi

ENTRIES="$(unzip -Z1 "$APK")"
if ! grep -Fxq 'lib/arm64-v8a/libgodot_android.so' <<<"$ENTRIES"; then
  echo "ANDROID BUILD FAILED: arm64 Godot runtime library missing" >&2
  exit 1
fi
if ! grep -Eq '^assets/.+(\.pck|godot|Warfire)' <<<"$ENTRIES"; then
  echo "ANDROID BUILD FAILED: Godot game assets missing" >&2
  exit 1
fi

DEX_STRINGS="$(
  for entry in $(printf '%s\n' "$ENTRIES" | grep -E '^classes[0-9]+\.dex$'); do
    unzip -p "$APK" "$entry"
  done | strings
)"
for marker in 'uts.sdk.modules.godotRuntime' 'WarfireRuntimeBridge' 'io.dcloud.uniappxv' 'UniAppX'; do
  if grep -Fq "$marker" <<<"$DEX_STRINGS"; then
    echo "ANDROID BUILD FAILED: legacy uni-app/UTS host marker found: $marker" >&2
    exit 1
  fi
done

SHA256="$(shasum -a 256 "$APK" | awk '{print $1}')"
echo "ANDROID DEBUG APK PASSED: $APK"
echo "package=$PACKAGE_NAME versionCode=$VERSION_CODE sha256=$SHA256"
