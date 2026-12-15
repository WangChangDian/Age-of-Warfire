# P1 可体验版收官验收报告

**日期：** 2026-12-15
**验收基线：** `0d9ad66`（产品导出代码/内容自 `df2c524` 未变；本轮仅完成 iPhone 11 真机复检与文档归档）
**结论：** P1 自动化闭环、Android 0.2.1 主要真机 QA 与 iOS 0.2.1 自动 QA 通过；AI 三档矩阵已补齐；iOS 0.2.1 真实手指生命周期/退出确认、raw 双指硬件矩阵、小屏/大字号“更多”、iOS Release 隐藏退出按钮和平衡冻结仍未完成，**P1 完整收官尚未勾选**。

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
| iOS Debug IPA | `game/godot/build/ios/lobby-20261215-173519/Warfire.ipa` |
| IPA SHA-256 | `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7` |
| iOS 包名/版本 | `com.warfire.game` / `0.1.0 (1)`，local-only Debug |
| iOS 0.2.1 真机安装 | ✅ iPhone 11 校验 SHA 后 fresh uninstall 再安装成功；冷启动大厅与自动 QA 通过；真实手指待人工 |
| 字体 | 498 chars，121632 bytes，sha256 `97a6079c465c0db5d7fceaa488119f6d48daa78d60ca69c7fde325d68a6f059c` |

本轮没有修改内容包、AIProfile、Catalog Hash、后端迁移、P1-D 门槛、研究/升级时间或 12000/18000 Tick 时限，也没有修改缩放、小地图或网络协议，因此没有重建 APK/IPA；当前产物仍对应 `df2c524` 的 0.2.1 导出内容。

## 2. 自动化验证

基线提交后的全量门禁日志：`~/.warfire/smoke/p1d-four-age-ci-full-20261215.log`，结论 `CI FULL PASSED`。

本轮文档与诊断脚本落盘后的复跑日志：`~/.warfire/smoke/p1-acceptance-ci-full-20261215.log`，同样以 `CI FULL PASSED` 结束。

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

## 4. AI 三档难度/平衡矩阵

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
4. **本轮不修改 Profile/内容/阈值**。是否要让 easy/hard 也能展示四时代，需下一轮由项目负责人决定：可以明确保留“低难度/高难度偏早期决战”的产品定位，也可以在批准后为各难度分别设计时代优先、防御与首次进攻参数，不能只改 `ai.normal` 或降低门槛。

## 5. iOS 0.2.1 真机自动 QA 与项目负责人人工复检清单

- 当前 0.2.1 Debug IPA：`game/godot/build/ios/lobby-20261215-173519/Warfire.ipa`，SHA-256 `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7`；已在连接中的 iPhone 11（UDID `00008030-0009203A263B402E`，iOS 27.2.1 Build `24B156`）校验 SHA 后执行 fresh uninstall 并安装成功，安装后 `Documents` 为空。
- Info.plist / codesign / Profile：`com.warfire.game`、`0.1.0 (1)`、arm64、仅横屏、`UIRequiresFullScreen=true`、`UIStatusBarHidden=true`；`codesign --verify --deep --strict` 通过；Profile `WarfireGame_Development_iPhone11`（UUID `bc54b8df-19e6-447e-bfec-cd7832854311`、target device match、`get-task-allow=true`）；无旧 `uni-app-x` / UTS / DCloud 标记。
- 冷启动大厅：`devicectl` 冷启动正常并保持进程存活，截图 `~/.warfire/smoke/p1-ios-021-recheck-20261215/01-ios-lobby-0.2.1.png`（`1792×828` 横屏）确认中文标题、难度、按钮、安全区与布局正常；系统崩溃日志没有本次会话的 Warfire 崩溃记录。
- 自动 QA 执行方式：均由 `devicectl` 注入环境变量启动，Boot 大厅通过 CoreDevice HID 自动点击“进入游戏”，由 Battle hook 执行；全部 `ok=true`。Debug QA 写结果后通过 `OS.kill` 结束，`devicectl` 的 signal 9 / 退出码 1 是预期退出，不是崩溃。证据目录：`~/.warfire/smoke/p1-ios-021-recheck-20261215/`。

