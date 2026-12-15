# ADR-0012：四时代闭环的资源预算修订

- 状态：提议（待项目负责人批准；未修改地图数值、内容版本或 P1-D 门槛）
- 日期：2026-12-15
- 提出人：Codex（P1-D 验收调查）
- 关联蓝图版本：v1.4
- 关联规范：`docs/gameplay/AGE_PROGRESSION_SPEC.md`、`docs/testing/P1_D_ACCEPTANCE.md`

## 背景与问题

P1-D 要求在固定 Seed `20261213`、内容包 `core.base` `0.2.0`、`map.warfire_crossroads` 的标准 1V1 AI 对局中，12000 Tick 内至少一方达到 `age.4`，并按门槛验证 `stable`/`siege_workshop` 与 `heavy_cavalry`/`siege_ram`。当前验收尚未达到该门槛，先停在契约修订点，不降低门槛，也不提交临时的“只升时代不扩军”策略。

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

| 资源 | 单玩家成本 | 双方成本 | 含 18% margin 总需求 | 初始资源合计 | 需由地图提供 | 当前地图供给 | 缺口 | 建议地图总量 | 均匀节点建议 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 食物 | 2330 | 4660 | 5499 | 600 | 4899 | 2800 | **-2099** | **4900** | 4 节点 × 1250 |
| 木材 | 1470 | 2940 | 3470 | 500 | 2970 | 2400 | **-570** | **3000** | 4 节点 × 750 |
| 黄金 | 1040 | 2080 | 2455 | 300 | 2155 | 1000 | **-1155** | **2200** | 2 节点 × 1100 |

因此，旧提议的 `+200 食物 / +280 黄金` 只覆盖最低科技路线；对标准 AI 的“房子 + 军队 + age.4 新建筑/单位”口径：

- 建议 `map.warfire_crossroads` 地图资源总量提高到食物 **5000**、木材 **3000**、黄金 **2200**；
- 对称节点可先采用食物 **1250**、木材 **750**、黄金 **1100**（若采用脚本四舍五入下限，则为地图总量 4900/3000/2200）；
- 该建议仍为 **提议**，批准前不修改 `initial_amount`、不升级 `content_version`、不重录内容 Hash。

## 决策

本 ADR 只提交契约修订建议，**不实施任何资源数值或门槛修改**，待负责人批准后再开单独的 P1-D 内容修复批次。

建议采用**方案 A**，并明确地图与 AI 节奏必须同批验证：

1. **地图供给**：按上表提高 crossroads 的资源总量；保持 1v1 对称，不得通过偏向某一方的脚本让测试变绿。grand frontier 使用同类预算脚本另算 4V4 场景，不直接套用 1V1 数字。
2. **AI 节奏配套调整**：标准 1v1 需要延迟首次进攻，保留最低防御军队，并在 `age.3`/`age.4` 发展期优先完成时代路线；不得只改地图后继续沿用 Tick 300 的首次进攻节奏，也不得提交“只升时代不扩军”的默认策略。
3. **策略试验开关**：如做 AI 试验，必须通过明确 flag/profile 开关、固定 Seed、可复现日志运行；日志必须输出 `AI ARMY count` 并标明是否标准对局，禁止把试验策略偷偷变成默认策略。
4. **自动预算门禁**：`tools/check_p1d_age_budget.py` 作为只读审计接入 `tools/ci.sh`（当前非阻断）；地图数值批准后，再把 `--strict` 作为内容/平衡门禁，防止后续改 Age/Technology 成本时再次出现不可达组合。
5. **不改阈值**：不降低 12000 Tick 时限、不缩短研究和升级时间、不降低 P1-D 资源/性能门槛。

## 备选方案

1. **只提高初始资源**：例如双方初始黄金 +150、食物 +150。可解决前期现金流，但仍受固定地图节点总量约束；对“地图资源控制”玩法表达较弱，故不如方案 A 直接。
2. **降低 Age/科技成本**：能减少缺口，但会改变四时代节奏并可能掩盖地图资源设计问题；不优先采用，且绝不能通过缩短研究/升级时间规避。
3. **保留地图数值，只修改验收门槛为“双方到 age.3、一方到 age.4”**：仍需要不对称资源分配策略；没有可建次级交付点时，对称 AI 仍无法稳定让单方取得资源，且会降低四时代闭环的验收强度。
4. **只改 AI 策略、不改地图**：仅把 AI 从 age2 推到 age3 的试验已经在固定地图上证明会耗尽资源，无法稳定完成 age4；只改 AI 不能解决总资源不足。
5. **用军事扩张抢劫资源点**：需要提前生产军队并改变“标准 1V1 AI 先发展后交战”的测试场景，且战斗可能在 `age.4` 前结束对局；不作为当前最小修复。

## 影响范围

- 模块：MapDefinition 数据、内容包构建产物、平衡验收脚本、AI smoke 回归；不修改 Simulation 规则和研究逻辑。
- 内容 Schema：字段形状不变；只修改 `initial_amount` 数值并引入预算校验脚本（批准后 strict）。
- 网络协议/回放：内容 Catalog Hash 会变化；旧回放按既定版本/内容 Hash 门禁拒绝，需重新录制。
- Android/iOS：不改客户端输入、缩放、小地图或宿主；需要重新打包内容包并在 P1-D 阶段补证据。
- 数据迁移：无数据库 schema 变更；旧回放需重录。
- 工具链/构建：`tools/check_p1d_age_budget.py`、`tools/fixtures/p1d_age_budget_scenario.json`、`tools/ci.sh`、内容 Validator/验收脚本、`docs/testing/P1_D_ACCEPTANCE.md`、`docs/PROJECT_LOG.md` 同步更新。

## 兼容与迁移

- 本 ADR 批准前，现有内容包 `0.2.0`、回放 Hash、下载/构建产物和 0.1.3 模拟版本保持不变。
- 批准后建议把内容包版本记为 `0.2.1` 或按项目负责人批准的新版本号；任何旧 Catalog Hash 回放必须被拒绝并提示重新录制，不得静默混用。
- 现有网络代码与回归仅作为防退化保留，不因本修订新增联网功能。

## 验证与回滚

- 预算校验：批准后先跑 `python3 tools/check_p1d_age_budget.py --strict` 证明双方 `age.4` 的食物/黄金/木材需求不超过地图总量。
- 闭环验收：固定 Seed `20261213`、内容 Hash 记录、crossroads 1V1 AI smoke 在 12000 Tick 内达到 `age.4` 门槛；若仍失败，必须输出首先卡滞的资源、Tick、event/command seq 与消耗明细，不得继续调门槛。
- 回归：`tools/ci.sh --full`、回放最终 Hash 一致、旧 Catalog Hash 拒绝、双地图 AI smoke p95 < 40ms / p99 < 50ms / max < 100ms、deferred 门禁全部保持。
- 回滚：若新数值导致战斗或平衡回归，可恢复 `0.2.0` 地图/内容包，并同步回滚文档与验收结论；不保留半套数值或混合 Catalog Hash 产物。
