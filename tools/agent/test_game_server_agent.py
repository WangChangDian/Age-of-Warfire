#!/usr/bin/env python3
"""Lifecycle smoke for the private Game Server Agent using a fake server binary."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENT = ROOT / "tools/agent/game_server_agent.py"
TOKEN = "warfire-agent-test-token-32-bytes"
SECRET = "warfire-agent-test-secret-32-bytes"


def request(url: str, token: str | None, payload: dict | None = None) -> tuple[int, dict]:
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["X-Warfire-Agent-Token"] = token
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="GET" if payload is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode("utf-8"))


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        fake_bin = root / "fake-godot"
        fake_bin.write_text(
            "#!/bin/sh\n"
            "echo WARFIRE_SERVER_READY\n"
            "echo fake-godot-started\n"
            "trap 'exit 0' TERM INT\n"
            "while :; do sleep 1; done\n",
            encoding="utf-8",
        )
        fake_bin.chmod(0o755)
        project = root / "project"
        project.mkdir()
        port = free_port()
        log_dir = root / "logs"
        env = os.environ.copy()
        env["WARFIRE_AGENT_TOKEN"] = TOKEN
        env["WARFIRE_JOIN_TICKET_SECRET"] = SECRET
        agent = subprocess.Popen(
            [
                sys.executable, str(AGENT),
                "--port", str(port),
                "--godot-bin", str(fake_bin),
                "--project-root", str(project),
                "--log-dir", str(log_dir),
                "--port-range", f"{free_port()}-{free_port() + 10}",
                "--max-instances", "1",
            ],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            base = f"http://127.0.0.1:{port}"
            health = None
            for _ in range(50):
                try:
                    health = request(f"{base}/internal/v1/health", None)
                    if health[0] == 200:
                        break
                except OSError:
                    pass
                time.sleep(0.1)
            assert health == (200, {"status": "UP"}), health
            assert request(f"{base}/internal/v1/game-servers", "wrong", {})[0] == 401
            config = {
                "match_id": "match.agent.test",
                "map_id": "map.warfire_crossroads",
                "rng_seed": 7,
                "content_catalog_hash": "sha256:" + "a" * 64,
                "players": [
                    {"player_id": "11111111-1111-4111-8111-111111111111", "simulation_player_id": 1, "team_id": 1, "team_slot": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "controller": "HUMAN"},
                    {"player_id": "22222222-2222-4222-8222-222222222222", "simulation_player_id": 2, "team_id": 2, "team_slot": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "controller": "HUMAN"},
                ],
            }
            status, created = request(f"{base}/internal/v1/game-servers", TOKEN, config)
            assert status == 201, (status, created)
            instance_id = created["instance_id"]
            assert created["state"] in ("STARTING", "RUNNING"), created
            current = created
            for _ in range(30):
                status, current = request(f"{base}/internal/v1/game-servers/{instance_id}", TOKEN)
                if status == 200 and current["state"] == "RUNNING":
                    break
                time.sleep(0.2)
            assert status == 200 and current["state"] == "RUNNING", (status, current)
            status, stopped = request(f"{base}/internal/v1/game-servers/{instance_id}/stop", TOKEN, {})
            assert status == 200 and stopped["state"] == "STOPPED", (status, stopped)
            status, missing = request(f"{base}/internal/v1/game-servers/{instance_id}", TOKEN)
            assert status == 200 and missing["state"] == "STOPPED"
            print("GAME SERVER AGENT TESTS PASSED")
        finally:
            agent.terminate()
            try:
                output, _ = agent.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                agent.kill()
                output, _ = agent.communicate()
            print(output.strip())
            if agent.returncode not in (0, -15, 247):
                raise SystemExit(agent.returncode)


if __name__ == "__main__":
    main()
