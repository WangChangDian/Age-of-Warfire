# SCHEMA_VALIDATION：机器可执行 Schema 验收

> **M0 状态（2026-12-21，TRANSITIONAL / TARGET）：** 当前 `game/godot/schemas/v1/` 与旧 `core.base 0.2.1` 的 Schema 测试作为 P1/Legacy 合同保留，不原地修改旧包。TARGET 新规则集/新地图/新内容包须建立独立 Schema/版本与 ID 命名检查（见 [ID_NAMING](../烽火纪元美术与架构/audit/ID_NAMING.md)）；旧 `CIV_*`/`cNN_*` 仅迁移/审阅键，未知字段/引用/版本不匹配必须拒绝，禁止静默修复。


**级别：MUST**
**Schema Draft：2020-12**
**Schema 根目录：`game/godot/schemas/v1/`**

## 1. 唯一合同

Editor、CLI、ContentValidator、ContentPackLoader、Headless 和 CI 必须读取同一份版本化 JSON Schema。禁止只在 GDScript 表单或文档中复制一套不一致字段规则。运行时可将 JSON 导入 Godot Resource/内存对象，但字段语义必须一致。

## 2. Schema 清单

- `common.schema.json`
- `map.schema.json`
- `unit.schema.json`
- `building.schema.json`
- `civilization.schema.json`
- `ability.schema.json`
- `effect.schema.json`
- `technology.schema.json`
- `technology-tree.schema.json`
- `ai-profile.schema.json`
- `content-pack.schema.json`
- `content-catalog.schema.json`
- `resource.schema.json`
- `age.schema.json`
- `starting-profile.schema.json`
- `movement-profile.schema.json`
- `attack-profile.schema.json`
- `formation-profile.schema.json`
- `balance-profile.schema.json`
- `gather-profile.schema.json`
- `production-profile.schema.json`
- `repair-profile.schema.json`

## 3. ID 与枚举基线

ID 正则：`^[a-z][a-z0-9_]*(\.[a-z0-9_][a-z0-9_]*)+$`。例如 `map.green_valley`、`civ.china`、`unit.china.archer` 均合法。禁止空段、大写、中文、空格和数组序号作为 ID。

Target Selector scope：`SELF`、`OWNER_UNITS`、`OWNER_BUILDINGS`、`TARGET_UNIT`、`TARGET_UNITS`、`TARGET_BUILDINGS`、`AREA_AROUND_TARGET`。条件 `subject` 是另一字段，不属于 scope 枚举。

## 4. 自动测试

CI 至少执行：

1. 所有内容 Definition/Manifest 模板（Map、Unit、Building、Civilization、Technology、TechnologyTree、AIProfile、Ability、FormationProfile、BalanceProfile、GatherProfile、ProductionProfile、RepairProfile、Content Manifest）与对应 Schema 正向验证；编辑器策略模板等工具配置文件使用各自的专用校验器，不混入游戏内容 Definition Schema。
2. 缺失必填字段、错误类型、未知枚举、非法 ID、未知 Effect、非法路径、负资源成本、无效 Tick 等负向验证。
3. Schema 文件本身通过 Draft 2020-12 Meta-Schema 校验。
4. 所有跨 Schema `$ref` 在离线构建中可解析；正式 CI 不依赖临时公网下载 Schema。
5. Schema 变化时，生成兼容性报告；破坏性字段/语义变更必须升级 `schema_version` 并提供迁移测试。

## 5. 完成标准

任何领域 Definition 未通过对应 Schema 时，不得进入 Registry，不得导出正式 WCP/PCK。错误报告包含文件、JSON Pointer、Schema 路径和可读错误码。
