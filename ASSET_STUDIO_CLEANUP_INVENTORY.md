# Warfire Asset Studio 旧技术栈清理盘点与执行记录

- 盘点/清理日期：2026-12-25
- 仓库：`/Users/wangchangdian/Desktop/gitee/Age-of-Warfire`
- 范围：旧 Warfire Asset Studio + Warfire Asset Pipeline + 为其引入的仓库内/仓库外依赖、缓存、Skill、研究源码缓存、模型权重、构建产物和相关文档。
- 当前状态：**已按负责人确认方案执行完成**；共享基础工具与旧 Warfire Studio 归档保留。
- 实际释放：**5,628,892 KiB（约 5.37 GiB）**；APFS 可用空间由 550,710,456 KiB 增至 556,339,348 KiB。
- 未执行 `git commit` / `git push`。

## 1. 结论摘要

| 类别 | 体积 | 处置建议 |
|---|---:|---|
| 项目内旧代码/源码/构建目录（`tools/asset_studio`、`tools/asset_pipeline` 等） | 约 4.86 GiB | 直接删除（默认安全） |
| 项目内相关构建输出/工作区/预览（`build/*`） | 约 528 MiB | 直接删除（默认安全） |
| 项目内 Godot 测试导入产物（`game/godot/assets/asset_pipeline` 等） | 约 6.8 MiB | 直接删除（未跟踪测试产物） |
| 相关专用文档/ADR（不含共享文档改写） | 约 0.4 MiB | 删除文件并改写共享文档 |
| 仓库外旧栈配置/缓存/研究缓存/PyInstaller 缓存 | 约 216 MiB | 直接删除（默认安全） |
| Scenario Skills（29 个） | 约 5.84 MiB | 直接删除（默认安全） |
| 外部 AI 模型权重 | 0 个文件 / 0 B | 无需删除；研究源码缓存包含在上面的 216 MiB 中 |
| 共享基础工具（Blender/Godot/Python/Node/Rust/Homebrew） | 数 GiB | **未计入 5.6 GiB，默认保留，需单独确认才卸载** |
| 远端 MySQL 独立库/角色 | 不占本机磁盘 | 需单独确认后执行 `DROP DATABASE` / `DROP USER` |

## 2. 默认建议删除：项目内旧栈代码与构建产物

### 2.1 旧 Warfire Asset Studio（4,967.54 MiB，28,621 个文件）

| 路径 | 体积 | 内容 |
|---|---:|---|
| `tools/asset_studio/` | 4,967.54 MiB | **整目录删除**。包含 FastAPI/Worker/Tauri/Vue/Three.js/MySQL 控制面、测试、脚本、合同与构建产物。 |
| `tools/asset_studio/src-tauri/target/` | 4,693.34 MiB | Rust/Tauri 构建目录，最大占用项。 |
| `tools/asset_studio/src-tauri/target/debug/` | 3,639.52 MiB | debug 编译产物，含 `target/debug/bundle/macos/Warfire Asset Studio.app`。 |
| `tools/asset_studio/src-tauri/target/release/` | 1,053.79 MiB | release 编译产物，含 `target/release/bundle/macos/Warfire Asset Studio.app`（38.59 MiB）。 |
| `tools/asset_studio/frontend/node_modules/` | 111.28 MiB | 前端依赖（package-lock 共 130 个包项）。 |
| `tools/asset_studio/backend/.venv/` | 129.71 MiB | Python 3.13 后端虚拟环境（47 个发行包，见第 5 节）。 |
| `tools/asset_studio/dist-sidecar/asset_studio_service` | 28.05 MiB | PyInstaller arm64 onefile sidecar 二进制。 |
| `tools/asset_studio/frontend/dist/` | 约 1.3 MiB | Vite 生产构建。 |

### 2.2 旧 Warfire Asset Pipeline 与专用新增脚本

