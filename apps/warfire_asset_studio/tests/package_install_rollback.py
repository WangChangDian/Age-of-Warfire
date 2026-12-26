#!/usr/bin/env python3
"""Fault-injection regression for install_app.sh staging and rollback paths.

Every case runs in a fresh temporary directory. The real install script and
codesign are used; only package_cleanup/package_verify and the external
ditto/codesign/mv invocations are wrapped to inject one failure at a time.
"""
from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
INSTALL_SCRIPT = APP_DIR / "scripts" / "install_app.sh"
PYTHON_BIN = "/usr/bin/python3"
CODESIGN = "/usr/bin/codesign"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def create_signed_app(app: Path, marker: str, bundle_id: str) -> None:
    (app / "Contents" / "MacOS").mkdir(parents=True, exist_ok=True)
    (app / "Contents" / "Resources").mkdir(parents=True, exist_ok=True)
    (app / "Contents" / "Info.plist").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>%s</string>
<key>CFBundleName</key><string>Warfire Asset Studio Test</string>
<key>CFBundleExecutable</key><string>warfire-asset-studio</string>
<key>CFBundlePackageType</key><string>APPL</string>
</dict></plist>
"""
        % bundle_id,
        encoding="utf-8",
    )
    executable = app / "Contents" / "MacOS" / "warfire-asset-studio"
    executable.write_text("#!/bin/sh\n# %s\nexit 0\n" % marker, encoding="utf-8")
    make_executable(executable)
    (app / "Contents" / "Resources" / "fixture.txt").write_text(marker + "\n", encoding="utf-8")
    subprocess.run(
        [CODESIGN, "--force", "--deep", "--sign", "-", "--timestamp=none", str(app)],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    verify_signature(app)


def verify_signature(app: Path) -> None:
    proc = subprocess.run(
        [CODESIGN, "--verify", "--deep", "--strict", "--verbose=2", str(app)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        raise AssertionError("codesign verification failed for %s: %s" % (app, proc.stdout + proc.stderr))


def signature_fingerprint(app: Path) -> str:
    proc = subprocess.run(
        [CODESIGN, "-dv", "--verbose=4", str(app)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        raise AssertionError("codesign details failed for %s: %s" % (app, proc.stdout + proc.stderr))
    lines = [line.strip() for line in (proc.stdout + proc.stderr).splitlines() if line.startswith(("CDHash=", "Identifier="))]
    return "\n".join(lines)


def snapshot_tree(root: Path) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            items.append((rel, "symlink:" + os.readlink(path)))
        elif path.is_file():
            items.append((rel, "file:%s:%d" % (sha256(path), path.stat().st_size)))
        elif path.is_dir():
            items.append((rel, "dir"))
    return items


VERIFY_STUB = """#!/usr/bin/env python3
import os
import sys
from pathlib import Path

counter = Path(os.environ["WAS_TEST_VERIFY_COUNTER"])
with counter.open("a", encoding="utf-8") as handle:
    handle.write((sys.argv[1] if len(sys.argv) > 1 else "") + "\\n")
calls = len(counter.read_text(encoding="utf-8").splitlines())
fail_at = os.environ.get("WAS_TEST_VERIFY_FAIL_AT", "")
if fail_at and calls == int(fail_at):
    sys.stderr.write("injected package_verify failure at call %d\\n" % calls)
    sys.exit(int(os.environ.get("WAS_TEST_VERIFY_CODE", "43")))
sys.exit(0)
"""


CLEANUP_STUB = """#!/usr/bin/env python3
import os
import sys
from pathlib import Path

log = os.environ.get("WAS_TEST_CLEANUP_LOG")
if log:
    with Path(log).open("a", encoding="utf-8") as handle:
        handle.write(" ".join(sys.argv[1:]) + "\\n")
sys.exit(0)
"""


SHIM = """#!/usr/bin/python3
import os
import sys
from pathlib import Path

tool = Path(sys.argv[0]).name
args = sys.argv[1:]
mode = os.environ.get("WAS_TEST_FAIL_MODE", "")
target = Path(os.environ["WAS_TEST_TARGET_APP"]).resolve()


def is_staging(value):
    path = Path(value)
    return any(part.startswith(".Warfire Asset Studio.install.") for part in path.parts)


if tool == "ditto":
    if mode == "ditto":
        sys.stderr.write("injected ditto failure\\n")
        sys.exit(41)
    os.execv("/usr/bin/ditto", ["ditto"] + args)

