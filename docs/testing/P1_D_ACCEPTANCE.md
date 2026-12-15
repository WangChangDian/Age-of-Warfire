# P1-D 验收契约：平衡、性能与四时代闭环

**级别：MUST（P1 单机原型）**  
**执行时机：契约与策略批次完成并获负责人放行后**  
**当前状态：2026-12-15 探测阻塞于四时代资源预算（见 §9 与 ADR-0012 提议），门槛未降低**

## 1. 目标

把 P1-B/C 的四时代内容、AI、交互和回放收口为可重复的验收批次，避免测试时临时调整阈值、替换地图、降低 Tick/FPS 或把旧构建证据当作新内容结论。

本契约不冻结最终平衡胜负比例，只冻结“可玩闭环、可复现、性能不退化”的最小门槛。

## 2. 固定输入

- 内容包：`core.base`，`content_version=0.2.0` 或经记录的新版本。
- 权威版本：`simulation_version` 必须与当前内容包一致；任何行为或内容 Hash 变化必须重新记录。
- Tick Rate：20 Hz；测试期间不得降低。
- 固定地图：`map.warfire_crossroads`（1v1）与 `map.warfire_grand_frontier`（4V4）。
- 固定 Seed：每份报告必须记录 Seed、地图三哈希、Catalog Hash、Build ID 和测试命令。
- AI 使用内容包 `AIProfile`；不得在测试脚本里临时写死经济、科技、Age 或生产建筑 ID。

## 3. 四时代闭环门槛

1. 至少一场标准 1V1 AI 对局中，双方能按树完成或接近完成 `age.1 -> age.2 -> age.3 -> age.4`，不得永久卡在 `RESEARCH_TECH`。
2. age.3/age.4 所需科技和建筑能由 Definition/Registry 正确解析；缺少前置时不得升级。
3. 马厩和攻城工坊能由玩家 UI 建造；重装骑兵和攻城槌能由对应 `ProductionProfile` 训练并出现在权威状态中。
4. AI 能建立新生产建筑、训练新单位，并在可见性约束下继续侦察/交战；不得读取隐藏敌方状态。
5. 时代升级、科技完成、建筑完成、单位生产和死亡事件写入回放/事件日志。
6. 1V1 原型时限为 `12000` Tick，4V4 为 `18000` Tick；不得通过缩短四时代研究/升级时间“让测试更快通过”。

## 4. 模拟与寻路性能门槛

在固定 Seed、预热 20 Tick 后：

- 寻路请求/Tick `< 2`；
- `deferred_per_tick < 0.1`；
- `deferred_ratio < 0.05`；
- Tick `p95 < 40ms`；
- Tick `p99 < 50ms`；
- Tick `max < 100ms`；
- 长路径和动态阻挡回归不得出现永久 `DEFERRED`；
- AI 对局必须正常结束或达到批准的比赛时限，不得因单位/建筑新增而无限运行。

以上是测试执行契约，不代表当前结果。当前性能基线仅为上一内容版本历史数据。

## 5. 客户端性能与 Tick 门槛

### Android 目标设备

- 横屏目标 120 FPS；测试期间不得锁 30 FPS 或靠降画质伪装通过。
- Tick Rate 目标 20/s，允许的采样误差需在报告中写明。
- 记录模拟耗时、地图绘制、实体绘制、路径请求、实体数和峰值内存。
- 建造/生产/研究/时代按钮在 120 FPS 下可响应，无每 Tick UI 重排热点。

### iPhone 目标设备

- 横屏目标 60 FPS；允许采样抖动，但报告必须给出最低/平均和发生场景。
- Tick Rate 目标 20/s；记录实体数、结束 Tick、FPS 采样和崩溃/内存告警。
- 使用项目内字体子集，不得依赖系统中文字体。
- 真实双指缩放、拖动、框选、按钮点击与目标选择必须人工或 XCUITest 验证。

## 6. 设备与证据门槛

每个设备证据至少包含：

1. `ok=true` 的结果 JSON；
2. 关键截图：四时代科技/升时代按钮、马厩/攻城工坊建造菜单、新单位生产、目标面板、错误提示；
3. 构建 Commit、内容 Hash、Simulation/Protocol 版本、设备型号和 OS；
4. 失败日志和未验证项，不得用“程序化 UI Smoke”替代真实手指触控证据；
5. 本地证据目录和本机路径不入库，仓库只记录目录/结论和必要摘要。

## 7. 回放与确定性门槛

