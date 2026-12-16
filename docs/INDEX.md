# 烽火纪元工程规范索引

> 当前基线、设备安装、验收事实与未完成项以 [STATUS.md](STATUS.md) 为唯一事实源。
> 现行规范保留在本索引；历史验收、旧宿主和逐日流水见 [archive/INDEX.md](archive/INDEX.md)，不作为当前实现或发布门禁依据。

## 1. 最高级约束

| 文件 | 作用 | 何时必须读取 |
|---|---|---|
| [AGENTS.md](../AGENTS.md) | 项目宪法、架构不变量、Codex 工作流程 | 每一个任务 |
| [技术设计蓝图 v1.4](../Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md) | 总体架构、关键产品/技术决策 | 架构、跨模块、产品范围任务 |
| [STATUS.md](STATUS.md) | 当前基线、包/设备状态、验收事实、待办与人工验收边界的单一事实源 | 汇报状态、判断是否通过、设备/产物相关任务 |
| [GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md) | 首发玩法规则和非目标 | 修改经济、时代、单位、建筑、战斗、队伍、胜负 |
| [MOBILE_RTS_INPUT_SPEC.md](gameplay/MOBILE_RTS_INPUT_SPEC.md) | 手机触控、选择、框选、相机和命令模式 | 修改游戏内输入/UI/相机/操作 |

## 2. 按任务读取矩阵

