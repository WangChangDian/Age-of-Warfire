#!/usr/bin/env bash
# Process-group helpers for LAN smoke scripts. Source this file; do not execute it directly.

start_lan_process() {
  python3 -c 'import os, sys; os.setsid(); os.execvp(sys.argv[1], sys.argv[1:])' "$@" &
  LAN_PID=$!
}

stop_lan_process() {
  local pid="${1:-}"
  [[ -n "$pid" ]] || return 0
  python3 - "$pid" <<'PY'
import os
import signal
import subprocess
import sys
import time

try:
    root_pid = int(sys.argv[1])
except ValueError:
    raise SystemExit(0)


def descendants(root: int) -> list[int]:
    try:
        output = subprocess.run(
            ["ps", "-axo", "pid=,ppid="],
            capture_output=True,
            text=True,
            check=False,
        ).stdout
    except OSError:
        return []
    children: dict[int, list[int]] = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        try:
            pid, ppid = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        children.setdefault(ppid, []).append(pid)
    result: list[int] = []
    stack = list(children.get(root, []))
    seen = set(stack)
    while stack:
        pid = stack.pop()
        result.append(pid)
        for child in children.get(pid, []):
            if child not in seen:
                seen.add(child)
                stack.append(child)
    return result


def group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def signal_group(pgid: int, sig: int, extra: list[int]) -> None:
    try:
        os.killpg(pgid, sig)
    except (ProcessLookupError, PermissionError):
        pass
    for pid in extra:
        try:
            os.kill(pid, sig)
        except (ProcessLookupError, PermissionError):
            pass


extra = [root_pid] + descendants(root_pid)
signal_group(root_pid, signal.SIGTERM, extra)
deadline = time.time() + 2.0
while time.time() < deadline and group_alive(root_pid):
    time.sleep(0.05)
if group_alive(root_pid):
    signal_group(root_pid, signal.SIGKILL, descendants(root_pid))
    deadline = time.time() + 1.0
    while time.time() < deadline and group_alive(root_pid):
        time.sleep(0.05)
PY
  wait "$pid" 2>/dev/null || true
}
