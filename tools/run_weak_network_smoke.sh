#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
SERVER_PORT="${WARFIRE_WEAK_NETWORK_SERVER_PORT:-17993}"
PROXY_PORT="${WARFIRE_WEAK_NETWORK_PROXY_PORT:-17994}"
MATCH_ID="match.weak.network.smoke.$(date +%s)"
JOIN_SECRET="warfire-network-smoke-join-ticket-secret-32-bytes"
PLAYER_ID="9f24ef15-26f4-4eb5-833f-0c65e40d5908"
CATALOG_HASH=$(python3 -c 'import json; print(json.load(open("game/godot/data/content_packs/core.base/manifest.json"))["root_hash"])')
OUT_DIR="${WARFIRE_WEAK_NETWORK_OUT_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/warfire-weak-network-smoke.XXXXXX")}"
SERVER_LOG="$OUT_DIR/server.log"
PROXY_LOG="$OUT_DIR/proxy.log"
CLIENT_LOG="$OUT_DIR/client.log"
PROXY_STATS="$OUT_DIR/proxy-stats.json"

mkdir -p "$OUT_DIR"
: >"$SERVER_LOG"
: >"$PROXY_LOG"
: >"$CLIENT_LOG"
: >"$PROXY_STATS"

INITIAL_TICKET=$(python3 tools/create_dev_join_ticket.py \
  --secret "$JOIN_SECRET" \
  --match-id "$MATCH_ID" \
  --player-id "$PLAYER_ID" \
  --team-id 1 \
  --content-catalog-hash "$CATALOG_HASH" \
  --nonce "weak-initial-${MATCH_ID}")
RECONNECT_TICKET=$(python3 tools/create_dev_join_ticket.py \
  --secret "$JOIN_SECRET" \
  --match-id "$MATCH_ID" \
  --player-id "$PLAYER_ID" \
  --team-id 1 \
  --content-catalog-hash "$CATALOG_HASH" \
  --nonce "weak-reconnect-${MATCH_ID}")

WARFIRE_JOIN_TICKET_SECRET="$JOIN_SECRET" \
WARFIRE_SERVER_BIND_IP=127.0.0.1 \
WARFIRE_SERVER_PORT="$SERVER_PORT" \
WARFIRE_SERVER_DURATION_SECONDS=10 \
WARFIRE_MATCH_ID="$MATCH_ID" \
"$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://scripts/server/server_main.gd \
  >"$SERVER_LOG" 2>&1 &
SERVER_PID=$!
PROXY_PID=""
CLIENT_PID=""

cleanup() {
  for pid in "${CLIENT_PID:-}" "${PROXY_PID:-}" "${SERVER_PID:-}"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill -TERM "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
  done
}
trap cleanup EXIT

for _ in $(seq 1 80); do
  if rg -q "WARFIRE_SERVER_READY" "$SERVER_LOG"; then
    break
  fi
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    break
  fi
  sleep 0.1
done
if ! rg -q "WARFIRE_SERVER_READY" "$SERVER_LOG"; then
  echo "WEAK NETWORK SMOKE FAILED: server did not become ready" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

python3 -u tools/udp_fault_proxy.py \
  --listen-host 127.0.0.1 \
  --listen-port "$PROXY_PORT" \
  --target-host 127.0.0.1 \
  --target-port "$SERVER_PORT" \
  --delay-ms 35 \
  --jitter-ms 15 \
  --drop-every 17 \
  --duplicate-every 19 \
  --seed 20261216 \
  --stats-file "$PROXY_STATS" \
  >"$PROXY_LOG" 2>&1 &
PROXY_PID=$!

for _ in $(seq 1 80); do
  if rg -q "UDP_PROXY_READY" "$PROXY_LOG"; then
    break
  fi
  if ! kill -0 "$PROXY_PID" 2>/dev/null; then
    break
  fi
  sleep 0.1
done
if ! rg -q "UDP_PROXY_READY" "$PROXY_LOG"; then
  echo "WEAK NETWORK SMOKE FAILED: UDP fault proxy did not become ready" >&2
  cat "$PROXY_LOG" >&2
  exit 1
fi

