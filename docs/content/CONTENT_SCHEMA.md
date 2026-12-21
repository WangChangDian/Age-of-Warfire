# CONTENT_SCHEMA：通用内容数据模型与 ID 规范

> **M0 状态（2026-12-21，TRANSITIONAL / TARGET）：** 现有 `game/godot/schemas/v1/` 与旧 `core.base 0.2.1` 为 P1 过渡/Legacy 合同，不原地改动旧内容包。TARGET 新规则集/新内容包使用独立 Schema/版本与 [ID_NAMING](../烽火纪元美术与架构/audit/ID_NAMING.md) 的小写点分逻辑 ID；旧 `CIV_*`/`cNN_*` 仅迁移/审阅键，禁止全局字符串替换旧 0.2.1。未知字段/未知枚举/缺失引用必须拒绝，不得静默忽略或自动修复；具体新 Schema 字段细节为 UNSET。

**级别：MUST**
**目标：编辑器、客户端、Headless 服务端、观战与回放消费同一套类型化定义。**

## 1. 通用原则

- 内容定义采用 JSON 作为稳定交换格式；实现可将 JSON 导入为类型化 Godot Resource/内存对象，但不得出现另一套含义不同的定义。
- 所有对象均有稳定、命名空间化 `id`。ID 不使用中文名、文件名、数组序号或可变展示文本。
- 所有配置带 `schema_version` 或由 Pack Manifest 指定 Schema 版本。
- 未知必填字段、未知枚举、未知操作符和缺失引用必须报错；不得默默忽略。
- 字段单位明确并统一；所有数值范围集中在 Schema/Validator。
- 定义只描述内容，不嵌入任意脚本、表达式、动态方法名或外部数据访问。

## 2. ID 命名空间

| 类型 | ID 示例 |
|---|---|
| 文明 | `civ.egypt` |
| 地图 | `map.green_valley` |
| 生物群系 | `biome.temperate_grassland` |
| 地形 | `terrain.grass` |
| 单位 | `unit.egypt.villager` |
| 建筑 | `building.rome.barracks` |
| 科技 | `tech.egypt.example` |
| 科技树 | `technology_tree.core.warfire` |
| 技能 | `ability.mongol.mounted_mobility` |
| 效果 | `effect.common.attribute_multiply` |
| 资源 | `resource.wood` |
| 视觉资产 | `asset.vegetation.pine_tree_01` |
| 动画 | `animation.unit.archer.attack` |
| 特效 | `vfx.impact.arrow_hit` |
| 音频事件 | `audio_event.combat.arrow_hit` |

ID 统一格式为“类型前缀 + 一个或多个语义段”：`<type>.<name>` 或 `<type>.<namespace>.<name>` 均合法，例如 `map.green_valley`、`civ.china`、`unit.china.archer`。机器正则统一为 `^[a-z][a-z0-9_]*(\.[a-z0-9_][a-z0-9_]*)+$`；仅允许小写 ASCII 字母、数字、下划线和点，禁止空段。不得再使用旧的“必须恰好三段”表述。更改展示名称不改变 ID。删除后不得复用。

## 3. 通用字段

可按类型要求加入：`id`、`schema_version`、`content_version`、`name_key`、`description_key`、`tags`、`metadata`。`metadata` 不得承载运行规则，不得用来绕过 Schema。

## 4. 定义类型

### 4.1 CivilizationDefinition

最低字段：`id`、`name_key`、`description_key`、`starting_profile_id`、`unit_roster`、`building_roster`、`technology_tree_id`、`passive_ability_ids`、`presentation_profile_id`。

### 4.2 UnitDefinition

最低字段：`id`、`tags`、`cost`、`hp`、`attributes`、`attack_profile_id`、`movement_profile_id`、`visual_profile_id`。攻击、移动、视野、碰撞和表现引用使用注册表 ID，不允许字符串脚本。

### 4.3 BuildingDefinition

最低字段：`id`、`tags`、`cost`、`footprint`、`hp`、`construction_time_ticks`、`production_profile_id`（如适用）、`technology_profile_id`（如适用）、`visual_profile_id`。防御建筑可配置 `attack_profile_id`；住房等人口建筑通过 `population_bonus` 增加人口上限。

### 4.4 TechnologyDefinition

最低字段：`id`、`cost`、`research_time_ticks`、`prerequisite_ids`、`effects` 和可选本地化/表现字段。

`age_id` 为必填字段，表示科技属于哪个时代；Validator 必须检查该 Age 存在，并拒绝时代不匹配的科技树引用。

### 4.5 TechnologyTreeDefinition

最低字段：`id`、`root_node_ids`、`nodes`；每个节点必须包含 `id`、`age_id`、`technology_ids`、`required_technology_ids`、`required_building_ids`、`next_node_ids`。

