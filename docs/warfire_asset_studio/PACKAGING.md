# Warfire Asset Studio 打包、自包含运行时与进程安全

本文记录 P6 内部 macOS 交付包当前事实。**批次 11（交付包一致性与文档）R11-B11-01/B11-B02/B11-B03 整改中 / 待监督独立复验；批次 10 及以前已由监督独立复验通过并关闭；当前工作树未 commit/push。** 默认 release 交付为无需 zip/dmg/解压/安装器/终端的 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app`，直接双击；ad-hoc 签名，不是 Developer ID、未公证、不对外分发。下面批次 0～10 与更早的构建记录均保留为历史，不替代本页顶部当前事实。

## 批次 11 当前交付事实（2027-01-02）

- 当前 Release：`WAS_BUNDLE_VERIFY_OK files=2414 macho=98 symlinks=0 sbom_packages=514 bytes=91456554`、`WAS_RELOCATED_SMOKE_OK`、strict `codesign --verify --deep --strict` 通过；源码→Release→临时安装副本后端 **41/41**，target/dist/installed 三份 App 的全量快照均为 **2414 files / 0 symlinks / digest 88c88463d02bf86ae1fc7a38a2fe04f0ca52bd7e6e833ebd9e101bd4caf0b4b5**。
- R10-19 复核：临时 App 副本执行真实 Blender 5.3.1 绑定任务后，包文件集合/2414 文件 digest 不变，`Contents` 无新增 `__pycache__`/`.pyc`（`pycache=0`），strict codesign 仍通过，`package_verify --smoke` 输出 `WAS_RELOCATED_BLENDER_BIND_OK ... pycache=0` 与 `WAS_RELOCATED_SMOKE_OK`；证据见 `docs/warfire_asset_studio/evidence/round11_batch11/logs/package_verify_smoke.log`。不要把旧的“任务后 App 被字节码污染”历史记录当作当前状态。
- 最终回归：`apps/warfire_asset_studio/scripts/run_tests.sh` → **Ran 321 tests in 889.876s — OK（0 failure / 0 error / 0 skipped）**；`vue-tsc --noEmit` 通过，Vite **110 modules / built in 1.11s**；证据见 `docs/warfire_asset_studio/evidence/round11_batch11/logs/full_run_tests.log`。
- 历史交接包和审计包保持只读：`WarfireAssetStudio/` 主清单 91 项中 4 处、UI 清单 27 项中 3 处差异（baseline 45 项无差异）全部裁决为**保留旧包**，旧文件/旧 SHA256SUMS/旧审计证据不覆盖；新版本快照与逐项证据在 `docs/warfire_asset_studio/evidence/round11_batch11/delivery/round11-batch11-2027-01-02/` 与 `handoff_diff.csv`。
- 边界：`delivery_ready=false`（真实底账 9 路径/7 唯一 SHA/2 重复组/0 eligible/9 类缺样阻塞）、52 骨 Meshy `diagnostic_only`、12 个内置动作 `basic_placeholder`；`ui54_results.csv` 通过 15/部分 9/未执行 30；Developer ID/公证、对外分发、正式复杂美术验收暂缓。

> 历史（批次 0～10 及更早；非当前包状态）：
> 2026-12-29 第十轮最终复验（Final Audit）后续整改重建（未 commit）：`build_app.sh release` → 前端 build 1.13s、`WAS_BUNDLE_FINALIZED packages=514`、`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`、`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`、`WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90640827`、`WAS_RELOCATED_SMOKE_OK`；Tauri 85.46 MiB / 磁盘 92M；dist 与 `~/Applications/Warfire Asset Studio.app` strict codesign valid、双 `package_verify --smoke` 通过；`package_source_sync.py` self-test 4/4、源码→Release→安装后端 **35/35**；新安装版 App PID **87558** / backend PID **87579** / `127.0.0.1:53707`，`/api/health` `{"ok":true,"name":"Warfire Asset Studio","version":"1.0.0-p1","paid_cloud_enabled":false}`。R10-02/R10-03/R10-11/R10-13/R10-17/R10-18 仍待监督独立复验；旧 2026-12-29 首轮 214/228 记录见 `.development/` 历史。

> 历史（上一轮 Re-audit，非当前包）：2026-12-29 第十轮独立复验整改最终重建（未 commit）：`build_app.sh release` 从当前整改树重新构建并发布默认 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app`（92M；Tauri bundle 85.45 MiB）。`WAS_BUNDLE_FINALIZED packages=514`、`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`、`WAS_CODESIGN_OK unsigned_macho=97`、`WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90625921`、`WAS_RELOCATED_SMOKE_OK`；可选安装 `~/Applications/Warfire Asset Studio.app` 同包且 `.previous` 保留；dist 与安装副本严格 `codesign` 均 `valid on disk` / `satisfies its Designated Requirement`；两份 `package_verify.py --smoke` 通过；源码→dist→安装副本后端 **35/35** 文件匹配、`package_source_sync.py --self-test` 4/4。旧 dist App PID 16565 与残留 backend 在构建前退出；新安装副本已启动（App PID 69458 / backend PID 69482 / `127.0.0.1:62478`，`/api/health` ok=true/version=1.0.0-p1/paid_cloud_enabled=false）。该包仍为本机内部 ad-hoc 包，不宣称 Developer ID/公证；R9-03/R9-04/R9-05 与 R10-01～R10-15 仍待监督独立复验。下面 R9/R8 章节保留历史构建事实。

