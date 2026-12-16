# P1 可体验版收官验收报告

**日期：** 2026-12-15（2026-12-16 平衡冻结更新）
**验收基线：** 上一轮自动验收基线 `8309297`，Release QA 门禁修复见 `aa6f772`；2026-12-16 仅冻结三档平衡与文档状态，不改产品代码、内容包、AIProfile、阈值或现有 APK/IPA。
**结论：** P1 自动化闭环、Android 0.2.1 主要真机 QA、上一轮 iOS 0.2.1 Debug IPA 自动 QA 与当前 Release 配置 QA IPA 自动门禁通过（2026-12-16 阶段 4 已在 iPhone 11 恢复安装 Release QA 并冷启动至正常大厅）；AI 三档矩阵已按当前结果冻结（`ai.normal` 四时代主线，`ai.easy`/`ai.hard` 早期决战）；iOS 真实手指系统手势退出、真实手指生命周期/退出确认、raw 双指硬件矩阵、小屏/大字号“更多”等人工项仍未完成，**P1 完整收官尚未勾选**。

## 1. 版本与产物

| 项目 | 当前值 |
|---|---|
| 内容包 | `core.base`，`0.2.1`，60 个文件 |
| Catalog Hash | `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913` |
| `simulation_version` | `0.1.3` |
| 协议版本 | `1` |
| Android APK | `game/godot/build/android/lobby-20261215-173501/Warfire.apk` |
| APK SHA-256 | `8b3a220fc36ffad2fa28c59ab7129262af0a013cf4ceb19228318c58c7b284b3` |
| Android 包名/版本 | `com.warfire.game` / versionCode `1` / versionName `0.1.0` |
| iOS Debug IPA（上一轮自动 QA 基线） | `game/godot/build/ios/lobby-20261215-173519/Warfire.ipa` |
| Debug IPA SHA-256 | `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7` |
| iOS Release 配置 QA IPA（当前安装） | `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa` |
| Release QA IPA SHA-256 | `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0` |
| iOS 包名/版本 | `com.warfire.game` / `0.1.0 (1)`；Release QA 为 Development 签名，非正式发布包 |
| iOS 0.2.1 真机安装 | ✅ iPhone 11 当前 fresh uninstall 后安装 Release QA IPA，`Documents` 为空；自动门禁/进入实战/返回大厅通过；系统手势真实手指退出待人工；上一轮 Debug IPA 自动 QA 作为历史基线保留 |
| 字体 | 498 chars，121632 bytes，sha256 `97a6079c465c0db5d7fceaa488119f6d48daa78d60ca69c7fde325d68a6f059c` |

本轮没有修改内容包、AIProfile、Catalog Hash、后端迁移、P1-D 门槛、研究/升级时间、12000/18000 Tick 时限、缩放、小地图或网络协议。产品脚本修改仅为 Debug/Release QA 门禁与启动诊断日志（`battle_controller.gd`、`battlefield_view.gd`、`replay_controller.gd`、`network_roster_client.gd`、`godot_runtime_bridge.gd`、`Boot.gd`）；新增 `run_release_qa_gate_tests.gd` 与 `tools/build_ios_release_qa_ipa.sh`，并重建 Release 配置 QA IPA（未重建 Android APK 或 Debug IPA）。

## 2. 自动化验证

上一轮基线全量门禁日志：`~/.warfire/smoke/p1d-four-age-ci-full-20261215.log`，结论 `CI FULL PASSED`。

本轮 Release QA 门禁修复与脚本落盘后的全量门禁日志：`~/.warfire/smoke/p1-ios-release-qa-ci-full-20261215.log`，结论 `CI FULL PASSED`。

| 门禁/测试 | 结果 |
|---|---|
| Schema / 模板 / 负向用例 | 22 schemas、16 templates、5 negative cases 通过 |
| 内容包 / 漂移检查 / 预算 `--strict` | `CONTENT PACK VALIDATION PASSED`、无漂移、预算通过 |
| 字体 `--check` | `FONT CHECK PASSED: 498 chars, 121632 bytes` |
| Simulation | 65 |
| Formation | 16 |
| Movement | 10 |
| Time Limit | 24 |
| User Settings | 5 |
| Lobby | 69 |
| Safe Area | 9 |
| Battle Integration | 100 |
| Release QA Gate | 12 |
| Input Gesture | 62 |
| Visibility | 61 |
| Technology Tree | 22 |
| Age Progression | 83 |
| Grand Frontier | 29 |
| Replay Playback | 15 |
| Protocol | 12 |
| Join Ticket | 7 |
| Network Snapshot | 17 |
| Command Event Routing | 7 |
| Pathfinding | 36 |
| Combat Targeting | 17 |
| Godot Runtime Bridge | 通过 |
| Maven | 10 项通过 |
| Network / 4V4 / Spectator / Battle 4V4 / Backend dev / Backend 4V4 Smoke | 全部通过 |

