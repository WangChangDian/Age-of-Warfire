# AGE_PROGRESSION_SPEC：四时代推进契约

> **M0 状态（2026-12-21，P1 / LEGACY）：** 本文四时代研究契约与 `core.base 0.2.1` 数值作为 P1 过渡/Legacy 冻结保留，不原地改写（ADR-0012）。TARGET 新规则集/内容包独立版本，食物/黄金双资源、农田永久停用、3V3/600 总人口设计基线及新地图规则见 ADR-0016/0017/0018/0020/0022；旧木材成本与旧时代/科技数值不得自动换算或混入新版正式配置。


**级别：MUST（原型基线）**
**适用：标准发展战、单机 AI、后续权威网络与回放**
**关联：`GAMEPLAY_SPEC.md`、`CONTENT_SCHEMA.md`、ADR-0010、`TechnologyTreeDefinition`**

## 1. 目标与边界

- `age.1`、`age.2`、`age.3`、`age.4` 是稳定内容 ID；展示名称和描述只能来自本地化键。
- 首发玩法保留四个时代；2026-12-16 P1 三档矩阵冻结决定确认：0.2.1 四时代数据、科技门槛、解锁语义与三档 AI 节奏作为当前 P1 基线冻结（不改数值）；后续调整须另立变更记录并给出固定 Seed 证据。
- AgeDefinition 负责资源成本、研究 Tick、时代顺序和可解锁内容清单；TechnologyTreeDefinition 负责时代节点、当前时代科技、进入下一时代所需科技/建筑和图边。
- 任何 Age/Technology ID、时代成本、解锁单位/建筑和研究项必须来自 Definition/Registry，不得在 Simulation、BattleController、SimpleAI 或协议代码中写死。
- 本契约不新增文明专属分支、任意脚本、运行时表达式或 PCK 热加载。

## 2. 原型内容矩阵

| Age | 前置 Age | 升级成本 | 升级 Tick | 解锁单位 | 解锁建筑 | 本时代科技 |
|---|---|---|---:|---|---|---|
| `age.1` | 无 | `{}` | 1 | `unit.core.villager`、`unit.core.swordsman`、`unit.core.archer` | `building.core.main_base`、`building.core.house`、`building.core.barracks`、`building.core.tower` | `tech.core.improved_tools` |
| `age.2` | `age.1` | 食物 200、黄金 100 | 600 | `unit.core.spearman`、`unit.core.light_cavalry` | 无新增 | `tech.core.drill` |
| `age.3` | `age.2` | 食物 350、木材 150、黄金 150 | 900 | `unit.core.heavy_cavalry` | `building.core.stable` | `tech.core.heavy_armor` |
| `age.4` | `age.3` | 食物 500、木材 250、黄金 300 | 1200 | `unit.core.siege_ram` | `building.core.siege_workshop` | `tech.core.siege_engineering` |

上述成本与 Tick 在 2026-12-16 P1 三档平衡冻结中保留为 0.2.1 原型平衡基线（未改数值）；后续平衡修订须另立变更记录并给出固定 Seed 对局证据。

原型比赛时限：`balance.1v1.prototype` 为 `12000` Tick（10 分钟），`balance.4v4.prototype` 为 `18000` Tick（15 分钟）。原因是四时代科技/升级顺序本身至少需要约 `4700` Tick，旧 3 分钟/5 分钟时限会使四时代在正常对局中不可达；该时限仍属于原型基线，后续平衡单独修订。

## 3. 科技树节点契约

| 节点 | Age | 进入节点所需已完成科技 | 进入节点所需已完成建筑 | 节点可研究科技 | 后续节点 |
|---|---|---|---|---|---|
| `technology_node.core.age1` | `age.1` | 无 | 无 | `tech.core.improved_tools` | `technology_node.core.age2` |
| `technology_node.core.age2` | `age.2` | `tech.core.improved_tools` | `building.core.barracks` | `tech.core.drill` | `technology_node.core.age3` |
| `technology_node.core.age3` | `age.3` | `tech.core.drill` | `building.core.barracks` | `tech.core.heavy_armor` | `technology_node.core.age4` |
| `technology_node.core.age4` | `age.4` | `tech.core.heavy_armor` | `building.core.stable` | `tech.core.siege_engineering` | 无 |

约束：

1. 树必须单根、每个 Age 一个节点、每个非根节点恰好一个父节点、从根可达且无环。
2. 节点引用的 Age、Technology、Building 必须存在；科技 `age_id` 必须与节点 Age 一致。
3. `required_technology_ids` 只能引用更早 Age 的科技；`required_building_ids` 必须由更早 Age 解锁或已在当前进展前可建造。
4. AgeDefinition 的 `unlock_*` 列表与树节点必须同步；Validator 必须拒绝悬空或不一致引用。
5. 时代升级成功后：
   - `player.age_id` 更新为目标 Age；
   - 解锁单位/建筑通过累计年龄清单生效；
   - 已完成科技永久保留；
   - 不自动赠送单位、建筑或资源；
   - 回放记录 `AGE_RESEARCHED` 事件和稳定 Age ID。

## 4. 科技语义

| Technology | Age | 前置科技 | 原型效果 | 作用边界 |
|---|---|---|---|---|
| `tech.core.improved_tools` | `age.1` | 无 | 农民 `gather_rate ×1.25` | 经济科技 |
| `tech.core.drill` | `age.2` | `tech.core.improved_tools` | 己方单位 `attack ×1.08` | 军事科技 |
| `tech.core.heavy_armor` | `age.3` | `tech.core.drill` | 己方单位 `armor +2` | 军事科技 |
| `tech.core.siege_engineering` | `age.4` | `tech.core.heavy_armor` | 己方单位 `attack ×1.15` | 顶级军事科技 |

