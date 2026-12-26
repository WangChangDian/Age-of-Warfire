#!/usr/bin/env python3
"""Verify worktree backend source matches Release and installed App payloads."""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
APP_REL = Path("apps/warfire_asset_studio")
BUNDLE_BACKEND_REL = Path(
    "Contents/Resources/was/apps/warfire_asset_studio/backend/warfire_asset_studio"
)
SOURCE_BACKEND_REL = APP_REL / "backend/warfire_asset_studio"
DEFAULT_BUNDLE = (
    APP_REL
    / "src-tauri/target/release/bundle/macos"
    / "Warfire Asset Studio.app"
)
DEFAULT_INSTALLED = Path.home() / "Applications/Warfire Asset Studio.app"
EXCLUDED_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache"}
EXCLUDED_NAMES = {".DS_Store"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_tree(root: Path) -> dict[str, dict[str, object]]:
    if not root.is_dir():
        raise FileNotFoundError("directory does not exist: %s" % root)
    entries: dict[str, dict[str, object]] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(part in EXCLUDED_DIRS for part in rel.parts):
            continue
        if path.is_symlink():
            raise ValueError("symlink is not allowed in backend source tree: %s" % path)
        if not path.is_file():
            continue
        if path.name in EXCLUDED_NAMES or path.suffix in EXCLUDED_SUFFIXES:
            continue
        entries[rel.as_posix()] = {
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
    if not entries:
        raise ValueError("backend source tree is empty: %s" % root)
    return entries


def compare_tree(
    source: dict[str, dict[str, object]], target_root: Path, target_label: str
) -> dict[str, object]:
    try:
        target = collect_tree(target_root)
    except (FileNotFoundError, ValueError) as exc:
        return {
            "label": target_label,
            "root": str(target_root),
            "error": str(exc),
            "matched": 0,
            "missing": [],
            "extra": [],
            "mismatch": [],
        }
    missing = sorted(set(source) - set(target))
    extra = sorted(set(target) - set(source))
    mismatch = []
    for rel in sorted(set(source) & set(target)):
        if source[rel] != target[rel]:
            mismatch.append(
                {
                    "path": rel,
                    "source_sha256": source[rel]["sha256"],
                    "target_sha256": target[rel]["sha256"],
                    "source_bytes": source[rel]["bytes"],
                    "target_bytes": target[rel]["bytes"],
                }
            )
    matched = len(source) - len(missing) - len(mismatch)
    return {
        "label": target_label,
        "root": str(target_root),
        "matched": matched,
        "missing": missing,
        "extra": extra,
        "mismatch": mismatch,
    }


def evaluate(repo: Path, bundle: Path, installed: Path) -> dict[str, object]:
    repo = repo.expanduser().resolve()
    bundle = bundle.expanduser().resolve()
    installed = installed.expanduser().resolve()
    source_root = repo / SOURCE_BACKEND_REL
    try:
        source = collect_tree(source_root)
    except (FileNotFoundError, ValueError) as exc:
        return {
            "ok": False,
            "source_root": str(source_root),
            "error": str(exc),
        }
    release = compare_tree(source, bundle / BUNDLE_BACKEND_REL, "release")
    installed_target = compare_tree(source, installed / BUNDLE_BACKEND_REL, "installed")
    generation = source.get("generation.py", {}).get("sha256")
    ok = all(
        not item.get("error")
        and not item["missing"]
        and not item["extra"]
        and not item["mismatch"]
        for item in (release, installed_target)
    )
    return {
        "ok": ok,
        "source_root": str(source_root),
        "files": len(source),
        "generation_sha256": generation,
        "release": release,
        "installed": installed_target,
    }


def self_test() -> int:
    with tempfile.TemporaryDirectory(prefix="was-source-sync-self-test-") as temp:
        root = Path(temp)
        repo = root / "repo"
        bundle = root / "Warfire Asset Studio.app"
        installed = root / "installed" / "Warfire Asset Studio.app"
        source = repo / SOURCE_BACKEND_REL
        source.mkdir(parents=True)
        (source / "generation.py").write_text("VALUE = 1\n", encoding="utf-8")
        (source / "nested").mkdir()
        (source / "nested" / "mod.py").write_text("OK = True\n", encoding="utf-8")
        for target in (bundle, installed):
            payload = target / BUNDLE_BACKEND_REL
            payload.mkdir(parents=True)
            (payload / "generation.py").write_bytes(
                (source / "generation.py").read_bytes()
            )
            (payload / "nested").mkdir()
            (payload / "nested" / "mod.py").write_bytes(
                (source / "nested" / "mod.py").read_bytes()
            )
        good = evaluate(repo, bundle, installed)
        assert good["ok"] is True, good
        assert good["files"] == 2, good

        (installed / BUNDLE_BACKEND_REL / "generation.py").write_text(
            "VALUE = 2\n", encoding="utf-8"
        )
        bad = evaluate(repo, bundle, installed)
        assert bad["ok"] is False, bad
        assert bad["installed"]["mismatch"][0]["path"] == "generation.py", bad

        (installed / BUNDLE_BACKEND_REL / "generation.py").write_bytes(
            (source / "generation.py").read_bytes()
        )
        (bundle / BUNDLE_BACKEND_REL / "nested" / "mod.py").unlink()
        bad = evaluate(repo, bundle, installed)
        assert bad["ok"] is False, bad
        assert bad["release"]["missing"] == ["nested/mod.py"], bad

        (bundle / BUNDLE_BACKEND_REL / "nested" / "mod.py").write_bytes(
            (source / "nested" / "mod.py").read_bytes()
        )
        (installed / BUNDLE_BACKEND_REL / "extra.py").write_text("X = 1\n", encoding="utf-8")
        bad = evaluate(repo, bundle, installed)
        assert bad["ok"] is False, bad
        assert bad["installed"]["extra"] == ["extra.py"], bad
    print("WAS_SOURCE_SYNC_SELFTEST_OK cases=4")
    return 0


def print_human(result: dict[str, object]) -> None:
    if not result.get("ok"):
        print("WAS_SOURCE_SYNC_FAILED")
        if result.get("error"):
            print("source_error=%s" % result["error"])
        for label in ("release", "installed"):
            item = result.get(label)
            if not isinstance(item, dict):
                continue
            if item.get("error"):
                print("%s_error=%s" % (label, item["error"]))
            for key in ("missing", "extra", "mismatch"):
                values = item.get(key) or []
                if values:
                    for value in values:
                        if isinstance(value, dict):
                            print(
                                "%s_mismatch=%s source=%s target=%s"
                                % (
                                    label,
                                    value["path"],
                                    value["source_sha256"],
                                    value["target_sha256"],
                                )
                            )
                        else:
                            print("%s_%s=%s" % (label, key, value))
        return
    release = result["release"]
    installed = result["installed"]
    print(
        "WAS_SOURCE_SYNC_OK files=%d release=%d/%d installed=%d/%d generation_sha256=%s"
        % (
            result["files"],
            release["matched"],
            result["files"],
            installed["matched"],
            result["files"],
            result["generation_sha256"],
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--bundle", type=Path, default=REPO / DEFAULT_BUNDLE)
    parser.add_argument("--installed", type=Path, default=DEFAULT_INSTALLED)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    result = evaluate(args.repo, args.bundle, args.installed)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print_human(result)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
