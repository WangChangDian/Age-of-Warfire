# 烽火纪元工程规范索引

> 更新时间：2026-12-21（M0 架构治理）
> 当前基线、设备安装、验收事实与未完成项以 [STATUS.md](STATUS.md) 为唯一事实源。
> 本索引按「现行规范（开发必读）」「当前状态与工作流」「参考与模板」「历史归档」分区；历史验收、旧宿主和逐日流水见 [archive/INDEX.md](archive/INDEX.md)，不作为当前实现或发布门禁依据。

## 1. 现行规范（开发必读）

> **目标基线入口（2026-12-21）：** [ADR 索引](adr/INDEX.md) 是架构/规则决策记录；[目标设计文档索引](烽火纪元美术与架构/00_项目文档索引.md) 是 A v1.5 / B v1.5 / C v1.2、P00–P15 与 audit 入口。`docs/STATUS.md` 仍只描述当前实际实现。TARGET（Java/2.5D/双资源/3V3/古埃及/新地图）不等于 CURRENT；旧蓝图与旧规范为 P1 过渡/Legacy 工程合同。

### 1.1 最高级约束

| 文件 | 作用 | 何时必须读取 |
|---|---|---|
| [AGENTS.md](../AGENTS.md) | 工程行为/流程、架构不变量与文档权威关系 | 每一个任务 |
| [docs/adr/INDEX.md](adr/INDEX.md) | 已批准架构/规则决策与替代范围（0015–0024 为 M0 新基线） | 架构、跨模块、产品范围、规则/内容/地图任务 |
| [docs/烽火纪元美术与架构/00_项目文档索引.md](烽火纪元美术与架构/00_项目文档索引.md) | 目标 A/B/C、P00–P15、audit、Word/图片入口 | 目标设计、美术、文明、地图与审计任务 |
| [Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md](../Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md) | P1 过渡/Legacy 工程合同（非唯一目标基线） | 读取历史工程合同、兼容性排查时 |
| [GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md) | 首发玩法规则和非目标 | 修改经济、时代、单位、建筑、战斗、队伍、胜负 |
| [MOBILE_RTS_INPUT_SPEC.md](gameplay/MOBILE_RTS_INPUT_SPEC.md) | 手机触控、选择、框选、相机和命令模式 | 修改游戏内输入/UI/相机/操作 |

### 1.2 按任务读取矩阵

