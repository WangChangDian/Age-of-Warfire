# Warfire Asset Studio V1.0 · P0 复用与环境审计

- 日期：2026-12-25
- 范围：当前 Warfire 仓库 + `WarfireAssetStudio/` 交接包（`WAS_Codex_v1`）
- 状态：**P0 完成；P1 实施中**

## 1. 本机环境

| 项目 | 实测值 |
|---|---|
| 系统/架构 | macOS 27.3.1 / arm64 / Apple M5 / 24 GB |
| 可用磁盘 | 约 528 GiB（清理旧栈后） |
| Blender | `/Applications/Blender.app/Contents/MacOS/Blender`，5.3.1 |
| Godot | `/Applications/Godot.app/Contents/MacOS/Godot`，4.8.stable.official.6b1d9928d |
| Python | 3.13.16（系统/`python3`），仓库根 `.venv` 3.13.16 |
| Node / npm | Node 24.15.0（nvm），npm 11.12.1 |
| Rust / Cargo | rustc 1.99.0，cargo 1.99.0 |
| Tauri CLI | cargo-tauri 2.12.1 |
| SQLite | `sqlite3` 3.54.0；Python `sqlite3` 标准库可用 |
| 浏览器/验收 | Google Chrome、Codex CUA 可用的本机桌面环境 |

## 2. 交接包基线验证

| 检查 | 命令 | 实测结果 |
|---|---|---|
| 交接包校验和 | `shasum -a 256 -c SHA256SUMS` | 67/68 通过；唯一不一致为 `START_CODEX.md`（项目负责人写入绝对交接包路径，属有意修改；不覆盖该文件） |
| 离线资产/契约/UI 检查 | `python3 -B tests/offline.py` | `EVIDENCE_OK: 7 GLBs, 7 intake probes, 7 rig probes, 3 deformations, 4 Godot settings`；`OFFLINE_OK \| UI 13 \| GLB 7+2 \| payload contract \| batch fixture` |
| Godot 人偶基线 | `GODOT=/Applications/Godot.app/Contents/MacOS/Godot python3 -B tests/engine.py` | `bones=18 binds=18 clips=["elbow_test"]`，`right_forearm_delta_deg=64.9999938402358`，`MANNEQUIN_OK` |
| 交接包示例 | `examples/mannequin_static.glb`、`mannequin_rig.glb` | 静态/动态基线可用；动态基线不得直接复制作为生产输出 |
| 基线证据 | `baseline/results/*` | 7 份 GLB 的 probe/character 报告、权重/变形/体素/Godot 4 组日志均离线核验通过 |

## 3. 仓库基线检查

| 检查 | 结果 | 说明 |
|---|---|---|
| 内容包/模板/Schema/技术树检查（`tools/ci.sh quick` 前半） | 已通过到 `check_p1d_age_budget` | `build_content_pack`、`check_runtime_content_hash`、`validate_content_templates`（22 schemas/16 templates/5 negative）、`test_technology_tree_validation`（6 tests）、`validate_content_pack` 均 PASS |
| `tools/ci.sh quick` | **提前失败（既有基线缺口）** | `tools/check_p1d_age_budget.py` 找不到 `tools/fixtures/p1d_age_budget_scenario.json`；该文件当前不存在，和本 App 无关；未修改此既有脚本 |
| Godot 既有美术测试 | `/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_art_pipeline_tests.gd` | `ART PIPELINE TESTS PASSED: 3932 checks`（仅既有 RID/ObjectDB 泄漏警告） |
| Python 美术基线自测 | `.venv/bin/python tools/art_pipeline/test_art_pipeline.py` | 当前根 `.venv` 缺 `numpy`，未执行通过；属于既有环境缺项，不作为新 App 依赖 |
| 工作树保护 | `git status` | 保留既有 `art_assets` 修改、`WarfireAssetStudio/START_CODEX.md` 修改及 `*.uid`/`Icon\r` 未跟踪文件；不覆盖 |

## 4. 现有模块复用清单