双地图 AI smoke（固定 Seed `20261213`、内容 `0.2.1`、20 Tick 预热）：

| 地图 | 结束 Tick | 时代 | `searches_per_tick` | `deferred` | p95 / p99 / max |
|---|---:|---|---:|---:|---|
| `map.warfire_crossroads` | 10092 | 双方 `age.4` | 0.028 | 0 | 3.252 / 8.842 / 17.874 ms |
| `map.warfire_grand_frontier` | 9796 | 双方 `age.4` | 0.086 | 0 | 4.967 / 6.143 / 23.971 ms |

说明：Tick 时间随运行环境波动；本表引用上述最终全量门禁日志，历史单次日志中的数值仅作对照，均满足 `p95 < 40ms`、`p99 < 50ms`、`max < 100ms` 门槛。

## 3. Android 0.2.1 真机证据

### 3.1 Xiaomi 25019PNF3C（Android 17 / API 37）

证据目录：`~/.warfire/smoke/p1d-android-qa-20261215/EVIDENCE.md`。

- `WARFIRE_RENDER_QA`：`ok=true`；五次采样均 `120 FPS`，Tick Rate `19.9896/s`，Tick `160`，实体 `19`。
- `WARFIRE_VISIBILITY_QA`：`ok=true`。
- 四时代 UI QA：`ok=true`，5/5；覆盖 age.3 `重甲` / `升级第四时代`、age.4 `攻城工程`、`马厩/攻城工坊` 建造、`重装骑兵/攻城槌` 生产。
- 战斗/维修/引擎内双触点 QA：`ok=true`，4/4；剑士攻击 HP `180→162`，住房维修 HP `133→293`，缩放 `1.3→2.4` 锚点漂移 `0.0`。
- raw `adb shell sendevent` 注入内核级双指被 SELinux 拒绝（`raw-pinch-injection-attempt.log`）；**真实手指 raw 双指矩阵仍待人工**。

### 3.2 OPPO PFVM10（Android 12 / API 31）— 本轮 0.2.1 Replay UI 复测

证据目录：`~/.warfire/smoke/p1-android-021-replay-20261215/EVIDENCE.md`。

- 安装同一 0.2.1 APK（SHA `8b3a220f...`），在设备上实际运行一局强硬 AI 本地对局，`01:48` 后主基地被摧毁并生成当前版本回放。
- 回放文件 `local_match_replay.json`：`content_version=0.2.1`、Catalog Hash `c516d5d1...`、`simulation_version=0.1.3`、Seed `20261213`、66 条命令、10 个检查点，`match_end` 在 Tick `2172`。
- Replay UI：载入 `Tick 0 / 2172` → 1× 约 2.5 秒到 `Tick 49` → 暂停保持 `Tick 55` → 切 `4×` 后推进至 `Tick 257` → 暂停 `Tick 281` → 拖动进度条 Seek 到 `Tick 916 / 2172`。
- 横屏/安全区：viewport `1600×720`，left inset `64`，safe rect `1536×720`，Battle 与 Replay 均打印 `WARFIRE_SAFE_AREA`；日志无 `FATAL EXCEPTION` / `AndroidRuntime`。
- 结论：**高帧率 Replay 卡在 0 的问题在当前 0.2.1 APK 上复测通过**。本项使用 ADB 注入设备触控事件，不是人工手指，也不是引擎内 QA 钩子。
- 未执行：小屏/大字号操作栏“更多”专项（当前设备为 1600×720 逻辑横屏）；raw 双指硬件矩阵仍待人工。

## 4. AI 三档难度/平衡矩阵（2026-12-16 已冻结）

运行命令：

```bash
WARFIRE_MATRIX_SEEDS=20261213,20261214,20261215 \
  tools/run_ai_difficulty_matrix.sh
```

