# 烽火纪元项目宪法（Codex 强制开发约定）

**文件级别：最高项目级约束**
**适用对象：Codex、所有 AI 编程代理、开发者、代码评审与自动化流水线**
**基线：技术设计蓝图 v1.4**

> 本文件是项目工程宪法。它与技术蓝图及 `docs/` 规约共同构成强制约束。实现便利、短期交付、模型偏好或局部代码风格均不能凌驾于本文件。若用户明确批准架构变更，必须先更新对应 ADR 和规范，再实施代码修改。

## 1. 规范优先级

发生冲突时按以下顺序处理：

1. 用户/项目负责人明确批准并记录的架构决策（ADR）。
2. 本 `AGENTS.md` 项目宪法。
3. `Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md`。
4. 对应领域规范：美术、地图数据、内容包、Studio、测试和打包文档。
5. 模块设计与实现说明。
6. 代码注释、临时方案和开发者个人偏好。

发现冲突时不得自行选边或静默覆盖。先报告冲突、影响范围和建议 ADR；未获批准前保留现有约束。

## 2. 项目身份与固定基线

- 项目：烽火纪元（Age of Warfire），内部标识 `warfire`。
- 类型：移动端 2D RTS，首版目标 Android/iOS，4V4、观战和数据回放。
- 客户端框架：Godot 4.8 完整客户端 App（Boot 大厅 + Battle + Replay）；不保留 uni-app x 宿主（ADR-0013）。
- 引擎基线：Godot 4.8；编辑器、导出模板与 Android/iOS 导出产物必须版本一致。升级需 ADR 和完整回归。
- 服务端：Godot Headless 权威模拟；Spring Boot 只处理账号、房间、匹配、结算目录等业务控制面。
- 实时网络：ENet/UDP；服务端权威。
- 数据：PostgreSQL 持久业务数据，Redis 短期缓存，OSS 存放回放等大文件。
- 视觉：斜 45°、2:1 菱形网格伪等距，轻写实手绘卡通；详见 `docs/art/ART_DIRECTION.md`。
- 内部内容工具：Warfire Studio，Godot 编辑器插件；不属于玩家端功能，不是玩家 Mod 系统。

## 2.1 首发玩法与操作基线

- 首发唯一主模式为标准发展战；两队各 1–4 人，4V4 为核心目标；不在本版本实现死斗、排位/赛季或商业化。
- 核心循环：农民经济 → 建筑/科技 → 单位生产 → 战术指挥 → 团队协同 → 摧毁敌方所有主基地。
- 首轮资源 ID 为 `resource.food`、`resource.wood`、`resource.gold`；时代使用 `age.1`–`age.4`。具体数值由内容 Definition/Profile 配置。
- 单个玩家主基地被摧毁不立即判定其队伍失败；队伍所有敌方主基地均毁坏才获胜；时限结算按玩法规范执行。
- 游戏内横屏；输入统一由 `InputModeController` 管理。选择、框选、镜头、建造、部队命令必须遵守 `docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`。
- 玩法详情以 `docs/gameplay/GAMEPLAY_SPEC.md` 为准；不得依据《指尖帝国》自由推断玩法或复制原作表达。

## 3. 必须保持的架构不变量

### 3.1 模拟与表现分离

- 权威规则只能位于 Godot `simulation/` 和对应领域模块。
- `Presentation` 只渲染权威状态和事件，不得决定伤害、资源、寻路结果、胜负、战争迷雾权限或其他权威规则。
- 客户端只提交玩家意图；服务器校验并决定结果。客户端不可上报最终坐标、资源余额、伤害结果、敌方隐藏状态或胜负结果。
- Headless 服务端不得为每个实体创建渲染节点；逻辑状态与表现节点通过稳定 `entity_id` 映射。
- 固定 Tick、受控随机种子、事件顺序与量化规则必须可复现；禁止使用系统时间、全局随机状态或渲染帧率决定比赛结果。

### 3.2 地图逻辑与画面分离