## 1. 产物与原则

- 构建入口：`apps/warfire_asset_studio/scripts/build_app.sh debug|release`
- **默认交付物（release）**：`apps/warfire_asset_studio/dist/Warfire Asset Studio.app`。`build_app.sh release` 完成后即可在 Finder 直接双击，不需要 zip/dmg、解压、安装器或终端命令。
- Tauri 构建中间产物：`apps/warfire_asset_studio/src-tauri/target/release/bundle/macos/Warfire Asset Studio.app`；debug 产物保留在对应的 `target/debug/bundle/macos/`。
- 可选安装/升级/回滚入口：`apps/warfire_asset_studio/scripts/install_app.sh [target-dir] [--no-build]`，默认目标仍是 `~/Applications/Warfire Asset Studio.app`；它不是默认交付链的必需步骤。
- 历史：第八轮整改工作树内部自测 target bundle 为 **85.16 MiB（磁盘 92M；2401 文件/98 Mach-O/514 SBOM packages/377 Cargo crates；`WAS_BUNDLE_VERIFY_OK` bytes=90326331）**；R9 统一重建会把通过验证的完整包发布到上述 `dist` 默认交付位置。当前为内部 ad-hoc 签名，不是 Developer ID/公证对外发行物。
- `.app` 只携带运行所需内容：Python 独立运行时与依赖、Warfire 后端包、资源模板/音效/夹具、交接契约与复用的 `tools/art_pipeline` 相机/图集脚本、SBOM/许可证/锁文件。
- `backend/.venv`、`pyvenv.cfg`、`tests/`、`test_*.py`、`__pycache__`、`*.pyc`、`.DS_Store`、`.git` 不进入 bundle。

## 2. 自包含 Python 运行时

锁定文件：`apps/warfire_asset_studio/scripts/package_runtime_lock.json`。

- 运行时：`python-build-standalone` release `20261215`，CPython `3.13.18`，Apple Silicon arm64 `install_only_stripped`。
- 下载 URL、文件大小与 SHA-256 固定在锁定文件中；下载后按字节数和 SHA-256 强制校验，否则构建失败。
- Python 依赖：从 `backend/requirements.lock` 固定为 24 个 wheel（排除安装后丢弃的 `pip`），每个 wheel 记录 PyPI 精确 URL、版本和 SHA-256。运行时 `pip` 在装完 wheel 后删除，不留在包内。
- 打包脚本：`scripts/package_payload.py`（prepare/finalize）、`scripts/package_sign.py`、`scripts/package_verify.py`。
- 清理：删除 tkinter/tcl/tk/idle/ensurepip/头文件/包管理工具、wheel 测试目录与测试文件、`__pycache__`、字节码与 `.DS_Store`；只留下 4 个确需的后端夹具/契约和 2 个被实际调用的 `tools/art_pipeline` 复用模块。
- Python 运行时路径：`Contents/Resources/was/runtime/python/bin/python3.13`；sidecar 显式设置 `PYTHONNOUSERSITE=1`、`PYTHONDONTWRITEBYTECODE=1`、`-P`，并以已创建的持久化工作区为 cwd，不向只读 App 包写入字节码。
- 自包含验证不依赖当前机器 Homebrew：`package_verify.py` 递归检查所有 Mach-O 的 `otool -L` 依赖和 `LC_RPATH`（只允许系统库与包内相对引用），检查符号链接不逃逸 App，禁用 Homebrew/pyvenv 残留，并将载荷复制到新的带空格路径，以 `env -i` 风格最小环境和 `DYLD_PRINT_LIBRARIES=1` 启动真实后端并访问 `/api/health`。

## 3. 锁定前端与 Rust 依赖

- 前端：`build_app.sh` 每次执行 `npm --prefix frontend ci`（不因 `node_modules` 已存在而跳过），生产构建后扫描 `was-dev-token`、`VITE_WAS_TOKEN`、`VITE_WAS_API_URL`。
- Rust/Tauri：`cargo tauri build --bundles app --no-sign --config <generated override> -- --locked`，资源覆盖文件只映射 `build/bundle_payload/was`，避免 Tauri 复制原始 backend 的 `.venv`/测试；`npm`、`Cargo` 精确锁文件及运行时锁文件复制进 bundle 的 `Contents/Resources/was/package-locks/`。
- 当前构建机为 macOS arm64；锁定的运行时不支持 Intel 或其它平台，遇到不匹配架构构建会明确失败，不伪装可用。