| 现有模块/文件 | 用途 | 本次策略 |
|---|---|---|
| `tools/art_pipeline/blender_batch_render/camera_rig.py` | 既有正交相机、灯光、色彩管理 | P3 图集渲染复用；P1 in-app Blender 绑定复用相同 Blender CLI 规范 |
| `tools/art_pipeline/blender_batch_render/render_p0.py` | 既有 Blender 批处理入口与模式 | 参考 CLI/退出码/报告结构；不复制旧重型编排器 |
| `tools/art_pipeline/asset_validator/validate_assets.py` | 既有 PNG/Alpha/锚点/遮罩/图集校验 | P3 复用校验逻辑；P1 先实现 GLB 基础检查 |
| `tools/art_pipeline/atlas_builder/build_atlases.py` | 既有 Pillow 图集打包 | P3 双产物阶段复用/适配 |
| `tools/art_pipeline/godot_prototype/team_tint.gdshader`、`game/godot/tests/run_art_pipeline_tests.gd` | Godot 阵营遮罩与资源校验模式 | P3/P5 复用；P1 使用 Godot 4.8 headless 导入播放校验 |
| `WarfireAssetStudio/examples/mannequin_*.glb`、`examples/check.gd` | 人偶静态/动态基线与 Godot 验证 | P1 直接作为回归基线；生产结果必须由真实 Blender 处理生成，禁止复制基线动态文件 |
| `WarfireAssetStudio/baseline/` | 7 份 GLB/权重/变形/Godot 证据 | P0 校验；P1 用纹理/裸模/边界样本回归 |
| `WarfireAssetStudio/contracts/` | 静态建模能力声明与离线 payload 示例 | P4 参考；开发/测试禁止真实付费调用 |
| `WarfireAssetStudio/ui/` | 13 张界面图、设计规范、验收表 | 前端实现与逐页验收的唯一视觉规范 |
| `tools/blender_capability/` | Blender 能力矩阵/视觉闭环研究 | 保留为研究证据，不作为运行时依赖 |
| `game/godot/` | 现有 Godot 4.8 客户端和测试 | 只复用 Godot headless 导入/播放验证；不改产品代码/资源 |

## 5. 缺失/被清理项与处置

| 项目 | 当前状态 | 处置 |
|---|---|---|
| 旧 `tools/asset_studio`、`tools/asset_pipeline` | 已按上一轮负责人清理，不存在 | 不恢复重型 App；在 `apps/warfire_asset_studio/` 建立轻量本地编排/Job/SQLite 层，Blender/Godot 做真实处理 |
| FastAPI/uvicorn/websockets | 当前根 `.venv` 未安装 | 在 `apps/warfire_asset_studio/backend/.venv` 建独立小环境，仅安装 API/WS 所需依赖；不污染系统 Python |
| Vue/Three/TypeScript/Vite | 当前无新 App 工程 | 在 `apps/warfire_asset_studio/frontend/` 建轻量 Vite Vue3 工程；依赖本地 `node_modules` 并可清理 |
| 旧 MySQL 控制面/Worker sidecar | 已清理，远端两库/角色已删除 | 新 App 使用 SQLite 单文件 + 单 Python 进程；Tauri 只管理一个本地服务子进程 |
| TRELLIS.2 | MacBook 禁止安装；当前未安装 | 按约束不安装；可选能力显示未配置 |
| UniRig / Kimodo | 未安装权重/依赖，当前不可运行 | 仅做环境探测和诚实阻断；P1 使用标准人形模板 + Blender 自动权重免费降级 |
| Bob / img2threejs / plugin-character | 未安装，只在 baseline 研究记录 | 不设为 P1 依赖；后续可选适配器按需评估 |
| 付费静态建模 API | 无密钥、默认关闭；开发/测试禁止调用 | P4 用模拟响应/离线契约测试；真实调用只由用户主动触发并另行验收 |

## 6. P0 结论与 P1 最小架构

P0 **通过**：交接包离线验证通过、Godot 人偶基线通过、现有 Blender/Godot/Node/Rust/SQLite 可用，现有仓库可复用，成本与平台阻断已记录。`tools/ci.sh quick` 的既有 `p1d_age_budget` 缺 fixture 问题保留为基线风险，不阻塞新 App。

P1 落地边界：

- 新 App 根：`apps/warfire_asset_studio/`
  - `backend/`：FastAPI + WebSocket + SQLite + 轻量 Job runner + Blender/Godot 适配器 + 测试
  - `frontend/`：Vue 3 + TypeScript + Three.js + 真实 API/WS + 高保真中文界面
  - `src-tauri/`：Tauri 2 壳，管理单个本地 Python 服务进程（随机会话令牌/127.0.0.1）
  - `tests/`：后端、端到端、UI 自动化
- P1 最小页面：01 资产库、13 模型检查、03 骨骼绑定、06 动画预览、08 导出、10 任务中心、11 系统设置；其余页面保留导航与诚实阶段态，P2-P6 继续补齐。
- P1 工作区：`build/warfire_asset_studio_workspace/`（运行数据，gitignore；测试使用临时目录）
- P1 任务：`inspect` / `rig` / `static_export`；状态 `queued/running/passed/failed/interrupted/cancelled`；每次步骤写入 SQLite 事件与检查点
- P1 真实链路：静态人偶 GLB → GLB 完整性/网格/材质检查 → 标准 18 骨模板（按身高/落地校准）→ Blender 自动权重归一化 → `elbow_test` 动作 → 动态 GLB → Godot 4.8 导入/实例化/播放 65° 校验 → 发布版本
