# P1-D 验收契约：平衡、性能与四时代闭环

**级别：MUST（P1 单机原型）**  
**执行时机：契约与策略批次完成并获负责人放行后**  
**当前状态：2026-12-16 三档平衡按现有矩阵冻结（不改 AIProfile/内容/阈值）；P1-D 自动化闭环通过；Android 0.2.1 APK 已在 Xiaomi 完成四时代/战斗维修 QA、在 OPPO PFVM10 完成 Replay UI 复测；iPhone 11 当前安装 Release 配置 QA IPA `0dae65cc...` 并完成隐藏退出按钮/旧区域无响应/QA 门禁/进入实战返回大厅自动验证，上一 Debug IPA `ac095967...` 的 Render/Visibility/Age4 UI/P1 Combat/Repair/Local（附加 Zoom/Replay）自动 QA 保留为历史基线；真实手指系统手势退出与生命周期等人工项仍待确认，P1 完整收官仍未勾选；P1 验收日志 `~/.warfire/smoke/p1-ios-release-qa-ci-full-20261215.log` 与 2026-12-16 阶段 4 最新完整门禁 `~/.warfire/smoke/p2p3-stage4-ci-full-20261216.log` 通过**

## 1. 目标

把 P1-B/C 的四时代内容、AI、交互和回放收口为可重复的验收批次，避免测试时临时调整阈值、替换地图、降低 Tick/FPS 或把旧构建证据当作新内容结论。

本契约不冻结最终平衡胜负比例，只冻结“可玩闭环、可复现、性能不退化”的最小门槛；2026-12-16 另行冻结 0.2.1 P1 三档原型定位（不改 Profile/内容/阈值），不改变首发最终平衡仍需另立变更记录并给出固定 Seed 证据的原则。

## 2. 固定输入

- 内容包：`core.base`，当前 `content_version=0.2.1`（Catalog Hash `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913`）。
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

以上是测试执行门槛，不得因当前结果放宽；`0.2.1` 的实测结果见 §9。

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
- 旧 `0.2.0` 内容包或旧 Catalog Hash 的回放必须被拒绝并提示重新录制；当前 `0.2.1` 回放须通过检查点与最终 Hash 对拍。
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

**结论（2026-12-16 更新）：ADR-0012 已批准并落地，三档平衡按现有矩阵冻结（不改 AIProfile/内容/阈值）；P1-D 自动化闭环与 `tools/ci.sh --full` 通过，Android 0.2.1 APK 已完成四时代/战斗维修真机 QA；iPhone 11 当前安装 Release 配置 QA IPA `0dae65cc...` 并完成隐藏退出按钮/旧区域无响应/QA 门禁/进入实战返回大厅自动验证，上一 Debug IPA `ac095967...` 的自动 QA 保留为历史基线；真实手指系统手势退出/生命周期与 raw 双指人工矩阵仍待确认，P1 完整收官仍未勾选。**

### 9.1 ADR-0012 批准与内容/后端落地

- `docs/adr/0012-four-age-economy-budget.md` 状态改为“已批准（2026-12-15 项目负责人批准）”。
- `map.warfire_crossroads`：食物 4×1250=5000、木材 4×750=3000、黄金 2×1100=2200；内容包升至 `0.2.1`，Catalog Hash `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913`。
- `AIProfile` 新增 `minimum_population_buildings`、`minimum_defense_units`、`prioritize_age_progression`、`prefer_latest_age_units`；标准 AI 在推进期保留 2 房/约 6 防御单位、优先时代与树中前置，首次进攻延后到 Tick `9000`，高时代按 ProductionProfile 训练重装骑兵与攻城槌。
- 后端新增 Flyway `V10__refresh_content_catalog_for_p1d_age_budget.sql`；真实 PostgreSQL/Redis 下 `V10` 已应用并完成 `run_backend_dev_smoke.sh` 全链路，日志 `~/.warfire/smoke/p1d-backend-dev-smoke-v10-20261215.log`。
- 预算门禁 `tools/check_p1d_age_budget.py --strict` 已接入 `tools/ci.sh`；strict 结果 `feasible_with_margin=true`，食物/木材/黄金盈余 `101/30/45`，日志 `~/.warfire/smoke/p1d-age-budget-strict-20261215.txt`。

