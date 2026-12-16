#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/backend/spring-app"
ENV_FILE="${WARFIRE_ENV_FILE:-$HOME/.warfire/dev.env}"
TMP_DIR="${TMPDIR:-/tmp}/warfire-backend-4v4-smoke"
BACKEND_LOG="$TMP_DIR/backend.log"
AGENT_LOG_DIR="$TMP_DIR/agent"
AGENT_LOG="$AGENT_LOG_DIR/agent.log"
AGENT_HTTP_PORT="${WARFIRE_GAME_SERVER_AGENT_PORT:-18101}"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
AGENT_TOKEN="${WARFIRE_GAME_SERVER_AGENT_TOKEN:-warfire-local-agent-token-32-bytes}"
JOIN_SECRET="${WARFIRE_JOIN_TICKET_SECRET:-warfire-local-dev-join-ticket-secret-32-bytes}"
# shellcheck source=tools/lan_process_helpers.sh
source "$ROOT/tools/lan_process_helpers.sh"
rm -rf "$TMP_DIR"
mkdir -p "$AGENT_LOG_DIR"
cat "$ENV_FILE" >/dev/null
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a
CATALOG_HASH=$(python3 -c 'import json; print(json.load(open("game/godot/data/content_packs/core.base/manifest.json"))["root_hash"])')
export WARFIRE_CONTENT_CATALOG_HASH="${WARFIRE_CONTENT_CATALOG_HASH:-$CATALOG_HASH}"
export WARFIRE_GAME_SERVER_AGENT_URL="http://127.0.0.1:$AGENT_HTTP_PORT"
export WARFIRE_GAME_SERVER_AGENT_TOKEN="$AGENT_TOKEN"
export WARFIRE_JOIN_TICKET_SECRET="$JOIN_SECRET"

cleanup() {
  for pid in "${CLIENT_PIDS[@]:-}" "${AGENT_PID:-}" "${BACKEND_PID:-}"; do
    stop_lan_process "$pid"
  done
}
trap cleanup EXIT

mkdir -p "$AGENT_LOG_DIR"
: >"$AGENT_LOG"
start_lan_process env \
  WARFIRE_AGENT_TOKEN="$AGENT_TOKEN" \
  WARFIRE_JOIN_TICKET_SECRET="$JOIN_SECRET" \
  python3 "$ROOT/tools/agent/game_server_agent.py" \
  --host 127.0.0.1 --port "$AGENT_HTTP_PORT" \
  --advertise-host 127.0.0.1 --bind-ip 0.0.0.0 \
  --port-range 17980-17999 --duration-seconds 15 \
  --godot-bin "$GODOT_BIN" --project-root "$ROOT/game/godot" --log-dir "$AGENT_LOG_DIR" \
  >"$AGENT_LOG" 2>&1
AGENT_PID="$LAN_PID"
for _ in $(seq 1 100); do
  curl -fsS --max-time 1 "http://127.0.0.1:$AGENT_HTTP_PORT/internal/v1/health" >/dev/null 2>&1 && break
  sleep 0.1
done
if ! curl -fsS --max-time 1 "http://127.0.0.1:$AGENT_HTTP_PORT/internal/v1/health" >/dev/null 2>&1; then
  echo "BACKEND 4V4 SMOKE FAILED: Agent unavailable" >&2
  cat "$AGENT_LOG" >&2
  exit 1
fi

cd "$BACKEND_DIR"
start_lan_process ./mvnw spring-boot:run -Dspring-boot.run.profiles=dev >"$BACKEND_LOG" 2>&1
BACKEND_PID="$LAN_PID"
for _ in $(seq 1 80); do
  curl -fsS --max-time 1 http://127.0.0.1:8080/actuator/health >/dev/null 2>&1 && break
  sleep 0.5
done
if ! curl -fsS --max-time 1 http://127.0.0.1:8080/actuator/health >/dev/null 2>&1; then
  echo "BACKEND 4V4 SMOKE FAILED: backend unavailable" >&2
  grep -E 'ERROR|Exception|Caused by' "$BACKEND_LOG" | tail -50 >&2 || true
  exit 1
