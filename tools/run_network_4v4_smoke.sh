#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
PORT="${WARFIRE_NETWORK_4V4_TEST_PORT:-17996}"
MATCH_ID="match.4v4.smoke.$(date +%s)"
JOIN_SECRET="warfire-network-smoke-join-ticket-secret-32-bytes"
CATALOG_HASH=$(python3 -c 'import json; print(json.load(open("game/godot/data/content_packs/core.base/manifest.json"))["root_hash"])')
TMP_DIR="${TMPDIR:-/tmp}/warfire-4v4-smoke"
CONFIG_FILE="$TMP_DIR/match.json"
SERVER_LOG="$TMP_DIR/server.log"
rm -rf "$TMP_DIR"
mkdir -p "$TMP_DIR"

python3 - "$CONFIG_FILE" "$MATCH_ID" "$CATALOG_HASH" <<'PY'
import json, sys
path, match_id, catalog_hash = sys.argv[1:]
players = []
for team_id in (1, 2):
    for team_slot in range(1, 5):
        simulation_id = (team_id - 1) * 4 + team_slot
        players.append({
            "player_id": f"8000000{simulation_id}-0000-4000-8000-00000000000{simulation_id}",
            "simulation_player_id": simulation_id,
            "team_id": team_id,
            "team_slot": team_slot,
            "civilization_id": "civ.warfire",
            "spawn_id": f"spawn.warfire.team{team_id}.slot{team_slot}",
            "controller": "HUMAN",
        })
config = {
    "match_id": match_id,
    "map_id": "map.warfire_grand_frontier",
    "rng_seed": 20261214,
    "content_catalog_hash": catalog_hash,
    "players": players,
}
with open(path, "w", encoding="utf-8") as handle:
    json.dump(config, handle, ensure_ascii=False, indent=2, sort_keys=True)
    handle.write("\n")
PY

: >"$SERVER_LOG"
WARFIRE_JOIN_TICKET_SECRET="$JOIN_SECRET" \
WARFIRE_SERVER_PORT="$PORT" \
WARFIRE_SERVER_DURATION_SECONDS=15 \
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

for _ in $(seq 1 100); do
  if rg -q "WARFIRE_SERVER_READY.*players=8 humans=8" "$SERVER_LOG"; then break; fi
  sleep 0.1
done
if ! rg -q "WARFIRE_SERVER_READY.*players=8 humans=8" "$SERVER_LOG"; then
  echo "4V4 NETWORK SMOKE FAILED: server did not load eight-human roster" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

set +e
for simulation_id in $(seq 1 8); do
  PLAYER_ID=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["players"][int(sys.argv[2])-1]["player_id"])' "$CONFIG_FILE" "$simulation_id")
  TEAM_ID=$(( (simulation_id - 1) / 4 + 1 ))
  TEAM_SLOT=$(( (simulation_id - 1) % 4 + 1 ))
  TICKET=$(python3 tools/create_dev_join_ticket.py \
    --secret "$JOIN_SECRET" \
    --match-id "$MATCH_ID" \
    --player-id "$PLAYER_ID" \
    --team-id "$TEAM_ID" \
    --content-catalog-hash "$CATALOG_HASH" \
    --nonce "4v4-slot-$simulation_id")
  CLIENT_LOG="$TMP_DIR/client-$simulation_id.log"
  FORGED_UNIT_ID=2
  if [[ "$simulation_id" -eq 1 ]]; then FORGED_UNIT_ID=6; fi
  WARFIRE_JOIN_TICKET="$TICKET" \
  WARFIRE_SERVER_PORT="$PORT" \
  WARFIRE_MATCH_ID="$MATCH_ID" \
  WARFIRE_EXPECTED_TICKET_PLAYER_ID="$PLAYER_ID" \
  WARFIRE_EXPECTED_PLAYER_ID="$simulation_id" \
  WARFIRE_EXPECTED_TEAM_ID="$TEAM_ID" \
  WARFIRE_FORGED_UNIT_ID="$FORGED_UNIT_ID" \
  WARFIRE_CLIENT_TIMEOUT_SECONDS=20 \
  timeout 16 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_roster_client_main.gd \
    >"$CLIENT_LOG" 2>&1 &
  CLIENT_PIDS+=($!)
done
CLIENT_FAILURES=0
for pid in "${CLIENT_PIDS[@]}"; do
  wait "$pid" || CLIENT_FAILURES=$((CLIENT_FAILURES + 1))
done
wait "$SERVER_PID"
SERVER_EXIT=$?
set -e
trap - EXIT

if [[ "$CLIENT_FAILURES" -ne 0 || "$SERVER_EXIT" -ne 0 ]]; then
  echo "4V4 NETWORK SMOKE FAILED: clients=$CLIENT_FAILURES server=$SERVER_EXIT" >&2
  for log in "$TMP_DIR"/client-*.log; do cat "$log" >&2; done
  cat "$SERVER_LOG" >&2
  exit 1
fi
for log in "$TMP_DIR"/client-*.log; do rg "ROSTER CLIENT PASSED" "$log"; done
rg "WARFIRE_SERVER_MATCH_START|WARFIRE_SERVER_AUTH|WARFIRE_SERVER_SHUTDOWN" "$SERVER_LOG" | tail -20
echo "4V4 NETWORK SMOKE PASSED: eight clients authenticated and completed command checks"
