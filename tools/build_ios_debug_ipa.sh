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

if [[ -e "$OUT_DIR/Warfire.ipa" ]]; then
  echo "iOS BUILD FAILED: output already contains Warfire.ipa: $OUT_DIR" >&2
  exit 1
fi
mkdir -p "$OUT_DIR"

"$GODOT_BIN" --headless --path "$ROOT/game/godot" \
  --export-debug "iOS" "$OUT_DIR/Warfire"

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
  -configuration Debug \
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
echo "iOS DEBUG IPA PASSED: $OUT_DIR/Warfire.ipa"
echo "bundle_id=$BUNDLE_ID version=$SHORT_VERSION build=$BUILD_VERSION"
if [[ -n "$LOCAL_NETWORK_VALUE" ]]; then
  echo "NSLocalNetworkUsageDescription=$LOCAL_NETWORK_VALUE"
else
  echo "NSLocalNetworkUsageDescription=<absent: local-only build>"
fi