fi

for index in $(seq 1 8); do
  GUEST="$TMP_DIR/guest-$index.json"
  CODE=$(curl -sS -o "$GUEST" -w "%{http_code}" -X POST http://127.0.0.1:8080/api/v1/auth/guest)
  [[ "$CODE" == "201" ]] || { echo "guest $index status=$CODE" >&2; cat "$GUEST" >&2; exit 1; }
done
TOKENS=()
PLAYER_IDS=()
for index in $(seq 1 8); do
  TOKENS+=("$(jq -r '.accessToken' "$TMP_DIR/guest-$index.json")")
  PLAYER_IDS+=("$(jq -r '.playerId' "$TMP_DIR/guest-$index.json")")
done

ROOM_FILE="$TMP_DIR/room.json"
CODE=$(curl -sS -o "$ROOM_FILE" -w "%{http_code}" \
  -X POST -H "Authorization: Bearer ${TOKENS[0]}" -H 'Content-Type: application/json' \
  --data '{"mapId":"map.warfire_grand_frontier","mapRevision":1,"slotsPerTeam":4}' \
  http://127.0.0.1:8080/api/v1/rooms)
[[ "$CODE" == "201" ]] || { echo "create room status=$CODE" >&2; cat "$ROOM_FILE" >&2; exit 1; }
ROOM_ID=$(jq -r '.id' "$ROOM_FILE")
for index in $(seq 2 8); do
  CODE=$(curl -sS -o "$ROOM_FILE" -w "%{http_code}" \
    -X POST -H "Authorization: Bearer ${TOKENS[$((index-1))]}" -H 'Content-Type: application/json' \
    --data '{}' "http://127.0.0.1:8080/api/v1/rooms/$ROOM_ID/join")
  [[ "$CODE" == "200" ]] || { echo "join $index status=$CODE" >&2; cat "$ROOM_FILE" >&2; exit 1; }
done
for index in $(seq 1 8); do
  CODE=$(curl -sS -o /dev/null -w "%{http_code}" \
    -X POST -H "Authorization: Bearer ${TOKENS[$((index-1))]}" -H 'Content-Type: application/json' \
    --data '{"ready":true}' "http://127.0.0.1:8080/api/v1/rooms/$ROOM_ID/ready")
  [[ "$CODE" == "200" ]] || { echo "ready $index status=$CODE" >&2; exit 1; }
done
START_FILE="$TMP_DIR/start.json"
CODE=$(curl -sS -o "$START_FILE" -w "%{http_code}" -X POST \
  -H "Authorization: Bearer ${TOKENS[0]}" "http://127.0.0.1:8080/api/v1/rooms/$ROOM_ID/start")
[[ "$CODE" == "200" ]] || { echo "start status=$CODE" >&2; cat "$START_FILE" >&2; exit 1; }
MATCH_ID=$(jq -r '.matchId' "$START_FILE")
SERVER_HOST=$(jq -r '.serverHost' "$START_FILE")
SERVER_PORT=$(jq -r '.serverPort' "$START_FILE")

python3 - "$ROOM_FILE" "$TMP_DIR/roster.tsv" > "$TMP_DIR/roster.tsv" <<'PY'
import json,sys
room=json.load(open(sys.argv[1],encoding='utf-8'))
for index,member in enumerate(sorted(room['members'], key=lambda m:(m['teamNo'],m['seatNo'])),1):
    print(index, member['teamNo'], member['playerId'], sep='\t')
PY

OWNER_TICKET=$(jq -r '.joinTicket' "$START_FILE")
CLIENT_PIDS=()
for index in $(seq 1 8); do
  PLAYER_ID=$(jq -r '.playerId' "$TMP_DIR/guest-$index.json")
  SIM_ID=$(awk -v p="$PLAYER_ID" '$3 == p {print $1}' "${TMP_DIR}/roster.tsv")
  TEAM_ID=$(awk -v p="$PLAYER_ID" '$3 == p {print $2}' "${TMP_DIR}/roster.tsv")
  [[ -n "$SIM_ID" && -n "$TEAM_ID" ]] || { echo "missing roster mapping for guest $index" >&2; exit 1; }
  if [[ "$index" -eq 1 ]]; then
    TICKET="$OWNER_TICKET"
  else
    TICKET_FILE="$TMP_DIR/ticket-$index.json"
    CODE=$(curl -sS -o "$TICKET_FILE" -w "%{http_code}" \
      -H "Authorization: Bearer ${TOKENS[$((index-1))]}" \
      "http://127.0.0.1:8080/api/v1/rooms/$ROOM_ID/join-ticket")
    [[ "$CODE" == "200" ]] || { echo "ticket $index status=$CODE" >&2; cat "$TICKET_FILE" >&2; exit 1; }
    TICKET=$(jq -r '.joinTicket' "$TICKET_FILE")
  fi
  CLIENT_LOG="$TMP_DIR/client-$index.log"
  CLIENT_ENV="$TMP_DIR/client-$index.env"
  CLIENT_LAUNCHER="$TMP_DIR/client-$index.sh"
  FORGED=2; [[ "$index" -eq 1 ]] && FORGED=6
  cat > "$CLIENT_ENV" <<EOF
WARFIRE_JOIN_TICKET='$TICKET'
WARFIRE_SERVER_HOST='$SERVER_HOST'
WARFIRE_SERVER_PORT='$SERVER_PORT'
WARFIRE_MATCH_ID='$MATCH_ID'
WARFIRE_EXPECTED_TICKET_PLAYER_ID='$PLAYER_ID'
WARFIRE_EXPECTED_PLAYER_ID='$SIM_ID'
WARFIRE_EXPECTED_TEAM_ID='$TEAM_ID'
WARFIRE_FORGED_UNIT_ID='$FORGED'
WARFIRE_CLIENT_TIMEOUT_SECONDS='20'
WARFIRE_CLIENT_TRACE='1'
EOF
  cat > "$CLIENT_LAUNCHER" <<EOF
#!/usr/bin/env bash
set -euo pipefail
set -a
source '$CLIENT_ENV'
set +a
exec timeout 18 '$GODOT_BIN' --headless --path '$ROOT/game/godot' --script res://tests/network_roster_client_main.gd
EOF
  chmod +x "$CLIENT_LAUNCHER"
  start_lan_process "$CLIENT_LAUNCHER" >"$CLIENT_LOG" 2>&1
  CLIENT_PIDS+=("$LAN_PID")
done

SERVER_LOG=$(find "$AGENT_LOG_DIR" -name godot.log -print -quit)
for _ in $(seq 1 100); do
  [[ -n "$SERVER_LOG" ]] && rg -q 'WARFIRE_SERVER_READY.*players=8 humans=8' "$SERVER_LOG" && break
  sleep 0.1
  SERVER_LOG=$(find "$AGENT_LOG_DIR" -name godot.log -print -quit)
done
if [[ -z "$SERVER_LOG" ]] || ! rg -q 'WARFIRE_SERVER_READY.*players=8 humans=8' "$SERVER_LOG"; then
  echo "BACKEND 4V4 SMOKE FAILED: server not ready" >&2
  cat "$AGENT_LOG" >&2
  exit 1
fi

CLIENT_FAILURES=0
for pid in "${CLIENT_PIDS[@]}"; do wait "$pid" || CLIENT_FAILURES=$((CLIENT_FAILURES+1)); done
if [[ "$CLIENT_FAILURES" -ne 0 ]]; then
  echo "BACKEND 4V4 SMOKE FAILED: clients=$CLIENT_FAILURES" >&2
  for log in "$TMP_DIR"/client-*.log; do cat "$log" >&2; done
  cat "$SERVER_LOG" >&2
  exit 1
fi
for log in "$TMP_DIR"/client-*.log; do rg 'ROSTER CLIENT PASSED' "$log"; done
rg 'WARFIRE_SERVER_AUTH|WARFIRE_SERVER_MATCH_START' "$SERVER_LOG" | tail -12
echo "BACKEND 4V4 SMOKE PASSED: Spring Boot Room -> Agent -> 8 clients"
