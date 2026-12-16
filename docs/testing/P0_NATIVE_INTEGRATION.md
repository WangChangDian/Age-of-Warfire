# P0 原生集成验收清单

> 适用范围：Godot 4.8 完整客户端 App（Boot 大厅 + Battle + Replay），Android/iOS 独立导出。
> 依据：ADR-0013、技术蓝图 §12/§15、`docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`、`docs/testing/QUALITY_GATES.md`。

> **阶段说明（2026-12-15）**：项目仍在开发，暂不进入发布准备。正式 Bundle ID / applicationId、发布签名和商店资料尚未配置，由项目负责人发布时另行指定；当前 `com.warfire.game` 只是开发调试标识。

> **架构归档说明**：uni-app x / UTS / HBuilderX / DCloud / Engine-resident 宿主验收已由 ADR-0013 取代。本文 §1–§2 是当前 Godot 独立 App 验收；§3 之后全部为历史归档，仅用于追溯，不再作为当前构建或发布门禁。

## 1. 当前交付物与构建前置

| 交付物 | 路径/入口 | 状态 |
|---|---|---|
| Godot 完整客户端 | `game/godot/`：Boot + Battle + Replay | ✅ 已实现 |
| 大厅自动化测试 | `game/godot/tests/run_lobby_tests.gd` | ✅ 69 项通过（含退出二次确认） |
| Battle 退出回归 | `game/godot/tests/run_battle_integration_tests.gd` | ✅ 100 项通过（含四时代 UI QA 辅助与 AIProfile 字段） |
| Release QA 门禁回归 | `game/godot/tests/run_release_qa_gate_tests.gd` | ✅ 12 项通过（含 iOS 文件桥与退出按钮策略） |
| Android 独立 APK（当前联机 LAN） | `game/godot/build/android/lan-20261216-140000/Warfire.apk` | ✅ 0.2.1 LAN 构建/签名通过，含 `android.permission.INTERNET`；OPPO PFVM10 当前 adb 已连接、Wi-Fi radio 开启但未关联（`wlan0` NO-CARRIER、无 IP/默认路由）且历史 ColorOS 安装安全验证阻塞，未完成 LAN 真机联调；历史单机 APK `lobby-20261215-173501` 缺 INTERNET，仅归档 |
| iOS 独立 IPA（当前安装） | `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa` | ✅ Release 配置 QA 包（Development 签名、非正式发布包）SHA-256 `0dae65cc...`；2026-12-16 阶段 4 fresh uninstall 后恢复安装并冷启动正常大厅（证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`）；LAN Debug QA `bd991ee...` 与 1V1 证据保留归档 |
| iOS 上一 Debug IPA（自动 QA 基线） | `game/godot/build/ios/lobby-20261215-173519/Warfire.ipa` | ✅ 0.2.1 Debug 构建/签名通过；iPhone 11 已完成冷启动与 Render/Visibility/Age4 UI/P1 Combat/Repair/Local（附加 Zoom/Replay）自动 QA；已被当前 Release QA 包替换安装 |
| Android 设备 | Xiaomi 25019PNF3C `e0ca50c3`，Android 17 / API 37，3200×1440 | ✅ 旧 `037b1d00...` 完成退出闭环/Replay 复测；当前 `8b3a220f...` 完成 Render/Visibility/四时代 UI/战斗维修 QA |
| iOS 设备/模拟器 | iPhone 11 `iPhone12,1`，UDID `00008030-0009203A263B402E`，iOS 27.2.1；iPhone 17 / iOS 27 模拟器 | ✅ 2026-12-16 阶段 4 当前安装 Release 配置 QA IPA `0dae65cc...` 并停留正常大厅；联调 LAN Debug QA `bd991ee...` 与真实 LAN 1V1 证据保留归档；上一 Debug `ac095967...` 与旧包 `22d83b94...` 各自归档；模拟器架构不匹配 |

构建前置：Godot 4.8 Stable、Android SDK/build-tools、`~/.android/debug.keystore`、Xcode 27.2、`WarfireGame_Development_iPhone11` Development Profile。测试前确认 `docs/ENVIRONMENT.md` 的当前设备状态；真机不可用时允许使用模拟器，但必须与真机证据分开记录。

## 2. 当前 Godot 独立 App 验收矩阵

| # | 用例 | 通过标准 | 当前状态/证据 |
|---|---|---|---|
| L1 | Boot 大厅 | 启动后停留大厅；显示标题、英文名、副标题、版本、AI 难度、进入与退出按钮；不暂停 SceneTree、不静音音频 | ✅ `run_lobby_tests.gd` 69 项 |
| L2 | AI 难度 | 轻松/标准/强硬选择写入 `user://settings.json`，重载大厅后恢复 | ✅ 自动化 69 项；Android 持久化验证通过 |
| L3 | 进入 Battle | 大厅“进入游戏”切换到 Battle，准备层可见，不自动开始 | ✅ 自动化 69 项；Xiaomi 真机实测 |
| L4 | 比赛内退出 | 顶部/准备/暂停/结算/Back 退出均返回 Boot；停止网络、音频和模拟；恢复 `paused=false` 与音频总线 | ✅ Lobby 69 项 + Battle 100 项；Xiaomi 真机 Back 返回实测；当前 Release QA IPA 在 iPhone 11 自动进入实战并点顶部“退出”返回大厅（截图与冷启动大厅逐字节一致）；真实手指生命周期仍待人工 |
| L5 | 再次进入新局 | 返回大厅后再次进入创建新的 Battle，不复用旧局 | ✅ 自动化 69 项；Xiaomi 旧 APK 再次进入 Battle 实测；iPhone 11 上一 Debug IPA `22d83b94...` 人工重进新局通过；当前 0.2.1 真实手指重进待人工 |
| L6 | 大厅退出二次确认 | 点击“退出 App”先显示“退出游戏 / 确认结束 App 进程？ / 取消 / 确定退出”；取消、Android Back、`ui_cancel` 均停留大厅；确认层阻挡大厅输入并防重复；Android/桌面确认后 `quit()`，iOS Debug 确认后 `OS.kill`，iOS Release 隐藏按钮且不显示确认层 | ✅ Lobby 69 项 + Xiaomi 真机弹出/取消/Back/确认退出全过程；✅ 项目负责人 2026-12-15 在上一 Debug IPA `22d83b94...` 上人工确认取消/确定退出；✅ 当前 Release 配置 QA IPA 自动验证隐藏“退出 App”按钮、旧按钮物理位置点击无变化、无确认层且未触发 `OS.kill`；真实手指系统手势退出待人工；正式 Distribution 包未构建 |
| L7 | Android 构建 | `com.warfire.game`、versionCode 1、Debug 签名、ARM64 运行库、无旧 uni-app/UTS DEX 标记 | ✅ 当前 0.2.1 APK SHA-256 `8b3a220f...84b3`，Xiaomi 真机已安装并完成 Render/Visibility/四时代 UI/战斗维修 QA；旧 `037b1d00...` 完成 Replay 复测 |
| L8 | iOS 构建 | codesign 通过、Bundle ID `com.warfire.game`、0.1.0 (1)、无旧宿主文件/符号 | ✅ 当前设备已恢复安装 Release 配置 QA `0dae65cc...`（Xcode Release/Development 签名）并冷启动正常大厅；归档 LAN Debug QA `bd991ee...` 通过 Debug 导出/arm64/Profile/`codesign --verify --deep --strict` 且含本地网络用途描述；上一 Debug `ac095967...` 自动 QA 保留为历史基线 |
| L9 | 设备闭环 | 大厅 → 进入 → 返回大厅 → 再进新局 → 大厅退出二次确认与退出；截图/日志归入证据目录 | ✅ Xiaomi 旧 APK 真机退出闭环；✅ Xiaomi 当前 0.2.1 APK 四时代/战斗维修 QA；✅ 当前 iPhone 11 Release QA IPA 自动验证大厅→进入实战→顶部退出→返回大厅（证据 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`）；⏳ 真实手指系统手势退出/同进程再进新局等人工项仍待确认 |

> 已知平台事实：Godot 标准 Android/iOS 导出模板内部自带 `GodotAppLauncher`、`ProcessPhoenix`、`GDTViewController` 等引擎组件，不能把这些引擎内部类本身当作旧 uni-app 宿主痕迹。当前验收要求是：产品路径不再经过 uni-app/UTS/Engine-resident 宿主，APK/IPA 不含旧项目的 `WarfireRuntimeBridge`、`WarfireIOSGodotEmbedding`、`unimoduleGodotRuntime`、`UniAppX.pck` 等接入产物。

### 2.1 本轮构建与设备证据

- **当前 0.2.1 Android APK**：`game/godot/build/android/lobby-20261215-173501/Warfire.apk`，SHA-256 `8b3a220fc36ffad2fa28c59ab7129262af0a013cf4ceb19228318c58c7b284b3`；包名 `com.warfire.game`、versionCode `1`、versionName `0.1.0`；ARM64 运行库/签名/无旧 DEX 标记通过。构建日志 `~/.warfire/smoke/p1d-android-build-20261215.log`。Xiaomi 25019PNF3C 已安装并完成：`WARFIRE_RENDER_QA` `ok=true`（五次 `120 FPS`、`19.9896 Tick/s`、实体 `19`）；`WARFIRE_VISIBILITY_QA` `ok=true`；四时代 UI QA `ok=true`/5 检查（第三/第四时代科技、升时代、马厩/攻城工坊建造、重装骑兵/攻城槌生产）；战斗/维修/引擎内双触点 QA `ok=true`/4 检查（剑士攻击 180→162、住房维修 133→293、缩放 1.3→2.4 锚点漂移 0.0）。证据 `~/.warfire/smoke/p1d-android-qa-20261215/EVIDENCE.md` 及截图/logcat。旧 `037b1d00...` 的退出/导航与 Replay 证据见 `~/.warfire/smoke/godot-exit-confirm-android-20261215/`、`~/.warfire/smoke/android-p1-supplement-20261215/EVIDENCE.md`。
- **上一轮 0.2.1 iOS Debug IPA（自动 QA 基线）**：`game/godot/build/ios/lobby-20261215-173519/Warfire.ipa`，SHA-256 `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7`；Bundle ID `com.warfire.game`、版本 `0.1.0 (1)`；`codesign --verify --deep --strict` 通过，`NSLocalNetworkUsageDescription` 为本地单机 local-only 构建而省略；构建日志 `~/.warfire/smoke/p1d-ios-build-20261215.log`。该 Debug IPA 已在 iPhone 11 完成 fresh uninstall/安装与自动 QA（Render/Visibility/Age4 UI/P1 Combat/Repair/Local/附加 Zoom/Replay），证据 `~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md`；随后由 Release 配置 QA 包验证，2026-12-16 联调期间曾由 LAN Debug QA IPA `bd991ee...` 替换安装，阶段 4 已恢复 Release QA 安装。
- **当前 0.2.1 iOS Release 配置 QA IPA**：`game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`，SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`；Xcode `Release`/`--export-release`、`com.warfire.game` 0.1.0 (1)、arm64、Development Profile `WarfireGame_Development_iPhone11`、`codesign --verify --deep --strict` 通过；该包是 Development 签名的 QA 包，不是正式发布包。2026-12-16 阶段 4 再次 fresh uninstall/安装到 iPhone 11 并冷启动正常大厅（截图 SHA-256 `6b3ddf4a...a32d9`，证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`）；自动验证见 §2.4；真实手指系统手势退出待人工。
- **Android 旧包补测（`037b1d00...`，来源 `0f9e37e`）**：Xiaomi 真机 `WARFIRE_RENDER_QA` `ok=true`（FPS `119/118/120/121/120`，平均 `119.6`，Tick Rate `19.938/s`，Tick `160`，实体 `19`）；`WARFIRE_VISIBILITY_QA` `ok=true`（`own_base=[8,8]`、`enemy_base=[39,39]`、`scout_id=19`）；回放入口 `Tick 0/2255`，1× 推进到 `Tick 51`，暂停停在 `Tick 59`，4× 推进到 `Tick 267`，Seek 到 `Tick 597/2255`。证据 `~/.warfire/smoke/android-p1-supplement-20261215/EVIDENCE.md` 及同目录结果 JSON、截图、logcat。
- **旧 iOS Debug IPA（`22d83b94...`）**：codesign、Bundle ID、版本通过；fresh uninstall 后安装到 iPhone 11，Boot 大厅显示确认，旧 `Documents/uni-app-x` 未残留。证据 `~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md` 与 `01-ios-lobby-new-ipa.png`。
- **iOS 模拟器**：ARM64 与 x86_64 均因 Godot 4.8 `ios.zip` 的 `libgodot.a` 与 `AccessKit` simulator slice 架构不匹配而链接失败；详见上述证据目录的 `ios-simulator-blocker.txt` 和 `simulator-x86_64-build.log`，不得写成模拟器通过。
- **全量门禁**：历史提交 `0f9e37e` 的日志 `~/.warfire/smoke/godot-exit-confirm-ci-full-20261215.log` 与 Release QA 门禁修复日志 `~/.warfire/smoke/p1-ios-release-qa-ci-full-20261215.log` 保留；2026-12-16 阶段 4 `tools/ci.sh --full` 日志为 `~/.warfire/smoke/p2p3-stage4-ci-full-20261216.log`（通过，含新增本机 UDP 弱网代理 Smoke）。
- **真机人工项**：设备离线时必须写“未真机验证”；模拟器结果不得替代真机结论。当前 0.2.1 APK 已通过程序化四时代 UI、战斗/维修与 Replay QA；当前 Release QA IPA 已自动验证隐藏退出按钮、旧退出区域无响应、QA flag/env 不生效、进入实战并退出返回大厅；但 Android `adb shell sendevent` raw 双指被 SELinux 拒绝（`raw-pinch-injection-attempt.log`），**Android raw 双指矩阵和 iOS 真实手指系统手势退出/生命周期/前后台/音频/安全区/横屏/中文文案/小屏-大字号“更多”仍待人工**。QA 入口（含 `WARFIRE_AGE4_UI_QA`、`WARFIRE_P1_COMBAT_UI_QA`、Render/Zoom/Visibility/Local/Replay/AI Perf/Probe 与 `WARFIRE_IOS_*` 文件桥）均由 `OS.is_debug_build()` 门禁，Release 不启用。

### 2.2 项目负责人 iPhone 11 人工验收（2026-12-15，仅上一版 `22d83b94...`）

- **来源**：项目负责人于 2026-12-15 在 iPhone 11（`iPhone12,1`，iOS 27.2.1）人工验收并确认无问题；不是 Codex 自动化日志。
- **实测包**：Demo Debug IPA `game/godot/build/ios/lobby-20261215-155200/Warfire.ipa`，SHA-256 `22d83b94949c708ba7c04f62228adff7c4c03e8178ce21d0187352643233fafd`，`com.warfire.game` 0.1.0 (1)。
- **覆盖项**：真实手指进入游戏；比赛内退出返回大厅；再次进入新局；前后台 5 分钟暂停/恢复；iOS Debug 大厅退出二次确认“取消/确定退出”；音频、安全区、横屏与中文文案正常。
- **证据路径**：本机人工验收归档 `~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md`（追加“项目负责人人工验收”记录）。
- **边界**：本记录只对应上一版 `22d83b94...`，不覆盖后续 `ac095967...` Debug 自动 QA 基线或当前 Release QA `0dae65cc...`；当前 Release QA 自动验证见 §2.4。本次实测为 Debug IPA；iOS Release“隐藏退出 App 按钮”现在已由 Release 配置 QA 包自动验证，但正式 Distribution 包和真实手指系统手势退出仍待后续/人工确认。正式 Bundle ID/发布配置尚未确定，发布阶段另行配置。

### 2.3 上一轮 0.2.1 iOS Debug IPA 真机自动 QA（2026-12-15，已被 Release QA 替换安装）

- **设备与安装**：iPhone 11（`iPhone12,1`，UDID `00008030-0009203A263B402E`，iOS 27.2.1 Build `24B156`）；`devicectl device info details` 显示 connected / paired / booted / wired。`ac095967...` SHA 校验通过，fresh uninstall 后安装 `Payload/Warfire.app`；安装后 `Documents` 为空。Info.plist（`com.warfire.game` 0.1.0 (1)、arm64、仅横屏、`UIRequiresFullScreen=true`、`UIStatusBarHidden=true`）、`codesign --verify --deep --strict`、`WarfireGame_Development_iPhone11` Profile（UUID `bc54b8df-19e6-447e-bfec-cd7832854311`、目标设备匹配、`get-task-allow=true`）校验通过，无旧宿主标记。
- **冷启动大厅**：`devicectl` 冷启动进程正常、截图 `~/.warfire/smoke/p1-ios-021-recheck-20261215/01-ios-lobby-0.2.1.png`（1792×828 横屏）确认中文标题/难度/按钮、安全区与布局正常；系统崩溃日志中没有本次会话的 Warfire 崩溃记录。
- **自动 QA**：均由 `devicectl` 注入环境变量启动，Boot 大厅通过 CoreDevice HID 模拟点击“进入游戏”后由 Battle hook 自动执行；全部结果 `ok=true`：

| QA | 结果摘要 |
|---|---|
| `WARFIRE_RENDER_QA` | 5 次采样均 `60 FPS`；Tick Rate `19.9985/s`；Tick `160`；实体 `19`；`simulation_version=0.1.3` |
| `WARFIRE_VISIBILITY_QA` | `ok=true`；`own_base=[8,8]`、`enemy_base=[39,39]`、`scout_id=19`；未知/当前可见/已探索 3 张截图 |
| `WARFIRE_AGE4_UI_QA` | `ok=true`；`checks=5`、`failures=[]`；age.3 科技/升时代、age.4 攻城工程、马厩/攻城工坊建造、重装骑兵/攻城槌生产 5 张截图 |
| `WARFIRE_P1_COMBAT_UI_QA` | `ok=true`；`checks=4`、`failures=[]`；`input_path=in_engine_two_touch_events`；攻击、维修前后、引擎内缩放 5 张截图 |
| `WARFIRE_LOCAL_QA` | `ok=true`；`tick=25`、`ai_difficulty=easy`、`failures=[]`；11 张截图；`settings.json` 持久化 easy |
| `WARFIRE_ZOOM_QA`（附加） | `ok=true`；viewport `[1558,720]`；`min_zoom=0.73075`、`max_zoom=2.4`；地图角点/AABB 边界 12 张截图 |
| `WARFIRE_REPLAY_QA`（附加） | `ok=true`；`max_tick=120`、`tick=60`、`speed=4×`；开始/中点 2 张截图 |

- **预期 signal 9**：iOS Debug QA 完成写结果后调用 `OS.kill(OS.get_process_id())`，因此 `devicectl` 显示 `App terminated due to signal 9` 且退出码 1；各结果 JSON 均 `ok=true`，系统崩溃日志无对应 Warfire 崩溃，不是异常。
- **真实手指仍待人工**：该 Debug 基线包的真实手指进入/比赛内退出返回大厅/重进新局、前后台 5 分钟暂停恢复、iOS Debug 大厅退出二次确认取消与确定、音频/安全区/横屏/中文文案，以及真实双指 min/max/中心与四角锚点/单指拖动不误触/镜头不跳变，均未写成通过。
- **小屏/大字号边界**：iPhone 11 当前原生面板 `828×1792 @2x`（横屏 `896×414pt`），`local_qa_action_overflow.png` 中动作栏未溢出、未显示“更多 ›”；系统显示缩放/更大字体设置未改动，当前不能证明小屏/大字号“更多”项，保持待小屏专项与项目负责人人工验收。
- 证据目录：`~/.warfire/smoke/p1-ios-021-recheck-20261215/`（`EVIDENCE.md`、`qa-summary.json`、7 组 QA 结果 JSON/截图/日志、安装与签名/Profile 记录）。上一版 `22d83b94...` 的人工验收记录保留在 `~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md`，不被覆盖。

### 2.4 当前 0.2.1 iOS Release 配置 QA IPA 真机自动验证（2026-12-15；2026-12-16 阶段 4 恢复安装）

- **构建与包性质**：`WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_release_qa_ipa.sh` 在临时工程副本中注入 Development 签名与 `application/export_method_release=1`，由 `--export-release` 与 Xcode `Release` 构建；输出 `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`，SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`。跟踪的 `export_presets.cfg`、正式 Bundle ID、商店配置未改；使用 `Apple Development` 与 `WarfireGame_Development_iPhone11` Profile，**不是正式 Release 发布包**。
- **设备与安装**：iPhone 11（UDID `00008030-0009203A263B402E`，iOS 27.2.1）fresh uninstall 后安装本包，安装后 `Documents` 为空；Info.plist（`com.warfire.game` 0.1.0 (1)、arm64、仅横屏、`UIRequiresFullScreen=true`、`UIStatusBarHidden=true`）、`codesign --verify --deep --strict`、Development Profile、无旧宿主残留校验通过。
- **阶段 4 恢复安装（2026-12-16）**：对 iPhone 11 `com.warfire.game` fresh uninstall 后安装归档 Release QA IPA `0dae65cc...`，冷启动无环境变量停在正常大厅（PID `7658`，截图 `release-qa-lobby.png`，SHA-256 `6b3ddf4a...a32d9`）；证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`。
- **`OS.is_debug_build() == false` 运行时检查**：`project.godot` 的 `warfire/debug_exit_button=true` 下，`should_show_exit_button("iOS", OS.is_debug_build(), true)` 仅在 Debug 显示退出按钮；Release 冷启动大厅截图无“退出 App”按钮，所有 Debug QA 入口不执行。iOS 27 `devicectl --console` 未转发 GDScript stdout，因此证据以实际 UI/行为检查与 Release 导出元数据为准，不声称采集到 `debug_build=false` 文本日志。
- **退出按钮/旧区域**：冷启动截图 `15-release-final-clean-lobby.png` 与基线一致（横屏/安全区/中文正常）。按上一版 Debug 大厅“退出 App”按钮的物理位置在当前 `rot90` 方向映射下点击 CoreDevice HID `0.6745,0.2296`，点击前后截图哈希完全一致（`6b3ddf4a...a32d9`），未弹确认层、未调用 `OS.kill`、进程保持存活（`16-release-after-old-exit-area-tap.png`）。
- **QA flag / 环境变量负向验证**：写入 `warfire_render_qa.flag`、`warfire_zoom_qa.flag`、`warfire_visibility_qa.flag`、`warfire_age4_ui_qa.flag`、`warfire_p1_combat_ui_qa.flag`、`warfire_ai_perf_qa.flag`、`warfire_runtime_probe.flag`、`warfire_debug_map.txt` 后启动，停留大厅且无任何 QA 结果；注入 Render/Zoom/Visibility/AI Perf/Probe/Debug Map、Local/Replay/Age4/P1/Time Limit/Auto Start、Capture/No Focus Pause/Replay Path/Test Skip/End Match、以及 Network QA/Trace/Client Trace 与 `WARFIRE_IOS_EVENT_FILE`/非法 `WARFIRE_IOS_LAUNCH_CONFIG` 等三组变量，均不生效、无结果文件、无 bridge event 文件。
- **进入实战与返回大厅**：CoreDevice HID 点击“进入游戏”出现 Battle 准备层（`07-release-battle-ready.png`），点击“开始作战”进入实际战场（`13-release-battle-started.png`，横屏/安全区/中文 HUD/计时运行），点击顶部“退出”后截图与冷启动大厅一致（`14-release-battle-exited-lobby.png`），进程持续存活；系统崩溃日志无本轮 Warfire 崩溃记录。
- **待人工项**：Release 配置 QA 包的系统手势真实手指退出、正式 Distribution Release 包/商店签名与上架验证尚未完成；不把本轮自动结果写成人工通过。证据归档 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`。