## 4. 签名、验证与安装回滚

1. `build_app.sh` 生成干净载荷并调用 Tauri（`--no-sign`），再运行 `package_payload.py finalize` 写入 `SBOM.spdx.json`、`PACKAGE_MANIFEST.json`、通知与许可证。
2. `package_sign.py` 按正确顺序签名：先包内所有常规 Mach-O（Python dylib/扩展模块等）由深到浅，再嵌套 bundle，最后主 `.app`；签名前删除 wheel 携带的外部构建机 `LC_RPATH`（当前会移除 Pillow 内 `/Users/runner/...` 的未使用路径）。
3. 对 Tauri 构建产物执行 `package_verify.py --smoke` 与 `codesign --verify --deep --strict --verbose=2`；任何非零退出即失败。`install_app.sh` 不使用 `|| true`，也不在安装时重签来掩盖源包问题。
4. release 构建随后在 `dist/` 内创建隐藏 staging 目录，用 `ditto` 复制完整 `.app`，再对副本执行 `package_verify.py` 与严格 `codesign` 验签；两者都通过后才把旧 `dist/Warfire Asset Studio.app` 移开并原子替换为已验证副本。复制或副本验证失败时保留上一份默认交付物并清理本轮 staging。
5. `install_app.sh` 仅在用户选择可选安装时执行：先在目标目录内创建隐藏 staging 目录并用 `ditto` 复制，验证 staging 的签名与自包含结构；验证通过后把旧 App 原子改名为待替换备份、把 staging 移到目标路径，再验证最终副本。只有本调用已成功备份旧 App（`ROLLBACK_READY=1` 且备份存在）时，失败路径才会隔离失败副本并恢复旧 App；staging/`ditto`/验签/负载校验失败绝不触碰现有 `DEST_APP`。EXIT trap 幂等并显式保留原始退出码；成功安装把旧版本轮换为 `.previous`，隐藏 staging 目录在成功或失败后清理。`tests/package_install_rollback.py` 在临时目录覆盖 `ditto`、staging codesign、staging `package_verify`、rename、最终 codesign/`package_verify` 故障注入及成功轮换，不触碰 `~/Applications`。
6. 安装前后执行 `scripts/package_cleanup.py --installed`（以及 `--verify-none`）确认只读清理无残留。

## 5. Sidecar 进程生命周期与敏感环境

- `src-tauri/src/sidecar.rs` 通过 `backend_environment` 构造最小环境白名单，不继承整份父环境：仅基础 `HOME/USER/LOGNAME/TMPDIR/TMP/TEMP/LANG/LC_*/TZ`、必要 `WAS_*` 运行时配置、`ARK_API_KEY`/`FAL_KEY`（仅给后端主进程）以及显式 Python 变量。
- 生成令牌仅通过 `WAS_API_TOKEN` 传给后端，绝不写入命令行；日志缓冲区会替换令牌值；`WAS_PARENT_PID` 传给后端，主代理已在 `backend/warfire_asset_studio/__main__.py` 实现 0.5s 父进程监视并把 `server.should_exit=True`。
- Rust 使用独立进程组启动后端；退出/关闭时先向进程组发 `SIGTERM`、等待、必要时升级到 `SIGKILL`，同时清理 PID 注册文件 `~/Library/Application Support/Warfire Asset Studio/run/sidecars/<pid>.json`（0600、无令牌），并运行后台子进程监视线程更新失败状态。
- `scripts/package_cleanup.py` 只匹配“Python 解释器前缀 + 精确 `-m warfire_asset_studio`/`__main__.py` 模块签名”，从不输出命令行原文：
  - `--orphans`：仅 PPID=1 或注册父进程已不存在的后端；
  - `--installed`：额外纳入安装 bundle 内后端和 Tauri App 直接子进程，不杀同机其它开发/测试 Python；
  - `--workspace PATH`：定向清理某测试工作区；
  - `--all`：显式全量清理所有已确认的本 App 后端（隔离测试/最终清理使用）；
  - `--verify-none`：只检查残留，不以固定 `sleep` 假装清理成功。
- 正式回归 `tests/test_round2_core.py::test_package_cleanup_matches_only_warfire_backend_python` 使用合成进程表验证：普通 Python/shell/rg/其它模块不误杀；PPID=1、安装包内后端与注册表父进程消失的 orphan 被正确选中（`--installed` 同样纳入 dead-parent orphan）。
- **后端侧环境边界（已接入）**：Rust 只控制传给后端主进程的 env；后端由 `subprocess_env.py` 为 Blender/Godot 等子进程构造最小白名单环境并剥离 `WAS_API_TOKEN`/`ARK_API_KEY`/`FAL_KEY`/`VITE_*`，已接入 pipeline/environment/godot_verify 与 P3/P5 调用路径。`launchctl setenv ARK_API_KEY` 已从 README 建议中移除。

