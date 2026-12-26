from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn

from .api import create_app
from .config import Settings, load_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Warfire Asset Studio local control API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--workspace", type=Path, default=None)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--blender", default=None)
    parser.add_argument("--godot", default=None)
    parser.add_argument("--log-level", default="warning")
    args = parser.parse_args(argv)
    if args.host not in {"127.0.0.1", "localhost"}:
        print("错误：后端仅允许绑定 127.0.0.1", file=sys.stderr)
        return 2
    settings = load_settings(
        workspace_root=args.workspace,
        db_path=args.db,
        blender_path=args.blender,
        godot_path=args.godot,
    )
    if not settings.api_token:
        print("错误：需要通过 WAS_API_TOKEN 环境变量提供本地会话令牌", file=sys.stderr)
        return 2
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", int(args.port)))
    sock.listen(128)
    sock.set_inheritable(True)
    actual_port = int(sock.getsockname()[1])
    app = create_app(settings)
    config = uvicorn.Config(app, host="127.0.0.1", port=actual_port, log_level=args.log_level, access_log=False, lifespan="on")
    server = uvicorn.Server(config)
    failure: list[BaseException] = []

    def run_server() -> None:
        try:
            server.run(sockets=[sock])
        except BaseException as exc:  # noqa: BLE001
            failure.append(exc)

    thread = threading.Thread(target=run_server, name="was-local-api", daemon=False)
    thread.start()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not server.started and thread.is_alive():
        time.sleep(0.02)
    if not server.started:
        print("错误：本地服务启动失败", file=sys.stderr)
        return 1
    print("WAS_READY " + json.dumps({"url": f"http://127.0.0.1:{actual_port}", "workspace": str(settings.workspace_root)}, separators=(",", ":")), flush=True)

    stop = threading.Event()
    parent_pid_raw = os.environ.get("WAS_PARENT_PID", "").strip()
    try:
        parent_pid = int(parent_pid_raw) if parent_pid_raw else 0
    except ValueError:
        parent_pid = 0
    if parent_pid > 1:
        def watch_parent() -> None:
            while not stop.wait(0.5):
                if os.getppid() != parent_pid:
                    stop.set()
                    server.should_exit = True
                    return
                try:
                    os.kill(parent_pid, 0)
                except OSError:
                    stop.set()
                    server.should_exit = True
                    return
        threading.Thread(target=watch_parent, name="was-parent-watch", daemon=True).start()

    def request_stop(*_args) -> None:
        stop.set()
        server.should_exit = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, request_stop)
        except Exception:  # noqa: BLE001
            pass
    try:
        while thread.is_alive():
            thread.join(timeout=0.5)
    except KeyboardInterrupt:
        request_stop()
        thread.join(timeout=5.0)
    finally:
        sock.close()
    if failure:
        print(f"错误：{failure[0]}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
