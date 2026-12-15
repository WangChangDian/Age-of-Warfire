#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PLUGIN="$ROOT/apps/mobile/uni_modules/godot-runtime"
NATIVE="$PLUGIN/native/ios/Embedding"
INPUT="$ROOT/game/godot/build/ios"
FRAMEWORKS="$PLUGIN/utssdk/app-ios/Frameworks"
RESOURCES="$PLUGIN/utssdk/app-ios/Resources"
STAMP_FILE="$FRAMEWORKS/.build-stamp"
HOST_EXECUTABLE="${WARFIRE_IOS_HOST_EXECUTABLE:-UniAppX}"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
MODE="${1:-build}"
MAX_FRAMEWORK_RAW_BYTES=58000000
MAX_FRAMEWORK_GZIP_BYTES=40000000

NATIVE_FILES=(
  "$NATIVE/WarfireIOSGodotBridge.h"
  "$NATIVE/WarfireIOSGodotBridge.m"
  "$NATIVE/WarfireGodotPlugins.cpp"
  "$NATIVE/WarfireIOSLifecyclePolicy.h"
  "$NATIVE/WarfireIOSLifecyclePolicy.m"
  "$NATIVE/WarfireIOSQaPolicy.h"
  "$NATIVE/WarfireIOSQaPolicy.m"
  "$NATIVE/WarfireIOSGodotEmbedding.h"
  "$NATIVE/WarfireIOSGodotEmbedding-Info.plist"
  "$NATIVE/exported_symbols.txt"
  "$NATIVE/godot_app_delegate_apple_embedded.h"
  "$NATIVE/godot_app_delegate_service_apple_embedded.h"
  "$NATIVE/godot_view_controller.h"
)
for path in "${NATIVE_FILES[@]}"; do
  if [[ ! -f "$path" ]]; then
    echo "IOS RUNTIME BUILD FAILED: missing $path" >&2
    exit 1
  fi
done
for path in \
  "$INPUT/Warfire.xcframework/Info.plist" \
  "$INPUT/MoltenVK.xcframework/Info.plist" \
  "$INPUT/AccessKit.xcframework/Info.plist"; do
  if [[ ! -e "$path" ]]; then
    echo "IOS RUNTIME BUILD FAILED: missing $path" >&2
    exit 1
  fi
done
if [[ ! -x "$GODOT_BIN" ]]; then
  echo "IOS RUNTIME BUILD FAILED: Godot binary not found at $GODOT_BIN" >&2
  exit 1
fi
if ! command -v xcodegen >/dev/null 2>&1; then
  echo "IOS RUNTIME BUILD FAILED: xcodegen is required" >&2
  exit 1
fi

source_stamp() {
  shasum -a 256 "${NATIVE_FILES[@]}" "$ROOT/tools/build_ios_godot_runtime.sh" \
    | shasum -a 256 | awk '{print $1}'
}

export_pck() {
  local output="$1"
  local log_file="${output}.log"
  mkdir -p "$(dirname "$output")"
  if ! "$GODOT_BIN" --headless --path "$ROOT/game/godot" --export-pack "iOS" "$output" >"$log_file" 2>&1; then
    tail -80 "$log_file" >&2
    return 1
  fi
}

