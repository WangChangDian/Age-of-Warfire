#!/usr/bin/env python3
"""Export the Android PCK and verify all audio resources through Godot runtime loading."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "game/godot"
MANIFEST = PROJECT / "assets/audio/AUDIO_MANIFEST.json"


def find_godot() -> str:
    candidates = [
        os.environ.get("GODOT_BIN", ""),
        "/Applications/Godot.app/Contents/MacOS/Godot",
        shutil.which("godot") or "",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return candidate
    raise SystemExit("AUDIO EXPORT VERIFICATION FAILED: Godot binary not found; set GODOT_BIN")


def run_command(command: list[str], *, capture: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
        check=False,
    )


def verify_apk(apk_path: Path) -> tuple[int, int]:
    if not apk_path.is_file():
        raise RuntimeError(f"APK missing: {apk_path}")
    with zipfile.ZipFile(apk_path) as archive:
        names = set(archive.namelist())
        import_names = [name for name in names if name.startswith("assets/assets/audio/") and name.endswith(".wav.import")]
        sample_names = [name for name in names if name.startswith("assets/godot/imported/") and name.endswith(".sample")]
        if "assets/assets/audio/AUDIO_MANIFEST.json" not in names:
            raise RuntimeError("APK is missing exported AUDIO_MANIFEST.json")
        if len(import_names) != 28:
            raise RuntimeError(f"APK audio .wav.import count {len(import_names)} != 28")
        if len(sample_names) < 28:
            raise RuntimeError(f"APK imported audio sample count {len(sample_names)} < 28")
        if not any(name.endswith(".pck") or name.endswith(".sparsepck") for name in names):
            raise RuntimeError("APK is missing exported PCK/sparse PCK")
    return len(import_names), len(sample_names)


def verify_manifest_contract() -> tuple[str, int]:
    import json

    if not MANIFEST.is_file():
        raise RuntimeError(f"AUDIO EXPORT VERIFICATION FAILED: manifest missing: {MANIFEST}")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    profile = str(manifest.get("mix_profile", ""))
    if profile != "warfire_audio_mix_v3":
        raise RuntimeError(f"AUDIO EXPORT VERIFICATION FAILED: expected mix profile warfire_audio_mix_v3, got {profile!r}")
    assets = manifest.get("assets", [])
    loops = [asset for asset in assets if isinstance(asset, dict) and bool(asset.get("loop", False))]
    if len(assets) != 28 or len(loops) != 2:
        raise RuntimeError(f"AUDIO EXPORT VERIFICATION FAILED: expected 28 assets and 2 loops, got {len(assets)} and {len(loops)}")
    for loop in loops:
        if float(loop.get("duration_seconds", 0.0)) < 32.0:
            raise RuntimeError(f"AUDIO EXPORT VERIFICATION FAILED: loop shorter than 32 seconds: {loop.get('audio_asset_id', '')}")
        seam_delta = int(loop.get("loop_seam_sample_delta", -1))
        seam_limit = int(manifest.get("mix_targets", {}).get("loop_seam_max_sample_delta", 0))
        if seam_delta < 0 or seam_delta > seam_limit:
            raise RuntimeError(f"AUDIO EXPORT VERIFICATION FAILED: loop seam delta out of range: {loop.get('audio_asset_id', '')}")
    return profile, len(loops)


def main() -> int:
    profile, loop_count = verify_manifest_contract()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", action="append", default=[], help="Optional APK to inspect in addition to the PCK probe")
    args = parser.parse_args()

    godot = find_godot()
    version = subprocess.check_output([godot, "--version"], text=True).strip()
    if not version.startswith("4.8."):
        raise SystemExit(f"AUDIO EXPORT VERIFICATION FAILED: Godot 4.8 required, got {version}")

    with tempfile.TemporaryDirectory(prefix="warfire_audio_export_") as temp_dir:
        pck_path = Path(temp_dir) / "warfire_audio_export.pck"
        export = run_command(
            [godot, "--headless", "--path", str(PROJECT), "--export-pack", "Android", str(pck_path)],
            capture=True,
        )
        if export.returncode != 0 or not pck_path.is_file():
            print(export.stdout or "", file=sys.stderr)
            raise SystemExit(f"AUDIO EXPORT VERIFICATION FAILED: PCK export failed (exit={export.returncode})")
        probe = run_command(
            [godot, "--headless", "--main-pack", str(pck_path), "--script", "res://tests/audio_export_probe.gd"],
            capture=True,
        )
        print(probe.stdout or "")
        if probe.returncode != 0 or "AUDIO_EXPORT_PROBE_PASSED" not in (probe.stdout or ""):
            raise SystemExit(f"AUDIO EXPORT VERIFICATION FAILED: PCK probe failed (exit={probe.returncode})")
        pck_bytes = pck_path.stat().st_size

    for raw_apk in args.apk:
        apk_path = Path(raw_apk)
        imports, samples = verify_apk(apk_path)
        print(f"AUDIO_APK_VERIFIED path={apk_path} wav_imports={imports} sample_files={samples}")

    print(f"AUDIO EXPORT VERIFICATION PASSED pck_bytes={pck_bytes} assets=28 events=29 loops={loop_count} mix_profile={profile}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