## 6. 许可证、SBOM 与复核命令

包内：

- `Contents/Resources/was/THIRD_PARTY_NOTICES.md`：运行时与 Python wheel 来源/许可摘要；源文件在 `apps/warfire_asset_studio/THIRD_PARTY_NOTICES.md`。
- `Contents/Resources/was/licenses/Python-3.13.18-LICENSE.txt` 与 `licenses/python/<package>/`：Python 与 wheel 许可证原文；仓库另存 `apps/warfire_asset_studio/resources/licenses/Python-3.13.18-LICENSE.txt`。
- `Contents/Resources/was/licenses/javascript/`：从已安装 npm 包复制的许可证文件。
- `Contents/Resources/was/licenses/rust/<crate>-<version>/`：`package_payload.py prepare` 与 `finalize` 都会逐一锁定 crate 生成。脚本只读取本地 Cargo registry 缓存中的 `.crate`，先校验其 SHA-256 与 `Cargo.lock` 一致，再读取归档内 `Cargo.toml` 与顶层 `LICENSE*`/`COPYING*`/`NOTICE*`/`COPYRIGHT*` 文件；多许可按 SPDX 表达式规范化。归档没有独立许可证文件时生成 `LICENSE-METADATA.txt`，只记录真实声明与校验来源，不伪造许可证正文。
- `Contents/Resources/was/SBOM.spdx.json`：SPDX 2.3，包含 app、CPython runtime（含固定 SHA-256）、24 个 Python wheel（URL/版本/SHA-256/许可）、已安装 npm 包（版本/完整性校验/许可）及全部 Cargo 锁定包。Cargo 的 `licenseDeclared`/`licenseConcluded` 来自校验过的 crate `Cargo.toml`；任一锁定 crate 缺失缓存、校验和不匹配或许可声明不可解析时，`prepare`/`finalize` 与 `package_verify.py` 都明确失败，不写 `NOASSERTION` 兜底。`tests/package_sbom_licenses.py` 覆盖合成 crate、真实缓存覆盖统计及验证器对 `NOASSERTION`/空 `licenses/rust`/缺 crate 文件的阻断。
- `Contents/Resources/was/package-locks/{package_runtime_lock.json,package-lock.json,Cargo.lock}` 与 `PACKAGE_MANIFEST.json`。

隔离复核（不触碰 `.supervision/`、不发起真实付费 API）：

```bash
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire
# 0) 新缓存环境先在线预取全部 377 个 Cargo.lock crate；打包/校验本身只离线读取缓存，
#    任一缓存缺失都会明确失败，Cargo 包不会写 NOASSERTION 兜底。
PATH="$HOME/.cargo/bin:$PATH" cargo fetch --locked --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml
# 1) 构建（内含 npm ci、Cargo --locked、载荷校验、签名、严格验签、迁移路径启动冒烟）
apps/warfire_asset_studio/scripts/build_app.sh release
# 2) 独立复核默认交付物的签名、自包含与迁移运行
APP="apps/warfire_asset_studio/dist/Warfire Asset Studio.app"
codesign --verify --deep --strict --verbose=2 "$APP"
/usr/bin/python3 apps/warfire_asset_studio/scripts/package_verify.py "$APP" --smoke
# 3) 可选：安装到临时目标并重复一次验证 .previous/原子替换
apps/warfire_asset_studio/scripts/install_app.sh "$PWD/apps/warfire_asset_studio/build/package_install_probe" --no-build
apps/warfire_asset_studio/scripts/install_app.sh "$PWD/apps/warfire_asset_studio/build/package_install_probe" --no-build
# 4) 只检查本 App sidecar 残留（不误杀其它 Python）
/usr/bin/python3 apps/warfire_asset_studio/scripts/package_cleanup.py --installed --verify-none
# 5) Rust sidecar 单测（8 项）
PATH="$HOME/.cargo/bin:$PATH" cargo test --locked --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml
# 6) 逐文件核对工作树后端源码 ↔ Release .app ↔ 已安装 App（含 --self-test）
python3 apps/warfire_asset_studio/tests/package_source_sync.py --self-test
python3 apps/warfire_asset_studio/tests/package_source_sync.py
```

## 7. 2026-12-26 第三轮最终核验记录

