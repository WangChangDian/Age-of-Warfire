# 烽火纪元开发环境现状

> 更新时间：2026-12-31（Mac Apple Silicon 正式验证基线仍为 Blender 5.3.1 + Godot 4.8 + Python 环境；第十一轮收尾批次 2 只做统一前置与批量恢复，不新增外部 AI 权重/安装工具：完整后端 **249/249 OK（684.759s，0 skipped）**、Vite **108 modules / 1.14s**、真实 Mac 批量恢复探针与真实 Chrome 前置验证通过；批次 2 仍为**整改中/待监督独立复验**，R10-18-R1/R10-19 已由监督方关闭。未实机 Blender 4.3.2、未调用收费 API、未修改用户原始 GLB。）

> 更新时间：2026-12-30（Mac Apple Silicon 正式验证基线 Blender 5.3.1 + Godot 4.8 未变；第十一轮收尾批次 1 仅落地 R10-18-R1/R10-19 整改与打包前端防护验证：完整后端 243/243 OK（700.115s，0 skipped）、Vite 108 modules、Release 2406 files/bytes=90773011、安装副本真实 Blender rig 后 0 pyc 且 strict codesign/`package_verify --smoke` 通过；**R10-18-R1、R10-19 整改中/待监督独立复验**。未新增外部 AI 权重、未修改用户原始 GLB、未调用收费 API，未验证 Blender 4.3.2/长时压测/正式美术人工验收。）

> 2026-12-29 · WAS 审计容器为 Linux x86_64、Python 3.12.14、Blender 4.3.2、Godot 4.7.2。两项外部工具仅作脚本诊断，正式制作受阻。工作区已增加 Godot 4.8 稳定版检测。目标 Mac 基线不变。 [审计报告与清单](warfire_asset_studio/FINAL_AUDIT.md)

