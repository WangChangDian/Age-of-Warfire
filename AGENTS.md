# 烽火纪元项目宪法（Codex 强制开发约定）

**文件级别：最高项目级约束**
**适用对象：Codex、所有 AI 编程代理、开发者、代码评审与自动化流水线**
**工程基线：技术设计蓝图 v1.4（历史/过渡工程合同）；目标架构、玩法与文明基线由 ADR-0015–0024 与 `docs/烽火纪元美术与架构/` A/B/C 定义。**

> 本文件是项目工程宪法，规定工程行为、职责边界、流程与禁止事项。文档权威关系为：**AGENTS = 工程行为/流程；已批准 ADR = 架构与规则决策；A/B/C 目标文档 = 已确认目标设计；P00–P15 = 美术资产生产规范；Schema/协议/实现规范 = 技术契约；docs/STATUS.md = 当前实际事实；archive = 仅历史追溯**。目标（TARGET）不等于已实现（CURRENT），冲突按 [文档治理 ADR-0024](docs/adr/0024-document-authority-and-status-governance.md) 处理。实现便利、短期交付、模型偏好或局部代码风格均不能凌驾于本文件。若用户明确批准架构变更，必须先更新对应 ADR 和规范，再实施代码修改。

## 1. 规范优先级

发生冲突时按以下顺序处理：

1. 用户/项目负责人明确批准并记录的架构决策（ADR，含精确的替代范围）。
2. 本 `AGENTS.md` 工程行为、流程与架构不变量。
3. `docs/烽火纪元美术与架构/` A/B/C 目标设计基线（含 `docs/adr/` 的已批准约束）。
4. 对应领域规范：P00–P15、美术、地图数据、内容包、Studio、测试、打包与 Schema/协议技术契约。
5. 蓝图 v1.4、旧规范等 P1 过渡/Legacy 工程合同（仅在与目标决策不冲突或仍被明确保留的部分有效）。
6. 模块设计与实现说明、代码注释、临时方案和开发者个人偏好。

发现冲突时不得自行选边或静默覆盖。先报告冲突、影响范围和建议 ADR；未获批准前保留现有约束。

## 2. 项目身份与固定基线

- 项目：烽火纪元（Age of Warfire），内部标识 `warfire`。
- 类型：移动端 2D RTS，首版目标 Android/iOS；**正式标准 3V3（6 人、每队 3 人）**，1V1/2V2 保留设计空间；观战和数据回放保留。现有 4V4/8 人实现、地图与测试作为 **LEGACY** 保留，不作为新版正式玩法或发布门禁（ADR-0016）。
- 客户端框架：Godot 4.8 完整客户端 App（Boot 大厅 + Battle + Replay）；不保留 uni-app x 宿主（ADR-0013）。
- 引擎基线：Godot 4.8；编辑器、导出模板与 Android/iOS 导出产物必须版本一致。升级需 ADR 和完整回归。
- 服务端（TARGET）：Java 21 LTS + Spring Boot 业务服务 + Netty 实时网络 + 纯 Java Simulation Core（ECS/DOD、Actor/Single Writer）；30 Tick/s 与 15 Hz 增量快照为初始性能测试基线；WSS/TLS + Protocol Buffers + 高频字段紧凑编码。
- P1 过渡（TRANSITIONAL）：临时保留现有 Godot Headless 权威模拟 + Spring Boot 控制面 + ENet/UDP + 20 Tick/s、断线重连和 LAN；P1 后另立 Java 迁移专项，验证通过才部署 ECS/淘汰旧系统（ADR-0015）。
- 实时网络：目标为 WSS/TLS；P1 临时保留 ENet/UDP 与服务端权威边界。
- 数据：PostgreSQL 持久业务数据，Redis 短期缓存，OSS 存放回放等大文件。
- 视觉（TARGET）：2.5D Blender 预渲染、正交相机 Yaw 45°/Elevation 30°、2:1 菱形网格、128×64 基准地砖、角色参考高度 128–160 px、8 方向、局部 Team Color Mask；P0 环境报告与技术/视觉双验收后才批量生产。旧程序化矢量 `temperate_v1` 为 LEGACY/Development Fallback（ADR-0019）。
- 内容/经济：旧 `core.base 0.2.1`（旧三资源原型）冻结为 LEGACY；TARGET 仅食物/黄金双资源，农田永久停用，传统市场兑换 LEGACY，主城贸易马车参数 UNSET，规则集/内容包独立版本并禁止新旧同局混用（ADR-0017）。
- 内部内容/资产生产工具：历史 Warfire Studio 规范仅归档于 `docs/archive/studio/`，不构成现行约束；当前未启用新的内部资产生产工具或桌面 App，后续轻量方案须先立 ADR。
- 玩家游戏内地图编辑、上传、管理员审批与共享为独立未来专项（ADR-0026，TARGET/DEFERRED），不得写成当前已实现。

