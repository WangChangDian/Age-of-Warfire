#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
PORT="${WARFIRE_NETWORK_SPECTATOR_TEST_PORT:-17992}"
SERVER_HOST="${WARFIRE_SERVER_TEST_HOST:-127.0.0.1}"
MATCH_ID="match.spectator.smoke.$(date +%s)"
JOIN_SECRET="warfire-network-smoke-join-ticket-secret-32-bytes"
PLAYER_ONE="11111111-1111-4111-8111-111111111111"
PLAYER_TWO="22222222-2222-4222-8222-222222222222"
SPECTATOR_ID="33333333-3333-4333-8333-333333333333"
CATALOG_HASH=$(python3 -c 'import json; print(json.load(open("game/godot/data/content_packs/core.base/manifest.json"))["root_hash"])')
TMP_DIR="${TMPDIR:-/tmp}/warfire-spectator-smoke"
CONFIG_FILE="$TMP_DIR/match.json"
SERVER_LOG="$TMP_DIR/server.log"
CLIENT_ONE_LOG="$TMP_DIR/client-one.log"
CLIENT_TWO_LOG="$TMP_DIR/client-two.log"
SPECTATOR_LOG="$TMP_DIR/spectator.log"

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
        {
            "player_id": player_one,
            "simulation_player_id": 1,
            "team_id": 1,
            "team_slot": 1,
            "civilization_id": "civ.warfire",
            "spawn_id": "spawn.warfire.team1.slot1",
            "controller": "HUMAN",
        },
        {
            "player_id": player_two,
            "simulation_player_id": 2,
            "team_id": 2,
            "team_slot": 1,
            "civilization_id": "civ.warfire",
            "spawn_id": "spawn.warfire.team2.slot1",
            "controller": "HUMAN",
        },
    ],
}
with open(path, "w", encoding="utf-8") as handle:
    json.dump(config, handle, ensure_ascii=False, indent=2, sort_keys=True)
    handle.write("\n")
PY

TICKET_ONE=$(python3 tools/create_dev_join_ticket.py \
  --secret "$JOIN_SECRET" \
  --match-id "$MATCH_ID" \
  --player-id "$PLAYER_ONE" \
  --team-id 1 \
  --content-catalog-hash "$CATALOG_HASH" \
  --nonce spectator-player-one)
TICKET_TWO=$(python3 tools/create_dev_join_ticket.py \
  --secret "$JOIN_SECRET" \
  --match-id "$MATCH_ID" \
  --player-id "$PLAYER_TWO" \
  --team-id 2 \
  --content-catalog-hash "$CATALOG_HASH" \
  --nonce spectator-player-two)
SPECTATOR_TICKET=$(python3 tools/create_dev_join_ticket.py \
  --secret "$JOIN_SECRET" \
  --match-id "$MATCH_ID" \
  --player-id "$SPECTATOR_ID" \
  --team-id 1 \
  --role SPECTATOR \
  --content-catalog-hash "$CATALOG_HASH" \
  --nonce spectator-viewer)

: >"$SERVER_LOG"
: >"$CLIENT_ONE_LOG"
: >"$CLIENT_TWO_LOG"
: >"$SPECTATOR_LOG"

WARFIRE_JOIN_TICKET_SECRET="$JOIN_SECRET" \
WARFIRE_SERVER_PORT="$PORT" \
WARFIRE_SERVER_DURATION_SECONDS=8 \
WARFIRE_SPECTATOR_DELAY_SECONDS=2 \
WARFIRE_SPECTATOR_SNAPSHOT_INTERVAL_TICKS=5 \
WARFIRE_MATCH_CONFIG="$CONFIG_FILE" \
"$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://scripts/server/server_main.gd \
  >"$SERVER_LOG" 2>&1 &
SERVER_PID=$!
CLIENT_PIDS=()
cleanup() {
  for pid in "${CLIENT_PIDS[@]:-}" "$SERVER_PID"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
    fi
  done
}
trap cleanup EXIT

for _ in $(seq 1 60); do
  if rg -q "WARFIRE_SERVER_READY.*players=2 humans=2" "$SERVER_LOG"; then
    break
  fi
  sleep 0.1
