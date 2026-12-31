# Warfire Asset Studio V1.0（轻量版）

开发期本地资产生产工作台，技术栈为 **Tauri 2 + Vue 3/TypeScript + Three.js + 本地 FastAPI/WebSocket + SQLite**。生产处理使用本机 Blender CLI、模板/动作库与 Godot 4.8 验证，不依赖云端服务或 Codex 运行时。

## 当前状态（R10-18-R1、R10-19 整改中 / 待监督独立复验；R10-02/R10-03/R10-11/R10-13/R10-17 保持已关闭）

- 监督方第十轮最终复验确认 **R9-03/R9-04/R9-05 继续关闭**；R10-01/04/05/06/07/08/09/10/12/14/15/16 通过并保持关闭；R8-01/R8-02/R8-05/R8-06 已关闭，R8-03/R8-04 维持只保留第三方 Linux 4.3.2 审计记录、由显式验证矩阵阻断，不开发 4.3.2 兼容。
- 批次 0/0.1 的 235 项基线与未提交改动保留；当前 **R10-18-R1（同 armature multi-skin 终态误判）与 R10-19（Blender 写入 `.app` 字节码）整改中 / 待监督独立复验**，开发方不自行关闭；R10-02/R10-03/R10-11/R10-13/R10-17 已关闭项保持关闭。未 commit/push、未改 `.supervision/`。
- **R9-01/R9-02 与 R9-03/R9-04/R9-05 的既有实现和回归保留、不回退**；R9-03/R9-04/R9-05 已由监督关闭。R8/R7 已关闭历史记录保留不重开。
- **R10-18-R1 终态边界**：真正多 armature/union joint 无法由单 record 覆盖的组合 GLB 仍是终态产物（`rest_metadata=missing`），只能预览与验收，禁止再作为 `rig`/`bone_edit`/`equip`/`actions`/`action`/`weight_edit`/`mesh_repair` 派生源；同一 armature 的多 skin（相同 joint 集或其子集）不再误判终态，metadata-free 时进入 infer/recovery 的 `estimated=true/pending` 候选并需人工确认。
- **保留边界**：方案 A 显式拒绝任意 n≥1 的 `JOINTS_n/WEIGHTS_n`；真实 Blender 4.3.2 未实机；未调用收费 API/长时大批量压测；历史旧版本仅做只读清单、不自动删除/覆盖；R4-06 对外分发、公证与正式许可合规按内部使用范围暂缓；ad-hoc 签名包仅本机内部使用；正式复杂美术人工审核与 Tauri 桌面逐按钮人工验收仍未执行。
- 架构依据：[ADR-0028](../../docs/adr/0028-lightweight-warfire-asset-studio.md)；证据与残余见 [开发进度](../../docs/warfire_asset_studio/PROGRESS.md)、[QA 结果](../../docs/warfire_asset_studio/QA_RESULTS.md)、[打包说明](../../docs/warfire_asset_studio/PACKAGING.md) 与 `.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md`。

## 目录

```text
apps/warfire_asset_studio/
  backend/       FastAPI + WebSocket + SQLite + Blender 适配器 + CLI
  frontend/      Vue 3 + TypeScript + Three.js 工作台
  src-tauri/     Tauri 2 桌面壳与本地 sidecar 进程管理
  resources/     配置化模板/动作库
  scripts/       本地启动、测试与打包入口
  tests/         Chrome/Selenium CDP 真实 UI 冒烟
```

## 运行前准备

需要本机存在以下共享工具（默认路径可被环境变量覆盖）：

- Python 3.13 + 应用隔离虚拟环境 `backend/.venv`
- Node.js 24 + `frontend/node_modules`
- Rust/Cargo 与 `cargo-tauri` 2.x（仅桌面壳构建需要）
- Blender 5.3.1：`/Applications/Blender.app/Contents/MacOS/Blender`
- Godot 4.8：`/Applications/Godot.app/Contents/MacOS/Godot`