if tool == "codesign":
    candidate = Path(args[-1]).resolve() if args else None
    if mode == "staging-codesign" and candidate is not None and is_staging(str(candidate)):
        sys.stderr.write("injected staging codesign failure\\n")
        sys.exit(42)
    if mode == "final-codesign" and candidate == target:
        sys.stderr.write("injected final codesign failure\\n")
        sys.exit(45)
    os.execv("/usr/bin/codesign", ["codesign"] + args)

if tool == "mv":
    if mode == "rename" and len(args) >= 2 and is_staging(args[0]) and Path(args[1]).resolve() == target:
        sys.stderr.write("injected staging rename failure\\n")
        sys.exit(44)
    os.execv("/bin/mv", ["mv"] + args)

sys.stderr.write("unknown shim tool: %s\\n" % tool)
sys.exit(70)
"""


def write_workspace(root: Path) -> dict:
    app_dir = root / "repo" / "apps" / "warfire_asset_studio"
    scripts = app_dir / "scripts"
    scripts.mkdir(parents=True)
    shutil_copy = INSTALL_SCRIPT.read_bytes()
    (scripts / "install_app.sh").write_bytes(shutil_copy)
    make_executable(scripts / "install_app.sh")
    (scripts / "package_verify.py").write_text(VERIFY_STUB, encoding="utf-8")
    (scripts / "package_cleanup.py").write_text(CLEANUP_STUB, encoding="utf-8")

    shims = root / "shims"
    shims.mkdir()
    dispatcher = shims / "dispatch.py"
    dispatcher.write_text(SHIM, encoding="utf-8")
    make_executable(dispatcher)
    for name in ("ditto", "codesign", "mv"):
        link = shims / name
        os.symlink(dispatcher.name, link)

    source = app_dir / "src-tauri" / "target" / "release" / "bundle" / "macos" / "Warfire Asset Studio.app"
    target_dir = root / "Applications"
    target_dir.mkdir()
    return {
        "app_dir": app_dir,
        "script": scripts / "install_app.sh",
        "source": source,
        "target_dir": target_dir,
        "target_app": target_dir / "Warfire Asset Studio.app",
        "previous": target_dir / "Warfire Asset Studio.app.previous",
        "shims": shims,
        "verify_counter": root / "verify_calls.txt",
        "cleanup_log": root / "cleanup_calls.txt",
    }


def assert_target_has_only(target_dir: Path, expected: set) -> None:
    actual = {path.name for path in target_dir.iterdir()}
    if actual != expected:
        raise AssertionError("unexpected target entries: expected=%s actual=%s" % (sorted(expected), sorted(actual)))


def run_failure_case(case: str, fail_mode: str, verify_fail_at: int, expected_rc: int, expect_rollback_log: bool) -> str:
    with tempfile.TemporaryDirectory(prefix="was-install-rollback-%s-" % case) as temp:
        workspace = write_workspace(Path(temp))
        create_signed_app(workspace["target_app"], "old-" + case, "com.warfire.test.old")
        create_signed_app(workspace["source"], "new-" + case, "com.warfire.test.new")
        old_app = workspace["target_app"]
        before_inode = old_app.stat().st_ino
        before_files = snapshot_tree(old_app)
        before_signature = signature_fingerprint(old_app)

        env = os.environ.copy()
        env.update({
            "WAS_PACKAGE_PYTHON": PYTHON_BIN,
            "WAS_INSTALL_DITTO": str(workspace["shims"] / "ditto"),
            "WAS_INSTALL_CODESIGN": str(workspace["shims"] / "codesign"),
            "WAS_INSTALL_MV": str(workspace["shims"] / "mv"),
            "WAS_TEST_FAIL_MODE": fail_mode,
            "WAS_TEST_TARGET_APP": str(old_app),
            "WAS_TEST_VERIFY_COUNTER": str(workspace["verify_counter"]),
            "WAS_TEST_VERIFY_FAIL_AT": str(verify_fail_at) if verify_fail_at else "",
            "WAS_TEST_CLEANUP_LOG": str(workspace["cleanup_log"]),
        })
        proc = subprocess.run(
            ["/bin/bash", str(workspace["script"]), str(workspace["target_dir"]), "--no-build"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        combined = proc.stdout + proc.stderr
        if proc.returncode != expected_rc:
            raise AssertionError("%s: expected exit %d, got %d\n%s" % (case, expected_rc, proc.returncode, combined))
        if not old_app.is_dir():
            raise AssertionError("%s: old app path disappeared\n%s" % (case, combined))
        if old_app.stat().st_ino != before_inode:
            raise AssertionError("%s: old app inode changed; path was replaced instead of preserved/restored" % case)
        if snapshot_tree(old_app) != before_files:
            raise AssertionError("%s: old app file bytes changed" % case)
        if signature_fingerprint(old_app) != before_signature:
            raise AssertionError("%s: old app signature changed" % case)
        verify_signature(old_app)
        assert_target_has_only(workspace["target_dir"], {"Warfire Asset Studio.app"})
        rollback_count = combined.count("正在恢复上一版本")
        expected_count = 1 if expect_rollback_log else 0
        if rollback_count != expected_count:
            raise AssertionError("%s: expected %d rollback log lines, saw %d\n%s" % (case, expected_count, rollback_count, combined))
        return "PASS %-22s rc=%d old_bytes_sig_path=preserved staging_residue=0" % (case, proc.returncode)


def run_success_case() -> str:
    with tempfile.TemporaryDirectory(prefix="was-install-success-") as temp:
        workspace = write_workspace(Path(temp))
        create_signed_app(workspace["target_app"], "old-current", "com.warfire.test.old")
        create_signed_app(workspace["previous"], "old-previous", "com.warfire.test.previous")
        create_signed_app(workspace["source"], "new-current", "com.warfire.test.new")
        old_inode = workspace["target_app"].stat().st_ino
        old_files = snapshot_tree(workspace["target_app"])
        old_signature = signature_fingerprint(workspace["target_app"])
        new_files = snapshot_tree(workspace["source"])
        new_signature = signature_fingerprint(workspace["source"])

        env = os.environ.copy()
        env.update({
            "WAS_PACKAGE_PYTHON": PYTHON_BIN,
            "WAS_INSTALL_DITTO": str(workspace["shims"] / "ditto"),
            "WAS_INSTALL_CODESIGN": str(workspace["shims"] / "codesign"),
            "WAS_INSTALL_MV": str(workspace["shims"] / "mv"),
            "WAS_TEST_FAIL_MODE": "",
            "WAS_TEST_TARGET_APP": str(workspace["target_app"]),
            "WAS_TEST_VERIFY_COUNTER": str(workspace["verify_counter"]),
            "WAS_TEST_VERIFY_FAIL_AT": "",
            "WAS_TEST_CLEANUP_LOG": str(workspace["cleanup_log"]),
        })
        proc = subprocess.run(
            ["/bin/bash", str(workspace["script"]), str(workspace["target_dir"]), "--no-build"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        combined = proc.stdout + proc.stderr
        if proc.returncode != 0:
            raise AssertionError("success install failed rc=%d\n%s" % (proc.returncode, combined))
        if snapshot_tree(workspace["target_app"]) != new_files:
            raise AssertionError("success: installed app bytes do not match source")
        if signature_fingerprint(workspace["target_app"]) != new_signature:
            raise AssertionError("success: installed app signature does not match source")
        if snapshot_tree(workspace["previous"]) != old_files:
            raise AssertionError("success: .previous bytes do not match old app")
        if signature_fingerprint(workspace["previous"]) != old_signature:
            raise AssertionError("success: .previous signature does not match old app")
        if workspace["previous"].stat().st_ino != old_inode:
            raise AssertionError("success: old app inode was not preserved as .previous")
        verify_signature(workspace["target_app"])
        verify_signature(workspace["previous"])
        assert_target_has_only(workspace["target_dir"], {"Warfire Asset Studio.app", "Warfire Asset Studio.app.previous"})
        verify_calls = len(workspace["verify_counter"].read_text(encoding="utf-8").splitlines())
        if verify_calls != 3:
            raise AssertionError("success: expected 3 package_verify calls, got %d" % verify_calls)
        return "PASS %-22s rc=0 current=new previous=old signature=valid staging_residue=0" % "success_install"


def main() -> int:
    results = [
        run_failure_case("ditto_failure", "ditto", 0, 41, False),
        run_failure_case("staging_codesign", "staging-codesign", 0, 42, False),
        run_failure_case("staging_verify", "", 2, 43, False),
        run_failure_case("rename_failure", "rename", 0, 1, True),
        run_failure_case("final_codesign", "final-codesign", 0, 1, True),
        run_failure_case("final_verify", "", 3, 1, True),
        run_success_case(),
    ]
    for line in results:
        print(line)
    print("WAS_INSTALL_ROLLBACK_TEST_OK cases=%d" % len(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
