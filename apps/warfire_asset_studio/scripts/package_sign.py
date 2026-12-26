#!/usr/bin/env python3
"""Ad-hoc sign a Warfire Asset Studio app bundle from the inside out and verify it."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

MACHO_MAGICS = {
    b"\xca\xfe\xba\xbe",
    b"\xbe\xba\xfe\xca",
    b"\xca\xfe\xba\xbf",
    b"\xbf\xba\xfe\xca",
    b"\xcf\xfa\xed\xfe",
    b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe",
    b"\xfe\xed\xfa\xce",
}
NESTED_BUNDLE_SUFFIXES = (".framework", ".xpc", ".app", ".bundle")


def is_macho(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    try:
        with path.open("rb") as handle:
            return handle.read(4) in MACHO_MAGICS
    except OSError:
        return False


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and proc.returncode != 0:
        sys.stderr.write("command failed (%d): %s\n%s%s\n" % (proc.returncode, " ".join(cmd), proc.stdout, proc.stderr))
        raise SystemExit(proc.returncode or 1)
    return proc


SYSTEM_RPATH_PREFIXES = ("/usr/lib/", "/System/Library/", "/Library/Apple/System/Library/")


def rpaths_of(path: Path) -> list[str]:
    proc = subprocess.run(["/usr/bin/otool", "-l", str(path)], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        return []
    lines = proc.stdout.splitlines()
    found: list[str] = []
    for index, line in enumerate(lines):
        if "cmd LC_RPATH" not in line:
            continue
        for follow in lines[index + 1 : index + 5]:
            stripped = follow.strip()
            if stripped.startswith("path "):
                value = stripped[5:].strip()
                if " (offset " in value:
                    value = value.split(" (offset ", 1)[0].strip()
                found.append(value)
                break
    return found


def sanitize_external_rpaths(bundle: Path, path: Path) -> int:
    root = bundle.resolve()
    removed = 0
    for rpath in rpaths_of(path):
        if rpath.startswith(SYSTEM_RPATH_PREFIXES):
            continue
        if rpath.startswith("@"):
            if rpath.startswith(("@loader_path", "@executable_path")):
                continue
            # @rpath in an LC_RPATH entry is not meaningful for relocatable execution.
            remove = True
        else:
            candidate = Path(rpath)
            try:
                if candidate.is_absolute():
                    candidate.resolve().relative_to(root)
                    continue
                remove = True
            except (OSError, ValueError):
                remove = True
        if remove:
            proc = run(["/usr/bin/install_name_tool", "-delete_rpath", rpath, str(path)], check=False)
            if proc.returncode != 0:
                raise SystemExit("failed to remove external LC_RPATH %s from %s: %s" % (rpath, path, proc.stderr))
            removed += 1
    return removed


def sign_file(path: Path) -> None:
    run(["/usr/bin/codesign", "--force", "--sign", "-", "--timestamp=none", str(path)])


def verify_symlinks(bundle: Path) -> int:
    root = bundle.resolve()
    count = 0
    for current, dirs, files in os.walk(bundle, followlinks=False):
        for name in list(dirs) + list(files):
            path = Path(current) / name
            if path.is_symlink():
                count += 1
                target = path.resolve()
                try:
                    target.relative_to(root)
                except ValueError:
                    raise SystemExit("symlink escapes app bundle: %s -> %s" % (path, target))
    return count


def sign_bundle(bundle: Path) -> None:
    bundle = bundle.resolve()
    if not bundle.is_dir():
        raise SystemExit("app bundle not found: %s" % bundle)
    if not (bundle / "Contents" / "Info.plist").is_file():
        raise SystemExit("not a macOS app bundle: %s" % bundle)
    verify_symlinks(bundle)
    main_exe = (bundle / "Contents" / "MacOS" / "warfire-asset-studio").resolve()

    nested_bundles: list[Path] = []
    macho_files: list[Path] = []
    for current, dirs, files in os.walk(bundle, followlinks=False):
        cur = Path(current)
        # Do not descend into nested App/Framework/XPC bundles while collecting files;
        # they are signed as their own bundles below after their contents.
        for d in list(dirs):
            path = cur / d
            if cur != bundle and path.suffix in NESTED_BUNDLE_SUFFIXES:
                nested_bundles.append(path)
                dirs.remove(d)
        for name in files:
            path = cur / name
            if is_macho(path) and path.resolve() != main_exe:
                macho_files.append(path)

    # 1) Deepest Mach-O files first (Python dylibs/extensions, helper executables).
    # Remove unused absolute build-machine LC_RPATH entries before signing so
    # no Mach-O advertises paths outside this app bundle.
    removed_rpaths = 0
    for path in sorted(macho_files, key=lambda p: (-len(p.parts), str(p))):
        removed_rpaths += sanitize_external_rpaths(bundle, path)
        sign_file(path)

    # 2) Nested bundles inside-out.
    for nested in sorted(nested_bundles, key=lambda p: (-len(p.parts), str(p))):
        run(["/usr/bin/codesign", "--force", "--sign", "-", "--timestamp=none", str(nested)])

    # 3) Main app last; codesign seals Info.plist and all resources without --deep.
    run(["/usr/bin/codesign", "--force", "--sign", "-", "--timestamp=none", str(bundle)])

    verify = run(["/usr/bin/codesign", "--verify", "--deep", "--strict", "--verbose=2", str(bundle)], check=False)
    if verify.returncode != 0:
        sys.stderr.write(verify.stdout + verify.stderr)
        raise SystemExit("codesign verification failed (%d)" % verify.returncode)
    details = run(["/usr/bin/codesign", "-dv", "--verbose=4", str(bundle)])
    detail_text = details.stdout + details.stderr
    if "Identifier=com.warfire.assetstudio" not in detail_text:
        raise SystemExit("unexpected bundle identifier in code signature")
    if "Signature=adhoc" not in detail_text and "flags=" not in detail_text:
        raise SystemExit("bundle signature is not ad-hoc as expected")
    print("WAS_CODESIGN_OK unsigned_macho=%d nested_bundles=%d removed_rpaths=%d" % (len(macho_files), len(nested_bundles), removed_rpaths))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    sign_bundle(args.bundle.expanduser().resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