## 3. 历史归档（ADR-0013 之前的 uni-app x / UTS / Engine-resident 记录）

> 以下内容从原 P0 文档原样保留（仅调整标题层级），用于追溯历史证据，不代表当前产品路径。


> 适用范围：Android/iOS 宿主嵌入 Godot，并由 uni-app x 蒸汽模式外壳启动全屏 GodotRuntime。
> 依据：技术蓝图 §12/§15、`docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`、`docs/testing/QUALITY_GATES.md`。

> **阶段说明（2026-12-15）**：项目仍在开发，暂不进入发布准备。正式 Bundle ID / applicationId、发布签名和商店资料尚未配置，由项目负责人发布时另行指定；本文中的 `com.warfire.mobile` / `com.warfire.game` 只是开发调试标识，相关发布项不作为当前开发阻塞。

### 历史 1. 交付物

| 交付物 | 路径 | 状态 |
|---|---|---|
| Godot 客户端工程 | `game/godot/` | 已创建 |
| Android 工程 AAR 导出预设 | `game/godot/export_presets.cfg` → `Android AAR` | 已创建并导出成功 |
| Android 原生宿主 smoke（历史归档，仓库已移除） | `~/.warfire/archive/native-smoke-20261216/android/` | standalone 通过；已接入同一份 Runtime Bridge 源码和 Debug QA receiver |
| iOS 原生宿主 smoke（历史归档，仓库已移除） | `~/.warfire/archive/native-smoke-20261216/ios/`（独立 UIKit/XcodeGen 嵌入宿主） | 编译、签名、iPhone 11 安装通过；uni-app x Engine-resident hybrid Debug QA 已完成程序化 `LAUNCHED`/渲染 QA；纯云正式包与真实手指显隐/前后台/退出仍待补 |
| uni-app x App 外壳 | `apps/mobile/` | 已创建，待接 native-view |
| GodotRuntime UTS 插件 | `apps/mobile/uni_modules/godot-runtime/` | Android v1 API/Bridge 与 iOS Swift/ObjC/UTS Engine-resident 桥均已编译通过；Android 自动化闭环已通过，iOS hybrid Debug QA 程序化首帧/渲染 QA 已通过，纯云包和人工交互验收待完成 |