> 更新时间：2026-12-27（轻量版 Warfire Asset Studio V1.0 **R8-01/R8-02/R8-05/R8-06 已由第九轮监督复验确认关闭；R9-01～R9-05 整改中/待监督独立复验；本轮整改已按用户指令本地提交，未 push**；本机唯一正式验证基线仍为 macOS Apple Silicon + Blender 5.3.1 + Godot 4.8 + Python 3.13；环境检测显式验证矩阵仅 5.3.1 ready，其他版本 blocked/unverified。R8-03/R8-04 仅保留第三方 Linux/Blender 4.3.2 审计记录，按用户要求不开发 4.3.2 兼容；R6-01/R5-01 及 R5-02～R5-08/R5-10/R5-11/R4-01～R4-05 的第七轮关闭结论保持有效。原始用户 GLB 未改；收费 API/长时大批量压测/对外分发合规暂缓。R9-03 仅修正前端对后端 `reason_code` 的展示映射与工具权重解释，不改变本机工具环境或自动安装/下载策略。）
> 2026-12-22 历史环境：M1B-R3-E 地表自然过渡/水岸布局/视图表 MISSING 修复收口：未新增安装/依赖，最终证据目录 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`；BLD-CAP-03 与 BLD-CAP-01/02 工具仍保持验证后卸载；产品代码基线未变
> 适用阶段：Godot 4.8 完整客户端 App（ADR-0013）；当前开发调试标识 `com.warfire.game`，正式 Android applicationId / iOS Bundle ID 与发布签名未配置。
> 架构边界（M0）：当前 P1 联机为 Godot Headless + Spring Boot 控制面 + ENet/UDP + 20 Tick/s（TRANSITIONAL）；TARGET 为 Java 21 + Netty + 纯 Java Simulation Core + 30 Tick/s/15 Hz 初始测试基线 + WSS/TLS/Protobuf（ADR-0015），尚未迁移。当前环境只记录本机真实工具链，不把目标依赖写成已安装。
> 当前设备安装状态、包哈希、验收事实与未完成项以 [STATUS.md](STATUS.md) 为准；历史环境与旧宿主流水见 [ENVIRONMENT_HISTORY.md](archive/history/ENVIRONMENT_HISTORY.md)。

## 1. 当前开发环境与工具链

### 1.1 开发机与版本控制

| 项目 | 当前值 |
|---|---|
| 机型 | Apple M5，24 GB RAM |
| 系统 | macOS 27.2.1（arm64，Build 26B131） |
| 可用磁盘 | 约 522 GiB（2026-12-22 检查；容量 926 GiB，`df -h /`） |
| Git | 2.54.0；远程 `git@gitee.com:wcd2/age-of-warfire.git` |
| Git LFS | 客户端 git-lfs 3.8.1 已安装；仓库未使用 LFS 管理大文件，`.gitattributes` 仅含文本/二进制规则 |

大体积美术、音频和构建产物不得直接提交 Git；资源只提交清单、SHA-256 和获取脚本，托管与分发方案按项目负责人安排执行。

### 1.2 Godot

| 项目 | 当前值 |
|---|---|
| 编辑器 | `/Applications/Godot.app` |
| 版本 | `4.8.stable.official.6b1d9928d` |
| 导出模板 | `~/Library/Application Support/Godot/export_templates/4.8.stable/`（版本文件 `4.8.stable`） |
| Android 模板 | `android_debug.apk`、`android_release.apk`、`android_source.zip` |
| iOS 模板 | `ios.zip`（含 `libgodot.ios.release.xcframework`、MoltenVK） |
| Android SDK 设置 | `export/android/android_sdk_path = /Users/wangchangdian/Library/Android/sdk` |
| Java SDK 设置 | `export/android/java_sdk_path = /Users/wangchangdian/Library/Java/JavaVirtualMachines/ms-17.0.20.1/Contents/Home` |

Godot Editor、Android 模板与 iOS XCFramework 必须保持同一 `4.8.stable` 版本，禁止单独升级其中一项。

### 1.3 Android 工具链

| 项目 | 当前值 |
|---|---|
| Android Studio | 2026.1 |
| SDK 根目录 | `/Users/wangchangdian/Library/Android/sdk` |
| platform-tools | 37.0.0（`adb` 可用） |
| build-tools | 36.1.0 |
| platforms | `android-36`、`android-36.1`（另有 34） |
| cmdline-tools | `cmdline-tools/latest` 24.0.0 |
| NDK | 29.0.14206865（Godot 4.8 推荐）；30.0.16248370 仍在 |
| CMake | 3.22.1 |
| JDK | OpenJDK 17.0.20.1（Godot 使用）；系统默认 JDK 21 |
| 当前 Android Debug 签名 | Godot 本地 debug keystore：`~/Library/Application Support/Godot/keystores/debug.keystore`（不是 `~/.android/debug.keystore`） |

Android 构建使用 Godot `Android` 导出预设；当前开发包名为 `com.warfire.game`，正式 applicationId 仅在发布阶段另行配置。

### 1.4 iOS 工具链、签名与限制

| 项目 | 当前值 |
|---|---|
| Xcode | 27.3（Build 27C47）；`xcrun devicectl --version` 699.4（2026-12-22 检查） |
| iOS SDK | 27.2 |
| CocoaPods | 1.17.0 |
| 模拟器 | iOS 27.0 运行时可用 |
| 当前真机 | iPhone 11（`iPhone12,1`，UDID `00008030-0009203A263B402E`，iOS 27.2.1） |
| 当前开发 Profile | `WarfireGame_Development_iPhone11`，UUID `bc54b8df-19e6-447e-bfec-cd7832854311`，Bundle ID `com.warfire.game`，Team `TKHFWTT3L9` |
| 签名材料 | 公钥 `.cer`、Development Profile、CSR 可在授权下入库（`docs/signing/ios/`）；p12、私钥与密码仅存本机 `signing/ios/` 与安全存储，不入库 |

已知限制：

- Godot 4.8 `ios.zip` 的模拟器切片存在架构不匹配：simulator `libgodot.a` 为 x86_64，而 AccessKit simulator 切片为 arm64，当前 iOS 模拟器无法完成链接；真机 arm64 构建不受此限制。证据 `~/.warfire/smoke/godot-standalone-ios-20261215/ios-simulator-blocker.txt`。
- 旧交接 Profile 绑定其它 Bundle ID，不能用于 `com.warfire.game`；当前使用新创建的 Development Profile。
- 正式 Distribution Profile、App Store 配置与正式发布包尚未创建。

### 1.5 Python、Schema 与契约

| 项目 | 当前值 |
|---|---|
| 默认 `python3` | 3.13.16（Homebrew Python 3.13） |
| 系统 Python | 3.9.6，未删除 |
| 项目虚拟环境 | `.venv/`（Python 3.13） |
| 依赖 | `jsonschema 4.26.0`、`referencing 0.37.0`，见 `tools/requirements.txt` |
| Schema 校验 | `.venv/bin/python tools/validate_content_templates.py` |
| 内容校验 | `python3 tools/validate_content_pack.py game/godot/data/content_packs/core.base` |
| 网络/控制面契约 | `contracts/http-openapi.yaml`（OpenAPI 3.1.0 / API 0.6.0）、`docs/protocol/GAME_PROTOCOL.md`（协议 v1） |

### 1.6 远程开发依赖与安全约束

- 远程连接信息只存本机 `~/.warfire/dev.env`（`chmod 600`），地址、账号、密码、数据库口令与 Token 不写仓库。常用变量包括 `WARFIRE_DB_*`、`WARFIRE_REDIS_*`、`WARFIRE_JOIN_TICKET_SECRET`、`WARFIRE_CONTENT_CATALOG_HASH`、`WARFIRE_GAME_SERVER_*`；完整列表沿用该本地文件。
- PostgreSQL 服务 `postgres:16`，当前版本 16.15，开发库 `warfire_dev`；首版基线基线见 `docs/adr/0008-postgresql-version-baseline.md`。
- Redis 6.0.20 使用 DB 11，键前缀 `rts:`；游戏后端当前不使用服务器上的 MySQL 8.0.30。
- 本机未安装 Docker；Spring Boot 4.2.0 使用 Maven Wrapper 3.10.3 直接连接远程 PostgreSQL/Redis。
- 远程 PostgreSQL/Redis 端口当前暴露在公网地址且游戏侧未强制 TLS，服务器 CentOS 7 已 EOL；正式环境前必须收敛来源 IP、启用 TLS 并评估迁移到受支持系统。
- 所有密码、Token、签名私钥、keystore、p12 均不得提交 Git；`signing/` 与构建产物目录不纳入仓库。

### 1.7 2.5D 美术工具链与隔离验证环境（2026-12-22 检查）

| 项目 | 当前值 |
|---|---|
| Blender | `/Applications/Blender.app/Contents/MacOS/Blender`，**Blender 5.3.1**（arm64，build `6dba84d904e6`，build date 2026-12-08；不在全局 `PATH`） |
| Blender Python | 3.13.13（Blender 内置；运行 `tools/art_pipeline/blender_batch_render/` 脚本） |
| Godot | `/Applications/Godot.app/Contents/MacOS/Godot`，**4.8.stable.official.6b1d9928d**（与导出模板同版本；详见 §1.2） |
| 系统 Python（图集/预览/Validator） | `/usr/bin/python3` **3.9.6**；Pillow **11.3.0**、NumPy **2.0.2**（2026-12-22 实测） |
| 默认 `python3` | 3.13.16（Homebrew Python 3.13；工具脚本通用校验使用，图像校验使用 `/usr/bin/python3`） |
| Node / npm | Node `v24.24.0`（`~/.nvm/versions/node/v24.15.0/bin`），npm `11.12.1`（2026-12-22 实测；另有 `/Applications/ChatGPT.app/.../node` 在 PATH 中） |
| `uv` | **本机未安装**（2026-12-22 `command -v uv` 无结果；BLD-CAP-02 也未安装）；如后续按 U-D5 使用，只允许隔离安装到仓外目录（如 `~/.warfire/env/`），不得全局安装或污染系统 Python；安装后在本文件按事实补记 |
| Blender 自动化能力矩阵（BLD-CAP-01） | 2026-12-22 实际执行 20 项（证据 `~/.warfire/smoke/m1-blender-capability-20261222/`、`tools/blender_capability/MATRIX.md`、`capability_matrix.json`）：`HEADLESS_FULL=14`、`HEADLESS_PARTIAL=4`（9/11/13/18）、`UI_CONTEXT_REQUIRED=2`（8/20）、`EXTRA_PLUGIN_OR_TOOL_REQUIRED=0`、`UNVERIFIABLE=0`；主批处理继续 CLI+bpy（见 `BLENDER_PIPELINE_RECOMMENDATION.md`），失败/部分日志均已保留 |
| MCP 隔离验证（BLD-CAP-02，U-D4 已授权） | 2026-12-22 评估 2 候选：`ahujasid/mcp-for-blender` 2.7.0（GPL-3.0-or-later，未安装/未实测）与 `EL4CTEO/rust-blender-mcp` 0.6.0（Apache-2.0，tag v0.6.0 commit `5eea21104a68ec7e6d10d7f17fa48698a03ed24a`，npm 官方包 SHA-256 校验）。后者固定版本隔离安装到 `~/.warfire/env/rust-blender-mcp-0.6.0/`（独立 HOME + 独立 `BLENDER_USER_CONFIG/SCRIPTS/EXTENSIONS`；Rust 二进制无需 Python venv），实测 10/10 PASS（`127.0.0.1:19876` 回环 lsof 证据、96×96 EEVEE 渲染、断连重连、guarded 拦截文件/子进程、卸载清理）；**验证后已停止并卸载**：删除隔离 env、隔离 HOME/bridge 缓存与空 `~/.warfire/env`，无残留进程/19876 端口，未改全局 Blender 配置；`~/.warfire/env/` 当前不存在。证据 `~/.warfire/smoke/m1-blender-capability-20261222/mcp/evidence/validation_results.json` 与 `tools/blender_capability/MCP_REVIEW.md` |
| 隔离验证目录现状 | `~/.warfire/env/` 当前不存在（BLD-CAP-02 MCP 与 BLD-CAP-03 Image-to-3D 验证后均已卸载）；后续任何隔离工具仍只允许位于仓外 `~/.warfire/env/` 或临时隔离目录，不污染全局/系统 Python |
| AI 视觉反馈闭环（BLD-CAP-03，U-D5 已授权） | 2026-12-22 当前 Agent 多模态 `read` 工具实际读取 5 张已提交 M1B-R3 图像（只读）→ CAP 沙盒 2 轮修改/重渲染（`tools/blender_capability/scripts/visual_loop_sandbox.py`：before/round1/after 1280×720 + 对比图）；仅评审辅助、不替代负责人验收；未改 R3 证据/资产；证据 `~/.warfire/smoke/m1-blender-capability-20261222/visual_loop/`、`tools/blender_capability/VISUAL_LOOP.md` |
| 本地 Image-to-3D（BLD-CAP-03，U-D5 已授权） | 2026-12-22 评估 2 候选：`VAST-AI-Research/TripoSR`（commit `107cefdc244c39106fa830359024f6a2f1c78871`，MIT 代码+权重）隔离安装到 `~/.warfire/env/image-to-3d-triposr/`（Python 3.12.15 venv；总 2.7G：venv 1.1G + 权重 1.6G + 源码 63M；`model.ckpt` 1,677,246,742 bytes SHA-256 `429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee` 与 HF 官方一致，ModelScope 公共镜像下载、无上传）；torch 2.6.0 + transformers 4.35.0 + torchmcubes 0.1.0（CPU 源码编译，MPL-2.0）；`huggingface.co` 直连超时改用 hf-mirror/ModelScope 并校验 SHA。实测 MPS 推理 1.208s/总 6.089s、峰值内存约 3.6GiB、14,002 顶点/27,880 三角面（无 UV/非水密/9 分量/顶点色/任意尺度），OBJ/GLB 可导入 Blender 5.3.1（减面/自动权重测试通过）；**仅技术可行性，粗糙块面不满足 P0 生产标准，不作正式资产**。兼容补丁：隔离副本 `tsr/models/isosurface.py` 将 marching-cubes 密度移到 CPU；trimesh 升级 5.2.6/numpy 2.5.5（rembg 依赖）解决 `.ptp()` 冲突。`openai/shap-e`（MIT）仅元数据评估未安装/未运行。**验证后已删除隔离 env/权重/缓存**（`~/.warfire/env` 当前不存在、无残留进程/端口）；证据 `~/.warfire/smoke/m1-blender-capability-20261222/image_to_3d/`、`tools/blender_capability/IMAGE_TO_3D_FEASIBILITY.md` |
| M1A 环境检查证据 | `~/.warfire/smoke/m1-blender-env-20261221/ENVIRONMENT_REPORT.md`（2026-12-21 PASS；当时可用约 513 GiB） |
| M1B-R2 美术证据 | `~/.warfire/smoke/m1b-r2-egypt-art-20261222/EVIDENCE.md`（技术样张，M1B-R2 技术收口独立复核通过；U-D1=A 视觉方向不批准；详见 [STATUS.md](STATUS.md)） |
| M1B-R3-E 最终美术证据 | 2026-12-22 全新从零生成 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`（`EVIDENCE.md` 状态 IN_REVIEW）：无新增安装/依赖（Blender 5.3.1、Godot 4.8、系统 Python 3.9 + Pillow/NumPy 沿用），`~/.warfire/env/` 仍不存在；Validator v3 291/291、`test_art_pipeline.py` 19 个负向夹具、Godot 6 clean + 6 annotated、`tools/ci.sh` 快速门禁一次 PASS（未跑 `--full`）；旧 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/` 等只读保留 |
| 真机工具 | `adb` 1.0.41（`~/Library/Android/sdk/platform-tools/adb`）、`idevice_id`（`/opt/homebrew/bin/idevice_id`）、`xcrun devicectl` / `xcrun xctrace` 可用；2026-12-22 连接事实见 §2 与 [STATUS.md](STATUS.md) §3 |
| 项目管理台账 | [docs/management/README.md](management/README.md)（GOV-001 建立；任务/缺陷/评审/决策） |

### 1.8 轻量版 Warfire Asset Studio 本机环境

| 项目 | 当前值 |
|---|---|
| 架构 | Tauri 2 + Vue 3/TypeScript + Three.js + 本地 FastAPI/WebSocket + SQLite（ADR-0028） |
| 应用目录 | `apps/warfire_asset_studio/`（开发态使用 `backend/.venv`，Node 依赖 `frontend/node_modules`，Rust 构建 `src-tauri/target/`；Release 不携带 `.venv`） |
| Python 后端 | 开发态 `.venv` 内 FastAPI/Uvicorn/httpx/websockets（Python 3.13.16）；Release 固定内置 `python-build-standalone` CPython 3.13.18 + 24 个固定 SHA-256 wheel（见 `scripts/package_runtime_lock.json`），无 Homebrew Python 动态依赖 |
| 前端构建 | Node v24.15.0（`~/.nvm/versions/node/v24.15.0/bin`）、Vue 3.5、Vite 7.3、Three.js 0.188 |
| 桌面壳 | Rust/Cargo 1.99.0、cargo-tauri 2.12.1、Tauri 2；内部 ad-hoc 签名，无 Developer ID/公证；窗口最小宽度 480、最小高度 640；sidecar 令牌由 `/dev/urandom` 生成并通过 `WAS_API_TOKEN` 环境变量传递，随机源失败拒绝启动 |
| 复用工具 | Blender 5.3.1、Godot 4.8、既有 `tools/art_pipeline` 脚本与 `game/godot` 验证工程；未安装 TRELLIS.2、UniRig、Kimodo 权重 |
| 默认工作区 | `build/warfire_asset_studio_workspace/`（SQLite + assets/versions/jobs/published/logs/tmp，均被 gitignore） |
| 本机启动/测试 | `scripts/run_backend.sh`、`scripts/run_frontend.sh`、`scripts/run_tests.sh`、`scripts/build_app.sh debug|release`、`scripts/install_app.sh` |
| Release 构建产物（第八轮整改工作树内部自测构建，待复验） | `apps/warfire_asset_studio/src-tauri/target/release/bundle/macos/Warfire Asset Studio.app`（内部 ad-hoc 签名，Tauri 报告 **85.16 MiB / 磁盘 92M**；`WAS_BUNDLE_VERIFY_OK files=2401 macho=98 symlinks=0 sbom_packages=514 bytes=90326331`；377 Cargo crates、613 许可文件+36 metadata；已安装 `~/Applications/Warfire Asset Studio.app` 并保留 `.previous`；源码/Release/安装 App 后端 **31/31** SHA-256 一致；Release 与安装副本严格 `codesign` valid、`package_verify --smoke` + `WAS_RELOCATED_SMOKE_OK`、内部卫生检查通过；仅本机内部使用） |
| 第七轮独立复验与提交后构建（历史） | 监督方第七轮冻结快照：后端 **159/159 OK（296.240s）**、R6 回归 8/8、真实 Blender 5.3.1/Godot 4.8、两份用户 GLB、真实浏览器 UI 13/13、前端 typecheck/build、源码同步 30/30 均通过，**R6-01/R5-01 独立复验通过并关闭**；开发方提交 `29f25cb57b415f098af7a38701678ff675f88b58` 后重新构建（前端 build 1.01s、bytes=90292683）并安装启动，App PID 69033 / 内置后端 PID 69047（`127.0.0.1:59885`）健康检查 `ok=true`；未 push。保留边界：方案 A 显式拒绝多组影响、真实 4.3.2 跨版本未实机、未调用收费 API/长时压测、R4-06 对外分发合规暂缓。 |
| 第八轮整改历史自测（R8 已由第九轮监督复验关闭）；第九轮 R9（待复验） | 历史：完整后端 **180/180 OK（490.653s）**（旧159全保留+R8 21项），R8 全覆盖/运动分类/动作保留/环境矩阵与用户两份 GLB 正例通过，内部 R8 包31/31同步启动。当前 R9：全量 discover **195/195 OK（656.502s，旧180+R9新15，无skip/fail）**，`test_round9_anatomical_fit` 7/7、`test_round9_bone_edit` 4/4、`test_round9_portable_app_delivery` 4/4；真实 Blender5.3.1/Godot4.8 拟合/骨骼候选/渲染/骑乘/轮轴/姿态与两份用户GLB通过；R9-03 前端 `reason_code` 映射与权重解释由真实浏览器验证，5.3.1/Godot ready 状态未变；R9-05 Release/dist/临时Downloads实际启动见 STATUS 与 PACKAGING。R9-01～R9-05仍为整改中/待复验。 |
| 安装版默认工作区 | `~/Library/Application Support/Warfire Asset Studio/workspace/`（可用 `WARFIRE_ASSET_STUDIO_WORKSPACE` 覆盖；开发脚本仍用仓内 `build/warfire_asset_studio_workspace/`） |
| 外部 AI 配置 | `ARK_API_KEY` 仅进程环境读取，不写入仓库或日志；默认 Provider 为本地模拟。真实 Ark 仅允许用户当次确认的参考图→静态 GLB（纯文字拒绝），需 `WAS_ALLOW_PAID_GENERATION=1` + `ARK_API_KEY`；查询与下载不信任任意远端 locator。支持从公网 HTTPS 参考图 URL 安全下载本地副本，Ark live 请求优先使用原始 HTTPS `image_url`；本地上传的 `data:` 图片兼容性仍标记待实测。开发/自动测试不发起真实计费请求。 |
| 可选工具探测 | UniRig/Kimodo 不再凭空目录判 ready；需 `was-tool.json`（或 `WAS_UNIRIG_MANIFEST`/`WAS_KIMODO_MANIFEST`）声明版本、可执行入口、非空权重与许可证，缺失时返回 `blocked` 和降级方案。 |
| 模板事实源 | `apps/warfire_asset_studio/resources/templates.json` 经 schema 校验与规范化 SHA-256 后作为 DB 资源库唯一来源，不存在代码内第二份模板副本。 |
| 本地会话安全 | `/api/health` 公开但仅返回非敏感 ok/version；其余 API 需 Bearer；WebSocket 需先鉴权调用 `POST /api/ws/ticket` 获取 30 秒一次性票据，不接受长期 token 查询参数。 |

### 1.8.1 Warfire Asset Studio Blender 支持矩阵（显式已验证版本，2026-12-27）

| 平台 | Blender 版本 | 状态 | 说明 |
|---|---|---|---|
| macOS Apple Silicon（`Darwin/arm64`） | **5.3.1** | **verified / ready（真实能力探测通过）** | 唯一正式验证基线；`probe_environment` 仍执行真实能力探测，5.3.1 本机 `ready=true, version_supported=true, offline_ready=true` |
| `Darwin/arm64` | 4.3.2、4.4.0、5.2.0、5.3.0、5.3.2、5.4.0 等未登记版本 | **unverified / blocked** | `version_supported=false`、`offline_ready=false`，原因明确为“未完成兼容性复验，当前正式基线 Blender 5.3.1（macOS Apple Silicon）”；渲染/绑定/动作/装配/骑乘等任务在启动前阻断，不运行 Blender |
| 其他平台 | 任意版本（含 5.3.1） | **unverified / blocked** | 当前矩阵未登记该平台组合；需完成该平台兼容性回归并在 `environment.BLENDER_VERIFIED_MATRIX` 登记 |

- 登记机制：`apps/warfire_asset_studio/backend/warfire_asset_studio/environment.py` 的 `BLENDER_VERIFIED_MATRIX` 是显式白名单；未来升级必须完成兼容性回归、更新矩阵与测试后才可标 ready/offline_ready，禁止再用 `>=4.3` 推断全部高版本可用。
- **R8-03 / R8-04（第三方 Linux x86_64 + Blender 4.3.2 审计记录）**：仅记录 4.3.2 的 `BLENDER_EEVEE` 枚举失败与 `elbow_test_ProbeSkeleton` 动作名不匹配；本机 macOS 5.3.1 不复现、不增加 4.3.2 渲染/动作名兼容分支；由 R8-06 环境门禁阻断 4.3.2。

注意：Blender、Godot、`/usr/bin/python3` 与默认 `python3` 已存在，不要为了美术脚本额外做全局安装；任何隔离工具只能位于仓外 `~/.warfire/env/` 或临时隔离目录，并保留卸载记录。

## 2. 当前设备与开发包入口

- 2026-12-22 连接事实：当前连接 **OPPO PFVM10**（adb `ONUCBAGQTWQGGIJB`，Android 12 / API 31）与 **iPhone 11**（UDID `00008030-0009203A263B402E`，`iPhone12,1`，iOS 27.2.1）；Xiaomi `25019PNF3C`（adb `e0ca50c3`）本轮未连接（Xiaomi `22081281AC` / adb `581a52db` 亦未连接）。连接事实只说明设备在线；具体安装包、SHA-256、启动状态、证据路径与历史归档只记录在 [STATUS.md](STATUS.md) §3 与 `~/.warfire/smoke/device-baseline-20261222/`（DEV-BASELINE）。
- 当前构建入口：Android `./tools/build_android_debug_apk.sh [OUT_DIR]`；iOS Debug `./tools/build_ios_debug_ipa.sh`；iOS Release 配置 QA `./tools/build_ios_release_qa_ipa.sh`；LAN 包通过 `WARFIRE_IOS_LOCAL_ONLY=0` 和显式输出目录生成。签名和恢复步骤见 [BUILD_SIGNING.md](BUILD_SIGNING.md)。

## 3. 当前验证状态

- Godot 4.8 编辑器、导出模板和 Android/iOS 模板已确认同版本；Godot 完整客户端 Android/iOS 构建脚本可用并通过产物校验。
- Schema、内容包、字体子集与核心 Godot 测试的存在性/执行方式见 [QUALITY_GATES.md](testing/QUALITY_GATES.md)；每个任务按“小而准”的针对性测试包验证，不默认每次运行全量门禁。
- 当前工具链的限制是 iOS 模拟器链接不可用（须用真机 arm64）、正式发布签名/商店配置尚未建立，以及远程开发数据库的安全边界尚未生产化。
- 工具链与设备不替代验收事实：当前设备安装、自动/人工证据、待完成项与降级项统一以 [STATUS.md](STATUS.md) 为准；任务/缺陷/复核/决策过程见 [docs/management/](management/README.md)。

## 4. 常用命令

```bash
# 工具版本
/Applications/Godot.app/Contents/MacOS/Godot --version
python3 --version
xcodebuild -version
adb version

# Schema 与内容基础校验
.venv/bin/python tools/validate_content_templates.py
python3 tools/validate_content_pack.py game/godot/data/content_packs/core.base

# Godot 独立大厅测试与双端构建
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_lobby_tests.gd
./tools/build_android_debug_apk.sh
WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_debug_ipa.sh
WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_release_qa_ipa.sh

# 设备与导出模板检查
adb devices -l
xcrun devicectl list devices
cat "$HOME/Library/Application Support/Godot/export_templates/4.8.stable/version.txt"

# 文档、链接与校验和
python3 tools/check_docs_links.py
python3 tools/verify_sha256sums.py

# 按任务选择 Godot 测试（示例）
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_simulation_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_pathfinding_tests.gd
```

网络/后端 Smoke、弱网代理和 4V4/观战命令统一见 [NETWORK_AND_BACKEND.md](testing/NETWORK_AND_BACKEND.md)。需要完整门禁时再使用 `tools/ci.sh` 或 `tools/ci.sh --full`，并按 [QUALITY_GATES.md](testing/QUALITY_GATES.md) 的适用条件记录结果。
