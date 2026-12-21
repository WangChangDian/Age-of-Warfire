# ADR-0012：四时代闭环的资源预算修订

> **历史边界（2026-12-21）：** 本文中的 `core.base 0.2.1` 四时代数值与 0.2.1 地图预算作为 **P1/LEGACY** 保留，不原地改写。新版经济仅有食物/黄金，农田永久停用，主城贸易马车与 3V3/600 人口口径见 ADR-0016、ADR-0017、ADR-0023；不要把本 ADR 的旧三资源/旧阈值写成新版正式平衡。


- 状态：已批准（2026-12-15 项目负责人批准）；已落地内容包 `0.2.1`、Catalog Hash 与 AI 节奏调整
- 日期：2026-12-15
- 提出人：Codex（P1-D 验收调查）
- 关联蓝图版本：v1.4
- 关联规范：`docs/gameplay/AGE_PROGRESSION_SPEC.md`、`docs/testing/PERFORMANCE_BUDGET.md`、`docs/testing/REGRESSION_TESTS.md`、`docs/STATUS.md`

## 背景与问题

P1-D 要求在固定 Seed `20261213`、内容包 `core.base` `0.2.0`、`map.warfire_crossroads` 的标准 1V1 AI 对局中，12000 Tick 内至少一方达到 `age.4`，并按门槛验证 `stable`/`siege_workshop` 与 `heavy_cavalry`/`siege_ram`。批准前验收未达到该门槛，因此先停在契约修订点；本 ADR 获批后已按方案 A 落地并重新验证，未降低门槛，也未采用“只升时代不扩军”的默认策略。

### 1. 首次失败证据（标准 1V1 AI smoke）

复现命令：

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless \
  --path game/godot --script res://tests/run_ai_smoke.gd