- 主工作区 `scripts/build_app.sh release`：`WAS_BUNDLE_FINALIZED packages=514`；`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`；`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`；`WAS_BUNDLE_VERIFY_OK files=2382 macho=98 symlinks=0 sbom_packages=514 bytes=90272106`；`WAS_RELOCATED_SMOKE_OK`；`codesign --verify --deep --strict --verbose=2` → valid on disk + satisfies its Designated Requirement；包体 85.16 MiB / 磁盘 92M。
- 已执行 `scripts/install_app.sh "$HOME/Applications" --no-build`：安装到 `~/Applications/Warfire Asset Studio.app` 并保留 `.previous`；源包、staging 与最终安装副本均通过严格验签与 `package_verify.py --smoke`；`package_cleanup.py --installed --verify-none` 与 `--all --verify-none` 均为 found=0/residual=0，目标端口无监听。
- 全新隔离副本 `/tmp/was_round3_isolated_20261226_a` 内重新构建并安装到隔离目录：`WAS_BUNDLE_VERIFY_OK files=2382 macho=98 symlinks=0 sbom_packages=514 bytes=90271920`；严格签名、迁移启动冒烟、隔离安装副本验签与清理全部通过。
- 打包专项回归：`tests/package_install_rollback.py` → **7/7 PASS**（ditto、staging codesign、staging package_verify、rename、final codesign、final package_verify、成功轮换）；`tests/package_sbom_licenses.py` → **16/16 PASS**（377/377 crate resolved、missing=0、SBOM 514 包，NOASSERTION/空 `licenses/rust`/缺 crate 均阻断）；`tests/package_source_sync.py --self-test` → **4/4 PASS**。
- 逐文件一致性：`tests/package_source_sync.py` 对主工作区和隔离副本分别核对工作树后端 ↔ Release `.app` ↔ 安装 App，均为 **30/30 文件 SHA-256 完全一致**，missing/extra/mismatch 均为空；`generation.py` 三处均为 `402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5`。
- 包内核查：无 `.venv`/`pyvenv.cfg`/`tests/test_*.py`/`__pycache__`/`*.pyc`/`.DS_Store`；包内 Python 与主二进制 `otool -L` 无 `/opt/homebrew` 或 `/usr/local`；包含 `SBOM.spdx.json`（514 包）、`PACKAGE_MANIFEST.json`、`THIRD_PARTY_NOTICES.md`、`package-locks/{package_runtime_lock.json,package-lock.json,Cargo.lock}` 与 `licenses/`（Python、JavaScript、377 个 Cargo crate 的 613 个许可文件 + 36 个 metadata 记录）。
- 第三轮交付时点：真实 Ark/fal 付费调用、正式复杂美术人工审核与 Tauri 原生桌面人工验收未执行；当时问题列表等待独立复验。后续第四轮已独立关闭 R3-01/02/03，其余转列 R4-01～R4-06 非阻断加固。实际命令与结果记录见 `.development/TEST_RESULTS.md`、`.development/FIX_LOG.md` 与 `.development/PROGRESS.md`。

## 8. 第四轮独立复验记录（2026-12-26 16:59 冻结）

- 监督者 `ROUND4_REPORT.md` / `ROUND4_ISSUES.md`：核心内部 V1.0 主流程验收通过、未发现剩余 S0/S1；R3-01/02/03 已关闭。包体验证通过 `WAS_BUNDLE_VERIFY_OK files=2382 macho=98 sbom_packages=514`、严格签名、`WAS_RELOCATED_SMOKE_OK`、源码/Release/安装包后端 30/30 哈希一致，无孤儿后端/端口。
- 非阻断后续加固 R4-02/R4-06：安装器停止旧后端的时机与 `.previous` 轮换/SIGKILL 恢复窗口；SPDX 表达式 token 级校验、Python/npm 许可文件覆盖、包内绝对路径文本/失效 shebang 清理；`package_verify --smoke` 尚未启动完整 Tauri 主程序。当前包只用于本机内部验收，不用于 Gatekeeper 对外分发。
- 真实付费调用、正式复杂资产/人工美术审核与 Tauri 原生桌面人工验收边界继续保留。

## 9. 第五轮最终重建与安装记录（2026-12-26，开发自测/待独立复验）

- `scripts/build_app.sh release`：`WAS_BUNDLE_FINALIZED packages=514`；`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`；`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`；`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90274433`；`WAS_RELOCATED_SMOKE_OK`；严格 `codesign` valid；Tauri 报告 85.11 MiB，磁盘 92M。
- `scripts/install_app.sh "$HOME/Applications" --no-build`：staging/最终验签与 package_verify 全过，仅 staging 全过后停止旧后端一次，安装到 `~/Applications/Warfire Asset Studio.app` 并保留 `.previous`；安装副本 `package_verify --smoke` 通过。
- `package_source_sync.py`：自测4/4；工作树/Release/安装包后端30/30文件 SHA-256一致，`generation.py=402dd04d…d3888e5`。`package_cleanup --all --verify-none` found=0/residual=0，目标端口无监听、无PPID=1 Python、无 staging/journal 残留。
- 主机路径/失效 shebang 内部清理：真实构建 finalize 移除 console scripts/direct_url/sboms 并扫描 `/Users/`、`/private/tmp/`、`/opt/homebrew/` 为0；Python/npm/Cargo metadata-only 证据均随包可审计。R4-06 对外分发许可/公证仍暂缓，不宣称可对外 Gatekeeper 分发。