### 历史 2. 构建前置

- Godot 4.8 Stable，导出模板版本一致。
- JDK 17、Android SDK 36 / build-tools 36.1.0、NDK 29.0.14206865。
- Xcode 27.2、CocoaPods 1.17.0。
- 真机：Android Xiaomi 25019PNF3C（Android 17 / API 37）、iPhone 11。
- 测试前确认 `docs/ENVIRONMENT.md` 中的环境状态和凭据引用。

### 历史 3. Android 验收用例

| # | 用例 | 通过标准 |
|---|---|---|
| A1 | 构建宿主 APK | ✅ `./gradlew :app:assembleDebug` 成功 |
| A2 | 安装启动 | ✅ 真机安装成功，Activity 为 `com.warfire.host/.MainActivity` |
| A3 | 全屏横屏 | ✅ 状态栏/导航栏隐藏，Godot 启动场景全屏可见 |
| A4 | 触控 | ✅ 真机点击命中 Godot，日志 `Warfire touch received` |
| A5 | Home/返回前台 | ✅ 切后台再回前台，PID 不变、引擎不重建、无崩溃 |
| A6 | 返回退出 | ✅ 返回键结束 Activity，日志 `Destroying Godot Engine`，进程进入缓存 |
| A7 | 冷启动重复 | ✅ 连续启动/退出 3 次，无 fatal exception |
| A8 | 日志 | ✅ `renderingDevice: opengl3`，无 Godot fatal error |

