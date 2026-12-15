#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
LOG_FILE="${WARFIRE_MATRIX_LOG:-$HOME/.warfire/smoke/p1-ai-difficulty-matrix-20261215.log}"

if [[ ! -x "$GODOT_BIN" ]]; then
  GODOT_BIN="$(command -v godot || true)"
fi
if [[ -z "$GODOT_BIN" || ! -x "$GODOT_BIN" ]]; then
  echo "AI DIFFICULTY MATRIX FAILED: Godot binary not found; set GODOT_BIN" >&2
  exit 1
fi
if ! "$GODOT_BIN" --version | grep -q '^4\.8\.'; then
  echo "AI DIFFICULTY MATRIX FAILED: Godot 4.8 is required" >&2
  exit 1
fi

mkdir -p "$(dirname "$LOG_FILE")"
set -o pipefail
"$GODOT_BIN" --headless --path "$ROOT/game/godot" \
  --script "$ROOT/tools/diagnostics/ai_difficulty_matrix.gd" 2>&1 | tee "$LOG_FILE"
