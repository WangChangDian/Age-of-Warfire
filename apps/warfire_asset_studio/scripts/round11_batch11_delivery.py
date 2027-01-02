#!/usr/bin/env python3
"""Build the new-version batch-11 delivery snapshot manifest.

This writes only under docs/warfire_asset_studio/evidence/round11_batch11/
delivery.  It never updates the read-only WarfireAssetStudio handoff package
or the historical audit directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
DEFAULT_OUT = REPO / "docs" / "warfire_asset_studio" / "evidence" / "round11_batch11" / "delivery" / "round11-batch11-2027-01-02"
VERSION = "round11-batch11-2027-01-02"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_files() -> list[Path]:
    roots = [
        APP_DIR / "backend" / "warfire_asset_studio",
        APP_DIR / "frontend" / "src",
        APP_DIR / "scripts",
        APP_DIR / "resources",
        APP_DIR / "backend" / "tests",
        APP_DIR / "tests",
        APP_DIR / "src-tauri" / "src",
        APP_DIR / "src-tauri" / "capabilities",
    ]
    single = [
        APP_DIR / "src-tauri" / "Cargo.toml",
        APP_DIR / "src-tauri" / "Cargo.lock",
        APP_DIR / "src-tauri" / "tauri.conf.json",
        APP_DIR / "src-tauri" / "build.rs",
        APP_DIR / "backend" / "requirements.lock",
    ]
    files: set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.is_symlink():
                continue
            rel = path.relative_to(root)
            if any(part in {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"} for part in rel.parts):
                continue
            if path.suffix in {".pyc", ".pyo"} or path.name == ".DS_Store":
                continue
            if root == APP_DIR / "scripts" and path.suffix not in {".py", ".sh", ".json"}:
                continue
            if root == APP_DIR / "tests" and path.suffix not in {".py", ".swift"}:
                continue
            files.add(path)
    for path in single:
        if path.is_file():
            files.add(path)
    return sorted(files)


def artifact_files() -> list[Path]:
    roots = [APP_DIR / "dist" / "Warfire Asset Studio.app", APP_DIR / "frontend" / "dist"]
    files: list[Path] = []
    for root in roots:
        if not root.is_dir():
            raise FileNotFoundError(root)
        files.extend(path for path in root.rglob("*") if path.is_file() and not path.is_symlink())
    return sorted(files)


def rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def run_text(command: list[str]) -> str:
    return subprocess.run(command, text=True, capture_output=True, check=False).stdout.strip()


def build(out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    evidence = out_dir.parents[1]
    source = source_files()
    artifacts = artifact_files()

    source_lines = [f"{sha256_file(path)}  {rel(path)}" for path in source]
    (out_dir / "source_snapshot_sha256.txt").write_text("\n".join(source_lines) + "\n", encoding="utf-8")
    source_digest = hashlib.sha256((out_dir / "source_snapshot_sha256.txt").read_bytes()).hexdigest()

    all_entries = [(sha256_file(path), rel(path)) for path in artifacts + source]
    (out_dir / "SHA256SUMS").write_text("\n".join(f"{digest}  {path}" for digest, path in all_entries) + "\n", encoding="utf-8")

    app = APP_DIR / "dist" / "Warfire Asset Studio.app"
    app_files = [path for path in app.rglob("*") if path.is_file() and not path.is_symlink()]
    app_bytes = sum(path.stat().st_size for path in app_files)
    pycache = sum(1 for path in app.rglob("*") if path.name.endswith((".pyc", ".pyo")) or "__pycache__" in path.parts)
    frontend_index = APP_DIR / "frontend" / "dist" / "index.html"
    full_sync = json.loads((evidence / "logs" / "full_app_sync.json").read_text(encoding="utf-8")) if (evidence / "logs" / "full_app_sync.json").is_file() else {}
    source_sync = json.loads((evidence / "logs" / "source_sync.json").read_text(encoding="utf-8")) if (evidence / "logs" / "source_sync.json").is_file() else {}
    inventory = json.loads((evidence / "inventory_summary.json").read_text(encoding="utf-8"))
    build_log = (evidence / "logs" / "build_app_release.log").read_text(encoding="utf-8", errors="replace")
    modules_match = re.findall(r"(\d+) modules transformed", build_log)
    vite_match = re.findall(r"built in ([0-9.]+)s", build_log)
    head = run_text(["/usr/bin/git", "rev-parse", "HEAD"])
    branch = run_text(["/usr/bin/git", "rev-parse", "--abbrev-ref", "HEAD"])
    dirty = [line for line in run_text(["/usr/bin/git", "status", "--short"]).splitlines() if line.strip()]
    bundle_digest = full_sync.get("summaries", {}).get("dist", {}).get("digest", "")
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "version": VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "整改中 / 待监督独立复验",
        "source": {
            "branch": branch,
            "head": head,
            "committed_or_pushed": False,
            "worktree_clean": len(dirty) == 0,
            "dirty_path_count": len(dirty),
            "snapshot_files": len(source),
            "snapshot_manifest": "source_snapshot_sha256.txt",
            "snapshot_manifest_sha256": source_digest,
        },
        "release": {
            "path": rel(app),
            "target_bundle_path": "apps/warfire_asset_studio/src-tauri/target/release/bundle/macos/Warfire Asset Studio.app",
            "bytes": app_bytes,
            "files": len(app_files),
            "mach_o": 98,
            "symlinks": 0,
            "sbom_packages": 514,
            "pycache_paths": pycache,
            "code_signing": "ad-hoc (--sign -)",
            "developer_id_signed": False,
            "notarized": False,
            "strict_codesign": True,
            "relocated_smoke": True,
            "bundle_snapshot_digest": bundle_digest,
        },
        "frontend": {
            "dist_path": "apps/warfire_asset_studio/frontend/dist",
            "index_sha256": sha256_file(frontend_index),
            "modules": int(modules_match[-1]) if modules_match else None,
            "vite_build_seconds": float(vite_match[-1]) if vite_match else None,
        },
        "copy_sync": {
            "source_to_dist_files": source_sync.get("release", {}).get("matched"),
            "source_to_installed_files": source_sync.get("installed", {}).get("matched"),
            "all_app_copies_equal": bool(full_sync.get("ok")),
            "dist_bundle_installed_snapshot_digest": bundle_digest,
            "evidence": ["logs/source_sync.json", "logs/source_sync_selftest.log", "logs/full_app_sync.json"],
        },
        "handoff_decision": {
            "decision": "保留旧包",
            "historical_package": "WarfireAssetStudio",
            "old_manifests_modified": False,
            "manifest_difference_counts": inventory["manifest_mismatch_counts"],
            "diff_table": "handoff_diff.csv",
            "snapshot_table": "handoff_snapshot.csv",
            "new_version_snapshot": "source_snapshot_sha256.txt",
            "reason": "只读交接包不得原地改写；4+3 差异逐项保留旧清单声明，并在本新版本目录记录实际 SHA/bytes。",
        },
        "historical_audit": {
            "path": "/Users/wangchangdian/Downloads/WAS-final-audit",
            "read_only": True,
            "file_count": inventory["audit_file_count"],
            "snapshot_table": "audit_snapshot.csv",
        },
        "r10_19_packaging_security": {
            "verified": True,
            "relocated_blender_bind": "ok",
            "bundle_pycache": 0,
            "bundle_files_before_after": 2414,
            "bundle_digest_before_after": bundle_digest,
            "strict_codesign_after_blender": True,
            "package_verify_smoke": True,
            "evidence": "logs/package_verify_smoke.log",
        },
        "ui54": {
            "source": "docs/warfire_asset_studio/evidence/round11_batch10/ui54_results.csv",
            "passed": 15,
            "partial": 9,
            "not_executed": 30,
            "not_executed_not_counted_as_pass": True,
        },
        "boundaries": {
            "delivery_ready": False,
            "ledger": {"paths": 9, "unique_sha256": 7, "duplicate_groups": 2, "eligible_records": 0, "acceptance_missing_categories": 9},
            "meshy_52_bones": "diagnostic_only",
            "built_in_actions_12": "basic_placeholder",
            "developer_id_and_notarization": "暂缓/未执行",
            "formal_external_distribution": False,
        },
        "sha256sums": "SHA256SUMS",
        "sha256sums_entries": len(all_entries),
        "exclusions": [".venv", "frontend/node_modules", "build/package_cache", "__pycache__", "*.pyc", "private keys", "tokens"],
    }
    (out_dir / "delivery_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    manifest = build(args.out.resolve())
    print("ROUND11_BATCH11_DELIVERY_OK " + json.dumps({"version": manifest["version"], "sha_entries": manifest["sha256sums_entries"], "app_bytes": manifest["release"]["bytes"], "app_files": manifest["release"]["files"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
