#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/backend/spring-app"
ENV_FILE="${WARFIRE_ENV_FILE:-$HOME/.warfire/dev.env}"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
# shellcheck source=tools/lan_process_helpers.sh
source "$ROOT/tools/lan_process_helpers.sh"
SYNC_DIR="${WARFIRE_LAN_SYNC_DIR:-${TMPDIR:-/tmp}/warfire-online-ui-lan-$(date +%Y%m%d-%H%M%S)}"
BACKEND_LOG="$SYNC_DIR/backend.log"
OWNER_LOG="$SYNC_DIR/owner-client.log"
MEMBER_LOG="$SYNC_DIR/member-client.log"
AGENT_LOG_DIR="$SYNC_DIR/agent"
BACKEND_BASE_URL="${WARFIRE_BACKEND_BASE_URL_SMOKE:-http://127.0.0.1:8080}"
AGENT_HTTP_PORT="${WARFIRE_GAME_SERVER_AGENT_PORT:-18112}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "ONLINE UI LAN SMOKE FAILED: missing environment file $ENV_FILE" >&2
  exit 1
fi
if [[ ! -x "$GODOT_BIN" ]]; then
  echo "ONLINE UI LAN SMOKE FAILED: Godot binary not found at $GODOT_BIN" >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

export WARFIRE_JOIN_TICKET_SECRET="${WARFIRE_JOIN_TICKET_SECRET:-warfire-local-dev-join-ticket-secret-32-bytes}"
export WARFIRE_CONTENT_CATALOG_HASH="${WARFIRE_CONTENT_CATALOG_HASH:-$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["root_hash"])' "$ROOT/game/godot/data/content_packs/core.base/manifest.json")}"
export WARFIRE_GAME_SERVER_HOST="${WARFIRE_GAME_SERVER_HOST:-127.0.0.1}"
export WARFIRE_GAME_SERVER_PORT="${WARFIRE_GAME_SERVER_PORT:-17777}"
export WARFIRE_GAME_SERVER_AGENT_URL="http://127.0.0.1:$AGENT_HTTP_PORT"
export WARFIRE_GAME_SERVER_AGENT_TOKEN="${WARFIRE_GAME_SERVER_AGENT_TOKEN:-warfire-local-agent-token-32-bytes}"
export WARFIRE_BACKEND_BASE_URL="$BACKEND_BASE_URL"

mkdir -p "$SYNC_DIR" "$AGENT_LOG_DIR"
GODOT_DISPLAY_ARGS=(--headless)
if [[ "${WARFIRE_LAN_VISIBLE:-0}" == "1" ]]; then
  GODOT_DISPLAY_ARGS=(--resolution 1280x720)
  export WARFIRE_LAN_CAPTURE_DIR="$SYNC_DIR/screenshots"
  mkdir -p "$WARFIRE_LAN_CAPTURE_DIR"
else
  export WARFIRE_LAN_CAPTURE_DIR=""
fi
for marker in owner_cleaned owner_room_created owner_battle_loaded member_battle_loaded owner_reconnected; do
  rm -f "$SYNC_DIR/$marker"
done
: >"$AGENT_LOG_DIR/agent.log"
: >"$BACKEND_LOG"
: >"$OWNER_LOG"
: >"$MEMBER_LOG"

start_lan_process env \
  WARFIRE_AGENT_TOKEN="$WARFIRE_GAME_SERVER_AGENT_TOKEN" \
  WARFIRE_JOIN_TICKET_SECRET="$WARFIRE_JOIN_TICKET_SECRET" \
  WARFIRE_SPECTATOR_DELAY_SECONDS=2 \
  python3 "$ROOT/tools/agent/game_server_agent.py" \
  --host 127.0.0.1 \
  --port "$AGENT_HTTP_PORT" \
  --advertise-host 127.0.0.1 \
  --bind-ip 0.0.0.0 \
  --port-range 18020-18040 \
  --duration-seconds 90 \
  --godot-bin "$GODOT_BIN" \
  --project-root "$ROOT/game/godot" \
  --log-dir "$AGENT_LOG_DIR" \
  >"$AGENT_LOG_DIR/agent.log" 2>&1
AGENT_PID="$LAN_PID"

cleanup() {
  for pid in "${OWNER_PID:-}" "${MEMBER_PID:-}" "${AGENT_PID:-}" "${BACKEND_PID:-}"; do
    stop_lan_process "$pid"
  done
}
trap cleanup EXIT

for _ in $(seq 1 100); do
  if curl -fsS --max-time 1 "http://127.0.0.1:$AGENT_HTTP_PORT/internal/v1/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.1
done
if ! curl -fsS --max-time 1 "http://127.0.0.1:$AGENT_HTTP_PORT/internal/v1/health" >/dev/null 2>&1; then
  echo "ONLINE UI LAN SMOKE FAILED: Agent did not become ready" >&2
  cat "$AGENT_LOG_DIR/agent.log" >&2 || true
  exit 1
