#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HBuilderX_CLI="${HBUILDERX_CLI:-/Applications/HBuilderX.app/Contents/MacOS/cli}"
PROJECT="${WARFIRE_MOBILE_PROJECT:-$ROOT/apps/mobile}"
LOG_FILE="$(mktemp "${TMPDIR:-/tmp}/warfire-ios-uts.XXXXXX")"

if [[ ! -x "$HBuilderX_CLI" ]]; then
  echo "IOS UTS COMPILE FAILED: HBuilderX CLI not found at $HBuilderX_CLI" >&2
  exit 1
fi
"$ROOT/tools/build_ios_godot_runtime.sh" --check

set +e
"$HBuilderX_CLI" compile app-ios --project "$PROJECT" --uni_module godot-runtime 2>&1 | tee "$LOG_FILE"
status=${PIPESTATUS[1]}
set -e
if [[ "$status" -ne 0 ]]; then
  echo "IOS UTS COMPILE FAILED: HBuilderX exited $status; log=$LOG_FILE" >&2
  exit "$status"
fi
if grep -Eq '编译失败|BUILD FAILED|error:|Undefined symbols|SN\.|syntax error' "$LOG_FILE"; then
  echo "IOS UTS COMPILE FAILED: failure text found in log=$LOG_FILE" >&2
  exit 1
fi
if ! grep -q '编译成功' "$LOG_FILE"; then
  echo "IOS UTS COMPILE FAILED: success marker missing; log=$LOG_FILE" >&2
  exit 1
fi
echo "IOS UTS COMPILE PASSED: log=$LOG_FILE"
