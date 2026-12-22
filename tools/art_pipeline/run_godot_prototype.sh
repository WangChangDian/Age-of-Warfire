#!/bin/zsh
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
RENDER_DIR="${1:-$HOME/.warfire/smoke/m1b-r2-egypt-art-20261222}"
PROJECT_DIR="${2:-$RENDER_DIR/godot_prototype}"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
TEMPLATE_DIR="$ROOT_DIR/tools/art_pipeline/godot_prototype"

if [[ ! -f "$RENDER_DIR/runtime_manifest.json" ]]; then
  echo "GODOT_PROTOTYPE_FAILED missing $RENDER_DIR/runtime_manifest.json" >&2
  exit 1
fi

mkdir -p "$PROJECT_DIR/assets" "$RENDER_DIR/logs"
# Copy only text/importable prototype files and cleaned runtime PNGs; no raw render frames are imported here.
cp "$TEMPLATE_DIR/project.godot" "$PROJECT_DIR/project.godot"
cp "$TEMPLATE_DIR/main.tscn" "$PROJECT_DIR/main.tscn"
cp "$TEMPLATE_DIR/main.gd" "$PROJECT_DIR/main.gd"
cp "$TEMPLATE_DIR/team_tint.gdshader" "$PROJECT_DIR/team_tint.gdshader"
cp "$ROOT_DIR/game/godot/scripts/presentation/map_projection.gd" "$PROJECT_DIR/warfire_map_projection.gd"
cp "$RENDER_DIR/runtime_manifest.json" "$PROJECT_DIR/assets/runtime_manifest.json"
cp -R "$RENDER_DIR/runtime/." "$PROJECT_DIR/assets/"

echo "GODOT_IMPORT_START project=$PROJECT_DIR"
"$GODOT_BIN" --headless --path "$PROJECT_DIR" --import > "$RENDER_DIR/logs/godot_import.log" 2>&1
import_rc=$?
if [[ $import_rc -ne 0 ]]; then
  echo "GODOT_IMPORT_FAILED rc=$import_rc log=$RENDER_DIR/logs/godot_import.log" >&2
  exit $import_rc
fi
if grep -E "SCRIPT ERROR|Parse Error|ERROR: Failed to load" "$RENDER_DIR/logs/godot_import.log" >/dev/null; then
  echo "GODOT_IMPORT_ERRORS_DETECTED log=$RENDER_DIR/logs/godot_import.log" >&2
  exit 2
fi
echo "GODOT_IMPORT_OK"

echo "GODOT_RUNTIME_START project=$PROJECT_DIR"
"$GODOT_BIN" --path "$PROJECT_DIR" --resolution 1280x720 -- --out-dir "$RENDER_DIR" > "$RENDER_DIR/logs/godot_prototype_engine.log" 2>&1
run_rc=$?
if [[ $run_rc -ne 0 ]]; then
  echo "GODOT_RUNTIME_FAILED rc=$run_rc log=$RENDER_DIR/logs/godot_prototype_engine.log" >&2
  exit $run_rc
fi
if grep -E "SCRIPT ERROR|Parse Error|GODOT_PROTOTYPE_FAIL" "$RENDER_DIR/logs/godot_prototype_engine.log" >/dev/null; then
  echo "GODOT_RUNTIME_ERRORS_DETECTED log=$RENDER_DIR/logs/godot_prototype_engine.log" >&2
  exit 3
fi
if ! grep -q "GODOT_PROTOTYPE_OK" "$RENDER_DIR/logs/godot_prototype_engine.log"; then
  echo "GODOT_PROTOTYPE_OK_MARKER_MISSING log=$RENDER_DIR/logs/godot_prototype_engine.log" >&2
  exit 4
fi
/usr/bin/python3 "$ROOT_DIR/tools/art_pipeline/atlas_builder/compose_zoom_check.py" "$RENDER_DIR" || { echo "SCALE_ZOOM_PREVIEW_FAILED" >&2; exit 5; }
echo "GODOT_PROTOTYPE_OK log=$RENDER_DIR/logs/godot_prototype_engine.log"
