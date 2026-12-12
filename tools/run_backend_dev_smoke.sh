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

: >"$LOG_FILE"
cd "$BACKEND_DIR"
./mvnw spring-boot:run -Dspring-boot.run.profiles=dev >"$LOG_FILE" 2>&1 &
BACKEND_PID=$!

cleanup() {
  if kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi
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

echo "BACKEND API SMOKE PASSED player=$PLAYER_ID nickname=$SMOKE_NICKNAME"