日志：`~/.warfire/smoke/p1-ai-difficulty-matrix-20261215.log`。
范围：`map.warfire_crossroads`、标准 1V1、Seed `20261213/20261214/20261215`、`ai.easy`/`ai.normal`/`ai.hard`；共 **9/9 局完成、0 技术失败、`ai.normal` 门禁 3/3 通过**。全部 9 局结束原因均为 `BASE_DESTROYED`，均无 `RESEARCH_TECH` 死锁，`deferred=0`，p95/p99/max 均在预算内。

| 难度 | Seed | 结束 Tick / 原因 | 胜者 | 双方时代 | 首次进攻（profile） | 最长研究 Tick | p95 / p99 / max | 死锁 / deferred | `normal` 门禁 |
|---|---|---:|---:|---|---|---:|---|---|---|
| `ai.easy` | 20261213 | 3348 / `BASE_DESTROYED` | 2 | age.3 / age.3 | 2221（900） | 899 / 899 | 2.219 / 2.998 / 9.220 ms | 否 / 0 | N/A |
| `ai.easy` | 20261214 | 3348 / `BASE_DESTROYED` | 2 | age.3 / age.3 | 2221（900） | 899 / 899 | 2.365 / 3.218 / 10.032 ms | 否 / 0 | N/A |
| `ai.easy` | 20261215 | 3348 / `BASE_DESTROYED` | 2 | age.3 / age.3 | 2221（900） | 899 / 899 | 2.416 / 3.253 / 10.335 ms | 否 / 0 | N/A |
| `ai.normal` | 20261213 | 10092 / `BASE_DESTROYED` | 1 | age.4 / age.4 | 9001（9000） | 1199 / 1199 | 3.421 / 9.138 / 15.312 ms | 否 / 0 | ✅ |
| `ai.normal` | 20261214 | 10092 / `BASE_DESTROYED` | 1 | age.4 / age.4 | 9001（9000） | 1199 / 1199 | 3.509 / 9.448 / 15.524 ms | 否 / 0 | ✅ |
| `ai.normal` | 20261215 | 10092 / `BASE_DESTROYED` | 1 | age.4 / age.4 | 9001（9000） | 1199 / 1199 | 3.567 / 9.613 / 15.580 ms | 否 / 0 | ✅ |
| `ai.hard` | 20261213 | 2544 / `BASE_DESTROYED` | 2 | age.2 / age.2 | 1201（240） | 834 / 624 | 2.651 / 5.029 / 12.348 ms | 否 / 0 | N/A |
| `ai.hard` | 20261214 | 2544 / `BASE_DESTROYED` | 2 | age.2 / age.2 | 1201（240） | 834 / 624 | 2.688 / 5.122 / 12.439 ms | 否 / 0 | N/A |
| `ai.hard` | 20261215 | 2544 / `BASE_DESTROYED` | 2 | age.2 / age.2 | 1201（240） | 834 / 624 | 2.808 / 5.212 / 12.898 ms | 否 / 0 | N/A |

三 Seed 的结束 Tick、时代、最终资源/科技/建筑/单位和节奏完全一致；最终状态 Hash 随 Seed 变化，符合 Seed 参与权威状态的要求。

### 4.1 各难度最终权威状态（Seed 20261213；Seed 20261214/15 同结构）

