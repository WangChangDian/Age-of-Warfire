# REGRESSION_TESTS：固定场景、确定性与跨版本回归

> **M0 状态（2026-12-21，TRANSITIONAL / TARGET）：** 本文保留 P1/旧 0.2.1 的固定场景、确定性与兼容回归（20 Tick/s、旧地图/4V4 等标 LEGACY/TRANSITIONAL）。TARGET 使用 30 Tick/s 初始测试基线、3V3/600 总人口/800 实体压力档与 15 Hz 增量快照初始基线，须在 P1 后 Java 迁移专项验证；自动仿真仅作 Simulation Test Harness，不建设文明/3V3 阵容胜率或强度统计（ADR-0015/0016/0023）。新地图/新规则细则见 [UNSET 台账](../烽火纪元美术与架构/audit/UNSET_REGISTER.md)。

**级别：MUST**
本文件保留长期有效的测试与兼容性要求；当前安装/验收状态见 [STATUS.md](../STATUS.md)，任务默认测试范围与分级见 [QUALITY_GATES.md](QUALITY_GATES.md)。

## 1. 固定基准资产（目标夹具）

计划在仓库建立版本化 `tests/fixtures/`，逐步包含以下固定基准夹具；当前部分测试仍使用脚本内建夹具，不能把目标夹具写成已全部落盘：

- `map.test_open_field`：无遮挡开放地形，用于移动/队形/寻路基线。
- `map.test_forest_corridor`：森林、窄路、树木遮挡和阻挡边界。
- `map.test_river_crossing`：河流、浅滩、桥梁、不可通行水域。
- `map.legacy_test_resource_balance`：旧地图出生点/资源点/公平性诊断夹具（LEGACY；TARGET 不强制公平评分/镜像/对称/等资源拒绝）。
- `civ.test_dummy`：最小测试文明，证明新增文明无需改核心代码。
- 固定单位/建筑/技能基准 Definition 和标准命令序列。

测试夹具不可直接用于正式内容；如需升级，记录 fixture version 和变更原因。夹具迁移不得悄悄降低现有测试覆盖。

## 2. 模拟确定性

同一 `simulation_version`、同一内容/规则哈希、同一 `rng_seed`、同一命令序列和相同权威边界下，应得到相同的关键状态哈希。P1 过渡/LEGACY 权威基础固定为 20 Tick/s（TARGET 30 Tick/s 为初始测试基线，最终压测另行批准）；权威位置使用 `1/1024 cell` 整数量化（`Q_PER_CELL = 1024`）。测试包含：

- 相同输入重复执行多次；
- 不同内容包加载顺序；
- 不同客户端帧率但相同 Server Tick；
- 命令重复、乱序和边界 Tick；
- 随机效果受控 Seed；
- 规则触发顺序、叠加策略和触发预算。

跨平台浮点计算若不能保证位级一致，应明确可复现边界，并对权威状态使用整数/定点/量化规则。不得把未定义的浮点差异隐藏在“允许误差”中。

### 2.1 权威状态 Hash 与回放一致性

- 检查点保存 Tick、标签和规范化 `state_hash`。**当前自动检查点**覆盖 `match_start`、`age_researched:*`、`building_completed:*`、`main_base_destroyed`、`match_end`，并在 Tick 末统一写入。
- 单位死亡检查点、固定 Tick 间隔检查点和按 `SimulationTestProfile` 扩展的检查点清单属于后续目标；在实现前不得写成已覆盖。
- 每个检查点对规范化 `WorldState` 计算 SHA-256：实体按稳定 ID 排序；字段顺序固定；排除表现节点、客户端插值、音效、粒子和本地 UI 状态。
- 原始比赛与回放在相同 `simulation_version`、内容哈希、Seed 和接受命令序列下，必须在相同 Tick 的检查点 Hash 一致。
- 若 Hash 不一致，测试报告必须输出首次分歧 Tick、实体 ID、字段路径和原始/重放值；不得只报告最终失败。
- 不能证明跨平台位级一致的浮点字段不得进入权威规则。伤害、生命、资源、Tick 和路径成本使用整数。
- 所有受控随机数由 Match Seed 派生的随机流产生；不同领域/实体可使用确定性派生子流，避免新增一个随机调用改变无关系统结果。
- 事件执行顺序必须显式排序：Tick、Simulation Phase、命令/事件序号、稳定实体 ID。不能依赖 Dictionary/HashMap/场景树遍历顺序。
- 系统时间、客户端本地时间、渲染 FPS、物理帧 delta、设备信息和网络到达时刻不得直接决定权威状态。

