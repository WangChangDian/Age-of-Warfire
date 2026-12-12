#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${1:-$ROOT/game/godot/build/ios/$(date +%Y%m%d-%H%M%S)}"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
TEAM_ID="${WARFIRE_IOS_TEAM_ID:-TKHFWTT3L9}"
PROFILE_NAME="${WARFIRE_IOS_PROFILE_NAME:-WarfireGame_Development_iPhone11}"
SIGN_IDENTITY="${WARFIRE_IOS_SIGN_IDENTITY:-Apple Development}"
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
LOCAL_NETWORK_VALUE=$(/usr/libexec/PlistBuddy -c 'Print :NSLocalNetworkUsageDescription' "$INSTALLED_PLIST" 2>/dev/null || true)
codesign --verify --deep --strict "$OUT_DIR/install/Payload/Warfire.app"
echo "iOS DEBUG IPA PASSED: $OUT_DIR/Warfire.ipa"
if [[ -n "$LOCAL_NETWORK_VALUE" ]]; then
  echo "NSLocalNetworkUsageDescription=$LOCAL_NETWORK_VALUE"
else
  echo "NSLocalNetworkUsageDescription=<absent: local-only build>"
fi
