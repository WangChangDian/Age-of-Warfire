#!/usr/bin/env python3
"""Regression tests for Cargo license materialization and package_verify gating."""
from __future__ import annotations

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


def test_finalize_integration() -> str:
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
        metadata = root / "package_metadata.json"
        metadata.write_text(json.dumps({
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
        }), encoding="utf-8")
        old_app_dir = PAYLOAD.APP_DIR
        old_lock_path = PAYLOAD.LOCK_PATH
        old_cargo_home = os.environ.get("CARGO_HOME")
        try:
            PAYLOAD.APP_DIR = app_dir
            PAYLOAD.LOCK_PATH = runtime_lock
            os.environ["CARGO_HOME"] = str(root / "cargo")
            PAYLOAD.finalize_bundle(bundle, metadata)
        finally:
            PAYLOAD.APP_DIR = old_app_dir
            PAYLOAD.LOCK_PATH = old_lock_path
            if old_cargo_home is None:
                os.environ.pop("CARGO_HOME", None)
            else:
                os.environ["CARGO_HOME"] = old_cargo_home
        sbom = json.loads((was / "SBOM.spdx.json").read_text(encoding="utf-8"))
        assert len(sbom["packages"]) == 5, len(sbom["packages"])
        cargo = [pkg for pkg in sbom["packages"] if pkg.get("SPDXID", "").startswith("SPDXRef-Cargo-")]
        assert len(cargo) == 1
        assert cargo[0]["licenseDeclared"] == "MIT OR Apache-2.0"
        assert cargo[0]["licenseConcluded"] == "MIT OR Apache-2.0"
        assert (was / "licenses" / "rust" / "demo-crate-1.0.0" / "LICENSE-MIT").is_file()
        assert (was / "THIRD_PARTY_NOTICES.md").is_file()
        assert (was / "package-locks" / "Cargo.lock").is_file()
        assert (was / "package-locks" / "package-lock.json").is_file()
    return "PASS finalize_integration     packages=5 cargo_spdx=2 rust_files=present"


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
        license_path = was / "licenses" / "python" / ("py-pkg-%02d" % index) / "LICENSE"
        license_path.parent.mkdir(parents=True, exist_ok=True)
        license_path.write_text("Python package license fixture\n", encoding="utf-8")
    for name, version in cargo_keys:
        crate_dir = was / "licenses" / "rust" / VERIFY._cargo_license_dir_name(name, version)
        crate_dir.mkdir(parents=True, exist_ok=True)
        (crate_dir / "LICENSE").write_text("Cargo crate license fixture\n", encoding="utf-8")
    write_lock(was / "package-locks" / "Cargo.lock", [(name, version, "c" * 64) for name, version in cargo_keys])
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
        spdx_packages.append({
            "SPDXID": "SPDXRef-Npm-filler-%d" % index,
            "name": "npm-filler-%d" % index,
            "versionInfo": "1.0.0",
            "licenseDeclared": "MIT",
            "licenseConcluded": "MIT",
        })
    for index, (name, version) in enumerate(cargo_keys):
        spdx_packages.append({
            "SPDXID": "SPDXRef-Cargo-%s-%s-%d" % (name, version, index),
            "name": name,
            "versionInfo": version,
            "licenseDeclared": "MIT OR Apache-2.0",
            "licenseConcluded": "MIT OR Apache-2.0",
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

    output.extend([
        reject_case("cargo_declared_noassert", mutate_sbom_field("licenseDeclared"), "NOASSERTION"),
        reject_case("cargo_concluded_noassert", mutate_sbom_field("licenseConcluded"), "NOASSERTION"),
        reject_case("empty_rust_directory", mutate_empty_rust, "licenses/rust"),
        reject_case("missing_crate_license", mutate_missing_crate_file, "has no license file"),
        reject_case("cargo_missing_from_sbom", mutate_drop_cargo, "missing locked packages"),
    ])
    return output


def main() -> int:
    results = [test_synthetic_cargo_licenses()]
    results.extend(test_cargo_failure_modes())
    coverage_line, _, _ = test_real_lock_and_cache_coverage()
    results.append(coverage_line)
    results.append(test_finalize_integration())
    results.extend(test_package_verify_gates())
    for line in results:
        print(line)
    print("WAS_PACKAGE_SBOM_LICENSES_TEST_OK checks=%d" % len(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