### 历史 4. iOS 验收用例

| # | 用例 | 通过标准 |
|---|---|---|
| I1 | 生成 Xcode 工程 | ✅ `Warfire.xcodeproj`、XCFramework、pck、图标完整 |
| I2 | Xcode 真机签名 | ✅ `WarfireGame_Development_iPhone11` + Apple Development 签名成功 |
| I3 | 启动全屏 Godot | ✅ iPhone 11 安装启动，PID 3607，OpenGL ES 3.0 |
| I4 | 触控 | ✅ iPhone 真机确认 |
| I5 | 前后台 | ✅ iPhone 11 切到 Safari 再返回，Warfire PID 保持 `3654`；日志记录音频中断/恢复 |
| I6 | 退出释放 | ✅ iPhone 点击 EXIT 可退出（调试版） |
| I7 | 进入游戏 / 返回大厅 | 进入游戏 ✅ / 返回大厅 ⏳；2026-12-15 iOS hybrid Debug QA 已显示 uni-app x 大厅并在同一进程呈现 Engine-resident 游戏视图，真实手指返回大厅待人工确认 |
| I8 | Apple Embedded Spike | ⚠️ 程序化启动/首帧/渲染通过；真实触控/安全区/显隐循环待人工。独立宿主与 hybrid Debug QA 均完成编译和设备启动，`WarfireIOSGodotAppDelegateService`、scene-based AppDelegate `window` 适配、首帧 `LAUNCHED` 与 `WARFIRE_RENDER_QA=1` 自动化通过 |
| I9 | 比赛内 EXIT → 大厅 | ⏳ Headless 文件协议已覆盖暂停冻结、停止、进程常驻和不同 Launch Config 重进局；设备上已确认 `LAUNCHED` 与渲染 QA，关闭 `GDTViewController` 后发送 `EXITED` 并返回大厅仍待真实手指验收 |
| I10 | 大厅“退出 App” | ⏳ API/UI 已限制仅在 IDLE 且二次确认后调用；Android 已真机确认进程结束；iOS 真正结束进程仍待真实手指验收（ADR-0011 审核风险已记录） |