- 地图逻辑坐标为整数 `(cell_x, cell_y)`，屏幕位置由统一 `MapProjection` 转换。
- 地形贴图不等于通行数据；阻挡、导航成本、资源点、出生区、建筑占地和视野必须有独立的逻辑数据。
- 地图编辑/制作必须遵守 `docs/art/ART_DIRECTION.md`、`docs/art/MAP_ART_GUIDELINES.md`、`docs/maps/MAP_DATA_SPEC.md` 和 `docs/content/CONTENT_PACK_SPEC.md`。
- **任何新地图或地图改动任务，Codex 必须同时读取 `ART_DIRECTION.md`、`MAP_ART_GUIDELINES.md` 和 `CONTENT_PACK_SPEC.md`。**不得只凭聊天描述创造风格或字段。
- 地图随机装饰必须使用固定 Seed、可复现算法及区域约束；不得覆盖出生区、关键通道、资源交互区和建筑放置区。
- 权威 PathService 使用固定的网格寻路/占位/局部避让规则；不得把 Godot 编辑器预览、客户端路径或渲染坐标当成服务端通行结果。动态障碍必须更新 Navigation Revision。

### 3.3 内容数据与核心代码分离

- 文明、单位、建筑、科技、地图、资源和技能定义使用版本化数据与稳定命名空间 ID。
- 模块通过 `ContentRegistry` 查询定义，不得依赖目录名、中文名、文件名或数组序号。
- 普通新文明/地图/单位/建筑/技能必须优先通过内容包新增，不得为某个文明写核心业务分支。
- 新增配置字段必须同时更新 Schema、示例、Validator、文档、工具 UI 和测试。
- 正式机器 Schema 位于 `game/godot/schemas/v1/`，使用 JSON Schema Draft 2020-12；模板必须通过 Schema 测试。ID 按类型前缀加一个或多个语义段，统一正则见 `docs/content/CONTENT_SCHEMA.md`。Target Selector 仅使用规范枚举，禁止 `OWNER_UNIT` 旧拼写。
- 新增内容不能要求文明专属数据库表、字段、Java 规则副本或专属后端迁移。

### 3.4 内容包安全边界

- 内容包是声明式数据和白名单媒体资源，不是代码插件。
- 禁止内容包携带/执行 GDScript、C# 程序集、原生动态库、GDExtension、脚本字节码、任意 Shader 代码或未审核的可执行场景。
- 当前正式交付仍随 Android/iOS App 更新；不启用线上下载文明包、游戏中热替换规则或任意 PCK 热加载。
- Godot PCK 只能由可信构建流水线从已验证输入生成；不可信来源的 PCK 一律拒绝。
- 比赛开始时锁定 game build、simulation、protocol、ruleset、content catalog、map 和 civilization 的版本/哈希。

## 4. 文明和技能扩展约定

继续遵循技术蓝图附录 A：

- L1：用现有字段和效果配置新内容，不改核心代码。
- L2：组合已有 Trigger、Condition、Target Selector、Effect 声明新技能，不改核心代码。
- L3：若表达能力不足，提出通用能力扩展，证明可复用性，补 Schema、白名单注册、权限、确定性、性能预算和回归测试；批准后只新增通用机制，不得绑定某个文明。
- 不允许 `if civilization_id == ...`、按文明目录名判断行为或运行时解析任意表达式。
- 未知触发器、条件、效果操作符必须拒绝加载，不得静默忽略或使用伪造默认值。

## 5. 视觉与资产约定

- 所有新资产遵循 `docs/art/ART_DIRECTION.md`、`ASSET_SPECIFICATION.md`、`ANIMATION_GUIDELINES.md` 和 `VFX_GUIDELINES.md`。
- 地图资产还必须遵循 `MAP_ART_GUIDELINES.md`。
- 默认主光源左上；视觉优先级为战斗单位/关键目标、建筑/资源、大地貌、装饰、地表微细节。
- 画面要在移动端常用缩放级别保持可读；禁止靠过度细节牺牲单位识别。
- 资源必须有稳定 ID、锚点、尺寸/占地、视觉 Profile、文件来源和授权记录。
- 中文游戏内 UI 必须使用 `game/godot/assets/fonts/` 内的 OFL 字体子集；新增或修改可见中文文案后，必须同步更新 `UI_FONT_CHARS.txt`、重新生成字体子集并做 iOS 真机截图检查，不得依赖设备系统字体。
- 禁止复制其他游戏受版权保护的地图、美术、名称、UI 布局或独特表达。参考风格不等于复用受保护资产。

