# VISIBILITY_SPEC：P1-A 权威可见性契约

> **M0 状态（2026-12-21，TRANSITIONAL / TARGET）：** 本文保留 P1 当前距离视野与 TeamObservation 的已实现/回归契约（ADR-0009 继续有效）。TARGET 新版地图的森林/灌木隐蔽规则由 [ADR-0020](../adr/0020-planar-map-and-v2-map-baseline.md) 与 [C v1.2](../烽火纪元美术与架构/03_地图与地形系统详细设计方案_v1.2.md) 补充：己方/队友所属色轮廓、敌方未发现不可见、灌木内禁远程、攻击暴露、权威模拟判定、不得向无权客户端下发可识别数据；森林内远程、发现/暴露/重叠等细则为 UNSET。旧 4V4/20 Tick 测试为 Legacy/过渡，目标 3V3/30 Tick 专项见 ADR-0015/0016。


**级别：MUST**
**版本：P1-A0 契约（2026-12-14）**
**适用：单机本地权威；同一接口供后续 SnapshotFilter 复用。网络功能不在本轮扩展范围。**

> 本文固定 P1-A0 的边界和 P1-A1/A2 的验收。实现必须服从 ADR-0009；如果本文与蓝图或 `GAMEPLAY_SPEC.md` 冲突，停止实现并先修订 ADR。

## 1. 七条不可回归约束

### 1. AI 与命令校验必须同批完成

P1-A1 必须同时交付：

- `VisibilityService`；
- `TeamObservation`；
- 主视图和小地图的观察视图；
- AI 不再直接读取未观察敌方实体；
- 选择、hit-test、攻击、攻击移动、集结点、维修等目标校验返回 `TARGET_NOT_VISIBLE`。

不能把 AI 可见性或目标授权留到 P1-A2。A1 允许 AI 使用地图静态出生点/资源点位置，但不得读取未观察敌方实体的当前坐标、HP、生产队列、存活和科技状态；A2 再增加侦察行为、最后已知位置和显式难度补偿。

### 2. MVP 只做距离视野

P1-A MVP 的边界是：

- 使用实体 Definition 的 `sight_cells`；
- 队伍共享当前可见格和已探索格；
- 不做 `blocks_sight` 地形遮挡；
- `blocks_sight` 作为后置字段，文档和 Validator 不得声称已生效。

后续如果加入地形遮挡，必须同步地图数据、Schema、Validator、可见性测试、性能预算和回放 Hash。

### 3. TeamObservation 只读，canonical world 不变

- `WorldTruth` 完整保留实体、位置、HP、队列和事件。
- `VisibilityService` 只读 `WorldTruth`，生成派生 `TeamObservation`。
- 不允许 `entities.erase`、复制后伪造、在展示层修改权威实体来实现迷雾。
- 主视图、小地图、hit-test、命令校验、AI 和 `SnapshotFilter` 统一读取观察视图。
- 当前 `BattlefieldView._hit_test` 不得继续直接遍历 canonical world 并命中隐藏敌人。

### 4. 已探索记忆语义冻结

| 对象 | 当前可见 | 已探索但不可见 | 未探索 |
|---|---|---|---|
| 地形 | 正常显示 | 显示已探索地形 | 黑色迷雾 |
| 己方/盟友实体 | 正常显示 | 始终显示 | 始终显示 |
| 敌方建筑 | 当前状态 | 最后已知位置/类型/所有者；不更新 HP/队列 | 不显示 |
| 敌方单位 | 正常显示 | 不显示、不命中、不可选、不可攻击 | 不显示 |
| 中立资源 | 当前状态 | 地图位置/类型；剩余量保持最后观察值 | 不显示 |

观战和回放保留全图视角；玩家授权视角回放后置。

### 5. 科技树必须去悬空、去硬编码

这不是 A1 的实现范围，已在 P1-B0 采用最小 `TechnologyTreeDefinition` 解决：

- `civ.warfire` 的 `technology_tree.core.warfire` 已由 Schema、模板、Registry、Validator 和内容文件实现，不再悬空。
- 树节点显式关联 Age、可研究科技、进入该时代所需科技/建筑和后续节点；Validator 拒绝单树多根、重复/不可达节点、前置倒置和有环图。
- `BattleController`、`SimpleAI` 里的 `age.1`/`age.2`、`tech.core.improved_tools` 选择已清除；研究按钮、时代名称/成本、解锁和 AI 选择从 Definition/Registry 读取。
- `age.3`/`age.4`、四时代科技前沿和 AI 军事生产骨架已按 `AGE_PROGRESSION_SPEC.md` 写入内容包；统一测试按负责人要求延后。

### 6. CI 分层、地图尺寸只做合成回归

