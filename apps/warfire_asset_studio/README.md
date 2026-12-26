# Warfire Asset Studio V1.0（轻量版）

开发期本地资产生产工作台，技术栈为 **Tauri 2 + Vue 3/TypeScript + Three.js + 本地 FastAPI/WebSocket + SQLite**。生产处理使用本机 Blender CLI、模板/动作库与 Godot 4.8 验证，不依赖云端服务或 Codex 运行时。

## 当前状态（第四轮独立复验核心内部验收通过）

- 监督者 `ROUND4_REPORT.md`（2026-12-26 16:59 冻结）确认：**本机内部 V1.0 主流程验收通过、未发现剩余 S0/S1；R3-01、R3-02、R3-03 已由监督者独立复验关闭**。开发方自测与监督独立实测均为后端 **100/100**、前端 typecheck/build、Rust **8/8**、UI smoke 18 图、Generation 5 图、P6 remediation **4/4**、a11y/memory/perf、自包含包验签/迁移启动/源码同步 30/30 通过。
- `ROUND4_ISSUES.md` 中 R4-01～R4-06 为**非阻断 S2/S3 生产加固项**（缓存内容完整性、安装器非事务窗口、P3 并发/交换、发布/P5 崩溃窗口、前端异步残余、SBOM/包卫生），当前未宣称已修复，也不得描述为零缺陷。
- 真实 Ark/fal 付费单件、正式复杂 GLB/人工美术审核、Tauri 原生桌面逐按钮人工验收、Retina 2×/长时浸泡/GPU 独立显存仍未执行。ad-hoc 签名包仅本机内部使用，不是 Developer ID/公证对外发行物。
- 架构依据：[ADR-0028](../../docs/adr/0028-lightweight-warfire-asset-studio.md)；详细证据见 [开发进度](../../docs/warfire_asset_studio/PROGRESS.md)、[QA 结果](../../docs/warfire_asset_studio/QA_RESULTS.md) 与 [打包说明](../../docs/warfire_asset_studio/PACKAGING.md)。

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

### 2. 桌面 App

```bash
# 构建 debug .app 并打印产物路径
apps/warfire_asset_studio/scripts/build_app.sh debug
# 或 release 构建
apps/warfire_asset_studio/scripts/build_app.sh release
```

产物位于 `apps/warfire_asset_studio/src-tauri/target/{debug,release}/bundle/macos/Warfire Asset Studio.app`。桌面壳只启动一个本地 Python sidecar；关闭窗口时弹出确认框，可选择“后台继续运行”或“终止任务并退出”。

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

# Tauri Rust 单元测试
PATH="$HOME/.cargo/bin:$HOME/.nvm/versions/node/v24.15.0/bin:$PATH" \
  cargo test --locked --manifest-path apps/warfire_asset_studio/src-tauri/Cargo.toml
```

最新独立复验（监督者第四轮）：后端 **100/100（204.007s）**、前端 typecheck/Vite build、Rust **8/8**、9 组对抗/回归探针、UI 18 图、P6 4/4、a11y/memory/perf、`package_verify --smoke`、清理及源码/包同步 **30/30** 均通过；R4-01～R4-06 为非阻断 S2/S3 加固项。

## macOS 安装包与安装

```bash
# 构建 release .app（固定 npm ci、Cargo --locked、固定哈希的 Python 运行时载荷）
apps/warfire_asset_studio/scripts/build_app.sh release
# 构建 release 并安装到 ~/Applications
apps/warfire_asset_studio/scripts/install_app.sh
# 只安装已经通过严格签名验证的 release 包
apps/warfire_asset_studio/scripts/install_app.sh "$HOME/Applications" --no-build
```

- 构建产物：`apps/warfire_asset_studio/src-tauri/target/release/bundle/macos/Warfire Asset Studio.app`（当前 85.16 MiB，磁盘 92M；2382 文件/98 Mach-O/514 SBOM packages/377 Cargo crates；613 个 Cargo 许可文件 + 36 个 metadata 记录）。
- 安装位置：`~/Applications/Warfire Asset Studio.app`（本机内部使用，ad-hoc 签名，不需要上架/公证）。
- **自包含运行时**：`.app` 内置 pinned python-build-standalone（CPython 3.13.18，release 20261215）及 24 个固定哈希 wheel；不再携带 `.venv`、`pyvenv.cfg`、测试或 `__pycache__`，也不依赖 `/opt/homebrew` 的 Python framework/dylib。精确 URL、SHA-256、许可证、SBOM 与锁文件位于 bundle 的 `Contents/Resources/was/package-locks/`、`SBOM.spdx.json`、`THIRD_PARTY_NOTICES.md` 与 `licenses/`。
- **构建即验签**：`build_app.sh` 先按 Mach-O 嵌套二进制由内到外 ad-hoc 签名，再执行 `codesign --verify --deep --strict`；`install_app.sh` 对源包、临时安装副本和最终安装副本都强制验签，任何失败都会回滚旧版本，绝不使用 `|| true`。
- **进程清理**：安装/升级只清理经确认的旧 Warfire Asset Studio 后端（PPID=1、已安装 bundle 内后端或 Tauri App 子进程），不会按模糊 Python 名误杀其它进程；sidecar 令牌只通过环境变量传递，不进入命令行或日志。`package_cleanup.py` 可按 workspace/orphans/installed 范围复核并输出残留检查。
- 回滚：重新运行安装脚本会把旧 `.app` 保留为 `~/Applications/Warfire Asset Studio.app.previous`；工作区数据独立，不随 App 升级覆盖。详细打包与安全说明见 [PACKAGING.md](../../docs/warfire_asset_studio/PACKAGING.md)。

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
"/Applications/Warfire Asset Studio.app/Contents/MacOS/warfire-asset-studio"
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
| `WAS_WORKSPACE` | 工作区目录 | `<repo>/build/warfire_asset_studio_workspace` |
| `WAS_ALLOWED_ORIGINS` | 允许的本地前端 Origin，逗号分隔 | loopback + Tauri origins |

## 工作区与安全边界

- 工作区默认在仓库 `build/warfire_asset_studio_workspace/`（被 `.gitignore` 忽略）。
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
- 上述新功能的自动化验证基于真实 Chrome + 同一 FastAPI/Blender/Godot 链路；Tauri `WKWebView` 原生目录选择器、桌面关闭确认弹窗和逐按钮人工体验仍待负责人在安装版中验收。
- Apple Silicon 使用统一内存；Chrome 沙箱不暴露按进程/GPU 隔离的显存分配，性能探针已记录 JS 堆、Chrome/后端进程组 RSS、切换延迟和四窗 60fps，但未做长时间浸泡或 Retina 2× 全页压力。
- 监督者第四轮核心内部验收已通过并关闭 R3-01/02/03；R4-01～R4-06 为非阻断 S2/S3 加固项。完整边界见 `docs/warfire_asset_studio/QA_RESULTS.md`、`docs/warfire_asset_studio/PERFORMANCE.md`、`docs/warfire_asset_studio/PACKAGING.md` 与 `acceptance_results.csv`；ad-hoc 包仅本机内部使用。