## 2.1 首发玩法与操作基线

- 首发唯一主模式为标准发展战；正式标准 3V3（两队各 3 人、6 人），1V1/2V2 保留设计空间；600 人口为正式标准对局设计基线，每玩家分配 UNSET，800 实体仅压力/容量冗余档。4V4/8 人实现、地图、测试、断线重连、LAN 与旧规则包保留 LEGACY，不向新版回移植，不作为容量承诺或发布门禁。
- 核心循环：农民经济 → 建筑/科技 → 单位生产 → 战术指挥 → 团队协同 → 摧毁敌方所有主基地。
- TARGET 经济资源仅 `resource.food` 与 `resource.gold`；永久取消木材/石材经济库存/采集/消耗/交易，木石仅作美术材质；农田永久停用。旧 `core.base 0.2.1` 的 `resource.food/resource.wood/resource.gold` 仅作为 P1/LEGACY 数据，不得写成新版正式规则。时代使用 `age.1`–`age.4`，具体数值由版本化 Definition/Profile 配置。
- P1 文明路线为古埃及单文明、单地图（沙漠及河流生态，地图细节 UNSET）；P1 后四大核心文明，再按四波扩展 20 文明；`civ.warfire` 为历史原型/Legacy，不重命名古埃及（ADR-0018）。
- 单个玩家主基地被摧毁不立即判定其队伍失败；队伍所有敌方主基地均毁坏才获胜；时限结算按玩法规范执行。
- 游戏内横屏；输入统一由 `InputModeController` 管理。选择、框选、镜头、建造、部队命令必须遵守 `docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`。
- 玩法详情在 P1 过渡仍参考 `docs/gameplay/GAMEPLAY_SPEC.md`（其旧三资源/4V4 条款为 LEGACY/TRANSITIONAL）；目标规则以已批准 ADR-0015–0024、A/B/C 和后续版本化配置为准。不得依据《指尖帝国》自由推断玩法或复制原作表达。

## 3. 必须保持的架构不变量

### 3.1 模拟与表现分离

- 权威规则只能位于权威 Simulation Core：P1 过渡为 Godot `simulation/`，TARGET 为纯 Java Simulation Core；两者必须共享数据 Schema、命令/事件/实体 ID、固定 Tick、随机与确定性契约，不复制两套完整内核。
- `Presentation` 只渲染权威状态和事件，不得决定伤害、资源、寻路结果、胜负、战争迷雾权限或其他权威规则。
- 客户端只提交玩家意图；服务器校验并决定结果。客户端不可上报最终坐标、资源余额、伤害结果、敌方隐藏状态或胜负结果。
- P1 Headless 服务端与目标 Java 服务端都不得为每个实体创建渲染节点；逻辑状态与表现节点通过稳定 `entity_id` 映射，服务端不加载 PNG/精灵/Godot 运行时。
- 固定 Tick、受控随机种子、事件顺序与量化规则必须可复现；禁止使用系统时间、全局随机状态或渲染帧率决定比赛结果。

### 3.2 地图逻辑与画面分离

