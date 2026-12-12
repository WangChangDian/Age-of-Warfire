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