done
if ! rg -q "WARFIRE_SERVER_READY.*players=2 humans=2" "$SERVER_LOG"; then
  echo "NETWORK SPECTATOR SMOKE FAILED: server did not load two-human roster" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

set +e
WARFIRE_JOIN_TICKET="$TICKET_ONE" \
WARFIRE_SERVER_HOST="$SERVER_HOST" \
WARFIRE_SERVER_PORT="$PORT" \
WARFIRE_MATCH_ID="$MATCH_ID" \
WARFIRE_EXPECTED_TICKET_PLAYER_ID="$PLAYER_ONE" \
WARFIRE_EXPECTED_PLAYER_ID=1 \
WARFIRE_EXPECTED_TEAM_ID=1 \
WARFIRE_FORGED_UNIT_ID=6 \
timeout 8 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_roster_client_main.gd \
  >"$CLIENT_ONE_LOG" 2>&1 &
CLIENT_PIDS+=($!)
WARFIRE_JOIN_TICKET="$TICKET_TWO" \
WARFIRE_SERVER_HOST="$SERVER_HOST" \
WARFIRE_SERVER_PORT="$PORT" \
WARFIRE_MATCH_ID="$MATCH_ID" \
WARFIRE_EXPECTED_TICKET_PLAYER_ID="$PLAYER_TWO" \
WARFIRE_EXPECTED_PLAYER_ID=2 \
WARFIRE_EXPECTED_TEAM_ID=2 \
WARFIRE_FORGED_UNIT_ID=2 \
timeout 8 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_roster_client_main.gd \
  >"$CLIENT_TWO_LOG" 2>&1 &
CLIENT_PIDS+=($!)
WARFIRE_JOIN_TICKET="$SPECTATOR_TICKET" \
WARFIRE_SERVER_HOST="$SERVER_HOST" \
WARFIRE_SERVER_PORT="$PORT" \
WARFIRE_MATCH_ID="$MATCH_ID" \
WARFIRE_EXPECTED_TICKET_PLAYER_ID="$SPECTATOR_ID" \
WARFIRE_EXPECTED_SPECTATOR_DELAY_SECONDS=2 \
WARFIRE_CLIENT_TIMEOUT_SECONDS=7 \
timeout 8 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_spectator_client_main.gd \
  >"$SPECTATOR_LOG" 2>&1 &
CLIENT_PIDS+=($!)

CLIENT_FAILURES=0
for pid in "${CLIENT_PIDS[@]}"; do
  wait "$pid" || CLIENT_FAILURES=$((CLIENT_FAILURES + 1))
done
wait "$SERVER_PID"
SERVER_EXIT=$?
set -e
trap - EXIT

if [[ "$CLIENT_FAILURES" -ne 0 || "$SERVER_EXIT" -ne 0 ]]; then
  echo "NETWORK SPECTATOR SMOKE FAILED: clients=$CLIENT_FAILURES server=$SERVER_EXIT" >&2
  cat "$CLIENT_ONE_LOG" >&2
  cat "$CLIENT_TWO_LOG" >&2
  cat "$SPECTATOR_LOG" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

if [[ "$(rg -c "WARFIRE_SERVER_MATCH_START" "$SERVER_LOG")" != "1" ]] \
  || ! rg -q "WARFIRE_SERVER_SPECTATOR_AUTH" "$SERVER_LOG"; then
  echo "NETWORK SPECTATOR SMOKE FAILED: missing match start or spectator authentication" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

rg "ROSTER CLIENT PASSED" "$CLIENT_ONE_LOG"
rg "ROSTER CLIENT PASSED" "$CLIENT_TWO_LOG"
rg "SPECTATOR CLIENT PASSED" "$SPECTATOR_LOG"
rg "WARFIRE_SERVER_READY|WARFIRE_SERVER_MATCH_START|WARFIRE_SERVER_AUTH|WARFIRE_SERVER_SPECTATOR_AUTH|WARFIRE_SERVER_SHUTDOWN" "$SERVER_LOG"
echo "NETWORK SPECTATOR SMOKE PASSED: delayed full view and read-only commands verified"