- 地图逻辑坐标为整数 `(cell_x, cell_y)`，屏幕位置由统一 `MapProjection` 转换；TARGET 新地图为平面（无高低地/悬崖/坡道/高差逻辑），仅六档正方形 64/96/128/160/192/256，160×160 为 3V3 初始原型参考（匹配 UNSET），统一倍率 90%/100% 且不进寻路成本，所有行动单位共享统一通行层（ADR-0020）。
- 地形贴图不等于通行数据；阻挡、导航、资源点、出生区、建筑占地、视野与森林/灌木隐蔽必须有独立逻辑数据；森林/灌木隐蔽由权威模拟判定，客户端不得仅靠隐藏 Sprite，网络不得下发无权客户端可识别数据。旧两张地图/旧 Schema 为 LEGACY，新地图另建 Schema/内容包（ADR-0020）。
- 地图编辑/制作必须遵守 `docs/art/ART_DIRECTION.md`、`docs/art/MAP_ART_GUIDELINES.md`、P00–P15、`docs/maps/MAP_DATA_SPEC.md` 与 `docs/content/CONTENT_PACK_SPEC.md`；P1 旧地图按 LEGACY 解释，TARGET 新地图按 C v1.2 + ADR-0020/0021。
- **任何新地图或地图改动任务，Codex 必须同时读取 `ART_DIRECTION.md`、`MAP_ART_GUIDELINES.md` 和 `CONTENT_PACK_SPEC.md`。**不得只凭聊天描述创造风格或字段。
- 地图随机装饰必须使用固定 Seed、可复现算法及区域约束；不得覆盖出生区、关键通道、资源交互区和建筑放置区。
- 权威 PathService 使用固定的网格寻路/占位/局部避让规则；不得把 Godot 编辑器预览、客户端路径或渲染坐标当成服务端通行结果。动态障碍必须更新 Navigation Revision。

### 3.3 内容数据与核心代码分离

- 文明、单位、建筑、科技、地图、资源和技能定义使用版本化数据与稳定命名空间 ID。
- 模块通过 `ContentRegistry` 查询定义，不得依赖目录名、中文名、文件名或数组序号。
- 普通新文明/地图/单位/建筑/技能必须优先通过内容包新增，不得为某个文明写核心业务分支。
- 新增配置字段必须同时更新 Schema、示例、Validator、文档、工具 UI 和测试；TARGET ID 使用小写点分命名空间（如 `civ.egypt`、`unit.egypt.villager`），旧 `CIV_*`/`cNN_*` 只作迁移/审阅键，禁止全局字符串替换旧 0.2.1，详见 `docs/烽火纪元美术与架构/audit/ID_NAMING.md`。
- 正式机器 Schema 位于 `game/godot/schemas/v1/`，使用 JSON Schema Draft 2020-12；模板必须通过 Schema 测试。目标 ID 采用小写英文点分命名空间（至少两段，正则建议见 ID_NAMING；旧 0.2.1 Schema 冻结为 LEGACY，不原地修改）。Target Selector 仅使用规范枚举，禁止 `OWNER_UNIT` 旧拼写。
- 新增内容不能要求文明专属数据库表、字段、Java 规则副本或专属后端迁移。

### 3.4 内容包安全边界

- 内容包是声明式数据和白名单媒体资源，不是代码插件。
- 禁止内容包携带/执行 GDScript、C# 程序集、原生动态库、GDExtension、脚本字节码、任意 Shader 代码或未审核的可执行场景。
- TARGET 允许离线资源分包、Manifest、版本管理与 SHA-256/结构/依赖/兼容校验、受控离线切换/回滚、对局版本锁定、重连沿用原版本、版本不匹配拒绝（ADR-0022）；当前不授权在线下载内容包/文明包/地图包、远程替换规则、局中热更新、任意 `load_resource_pack()`、不可信脚本、公网更新服务器或 CDN，在线能力为 DEFERRED/未来独立 ADR。
- Godot PCK 只能由可信构建流水线从已验证输入生成；不可信来源的 PCK 一律拒绝。
- 比赛开始时锁定 game build、simulation、protocol、ruleset、content catalog、map 和 civilization 的版本/哈希；哈希不等于来源可信，校验失败不得标可用，禁止直接覆盖使用中资源。

