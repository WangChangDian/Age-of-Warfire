# Warfire Asset Studio Third-Party Notices

Warfire Asset Studio V1.0 is an internal development tool. Its self-contained macOS bundle includes the third-party components listed below. Exact download URLs, pinned versions, SHA-256 digests, and package relationships are recorded in `SBOM.spdx.json` inside the app bundle and in `apps/warfire_asset_studio/scripts/package_runtime_lock.json` in source.

## Bundled Python runtime

- **python-build-standalone release 20261215 — CPython 3.13.18**
- Source: https://github.com/astral-sh/python-build-standalone
- Archive: `cpython-3.13.18+20261215-aarch64-apple-darwin-install_only_stripped.tar.gz`
- SHA-256: `d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8`
- Declared license: `PSF-2.0`. The full Python license text is bundled at `licenses/Python-3.13.18-LICENSE.txt`.

## Python packages installed into the bundled runtime

Each wheel is downloaded from PyPI using the exact URL and SHA-256 in the lock file. License texts extracted from each wheel are copied under `licenses/python/<package>/` in the app bundle.

| Package | Version | License | Wheel SHA-256 |
| --- | --- | --- | --- |
| `annotated-doc` | `0.0.7` | `MIT` | `6bc31bbbec6dfaaedc1676dbc11dbda96fe22a2b5c400e9ebad113fec44a9dc6` |
| `annotated-types` | `0.8.0` | `MIT` | `f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0` |
| `anyio` | `4.16.0` | `MIT` | `c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026` |
| `certifi` | `2026.11.20` | `MPL-2.0` | `7422df25243767b9877031a2248cb14d09ddac9beee846f4cef3d5c9191d488f` |
| `click` | `8.5.1` | `BSD-3-Clause` | `8bb5376d2006950386f8c6427613334a2acadc5f559cb80e638d00b4df957e37` |
| `fastapi` | `0.168.4` | `MIT` | `93a769d406576581ac037d6f4b6a16f065b6a010f4749175a11a20506cafaf66` |
| `h11` | `0.16.0` | `MIT` | `63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86` |
| `httpcore` | `1.0.9` | `BSD-3-Clause` | `2d400746a40668fc9dec9810239072b40b4484b640a8c38fd654a024c7a1bf55` |
| `httptools` | `0.9.0` | `MIT` | `4fb995082fe41ec410b33c48b54fb1d44abb8a6ee762c31e8c42519e8c3a30a9` |
| `httpx` | `0.29.0` | `BSD-3-Clause` | `6734dcf742ced6e8018e45d3f9f7728975b6b3e1085a24f3e2c056069d858bd1` |
| `idna` | `3.22` | `BSD-3-Clause` | `31a31af1332d71003834bba75d6ace36b5c68932a27e803d745d3fb0e78988e4` |
| `opentelemetry-api` | `1.46.2` | `Apache-2.0` | `fabde235081afc2c5a5203d5df75e15297720295c423a6258ac729b60d6ac15e` |
| `pillow` | `12.3.0` | `MIT-CMU` | `d69141514cc30b774ceea5e3ed3a6635c8d8a96edf664689b890f4089111fb35` |
| `pydantic` | `2.14.4` | `MIT` | `653a2ad9f6d8858529c77c72717d0ea991d6c6837fe683246b2f4b2bbfc3fadc` |
| `pydantic_core` | `2.50.5` | `MIT` | `639a51931869c0594d8723b2f529c547db1aa33dc9571d001dc205d896170c08` |
| `python-dotenv` | `1.2.4` | `BSD-3-Clause` | `42269a8a5b3fd54ffa6f3d84b18abed50064717576b4ecf03dc4a55d8aa04fdc` |
| `PyYAML` | `6.0.5` | `MIT` | `a4b16f83777eef76db37cc56ff6a00db7a9fd140e3b3eac8e3c10ba8bde7fe9b` |
| `starlette` | `1.11.2` | `BSD-3-Clause` | `90b90d0111f9dee1411d613b4a57efb31e6cd8c3f506efddd5f7b15dd32e1aa1` |
| `typing_extensions` | `4.16.0` | `PSF-2.0` | `481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8` |
| `typing-inspection` | `0.4.5` | `MIT` | `bc210535442b39e1bf2805e0c7a17dfd6a4ace760c84c7f7d16245d23a6b1c39` |
| `uvicorn` | `0.58.0` | `BSD-3-Clause` | `438461e63406d4d7688c70cfe5b83ac9bbb3dae0554e653fe4d154c64665603e` |
| `uvloop` | `0.24.0` | `MIT` | `380c4f1620b35e8eeae9b26823ba7cae85c1831b1ddd316689fd696df3c4dd82` |
| `watchfiles` | `1.3.0` | `MIT` | `bbc1198edfdc90fda0600f825aa94150f428dfcbf8138746f55998e0e660d64c` |
| `websockets` | `17.4` | `BSD-3-Clause` | `74e46409666c358b93fce0d8c6f4cb107d8dd7cba1302a38d49adf6fa8193c7e` |

## Frontend and native dependencies

- Node.js packages are locked by `apps/warfire_asset_studio/frontend/package-lock.json` and installed with `npm ci`. The generated `SBOM.spdx.json` records the installed package versions, resolved URLs, checksums (where provided), and declared licenses; license files are copied under `licenses/javascript/` when distributed by the package.
- Rust crates are locked by `apps/warfire_asset_studio/src-tauri/Cargo.lock` and built with Cargo `--locked`. Packaging reads each locked crate's `Cargo.toml` and license files from a local Cargo registry `.crate` archive whose SHA-256 matches `Cargo.lock`. The crate's declared license expression (legacy slash separators normalized to SPDX `OR`) populates both `licenseDeclared` and `licenseConcluded` in `SBOM.spdx.json`; upstream `LICENSE*`/`COPYING*`/`NOTICE*`/`COPYRIGHT*` files are copied under `licenses/rust/<crate>-<version>/`. If the upstream archive contains no separate license file, that directory contains a provenance metadata record instead. Packaging fails when any locked crate lacks verified cached metadata or a license declaration; `NOASSERTION` is not used as a fallback.
- Tauri, WebView2/WKWebView, macOS system frameworks, and system libraries are used under their respective platform and upstream licenses and are not redistributed as standalone Python wheels.

## Warfire project code

- First-party Warfire Asset Studio project code is internal to the Warfire project and is not relicensed by this notice.
