#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/backend/spring-app"
ENV_FILE="${WARFIRE_ENV_FILE:-$HOME/.warfire/dev.env}"
LOG_FILE="${TMPDIR:-/tmp}/warfire-backend-dev-smoke.log"
HEALTH_FILE="${TMPDIR:-/tmp}/warfire-backend-health.json"
# shellcheck source=tools/lan_process_helpers.sh
source "$ROOT/tools/lan_process_helpers.sh"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "BACKEND SMOKE FAILED: missing environment file $ENV_FILE" >&2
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
AGENT_LOG_DIR="${TMPDIR:-/tmp}/warfire-agent-smoke-$(date +%s)"
AGENT_HTTP_PORT="${WARFIRE_GAME_SERVER_AGENT_PORT:-18100}"
export WARFIRE_GAME_SERVER_AGENT_URL="${WARFIRE_GAME_SERVER_AGENT_URL:-http://127.0.0.1:$AGENT_HTTP_PORT}"
export WARFIRE_GAME_SERVER_AGENT_TOKEN="${WARFIRE_GAME_SERVER_AGENT_TOKEN:-warfire-local-agent-token-32-bytes}"
mkdir -p "$AGENT_LOG_DIR"
: >"$AGENT_LOG_DIR/agent.log"
start_lan_process env \
  WARFIRE_AGENT_TOKEN="$WARFIRE_GAME_SERVER_AGENT_TOKEN" \
  WARFIRE_JOIN_TICKET_SECRET="$WARFIRE_JOIN_TICKET_SECRET" \
  WARFIRE_SPECTATOR_DELAY_SECONDS=2 \
  python3 "$ROOT/tools/agent/game_server_agent.py" \
  --host 127.0.0.1 \
  --port "$AGENT_HTTP_PORT" \
  --advertise-host 127.0.0.1 \
  --bind-ip 0.0.0.0 \
  --port-range 17980-17999 \
  --duration-seconds 8 \
  --godot-bin "${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}" \
  --project-root "$ROOT/game/godot" \
  --log-dir "$AGENT_LOG_DIR" \
  >"$AGENT_LOG_DIR/agent.log" 2>&1
AGENT_PID="$LAN_PID"

for _ in $(seq 1 100); do
  if curl -fsS --max-time 1 "http://127.0.0.1:$AGENT_HTTP_PORT/internal/v1/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.1
done
if ! curl -fsS --max-time 1 "http://127.0.0.1:$AGENT_HTTP_PORT/internal/v1/health" >/dev/null 2>&1; then
  echo "BACKEND FULL-CHAIN SMOKE FAILED: Agent did not become ready" >&2
  cat "$AGENT_LOG_DIR/agent.log" >&2 || true
  exit 1
fi

: >"$LOG_FILE"
cd "$BACKEND_DIR"
start_lan_process ./mvnw spring-boot:run -Dspring-boot.run.profiles=dev >"$LOG_FILE" 2>&1
BACKEND_PID="$LAN_PID"

cleanup() {
  for pid in "${GAME_CLIENT_ONE_PID:-}" "${GAME_CLIENT_TWO_PID:-}" "${SPECTATOR_CLIENT_PID:-}" "${AGENT_PID:-}" "${BACKEND_PID:-}"; do
    stop_lan_process "$pid"
  done
}
trap cleanup EXIT

for _ in $(seq 1 60); do
  if curl -fsS --max-time 2 http://127.0.0.1:8080/actuator/health >"$HEALTH_FILE" 2>/dev/null; then
    break
  fi
  sleep 1
done

if [[ ! -s "$HEALTH_FILE" ]]; then
  echo "BACKEND SMOKE FAILED: actuator health did not become ready" >&2
  grep -E "ERROR|Exception|Flyway|Caused by" "$LOG_FILE" | tail -80 >&2 || true
  exit 1
fi

