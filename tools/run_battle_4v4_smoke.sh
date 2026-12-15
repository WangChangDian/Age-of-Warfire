#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
GODOT_BIN="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
PORT="${WARFIRE_BATTLE_4V4_TEST_PORT:-17997}"
MATCH_ID="match.battle.4v4.$(date +%s)"
SECRET="warfire-network-smoke-join-ticket-secret-32-bytes"
CATALOG=$(python3 -c 'import json; print(json.load(open("game/godot/data/content_packs/core.base/manifest.json"))["root_hash"])')
TMP="${TMPDIR:-/tmp}/warfire-battle-4v4-smoke"
rm -rf "$TMP"
mkdir -p "$TMP"
CONFIG="$TMP/match.json"
python3 - "$CONFIG" "$MATCH_ID" "$CATALOG" <<'PY'
import json,sys
path,match_id,catalog=sys.argv[1:]
players=[]
for team in (1,2):
    for slot in range(1,5):
        sim=(team-1)*4+slot
        players.append({"player_id":f"9000000{sim}-0000-4000-8000-00000000000{sim}","simulation_player_id":sim,"team_id":team,"team_slot":slot,"civilization_id":"civ.warfire","spawn_id":f"spawn.warfire.team{team}.slot{slot}","controller":"HUMAN"})
with open(path,"w") as f:
    json.dump({"match_id":match_id,"map_id":"map.warfire_grand_frontier","rng_seed":20261214,"content_catalog_hash":catalog,"players":players},f,ensure_ascii=False,indent=2,sort_keys=True)
    f.write("\n")
PY
SERVER_LOG="$TMP/server.log"
: >"$SERVER_LOG"
WARFIRE_JOIN_TICKET_SECRET="$SECRET" WARFIRE_SERVER_PORT="$PORT" WARFIRE_SERVER_DURATION_SECONDS=15 WARFIRE_MATCH_CONFIG="$CONFIG" \
"$GODOT_BIN" --headless --path "$ROOT/game/godot" --script res://scripts/server/server_main.gd >"$SERVER_LOG" 2>&1 &
SERVER_PID=$!
PIDS=()
cleanup(){ for pid in "${PIDS[@]:-}" "$SERVER_PID"; do [[ -n "$pid" ]] && kill "$pid" 2>/dev/null || true; done; }
trap cleanup EXIT
for _ in $(seq 1 100); do rg -q 'WARFIRE_SERVER_READY.*players=8 humans=8' "$SERVER_LOG" && break; sleep .1; done
if ! rg -q 'WARFIRE_SERVER_READY.*players=8 humans=8' "$SERVER_LOG"; then cat "$SERVER_LOG" >&2; exit 1; fi

# Battle UI player 1.
T1=$(python3 tools/create_dev_join_ticket.py --secret "$SECRET" --match-id "$MATCH_ID" --player-id 90000001-0000-4000-8000-000000000001 --team-id 1 --content-catalog-hash "$CATALOG" --nonce battle4v4-1)
WARFIRE_JOIN_TICKET="$T1" WARFIRE_MATCH_ID="$MATCH_ID" WARFIRE_MAP_ID=map.warfire_grand_frontier WARFIRE_SERVER_HOST=127.0.0.1 WARFIRE_SERVER_PORT="$PORT" WARFIRE_NETWORK_QA=1 WARFIRE_AUTO_START=1 WARFIRE_NETWORK_TRACE=1 \
timeout 16 "$GODOT_BIN" --headless --path "$ROOT/game/godot" res://scenes/game/Battle.tscn >"$TMP/battle.log" 2>&1 &
PIDS+=($!)

# Headless seats 2..8.
for sim in $(seq 2 8); do
  team=$(( (sim-1)/4 + 1 ))
  player="9000000${sim}-0000-4000-8000-00000000000${sim}"
  ticket=$(python3 tools/create_dev_join_ticket.py --secret "$SECRET" --match-id "$MATCH_ID" --player-id "$player" --team-id "$team" --content-catalog-hash "$CATALOG" --nonce "battle4v4-$sim")
  envfile="$TMP/client-$sim.env"
  launcher="$TMP/client-$sim.sh"
  cat >"$envfile" <<EOF
WARFIRE_JOIN_TICKET='$ticket'
WARFIRE_SERVER_HOST='127.0.0.1'
WARFIRE_SERVER_PORT='$PORT'
WARFIRE_MATCH_ID='$MATCH_ID'
WARFIRE_EXPECTED_TICKET_PLAYER_ID='$player'
WARFIRE_EXPECTED_PLAYER_ID='$sim'
WARFIRE_EXPECTED_TEAM_ID='$team'
WARFIRE_FORGED_UNIT_ID='2'
WARFIRE_CLIENT_TIMEOUT_SECONDS='20'
EOF
  cat >"$launcher" <<EOF
#!/usr/bin/env bash
set -euo pipefail
set -a; source '$envfile'; set +a
exec timeout 18 '$GODOT_BIN' --headless --path '$ROOT/game/godot' --script res://tests/network_roster_client_main.gd
EOF
  chmod +x "$launcher"
  "$launcher" >"$TMP/client-$sim.log" 2>&1 &
  PIDS+=($!)
done
FAIL=0
for pid in "${PIDS[@]}"; do wait "$pid" || FAIL=$((FAIL+1)); done
wait "$SERVER_PID"; SERVER_RC=$?
trap - EXIT
if [[ "$FAIL" -ne 0 || "$SERVER_RC" -ne 0 ]]; then
  echo "BATTLE 4V4 SMOKE FAILED fail=$FAIL server=$SERVER_RC" >&2
  cat "$TMP/battle.log" >&2
  for f in "$TMP"/client-*.log; do cat "$f" >&2; done
  cat "$SERVER_LOG" >&2
  exit 1
fi
rg 'WARFIRE_NETWORK_QA_READY|WARFIRE_NETWORK_QA_PASSED' "$TMP/battle.log"
for f in "$TMP"/client-*.log; do rg 'ROSTER CLIENT PASSED' "$f"; done
rg 'WARFIRE_SERVER_MATCH_START|WARFIRE_SERVER_SHUTDOWN' "$SERVER_LOG"
echo 'BATTLE 4V4 SMOKE PASSED: Battle UI + seven headless seats'