## 4. 文明和技能扩展约定

继续遵循技术蓝图附录 A：

- L1：用现有字段和效果配置新内容，不改核心代码。
- L2：组合已有 Trigger、Condition、Target Selector、Effect 声明新技能，不改核心代码。
- L3：若表达能力不足，提出通用能力扩展，证明可复用性，补 Schema、白名单注册、权限、确定性、性能预算和回归测试；批准后只新增通用机制，不得绑定某个文明。
- 不允许 `if civilization_id == ...`、按文明目录名判断行为或运行时解析任意表达式。
- 未知触发器、条件、效果操作符必须拒绝加载，不得静默忽略或使用伪造默认值。

## 5. 视觉与资产约定

- TARGET 所有新资产遵循 2.5D Blender 预渲染主线（ADR-0019）与 `docs/art/ART_DIRECTION.md`、`ASSET_SPECIFICATION.md`、`ANIMATION_GUIDELINES.md`、`VFX_GUIDELINES.md`；P0 环境检查报告与技术/视觉双验收前不得批量生产或冻结风格。旧程序化矢量 `temperate_v1` 保留 LEGACY/Development Fallback，不删除、不批量扩展。
- 地图资产还必须遵循 `MAP_ART_GUIDELINES.md`。
- 默认主光源左上；视觉优先级为战斗单位/关键目标、建筑/资源、大地貌、装饰、地表微细节；角色参考高度 128–160 px、8 方向、局部 Team Color Mask（禁止整人或整建筑 Tint）。
- 画面要在移动端常用缩放级别保持可读；禁止靠过度细节牺牲单位识别。
- 资源必须有稳定逻辑 ID、锚点、尺寸/占地、视觉 Profile、文件来源和授权记录；AI 概念图/4K 展示图不是运行时正式资产，外部素材禁止未授权来源；美术文件名不等于逻辑 ID。
- 中文游戏内 UI 必须使用 `game/godot/assets/fonts/` 内的 OFL 字体子集；新增或修改可见中文文案后，必须同步更新 `UI_FONT_CHARS.txt`、重新生成字体子集并做 iOS 真机截图检查，不得依赖设备系统字体。
- 禁止复制其他游戏受版权保护的地图、美术、名称、UI 布局或独特表达。参考风格不等于复用受保护资产。

## 6. Warfire Asset Studio V1.0 开发约定

- 轻量版 **Warfire Asset Studio V1.0** 按 [ADR-0028](docs/adr/0028-lightweight-warfire-asset-studio.md) 实施，运行 App 位于 `apps/warfire_asset_studio/`；`WarfireAssetStudio/` 是负责人提供的只读交接包（`WAS_Codex_v1`），不得把交接包本身当作运行 App 或覆盖其规范。原 Warfire Studio 规范仅归档于 `docs/archive/studio/`，不得恢复为现行约束。
- 技术栈固定为 Tauri 2 + Vue 3/TypeScript + Three.js + 本地 Python FastAPI/WebSocket + SQLite；不恢复已清理的 MySQL 控制面、Worker sidecar 或旧重型 Asset Studio/Asset Pipeline 工程。Blender/Godot 使用现有 CLI 与既有 `tools/art_pipeline/`、`game/godot/` 验证模式，不重建第二套生产引擎。
- 所有 UI 操作经统一本地 API，前端不得拼接 Shell 命令；本地服务仅绑定 `127.0.0.1` 并使用每次启动的随机会话令牌；Tauri 只开放必要权限；原件只读，`assets/`、`versions/`、`jobs/`、`published/` 分离，失败不得覆盖已发布版本。
- 界面以 `WarfireAssetStudio/ui/` 13 张原图与 `docs/01_PLAN.md`、`docs/02_CONTRACTS.md`、`ui/specs/` 为准；尽可能中文化，禁止用整张静态截图、Mock 数据或伪造进度冒充完成。P1 优先跑通 01/13/03/06/08/10/11，随后按 `docs/05_TASKS.md` 推进 P2-P6。
- 成本硬约束：只有用户主动发起的“参考图生成静态 GLB”允许使用收费 API；开发和自动测试期间禁止发出真实付费请求、外传资产或下载安装 TRELLIS.2。其他所有处理必须使用免费本地方案；UniRig/Kimodo 仅作可选兼容性探测，不可用时使用标准模板 + Blender 自动权重等免费降级路线。
- 自动质量检查与人工美术审核必须分开记录；未通过真实 Godot 导入/加载验证和人工审核的资产不得写入正式 Godot 资源目录。每个阶段必须更新 `docs/warfire_asset_studio/PROGRESS.md` 并保留真实测试/截图证据。
- 玩家游戏内地图编辑、上传、审批与共享按 [ADR-0026](docs/adr/0026-player-in-game-map-editor-and-ugc-review.md) 为 TARGET/DEFERRED，不属于 Warfire Asset Studio 的职责。