### 9.2 四时代闭环、性能与回放结果

- `run_age_progression_tests.gd`：**83 项通过**；固定 Seed `20261213`、内容 `0.2.1`、crossroads 1v1 在 Tick `10092` 以 `BASE_DESTROYED` 结束，双方均 `age.4`；双方均完成 `stable`/`siege_workshop` 并训练 `heavy_cavalry`/`siege_ram`，无研究死锁；同 Seed 命令回放检查点与最终 Hash 一致，旧 `0.2.0` Catalog Hash 回放被拒绝并提示重录；日志 `~/.warfire/smoke/p1d-age-progression-20261215.log`。
- 双地图 AI smoke（固定 Seed `20261213`、内容 `0.2.1`、20 Tick 预热）：
  - crossroads：Tick `10092` 结束，`searches_per_tick=0.028`、`deferred=0`、p95 `3.279ms`、p99 `8.971ms`、max `24.363ms`；日志 `~/.warfire/smoke/p1d-ai-smoke-crossroads-20261215.log`。
  - grand frontier：Tick `9796` 结束，`searches_per_tick=0.086`、`deferred=0`、p95 `5.050ms`、p99 `6.197ms`、max `23.493ms`；日志 `~/.warfire/smoke/p1d-ai-smoke-grand-frontier-20261215.log`。
