# 烽火纪元工程规范索引（v1.4）

## 1. 最高级约束

| 文件 | 作用 | 何时必须读取 |
|---|---|---|
| 仓库根目录 `AGENTS.md` | 项目宪法、架构不变量、Codex 工作流程 | 每一个任务 |
| `Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md` | 总体架构、关键产品/技术决策 | 架构、跨模块、产品范围任务 |
| `docs/gameplay/GAMEPLAY_SPEC.md` | 首发玩法规则和非目标 | 修改经济、时代、单位、建筑、战斗、队伍、胜负 |
| `docs/gameplay/MOBILE_RTS_INPUT_SPEC.md` | 手机触控、选择、框选、相机和命令模式 | 修改游戏内输入/UI/相机/操作 |

## 2. 按任务读取矩阵

| 任务类型 | 必读规范 |
|---|---|
| 新增/修改地图 | `art/ART_DIRECTION.md`、`art/MAP_ART_GUIDELINES.md`、`maps/MAP_DATA_SPEC.md`、`content/CONTENT_PACK_SPEC.md`、`content/CONTENT_SCHEMA.md`、`content/CONTENT_VALIDATION.md`、`studio/MAP_EDITOR_SPEC.md`、`testing/QUALITY_GATES.md` |
| 新增地形/植被/岩石/装饰 | `art/ART_DIRECTION.md`、`art/MAP_ART_GUIDELINES.md`、`art/ASSET_SPECIFICATION.md`、`content/CONTENT_PACK_SPEC.md` |
| 新增单位/建筑/资源 | `gameplay/GAMEPLAY_SPEC.md`、相关 JSON Schema、`art/ART_DIRECTION.md`、`art/ASSET_SPECIFICATION.md`、`art/ANIMATION_GUIDELINES.md`、`studio/ENTITY_EDITOR_SPEC.md` |
| 新增文明 | 蓝图附录 A、`content/CONTENT_PACK_SPEC.md`、`content/CONTENT_SCHEMA.md`、`content/CONTENT_VERSIONING.md`、`content/CONTENT_VALIDATION.md`、`testing/REGRESSION_TESTS.md` |
| 新增技能/被动/科技效果 | 蓝图附录 A、`content/CONTENT_SCHEMA.md`、对应 Schema、`content/CONTENT_VALIDATION.md`、`studio/RULE_EDITOR_SPEC.md`、`testing/QUALITY_GATES.md` |
| 修改时代/科技树/科技前置 | `gameplay/GAMEPLAY_SPEC.md`、`content/CONTENT_SCHEMA.md`、`adr/0010-technology-tree-definition.md`、对应 Schema、`content/CONTENT_VALIDATION.md`、`testing/REGRESSION_TESTS.md` |
| 四时代推进/解锁/AI 策略 | `gameplay/AGE_PROGRESSION_SPEC.md`、`gameplay/GAMEPLAY_SPEC.md`、`content/CONTENT_SCHEMA.md`、`adr/0010-technology-tree-definition.md`、对应 Schema、`testing/REGRESSION_TESTS.md` |
| P1 平衡/性能/双端收口 | `testing/P1_D_ACCEPTANCE.md`、`testing/PERFORMANCE_BUDGET.md`、`testing/REGRESSION_TESTS.md`、`testing/QUALITY_GATES.md` |
| 修改玩家触控/相机/选择 | `gameplay/MOBILE_RTS_INPUT_SPEC.md`、`gameplay/GAMEPLAY_SPEC.md`、`testing/REGRESSION_TESTS.md` |
| 修改战斗信息/目标面板/命令反馈 | `gameplay/COMBAT_UX_SPEC.md`、`gameplay/MOBILE_RTS_INPUT_SPEC.md`、`gameplay/VISIBILITY_SPEC.md`、`testing/REGRESSION_TESTS.md` |
| 修改可见性/迷雾/目标授权 | `gameplay/VISIBILITY_SPEC.md`、`gameplay/GAMEPLAY_SPEC.md`、`adr/0009-visibility-team-observation.md`、`testing/P1_VERTICAL_SLICE.md`、`testing/REGRESSION_TESTS.md` |
| 修改单位移动/寻路/占位 | `maps/MAP_DATA_SPEC.md`、`gameplay/GAMEPLAY_SPEC.md`、`testing/REGRESSION_TESTS.md` |
| 修改模拟/回放 | 蓝图 §6/§8/§29、`testing/REGRESSION_TESTS.md`、`content/CONTENT_VERSIONING.md` |
| 修改 Warfire Studio | `studio/WARFIRE_STUDIO_SPEC.md` 和对应子编辑器规格、Schema、`content/CONTENT_VALIDATION.md` |
| 修改内容包/发布 | `content/CONTENT_PACK_SPEC.md`、`content/CONTENT_VERSIONING.md`、`pack/PACK_BUILDER_SPEC.md`、`testing/QUALITY_GATES.md` |

