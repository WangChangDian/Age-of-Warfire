#!/usr/bin/env python3
"""Safely stop only Warfire Asset Studio Python backend processes.

Matching requires both a Python executable prefix and the exact
``-m warfire_asset_studio`` module invocation. Process commands are never
printed because legacy launches may still contain a token argument.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

PS_BIN = "/bin/ps" if Path("/bin/ps").is_file() else "/usr/bin/ps"
MODULE_RE = re.compile(r"(?:^|\s)-m\s+warfire_asset_studio(?:\.__main__)?(?:\s|$)")
MAIN_PATH_RE = re.compile(r"(?:^|\s)\S*warfire_asset_studio/__main__\.py(?:\s|$)")


def process_table() -> dict[int, dict]:
    proc = subprocess.run(
        [PS_BIN, "-ww", "-axo", "pid=,ppid=,pgid=,command="],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        raise SystemExit("ps failed: %s" % proc.stderr.strip())
    table: dict[int, dict] = {}
    for line in proc.stdout.splitlines():
        parts = line.strip().split(None, 3)
        if len(parts) != 4:
            continue
        try:
            pid, ppid, pgid = int(parts[0]), int(parts[1]), int(parts[2])
        except ValueError:
            continue
        table[pid] = {"pid": pid, "ppid": ppid, "pgid": pgid, "command": parts[3]}
    return table


def is_app_backend(command: str) -> bool:
    match = MODULE_RE.search(command) or MAIN_PATH_RE.search(command)
    if not match:
        return False
    prefix = command[: match.start()]
    # Require a real Python interpreter token before the module switch, so a
    # shell/grep/editor process merely mentioning warfire_asset_studio is ignored.
    tokens = [token for token in re.split(r"[\\s/]+", prefix.lower()) if token]
    if not any(token.startswith("python") for token in tokens):
        return False
    return True


def registry_dir() -> Path | None:
    override = os.environ.get("WARFIRE_ASSET_STUDIO_RUN_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    home = os.environ.get("HOME", "").strip()
    if not home:
        return None
    return Path(home) / "Library" / "Application Support" / "Warfire Asset Studio" / "run" / "sidecars"


def load_registry() -> dict[int, dict]:
    result: dict[int, dict] = {}
    directory = registry_dir()
    if not directory or not directory.is_dir():
        return result
    for entry in directory.glob("*.json"):
        if entry.is_symlink():
            continue
        try:
            data = json.loads(entry.read_text(encoding="utf-8"))
        except Exception:
            continue
        pid = data.get("pid")
        if isinstance(pid, int) and pid > 1:
            data["_path"] = entry
            result[pid] = data
    return result


def protected_pids(table: dict[int, dict]) -> set[int]:
    protected: set[int] = set()
    pid = os.getpid()
    while pid and pid not in protected and pid in table:
        protected.add(pid)
        pid = table[pid]["ppid"]
    protected.add(os.getpid())
    protected.add(os.getppid())
    protected.add(1)
    return protected


def select_targets(table: dict[int, dict], registry: dict[int, dict], scope: str, workspace: str | None) -> list[dict]:
    protected = protected_pids(table)
    targets: list[dict] = []
    workspace_real = str(Path(workspace).expanduser().resolve()) if workspace else None
    for pid, info in sorted(table.items()):
        if pid in protected or not is_app_backend(info["command"]):
            continue
        reg = registry.get(pid) or {}
        if scope == "workspace":
            command_match = False
            if workspace:
                command_match = workspace in info["command"]
                if workspace_real:
                    command_match = command_match or workspace_real in info["command"]
            registry_match = False
            if workspace_real and reg.get("workspace"):
                try:
                    registry_match = str(Path(reg["workspace"]).expanduser().resolve()) == workspace_real
                except OSError:
                    registry_match = False
            if not (command_match or registry_match):
                continue
        elif scope == "orphans":
            parent_pid = int(reg.get("parent_pid", 0) or 0)
            parent_missing = bool(parent_pid) and parent_pid not in table
            if info["ppid"] != 1 and not parent_missing:
                continue
        elif scope == "installed":
            # Upgrade cleanup is intentionally narrower than --all so active
            # developer/automation tests in another terminal are never killed.
            # It still removes every orphan (PPID=1), every backend executable
            # inside an installed Warfire Asset Studio.app, and backends whose
            # parent is the Tauri App executable.
            parent = table.get(info["ppid"]) or {}
            parent_cmd = parent.get("command", "")
            in_installed_bundle = "Warfire Asset Studio.app/Contents/Resources/was/" in info["command"]
            parent_is_app = (
                "Warfire Asset Studio" in parent_cmd
                and "/Contents/MacOS/warfire-asset-studio" in parent_cmd
            )
            parent_pid = int(reg.get("parent_pid", 0) or 0)
            parent_missing = bool(parent_pid) and parent_pid not in table
            if info["ppid"] != 1 and not parent_missing and not in_installed_bundle and not parent_is_app:
                continue
        item = dict(info)
        item["legacy_cli_token"] = " --token " in (" " + info["command"] + " ")
        item["registry_path"] = str(reg.get("_path")) if reg.get("_path") else ""
        targets.append(item)
    return targets


def still_same_process(target: dict) -> bool:
    table = process_table()
    current = table.get(target["pid"])
    return bool(current and is_app_backend(current["command"]))


def signal_target(target: dict, sig: int) -> str:
    pid, pgid = target["pid"], target["pgid"]
    own_group = os.getpgrp()
    if pgid == pid and pgid > 1 and pgid != own_group:
        try:
            os.killpg(pgid, sig)
            return "group"
        except ProcessLookupError:
            return "gone"
        except PermissionError:
            pass
    try:
        os.kill(pid, sig)
        return "pid"
    except ProcessLookupError:
        return "gone"


def group_alive(pgid: int) -> bool:
    if pgid <= 1 or pgid == os.getpgrp():
        return False
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def terminate_target(target: dict, timeout: float = 4.0) -> bool:
    if not still_same_process(target):
        return False
    signal_target(target, signal.SIGTERM)
    deadline = time.monotonic() + timeout
    group = target["pgid"] == target["pid"] and target["pgid"] > 1 and target["pgid"] != os.getpgrp()
    while time.monotonic() < deadline:
        alive = still_same_process(target) or (group and group_alive(target["pgid"]))
        if not alive:
            break
        time.sleep(0.1)
    if still_same_process(target) or (group and group_alive(target["pgid"])):
        signal_target(target, signal.SIGKILL)
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if not still_same_process(target) and not (group and group_alive(target["pgid"])):
                break
            time.sleep(0.1)
    reg = target.get("registry_path")
    if reg:
        try:
            Path(reg).unlink(missing_ok=True)
        except OSError:
            pass
    return not still_same_process(target)


def cleanup_stale_registry(table: dict[int, dict], registry: dict[int, dict]) -> None:
    for pid, data in registry.items():
        if pid in table and is_app_backend(table[pid]["command"]):
            continue
        path = data.get("_path")
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    scope_group = parser.add_mutually_exclusive_group()
    scope_group.add_argument("--orphans", action="store_true", help="only PPID=1 or dead-parent registered backends (default)")
    scope_group.add_argument("--all", action="store_true", help="all confirmed Warfire Asset Studio backends")
    scope_group.add_argument("--installed", action="store_true", help="orphans, installed-bundle backends, and children of the Tauri App")
    scope_group.add_argument("--workspace", help="only backends launched for the given workspace path")
    parser.add_argument("--verify-none", action="store_true", help="fail if any matching process remains; do not terminate")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    scope = "all" if args.all else "installed" if args.installed else "workspace" if args.workspace else "orphans"
    table = process_table()
    registry = load_registry()
    targets = select_targets(table, registry, scope, args.workspace)
    if args.verify_none:
        if targets:
            raise SystemExit("WAS_SIDECAR_RESIDUAL scope=%s pids=%s" % (scope, ",".join(str(t["pid"]) for t in targets)))
        print("WAS_SIDECAR_CLEANUP scope=%s found=0 terminated=0 residual=0 verify=ok" % scope)
        return 0
    if args.dry_run:
        print("WAS_SIDECAR_CLEANUP scope=%s found=%d dry_run=1 pids=%s" % (scope, len(targets), ",".join(str(t["pid"]) for t in targets)))
        return 0
    terminated = 0
    failed: list[int] = []
    for target in targets:
        if terminate_target(target):
            terminated += 1
            print("WAS_SIDECAR_TERMINATED pid=%d ppid=%d pgid=%d legacy_cli_token=%s" % (
                target["pid"], target["ppid"], target["pgid"], str(target["legacy_cli_token"]).lower()
            ))
        else:
            failed.append(target["pid"])
    # Re-scan to prove no matching process survived and to clean stale pidfiles.
    final_table = process_table()
    final_registry = load_registry()
    residual = select_targets(final_table, final_registry, scope, args.workspace)
    cleanup_stale_registry(final_table, final_registry)
    if residual or failed:
        raise SystemExit("WAS_SIDECAR_CLEANUP_FAILED scope=%s residual=%s failed=%s" % (
            scope, ",".join(str(t["pid"]) for t in residual), ",".join(str(p) for p in failed)
        ))
    print("WAS_SIDECAR_CLEANUP scope=%s found=%d terminated=%d residual=0" % (scope, len(targets), terminated))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