- 回放/校验：自动检查点覆盖 `match_start`、`age.2`、`age.3`、`age.4`、建筑完成、主基地摧毁和 `match_end`；回放测试 15 项、Pathfinding 36 项、Battle 100 项通过；**当前 0.2.1 APK 在 OPPO PFVM10 真机上复测 Replay UI**：`Tick 0→49`（1×）→暂停 `55`→4× `257`→暂停 `281`→Seek `916/2172`，并确认回放头为内容 `0.2.1`/Catalog Hash `c516d5d1...`；证据 `~/.warfire/smoke/p1-android-021-replay-20261215/EVIDENCE.md`。
- AI 三档矩阵（Seed `20261213/14/15`、`map.warfire_crossroads`、标准 1V1）：9/9 完成、0 技术失败；`ai.normal` 3/3 通过，每局 Tick `10092`、双方 `age.4`、无研究死锁，双方均建成马厩/攻城工坊并训练重装骑兵/攻城槌；`ai.easy` 固定在 Tick `3348` 结束于双方 `age.3`，`ai.hard` 固定在 Tick `2544` 结束于双方 `age.2`，均无研究死锁且性能预算通过；日志 `~/.warfire/smoke/p1-ai-difficulty-matrix-20261215.log`。2026-12-16 决定冻结上述三档定位（`ai.normal` 标准四时代主线、`ai.easy` 低压力快节奏早期决战、`ai.hard` 更早扩军进攻），不改 AIProfile/内容/阈值。
- 后端 Maven：10 项通过；`tools/run_backend_dev_smoke.sh` 通过；`run_backend_4v4_smoke.sh` 与其余网络/观战/4V4 Smoke 由 `tools/ci.sh --full` 继续防退化。
- 字体：`FONT CHECK PASSED: 498 chars, 121632 bytes, sha256=97a6079c465c0db5d7fceaa488119f6d48daa78d60ca69c7fde325d68a6f059c`。
- 独立构建：Android `game/godot/build/android/lobby-20261215-173501/Warfire.apk`（SHA-256 `8b3a220fc36ffad2fa28c59ab7129262af0a013cf4ceb19228318c58c7b284b3`）；iOS 上一轮 Debug `game/godot/build/ios/lobby-20261215-173519/Warfire.ipa`（SHA-256 `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7`，`com.warfire.game` 0.1.0 (1)）；iOS 当前 Release 配置 QA `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`（SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`，Development 签名，非正式发布包）。
- Android 当前 0.2.1 APK 真机 QA（`8b3a220f...`，Xiaomi）：`WARFIRE_RENDER_QA` `ok=true`（五次 `120 FPS`、`19.9896 Tick/s`、实体 19）；`WARFIRE_VISIBILITY_QA` `ok=true`；四时代 UI QA `ok=true`/5 检查（age.3 `重甲`+`升级第四时代`、age.4 `攻城工程`、`马厩/攻城工坊` 建造、`重装骑兵/攻城槌` 生产）；战斗/维修/引擎内双触点 QA `ok=true`/4 检查（剑士攻击 180→162、住房维修 133→293、缩放 1.3→2.4 锚点漂移 0.0）；证据 `~/.warfire/smoke/p1d-android-qa-20261215/EVIDENCE.md`。
- **历史：** Android 旧 `037b1d00...` APK 补测（来源 `0f9e37e`，非 0.2.1 包）：`WARFIRE_RENDER_QA` `ok=true`（FPS 118–121）、`WARFIRE_VISIBILITY_QA` `ok=true`、Replay 真机复测 `Tick 0→51→59→267→597`；证据 `~/.warfire/smoke/android-p1-supplement-20261215/EVIDENCE.md`，不替代当前 0.2.1 APK 结果。

### 9.3 未完成项与限制

- 当前 0.2.1 APK 已在 Xiaomi 完成四时代 UI/战斗/维修程序化真机 QA，并在 OPPO PFVM10 完成 Replay UI 1×/暂停/4×/Seek 真机复测；`adb shell sendevent` 注入内核级双指被 SELinux 拒绝（`raw-pinch-injection-attempt.log`），因此 **raw two-finger 人工复测仍待补**，不得把引擎内双触点事件写成 raw 触摸通过。小屏/大字号“更多”专项未执行。
- iPhone 11 当前已 fresh uninstall 后安装 Release 配置 QA IPA `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`（SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`，Development 签名，非正式发布包）；冷启动大厅、隐藏“退出 App”按钮、旧退出区域无响应/无 `OS.kill`、QA flag/环境变量/文件桥门禁、进入实战并退出返回大厅自动验证通过（证据 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`）。真实手指系统手势退出、Debug/Release 生命周期/退出确认、raw 双指、小屏或大字号“更多”等人工项仍待项目负责人确认。
- 上一轮 0.2.1 Debug IPA `ac095967...` 的自动 QA（Render/Visibility/Age4 UI/P1 Combat/Repair/Local，附加 Zoom/Replay，证据 `~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md`）与旧 Debug IPA `22d83b94...` 的 2026-12-15 人工验收（`~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md`）分别保留为历史基线/旧包记录，不覆盖当前 Release QA 包。
- iOS Release 配置 QA 包的隐藏退出按钮、旧区域无响应、QA 门禁与进入实战并返回大厅已自动通过；正式 Distribution 发布包、商店配置与真实手指系统手势退出仍待后续/人工确认。
- 当前 P1 未完成项：真实手指系统手势退出、真实手指生命周期/退出确认、raw 双指硬件矩阵、小屏/大字号“更多”按钮；三档平衡已于 2026-12-16 冻结（`ai.normal` 四时代主线、`ai.easy`/`ai.hard` 早期决战；不改 Profile/内容/阈值）。详见 `P1_ACCEPTANCE_REPORT.md`。
- 新增 Debug QA 入口：`WARFIRE_AGE4_UI_QA=1` 或 `user://warfire_age4_ui_qa.flag`（四时代科技/升级/建造/生产 UI 截图），`WARFIRE_P1_COMBAT_UI_QA=1` 或 `user://warfire_p1_combat_ui_qa.flag`（剑士攻击、受损建筑维修前后、引擎内双触点缩放）；两者均以 `OS.is_debug_build()` 门禁，Release 不启用。
- 2026-12-15 在 P1-D 提交后的干净工作区执行 `tools/ci.sh --full`：✅ `CI FULL PASSED`（含全部 Godot 测试、双地图 AI smoke、Maven、网络/4V4/观战 Smoke、Backend dev/4V4 全链路），日志 `~/.warfire/smoke/p1d-four-age-ci-full-20261215.log`；首次提交 `41e4677` 的通过日志备份为 `~/.warfire/smoke/p1d-four-age-ci-full-41e4677-20261215.log`。2026-12-16 Release QA 门禁修复日志为 `~/.warfire/smoke/p1-ios-release-qa-ci-full-20261215.log`（`CI FULL PASSED`）；阶段 4 最新全量日志为 `~/.warfire/smoke/p2p3-stage4-ci-full-20261216.log`（`CI FULL PASSED`，含本机 UDP 弱网代理 Smoke）。
