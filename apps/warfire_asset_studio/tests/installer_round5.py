#!/usr/bin/env python3
"""Round 5 installer transaction-boundary fault injection (R4-02).

Every case copies the real ``install_app.sh`` into a fresh temporary workspace
and replaces only the external binaries/steps (ditto, codesign, mv,
package_verify, package_cleanup) with logging stubs.  The tests verify:

* staging failures never stop the old service or touch the old App;
* a successful install stops the old service exactly once, after staging;
* SIGKILL at each rename/swap/rotation window is recovered on the next run;
* leftover ``.previous-new.*`` backups are restored or preserved, never lost.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from package_install_rollback import (  # noqa: E402
    INSTALL_SCRIPT,
    PYTHON_BIN,
    create_signed_app,
    make_executable,
    sha256,
    signature_fingerprint,
    snapshot_tree,
    verify_signature,
)

INSTALL_SCRIPT_OVERRIDE = os.environ.get("WAS_INSTALLER_TEST_SCRIPT", "").strip()
INSTALL_SCRIPT_PATH = Path(INSTALL_SCRIPT_OVERRIDE).resolve() if INSTALL_SCRIPT_OVERRIDE else INSTALL_SCRIPT


VERIFY_STUB = """#!/usr/bin/env python3
import json
import os
import signal
import sys
from pathlib import Path

args = sys.argv[1:]
log_path = os.environ.get("WAS_TEST_EVENT_LOG")
if log_path:
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"tool": "package_verify", "args": args}) + "\\n")
counter = Path(os.environ["WAS_TEST_VERIFY_COUNTER"])
with counter.open("a", encoding="utf-8") as handle:
    handle.write((args[0] if args else "") + "\\n")
calls = len(counter.read_text(encoding="utf-8").splitlines())

def kill_parent():
    os.kill(os.getppid(), signal.SIGKILL)
    os._exit(0)

kill_call = int(os.environ.get("WAS_TEST_KILL_VERIFY_CALL", "0") or "0")
kill_when = os.environ.get("WAS_TEST_KILL_VERIFY_WHEN", "after")
if kill_call and calls == kill_call and kill_when == "before":
    kill_parent()
fail_at = int(os.environ.get("WAS_TEST_VERIFY_FAIL_AT", "0") or "0")
if fail_at and calls == fail_at:
    sys.stderr.write("injected package_verify failure at call %d\\n" % calls)
    sys.exit(int(os.environ.get("WAS_TEST_VERIFY_CODE", "43")))
if kill_call and calls == kill_call:
    kill_parent()
sys.exit(0)
"""


CLEANUP_STUB = """#!/usr/bin/env python3
import json
import os
import sys

args = sys.argv[1:]
log_path = os.environ.get("WAS_TEST_EVENT_LOG")
if log_path:
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"tool": "package_cleanup", "args": args}) + "\\n")
fail = os.environ.get("WAS_TEST_CLEANUP_FAIL", "")
if fail and fail == " ".join(args):
    sys.stderr.write("injected package_cleanup failure\\n")
    sys.exit(int(os.environ.get("WAS_TEST_CLEANUP_CODE", "46")))
sys.exit(0)
"""


SHIM = """#!/usr/bin/python3
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

tool = Path(sys.argv[0]).name
args = sys.argv[1:]
target = Path(os.environ["WAS_TEST_TARGET_APP"]).resolve()
previous = target.parent / (target.name + ".previous")

def log():
    log_path = os.environ.get("WAS_TEST_EVENT_LOG")
    if log_path:
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"tool": tool, "args": args}) + "\\n")

def is_staging(value):
    path = Path(value)
    return any(part.startswith(".Warfire Asset Studio.install.") for part in path.parts)

def resolved(value):
    try:
        return Path(value).resolve()
    except OSError:
        return Path(value).absolute()

def kill_parent():
    os.kill(os.getppid(), signal.SIGKILL)
    os._exit(0)

def run(real, argv):
    proc = subprocess.run([real] + argv)
    return proc.returncode

log()
mode = os.environ.get("WAS_TEST_FAIL_MODE", "")

if tool == "ditto":
    if mode == "ditto":
        sys.stderr.write("injected ditto failure\\n")
        sys.exit(41)
    if os.environ.get("WAS_TEST_KILL_DITTO", "") == "before":
        kill_parent()
    code = run("/usr/bin/ditto", args)
    if os.environ.get("WAS_TEST_KILL_DITTO", "") == "after":
        kill_parent()
    sys.exit(code)

if tool == "codesign":
    candidate = resolved(args[-1]) if args else None
    if mode == "staging-codesign" and candidate is not None and is_staging(str(candidate)):
        sys.stderr.write("injected staging codesign failure\\n")
        sys.exit(42)
    if mode == "final-codesign" and candidate is not None and candidate == target:
        sys.stderr.write("injected final codesign failure\\n")
        sys.exit(45)
    kill_spec = os.environ.get("WAS_TEST_KILL_CODESIGN", "")
    staging_candidate = candidate is not None and is_staging(str(candidate))
    final_candidate = candidate is not None and candidate == target
    if kill_spec.endswith("-before") and ((kill_spec.startswith("staging-") and staging_candidate) or (kill_spec.startswith("final-") and final_candidate)):
        kill_parent()
    code = run("/usr/bin/codesign", args)
    if code != 0:
        sys.exit(code)
    if kill_spec.endswith("-after") and ((kill_spec.startswith("staging-") and staging_candidate) or (kill_spec.startswith("final-") and final_candidate)):
        kill_parent()
    sys.exit(0)