## 6. Warfire Studio 开发约定

- Studio 是开发工具插件，代码位于 `game/godot/addons/warfire_studio/`；通用 Schema、Definition、Validator 和 Registry 必须位于可供工具、客户端和 Headless 共用的模块，不得埋在某个 Dock 内。
- 插件使用 Godot 4.8 支持的 `EditorPlugin`、`@tool` 和标准 Godot UI；若使用 Experimental API，必须隔离并经 ADR 批准。
- 所有编辑操作必须支持 Undo/Redo；对场景和资源的修改通过编辑器 UndoRedo 管理器或可回滚 Domain Command。
- 编辑器预览不能复制一套战斗/经济/寻路规则；模拟测试必须调用相同的 Headless Simulation。
- 可视化 Rule Graph 只能生成声明式 Definition，不得生成并执行 GDScript。
- 详细要求：`docs/studio/WARFIRE_STUDIO_SPEC.md` 及各子编辑器规约。

## 6.1 玩法/操作任务强制读取

- 修改核心玩法/经济/时代/兵种/建筑/胜负：必须读取 `docs/gameplay/GAMEPLAY_SPEC.md`、`docs/content/CONTENT_SCHEMA.md`、`docs/testing/REGRESSION_TESTS.md`。
- 修改触控/镜头/选择/命令 UI：必须读取 `docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`、`docs/gameplay/GAMEPLAY_SPEC.md` 和蓝图 Godot 客户端职责章节。
- 修改地图寻路/阻挡/群体移动：必须读取 `docs/maps/MAP_DATA_SPEC.md`、`docs/gameplay/GAMEPLAY_SPEC.md` 和 `docs/testing/REGRESSION_TESTS.md`。
- 修改 Definition 字段：必须同步更新 `game/godot/schemas/v1/` 对应 Schema、模板、Validator、Studio Inspector 和测试。

## 7. Codex 每个任务的固定流程

1. 识别任务属于客户端、服务端、模拟、玩法、移动端输入、地图、美术、内容、Studio、打包或部署哪个领域。
2. 阅读本文件、蓝图相关章节和对应 `docs/` 规约。地图任务必须读取本文件指定的四项地图/内容规范。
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

- 禁止未经 ADR 改变 2D 投影、美术方向、坐标语义、网络模型、权威归属、内容安全策略和回放兼容策略。
- 禁止在 Spring Boot Java 或客户端表现层复制游戏权威模拟规则。
- 禁止让客户端时间、渲染帧率、全局随机数或网络到达时刻决定权威模拟结果。
- 禁止未经 `GAMEPLAY_SPEC.md` 定义的兵种行为、建筑规则、命令优先级或胜负规则直接进入代码。
- 禁止在普通单指拖动、框选、镜头平移之间使用不明确的输入冲突规则；必须由 InputModeController 处理。
- 禁止硬编码文明 ID、地图 ID、资源路径或随意使用魔法数。
- 禁止忽略未知字段、自动修复不确定内容、用默认值掩盖错误。
- 禁止编辑器只校验自身、不校验游戏运行时真正加载的数据。
- 禁止资源缺失、引用不完整、哈希不匹配仍打正式包。
- 禁止将密钥、签名私钥、长期 Token 写入仓库或包内。
- 禁止未注明来源/授权的外部美术、音频、字体和模型进入正式资产库。

## 9. 必须阻断发布的情况

以下任意一项失败，禁止合并或发布：Schema 错误、重复/非法 ID、缺失引用、资源缺失、非法文件类型、哈希/签名不匹配、地图关键区不可达、出生/资源配置不合法、技能未知操作符或超预算、内容目录跨平台不一致、模拟非预期回归、4V4/观战/回放必要测试失败、性能超过已批准预算。

## 10. 架构变更记录

任何改变本宪法固定决策的任务必须先增加 `docs/adr/NNNN-title.md`，至少描述：背景、决策、备选方案、影响模块、兼容性、迁移策略、测试与回滚策略。经项目负责人批准后才能实施，并同步更新本文件、蓝图和对应领域规范。
