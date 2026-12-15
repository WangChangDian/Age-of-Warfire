#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${1:-$ROOT/game/godot/build/ios/lobby-$(date +%Y%m%d-%H%M%S)}"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
TEAM_ID="${WARFIRE_IOS_TEAM_ID:-TKHFWTT3L9}"
PROFILE_NAME="${WARFIRE_IOS_PROFILE_NAME:-WarfireGame_Development_iPhone11}"
SIGN_IDENTITY="${WARFIRE_IOS_SIGN_IDENTITY:-Apple Development}"
EXPECTED_BUNDLE_ID="${WARFIRE_IOS_BUNDLE_ID:-com.warfire.game}"
EXPECTED_SHORT_VERSION="${WARFIRE_IOS_SHORT_VERSION:-0.1.0}"
EXPECTED_BUILD_VERSION="${WARFIRE_IOS_BUILD_VERSION:-1}"
EXPORT_OPTIONS="$ROOT/contracts/ios-export-options.plist"
BUILD_CONFIGURATION="${WARFIRE_IOS_BUILD_CONFIGURATION:-Debug}"
GODOT_EXPORT_MODE="${WARFIRE_IOS_GODOT_EXPORT_MODE:-debug}"
PROFILE_UUID="${WARFIRE_IOS_PROFILE_UUID:-}"
TEMP_PROJECT=""

cleanup() {
  if [[ -n "$TEMP_PROJECT" && -d "$TEMP_PROJECT" ]]; then
    rm -rf "$TEMP_PROJECT"
  fi
}
trap cleanup EXIT

if [[ "$BUILD_CONFIGURATION" != "Debug" && "$BUILD_CONFIGURATION" != "Release" ]]; then
  echo "iOS BUILD FAILED: unsupported configuration: $BUILD_CONFIGURATION" >&2
  exit 1
fi
if [[ "$GODOT_EXPORT_MODE" != "debug" && "$GODOT_EXPORT_MODE" != "release" ]]; then
  echo "iOS BUILD FAILED: unsupported Godot export mode: $GODOT_EXPORT_MODE" >&2
  exit 1
fi
if [[ "$BUILD_CONFIGURATION" == "Release" && "$GODOT_EXPORT_MODE" != "release" ]]; then
  echo "iOS BUILD FAILED: Release configuration requires --export-release" >&2
  exit 1
fi
if [[ "$BUILD_CONFIGURATION" == "Debug" && "$GODOT_EXPORT_MODE" != "debug" ]]; then
  echo "iOS BUILD FAILED: Debug configuration requires --export-debug" >&2
  exit 1
fi
if [[ -z "$PROFILE_UUID" ]]; then
  PROFILE_UUID=$(/usr/libexec/PlistBuddy -c "Print :provisioningProfiles:$EXPECTED_BUNDLE_ID" "$EXPORT_OPTIONS")
fi
if [[ -z "$PROFILE_UUID" ]]; then
  echo "iOS BUILD FAILED: Development provisioning profile UUID is empty" >&2
  exit 1
fi

if [[ -e "$OUT_DIR/Warfire.ipa" ]]; then
  echo "iOS BUILD FAILED: output already contains Warfire.ipa: $OUT_DIR" >&2
  exit 1
fi
mkdir -p "$OUT_DIR"

if [[ "$GODOT_EXPORT_MODE" == "release" ]]; then
  TEMP_PROJECT="$(mktemp -d "${TMPDIR:-/tmp}/warfire-ios-release-qa.XXXXXX")"
  rsync -a --exclude 'build' --exclude '.godot' "$ROOT/game/godot/" "$TEMP_PROJECT/"
  python3 - "$TEMP_PROJECT/export_presets.cfg" "$SIGN_IDENTITY" "$PROFILE_UUID" <<'PY'
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
sign_identity = sys.argv[2]
profile_uuid = sys.argv[3]
text = path.read_text()
header = "[preset.1.options]"
if header not in text:
    raise SystemExit("ERROR: [preset.1.options] missing from temporary export_presets.cfg")