- `ai.easy` P1：`age.3`，正在研究 `tech.core.heavy_armor`（剩余 52 Tick）；已学科技 `tech.core.drill`、`tech.core.improved_tools`；最终建筑 `building.core.barracks:1`、`building.core.house:2`、`building.core.stable(building):1`（已完成兵营 1、住房 2）；最终单位 `unit.core.swordsman:5`、`unit.core.villager:3`；累计训练 `unit.core.swordsman:13`、`unit.core.villager:8`；余量 食物 `500` / 黄金 `760` / 木材 `770`；累计采集 食物 `2500` / 黄金 `1100` / 木材 `1500`。
- `ai.easy` P2：`age.3`，研究为空；已学科技 `tech.core.drill`、`tech.core.heavy_armor`、`tech.core.improved_tools`；最终建筑 `building.core.barracks:1`、`building.core.house:2`、`building.core.main_base:1`、`building.core.stable:1`；最终单位 `unit.core.swordsman:6`、`unit.core.villager:3`；累计训练 `unit.core.swordsman:13`、`unit.core.villager:9`；余量 食物 `40` / 黄金 `150` / 木材 `750`；累计采集 食物 `2150` / 黄金 `560` / 木材 `1500`。
- `ai.normal` P1：`age.4`，研究为空；已学科技 `tech.core.drill`、`tech.core.heavy_armor`、`tech.core.improved_tools`；最终建筑 `building.core.barracks:1`、`building.core.house:2`、`building.core.main_base:1`、`building.core.stable:1`（已完成兵营 1、住房 3、马厩 1、攻城工坊 1）；最终单位 `unit.core.heavy_cavalry:1`、`unit.core.siege_ram:2`、`unit.core.swordsman:4`、`unit.core.villager:4`；累计训练 `unit.core.heavy_cavalry:2`、`unit.core.siege_ram:2`、`unit.core.swordsman:6`、`unit.core.villager:10`；余量 食物 `100` / 黄金 `60` / 木材 `30`；累计采集 食物 `2500` / 黄金 `1100` / 木材 `1500`。
- `ai.normal` P2：`age.4`，研究为空；已学科技 `tech.core.drill`、`tech.core.heavy_armor`、`tech.core.improved_tools`；最终建筑 `building.core.barracks:1`、`building.core.house:3`、`building.core.siege_workshop:1`、`building.core.stable:1`（全部已完成）；最终单位 `unit.core.archer:1`、`unit.core.siege_ram:2`、`unit.core.swordsman:4`、`unit.core.villager:10`；累计训练 `unit.core.archer:1`、`unit.core.heavy_cavalry:2`、`unit.core.siege_ram:2`、`unit.core.swordsman:5`、`unit.core.villager:7`；余量 食物 `300` / 黄金 `60` / 木材 `5`；累计采集 食物 `2480` / 黄金 `1100` / 木材 `1500`。
- `ai.hard` P1：`age.2`，正在升级 `age.3`（剩余 66 Tick）；已学科技 `tech.core.drill`、`tech.core.improved_tools`；最终建筑 `building.core.barracks:1`、`building.core.house:3`；最终单位 `unit.core.swordsman:7`、`unit.core.villager:12`；累计训练 `unit.core.swordsman:10`、`unit.core.villager:10`；余量 食物 `810` / 黄金 `940` / 木材 `960`；累计采集 食物 `2500` / 黄金 `1100` / 木材 `1500`。
- `ai.hard` P2：`age.2`，正在升级 `age.3`（剩余 276 Tick）；已学科技 `tech.core.drill`、`tech.core.improved_tools`；最终建筑 `building.core.barracks:1`、`building.core.house:3`、`building.core.main_base:1`；最终单位 `unit.core.archer:1`、`unit.core.swordsman:7`、`unit.core.villager:11`；累计训练 `unit.core.archer:1`、`unit.core.swordsman:9`、`unit.core.villager:14`；余量 食物 `110` / 黄金 `880` / 木材 `955`；累计采集 食物 `1920` / 黄金 `1040` / 木材 `1500`。

### 4.2 资源 / 采集 / 生产曲线摘要

下表摘录 Seed `20261213` 的关键里程碑；完整每 500 Tick 与结束 Tick 的双方曲线（204 条 `MATRIX CURVE`）及 18 条 `MATRIX FINAL` 原始记录见矩阵日志。

| 难度 | Tick | P1：时代 / 军队 / 累计采集（食/木/金） / 累计训练 | P2：时代 / 军队 / 累计采集（食/木/金） / 累计训练 |
|---|---:|---|---|
| `ai.easy` | 1000 | age.1 / 2 / 1230/1300/0 / 剑士2、农民4 | age.1 / 2 / 610/1300/0 / 剑士2、农民4 |
| `ai.easy` | 2000 | age.2 / 7 / 2500/1500/820 / 剑士7、农民4 | age.2 / 7 / 1730/1500/300 / 剑士7、农民4 |
| `ai.easy` | 3000 | age.3 / 6 / 2500/1500/1100 / 剑士12、农民6 | age.3 / 6 / 2080/1500/550 / 剑士12、农民7 |
| `ai.normal` | 1500 | age.2 / 4 / 2500/1500/370 / 剑士4、农民7 | age.2 / 4 / 1120/1500/150 / 弓兵1、剑士3、农民7 |
| `ai.normal` | 3000 | age.3 / 6 / 2500/1500/1100 / 剑士6、农民7 | age.3 / 6 / 2480/1500/1100 / 弓兵1、剑士5、农民7 |
| `ai.normal` | 6000 | age.4 / 10 / 2500/1500/1100 / 重装骑兵2、攻城槌2、剑士6、农民7 | age.4 / 10 / 2480/1500/1100 / 弓兵1、重装骑兵2、攻城槌2、剑士5、农民7 |
| `ai.hard` | 1000 | age.1 / 3 / 1370/1360/0 / 剑士3、农民5 | age.1 / 3 / 670/1360/0 / 剑士3、农民5 |
| `ai.hard` | 2000 | age.2 / 4 / 2500/1500/1100 / 剑士7、农民10 | age.2 / 5 / 1760/1500/540 / 弓兵1、剑士6、农民11 |