fi

cd "$BACKEND_DIR"
start_lan_process ./mvnw spring-boot:run -Dspring-boot.run.profiles=dev >"$BACKEND_LOG" 2>&1
BACKEND_PID="$LAN_PID"
cd "$ROOT"

for _ in $(seq 1 60); do
  if curl -fsS --max-time 2 "$BACKEND_BASE_URL/actuator/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
if ! curl -fsS --max-time 2 "$BACKEND_BASE_URL/actuator/health" >/dev/null 2>&1; then
  echo "ONLINE UI LAN SMOKE FAILED: Backend did not become ready" >&2
  grep -E "ERROR|Exception|Caused by" "$BACKEND_LOG" | tail -80 >&2 || true
  exit 1
fi

start_lan_process env \
  WARFIRE_ONLINE_UI_ROLE=owner \
  WARFIRE_LAN_SYNC_DIR="$SYNC_DIR" \
  WARFIRE_BACKEND_BASE_URL="$BACKEND_BASE_URL" \
  timeout 120 "$GODOT_BIN" "${GODOT_DISPLAY_ARGS[@]}" --path "$ROOT/game/godot" --script res://tests/run_online_ui_client.gd \
  >"$OWNER_LOG" 2>&1
OWNER_PID="$LAN_PID"

for _ in $(seq 1 150); do
  [[ -f "$SYNC_DIR/owner_cleaned" ]] && break
  if ! kill -0 "$OWNER_PID" 2>/dev/null; then
    break
  fi
  sleep 0.1
done
if [[ ! -f "$SYNC_DIR/owner_cleaned" ]]; then
  echo "ONLINE UI LAN SMOKE FAILED: owner client did not initialize" >&2
  cat "$OWNER_LOG" >&2 || true
  exit 1
fi

start_lan_process env \
  WARFIRE_ONLINE_UI_ROLE=member \
  WARFIRE_LAN_SYNC_DIR="$SYNC_DIR" \
  WARFIRE_BACKEND_BASE_URL="$BACKEND_BASE_URL" \
  timeout 120 "$GODOT_BIN" "${GODOT_DISPLAY_ARGS[@]}" --path "$ROOT/game/godot" --script res://tests/run_online_ui_client.gd \
  >"$MEMBER_LOG" 2>&1
MEMBER_PID="$LAN_PID"

set +e
wait "$OWNER_PID"
OWNER_EXIT=$?
wait "$MEMBER_PID"
MEMBER_EXIT=$?
set -e
trap - EXIT
cleanup

if [[ "$OWNER_EXIT" -ne 0 || "$MEMBER_EXIT" -ne 0 ]]; then
  echo "ONLINE UI LAN SMOKE FAILED: owner=$OWNER_EXIT member=$MEMBER_EXIT" >&2
  cat "$OWNER_LOG" >&2
  cat "$MEMBER_LOG" >&2
  tail -100 "$BACKEND_LOG" >&2 || true
  cat "$AGENT_LOG_DIR/agent.log" >&2 || true
  exit 1
fi

rg -q "WARFIRE_ONLINE_UI_CLIENT_PASSED role=owner" "$OWNER_LOG"
rg -q "WARFIRE_ONLINE_UI_CLIENT_PASSED role=member" "$MEMBER_LOG"
rg -q "WARFIRE_LAN_CLIENT_RECONNECTED role=owner" "$OWNER_LOG"
rg -q "WARFIRE_LAN_CLIENT_COMPLETE role=owner" "$OWNER_LOG"
rg -q "WARFIRE_LAN_CLIENT_COMPLETE role=member" "$MEMBER_LOG"
if rg -q "WARFIRE_ONLINE_UI_CLIENT_FAILED|WARFIRE_ONLINE_UI_FAILURE" "$OWNER_LOG" "$MEMBER_LOG"; then
  echo "ONLINE UI LAN SMOKE FAILED: client failure marker present" >&2
  exit 1
fi
if rg -q "SECRET-|Authorization: Bearer|accessToken|joinTicket" "$OWNER_LOG" "$MEMBER_LOG"; then
  echo "ONLINE UI LAN SMOKE FAILED: client log contains credential-like content" >&2
  exit 1
fi

rg "WARFIRE_LAN_CLIENT_ROOM|WARFIRE_LAN_CLIENT_COMMAND|WARFIRE_LAN_CLIENT_RECONNECT|WARFIRE_ONLINE_UI_CLIENT_PASSED|WARFIRE_LAN_CLIENT_COMPLETE" "$OWNER_LOG" "$MEMBER_LOG"
echo "ONLINE UI LAN SMOKE PASSED: two real Boot/Battle UI clients -> Spring Boot -> Agent -> Headless; reconnect and post-reconnect commands verified"