check_outputs() {
  local expected
  expected="$(source_stamp)"
  if [[ ! -f "$STAMP_FILE" || "$(cat "$STAMP_FILE")" != "$expected" ]]; then
    echo "IOS RUNTIME CHECK FAILED: dynamic framework is stale; run tools/build_ios_godot_runtime.sh" >&2
    return 1
  fi

  local framework="$FRAMEWORKS/WarfireIOSGodotEmbedding.framework"
  local binary="$framework/WarfireIOSGodotEmbedding"
  if [[ ! -f "$binary" ]]; then
    echo "IOS RUNTIME CHECK FAILED: missing dynamic framework" >&2
    return 1
  fi
  if ! file "$binary" | grep -q 'dynamically linked shared library arm64'; then
    echo "IOS RUNTIME CHECK FAILED: framework is not a device arm64 dynamic library" >&2
    return 1
  fi
  if [[ ! -f "$framework/Info.plist" ]]; then
    echo "IOS RUNTIME CHECK FAILED: dynamic framework is missing Info.plist" >&2
    return 1
  fi
  if [[ ! -f "$framework/Modules/module.modulemap" ]] || find "$framework/Modules" -name '*.swiftmodule' -print -quit | grep -q .; then
    echo "IOS RUNTIME CHECK FAILED: framework must be an ObjC Clang module without local Swift modules" >&2
    return 1
  fi
  if find "$FRAMEWORKS" -maxdepth 1 -name '*.xcframework' -print -quit | grep -q .; then
    echo "IOS RUNTIME CHECK FAILED: static XCFramework payloads must not be shipped to cloud packaging" >&2
    return 1
  fi
  local raw_size
  raw_size="$(stat -f '%z' "$binary")"
  if (( raw_size > MAX_FRAMEWORK_RAW_BYTES )); then
    echo "IOS RUNTIME CHECK FAILED: dynamic framework raw size $raw_size exceeds $MAX_FRAMEWORK_RAW_BYTES" >&2
    return 1
  fi
  local gzip_probe
  gzip_probe="$(mktemp "${TMPDIR:-/tmp}/warfire-ios-framework.XXXXXX")"
  gzip -9 -c "$binary" >"$gzip_probe"
  local compressed_size
  compressed_size="$(stat -f '%z' "$gzip_probe")"
  if (( compressed_size > MAX_FRAMEWORK_GZIP_BYTES )); then
    echo "IOS RUNTIME CHECK FAILED: dynamic framework gzip size $compressed_size exceeds $MAX_FRAMEWORK_GZIP_BYTES" >&2
    return 1
  fi

  local verify_dir
  verify_dir="$(mktemp -d "${TMPDIR:-/tmp}/warfire-ios-pck-check.XXXXXX")"
  if ! export_pck "$verify_dir/Warfire.pck"; then
    echo "IOS RUNTIME CHECK FAILED: could not export current PCK" >&2
    return 1
  fi
  for pck_name in Warfire "$HOST_EXECUTABLE"; do
    if [[ ! -f "$RESOURCES/$pck_name.pck" ]]; then
      echo "IOS RUNTIME CHECK FAILED: missing Resources/$pck_name.pck" >&2
      return 1
    fi
    if ! cmp -s "$verify_dir/Warfire.pck" "$RESOURCES/$pck_name.pck"; then
      echo "IOS RUNTIME CHECK FAILED: $pck_name.pck is stale" >&2
      return 1
    fi
  done

  echo "IOS RUNTIME CHECK PASSED: bridge=$(cat "$STAMP_FILE") dynamic_raw=$raw_size dynamic_gzip=$compressed_size pck=$(shasum -a 256 "$RESOURCES/Warfire.pck" | awk '{print $1}') host=$HOST_EXECUTABLE"
}

if [[ "$MODE" == "--check" ]]; then
  check_outputs
  exit 0
fi
if [[ "$MODE" != "build" ]]; then
  echo "usage: tools/build_ios_godot_runtime.sh [--check]" >&2
  exit 2
fi

TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/warfire-ios-runtime.XXXXXX")"
PROJECT_ROOT="$TMP_ROOT/framework-project"
SOURCE_ROOT="$PROJECT_ROOT/Sources"
mkdir -p "$SOURCE_ROOT" "$TMP_ROOT/DerivedData"
cp "${NATIVE_FILES[@]}" "$SOURCE_ROOT/"

