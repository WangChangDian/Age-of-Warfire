#!/usr/bin/env python3
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
GODOT = os.environ.get("GODOT_BIN", "/Applications/Godot.app/Contents/MacOS/Godot")


def append_jsonl(path: Path, payload: dict) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, separators=(",", ":")) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            rows.append(value)
    return rows


def wait_for_rows(path: Path, predicate, process: subprocess.Popen, label: str, timeout: float = 10.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        for row in read_jsonl(path):
            if predicate(row):
                return row
        if process.poll() is not None:
            raise RuntimeError(f"Godot exited early while waiting for {label}: {process.returncode}")
        time.sleep(0.05)
    raise TimeoutError(f"Timed out waiting for {label}")


def run_lifecycle_policy_test(temp: Path) -> None:
    include = ROOT / "apps/mobile/uni_modules/godot-runtime/native/ios/Embedding"
    binary = temp / "lifecycle-policy-test"
    subprocess.run(
        [
            "clang",
            "-fobjc-arc",
            "-framework",
            "Foundation",
            "-I",
            str(include),
            str(ROOT / "tools/test_ios_lifecycle_policy.m"),
            str(include / "WarfireIOSLifecyclePolicy.m"),
            str(include / "WarfireIOSQaPolicy.m"),
            "-o",
            str(binary),
        ],
        check=True,
    )
    result = subprocess.run([str(binary)], check=True, text=True, capture_output=True)
    if "IOS LIFECYCLE POLICY TESTS PASSED" not in result.stdout:
        raise AssertionError("lifecycle policy success marker missing")


def main() -> int:
    manifest = json.loads((ROOT / "game/godot/data/content_packs/core.base/manifest.json").read_text(encoding="utf-8"))
    config = {
        "schemaVersion": 1,
        "matchId": "local.filebridge.one",
        "mapId": "map.warfire_crossroads",
        "contentCatalogHash": manifest["root_hash"],
        "serverHost": "",
        "serverPort": 0,
    }
    with tempfile.TemporaryDirectory(prefix="warfire-ios-filebridge-") as temp_dir:
        temp = Path(temp_dir)
        if sys.platform == "darwin":
            run_lifecycle_policy_test(temp)
        else:
            print("IOS LIFECYCLE POLICY TEST SKIPPED: non-macOS host")
        events = temp / "events.jsonl"
        controls = temp / "control.jsonl"
        commands = temp / "commands.jsonl"
        launch_file = temp / "launch.json"
        log_path = temp / "godot.log"
        for path in (events, controls, commands):
            path.write_text("", encoding="utf-8")
        launch_file.write_text(
            json.dumps(
                {"mode": "LOCAL", "configJson": json.dumps(config, separators=(",", ":")), "ticket": "ticket-one"},
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
        env = os.environ.copy()
        env.update(
            {
                "GODOT_BIN": GODOT,
                "WARFIRE_IOS_EVENT_FILE": str(events),
                "WARFIRE_IOS_CONTROL_FILE": str(controls),
                "WARFIRE_IOS_COMMAND_FILE": str(commands),
                "WARFIRE_IOS_LAUNCH_FILE": str(launch_file),
                "WARFIRE_IOS_LAUNCH_CONFIG": json.dumps(config, separators=(",", ":")),
                "WARFIRE_IOS_LAUNCH_MODE": "LOCAL",
                "WARFIRE_IOS_LAUNCH_TICKET": "ticket-one",
                "WARFIRE_CAPTURE": "1",
                "WARFIRE_RUNTIME_PROBE": "1",
                "WARFIRE_TEST_END_MATCH": "1",
            }
        )
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                [GODOT, "--headless", "--path", str(ROOT / "game/godot")],
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                text=True,
            )
            try:
                deadline = time.time() + 10.0
                while time.time() < deadline:
                    if "Warfire boot scene ready" in log_path.read_text(encoding="utf-8"):
                        break
                    if process.poll() is not None:
                        raise RuntimeError(f"Godot exited during boot: {process.returncode}")
                    time.sleep(0.05)
                else:
                    raise TimeoutError("Boot scene did not become ready")

                append_jsonl(commands, {"type": "START_MATCH", "reason": "TEST_LAUNCH"})
                wait_for_rows(
                    events,
                    lambda row: row.get("type") == "LAUNCHED"
                    and row.get("reason") == "FIRST_FRAME"
                    and row.get("matchId") == "local.filebridge.one",
                    process,
                    "first LAUNCHED event",
                )
                time.sleep(1.2)

                append_jsonl(commands, {"type": "PAUSE_MATCH", "reason": "TEST_PAUSE"})
                paused = wait_for_rows(
                    controls,
                    lambda row: row.get("type") == "PAUSED" and row.get("reason") == "TEST_PAUSE",
                    process,
                    "PAUSED acknowledgement",
                )
                paused_tick = int(paused.get("tick", 0))
                if paused_tick <= 0:
                    raise AssertionError(f"Match did not advance before pause: tick={paused_tick}")

                time.sleep(2.0)
                append_jsonl(commands, {"type": "RESUME_MATCH", "reason": "TEST_RESUME"})
                resumed = wait_for_rows(
                    controls,
                    lambda row: row.get("type") == "RESUMED" and row.get("reason") == "TEST_RESUME",
                    process,
                    "RESUMED acknowledgement",
                )
                resumed_tick = int(resumed.get("tick", 0))
                if resumed_tick > paused_tick + 2:
                    raise AssertionError(f"Tick advanced while paused: paused={paused_tick} resumed={resumed_tick}")

                time.sleep(1.2)
                append_jsonl(commands, {"type": "STOP_MATCH", "reason": "TEST_EXIT"})
                stopped = wait_for_rows(
                    controls,
                    lambda row: row.get("type") == "MATCH_STOPPED" and row.get("reason") == "TEST_EXIT",
                    process,
                    "first MATCH_STOPPED acknowledgement",
                )
                stopped_tick = int(stopped.get("tick", 0))
                if stopped_tick < resumed_tick + 10:
                    raise AssertionError(f"Tick did not resume after RESUME: resumed={resumed_tick} stopped={stopped_tick}")
                time.sleep(0.2)
                if process.poll() is not None:
                    raise AssertionError("Resident engine must remain alive after returning to Boot")

                events.write_text("", encoding="utf-8")
                controls.write_text("", encoding="utf-8")
                second_config = dict(config)
                second_config["matchId"] = "local.filebridge.two"
                second_config["mapId"] = "map.warfire_grand_frontier"
                launch_file.write_text(
                    json.dumps(
                        {
                            "mode": "LOCAL",
                            "configJson": json.dumps(second_config, separators=(",", ":")),
                            "ticket": "ticket-two",
                        },
                        separators=(",", ":"),
                    ),
                    encoding="utf-8",
                )
                append_jsonl(commands, {"type": "START_MATCH", "reason": "TEST_RELAUNCH"})
                wait_for_rows(
                    events,
                    lambda row: row.get("type") == "LAUNCHED" and row.get("matchId") == "local.filebridge.two",
                    process,
                    "relaunch LAUNCHED event with new config",
                )
                wait_for_rows(
                    events,
                    lambda row: row.get("type") == "MATCH_ENDED" and row.get("matchId") == "local.filebridge.two",
                    process,
                    "MATCH_ENDED after relaunch LAUNCHED",
                )
                ordered_types = [row.get("type") for row in read_jsonl(events)]
                if ordered_types.index("LAUNCHED") > ordered_types.index("MATCH_ENDED"):
                    raise AssertionError(f"Invalid event order: {ordered_types}")
                append_jsonl(commands, {"type": "STOP_MATCH", "reason": "TEST_EXIT_2"})
                wait_for_rows(
                    controls,
                    lambda row: row.get("type") == "MATCH_STOPPED" and row.get("reason") == "TEST_EXIT_2",
                    process,
                    "relaunch MATCH_STOPPED acknowledgement",
                )
                if process.poll() is not None:
                    raise AssertionError("Resident engine exited after second stop")
            except Exception:
                print(log_path.read_text(encoding="utf-8")[-12000:], file=sys.stderr)
                raise
            finally:
                process.terminate()
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=4)

        negative = temp / "negative"
        negative.mkdir()
        neg_events = negative / "events.jsonl"
        neg_controls = negative / "control.jsonl"
        neg_commands = negative / "commands.jsonl"
        neg_launch = negative / "launch.json"
        neg_log = negative / "godot.log"
        for path in (neg_events, neg_controls, neg_commands):
            path.write_text("", encoding="utf-8")
        neg_launch.write_text(
            json.dumps(
                {"mode": "LOCAL", "configJson": json.dumps(config, separators=(",", ":")), "ticket": "ticket-negative"},
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
        neg_env = os.environ.copy()
        neg_env.update(
            {
                "WARFIRE_IOS_EVENT_FILE": str(neg_events),
                "WARFIRE_IOS_CONTROL_FILE": str(neg_controls),
                "WARFIRE_IOS_COMMAND_FILE": str(neg_commands),
                "WARFIRE_IOS_LAUNCH_FILE": str(neg_launch),
                "WARFIRE_AUTO_START": "1",
                "WARFIRE_TEST_SKIP_LAUNCHED": "1",
                "WARFIRE_TEST_SKIP_STOP_ACK": "1",
            }
        )
        with neg_log.open("w", encoding="utf-8") as neg_log_handle:
            neg_process = subprocess.Popen(
                [GODOT, "--headless", "--path", str(ROOT / "game/godot")],
                env=neg_env,
                stdout=neg_log_handle,
                stderr=subprocess.STDOUT,
                text=True,
            )
            try:
                deadline = time.time() + 10.0
                while time.time() < deadline and "Warfire boot scene ready" not in neg_log.read_text(encoding="utf-8"):
                    if neg_process.poll() is not None:
                        raise RuntimeError("Godot exited during negative boot")
                    time.sleep(0.05)
                append_jsonl(neg_commands, {"type": "START_MATCH", "reason": "TEST_MISSING_SIGNALS"})
                time.sleep(1.0)
                if any(row.get("type") == "LAUNCHED" for row in read_jsonl(neg_events)):
                    raise AssertionError("WARFIRE_TEST_SKIP_LAUNCHED did not suppress LAUNCHED")
                append_jsonl(neg_commands, {"type": "STOP_MATCH", "reason": "TEST_MISSING_ACK"})
                time.sleep(1.0)
                if any(row.get("type") == "MATCH_STOPPED" for row in read_jsonl(neg_controls)):
                    raise AssertionError("WARFIRE_TEST_SKIP_STOP_ACK did not suppress MATCH_STOPPED")
                if neg_process.poll() is not None:
                    raise AssertionError("Resident engine exited during timeout-signal probe")
                if neg_log.read_text(encoding="utf-8").count("Warfire boot scene ready") < 2:
                    raise AssertionError("STOP_MATCH without acknowledgement did not return to Boot")
                append_jsonl(neg_commands, {"type": "PAUSE_MATCH", "reason": "TEST_RETRY_PAUSE"})
                wait_for_rows(
                    neg_controls,
                    lambda row: row.get("type") == "PAUSED" and row.get("reason") == "TEST_RETRY_PAUSE",
                    neg_process,
                    "retry PAUSE acknowledgement",
                )
                time.sleep(0.2)
                append_jsonl(neg_commands, {"type": "STOP_MATCH", "reason": "TEST_RETRY_EXIT"})
                wait_for_rows(
                    neg_controls,
                    lambda row: row.get("type") == "MATCH_STOPPED" and row.get("reason") == "TEST_RETRY_EXIT",
                    neg_process,
                    "retry MATCH_STOPPED acknowledgement",
                )
                if neg_process.poll() is not None:
                    raise AssertionError("Resident engine exited during safe retry")
                if neg_log.read_text(encoding="utf-8").count("Warfire boot scene ready") < 2:
                    raise AssertionError("Safe retry unexpectedly created another match scene")
            except Exception:
                print(neg_log.read_text(encoding="utf-8")[-12000:], file=sys.stderr)
                raise
            finally:
                neg_process.terminate()
                try:
                    neg_process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    neg_process.kill()
                    neg_process.wait(timeout=4)
    print("IOS RUNTIME FILE BRIDGE TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