if tool == "mv":
    counter_path = Path(os.environ["WAS_TEST_MV_COUNTER"])
    current = 0
    if counter_path.exists():
        raw = counter_path.read_text(encoding="utf-8").strip()
        current = int(raw) if raw else 0
    call_number = current + 1
    counter_path.write_text(str(call_number) + "\\n", encoding="utf-8")
    if mode == "rotate-stash-fail" and len(args) >= 2 and resolved(args[0]) == previous:
        sys.stderr.write("injected previous stash failure\\n")
        sys.exit(46)
    if mode == "rotate-install-fail" and len(args) >= 2 and resolved(args[1]) == previous and Path(args[0]).name.startswith(".Warfire Asset Studio.app.previous-new."):
        sys.stderr.write("injected previous install failure\\n")
        sys.exit(47)
    kill_call = int(os.environ.get("WAS_TEST_KILL_MV_CALL", "0") or "0")
    kill_when = os.environ.get("WAS_TEST_KILL_MV_WHEN", "after")
    if kill_call == call_number and kill_when == "before":
        kill_parent()
    code = run("/bin/mv", args)
    if code != 0:
        sys.exit(code)
    if kill_call == call_number and kill_when == "after":
        kill_parent()
    sys.exit(0)

sys.stderr.write("unknown shim tool: %s\\n" % tool)
sys.exit(70)
"""


DEST_NAME = "Warfire Asset Studio.app"
PREVIOUS_NAME = "Warfire Asset Studio.app.previous"
STAGE_PREFIX = ".Warfire Asset Studio.install."
NEW_PREFIX = ".Warfire Asset Studio.app.previous-new."
OLD_PREFIX = ".Warfire Asset Studio.app.previous-old."


def is_killed(returncode: int) -> bool:
    return returncode in (-signal.SIGKILL, 128 + signal.SIGKILL)


def write_workspace(root: Path) -> dict:
    app_dir = root / "repo" / "apps" / "warfire_asset_studio"
    scripts = app_dir / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "install_app.sh").write_bytes(INSTALL_SCRIPT_PATH.read_bytes())
    make_executable(scripts / "install_app.sh")
    for name, content in (("package_verify.py", VERIFY_STUB), ("package_cleanup.py", CLEANUP_STUB)):
        path = scripts / name
        path.write_text(content, encoding="utf-8")
        make_executable(path)

    shims = root / "shims"
    shims.mkdir()
    dispatcher = shims / "dispatch.py"
    dispatcher.write_text(SHIM, encoding="utf-8")
    make_executable(dispatcher)
    for name in ("ditto", "codesign", "mv"):
        os.symlink(dispatcher.name, shims / name)

    source = app_dir / "src-tauri" / "target" / "release" / "bundle" / "macos" / DEST_NAME
    target_dir = root / "Applications"
    target_dir.mkdir()
    return {
        "root": root,
        "script": scripts / "install_app.sh",
        "source": source,
        "target_dir": target_dir,
        "target_app": target_dir / DEST_NAME,
        "previous": target_dir / PREVIOUS_NAME,
        "shims": shims,
        "event_log": root / "events.jsonl",
        "verify_counter": root / "verify_calls.txt",
        "mv_counter": root / "mv_calls.txt",
    }


def base_env(ws: dict) -> dict:
    env = os.environ.copy()
    env.update({
        "WAS_PACKAGE_PYTHON": PYTHON_BIN,
        "WAS_INSTALL_DITTO": str(ws["shims"] / "ditto"),
        "WAS_INSTALL_CODESIGN": str(ws["shims"] / "codesign"),
        "WAS_INSTALL_MV": str(ws["shims"] / "mv"),
        "WAS_TEST_WORKSPACE": str(ws["root"]),
        "WAS_TEST_SOURCE_APP": str(ws["source"]),
        "WAS_TEST_TARGET_APP": str(ws["target_app"]),
        "WAS_TEST_EVENT_LOG": str(ws["event_log"]),
        "WAS_TEST_VERIFY_COUNTER": str(ws["verify_counter"]),
        "WAS_TEST_MV_COUNTER": str(ws["mv_counter"]),
        "WAS_TEST_FAIL_MODE": "",
        "WAS_TEST_VERIFY_FAIL_AT": "",
        "WAS_TEST_VERIFY_CODE": "43",
        "WAS_TEST_KILL_VERIFY_CALL": "",
        "WAS_TEST_KILL_VERIFY_WHEN": "after",
        "WAS_TEST_KILL_MV_CALL": "",
        "WAS_TEST_KILL_MV_WHEN": "after",
        "WAS_TEST_KILL_DITTO": "",
        "WAS_TEST_KILL_CODESIGN": "",
        "WAS_TEST_CLEANUP_FAIL": "",
    })
    return env


def run_install(ws: dict, direct: bool = False, **overrides) -> subprocess.CompletedProcess:
    env = base_env(ws)
    for key, value in overrides.items():
        env[key] = "" if value is None else str(value)
    if direct:
        command = [str(ws["script"]), str(ws["target_dir"]), "--no-build"]
    else:
        command = ["/bin/bash", str(ws["script"]), str(ws["target_dir"]), "--no-build"]
    return subprocess.run(
        command,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def read_events(ws: dict) -> list:
    path = ws["event_log"]
    if not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            events.append(json.loads(line))
    return events


def verify_scope(ws: dict, event: dict) -> str:
    arg = event["args"][0] if event["args"] else ""
    path = Path(arg)
    if any(part.startswith(STAGE_PREFIX) for part in path.parts):
        return "staging"
    try:
        resolved = path.resolve()
    except OSError:
        resolved = path.absolute()
    if resolved == ws["target_app"].resolve():
        return "final"
    if resolved == ws["source"].resolve():
        return "source"
    return "other"


def codesign_scope(ws: dict, event: dict) -> str:
    arg = event["args"][-1] if event["args"] else ""
    path = Path(arg)
    if any(part.startswith(STAGE_PREFIX) for part in path.parts):
        return "staging"
    try:
        resolved = path.resolve()
    except OSError:
        resolved = path.absolute()
    if resolved == ws["target_app"].resolve():
        return "final"
    if resolved == ws["source"].resolve():
        return "source"
    return "other"


def cleanup_events(ws: dict, events: list | None = None) -> list:
    source = read_events(ws) if events is None else events
    return [event for event in source if event["tool"] == "package_cleanup"]


def stop_cleanup_indices(ws: dict, events: list) -> list:
    return [
        index
        for index, event in enumerate(events)
        if event["tool"] == "package_cleanup" and event["args"] == ["--installed"]
    ]


def target_names(ws: dict) -> set:
    return {path.name for path in ws["target_dir"].iterdir()}


def transaction_residue(ws: dict) -> list:
    return sorted(
        path.name
        for path in ws["target_dir"].iterdir()
        if path.name.startswith(STAGE_PREFIX)
        or path.name.startswith(NEW_PREFIX)
        or path.name.startswith(OLD_PREFIX)
    )


def capture_app(path: Path) -> dict:
    return {
        "inode": path.stat().st_ino,
        "files": snapshot_tree(path),
        "signature": signature_fingerprint(path),
    }


def assert_app_matches(path: Path, expected: dict, label: str) -> None:
    if not path.is_dir():
        raise AssertionError("%s missing at %s" % (label, path))
    if path.stat().st_ino != expected["inode"]:
        raise AssertionError("%s inode changed; backup was copied instead of preserved" % label)
    if snapshot_tree(path) != expected["files"]:
        raise AssertionError("%s file bytes changed" % label)
    if signature_fingerprint(path) != expected["signature"]:
        raise AssertionError("%s signature changed" % label)
    verify_signature(path)


def assert_app_content_matches(path: Path, expected: dict, label: str) -> None:
    if not path.is_dir():
        raise AssertionError("%s missing at %s" % (label, path))
    if snapshot_tree(path) != expected["files"]:
        raise AssertionError("%s file bytes changed" % label)
    if signature_fingerprint(path) != expected["signature"]:
        raise AssertionError("%s signature changed" % label)
    verify_signature(path)


def glob_names(ws: dict, prefix: str) -> list:
    return sorted(path.name for path in ws["target_dir"].iterdir() if path.name.startswith(prefix))


def assert_success(proc: subprocess.CompletedProcess, case: str) -> None:
    if proc.returncode != 0:
        raise AssertionError("%s: expected rc=0 got %d\n%s" % (case, proc.returncode, proc.stdout + proc.stderr))


def setup_upgrade(ws: dict) -> tuple:
    create_signed_app(ws["target_app"], "old-current", "com.warfire.test.old")
    create_signed_app(ws["previous"], "old-previous", "com.warfire.test.previous")
    create_signed_app(ws["source"], "new-current", "com.warfire.test.new")
    return (
        capture_app(ws["target_app"]),
        capture_app(ws["previous"]),
        capture_app(ws["source"]),
    )


def case_staging_failure_no_cleanup(case: str, fail_mode: str, verify_fail_at: str, expected_rc: int) -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-%s-" % case) as temp:
        ws = write_workspace(Path(temp))
        old, previous, _ = setup_upgrade(ws)
        proc = run_install(ws, WAS_TEST_FAIL_MODE=fail_mode, WAS_TEST_VERIFY_FAIL_AT=verify_fail_at)
        combined = proc.stdout + proc.stderr
        if proc.returncode != expected_rc:
            raise AssertionError("%s: expected rc=%d got %d\n%s" % (case, expected_rc, proc.returncode, combined))
        called = cleanup_events(ws)
        if called:
            raise AssertionError("%s: cleanup ran before staging finished: %r\n%s" % (case, called, combined))
        assert_app_matches(ws["target_app"], old, "old app")
        assert_app_matches(ws["previous"], previous, "previous backup")
        if target_names(ws) != {DEST_NAME, PREVIOUS_NAME}:
            raise AssertionError("%s: unexpected target entries %s" % (case, sorted(target_names(ws))))
        return "PASS %-38s rc=%d cleanup_calls=0 old_app_and_service=continuous" % (case, proc.returncode)


def case_success_cleanup_order_once() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-success-order-") as temp:
        ws = write_workspace(Path(temp))
        old, previous_old, new = setup_upgrade(ws)
        proc = run_install(ws, direct=True)
        assert_success(proc, "success-cleanup-order")
        events = read_events(ws)
        ditto = [i for i, e in enumerate(events) if e["tool"] == "ditto"]
        staging_codesign = [i for i, e in enumerate(events) if e["tool"] == "codesign" and codesign_scope(ws, e) == "staging"]
        staging_verify = [i for i, e in enumerate(events) if e["tool"] == "package_verify" and verify_scope(ws, e) == "staging"]
        final_codesign = [i for i, e in enumerate(events) if e["tool"] == "codesign" and codesign_scope(ws, e) == "final"]
        final_verify = [i for i, e in enumerate(events) if e["tool"] == "package_verify" and verify_scope(ws, e) == "final"]
        stop = stop_cleanup_indices(ws, events)
        verify_none = [
            i
            for i, e in enumerate(events)
            if e["tool"] == "package_cleanup" and e["args"] == ["--installed", "--verify-none"]
        ]
        if not (ditto and staging_codesign and staging_verify and final_codesign and final_verify):
            raise AssertionError("missing staged/final verification events: %r" % events)
        if len(stop) != 1:
            raise AssertionError("expected exactly one terminating cleanup call, got %d: %r" % (len(stop), events))
        if not (ditto[0] < staging_codesign[0] < staging_verify[0] < stop[0] < final_codesign[0] < final_verify[0]):
            raise AssertionError("unexpected event order: %r" % events)
        if not verify_none or verify_none[-1] < final_verify[0]:
            raise AssertionError("final verify-none cleanup missing/too early: %r" % events)
        assert_app_content_matches(ws["target_app"], new, "installed app")
        assert_app_matches(ws["previous"], old, "rotated previous")
        if target_names(ws) != {DEST_NAME, PREVIOUS_NAME}:
            raise AssertionError("unexpected target entries %s" % sorted(target_names(ws)))
        return "PASS %-38s rc=0 cleanup_stop=1 after_staging_verify=1 residue=0" % "success_cleanup_order"


def case_fresh_install_success() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-fresh-success-") as temp:
        ws = write_workspace(Path(temp))
        create_signed_app(ws["source"], "fresh-new", "com.warfire.test.new")
        new = capture_app(ws["source"])
        proc = run_install(ws)
        assert_success(proc, "fresh-success")
        events = read_events(ws)
        stop = stop_cleanup_indices(ws, events)
        if len(stop) != 1:
            raise AssertionError("fresh success expected one stop cleanup, got %d" % len(stop))
        staging_verify = [
            i
            for i, e in enumerate(events)
            if e["tool"] == "package_verify" and verify_scope(ws, e) == "staging"
        ]
        if not staging_verify or stop[0] < staging_verify[0]:
            raise AssertionError("fresh install stopped old service before staging verify: %r" % events)
        assert_app_content_matches(ws["target_app"], new, "fresh installed app")
        if ws["previous"].exists():
            raise AssertionError("fresh success unexpectedly created .previous")
        if target_names(ws) != {DEST_NAME}:
            raise AssertionError("fresh success residue: %s" % sorted(target_names(ws)))
        return "PASS %-38s rc=0 cleanup_stop=1 previous_created=0 residue=0" % "fresh_install_success"


def case_sigkill_during_staging_then_success() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-kill-staging-") as temp:
        ws = write_workspace(Path(temp))
        old, previous, new = setup_upgrade(ws)
        first = run_install(ws, WAS_TEST_KILL_DITTO="after")
        if not is_killed(first.returncode):
            raise AssertionError("expected SIGKILL during staging, got rc=%d\n%s" % (first.returncode, first.stdout + first.stderr))
        if cleanup_events(ws):
            raise AssertionError("cleanup ran before staging ditto completed: %r" % cleanup_events(ws))
        assert_app_matches(ws["target_app"], old, "old app after crash")
        assert_app_matches(ws["previous"], previous, "previous after crash")
        if not glob_names(ws, STAGE_PREFIX):
            raise AssertionError("expected recognizable staging directory after SIGKILL")

        second = run_install(ws)
        assert_success(second, "reinstall after staging kill")
        assert_app_content_matches(ws["target_app"], new, "reinstalled app")
        assert_app_matches(ws["previous"], old, "reinstalled previous")
        if target_names(ws) != {DEST_NAME, PREVIOUS_NAME}:
            raise AssertionError("residue after reinstall: %s" % sorted(target_names(ws)))
        stops = stop_cleanup_indices(ws, read_events(ws))
        if len(stops) != 1:
            raise AssertionError("successful reinstall must stop old service once total, got %d" % len(stops))
        return "PASS %-38s first_rc=%d reinstall_new=1 cleanup_stop_total=1 residue=0" % (
            "sigkill_during_staging",
            first.returncode,
        )


def case_sigkill_after_backup_rename_restore_on_failed_reinstall() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-kill-backup-") as temp:
        ws = write_workspace(Path(temp))
        old, previous, _ = setup_upgrade(ws)
        first = run_install(ws, WAS_TEST_KILL_MV_CALL=1, WAS_TEST_KILL_MV_WHEN="after")
        if not is_killed(first.returncode):
            raise AssertionError("expected SIGKILL after backup rename, got rc=%d\n%s" % (first.returncode, first.stdout + first.stderr))
        if ws["target_app"].exists():
            raise AssertionError("target app should have been renamed to backup before crash")
        backups = glob_names(ws, NEW_PREFIX)
        if len(backups) != 1:
            raise AssertionError("expected one recognizable previous-new backup, got %s" % backups)
        assert_app_matches(ws["target_dir"] / backups[0], old, "crashed backup")
        assert_app_matches(ws["previous"], previous, "older previous after crash")

        before = len(read_events(ws))
        second = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
        if second.returncode != 41:
            raise AssertionError("expected staging failure rc=41, got %d\n%s" % (second.returncode, second.stdout + second.stderr))
        if cleanup_events(ws, read_events(ws)[before:]):
            raise AssertionError("failed reinstall stopped service before staging completed")
        assert_app_matches(ws["target_app"], old, "restored old app")
        assert_app_matches(ws["previous"], previous, "older previous after recovery")
        if transaction_residue(ws):
            raise AssertionError("recovery left transaction residue: %s" % transaction_residue(ws))
        if target_names(ws) != {DEST_NAME, PREVIOUS_NAME}:
            raise AssertionError("unexpected entries after recovery: %s" % sorted(target_names(ws)))
        return "PASS %-38s backup=recognized restored_old=1 residue=0" % "sigkill_after_backup_rename"


def case_sigkill_after_place_rolls_back_unverified_new() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-kill-place-") as temp:
        ws = write_workspace(Path(temp))
        old, previous, new = setup_upgrade(ws)
        first = run_install(ws, WAS_TEST_KILL_MV_CALL=2, WAS_TEST_KILL_MV_WHEN="after")
        if not is_killed(first.returncode):
            raise AssertionError("expected SIGKILL after placing new app, got rc=%d\n%s" % (first.returncode, first.stdout + first.stderr))
        if not ws["target_app"].is_dir() or snapshot_tree(ws["target_app"]) != new["files"]:
            raise AssertionError("expected unverified new app at target before crash recovery")
        backups = glob_names(ws, NEW_PREFIX)
        if len(backups) != 1:
            raise AssertionError("expected old backup preserved, got %s" % backups)
        assert_app_matches(ws["target_dir"] / backups[0], old, "crashed old backup")

        before = len(read_events(ws))
        second = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
        if second.returncode != 41:
            raise AssertionError("expected staging failure rc=41, got %d\n%s" % (second.returncode, second.stdout + second.stderr))
        if cleanup_events(ws, read_events(ws)[before:]):
            raise AssertionError("failed reinstall stopped service before staging completed")
        assert_app_matches(ws["target_app"], old, "restored old app")
        assert_app_matches(ws["previous"], previous, "older previous after rollback")
        if transaction_residue(ws):
            raise AssertionError("recovery left transaction residue: %s" % transaction_residue(ws))
        return "PASS %-38s unverified_new=rolled_back old_restored=1 residue=0" % "sigkill_after_place"


def case_sigkill_during_final_verify_rolls_back() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-kill-verify-") as temp:
        ws = write_workspace(Path(temp))
        old, previous, _ = setup_upgrade(ws)
        first = run_install(ws, WAS_TEST_KILL_VERIFY_CALL=3, WAS_TEST_KILL_VERIFY_WHEN="after")
        if not is_killed(first.returncode):
            raise AssertionError("expected SIGKILL on final verify, got rc=%d\n%s" % (first.returncode, first.stdout + first.stderr))
        backups = glob_names(ws, NEW_PREFIX)
        if len(backups) != 1:
            raise AssertionError("expected old backup beside verified-new before crash, got %s" % backups)
        assert_app_matches(ws["target_dir"] / backups[0], old, "crashed old backup")

        before = len(read_events(ws))
        second = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
        if second.returncode != 41:
            raise AssertionError("expected staging failure rc=41, got %d\n%s" % (second.returncode, second.stdout + second.stderr))
        if cleanup_events(ws, read_events(ws)[before:]):
            raise AssertionError("failed reinstall stopped service before staging completed")
        assert_app_matches(ws["target_app"], old, "restored old app")
        assert_app_matches(ws["previous"], previous, "older previous after rollback")
        if transaction_residue(ws):
            raise AssertionError("recovery left transaction residue: %s" % transaction_residue(ws))
        return "PASS %-38s late_final_verify_kill=rolled_back old_restored=1 residue=0" % "sigkill_during_final_verify"


def case_sigkill_after_previous_stash_completes_rotation() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-kill-stash-") as temp:
        ws = write_workspace(Path(temp))
        old, previous, new = setup_upgrade(ws)
        first = run_install(ws, WAS_TEST_KILL_MV_CALL=3, WAS_TEST_KILL_MV_WHEN="after")
        if not is_killed(first.returncode):
            raise AssertionError("expected SIGKILL after previous stash, got rc=%d\n%s" % (first.returncode, first.stdout + first.stderr))
        assert_app_content_matches(ws["target_app"], new, "verified new app after crash")
        if ws["previous"].exists():
            raise AssertionError("previous should have been stashed before crash")
        new_backups = glob_names(ws, NEW_PREFIX)
        old_backups = glob_names(ws, OLD_PREFIX)
        if len(new_backups) != 1 or len(old_backups) != 1:
            raise AssertionError("expected recognizable new/old rotation backups, got %s %s" % (new_backups, old_backups))
        assert_app_matches(ws["target_dir"] / new_backups[0], old, "old current backup")
        assert_app_matches(ws["target_dir"] / old_backups[0], previous, "older previous backup")

        before = len(read_events(ws))
        second = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
        if second.returncode != 41:
            raise AssertionError("expected staging failure rc=41, got %d\n%s" % (second.returncode, second.stdout + second.stderr))
        if cleanup_events(ws, read_events(ws)[before:]):
            raise AssertionError("failed reinstall stopped service before staging completed")
        assert_app_content_matches(ws["target_app"], new, "verified new app after recovery")
        assert_app_matches(ws["previous"], old, "completed previous backup")
        if target_names(ws) != {DEST_NAME, PREVIOUS_NAME}:
            raise AssertionError("rotation recovery residue: %s" % sorted(target_names(ws)))
        return "PASS %-38s rotation=completed previous=old_unique residue=0" % "sigkill_after_previous_stash"


def case_sigkill_before_rotation_completes_rotation() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-kill-before-rotation-") as temp:
        ws = write_workspace(Path(temp))
        old, previous, new = setup_upgrade(ws)
        first = run_install(ws, WAS_TEST_KILL_MV_CALL=3, WAS_TEST_KILL_MV_WHEN="before")
        if not is_killed(first.returncode):
            raise AssertionError("expected SIGKILL before rotation stash, got rc=%d\n%s" % (first.returncode, first.stdout + first.stderr))
        assert_app_content_matches(ws["target_app"], new, "verified new app before rotation")
        assert_app_matches(ws["previous"], previous, "older previous still in place before rotation")
        new_backups = glob_names(ws, NEW_PREFIX)
        if len(new_backups) != 1:
            raise AssertionError("expected old current backup before rotation, got %s" % new_backups)
        assert_app_matches(ws["target_dir"] / new_backups[0], old, "old current backup")

        before = len(read_events(ws))
        second = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
        if second.returncode != 41:
            raise AssertionError("expected staging failure rc=41, got %d\n%s" % (second.returncode, second.stdout + second.stderr))
        if cleanup_events(ws, read_events(ws)[before:]):
            raise AssertionError("failed reinstall stopped service before staging completed")
        assert_app_content_matches(ws["target_app"], new, "verified new app after recovery")
        assert_app_matches(ws["previous"], old, "completed previous backup after recovery")
        if target_names(ws) != {DEST_NAME, PREVIOUS_NAME}:
            raise AssertionError("pre-rotation recovery residue: %s" % sorted(target_names(ws)))
        return "PASS %-38s pre_rotation_kill=completed previous=old_unique residue=0" % "sigkill_before_rotation"


def case_sigkill_after_previous_install_cleans_tail() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-kill-committed-") as temp:
        ws = write_workspace(Path(temp))
        old, previous, new = setup_upgrade(ws)
        first = run_install(ws, WAS_TEST_KILL_MV_CALL=4, WAS_TEST_KILL_MV_WHEN="after")
        if not is_killed(first.returncode):
            raise AssertionError("expected SIGKILL after previous install rename, got rc=%d\n%s" % (first.returncode, first.stdout + first.stderr))
        assert_app_content_matches(ws["target_app"], new, "new app after crash")
        assert_app_matches(ws["previous"], old, "old current at .previous after crash")
        if len(glob_names(ws, OLD_PREFIX)) != 1:
            raise AssertionError("expected older-previous stash to remain until recovery cleanup")

        before = len(read_events(ws))
        second = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
        if second.returncode != 41:
            raise AssertionError("expected staging failure rc=41, got %d\n%s" % (second.returncode, second.stdout + second.stderr))
        if cleanup_events(ws, read_events(ws)[before:]):
            raise AssertionError("failed reinstall stopped service before staging completed")
        assert_app_content_matches(ws["target_app"], new, "new app after recovery")
        assert_app_matches(ws["previous"], old, "old current preserved as .previous")
        if target_names(ws) != {DEST_NAME, PREVIOUS_NAME}:
            raise AssertionError("committed recovery residue: %s" % sorted(target_names(ws)))
        return "PASS %-38s committed_install=kept old_backup=retained residue=0" % "sigkill_after_previous_install"


def case_fresh_sigkill_after_place_removes_unverified() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-kill-fresh-") as temp:
        ws = write_workspace(Path(temp))
        create_signed_app(ws["source"], "fresh-new", "com.warfire.test.new")
        first = run_install(ws, WAS_TEST_KILL_MV_CALL=1, WAS_TEST_KILL_MV_WHEN="after")
        if not is_killed(first.returncode):
            raise AssertionError("expected SIGKILL after fresh place, got rc=%d\n%s" % (first.returncode, first.stdout + first.stderr))
        if not ws["target_app"].is_dir():
            raise AssertionError("fresh app should be placed before crash recovery")

        before = len(read_events(ws))
        second = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
        if second.returncode != 41:
            raise AssertionError("expected staging failure rc=41, got %d\n%s" % (second.returncode, second.stdout + second.stderr))
        if cleanup_events(ws, read_events(ws)[before:]):
            raise AssertionError("failed reinstall stopped service before staging completed")
        if target_names(ws):
            raise AssertionError("unverified fresh app was not removed on recovery: %s" % sorted(target_names(ws)))
        return "PASS %-38s unverified_fresh=removed target_entries=0" % "fresh_sigkill_after_place"


def case_orphan_previous_new_restored() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-orphan-restore-") as temp:
        ws = write_workspace(Path(temp))
        create_signed_app(ws["source"], "new-current", "com.warfire.test.new")
        create_signed_app(ws["previous"], "old-previous", "com.warfire.test.previous")
        orphan = ws["target_dir"] / (NEW_PREFIX + "orphan42")
        create_signed_app(orphan, "orphan-old", "com.warfire.test.orphan")
        orphan_state = capture_app(orphan)
        previous_state = capture_app(ws["previous"])

        proc = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
        if proc.returncode != 41:
            raise AssertionError("expected staging failure rc=41, got %d\n%s" % (proc.returncode, proc.stdout + proc.stderr))
        if cleanup_events(ws):
            raise AssertionError("cleanup ran during failed reinstall")
        if orphan.exists():
            raise AssertionError("orphan .previous-new backup was not recovered")
        assert_app_matches(ws["target_app"], orphan_state, "restored orphan app")
        assert_app_matches(ws["previous"], previous_state, "previous after orphan recovery")
        if target_names(ws) != {DEST_NAME, PREVIOUS_NAME}:
            raise AssertionError("unexpected entries after orphan recovery: %s" % sorted(target_names(ws)))
        return "PASS %-38s orphan_previous_new=restored_to_app residue=0" % "orphan_previous_new_restored"


def case_orphan_previous_new_promoted_to_previous() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-orphan-promote-") as temp:
        ws = write_workspace(Path(temp))
        create_signed_app(ws["target_app"], "old-current", "com.warfire.test.old")
        create_signed_app(ws["source"], "new-current", "com.warfire.test.new")
        orphan = ws["target_dir"] / (NEW_PREFIX + "orphan43")
        create_signed_app(orphan, "orphan-old", "com.warfire.test.orphan")
        old_state = capture_app(ws["target_app"])
        orphan_state = capture_app(orphan)

        proc = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
        if proc.returncode != 41:
            raise AssertionError("expected staging failure rc=41, got %d\n%s" % (proc.returncode, proc.stdout + proc.stderr))
        if cleanup_events(ws):
            raise AssertionError("cleanup ran during failed reinstall")
        assert_app_matches(ws["target_app"], old_state, "existing app")
        assert_app_matches(ws["previous"], orphan_state, "promoted orphan previous")
        if orphan.exists():
            raise AssertionError("orphan .previous-new was not moved to .previous")
        if target_names(ws) != {DEST_NAME, PREVIOUS_NAME}:
            raise AssertionError("unexpected entries after orphan promotion: %s" % sorted(target_names(ws)))
        return "PASS %-38s orphan_with_app_no_previous=promoted residue=0" % "orphan_previous_new_promoted"


def case_orphan_previous_new_preserved_when_slots_full() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-orphan-preserve-") as temp:
        ws = write_workspace(Path(temp))
        create_signed_app(ws["source"], "new-current", "com.warfire.test.new")
        create_signed_app(ws["target_app"], "old-current", "com.warfire.test.old")
        create_signed_app(ws["previous"], "old-previous", "com.warfire.test.previous")
        orphan = ws["target_dir"] / (NEW_PREFIX + "orphan44")
        create_signed_app(orphan, "orphan-old", "com.warfire.test.orphan")
        old_state = capture_app(ws["target_app"])
        previous_state = capture_app(ws["previous"])
        orphan_state = capture_app(orphan)

        proc = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
        if proc.returncode != 41:
            raise AssertionError("expected staging failure rc=41, got %d\n%s" % (proc.returncode, proc.stdout + proc.stderr))
        if cleanup_events(ws):
            raise AssertionError("cleanup ran during failed reinstall")
        assert_app_matches(ws["target_app"], old_state, "existing app")
        assert_app_matches(ws["previous"], previous_state, "existing previous")
        if not orphan.exists():
            raise AssertionError("orphan .previous-new was deleted despite .previous being occupied")
        assert_app_matches(orphan, orphan_state, "preserved orphan backup")
        return "PASS %-38s occupied_previous=preserved_recognizable_backup" % "orphan_previous_new_preserved"


def case_rotation_rename_failure_preserves_old_backup(fail_mode: str, case: str) -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-%s-" % case) as temp:
        ws = write_workspace(Path(temp))
        old, previous, new = setup_upgrade(ws)
        proc = run_install(ws, WAS_TEST_FAIL_MODE=fail_mode)
        if proc.returncode != 0:
            raise AssertionError("%s: expected install rc=0 with warning, got %d\n%s" % (case, proc.returncode, proc.stdout + proc.stderr))
        combined = proc.stdout + proc.stderr
        if "警告" not in combined:
            raise AssertionError("%s: expected preserved-backup warning\n%s" % (case, combined))
        assert_app_content_matches(ws["target_app"], new, "installed new app")
        assert_app_matches(ws["previous"], previous, "restored older previous")
        backups = glob_names(ws, NEW_PREFIX)
        if not backups:
            raise AssertionError("%s: old current backup was deleted on rotation failure" % case)
        preserved = ws["target_dir"] / backups[0]
        assert_app_matches(preserved, old, "preserved old-current backup")
        if glob_names(ws, STAGE_PREFIX) or glob_names(ws, OLD_PREFIX):
            raise AssertionError("%s: unexpected residue %s" % (case, transaction_residue(ws)))
        return "PASS %-38s rc=0 old_backup=preserved_warning=1 old_previous=restored" % case


def case_recovery_is_idempotent_across_reinstalls() -> str:
    with tempfile.TemporaryDirectory(prefix="was-r5-recovery-idempotent-") as temp:
        ws = write_workspace(Path(temp))
        old, previous, _ = setup_upgrade(ws)
        first = run_install(ws, WAS_TEST_KILL_MV_CALL=2, WAS_TEST_KILL_MV_WHEN="after")
        if not is_killed(first.returncode):
            raise AssertionError("expected SIGKILL after placing new app, got rc=%d\n%s" % (first.returncode, first.stdout + first.stderr))
        for attempt in (1, 2):
            before = len(read_events(ws))
            proc = run_install(ws, WAS_TEST_FAIL_MODE="ditto")
            if proc.returncode != 41:
                raise AssertionError("attempt %d: expected staging failure rc=41, got %d\n%s" % (attempt, proc.returncode, proc.stdout + proc.stderr))
            if cleanup_events(ws, read_events(ws)[before:]):
                raise AssertionError("attempt %d: failed reinstall stopped service before staging completed" % attempt)
            assert_app_matches(ws["target_app"], old, "restored old app attempt %d" % attempt)
            assert_app_matches(ws["previous"], previous, "older previous attempt %d" % attempt)
            if transaction_residue(ws):
                raise AssertionError("attempt %d: recovery residue %s" % (attempt, transaction_residue(ws)))
            if target_names(ws) != {DEST_NAME, PREVIOUS_NAME}:
                raise AssertionError("attempt %d: unexpected entries %s" % (attempt, sorted(target_names(ws))))
        return "PASS %-38s failed_reinstalls=2 old_restored=stable residue=0" % "recovery_idempotent"


def main() -> int:
    cases = [
        ("staging_ditto_no_cleanup", lambda: case_staging_failure_no_cleanup("staging_ditto_no_cleanup", "ditto", "", 41)),
        ("staging_codesign_no_cleanup", lambda: case_staging_failure_no_cleanup("staging_codesign_no_cleanup", "staging-codesign", "", 42)),
        ("staging_verify_no_cleanup", lambda: case_staging_failure_no_cleanup("staging_verify_no_cleanup", "", "2", 43)),
        ("success_cleanup_order_once", case_success_cleanup_order_once),
        ("fresh_install_success", case_fresh_install_success),
        ("sigkill_during_staging", case_sigkill_during_staging_then_success),
        ("sigkill_after_backup_rename", case_sigkill_after_backup_rename_restore_on_failed_reinstall),
        ("sigkill_after_place", case_sigkill_after_place_rolls_back_unverified_new),
        ("sigkill_during_final_verify", case_sigkill_during_final_verify_rolls_back),
        ("sigkill_after_previous_stash", case_sigkill_after_previous_stash_completes_rotation),
        ("sigkill_before_rotation", case_sigkill_before_rotation_completes_rotation),
        ("sigkill_after_previous_install", case_sigkill_after_previous_install_cleans_tail),
        ("fresh_sigkill_after_place", case_fresh_sigkill_after_place_removes_unverified),
        ("orphan_previous_new_restored", case_orphan_previous_new_restored),
        ("orphan_previous_new_promoted", case_orphan_previous_new_promoted_to_previous),
        ("orphan_previous_new_preserved", case_orphan_previous_new_preserved_when_slots_full),
        ("rotation_stash_failure", lambda: case_rotation_rename_failure_preserves_old_backup("rotate-stash-fail", "rotation_stash_failure")),
        ("rotation_install_failure", lambda: case_rotation_rename_failure_preserves_old_backup("rotate-install-fail", "rotation_install_failure")),
        ("recovery_idempotent", case_recovery_is_idempotent_across_reinstalls),
    ]
    failures = 0
    for name, function in cases:
        try:
            print(function())
        except Exception as exc:  # noqa: BLE001 - report every failure in one run
            failures += 1
            print("FAIL %-38s %s" % (name, exc))
    if failures:
        print("WAS_INSTALLER_ROUND5_FAILED failed=%d total=%d" % (failures, len(cases)))
        return 1
    print("WAS_INSTALLER_ROUND5_OK cases=%d" % len(cases))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
