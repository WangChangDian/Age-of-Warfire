#!/usr/bin/env python3
"""Regression tests for package SPDX/license evidence, host-path hygiene, and package_verify gating."""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
SCRIPTS = APP_DIR / "scripts"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


PAYLOAD = load_module("package_payload_r3_test", SCRIPTS / "package_payload.py")
VERIFY = load_module("package_verify_r3_test", SCRIPTS / "package_verify.py")

FIXTURE_NPM_INTEGRITY = "sha512-" + base64.b64encode(bytes(range(64))).decode("ascii")
FIXTURE_NPM_SHA512 = bytes(range(64)).hex()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_crate_archive(
    cache_dir: Path,
    name: str,
    version: str,
    *,
    license_value: str | None = "MIT OR Apache-2.0",
    license_file: str | None = None,
    license_files: dict | None = None,
    tamper: bool = False,
) -> str:
    cache_dir.mkdir(parents=True, exist_ok=True)
    prefix = "%s-%s" % (name, version)
    manifest_lines = [
        "[package]",
        "name = %s" % json.dumps(name),
        "version = %s" % json.dumps(version),
        'edition = "2021"',
    ]
    if license_value is not None:
        manifest_lines.append("license = %s" % json.dumps(license_value))
    if license_file is not None:
        manifest_lines.append("license-file = %s" % json.dumps(license_file))
    archive_path = cache_dir / (prefix + ".crate")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tf:
        entries = [("Cargo.toml", ("\n".join(manifest_lines) + "\n").encode("utf-8"))]
        entries.extend((filename, data.encode("utf-8")) for filename, data in sorted((license_files or {}).items()))
        for filename, data in entries:
            info = tarfile.TarInfo(prefix + "/" + filename)
            info.size = len(data)
            info.mode = 0o644
            info.mtime = 0
            tf.addfile(info, io.BytesIO(data))
    raw = buffer.getvalue()
    checksum = sha256_bytes(raw)
    if tamper:
        raw = raw[:-1] + bytes([raw[-1] ^ 0x01])
    archive_path.write_bytes(raw)
    return checksum


