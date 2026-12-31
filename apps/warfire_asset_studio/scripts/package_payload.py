#!/usr/bin/env python3
"""Build and finalize the self-contained Warfire Asset Studio app payload.

This script is intentionally limited to the Python standard library so it can
run with the macOS system Python before the bundled interpreter exists.
"""
from __future__ import annotations

import argparse
import base64
import email
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
APP_DIR = SCRIPT_DIR.parent
ROOT = APP_DIR.parent.parent
LOCK_PATH = SCRIPT_DIR / "package_runtime_lock.json"
DEFAULT_CACHE = APP_DIR / "build" / "package_cache"
DEFAULT_OUTPUT = APP_DIR / "build" / "bundle_payload" / "was"
DEFAULT_METADATA = APP_DIR / "build" / "package_metadata.json"
SAFE_LICENSE_RE = re.compile(r"(?i)(license|copying|notice|copyright)")
SPDX_TOKEN_RE = re.compile(r"\(|\)|[A-Za-z0-9][A-Za-z0-9.+:-]*")
HOST_PATH_TEXT_MARKERS = (b"/Users/", b"/private/tmp/", b"/opt/homebrew/")
MACHO_MAGICS = {
    b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca",
    b"\xca\xfe\xba\xbf", b"\xbf\xba\xfe\xca",
    b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xce",
}
FORBIDDEN_RUNTIME_PARTS = (
    "include",
    "share",
    "lib/pkgconfig",
    "lib/tcl9",
    "lib/tcl9.0",
    "lib/itcl4.3.9",
    "lib/tk9.0",
    "lib/thread3.0.7",
    "lib/python3.13/idlelib",
    "lib/python3.13/tkinter",
    "lib/python3.13/turtledemo",
    "lib/python3.13/ensurepip",
    "lib/python3.13/pydoc_data",
    "lib/python3.13/config-3.13-darwin",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_lock() -> dict:
    return json.loads(LOCK_PATH.read_text(encoding="utf-8"))


def run_checked(cmd: list[str], *, env: dict | None = None, cwd: Path | None = None) -> None:
    proc = subprocess.run(cmd, env=env, cwd=str(cwd) if cwd else None, text=True)
    if proc.returncode != 0:
        raise SystemExit("command failed (%s): %s" % (proc.returncode, " ".join(cmd)))


def download_verified(url: str, expected_sha: str, expected_bytes: int, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and target.stat().st_size == expected_bytes and sha256_file(target) == expected_sha:
        return
    tmp = target.with_name(target.name + ".part-%s" % os.getpid())
    if tmp.exists():
        tmp.unlink()
    cmd = [
        "/usr/bin/curl",
        "-fL",
        "--retry",
        "3",
        "--retry-delay",
        "2",
        "--connect-timeout",
        "20",
        "-o",
        str(tmp),
        url,
    ]
    run_checked(cmd)
    actual_bytes = tmp.stat().st_size
    actual_sha = sha256_file(tmp)
    if actual_bytes != expected_bytes or actual_sha != expected_sha:
        tmp.unlink(missing_ok=True)
        raise SystemExit(
            "pinned download verification failed for %s: bytes=%s/%s sha256=%s/%s"
            % (target.name, actual_bytes, expected_bytes, actual_sha, expected_sha)
        )
    os.replace(tmp, target)


def safe_extract_tar(archive: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    base = dest.resolve()
    with tarfile.open(archive, "r:gz") as tf:
        for member in tf.getmembers():
            if member.name.startswith("/") or ".." in Path(member.name).parts:
                raise SystemExit("unsafe tar member in runtime archive: %s" % member.name)
            resolved = (dest / member.name).resolve()
            if resolved != base and base not in resolved.parents:
                raise SystemExit("tar member escapes destination: %s" % member.name)
        # Python 3.9/3.10 do not accept filter=; archive is pinned by SHA-256 above.
        tf.extractall(dest)


def prune_tree(root: Path, *, prune_tests: bool = False) -> None:
    if not root.exists():
        return
    dropped_dirs = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
    if prune_tests:
        dropped_dirs.update({"tests", "test"})
    for current, dirs, files in os.walk(root, topdown=True):
        cur = Path(current)
        for name in list(dirs):
            candidate = cur / name
            if candidate.is_symlink():
                dirs.remove(name)
                continue
            if name in dropped_dirs:
                shutil.rmtree(candidate)
                dirs.remove(name)
        for name in list(files):
            candidate = cur / name
            is_test_file = prune_tests and (name.startswith("test_") or name.endswith("_test.py"))
            if name == ".DS_Store" or name.endswith((".pyc", ".pyo")) or is_test_file:
                candidate.unlink(missing_ok=True)


def sanitize_runtime_host_paths(runtime_root: Path) -> dict[str, int]:
    """Drop install-time console/provenance files and reject host-path leaks."""
    site = runtime_root / "python" / "lib" / "python3.13" / "site-packages"
    removed_bin = 0
    removed_direct_url = 0
    removed_sboms = 0
    bin_dir = site / "bin"
    if bin_dir.is_symlink():
        bin_dir.unlink()
        removed_bin = 1
    elif bin_dir.is_dir():
        removed_bin = sum(1 for item in bin_dir.iterdir() if item.is_file() or item.is_symlink())
        shutil.rmtree(bin_dir)
    for dist_info in site.glob("*.dist-info"):
        direct_url = dist_info / "direct_url.json"
        if direct_url.is_file():
            direct_url.unlink()
            removed_direct_url += 1
        sboms = dist_info / "sboms"
        if sboms.is_dir():
            removed_sboms += sum(1 for item in sboms.rglob("*") if item.is_file())
            shutil.rmtree(sboms)
    leaks: list[str] = []
    for path in runtime_root.rglob("*"):
        if not path.is_file() or path.is_symlink() or path.stat().st_size >= 2 * 1024 * 1024:
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if data[:4] in MACHO_MAGICS:
            continue
        if any(marker in data for marker in HOST_PATH_TEXT_MARKERS):
            leaks.append(str(path.relative_to(runtime_root)))
    if leaks:
        raise SystemExit("runtime payload still contains host-specific paths:\n  " + "\n  ".join(leaks[:40]))
    return {
        "removed_console_scripts": removed_bin,
        "removed_direct_url": removed_direct_url,
        "removed_sbom_files": removed_sboms,
    }


def remove_optional_runtime_parts(runtime_root: Path) -> None:
    python_root = runtime_root / "python"
    for rel in FORBIDDEN_RUNTIME_PARTS:
        target = python_root / rel
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists() or target.is_symlink():
            target.unlink()
    bin_dir = python_root / "bin"
    if bin_dir.is_dir():
        for pattern in ("idle*", "pydoc*", "pip*", "python*-config"):
            for target in bin_dir.glob(pattern):
                if target.is_symlink() or target.is_file():
                    target.unlink()
    lib_dir = python_root / "lib"
    if lib_dir.is_dir():
        for pattern in ("libtcl*", "libtk*", "libpython*.tbd.in"):
            for target in lib_dir.glob(pattern):
                if target.is_file() or target.is_symlink():
                    target.unlink()
    dynload = python_root / "lib" / "python3.13" / "lib-dynload"
    if dynload.is_dir():
        for target in dynload.glob("_tkinter*"):
            target.unlink()


def extract_wheel_licenses(wheel: Path, target_dir: Path) -> list[str]:
    copied: list[str] = []
    with zipfile.ZipFile(wheel) as zf:
        for name in zf.namelist():
            if name.endswith("/"):
                continue
            parts = Path(name).parts
            if not any(part.lower().endswith((".dist-info", ".data")) for part in parts):
                continue
            basename = Path(name).name
            if not SAFE_LICENSE_RE.search(basename):
                continue
            if ".." in parts or name.startswith("/"):
                continue
            rel = Path(*parts[-3:]) if len(parts) > 3 else Path(*parts)
            out = target_dir / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(zf.read(name))
            copied.append(rel.as_posix())
    return copied


def prepare_payload(output: Path, metadata_path: Path, cache: Path) -> None:
    lock = load_lock()
    runtime_info = lock["runtime"]
    packages = lock["packages"]
    try:
        _normalize_spdx_expression(str(runtime_info.get("license") or ""))
    except ValueError as exc:
        raise SystemExit("Python runtime has an invalid SPDX license expression: %s" % exc)
    package_license_exprs: list[str] = []
    for pkg in packages:
        try:
            package_license_exprs.append(_normalize_spdx_expression(str(pkg.get("license") or "")))
        except ValueError as exc:
            raise SystemExit(
                "locked Python package %s@%s has an invalid SPDX license expression: %s"
                % (pkg.get("name"), pkg.get("version"), exc)
            )
    if runtime_info.get("runtime_layout") != "python":
        raise SystemExit("unsupported runtime layout in lock file")
    if not sys.platform == "darwin":
        raise SystemExit("this payload target is macOS only")
    if os.uname().machine not in ("arm64", "aarch64"):
        raise SystemExit("this pinned runtime is Apple Silicon arm64 only")

    staging_parent = output.parent
    staging_parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".was-payload-", dir=str(staging_parent)))
    extract_dir = Path(tempfile.mkdtemp(prefix=".was-runtime-", dir=str(staging_parent)))
    try:
        archive = cache / "runtime" / runtime_info["filename"]
        download_verified(
            runtime_info["url"],
            runtime_info["sha256"],
            int(runtime_info["bytes"]),
            archive,
        )
        safe_extract_tar(archive, extract_dir)
        extracted_python = extract_dir / "python"
        if not (extracted_python / "bin" / "python3.13").is_file():
            raise SystemExit("runtime archive does not contain python/bin/python3.13")
        shutil.move(str(extracted_python), str(staging / "runtime" / "python"))
        runtime_root = staging / "runtime"
        remove_optional_runtime_parts(runtime_root)
        # Tauri's resource copy dereferences symlinks; remove alias links so the
        # bundle does not contain three duplicate copies of the interpreter.
        for alias in ("python", "python3"):
            alias_path = runtime_root / "python" / "bin" / alias
            if alias_path.is_symlink():
                alias_path.unlink()

        wheel_cache = cache / "wheels"
        wheel_paths: list[Path] = []
        for pkg in packages:
            wheel = wheel_cache / pkg["filename"]
            download_verified(pkg["url"], pkg["sha256"], int(pkg["bytes"]), wheel)
            wheel_paths.append(wheel)

        runtime_python = runtime_root / "python" / "bin" / "python3.13"
        runtime_site = runtime_root / "python" / "lib" / "python3.13" / "site-packages"
        runtime_site.mkdir(parents=True, exist_ok=True)
        clean_env = {
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "HOME": str(staging / ".package-home"),
            "TMPDIR": str(staging / ".package-tmp"),
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        (staging / ".package-home").mkdir(parents=True, exist_ok=True)
        (staging / ".package-tmp").mkdir(parents=True, exist_ok=True)
        if runtime_python.is_symlink() or not runtime_python.is_file():
            raise SystemExit("staged runtime python is not executable")
        install_cmd = [
            str(runtime_python),
            "-I",
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            "--no-compile",
            "--disable-pip-version-check",
            "--no-warn-script-location",
            "--target",
            str(runtime_site),
        ] + [str(p) for p in wheel_paths]
        run_checked(install_cmd, env=clean_env, cwd=staging)

        # Remove packaging tools and non-runtime wheel/test material.
        for pattern in ("pip", "pip-*", "setuptools", "setuptools-*", "wheel", "wheel-*", "_distutils_hack"):
            for path in runtime_site.glob(pattern):
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                else:
                    path.unlink(missing_ok=True)
        readme = runtime_site / "README.txt"
        readme.unlink(missing_ok=True)
        prune_tree(runtime_root, prune_tests=False)
        # Wheel tests are not runtime dependencies; tests/ and test/ are pruned in site-packages.
        prune_tree(runtime_site, prune_tests=True)
        runtime_sanitize = sanitize_runtime_host_paths(runtime_root)

        licenses_root = staging / "licenses"
        (licenses_root / "python").mkdir(parents=True, exist_ok=True)
        runtime_license_src = runtime_root / "python" / "lib" / "python3.13" / "LICENSE.txt"
        if not runtime_license_src.is_file():
            raise SystemExit("runtime Python LICENSE.txt is missing")
        shutil.copy2(
            runtime_license_src,
            licenses_root / ("Python-%s-LICENSE.txt" % runtime_info["version"]),
        )
        python_license_stats = {"packages": 0, "license_files": 0, "metadata_files": 0}
        for pkg, wheel, license_expr in zip(packages, wheel_paths, package_license_exprs):
            pkg_dir = licenses_root / "python" / _python_license_dir_name(pkg["name"])
            copied = extract_wheel_licenses(wheel, pkg_dir)
            python_license_stats["packages"] += 1
            if copied:
                python_license_stats["license_files"] += len(copied)
            else:
                pkg_dir.mkdir(parents=True, exist_ok=True)
                (pkg_dir / "LICENSE-METADATA.txt").write_text(
                    "Package: %s %s\nDeclared-License: %s\nSource: %s\nSHA256: %s\n"
                    "Note: The pinned wheel contains no separate LICENSE*/COPYING*/NOTICE*/COPYRIGHT* file.\n"
                    % (pkg["name"], pkg["version"], license_expr, pkg.get("url", ""), pkg.get("sha256", "")),
                    encoding="utf-8",
                )
                python_license_stats["metadata_files"] += 1

        # Copy only runtime source/assets needed by the packaged backend.
        src_backend = APP_DIR / "backend" / "warfire_asset_studio"
        dst_backend = staging / "apps" / "warfire_asset_studio" / "backend" / "warfire_asset_studio"
        def ignore_junk(directory: str, names: list[str]) -> set[str]:
            ignored = set()
            for name in names:
                if name in {"__pycache__", ".DS_Store", ".pytest_cache", ".mypy_cache"} or name.endswith((".pyc", ".pyo")):
                    ignored.add(name)
            return ignored
        shutil.copytree(src_backend, dst_backend, ignore=ignore_junk)

        src_resources = APP_DIR / "resources"
        dst_resources = staging / "apps" / "warfire_asset_studio" / "resources"
        shutil.copytree(src_resources, dst_resources, ignore=ignore_junk)

        fixtures = [
            "WarfireAssetStudio/contracts/generation.json",
            "WarfireAssetStudio/examples/mannequin_static.glb",
            "WarfireAssetStudio/examples/mannequin_rig.glb",
            "WarfireAssetStudio/baseline/cases/static.glb",
            "WarfireAssetStudio/baseline/cases/bob_static.glb",
            "tools/art_pipeline/atlas_builder/build_atlases.py",
            "tools/art_pipeline/blender_batch_render/camera_rig.py",
        ]
        for rel in fixtures:
            source = ROOT / rel
            if not source.is_file():
                raise SystemExit("required packaged fixture/tool is missing: %s" % rel)
            target = staging / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

        notices_src = APP_DIR / "THIRD_PARTY_NOTICES.md"
        if not notices_src.is_file():
            raise SystemExit("missing THIRD_PARTY_NOTICES.md")
        shutil.copy2(notices_src, staging / "THIRD_PARTY_NOTICES.md")
        _materialize_cargo_licenses(staging, _cargo_components())

        # A clean standalone import smoke before the payload is copied into Tauri.
        import_env = dict(clean_env)
        import_env.update({"PYTHONPATH": str(staging / "apps" / "warfire_asset_studio" / "backend"), "PYTHONDONTWRITEBYTECODE": "1"})
        import_cmd = [
            str(runtime_python),
            "-P",
            "-c",
            "import fastapi, uvicorn, httpx, PIL, pydantic, pydantic_core, yaml, warfire_asset_studio; print('WAS_RUNTIME_IMPORT_OK')",
        ]
        run_checked(import_cmd, env=import_env, cwd=Path("/"))
        shutil.rmtree(staging / ".package-home", ignore_errors=True)
        shutil.rmtree(staging / ".package-tmp", ignore_errors=True)
        prune_tree(staging, prune_tests=False)
        prune_tree(runtime_site, prune_tests=True)

        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        metadata = {
            "schema_version": 1,
            "app": "Warfire Asset Studio",
            "version": "1.0.0",
            "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "lock_sha256": sha256_file(LOCK_PATH),
            "runtime": runtime_info,
            "packages": packages,
            "python_license_summary": python_license_stats,
            "runtime_sanitize": runtime_sanitize,
            "excluded": [
                ".venv",
                "pyvenv.cfg",
                "__pycache__",
                "*.pyc",
                ".DS_Store",
                "backend/tests",
                "tools/art_pipeline/test_*.py",
            ],
        }
        metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        if output.exists():
            old = output.with_name(output.name + ".old-%s" % os.getpid())
            if old.exists():
                shutil.rmtree(old)
            os.replace(output, old)
            try:
                os.replace(staging, output)
            except Exception:
                os.replace(old, output)
                raise
            shutil.rmtree(old, ignore_errors=True)
        else:
            os.replace(staging, output)
        staging = None
        print("WAS_PAYLOAD_READY %s" % output)
        print("WAS_PAYLOAD_RUNTIME_SHA256 %s" % runtime_info["sha256"])
    finally:
        if staging is not None and staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if extract_dir.exists():
            shutil.rmtree(extract_dir, ignore_errors=True)


def _copy_license_files(source_dir: Path, target_dir: Path) -> list[str]:
    copied: list[str] = []
    if not source_dir.is_dir():
        return copied
    target_dir.mkdir(parents=True, exist_ok=True)
    for candidate in sorted(source_dir.iterdir()):
        if candidate.is_file() and SAFE_LICENSE_RE.search(candidate.name):
            dest = target_dir / candidate.name
            shutil.copy2(candidate, dest)
            copied.append(dest.name)
    return copied


def _python_license_dir_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)


def _npm_license_dir_name(name: str, version: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", "%s-%s" % (name, version))


def _write_npm_license_metadata(target: Path, component: dict[str, Any]) -> None:
    target.mkdir(parents=True, exist_ok=True)
    (target / "LICENSE-METADATA.txt").write_text(
        "Package: %s %s\nDeclared-License: %s\nSource: %s\nIntegrity: %s\n"
        "Note: The installed npm package contains no separate LICENSE*/COPYING*/NOTICE*/COPYRIGHT* file; "
        "the declared SPDX expression above comes from package-lock.json/package.json.\n"
        % (
            component["name"], component["version"], component["license"],
            component.get("url", ""), component.get("integrity", ""),
        ),
        encoding="utf-8",
    )


def _npm_components() -> list[dict]:
    package_lock = APP_DIR / "frontend" / "package-lock.json"
    if not package_lock.is_file():
        return []
    data = json.loads(package_lock.read_text(encoding="utf-8"))
    components: list[dict] = []
    for rel, info in sorted((data.get("packages") or {}).items()):
        if not rel.startswith("node_modules/"):
            continue
        name = rel.split("node_modules/")[-1]
        version = str(info.get("version") or "")
        if not version:
            continue
        pkg_dir = APP_DIR / "frontend" / rel
        pkg_json = pkg_dir / "package.json"
        license_value = info.get("license") or "NOASSERTION"
        if pkg_json.is_file():
            try:
                pj = json.loads(pkg_json.read_text(encoding="utf-8"))
                license_value = pj.get("license") or license_value
            except Exception:
                pass
        try:
            license_expr = _normalize_spdx_expression(str(license_value))
        except ValueError as exc:
            raise SystemExit(
                "npm package %s@%s has an invalid SPDX license expression: %s" % (name, version, exc)
            )
        components.append({
            "ecosystem": "npm",
            "name": name,
            "version": version,
            "license": license_expr,
            "url": info.get("resolved") or "https://registry.npmjs.org/%s/%s" % (name, version),
            "integrity": info.get("integrity") or "",
            "source_dir": str(pkg_dir) if pkg_dir.is_dir() else "",
        })
    return components


def _parse_cargo_lock_packages(lock_file: Path) -> list[dict]:
    packages: list[dict] = []
    current: dict[str, str] = {}

    def flush_current() -> None:
        if current.get("name") and current.get("version") and current.get("source"):
            packages.append(dict(current))

    for line in lock_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped == "[[package]]":
            flush_current()
            current = {}
            continue
        match = re.match(r'^(name|version|source|checksum)\s*=\s*"([^"]*)"', stripped)
        if match:
            current[match.group(1)] = match.group(2)
    flush_current()
    return packages


def _decode_toml_string(raw: str) -> str | None:
    text = raw.strip()
    if text.startswith('"'):
        index = 1
        escaped = False
        end = None
        while index < len(text):
            char = text[index]
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                end = index
                break
            index += 1
        if end is None:
            return None
        remainder = text[end + 1 :].strip()
        if remainder and not remainder.startswith("#"):
            return None
        try:
            value = json.loads(text[: end + 1])
        except (TypeError, ValueError):
            return None
        return value if isinstance(value, str) else None
    if text.startswith("'"):
        end = text.find("'", 1)
        if end < 0:
            return None
        remainder = text[end + 1 :].strip()
        if remainder and not remainder.startswith("#"):
            return None
        return text[1:end]
    return None


def _cargo_toml_package_fields(text: str) -> dict:
    try:
        import tomllib  # type: ignore[import-not-found]
    except ImportError:
        tomllib = None
    if tomllib is not None:
        try:
            data = tomllib.loads(text)
        except Exception as exc:
            raise ValueError("invalid Cargo.toml: %s" % exc)
        package = data.get("package")
        if not isinstance(package, dict):
            raise ValueError("Cargo.toml has no [package] table")
        return {key: package.get(key) for key in ("name", "version", "license", "license-file")}

    # The macOS system Python may be 3.9, so keep a narrow parser for the scalar
    # fields Cargo writes into a published crate's normalized Cargo.toml.
    values: dict[str, str] = {}
    section = ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and "]" in line:
            section = line[1 : line.index("]")].strip()
            continue
        if section != "package" or "=" not in line:
            continue
        raw_key, raw_value = line.split("=", 1)
        key = raw_key.strip().strip('"')
        if key not in {"name", "version", "license", "license-file"}:
            continue
        decoded = _decode_toml_string(raw_value)
        if decoded is not None:
            values[key] = decoded
    return values


def _normalize_spdx_expression(raw: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("empty SPDX license expression")
    value = raw.strip()
    if value.upper() in {"NOASSERTION", "NONE"}:
        raise ValueError("SPDX license is %s" % value)
    # Cargo historically accepted slash-separated disjunctions in crate
    # manifests. Convert that legacy syntax to its documented OR meaning.
    value = re.sub(r"\s*/\s*", " OR ", value)
    tokens: list[str] = []
    position = 0
    for match in SPDX_TOKEN_RE.finditer(value):
        if value[position : match.start()].strip():
            raise ValueError("invalid SPDX token in license expression")
        token = match.group(0)
        if token.upper() in {"AND", "OR", "WITH"}:
            token = token.upper()
        if token.upper() in {"NOASSERTION", "NONE"}:
            raise ValueError("SPDX license expression contains %s" % token.upper())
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
        if token.upper() in {"NOASSERTION", "NONE"}:
            raise ValueError("SPDX license expression contains %s" % token.upper())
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


def _read_crate_archive(archive: Path, name: str, version: str, expected_sha: str) -> dict:
    raw = archive.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    if actual_sha != expected_sha:
        raise ValueError("checksum mismatch: expected %s, got %s" % (expected_sha, actual_sha))
    prefix = "%s-%s" % (name, version)
    manifest_bytes = None
    license_files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tf:
        for member in tf.getmembers():
            member_path = PurePosixPath(member.name)
            parts = member_path.parts
            if member.name.startswith("/") or ".." in parts or not parts:
                raise ValueError("unsafe member path in crate archive: %s" % member.name)
            if parts[0] != prefix:
                raise ValueError("unexpected crate archive root: %s" % member.name)
            if len(parts) != 2 or not member.isfile():
                continue
            extracted = tf.extractfile(member)
            if extracted is None:
                continue
            data = extracted.read()
            if parts[1] == "Cargo.toml":
                manifest_bytes = data
            elif SAFE_LICENSE_RE.search(parts[1]):
                license_files[parts[1]] = data
    if manifest_bytes is None:
        raise ValueError("Cargo.toml missing from crate archive")
    fields = _cargo_toml_package_fields(manifest_bytes.decode("utf-8"))
    if fields.get("name") != name or fields.get("version") != version:
        raise ValueError("crate Cargo.toml name/version does not match Cargo.lock")
    raw_license = fields.get("license")
    if not isinstance(raw_license, str) or not raw_license.strip():
        if fields.get("license-file"):
            raise ValueError("only license-file is declared; no SPDX license expression is available")
        raise ValueError("Cargo.toml has no license declaration")
    normalized = _normalize_spdx_expression(raw_license)
    return {
        "ecosystem": "cargo",
        "name": name,
        "version": version,
        "license": normalized,
        "license_raw": raw_license,
        "url": "https://crates.io/crates/%s/%s" % (name, version),
        "checksum": expected_sha,
        "license_files": sorted(license_files.items()),
    }


def _default_cargo_home() -> Path:
    configured = os.environ.get("CARGO_HOME")
    return Path(configured).expanduser() if configured else Path.home() / ".cargo"


def _inspect_cargo_components(cargo_lock_file: Path, cargo_home: Path | None = None) -> tuple[list[dict], list[str]]:
    if not cargo_lock_file.is_file():
        return [], ["Cargo.lock not found: %s" % cargo_lock_file]
    locked = _parse_cargo_lock_packages(cargo_lock_file)
    if not locked:
        return [], ["Cargo.lock contains no third-party packages"]
    home = cargo_home.expanduser() if cargo_home is not None else _default_cargo_home()
    cache_root = home / "registry" / "cache"
    cache_dirs = sorted(path for path in cache_root.iterdir() if path.is_dir()) if cache_root.is_dir() else []
    wanted = {"%s-%s" % (pkg["name"], pkg["version"]): pkg for pkg in locked}
    archives: dict[str, list[Path]] = {key: [] for key in wanted}
    for cache_dir in cache_dirs:
        for candidate in sorted(cache_dir.glob("*.crate")):
            key = candidate.name[:-6]
            if key in archives:
                archives[key].append(candidate)

    components: list[dict] = []
    issues: list[str] = []
    for pkg in sorted(locked, key=lambda item: (item["name"], item["version"])):
        name = pkg["name"]
        version = pkg["version"]
        label = "%s@%s" % (name, version)
        source = pkg["source"]
        checksum = pkg.get("checksum", "")
        if not source.startswith("registry+"):
            issues.append("%s: unsupported non-registry Cargo source %s" % (label, source))
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", checksum):
            issues.append("%s: Cargo.lock checksum is missing or invalid" % label)
            continue
        candidates = archives.get("%s-%s" % (name, version), [])
        if not candidates:
            issues.append("%s: verified Cargo registry archive is not cached" % label)
            continue
        component = None
        failures: list[str] = []
        for archive in candidates:
            try:
                component = _read_crate_archive(archive, name, version, checksum)
                break
            except Exception as exc:
                failures.append("%s: %s" % (archive, exc))
        if component is None:
            issues.append("%s: %s" % (label, "; ".join(failures)))
            continue
        components.append(component)
    return components, issues


def _cargo_components() -> list[dict]:
    lock_file = APP_DIR / "src-tauri" / "Cargo.lock"
    components, issues = _inspect_cargo_components(lock_file)
    if issues:
        details = "\n".join("  - %s" % issue for issue in issues)
        raise SystemExit(
            "Cargo license metadata is incomplete (%d issue(s)).\n%s\n"
            "Run `cargo fetch --locked --manifest-path %s` while online to populate the "
            "checksum-verified registry cache, then rerun packaging offline. Packaging "
            "refuses to emit NOASSERTION for unresolved crates."
            % (len(issues), details, APP_DIR / "src-tauri" / "Cargo.toml")
        )
    return components


def _cargo_license_dir_name(name: str, version: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", "%s-%s" % (name, version))


def _materialize_cargo_licenses(was: Path, components: list[dict]) -> dict:
    target_root = was / "licenses" / "rust"
    if target_root.exists():
        shutil.rmtree(target_root)
    target_root.mkdir(parents=True)
    license_count = 0
    metadata_count = 0
    for component in components:
        target = target_root / _cargo_license_dir_name(component["name"], component["version"])
        target.mkdir(parents=True, exist_ok=True)
        files = component.get("license_files") or []
        for filename, data in files:
            safe_name = Path(filename).name
            (target / safe_name).write_bytes(data)
            license_count += 1
        if not files:
            metadata = (
                "Crate: %s %s\n"
                "Declared-License: %s\n"
                "Provenance: Cargo.toml from checksum-verified Cargo registry archive (%s)\n"
                "Note: The checksum-verified upstream crate archive contains no separate LICENSE*/COPYING*/NOTICE*/COPYRIGHT* file; "
                "this declaration is preserved as license evidence.\n"
            ) % (
                component["name"],
                component["version"],
                component["license"],
                component["checksum"],
            )
            (target / "LICENSE-METADATA.txt").write_text(metadata, encoding="utf-8")
            metadata_count += 1
    return {"crates": len(components), "license_files": license_count, "metadata_files": metadata_count}


def _spdx_id(prefix: str, name: str, version: str, index: int) -> str:
    safe = re.sub(r"[^A-Za-z0-9.-]", "-", "%s-%s" % (name, version))
    return "SPDXRef-%s-%s-%d" % (prefix, safe[:120], index)


def _cargo_spdx_package(pkg: dict, index: int) -> dict:
    package = {
        "SPDXID": _spdx_id("Cargo", pkg["name"], pkg["version"], index),
        "name": pkg["name"],
        "versionInfo": pkg["version"],
        "downloadLocation": pkg.get("url") or "NOASSERTION",
        "filesAnalyzed": False,
        "licenseConcluded": pkg["license"],
        "licenseDeclared": pkg["license"],
        "copyrightText": "See bundled license evidence under licenses/rust/%s" % _cargo_license_dir_name(pkg["name"], pkg["version"]),
        "primaryPackagePurpose": "LIBRARY",
    }
    if pkg.get("checksum"):
        package["checksums"] = [{"algorithm": "SHA256", "checksumValue": pkg["checksum"]}]
    return package


def _python_license_stats(was: Path, packages: list[dict]) -> dict[str, int]:
    root = was / "licenses" / "python"
    stats = {"packages": len(packages), "license_files": 0, "metadata_files": 0}
    for pkg in packages:
        pkg_dir = root / _python_license_dir_name(str(pkg.get("name") or ""))
        if not pkg_dir.is_dir():
            continue
        files = [path for path in pkg_dir.rglob("*") if path.is_file() and path.stat().st_size > 0]
        metadata_files = [path for path in files if path.name == "LICENSE-METADATA.txt"]
        license_files = [path for path in files if path.name != "LICENSE-METADATA.txt"]
        stats["license_files"] += len(license_files)
        stats["metadata_files"] += len(metadata_files)
    return stats


def finalize_bundle(bundle: Path, metadata_path: Path) -> None:
    was = bundle / "Contents" / "Resources" / "was"
    if not was.is_dir():
        raise SystemExit("bundle payload directory missing: %s" % was)
    prune_tree(was, prune_tests=False)
    # Only payload code can have test directories in the final app; third-party site-packages should be clean too.
    site = was / "runtime" / "python" / "lib" / "python3.13" / "site-packages"
    if site.is_dir():
        prune_tree(site, prune_tests=True)
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    runtime = metadata["runtime"]
    packages = metadata["packages"]
    try:
        runtime_license_expr = _normalize_spdx_expression(str(runtime.get("license") or ""))
    except ValueError as exc:
        raise SystemExit("Python runtime has an invalid SPDX license expression: %s" % exc)
    package_license_exprs = []
    for pkg in packages:
        try:
            package_license_exprs.append(_normalize_spdx_expression(str(pkg.get("license") or "")))
        except ValueError as exc:
            raise SystemExit(
                "Python package %s@%s has an invalid SPDX license expression: %s"
                % (pkg.get("name"), pkg.get("version"), exc)
            )
    # Re-run the cleanup in finalize so payloads prepared by older tooling are
    # also stripped before SBOM/manifest sealing; remaining leaks still abort.
    finalize_sanitize = sanitize_runtime_host_paths(was / "runtime")
    prepare_sanitize = metadata.get("runtime_sanitize")
    runtime_sanitize = {
        key: finalize_sanitize[key] + (int(prepare_sanitize.get(key, 0)) if isinstance(prepare_sanitize, dict) else 0)
        for key in finalize_sanitize
    }

    # Copy project notices and machine-readable lock files into the bundle.
    credits = APP_DIR / "THIRD_PARTY_NOTICES.md"
    if credits.is_file():
        shutil.copy2(credits, was / "THIRD_PARTY_NOTICES.md")
    locks_dir = was / "package-locks"
    locks_dir.mkdir(parents=True, exist_ok=True)
    for name, source in (
        ("package_runtime_lock.json", LOCK_PATH),
        ("package-lock.json", APP_DIR / "frontend" / "package-lock.json"),
        ("Cargo.lock", APP_DIR / "src-tauri" / "Cargo.lock"),
    ):
        if source.is_file():
            shutil.copy2(source, locks_dir / name)

    cargo_components = _cargo_components()
    npm_components = _npm_components()
    licenses_root = was / "licenses"
    js_root = licenses_root / "javascript"
    if js_root.exists():
        shutil.rmtree(js_root)
    js_root.mkdir(parents=True, exist_ok=True)
    npm_license_stats = {"packages": 0, "license_files": 0, "metadata_files": 0}
    npm_license_dirs: dict[int, str] = {}
    for index, component in enumerate(npm_components):
        target = js_root / _npm_license_dir_name(component["name"], component["version"])
        source_dir = Path(component["source_dir"]) if component.get("source_dir") else None
        copied = _copy_license_files(source_dir, target) if source_dir else []
        npm_license_stats["packages"] += 1
        if copied:
            npm_license_stats["license_files"] += len(copied)
        else:
            _write_npm_license_metadata(target, component)
            npm_license_stats["metadata_files"] += 1
        npm_license_dirs[index] = target.name
    cargo_license_stats = _materialize_cargo_licenses(was, cargo_components)

    app_id = "SPDXRef-Package-WarfireAssetStudio"
    runtime_id = "SPDXRef-Package-PythonRuntime"
    spdx_packages = [
        {
            "SPDXID": app_id,
            "name": "Warfire Asset Studio",
            "versionInfo": metadata.get("version", "1.0.0"),
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": "LicenseRef-Warfire-Internal",
            "copyrightText": "Copyright Warfire Project",
            "primaryPackagePurpose": "APPLICATION",
        },
        {
            "SPDXID": runtime_id,
            "name": "CPython (python-build-standalone)",
            "versionInfo": runtime["version"],
            "downloadLocation": runtime["url"],
            "filesAnalyzed": False,
            "checksums": [{"algorithm": "SHA256", "checksumValue": runtime["sha256"]}],
            "licenseConcluded": runtime_license_expr,
            "licenseDeclared": runtime_license_expr,
            "copyrightText": "Python Software Foundation and contributors",
            "primaryPackagePurpose": "RUNTIME",
            "externalRefs": [
                {"referenceCategory": "PACKAGE-MANAGER", "referenceType": "purl", "referenceLocator": "pkg:github/astral-sh/python-build-standalone@%s" % runtime["release"]}
            ],
        },
    ]
    relationships = [{"spdxElementId": "SPDXRef-DOCUMENT", "relationshipType": "DESCRIBES", "relatedSpdxElement": app_id},
                     {"spdxElementId": app_id, "relationshipType": "DEPENDS_ON", "relatedSpdxElement": runtime_id}]
    for index, pkg in enumerate(packages):
        spdx_id = _spdx_id("Py", pkg["name"], pkg["version"], index)
        license_expr = package_license_exprs[index]
        spdx_packages.append({
            "SPDXID": spdx_id,
            "name": pkg["name"],
            "versionInfo": pkg["version"],
            "downloadLocation": pkg["url"],
            "filesAnalyzed": False,
            "checksums": [{"algorithm": "SHA256", "checksumValue": pkg["sha256"]}],
            "licenseConcluded": license_expr,
            "licenseDeclared": license_expr,
            "copyrightText": "See bundled license evidence under licenses/python/%s" % _python_license_dir_name(pkg["name"]),
            "primaryPackagePurpose": "LIBRARY",
            "externalRefs": [
                {"referenceCategory": "PACKAGE-MANAGER", "referenceType": "purl", "referenceLocator": "pkg:pypi/%s@%s" % (pkg["name"], pkg["version"])}
            ],
        })
        relationships.append({"spdxElementId": runtime_id, "relationshipType": "CONTAINS", "relatedSpdxElement": spdx_id})
    for index, pkg in enumerate(npm_components):
        spdx_id = _spdx_id("Npm", pkg["name"], pkg["version"], index)
        try:
            npm_license_expr = _normalize_spdx_expression(str(pkg.get("license") or ""))
        except ValueError as exc:
            raise SystemExit(
                "npm package %s@%s has an invalid SPDX license expression: %s"
                % (pkg.get("name"), pkg.get("version"), exc)
            )
        package = {
            "SPDXID": spdx_id,
            "name": pkg["name"],
            "versionInfo": pkg["version"],
            "downloadLocation": pkg.get("url") or "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": npm_license_expr,
            "licenseDeclared": npm_license_expr,
            "copyrightText": "See bundled license evidence under licenses/javascript/%s" % npm_license_dirs.get(index, _npm_license_dir_name(pkg["name"], pkg["version"])),
            "comment": "License evidence is a bundled upstream license file or LICENSE-METADATA.txt when the installed package ships none.",
            "primaryPackagePurpose": "LIBRARY",
        }
        integrity = pkg.get("integrity") or ""
        if integrity.startswith("sha512-"):
            try:
                digest = base64.b64decode(integrity.split("-", 1)[1]).hex()
                package["checksums"] = [{"algorithm": "SHA512", "checksumValue": digest}]
            except Exception:
                pass
        spdx_packages.append(package)
        relationships.append({"spdxElementId": app_id, "relationshipType": "DEPENDS_ON", "relatedSpdxElement": spdx_id})
    for index, pkg in enumerate(cargo_components):
        package = _cargo_spdx_package(pkg, index)
        spdx_packages.append(package)
        relationships.append({"spdxElementId": app_id, "relationshipType": "DEPENDS_ON", "relatedSpdxElement": package["SPDXID"]})

    sbom = {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": "Warfire-Asset-Studio-1.0.0",
        "documentNamespace": "https://warfire.local/spdx/warfire-asset-studio-1.0.0",
        "creationInfo": {
            "created": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "creators": ["Tool: warfire-package-payload-1.0"],
        },
        "packages": spdx_packages,
        "relationships": relationships,
        "annotations": [{
            "annotationDate": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "annotationType": "OTHER",
            "annotator": "Tool: warfire-package-payload-1.0",
            "comment": "Python runtime archive and wheels are pinned by SHA-256 in scripts/package_runtime_lock.json; frontend and Rust lockfiles are bundled under package-locks/.",
        }],
    }
    python_license_stats = metadata.get("python_license_summary")
    if not isinstance(python_license_stats, dict):
        python_license_stats = _python_license_stats(was, packages)
    manifest = {
        "schema_version": 1,
        "app": metadata["app"],
        "version": metadata["version"],
        "runtime": {"name": runtime["name"], "version": runtime["version"], "release": runtime["release"], "sha256": runtime["sha256"], "filename": runtime["filename"]},
        "python_packages": [{"name": p["name"], "version": p["version"], "sha256": p["sha256"]} for p in packages],
        "package_locks": sorted(p.name for p in locks_dir.iterdir() if p.is_file()),
        "runtime_license": "licenses/Python-%s-LICENSE.txt" % runtime["version"],
        "license_summary": {
            "python": python_license_stats,
            "javascript": npm_license_stats,
            "rust": cargo_license_stats,
        },
        "runtime_sanitize": runtime_sanitize,
    }
    (was / "SBOM.spdx.json").write_text(json.dumps(sbom, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (was / "PACKAGE_MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("WAS_BUNDLE_FINALIZED packages=%d" % len(spdx_packages))
    print("WAS_CARGO_LICENSES crates=%d files=%d metadata_only=%d" % (
        cargo_license_stats["crates"], cargo_license_stats["license_files"], cargo_license_stats["metadata_files"]
    ))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    prep.add_argument("--metadata", type=Path, default=DEFAULT_METADATA)
    prep.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    final = sub.add_parser("finalize")
    final.add_argument("--bundle", type=Path, required=True)
    final.add_argument("--metadata", type=Path, default=DEFAULT_METADATA)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare_payload(args.output.expanduser().resolve(), args.metadata.expanduser().resolve(), args.cache.expanduser().resolve())
    else:
        finalize_bundle(args.bundle.expanduser().resolve(), args.metadata.expanduser().resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