首次初始化：

```bash
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire
python3 -m venv apps/warfire_asset_studio/backend/.venv
apps/warfire_asset_studio/backend/.venv/bin/pip install -r apps/warfire_asset_studio/backend/requirements.lock
npm --prefix apps/warfire_asset_studio/frontend ci
```

> 不安装 TRELLIS.2、UniRig 或 Kimodo 权重；UniRig/Kimodo 仅做兼容性探测，当前使用标准模板 + Blender 自动权重免费降级。

## 启动方式

### 1. 开发模式（两个终端）

```bash
# 终端 A：本地 API（127.0.0.1:8770，会话令牌 was-dev-token）
apps/warfire_asset_studio/scripts/run_backend.sh

# 终端 B：Vue/Vite（127.0.0.1:1420）
apps/warfire_asset_studio/scripts/run_frontend.sh
```

### 2. 桌面 App（免安装）

```bash
# debug：构建开发调试用 .app
apps/warfire_asset_studio/scripts/build_app.sh debug
# release：构建并发布默认可双击交付物
apps/warfire_asset_studio/scripts/build_app.sh release
```

`release` 完成后，在 Finder 中直接双击 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app` 即可使用。`debug` 产物仍位于 `apps/warfire_asset_studio/src-tauri/target/debug/bundle/macos/Warfire Asset Studio.app`，Tauri 的 release 构建中间产物保留在 `src-tauri/target/release/bundle/macos/`。桌面壳只启动一个本地 Python sidecar；关闭窗口时弹出确认框，可选择“后台继续运行”或“终止任务并退出”。

### 3. CLI（独立于 Codex 与 GUI）

```bash
apps/warfire_asset_studio/scripts/warfire-asset-studio --help
apps/warfire_asset_studio/scripts/warfire-asset-studio probe
apps/warfire_asset_studio/scripts/warfire-asset-studio import WarfireAssetStudio/examples/mannequin_static.glb --kind humanoid --name 埃及人形
apps/warfire_asset_studio/scripts/warfire-asset-studio run <asset_id> rig
apps/warfire_asset_studio/scripts/warfire-asset-studio verify-godot <asset_id>
```

## 验证

```bash
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire
# 后端全量 unittest + 前端类型检查/生产构建
apps/warfire_asset_studio/scripts/run_tests.sh

# 真实浏览器 UI 冒烟（独立临时工作区/端口，不污染开发工作区）
PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/ui_smoke.py

# 前端整改专项（480px/浅色/生命周期/一次性 WebSocket 票据/版本回滚/Settings 错误）
PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/frontend_remediation_ui.py

# P6 验收缺口专项（多文件导入/减面修复/权重笔刷/收剑烘焙/拼版切分/四窗）
PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/p6_remediation_ui.py

# 5 标签×20 次 JS 堆 / 进程组 RSS / 切换延迟 / 生命周期探针
PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/memory_probe.py

# 处理链路性能探针（真实 Blender/Godot 渲染与组合）
PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/performance_probe.py

# 可访问性回归（对比度/焦点陷阱/inert/快捷键/Toast/键盘/语义 tab）
PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/a11y_ui.py

# Generation 上传/分组与拆并竞态专项
PATH="$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" PYTHONPATH=apps/warfire_asset_studio/backend \
  apps/warfire_asset_studio/backend/.venv/bin/python \
  apps/warfire_asset_studio/tests/generation_ui_regression.py

# 打包、安装回滚、Cargo 许可与源码/包一致性回归
python3 apps/warfire_asset_studio/tests/package_install_rollback.py
PATH="$HOME/.cargo/bin:$PATH" python3 apps/warfire_asset_studio/tests/package_sbom_licenses.py
python3 apps/warfire_asset_studio/tests/package_source_sync.py --self-test
python3 apps/warfire_asset_studio/tests/package_source_sync.py
python3 -m unittest discover -s apps/warfire_asset_studio/backend/tests -p 'test_round9_portable_app_delivery.py' -v

