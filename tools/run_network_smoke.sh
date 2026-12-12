#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
PORT="${WARFIRE_NETWORK_TEST_PORT:-17990}"
MATCH_ID="match.network.smoke"
JOIN_SECRET="warfire-network-smoke-join-ticket-secret-32-bytes"
PLAYER_ID="9f24ef15-26f4-4eb5-833f-0c65e40d5908"
CATALOG_HASH=$(python3 -c 'import json; print(json.load(open("game/godot/data/content_packs/core.base/manifest.json"))["root_hash"])')
JOIN_TICKET=$(python3 tools/create_dev_join_ticket.py \
  --secret "$JOIN_SECRET" \
  --match-id "$MATCH_ID" \
  --player-id "$PLAYER_ID" \
  --team-id 1 \
  --content-catalog-hash "$CATALOG_HASH")
RECONNECT_TICKET=$(python3 tools/create_dev_join_ticket.py \
  --secret "$JOIN_SECRET" \
  --match-id "$MATCH_ID" \
  --player-id "$PLAYER_ID" \
  --team-id 1 \
  --content-catalog-hash "$CATALOG_HASH")
SERVER_LOG="${TMPDIR:-/tmp}/warfire-network-server.log"
CLIENT_LOG="${TMPDIR:-/tmp}/warfire-network-client.log"

: >"$SERVER_LOG"
: >"$CLIENT_LOG"

WARFIRE_JOIN_TICKET_SECRET="$JOIN_SECRET" \
WARFIRE_SERVER_PORT="$PORT" \
WARFIRE_SERVER_DURATION_SECONDS=8 \
WARFIRE_MATCH_ID="$MATCH_ID" \
"$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://scripts/server/server_main.gd \
  >"$SERVER_LOG" 2>&1 &
SERVER_PID=$!

cleanup() {
  if kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

for _ in $(seq 1 50); do
  if rg -q "WARFIRE_SERVER_READY" "$SERVER_LOG"; then
    break
  fi
  sleep 0.1
done

if ! rg -q "WARFIRE_SERVER_READY" "$SERVER_LOG"; then
  echo "NETWORK SMOKE FAILED: server did not become ready" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

set +e
WARFIRE_JOIN_TICKET="$JOIN_TICKET" \
WARFIRE_JOIN_TICKET_RECONNECT="$RECONNECT_TICKET" \
WARFIRE_SERVER_PORT="$PORT" \
WARFIRE_MATCH_ID="$MATCH_ID" \
timeout 8 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_client_main.gd \
  >"$CLIENT_LOG" 2>&1
CLIENT_EXIT=$?
set -e

wait "$SERVER_PID"
SERVER_EXIT=$?
trap - EXIT

if [[ "$CLIENT_EXIT" -ne 0 || "$SERVER_EXIT" -ne 0 ]]; then
  echo "NETWORK SMOKE FAILED: client=$CLIENT_EXIT server=$SERVER_EXIT" >&2
  cat "$CLIENT_LOG" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

rg "NETWORK CLIENT TESTS PASSED" "$CLIENT_LOG"
rg "WARFIRE_SERVER_AUTH|WARFIRE_SERVER_SHUTDOWN" "$SERVER_LOG"
