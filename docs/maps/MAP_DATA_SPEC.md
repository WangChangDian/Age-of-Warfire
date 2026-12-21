# MAP_DATA_SPEC：地图逻辑与表现数据规范

> **M0 状态（2026-12-21，TRANSITIONAL / LEGACY）：** 本文保留为现有 P1 两张旧地图与旧 Schema/验证器的工程合同（旧 48×48、64×64、旧资源/生成点/公平规则为 LEGACY）；不原地改造旧地图/旧 Schema。TARGET 新版地图基线为 [C v1.2](../烽火纪元美术与架构/03_地图与地形系统详细设计方案_v1.2.md) 与 [ADR-0020](../adr/0020-planar-map-and-v2-map-baseline.md)/[ADR-0021](../adr/0021-offline-map-editor-and-validation.md)：平面、六档正方形尺寸、统一倍率/通行、双资源生态、新版 Schema/内容包；旧地图迁移需工具与报告。当前事实以 [STATUS.md](../STATUS.md) 为准，未定项见 [UNSET 台账](../烽火纪元美术与架构/audit/UNSET_REGISTER.md)。

**级别：MUST**
**关联规范：ART_DIRECTION、MAP_ART_GUIDELINES、CONTENT_PACK_SPEC、CONTENT_SCHEMA、CONTENT_VALIDATION。**

## 1. 设计目标

地图是一个可版本化、可校验、可复现的内容资产。地图数据必须独立描述地形视觉、逻辑通行、阻挡、资源、出生区、建筑放置、装饰、环境和寻路成本。地图画面不能作为唯一真相来源。必须分离并计算三个哈希：`logical_map_hash` 覆盖影响比赛规则的数据；`presentation_hash` 覆盖纯视觉资源/表现配置；`map_root_hash` 覆盖整张地图包的所有正式内容文件。比赛 Header 锁定三个哈希；P1 过渡由 Headless Simulation、TARGET 由 Java Simulation Core 只读取逻辑数据，二者共享逻辑/表现/根哈希契约（ADR-0020）。

## 2. 投影与坐标约定

### 2.1 逻辑坐标

- 逻辑网格：整数坐标 `(cell_x, cell_y)`，原点和边界明确。
- 地图 ID、资源 ID、出生点 ID 和装饰实例 ID 稳定且唯一。
- 寻路、碰撞、资源、出生点、建筑占地、视野和地图公平性都使用逻辑坐标/逻辑区域。
- 地图编辑器中的屏幕坐标只能用于交互输入；保存前必须转换为逻辑坐标。

### 2.2 视觉投影

令 `W` 为一个网格单元的世界宽度，`H` 为一个网格单元的世界高度，基线 `W:H=2:1`。推荐初始 `W=128`、`H=64` world units，最终由视觉垂直切片冻结。`origin` 是投影后的世界坐标偏移 `[origin_x, origin_y]`，采用数值型二元组；它不是逻辑 cell 坐标。

```text
screen_x = origin_x + (cell_x - cell_y) * W / 2
screen_y = origin_y + (cell_x + cell_y) * H / 2
```

逆变换：

```text
u = (screen_x - origin_x) / (W / 2)
v = (screen_y - origin_y) / (H / 2)
cell_x = round((u + v) / 2)
cell_y = round((v - u) / 2)
```

实际实现必须由 `MapProjection` 统一完成，处理镜头缩放、相机偏移、Canvas Transform、对象高度和鼠标拾取；不得在地图编辑器、单位移动、建筑放置等模块复制公式。

## 3. 地图根定义

`MapDefinition` 至少包含：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string ID | 例如 `map.green_valley` |
| `schema_version` | integer | 地图数据 Schema 版本 |
| `content_version` | semver | 地图内容版本 |
| `name_key` | string | 本地化标题键 |
| `description_key` | string | 本地化描述键 |
| `projection` | object | 类型、格子宽高和世界坐标原点偏移 `[origin_x, origin_y]` |
| `size_cells` | `[w,h]` | 逻辑地图宽高 |
| `biome_id` | string ID | 主要生物群系/主题 |
| `decoration_seed` | integer | 自然装饰确定性随机种子 |
| `terrain_layers` | array | 地面与过渡层数据引用 |
| `navigation` | object | 阻挡、成本和寻路策略 |
| `building_zones` | array | 建筑可放置区/禁放区规则 |
| `player_spawns` | array | 玩家/队伍出生点 |
| `resource_nodes` | array | 资源出生点与初始数量 |
| `decorations` | array | 装饰实例或程序生成区域 |
| `environment_profile_id` | string ID | 天气、光照和环境表现配置 |
| `balance_profile_id` | string ID | 公平性与地图模式校验参数 |
| `metadata` | object | 作者、许可、标签、备注 |
| `logical_map_hash` | generated hash | 由逻辑地图数据规范化计算，不能手工填写 |
| `presentation_hash` | generated hash | 由表现资源/装饰/环境定义计算，不能手工填写 |
| `map_root_hash` | generated hash | 完整地图内容根哈希，不能手工填写 |

