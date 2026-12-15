#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
PORT="${WARFIRE_BATTLE_NETWORK_TEST_PORT:-17992}"
MATCH_ID="match.battle.smoke.$(date +%s)"
JOIN_SECRET="warfire-network-smoke-join-ticket-secret-32-bytes"
PLAYER_ONE="33333333-3333-4333-8333-333333333333"
PLAYER_TWO="44444444-4444-4444-8444-444444444444"
CATALOG_HASH=$(python3 -c 'import json; print(json.load(open("game/godot/data/content_packs/core.base/manifest.json"))["root_hash"])')
TMP_DIR="${TMPDIR:-/tmp}/warfire-battle-network-smoke"
SERVER_LOG="$TMP_DIR/server.log"
BATTLE_LOG="$TMP_DIR/battle.log"
OPPONENT_LOG="$TMP_DIR/opponent.log"
CONFIG_FILE="$TMP_DIR/match.json"

rm -rf "$TMP_DIR"
mkdir -p "$TMP_DIR"

python3 - "$CONFIG_FILE" "$MATCH_ID" "$CATALOG_HASH" "$PLAYER_ONE" "$PLAYER_TWO" <<'PY'
import json, sys
path, match_id, catalog_hash, player_one, player_two = sys.argv[1:]
config = {
    "match_id": match_id,
    "map_id": "map.warfire_crossroads",
    "rng_seed": 20261213,
    "content_catalog_hash": catalog_hash,
    "players": [
        {"player_id": player_one, "simulation_player_id": 1, "team_id": 1, "team_slot": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "controller": "HUMAN"},
        {"player_id": player_two, "simulation_player_id": 2, "team_id": 2, "team_slot": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "controller": "HUMAN"},
    ],
}
with open(path, "w", encoding="utf-8") as handle:
    json.dump(config, handle, ensure_ascii=False, indent=2, sort_keys=True)
    handle.write("\n")
PY

TICKET_ONE=$(python3 tools/create_dev_join_ticket.py \
  --secret "$JOIN_SECRET" --match-id "$MATCH_ID" --player-id "$PLAYER_ONE" \
  --team-id 1 --content-catalog-hash "$CATALOG_HASH" --nonce battle-one)
TICKET_TWO=$(python3 tools/create_dev_join_ticket.py \
  --secret "$JOIN_SECRET" --match-id "$MATCH_ID" --player-id "$PLAYER_TWO" \
  --team-id 2 --content-catalog-hash "$CATALOG_HASH" --nonce battle-two)

: >"$SERVER_LOG"
: >"$BATTLE_LOG"
: >"$OPPONENT_LOG"

WARFIRE_JOIN_TICKET_SECRET="$JOIN_SECRET" \
WARFIRE_SERVER_PORT="$PORT" \
WARFIRE_SERVER_DURATION_SECONDS=8 \
WARFIRE_MATCH_CONFIG="$CONFIG_FILE" \
"$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://scripts/server/server_main.gd \
  >"$SERVER_LOG" 2>&1 &
SERVER_PID=$!

cleanup() {
  for pid in "${BATTLE_PID:-}" "${OPPONENT_PID:-}" "$SERVER_PID"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
    fi
  done
}
trap cleanup EXIT

for _ in $(seq 1 60); do
  if rg -q "WARFIRE_SERVER_READY" "$SERVER_LOG"; then
    break
  fi
  sleep 0.1
done
if ! rg -q "WARFIRE_SERVER_READY.*humans=2" "$SERVER_LOG"; then
  echo "BATTLE NETWORK SMOKE FAILED: server did not become ready" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

set +e
WARFIRE_JOIN_TICKET="$TICKET_ONE" \
WARFIRE_MATCH_ID="$MATCH_ID" \
WARFIRE_MAP_ID="map.warfire_crossroads" \
WARFIRE_SERVER_HOST="127.0.0.1" \
WARFIRE_SERVER_PORT="$PORT" \
WARFIRE_NETWORK_QA=1 \
timeout 12 "$GODOT_BIN" --headless --path "$ROOT/game/godot" res://scenes/game/Battle.tscn >"$BATTLE_LOG" 2>&1 &
BATTLE_PID=$!

WARFIRE_JOIN_TICKET="$TICKET_TWO" \
WARFIRE_SERVER_PORT="$PORT" \
WARFIRE_MATCH_ID="$MATCH_ID" \
WARFIRE_EXPECTED_TICKET_PLAYER_ID="$PLAYER_TWO" \
WARFIRE_EXPECTED_PLAYER_ID=2 \
WARFIRE_EXPECTED_TEAM_ID=2 \
WARFIRE_FORGED_UNIT_ID=2 \
timeout 12 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_roster_client_main.gd \
  >"$OPPONENT_LOG" 2>&1 &
OPPONENT_PID=$!

wait "$BATTLE_PID"
BATTLE_EXIT=$?
wait "$OPPONENT_PID"
OPPONENT_EXIT=$?
wait "$SERVER_PID"
SERVER_EXIT=$?
set -e
trap - EXIT

if [[ "$BATTLE_EXIT" -ne 0 || "$OPPONENT_EXIT" -ne 0 || "$SERVER_EXIT" -ne 0 ]]; then
  echo "BATTLE NETWORK SMOKE FAILED: battle=$BATTLE_EXIT opponent=$OPPONENT_EXIT server=$SERVER_EXIT" >&2
  cat "$BATTLE_LOG" >&2
  cat "$OPPONENT_LOG" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

rg "WARFIRE_NETWORK_QA_READY|WARFIRE_NETWORK_QA_PASSED" "$BATTLE_LOG"
rg "ROSTER CLIENT PASSED" "$OPPONENT_LOG"
rg "WARFIRE_SERVER_MATCH_START|WARFIRE_SERVER_PLAYER_READY|WARFIRE_SERVER_AUTH|WARFIRE_SERVER_SHUTDOWN" "$SERVER_LOG"
