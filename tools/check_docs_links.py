#!/usr/bin/env python3
"""Validate relative Markdown links in repository documentation."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
IMG_SRC_RE = re.compile(r"<img\b[^>]*\bsrc\s*=\s*[\"\']([^\"\']+)[\"\']", re.IGNORECASE)
FENCE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
SKIP_PREFIXES = ("http://", "https://", "mailto:", "tel:", "codex://", "app://")


def iter_markdown_files() -> list[Path]:
    files = sorted(p for p in ROOT.glob("*.md") if p.is_file())
    files.extend(sorted((ROOT / "docs").rglob("*.md")))
    return files


def visible_lines(text: str):
    in_fence = False
    fence_marker = ""
    for line_no, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        match = FENCE_RE.match(line)
        if match:
            marker = match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif stripped.startswith(fence_marker):
                in_fence = False
                fence_marker = ""
            continue
        if in_fence:
            continue
        yield line_no, INLINE_CODE_RE.sub("", line)


def main() -> int:
    files = iter_markdown_files()
    errors: list[str] = []
    checked_links = 0
    checked_images = 0

    def validate_target(path: Path, line_no: int, raw_target: str, kind: str) -> bool:
        if raw_target.startswith("<") and raw_target.endswith(">"):
            raw_target = raw_target[1:-1].strip()
        if not raw_target or raw_target.startswith("#") or raw_target.startswith(SKIP_PREFIXES):
            return False
        target = unquote(raw_target.split("#", 1)[0].split("?", 1)[0]).strip()
        if not target:
            return False
        if Path(target).is_absolute():
            errors.append(f"{path.relative_to(ROOT)}:{line_no}: absolute {kind} not allowed: {raw_target}")
            return True
        resolved = (path.parent / target).resolve()
        try:
            resolved.relative_to(ROOT)
        except ValueError:
            errors.append(f"{path.relative_to(ROOT)}:{line_no}: {kind} escapes repository: {raw_target}")
            return True
        if not resolved.exists():
            errors.append(f"{path.relative_to(ROOT)}:{line_no}: missing {kind}: {raw_target}")
        return True

    for path in files:
        text = path.read_text(encoding="utf-8")
        for line_no, line in visible_lines(text):
            for match in LINK_RE.finditer(line):
                if validate_target(path, line_no, match.group(1).strip(), "link"):
                    checked_links += 1
            for match in IMG_SRC_RE.finditer(line):
                if validate_target(path, line_no, match.group(1).strip(), "image"):
                    checked_images += 1

    if errors:
        for error in errors:
            print(f"DOC_LINK_ERROR {error}", file=sys.stderr)
        print(f"DOC_LINKS_FAILED errors={len(errors)} files={len(files)} links={checked_links} images={checked_images}", file=sys.stderr)
        return 1
    print(f"DOC_LINKS_OK files={len(files)} links={checked_links} images={checked_images}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
