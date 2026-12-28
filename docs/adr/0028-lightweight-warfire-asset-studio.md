# ADR-0028：轻量化 Warfire Asset Studio V1.0

- 状态：**已批准（ACTIVE）**
- 状态标签：**TARGET / CURRENT（R8-01、R8-02、R8-05、R8-06 已由第九轮监督复验确认关闭；R9-01～R9-05 整改中/待监督独立复验，已按用户指令本地提交、未 push；R8 修复与缓存隔离不回退。当前唯一正式基线 macOS Apple Silicon + Blender 5.3.1 + Godot 4.8，显式已验证版本矩阵仅登记 5.3.1，未验证版本 blocked/unverified；R8-03/R8-04 维持只保留第三方 Linux 4.3.2 审计记录、不开发 4.3.2 兼容。R9 在 ADR 既有本地 App 边界内增加网格驱动解剖拟合/贴合度门禁、人工骨骼编辑候选及默认直接双击的 `dist/Warfire Asset Studio.app` 便携交付；不引入收费/云运行时依赖，不改变原始资产只读、候选/人工确认与正式目录隔离。第七轮已关闭 R6-01/R5-01 及 R5-02～R5-08、R5-10、R5-11、R4-01～R4-05 保持关闭；R5-09 跨版本实机边界保留。保留边界：方案 A 显式拒绝多组 `JOINTS_n/WEIGHTS_n`、真实付费/长时大批量压测未做、R4-06 对外分发/公证/正式许可合规暂缓，仍仅本机内部使用；自动拟合/权重迁移对极端拓扑仍需人工复核，正式复杂美术人工审核与人工桌面验收未执行）**
- 日期：2026-12-25
- 批准人：项目负责人
- 关联文档：[WAS 交接包 README](../../WarfireAssetStudio/README.md)、[P0 复用审计](../warfire_asset_studio/P0_REUSE_AUDIT.md)、[进度记录](../warfire_asset_studio/PROGRESS.md)、[ADR-0019](0019-2p5d-blender-art-pipeline.md)、[ADR-0026](0026-player-in-game-map-editor-and-ugc-review.md)
- 影响范围：内部开发工具、桌面 App、本地服务、工作区版本存储、Blender/Godot 验证、文档与测试；不改产品玩法/内容包/地图/权威模拟

## 1. 背景与当前实现

原重型 Warfire Asset Studio（Tauri + Vue + FastAPI + MySQL + Worker sidecar）及 Asset Pipeline 已按项目负责人指令清理，相关工程、依赖、缓存、Skill 与远端独立数据库均不再保留。当前仓库没有可直接复用的重型资产生产 App。

项目负责人提供 `WarfireAssetStudio/`（WAS_Codex_v1）交接包，明确要求：

1. 开发轻量版 Warfire Asset Studio V1.0，优先复用现有 Blender 自动化脚本、Godot 验证工程、既有美术/图集/校验工具与交接包基线。
2. 以静态 GLB 本地制作流程为先：导入、原件检查、模板绑定/蒙皮、动作预览、GLB 导出、Godot 真实导入播放。
3. 只有用户主动触发的“参考图生成静态 GLB”允许调用收费 API；开发和自动测试期间禁止实际发起收费请求；其他环节全部免费本地处理；不在 MacBook 安装 TRELLIS.2。
4. UI 尽可能中文化，并按交接包 13 张原始效果图与规范真实实现可操作界面，禁止以整张截图冒充功能。

现有可复用资产包括：

- `tools/art_pipeline/`：Blender CLI 脚本、标准相机/灯光、图集/Validator 思路、Godot 原型与既有测试；保留为共享基线，不作为新 App 的独立引擎。
- `tools/blender_capability/`：Blender 能力/视觉闭环研究证据。
- `game/godot/`：Godot 4.8 客户端、`tests/run_art_pipeline_tests.gd` 等验收测试。
- `WarfireAssetStudio/examples/`、`baseline/`、`contracts/`、`ui/`、`tests/`：开发交接基线、测试样本、契约示例和界面规范，保持只读参考。
- 本机可用：Blender 5.3.1、Godot 4.8、Python 3.13.16、Node 24.15.0/npm 11.12.1、Rust/Cargo 1.99.0、`cargo-tauri` 2.12.1、SQLite 3.54.0。

## 2. 已确认决策（TARGET）