| 自动 QA | 结果 |
|---|---|
| Render | `ok=true`；5 次均 `60 FPS`；Tick Rate `19.9985/s`；Tick `160`；实体 `19`；`simulation_version=0.1.3` |
| Visibility | `ok=true`；`own_base=[8,8]`、`enemy_base=[39,39]`、`scout_id=19`；未知/当前可见/已探索 3 张截图 |
| Age4 UI | `ok=true`；`checks=5`、`failures=[]`；age.3 科技/升时代、age.4 攻城工程、马厩/攻城工坊、重装骑兵/攻城槌 5 张截图 |
| P1 Combat/Repair | `ok=true`；`checks=4`、`failures=[]`；`input_path=in_engine_two_touch_events`；攻击、维修前后、引擎内双触点缩放 5 张截图 |
| Local QA | `ok=true`；`tick=25`、`ai_difficulty=easy`、`failures=[]`；11 张截图；`settings.json` 持久化 easy |
| Zoom（附加） | `ok=true`；viewport `[1558,720]`、`min_zoom=0.73075`、`max_zoom=2.4`；地图角点/AABB 边界 12 张截图 |
| Replay（附加） | `ok=true`；`max_tick=120`、`tick=60`、`speed=4×`、`failures=[]`；开始/中点 2 张截图 |

- 上述是**程序化/自动 QA**：Render/Visibility/Age4 UI/Local/Replay 为自动场景验证，P1 Combat/Repair 的缩放是 `in_engine_two_touch_events` 引擎内双触点，Zoom QA 是程序化相机验证，均不是真实硬件 raw 双指手势。
- 上一版 Debug IPA `22d83b94...` 的项目负责人 2026-12-15 人工验收记录仍有效，但**只对应旧 hash**，不能覆盖当前 0.2.1；记录保留在 `~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md`。
- iOS Release 隐藏退出 App 按钮只有策略测试通过；Release 构建/真机行为待验证；正式 Bundle ID、发布签名和商店配置仍在发布阶段决定。

### 5.1 项目负责人逐项人工复检清单（当前 0.2.1 IPA 已安装）

1. **真实手指生命周期与宿主语义**：从大厅进入游戏；比赛内退出返回大厅；再次进入新局；前后台 5 分钟暂停/恢复；iOS Debug 大厅“退出 App”二次确认取消与确定；音频；安全区；横屏；中文文案。
2. **真实双指缩放**：放大/缩小到 min/max；两指中心/四角锚点保持；单指拖动与双指缩放不误触、不切换命令；镜头不跳变。
3. **小屏/大字号操作栏“更多”**：iPhone 11 当前原生面板 `828×1792 @2x`（横屏 `896×414pt`），`local_qa_action_overflow.png` 中动作栏未溢出、未显示“更多 ›”；请在 iPhone 11 上尝试显示缩放/更大字体设置并记录实际设置，若设备尺寸不足以证明小屏项，明确标为待小屏专项验收。
4. **iOS Release**：单独构建并验证隐藏“退出 App”按钮与系统手势退出。

项目负责人未确认前，不将上述真实手指项写成通过，也不勾选 P1 完整收官。

## 6. 当前 P1 状态表

| 项目 | 状态 |
|---|---|
| 内容 0.2.1、四时代自动化与双地图 AI smoke | ✅ 通过 |
| 全量本地门禁（基线 `df2c524`） | ✅ `CI FULL PASSED` |
| Android 0.2.1 APK：Render / Visibility / 四时代 UI / 战斗维修 | ✅ 通过（Xiaomi） |
| Android 0.2.1 Replay UI 1× / 暂停 / 4× / Seek | ✅ 通过（OPPO PFVM10，ADB 设备触控） |
| AI 三档矩阵 | ✅ 9 局完成；`ai.normal` 3/3 通过；`ai.easy`/`ai.hard` 偏早期决战待决策 |
| iOS 0.2.1 安装、冷启动大厅与自动 QA（Render/Visibility/Age4 UI/P1 Combat/Repair/Local + Zoom/Replay） | ✅ 通过（iPhone 11，证据见 EVIDENCE.md） |
| iOS 0.2.1 真实手指生命周期/退出确认/前后台/音频/安全区/横屏/中文文案 | ⏳ 待项目负责人人工复检 |
| raw 双指硬件矩阵 | ⏳ 待人工 |
| 小屏/大字号“更多”按钮 | ⏳ 待人工/专项设备 |
| iOS Release 隐藏“退出 App”按钮 | ⏳ 待构建/真机 |
| 平衡冻结 | ⏳ 待负责人结合三档矩阵决策 |

**P1 完整收官仍未勾选；本轮 iOS 0.2.1 自动 QA 结果不等同于项目负责人真实手指确认，未执行的人工项保持待人工。**