**地图任务强制声明：** Codex 创建或修改地图时，必须同时遵守 `ART_DIRECTION.md`、`MAP_ART_GUIDELINES.md` 和 `CONTENT_PACK_SPEC.md`，并读取 `MAP_DATA_SPEC.md`。具体读取清单见 `docs/templates/MAP_TASK_TEMPLATE.md`。

## 3. 文档列表

### 产品与玩法
- `gameplay/GAMEPLAY_SPEC.md`：标准发展战、经济、时代、建筑、兵种、战斗、胜负、数值工作流。
- `gameplay/AGE_PROGRESSION_SPEC.md`：四时代解锁矩阵、科技/建筑门槛、生产内容与 AI 策略契约。
- `gameplay/MOBILE_RTS_INPUT_SPEC.md`：触控手势、选择、框选、命令模式、建造、生产、编队和相机。
- `gameplay/VISIBILITY_SPEC.md`：P1-A 权威可见性、团队共享、已探索记忆、AI/命令授权和验收。
- `gameplay/COMBAT_UX_SPEC.md`：P1-C 选择信息、目标面板、攻击移动、命令反馈、编队和小屏动作栏验收。

### 美术与表现
- `art/ART_DIRECTION.md`：全局美术方向、投影、轮廓、色彩、缩放和验收。
- `art/MAP_ART_GUIDELINES.md`：地形拼接、自然分布、森林/水体、环境层次和地图可读性。
- `art/ASSET_SPECIFICATION.md`：资产 ID、目录、尺寸、锚点、图集、碰撞、来源授权。
- `art/ANIMATION_GUIDELINES.md`：单位、建筑、环境动画状态和性能原则。
- `art/VFX_GUIDELINES.md`：粒子、攻击、技能、环境效果、画面层级和分级质量。

### 地图与内容
- `maps/MAP_DATA_SPEC.md`：MapDefinition、网格、投影、地形、阻挡、导航、群体移动、出生点和公平性。
- `content/CONTENT_PACK_SPEC.md`：WCP 包结构、白名单文件、依赖、清单和安全边界。
- `content/CONTENT_SCHEMA.md`：稳定 ID、通用 Definition、字段类型和单位。
- `content/CONTENT_VERSIONING.md`：SemVer、Schema 版本、哈希、比赛锁定与兼容。
- `content/CONTENT_VALIDATION.md`：错误等级、校验规则、错误码和门禁行为。
- `game/godot/schemas/v1/`：机器可执行 JSON Schema Draft 2020-12（含基础 Definition 与玩法 Profile）。

### Warfire Studio
- `studio/WARFIRE_STUDIO_SPEC.md`：总体架构、插件边界、共享数据服务和 Undo/Redo。
- `studio/MAP_EDITOR_SPEC.md`：地图画布、绘制、生成、调试和验收。
- `studio/ENTITY_EDITOR_SPEC.md`：文明、单位、建筑和资源实体编辑。
- `studio/RULE_EDITOR_SPEC.md`：声明式技能节点编辑器。
- `studio/FX_EDITOR_SPEC.md`：动画、粒子、Shader Profile 与音频绑定工具。