> iOS 模拟器不可用于本阶段：Godot 4.8 导出模板的 simulator `libgodot.a` 为 x86_64，而 AccessKit simulator 切片为 arm64，无法链接。P0 以 arm64 真机为准。

### 历史 5. uni-app x / UTS 桥接验收用例

| # | 用例 | 通过标准 |
|---|---|---|
| U1 | GodotRuntime 接口 | ✅ `launch/close/pause/resume/sendAppEvent/exitApp/onGameEvent/offGameEvent/getRuntimeInfo` 已实现；Android 真机 `launchGodot` 返回 `ACCEPTED` 并收到 `LAUNCHED`；iOS hybrid Debug QA 自动进入同一 `launchGodot` 路径返回 `ACCEPTED` 并收到首帧 `LAUNCHED` |
| U2 | 全屏启动与返回 | Android ✅ / iOS ⏳（关闭/再次进入待人工）。Android 云基座：大厅 → `GodotAppLauncher` → Battle → `ProcessPhoenix` 重建 → `UniAppActivity`；PID 变化但 launch 计数持久化、EXITED 送达、页面显示“已返回大厅”。iOS Engine-resident 视图关闭/再次进入待真实手指验收 |
| U2b | native-view 嵌入 | 后续方案；P0 先使用全屏 Activity 承载 |
| U2c | P0 EXIT 按钮 | ✅ Android 原生宿主/自定义基座验证 `Warfire exit requested`；iOS 确认可退出（调试版 `OS.kill`） |
| U3 | 低频事件 | ✅ `LAUNCHED -> MATCH_ENDED -> EXITED` 顺序和字段完整；进程重建后应用级订阅重放 EXITED；连续 10 次返回后队列为空 |
| U4 | 高频隔离 | ✅ 运行态 60 秒实测 `bridgeCallCount=18 < 20`；输入、战斗、快照和寻路不经过 UTS Bridge |
| U5 | 生命周期 | Android ✅ / iOS ⏳（文件协议/策略单测通过，原生 timeout/真机待人工）。Android 当前云基座真机：Back 暂停冻结/恢复、Home 后台 62 秒 Tick 不推进、恢复后继续；custom base 与 native-smoke 均完成 5 轮状态切换。iOS 自动生命周期由文件协议回归覆盖，真机前后台/显隐循环待人工 |
| U6 | 失败处理 | Android ✅ / iOS ⏳（文件协议/策略单测通过，原生 timeout/真机待人工）。非法 schema → `ERROR/CONFIG_INVALID`；ONLINE 缺 ticket → `ERROR/TICKET_MISSING`；Android 均在 10 秒内显示“返回大厅”。iOS 10 秒 `ERROR/LAUNCH_TIMEOUT` 与 3 秒 `ERROR/CLOSE_TIMEOUT` 策略、超时后安全重试由文件桥测试覆盖，原生 overlay 真机点击待人工 |