- 同 Seed、同内容 Hash、同命令序列的原始对局和回放最终 Hash 一致。
- 关键检查点至少覆盖：比赛开始、age.2、age.3、age.4、建筑完成、主基地摧毁、比赛结束。
- 0.2.0 内容包或旧 Catalog Hash 的回放必须被拒绝并提示重新录制。
- 回放/Seek 过程中不得读取隐藏敌方状态或改变权威事件顺序。

## 8. 通过/失败判定

通过需要同时满足：

- 四时代内容与 UI/AI 消费闭环通过；
- 模拟、寻路和客户端性能门槛通过；
- Android/iPhone 证据齐全；
- 全量 `tools/ci.sh --full` 在提交后的干净工作区通过；
- 没有用降低 Tick/FPS、关闭迷雾/AI、替换地图或跳过网络防退化 Smoke 来换取绿灯。

失败时必须记录首次失败 Tick、实体/命令/事件 ID、内容 Hash、设备/平台和复现命令；不得只报告“性能差”或“AI 不动”。

## 9. 当前执行状态

- 2026-12-15 执行 P1-D 探测：固定 Seed `20261213`、内容包 `0.2.0`、`simulation_version=0.1.3`，AI smoke 实际使用内容包 `AIProfile` 并新增 age/tech/building/unit 日志。
- 阻塞证据：
  - `~/.warfire/smoke/p1d-age-probe-20261215.log`：crossroads Tick `2588` 结束，双方均 `age.2`，未达到 `age.4`。
  - `~/.warfire/smoke/p1d-age-diag-20261215.log`：同 Seed 只读诊断记录首次失败为 Tick `2588`，`event_log[1462]` 为 `MATCH_END:BASE_DESTROYED`，最后命令 `command_log[122]` / `sequence=122` 为玩家 1 的 `ATTACK`；Content Catalog Hash 为 `sha256:0ba3248b5f54ce7976cf0eb8bec89c1d98b31a829e1e77156cdb1c6698bcc8fe`。
  - `~/.warfire/smoke/p1d-age-probe-grand-frontier-20261215.log`：grand frontier Tick `2429` 结束，玩家 2 为 `age.3`、玩家 1 为 `age.2`（升级 `age.3` 剩 71 Tick）。
  - `~/.warfire/smoke/p1d-age-trial-6.log`、`p1d-age-trial-10c.log`、`p1d-age-trial-11.log`：不改变地图/内容数值、仅试验优先时代与采集策略时，双方可到 `age.3`，但地图黄金/食物耗尽后停在 `age.4` 前；无永久 `RESEARCH_TECH`。
  - `~/.warfire/smoke/p1d-economy-audit-20261215.txt`：旧的“最低科技路线”口径下双方到 `age.4` 需食物 `3600`、黄金 `1580`，而 crossroads 可用总量为食物 `3400`、黄金 `1300`（缺口食物 `200`、黄金 `280`）；该口径未计房子、防御军队、攻城工坊和新单位，不能直接实施。
  - `~/.warfire/smoke/p1d-age-budget-audit-20261215.txt`：`tools/check_p1d_age_budget.py` 按“最低时代/科技路线 + 2 房子 + 6 剑士 + 1 重骑 + 1 攻城槌 + 18% margin”复算，每玩家需食物 `2330`、木材 `1470`、黄金 `1040`；当前地图缺口食物 `2099`、木材 `570`、黄金 `1155`，建议地图总量食物 `4900`、木材 `3000`、黄金 `2200`（均匀节点建议 1250/750/1100）。研究/升级时间合计约 `4000` Tick，远小于 `12000` Tick 时限。
- 结论：当前阻塞主因是内容/地图资源预算，而不是研究时间、12000 Tick 时限或纯 AI 节奏；`docs/adr/0012-four-age-economy-budget.md` 已按新脚本修订，并明确地图供给与 AI 节奏（延迟首次进攻、保留最低防御、优先 age.3/4）必须同批验收。批准前不修改 `initial_amount`、不升内容包版本、不降任何门槛；批准后再修改地图数值并重新执行本文件全部门槛。
- 2026-12-15 双端内容/性能采样（不替代四时代闭环门槛）：Android `WARFIRE_RENDER_QA` 为 120 FPS / `19.90` Tick/s，iPhone 11 `WARFIRE_RENDER_QA` 为 60 FPS / `19.99` Tick/s，均为 `ok=true`、`simulation_version=0.1.3`、`entities=19`；证据见 `docs/ENVIRONMENT.md` 与 `docs/PROJECT_LOG.md`。四时代 `run_age_progression_tests.gd` 因资源预算提议未批准而未作为通过项提交；没有用降低门槛、替换地图或关闭迷雾/AI 来换取绿灯。