## 10. 第六轮 R6-01 重建与安装记录（2026-12-27，开发自测历史；后由第七轮独立复验关闭）

- `scripts/build_app.sh release`：`npm ci`；`vue-tsc --noEmit && vite build` → built in 1.67s（0 错误，仅既有 `GlbViewer` 690.06 kB chunk 提示）；`WAS_RUNTIME_IMPORT_OK`；`WAS_PAYLOAD_READY`；`WAS_BUNDLE_FINALIZED packages=514`；`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`；`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`；`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`；`WAS_RELOCATED_SMOKE_OK`；严格 `codesign --verify --deep --strict` valid；Tauri 85.13 MiB，磁盘 92M。
- `scripts/install_app.sh "$HOME/Applications" --no-build`：staging 与最终安装副本均 `WAS_BUNDLE_VERIFY_OK files=2400 macho=98 sbom_packages=514 bytes=90292683`、严格签名有效；`WAS_SIDECAR_CLEANUP scope=installed found=0 terminated=0 residual=0`；安装到 `~/Applications/Warfire Asset Studio.app`（92M），`.previous` 保留；`WAS_INSTALLED`。
- 安装副本 `package_verify.py --smoke` → `WAS_BUNDLE_VERIFY_OK files=2400 macho=98 sbom_packages=514 bytes=90292683` + `WAS_RELOCATED_SMOKE_OK`；`package_source_sync.py` 自测 `4/4`，工作树/Release/安装包后端 **30/30** SHA-256 一致（`generation.py=402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5`）；`package_cleanup.py --all --verify-none` → `found=0 terminated=0 residual=0 verify=ok`，无目标端口监听/无 PPID=1 Python 后端。
- 本节为提交前历史记录：当轮 R6-01/R5-01 为整改中/待复验，后由第七轮独立复验通过并关闭（见第 11 节最终重建记录）。方案 A 不支持多组 `JOINTS_n/WEIGHTS_n` 影响（数值合法多组也显式拒绝），未做旧历史坏版本追溯清理；R4-06 对外分发/公证/正式许可合规仍暂缓。

## 11. 第七轮独立复验关闭与提交后最终重建（2026-12-27）

- 监督方 `.supervision/ROUND7_REPORT.md` / `HANDOFF_ROUND7.md` 确认 **R6-01 独立复验通过并关闭，R5-01 一并关闭，本轮无新增未关闭问题**；冻结快照后端 159/159 OK（296.240s）、R6 回归 8/8、真实 Blender 5.3.1/Godot 4.8、两份用户 GLB、真实浏览器 UI 13/13、前端 typecheck/build、严格签名与源码同步 30/30 均通过。
- 本地提交（未 push）：`29f25cb57b415f098af7a38701678ff675f88b58` `完成 Warfire Asset Studio 第五、六轮监督整改`，49 个文件（40 修改 + 9 新增）；未使用 `git add -A`，未提交 `.supervision/`、`game/godot/*.gd.uid`、缓存/构建产物或 `WarfireAssetStudio/` 交接包文档改动。
- 提交后重建（`git status -- apps/warfire_asset_studio` 为空）：`scripts/build_app.sh release` → `vue-tsc --noEmit && vite build` **built in 1.01s**、`WAS_RUNTIME_IMPORT_OK`、`WAS_BUNDLE_FINALIZED packages=514`、`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`、`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`、`WAS_BUNDLE_VERIFY_OK files=2400 macho=98 symlinks=0 sbom_packages=514 bytes=90292683`、`WAS_RELOCATED_SMOKE_OK`、严格 `codesign` valid；Tauri 85.13 MiB / 磁盘 92M。证据 `/tmp/was_commit_29f25cb_build.log`。
- 重新安装与验证：`scripts/install_app.sh "$HOME/Applications" --no-build` → `WAS_INSTALLED /Users/wangchangdian/Applications/Warfire Asset Studio.app`（92M，`.previous` 保留），staging 与最终安装副本均 `WAS_BUNDLE_VERIFY_OK` + 严格签名有效；Release 与安装副本 `codesign --verify --deep --strict` 均 `valid on disk` + `satisfies its Designated Requirement`；安装副本 `package_verify.py --smoke` → `WAS_BUNDLE_VERIFY_OK files=2400 macho=98 sbom_packages=514 bytes=90292683` + `WAS_RELOCATED_SMOKE_OK`；`package_source_sync.py` → `WAS_SOURCE_SYNC_OK files=30 release=30/30 installed=30/30`。证据 `/tmp/was_commit_29f25cb_install.log`、`/tmp/was_commit_29f25cb_package_verify_installed.log`、`/tmp/was_commit_29f25cb_source_sync.json`。
- 旧进程退出与启动：启动前 `package_cleanup.py --all --verify-none` → `found=0 terminated=0 residual=0 verify=ok`、候选端口无监听；启动后 App 进程 PID 69033（`/Users/wangchangdian/Applications/Warfire Asset Studio.app/Contents/MacOS/warfire-asset-studio`）与内置后端 PID 69047（`127.0.0.1:59885`）运行，`GET /api/health` 返回 `{"ok":true,"name":"Warfire Asset Studio","version":"1.0.0-p1","paid_cloud_enabled":false}`；旧仓库 Release 路径无残留进程。
- 保留边界：方案 A 显式拒绝任意 n≥1 的 `JOINTS_n/WEIGHTS_n`（含数值合法多组）；不追溯清理旧 workspace 历史坏版本；真实 Blender 4.3.2 未实机；未调用收费 API/未做长时大批量压测；R4-06 对外分发/公证/正式许可合规暂缓。