### 4.3 发现

1. **`ai.normal` 仍满足 P1-D**：三 Seed 均在 Tick `10092` 结束、双方 `age.4`、不超过 `12000` Tick；双方均完成 `stable` 和 `siege_workshop` 并训练 `heavy_cavalry`、`siege_ram`。以 Seed `20261213` 为例：P1 最终有 `heavy_cavalry:1 + siege_ram:2`，P2 有 `siege_ram:2`；双方训练记录都包含 `heavy_cavalry:2`、`siege_ram:2`。
2. **`ai.easy` 仍偏早期决战**：三 Seed 都在 Tick `3348` 结束于双方 `age.3`，没有进入 `age.4`。当前 Profile 的 `prioritize_age_progression=false`、`minimum_defense_units=0`、`first_attack_tick=900`，因此只能作为低压力早期对局，不是四时代展示局。
3. **`ai.hard` 更早决战**：三 Seed 都在 Tick `2544` 结束，双方仅到 `age.2`（P1/P2 在结束时分别还差 66/276 Tick 完成 `age.3`）。当前 Profile 的 `first_attack_tick=240`、`prioritize_age_progression=false`、`minimum_defense_units=0` 直接导致快速进攻。
4. **平衡冻结决定（2026-12-16）**：按当前三档矩阵冻结定位，不改 AIProfile、内容、阈值或现有 APK/IPA：`ai.normal` 为标准四时代 P1-D 主线（3 Seed 均在 Tick `10092` 结束、双方 `age.4`、无研究死锁、性能预算通过）；`ai.easy` 为低压力快节奏早期决战（约 Tick `3348` / 双方 `age.3`），不承担四时代展示职责；`ai.hard` 为更早扩军/进攻的早期决战（约 Tick `2544` / 双方 `age.2`），保持与 `normal` 的节奏差异。矩阵原始结果保留为证据。

## 5. iOS 0.2.1 真机自动 QA、Release QA 与人工复检清单

### 5.1 当前 Release 配置 QA IPA 真机自动验证（当前安装）

- 当前安装产物：`game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`，SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`；Xcode `Release`/`--export-release`、`com.warfire.game`、`0.1.0 (1)`、arm64、Apple Development、Profile `WarfireGame_Development_iPhone11`；**Development 签名的 Release 配置 QA 包，不是正式发布包**。
- 设备与安装：iPhone 11（UDID `00008030-0009203A263B402E`，iOS 27.2.1 Build `24B156`）fresh uninstall 后安装，安装后 `Documents` 为空；`codesign --verify --deep --strict`、Info.plist、Profile（UUID `bc54b8df-19e6-447e-bfec-cd7832854311`、target device match、`get-task-allow=true`）与无旧宿主校验通过。
- 冷启动与 Release 判定：大厅正常显示，横屏、安全区与中文文案正常，无崩溃；`project.godot` 的 `warfire/debug_exit_button=true` 下大厅不显示“退出 App”按钮，构成 `OS.is_debug_build()==false` 的运行时行为检查（iOS 27 `devicectl --console` 不转发 GDScript stdout，未声称采集到文本日志）。
- 退出按钮边界：按上一版 Debug 大厅“退出 App”按钮的物理位置在当前 `rot90` 方向映射下点击，点击前后截图哈希均为 `6b3ddf4a...a32d9`，未出现确认层、未调用 `OS.kill`、应用持续运行。
- QA 负向门禁：写入 `render/zoom/visibility/age4/p1 combat/ai perf/runtime probe` 7 个 flag 与 `warfire_debug_map.txt`，以及三组 QA 环境变量（Render/Zoom/Visibility/AI Perf/Probe/Debug Map；Local/Replay/Age4/P1/Time Limit/Auto Start；Capture/No Focus Pause/Replay Path/Test Skip/End Match）和 Network QA/Trace/Client Trace + `WARFIRE_IOS_*` 文件桥变量，Release 下均不生效、无 QA 结果文件、无 bridge event、无异常退出。
- 战斗闭环：点击“进入游戏”显示 Battle 准备层，点击“开始作战”进入实际战场（横屏/安全区/中文 HUD/计时），点击顶部“退出”返回大厅，截图与冷启动大厅一致，进程存活；系统崩溃日志无本轮 Warfire 崩溃。
- 证据归档：`~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`（包含构建、安装、截图、负向检查与 `Warfire-release-qa-20261215-232751.ipa` 副本）。2026-12-16 阶段 4 再次对 iPhone 11 fresh uninstall/install，无环境变量冷启动至正常大厅（PID `7658`，截图 `release-qa-lobby.png`，SHA-256 `6b3ddf4a...a32d9`），证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`；真实手指系统手势退出仍待项目负责人确认。
- 基线边界：上一版设备已安装 Debug IPA `ac095967...` 仍对应旧基线包（Debug 默认 QA 行为不变、未重建/未重装）；本轮修改仅增加 Release 门禁与 Boot 诊断日志。已另做 `/tmp` Debug 构建兼容检查，输出 `iOS DEBUG IPA PASSED`，但不作为设备验收包或覆盖历史证据。