```

固定输入与结果：

- Seed：`20261213`
- 地图：`map.warfire_crossroads`
- Content version：`0.2.0`
- Catalog Hash：`sha256:0ba3248b5f54ce7976cf0eb8bec89c1d98b31a829e1e77156cdb1c6698bcc8fe`
- 首次失败：Tick `2588`，`match_phase=ENDED`，`winner_team_id=2`，`match_end_reason=BASE_DESTROYED`
- `event_log[1462]`：`MATCH_END`（`BASE_DESTROYED`，Tick `2588`）
- `command_log[122]` / `sequence=122`：玩家 1 提交 `ATTACK`，目标实体 `5`
- 双方最终均停在 `age.2`；没有出现 `RESEARCH_TECH` 永久卡死
- 日志：`~/.warfire/smoke/p1d-age-diag-20261215.log`、`~/.warfire/smoke/p1d-age-probe-20261215.log`

补充探针：

- `p1d-age-probe-grand-frontier-20261215.log`：grand frontier Tick `2429` 结束，玩家 2 为 `age.3`（稳定建造中），玩家 1 为 `age.2`（升级 `age.3` 剩 71 Tick）。
- `p1d-age-trial-6.log`、`p1d-age-trial-10c.log`、`p1d-age-trial-11.log`：不改变地图/内容数值、仅试验优先时代与采集策略时，双方可到 `age.3`，但地图黄金/食物耗尽后停在 `age.4` 前；无永久 `RESEARCH_TECH`。

### 2. 旧预算口径只覆盖最低路线，不够覆盖标准 AI

旧审计 `~/.warfire/smoke/p1d-economy-audit-20261215.txt` 只计算了：

- 3→10 农民；
- 最低升时代与前置科技；
- `barracks`、`stable`；
- 未计标准 AI 的房子、防御军队和 `siege_workshop`/重骑/攻城槌。

该口径下双方最低路线需要 3600 食物、1580 黄金；地图加初始资源只有 3400 食物、1300 黄金，所以旧建议是食物 +200、黄金 +280。这个数字只能修最低科技路线，不能支撑标准 AI 的“房子 + 防御军队 + 时代 4 生产建筑/单位”闭环，不能直接实施。

## 修订后的可复现预算

新增只读审计脚本与固定场景：

- `tools/check_p1d_age_budget.py`
- `tools/fixtures/p1d_age_budget_scenario.json`
- 输出日志：`~/.warfire/smoke/p1d-age-budget-audit-20261215.txt`

场景口径（每玩家）：

- `ai.normal` 目标农民 10 人（新增 7 名）；
- 最低科技树路线：`tech.core.improved_tools`、`tech.core.drill`、`tech.core.heavy_armor`；
- 时代升级：`age.2`、`age.3`、`age.4`；
- 建筑：`barracks`、`stable`、`siege_workshop`；
- 2 座 `house`；
- 6 名 `swordsman` 作为最低防御军队；
- 1 名 `heavy_cavalry` 和 1 辆 `siege_ram`，用于 P1-D 生产闭环验证；
- 研究/升级时间不缩短，仍约 4000 Tick；12000 Tick 时限不变；
- `tech.core.siege_engineering` 是 `age.4` 可选军事科技，不列入最低路线；若一并研究还会额外消耗每玩家 250 木材、180 黄金。

脚本输出（18% margin，双方合计）：

| 资源 | 单玩家成本 | 双方成本 | 含 18% margin 总需求 | 初始资源合计 | 需由地图提供 | 批准前地图供给 | 缺口 | 批准后地图总量 | 均匀节点建议 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 食物 | 2330 | 4660 | 5499 | 600 | 4899 | 2800 | **-2099** | **4900** | 4 节点 × 1250 |
| 木材 | 1470 | 2940 | 3470 | 500 | 2970 | 2400 | **-570** | **3000** | 4 节点 × 750 |
| 黄金 | 1040 | 2080 | 2455 | 300 | 2155 | 1000 | **-1155** | **2200** | 2 节点 × 1100 |

因此，旧提议的 `+200 食物 / +280 黄金` 只覆盖最低科技路线；对标准 AI 的“房子 + 军队 + age.4 新建筑/单位”口径：

- 建议 `map.warfire_crossroads` 地图资源总量提高到食物 **5000**、木材 **3000**、黄金 **2200**；
- 对称节点可先采用食物 **1250**、木材 **750**、黄金 **1100**（若采用脚本四舍五入下限，则为地图总量 4900/3000/2200）；
- 上述数值在批准前只是方案；**2026-12-15 已获项目负责人批准并落地**，见下节。

## 批准结果（2026-12-15）

项目负责人批准采用方案 A，冻结以下数值与版本：

- `map.warfire_crossroads`：食物节点 4 点 × **1250**（合计 **5000**）、木材节点 4 点 × **750**（合计 **3000**）、黄金节点 2 点 × **1100**（合计 **2200**）。
- 内容包 `core.base` 升至 **0.2.1**，Catalog Hash 为 `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913`；按单文件版本规则，本次修改的 crossroads 地图与三份 AIProfile 升至 `0.2.1`，未改动的旧定义保留首次引入版本。
- 配套新增 Flyway `V10__refresh_content_catalog_for_p1d_age_budget.sql`，刷新 `game_map.content_catalog_hash` 与 `content_version=0.2.1`；旧 `0.2.0` Catalog Hash 回放会因内容版本/Catalog 不匹配被拒绝并提示重新录制。
- 标准 AI `ai.normal` 新增并使用 `minimum_population_buildings=2`、`minimum_defense_units=6`、`prioritize_age_progression=true`、`prefer_latest_age_units=true`，首次进攻延后到 Tick `9000`，军事生产队列上限为 `1`；AI 只读取 `TeamObservation` 和静态资源位置/类型，不读取未观察资源余量或隐藏敌方实时状态。
- 研究/升级时间、12000/18000 Tick 时限、性能门槛均保持不变。

## 决策

采用方案 A，并已把地图供给与 AI 节奏作为同一批次实施：

1. **地图供给**：已按上表提高 crossroads 的资源总量；保持 1v1 对称，不使用偏向某一方的脚本。grand frontier 继续使用既有 4V4 供给，不在本轮直接套用 1v1 数字。
2. **AI 节奏配套调整**：`ai.normal` 在时代推进期保留最低防御（2 座房子、约 6 个防御单位），优先补齐下一时代所需科技与建筑；到达 `age.4` 后按 ProductionProfile 继续训练重装骑兵与攻城槌，延迟决战；不是“只升时代不扩军”的默认策略。
3. **策略配置边界**：所有新 AI 行为参数均进入 `AIProfile` Schema、模板、Validator 和内容文件；固定 Seed 日志输出 `AI ARMY`、age/tech/building/unit 状态，并标明为标准 AI 对局。
4. **自动预算门禁**：`tools/check_p1d_age_budget.py --strict` 已接入 `tools/ci.sh`，地图或 Age/Technology 成本再次出现不可达组合时直接阻断。
5. **不改阈值**：未降低 12000 Tick 时限、未缩短研究和升级时间、未降低 P1-D 资源/性能门槛。

## 备选方案

1. **只提高初始资源**：例如双方初始黄金 +150、食物 +150。可解决前期现金流，但仍受固定地图节点总量约束；对“地图资源控制”玩法表达较弱，故不如方案 A 直接。
2. **降低 Age/科技成本**：能减少缺口，但会改变四时代节奏并可能掩盖地图资源设计问题；不优先采用，且绝不能通过缩短研究/升级时间规避。
3. **保留地图数值，只修改验收门槛为“双方到 age.3、一方到 age.4”**：仍需要不对称资源分配策略；没有可建次级交付点时，对称 AI 仍无法稳定让单方取得资源，且会降低四时代闭环的验收强度。
4. **只改 AI 策略、不改地图**：仅把 AI 从 age2 推到 age3 的试验已经在固定地图上证明会耗尽资源，无法稳定完成 age4；只改 AI 不能解决总资源不足。
5. **用军事扩张抢劫资源点**：需要提前生产军队并改变“标准 1V1 AI 先发展后交战”的测试场景，且战斗可能在 `age.4` 前结束对局；不作为当前最小修复。

## 影响范围

- 模块：MapDefinition 数据、AIProfile/SimpleAI、内容包构建产物、平衡验收脚本、AI smoke 回归、回放与四时代闭环测试；研究/升级时间与 Simulation 规则不改。同时修复建筑/维修相邻格路径目标被闲置单位占满时的寻路选择，避免生产建筑长期停在施工中（不改变成本、时间或伤害规则）。
- 内容 Schema：`AIProfile` 新增四个字段并同步 Schema、模板、Validator 与测试；地图只修改 `initial_amount` 数值并升版。
- 网络协议/回放：内容 Catalog Hash 已变化；新增自动检查点覆盖时代升级、科技完成、建筑完成、主基地摧毁和比赛结束；旧 `0.2.0` 回放被拒绝并提示重新录制。
- Android/iOS：不改客户端输入、缩放、小地图或宿主；已重新构建独立 Debug APK/IPA 并更新 SHA 证据。
- 数据迁移：无数据库 schema 结构变更；Flyway V10 刷新 `game_map` 的 Catalog Hash 与内容版本，旧回放需重录。
- 工具链/构建：`tools/check_p1d_age_budget.py --strict` 已接入 `tools/ci.sh`；`run_age_progression_tests.gd` 已接入快速门禁；Schema/Validator/验收脚本/项目日志同步更新。

## 兼容与迁移

- 批准前基线为内容包 `0.2.0`、Catalog Hash `sha256:0ba3248b...bcc8fe`；该历史仍保留在旧探测日志与旧迁移脚本中，不作为当前构建输入。
- 当前内容包为 `0.2.1`、Catalog Hash `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913`；任何旧 Catalog Hash 或旧内容版本回放都会被拒绝并提示重新录制，不得静默混用。
- 现有网络代码与回归仅作为防退化保留，不因本修订新增联网功能。

## 验证与回滚

已执行结果（2026-12-15）：

- 预算：`.venv/bin/python tools/check_p1d_age_budget.py --strict` 通过，`feasible_with_margin=true`，食物/木材/黄金盈余分别为 `101/30/45`（含 18% margin）；日志 `~/.warfire/smoke/p1d-age-budget-strict-20261215.txt`。
- 四时代闭环：`run_age_progression_tests.gd` 通过 **83 项检查**；固定 Seed `20261213`、内容 `0.2.1`、crossroads 在 Tick `10092` 以 `BASE_DESTROYED` 结束，双方均为 `age.4`，双方均建成 `stable`/`siege_workshop` 并训练 `heavy_cavalry`/`siege_ram`，无研究死锁；同 Seed 命令回放最终 Hash 一致，旧 `0.2.0` Catalog Hash 回放被拒绝并提示重录；日志 `~/.warfire/smoke/p1d-age-progression-20261215.log`。
- 双地图 AI smoke：
  - crossroads：Tick `10092` 结束，`searches_per_tick=0.028`、`deferred=0`、p95 `3.279ms`、p99 `8.971ms`、max `24.363ms`；日志 `~/.warfire/smoke/p1d-ai-smoke-crossroads-20261215.log`。
  - grand frontier：Tick `9796` 结束，`searches_per_tick=0.086`、`deferred=0`、p95 `5.050ms`、p99 `6.197ms`、max `23.493ms`；日志 `~/.warfire/smoke/p1d-ai-smoke-grand-frontier-20261215.log`。
- 后端与构建：Maven 10 项通过；`tools/run_backend_dev_smoke.sh` 在真实 PostgreSQL/Redis 上成功应用 Flyway V10 并完成完整链路，日志 `~/.warfire/smoke/p1d-backend-dev-smoke-v10-20261215.log`；Android/iOS 独立 Debug 构建通过，产物与 SHA 见 `docs/BUILD_SIGNING.md`。
- 全量门禁：在提交后的干净工作区执行 `tools/ci.sh --full`；当前状态与证据索引见 `docs/STATUS.md`，历史日志记录见 `docs/archive/acceptance/P1_D_ACCEPTANCE.md` §9。
- 回滚：如新数值导致战斗或平衡回归，可恢复 `0.2.0` 地图/内容包并同步回滚 V10、文档与验收结论；不保留半套数值或混合 Catalog Hash 产物。