1. **App 位置**：新 App 放在 `apps/warfire_asset_studio/`；`WarfireAssetStudio/` 保留为交接包/只读参考，不在交接包内新建第二套 App。
2. **轻量技术栈**：Tauri 2 + Vue 3 + TypeScript + Three.js；本地 Python FastAPI + WebSocket + SQLite（标准库 `sqlite3` 持久化）；Tauri 管理单个本地后端进程并绑定 `127.0.0.1` 随机端口，使用每次启动的随机会话令牌。
3. **执行边界**：原件只读；工作区按 `assets/{asset_id}/`、`versions/{version}/`、`jobs/{job_id}/`、`published/` 分离；Blender CLI/Godot 验证使用隔离子进程；所有 UI 通过统一本地 API，不拼接 Shell。
4. **免费优先**：无密钥、无账号、断网情况下可完成 GLB 导入、检查、模板绑定/自动权重、动作预览、动态 GLB 导出和 Godot 验证。UniRig/Kimodo/TRELLIS.2 仅作可选兼容性探测；缺失时使用标准模板 + Blender 自动权重降级。
5. **仅静态建模可付费**：收费能力限于用户主动选择的“参考图 → 带材质静态 GLB”入口（P4）；默认关闭，开发/测试不得发出真实付费请求；队列提交前展示实际模型、图片组与数量，未知结果先查原任务 ID，不自动重提。
6. **版本与恢复**：失败不覆盖已发布版本；任务快照、检查点、日志与状态持久化到 SQLite；重启时将中断任务标为可恢复并允许从最后一个有效步骤继续；相同输入/参数/工具版本的派生结果按内容哈希缓存。
7. **UI 约束**：中文化优先；遵循交接包 `ui/specs/01_visual.md`～`08_fidelity.md`、`ui/tokens.json`、`ui/screens.json` 和 13 张原图；使用真实 Three.js 预览与真实 API 数据，不以静态截图或伪造进度冒充完成。
8. **复用约束**：优先调用现有 `tools/art_pipeline` 的 Blender 入口、Validator、图集与 Godot 测试模式；不重建通用重型编排器/数据库集群或第二套生产线。

## 3. 备选方案与取舍

- **继续旧重型栈（Tauri + Vue Flow + FastAPI + MySQL + Worker sidecar）**：已由项目负责人明确淘汰；复杂、分散、占用大，清理后不再采用。
- **纯浏览器本地应用**：实现快，但无法可靠管理本机文件、Blender/Godot 子进程与桌面生命周期；P6 需可安装 macOS App，因此采用 Tauri 2 壳 + 本地服务。
- **仅 Python CLI**：满足自动化但无法交付 13 张高保真工作台；采用 API/CLI 可独立运行 + 桌面 UI 两层。
- **直接复用旧 MySQL 控制面**：已删除且不符合轻量本机目标；采用 SQLite 单文件。
- **先在 MacBook 安装 TRELLIS.2**：违反负责人成本与环境约束，明确拒绝；本机只保留免费降级的 Blender/模板路线。

## 4. 兼容、迁移与回滚

- 旧 Asset Studio 数据库与配置已清理，不存在旧数据迁移；新 App 首次启动创建 `apps/warfire_asset_studio` 的 SQLite 数据库与默认工作区。
- 复核/回滚以未发布版本、原文件和版本快照为边界：失败产物保存在 `jobs/{job_id}/failed/`，不覆盖 `published/` 与 `source/`。
- 新增 Schema/表结构须带版本；回滚时可停用新 App，不影响游戏客户端/内容包/地图/权威模拟。
- 旧 `Warfire Studio` 归档仅保留历史，不恢复为现行工具。

## 5. 影响范围

- 新增：`apps/warfire_asset_studio/`（backend、frontend、src-tauri、scripts、tests、资源模板与配置）、`docs/warfire_asset_studio/`。
- 更新：`AGENTS.md` §6、`docs/adr/INDEX.md`、`docs/INDEX.md`、`docs/ENVIRONMENT.md`、`docs/STATUS.md`、`docs/PROJECT_LOG.md`、`.gitignore`。
- 复用/不改：`tools/art_pipeline/` 基线、`tools/blender_capability/`、`game/godot/` 产品代码、`art_assets/**` 原件、内容包/地图/权威模拟、既有 ADR-0015–0026 规则。

## 6. 验收与验证

- P0：交接包离线检查、Godot 基线、仓库现有冒烟、复用清单与运行环境写入 [P0_REUSE_AUDIT.md](../warfire_asset_studio/P0_REUSE_AUDIT.md) 与 [PROGRESS.md](../warfire_asset_studio/PROGRESS.md)。
- P1：真实人偶静态 GLB 经 UI/API 入库、检查、模板绑定、动作生成、动态 GLB 导出、Godot 4.8 实例化播放（18 骨/18 bind/`elbow_test` 0.5s 65°），静态建筑旁路，失败重试、缓存与重启恢复。
- P2-P6：按 `docs/05_TASKS.md` 递进：批量三独立步骤与资源库、图集/遮罩/音效双产物、fal 队列与 Rodin/TRELLIS/Ark 模拟及需用户当次确认的真实单件入口（默认关）、骑乘/复杂资产、13 页验收与自包含离线安装包；真实付费调用与正式美术人工验收另列，不随自动化测试自动通过。

## 7. UNSET / DEFERRED / 后续任务

- 正式资产生产仍遵守 P0 视觉门禁与人工美术审核；本 App 的自动质量检查不等于人工美术验收。
- 外部 AI 权重及云端真实单件验收未授权前保持关闭/待验证；P4 只接入模拟传输与显式用户触发入口。
- 复杂资产（四足/战象/战车/机械）自动模板精度、P5 细节与 P6 安装包签名/公证细节在对应阶段验证。
- 地图编辑器/UGC 按 ADR-0026 为 TARGET/DEFERRED，不纳入本 App。

## 8. 替代关系

本 ADR 不恢复已清理的旧 Asset Studio ADR-0025/0027；它们是已退役/删除的历史决策。ADR-0003 原 Warfire Studio 及旧 `docs/studio/` 规范保持退役归档。本 ADR 取代此前清理记录中“待定新方案”的占位状态，作为新轻量 Warfire Asset Studio 的现行架构依据。