## 3. 地图回归

- 逻辑网格与屏幕投影的正反变换测试。
- 出生点位置、队伍席位和地图边界。
- 阻挡、对角角点穿越、桥梁/浅滩通行成本。
- 资源采集站位可达、建筑占地可放置。
- 森林/装饰固定 Seed 重现和排除区。
- 地图镜像/资源平衡（声明为对称时）。
- 客户端、Headless、观战和回放对相同 Map Hash 的解析一致。
- 新增 MapDefinition 字段必须归入封闭哈希分类；未分类字段 fail-closed，不得静默跳过。

### 3.1 多单位移动回归

固定移动夹具必须覆盖：开放地形、窄通道、两单位相向、多个单位同目标、编队抵达、动态阻挡新增/移除、可破坏树木、单位死亡释放占位、建筑完成占位、无路可达和卡住重寻路。

同一输入必须使用稳定的目标位置分配和更新顺序；多单位不得因容器遍历顺序不同而获得不同的格位。路径预览只属于客户端表现，服务端 PathService 的结果才是权威结果。

## 4. 内容插件门禁

新增 `civ.test_dummy` 只能新增内容包和资源，不允许修改核心 Simulation/Domain/Content Loader/Registry/Validator 实现、Backend 专属逻辑或数据库结构。必须证明它能被扫描、校验、注册、选用、生成实体、完成单机/服务端比赛、观战和回放；移除后既有文明仍正常。

### 4.1 科技树与时代前置

- `TechnologyTreeDefinition` 必须单根、每个 Age 一个节点、每个节点最多一个父节点且从根可达；重复节点、未知引用、科技时代不匹配、前置倒置和有环图必须失败。
- 每个 Technology 必须被至少一个树节点引用，每个 Age 必须被至少一个树节点覆盖；Civilization 的 `technology_tree_id` 必须存在。
- 时代升级必须同时校验节点声明的已完成科技和已完成建筑；缺任一项返回稳定的 `RESEARCH_PREREQUISITE_MISSING`，不得只靠 UI 禁用。
- 只存在于 Registry、但不在当前文明科技树中的 Technology 必须返回 `RESEARCH_NOT_IN_TREE`。
- `BattleController`、SimpleAI 和 Simulation 不得硬编码具体 Age/Technology ID；研究按钮、时代成本/名称、AI 科技/升时代/兵种选择和时代解锁必须来自 Definition/Registry。
- 四时代链路必须覆盖 `age.1 -> age.2 -> age.3 -> age.4` 的完整升级顺序、各时代科技、马厩/攻城工坊建造、重装骑兵/攻城槌训练和 AI 生产建筑选择；缺少前置科技或建筑时不得升级。固定 Seed、内容 `0.2.1`、crossroads 1v1 测试验证双方达到 `age.4`、关键权威事件、无研究死锁、回放最终 Hash 一致和旧 `0.2.0` Catalog Hash 拒绝。
- 建造菜单必须按当前 Age 的 `unlock_building_ids` 生成；生产菜单必须按建筑的 `production_profile_id` 生成；新增建筑/单位不得只出现在数据中而无法被 UI/AI 消费。
- 测试覆盖可升级/不可升级、科技树外研究、AI 侦察后的完整对局、固定 Seed 结果 Hash 和 iOS/Android UI 文案。

## 5. 可见性与目标授权测试

P1-A1 固定测试集至少覆盖：

- `sight_cells` 距离视野和队伍共享的确定性；
- 当前可见 / 已探索 / 未知三态；
- 当前不可见敌方单位不进入主视图、小地图、hit-test、AI 当前目标和攻击/攻击移动命令；
- 己方/盟友实体始终可见；
- 敌方建筑与中立资源只保留最后已知观察值；
- 可见性状态在相同 Tick/命令序列下可复现并进入回放检查点；
- 16/24/32/48/64/96 逻辑格合成地图的网格、内存和每 Tick 更新预算；
- `SnapshotFilter` 复用相同可见性判定，不新增网络协议字段；`run_visibility_tests.gd` 用临时 `WarfireMapState` 覆盖 16/24/32/48/64/96 逻辑格，不得修改 canonical 地图。

## 6. 战斗与网络测试