## 6.1 玩法/操作任务强制读取

- 修改核心玩法/经济/时代/兵种/建筑/胜负：必须读取 `docs/gameplay/GAMEPLAY_SPEC.md`（P1/LEGACY 条款标注）、`docs/content/CONTENT_SCHEMA.md`、`docs/testing/REGRESSION_TESTS.md`、相关 ADR（0015–0023）及目标 A/B/C 章节。
- 修改触控/镜头/选择/命令 UI：必须读取 `docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`、`docs/gameplay/GAMEPLAY_SPEC.md` 和蓝图 Godot 客户端职责章节。
- 修改地图寻路/阻挡/群体移动：必须读取 `docs/maps/MAP_DATA_SPEC.md`（旧地图 LEGACY/过渡）、`docs/gameplay/GAMEPLAY_SPEC.md`、`docs/testing/REGRESSION_TESTS.md`、`docs/烽火纪元美术与架构/03_地图与地形系统详细设计方案_v1.2.md` 与 ADR-0020。
- 修改 Definition 字段：必须同步更新 `game/godot/schemas/v1/` 对应 Schema、模板、Validator、相关生产/校验工具和测试。

## 7. Codex 每个任务的固定流程

1. 识别任务属于客户端、服务端、模拟、玩法、移动端输入、地图、美术、内容、内部工具、打包或部署哪个领域。
2. 阅读本文件、相关已批准 ADR、目标 A/B/C、蓝图 v1.4（仅过渡/历史合同）和对应 `docs/` 规约。地图任务必须读取目标 C v1.2、本文件指定的地图/内容规范及 ADR-0020/0021。
3. 检查现有 ID、Schema、模块职责和测试，不得凭猜测重复定义。
4. 实施前列出方案、影响文件、风险、需要更新的 Schema/文档和验收测试；小型局部任务可简述，但不能跳过检查。
5. 先完成最小闭环，再扩展；禁止一次生成大量空类、TODO 或无验收实现。
6. 实现后运行对应 Validator、单元/模拟测试、必要的 Android/iOS 构建检查和质量门禁。
7. 总结变更文件、通过/失败测试、未解决风险、是否修改 Schema/版本/哈希。
8. 不得声称未实际运行的测试已通过；缺少工具或设备时标记为“未执行/待真机验证”。
9. 方案、验收标准或环境约束发生变化时，必须同步更新受影响的蓝图/规范/ADR、`docs/STATUS.md`、对应测试文档、`docs/ENVIRONMENT.md` 和 `docs/PROJECT_LOG.md`；禁止只改代码不改方案。


### 7.1 工作方式与功能批次协同