set +e
WARFIRE_JOIN_TICKET="$INITIAL_TICKET" \
WARFIRE_JOIN_TICKET_RECONNECT="$RECONNECT_TICKET" \
WARFIRE_SERVER_HOST=127.0.0.1 \
WARFIRE_SERVER_PORT="$PROXY_PORT" \
WARFIRE_MATCH_ID="$MATCH_ID" \
timeout 22 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_weak_client_main.gd \
  >"$CLIENT_LOG" 2>&1 &
CLIENT_PID=$!
wait "$CLIENT_PID"
CLIENT_EXIT=$?
CLIENT_PID=""
set -e

if [[ "$CLIENT_EXIT" -ne 0 ]]; then
  echo "WEAK NETWORK SMOKE FAILED: client exit=$CLIENT_EXIT" >&2
  cat "$CLIENT_LOG" >&2
  cat "$PROXY_LOG" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

if ! rg -q "WEAK NETWORK CLIENT PASSED" "$CLIENT_LOG"; then
  echo "WEAK NETWORK SMOKE FAILED: client success marker missing" >&2
  cat "$CLIENT_LOG" >&2
  exit 1
fi
if rg -Fq "$JOIN_SECRET" "$CLIENT_LOG" || rg -Fq "$INITIAL_TICKET" "$CLIENT_LOG" || rg -Fq "$RECONNECT_TICKET" "$CLIENT_LOG"; then
  echo "WEAK NETWORK SMOKE FAILED: client log contains credential material" >&2
  exit 1
fi

set +e
wait "$SERVER_PID"
SERVER_EXIT=$?
SERVER_PID=""
set -e
if [[ "$SERVER_EXIT" -ne 0 ]]; then
  echo "WEAK NETWORK SMOKE FAILED: server exit=$SERVER_EXIT" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi
if ! rg -q "WARFIRE_SERVER_SHUTDOWN reason=DURATION_ELAPSED" "$SERVER_LOG"; then
  echo "WEAK NETWORK SMOKE FAILED: server shutdown marker missing" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi
AUTH_COUNT=$(rg -c "WARFIRE_SERVER_AUTH" "$SERVER_LOG" || true)
if [[ "${AUTH_COUNT:-0}" -lt 2 ]]; then
  echo "WEAK NETWORK SMOKE FAILED: server did not authenticate initial and fresh reconnect sessions" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi
if rg -q "WARFIRE_SERVER_FATAL|SCRIPT ERROR" "$SERVER_LOG"; then
  echo "WEAK NETWORK SMOKE FAILED: server reported fatal/script error" >&2
  cat "$SERVER_LOG" >&2
  exit 1
fi

kill -TERM "$PROXY_PID" 2>/dev/null || true
wait "$PROXY_PID" 2>/dev/null || true
PROXY_PID=""

if [[ ! -f "$PROXY_STATS" ]]; then
  echo "WEAK NETWORK SMOKE FAILED: proxy stats file missing" >&2
  cat "$PROXY_LOG" >&2
  exit 1
fi
python3 - "$PROXY_STATS" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    stats = json.load(handle)
c2s = stats["client_to_server"]
s2c = stats["server_to_client"]
assert c2s["received"] > 0 and c2s["forwarded"] > 0, "client->server traffic missing"
assert s2c["received"] > 0 and s2c["forwarded"] > 0, "server->client traffic missing"
assert c2s["dropped"] > 0 and s2c["dropped"] > 0, "deterministic loss did not hit both directions"
assert c2s["duplicated"] > 0 and s2c["duplicated"] > 0, "deterministic duplication did not hit both directions"
assert stats["total_delayed"] > 0 and stats["max_queue_depth"] > 0, "delay scheduler did not queue packets"
print(
    "WEAK NETWORK PROXY PASSED: dropped=%d duplicated=%d delayed=%d max_queue=%d"
    % (
        stats["total_dropped"],
        stats["total_duplicated"],
        stats["total_delayed"],
        stats["max_queue_depth"],
    )
)
PY

rg "WEAK NETWORK CLIENT PASSED|UDP_PROXY_READY|WARFIRE_SERVER_SHUTDOWN" "$CLIENT_LOG" "$PROXY_LOG" "$SERVER_LOG"
echo "WEAK NETWORK SMOKE PASSED: delay=35ms jitter=15ms drop_every=17 duplicate_every=19 seed=20261216; reconnect + fresh ticket + single ACK verified; logs=$OUT_DIR"