| 路径 | 体积 | 内容 |
|---|---:|---|
| `tools/asset_pipeline/` | 4.40 MiB | 134 个文件；Orchestrator、Provider Adapter、Rig/Motion Library、Sprite Baker、Atlas Packer、Validator、Godot Importer、CLI、测试、示例配置。整目录删除。 |
| `tools/art_pipeline/blender_batch_render/assyria_chariot.py` | 约 48 KiB | 本次新写的亚述战车程序化建模脚本（未跟踪）。删除。 |
| `tools/art_pipeline/blender_batch_render/assyria_chariot_spec.py` | 约 8 KiB | 同上（未跟踪）。删除。 |
| `tools/art_pipeline/blender_batch_render/assyria_chariot_motion.py` | 约 20 KiB | 同上（未跟踪）。删除。 |

> 保留：`tools/art_pipeline/` 其余 **35 个已跟踪文件**（原有 P0 美术脚本/配置测试）不在本次旧栈范围；`tools/blender_capability/` 14 个已跟踪文件也保留。如要连原有美术管线一起清理，需要另行确认。

### 2.3 默认删除：构建输出、缓存、预览与测试导入目录

| 路径 | 体积 | 说明 |
|---|---:|---|
| `build/asset_pipeline_workspace/` | 88.24 MiB | 旧流水线工作区：`cache/` 37M、`runs/` 38M、`published/` 12M、`library/` 1.6M、`failed/`、`fixtures/`、`registry/`。 |
| `build/asset_pipeline_e2e/` | 0.25 MiB | 旧流水线 E2E 证据。 |
| `build/asset_studio_e2e/` | 47.70 MiB | Asset Studio E2E 输出。 |
| `build/asset_studio_frontend_smoke/` | 36.95 MiB | 六路由/浏览器 Smoke 输出。 |
| `build/asset_studio_ui_interaction_smoke/` | 66.04 MiB | 交互 UI Smoke、Chrome profile/截图等。 |
| `build/asset_studio_visual_smoke/` | 52.62 MiB | Three.js GLB/Sprite 预览 Smoke。 |
| `build/asset_studio_app_smoke/` | 约 4 KiB | App Smoke 摘要。 |
| `build/assyria_royal_chariot_a3_preview/` | 236.65 MiB | 战车 `source.blend`、`source.glb`、`hero_preview.png`、联系表、`workspace_v5` 等预览产物。**不删除 `art_assets/` 原始参考图。** |
| `game/godot/assets/asset_pipeline/` | 6.77 MiB | 85 个未跟踪文件；旧 Godot 测试导入资产（含 `building.egypt.*`、`unit.egypt.*`、`registry.json`、`.import`）。 |
| `game/godot/tests/run_asset_pipeline_import_tests.gd` 及 `.uid` | 约 20 KiB | 未跟踪的旧 Godot 导入测试脚本。 |
| `/tmp/assyria_default_run.json`、`/tmp/assets_*.out`、`/tmp/app_*.out`、`/tmp/packaged_assets.out`、`/tmp/probe_test.out` | < 1 MiB | 本轮临时输出，可删。 |

### 2.4 默认删除：旧栈专用文档/ADR

| 路径 | 体积 | 说明 |
|---|---:|---|
| `docs/asset_studio/` | 0.24 MiB | 7 个文件：ARCHITECTURE、EXTERNAL_AI_PROVIDER_PLAN、LOCAL_INSTALL_AND_MODEL_INVENTORY.{md,json}、README、SECURITY、VERIFICATION。整目录删除。 |
| `docs/asset_pipeline/` | 0.09 MiB | 5 个文件：架构、环境工具、环境报告、验证。整目录删除。 |
| `docs/adr/0025-warfire-asset-studio.md` | 8 KiB | ADR-0025，删除。 |
| `docs/adr/0027-warfire-asset-studio-mysql-control-plane.md` | 4 KiB | ADR-0027，删除。 |
| `docs/archive/studio/` | 0.03 MiB | 已退役旧 Warfire Studio 的归档文件；按负责人确认**保留**，不删除。 |

