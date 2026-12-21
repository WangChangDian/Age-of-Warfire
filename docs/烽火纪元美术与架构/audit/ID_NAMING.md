# ID 命名规范与旧→新迁移映射（M0 草案定稿）

> 日期：2026-12-21
> 状态：`TARGET`（新版内容/地图/规则集采用）；旧 `core.base 0.2.1` 的既有 ID 为 `LEGACY`，不全局替换、不原地重命名。
> 关联：[ADR-0017](../../adr/0017-dual-resource-economy-and-ruleset-isolation.md)、[ADR-0018](../../adr/0018-civilization-rollout-and-egypt-p1.md)、[ADR-0020](../../adr/0020-planar-map-and-v2-map-baseline.md)、[ADR-0022](../../adr/0022-offline-content-packs-and-version-locking.md)

## 1. 目标 ID 规范

1. **格式**：稳定逻辑 ID 使用小写英文点分命名空间：`<kind>.<scope>.<name>`；段字符为小写 ASCII 字母、数字和下划线，段之间用单个 `.`，禁止空格、中文、路径分隔符、数组下标和前导/尾随点。
2. **正则建议（Schema/工具使用，最终 Schema 校验以对应 JSON Schema 为准）**：`^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$`。语义段至少两段；不使用 `CIV_*` 大写形式作为目标 ID。
3. **命名空间（示例/草案）**：
   - 文明：`civ.<civilization>`，如 `civ.egypt`；
   - 单位：`unit.<civilization>.<unit>`，如 `unit.egypt.villager`；
   - 建筑：`building.<civilization>.<building>`，如 `building.egypt.town_center`；
   - 科技：`tech.<civilization>.<tech>`，如 `tech.egypt.example`；
   - 资源：`resource.<resource>`，如 `resource.food`、`resource.gold`；旧 `resource.wood` 仅 Legacy；
   - 地形：`terrain.<terrain>`，如 `terrain.sand`；
   - 地图：`map.<scope>.<map>`，如 `map.egypt.example`；
   - 规则集：`ruleset.<family>.<version>`，M0 登记方案 `ruleset.core.v2`；内容包名 `core.v2` 为方案，最终以规范定稿为准，`UNSET`；
   - 效果/条件/触发器/表现/音频等：继续使用对应类型的点分命名空间，具体段名由该域 Schema 与注册表定义。
4. **ID 不等于展示名、文件名或节点路径**：本地化键（如 `civ.egypt.name` 若采用）不是逻辑文明 ID；美术文件名如 `egypt_villager_walk_NE_0001.png` 是资源文件名，不替代 `unit.egypt.villager`。逻辑 ID 不得由中文名、文件路径、节点路径或数组顺序推导。
5. **稳定性和迁移**：已发布/进入回放的 ID 不得悄悄复用给其他语义；删除的 ID 保留 tombstone/迁移记录。内容包必须声明其规则集、Schema 版本和 ID 命名版本；旧 ID 与新 ID 不得在同一局混用，除非有显式迁移适配器与版本锁定。

## 2. 旧 ID / 审阅键处置

| 旧形式/示例 | 出现的旧文档/内容 | 目标规范 | 迁移策略 |
|---|---|---|---|
| `CIV_EGYPT`、`CIV_MAYA`、`CIV_GREEK`、`CIV_ROME` 等 `CIV_*` | B v1.5 文明基础信息、生成器、概念提示词 | `civ.egypt`、`civ.maya`、`civ.greek`、`civ.rome` 等 | 新规则集/新内容包使用规范 ID；旧 `CIV_*` 作为 Legacy 审阅键保留映射表；禁止全局查找替换旧 0.2.1 文件 |
| `egypt` / `civ_egypt` / `civ-egypt` | A/B 示例、美术目录/提示词、文件名 | `civ.egypt`（文明逻辑 ID）；美术目录名另受文件名规范约束 | 作为展示文件名/临时键时明确不是正式逻辑 ID；进入 Schema/协议前映射为规范 ID |
| `c01_u01`、`c01_b01`、`c01_t01` 等 `cNN_*` | B v1.5 候选单位/建筑/科技表 | `unit.egypt.<unit>`、`building.egypt.<building>`、`tech.egypt.<tech>`，具体名称 `UNSET` | 候选表保留为设计审阅材料；逐项审批后建立 `cNN_* → 规范 ID` 映射；不自动发布为正式内容 |
| `civ.warfire` | 现有 `core.base 0.2.1` 历史原型 | 不映射为古埃及；保留 `civ.warfire` Legacy ID | 旧内容包、旧回放与旧测试继续使用；不重命名、不覆盖、不计入 20 文明 |
| `resource.wood`、`resource.stone`（若旧资料出现） | 旧三资源/旧蓝图/Legacy 地图 | 新版仅 `resource.food`、`resource.gold`；木石仅美术材质 | 旧 `resource.wood` 在 0.2.1 Legacy 中保留；`resource.stone` 不新增经济资源；新规则集拒绝旧三资源同局混用 |
| `map.warfire_crossroads`、`map.warfire_grand_frontier` | 旧 0.2.1 地图/迁移 V2/V6 | 新地图独立命名空间 `map.<scope>.<name>`；旧 ID 保留 | 不重命名旧地图；新地图单独 Schema/内容包；迁移工具必须生成报告和新版本，不可原地覆盖 |

## 3. 引用检查要求（跨 Schema/序列化/存档/协议/资源/Manifest）

1. **Schema**：对应 `$id`、枚举/正则、必填引用和未知字段策略必须拒绝不合规 ID；新增命名空间先更新 Schema、模板、Validator、Registry 与测试（M0 不修改现有 0.2.1 Schema）。
2. **内容 Registry/Validator**：加载时校验 ID 唯一性、前缀/命名空间、引用闭包、规则集/内容包版本兼容；未知 ID 或类型拒绝加载，不静默忽略或以默认值兜底。
3. **序列化/存档/回放/协议**：命令、事件、实体、快照、回放头必须携带可解析的实体/玩家/规则/地图/内容版本；不得以数组下标或本地化键代替逻辑 ID；重连使用原锁定版本，版本不匹配拒绝。
4. **资源/Manifest**：`asset_id`、动画组、图集、音频事件、引用路径须指向存在文件；`ArtCatalog`/Manifest 与内容 ID 关联校验；文件名 `snake_case` 不等于逻辑 ID，跨平台路径大小写一致。
5. **测试数据**：fixture 记录其规则集/内容版本和 ID 命名版本；旧 fixture 保留 Legacy，不混入新版正式包；测试断言覆盖重复/非法 ID、未知引用、版本不匹配。
6. **迁移工具**：旧→新映射表具名、可审计、幂等；不得全局字符串替换；迁移报告列出源/目标版本、未映射项和人工确认项。

## 4. 本 M0 不做

- 不批量替换 `core.base 0.2.1`、现有代码、Schema、地图、资产或回放中的旧 ID；不新增经济/文明/地图运行配置；不修改 `simulation_version`/协议版本/内容版本。
- 具体单位/建筑/科技名称、规则集/内容包最终 ID、Schema 字段命名与能否省略某段仍为 `UNSET`，见 [UNSET_REGISTER.md](UNSET_REGISTER.md)。