## 12. 第八轮整改工作树内部重建与安装记录（2026-12-27，待独立复验）

- `scripts/build_app.sh release`（当前整改工作树，含新的 `history_inventory.py`）：`WAS_RUNTIME_IMPORT_OK`；`WAS_PAYLOAD_READY`；`WAS_BUNDLE_FINALIZED packages=514`；`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`；`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`；`WAS_BUNDLE_VERIFY_OK files=2401 macho=98 symlinks=0 sbom_packages=514 bytes=90326331`；`WAS_RELOCATED_SMOKE_OK`；严格 `codesign` valid；Tauri 85.16 MiB / 磁盘 92M。证据 `/tmp/was_r8_build.log`。
- `scripts/install_app.sh "$HOME/Applications" --no-build`：staging 与最终安装副本 `WAS_BUNDLE_VERIFY_OK files=2401 macho=98 sbom_packages=514 bytes=90326331`、严格签名有效；`WAS_INSTALLED /Users/wangchangdian/Applications/Warfire Asset Studio.app`（92M，`.previous` 保留）；安装副本 `package_verify.py --smoke` → `WAS_BUNDLE_VERIFY_OK` + `WAS_RELOCATED_SMOKE_OK`。证据 `/tmp/was_r8_install.log`、`/tmp/was_r8_package_verify_installed.log`。
- `package_source_sync.py` → `WAS_SOURCE_SYNC_OK files=31 release=31/31 installed=31/31`（新增 `history_inventory.py` 使比对文件数从 30→31）；Release 与安装副本严格 `codesign --verify --deep --strict` 均 `valid on disk` + `satisfies its Designated Requirement`；启动前清理 found=0/residual=0；新安装包进程 PID 58960、内置后端 PID 58966（`127.0.0.1:52784`）运行，`GET /api/health` → `{"ok":true,"name":"Warfire Asset Studio","version":"1.0.0-p1","paid_cloud_enabled":false}`。证据 `/tmp/was_r8_source_sync.json`、本次输出。
- 该历史 R8 包为当轮开发侧内部自测构建（仅供历史追溯）；R8-01/R8-02/R8-05/R8-06 已由第九轮监督复验确认关闭；R8-03/R8-04 仅审计记录、未开发 4.3.2 兼容；历史 workspace 版本仅只读 inventory，不自动删除/覆盖。

## 13. R9-05 免安装 `.app` 默认交付契约