## 4. 图层结构

推荐逻辑层：

- `terrain_base`：基础地形类型与视觉 Tile 引用。
- `terrain_overlay`：地表覆盖、过渡、道路和浅水等。
- `blockers`：阻挡格、边界和动态阻挡初始化信息。
- `navigation_cost`：移动代价和特殊地形成本。
- `building_zones`：允许/禁止建筑的区域规则。
- `resource_nodes`（旧 0.2.1 LEGACY 可为木材/食物/黄金等；TARGET 仅食物/黄金，木石仅美术材质，不设经济节点）：节点类型、储量与交互定义。
- `player_spawns`：队伍和席位出生点。
- `decorations`：树木、岩石、草簇和纯表现装饰。
- `environment`：仅表现的环境 Profile。

可以按 Chunk 分块存储数据；Chunk 大小必须经实际地图规模和寻路测试验证。大地图不应把所有地表格子展开成超大 JSON 字符串；允许使用确定性压缩网格（二进制/Run-Length Encoding），但必须提供 Schema 版本、端序/编码说明和调试导出格式。

## 5. 表现与逻辑绑定规则

- `terrain_id` 用于逻辑地形；`visual_tile_id` 仅指定表现资源。
- `walkable`、`move_cost`、`buildable` 和 `blocks_sight` 显式存储或通过经过审核的地形定义引用，不允许从图片名称推断。P1-A MVP 只启用距离视野，`blocks_sight` 暂不参与运行时计算；不得在 Validator 或文档中声称地形遮挡已生效。
- 对象实例含 `asset_id`、`anchor_cell`、`offset_world`、`render_layer`、`sort_anchor`、`scale_variant` 和可选的 `visual_overrides`。
- 阻挡范围使用逻辑 cell 列表或 `collision_profile_id`；树冠、阴影、透明像素不自动产生阻挡。
- 资源节点必须配置 `resource_type_id`、初始数量、采集锚点/交互位置、重生策略（若适用）和可见规则。
- 玩家出生点必须使用稳定 `spawn_id`、`team_id`/`team_slot`、位置、朝向（如适用）和出生安全区域。
- 每队 `team_slot` 必须从 1 起连续；地图支持的最大 `slotsPerTeam` 不得超过双方共同连续的出生点数量。控制面 `game_map.max_slots_per_team` 必须与该值同步，房间创建和开局都必须校验，避免生成不存在的 `slotN`。

## 6. 导航基线

- 第一阶段采用整数网格 A* 原型 + 服务端占格/通行校验 + 局部避让；后续可引入 Flow Field。
- 网格邻接策略由地图/Simulation 统一配置；若启用对角邻居，必须防止穿越两个不可通行邻格形成的角点（no corner cutting）。
- 寻路成本使用整数定点值，避免浮点误差；例如直向 1000、斜向 1414 仅为常见起始尺度，实际规则统一由 `PathCostProfile` 定义。
- 客户端可以请求目标意图，不能上报路径并要求服务端照单全收。
- 地图生成/编辑的阻挡数据必须与服务端 PathService 使用同一份 Definition。

### 6.1 多单位通行与动态阻挡（v1.4）

- `PathService` 是权威寻路入口；Godot `AStarGrid2D` 可用于原型/工具预览，但其默认 tie-break、物理避障或渲染行为不得直接定义服务器规则。
- 单位移动使用 `MovementProfile` 指定占位策略、移动类别、局部避让策略、重新寻路阈值和可通行地形标签。
- 对同一目标的多单位命令，服务端按 `FormationProfile` 分配确定性目标槽位；槽位冲突时按稳定实体 ID/命令序号顺序分配最近合法位置。
- 首发默认地面单位不能无限叠加在同一逻辑占位点；是否允许共享格/叠放必须由 `MovementProfile.occupancy_policy` 显式声明。
- 每 Tick 的占位预约和局部避让必须由服务端统一计算，排序规则固定；客户端只能插值显示，不得提交最终单位路径或占位结果。
- 动态障碍变化（建筑完工/拆除、树木被移除、桥梁状态改变）必须增加 Navigation Revision，并使受影响路径缓存失效。
- 单位连续 `stuck_threshold_ticks` 未取得有效位移时按 MovementProfile 触发重新寻路；仍不可达则停止并向客户端返回明确状态，不能无限循环重算。
- 首发基线使用整数网格 A* + 服务端占位预约 + 确定性局部避让；Flow Field 只在压测证明重复寻路成为瓶颈后引入。
- 当前 P1 已实现 FormationProfile 目标槽位、`cell_capacity` 基础占格预约、短距离局部避让、卡住重寻路、`AStarGrid2D` 多目标相邻寻路、路径缓存/Navigation Revision，以及每 Tick 32 次路径请求 + 64 次目标搜索的确定性预算；复杂动态障碍和更大规模 Flow Field 仍按后续门禁实现。