# Tauri Rust 单元测试
PATH="$HOME/.cargo/bin:$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" \
  cargo test --locked --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml
```

最新第十一轮收尾批次 1 自测基线（2026-12-30，待监督独立复验）：完整 `run_tests.sh` → **`Ran 243 tests in 700.115s — OK`（0 skipped）**；`vue-tsc` 通过，Vite build **108 modules / 1.12s**；真实 Chrome `UI_SMOKE_OK`（18 屏/0 error）；Blender 5.3.1 + Godot 4.8 `ROUND10_REST_ROUNDTRIP_OK`（v0002→v0005，0.0m，elbow_test+idle）；Release `WAS_BUNDLE_VERIFY_OK files=2406 macho=98 symlinks=0 sbom_packages=514 bytes=90773011`、`WAS_RELOCATED_BLENDER_BIND_OK files=2406 digest=d17eb81165771acd28d9b505363dcde2722abfd0bc502ba79253d09b066c4177 pycache=0`、`WAS_RELOCATED_SMOKE_OK`；安装副本真实 rig 任务前后 2406 files/digest 不变、strict codesign/`package_verify --smoke` 通过；源码→Release→安装 **35/35**；用户两份 GLB SHA 未变。**R10-18-R1、R10-19 仍为整改中/待监督独立复验**。

最新第十轮最终复验基线（2026-12-29，监督独立验证）：全量后端 **`Ran 231 tests in 675.288s — OK`**（0 FAIL/ERROR/skipped）；`vue-tsc` 通过，Vite build **103 modules / 1.13s**；真实 Blender 5.3.1 + Godot 4.8 `ROUND10_REST_ROUNDTRIP_OK`（`v0002 → v0003 → v0004 → v0005`，未动端点/共享间隙 0.0m，`elbow_test`/`idle` 两段均通过）；真实 Chrome 的骨骼编辑、姿态/IK、legacy 确认、厚模型吸附、设置页与 18 屏 UI smoke 全部通过，0 browser error；用户两份 GLB SHA 未变。打包基线为 `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90634397`、Tauri 85.46 MiB/磁盘 92M、`WAS_RELOCATED_SMOKE_OK`、dist/可选安装副本严格签名与 `package_verify --smoke` 通过、源码→dist→已安装后端 **35/35** 同步；安装版 `/api/health` 返回 `ok=true, version=1.0.0-p1, paid_cloud_enabled=false`。当前仍有 R10-02/R10-03/R10-11/R10-13/R10-17/R10-18 为**整改中/待监督独立复验**，不替代监督签收。本次整改重建（未 commit）：`run_tests.sh` → **Ran 231 tests in 708.045s — OK**（0 skipped）；前端 Vite build 103 modules / 3.49s；真实 Blender 5.3.1 + Godot 4.8 往返与真实 Chrome 全组（含 18 屏 `UI_SMOKE_OK`、组合终态边界提示）通过、0 browser error；Release `WAS_BUNDLE_VERIFY_OK files=2405 macho=98 symlinks=0 sbom_packages=514 bytes=90640827`、`WAS_RELOCATED_SMOKE_OK`、dist/安装副本 strict codesign、双 `package_verify --smoke`、源码→dist→安装 **35/35** 通过；安装版 App PID 87558 / backend PID 87579 / `127.0.0.1:53707`，`/api/health` `{"ok":true,"name":"Warfire Asset Studio","version":"1.0.0-p1","paid_cloud_enabled":false}`。

## macOS 免安装 .app 与可选安装

```bash
# 默认：构建 release 并把完整 .app 发布到固定交付位置
apps/warfire_asset_studio/scripts/build_app.sh release
# 可选：安装已构建版本到 ~/Applications（也可用于升级/回滚）
apps/warfire_asset_studio/scripts/install_app.sh
# 可选：只安装已经通过严格签名验证的 release 包
apps/warfire_asset_studio/scripts/install_app.sh "$HOME/Applications" --no-build
```

- **默认交付物**：`apps/warfire_asset_studio/dist/Warfire Asset Studio.app`。`build_app.sh release` 在原构建通过 `package_verify --smoke` 与严格验签后，用 `ditto` 在同盘暂存副本上再次验包和验签，再原子发布到该固定位置；Tauri 的 `src-tauri/target/release/bundle/macos/Warfire Asset Studio.app` 仅作为构建中间产物保留。
- **直接使用**：在 Finder 中直接双击 `dist/Warfire Asset Studio.app` 即可启动完整 UI 与内置后端，不需要 zip/dmg、解压、安装器或终端命令。
- **数据与只读 App**：打包后的 App 默认使用 `~/Library/Application Support/Warfire Asset Studio/workspace` 保存 SQLite、资产版本、任务和日志；App 本体只读，启动和运行都不要求写自身目录。整个 `.app` 可复制到其它本地目录直接运行，不依赖仓库路径、`~/Applications` 或 `.venv`。开发脚本的工作区仍是仓库内 `build/warfire_asset_studio_workspace/`。
- **可选安装与回滚**：`install_app.sh` 仅用于可选的安装、升级或回滚到 `~/Applications/Warfire Asset Studio.app`；升级时旧版本保留为 `~/Applications/Warfire Asset Studio.app.previous`。默认交付无需执行该脚本。
- **分发边界**：当前是内部 ad-hoc 签名包。经由网络下载或跨机器传输后，macOS 可能附加 quarantine 并触发 Gatekeeper 阻止直接打开；对外正式分发仍需 Developer ID 签名与 Apple 公证，本阶段暂缓。这不影响本机本地构建及内部直接双击运行。
- **搬迁验收**：统一重建验收时，应把该 App 复制到全新的临时用户目录或 `~/Downloads`，在 Finder 中实际双击启动，确认完整 UI 加载、内置后端 `/api/health` 返回 `ok=true`，且不依赖仓库、`~/Applications` 或 `.venv`。
- **自包含运行时**：`.app` 内置 pinned python-build-standalone（CPython 3.13.18，release 20261215）及 24 个固定哈希 wheel；不再携带 `.venv`、`pyvenv.cfg`、测试或 `__pycache__`，也不依赖 `/opt/homebrew` 的 Python framework/dylib。精确 URL、SHA-256、许可证、SBOM 与锁文件位于 bundle 的 `Contents/Resources/was/package-locks/`、`SBOM.spdx.json`、`THIRD_PARTY_NOTICES.md` 与 `licenses/`。
- **构建即验签**：`build_app.sh` 先按 Mach-O 嵌套二进制由内到外 ad-hoc 签名，再执行 `codesign --verify --deep --strict`；发布到 `dist` 前还会复核副本。`install_app.sh` 对源包、临时安装副本和最终安装副本都强制验签，任何失败都会回滚旧版本，绝不使用 `|| true`。
- **进程清理**：安装/升级只清理经确认的旧 Warfire Asset Studio 后端（PPID=1、已安装 bundle 内后端或 Tauri App 子进程），不会按模糊 Python 名误杀其它进程；sidecar 令牌只通过环境变量传递，不进入命令行或日志。`package_cleanup.py` 可按 workspace/orphans/installed 范围复核并输出残留检查。
- 回滚：重新运行可选的安装脚本会把旧 `.app` 保留为 `~/Applications/Warfire Asset Studio.app.previous`；工作区数据独立，不随 App 升级覆盖。详细打包与安全说明见 [PACKAGING.md](../../docs/warfire_asset_studio/PACKAGING.md)。

## AI 建模与费用约束

- 默认模式固定为**本地模拟**，不会发起网络请求、不会上传参考图、不会产生费用；模拟结果明确带 `simulated_generation` 标签并进入待人工审核库。
- 付费边界固定为**参考图 → 静态 GLB**：至少上传 1 张参考图，纯文字生成、绑骨、动画、重渲染等操作均不会进入付费请求；Ark 支持 1–5 张有序参考图并附带提示词。
- 真实 Ark Hyper3D Gen2 调用默认关闭：仅在运行环境设置 `WAS_ALLOW_PAID_GENERATION=1`、提供 `ARK_API_KEY`（只从环境变量读取）、并在一批一次的用户确认清单中明确确认后才可能进入真实传输；密钥绝不写入仓库、SQLite、事件或日志。接入点可用 `WAS_ARK_ENDPOINT_ID` 覆盖，默认值记录在 `resources/generation_providers.json`。
- Ark 请求遵循 `POST /api/v3/contents/generations/tasks` 的 `model + content(text + image_url[])` 结构。参考图既可从本地上传，也可通过“添加 HTTPS 图片 URL”录入：后端只下载公网 HTTPS 地址（拒绝回环/私网、20MB 上限、无凭据转发）并保留本地副本，真实 Ark 请求优先直接使用该原始 `image_url`，与官方图生示例一致；本地上传才回退 `data:` URL 且标记上传格式待实测。查询固定使用配置的 HTTPS API 源与任务 ID，结果 GLB 下载不携带 Ark Bearer、仅允许 HTTPS 公网地址并限制大小；开发/自动测试不执行真实计费调用。

真实 Ark 仅用于用户在界面中主动确认的单次图生静态 GLB。凭据只能由用户在本次终端进程中无回显输入，并通过直接启动 App 可执行文件传给主进程；不要把值写入仓库、脚本、SQLite、日志或 `launchctl setenv`（后者会把密钥扩散到其它 GUI 进程）。Rust sidecar 只把必要凭据传给后端主进程，后端启动 Blender/Godot 前会按白名单剥离敏感变量：

```bash
read -rs ARK_API_KEY  # 在当前终端无回显输入；不要写进仓库、日志或 SQLite
export ARK_API_KEY
export WAS_ALLOW_PAID_GENERATION=1
"apps/warfire_asset_studio/dist/Warfire Asset Studio.app/Contents/MacOS/warfire-asset-studio"
```

即使环境门槛满足，界面仍默认选择“本地模拟”；只有用户在确认清单中切换“真实付费调用”并再次确认后才会提交。任何开发/自动测试命令都不能设置上述闸门，也不能发起真实计费请求。
- 真实 Ark/fal 单件调用在开发与自动测试期间禁止执行；本仓库测试只验证模拟传输、幂等、超时未知、重启查询、下载恢复和闸门，不声称真实付费链路已实测。

## 环境变量

| 变量 | 说明 | 默认 |
|---|---|---|
| `WAS_BLENDER_PATH` | Blender 可执行文件 | `/Applications/Blender.app/Contents/MacOS/Blender` |
| `WAS_GODOT_PATH` | Godot 可执行文件 | `/Applications/Godot.app/Contents/MacOS/Godot` |
| `WAS_PORT` | 开发 API 端口 | `8770` |
| `WAS_API_TOKEN` | 本地会话令牌（桌面 sidecar 通过环境变量传入高强度随机值，不走命令行参数） | 开发脚本 `run_backend.sh` 中 `was-dev-token` |
| `WAS_WORKSPACE` | 开发脚本工作区目录；打包 App 默认使用系统应用支持目录 | `<repo>/build/warfire_asset_studio_workspace` |
| `WAS_ALLOWED_ORIGINS` | 允许的本地前端 Origin，逗号分隔 | loopback + Tauri origins |

## 工作区与安全边界

- 开发脚本默认工作区在仓库 `build/warfire_asset_studio_workspace/`（被 `.gitignore` 忽略）；打包 App 默认使用 `~/Library/Application Support/Warfire Asset Studio/workspace`，且 App 本体只读、不写自身目录。
- 原始导入 GLB 复制到 `assets/{asset_id}/source/` 并只读保留；所有派生版本写入 `versions/{asset_id}/{version}/`，失败输出隔离在 `jobs/{job_id}/` 或 `quarantine/`，不覆盖历史文件。批量“首件预览”只写 `candidate`，不改变 `latest_version` 或 `published/current.json`；正式执行才复用候选并发布。
- 本地服务仅绑定 `127.0.0.1`，`GET /api/health` 公开且只返回非敏感版本信息，其余 API 都要求 Bearer 会话令牌。WebSocket 先通过鉴权 API `POST /api/ws/ticket` 获取 30 秒一次性票据，再连接 `/api/ws?ticket=...`，不把长期令牌放入 URL；仍校验 Origin。
- 版本管理 API：`POST /api/assets/{asset_id}/versions/{version}/promote` 与 `/rollback` 仅切换既有不可变版本的当前指针并写入 `version_audit_events`，不覆盖历史 GLB/manifest。
- **成本约束**：只有用户主动发起的“参考图 → 静态 GLB”允许收费 API；开发/自动测试不发出任何真实付费请求。其他处理全部免费本地完成。
- 自动质量检查通过不等于人工美术审核通过；未同时通过两者的资产不得进入正式 Godot 资源目录。

## 常见问题

- **端口被占用**：`WAS_PORT=8771 apps/warfire_asset_studio/scripts/run_backend.sh`，前端同步设置 `WAS_PORT=8771`。
- **前端显示离线**：确认后端已打印 `WAS_READY`，以及两端的 `WAS_API_TOKEN` 一致。
- **Blender/Godot 未找到**：设置 `WAS_BLENDER_PATH` / `WAS_GODOT_PATH` 后重启后端。
- **已有基线测试失败**：`tools/ci.sh quick` 与旧 `tools/art_pipeline/test_art_pipeline.py` 的既有缺 fixture/numpy 问题记录在 [P0 复用审计](../../docs/warfire_asset_studio/P0_REUSE_AUDIT.md)，不代表本 App 失败。

## 当前已知边界

- UniRig/Kimodo 未配置权重，TRELLIS.2 不在 MacBook 安装；默认使用标准模板 + Blender 自动权重/动作与本地渲染降级。
- 真实付费 Ark/fal 单件调用未实测（需用户当次明确授权）；fal 本地图片上传适配未启用。
- 四足/战象/战车使用明确标记的 `development_fixture` 夹具验证路线；没有使用正式复杂美术 GLB 做人工视觉验收，象鼻自动控制不承诺。
- 上述新功能的自动化验证基于真实 Chrome + 同一 FastAPI/Blender/Godot 链路；Tauri `WKWebView` 原生目录选择器、桌面关闭确认弹窗和逐按钮人工体验仍待负责人在交付版中验收。
- Apple Silicon 使用统一内存；Chrome 沙箱不暴露按进程/GPU 隔离的显存分配，性能探针已记录 JS 堆、Chrome/后端进程组 RSS、切换延迟和四窗 60fps，但未做长时间浸泡或 Retina 2× 全页压力。
- 当前为第十一轮收尾批次 2 的整改中/待监督独立复验状态：R9-03/R9-04/R9-05、R10-01/04/05/06/07/08/09/10/12/14/15/16 保持关闭；**R10-02/R10-03/R10-11/R10-13/R10-17/R10-18-R1/R10-19 已由监督方独立复验通过并关闭**；后续收尾任务按 `.supervision/ROUND11_CLOSING_PLAN.md` 推进，不能据此写成全部完成。自动拟合/权重迁移对极端拓扑仍需人工复核，临时人形不代替正式复杂美术验收；未调用收费 API/长时大批量压测、历史坏版本仅只读清单不自动清理；ad-hoc 包仅本机内部使用，对外分发仍需 Developer ID/公证（暂缓）。完整边界见 `.development/{PROGRESS,FIX_LOG,TEST_RESULTS}.md`、`docs/warfire_asset_studio/QA_RESULTS.md`、`PACKAGING.md`。