### 打包与测试
- `pack/PACK_BUILDER_SPEC.md`：差异计算、WCP/PCK、签名、集成和发布流程。
- `testing/QUALITY_GATES.md`：内容门禁与发布门禁。
- `testing/SCHEMA_VALIDATION.md`：机器 Schema 正/负向测试与 CI 要求。
- `testing/P0_NATIVE_INTEGRATION.md`：Godot 独立客户端 App（Boot 大厅 / Battle 返回大厅 / 双端导出）当前验收矩阵，以及历史宿主记录归档。
- `native/GODOT_RUNTIME_CONTRACT.md`：历史归档：uni-app x / UTS / Engine-resident 宿主桥契约（ADR-0013 已移除）。
- `native/IOS_EMBED_SPIKE.md`：历史归档：Godot 4.8 iOS 嵌入可行性调查（ADR-0013 已改为独立 App）。
- `adr/0011-ios-engine-resident-host.md`：历史归档：iOS Engine-resident 宿主语义（被 ADR-0013 取代）。
- `adr/0013-godot-complete-client.md`：当前架构决策：移除 uni-app x，Godot 成为完整客户端 App（大厅 + 战斗 + 回放）。
- `adr/0014-disconnect-timeout-policy.md`：**提议/待项目负责人批准**：断线 1800 Tick 宽限后的 AI 托管、判负与席位处理策略；批准前不改变当前实现。
- `testing/P1_VERTICAL_SLICE.md`：第一张 1V1 地图的可玩范围、自动化测试、真机证据与剩余门禁。
- `testing/REGRESSION_TESTS.md`：固定 Seed、状态 Hash、移动/战斗/回放及跨版本回归。
- `testing/P1_D_ACCEPTANCE.md`：四时代闭环、寻路/客户端性能、双端证据和回放的 P1-D 验收契约。
- `testing/P1_ACCEPTANCE_REPORT.md`：P1 可体验版收官验收报告（自动化计数、Android/iOS 0.2.1 真机证据、AI 三档矩阵、iPhone 11 人工复检清单与未完成项）。
- `testing/PERFORMANCE_BUDGET.md`：设备档位、场景基准、指标和阈值管理。
- `testing/P2_NETWORK.md`：Room 控制面、Trusted Roster、Battle Remote、命令授权、过滤快照和重连验收。
- `testing/P2_CLIENT.md`：Godot 客户端控制面配置、游客会话、HTTP API、严格 DTO 校验、联机大厅/房间 UI、Battle 重连与票据交接。
- `testing/BACKEND_SMOKE.md`：Spring Boot 健康、Flyway、游客鉴权、Room 开局与 API→Agent→Headless 完整链路。
- `testing/GAME_SERVER_AGENT.md`：私有游戏服务器 Agent 的端口分配、进程启动、监管、停止与安全边界。
- `testing/P3_4V4_NETWORK.md`：4V4 地图、八席位 Room、八客户端 Agent 网络基线。
- `testing/P4_REPLAY.md`：本地回放播放、Seek、倍速与 Checkpoint Hash 验证。

### 网络协议
- `protocol/GAME_PROTOCOL.md`：P2 协议帧、消息类型、命令白名单、快照和重连约束。

### 工程与环境
- `ENVIRONMENT.md`：开发机、Godot/Android/iOS 工具链、远程 PostgreSQL/Redis 和未完成项。
- `BUILD_SIGNING.md`：Godot 独立 Android APK / iOS IPA 构建、证书和签名；HBuilderX 云打包仅作历史归档。
- `PROJECT_LOG.md`：任务、改动、验证、问题和方案调整日志。

### 模板、决策与历史
- `templates/`：Manifest、地图、单位、建筑、文明、技能、科技及地图任务模板。
- `adr/ADR_TEMPLATE.md`：架构决策记录模板。
- `adr/0001`–`0014`：视觉、地图分离、Studio、内容交付、玩法基线、移动操作、机器 Schema/确定性约束、PostgreSQL 版本基线、权威可见性与 TeamObservation、科技树、iOS 宿主历史决策、四时代预算、Godot 完整客户端与断线策略提议。
- `archive/`：原始 v1.2 和 v1.3 归档，供追溯，不作为当前规范入口。

## 4. 规范用语

- `MUST`：必须遵守；违反时阻断合并或发布。
- `SHOULD`：强烈建议；偏离时需给出理由并记录。
- `MAY`：允许选用，不构成强制。
- `BASELINE / PROVISIONAL`：初始基线，须通过垂直切片或设备测试后冻结。
- `TUNABLE`：由版本化 Definition/Profile 调整，不得硬编码到领域逻辑。

冲突处理遵守根目录 `AGENTS.md`；不得静默取舍，必须建立 ADR。