### 5.2 上一轮 Debug IPA 真机自动 QA（历史基线，已被 Release QA 替换安装）

- 上一轮 Debug IPA：`game/godot/build/ios/lobby-20261215-173519/Warfire.ipa`，SHA-256 `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7`；已在 iPhone 11 校验 SHA、fresh uninstall 后安装，安装后 `Documents` 为空。该证据保留；随后由上述 Release QA IPA 验证，2026-12-16 联调期间曾由 LAN Debug QA IPA `bd991ee...` 替换安装，阶段 4 已恢复 Release QA。
- Info.plist / codesign / Profile：`com.warfire.game`、`0.1.0 (1)`、arm64、仅横屏、`UIRequiresFullScreen=true`、`UIStatusBarHidden=true`；`codesign --verify --deep --strict` 通过；Profile `WarfireGame_Development_iPhone11`（UUID `bc54b8df-19e6-447e-bfec-cd7832854311`、target device match、`get-task-allow=true`）；无旧 `uni-app-x` / UTS / DCloud 标记。
- 冷启动大厅：`devicectl` 冷启动正常并保持进程存活，截图 `~/.warfire/smoke/p1-ios-021-recheck-20261215/01-ios-lobby-0.2.1.png`（`1792×828` 横屏）确认中文标题、难度、按钮、安全区与布局正常；系统崩溃日志没有该次会话的 Warfire 崩溃记录。
- 自动 QA 执行方式：均由 `devicectl` 注入环境变量启动，Boot 大厅通过 CoreDevice HID 自动点击“进入游戏”，由 Battle hook 执行；全部 `ok=true`。Debug QA 写结果后通过 `OS.kill` 结束，`devicectl` 的 signal 9 / 退出码 1 是预期退出，不是崩溃。证据目录：`~/.warfire/smoke/p1-ios-021-recheck-20261215/`。

| 自动 QA（Debug 基线） | 结果 |
|---|---|
| Render | `ok=true`；5 次均 `60 FPS`；Tick Rate `19.9985/s`；Tick `160`；实体 `19`；`simulation_version=0.1.3` |
| Visibility | `ok=true`；`own_base=[8,8]`、`enemy_base=[39,39]`、`scout_id=19`；未知/当前可见/已探索 3 张截图 |
| Age4 UI | `ok=true`；`checks=5`、`failures=[]`；age.3 科技/升时代、age.4 攻城工程、马厩/攻城工坊、重装骑兵/攻城槌 5 张截图 |
| P1 Combat/Repair | `ok=true`；`checks=4`、`failures=[]`；`input_path=in_engine_two_touch_events`；攻击、维修前后、引擎内双触点缩放 5 张截图 |
| Local QA | `ok=true`；`tick=25`、`ai_difficulty=easy`、`failures=[]`；11 张截图；`settings.json` 持久化 easy |
| Zoom（附加） | `ok=true`；viewport `[1558,720]`、`min_zoom=0.73075`、`max_zoom=2.4`；地图角点/AABB 边界 12 张截图 |
| Replay（附加） | `ok=true`；`max_tick=120`、`tick=60`、`speed=4×`、`failures=[]`；开始/中点 2 张截图 |