科技必须在当前时代节点中可研究，且研究建筑必须具有 `tag.technology_research`。只有 Registry 中存在但不在当前文明树内的科技必须拒绝研究。

## 5. 新增生产内容

### 5.1 单位

- `unit.core.heavy_cavalry`：age.3 解锁，重装骑兵；高生命、高护甲、较高成本，仍属于 `tag.cavalry` 机动单位。
- `unit.core.siege_ram`：age.4 解锁，攻城单位；低机动、对建筑有专门加成，不替代普通步兵。

### 5.2 建筑

- `building.core.stable`：age.3 解锁，军事生产建筑，具有 `tag.production`、`tag.military` 和 `production_profile_id`，生产重装骑兵。
- `building.core.siege_workshop`：age.4 解锁，军事生产建筑，具有 `tag.production`、`tag.military` 和 `production_profile_id`，生产攻城槌。

建筑可建造性只看 Definition 的可建标签、Age 解锁、成本和放置校验，不在 UI 维护独立建筑白名单。

## 6. AI 策略契约

AI 不读取隐藏敌人状态；四时代策略只读 `TeamObservation`、当前 `PlayerState`、`TechnologyTreeDefinition` 和 Definition/Profile。

AI 策略参数由 `AIProfile` 提供：经济单位、人口建筑、资源优先级、军事生产队列上限、`minimum_population_buildings`、`minimum_defense_units`、`prioritize_age_progression`、`prefer_latest_age_units`、首次进攻 Tick 和重试间隔；时代、科技和生产建筑选择仍由 AgeDefinition/TechnologyTree/ProductionProfile 决定，不得写死具体 ID。

固定决策顺序：

1. 农民按 `resource_priority` 轮转采集；资源位置/类型可作为地图静态信息用于侦察，剩余量只读 `TeamObservation` 最后观察值，不读 canonical world 隐藏状态。资源耗尽可能触发对临近资源点的侦察移动。
2. 按人口上限与 `minimum_population_buildings` 补充人口建筑；建筑与生产命令选择空闲/非施工农民，不打断正在进行的关键施工。
3. 下一时代所需科技/建筑未完成时，优先补齐树中声明的条件；通过 `prioritize_age_progression` 为当前关键支出保留资源，避免被可选的扩军或采集中断。
4. 推进期保留 `minimum_defense_units` 级别的最低防御，不提交“只升时代不扩军”的默认策略；资金只在不挤占下一时代必需支出时用于防御生产。
5. 到达可用最高时代后，按当前累计 Age 解锁的军事生产建筑与 `ProductionProfile` 训练单位；`prefer_latest_age_units` 开启时优先当前/上一时代的新生产建筑与单位（重装骑兵、攻城槌）。
6. 标准 AI 首次决战受 `first_attack_tick` 延迟；时代优先模式下，未完成时代/关键生产目标前不发动决定性进攻，但仍保持防御。
7. AI 事件只记录稳定 ID、Tick 和决策类型，不记录本机路径或不可复现状态。

## 7. UI 与客户端契约

- 建造菜单由当前 Age 的 `unlock_building_ids` 生成，过滤 `tag.main_base` 和不可建定义；显示名称、成本和禁用原因来自 Definition/本地化。
- 生产菜单由选中建筑的 `production_profile_id` 生成；未解锁单位显示为禁用，不通过客户端数组序号猜测。
- 科技/时代按钮由当前文明树生成；研究进行中、前置未满足、资源不足和时代顺序错误必须使用稳定 reason code。
- 客户端只提交 `RESEARCH_TECH`、`BUILD`、`TRAIN_UNIT` 等意图；最终权威结果仍由 Simulation/Server 决定。

## 8. 版本、回放与迁移

- 四时代数据骨架改变内容 Catalog Hash；旧内容包必须拒绝启动，不得静默混用。
- 权威时代前置或研究规则变更时必须升级 `simulation_version`；旧回放按版本门禁拒绝，需重新录制。
- `age.3`/`age.4` 新增内容不得改变既有 Age/Technology ID 的含义；删除或复用 ID 必须先走 ADR 和迁移流程。

## 9. 本轮不做

- 最终平衡数值、正式美术、音频、VFX 和文明专属单位。
- 四时代完整战役、匹配、赛事规则或商业化。
- 不启用线上下载文明包、任意规则脚本或 PCK 热加载。
- 不在本轮以性能或真机结果作为四时代契约的前置条件；这些验证在契约和内容骨架完成后统一执行。

## 10. 契约完成条件

- Age 1–4、四个时代科技、重装骑兵、攻城槌、马厩和攻城工坊都有稳定 ID、Definition、Profile、本地化键和内容引用。
- 科技树、Civilization roster、Age unlock 列表、ProductionProfile 和 BalanceProfile 同步，不出现悬空引用或时代归属冲突。
- BattleController 建造/研究/时代按钮与 SimpleAI 经济/科技/生产/升时代决策均读取 Definition/Registry/AIProfile，不保留四时代专属 ID 分支。
- 内容包版本、Catalog Hash、Runtime Launch Config、字体子集和 PROJECT_LOG 同步更新。
- 测试清单已冻结并记录在 `docs/testing/REGRESSION_TESTS.md`、`docs/testing/QUALITY_GATES.md` 和 `docs/testing/PERFORMANCE_BUDGET.md`；当前执行结果与待办见 `docs/STATUS.md`，历史验收汇总见 `docs/archive/INDEX.md`。