| 任务类型 | 必读规范 |
|---|---|
| 文档/状态治理 | `AGENTS.md`、[STATUS.md](STATUS.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md)、本索引与 [archive/INDEX.md](archive/INDEX.md) |
| 新建/修改 UI、主题或交互层级 | [ART_DIRECTION.md](art/ART_DIRECTION.md)、[MOBILE_RTS_INPUT_SPEC.md](gameplay/MOBILE_RTS_INPUT_SPEC.md)、[COMBAT_UX_SPEC.md](gameplay/COMBAT_UX_SPEC.md)、[UI_UX_DESIGN_SYSTEM.md](art/UI_UX_DESIGN_SYSTEM.md)、[VFX_GUIDELINES.md](art/VFX_GUIDELINES.md) |
| 新增/修改地图 | [ART_DIRECTION.md](art/ART_DIRECTION.md)、[MAP_ART_GUIDELINES.md](art/MAP_ART_GUIDELINES.md)、[MAP_DATA_SPEC.md](maps/MAP_DATA_SPEC.md)、[CONTENT_PACK_SPEC.md](content/CONTENT_PACK_SPEC.md)、[CONTENT_SCHEMA.md](content/CONTENT_SCHEMA.md)、[CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md)、[MAP_EDITOR_SPEC.md](studio/MAP_EDITOR_SPEC.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md) |
| 新增地形/植被/岩石/装饰 | [ART_DIRECTION.md](art/ART_DIRECTION.md)、[MAP_ART_GUIDELINES.md](art/MAP_ART_GUIDELINES.md)、[ASSET_SPECIFICATION.md](art/ASSET_SPECIFICATION.md)、[CONTENT_PACK_SPEC.md](content/CONTENT_PACK_SPEC.md) |
| 新增单位/建筑/资源 | [GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、对应 JSON Schema、[ART_DIRECTION.md](art/ART_DIRECTION.md)、[ASSET_SPECIFICATION.md](art/ASSET_SPECIFICATION.md)、[ANIMATION_GUIDELINES.md](art/ANIMATION_GUIDELINES.md)、[ENTITY_EDITOR_SPEC.md](studio/ENTITY_EDITOR_SPEC.md) |
| 新增文明 | 蓝图附录 A、[CONTENT_PACK_SPEC.md](content/CONTENT_PACK_SPEC.md)、[CONTENT_SCHEMA.md](content/CONTENT_SCHEMA.md)、[CONTENT_VERSIONING.md](content/CONTENT_VERSIONING.md)、[CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 新增技能/被动/科技效果 | 蓝图附录 A、[CONTENT_SCHEMA.md](content/CONTENT_SCHEMA.md)、对应 Schema、[CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md)、[RULE_EDITOR_SPEC.md](studio/RULE_EDITOR_SPEC.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md) |
| 修改时代/科技树/科技前置 | [GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、[AGE_PROGRESSION_SPEC.md](gameplay/AGE_PROGRESSION_SPEC.md)、[CONTENT_SCHEMA.md](content/CONTENT_SCHEMA.md)、[ADR-0010](adr/0010-technology-tree-definition.md)、[CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 修改玩家触控/相机/选择 | [MOBILE_RTS_INPUT_SPEC.md](gameplay/MOBILE_RTS_INPUT_SPEC.md)、[GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 修改战斗信息/目标面板/命令反馈 | [COMBAT_UX_SPEC.md](gameplay/COMBAT_UX_SPEC.md)、[MOBILE_RTS_INPUT_SPEC.md](gameplay/MOBILE_RTS_INPUT_SPEC.md)、[VISIBILITY_SPEC.md](gameplay/VISIBILITY_SPEC.md)、[UI_UX_DESIGN_SYSTEM.md](art/UI_UX_DESIGN_SYSTEM.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 修改可见性/迷雾/目标授权 | [VISIBILITY_SPEC.md](gameplay/VISIBILITY_SPEC.md)、[GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、[ADR-0009](adr/0009-visibility-team-observation.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 修改单位移动/寻路/占位 | [MAP_DATA_SPEC.md](maps/MAP_DATA_SPEC.md)、[GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 修改模拟/回放 | 蓝图 §6/§8/§29、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md)、[CONTENT_VERSIONING.md](content/CONTENT_VERSIONING.md)、[GAME_PROTOCOL.md](protocol/GAME_PROTOCOL.md) |
| 修改联机/后端/弱网 | [NETWORK_AND_BACKEND.md](testing/NETWORK_AND_BACKEND.md)、[GAME_PROTOCOL.md](protocol/GAME_PROTOCOL.md)、[http-openapi.yaml](../contracts/http-openapi.yaml)、[QUALITY_GATES.md](testing/QUALITY_GATES.md)、[ADR-0014](adr/0014-disconnect-timeout-policy.md) |
| 修改 Warfire Studio | [WARFIRE_STUDIO_SPEC.md](studio/WARFIRE_STUDIO_SPEC.md)、对应子编辑器规范、Schema、[CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md) |
| 修改内容包/发布 | [CONTENT_PACK_SPEC.md](content/CONTENT_PACK_SPEC.md)、[CONTENT_VERSIONING.md](content/CONTENT_VERSIONING.md)、[PACK_BUILDER_SPEC.md](pack/PACK_BUILDER_SPEC.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md) |
| 双端构建/签名/环境 | [BUILD_SIGNING.md](BUILD_SIGNING.md)、[ENVIRONMENT.md](ENVIRONMENT.md)、[STATUS.md](STATUS.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md) |

**地图任务强制声明：** 创建或修改地图时，必须同时遵守 `ART_DIRECTION.md`、`MAP_ART_GUIDELINES.md` 和 `CONTENT_PACK_SPEC.md`，并读取 `MAP_DATA_SPEC.md`；具体读取清单见 [MAP_TASK_TEMPLATE.md](templates/MAP_TASK_TEMPLATE.md)。

## 3. 现行文档目录

### 状态、工程与构建
- [STATUS.md](STATUS.md)：当前基线、主要归档包、设备状态、人工验收反馈和未完成项的唯一事实源。
- [PROJECT_LOG.md](PROJECT_LOG.md)：近期任务摘要、关键决策与提交记录；不重复维护当前包/设备状态。
- [ENVIRONMENT.md](ENVIRONMENT.md)：开发机、Godot/Android/iOS 工具链、远程依赖与常用命令。
- [BUILD_SIGNING.md](BUILD_SIGNING.md)：Godot 独立 Android APK / iOS IPA 的构建、证书、签名与 QA 包边界。
- [QUALITY_GATES.md](testing/QUALITY_GATES.md)：内容/版本质量门禁、任务针对性测试包与本地手动门禁。
- [REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md)：固定场景、确定性、地图/内容/可见性/回放回归。
- [SCHEMA_VALIDATION.md](testing/SCHEMA_VALIDATION.md)：机器 Schema 正向/负向测试要求。
- [PERFORMANCE_BUDGET.md](testing/PERFORMANCE_BUDGET.md)：设备档位、场景基准、指标和阈值管理。
- [NETWORK_AND_BACKEND.md](testing/NETWORK_AND_BACKEND.md)：联机、控制面、房间/席位、重连、弱网与后端 Smoke 的合并现行说明。

### 玩法与美术
- [GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)：标准发展战、经济、时代、建筑、兵种、战斗、胜负与数值工作流。
- [AGE_PROGRESSION_SPEC.md](gameplay/AGE_PROGRESSION_SPEC.md)：四时代解锁矩阵、科技/建筑门槛、生产内容与 AI 策略。
- [MOBILE_RTS_INPUT_SPEC.md](gameplay/MOBILE_RTS_INPUT_SPEC.md)：触控手势、选择、框选、命令模式、建造、生产、编队和相机。
- [VISIBILITY_SPEC.md](gameplay/VISIBILITY_SPEC.md)：权威可见性、团队共享、已探索记忆、AI/命令授权和验收。
- [COMBAT_UX_SPEC.md](gameplay/COMBAT_UX_SPEC.md)：选择信息、目标面板、攻击移动、命令反馈、编队和小屏动作栏。
- [ART_DIRECTION.md](art/ART_DIRECTION.md)：全局美术方向、投影、轮廓、色彩、缩放和验收。
- [MAP_ART_GUIDELINES.md](art/MAP_ART_GUIDELINES.md)：地形拼接、自然分布、森林/水体、环境层次和地图可读性。
- [ASSET_SPECIFICATION.md](art/ASSET_SPECIFICATION.md)：资产 ID、目录、尺寸、锚点、图集、碰撞与授权记录。
- [ANIMATION_GUIDELINES.md](art/ANIMATION_GUIDELINES.md)：单位、建筑、环境动画状态和性能原则。
- [VFX_GUIDELINES.md](art/VFX_GUIDELINES.md)：粒子、攻击、技能、环境效果、画面层级和分级质量。
- [UI_UX_DESIGN_SYSTEM.md](art/UI_UX_DESIGN_SYSTEM.md)：共享 UI token、组件、布局、响应式与屏级交互契约。
- [AUDIO_GUIDELINES.md](art/AUDIO_GUIDELINES.md)：音频总线、事件命名、生命周期与授权/响度要求。

### 地图、内容与 Studio
- [MAP_DATA_SPEC.md](maps/MAP_DATA_SPEC.md)：MapDefinition、网格、投影、地形、阻挡、导航、出生点与公平性。
- [CONTENT_PACK_SPEC.md](content/CONTENT_PACK_SPEC.md)：WCP 包结构、白名单、依赖、清单与安全边界。
- [CONTENT_SCHEMA.md](content/CONTENT_SCHEMA.md)：稳定 ID、通用 Definition、字段类型与单位。
- [CONTENT_VERSIONING.md](content/CONTENT_VERSIONING.md)：SemVer、Schema 版本、哈希、比赛锁定与兼容。
- [CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md)：错误等级、校验规则、错误码和门禁行为。
- [WARFIRE_STUDIO_SPEC.md](studio/WARFIRE_STUDIO_SPEC.md)：Studio 总体架构、插件边界、共享数据服务和 Undo/Redo。
- [MAP_EDITOR_SPEC.md](studio/MAP_EDITOR_SPEC.md)、[ENTITY_EDITOR_SPEC.md](studio/ENTITY_EDITOR_SPEC.md)、[RULE_EDITOR_SPEC.md](studio/RULE_EDITOR_SPEC.md)、[FX_EDITOR_SPEC.md](studio/FX_EDITOR_SPEC.md)：各子编辑器契约。

### 契约、模板与决策
- [GAME_PROTOCOL.md](protocol/GAME_PROTOCOL.md)：协议帧、消息类型、命令白名单、快照与重连约束。
- [PACK_BUILDER_SPEC.md](pack/PACK_BUILDER_SPEC.md)：差异计算、WCP/PCK、签名、集成和发布流程。
- [templates/README.md](templates/README.md)：Manifest、地图、单位、建筑、文明、技能、科技与 AI/Balance/Production/Repair Profile 模板。
- [ADR_TEMPLATE.md](adr/ADR_TEMPLATE.md)：架构决策记录模板。
- `adr/0001`–`0014`：视觉、地图、Studio、内容安全、玩法、移动输入、机器 Schema、PostgreSQL、可见性、科技树、iOS 宿主历史、四时代预算、Godot 完整客户端、断线策略提议；详见下方 ADR 状态。

## 4. ADR 状态速查

| ADR | 状态 |
|---|---|
| [0001](adr/0001-visual-direction.md)、[0002](adr/0002-map-data-separation.md)、[0003](adr/0003-warfire-studio.md)、[0004](adr/0004-content-delivery-and-security.md)、[0005](adr/0005-core-gameplay-baseline.md)、[0006](adr/0006-mobile-rts-input-model.md)、[0007](adr/0007-machine-readable-schema-and-determinism.md)、[0008](adr/0008-postgresql-version-baseline.md) | 已批准并现行有效 |
| [0009](adr/0009-visibility-team-observation.md)、[0010](adr/0010-technology-tree-definition.md)、[0012](adr/0012-four-age-economy-budget.md) | 已批准并现行有效 |
| [0011](adr/0011-ios-engine-resident-host.md) | 历史决策，已被 ADR-0013 取代 |
| [0013](adr/0013-godot-complete-client.md) | 已批准；Godot 完整客户端 App |
| [0014](adr/0014-disconnect-timeout-policy.md) | 提议，待项目负责人批准；批准前保持当前实现 |

## 5. 三层文档结构

1. **当前状态**：只维护 [STATUS.md](STATUS.md)，记录当前基线、产物、设备状态、验收事实、人工反馈与待办。
2. **现行规范**：由本索引导航；核心规范、ADR、Schema、模板、字体与签名材料保留原位，修订时同步相关规范、Schema 与测试。
3. **历史归档**：由 [archive/INDEX.md](archive/INDEX.md) 导航；保留历史验收、旧宿主和逐日流水，不作为当前门禁依据。归档文件不得替代现行契约。

## 6. 规范用语

- `MUST`：必须遵守；违反时阻断合并或发布。
- `SHOULD`：强烈建议；偏离时需给出理由并记录。
- `MAY`：允许选用，不构成强制。
- `BASELINE / PROVISIONAL`：初始基线，须通过垂直切片或设备测试后冻结。
- `TUNABLE`：由版本化 Definition/Profile 调整，不得硬编码到领域逻辑。

冲突处理遵守根目录 [AGENTS.md](../AGENTS.md)；不得静默取舍，必须建立 ADR。