#### 历史 5.1 P0-A Bridge 验收矩阵

| # | 用例 | 状态 | 证据 |
|---|---|---|---|
| B1 | 冷启动与首帧 | ✅ custom base QA | `ACCEPTED` 后 5.35 秒收到 `LAUNCHED`，`matchId=local.p0a` |
| B2 | 返回与事件持久化 | ✅ custom base QA | `LAUNCHED(1) -> MATCH_ENDED(2) -> EXITED(3)`；重建后约 0.82 秒回到大厅并消费 EXITED |
| B3 | pause/resume | ✅ custom base + native-smoke | 两种宿主各连续 5 轮状态切换；native-smoke 额外验证计时冻结/恢复 |
| B4 | 事件重放 | ✅ custom base QA | 进程重建后应用级 runtime store 立即重放未消费 EXITED，页面状态恢复 |
| B5 | 高频隔离 | ✅ runtime metric + code review | 60 秒运行态 `bridgeCallCount=18`；输入/网络/快照不经过 Bridge |
| B6 | 非法配置/ticket | ✅ native-smoke | `CONFIG_INVALID` 与 `TICKET_MISSING` 均有稳定错误码和返回大厅 UI |
| B7 | 重复启动/异常 | ✅ 主要路径 | 连续 10 次启动/退出；双击只产生一个 Godot 实例；后台 5 分钟 PID 保持；低内存 stress 和干净 `ALREADY_RUNNING` 专项仍待补 |
| B8 | 证据目录 | ✅ | `~/.warfire/smoke/p0a-20261213-154442/`，含截图、logcat、事件 XML、30 秒 MP4 |

