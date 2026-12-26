# Warfire Asset Studio 打包、自包含运行时与进程安全

本文记录 P6 内部 macOS 交付包的当前事实。**第七轮独立复验已确认 R6-01/R5-01 通过并关闭；整改提交 `29f25cb57b415f098af7a38701678ff675f88b58` 后已从提交后源码重建 Release、重新安装并启动新包（未 push）**：完成前端构建、严格签名、`package_verify --smoke`、源码一致性 30/30、清理与 `/api/health` 启动验证。下面第五轮及更早数据仅历史。ad-hoc 签名包仅本机内部使用，不是 Developer ID/公证对外发行物。

## 1. 产物与原则

- 构建入口：`apps/warfire_asset_studio/scripts/build_app.sh debug|release`
- 安装入口：`apps/warfire_asset_studio/scripts/install_app.sh [target-dir] [--no-build]`
- 目标：`apps/warfire_asset_studio/src-tauri/target/release/bundle/macos/Warfire Asset Studio.app`
- 当前 release **85.13 MiB（磁盘 92M；2400 文件/98 Mach-O/514 SBOM packages/377 Cargo crates；`WAS_BUNDLE_VERIFY_OK` bytes=90292683）**，对应 2026-12-27 整改提交 `29f25cb57b415f098af7a38701678ff675f88b58` 后重建产物；内部 ad-hoc 签名，不需要 Apple Developer ID、公证或上架。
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
3. 强制 `codesign --verify --deep --strict --verbose=2`；任何非零退出即失败。`install_app.sh` 不使用 `|| true`，也不在安装时重签来掩盖源包问题。
4. `install_app.sh` 先在目标目录内创建隐藏 staging 目录并用 `ditto` 复制，验证 staging 的签名与自包含结构；验证通过后把旧 App 原子改名为待替换备份、把 staging 移到目标路径，再验证最终副本。只有本调用已成功备份旧 App（`ROLLBACK_READY=1` 且备份存在）时，失败路径才会隔离失败副本并恢复旧 App；staging/`ditto`/验签/付载校验失败绝不触碰现有 `DEST_APP`。EXIT trap 幂等并显式保留原始退出码；成功安装把旧版本轮换为 `.previous`，隐藏 staging 目录在成功或失败后清理。`tests/package_install_rollback.py` 在临时目录覆盖 `ditto`、staging codesign、staging `package_verify`、rename、最终 codesign/`package_verify` 故障注入及成功轮换，不触碰 `~/Applications`。
5. 安装前后执行 `scripts/package_cleanup.py --installed`（以及 `--verify-none`）确认只读清理无残留。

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
# 2) 独立复核签名、自包含与迁移运行
APP="apps/warfire_asset_studio/src-tauri/target/release/bundle/macos/Warfire Asset Studio.app"
codesign --verify --deep --strict --verbose=2 "$APP"
/usr/bin/python3 apps/warfire_asset_studio/scripts/package_verify.py "$APP" --smoke
# 3) 安装到临时目标并重复一次验证Previous/原子替换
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
