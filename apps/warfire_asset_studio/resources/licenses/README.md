# Bundled Runtime Licenses

The release build pins python-build-standalone release `20261215` / CPython
`3.13.18` and 24 Python wheels in `scripts/package_runtime_lock.json`.
`Python-3.13.18-LICENSE.txt` is the upstream Python license text copied from
that pinned runtime archive. Per-package license texts are extracted from the
pinned wheels into `licenses/python/` inside the built app bundle; JavaScript
and Rust license files available in the build environment are also copied into
the bundle. See `THIRD_PARTY_NOTICES.md` and the bundle's
`SBOM.spdx.json`/`PACKAGE_MANIFEST.json` for exact versions and hashes.