echo "BACKEND HEALTH:"
cat "$HEALTH_FILE"
echo
grep -E "Successfully applied|Migrating schema|Tomcat started|Started WarfireBackendApplication|HikariPool" "$LOG_FILE" | tail -20

GUEST_FILE="${TMPDIR:-/tmp}/warfire-backend-guest.json"
PROFILE_FILE="${TMPDIR:-/tmp}/warfire-backend-profile.json"
SMOKE_NICKNAME="烽火烟测-$(date +%s)"

GUEST_STATUS=$(curl -sS -o "$GUEST_FILE" -w "%{http_code}" \
  -X POST http://127.0.0.1:8080/api/v1/auth/guest)
if [[ "$GUEST_STATUS" != "201" ]]; then
  echo "BACKEND API SMOKE FAILED: guest login status=$GUEST_STATUS" >&2
  cat "$GUEST_FILE" >&2
  exit 1
fi

ACCESS_TOKEN=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["accessToken"])' "$GUEST_FILE")
PLAYER_ID=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["playerId"])' "$GUEST_FILE")

UNAUTH_STATUS=$(curl -sS -o /dev/null -w "%{http_code}" http://127.0.0.1:8080/api/v1/profile/me)
if [[ "$UNAUTH_STATUS" != "401" ]]; then
  echo "BACKEND API SMOKE FAILED: unauthenticated profile status=$UNAUTH_STATUS" >&2
  exit 1
fi

PROFILE_STATUS=$(curl -sS -o "$PROFILE_FILE" -w "%{http_code}" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  http://127.0.0.1:8080/api/v1/profile/me)
if [[ "$PROFILE_STATUS" != "200" ]]; then
  echo "BACKEND API SMOKE FAILED: profile status=$PROFILE_STATUS" >&2
  cat "$PROFILE_FILE" >&2
  exit 1
fi

UPDATE_STATUS=$(curl -sS -o "$PROFILE_FILE" -w "%{http_code}" \
  -X PATCH \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  --data "{\"nickname\":\"$SMOKE_NICKNAME\"}" \
  http://127.0.0.1:8080/api/v1/profile/me)
if [[ "$UPDATE_STATUS" != "200" ]]; then
  echo "BACKEND API SMOKE FAILED: profile update status=$UPDATE_STATUS" >&2
  cat "$PROFILE_FILE" >&2
  exit 1
fi

INVALID_ROOM_FILE="${TMPDIR:-/tmp}/warfire-backend-invalid-room.json"
INVALID_ROOM_STATUS=$(curl -sS -o "$INVALID_ROOM_FILE" -w "%{http_code}" \
  -X POST \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  --data '{"mapId":"map.warfire_crossroads","mapRevision":1,"slotsPerTeam":4}' \
  http://127.0.0.1:8080/api/v1/rooms)
if [[ "$INVALID_ROOM_STATUS" != "409" || "$(jq -r '.error' "$INVALID_ROOM_FILE")" != "MAP_SLOTS_UNSUPPORTED" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: unsupported map slots status=$INVALID_ROOM_STATUS" >&2
  cat "$INVALID_ROOM_FILE" >&2
  exit 1
fi
echo "BACKEND MAP SLOT CAPACITY SMOKE PASSED: crossroads 4V4 rejected"

SECOND_GUEST_FILE="${TMPDIR:-/tmp}/warfire-backend-guest-two.json"
SPECTATOR_GUEST_FILE="${TMPDIR:-/tmp}/warfire-backend-guest-spectator.json"
ROOM_FILE="${TMPDIR:-/tmp}/warfire-backend-room.json"
START_FILE="${TMPDIR:-/tmp}/warfire-backend-room-start.json"
SECOND_TICKET_FILE="${TMPDIR:-/tmp}/warfire-backend-room-ticket.json"
SPECTATOR_TICKET_FILE="${TMPDIR:-/tmp}/warfire-backend-spectator-ticket.json"

SECOND_GUEST_STATUS=$(curl -sS -o "$SECOND_GUEST_FILE" -w "%{http_code}" \
  -X POST http://127.0.0.1:8080/api/v1/auth/guest)
if [[ "$SECOND_GUEST_STATUS" != "201" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: second guest status=$SECOND_GUEST_STATUS" >&2
  cat "$SECOND_GUEST_FILE" >&2
  exit 1
fi
SECOND_TOKEN=$(jq -r '.accessToken' "$SECOND_GUEST_FILE")
SECOND_PLAYER_ID=$(jq -r '.playerId' "$SECOND_GUEST_FILE")

SPECTATOR_GUEST_STATUS=$(curl -sS -o "$SPECTATOR_GUEST_FILE" -w "%{http_code}" \
  -X POST http://127.0.0.1:8080/api/v1/auth/guest)
if [[ "$SPECTATOR_GUEST_STATUS" != "201" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: spectator guest status=$SPECTATOR_GUEST_STATUS" >&2
  cat "$SPECTATOR_GUEST_FILE" >&2
  exit 1
fi
SPECTATOR_TOKEN=$(jq -r '.accessToken' "$SPECTATOR_GUEST_FILE")
SPECTATOR_PLAYER_ID=$(jq -r '.playerId' "$SPECTATOR_GUEST_FILE")

ROOM_STATUS=$(curl -sS -o "$ROOM_FILE" -w "%{http_code}" \
  -X POST \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  --data '{"mapId":"map.warfire_crossroads","mapRevision":1,"slotsPerTeam":1}' \
  http://127.0.0.1:8080/api/v1/rooms)
if [[ "$ROOM_STATUS" != "201" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: create room status=$ROOM_STATUS" >&2
  cat "$ROOM_FILE" >&2
  exit 1
fi
ROOM_ID=$(jq -r '.id' "$ROOM_FILE")

JOIN_STATUS=$(curl -sS -o "$ROOM_FILE" -w "%{http_code}" \
  -X POST \
  -H "Authorization: Bearer $SECOND_TOKEN" \
  -H "Content-Type: application/json" \
  --data '{}' \
  "http://127.0.0.1:8080/api/v1/rooms/$ROOM_ID/join")
if [[ "$JOIN_STATUS" != "200" || "$(jq '.members | length' "$ROOM_FILE")" != "2" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: join room status=$JOIN_STATUS" >&2
  cat "$ROOM_FILE" >&2
  exit 1
fi
TEAM_ONE=$(jq -r --arg player "$PLAYER_ID" '.members[] | select(.playerId == $player) | .teamNo' "$ROOM_FILE")
TEAM_TWO=$(jq -r --arg player "$SECOND_PLAYER_ID" '.members[] | select(.playerId == $player) | .teamNo' "$ROOM_FILE")
if [[ "$TEAM_ONE" != "1" || "$TEAM_TWO" != "2" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: expected teams 1/2, got $TEAM_ONE/$TEAM_TWO" >&2
  cat "$ROOM_FILE" >&2
  exit 1
fi

for token in "$ACCESS_TOKEN" "$SECOND_TOKEN"; do
  READY_STATUS=$(curl -sS -o "$ROOM_FILE" -w "%{http_code}" \
    -X POST \
    -H "Authorization: Bearer $token" \
    -H "Content-Type: application/json" \
    --data '{"ready":true}' \
    "http://127.0.0.1:8080/api/v1/rooms/$ROOM_ID/ready")
  if [[ "$READY_STATUS" != "200" ]]; then
    echo "BACKEND ROOM SMOKE FAILED: ready status=$READY_STATUS" >&2
    cat "$ROOM_FILE" >&2
    exit 1
  fi
done

START_STATUS=$(curl -sS -o "$START_FILE" -w "%{http_code}" \
  -X POST \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  "http://127.0.0.1:8080/api/v1/rooms/$ROOM_ID/start")
if [[ "$START_STATUS" != "200" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: start status=$START_STATUS" >&2
  cat "$START_FILE" >&2
  exit 1
fi
MATCH_ID=$(jq -r '.matchId' "$START_FILE")

MATCH_DETAIL_FILE="${TMPDIR:-/tmp}/warfire-backend-match-detail.json"
MATCH_HISTORY_FILE="${TMPDIR:-/tmp}/warfire-backend-match-history.json"
MATCH_DETAIL_STATUS=$(curl -sS -o "$MATCH_DETAIL_FILE" -w "%{http_code}" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  "http://127.0.0.1:8080/api/v1/matches/$MATCH_ID")
if [[ "$MATCH_DETAIL_STATUS" != "200" ]] || \
   [[ "$(jq -r '.matchId' "$MATCH_DETAIL_FILE")" != "$MATCH_ID" ]] || \
   [[ "$(jq -r '.status' "$MATCH_DETAIL_FILE")" != "RUNNING" ]] || \
   [[ "$(jq -r '.room.id' "$MATCH_DETAIL_FILE")" != "$ROOM_ID" ]] || \
   [[ "$(jq -r '.map.mapId' "$MATCH_DETAIL_FILE")" != "map.warfire_crossroads" ]] || \
   [[ "$(jq -r '.result' "$MATCH_DETAIL_FILE")" != "null" ]] || \
   [[ "$(jq '.players | length' "$MATCH_DETAIL_FILE")" != "2" ]] || \
   [[ "$(jq -r '.replay.metadata' "$MATCH_DETAIL_FILE")" != "null" ]]; then
  echo "BACKEND MATCH QUERY SMOKE FAILED: detail status=$MATCH_DETAIL_STATUS" >&2
  cat "$MATCH_DETAIL_FILE" >&2
  exit 1
fi

NON_PARTICIPANT_FILE="${TMPDIR:-/tmp}/warfire-backend-match-forbidden.json"
NON_PARTICIPANT_STATUS=$(curl -sS -o "$NON_PARTICIPANT_FILE" -w "%{http_code}" \
  -H "Authorization: Bearer $SPECTATOR_TOKEN" \
  "http://127.0.0.1:8080/api/v1/matches/$MATCH_ID")
if [[ "$NON_PARTICIPANT_STATUS" != "403" ]] || [[ "$(jq -r '.error' "$NON_PARTICIPANT_FILE")" != "MATCH_PARTICIPANT_REQUIRED" ]]; then
  echo "BACKEND MATCH QUERY SMOKE FAILED: non-participant status=$NON_PARTICIPANT_STATUS" >&2
  cat "$NON_PARTICIPANT_FILE" >&2
  exit 1
fi

MISSING_MATCH_FILE="${TMPDIR:-/tmp}/warfire-backend-match-missing.json"
MISSING_MATCH_STATUS=$(curl -sS -o "$MISSING_MATCH_FILE" -w "%{http_code}" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  "http://127.0.0.1:8080/api/v1/matches/00000000-0000-4000-8000-000000000000")
if [[ "$MISSING_MATCH_STATUS" != "404" ]] || [[ "$(jq -r '.error' "$MISSING_MATCH_FILE")" != "MATCH_NOT_FOUND" ]]; then
  echo "BACKEND MATCH QUERY SMOKE FAILED: missing match status=$MISSING_MATCH_STATUS" >&2
  cat "$MISSING_MATCH_FILE" >&2
  exit 1
fi

MATCH_HISTORY_STATUS=$(curl -sS -o "$MATCH_HISTORY_FILE" -w "%{http_code}" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  "http://127.0.0.1:8080/api/v1/players/me/matches?limit=1")
if [[ "$MATCH_HISTORY_STATUS" != "200" ]] || \
   [[ "$(jq -r 'length' "$MATCH_HISTORY_FILE")" != "1" ]] || \
   [[ "$(jq -r '.[0].matchId' "$MATCH_HISTORY_FILE")" != "$MATCH_ID" ]] || \
   [[ "$(jq -r '.[0].status' "$MATCH_HISTORY_FILE")" != "RUNNING" ]] || \
   [[ "$(jq -r '.[0].outcome' "$MATCH_HISTORY_FILE")" != "null" ]]; then
  echo "BACKEND MATCH QUERY SMOKE FAILED: history status=$MATCH_HISTORY_STATUS" >&2
  cat "$MATCH_HISTORY_FILE" >&2
  exit 1
fi

INVALID_LIMIT_FILE="${TMPDIR:-/tmp}/warfire-backend-match-invalid-limit.json"
INVALID_LIMIT_STATUS=$(curl -sS -o "$INVALID_LIMIT_FILE" -w "%{http_code}" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  "http://127.0.0.1:8080/api/v1/players/me/matches?limit=0")
if [[ "$INVALID_LIMIT_STATUS" != "400" ]] || [[ "$(jq -r '.error' "$INVALID_LIMIT_FILE")" != "LIMIT_INVALID" ]]; then
  echo "BACKEND MATCH QUERY SMOKE FAILED: invalid limit status=$INVALID_LIMIT_STATUS" >&2
  cat "$INVALID_LIMIT_FILE" >&2
  exit 1
fi
echo "BACKEND MATCH QUERY SMOKE PASSED: participant detail, 403, 404, history limit bounds"

SECOND_TICKET_STATUS=$(curl -sS -o "$SECOND_TICKET_FILE" -w "%{http_code}" \
  -H "Authorization: Bearer $SECOND_TOKEN" \
  "http://127.0.0.1:8080/api/v1/rooms/$ROOM_ID/join-ticket")
if [[ "$SECOND_TICKET_STATUS" != "200" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: second ticket status=$SECOND_TICKET_STATUS" >&2
  cat "$SECOND_TICKET_FILE" >&2
  exit 1
fi

SPECTATOR_TICKET_STATUS=$(curl -sS -o "$SPECTATOR_TICKET_FILE" -w "%{http_code}" \
  -H "Authorization: Bearer $SPECTATOR_TOKEN" \
  "http://127.0.0.1:8080/api/v1/rooms/$ROOM_ID/spectator-ticket")
if [[ "$SPECTATOR_TICKET_STATUS" != "200" || "$(jq -r '.role' "$SPECTATOR_TICKET_FILE")" != "SPECTATOR" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: spectator ticket status=$SPECTATOR_TICKET_STATUS" >&2
  cat "$SPECTATOR_TICKET_FILE" >&2
  exit 1
fi

python3 - "$START_FILE" "$SECOND_TICKET_FILE" "$SPECTATOR_TICKET_FILE" "$PLAYER_ID" "$SECOND_PLAYER_ID" "$SPECTATOR_PLAYER_ID" "$MATCH_ID" "$WARFIRE_JOIN_TICKET_SECRET" <<'PY'
import base64, hashlib, hmac, json, sys
start_path, second_path, spectator_path, player_one, player_two, spectator_player, match_id, secret = sys.argv[1:]
def decode(path, expected_player, expected_team, expected_role):
    data = json.load(open(path, encoding="utf-8"))
    ticket = data["joinTicket"]
    payload_part, signature_part = ticket.split(".")
    payload_bytes = base64.urlsafe_b64decode(payload_part + "=" * (-len(payload_part) % 4))
    signature = base64.urlsafe_b64decode(signature_part + "=" * (-len(signature_part) % 4))
    expected = hmac.new(secret.encode(), payload_bytes, hashlib.sha256).digest()
    assert hmac.compare_digest(signature, expected), "ticket signature mismatch"
    fields = payload_bytes.decode().split("|")
    assert fields[0] == "v1" and fields[1] == "1", fields
    assert fields[2] == match_id, fields
    assert fields[3] == expected_player, fields
    assert fields[4] == str(expected_team), fields
    assert fields[5] == expected_role, fields
decode(start_path, player_one, 1, "PLAYER")
decode(second_path, player_two, 2, "PLAYER")
decode(spectator_path, spectator_player, 1, "SPECTATOR")
print("JOIN TICKETS VERIFIED: owner/second PLAYER, spectator SPECTATOR, signatures=ok")
PY

GAME_CLIENT_ONE_LOG="${TMPDIR:-/tmp}/warfire-backend-game-client-one.log"
GAME_CLIENT_TWO_LOG="${TMPDIR:-/tmp}/warfire-backend-game-client-two.log"
SPECTATOR_CLIENT_LOG="${TMPDIR:-/tmp}/warfire-backend-spectator-client.log"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"

OWNER_SIM_ID=$(python3 - "$ROOM_FILE" "$PLAYER_ID" <<'PY'
import json,sys
room=json.load(open(sys.argv[1],encoding="utf-8"))
members=sorted(room["members"], key=lambda m:(m["teamNo"],m["seatNo"]))
print(next(i for i,m in enumerate(members,1) if m["playerId"]==sys.argv[2]))
PY
)
SECOND_SIM_ID=$(python3 - "$ROOM_FILE" "$SECOND_PLAYER_ID" <<'PY'
import json,sys
room=json.load(open(sys.argv[1],encoding="utf-8"))
members=sorted(room["members"], key=lambda m:(m["teamNo"],m["seatNo"]))
print(next(i for i,m in enumerate(members,1) if m["playerId"]==sys.argv[2]))
PY
)
GAME_SERVER_PORT=$(jq -r '.serverPort' "$START_FILE")
GAME_SERVER_HOST=$(jq -r '.serverHost' "$START_FILE")

: >"$GAME_CLIENT_ONE_LOG"
: >"$GAME_CLIENT_TWO_LOG"
: >"$SPECTATOR_CLIENT_LOG"

AGENT_SERVER_LOG=""
for _ in $(seq 1 120); do
  AGENT_SERVER_LOG=$(find "$AGENT_LOG_DIR" -name godot.log -print -quit 2>/dev/null || true)
  if [[ -n "$AGENT_SERVER_LOG" ]] && rg -q "WARFIRE_SERVER_READY.*players=2 humans=2" "$AGENT_SERVER_LOG"; then
    break
  fi
  sleep 0.1
done
if [[ -z "$AGENT_SERVER_LOG" ]] || ! rg -q "WARFIRE_SERVER_READY.*players=2 humans=2" "$AGENT_SERVER_LOG"; then
  echo "BACKEND FULL-CHAIN SMOKE FAILED: Agent game server did not become ready" >&2
  cat "$AGENT_LOG_DIR/agent.log" >&2 || true
  find "$AGENT_LOG_DIR" -name godot.log -exec sh -c 'echo ---$1; cat "$1"' sh {} \; >&2 || true
  exit 1
fi

OWNER_TICKET=$(jq -r '.joinTicket' "$START_FILE")
SECOND_TICKET=$(jq -r '.joinTicket' "$SECOND_TICKET_FILE")
SPECTATOR_TICKET=$(jq -r '.joinTicket' "$SPECTATOR_TICKET_FILE")
set +e
start_lan_process env \
  WARFIRE_JOIN_TICKET="$OWNER_TICKET" \
  WARFIRE_SERVER_HOST="$GAME_SERVER_HOST" \
  WARFIRE_SERVER_PORT="$GAME_SERVER_PORT" \
  WARFIRE_MATCH_ID="$MATCH_ID" \
  WARFIRE_EXPECTED_TICKET_PLAYER_ID="$PLAYER_ID" \
  WARFIRE_EXPECTED_PLAYER_ID="$OWNER_SIM_ID" \
  WARFIRE_EXPECTED_TEAM_ID=1 \
  WARFIRE_FORGED_UNIT_ID=6 \
  timeout 10 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_roster_client_main.gd \
  >"$GAME_CLIENT_ONE_LOG" 2>&1
GAME_CLIENT_ONE_PID="$LAN_PID"
start_lan_process env \
  WARFIRE_JOIN_TICKET="$SECOND_TICKET" \
  WARFIRE_SERVER_HOST="$GAME_SERVER_HOST" \
  WARFIRE_SERVER_PORT="$GAME_SERVER_PORT" \
  WARFIRE_MATCH_ID="$MATCH_ID" \
  WARFIRE_EXPECTED_TICKET_PLAYER_ID="$SECOND_PLAYER_ID" \
  WARFIRE_EXPECTED_PLAYER_ID="$SECOND_SIM_ID" \
  WARFIRE_EXPECTED_TEAM_ID=2 \
  WARFIRE_FORGED_UNIT_ID=2 \
  timeout 10 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_roster_client_main.gd \
  >"$GAME_CLIENT_TWO_LOG" 2>&1
GAME_CLIENT_TWO_PID="$LAN_PID"
start_lan_process env \
  WARFIRE_JOIN_TICKET="$SPECTATOR_TICKET" \
  WARFIRE_SERVER_HOST="$GAME_SERVER_HOST" \
  WARFIRE_SERVER_PORT="$GAME_SERVER_PORT" \
  WARFIRE_MATCH_ID="$MATCH_ID" \
  WARFIRE_EXPECTED_TICKET_PLAYER_ID="$SPECTATOR_PLAYER_ID" \
  WARFIRE_EXPECTED_SPECTATOR_DELAY_SECONDS=2 \
  WARFIRE_CLIENT_TIMEOUT_SECONDS=7 \
  timeout 10 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_spectator_client_main.gd \
  >"$SPECTATOR_CLIENT_LOG" 2>&1
SPECTATOR_CLIENT_PID="$LAN_PID"
wait "$GAME_CLIENT_ONE_PID"
CLIENT_ONE_EXIT=$?
wait "$GAME_CLIENT_TWO_PID"
CLIENT_TWO_EXIT=$?
wait "$SPECTATOR_CLIENT_PID"
SPECTATOR_CLIENT_EXIT=$?
set -e

if [[ "$CLIENT_ONE_EXIT" -ne 0 || "$CLIENT_TWO_EXIT" -ne 0 || "$SPECTATOR_CLIENT_EXIT" -ne 0 ]]; then
  echo "BACKEND FULL-CHAIN SMOKE FAILED: client1=$CLIENT_ONE_EXIT client2=$CLIENT_TWO_EXIT spectator=$SPECTATOR_CLIENT_EXIT" >&2
  cat "$GAME_CLIENT_ONE_LOG" >&2
  cat "$GAME_CLIENT_TWO_LOG" >&2
  cat "$SPECTATOR_CLIENT_LOG" >&2
  cat "$AGENT_LOG_DIR/agent.log" >&2 || true
  exit 1
fi
rg "ROSTER CLIENT PASSED" "$GAME_CLIENT_ONE_LOG"
rg "ROSTER CLIENT PASSED" "$GAME_CLIENT_TWO_LOG"
rg "SPECTATOR CLIENT PASSED" "$SPECTATOR_CLIENT_LOG"
rg "WARFIRE_SERVER_MATCH_START|WARFIRE_SERVER_AUTH|WARFIRE_SERVER_PLAYER_READY|WARFIRE_SERVER_SPECTATOR_AUTH|WARFIRE_SERVER_SHUTDOWN" "$AGENT_SERVER_LOG"

echo "BACKEND ROOM API SMOKE PASSED room=$ROOM_ID match=$MATCH_ID owner=$PLAYER_ID second=$SECOND_PLAYER_ID"
echo "BACKEND FULL CHAIN PASSED: Agent allocated Headless Server; PLAYER and delayed SPECTATOR tickets authenticated"
echo "BACKEND API SMOKE PASSED player=$PLAYER_ID nickname=$SMOKE_NICKNAME"
