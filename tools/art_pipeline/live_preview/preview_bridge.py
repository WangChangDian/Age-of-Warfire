#!/usr/bin/env python3
"""DUAL-MCP-01 Live Preview Bridge: atomic versioned snapshot publisher + validator.

Production side (Blender CLI): call ``publish_snapshot(...)`` after building a scene.
GUI side (Blender GUI listener): poll ``list_manifests`` + ``validate_manifest``.

Guarantees:
  * snapshots are written to a temp file and atomically renamed (never half-visible under the final name);
  * the manifest is written atomically only after the .blend file is in place and hashed;
  * the authoritative source scene is never overwritten (``save_as_mainfile(copy=True)``);
  * manifests carry monotonically increasing integer versions + SHA-256 + byte size;
  * old snapshots are pruned to keep only the newest ``keep`` entries.

This module imports ``bpy`` lazily so the pure-Python helpers can be used/tested
by the system Python (``preview_bridge.py selftest``).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "dual-mcp-preview-snapshot-v1"
MANIFEST_RE = re.compile(r"^v(\d{4,})\.json$")
BLEND_RE = re.compile(r"^v(\d{4,})\.blend$")
DEFAULT_KEEP = 4


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def atomic_write_json(path: Path, obj: Any) -> None:
    atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def list_manifests(inbox: Path) -> list[tuple[int, Path]]:
    inbox = Path(inbox)
    out: list[tuple[int, Path]] = []
    if not inbox.is_dir():
        return out
    for p in inbox.iterdir():
        if not p.is_file():
            continue
        m = MANIFEST_RE.match(p.name)
        if not m:
            continue
        out.append((int(m.group(1)), p))
    return sorted(out, key=lambda item: item[0])


def validate_manifest(inbox: Path, manifest_path: Path) -> tuple[bool, dict | None, str]:
    """Validate a manifest and its referenced snapshot file. Returns (ok, manifest, reason)."""
    inbox = Path(inbox)
    manifest_path = Path(manifest_path)
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:  # malformed / half-written JSON
        return False, None, f"manifest_json_error:{type(exc).__name__}"
    if not isinstance(data, dict):
        return False, None, "manifest_not_object"
    if data.get("schema_version") != SCHEMA_VERSION:
        return False, data, f"schema_mismatch:{data.get('schema_version')}"
    ver = data.get("version")
    if not isinstance(ver, int) or ver <= 0:
        return False, data, "bad_version"
    m = MANIFEST_RE.match(manifest_path.name)
    if not m or int(m.group(1)) != ver:
        return False, data, "manifest_name_version_mismatch"
    fname = data.get("file")
    if not isinstance(fname, str) or not BLEND_RE.match(fname) or int(BLEND_RE.match(fname).group(1)) != ver:
        return False, data, f"bad_file_field:{fname!r}"
    blend = inbox / fname
    if not blend.is_file():
        return False, data, "blend_missing"
    actual_bytes = blend.stat().st_size
    if actual_bytes <= 0:
        return False, data, "blend_empty"
    if data.get("bytes") != actual_bytes:
        return False, data, f"bytes_mismatch:{actual_bytes}"
    actual_sha = sha256_file(blend)
    if data.get("sha256") != actual_sha:
        return False, data, "sha256_mismatch"
    return True, data, "ok"


def prune_snapshots(inbox: Path, keep: int = DEFAULT_KEEP) -> list[str]:
    """Remove all but the newest ``keep`` manifests and their .blend files."""
    keep = max(1, int(keep))
    entries = list_manifests(inbox)
    removed: list[str] = []
    for ver, mpath in entries[:-keep]:
        for p in (mpath, inbox / f"v{ver:04d}.blend"):
            if p.is_file():
                try:
                    p.unlink()
                    removed.append(p.name)
                except OSError:
                    pass
    # orphan .blend files without a manifest are also removed when pruning
    keep_versions = {v for v, _ in entries[-keep:]}
    for p in Path(inbox).iterdir():
        m = BLEND_RE.match(p.name)
        if m and p.is_file() and int(m.group(1)) not in keep_versions:
            try:
                p.unlink()
                removed.append(p.name)
            except OSError:
                pass
    return removed


def publish_snapshot(
    scene,
    inbox_dir: str | Path,
    *,
    label: str,
    source_commit: str = "",
    source_script: str = "",
    keep: int = DEFAULT_KEEP,
    extra: dict | None = None,
    version: int | None = None,
) -> dict:
    """Save the given Blender scene as the next immutable preview snapshot.

    Must be called from inside Blender (any mode). ``copy=True`` leaves the
    authoring scene's filepath untouched so the authoritative source .blend is
    never overwritten by the preview bridge.
    """
    import bpy  # lazy import: pure-python helpers work outside Blender

    inbox = Path(inbox_dir)
    inbox.mkdir(parents=True, exist_ok=True)
    existing = [v for v, _ in list_manifests(inbox)]
    ver = int(version) if version is not None else (max(existing) + 1 if existing else 1)
    tmp_blend = inbox / f".v{ver:04d}.{os.getpid()}.{time.time_ns()}.tmp.blend"
    t0 = time.time()
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp_blend), check_existing=False, copy=True)
    save_s = time.time() - t0
    if not tmp_blend.is_file() or tmp_blend.stat().st_size == 0:
        raise RuntimeError(f"snapshot save failed: {tmp_blend}")
    size = tmp_blend.stat().st_size
    digest = sha256_file(tmp_blend)
    final_blend = inbox / f"v{ver:04d}.blend"
    os.replace(tmp_blend, final_blend)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "version": ver,
        "file": final_blend.name,
        "bytes": size,
        "sha256": digest,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "created_epoch": round(time.time(), 3),
        "label": label,
        "source_commit": source_commit,
        "source_script": source_script,
        "save_copy_seconds": round(save_s, 3),
        "keep": int(keep),
    }
    if extra:
        manifest["extra"] = extra
    atomic_write_json(inbox / f"v{ver:04d}.json", manifest)
    manifest["pruned"] = prune_snapshots(inbox, keep)
    # rewrite manifest with pruned list for traceability (still atomic)
    atomic_write_json(inbox / f"v{ver:04d}.json", manifest)
    return manifest


# ----------------------------------------------------------------------------
# Pure-python selftest (no Blender required)
# ----------------------------------------------------------------------------
def _selftest(workdir: Path) -> int:
    inbox = workdir / "selftest_inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    # create valid snapshots 1..6, each 16 bytes, with matching manifests
    for v in range(1, 7):
        blend = inbox / f"v{v:04d}.blend"
        blend.write_bytes(f"fake-blend-{v:04d}".encode())
        man = {
            "schema_version": SCHEMA_VERSION,
            "version": v,
            "file": blend.name,
            "bytes": blend.stat().st_size,
            "sha256": sha256_file(blend),
            "label": f"selftest-v{v}",
        }
        atomic_write_json(inbox / f"v{v:04d}.json", man)
    ok, man, reason = validate_manifest(inbox, inbox / "v0003.json")
    if not (ok and man and reason == "ok"):
        errors.append(f"valid manifest rejected: {reason}")
    # mismatch sha
    m = json.loads((inbox / "v0004.json").read_text())
    m["sha256"] = "0" * 64
    (inbox / "v0004.json").write_text(json.dumps(m))
    ok, _, reason = validate_manifest(inbox, inbox / "v0004.json")
    if ok or reason != "sha256_mismatch":
        errors.append(f"bad sha not rejected: ok={ok} reason={reason}")
    # half written blend (size 3 but manifest says original size)
    (inbox / "v0005.blend").write_bytes(b"abc")
    ok, _, reason = validate_manifest(inbox, inbox / "v0005.json")
    if ok or not reason.startswith("bytes_mismatch"):
        errors.append(f"truncated blend not rejected: ok={ok} reason={reason}")
    # malformed manifest json
    (inbox / "v0006.json").write_text("{not json")
    ok, _, reason = validate_manifest(inbox, inbox / "v0006.json")
    if ok or not reason.startswith("manifest_json_error"):
        errors.append(f"malformed manifest not rejected: {reason}")
    # prune to 4 -> v1/v2 removed, v3..v6 manifests remain
    removed = prune_snapshots(inbox, 4)
    remaining = [v for v, _ in list_manifests(inbox)]
    if remaining != [3, 4, 5, 6] or "v0001.blend" not in removed:
        errors.append(f"prune wrong: remaining={remaining} removed={removed}")
    if errors:
        print("PREVIEW_BRIDGE_SELFTEST_FAILED", errors, file=sys.stderr)
        return 1
    print("PREVIEW_BRIDGE_SELFTEST_OK checks=valid_manifest+sha_mismatch+truncated_blend+bad_json+prune")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Warfire live preview bridge utilities")
    sub = parser.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("selftest", help="pure-python manifest validation / pruning selftest")
    st.add_argument("--workdir", type=Path, default=None)
    ls = sub.add_parser("list", help="list snapshots in an inbox")
    ls.add_argument("--inbox", type=Path, required=True)
    va = sub.add_parser("validate", help="validate one snapshot manifest")
    va.add_argument("--inbox", type=Path, required=True)
    va.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.cmd == "selftest":
        workdir = args.workdir or Path(tempfile.mkdtemp(prefix="preview_bridge_selftest_"))
        return _selftest(workdir)
    if args.cmd == "list":
        for ver, path in list_manifests(args.inbox):
            ok, man, reason = validate_manifest(args.inbox, path)
            print(f"v{ver:04d} valid={ok} reason={reason} label={man.get('label') if man else None}")
        return 0
    if args.cmd == "validate":
        ok, man, reason = validate_manifest(args.inbox, args.manifest)
        print(json.dumps({"ok": ok, "reason": reason, "manifest": man}, ensure_ascii=False))
        return 0 if ok else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