## 7. 自然装饰实例与区域生成

支持两种来源：

1. **手工实例**：作者明确放置并保存稳定实例 ID。
2. **程序生成区**：保存区域掩码、资产权重、密度、聚类半径、最小间距、缩放/旋转变化、seed 和排除区。

最终装饰生成必须可烘焙为确定性实例列表，或由运行时采用版本固定的确定性算法生成；客户端和回放不能因平台随机实现差异而改变地图装饰的逻辑属性。纯表现随机数不得影响比赛规则。

## 8. 地图公平性校验

校验器至少提供：

- 所有玩家出生点合法、数量正确、队伍席位映射完整。
- 出生安全区无不允许的硬阻挡。
- 关键路径、基地与资源采集位置的连通性。
- 资源种类、数量、距离和初始可达性差异；阈值来自 `balance_profile_id`。
- 建筑放置区和道路/桥梁/浅滩配置冲突。
- 主要通道宽度、窄口、堵塞点和不可达孤岛。
- 对称竞技地图的几何与资源镜像差异（仅对声明为对称的地图）。
- 迷雾初始视野配置和地图边界。
- 地图大小、实体数、装饰数、Tile 数和加载耗时预算。

地图平衡不是仅靠一个“总资源数量”判定；必须结合距离、可达性、暴露风险和玩家队伍位置进行报告。

## 9. 示例 MapDefinition

以下为结构示意，正式运行时以 `CONTENT_SCHEMA.md` 和实现中的 JSON Schema 为准：

```json
{
  "id": "map.green_valley",
  "schema_version": 1,
  "content_version": "1.0.0",
  "name_key": "map.green_valley.name",
  "description_key": "map.green_valley.description",
  "projection": {
    "type": "ISOMETRIC_2_1",
    "cell_world_size": [128, 64],
    "origin": [0, 0]
  },
  "size_cells": [96, 96],
  "biome_id": "biome.temperate_grassland",
  "decoration_seed": 20261212,
  "terrain_layers": [
    {"layer_id": "ground.base", "data_ref": "terrain/ground_base.bin"},
    {"layer_id": "ground.overlay", "data_ref": "terrain/ground_overlay.bin"}
  ],
  "navigation": {
    "profile_id": "navigation.rts_default",
    "blocker_ref": "logic/blockers.bin",
    "cost_ref": "logic/move_cost.bin"
  },
  "player_spawns": [
    {"spawn_id": "spawn.team1.slot1", "team_id": "team.1", "team_slot": 1, "cell": [12, 12]},
    {"spawn_id": "spawn.team2.slot1", "team_id": "team.2", "team_slot": 1, "cell": [83, 83]}
  ],
  "resource_nodes": [],
  "decorations": [
    {"region_id": "decor.north_forest", "generator_id": "scatter.forest_cluster", "seed": 9123, "zone_ref": "zones/north_forest.bin"}
  ],
  "environment_profile_id": "environment.clear_day",
  "balance_profile_id": "balance.legacy_lan_4v4"
}
```

### 9.1 对称与出生公平（首发竞技地图）

- 标准竞技地图必须声明 `symmetry_profile_id` 或明确 `asymmetric=true`。
- 对称地图必须用固定变换验证两队出生区、主基地、起始资源、主要采集点距离、首条关键通路和建筑安全区；不能只比较资源总量。
- 变换比较使用逻辑数据。纯装饰允许视觉差异，但不能覆盖通道或影响选中/遮挡可读性。
- 非对称地图只允许进入明确标记的自定义/测试房间，除非产品负责人批准其竞技使用。

## 10. 完成标准

地图必须能在 Studio 中打开、显示逻辑 Debug Overlay、运行地图 Validator、由 Headless Simulation 加载并完成寻路测试。仅能在编辑器里看到漂亮画面，不算完成。

## 11. 当前哈希实现（v1）

实现工具：`tools/compute_map_hashes.py`，测试：`tools/test_map_hashes.py`。

- `logical_map_hash`：规范化 MapDefinition 逻辑字段，并内嵌实际 `blocker_ref` 与 `cost_ref` 文件内容。
- `presentation_hash`：规范化投影、地形表现层、装饰、生物群系和环境字段。
- `map_root_hash`：对地图目录内全部正式文件按 `path + size + sha256` 排序计算。
- `sha256`：`map.json` 原始字节 SHA-256。
- 顶层字段分类是封闭集合；新增字段但未在工具中归类时直接失败，禁止字段悄悄逃逸哈希。
- 当前 v1 Contract 把 `metadata` 作为 root-only；若未来字段同时影响规则和表现，必须拆分数据或升级 Hash Contract，不能同时塞入两类哈希掩盖问题。