- 主功能与必要联动项同批设计、同批实现、同批针对性测试与验收，避免重复测试和板块互相等待。
- 每个开发任务必须自带“小而准”的测试包：改动相关单元测试 + 受影响集成测试（如适用）+ 最多一次相关冒烟；不默认执行 `tools/ci.sh --full`。只有跨模块/高风险改动（联机协议、权威模拟、平台生命周期、构建签名、内容版本、发布候选）才要求完整链路门禁，细则见 `docs/testing/QUALITY_GATES.md`。
- 真机测试只安排在里程碑或平台相关变更节点，由项目负责人做必要体验验收；不要求项目负责人逐项手测，不反复做长时间多设备测试。自动注入、CoreDevice HID/ADB 注入与真实手指/硬件证据必须严格区分，不能互相替代。
- 每个功能批次结束时更新 `docs/STATUS.md`（当前事实）与 `docs/PROJECT_LOG.md`（简短摘要）；测试日志只保留关键结果、失败摘要和证据路径，不在多个文档重复累计测试计数或复制完整日志。

## 8. 禁止事项

- 禁止未经 ADR 改变 2D 投影、美术方向、坐标语义、网络模型、权威归属、内容安全策略和回放兼容策略；禁止把 TARGET Java/2.5D/新地图/古埃及/双资源文档写成已实现，也禁止把旧 0.2.1/4V4/三资源/旧市场/旧农田默认当新版基线。
- 禁止在 Spring Boot Java 或客户端表现层复制游戏权威模拟规则。
- 禁止让客户端时间、渲染帧率、全局随机数或网络到达时刻决定权威模拟结果。
- 禁止未经 `GAMEPLAY_SPEC.md` 定义的兵种行为、建筑规则、命令优先级或胜负规则直接进入代码。
- 禁止在普通单指拖动、框选、镜头平移之间使用不明确的输入冲突规则；必须由 InputModeController 处理。
- 禁止硬编码文明 ID、地图 ID、资源路径或随意使用魔法数；禁止把旧 `CIV_*`/`cNN_*` 审阅键直接当正式 ID，禁止全局字符串替换旧内容包 ID。
- 禁止忽略未知字段、自动修复不确定内容、用默认值掩盖错误。
- 禁止编辑器只校验自身、不校验游戏运行时真正加载的数据。
- 禁止资源缺失、引用不完整、哈希不匹配仍打正式包。
- 禁止将密钥、签名私钥、长期 Token 写入仓库或包内。
- 禁止未注明来源/授权的外部美术、音频、字体和模型进入正式资产库；禁止将 AI 概念图/展示图冒充正式运行时资产。

## 9. 必须阻断发布的情况

以下任意一项失败，禁止合并或发布：Schema 错误、重复/非法 ID、缺失引用、资源缺失、非法文件类型、哈希/签名不匹配、地图关键区不可达、出生/资源配置不合法、技能未知操作符或超预算、内容目录跨平台不一致、模拟非预期回归、TARGET 3V3/600 人口/800 实体的功能/确定性/经济账本/性能/安全测试失败、观战/回放兼容与必要 Legacy 回归失败、性能超过已批准预算。**不设文明/3V3 阵容胜率、强度排行或兵种互补评分的 CI/发布门禁（ADR-0023）。**

## 10. 架构变更记录

任何改变本宪法固定决策的任务必须先增加/修订 ADR（`docs/adr/NNNN-title.md`），按 `ADR_TEMPLATE.md` 写明背景、当前实现、TARGET、备选方案、影响模块、兼容/迁移、测试与回滚、UNSET/DEFERRED、替代范围。经项目负责人批准后才能实施，并同步更新本文件、蓝图/规范、目标 A/B/C、`docs/STATUS.md`、`docs/PROJECT_LOG.md` 与相关 Schema/测试。旧 ADR 与历史原则上不得删除，只能标注 SUPERSEDED/替代范围；仅项目负责人明确书面要求时可删除指定文件，并须在新 ADR/ADR 索引与本文件中记录删除决定、日期与替代范围（如 2026-12-24 删除 ADR-0003）。