### 2.5 必须改写的共享跟踪文档/配置（不是整文件删除）

以下文件包含为旧栈新增的段落/引用，清理时需要定点去掉并以中性描述替换：

| 文件 | 需清理内容 |
|---|---|
| `.gitignore` | 删除末尾 11 行 `tools/asset_studio/*` 忽略项。 |
| `AGENTS.md` | 当前 §6 及数据/工具条目里的 Warfire Asset Studio、`tools/asset_studio`、`tools/asset_pipeline`、ADR-0025/0027 约束。清理后不恢复旧 Warfire Studio，保留“新轻量资产生产工具尚未确定”的中性说明。 |
| `docs/ENVIRONMENT.md` | 删除 §1.8 自动化资产生产线工具链、§1.9 Asset Studio 环境、§5/§6 命令段；删除文件头、§1.5/§1.6 中对应文字；保留 Blender/Godot/Python/Node/Rust 的共享环境事实。 |
| `docs/INDEX.md` | 删除“修改 Warfire Asset Studio”导航行、Asset Studio/Pipeline 文档链接与目录条目。 |
| `docs/PROJECT_LOG.md` | 删除 2026-12-24 的 5 段 ASSET-STUDIO-03/02/01 与 ASSET-PIPELINE-01 流水；可保留一条中性的“旧栈清理完成”记录。 |
| `docs/STATUS.md` | 删除顶部 Asset Studio/Asset Pipeline 摘要、两行当前基线、§5 的 5 条 ASSET 证据、§6 的旧栈未完成/阻断条目；更新更新时间与当前基线。 |
| `docs/adr/INDEX.md` | 删除 ADR-0025/0027 条目；ADR-0026 是否保留见下。 |
| `docs/archive/INDEX.md` | 若保留 `docs/archive/studio/`，去掉其中“改用 Warfire Asset Studio/ADR-0025”的关联文字；若删除归档，则移除该节及链接。 |
| `docs/adr/0026-player-in-game-map-editor-and-ugc-review.md` | **非 Asset Studio 本体**；若保留玩家地图编辑器/UGC 决策，只需把 2 处“Warfire Asset Studio”改为中性的“开发者资产生产工具”，不要恢复旧栈。 |

### 2.6 未跟踪但不要动的文件

- `art_assets/**`：原始参考图、资产规范、manifest 全部保留。
- `art_assets/_logs/generation_progress.jsonl`、`art_assets/_manifests/representative_progress.json`：本轮之前已有的无关修改，保留。
- 仓库内其他既有 `Icon\r` 未跟踪文件：与旧栈无关，保留。
- `.venv/`（仓库根，29 MiB，创建于 2026-12-12）：早于旧栈（旧栈创建于 12-24），含 Pillow/jsonschema，与已跟踪 `tools/art_pipeline` 等共享；保留。

## 3. 默认建议删除：仓库外旧栈专用配置、缓存与 Skill

| 路径 | 体积 | 说明 |
|---|---:|---|
| `~/.config/warfire-asset-studio/` | 16 KiB | 4 个 JSON：`database.json`、`database.test.json`、`database.postgres.json`、`database.test.postgres.json`（0600；含外部数据库凭据，不在仓库/不打印内容）。删除前先处理远端 DB。 |
| `~/.cache/warfire-upstream/` | 165.18 MiB | 研究源码/元数据缓存：`TRELLIS.2` 38M、`motion-diffusion-model` 9.3M、`scenario-skills-sparse` 9.1M、`tarballs` 108M（含 UniRig/UniRig-main、Kimodo、Scenario skills）、`meta/` 160K、空的 `scenario-skills/`。 |
| `~/.cache/warfire-agent-provider-probe/` | 52 KiB | `environment_report.json` / `ENVIRONMENT_REPORT.md`。 |
| `~/.cache/warfire-provider-probe-manual.json` 与 `.md` | 52 KiB | 手工 Provider 探针输出。 |
| `~/.cache/warfire-agent-blender/` | 0 B | 空目录。 |
| `~/Library/Caches/com.warfire.assetstudio/` | 5.17 MiB | WKWebView 缓存。 |
| `~/Library/WebKit/com.warfire.assetstudio/` | 0.37 MiB | WebKit 数据。 |
| `~/Library/Preferences/com.warfire.assetstudio.plist` | 4 KiB | App 偏好设置。 |
| `~/Library/Application Support/pyinstaller/` | 45.33 MiB | PyInstaller bincache，创建于 2026-12-24 16:06，为本次 sidecar 构建产生。 |
| `~/.codex/skills/scenario-*`（29 个） | 5.84 MiB | Scenario 离线专家技能，清单见第 6 节。 |