def write_lock(path: Path, entries: list[tuple[str, str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["version = 4", ""]
    for name, version, checksum in entries:
        lines.extend([
            "[[package]]",
            "name = %s" % json.dumps(name),
            "version = %s" % json.dumps(version),
            'source = "registry+https://github.com/rust-lang/crates.io-index"',
            "checksum = %s" % json.dumps(checksum),
            "",
        ])
    path.write_text("\n".join(lines), encoding="utf-8")


def inspect_single(license_value: str | None, *, license_file: str | None = None, tamper: bool = False, archive: bool = True):
    with tempfile.TemporaryDirectory(prefix="was-cargo-license-negative-") as temp:
        root = Path(temp)
        cache_dir = root / "cargo" / "registry" / "cache" / "test-index"
        if archive:
            checksum = make_crate_archive(
                cache_dir,
                "bad-crate",
                "1.0.0",
                license_value=license_value,
                license_file=license_file,
                tamper=tamper,
            )
        else:
            checksum = "a" * 64
        lock = root / "Cargo.lock"
        write_lock(lock, [("bad-crate", "1.0.0", checksum)])
        return PAYLOAD._inspect_cargo_components(lock, root / "cargo")


def test_synthetic_cargo_licenses() -> str:
    with tempfile.TemporaryDirectory(prefix="was-cargo-license-synthetic-") as temp:
        root = Path(temp)
        cache_dir = root / "cargo" / "registry" / "cache" / "test-index"
        entries = [
            (
                "alpha",
                "1.2.3",
                make_crate_archive(
                    cache_dir,
                    "alpha",
                    "1.2.3",
                    license_value="MIT OR Apache-2.0",
                    license_files={
                        "LICENSE-MIT": "MIT fixture text\n",
                        "LICENSE-APACHE": "Apache fixture text\n",
                    },
                ),
            ),
            (
                "legacy-slash",
                "0.4.0",
                make_crate_archive(
                    cache_dir,
                    "legacy-slash",
                    "0.4.0",
                    license_value="MIT/Apache-2.0",
                    license_files={},
                ),
            ),
            (
                "compound",
                "2.0.0+build.1",
                make_crate_archive(
                    cache_dir,
                    "compound",
                    "2.0.0+build.1",
                    license_value="BSD-3-Clause AND MIT",
                    license_files={"COPYING": "Compound fixture text\n"},
                ),
            ),
        ]
        lock = root / "Cargo.lock"
        write_lock(lock, entries)
        components, issues = PAYLOAD._inspect_cargo_components(lock, root / "cargo")
        assert not issues, issues
        assert [item["license"] for item in components] == [
            "MIT OR Apache-2.0",
            "BSD-3-Clause AND MIT",
            "MIT OR Apache-2.0",
        ]
        was = root / "was"
        stats = PAYLOAD._materialize_cargo_licenses(was, components)
        assert stats == {"crates": 3, "license_files": 3, "metadata_files": 1}, stats
        rust_root = was / "licenses" / "rust"
        for component in components:
            crate_dir = rust_root / PAYLOAD._cargo_license_dir_name(component["name"], component["version"])
            files = [path for path in crate_dir.iterdir() if path.is_file() and path.stat().st_size > 0]
            assert files, crate_dir
            package = PAYLOAD._cargo_spdx_package(component, 0)
            assert package["licenseDeclared"] == component["license"]
            assert package["licenseConcluded"] == component["license"]
            assert package["SPDXID"].startswith("SPDXRef-Cargo-")
            assert "NOASSERTION" not in package["licenseDeclared"]
        metadata_file = rust_root / "legacy-slash-0.4.0" / "LICENSE-METADATA.txt"
        assert metadata_file.is_file()
        metadata_text = metadata_file.read_text(encoding="utf-8")
        assert "Declared-License: MIT OR Apache-2.0" in metadata_text
        assert "checksum-verified Cargo registry archive" in metadata_text
        for bad_expression in (
            "NOASSERTION",
            "NONE",
            "MIT OR NOASSERTION",
            "Apache-2.0 AND NONE",
            "(MIT OR NOASSERTION)",
            "MIT WITH NOASSERTION",
            "MIT WITH NONE",
            "MIT/Apache-2.0/NONE",
        ):
            try:
                PAYLOAD._normalize_spdx_expression(bad_expression)
            except ValueError:
                pass
            else:
                raise AssertionError("embedded NOASSERTION/NONE was accepted: %s" % bad_expression)
        for good_expression in (
            "MIT",
            "MIT OR Apache-2.0",
            "(MIT OR Apache-2.0) AND BSD-3-Clause",
            "GPL-2.0-only WITH Classpath-exception-2.0",
            "LicenseRef-Warfire-Internal",
        ):
            assert PAYLOAD._normalize_spdx_expression(good_expression)
    return "PASS synthetic_materialize licenses=3 metadata_only=1 sbom_fields=spdx"


def assert_inspect_issue(label: str, predicate, **kwargs) -> str:
    components, issues = inspect_single(**kwargs)
    assert not components, (label, components)
    assert len(issues) == 1, (label, issues)
    if not predicate(issues[0]):
        raise AssertionError("%s: unexpected issue: %s" % (label, issues[0]))
    return "PASS %-24s explicit_failure=yes" % label


def test_cargo_failure_modes() -> list[str]:
    results = [
        assert_inspect_issue("missing_archive", lambda text: "not cached" in text, license_value="MIT", archive=False),
        assert_inspect_issue("checksum_mismatch", lambda text: "checksum mismatch" in text, license_value="MIT", tamper=True),
        assert_inspect_issue("missing_license", lambda text: "no license declaration" in text, license_value=None),
        assert_inspect_issue("license_file_only", lambda text: "only license-file" in text, license_value=None, license_file="LICENSE"),
        assert_inspect_issue("invalid_expression", lambda text: "invalid SPDX" in text, license_value="MIT OR"),
        assert_inspect_issue("noassertion_rejected", lambda text: "NOASSERTION" in text, license_value="NOASSERTION"),
        assert_inspect_issue("embedded_noassertion", lambda text: "NOASSERTION" in text, license_value="MIT OR NOASSERTION"),
        assert_inspect_issue("embedded_none", lambda text: "NONE" in text, license_value="MIT AND NONE"),
        assert_inspect_issue("with_noassertion", lambda text: "NOASSERTION" in text, license_value="MIT WITH NOASSERTION"),
    ]
    with tempfile.TemporaryDirectory(prefix="was-cargo-strict-") as temp:
        root = Path(temp)
        app = root / "apps" / "warfire_asset_studio"
        (app / "src-tauri").mkdir(parents=True)
        checksum = make_crate_archive(root / "empty-cache" / "registry" / "cache" / "x", "one", "1.0.0", license_value="MIT")
        write_lock(app / "src-tauri" / "Cargo.lock", [("one", "1.0.0", checksum), ("two", "2.0.0", "b" * 64)])
        old_app_dir = PAYLOAD.APP_DIR
        old_cargo_home = os.environ.get("CARGO_HOME")
        try:
            PAYLOAD.APP_DIR = app
            os.environ["CARGO_HOME"] = str(root / "empty-cache")
            try:
                PAYLOAD._cargo_components()
            except SystemExit as exc:
                message = str(exc)
                assert "Cargo license metadata is incomplete" in message, message
                assert "two@2.0.0" in message, message
                assert "cargo fetch --locked" in message, message
            else:
                raise AssertionError("strict _cargo_components unexpectedly succeeded")
        finally:
            PAYLOAD.APP_DIR = old_app_dir
            if old_cargo_home is None:
                os.environ.pop("CARGO_HOME", None)
            else:
                os.environ["CARGO_HOME"] = old_cargo_home
    results.append("PASS strict_resolver         explicit_failure=yes no_sbom_fallback")
    return results


def test_spdx_token_validation_matrix() -> list[str]:
    bad_expressions = (
        "NOASSERTION",
        "NONE",
        "MIT OR NOASSERTION",
        "MIT AND NONE",
        "(NOASSERTION)",
        "MIT WITH NOASSERTION",
        "MIT WITH NONE",
    )
    good_expressions = (
        "MIT",
        "MIT OR Apache-2.0",
        "(MIT OR Apache-2.0) AND BSD-3-Clause",
        "GPL-2.0-only WITH Classpath-exception-2.0",
        "LicenseRef-Warfire-Internal",
    )
    payload_rejected = 0
    for expression in bad_expressions:
        try:
            PAYLOAD._normalize_spdx_expression(expression)
        except ValueError:
            payload_rejected += 1
        else:
            raise AssertionError("payload accepted embedded SPDX sentinel: %s" % expression)
    try:
        PAYLOAD._normalize_spdx_expression("MIT/Apache-2.0/NONE")
    except ValueError as exc:
        assert "NONE" in str(exc), str(exc)
        payload_rejected += 1
    else:
        raise AssertionError("payload accepted legacy slash expression containing NONE")
    for expression in good_expressions:
        assert PAYLOAD._normalize_spdx_expression(expression)

    verify_rejected = 0
    for expression in bad_expressions:
        try:
            VERIFY.validate_spdx_expression(expression)
        except ValueError:
            verify_rejected += 1
        else:
            raise AssertionError("verifier accepted embedded SPDX sentinel: %s" % expression)
    for expression in good_expressions:
        assert VERIFY.validate_spdx_expression(expression)

    def npm_rejection(lock_license: str, package_json_license: str | None) -> str:
        with tempfile.TemporaryDirectory(prefix="was-npm-spdx-negative-") as temp:
            app = Path(temp) / "app"
            pkg_dir = app / "frontend" / "node_modules" / "bad-npm"
            pkg_dir.mkdir(parents=True)
            if package_json_license is not None:
                (pkg_dir / "package.json").write_text(
                    json.dumps({"name": "bad-npm", "version": "1.0.0", "license": package_json_license}),
                    encoding="utf-8",
                )
            (app / "frontend" / "package-lock.json").write_text(json.dumps({
                "packages": {
                    "node_modules/bad-npm": {
                        "version": "1.0.0",
                        "license": lock_license,
                        "resolved": "https://registry.npmjs.org/bad-npm/-/bad-npm-1.0.0.tgz",
                        "integrity": FIXTURE_NPM_INTEGRITY,
                    }
                }
            }), encoding="utf-8")
            old_app_dir = PAYLOAD.APP_DIR
            try:
                PAYLOAD.APP_DIR = app
                try:
                    PAYLOAD._npm_components()
                except SystemExit as exc:
                    message = str(exc)
                    assert "bad-npm@1.0.0" in message, message
                    return message
                else:
                    raise AssertionError("npm component accepted invalid SPDX license")
            finally:
                PAYLOAD.APP_DIR = old_app_dir

    package_json_message = npm_rejection("MIT", "MIT OR NOASSERTION")
    assert "NOASSERTION" in package_json_message, package_json_message
    lock_message = npm_rejection("NONE", None)
    assert "NONE" in lock_message, lock_message

    with tempfile.TemporaryDirectory(prefix="was-npm-spdx-positive-") as temp:
        app = Path(temp) / "app"
        pkg_dir = app / "frontend" / "node_modules" / "good-npm"
        pkg_dir.mkdir(parents=True)
        (app / "frontend" / "package-lock.json").write_text(json.dumps({
            "packages": {
                "node_modules/good-npm": {
                    "version": "1.0.0",
                    "license": "MIT OR Apache-2.0",
                    "resolved": "https://registry.npmjs.org/good-npm/-/good-npm-1.0.0.tgz",
                    "integrity": FIXTURE_NPM_INTEGRITY,
                }
            }
        }), encoding="utf-8")
        old_app_dir = PAYLOAD.APP_DIR
        try:
            PAYLOAD.APP_DIR = app
            components = PAYLOAD._npm_components()
        finally:
            PAYLOAD.APP_DIR = old_app_dir
        assert len(components) == 1 and components[0]["license"] == "MIT OR Apache-2.0", components

    return [
        "PASS payload_spdx_tokens     rejected=%d valid=%d" % (payload_rejected, len(good_expressions)),
        "PASS verifier_spdx_tokens    rejected=%d valid=%d" % (verify_rejected, len(good_expressions)),
        "PASS npm_spdx_rejected       package_json_and_lock=yes",
        "PASS npm_spdx_accepted       expression=MIT OR Apache-2.0",
    ]


def test_real_lock_and_cache_coverage() -> tuple[str, list[dict], list[str]]:
    lock = APP_DIR / "src-tauri" / "Cargo.lock"
    cargo_home = Path(os.environ.get("CARGO_HOME") or (Path.home() / ".cargo"))
    components, issues = PAYLOAD._inspect_cargo_components(lock, cargo_home)
    total = len(components) + len(issues)
    assert total == 377, "expected 377 locked third-party Cargo crates, got %d" % total
    assert components, "no cached Cargo licenses could be inspected"
    with tempfile.TemporaryDirectory(prefix="was-real-cargo-licenses-") as temp:
        stats = PAYLOAD._materialize_cargo_licenses(Path(temp), components)
        assert stats["crates"] == len(components)
        rust_root = Path(temp) / "licenses" / "rust"
        empty_dirs = [path for path in rust_root.iterdir() if not any(item.is_file() and item.stat().st_size > 0 for item in path.rglob("*"))]
        assert not empty_dirs, empty_dirs[:5]

    runtime_lock = json.loads((SCRIPTS / "package_runtime_lock.json").read_text(encoding="utf-8"))
    npm_lock = json.loads((APP_DIR / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    npm_count = sum(
        1 for rel, info in npm_lock.get("packages", {}).items()
        if rel.startswith("node_modules/") and info.get("version")
    )
    expected_total = 2 + len(runtime_lock["packages"]) + npm_count + 377
    assert expected_total == 514, "SBOM package-count formula changed: %d" % expected_total
    return (
        "PASS real_cache_coverage      resolved=%d total=377 missing=%d sbom_expected=514" % (len(components), len(issues)),
        components,
        issues,
    )


def test_finalize_integration() -> list[str]:
    results: list[str] = []
    with tempfile.TemporaryDirectory(prefix="was-finalize-integration-") as temp:
        root = Path(temp)
        app_dir = root / "app"
        scripts = app_dir / "scripts"
        scripts.mkdir(parents=True)
        (app_dir / "THIRD_PARTY_NOTICES.md").write_text("third-party notice fixture\n", encoding="utf-8")
        runtime_lock = scripts / "package_runtime_lock.json"
        runtime_lock.write_text("{}\n", encoding="utf-8")
        cache_dir = root / "cargo" / "registry" / "cache" / "test-index"
        checksum = make_crate_archive(
            cache_dir,
            "demo-crate",
            "1.0.0",
            license_value="MIT/Apache-2.0",
            license_files={"LICENSE-MIT": "MIT fixture text\n"},
        )
        write_lock(app_dir / "src-tauri" / "Cargo.lock", [("demo-crate", "1.0.0", checksum)])
        npm_dir = app_dir / "frontend" / "node_modules" / "demo-npm"
        npm_dir.mkdir(parents=True)
        (npm_dir / "package.json").write_text(json.dumps({"name": "demo-npm", "version": "1.2.3", "license": "MIT"}), encoding="utf-8")
        (npm_dir / "LICENSE").write_text("npm fixture text\n", encoding="utf-8")
        npm_lock = app_dir / "frontend" / "package-lock.json"
        npm_lock.write_text(json.dumps({
            "packages": {
                "": {"name": "fixture", "version": "1.0.0"},
                "node_modules/demo-npm": {"version": "1.2.3", "resolved": "https://registry.npmjs.org/demo-npm/-/demo-npm-1.2.3.tgz"},
            }
        }), encoding="utf-8")
        bundle = root / "Fixture.app"
        was = bundle / "Contents" / "Resources" / "was"
        (was / "runtime" / "python" / "lib" / "python3.13" / "site-packages").mkdir(parents=True)
        python_license_dir = was / "licenses" / "python" / "demo-py"
        python_license_dir.mkdir(parents=True)
        (python_license_dir / "LICENSE").write_text("Python demo license fixture\n", encoding="utf-8")
        metadata = root / "package_metadata.json"
        metadata_payload = {
            "schema_version": 1,
            "app": "Warfire Asset Studio",
            "version": "1.0.0",
            "runtime": {
                "name": "python-build-standalone",
                "version": "3.13.18",
                "release": "20261215",
                "sha256": "a" * 64,
                "filename": "runtime.tar.gz",
                "url": "https://example.invalid/runtime.tar.gz",
                "license": "PSF-2.0",
            },
            "packages": [{
                "name": "demo-py",
                "version": "1.0.0",
                "sha256": "b" * 64,
                "url": "https://example.invalid/demo-py.whl",
                "license": "MIT",
            }],
            "python_license_summary": {"packages": 1, "license_files": 1, "metadata_files": 0},
        }
        metadata.write_text(json.dumps(metadata_payload), encoding="utf-8")
        old_app_dir = PAYLOAD.APP_DIR
        old_lock_path = PAYLOAD.LOCK_PATH
        old_cargo_home = os.environ.get("CARGO_HOME")
        try:
            PAYLOAD.APP_DIR = app_dir
            PAYLOAD.LOCK_PATH = runtime_lock
            os.environ["CARGO_HOME"] = str(root / "cargo")
            PAYLOAD.finalize_bundle(bundle, metadata)
            sbom = json.loads((was / "SBOM.spdx.json").read_text(encoding="utf-8"))
            assert len(sbom["packages"]) == 5, len(sbom["packages"])
            cargo = [pkg for pkg in sbom["packages"] if pkg.get("SPDXID", "").startswith("SPDXRef-Cargo-")]
            assert len(cargo) == 1
            assert cargo[0]["licenseDeclared"] == "MIT OR Apache-2.0"
            assert cargo[0]["licenseConcluded"] == "MIT OR Apache-2.0"
            python_pkg = next(pkg for pkg in sbom["packages"] if pkg.get("SPDXID", "").startswith("SPDXRef-Py-"))
            assert python_pkg["licenseDeclared"] == "MIT" and python_pkg["licenseConcluded"] == "MIT"
            assert (was / "licenses" / "rust" / "demo-crate-1.0.0" / "LICENSE-MIT").is_file()
            assert (was / "licenses" / "javascript" / "demo-npm-1.2.3" / "LICENSE").is_file()
            assert (was / "THIRD_PARTY_NOTICES.md").is_file()
            assert (was / "package-locks" / "Cargo.lock").is_file()
            assert (was / "package-locks" / "package-lock.json").is_file()
            manifest = json.loads((was / "PACKAGE_MANIFEST.json").read_text(encoding="utf-8"))
            assert manifest["license_summary"]["python"]["packages"] == 1
            assert manifest["license_summary"]["javascript"] == {"packages": 1, "license_files": 1, "metadata_files": 0}
            assert manifest["license_summary"]["rust"]["crates"] == 1
            assert manifest["runtime_sanitize"]["removed_console_scripts"] == 0
            results.append("PASS finalize_integration     packages=5 cargo_spdx=2 rust_files=present")

            bad_python_metadata = json.loads(json.dumps(metadata_payload))
            bad_python_metadata["packages"][0]["license"] = "MIT OR NOASSERTION"
            metadata.write_text(json.dumps(bad_python_metadata), encoding="utf-8")
            try:
                PAYLOAD.finalize_bundle(bundle, metadata)
            except SystemExit as exc:
                message = str(exc)
                assert "demo-py@1.0.0" in message and "NOASSERTION" in message, message
                results.append("PASS finalize_python_spdx   rejected=yes token=NOASSERTION")
            else:
                raise AssertionError("finalize accepted Python package NOASSERTION token")

            bad_runtime_metadata = json.loads(json.dumps(metadata_payload))
            bad_runtime_metadata["runtime"]["license"] = "NONE"
            metadata.write_text(json.dumps(bad_runtime_metadata), encoding="utf-8")
            try:
                PAYLOAD.finalize_bundle(bundle, metadata)
            except SystemExit as exc:
                message = str(exc)
                assert "Python runtime" in message and "NONE" in message, message
                results.append("PASS finalize_runtime_spdx  rejected=yes token=NONE")
            else:
                raise AssertionError("finalize accepted runtime NONE license")
        finally:
            PAYLOAD.APP_DIR = old_app_dir
            PAYLOAD.LOCK_PATH = old_lock_path
            if old_cargo_home is None:
                os.environ.pop("CARGO_HOME", None)
            else:
                os.environ["CARGO_HOME"] = old_cargo_home
    return results


def test_runtime_host_path_sanitize() -> list[str]:
    results: list[str] = []
    with tempfile.TemporaryDirectory(prefix="was-runtime-sanitize-") as temp:
        runtime = Path(temp) / "runtime"
        site = runtime / "python" / "lib" / "python3.13" / "site-packages"
        runtime_bin = runtime / "python" / "bin"
        runtime_bin.mkdir(parents=True)
        (runtime_bin / "python3.13").write_text("runtime interpreter placeholder\n", encoding="utf-8")
        site.mkdir(parents=True)
        (site / "demo.py").write_text("VALUE = 1\n", encoding="utf-8")
        console_dir = site / "bin"
        console_dir.mkdir()
        (console_dir / "fastapi").write_text("#!/Users/example/.was-payload-123/runtime/python/bin/python3.13\n", encoding="utf-8")
        dist_info = site / "demo-1.0.dist-info"
        dist_info.mkdir()
        (dist_info / "direct_url.json").write_text('{"url": "file:///Users/example/demo.whl"}\n', encoding="utf-8")
        sboms = dist_info / "sboms"
        sboms.mkdir()
        (sboms / "demo.cyclonedx.json").write_text('{"tool": "/private/tmp/build"}\n', encoding="utf-8")

        stats = PAYLOAD.sanitize_runtime_host_paths(runtime)
        assert stats == {
            "removed_console_scripts": 1,
            "removed_direct_url": 1,
            "removed_sbom_files": 1,
        }, stats
        assert not console_dir.exists()
        assert not (dist_info / "direct_url.json").exists()
        assert not sboms.exists()
        results.append("PASS runtime_sanitize_cleanup  console_scripts=1 direct_url=1 sbom_files=1")

        assert (runtime_bin / "python3.13").is_file()
        assert (site / "demo.py").read_text(encoding="utf-8") == "VALUE = 1\n"
        results.append("PASS runtime_sanitize_preserved runtime_python=yes module=yes")

        (site / "leak.py").write_text('BUILD_ROOT = "/private/tmp/was-payload"\n', encoding="utf-8")
        try:
            PAYLOAD.sanitize_runtime_host_paths(runtime)
        except SystemExit as exc:
            message = str(exc)
            assert "runtime payload still contains host-specific paths" in message, message
            assert "leak.py" in message, message
            results.append("PASS runtime_sanitize_rejects   remaining_leak=detected")
        else:
            raise AssertionError("runtime sanitizer accepted remaining host path text")
    return results


def python_stub() -> str:
    return "#!/bin/sh\n# test executable\nexit 0\n"


def build_verify_bundle(root: Path, cargo_keys: list[tuple[str, str]]) -> Path:
    bundle = root / "Warfire Asset Studio.app"
    was = bundle / "Contents" / "Resources" / "was"
    for rel in VERIFY.REQUIRED_RELATIVE:
        path = bundle / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith("python3.13") or rel == "Contents/MacOS/warfire-asset-studio":
            path.write_text(python_stub(), encoding="utf-8")
            path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        elif rel.endswith("LICENSE.txt"):
            path.write_text("Python license fixture\n" * 80, encoding="utf-8")
        elif rel in {"Contents/Resources/was/SBOM.spdx.json", "Contents/Resources/was/PACKAGE_MANIFEST.json", "Contents/Resources/was/package-locks/Cargo.lock"}:
            continue
        else:
            path.write_text("fixture\n", encoding="utf-8")
    info = bundle / "Contents" / "Info.plist"
    info.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>com.warfire.test.package-verify</string>
<key>CFBundleName</key><string>Warfire Asset Studio</string>
<key>CFBundleExecutable</key><string>warfire-asset-studio</string>
<key>CFBundlePackageType</key><string>APPL</string>
</dict></plist>
""",
        encoding="utf-8",
    )
    for index in range(20):
        license_path = was / "licenses" / "python" / ("fixture-%d" % index) / "LICENSE"
        license_path.parent.mkdir(parents=True, exist_ok=True)
        license_path.write_text("Python package license fixture\n", encoding="utf-8")
    for name, version in cargo_keys:
        crate_dir = was / "licenses" / "rust" / VERIFY._cargo_license_dir_name(name, version)
        crate_dir.mkdir(parents=True, exist_ok=True)
        (crate_dir / "LICENSE").write_text("Cargo crate license fixture\n", encoding="utf-8")
    write_lock(was / "package-locks" / "Cargo.lock", [(name, version, "c" * 64) for name, version in cargo_keys])
    (was / "package-locks" / "package_runtime_lock.json").write_text(json.dumps({
        "schema_version": 1,
        "packages": [{"name": "fixture-%d" % index, "version": "1.0.0"} for index in range(20)],
    }), encoding="utf-8")
    (was / "package-locks" / "package-lock.json").write_text(json.dumps({
        "lockfileVersion": 3,
        "packages": {
            "": {"name": "fixture", "version": "1.0.0"},
            **{
                "node_modules/npm-filler-%d" % index: {
                    "version": "1.0.0",
                    "resolved": "https://registry.npmjs.org/npm-filler-%d/-/npm-filler-%d-1.0.0.tgz" % (index, index),
                    "integrity": FIXTURE_NPM_INTEGRITY,
                }
                for index in range(3)
            },
        },
    }), encoding="utf-8")
    runtime_sha = "a" * 64
    runtime_license = "licenses/Python-3.13.18-LICENSE.txt"
    manifest = {
        "schema_version": 1,
        "app": "Warfire Asset Studio",
        "version": "1.0.0",
        "runtime": {"name": "python-build-standalone", "version": "3.13.18", "release": "20261215", "sha256": runtime_sha, "filename": "runtime.tar.gz"},
        "runtime_license": runtime_license,
    }
    (was / "PACKAGE_MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
    spdx_packages = [
        {
            "SPDXID": "SPDXRef-Package-WarfireAssetStudio",
            "name": "Warfire Asset Studio",
            "versionInfo": "1.0.0",
            "licenseDeclared": "LicenseRef-Warfire-Internal",
            "licenseConcluded": "NOASSERTION",
        },
        {
            "SPDXID": "SPDXRef-Package-PythonRuntime",
            "name": "CPython (python-build-standalone)",
            "versionInfo": "3.13.18",
            "licenseDeclared": "PSF-2.0",
            "licenseConcluded": "PSF-2.0",
            "checksums": [{"algorithm": "SHA256", "checksumValue": runtime_sha}],
        },
    ]
    for index in range(20):
        spdx_packages.append({
            "SPDXID": "SPDXRef-Py-fixture-%d" % index,
            "name": "fixture-%d" % index,
            "versionInfo": "1.0.0",
            "licenseDeclared": "MIT",
            "licenseConcluded": "MIT",
        })
    for index in range(3):
        npm_name = "npm-filler-%d" % index
        npm_license_dir = was / "licenses" / "javascript" / VERIFY._npm_license_dir_name(npm_name, "1.0.0")
        npm_license_dir.mkdir(parents=True, exist_ok=True)
        (npm_license_dir / "LICENSE").write_text("npm package license fixture\n", encoding="utf-8")
        spdx_packages.append({
            "SPDXID": "SPDXRef-Npm-filler-%d" % index,
            "name": npm_name,
            "versionInfo": "1.0.0",
            "licenseDeclared": "MIT",
            "licenseConcluded": "MIT",
            "downloadLocation": "https://registry.npmjs.org/%s/-/%s-1.0.0.tgz" % (npm_name, npm_name),
            "checksums": [{"algorithm": "SHA512", "checksumValue": FIXTURE_NPM_SHA512}],
        })
    for index, (name, version) in enumerate(cargo_keys):
        spdx_packages.append({
            "SPDXID": "SPDXRef-Cargo-%s-%s-%d" % (name, version, index),
            "name": name,
            "versionInfo": version,
            "licenseDeclared": "MIT OR Apache-2.0",
            "licenseConcluded": "MIT OR Apache-2.0",
            "checksums": [{"algorithm": "SHA256", "checksumValue": "c" * 64}],
        })
    sbom = {"spdxVersion": "SPDX-2.3", "packages": spdx_packages, "relationships": []}
    (was / "SBOM.spdx.json").write_text(json.dumps(sbom), encoding="utf-8")
    resign(bundle)
    return bundle


def resign(bundle: Path) -> None:
    proc = subprocess.run(
        ["/usr/bin/codesign", "--force", "--deep", "--sign", "-", "--timestamp=none", str(bundle)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        raise AssertionError("codesign fixture failed: %s" % (proc.stdout + proc.stderr))


def _write_npm_metadata_fixture(bundle: Path, name: str, integrity: str) -> Path:
    npm_dir = bundle / "Contents" / "Resources" / "was" / "licenses" / "javascript" / VERIFY._npm_license_dir_name(name, "1.0.0")
    for path in npm_dir.iterdir():
        path.unlink()
    PAYLOAD._write_npm_license_metadata(npm_dir, {
        "name": name,
        "version": "1.0.0",
        "license": "MIT",
        "url": "https://registry.npmjs.org/%s/-/%s-1.0.0.tgz" % (name, name),
        "integrity": integrity,
    })
    return npm_dir


def _write_cargo_metadata_fixture(bundle: Path, name: str, version: str, declared: str, checksum: str) -> Path:
    crate_dir = bundle / "Contents" / "Resources" / "was" / "licenses" / "rust" / VERIFY._cargo_license_dir_name(name, version)
    for path in crate_dir.iterdir():
        path.unlink()
    with tempfile.TemporaryDirectory(prefix="was-cargo-metadata-gen-") as temp:
        PAYLOAD._materialize_cargo_licenses(Path(temp), [{
            "name": name,
            "version": version,
            "license": declared,
            "checksum": checksum,
            "license_files": [],
        }])
        generated = Path(temp) / "licenses" / "rust" / VERIFY._cargo_license_dir_name(name, version) / "LICENSE-METADATA.txt"
        (crate_dir / "LICENSE-METADATA.txt").write_text(generated.read_text(encoding="utf-8"), encoding="utf-8")
    return crate_dir


def test_metadata_only_evidence() -> list[str]:
    output: list[str] = []
    cargo_keys = [("demo-crate", "1.0.0")]
    with tempfile.TemporaryDirectory(prefix="was-metadata-only-valid-") as temp:
        bundle = build_verify_bundle(Path(temp), cargo_keys)
        python_dir = bundle / "Contents" / "Resources" / "was" / "licenses" / "python" / "fixture-0"
        for path in python_dir.iterdir():
            path.unlink()
        (python_dir / "LICENSE-METADATA.txt").write_text(
            "Package: fixture-0 1.0.0\nDeclared-License: MIT\nSource: https://example.invalid/fixture-0.whl\nSHA256: %s\n"
            "Note: fixture metadata-only evidence\n" % ("f" * 64),
            encoding="utf-8",
        )
        npm_dir = _write_npm_metadata_fixture(bundle, "npm-filler-0", FIXTURE_NPM_INTEGRITY)
        crate_dir = _write_cargo_metadata_fixture(bundle, "demo-crate", "1.0.0", "MIT OR Apache-2.0", "c" * 64)
        assert [path.name for path in python_dir.iterdir()] == ["LICENSE-METADATA.txt"]
        assert [path.name for path in npm_dir.iterdir()] == ["LICENSE-METADATA.txt"]
        assert [path.name for path in crate_dir.iterdir()] == ["LICENSE-METADATA.txt"]
        resign(bundle)
        evidence = VERIFY.verify_tree(bundle)
        assert evidence["sbom_packages"] == 26, evidence
        output.append("PASS metadata_only_evidence     python=1 npm=1 cargo=1 verified=yes")

    def reject_metadata(label: str, mutate, expected: str) -> str:
        with tempfile.TemporaryDirectory(prefix="was-metadata-only-%s-" % label) as temp:
            bundle = build_verify_bundle(Path(temp), cargo_keys)
            mutate(bundle)
            resign(bundle)
            try:
                VERIFY.verify_tree(bundle)
            except SystemExit as exc:
                message = str(exc)
                if expected not in message:
                    raise AssertionError("%s: expected %r in verifier error, got: %s" % (label, expected, message))
                return "PASS %-24s rejected=yes" % label
            raise AssertionError("%s: verifier accepted invalid metadata evidence" % label)

    def mutate_bad_cargo_checksum(bundle: Path) -> None:
        _write_cargo_metadata_fixture(bundle, "demo-crate", "1.0.0", "MIT OR Apache-2.0", "e" * 64)

    def mutate_bad_npm_integrity(bundle: Path) -> None:
        wrong = "sha512-" + base64.b64encode(b"wrong-integrity").decode("ascii")
        _write_npm_metadata_fixture(bundle, "npm-filler-0", wrong)

    output.extend([
        reject_metadata("bad_cargo_metadata", mutate_bad_cargo_checksum, "does not match locked crate provenance"),
        reject_metadata("bad_npm_metadata_integrity", mutate_bad_npm_integrity, "does not match SBOM declaration"),
    ])
    return output


def test_package_verify_gates() -> list[str]:
    cargo_keys = [("demo-crate", "1.0.0"), ("other_crate", "2.0.0+meta")]
    output: list[str] = []
    with tempfile.TemporaryDirectory(prefix="was-package-verify-valid-") as temp:
        bundle = build_verify_bundle(Path(temp), cargo_keys)
        evidence = VERIFY.verify_tree(bundle)
        assert evidence["sbom_packages"] == 27, evidence
        output.append("PASS verify_valid_bundle       sbom_packages=%d" % evidence["sbom_packages"])

    def reject_case(label: str, mutate, expected: str) -> str:
        with tempfile.TemporaryDirectory(prefix="was-package-verify-%s-" % label) as temp:
            bundle = build_verify_bundle(Path(temp), cargo_keys)
            mutate(bundle)
            try:
                VERIFY.verify_tree(bundle)
            except SystemExit as exc:
                message = str(exc)
                if expected not in message:
                    raise AssertionError("%s: expected %r in verifier error, got: %s" % (label, expected, message))
                return "PASS %-24s rejected=yes" % label
            raise AssertionError("%s: verifier accepted invalid bundle" % label)

    def mutate_sbom_field(field: str):
        def mutate(bundle: Path) -> None:
            sbom_path = bundle / "Contents" / "Resources" / "was" / "SBOM.spdx.json"
            sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
            cargo = next(pkg for pkg in sbom["packages"] if pkg.get("SPDXID", "").startswith("SPDXRef-Cargo-"))
            cargo[field] = "NOASSERTION"
            sbom_path.write_text(json.dumps(sbom), encoding="utf-8")
            resign(bundle)
        return mutate

    def mutate_empty_rust(bundle: Path) -> None:
        rust_root = bundle / "Contents" / "Resources" / "was" / "licenses" / "rust"
        shutil.rmtree(rust_root)
        rust_root.mkdir(parents=True)
        resign(bundle)

    def mutate_missing_crate_file(bundle: Path) -> None:
        rust_root = bundle / "Contents" / "Resources" / "was" / "licenses" / "rust"
        first_dir = next(path for path in sorted(rust_root.iterdir()) if path.is_dir())
        for path in first_dir.iterdir():
            path.unlink()
        resign(bundle)

    def mutate_drop_cargo(bundle: Path) -> None:
        sbom_path = bundle / "Contents" / "Resources" / "was" / "SBOM.spdx.json"
        sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
        sbom["packages"] = [pkg for pkg in sbom["packages"] if pkg.get("name") != "demo-crate"]
        sbom_path.write_text(json.dumps(sbom), encoding="utf-8")
        resign(bundle)

    def mutate_drop_npm(bundle: Path) -> None:
        sbom_path = bundle / "Contents" / "Resources" / "was" / "SBOM.spdx.json"
        sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
        sbom["packages"] = [pkg for pkg in sbom["packages"] if pkg.get("name") != "npm-filler-0"]
        sbom_path.write_text(json.dumps(sbom), encoding="utf-8")
        resign(bundle)

    def mutate_drop_python(bundle: Path) -> None:
        sbom_path = bundle / "Contents" / "Resources" / "was" / "SBOM.spdx.json"
        sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
        sbom["packages"] = [pkg for pkg in sbom["packages"] if pkg.get("name") != "fixture-0"]
        sbom_path.write_text(json.dumps(sbom), encoding="utf-8")
        resign(bundle)

    def mutate_package_field(prefix: str, field: str, value: str):
        def mutate(bundle: Path) -> None:
            sbom_path = bundle / "Contents" / "Resources" / "was" / "SBOM.spdx.json"
            sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
            pkg = next(pkg for pkg in sbom["packages"] if pkg.get("SPDXID", "").startswith(prefix))
            pkg[field] = value
            sbom_path.write_text(json.dumps(sbom), encoding="utf-8")
            resign(bundle)
        return mutate

    def mutate_third_party_expression(prefix: str, expression: str = "MIT OR NOASSERTION"):
        return mutate_package_field(prefix, "licenseDeclared", expression)

    def mutate_missing_python_evidence(bundle: Path) -> None:
        python_root = bundle / "Contents" / "Resources" / "was" / "licenses" / "python"
        first_dir = next(path for path in sorted(python_root.iterdir()) if path.is_dir())
        for path in first_dir.iterdir():
            path.unlink()
        resign(bundle)

    def mutate_bad_python_metadata(bundle: Path) -> None:
        python_root = bundle / "Contents" / "Resources" / "was" / "licenses" / "python"
        first_dir = next(path for path in sorted(python_root.iterdir()) if path.is_dir())
        for path in first_dir.iterdir():
            path.unlink()
        (first_dir / "LICENSE-METADATA.txt").write_text(
            "Package: wrong-python 1.0.0\nDeclared-License: MIT\nSource: https://example.invalid/wrong.whl\nSHA256: %s\n" % ("f" * 64),
            encoding="utf-8",
        )
        resign(bundle)

    def mutate_missing_npm_evidence(bundle: Path) -> None:
        npm_root = bundle / "Contents" / "Resources" / "was" / "licenses" / "javascript"
        first_dir = next(path for path in sorted(npm_root.iterdir()) if path.is_dir())
        for path in first_dir.iterdir():
            path.unlink()
        resign(bundle)

    def mutate_bad_npm_metadata(bundle: Path) -> None:
        npm_root = bundle / "Contents" / "Resources" / "was" / "licenses" / "javascript"
        first_dir = next(path for path in sorted(npm_root.iterdir()) if path.is_dir())
        for path in first_dir.iterdir():
            path.unlink()
        (first_dir / "LICENSE-METADATA.txt").write_text("Package: wrong-package\nDeclared-License: MIT\n", encoding="utf-8")
        resign(bundle)

    def mutate_host_path_text(bundle: Path) -> None:
        target = bundle / "Contents" / "Resources" / "was" / "host-path-leak.txt"
        target.write_text("#!/Users/example/build/python\n", encoding="utf-8")
        resign(bundle)

    def mutate_runtime_shebang(bundle: Path) -> None:
        target = bundle / "Contents" / "Resources" / "was" / "runtime" / "python" / "lib" / "python3.13" / "site-packages" / "bin" / "fastapi"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("#!/private/tmp/was-payload-123/runtime/python/bin/python3.13\n", encoding="utf-8")
        resign(bundle)

    def mutate_homebrew_text(bundle: Path) -> None:
        target = bundle / "Contents" / "Resources" / "was" / "homebrew-path-leak.txt"
        target.write_text("/opt/homebrew/bin/python3\n", encoding="utf-8")
        resign(bundle)

    output.extend([
        reject_case("cargo_declared_noassert", mutate_sbom_field("licenseDeclared"), "NOASSERTION"),
        reject_case("cargo_concluded_noassert", mutate_sbom_field("licenseConcluded"), "NOASSERTION"),
        reject_case("cargo_embedded_noassert", mutate_third_party_expression("SPDXRef-Cargo-"), "contains NOASSERTION"),
        reject_case("cargo_embedded_none", mutate_third_party_expression("SPDXRef-Cargo-", "MIT AND NONE"), "contains NONE"),
        reject_case("npm_embedded_noassert", mutate_third_party_expression("SPDXRef-Npm-"), "contains NOASSERTION"),
        reject_case("python_embedded_noassert", mutate_third_party_expression("SPDXRef-Py-"), "contains NOASSERTION"),
        reject_case("runtime_embedded_noassert", mutate_third_party_expression("SPDXRef-Package-PythonRuntime", "PSF-2.0 OR NOASSERTION"), "contains NOASSERTION"),
        reject_case("app_declared_noassert", mutate_package_field("SPDXRef-Package-WarfireAssetStudio", "licenseDeclared", "NOASSERTION"), "NOASSERTION"),
        reject_case("empty_rust_directory", mutate_empty_rust, "licenses/rust"),
        reject_case("missing_crate_license", mutate_missing_crate_file, "has no license file"),
        reject_case("missing_npm_evidence", mutate_missing_npm_evidence, "has no npm license evidence"),
        reject_case("missing_python_evidence", mutate_missing_python_evidence, "has no Python license evidence"),
        reject_case("bad_npm_metadata", mutate_bad_npm_metadata, "does not match SBOM declaration"),
        reject_case("bad_python_metadata", mutate_bad_python_metadata, "does not match SBOM declaration"),
        reject_case("host_path_leak", mutate_host_path_text, "forbidden host path /Users/"),
        reject_case("private_tmp_shebang", mutate_runtime_shebang, "forbidden host path /private/tmp/"),
        reject_case("homebrew_path_leak", mutate_homebrew_text, "forbidden host path /opt/homebrew/"),
        reject_case("cargo_missing_from_sbom", mutate_drop_cargo, "missing locked packages"),
        reject_case("npm_missing_from_sbom", mutate_drop_npm, "npm SBOM is missing locked packages"),
        reject_case("python_missing_from_sbom", mutate_drop_python, "Python SBOM is missing locked packages"),
    ])
    return output


def main() -> int:
    results = [test_synthetic_cargo_licenses()]
    results.extend(test_cargo_failure_modes())
    results.extend(test_spdx_token_validation_matrix())
    coverage_line, _, _ = test_real_lock_and_cache_coverage()
    results.append(coverage_line)
    results.extend(test_finalize_integration())
    results.extend(test_runtime_host_path_sanitize())
    results.extend(test_metadata_only_evidence())
    results.extend(test_package_verify_gates())
    for line in results:
        print(line)
    print("WAS_PACKAGE_SBOM_LICENSES_TEST_OK checks=%d" % len(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
