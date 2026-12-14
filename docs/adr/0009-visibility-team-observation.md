# ADR-0009：权威可见性与 TeamObservation 边界

- 状态：已批准（项目负责人于 2026-12-14 批准 P1-A0 方向）
- 日期：2026-12-14
- 关联版本：技术设计蓝图 v1.4；`docs/gameplay/GAMEPLAY_SPEC.md`；`docs/gameplay/VISIBILITY_SPEC.md`

## 背景

当前网络快照只在 `WarfireSnapshotFilter` 内按 viewer 自己的实体和 `sight_cells` 做距离过滤；没有队伍共享、已探索记忆、地形遮挡，也不是单机主视图、AI、hit-test 和命令校验的共同边界。`SimpleAI` 仍直接读取完整 `WarfireWorldState`，因此如果只在客户端加黑幕，会出现：

- AI 全图透视；
- 已探索区域没有记忆；
- 隐身目标仍能被客户端点击、攻击或作为 AI 目标；
- 后续网络快照与单机视图各自解释可见性，产生返工。

本 ADR 固定 P1-A 的权威边界。它是“单机基础玩法优先、联网对战整体后置”路线下的领域决策，不扩大当前网络功能范围。

## 决策

### 1. 三层状态

```text
WorldTruth（canonical authoritative world）
    ↓ 只读派生
TeamObservation（按 team_id 合并的当前/已探索观察）
    ↓ 只读消费
Presentation / Minimap / HitTest / Command Validation / AI / SnapshotFilter
```

- `WorldTruth` 保留完整权威状态，不能为了迷雾删除、隐藏或改写实体。
- `VisibilityService` 属于 Simulation 领域，固定 Tick、确定性、无随机。
- 观察按 `team_id` 共享，不按单 player 私有权重分裂；己方与盟友实体始终可见。
- `TeamObservation` 是只读派生视图，至少包含当前可见格、已探索格、可见实体和已探索记忆实体。
- 所有消费方只读 `TeamObservation`；表现层不得重新解释 raw world 权限。
- `SnapshotFilter` 的可见性判定必须复用同一服务；A1 不新增网络协议字段。

### 2. MVP 视野范围

P1-A MVP 明确只实现：

- 基于实体 `sight_cells` 的距离视野；
- 队伍共享；
- 当前不可见但已探索的记忆；
- 己方/盟友实体始终可见。

`blocks_sight` 保留在地图规范和未来 Schema 设计中，但 **P1-A MVP 不参与计算**。在文档、Validator 和页面提示中不得声称地形遮挡已经生效；地形遮挡后置到独立任务。

### 3. 已探索记忆

- 地形：一旦探索即记住。
- 建筑：记住最后已知位置、类型和所属队伍；未观察时 HP、生产队列等实时状态不更新。
- 敌方单位：当前不可见时不显示、不参与 hit-test、不作为攻击目标，也不作为 AI 当前目标。
- 中立资源：位置和类型可作为地图静态信息；剩余量只保留最后观察值，不实时更新。
- 己方/盟友实体：始终可见。
- 观战与回放保留全图查看能力；玩家授权视角回放后置。

### 4. AI 与命令

- AI 不能直接读取未观察的敌方实体实时状态。
- A1 可以允许 AI 知道地图静态出生点/资源点位置，但不能知道未观察敌方实体的当前坐标、HP、队列、存活或科技状态。
- A2 增加 AI 侦察行为、最后已知位置移动和显式难度补偿配置。
- 攻击、攻击移动、集结点、维修、选择和 hit-test 等目标校验必须拒绝不可见目标；统一返回 `TARGET_NOT_VISIBLE`（具体命令可附带更细分原因，但不得泄露隐藏状态）。
- 不能通过客户端提示、坐标、实体 ID 或小地图标记泄露隐藏目标。

### 5. 确定性与回放

当前可见/已探索状态属于权威模拟的可复现观察结果。固定 Tick、固定命令序列和固定内容哈希下必须产生相同观察状态；回放/检查点测试必须记录或校验该状态。不能把浮点帧率、客户端渲染顺序或随机数注入可见性结果。

## 影响

- 模块：Simulation、WorldState、AI、BattleController、BattlefieldView、MinimapView、SnapshotFilter、Replay。
- 数据：使用已有 `sight_cells`；不新增地形遮挡字段依赖。
- 网络：保留既有快照/重连回归，不新增 Delta、弱网、4V4 或观战功能。
- 表现：主视图、小地图、选择与命令反馈必须使用 `TeamObservation`。

## 验证

- 可见性网格确定性、队伍共享、已探索保留。
- 未侦察敌方单位不出现在主视图、小地图、AI 目标和命令校验中。
- 已探索建筑/资源只显示最后已知状态。
- 己方/盟友始终可见。
- 16/24/32/48/64/96 逻辑格合成地图矩阵。
- 回放/检查点可复现；网络 Smoke 仅作防退化。
- Android/iOS 真机未探索、已探索、当前可见和小地图证据。

## 回滚策略

如果 P1-A 实现无法在固定 Tick 预算内完成，回退到只读 `TeamObservation` 的实现分支，不影响 canonical `WorldTruth`、现有网络快照格式、AI 权威规则和回放文件格式。不得通过恢复客户端全图显示或 AI 全图读取来“修复”性能问题。