## 4. 模型与权重盘点

- 本机扫描根：`~/.warfire/models`（不存在）、`~/.cache/huggingface/hub`（存在，相关条目 0）、`~/.cache/warfire-upstream`（有研究源码，权重文件 0）。
- **外部模型权重文件：0 个 / 0 B**。
- 5 个 Provider 目标目录均未安装（`not_installed` / `blocked`）：
  - `~/.warfire/models/trellis2`
  - `~/.warfire/models/unirig`
  - `~/.warfire/models/hymotion`
  - `~/.warfire/models/mdm`
  - `~/.warfire/models/kimodo`
- 相关 Hugging Face 缓存条目：0 个。
- 因此没有 15GB/数十 GB 级权重可清理；可清理的只有第 3 节约 165 MiB 的研究源码/压缩包缓存。

## 5. 已安装的 Python / Node / Rust 依赖明细

### 5.1 旧 Asset Studio 后端 venv（`tools/asset_studio/backend/.venv`，47 包，整目录删除）

`altgraph==0.17.5`, `annotated-doc==0.0.7`, `annotated-types==0.8.0`, `anyio==4.16.0`, `attrs==26.1.0`, `certifi==2026.11.20`, `cffi==2.1.1`, `click==8.5.1`, `cryptography==46.0.7`, `fastapi==0.168.4`, `h11==0.16.0`, `httpcore==1.0.9`, `httptools==0.9.0`, `httpx==0.29.0`, `idna==3.22`, `iniconfig==2.3.1`, `jsonschema==4.26.0`, `jsonschema-specifications==2025.9.1`, `macholib==1.16.4`, `opentelemetry-api==1.46.2`, `packaging==26.4`, `pillow==12.3.0`, `pip==26.3.1`, `pluggy==1.7.0`, `psycopg==3.3.11`（遗留）, `psycopg-binary==3.3.11`（遗留）, `pycparser==3.12`, `pydantic==2.14.4`, `pydantic_core==2.50.5`, `pyinstaller==6.22.3`, `pyinstaller-hooks-contrib==2026.11`, `Pygments==2.21.1`, `PyMySQL==1.2.4`, `pytest==8.4.2`, `pytest-asyncio==0.26.0`, `python-dotenv==1.2.4`, `PyYAML==6.0.5`, `referencing==0.37.0`, `rpds-py==2026.9.1`, `setuptools==84.2.1`, `starlette==1.11.2`, `typing_extensions==4.16.0`, `typing-inspection==0.4.5`, `uvicorn==0.58.0`, `uvloop==0.24.0`, `watchfiles==1.3.0`, `websockets==15.0.1`。

### 5.2 旧 Asset Studio 前端（`tools/asset_studio/frontend`，随目录删除）

- 直接依赖：`@tauri-apps/api 2.13.0`、`@vue-flow/background 1.3.2`、`@vue-flow/controls 1.1.3`、`@vue-flow/core 1.48.2`、`@vue-flow/minimap 1.5.4`、`three 0.188.0`、`vue 3.5.48`、`vue-router 4.6.5`。
- 开发依赖：`@types/three 0.188.0`、`@vitejs/plugin-vue 6.1.2`、`typescript 5.9.3`、`vite 7.3.8`、`vue-tsc 3.4.4`。
- `package-lock.json` 中安装到 `node_modules/` 的包项：130 个。

