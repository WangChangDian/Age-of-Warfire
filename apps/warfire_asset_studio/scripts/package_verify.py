#!/usr/bin/env python3
"""Verify that a Warfire Asset Studio bundle is self-contained and runnable."""
from __future__ import annotations

import argparse
import base64
import json
import os
import queue
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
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
SYSTEM_PREFIXES = ("/usr/lib/", "/System/Library/", "/Library/Apple/System/Library/")
FORBIDDEN_LINK_MARKERS = ("/opt/homebrew/", "/usr/local/", "/Users/", "/private/tmp/", "/tmp/")
FORBIDDEN_TEXT_MARKERS = (b"/opt/homebrew/", b"/Users/", b"/private/tmp/")
FORBIDDEN_PATH_PARTS = {".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".git"}
SPDX_TOKEN_RE = re.compile(r"\(|\)|[A-Za-z0-9][A-Za-z0-9.+:-]*")
REQUIRED_RELATIVE = (
    "Contents/MacOS/warfire-asset-studio",
    "Contents/Resources/was/runtime/python/bin/python3.13",
    "Contents/Resources/was/apps/warfire_asset_studio/backend/warfire_asset_studio/__main__.py",
    "Contents/Resources/was/apps/warfire_asset_studio/resources/templates.json",
    "Contents/Resources/was/apps/warfire_asset_studio/resources/generation_providers.json",
    "Contents/Resources/was/apps/warfire_asset_studio/resources/sounds/step.wav",
    "Contents/Resources/was/apps/warfire_asset_studio/resources/godot_acceptance/project.godot",
    "Contents/Resources/was/WarfireAssetStudio/contracts/generation.json",
    "Contents/Resources/was/WarfireAssetStudio/examples/mannequin_rig.glb",
    "Contents/Resources/was/WarfireAssetStudio/baseline/cases/static.glb",
    "Contents/Resources/was/WarfireAssetStudio/baseline/cases/bob_static.glb",
    "Contents/Resources/was/tools/art_pipeline/atlas_builder/build_atlases.py",
    "Contents/Resources/was/tools/art_pipeline/blender_batch_render/camera_rig.py",
    "Contents/Resources/was/SBOM.spdx.json",
    "Contents/Resources/was/PACKAGE_MANIFEST.json",
    "Contents/Resources/was/THIRD_PARTY_NOTICES.md",
    "Contents/Resources/was/licenses/Python-3.13.18-LICENSE.txt",
    "Contents/Resources/was/package-locks/package-lock.json",
    "Contents/Resources/was/package-locks/Cargo.lock",
    "Contents/Resources/was/package-locks/package_runtime_lock.json",
)


def is_macho(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    try:
        with path.open("rb") as handle:
            return handle.read(4) in MACHO_MAGICS
    except OSError:
        return False


def run(cmd: list[str], *, check: bool = True, env: dict | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    if check and proc.returncode != 0:
        sys.stderr.write("command failed (%d): %s\n%s%s\n" % (proc.returncode, " ".join(cmd), proc.stdout, proc.stderr))
        raise SystemExit(proc.returncode or 1)
    return proc


def otool_dependencies(path: Path) -> list[str]:
    proc = run(["/usr/bin/otool", "-L", str(path)], check=False)
    if proc.returncode != 0:
        raise SystemExit("otool -L failed for %s: %s" % (path, proc.stderr.strip()))
    deps: list[str] = []
    for raw in proc.stdout.splitlines():
        line = raw.strip()
        if not line or line.endswith(":") or "(architecture " in line:
            continue
        if " (compatibility version" in line:
            line = line.split(" (compatibility version", 1)[0].strip()
        elif " (architecture " in line:
            line = line.split(" (architecture ", 1)[0].strip()
        if line and (line.startswith("/") or line.startswith("@rpath/") or line.startswith("@loader_path/") or line.startswith("@executable_path/")):
            deps.append(line)
    return deps


def otool_rpaths(path: Path) -> list[str]:
    proc = run(["/usr/bin/otool", "-l", str(path)], check=False)
    if proc.returncode != 0:
        return []
    lines = proc.stdout.splitlines()
    rpaths: list[str] = []
    for index, line in enumerate(lines):
        if "cmd LC_RPATH" not in line:
            continue
        for follow in lines[index + 1 : index + 5]:
            stripped = follow.strip()
            if stripped.startswith("path "):
                value = stripped[5:].strip()
                if " (offset " in value:
                    value = value.split(" (offset ", 1)[0].strip()
                rpaths.append(value)
                break
    return rpaths


def otool_identity(path: Path) -> str | None:
    proc = run(["/usr/bin/otool", "-l", str(path)], check=False)
    if proc.returncode != 0:
        return None
    lines = proc.stdout.splitlines()
    for index, line in enumerate(lines):
        if "cmd LC_ID_DYLIB" not in line:
            continue
        for follow in lines[index + 1 : index + 5]:
            stripped = follow.strip()
            if stripped.startswith("name "):
                value = stripped[5:].strip()
                if " (offset " in value:
                    value = value.split(" (offset ", 1)[0].strip()
                return value
    return None


def resolve_inside(root: Path, candidate: Path) -> Path:
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise SystemExit("linked dependency escapes app bundle: %s -> %s" % (candidate, resolved))
    return resolved


def _cargo_license_dir_name(name: str, version: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", "%s-%s" % (name, version))


def _python_license_dir_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)


def _npm_license_dir_name(name: str, version: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", "%s-%s" % (name, version))


def validate_spdx_expression(raw: object) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("empty SPDX license expression")
    value = raw.strip()
    if value.upper() in {"NOASSERTION", "NONE"}:
        raise ValueError("SPDX license is %s" % value)
    tokens: list[str] = []
    position = 0
    for match in SPDX_TOKEN_RE.finditer(value):
        if value[position : match.start()].strip():
            raise ValueError("invalid SPDX token")
        token = match.group(0)
        if token.upper() in {"AND", "OR", "WITH"}:
            token = token.upper()
        if token.upper() in {"NOASSERTION", "NONE"}:
            raise ValueError("SPDX expression contains %s" % token.upper())
        tokens.append(token)
        position = match.end()
    if value[position:].strip() or not tokens:
        raise ValueError("invalid SPDX license expression")
    index = 0

    def peek() -> str | None:
        return tokens[index] if index < len(tokens) else None

    def consume(expected: str | None = None) -> str:
        nonlocal index
        token = peek()
        if token is None or (expected is not None and token != expected):
            raise ValueError("invalid SPDX license expression")
        index += 1
        return token

    def parse_factor() -> None:
        token = peek()
        if token == "(":
            consume("(")
            parse_or()
            consume(")")
            return
        if token is None or token in {"AND", "OR", "WITH", ")"}:
            raise ValueError("invalid SPDX license expression")
        consume()
        if peek() == "WITH":
            consume("WITH")
            exception = peek()
            if exception is None or exception in {"AND", "OR", "WITH", "(", ")"}:
                raise ValueError("invalid SPDX WITH expression")
            consume()

    def parse_and() -> None:
        parse_factor()
        while peek() == "AND":
            consume("AND")
            parse_factor()

    def parse_or() -> None:
        parse_and()
        while peek() == "OR":
            consume("OR")
            parse_and()

    parse_or()
    if index != len(tokens):
        raise ValueError("invalid SPDX license expression")
    return " ".join(tokens)


def _license_evidence_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return [
        path for path in directory.rglob("*")
        if path.is_file() and path.stat().st_size > 0
    ]


def _metadata_fields(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields.setdefault(key.strip(), value.strip())
    return fields


def _locked_cargo_packages(lock_file: Path) -> list[tuple[str, str]]:
    packages: list[tuple[str, str]] = []
    current: dict[str, str] = {}

    def flush_current() -> None:
        if current.get("name") and current.get("version") and current.get("source"):
            packages.append((current["name"], current["version"]))

    for line in lock_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped == "[[package]]":
            flush_current()
            current = {}
            continue
        match = re.match(r'^(name|version|source)\s*=\s*"([^"]*)"', stripped)
        if match:
            current[match.group(1)] = match.group(2)
    flush_current()
    return packages


def _locked_python_packages(lock_file: Path) -> list[tuple[str, str]]:
    data = json.loads(lock_file.read_text(encoding="utf-8"))
    packages = data.get("packages")
    if not isinstance(packages, list):
        raise ValueError("package_runtime_lock.json has no packages list")
    locked: list[tuple[str, str]] = []
    for pkg in packages:
        if isinstance(pkg, dict) and pkg.get("name") and pkg.get("version"):
            locked.append((str(pkg["name"]), str(pkg["version"])))
    return locked


def _locked_npm_packages(lock_file: Path) -> list[tuple[str, str]]:
    data = json.loads(lock_file.read_text(encoding="utf-8"))
    packages = data.get("packages")
    if not isinstance(packages, dict):
        raise ValueError("package-lock.json has no packages map")
    locked: list[tuple[str, str]] = []
    for rel, info in sorted(packages.items()):
        if not rel.startswith("node_modules/") or not isinstance(info, dict) or not info.get("version"):
            continue
        locked.append((rel.split("node_modules/")[-1], str(info["version"])))
    return locked


def rpath_bases(rpath: str, path: Path, macos_dir: Path) -> list[Path]:
    if rpath.startswith("@loader_path/"):
        return [path.parent / rpath[len("@loader_path/") :]]
    if rpath == "@loader_path":
        return [path.parent]
    if rpath.startswith("@executable_path/"):
        suffix = rpath[len("@executable_path/") :]
        # A runtime executable such as bin/python3.13 uses its own directory;
        # dylibs/extension modules can be loaded by either that interpreter or
        # the app's main executable, so accept either in-bundle resolution.
        return [path.parent / suffix, macos_dir / suffix]
    if rpath == "@executable_path":
        return [path.parent, macos_dir]
    if rpath.startswith("/"):
        return [Path(rpath)]
    return []


def verify_macho_links(bundle: Path) -> int:
    root = bundle.resolve()
    macos_dir = bundle / "Contents" / "MacOS"
    count = 0
    for current, dirs, files in os.walk(bundle, followlinks=False):
        for name in files:
            path = Path(current) / name
            if not is_macho(path):
                continue
            count += 1
            rpaths = otool_rpaths(path)
            identity = otool_identity(path)
            for rpath in rpaths:
                forbidden = next((m for m in FORBIDDEN_LINK_MARKERS if m in rpath), None)
                if forbidden:
                    raise SystemExit("external LC_RPATH in %s: %s" % (path, rpath))
                if rpath.startswith("/"):
                    resolve_inside(root, Path(rpath))
                elif not (rpath.startswith("@loader_path") or rpath.startswith("@executable_path") or rpath.startswith("@rpath")):
                    raise SystemExit("unsupported LC_RPATH in %s: %s" % (path, rpath))
            for dep in otool_dependencies(path):
                # otool prints a dylib/bundle's own LC_ID_DYLIB first; that is not a load dependency.
                if identity and dep == identity:
                    continue
                forbidden = next((m for m in FORBIDDEN_LINK_MARKERS if m in dep), None)
                if forbidden:
                    raise SystemExit("external Mach-O dependency in %s: %s" % (path, dep))
                if dep.startswith("/"):
                    if not dep.startswith(SYSTEM_PREFIXES):
                        raise SystemExit("non-system absolute Mach-O dependency in %s: %s" % (path, dep))
                    # System libraries/frameworks may live only in the dyld shared cache.
                    continue
                if dep.startswith("@loader_path/"):
                    target = resolve_inside(root, path.parent / dep[len("@loader_path/") :])
                    if not target.exists():
                        raise SystemExit("missing bundled Mach-O dependency in %s: %s" % (path, dep))
                    continue
                if dep.startswith("@executable_path/"):
                    suffix = dep[len("@executable_path/") :]
                    candidates = [path.parent / suffix, macos_dir / suffix]
                elif dep.startswith("@rpath/"):
                    suffix = dep[len("@rpath/") :]
                    candidates = []
                    for rpath in rpaths:
                        for base in rpath_bases(rpath, path, macos_dir):
                            candidates.append(base / suffix)
                else:
                    raise SystemExit("unsupported Mach-O dependency in %s: %s" % (path, dep))
                resolved = None
                for candidate in candidates:
                    candidate = resolve_inside(root, candidate)
                    if candidate.exists():
                        resolved = candidate
                        break
                if resolved is None:
                    raise SystemExit("unresolved Mach-O dependency in %s: %s (rpaths=%s)" % (path, dep, rpaths))
    return count


def verify_tree(bundle: Path) -> dict:
    root = bundle.resolve()
    for rel in REQUIRED_RELATIVE:
        if not (bundle / rel).is_file():
            raise SystemExit("required bundle file missing: %s" % rel)
    for executable in ("Contents/MacOS/warfire-asset-studio", "Contents/Resources/was/runtime/python/bin/python3.13"):
        if not os.access(bundle / executable, os.X_OK):
            raise SystemExit("required executable is not executable: %s" % executable)

    forbidden_hits: list[str] = []
    symlink_count = 0
    file_count = 0
    for current, dirs, files in os.walk(bundle, followlinks=False):
        cur = Path(current)
        for name in list(dirs):
            path = cur / name
            if path.is_symlink():
                symlink_count += 1
                resolve_inside(root, path)
                dirs.remove(name)
                continue
            if name in FORBIDDEN_PATH_PARTS:
                forbidden_hits.append(str(path.relative_to(bundle)))
                dirs.remove(name)
            elif "site-packages" in path.parts and name in {"tests", "test"}:
                forbidden_hits.append(str(path.relative_to(bundle)))
                dirs.remove(name)
            elif "/apps/warfire_asset_studio/backend/" in str(path) and name in {"tests", "test"}:
                forbidden_hits.append(str(path.relative_to(bundle)))
                dirs.remove(name)
        for name in files:
            path = cur / name
            file_count += 1
            if path.is_symlink():
                symlink_count += 1
                resolve_inside(root, path)
                continue
            if name == ".DS_Store" or name == "pyvenv.cfg" or name.endswith((".pyc", ".pyo")):
                forbidden_hits.append(str(path.relative_to(bundle)))
            if "/apps/warfire_asset_studio/backend/" in str(path) and (name.startswith("test_") or name.endswith("_test.py")):
                forbidden_hits.append(str(path.relative_to(bundle)))
            if "/tools/art_pipeline/" in str(path) and name == "test_art_pipeline.py":
                forbidden_hits.append(str(path.relative_to(bundle)))
            if "site-packages" in path.parts and (name.startswith("test_") or name.endswith("_test.py")):
                forbidden_hits.append(str(path.relative_to(bundle)))
            # Small non-Mach-O files must not embed Homebrew or pyvenv paths.
            if not is_macho(path) and path.stat().st_size < 2 * 1024 * 1024:
                try:
                    data = path.read_bytes()
                except OSError:
                    data = b""
                for marker in FORBIDDEN_TEXT_MARKERS:
                    if marker in data:
                        forbidden_hits.append(
                            "%s (contains forbidden host path %s)" % (path.relative_to(bundle), marker.decode("ascii"))
                        )
                        break
    if forbidden_hits:
        raise SystemExit("bundle contains forbidden or non-runtime files/paths:\n  " + "\n  ".join(forbidden_hits[:40]))

    macho_count = verify_macho_links(bundle)

    manifest = json.loads((bundle / "Contents/Resources/was/PACKAGE_MANIFEST.json").read_text(encoding="utf-8"))
    sbom = json.loads((bundle / "Contents/Resources/was/SBOM.spdx.json").read_text(encoding="utf-8"))
    if sbom.get("spdxVersion") != "SPDX-2.3":
        raise SystemExit("unexpected SBOM SPDX version")
    if len(sbom.get("packages") or []) < 25:
        raise SystemExit("SBOM is missing Python/frontend/Rust components")
    runtime_sha = manifest.get("runtime", {}).get("sha256")
    runtime_pkg = next((p for p in sbom.get("packages", []) if p.get("name") == "CPython (python-build-standalone)"), None)
    if not runtime_pkg or not any(c.get("checksumValue") == runtime_sha for c in runtime_pkg.get("checksums", [])):
        raise SystemExit("SBOM runtime checksum does not match PACKAGE_MANIFEST")
    runtime_license = bundle / "Contents/Resources/was" / manifest.get("runtime_license", "")
    if not runtime_license.is_file() or runtime_license.stat().st_size < 1000:
        raise SystemExit("bundled Python license text is missing or empty")
    python_licenses = list((bundle / "Contents/Resources/was/licenses/python").glob("*/*"))
    if len(python_licenses) < 15:
        raise SystemExit("per-package Python license texts are missing")

    sbom_errors: list[str] = []
    for pkg in sbom.get("packages") or []:
        if not isinstance(pkg, dict):
            sbom_errors.append("SBOM package entry is not an object")
            continue
        spdx_id = str(pkg.get("SPDXID") or "")
        name = str(pkg.get("name") or "<missing-name>")
        version = str(pkg.get("versionInfo") or "<missing-version>")
        label = "%s@%s (%s)" % (name, version, spdx_id or "<missing-spdxid>")
        for field in ("licenseDeclared", "licenseConcluded"):
            value = pkg.get(field)
            if spdx_id == "SPDXRef-Package-WarfireAssetStudio" and field == "licenseConcluded" and value == "NOASSERTION":
                continue
            try:
                validate_spdx_expression(value)
            except ValueError as exc:
                sbom_errors.append("%s %s invalid: %s" % (label, field, exc))

    python_packages = [
        pkg for pkg in (sbom.get("packages") or [])
        if isinstance(pkg, dict) and str(pkg.get("SPDXID") or "").startswith("SPDXRef-Py-")
    ]
    if not python_packages:
        sbom_errors.append("SBOM is missing Python wheel packages")
    try:
        locked_python = _locked_python_packages(bundle / "Contents/Resources/was/package-locks/package_runtime_lock.json")
    except Exception as exc:
        sbom_errors.append("Python package_runtime_lock.json is invalid: %s" % exc)
    else:
        python_keys = [(str(pkg.get("name") or ""), str(pkg.get("versionInfo") or "")) for pkg in python_packages]
        if sorted(python_keys) != sorted(locked_python):
            missing = sorted(set(locked_python) - set(python_keys))
            unexpected = sorted(set(python_keys) - set(locked_python))
            if missing:
                sbom_errors.append("Python SBOM is missing locked packages: %s" % ", ".join("%s@%s" % item for item in missing[:20]))
            if unexpected:
                sbom_errors.append("Python SBOM has packages absent from package_runtime_lock.json: %s" % ", ".join("%s@%s" % item for item in unexpected[:20]))
            if not missing and not unexpected:
                sbom_errors.append("Python SBOM package multiplicity does not match package_runtime_lock.json")
    python_license_root = bundle / "Contents/Resources/was/licenses/python"
    for pkg in python_packages:
        name = str(pkg.get("name") or "")
        version = str(pkg.get("versionInfo") or "")
        declared = str(pkg.get("licenseDeclared") or "")
        pkg_dir = python_license_root / _python_license_dir_name(name)
        files = _license_evidence_files(pkg_dir)
        if not name or not files:
            sbom_errors.append("%s@%s has no Python license evidence under licenses/python/%s" % (
                name or "<missing-name>", version or "<missing-version>", _python_license_dir_name(name) or "<missing-name>"
            ))
            continue
        if len(files) == 1 and files[0].name == "LICENSE-METADATA.txt":
            fields = _metadata_fields(files[0].read_text(encoding="utf-8", errors="replace"))
            if (
                fields.get("Package") != "%s %s" % (name, version)
                or fields.get("Declared-License") != declared
                or not fields.get("Source")
                or not fields.get("SHA256")
            ):
                sbom_errors.append("%s@%s Python LICENSE-METADATA.txt does not match SBOM declaration or provenance" % (name, version))
    npm_packages = [
        pkg for pkg in (sbom.get("packages") or [])
        if isinstance(pkg, dict) and str(pkg.get("SPDXID") or "").startswith("SPDXRef-Npm-")
    ]
    if not npm_packages:
        sbom_errors.append("SBOM is missing npm packages")
    try:
        locked_npm = _locked_npm_packages(bundle / "Contents/Resources/was/package-locks/package-lock.json")
    except Exception as exc:
        sbom_errors.append("npm package-lock.json is invalid: %s" % exc)
    else:
        npm_keys = [(str(pkg.get("name") or ""), str(pkg.get("versionInfo") or "")) for pkg in npm_packages]
        if sorted(npm_keys) != sorted(locked_npm):
            missing = sorted(set(locked_npm) - set(npm_keys))
            unexpected = sorted(set(npm_keys) - set(locked_npm))
            if missing:
                sbom_errors.append("npm SBOM is missing locked packages: %s" % ", ".join("%s@%s" % item for item in missing[:20]))
            if unexpected:
                sbom_errors.append("npm SBOM has packages absent from package-lock.json: %s" % ", ".join("%s@%s" % item for item in unexpected[:20]))
            if not missing and not unexpected:
                sbom_errors.append("npm SBOM package multiplicity does not match package-lock.json")
    npm_license_root = bundle / "Contents/Resources/was/licenses/javascript"
    for pkg in npm_packages:
        name = str(pkg.get("name") or "")
        version = str(pkg.get("versionInfo") or "")
        declared = str(pkg.get("licenseDeclared") or "")
        pkg_dir = npm_license_root / _npm_license_dir_name(name, version)
        files = _license_evidence_files(pkg_dir)
        if not files:
            sbom_errors.append("%s@%s has no npm license evidence under licenses/javascript/%s" % (
                name or "<missing-name>", version or "<missing-version>", _npm_license_dir_name(name, version)
            ))
            continue
        if len(files) == 1 and files[0].name == "LICENSE-METADATA.txt":
            fields = _metadata_fields(files[0].read_text(encoding="utf-8", errors="replace"))
            download_location = str(pkg.get("downloadLocation") or "")
            expected_source = "" if download_location in {"", "NOASSERTION"} else download_location
            integrity = fields.get("Integrity") or ""
            sbom_sha512 = [
                str(item.get("checksumValue") or "")
                for item in (pkg.get("checksums") or [])
                if isinstance(item, dict) and item.get("algorithm") == "SHA512"
            ]
            integrity_error = False
            if integrity.startswith("sha512-"):
                try:
                    decoded = base64.b64decode(integrity.split("-", 1)[1], validate=True).hex()
                except Exception:
                    decoded = ""
                integrity_error = not decoded or decoded not in sbom_sha512
            else:
                integrity_error = True
            if (
                fields.get("Package") != "%s %s" % (name, version)
                or fields.get("Declared-License") != declared
                or not expected_source
                or fields.get("Source") != expected_source
                or not integrity
                or integrity_error
            ):
                sbom_errors.append("%s@%s npm LICENSE-METADATA.txt does not match SBOM declaration or provenance" % (name, version))

    cargo_packages = [
        pkg for pkg in (sbom.get("packages") or [])
        if isinstance(pkg, dict) and str(pkg.get("SPDXID") or "").startswith("SPDXRef-Cargo-")
    ]
    if not cargo_packages:
        raise SystemExit("SBOM is missing Cargo packages")
    cargo_license_root = bundle / "Contents/Resources/was/licenses/rust"
    cargo_license_files = _license_evidence_files(cargo_license_root)
    if not cargo_license_files:
        raise SystemExit("per-crate Cargo license directory is missing or empty: licenses/rust")

    cargo_keys: list[tuple[str, str]] = []
    for pkg in cargo_packages:
        name = str(pkg.get("name") or "")
        version = str(pkg.get("versionInfo") or "")
        label = "%s@%s" % (name or "<missing-name>", version or "<missing-version>")
        cargo_keys.append((name, version))
        crate_dir = cargo_license_root / _cargo_license_dir_name(name, version)
        files = _license_evidence_files(crate_dir)
        if not name or not version or not files:
            sbom_errors.append("%s has no license file/evidence under licenses/rust/%s" % (
                label, _cargo_license_dir_name(name, version)
            ))
            continue
        if len(files) == 1 and files[0].name == "LICENSE-METADATA.txt":
            fields = _metadata_fields(files[0].read_text(encoding="utf-8", errors="replace"))
            declared = str(pkg.get("licenseDeclared") or "")
            checksums = [
                str(item.get("checksumValue") or "")
                for item in (pkg.get("checksums") or [])
                if isinstance(item, dict) and item.get("algorithm") == "SHA256"
            ]
            valid_provenance = any(
                checksum and fields.get("Provenance") == "Cargo.toml from checksum-verified Cargo registry archive (%s)" % checksum
                for checksum in checksums
            )
            if (
                fields.get("Crate") != "%s %s" % (name, version)
                or fields.get("Declared-License") != declared
                or not valid_provenance
            ):
                sbom_errors.append("%s LICENSE-METADATA.txt does not match locked crate provenance" % label)

    locked_cargo = _locked_cargo_packages(bundle / "Contents/Resources/was/package-locks/Cargo.lock")
    if sorted(cargo_keys) != sorted(locked_cargo):
        missing = sorted(set(locked_cargo) - set(cargo_keys))
        unexpected = sorted(set(cargo_keys) - set(locked_cargo))
        if missing:
            sbom_errors.append("Cargo SBOM is missing locked packages: %s" % ", ".join("%s@%s" % item for item in missing[:20]))
        if unexpected:
            sbom_errors.append("Cargo SBOM has packages absent from Cargo.lock: %s" % ", ".join("%s@%s" % item for item in unexpected[:20]))
        if not missing and not unexpected:
            sbom_errors.append("Cargo SBOM package multiplicity does not match Cargo.lock")
    if sbom_errors:
        details = "\n  ".join(sbom_errors[:80])
        if len(sbom_errors) > 80:
            details += "\n  ... and %d more SBOM/license errors" % (len(sbom_errors) - 80)
        raise SystemExit("SBOM/license validation failed:\n  %s" % details)

    cs = run(["/usr/bin/codesign", "--verify", "--deep", "--strict", "--verbose=2", str(bundle)], check=False)
    if cs.returncode != 0:
        sys.stderr.write(cs.stdout + cs.stderr)
        raise SystemExit("codesign verification failed for %s" % bundle)
    return {"files": file_count, "mach_o": macho_count, "symlinks": symlink_count, "sbom_packages": len(sbom.get("packages") or [])}


def smoke_relocated(bundle: Path) -> dict:
    tmp_root = Path(tempfile.mkdtemp(prefix="was-bundle-verify-")).resolve()
    process = None
    proc_group = None
    try:
        relocated = tmp_root / "Relocated Warfire Asset Studio" / "Contents" / "Resources" / "was"
        relocated.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(bundle / "Contents" / "Resources" / "was", relocated, symlinks=True)
        python = relocated / "runtime" / "python" / "bin" / "python3.13"
        backend = relocated / "apps" / "warfire_asset_studio" / "backend"
        home = tmp_root / "home"
        tmp_dir = tmp_root / "tmp"
        workspace = tmp_root / "workspace"
        for path in (home, tmp_dir, workspace):
            path.mkdir(parents=True, exist_ok=True)
        token = secrets.token_hex(32)
        env = {
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "HOME": str(home),
            "TMPDIR": str(tmp_dir),
            "LANG": "en_US.UTF-8",
            "LC_ALL": "en_US.UTF-8",
            "PYTHONPATH": str(backend),
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
            "WARFIRE_ASSET_STUDIO_REPO_ROOT": str(relocated),
            "WAS_API_TOKEN": token,
            "WAS_DISABLE_GENERATION_RUNNER": "1",
            "DYLD_PRINT_LIBRARIES": "1",
        }
        proc_group = run([str(python), "-P", "-c", "import sys, fastapi, uvicorn, httpx, PIL, pydantic_core, sqlite3, ssl, yaml; print('WAS_RELOCATED_IMPORT_OK', sys.prefix)"], env=env)
        if "WAS_RELOCATED_IMPORT_OK" not in proc_group.stdout or str(relocated / "runtime" / "python") not in proc_group.stdout:
            raise SystemExit("relocated runtime import smoke did not use its bundled prefix")
        if "/opt/homebrew/" in (proc_group.stdout + proc_group.stderr) or "/usr/local/" in (proc_group.stdout + proc_group.stderr):
            raise SystemExit("relocated runtime import smoke loaded an external Python/Homebrew path")
        process = subprocess.Popen(
            [str(python), "-P", "-m", "warfire_asset_studio", "--host", "127.0.0.1", "--port", "0", "--workspace", str(workspace)],
            cwd=str(tmp_root),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            start_new_session=True,
        )
        messages: queue.Queue = queue.Queue()
        captured: list[str] = []
        def reader(stream, kind):
            try:
                for line in iter(stream.readline, ""):
                    messages.put((kind, line))
            finally:
                stream.close()
        for stream, kind in ((process.stdout, "stdout"), (process.stderr, "stderr")):
            threading.Thread(target=reader, args=(stream, kind), daemon=True).start()
        deadline = time.monotonic() + 25
        ready = None
        while time.monotonic() < deadline and ready is None:
            try:
                kind, line = messages.get(timeout=0.25)
            except queue.Empty:
                if process.poll() is not None:
                    break
                continue
            captured.append("%s: %s" % (kind, line.rstrip()))
            if kind == "stdout" and line.startswith("WAS_READY "):
                try:
                    ready = json.loads(line[len("WAS_READY ") :])
                except json.JSONDecodeError:
                    ready = None
        if ready is None:
            tail = "\n".join(captured[-30:])
            raise SystemExit("relocated backend did not become ready:\n%s" % tail.replace(token, "<redacted>"))
        url = str(ready.get("url") or "")
        if not url.startswith("http://127.0.0.1:"):
            raise SystemExit("backend announced non-loopback URL: %s" % url)
        with urllib.request.urlopen(url + "/api/health", timeout=8) as response:
            if response.status != 200:
                raise SystemExit("health endpoint returned %s" % response.status)
            json.loads(response.read().decode("utf-8"))
        time.sleep(0.2)
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=6)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=3)
        # Allow reader threads to drain before checking output.
        time.sleep(0.2)
        output = "\n".join(captured)
        if token in output:
            raise SystemExit("session token leaked into backend output")
        if "/opt/homebrew/" in output or "/usr/local/" in output:
            raise SystemExit("backend loaded an external Homebrew path")
        if str(relocated / "runtime" / "python") not in output:
            raise SystemExit("DYLD library trace did not show the relocated bundled runtime")
        # The process group must be gone after shutdown.
        for _ in range(20):
            try:
                os.killpg(process.pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            raise SystemExit("backend process group survived shutdown")
        process = None
        pycache = list(relocated.rglob("__pycache__"))
        if pycache:
            raise SystemExit("runtime smoke wrote __pycache__ into relocated bundle")
        return {"relocated_smoke": "ok", "workspace_initialized": (workspace / "was.sqlite3").exists()}
    finally:
        if process is not None and process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=3)
            except Exception:
                pass
        shutil.rmtree(tmp_root, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--smoke", action="store_true", help="copy the payload to a new path and start the real backend")
    args = parser.parse_args()
    bundle = args.bundle.expanduser().resolve()
    evidence = verify_tree(bundle)
    if args.smoke:
        evidence.update(smoke_relocated(bundle))
    size = sum(p.stat().st_size for p in bundle.rglob("*") if p.is_file() and not p.is_symlink())
    print("WAS_BUNDLE_VERIFY_OK files=%d macho=%d symlinks=%d sbom_packages=%d bytes=%d" % (
        evidence["files"], evidence["mach_o"], evidence["symlinks"], evidence["sbom_packages"], size
    ))
    if args.smoke:
        print("WAS_RELOCATED_SMOKE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