#### 历史 5.2 P0-A 当前限制

- 2026-12-13 历史记录：HBuilderX 云打包额度曾耗尽，当时官方 `versionCode=13` 自定义基座尚未生成；该状态已于 2026-12-15 被 `bc064c3` 云打包 APK 取代，但该 APK 不是当前 HEAD，不能写成“当前 HEAD Android 通过”。
- 为继续验证，本次使用本地组装 QA 基座：在原 v12 基座中装入最终 UTS classes.dex 与当前 `warfire.aar`，用于真机验证；该本地 QA APK 不作为发布产物。
- `bc064c3` 的 `com.warfire.mobile` v13 云基座已复验大厅/进入/Back/Home/退出/重进/退出 App；当前 HEAD 若继续修改宿主或运行时，仍需从当前 HEAD 重打包后复跑，尤其是设备族兼容、签名和包内容一致性。
- 后台 5 分钟已完成，PID 保持且只收到 `APP_PAUSED`/`APP_RESUMED`；低内存回收和直接 `ALREADY_RUNNING` 返回码仍需专项测试，双击已确认不会产生第二个 Godot 实例。

#### 历史 5.3 QA-only Hook 门禁

以下 hook 只允许 Debug/开发签名 QA 使用，Release/App Store 不启用：

| Hook | 门禁 | 语义 |
|---|---|---|
| `WARFIRE_TEST_END_MATCH` | GDScript `OS.is_debug_build()` + 环境变量 | 仅在指定 file-bridge 测试场景自动结束对局，Release 为 no-op |
| `WARFIRE_TEST_SKIP_LAUNCHED` | GDScript `OS.is_debug_build()` + 环境变量 | 负向测试中抑制 `LAUNCHED`，Release 为 no-op |
| `WARFIRE_TEST_SKIP_STOP_ACK` | GDScript `OS.is_debug_build()` + 环境变量 | 仅抑制 Battle 场景首次 `MATCH_STOPPED`；安全重试进入 Boot 后仍必须 ACK，Release 为 no-op |
| `WARFIRE_IOS_QA_LAUNCH_CONFIG` / `WARFIRE_IOS_QA_AUTO_ENTER` | 原生桥读取嵌入 Profile；仅 `get-task-allow=true` 且存在环境变量时返回配置 | 仅开发签名 QA 自动走同一 `launchGodot` 路径；Profile 缺失、分发签名或损坏时 fail-closed，无自动进入 |

验证：`tools/test_ios_lifecycle_policy.m` 覆盖 Development/Distribution/损坏 Profile 判定；`tools/test_ios_runtime_file_bridge.py` 覆盖 Debug 环境变量门禁与 `WARFIRE_TEST_SKIP_STOP_ACK` 后安全重试。日志：`~/.warfire/smoke/p0b-qa-profile-check-20261215.log`、`~/.warfire/smoke/p0b-close-retry-filebridge-20261215.log`。

### 历史 6. 证据记录

每个用例记录：

- Git commit、Godot 版本、AAR/APK/Xcode 构建产物哈希
- 设备型号、OS 版本、屏幕方向
- 命令与日志摘要
- 截图/录屏路径
- 通过/失败/跳过及原因

### 历史 7. 当前状态

