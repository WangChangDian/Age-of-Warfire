# CONTENT_VERSIONING：内容版本、兼容与比赛锁定

> **M0 状态（2026-12-21，TARGET / LEGACY）：** 旧 `core.base 0.2.1` 冻结为 LEGACY，不原地改哈希；TARGET 新规则集（命名方案 `ruleset.core.v2`/`core.v2`，最终待规范定稿）与新内容包独立版本，禁止新旧经济/规则同局混用（ADR-0017/0022）。当前允许离线资源分包、版本锁定、SHA-256/结构/依赖/兼容校验与受控离线切换/回滚；在线下载/远程替换/热更新/任意 PCK 加载为 DEFERRED，须另行 ADR。当前事实见 [STATUS.md](../STATUS.md)，未定项见 [UNSET 台账](../烽火纪元美术与架构/audit/UNSET_REGISTER.md)。

**级别：MUST**

## 1. 三种版本必须分开

- `schema_version`：内容数据结构版本。结构改变、字段语义改变时升级；不等同于内容更新。
- `content_version`：单个内容包的 SemVer。定义内容本身的增删改。
- `game_build_id` / `simulation_version` / `protocol_version`：游戏构建、权威模拟和网络协议版本，互相独立。
- `ruleset_version` / `map_schema_version` / 资源包版本 / 客户端版本必须区分；对局锁定规则集、内容包、地图、资源兼容版本（Manifest/指纹），重连沿用原版本，版本不匹配明确拒绝。

## 2. SemVer 规则

按 `MAJOR.MINOR.PATCH`：

- PATCH：修正不改变内容引用契约的错误/资源替换/兼容性安全修补。
- MINOR：向后兼容地新增地图、资产、单位或内容定义；旧引用仍然有效。
- MAJOR：删除/重命名 ID、改变字段含义、改变已发布规则解释或不兼容依赖。

已发布 ID 不可因改名而变化；若内容实质替代，应新建 ID 并保留旧 ID 的兼容/弃用策略。

### 2.1 单文件内容版本

`content_version` 是 Definition 自身的版本，不要求所有文件永久等于 Pack 版本。新增 Definition 使用它首次加入时对应的 Pack 版本；已有 Definition 只在自身字段或语义发生变化时升级。当前 `0.2.1` Pack 中本轮修改的 Map/AIProfile 文件写 `0.2.1`，此前 `0.2.0` 引入或修改的 Age/Unit/Building/Technology/Profile 文件保留 `0.2.0`，未改变的旧文件继续保留 `0.1.0`。这样既能追溯首次引入/最近修改版本，又不会因 Pack MINOR 更新制造无意义的全局版本漂移。

## 3. Schema 迁移

- Schema 迁移由受信任工具执行，必须有明确源版本和目标版本。
- 不支持的 Schema 版本拒绝加载，不自动猜测。
- 迁移后重算哈希，报告原始版本、迁移脚本版本和结果。
- 历史回放所需的旧规则定义/必要快照必须保留，或明确要求兼容版本客户端；禁止把旧回放静默映射到最新规则。

## 4. 内容哈希

- 每个文件 SHA-256。
- Pack root hash 对排序后的文件路径、长度、文件哈希计算。
- 地图必须单独计算 `logical_map_hash`、`presentation_hash` 与完整 `map_root_hash`；逻辑哈希只覆盖规则输入，表现哈希覆盖纯视觉输入，根哈希覆盖全部文件。比赛和回放同时锁定三者，避免视觉热替换影响历史回放，也避免纯视觉改动被误判为 Simulation 规则改动。
- Content Catalog hash 对排序后的 pack ID、版本、root hash、依赖、Schema 版本计算。
- Android/iOS 必须由同一份规范化逻辑内容清单得到相同 Catalog Hash；平台导入二进制资源可不同，但逻辑定义和源文件清单必须一致。

## 5. 比赛快照

比赛开始时记录不可变：

`game_build_id`、`simulation_version`、`protocol_version`、`ruleset_version`、`content_catalog_hash`、`map_id`、`map_version`、`map_hash`、每个玩家 `civilization_id`/`pack_version`/`pack_hash`、`rng_seed`、`tick_rate`。

比赛期间禁止热替换。服务器校验客户端内容兼容性；客户端不能自行宣布兼容。校验失败不得标为可用，禁止直接覆盖使用中资源；哈希不等于来源可信。当前在线下载/热更新为 DEFERRED（ADR-0022）。

## 6. 回放兼容

回放 Header 必须含地图/文明/规则内容哈希和所有运行版本。播放前先校验兼容矩阵。无法精确重现时应提示“不兼容/需要对应版本”，不得用最新数据继续造成错误结果。

## 7. 增量版本

Delta 必须包含：`base_pack_version`、`base_root_hash`、`target_pack_version`、`target_root_hash`、`schema_version`、`add[]`、`replace[]`、`remove[]` 和文件校验。Base 不匹配则整体拒绝；不能按文件名模糊合并。

## 8. 弃用与删除

- 删除资产/Definition 前先做反向引用扫描。
- 删除已发布 ID 需 MAJOR 或专门弃用流程。
- 已发布比赛和回放记录不得因内容更新而失去原始标识。