- **固定输出**：`build_app.sh release` 的最终默认交付路径是 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app`，命令成功时打印 `WAS_APP_READY <该路径>`。`apps/warfire_asset_studio/dist/` 由仓库根 `.gitignore` 忽略，不提交构建产物，也不生成 zip/dmg。
- **直接启动**：默认交付是可直接双击的完整 `.app`，不需要 zip/dmg、解压、安装器或终端命令。构建脚本只在源包和 `dist` 暂存副本都通过 `package_verify.py`、严格 `codesign` 后才原子发布，避免留下半成品或把上一份验证通过的包提前删掉。
- **数据与只读边界**：打包 App 默认把数据存放在 `~/Library/Application Support/Warfire Asset Studio/workspace`（SQLite、`assets/`、`versions/`、`jobs/`、`published/` 与日志等均在此目录下）。App 本体只读，运行不要求写自身 bundle；将 `.app` 复制到任意本地目录后默认仍使用同一系统数据目录，不依赖仓库路径、`~/Applications` 或 `.venv`。开发脚本直接运行时仍使用仓库内 `build/warfire_asset_studio_workspace/`。
- **可选安装与回滚**：`install_app.sh` 仅作为可选的安装、升级和回滚工具，默认目标 `~/Applications/Warfire Asset Studio.app`，成功升级时把旧版本保留为 `~/Applications/Warfire Asset Studio.app.previous`。直接双击 `dist/Warfire Asset Studio.app` 不需要运行它。
- **签名与 Gatekeeper 边界**：内部构建使用 ad-hoc 签名，本机或内部复制后可直接双击。包若经网络下载或跨机器传输，macOS 可能附加 quarantine 并触发 Gatekeeper 阻止直接打开；这不改变内部构建的可运行性，但对外正式分发仍需 Developer ID 签名与 Apple 公证，本阶段暂缓。
- **搬迁与启动验收**：已从最终 R9 工作树执行完整 release 重建，并将 `dist/Warfire Asset Studio.app` 复制到全新的临时用户目录（Downloads 路径）后以 `open -na`（LaunchServices，等同 Finder 双击）实际启动；主进程与内置后端进程均来自临时 `.app` 路径，后端不引用仓库、`~/Applications` 或开发 `.venv`，`/api/health` 返回 `ok=true`。详细结果见第 14 节；脚本/文档一致性回归位于 `backend/tests/test_round9_portable_app_delivery.py`。

## 14. R9 最终重建、便携启动与同步证据（2026-12-27，开发自测 / 待复验）

- **重建**：从当前未提交 R9 工作树执行 `scripts/build_app.sh release`（`/tmp/was_r9_build.log`）：npm ci → Vue typecheck/Vite build `98 modules transformed`，内嵌 Python runtime import OK，Tauri release built，`WAS_BUNDLE_FINALIZED packages=514`，`WAS_CARGO_LICENSES crates=377 files=613 metadata_only=36`，`WAS_CODESIGN_OK unsigned_macho=97 nested_bundles=0 removed_rpaths=1`，`WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150`，`WAS_RELOCATED_SMOKE_OK`，Tauri 85.27 MiB；发布到固定默认交付物 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app`（`du -sk` 94,000 KiB，`du -sh` 92M），并输出 `WAS_APP_READY`。
- **签名与包验证**：对 dist 产物执行 `/usr/bin/codesign --verify --deep --strict --verbose=2` → `valid on disk` + `satisfies its Designated Requirement`；`package_verify.py <dist> --smoke` → `WAS_BUNDLE_VERIFY_OK files=2403 macho=98 symlinks=0 sbom_packages=514 bytes=90438150` + `WAS_RELOCATED_SMOKE_OK`（`/tmp/was_r9_codesign.log`、`/tmp/was_r9_package_verify_dist.log`）。
- **可选安装与源码同步**：`scripts/install_app.sh "$HOME/Applications" --no-build` → `WAS_INSTALLED /Users/wangchangdian/Applications/Warfire Asset Studio.app`（92M，`.previous` 保留），staging/最终副本严格签名与 `package_verify` 均通过（`/tmp/was_r9_install.log`）。`package_source_sync.py --bundle <dist> --installed ~/Applications/... --json` → `files=33`、release **33/33**、installed **33/33**，missing/extra/mismatch 0，`generation_sha256=402dd04d788238a6d8845c4c773f98351e2b1c8ec748eb077a9606de0d3888e5`（`/tmp/was_r9_source_sync.json`）。
- **临时用户 Downloads 启动**：复制 dist `.app` 到 `/tmp/was_r9_relocated_user.Sy13HD/Downloads/Warfire Asset Studio.app`，`codesign --verify --deep --strict` 有效后 `open -na`：App PID 99423 为 `/private/tmp/.../Downloads/.../Contents/MacOS/warfire-asset-studio`；内置后端 PID 99443 为 `/private/tmp/.../Downloads/.../Contents/Resources/was/runtime/python/bin/python3.13 -P -m warfire_asset_studio --host 127.0.0.1 --port 0 --workspace '/Users/wangchangdian/Library/Application Support/Warfire Asset Studio/workspace'`，说明不依赖仓库、`~/Applications` 或 `.venv`。监听 `127.0.0.1:52495`，`GET /api/health` → `{"ok":true,"name":"Warfire Asset Studio","version":"1.0.0-p1","paid_cloud_enabled":false}`（`/tmp/was_r9_relocated_processes.log`、`/tmp/was_r9_relocated_lsof.log`、`/tmp/was_r9_relocated_health.json`）。验证后已停止两进程并清理临时副本，`package_cleanup.py --all --verify-none` → `found=0 terminated=0 residual=0 verify=ok`（`/tmp/was_r9_final_cleanup.log`）。
- **边界**：该包为内部 ad-hoc 签名，不上架、不宣称 Developer ID/公证；经网络下载或跨机器传输可能被 quarantine/Gatekeeper 阻断，对外正式分发仍需后续签名/公证。R9-01～R9-05 仍为**整改中/待复验**，等待监督方独立复验。