- Godot AAR 导出：已完成，产物 `game/godot/build/android/warfire.aar`（不提交 Git）。
- Android 宿主源码：已完成，Gradle 构建成功。
- Android 真机安装与运行：已完成，A1–A8 通过。
- iOS 宿主：独立 Xcode 工程、签名 IPA、iPhone 11 安装和启动通过；2026-12-15 iOS hybrid Debug QA 已启动大厅、首帧 `LAUNCHED` 和程序化渲染 QA 通过。真实手指触控、显隐循环、前后台恢复、关闭返回大厅与大厅退出 App 仍待人工验收；纯云正式包待 DCloud 额度恢复后补打。
- iOS Apple Embedded Spike：`apps/native-smoke/ios/` 已完成 XcodeGen 工程、签名、安装、引擎启动和 `GDTViewController` 创建（原目录已从仓库移除，完整本机归档 `~/.warfire/archive/native-smoke-20261216/ios/`）；复现时必须在引擎初始化后创建视图，并保持可执行文件 basename 与 `Warfire.pck` 一致。`UTSiOSHookProxy` 已接入 hybrid Debug QA，真实触控、安全区、显隐循环和前后台仍未验收，详见 `docs/native/IOS_EMBED_SPIKE.md`。
- UTS 桥接：Android/iOS v1 接口、应用级 runtime store 与原生 Bridge 均已实现。Android `com.warfire.mobile` 云打包 APK（versionCode 13、来源提交 `bc064c3`，不是当前 HEAD）完成大厅 → Godot → `LAUNCHED`、Back/暂停、Home 62 秒后台、退出回大厅、4 次重进新局与大厅退出 App（进程结束）；退出回大厅仍按 ADR-0011 使用 `ProcessPhoenix`，PID 会重建、引擎非常驻。iOS `com.warfire.game` Engine-resident hybrid Debug QA 完成编译、真机 fresh install、大厅显示、程序化 `LAUNCHED` 与 `WARFIRE_RENDER_QA`；`tools/test_ios_runtime_file_bridge.py` 覆盖首次进入、暂停/恢复、停止、进程常驻、再次进入以及 `CLOSE_TIMEOUT` 后安全重试。iOS 真实手指显隐/前后台/退出与 Release 退出仍待人工验收。
- Android 返回键：战斗内首下 Back 打开暂停层，PID 与前台 Activity 保持；证据 `~/.warfire/smoke/android-backqa-paused.png`。
- Android UTS 证据：HBuilderX CLI 编译成功；`adb install` 基座成功；`GodotAppLauncher` 从 `com.warfire.mobile` 启动并带启动 extras；uiautomator 可见 `WARFIRE` / `BOOT SCENE`；返回后回到 `io.dcloud.uniappxv.UniAppActivity`。
- Android Bridge 事件证据：`WARFIRE_RUNTIME_BRIDGE available=true mode=LOCAL config_bytes=206`；`WARFIRE_RUNTIME_EVENT` JSON 含 `eventId/type/matchId/reason/tick/payloadJson`；SharedPreferences 顺序 `LAUNCHED -> MATCH_ENDED -> EXITED`。
- Android Bridge 生命周期证据：custom base 连续 5 轮 pause/resume；Home/前台 `APP_PAUSED`/`APP_RESUMED` 且 PID 保持；`WARFIRE_RUNTIME_CLOSE accepted=true state=CLOSING`。
- Android 返回证据：PID `18993 -> 19809`，ProcessPhoenix 重启后约 0.82 秒回到 `UniAppActivity`；持久 launch count `2`，页面显示“已返回大厅”。
- Android 重复性证据：连续 10 次启动/退出均回到大厅，launch 计数到 `22`，事件队列为空；双击只产生一个 Godot 实例。
- Android 高频隔离证据：60 秒运行态 `bridgeCallCount=18`。
- Android 错误证据：非法 schema 为 `ERROR/CONFIG_INVALID`，ONLINE 缺 ticket 为 `ERROR/TICKET_MISSING`；均有返回大厅界面。
- 最新完整证据目录：`~/.warfire/smoke/p0a-20261213-154442/`。
- iOS hybrid Debug QA 证据（2026-12-15）：`com.warfire.game` 本地重签 IPA 安装到 iPhone 11；fresh install 后大厅正常显示（首次启动有系统无线数据权限弹窗，选择“不允许”即可继续本地单机）；程序化自动进入同一 `launchGodot` 路径日志 `WARFIRE_IOS_QA_AUTO_ENTER ACCEPTED`、`Setting up an OpenGL ES 3.0 context`、`WARFIRE_RUNTIME_EVENT LAUNCHED matchId=ios.qa.20261215`；`WARFIRE_RENDER_QA=1` 结果 `ok=true`、FPS `60/60/60/60/60`、Tick Rate `19.99/s`、`simulation_version=0.1.3`、`entities=19`。证据目录 `~/.warfire/smoke/p0b-ios-final-d1bcd93/`。该包是“最近云基座 + 本机重编框架/PCK/调试资源 + 授权重签”，不是纯云包也不是正式基座；从干净提交 `e20d66e` 的纯云打包重试仍被 DCloud 当日额度拒绝（`~/.warfire/smoke/p0b-pure-cloud-e20d66e-20261215.log`），待额度恢复补打。真实手指返回大厅、前后台、显隐循环、原生 `CLOSE_TIMEOUT` overlay 与大厅退出 App 未验证，列人工清单。
- 2026-12-15 新 iOS hybrid Debug QA（对应代码 `a7e3856`）已本地重签并解包校验：`apps/mobile/unpackage/debug/iOS_debug_vapor.ipa` SHA-256 `1aff74dea264bf66e706da03bdb1320b6cb345f89be243e834af42f875f71e40`，含 `CLOSE_RETRY`/`closeRetryPending`/`developmentQaEnabled`/`get-task-allow` 及新 UTS framework；证据 `~/.warfire/smoke/p0b-ios-hybrid-a7e3856-20261215/`。**该包今天未安装、未真机测试，计划明天测试。** Replay 高帧率播放修复晚于该包，未包含在 `1aff74...` 中；明天测试前如需带上该修复须重新本地重签。
- 未完成项不得标记为通过；模拟器不能替代真机验收。

#### 历史 Android 验证证据

- 设备：Xiaomi 25019PNF3C，HyperOS OS4.0，Android 17 / API 37，arm64-v8a
- Activity：`com.warfire.host/.MainActivity`
- Godot：`4.8.stable.official.6b1d9928d`，OpenGL3 / `gl_compatibility`
- 触控日志：`Warfire touch received: (600.0, 270.0)`
- 引擎销毁日志：`GodotRenderer: Destroying Godot Engine`
- 截图（本机不入库）：`~/.warfire/smoke/android-host-fullscreen.png`、`~/.warfire/smoke/android-host-touch.png`
- AAR 和 APK 构建产物不提交 Git；`apps/native-smoke/` 已从仓库移除，原复现说明随完整归档保存在 `~/.warfire/archive/native-smoke-20261216/android/README.md`。