- 每次提交/PR：`tools/ci.sh` 快速门禁 + A1 定向可见性测试。
- 每个 Sprint 收口或发布候选：`tools/ci.sh --full`，包含 Maven、网络 Smoke、旧 4V4 LEGACY 回归（不作为新版门禁）、观战和 Backend Agent；TARGET 3V3/600/800 专项在迁移后接入。
- 网络 Smoke 只用于防退化，不阻塞单机小改动；不得把“多真机联网”作为当前里程碑。
- 地图尺寸使用 synthetic `WarfireMapState` 覆盖 `16/24/32/48/64/96` 逻辑格，验证可见性网格、内存和每 Tick 更新；测试只构造临时 World/Player/Entity fixture，不修改 canonical 地图。
- 文档只能写“这些合成尺寸通过单元/性能测试”，不能写“所有地图尺寸已游戏验收”。

### 7. iOS spike 提前但不阻塞 P1

> **2026-12-15 更新（ADR-0013）：** 原计划在 P1-A2 后执行的 uni-app x iOS 宿主 spike 已取消。客户端改为 Godot 完整 App；大厅、暂停/恢复、返回大厅和生命周期均由 Godot 场景直接负责，当前不再建设 UTS/Engine-resident 宿主。

## 2. 阶段拆分

### P1-A0：契约与边界

- 本规范；
- ADR-0009；
- `GAMEPLAY_SPEC.md`、`MAP_DATA_SPEC.md`、`QUALITY_GATES.md`、`PROJECT_LOG.md` 同步；
- 不写运行时可见性代码。

### P1-A1：权威观察服务与入口收敛

1. 新建 `VisibilityService` 和 `TeamObservation`。
2. 按 `team_id` 计算当前可见格、已探索格、可见实体和记忆实体。
3. 主视图、小地图、hit-test、命令校验和 AI 改为只读观察视图。
4. A1 的 AI 不读取未观察敌方实体实时状态；允许静态地图出生/资源位置。
5. `SnapshotFilter` 复用同一可见性判定，但不新增网络协议字段。
6. 增加确定性、队伍共享、内存、隐藏实体不泄露、目标拒绝和回放 Hash 测试。

### P1-A2：AI 侦察与设备证据

1. AI 侦察、最后已知位置和显式难度补偿配置。
2. 未侦察/已探索/当前可见的主视图和小地图真机截图。
3. Android 120 FPS / 20 Tick 和 iPhone 帧率/Tick 回归。
4. `tools/ci.sh --full`、有限地图尺寸性能测试和证据归档。

## 3. 验收标准

```text
1. 未侦察敌方单位不会出现在主视图、小地图、AI 当前目标或客户端命令校验中；
2. 己方和盟友单位/建筑始终可见；
3. 已探索区域保留地形、建筑和资源的最后已知状态；
4. AI 对局能在不读取未观察敌方实时状态的前提下侦察、交战并结束；
5. 16/24/32/48/64/96 合成地图的可见性网格、内存和更新预算通过；
6. Android + iPhone 真机截图齐全；
7. tools/ci.sh --full 通过，网络 Smoke 仅作防退化；
8. 未新增 blocks_sight 假通过、未新增 age/tech 硬编码；
9. 固定 Tick/命令序列的当前可见与已探索状态可复现并进入回放检查。
```

## 4. 禁止事项

- 禁止只在客户端盖黑遮罩而保留全图 AI/命令能力。
- 禁止删除 canonical world 实体实现迷雾。
- 禁止在未侦察时泄露敌方坐标、HP、队列、存活、科技或小地图标记。
- 禁止把距离视野宣称为地形遮挡视野。
- 禁止为了通过性能测试降低固定 Tick、篡改权威状态或恢复 AI 全图读取。
- 禁止在 age.3/age.4 内容任务中继续写 `if age == ...` 或硬编码科技 ID。

## 5. 证据要求

- `docs/PROJECT_LOG.md`：A0 决策、后续每阶段的实现/测试/风险。
- `docs/ENVIRONMENT.md`：设备、构建、帧率、Tick 和证据目录。
- `docs/STATUS.md`：当前未完成项和真机限制；`docs/testing/REGRESSION_TESTS.md`：长期可见性与回归要求；`docs/archive/INDEX.md`：历史验收记录入口。
- `game/godot/tests/run_visibility_tests.gd`（P1-A1 新）：可见性网格、队伍、记忆、裁剪、预算。
- `game/godot/tests/run_battle_integration_tests.gd`：主视图/小地图/hit-test/命令回归。
- `game/godot/tests/run_network_snapshot_tests.gd`：复用观察判定，保持既有网络回归不退化。