- 上述是**程序化/自动 QA**：Render/Visibility/Age4 UI/Local/Replay 为自动场景验证，P1 Combat/Repair 的缩放是 `in_engine_two_touch_events` 引擎内双触点，Zoom QA 是程序化相机验证，均不是真实硬件 raw 双指手势。
- 上一版 Debug IPA `22d83b94...` 的项目负责人 2026-12-15 人工验收记录仍有效，但**只对应旧 hash**，不能覆盖 `ac095967...` 或当前 Release QA 包；记录保留在 `~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md`。

### 5.3 项目负责人逐项人工复检清单（当前 Release QA 包已安装）

1. **当前 Release QA 包系统手势退出**：用真实手指执行系统手势退出/结束 App，确认进程正常结束；隐藏“退出 App”按钮与旧按钮区域无响应已由自动检查覆盖，不写成人工通过。
2. **当前 Release QA 包体验**：真实手指从大厅进入游戏、开始作战、比赛内退出返回大厅；观察横屏、安全区、中文文案；如遇到异常记录步骤/截图/日志。
3. **Debug QA 基线人工项（如需在 Debug 包复测）**：真实手指前后台 5 分钟暂停/恢复、iOS Debug 大厅退出二次确认“取消/确定”、音频恢复；raw 双指缩放 min/max 与四角锚点/单指拖动不误触；小屏/大字号操作栏“更多”专项。iPhone 11 当前原生面板 `828×1792 @2x`（横屏 `896×414pt`），`local_qa_action_overflow.png` 中动作栏未溢出；小屏项若设备尺寸不足，明确标为待小屏专项。
4. **正式发布边界**：正式 Bundle ID、Distribution 签名、App Store 配置和正式 Release 包未构建，发布阶段另行处理。

项目负责人未确认前，不将上述真实手指系统手势退出写成通过，也不勾选 P1 完整收官。

## 6. 当前 P1 状态表

| 项目 | 状态 |
|---|---|
| 内容 0.2.1、四时代自动化与双地图 AI smoke | ✅ 通过 |
| 全量本地门禁（Release QA 门禁修复后） | ✅ `CI FULL PASSED`（日志 `~/.warfire/smoke/p1-ios-release-qa-ci-full-20261215.log`） |
| Android 0.2.1 APK：Render / Visibility / 四时代 UI / 战斗维修 | ✅ 通过（Xiaomi） |
| Android 0.2.1 Replay UI 1× / 暂停 / 4× / Seek | ✅ 通过（OPPO PFVM10，ADB 设备触控） |
| AI 三档矩阵 | ✅ 9 局完成；已冻结：`ai.normal` 3/3 四时代主线（Tick 10092、双方 age.4），`ai.easy` 约 Tick 3348/双方 age.3 低压力早期决战，`ai.hard` 约 Tick 2544/双方 age.2 更早扩军进攻 |
| iOS 上一 Debug IPA 安装、冷启动大厅与自动 QA（Render/Visibility/Age4 UI/P1 Combat/Repair/Local + Zoom/Replay） | ✅ 通过（iPhone 11，历史基线证据 `~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md`） |
| iOS 当前 Release 配置 QA IPA 构建/安装/隐藏退出按钮/旧区域无 `OS.kill`/QA flag 与环境变量门禁/进入实战并返回大厅 | ✅ 通过（iPhone 11，证据 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`） |
| iOS Release 配置 QA 包真实手指系统手势退出 | ⏳ 待项目负责人人工确认 |
| iOS 真实手指生命周期/退出确认/前后台/音频/安全区/横屏/中文文案 | ⏳ 待项目负责人人工复检（Debug 基线包；不得以自动检查代替） |
| raw 双指硬件矩阵 | ⏳ 待人工 |
| 小屏/大字号“更多”按钮 | ⏳ 待人工/专项设备 |
| iOS 正式 Distribution Release 包/商店配置 | ⏳ 未开始（发布阶段处理） |
| 平衡冻结 | ✅ 2026-12-16 已冻结（不改内容/AIProfile/阈值/现有 APK·IPA） |

**P1 完整收官仍未勾选：三档平衡已冻结，剩余阻塞为真实手指人工项（当前 Release QA 包系统手势退出、Debug/Release 生命周期/退出确认、raw 双指、小屏/大字号“更多”等）；本轮自动 QA 与 HID 注入不等同于项目负责人真实手指确认。**