start = text.index(header) + len(header)
next_section = re.search(r"\n\[[^\]]+\]\n", text[start:])
end = start + next_section.start() if next_section else len(text)
lines = text[start:end].strip("\n").splitlines()
# Godot iOS export_method enum 1 = development (Development Profile QA build).
desired = {
    "application/code_sign_identity_debug": f'"{sign_identity}"',
    "application/code_sign_identity_release": f'"{sign_identity}"',
    "application/provisioning_profile_uuid_release": f'"{profile_uuid}"',
    "application/export_method_release": "1",
}
seen = set()
updated = []
for line in lines:
    key = line.split("=", 1)[0].strip() if "=" in line else ""
    if key in desired:
        updated.append(f"{key}={desired[key]}")
        seen.add(key)
    else:
        updated.append(line)
for key, value in desired.items():
    if key not in seen:
        updated.append(f"{key}={value}")
rest = text[end:].lstrip("\n")
path.write_text(text[:start] + "\n" + "\n".join(updated) + "\n\n" + rest)
PY
  echo "Release QA uses a temporary export preset: Development signing + Xcode export method 1 (development)"
  "$GODOT_BIN" --headless --path "$TEMP_PROJECT" \
    --export-release "iOS" "$OUT_DIR/Warfire"
else
  "$GODOT_BIN" --headless --path "$ROOT/game/godot" \
    --export-debug "iOS" "$OUT_DIR/Warfire"
fi

INFO_PLIST="$OUT_DIR/Warfire/Warfire-Info.plist"
if [[ ! -f "$INFO_PLIST" ]]; then
  echo "iOS BUILD FAILED: generated Info.plist missing: $INFO_PLIST" >&2
  exit 1
fi
LOCAL_NETWORK_DESCRIPTION="Warfire connects to the configured local game server for multiplayer testing."
if [[ "${WARFIRE_IOS_LOCAL_ONLY:-0}" != "1" ]]; then
  if ! /usr/libexec/PlistBuddy -c 'Print :NSLocalNetworkUsageDescription' "$INFO_PLIST" >/dev/null 2>&1; then
    /usr/libexec/PlistBuddy -c "Add :NSLocalNetworkUsageDescription string $LOCAL_NETWORK_DESCRIPTION" "$INFO_PLIST"
  fi
fi

xcodebuild \
  -project "$OUT_DIR/Warfire.xcodeproj" \
  -scheme Warfire \
  -configuration "$BUILD_CONFIGURATION" \
  -destination 'generic/platform=iOS' \
  -archivePath "$OUT_DIR/Warfire.xcarchive" \
  archive \
  DEVELOPMENT_TEAM="$TEAM_ID" \
  CODE_SIGN_STYLE=Manual \
  PROVISIONING_PROFILE_SPECIFIER="$PROFILE_NAME" \
  CODE_SIGN_IDENTITY="$SIGN_IDENTITY" \
  -quiet

xcodebuild \
  -exportArchive \
  -archivePath "$OUT_DIR/Warfire.xcarchive" \
  -exportPath "$OUT_DIR/export" \
  -exportOptionsPlist "$EXPORT_OPTIONS" \
  -quiet

cp "$OUT_DIR/export/Warfire.ipa" "$OUT_DIR/Warfire.ipa"
mkdir -p "$OUT_DIR/install"
ditto -x -k "$OUT_DIR/Warfire.ipa" "$OUT_DIR/install"
INSTALLED_PLIST="$OUT_DIR/install/Payload/Warfire.app/Info.plist"
APP_BUNDLE="$OUT_DIR/install/Payload/Warfire.app"
BUNDLE_ID=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$INSTALLED_PLIST")
SHORT_VERSION=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$INSTALLED_PLIST")
BUILD_VERSION=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$INSTALLED_PLIST")
if [[ "$BUNDLE_ID" != "$EXPECTED_BUNDLE_ID" ]]; then
  echo "iOS BUILD FAILED: Bundle ID $BUNDLE_ID != $EXPECTED_BUNDLE_ID" >&2
  exit 1