固定测试集：移动、攻击、攻击移动、射程、冷却、护甲、治疗、控制状态、死亡/移除、建筑生产、资源消耗、科技效果、技能触发、权限验证、迷雾过滤、重连和回放 Seek。网络测试覆盖延迟、丢包、乱序、重复命令和协议版本不匹配。

P1-C 交互测试还必须覆盖：单选单位的生命/角色/攻甲视野/命令、目标当前可见与最后已知状态、已探索建筑隐藏实时 HP/队列、建造/研究动作的可见性门禁、混合选择的攻击移动可用性、编队召回后的当前观察校验、小屏动作栏“更多”入口和滚动位置保持；Debug QA 额外覆盖四时代建造/生产/升时代按钮、剑士攻击、受损建筑维修 HP 前后对比和双指缩放锚点（真机 raw touch 需人工或真实注入证据）。

联机/后端完整规范见 [NETWORK_AND_BACKEND.md](NETWORK_AND_BACKEND.md)。

## 7. 回放测试与当前兼容限制

- 本地对局结束自动写入 `user://local_match_replay.json`；回放录制固定 Header、Content Hash、Content Version、Seed、命令日志和自动检查点。
- 加载时校验 `simulation_version`、内容 Catalog Hash、Header 内容版本、地图和玩家 Roster；不匹配时拒绝并提示 `re-record required`，禁止静默迁移。当前没有旧版兼容运行时；跨 `simulation_version` 的兼容运行时属于后续目标，必须显式登记后才可启用。旧 `0.2.0` Catalog Hash 回放已被拒绝，不能静默按最新内容播放。
- `Replay.tscn` 当前提供播放/暂停、1×/2×/4×、进度条 Seek、时间/Tick 显示、战场与小地图重绘和返回 Battle；自动 QA 已验证播放/倍速/Seek，真实手指触控仍待人工确认。
- `seek_to_tick()` 当前从 Tick 0 重建到目标 Tick，并使用记录的命令和检查点 Hash 验证；**尚无 Keyframe 快照缓存或索引**，大回放 Seek 成本后续优化，不改变当前权威重放语义。
- 远程 Match 结束回调已登记回放元数据（当前 `SERVER_LOCAL`、`downloadAvailable=false`），但文件仍在 Server 本机，未上传 OSS，也未提供按 Match ID 下载；观战仅完成 Headless 60 秒延迟流，观战 UI、OSS/CDN 分发、带宽预算和真机观战尚未实现。
- 自动检查点目前覆盖 `match_start`、`age_researched:*`、`building_completed:*`、`main_base_destroyed`、`match_end`；不包含单位死亡或固定 Tick 间隔检查点，不得在文档或报告中写成已覆盖。

## 8. 回放分歧定位

回放校验除最终结果外，必须校验关键检查点 Hash。当前可以从前一权威起点/检查点执行至目标 Tick，定位首次分歧 Tick；Keyframe 快照加速与索引是后续目标，未实现前不得描述为已有能力。跨 `simulation_version` 的旧回放只允许使用明确登记并验证过的兼容运行时/兼容规则；禁止静默使用最新内容。

## 9. 结果管理

测试结果按 Git Commit、Game Build、Simulation Version、Content Catalog Hash 和 Fixture Version 保存。失败样例可导出复现包，不包含用户 Token、隐私或线上密钥。日志只保留精简结果、失败摘要和证据路径，不把完整流水复制到仓库。

## 10. 证据口径与 P1-D 门槛

- 自动场景、引擎内双触点、CoreDevice HID、ADB 注入与真实手指/硬件证据必须分别标记，不能互相替代。每个设备证据包含构建版本/包哈希、设备与 OS、结果 JSON、截图、失败摘要和未验证项。
- Release QA 入口（QA flag、环境变量、文件桥）必须受 `OS.is_debug_build()` 门禁约束，并做负向验证；Development 签名的 Release 配置 QA 包不等于正式 Distribution 包。
- P1-D 保留固定输入、四时代闭环、模拟/寻路性能门槛、12000/18000 Tick 时限与“不能通过降低 Tick/FPS、关闭迷雾或改阈值换取绿灯”的原则。`ai.normal` 为标准四时代主线，`ai.easy`/`ai.hard` 为已冻结的早期决战档位。
- 高风险、跨模块、协议/权威模拟/构建签名/内容版本/发布候选按 [QUALITY_GATES.md](QUALITY_GATES.md) 升级到完整链路门禁；普通任务使用针对性测试包，不默认执行 `tools/ci.sh --full`。
