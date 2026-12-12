#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/backend/spring-app"
ENV_FILE="${WARFIRE_ENV_FILE:-$HOME/.warfire/dev.env}"
LOG_FILE="${TMPDIR:-/tmp}/warfire-backend-dev-smoke.log"
HEALTH_FILE="${TMPDIR:-/tmp}/warfire-backend-health.json"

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

: >"$LOG_FILE"
cd "$BACKEND_DIR"
./mvnw spring-boot:run -Dspring-boot.run.profiles=dev >"$LOG_FILE" 2>&1 &
BACKEND_PID=$!

cleanup() {
  for pid in "${GAME_CLIENT_ONE_PID:-}" "${GAME_CLIENT_TWO_PID:-}" "${GAME_SERVER_PID:-}" "$BACKEND_PID"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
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

SECOND_GUEST_FILE="${TMPDIR:-/tmp}/warfire-backend-guest-two.json"
ROOM_FILE="${TMPDIR:-/tmp}/warfire-backend-room.json"
START_FILE="${TMPDIR:-/tmp}/warfire-backend-room-start.json"
SECOND_TICKET_FILE="${TMPDIR:-/tmp}/warfire-backend-room-ticket.json"

SECOND_GUEST_STATUS=$(curl -sS -o "$SECOND_GUEST_FILE" -w "%{http_code}" \
  -X POST http://127.0.0.1:8080/api/v1/auth/guest)
if [[ "$SECOND_GUEST_STATUS" != "201" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: second guest status=$SECOND_GUEST_STATUS" >&2
  cat "$SECOND_GUEST_FILE" >&2
  exit 1
fi
SECOND_TOKEN=$(jq -r '.accessToken' "$SECOND_GUEST_FILE")
SECOND_PLAYER_ID=$(jq -r '.playerId' "$SECOND_GUEST_FILE")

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

SECOND_TICKET_STATUS=$(curl -sS -o "$SECOND_TICKET_FILE" -w "%{http_code}" \
  -H "Authorization: Bearer $SECOND_TOKEN" \
  "http://127.0.0.1:8080/api/v1/rooms/$ROOM_ID/join-ticket")
if [[ "$SECOND_TICKET_STATUS" != "200" ]]; then
  echo "BACKEND ROOM SMOKE FAILED: second ticket status=$SECOND_TICKET_STATUS" >&2
  cat "$SECOND_TICKET_FILE" >&2
  exit 1
fi

python3 - "$START_FILE" "$SECOND_TICKET_FILE" "$PLAYER_ID" "$SECOND_PLAYER_ID" "$MATCH_ID" "$WARFIRE_JOIN_TICKET_SECRET" <<'PY'
import base64, hashlib, hmac, json, sys
start_path, second_path, player_one, player_two, match_id, secret = sys.argv[1:]
def decode(path, expected_player, expected_team):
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
    assert fields[5] == "PLAYER", fields
decode(start_path, player_one, 1)
decode(second_path, player_two, 2)
print("JOIN TICKETS VERIFIED: owner team=1 second team=2 signatures=ok")
PY

GAME_SERVER_CONFIG_FILE="${TMPDIR:-/tmp}/warfire-backend-match-config.json"
GAME_SERVER_LOG="${TMPDIR:-/tmp}/warfire-backend-game-server.log"
GAME_CLIENT_ONE_LOG="${TMPDIR:-/tmp}/warfire-backend-game-client-one.log"
GAME_CLIENT_TWO_LOG="${TMPDIR:-/tmp}/warfire-backend-game-client-two.log"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"

python3 - "$ROOM_FILE" "$START_FILE" "$GAME_SERVER_CONFIG_FILE" "$PLAYER_ID" "$SECOND_PLAYER_ID" <<'PY'
import json, sys
room = json.load(open(sys.argv[1], encoding="utf-8"))
start = json.load(open(sys.argv[2], encoding="utf-8"))
output = sys.argv[3]
owner_id = sys.argv[4]
second_id = sys.argv[5]
members = sorted(room["members"], key=lambda member: (member["teamNo"], member["seatNo"]))
players = []
for index, member in enumerate(members, start=1):
    team_no = int(member["teamNo"])
    seat_no = int(member["seatNo"])
    players.append({
        "player_id": member["playerId"],
        "simulation_player_id": index,
        "team_id": team_no,
        "team_slot": seat_no,
        "civilization_id": "civ.warfire",
        "spawn_id": f"spawn.warfire.team{team_no}.slot{seat_no}",
        "controller": "HUMAN",
    })
assert {player["player_id"] for player in players} == {owner_id, second_id}
config = {
    "match_id": start["matchId"],
    "map_id": start["mapId"],
    "rng_seed": int(start["rngSeed"]),
    "content_catalog_hash": start["contentCatalogHash"],
    "players": players,
}
with open(output, "w", encoding="utf-8") as handle:
    json.dump(config, handle, ensure_ascii=False, indent=2, sort_keys=True)
PY

OWNER_SIM_ID=$(jq -r --arg player "$PLAYER_ID" '.players[] | select(.player_id == $player) | .simulation_player_id' "$GAME_SERVER_CONFIG_FILE")
SECOND_SIM_ID=$(jq -r --arg player "$SECOND_PLAYER_ID" '.players[] | select(.player_id == $player) | .simulation_player_id' "$GAME_SERVER_CONFIG_FILE")
GAME_SERVER_PORT=$(jq -r '.serverPort' "$START_FILE")

: >"$GAME_SERVER_LOG"
: >"$GAME_CLIENT_ONE_LOG"
: >"$GAME_CLIENT_TWO_LOG"

WARFIRE_JOIN_TICKET_SECRET="$WARFIRE_JOIN_TICKET_SECRET" \
WARFIRE_SERVER_PORT="$GAME_SERVER_PORT" \
WARFIRE_SERVER_DURATION_SECONDS=8 \
WARFIRE_MATCH_CONFIG="$GAME_SERVER_CONFIG_FILE" \
"$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://scripts/server/server_main.gd \
  >"$GAME_SERVER_LOG" 2>&1 &
GAME_SERVER_PID=$!

for _ in $(seq 1 60); do
  if rg -q "WARFIRE_SERVER_READY" "$GAME_SERVER_LOG"; then
    break
  fi
  sleep 0.1
done
if ! rg -q "WARFIRE_SERVER_READY.*players=2 humans=2" "$GAME_SERVER_LOG"; then
  echo "BACKEND FULL-CHAIN SMOKE FAILED: game server did not become ready" >&2
  cat "$GAME_SERVER_LOG" >&2
  exit 1
fi

OWNER_TICKET=$(jq -r '.joinTicket' "$START_FILE")
SECOND_TICKET=$(jq -r '.joinTicket' "$SECOND_TICKET_FILE")
set +e
WARFIRE_JOIN_TICKET="$OWNER_TICKET" \
WARFIRE_SERVER_PORT="$GAME_SERVER_PORT" \
WARFIRE_MATCH_ID="$MATCH_ID" \
WARFIRE_EXPECTED_TICKET_PLAYER_ID="$PLAYER_ID" \
WARFIRE_EXPECTED_PLAYER_ID="$OWNER_SIM_ID" \
WARFIRE_EXPECTED_TEAM_ID=1 \
WARFIRE_FORGED_UNIT_ID=6 \
timeout 10 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_roster_client_main.gd \
  >"$GAME_CLIENT_ONE_LOG" 2>&1 &
GAME_CLIENT_ONE_PID=$!
WARFIRE_JOIN_TICKET="$SECOND_TICKET" \
WARFIRE_SERVER_PORT="$GAME_SERVER_PORT" \
WARFIRE_MATCH_ID="$MATCH_ID" \
WARFIRE_EXPECTED_TICKET_PLAYER_ID="$SECOND_PLAYER_ID" \
WARFIRE_EXPECTED_PLAYER_ID="$SECOND_SIM_ID" \
WARFIRE_EXPECTED_TEAM_ID=2 \
WARFIRE_FORGED_UNIT_ID=2 \
timeout 10 "$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://tests/network_roster_client_main.gd \
  >"$GAME_CLIENT_TWO_LOG" 2>&1 &
GAME_CLIENT_TWO_PID=$!
wait "$GAME_CLIENT_ONE_PID"
CLIENT_ONE_EXIT=$?
wait "$GAME_CLIENT_TWO_PID"
CLIENT_TWO_EXIT=$?
wait "$GAME_SERVER_PID"
GAME_SERVER_EXIT=$?
set -e

if [[ "$CLIENT_ONE_EXIT" -ne 0 || "$CLIENT_TWO_EXIT" -ne 0 || "$GAME_SERVER_EXIT" -ne 0 ]]; then
  echo "BACKEND FULL-CHAIN SMOKE FAILED: client1=$CLIENT_ONE_EXIT client2=$CLIENT_TWO_EXIT server=$GAME_SERVER_EXIT" >&2
  cat "$GAME_CLIENT_ONE_LOG" >&2
  cat "$GAME_CLIENT_TWO_LOG" >&2
  cat "$GAME_SERVER_LOG" >&2
  exit 1
fi
rg "ROSTER CLIENT PASSED" "$GAME_CLIENT_ONE_LOG"
rg "ROSTER CLIENT PASSED" "$GAME_CLIENT_TWO_LOG"
rg "WARFIRE_SERVER_MATCH_START|WARFIRE_SERVER_AUTH|WARFIRE_SERVER_PLAYER_READY|WARFIRE_SERVER_SHUTDOWN" "$GAME_SERVER_LOG"

echo "BACKEND ROOM API SMOKE PASSED room=$ROOM_ID match=$MATCH_ID owner=$PLAYER_ID second=$SECOND_PLAYER_ID"
echo "BACKEND FULL CHAIN PASSED: API tickets authenticated by Headless Server"
echo "BACKEND API SMOKE PASSED player=$PLAYER_ID nickname=$SMOKE_NICKNAME"