fi
if [[ "$SHORT_VERSION" != "$EXPECTED_SHORT_VERSION" || "$BUILD_VERSION" != "$EXPECTED_BUILD_VERSION" ]]; then
  echo "iOS BUILD FAILED: version $SHORT_VERSION ($BUILD_VERSION) != $EXPECTED_SHORT_VERSION ($EXPECTED_BUILD_VERSION)" >&2
  exit 1
fi
ARCHS=$(lipo -archs "$APP_BUNDLE/Warfire")
if [[ " $ARCHS " != *" arm64 "* ]]; then
  echo "iOS BUILD FAILED: app binary does not contain arm64: $ARCHS" >&2
  exit 1
fi
PROFILE_DUMP="$OUT_DIR/embedded-profile.plist"
security cms -D -i "$APP_BUNDLE/embedded.mobileprovision" > "$PROFILE_DUMP" 2>/dev/null
ACTUAL_PROFILE_NAME=$(/usr/libexec/PlistBuddy -c 'Print :Name' "$PROFILE_DUMP")
ACTUAL_PROFILE_TEAM=$(/usr/libexec/PlistBuddy -c 'Print :TeamIdentifier:0' "$PROFILE_DUMP")
ACTUAL_PROFILE_APP_ID=$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:application-identifier' "$PROFILE_DUMP")
if [[ "$ACTUAL_PROFILE_NAME" != "$PROFILE_NAME" ]]; then
  echo "iOS BUILD FAILED: embedded profile $ACTUAL_PROFILE_NAME != $PROFILE_NAME" >&2
  exit 1
fi
if [[ "$ACTUAL_PROFILE_TEAM" != "$TEAM_ID" ]]; then
  echo "iOS BUILD FAILED: embedded profile team $ACTUAL_PROFILE_TEAM != $TEAM_ID" >&2
  exit 1
fi
if [[ "$ACTUAL_PROFILE_APP_ID" != "$TEAM_ID.$EXPECTED_BUNDLE_ID" ]]; then
  echo "iOS BUILD FAILED: embedded profile app id $ACTUAL_PROFILE_APP_ID != $TEAM_ID.$EXPECTED_BUNDLE_ID" >&2
  exit 1
fi
if find "$APP_BUNDLE" \( -iname '*WarfireIOSGodotEmbedding*' -o -iname '*unimoduleGodotRuntime*' -o -iname 'UniAppX.pck' \) -print -quit | grep -q .; then
  echo "iOS BUILD FAILED: legacy uni-app/UTS host artifact found in app bundle" >&2
  exit 1
fi
if strings "$APP_BUNDLE/Warfire" | grep -Eq 'WarfireIOSGodotBridge|unimoduleGodotRuntime|UniAppX\.pck'; then
  echo "iOS BUILD FAILED: legacy uni-app/UTS host symbol found in Warfire binary" >&2
  exit 1
fi
if strings "$APP_BUNDLE/Warfire" | grep -Fq 'GDTViewController'; then
  echo "GDTViewController=present (Godot 4.8 engine internal; custom host markers checked separately)"
fi
LOCAL_NETWORK_VALUE=$(/usr/libexec/PlistBuddy -c 'Print :NSLocalNetworkUsageDescription' "$INSTALLED_PLIST" 2>/dev/null || true)
codesign --verify --deep --strict "$APP_BUNDLE"
if [[ "$BUILD_CONFIGURATION" == "Release" ]]; then
  echo "iOS RELEASE QA IPA PASSED: $OUT_DIR/Warfire.ipa"
else
  echo "iOS DEBUG IPA PASSED: $OUT_DIR/Warfire.ipa"
fi
echo "configuration=$BUILD_CONFIGURATION bundle_id=$BUNDLE_ID version=$SHORT_VERSION build=$BUILD_VERSION archs=$ARCHS profile=$ACTUAL_PROFILE_NAME"
if [[ -n "$LOCAL_NETWORK_VALUE" ]]; then
  echo "NSLocalNetworkUsageDescription=$LOCAL_NETWORK_VALUE"
else
  echo "NSLocalNetworkUsageDescription=<absent: local-only build>"
fi