python3 - "$PROJECT_ROOT" "$ROOT" <<'PY'
from pathlib import Path
import sys
project = Path(sys.argv[1])
root = Path(sys.argv[2])
yaml = f'''name: WarfireIOSGodotEmbedding
options:
  bundleIdPrefix: com.warfire
  deploymentTarget:
    iOS: "15.0"
targets:
  WarfireIOSGodotEmbedding:
    type: framework
    platform: iOS
    sources:
      - path: Sources
        headerVisibility: public
    dependencies:
      - framework: {root}/game/godot/build/ios/Warfire.xcframework
        embed: false
      - framework: {root}/game/godot/build/ios/MoltenVK.xcframework
        embed: false
      - framework: {root}/game/godot/build/ios/AccessKit.xcframework
        embed: false
    settings:
      base:
        PRODUCT_BUNDLE_IDENTIFIER: com.warfire.ios.embedding
        PRODUCT_NAME: WarfireIOSGodotEmbedding
        DEFINES_MODULE: YES
        MACH_O_TYPE: mh_dylib
        SKIP_INSTALL: YES
        BUILD_LIBRARY_FOR_DISTRIBUTION: NO
        CODE_SIGNING_ALLOWED: NO
        ARCHS: arm64
        VALID_ARCHS: arm64
        ONLY_ACTIVE_ARCH: YES
        IPHONEOS_DEPLOYMENT_TARGET: "15.0"
        TARGETED_DEVICE_FAMILY: "1"
        CLANG_ENABLE_MODULES: YES
        HEADER_SEARCH_PATHS: "$(inherited) {root}/apps/mobile/uni_modules/godot-runtime/native/ios/Embedding"
        LIBRARY_SEARCH_PATHS: "$(inherited) /Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/lib/swift/iphoneos"
        OTHER_LDFLAGS: "$(inherited) -ObjC -lswiftCompatibility56 -lswiftCompatibilityPacks -lswiftCxx -lswiftCxxStdlib"
        DEAD_CODE_STRIPPING: YES
        STRIP_INSTALLED_PRODUCT: YES
        DEPLOYMENT_POSTPROCESSING: YES
        EXPORTED_SYMBOLS_FILE: Sources/exported_symbols.txt
'''
(project / 'project.yml').write_text(yaml)
PY

cd "$PROJECT_ROOT"
xcodegen generate --spec project.yml >"$TMP_ROOT/xcodegen.log"
if ! xcodebuild \
  -project WarfireIOSGodotEmbedding.xcodeproj \
  -scheme WarfireIOSGodotEmbedding \
  -configuration Release \
  -sdk iphoneos \
  -destination 'generic/platform=iOS' \
  -derivedDataPath "$TMP_ROOT/DerivedData" \
  CODE_SIGNING_ALLOWED=NO build >"$TMP_ROOT/xcodebuild.log" 2>&1; then
  tail -160 "$TMP_ROOT/xcodebuild.log" >&2
  exit 1
fi
FRAMEWORK="$TMP_ROOT/DerivedData/Build/Products/Release-iphoneos/WarfireIOSGodotEmbedding.framework"
if [[ ! -f "$FRAMEWORK/WarfireIOSGodotEmbedding" ]]; then
  echo "IOS RUNTIME BUILD FAILED: dynamic framework product missing" >&2
  exit 1
fi
strip -S -x "$FRAMEWORK/WarfireIOSGodotEmbedding"
cp "$NATIVE/WarfireIOSGodotEmbedding-Info.plist" "$FRAMEWORK/Info.plist"

mkdir -p "$TMP_ROOT/stage-frameworks" "$TMP_ROOT/stage-resources"
cp -R "$FRAMEWORK" "$TMP_ROOT/stage-frameworks/"
export_pck "$TMP_ROOT/stage-resources/Warfire.pck"
cp "$TMP_ROOT/stage-resources/Warfire.pck" "$TMP_ROOT/stage-resources/$HOST_EXECUTABLE.pck"
source_stamp >"$TMP_ROOT/stage-frameworks/.build-stamp"

if [[ -e "$FRAMEWORKS" ]]; then
  mv "$FRAMEWORKS" "$TMP_ROOT/previous-frameworks"
fi
if [[ -e "$RESOURCES" ]]; then
  mv "$RESOURCES" "$TMP_ROOT/previous-resources"
fi
mv "$TMP_ROOT/stage-frameworks" "$FRAMEWORKS"
mv "$TMP_ROOT/stage-resources" "$RESOURCES"

check_outputs
printf 'IOS RUNTIME BUILD PASSED temp=%s\n' "$TMP_ROOT"