| 任务类型 | 必读规范 |
|---|---|
| 文档/状态/测试治理 | `AGENTS.md`、[STATUS.md](STATUS.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md)、本索引与 [archive/INDEX.md](archive/INDEX.md) |
| 新建/修改 UI、主题或交互层级 | [ART_DIRECTION.md](art/ART_DIRECTION.md)、[MOBILE_RTS_INPUT_SPEC.md](gameplay/MOBILE_RTS_INPUT_SPEC.md)、[COMBAT_UX_SPEC.md](gameplay/COMBAT_UX_SPEC.md)、[UI_UX_DESIGN_SYSTEM.md](art/UI_UX_DESIGN_SYSTEM.md)、[VFX_GUIDELINES.md](art/VFX_GUIDELINES.md) |
| 新增/修改音频事件或反馈 | [ART_DIRECTION.md](art/ART_DIRECTION.md)、[VFX_GUIDELINES.md](art/VFX_GUIDELINES.md)、[AUDIO_GUIDELINES.md](art/AUDIO_GUIDELINES.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md) |
| 新增/修改地图 | [ART_DIRECTION.md](art/ART_DIRECTION.md)、[MAP_ART_GUIDELINES.md](art/MAP_ART_GUIDELINES.md)、[C v1.2](烽火纪元美术与架构/03_地图与地形系统详细设计方案_v1.2.md)、[ADR-0020](adr/0020-planar-map-and-v2-map-baseline.md)、[ADR-0021](adr/0021-offline-map-editor-and-validation.md)、[MAP_DATA_SPEC.md](maps/MAP_DATA_SPEC.md)（旧地图 LEGACY/过渡）、[CONTENT_PACK_SPEC.md](content/CONTENT_PACK_SPEC.md)、[CONTENT_SCHEMA.md](content/CONTENT_SCHEMA.md)、[CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md)、[ADR-0026](adr/0026-player-in-game-map-editor-and-ugc-review.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 新增地形/植被/岩石/装饰 | [ART_DIRECTION.md](art/ART_DIRECTION.md)、[MAP_ART_GUIDELINES.md](art/MAP_ART_GUIDELINES.md)、[ASSET_SPECIFICATION.md](art/ASSET_SPECIFICATION.md)、[CONTENT_PACK_SPEC.md](content/CONTENT_PACK_SPEC.md) |
| 新增单位/建筑/资源 | [GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、对应 JSON Schema、[ART_DIRECTION.md](art/ART_DIRECTION.md)、[ASSET_SPECIFICATION.md](art/ASSET_SPECIFICATION.md)、[ANIMATION_GUIDELINES.md](art/ANIMATION_GUIDELINES.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md) |
| 新增文明 | [B v1.5](烽火纪元美术与架构/02_20大文明阵营详细设计方案_v1.5.md)、[ADR-0018](adr/0018-civilization-rollout-and-egypt-p1.md)、[ID_NAMING](烽火纪元美术与架构/audit/ID_NAMING.md)、旧蓝图附录 A（Legacy）、[CONTENT_PACK_SPEC.md](content/CONTENT_PACK_SPEC.md)、[CONTENT_SCHEMA.md](content/CONTENT_SCHEMA.md)、[CONTENT_VERSIONING.md](content/CONTENT_VERSIONING.md)、[CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 新增技能/被动/科技效果 | 蓝图附录 A、[CONTENT_SCHEMA.md](content/CONTENT_SCHEMA.md)、对应 Schema、[CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md) |
| 修改时代/科技树/科技前置 | [GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、[AGE_PROGRESSION_SPEC.md](gameplay/AGE_PROGRESSION_SPEC.md)、[CONTENT_SCHEMA.md](content/CONTENT_SCHEMA.md)、[ADR-0010](adr/0010-technology-tree-definition.md)、[CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 修改玩家触控/相机/选择 | [MOBILE_RTS_INPUT_SPEC.md](gameplay/MOBILE_RTS_INPUT_SPEC.md)、[GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 修改战斗信息/目标面板/命令反馈 | [COMBAT_UX_SPEC.md](gameplay/COMBAT_UX_SPEC.md)、[MOBILE_RTS_INPUT_SPEC.md](gameplay/MOBILE_RTS_INPUT_SPEC.md)、[VISIBILITY_SPEC.md](gameplay/VISIBILITY_SPEC.md)、[UI_UX_DESIGN_SYSTEM.md](art/UI_UX_DESIGN_SYSTEM.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 修改可见性/迷雾/目标授权 | [VISIBILITY_SPEC.md](gameplay/VISIBILITY_SPEC.md)、[GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、[ADR-0009](adr/0009-visibility-team-observation.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 修改单位移动/寻路/占位 | [MAP_DATA_SPEC.md](maps/MAP_DATA_SPEC.md)、[GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md) |
| 修改模拟/回放 | 蓝图 §6/§8/§29、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md)、[CONTENT_VERSIONING.md](content/CONTENT_VERSIONING.md)、[GAME_PROTOCOL.md](protocol/GAME_PROTOCOL.md) |
| 修改联机/后端/弱网 | [NETWORK_AND_BACKEND.md](testing/NETWORK_AND_BACKEND.md)、[GAME_PROTOCOL.md](protocol/GAME_PROTOCOL.md)、[http-openapi.yaml](../contracts/http-openapi.yaml)、[QUALITY_GATES.md](testing/QUALITY_GATES.md)、[ADR-0014](adr/0014-disconnect-timeout-policy.md)（方案 C 有效，4V4 背景部分被替代）、[ADR-0015](adr/0015-server-target-and-p1-transition.md)、[ADR-0016](adr/0016-3v3-standard-and-4v4-legacy.md)、[ADR-0022](adr/0022-offline-content-packs-and-version-locking.md) |
| 修改内容包/发布 | [CONTENT_PACK_SPEC.md](content/CONTENT_PACK_SPEC.md)、[CONTENT_VERSIONING.md](content/CONTENT_VERSIONING.md)、[PACK_BUILDER_SPEC.md](pack/PACK_BUILDER_SPEC.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md) |
| 修改轻量版 Warfire Asset Studio（开发期资产生产 App） | [ADR-0028](adr/0028-lightweight-warfire-asset-studio.md)、[P0 复用审计](warfire_asset_studio/P0_REUSE_AUDIT.md)、[开发进度](warfire_asset_studio/PROGRESS.md)、[交接包 README](../WarfireAssetStudio/README.md)、[实施路线](../WarfireAssetStudio/docs/01_PLAN.md)、[接口约定](../WarfireAssetStudio/docs/02_CONTRACTS.md) |
| 双端构建/签名/环境 | [BUILD_SIGNING.md](BUILD_SIGNING.md)、[ENVIRONMENT.md](ENVIRONMENT.md)、[QUALITY_GATES.md](testing/QUALITY_GATES.md)、[STATUS.md](STATUS.md) |

**地图任务强制声明：** 创建或修改地图时，必须同时遵守 `ART_DIRECTION.md`、`MAP_ART_GUIDELINES.md` 和 `CONTENT_PACK_SPEC.md`，并读取 `MAP_DATA_SPEC.md`；具体读取清单见 [MAP_TASK_TEMPLATE.md](templates/MAP_TASK_TEMPLATE.md)。

### 1.3 现行规范集合

- 玩法：[GAMEPLAY_SPEC.md](gameplay/GAMEPLAY_SPEC.md)、[AGE_PROGRESSION_SPEC.md](gameplay/AGE_PROGRESSION_SPEC.md)、[MOBILE_RTS_INPUT_SPEC.md](gameplay/MOBILE_RTS_INPUT_SPEC.md)、[VISIBILITY_SPEC.md](gameplay/VISIBILITY_SPEC.md)、[COMBAT_UX_SPEC.md](gameplay/COMBAT_UX_SPEC.md)。
- 地图：[MAP_DATA_SPEC.md](maps/MAP_DATA_SPEC.md)。
- 内容：[CONTENT_PACK_SPEC.md](content/CONTENT_PACK_SPEC.md)、[CONTENT_SCHEMA.md](content/CONTENT_SCHEMA.md)、[CONTENT_VERSIONING.md](content/CONTENT_VERSIONING.md)、[CONTENT_VALIDATION.md](content/CONTENT_VALIDATION.md)。
- 美术、UI 与音频：[ART_DIRECTION.md](art/ART_DIRECTION.md)、[MAP_ART_GUIDELINES.md](art/MAP_ART_GUIDELINES.md)、[ASSET_SPECIFICATION.md](art/ASSET_SPECIFICATION.md)、[ANIMATION_GUIDELINES.md](art/ANIMATION_GUIDELINES.md)、[VFX_GUIDELINES.md](art/VFX_GUIDELINES.md)、[UI_UX_DESIGN_SYSTEM.md](art/UI_UX_DESIGN_SYSTEM.md)、[AUDIO_GUIDELINES.md](art/AUDIO_GUIDELINES.md)。
- 归档与后续（非现行工具）：[玩家游戏内地图编辑/上传目标（TARGET/DEFERRED）](adr/0026-player-in-game-map-editor-and-ugc-review.md)、[旧 Warfire Studio 规范归档](archive/studio/README.md)。
- 协议与打包：[GAME_PROTOCOL.md](protocol/GAME_PROTOCOL.md)、[PACK_BUILDER_SPEC.md](pack/PACK_BUILDER_SPEC.md)。
- 测试与质量：[QUALITY_GATES.md](testing/QUALITY_GATES.md)、[SCHEMA_VALIDATION.md](testing/SCHEMA_VALIDATION.md)、[REGRESSION_TESTS.md](testing/REGRESSION_TESTS.md)、[PERFORMANCE_BUDGET.md](testing/PERFORMANCE_BUDGET.md)、[NETWORK_AND_BACKEND.md](testing/NETWORK_AND_BACKEND.md)。

### 1.4 ADR 状态速查

| ADR | 状态 |
|---|---|
| [0001](adr/0001-visual-direction.md)、[0002](adr/0002-map-data-separation.md)、[0004](adr/0004-content-delivery-and-security.md)、[0005](adr/0005-core-gameplay-baseline.md)、[0006](adr/0006-mobile-rts-input-model.md)、[0007](adr/0007-machine-readable-schema-and-determinism.md)、[0008](adr/0008-postgresql-version-baseline.md) | 已批准并现行有效 |
| [0026](adr/0026-player-in-game-map-editor-and-ugc-review.md) | 已批准方向（TARGET / DEFERRED） |
| [0028](adr/0028-lightweight-warfire-asset-studio.md) | 已批准（ACTIVE）：轻量版 Warfire Asset Studio V1.0，P0-P6 |
| [0009](adr/0009-visibility-team-observation.md)、[0010](adr/0010-technology-tree-definition.md)、[0012](adr/0012-four-age-economy-budget.md) | 已批准并现行有效 |
| [0011](adr/0011-ios-engine-resident-host.md) | 已被 ADR-0013 取代（历史记录） |
| [0013](adr/0013-godot-complete-client.md) | 已批准；Godot 4.8 完整客户端 App |
| [0014](adr/0014-disconnect-timeout-policy.md) | 方案 C 继续有效；4V4 背景部分被 ADR-0016 替代，20 Tick/1800 为 P1 过渡参数（ADR-0015） |
| [0015–0024](adr/INDEX.md) | M0 已批准：Java 目标/过渡、3V3/600/800 与 4V4 Legacy、双资源/农田/贸易马车、20 文明/古埃及 P1、2.5D Blender、平面新地图、离线编辑器与分包、功能/确定性/非竞技统计治理、文档权威 |

## 2. 当前状态与工作流

### 2.1 当前入口

- [STATUS.md](STATUS.md)：当前基线、产物/设备状态、自动与人工证据、待办和降级项的唯一事实源。
- [PROJECT_LOG.md](PROJECT_LOG.md)：近期任务摘要、关键决策与阶段结果；不重复维护当前包/设备状态。
- [ENVIRONMENT.md](ENVIRONMENT.md)：当前开发机、Godot/Android/iOS 工具链、2.5D Blender/Python 美术工具链、远程依赖与常用命令。
- [management/README.md](management/README.md)：GOV-001 项目管理过程台账（任务看板、缺陷台账、独立复核记录、项目负责人决策登记）；过程台账不替代 STATUS 事实源。
- [BUILD_SIGNING.md](BUILD_SIGNING.md)：当前 Godot Android/iOS Debug、Release 配置 QA、LAN 包构建/签名/安装恢复与归档包记录。
- [QUALITY_GATES.md](testing/QUALITY_GATES.md)：任务默认测试范围、高风险门禁与发布规则。

### 2.2 功能批次协同推进原则

- 主功能与必要联动项同批设计、同批实现、同批针对性测试与验收，避免重复测试和板块互相等待。
- 每个开发任务必须自带“小而准”的测试包：改动相关单元测试 + 受影响集成测试（如适用）+ 最多一次相关冒烟；不默认执行 `tools/ci.sh --full`。
- 只有跨模块/高风险改动（联机协议、权威模拟、平台生命周期、构建签名、内容版本、发布候选）才要求完整链路门禁；发布候选执行完整发布门禁。
- 真机测试只安排在里程碑或平台相关变更节点，由项目负责人做必要体验验收；不要求项目负责人逐项手测，不反复做长时间三设备以上测试；自动注入、CoreDevice HID/ADB 注入与真实手指/硬件证据必须严格区分。
- 每个功能批次结束更新 `docs/STATUS.md` 与 `docs/PROJECT_LOG.md` 的简短摘要；测试日志只保留关键结果、失败摘要和证据路径，不在多个文档重复累计测试计数或复制完整日志。

### 2.3 规范用语

- `MUST`：必须遵守；违反时阻断合并或发布。
- `SHOULD`：强烈建议；偏离时需给出理由并记录。
- `MAY`：允许选用，不构成强制。
- `BASELINE / PROVISIONAL`：初始基线，须通过垂直切片或设备测试后冻结。
- `TUNABLE`：由版本化 Definition/Profile 调整，不得硬编码到领域逻辑。

冲突处理遵守根目录 [AGENTS.md](../AGENTS.md)；不得静默取舍，必须建立 ADR。

## 3. 参考与模板

- 任务模板：[templates/README.md](templates/README.md)、[GAMEPLAY_TASK_TEMPLATE.md](templates/GAMEPLAY_TASK_TEMPLATE.md)、[MAP_TASK_TEMPLATE.md](templates/MAP_TASK_TEMPLATE.md)、`templates/*.template.json`（Manifest、地图、单位、建筑、文明、技能、科技与 AI/Balance/Production/Repair Profile 模板）。
- 机器 Schema：`game/godot/schemas/v1/`（JSON Schema Draft 2020-12；新增或修改配置字段必须同步 Schema、模板、Validator、Studio Inspector 与测试）。
- ADR 索引：[adr/INDEX.md](adr/INDEX.md)；模板：[ADR_TEMPLATE.md](adr/ADR_TEMPLATE.md)。
- 目标设计索引：[00_项目文档索引.md](烽火纪元美术与架构/00_项目文档索引.md)；审计台账：[DECISION_REGISTER](烽火纪元美术与架构/audit/DECISION_REGISTER.md)、[CONFLICT_MATRIX](烽火纪元美术与架构/audit/CONFLICT_MATRIX.md)、[ID_NAMING](烽火纪元美术与架构/audit/ID_NAMING.md)、[UNSET_REGISTER](烽火纪元美术与架构/audit/UNSET_REGISTER.md)。
- 签名与许可：[docs/signing/ios/README.md](signing/ios/README.md)（仅公开证书/Profile/CSR；私钥不入库）、[game/godot/assets/fonts/OFL.txt](../game/godot/assets/fonts/OFL.txt)、[game/godot/assets/fonts/README.md](../game/godot/assets/fonts/README.md)、[FONT_MANIFEST.json](../game/godot/assets/fonts/FONT_MANIFEST.json)。
- 配置与契约：[game/godot/project.godot](../game/godot/project.godot)、[game/godot/export_presets.cfg](../game/godot/export_presets.cfg)、[contracts/ios-export-options.plist](../contracts/ios-export-options.plist)、[contracts/http-openapi.yaml](../contracts/http-openapi.yaml)。
- 当前仓库没有根级 `LICENSE` 文件；字体和第三方资源许可按目录内 OFL/清单记录，新增外部资源前必须补齐授权记录。

## 4. 历史归档

- [docs/archive/INDEX.md](archive/INDEX.md)：统一历史索引，列明 `acceptance/`（旧验收/联机/后端文档）、`history/`（历史环境、日志、变更与交付说明）、`legacy-hosts/`（旧 uni-app x / UTS / HBuilderX / DCloud / Engine-resident 宿主与构建记录）的文件和迁移说明。
- 归档内容只用于追溯，**不构成当前规范、构建入口或发布门禁**；归档文件中的旧路径和旧状态由归档索引说明，不作为现行引用。
- 仓库根目录 `archive/` 保存更早的蓝图原始快照（v1.2 文本与 v1.3 源压缩包），与 `docs/archive/` 相互独立；当前入口仍从本文件开始。