### 5.3 旧 Asset Studio 的 Tauri/Rust 构建（随 `tools/asset_studio/src-tauri/target/` 删除）

- Rust 目标：`aarch64-apple-darwin` 本项目构建目录 4.69 GiB。
- 未在项目内安装全局 Rust crate；源码 crate 解析依赖的全局缓存见第 7 节（共享，不在默认清理范围）。
- 已安装的全局 `cargo-tauri 2.12.1` 位于 `~/.cargo/bin/cargo-tauri`（38 MiB，时间 2026-10-08，早于本次旧栈）；是否卸载单独确认。

### 5.4 保留的共享 Python venv（不删）

` .venv/`（仓库根，29 MiB）：`attrs==26.1.0`, `jsonschema==4.26.0`, `jsonschema-specifications==2025.9.1`, `pillow==12.3.0`, `pip==26.2.1`, `referencing==0.37.0`, `rpds-py==2026.9.1`。它与已跟踪的 `tools/art_pipeline` 共享，不是 12-24 旧栈专属目录。

## 6. Scenario Skills（29 个，`~/.codex/skills/`）

Blender（15）：`scenario-blender-animation`、`scenario-blender-blockout`、`scenario-blender-expert`、`scenario-blender-export`、`scenario-blender-geometry-nodes`、`scenario-blender-grease-pencil`、`scenario-blender-hair`、`scenario-blender-hard-surface`、`scenario-blender-lighting-rendering`、`scenario-blender-previs-storyboard`、`scenario-blender-retopology`、`scenario-blender-rigging`、`scenario-blender-sculpting`、`scenario-blender-texturing-shading`、`scenario-blender-uv-baking`。

Godot（14）：`scenario-godot-2d`、`scenario-godot-3d-world`、`scenario-godot-animation`、`scenario-godot-architecture`、`scenario-godot-audio`、`scenario-godot-expert`、`scenario-godot-gameplay`、`scenario-godot-multiplayer`、`scenario-godot-performance-export`、`scenario-godot-pipeline-automation`、`scenario-godot-rendering-lighting`、`scenario-godot-shaders`、`scenario-godot-ui`、`scenario-godot-vfx`。

这些是安装时复制到本地的离线参考技能，不调用 Scenario 云服务；清理后 `~/.codex/skills/` 只保留其他非 Scenario 技能。

## 7. 共享基础工具 / 全局缓存（默认保留，不计入 5.6 GiB）

这些不是旧 Asset Studio 专属安装；时间早于 12-24 或为游戏工程共享，默认不动。若你确认“连基础工具也卸载”，可另行执行并列出命令：

