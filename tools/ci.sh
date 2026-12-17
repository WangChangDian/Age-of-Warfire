#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODE="${1:-quick}"
if [[ "$MODE" != "quick" && "$MODE" != "--full" ]]; then
  echo "usage: tools/ci.sh [--full]" >&2
  exit 2
fi

PYTHON_BIN="${PYTHON_BIN:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  if [[ -x "$ROOT/.venv/bin/python" ]]; then
    PYTHON_BIN="$ROOT/.venv/bin/python"
  else
    PYTHON_BIN="$(command -v python3)"
  fi
fi

GODOT_BIN="${GODOT_BIN:-}"
if [[ -z "$GODOT_BIN" ]]; then
  if [[ -x "/Applications/Godot.app/Contents/MacOS/Godot" ]]; then
    GODOT_BIN="/Applications/Godot.app/Contents/MacOS/Godot"
  else
    GODOT_BIN="$(command -v godot || true)"
  fi
fi
if [[ -z "$GODOT_BIN" || ! -x "$GODOT_BIN" ]]; then
  echo "CI FAILED: Godot binary not found; set GODOT_BIN" >&2
  exit 1
fi
if ! "$GODOT_BIN" --version | grep -q '^4\.8\.'; then
  echo "CI FAILED: Godot 4.8 is required" >&2
  "$GODOT_BIN" --version >&2
  exit 1
fi

run() {
  printf '\n===== %s =====\n' "$*"
  "$@"
}

run "$PYTHON_BIN" tools/build_content_pack.py game/godot/data/content_packs/core.base
run "$PYTHON_BIN" tools/check_runtime_content_hash.py
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  content_drift="$(git status --porcelain -- game/godot/data/content_packs)"
  if [[ -n "$content_drift" ]]; then
    echo "CI FAILED: committed content pack drifted during rebuild" >&2
    printf '%s\n' "$content_drift" >&2
    git diff -- game/godot/data/content_packs >&2 || true
    exit 1
  fi
fi
run "$PYTHON_BIN" tools/validate_content_templates.py
run "$PYTHON_BIN" tools/test_technology_tree_validation.py
run "$PYTHON_BIN" tools/validate_content_pack.py game/godot/data/content_packs/core.base
run "$PYTHON_BIN" tools/check_p1d_age_budget.py --strict
run "$PYTHON_BIN" tools/build_ui_font_subset.py --check
run env GODOT_BIN="$GODOT_BIN" "$PYTHON_BIN" tools/verify_exported_audio_resources.py

GODOT_TESTS=(
  run_simulation_tests.gd
  run_formation_tests.gd
  run_movement_tests.gd
  run_time_limit_tests.gd
  run_user_settings_tests.gd
  run_lobby_tests.gd
  run_ui_theme_tests.gd
  run_audio_manager_tests.gd
  run_art_pipeline_tests.gd
  run_safe_area_tests.gd
  run_battle_integration_tests.gd
  run_release_qa_gate_tests.gd
  run_backend_client_tests.gd
  run_online_lobby_tests.gd
  run_battle_network_client_tests.gd
  run_battle_network_lifecycle_tests.gd
  run_input_gesture_tests.gd
  run_visibility_tests.gd
  run_technology_tree_tests.gd
  run_age_progression_tests.gd
  run_grand_frontier_tests.gd
  run_replay_playback_tests.gd
  run_replay_ui_tests.gd
  run_protocol_tests.gd
  run_join_ticket_tests.gd
  run_network_snapshot_tests.gd
  run_disconnect_policy_tests.gd
  run_command_event_routing_tests.gd
  run_pathfinding_tests.gd
  run_combat_targeting_tests.gd
  run_godot_runtime_bridge_tests.gd
  run_ai_smoke.gd
)
for test_script in "${GODOT_TESTS[@]}"; do
  run "$GODOT_BIN" --headless --path game/godot --script "res://tests/$test_script"
done
run env WARFIRE_AI_MAP=map.warfire_grand_frontier "$GODOT_BIN" --headless --path game/godot --script res://tests/run_ai_smoke.gd

if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  run git diff --check
fi

if [[ "$MODE" == "--full" ]]; then
  run ./backend/spring-app/mvnw -f backend/spring-app/pom.xml test
  run tools/run_network_smoke.sh
  run tools/run_weak_network_smoke.sh
  run tools/run_network_4v4_smoke.sh
  run tools/run_battle_4v4_smoke.sh
  run tools/run_network_spectator_smoke.sh
  run tools/run_backend_dev_smoke.sh
  run tools/run_backend_4v4_smoke.sh
  run tools/run_online_ui_lan_smoke.sh
  printf '\nCI FULL PASSED\n'
else
  printf '\nCI QUICK PASSED\n'
fi