MVP 每个树恰好一个根节点且每个时代一个节点。Validator 必须拒绝重复节点/Age、未知 Age/Technology/Building、科技与节点时代不匹配、多个父节点、不可达节点、前置科技不属于更早时代、Age 前置不一致和有环图。Civilization 的 `technology_tree_id` 必须引用已注册科技树；Age 和 Technology 定义必须被至少一个树节点覆盖。

### 4.6 AbilityDefinition

最低字段：`id`、`trigger`、`conditions`、`target_selector`、`effects`；主动技能按类型要求 `cooldown_ticks`、`cast_range`、`duration_ticks`、`resource_cost` 等。

### 4.7 EffectDefinition

最低字段：`id`、`operation`、`target_selector`、`parameters`、`stacking_policy`。`operation` 必须由核心代码显式注册，参数通过对应 Schema 验证。

### 4.8 AssetDefinition / VisualProfile

至少记录资源 ID、源文件相对路径、资源类型、视觉锚点、帧/动画引用、可用缩放档、逻辑碰撞/占地引用（如适用）、渲染层和授权元数据。

### 4.9 MapDefinition

遵循 `docs/maps/MAP_DATA_SPEC.md`，不得在地图编辑器中发明私有字段。

### 4.10 Profile Definitions

- `MovementProfile`：移动速度量化单位、占格策略、重寻路与卡住阈值。
- `FormationProfile`：目标槽位布局、间距、稳定实体 ID 分配和非法槽位回退半径。
- `BalanceProfile`：比赛时限、军事单位价值和其他可审计的平衡裁决参数。
- `AttackProfile`：射程、冷却、基础伤害、可攻击标签，以及 `bonus_damage_vs_tags` 的声明式克制加成。
- `GatherProfile`：可采资源、每 Tick 采集量、携带容量与交互距离。
- `ProductionProfile`：建筑队列长度，以及每个单位的训练时间和人口成本。
- `RepairProfile`：每 Tick 修复量、维修资源类型、资源消耗与交互距离。
- `AIProfile`：难度枚举、决策间隔、目标农民数、经济单位/人口建筑 ID、资源优先级、军事生产队列上限、最低人口建筑数、最低防御单位数、是否优先时代推进、是否优先新时代单位、首次进攻 Tick、进攻重试间隔和侦察重试间隔；AI 行为参数不得散落在 BattleController/Simulation 代码。

新增 Profile 字段必须同时更新机器 Schema、模板、运行时 Registry、构建期 Validator 和回归测试。

## 5. 数值单位规范

| 类别 | 统一单位 |
|---|---|
| 网格坐标 | 整数 cell |
| 时间 | 权威规则使用 Tick；显示层可换算秒 |
| 生命/伤害/资源 | 整数最小单位 |
| 距离 | 明确使用 cell 或 world units；字段名必须带 `_cells` / `_world` |
| 移动速度 | 采用固定量化单位或整数路径成本，由 `MovementProfile` 明确 |
| 倍率 | 乘数格式，例如 `1.15` 表示 +15%，不得混用百分数 15 |
| 概率 | 明确 `basis_points` 或固定范围，禁止有的字段用 0.15、有的用 15 |
| 冷却/持续时间 | `*_ticks` |
| 资源成本 | 整数，不用浮点货币值 |

任何单位定义改动必须影响分析旧资产，并更新 Schema、Validator、模板和回归测试。

## 6. 技能声明式规则

规则流程：`Game Event -> Trigger Match -> Condition Evaluator -> Target Selector -> Effect Executor -> Simulation State Change`。

首版 Trigger、Condition、Effect 白名单继续遵循总蓝图附录 A.6。新增操作符必须通过 L3 扩展评审。禁止 `eval`、反射方法名、任意脚本字符串、读取时钟/设备/网络数据和全局随机数。

## 7. Target Selector 枚举统一

`AbilityDefinition.target_selector.scope` 首版统一使用以下枚举：`SELF`、`OWNER_UNITS`、`OWNER_BUILDINGS`、`TARGET_UNIT`、`TARGET_UNITS`、`TARGET_BUILDINGS`、`AREA_AROUND_TARGET`。不得使用 `OWNER_UNIT` 等旧的单数拼写。条件节点中的 `subject`（如 `owner_unit`）是条件求值主体，不是 Target Selector scope，不要混用。

所有正式 `.schema.json` 位于 `game/godot/schemas/v1/`，文档模板必须通过对应 Draft 2020-12 Schema。文档中的字段表不能替代机器 Schema；修改字段必须同步更新 Schema、模板、Validator 和测试。

## 8. 示例引用

```json
{
  "id": "unit.china.archer",
  "tags": ["tag.ranged", "tag.infantry"],
  "cost": {"resource.food": 50, "resource.wood": 25},
  "hp": 80,
  "attributes": {"attack": 12, "armor": 0, "sight_cells": 6},
  "attack_profile_id": "attack.bow.basic",
  "movement_profile_id": "movement.infantry.standard",
  "visual_profile_id": "visual.unit.china.archer"
}
```

以上为格式示意，具体字段必须与仓库 JSON Schema 同步。