| 组件 | 路径 | 体积 | 安装/修改时间 | 备注 |
|---|---|---:|---|---|
| Blender 5.3.1 | `/Applications/Blender.app` | 953 MiB | 2026-12-08 | 游戏 2.5D 美术共享，TODO 前先确认 |
| Godot 4.8 | `/Applications/Godot.app` | 127 MiB | 2026-12-11 | 游戏客户端/编辑器核心工具 |
| Homebrew `python@3.13` | `/opt/homebrew/Cellar/python@3.13` | 84 MiB | 2026-10-11 | Python 3.13.16；共享 |
| 仓库根 `.venv` | `./.venv` | 29 MiB | 2026-12-12 | 原有 art_pipeline 共享 |
| NVM Node v24.15.0 | `~/.nvm/versions/node/v24.15.0` | 193 MiB | 2026-05-01 | 另有 v16.20.2 / v22.22.3；共享 |
| Rust/Cargo/rustup | `~/.cargo` / `~/.rustup` | 约 958 MiB | 2026-09/10 | `cargo 1.99.0`；含共享 registry 396M、toolchains 562M |
| Tauri CLI | `~/.cargo/bin/cargo-tauri` | 38 MiB | 2026-10-08 | 早于旧栈；如确认不再做 Tauri，可 `cargo uninstall tauri-cli` |
| Tauri 缓存 | `~/Library/Caches/tauri` | 36 KiB | 2026-10-08 | 共享/旧工具链缓存 |
| Playwright 浏览器缓存 | `~/Library/Caches/ms-playwright` | 584 MiB | 2026-11-08 | 早于本次旧栈，共享；旧栈 UI smoke 主要用系统 Chrome |
| pip 全局缓存 | `~/Library/Caches/pip` | 1.1 GiB | 既有 | 共享；可用 `pip cache purge` 单独清理 |
| npm 全局缓存 | `~/.npm/_cacache` | 86 MiB | 既有 | 共享；可 `npm cache clean --force` 单独清理 |
| Homebrew Cellar | `/opt/homebrew/Cellar` | 见 `brew list` | 多为 10–12 月既有 | 26 个 leaves；未发现 12-24 安装的旧栈专用 formula |

已存在的 `.codex` 插件/工具（`browser`、`codex-app-tools`、`documents`、`pdf`、`presentations`、`spreadsheets`、`computer-use`、`node_repl`、`webstorm` 等）是 Codex 自身能力，**不是 Asset Studio 旧栈依赖**，默认不动；`~/.codex/config.toml` 未发现 Warfire/Asset Studio/Scenario MCP 条目。

## 8. 远端 MySQL 独立资源（不占本机磁盘，需确认后删）

- 服务器：`39.108.221.29:3306`（MySQL 8.0.30）。
- 专用库：`warfire_asset_studio`、`warfire_asset_studio_test`。
- 专用角色：`warfire_asset_studio@%`（仅授权上述两库，`REQUIRE SSL`）。
- 未使用 `yami_bbc_dev` 或其他业务库。
- 清理顺序：确认 → 用 `~/.config/warfire-asset-studio/database.json` 中的专用角色/临时管理员凭据 `DROP DATABASE IF EXISTS ...` 和 `DROP USER IF EXISTS ...` → 删除本地配置目录。只删除上述两库和角色，不触碰同机其他库。

## 9. 明确保留清单

- `art_assets/480p/02_civilizations/assyria/assyria_royal_chariot_a3/references/assyria_royal_chariot_a3_concept_game_0001.png` 及同目录 `asset_spec.md`、`manifest.json`。
- `art_assets/**` 原始资产与参考图。
- 已跟踪的 `tools/art_pipeline/` 35 个基线文件（只删 3 个新 Assyria 脚本）。
- 已跟踪的 `tools/blender_capability/` 14 个文件。
- `.venv/`、`tools/ci.sh`、`SHA256SUMS.txt`。
- 除 `game/godot/assets/asset_pipeline/` 外的所有正式 Godot 资源与测试脚本。
- `docs/adr/0026-player-in-game-map-editor-and-ugc-review.md`：非 Asset Studio 本体，默认保留并把 2 处旧称改为中性。
- 之前与旧栈无关的工作区改动：`art_assets/_logs/generation_progress.jsonl`、`art_assets/_manifests/representative_progress.json` 及其他 `Icon\r`。

## 10. 执行流程（已执行）

1. 负责人已确认本盘点删除项、保留项与远端数据库清理。
2. 已确认无 `warfire-asset-studio` / `asset_studio_service` / 旧 pipeline 进程运行。
3. 已删除第 2、3 节中的专用目录/文件/缓存/Skill，未删除第 9 节保留项。
4. 已删除 `docs/asset_studio/`、`docs/asset_pipeline/`、ADR-0025/0027；`docs/archive/studio/` 按确认保留。
5. 已定点改写第 2.5 节共享文档与 `.gitignore`；未恢复旧 Warfire Studio 约束，并留下“待新轻量方案”的中性说明。
6. 已清理远端 MySQL 两个库与角色，再删除 `~/.config/warfire-asset-studio/`。
7. 已执行只读验证：活动文档/代码中无旧栈有效入口；`git status` 仅包含预期文档改写与既有无关改动；已记录释放前后空间。
8. 按确认保留 `ASSET_STUDIO_CLEANUP_INVENTORY.md` 作为清理记录。

