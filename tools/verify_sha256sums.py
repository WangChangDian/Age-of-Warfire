#!/usr/bin/env python3
"""Verify every SHA256SUMS.txt entry and its coverage of tracked files."""

from __future__ import annotations

import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "SHA256SUMS.txt"
LINE_RE = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+)$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tracked_files() -> set[str] | None:
    probe = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--is-inside-work-tree"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if probe.returncode != 0:
        return None
    output = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"])
    return {item for item in output.decode("utf-8").split("\0") if item}


def main() -> int:
    if not MANIFEST.is_file():
        print("SHA256SUMS_FAILED missing SHA256SUMS.txt", file=sys.stderr)
        return 1

    errors: list[str] = []
    checked = 0
    seen: set[str] = set()
    for line_no, raw_line in enumerate(MANIFEST.read_text(encoding="utf-8").splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = LINE_RE.match(line)
        if not match:
            errors.append(f"SHA256SUMS.txt:{line_no}: malformed entry")
            continue
        expected, rel = match.group(1).lower(), match.group(2).strip()
        if rel.startswith("./"):
            rel = rel[2:]
        if rel in seen:
            errors.append(f"SHA256SUMS.txt:{line_no}: duplicate path: {rel}")
            continue
        seen.add(rel)
        target = (ROOT / rel).resolve()
        try:
            target.relative_to(ROOT)
        except ValueError:
            errors.append(f"SHA256SUMS.txt:{line_no}: path escapes repository: {rel}")
            continue
        if not target.is_file():
            errors.append(f"SHA256SUMS.txt:{line_no}: missing file: {rel}")
            continue
        checked += 1
        actual = sha256_file(target)
        if actual != expected:
            errors.append(f"SHA256SUMS.txt:{line_no}: hash mismatch: {rel}")

    tracked = tracked_files()
    if tracked is not None:
        expected_paths = tracked - {"SHA256SUMS.txt"}
        for rel in sorted(expected_paths - seen):
            errors.append(f"SHA256SUMS.txt: missing tracked file: {rel}")
        for rel in sorted(seen - tracked):
            errors.append(f"SHA256SUMS.txt: untracked path listed: {rel}")

    if errors:
        for error in errors:
            print(f"SHA256_ERROR {error}", file=sys.stderr)
        print(f"SHA256SUMS_FAILED errors={len(errors)} checked={checked}", file=sys.stderr)
        return 1
    coverage = "tracked-coverage=complete" if tracked is not None else "tracked-coverage=skipped"
    print(f"SHA256SUMS_OK files={checked} {coverage}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
