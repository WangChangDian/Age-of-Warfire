#!/usr/bin/env python3
"""Private Warfire Game Server Agent.

The control plane asks this service to start one isolated Godot Headless
process. The agent never executes arbitrary commands: the executable, project,
port range, match schema, and process arguments are fixed/allowed here.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

MATCH_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
MAX_BODY_BYTES = 1024 * 1024
INSTANCE_ID_RE = re.compile(r"^[0-9a-f-]{36}$")


class AgentError(Exception):
    def __init__(self, status: int, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.status = status
        self.code = code
        self.message = message or code


def validate_match_config(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise AgentError(400, "MATCH_CONFIG_INVALID", "request body must be an object")
    match_id = str(data.get("match_id", ""))
    map_id = str(data.get("map_id", ""))
    catalog_hash = str(data.get("content_catalog_hash", ""))
    players = data.get("players")
    if not MATCH_ID_RE.fullmatch(match_id):
        raise AgentError(400, "MATCH_ID_INVALID")
    if not ID_RE.fullmatch(map_id):
        raise AgentError(400, "MAP_ID_INVALID")
    if not HASH_RE.fullmatch(catalog_hash):
        raise AgentError(400, "CATALOG_HASH_INVALID")
    if not isinstance(players, list) or not 1 <= len(players) <= 8:
        raise AgentError(400, "PLAYER_COUNT_INVALID")
    simulation_ids: set[int] = set()
    team_slots: set[tuple[int, int]] = set()
    human_ids: set[str] = set()
    normalized_players: list[dict[str, Any]] = []
    for index, value in enumerate(players):
        if not isinstance(value, dict):
            raise AgentError(400, "PLAYER_INVALID", f"players[{index}] must be an object")
        try:
            simulation_id = int(value.get("simulation_player_id", 0))
            team_id = int(value.get("team_id", 0))
            team_slot = int(value.get("team_slot", 0))
        except (TypeError, ValueError):
            raise AgentError(400, "PLAYER_INVALID", f"players[{index}] has non-numeric assignment")
        controller = str(value.get("controller", "HUMAN"))
        civilization_id = str(value.get("civilization_id", "civ.warfire"))
        spawn_id = str(value.get("spawn_id", ""))
        player_id = str(value.get("player_id", ""))
        if simulation_id <= 0 or simulation_id in simulation_ids:
            raise AgentError(400, "PLAYER_ID_INVALID")
        if team_id not in (1, 2) or team_slot < 1 or team_slot > 4:
            raise AgentError(400, "TEAM_ASSIGNMENT_INVALID")
        if (team_id, team_slot) in team_slots:
            raise AgentError(400, "TEAM_SLOT_DUPLICATE")
        if controller not in ("HUMAN", "AI"):
            raise AgentError(400, "CONTROLLER_INVALID")
        if controller == "HUMAN" and (not player_id or player_id in human_ids):
            raise AgentError(400, "HUMAN_PLAYER_ID_INVALID")
        if not ID_RE.fullmatch(civilization_id):
            raise AgentError(400, "CIVILIZATION_ID_INVALID")
        if not ID_RE.fullmatch(spawn_id):
            raise AgentError(400, "SPAWN_ID_INVALID")
        simulation_ids.add(simulation_id)
        team_slots.add((team_id, team_slot))
        if controller == "HUMAN":
            human_ids.add(player_id)
        normalized_players.append({
            "player_id": player_id,
            "simulation_player_id": simulation_id,
            "team_id": team_id,
            "team_slot": team_slot,
            "civilization_id": civilization_id,
            "spawn_id": spawn_id,
            "controller": controller,
        })
    if not human_ids:
        raise AgentError(400, "HUMAN_PLAYER_REQUIRED")
    callback_url = str(data.get("result_callback_url", ""))
    callback_token = str(data.get("result_callback_token", ""))
    if callback_url:
        parsed = urlparse(callback_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise AgentError(400, "RESULT_CALLBACK_URL_INVALID")
        if len(callback_token) < 24:
            raise AgentError(400, "RESULT_CALLBACK_TOKEN_INVALID")
    return {
        "match_id": match_id,
        "map_id": map_id,
        "rng_seed": int(data.get("rng_seed", 1)),
        "content_catalog_hash": catalog_hash,
        "players": normalized_players,
        "protocol_version": int(data.get("protocol_version", 1)),
        "tick_rate": int(data.get("tick_rate", 20)),
        "result_callback_url": callback_url,
        "result_callback_token": callback_token,
    }


class AgentState:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.lock = threading.Lock()
        self.instances: dict[str, dict[str, Any]] = {}
        self.log_dir = Path(args.log_dir).resolve()
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.project_root = Path(args.project_root).resolve()
        self.godot_bin = Path(args.godot_bin).resolve()
        if not self.project_root.is_dir():
            raise ValueError(f"project root is not a directory: {self.project_root}")
        if not self.godot_bin.is_file() or not os.access(self.godot_bin, os.X_OK):
            raise ValueError(f"Godot executable is not executable: {self.godot_bin}")
        self.port_start, self.port_end = _parse_port_range(args.port_range)

    def allocate(self, data: Any) -> dict[str, Any]:
        config = validate_match_config(data)
        with self.lock:
            active = sum(1 for item in self.instances.values() if item["state"] in ("STARTING", "RUNNING"))
            if active >= self.args.max_instances:
                raise AgentError(503, "AGENT_CAPACITY_EXHAUSTED")
            port = self._allocate_port()
            instance_id = str(uuid.uuid4())
            instance_dir = self.log_dir / instance_id
            instance_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
            config_path = instance_dir / "match.json"
            config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            config_path.chmod(0o600)
            log_path = instance_dir / "godot.log"
            log_handle = log_path.open("wb")
            env = os.environ.copy()
            env.update({
                "WARFIRE_MATCH_CONFIG": str(config_path),
                "WARFIRE_SERVER_BIND_IP": self.args.bind_ip,
                "WARFIRE_SERVER_PORT": str(port),
                "WARFIRE_SERVER_DURATION_SECONDS": str(self.args.duration_seconds),
                "WARFIRE_JOIN_TICKET_SECRET": os.environ[self.args.secret_env],
            })
            command = [
                str(self.godot_bin),
                "--headless",
                "--path",
                str(self.project_root),
                "--script",
                "res://scripts/server/server_main.gd",
            ]
            try:
                process = subprocess.Popen(
                    command,
                    cwd=self.project_root,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            finally:
                log_handle.close()
            record: dict[str, Any] = {
                "instance_id": instance_id,
                "match_id": config["match_id"],
                "state": "STARTING",
                "host": self.args.advertise_host,
                "port": port,
                "process_id": process.pid,
                "log_path": str(log_path),
                "config_path": str(config_path),
                "started_at": time.time(),
                "exit_code": None,
                "process": process,
            }
            self.instances[instance_id] = record
            threading.Thread(target=self._monitor, args=(instance_id,), daemon=True).start()
        deadline = time.monotonic() + self.args.ready_timeout_seconds
        while time.monotonic() < deadline:
            with self.lock:
                current = self.instances.get(instance_id)
                if current is None:
                    raise AgentError(500, "INSTANCE_LOST")
                state = str(current["state"])
                exit_code = current.get("exit_code")
            if state == "RUNNING":
                return self._public(current)
            if state == "EXITED":
                raise AgentError(502, "GAME_SERVER_EXITED", f"Godot exited with code {exit_code}")
            time.sleep(0.1)
        self.stop(instance_id)
        raise AgentError(504, "GAME_SERVER_START_TIMEOUT")

    def status(self, instance_id: str) -> dict[str, Any]:
        with self.lock:
            record = self.instances.get(instance_id)
            if record is None:
                raise AgentError(404, "INSTANCE_NOT_FOUND")
            return self._public(record)

    def stop(self, instance_id: str) -> dict[str, Any]:
        with self.lock:
            record = self.instances.get(instance_id)
            if record is None:
                raise AgentError(404, "INSTANCE_NOT_FOUND")
            process: subprocess.Popen[Any] = record["process"]
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait(timeout=5)
            record["state"] = "STOPPED"
            record["exit_code"] = process.returncode
            return self._public(record)

    def stop_all(self) -> None:
        with self.lock:
            ids = list(self.instances)
        for instance_id in ids:
            try:
                self.stop(instance_id)
            except Exception:
                pass

    def _monitor(self, instance_id: str) -> None:
        while True:
            with self.lock:
                record = self.instances.get(instance_id)
                if record is None:
                    return
                process: subprocess.Popen[Any] = record["process"]
                return_code = process.poll()
                if return_code is not None:
                    if record["state"] not in ("STOPPED", "EXITED"):
                        record["state"] = "EXITED"
                        record["exit_code"] = return_code
                    return
                if record["state"] == "STARTING":
                    heartbeat = record["log_path"]
                    try:
                        if "WARFIRE_SERVER_READY" in Path(heartbeat).read_text(encoding="utf-8", errors="replace"):
                            record["state"] = "RUNNING"
                    except OSError:
                        pass
            time.sleep(0.2)

    def _public(self, record: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in record.items() if key not in ("process", "config_path")}

    def _allocate_port(self) -> int:
        for port in range(self.port_start, self.port_end + 1):
            if any(item["port"] == port and item["state"] in ("STARTING", "RUNNING") for item in self.instances.values()):
                continue
            # Bind-check the port. The small close/bind race is bounded by the
            # agent lock and retained by the Godot process startup check.
            with __import__("socket").socket(__import__("socket").AF_INET, __import__("socket").SOCK_DGRAM) as probe:
                try:
                    probe.bind((self.args.bind_ip if self.args.bind_ip != "0.0.0.0" else "", port))
                except OSError:
                    continue
            return port
        raise AgentError(503, "PORT_RANGE_EXHAUSTED")


def _parse_port_range(value: str) -> tuple[int, int]:
    try:
        start, end = (int(part) for part in value.split("-", 1))
    except (ValueError, TypeError):
        raise argparse.ArgumentTypeError("port range must be START-END")
    if not (1 <= start <= end <= 65535):
        raise argparse.ArgumentTypeError("port range must be within 1..65535")
    return start, end


class Handler(BaseHTTPRequestHandler):
    server_version = "WarfireGameServerAgent/0.1"

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/internal/v1/health":
            self._json(200, {"status": "UP"})
            return
        prefix = "/internal/v1/game-servers/"
        if path.startswith(prefix) and path.count("/") == 4:
            if not self._authorized():
                return
            instance_id = path[len(prefix):]
            if not INSTANCE_ID_RE.fullmatch(instance_id):
                self._error(400, "INSTANCE_ID_INVALID")
                return
            try:
                self._json(200, self.server.agent.status(instance_id))  # type: ignore[attr-defined]
            except AgentError as exc:
                self._error(exc.status, exc.code, exc.message)
            return
        self._error(404, "NOT_FOUND")

    def do_POST(self) -> None:
        if not self._authorized():
            return
        path = urlparse(self.path).path
        if path == "/internal/v1/game-servers":
            try:
                payload = self._body()
                self._json(201, self.server.agent.allocate(payload))  # type: ignore[attr-defined]
            except AgentError as exc:
                self._error(exc.status, exc.code, exc.message)
            except Exception:
                self._error(500, "AGENT_INTERNAL_ERROR")
            return
        prefix = "/internal/v1/game-servers/"
        if path.startswith(prefix) and path.endswith("/stop"):
            instance_id = path[len(prefix):-len("/stop")]
            if not INSTANCE_ID_RE.fullmatch(instance_id):
                self._error(400, "INSTANCE_ID_INVALID")
                return
            try:
                self._json(200, self.server.agent.stop(instance_id))  # type: ignore[attr-defined]
            except AgentError as exc:
                self._error(exc.status, exc.code, exc.message)
            return
        self._error(404, "NOT_FOUND")

    def _authorized(self) -> bool:
        expected = self.server.agent.args.token  # type: ignore[attr-defined]
        supplied = self.headers.get("X-Warfire-Agent-Token", "")
        if not expected or supplied != expected:
            self._error(401, "AGENT_UNAUTHORIZED")
            return False
        return True

    def _body(self) -> Any:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise AgentError(400, "BODY_LENGTH_INVALID")
        if length <= 0 or length > MAX_BODY_BYTES:
            raise AgentError(400, "BODY_LENGTH_INVALID")
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise AgentError(400, "JSON_INVALID")

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _error(self, status: int, code: str, message: str = "") -> None:
        self._json(status, {"error": code, "message": message})

    def log_message(self, format: str, *args: Any) -> None:
        print("AGENT_HTTP %s %s" % (self.command, self.path), flush=True)


class AgentServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], agent: AgentState) -> None:
        super().__init__(address, Handler)
        self.agent = agent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18100)
    parser.add_argument("--advertise-host", default="127.0.0.1")
    parser.add_argument("--bind-ip", default="0.0.0.0")
    parser.add_argument("--port-range", default="18000-18099")
    parser.add_argument("--max-instances", type=int, default=4)
    parser.add_argument("--duration-seconds", type=float, default=0.0)
    parser.add_argument("--ready-timeout-seconds", type=float, default=10.0)
    parser.add_argument("--godot-bin", required=True)
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--log-dir", default="/tmp/warfire-game-server-agent")
    parser.add_argument("--secret-env", default="WARFIRE_JOIN_TICKET_SECRET")
    parser.add_argument("--token-env", default="WARFIRE_AGENT_TOKEN")
    args = parser.parse_args()
    args.token = os.environ.get(args.token_env, "")
    if len(args.token) < 24:
        raise SystemExit(f"{args.token_env} must contain at least 24 characters")
    if args.secret_env not in os.environ or len(os.environ[args.secret_env]) < 24:
        raise SystemExit(f"{args.secret_env} must contain at least 24 characters")
    agent = AgentState(args)
    server = AgentServer((args.host, args.port), agent)

    def handle_signal(*_args: Any) -> None:
        agent.stop_all()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    print(f"WARFIRE_AGENT_READY host={args.host} port={args.port} range={args.port_range}", flush=True)
    try:
        server.serve_forever()
    finally:
        agent.stop_all()
        server.server_close()


if __name__ == "__main__":
    main()