## 11. 负责人确认结果（2026-12-25）

1. **共享基础工具**：只删除旧 Asset Studio 专属内容；Blender、Godot、Python、Node、Rust、Tauri CLI、Homebrew 包和共享缓存保留。
2. **远端 MySQL**：同意删除 `warfire_asset_studio`、`warfire_asset_studio_test` 和角色 `warfire_asset_studio@%`；已执行，操作后查询确认数据库与账号均不存在。
3. **旧 Warfire Studio 归档**：保留 `docs/archive/studio/`。
4. **`tools/art_pipeline` 基线**：经核对不属于 Warfire Asset Studio，保留 35 个已跟踪基线文件；仅删除本次新增的 3 个 `assyria_chariot*.py` 文件。
5. **固有限制与原项目内容**：`art_assets/**` 原始参考图、`tools/blender_capability/`、根 `.venv/`、既有正式 Godot 资源与无关工作区改动均保留。
6. **清理记录**：保留本文件 `ASSET_STUDIO_CLEANUP_INVENTORY.md`。

## 12. 执行结果与核验（2026-12-25）

- **删除数量**：共删除 68 个路径（含 29 个 Scenario Skill 目录）；旧栈项目目录与构建目录均不存在。
- **远端 MySQL**：`warfire_asset_studio`、`warfire_asset_studio_test` 已 `DROP DATABASE`；`warfire_asset_studio@%` 已 `DROP USER`；操作后查询结果为空；未修改 `yami_bbc_dev` 等其他库。本机 `~/.config/warfire-asset-studio/` 已删除。
- **仓库外残留检查**：`~/.cache/warfire-upstream`、`~/.cache/warfire-agent-provider-probe`、`~/.cache/warfire-provider-probe-manual.{json,md}`、`~/.cache/warfire-agent-blender`、`~/Library/Caches/com.warfire.assetstudio`、`~/Library/WebKit/com.warfire.assetstudio`、`~/Library/Preferences/com.warfire.assetstudio.plist`、`~/Library/Application Support/pyinstaller` 均不存在；`~/.codex/skills/scenario-*` 数量为 0。
- **共享文档清理**：已更新 `AGENTS.md`、`.gitignore`、`docs/INDEX.md`、`docs/adr/INDEX.md`、`docs/archive/INDEX.md`、`docs/archive/studio/README.md`、`docs/adr/0026-player-in-game-map-editor-and-ugc-review.md`、`docs/ENVIRONMENT.md`、`docs/PROJECT_LOG.md`、`docs/STATUS.md`，移除旧栈有效入口/命令/约束；未恢复旧 Warfire Studio 作为现行约束。
- **保留项核验**：`docs/archive/studio/` 存在；`tools/art_pipeline` 仍有 35 个已跟踪文件且无 Git diff；`tools/blender_capability/` 存在；`.venv/` 存在；亚述战车原始参考 PNG 仍位于 `art_assets/480p/02_civilizations/assyria/assyria_royal_chariot_a3/references/assyria_royal_chariot_a3_concept_game_0001.png`。
- **自动核验**：`git diff --check` 通过；`python3 tools/check_docs_links.py` → `DOC_LINKS_OK files=122 links=795 images=1`；无旧栈/测试进程运行。
- **工作区状态**：仅保留此前已存在但与本次无关的 `art_assets/_logs/generation_progress.jsonl`、`art_assets/_manifests/representative_progress.json` 及 `Icon\r` 未跟踪文件；未执行 `git commit` / `git push`。
