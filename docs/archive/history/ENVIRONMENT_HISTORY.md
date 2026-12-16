# 烽火纪元开发环境历史记录

> 归档说明：以下为 2026-12-16 `docs/ENVIRONMENT.md` 原文快照，仅作追溯，不代表当前构建入口或现行规范。历史路径、旧宿主记录与旧验收流水均原样保留。现行环境请以 `docs/ENVIRONMENT.md` 与 `docs/STATUS.md` 为准。

---

# 烽火纪元开发环境现状

> 更新时间：2026-12-16
> 适用阶段：Godot 完整客户端 App（ADR-0013）、P1 可玩垂直切片、P2 1V1 权威网络与 Room 控制面
> 依据：`AGENTS.md`、`Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md` §1/§12/§15、`docs/testing/PERFORMANCE_BUDGET.md`

> **当前阶段说明（2026-12-15）**：项目仍在开发，**暂不进入发布准备**。正式 Android applicationId / iOS Bundle ID、发布签名、商店资料与审核配置均未确定，由项目负责人到发布阶段另行指定。当前 `com.warfire.game` 只是开发调试标识，不作为正式发布 ID；历史上的 `com.warfire.mobile` 仅为旧 cloud/hybrid 归档，不是当前构建目标。

> **架构修订（2026-12-15，ADR-0013）**：客户端已改为 Godot 4.8 完整 App（Boot 大厅 + Battle + Replay）。uni-app x、UTS、HBuilderX、DCloud 云/离线打包、Engine-resident 宿主与 Android ProcessPhoenix 返回链已从产品路径移除；相关章节只作历史环境记录。

## 1. 结论

- **开发机整体满足要求**：Apple Silicon、Godot 4.8 Stable、Xcode/CocoaPods、Android SDK/JDK 17 均已就绪。
- **Godot 4.8 导出模板已安装**：Android 与 iOS 模板路径、版本均已确认。
- **Android 真机已验证**：Xiaomi 25019PNF3C（HyperOS OS4.0 / Android 17）已安装当前 0.2.1 APK 并完成 Render/Visibility/四时代 UI/战斗维修 QA；OPPO PFVM10（Android 12）完成当前 0.2.1 APK 的 Replay UI 1×/暂停/4×/Seek 复测。历史 `GodotFragment`/Runtime Bridge/native-smoke 嵌入只作归档，不是当前产品路径。
- **iOS 工具链已就绪**：Xcode 27.2、iOS 27.2 SDK、CocoaPods 1.17.0、真机 iPhone 11、5 个有效签名证书；iOS 导出可生成 Xcode 工程和 XCFramework，暂无工具链缺失。
- **iOS 0.2.1 真机复验（自动项）**：iPhone 11（UDID `00008030-0009203A263B402E`）2026-12-16 阶段 4 已 fresh uninstall 后恢复安装 Release 配置 QA IPA `0dae65cc...`，冷启动停在正常大厅（证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`）；联调使用的 LAN Debug QA IPA `bd991ee...`（含 `NSLocalNetworkUsageDescription`）与桌面 Godot Boot/Battle UI 完成真实 LAN 1V1 联调，CoreDevice HID 自动注入允许本地网络/无线数据权限并完成加入、准备、进入 Battle、采集命令 ACK、返回大厅，证据 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`。上述均为自动注入，不写成真实手指通过；真实手指系统手势退出、raw 双指缩放、小屏“更多”等人工项仍未勾选。
- **P1 三档平衡冻结（2026-12-16）**：按现有三档矩阵冻结定位，不改内容包、AIProfile、阈值或已有 APK/IPA：`ai.normal` 为标准四时代 P1-D 主线（3 Seed 均在 Tick `10092` 结束、双方 `age.4`、无研究死锁、性能预算通过）；`ai.easy` 为低压力快节奏早期决战（约 Tick `3348` / 双方 `age.3`），不承担四时代展示职责；`ai.hard` 为更早扩军/进攻的早期决战（约 Tick `2544` / 双方 `age.2`）。P1 完整收官仍因真实手指等人工项未确认而不勾选。
- **P2-A/B/C/D 客户端控制面、联机大厅/房间 UI、Battle 重连与资料/战绩已实现**：`WarfireBackendConfig`、`WarfireBackendSession`、`WarfireBackendClient`、可注入 HTTPRequest transport、Boot 单人/联机入口、房间列表/创建/加入/准备/离开/开始与票据交接均已完成；Battle 支持 `room_id` 鲜票 `join-ticket` provider、有界退避重连、`RESYNC_RESPONSE` 恢复、认证/快照/Tick 校验、重连/失败覆盖层、MATCH_END/退出清理；控制面新增 `GET /api/v1/matches/{matchId}` 与 `GET /api/v1/players/me/matches?limit=N`，联机大厅新增“资料 / 战绩”面板、昵称修改、最近比赛摘要与空/错/离线状态。控制面 218 项、联机大厅 168 项、大厅 71 项、Battle 网络客户端 105 项、生命周期 56 项回归通过；Maven 20 项通过；修复房间轮询与用户操作竞争（`NETWORK_REQUEST_BUSY`）、Android 缺少 `INTERNET` 权限和过期文案；iPhone 11 + 桌面 Boot/Battle UI 真实 LAN 1V1、1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动的 4V4 真实 LAN、桌面真实后端资料/战绩闭环，以及本机 UDP 弱网代理回归已通过（自动注入/本机回环，4V4 拓扑不是 8 台物理设备，证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`）；Android OPPO 当前 adb 已连接、Wi-Fi radio 开启但未关联/无默认路由（历史 ColorOS 安装安全验证阻塞）未联调；8 台物理设备、真机弱网仍待完成。
- **远程 PostgreSQL/Redis 可用**：已创建独立数据库 `warfire_dev`，Redis 使用独立 DB 11。项目基线已定为 PostgreSQL 16.15，允许范围 16–18 受支持主版本（见 ADR-0008）。
- **工程骨架已开始**：`game/godot/`、P1 本地可玩主场景、P2 Headless ENet 基线和 `backend/spring-app/` 均已创建；Spring Boot 已连接 `warfire_dev` 并完成 Flyway 基线迁移。
- 本文件只记录环境和当前验证状态；本机 Game Server Agent 与 4V4 Headless 网络基线已可用，生产多实例 Agent、4V4 多真机联机仍未完成。Godot 独立 App 的双端构建与设备验证状态以本文件当前章节和 P0 文档为准。

## 2. 开发机

| 项目 | 当前值 | 状态 |
|---|---|---|
| 机型 | Apple M5，24 GB RAM | 满足 |
| 系统 | macOS 27.2.1（arm64） | 满足 |
| 可用磁盘 | 约 590 GB | 满足 |
| Git | 2.54.0 | 满足 |
| Git 远程 | `git@gitee.com:wcd2/age-of-warfire.git` | 满足 |
| Git LFS | git-lfs 3.8.1，已执行 `git lfs install` | 客户端已装，未启用 Gitee LFS |

> Git LFS 说明：Gitee 免费版 LFS 配额为 0 GB，LFS 仅对付费企业开放。当前仓库未添加 `.gitattributes`，不要直接把大体积美术/音频提交到 Git。后续可选方案见 §9。

## 3. Godot

| 项目 | 当前值 |
|---|---|
| 编辑器 | `/Applications/Godot.app` |
| 版本 | `4.8.stable.official.6b1d9928d` |
| 导出模板 | `~/Library/Application Support/Godot/export_templates/4.8.stable/` |
| 模板版本文件 | `4.8.stable` |
| Android 模板 | `android_debug.apk`、`android_release.apk`、`android_source.zip` |
| iOS 模板 | `ios.zip`（含 `libgodot.ios.release.xcframework`、MoltenVK） |
| Android SDK 设置 | `export/android/android_sdk_path = /Users/wangchangdian/Library/Android/sdk` |
| Java SDK 设置 | `export/android/java_sdk_path = /Users/wangchangdian/Library/Java/JavaVirtualMachines/ms-17.0.20.1/Contents/Home` |

已完成的验证：

- 使用临时 Godot 工程成功导出 **Android debug APK**（约 26 MB），签名、对齐、校验均通过。
- 使用临时 Godot 工程导出 **iOS Xcode 工程**，XCFramework、MoltenVK、PrivacyInfo、Xcode 工程文件均已生成；导出因临时工程没有 App 图标而在图标校验处报错，属于预期，真实工程补齐图标后应可继续。
- Godot 编辑器设置已通过一次 headless 启动验证，配置未被重置。

> 注意：Godot Editor、Android 模板、iOS XCFramework 必须保持同一 4.8 Stable 版本，禁止单独升级其中一项。

## 4. Android

| 项目 | 当前值 |
|---|---|
| Android Studio | 2026.1 |
| SDK 根目录 | `/Users/wangchangdian/Library/Android/sdk` |
| platform-tools | 37.0.0（adb 可用） |
| build-tools | 36.1.0 |
| platforms | android-36、android-36.1（另有 34） |
| cmdline-tools | `cmdline-tools/latest`，24.0.0 |
| NDK | 29.0.14206865（Godot 4.8 推荐）；30.0.16248370 仍在 |
| CMake | 3.22.1 |
| JDK | OpenJDK 17.0.20.1（Godot 使用）；系统默认 JDK 21 |
| 调试签名 | `~/.android/debug.keystore` 已存在 |

### 4.1 真机环境检查（历史，2026-12-13；当前 0.2.1 设备见 §6）

| 项目 | 当前值 |
|---|---|
| 品牌/型号 | Xiaomi 25019PNF3C |
| 系统 | HyperOS OS4.0，Android 17（API 37），arm64-v8a |
| adb 状态 | `device`（已授权） |
| 安装状态 | 成功（`Performing Streamed Install / Success`） |
| 启动状态 | 成功；`topResumedActivity=com.warfire.envsmoke/com.godot.game.GodotAppLauncher` |
| 渲染日志 | `renderingDevice: opengl3`、`renderer: gl_compatibility`，无 Godot fatal error |
| smoke APK | `~/.warfire/smoke/warfire-env-smoke.apk`（26 MB，已签名） |
| 截图 | `~/.warfire/smoke/android-smoke.png`（本机，不入库） |

首次安装时曾被 HyperOS 以 `INSTALL_FAILED_USER_RESTRICTED` 拒绝；在手机“设置 → 更多设置 → 开发者选项”中开启 **USB 调试、USB 安装、USB 调试（安全设置）** 后，安装和启动均成功。换机或重装系统后需重新确认这些开关。

### 4.2 历史归档：Android 原生宿主嵌入（GodotFragment，ADR-0013 已移除）

> 以下仅记录旧嵌入宿主验证，不是当前 Godot 完整 App 的产品入口或验收依据。

原路径：`apps/native-smoke/android/`（已从仓库移除；完整本机归档：`~/.warfire/archive/native-smoke-20261216/android/`）

| 项目 | 当前值 |
|---|---|
| 宿主包名/Activity | `com.warfire.host` / `com.warfire.host.MainActivity` |
| Gradle / AGP | 8.14.5 / 8.13.2 |
| JDK | OpenJDK 17.0.20.1 |
| Godot 库 | `org.godotengine:godot:4.8.0.stable` |
| Godot 工程 AAR | `game/godot/build/android/warfire.aar`（约 722 KB，构建产物不提交；插件内副本随仓库提交） |
| 宿主 APK | `~/.warfire/archive/native-smoke-20261216/android/app/build/outputs/apk/debug/app-debug.apk`（本机归档；arm64 debug，约 67 MB，不入库） |
| 全屏 | 状态栏/导航栏隐藏，横屏 |
| 触控 | 验证通过，日志 `Warfire touch received` |
| 前后台 | PID 保持不变，无崩溃 |
| 返回 | 日志 `GodotRenderer: Destroying Godot Engine`，进程进入系统缓存 |
| 重复启动 | 连续启动/退出 3 次，无 fatal exception |

验证截图（本机不入库）：

- `~/.warfire/smoke/android-host-fullscreen.png`
- `~/.warfire/smoke/android-host-touch.png`

### 4.3 历史归档：Android GodotRuntime Bridge（P0-A，ADR-0013 已移除）

> 以下仅记录 2026-12-13 旧嵌入宿主阶段的验证；当前客户端是 Godot 完整独立 App，不再使用 uni-app x、UTS 或 GodotRuntime Bridge 产品入口。

- Bridge 源码：`apps/mobile/uni_modules/godot-runtime/utssdk/app-android/`
- GDScript 客户端：`game/godot/scripts/native/godot_runtime_bridge.gd`
- Native smoke 通过 Kotlin 符号链接编译同一份 Bridge 源码，避免测试副本与 UTS 实现漂移。
- Debug QA receiver：`uts.sdk.modules.godotRuntime.WarfireRuntimeQaReceiver`，受 `android.permission.DUMP` 保护且 Release non-debuggable 进程 no-op。
- 真机已验证：
  - `LAUNCHED.matchId=local.p0a.smoke`
  - pause/resume 状态 `RUNNING -> PAUSED -> RUNNING`
  - 暂停期间战斗计时保持 `00:13`，恢复 3 秒后为 `00:15`
  - Home → 前台收到 `APP_PAUSED` / `APP_RESUMED`，PID 保持
  - custom base 连续 5 轮 pause/resume
  - close 返回 `accepted=true`，EXITED 先落盘；ProcessPhoenix 后约 0.82 秒回到大厅
  - 进程 PID 变化但持久 launch count 递增，页面恢复“已返回大厅”
  - 连续 10 次启动/退出全部回到大厅，双击只创建一个 Godot 实例
  - 60 秒运行态 `bridgeCallCount=18`
  - SharedPreferences 事件顺序 `LAUNCHED -> MATCH_ENDED -> EXITED`
  - 非法 schema / 缺 ticket 分别产生 `ERROR/CONFIG_INVALID` / `ERROR/TICKET_MISSING`
- 本机证据：`~/.warfire/smoke/p0a-20261213-154442/`，包含截图、logcat、事件 XML 和 30 秒 MP4。

环境约束：

- 2026-12-13 历史记录：HBuilderX 云打包每日额度已耗尽，当时 `apps/mobile/manifest.json` 的 `versionCode=13` 官方自定义基座尚未重打；2026-12-15 已由 `bc064c3` 云打包生成 `com.warfire.mobile` v13 APK，但该 APK 不是当前 HEAD，当前 HEAD 产物对齐仍待云打包额度恢复后重打。
- 为继续验证，本次以本地组装 QA 基座装入最终 UTS DEX 与当前 AAR，完成了 U1–U6 的平台集成检查；该 APK 仅为测试产物。
- 2026-12-15 已对 `bc064c3` 的官方 v13 基座复跑主要证据；当前 HEAD 变化后仍需重打并从新产物复跑，后台 5 分钟已完成，低内存压力仍待专项。

## 5. iOS

| 项目 | 当前值 |
|---|---|
| Xcode | 27.2（Build 27B52） |
| iOS SDK | 27.2 |
| CocoaPods | 1.17.0 |
| 模拟器 | iOS 27.0 运行时可用 |
| 真机 | iPhone 11 `iPhone12,1`，UDID `00008030-0009203A263B402E`，iOS 27.2.1（24B156）；`devicectl device info details` 报告 connected / paired / booted / wired；2026-12-16 阶段 4 fresh uninstall 后恢复安装 Release QA IPA `0dae65cc...`，冷启动停在正常大厅（截图 SHA-256 `6b3ddf4a...a32d9`）；联调使用的 LAN Debug QA IPA `bd991ee...` 保留归档；上一 Debug IPA `ac095967...` 自动 QA 与 `22d83b94...` 人工验收仅对应各自基线 |
| 签名 | 5 个有效证书，含 Distribution 证书 |
| Godot iOS 导出 | 成功生成 `Warfire.xcodeproj`、XCFramework、pck、图标和签名 IPA |
| 签名 Profile | `WarfireGame_Development_iPhone11`，UUID `bc54b8df-19e6-447e-bfec-cd7832854311` |
| 设备 arm64 构建 | 成功签名并导出 `Warfire.ipa`（`com.warfire.game`） |
| 真机安装 | 2026-12-16 阶段 4 fresh uninstall 后安装归档 Release 配置 QA IPA `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`（SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`，Xcode Release/Development Profile，非正式发布包）；冷启动正常大厅，截图 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/release-qa-lobby.png`。联调 LAN Debug QA IPA `bd991ee...` 归档保留 |
| 已确认 | Release QA `0dae65cc...`：大厅横屏/中文/安全区正常、无崩溃；无“退出 App”按钮、旧位置点击无响应且无 `OS.kill`、8 个 QA flag/三组环境变量/文件桥均不生效、可进入实战并退出返回大厅；证据 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`。2026-12-16 阶段 4 再次 fresh uninstall/install 并冷启动正常大厅：`~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`。LAN Debug QA `bd991ee...`：iPhone 11 + 桌面 Boot/Battle UI 经真实 LAN 1V1 完成游客登录、房间创建/加入/准备/开局、Battle、iPhone 采集命令 ACK（食物 300→330→380→1270）、桌面 owner 鲜票重连与重连后命令、双方返回大厅；证据 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`。CoreDevice HID 为自动注入，不是 raw 手指通过 |
| 历史 Apple Embedded smoke | `apps/native-smoke/ios/` 已从仓库移除；完整本机归档 `~/.warfire/archive/native-smoke-20261216/ios/`，仅为历史嵌入调查，不属于当前产品路径 |
| 待完成 | 当前 Release 配置 QA 包真实手指系统手势退出；Debug/Release 均仍需项目负责人确认的真实手指生命周期、raw 双指缩放、音频/安全区/横屏/中文文案、小屏或大字号“更多”；正式 Distribution 发布包未构建 |

已知限制：

- Godot 4.8 `ios.zip` 的模拟器切片存在架构不匹配：simulator `libgodot.a` 为 x86_64，AccessKit simulator 切片只有 arm64；ARM64 构建缺少 `_main`，x86_64 构建缺少 `accesskit_*`，因此当前 iOS 模拟器无法完成链接。证据见 `~/.warfire/smoke/godot-standalone-ios-20261215/ios-simulator-blocker.txt`。
- 旧的 5 个 Provisioning Profile 归属 `com.fhnotary.ExistingEvidence`，不能用于 `com.warfire.game`；已使用新创建的 `WarfireGame_Development_iPhone11` Profile 完成签名。
- 签名材料存放在本机 `signing/ios/`（已加入 `.gitignore`，不提交）：mobileprovision、development.cer、CSR。
- Profile 已安装到 `~/Library/MobileDevice/Provisioning Profiles/`。

历史 P0-B 嵌入约束（ADR-0013 已移除）：

> 以下只用于追溯旧 Engine-resident/UTS 宿主链，不是当前 Godot 独立 App 的构建要求。

- Godot 引擎必须先完成 `apple_embedded_main` 初始化，再创建 `GDTViewController`；否则 `GDTView` 初始化会访问未建立的 Godot 全局状态并崩溃。
- 嵌入式启动器按可执行文件 basename 查找 pck；独立 smoke 使用 `Warfire`/`Warfire.pck`，uni-app x 正式基座 executable 为 `UniAppX`，因此 `tools/build_ios_godot_runtime.sh` 同时物化内容一致的 `UniAppX.pck`。
- 2026-12-15 已用 DCloud 官方 `uts-development-ios` 插件包补齐缺失的 `static/tots/swift-parser-cli`（包 MD5 `2bdd39b549c960e1ab87b064b044683b`，parser MD5 `508aff78f2e5c1faa15acc61f064f8d6`，Apple Developer ID 签名有效）；HBuilderX 本地 iOS UTS 模块编译已通过，文件桥生命周期回归通过。正式 iOS 基座、触控、音频和显隐循环仍未真机验收，不能标记 P0-B 通过。

Xcode 27.2 比 Godot 4.8 发布仅晚两天，真机兼容性仍需实测确认。

## 6. Godot 完整客户端 App（当前，ADR-0013）

| 项目 | 当前值/入口 |
|---|---|
| 启动入口 | `game/godot/scenes/boot/Boot.tscn` |
| 大厅行为 | 停留大厅；AI 难度持久化；进入 Battle；大厅退出 App 二次确认 |
| 比赛退出 | 停止模拟/网络/音频，恢复 pause/audio 状态后返回 Boot |
| Android 构建 | `./tools/build_android_debug_apk.sh` → `game/godot/build/android/lobby-<timestamp>/Warfire.apk` |
| iOS 构建（Debug） | `WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_debug_ipa.sh` → `game/godot/build/ios/lobby-<timestamp>/Warfire.ipa` |
| iOS Release 配置 QA 构建 | `WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_release_qa_ipa.sh` → `game/godot/build/ios/release-qa-<timestamp>/Warfire.ipa`（Development 签名，非正式发布包） |
| 开发包名 | Android/iOS 当前均为 `com.warfire.game`；正式 ID 未配置 |
| Android 设备 | Xiaomi 25019PNF3C `e0ca50c3`（Android 17 / API 37）完成 0.2.1 Render/Visibility/四时代 UI/战斗维修 QA；OPPO PFVM10 `ONUCBAGQTWQGGIJB`（Android 12 / API 31）完成 0.2.1 Replay UI 复测；2026-12-16 OPPO adb 已连接、Wi-Fi radio 开启但 `wlan0` 未关联（NO-CARRIER、无 IP/默认路由），且历史 ColorOS 安装安全验证阻塞，未完成 LAN APK 真机联调 |
| iOS 设备 | iPhone 11（UDID `00008030-0009203A263B402E`，iOS 27.2.1）已连接；2026-12-16 阶段 4 当前安装 Release 配置 QA IPA `0dae65cc...` 并停留正常大厅；联调 LAN Debug QA IPA `bd991ee...` 与上一 Debug IPA `ac095967...`、旧包人工记录 `22d83b94...` 均保留归档，互不覆盖 |
| Android 产物 | 当前联机 LAN Debug APK `game/godot/build/android/lan-20261216-140000/Warfire.apk`（SHA `ecc229c45bab7e2f8a556f701794a78163b8f2f17380f6797714144ab6c80e0d`，含 `android.permission.INTERNET`，未在当前离线 OPPO 上安装）；历史单机 `lobby-20261215-173501/Warfire.apk` 缺 INTERNET，仅归档 |
| iOS 产物（当前安装） | `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`，SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`（Xcode Release/Development 签名 QA；2026-12-16 阶段 4 已恢复安装到 iPhone 11，非正式发布包） |
| iOS 产物（归档 LAN Debug QA） | `game/godot/build/ios/lan-20261216-135901/Warfire.ipa`，SHA-256 `bd991ee046c4b30e4685c65a0fd75da6cb0ba3329558265fe8b4fc5d4a906b54`（含 `NSLocalNetworkUsageDescription`；联调后从设备移出并归档）；上一 Debug 基线 `lobby-20261215-173519/Warfire.ipa`（SHA `ac095967...`）保留归档 |
| 当前证据 | Android Xiaomi `~/.warfire/smoke/p1d-android-qa-20261215/EVIDENCE.md`；Android Replay `~/.warfire/smoke/p1-android-021-replay-20261215/EVIDENCE.md`；2026-12-16 真机 LAN 1V1 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`；归档 Release QA `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`；Debug 自动 QA `~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md`；旧包人工 `~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md` |
| 全量门禁 | 2026-12-16 阶段 4 执行 `tools/ci.sh --full`，日志见 `~/.warfire/smoke/p2p3-stage4-ci-full-20261216.log`（含新增本机 UDP 弱网代理 Smoke）；历史 Release QA 日志 `~/.warfire/smoke/p1-ios-release-qa-ci-full-20261215.log` 保留 |
| 当前验收矩阵 | `docs/testing/P0_NATIVE_INTEGRATION.md` 的 Godot 独立 App 章节；P1 汇总见 `docs/testing/P1_ACCEPTANCE_REPORT.md` |

大厅测试命令：

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_lobby_tests.gd
```

构建检查会拒绝旧 uni-app/UTS 宿主标记；标准 Godot 引擎自身模板中的内部 Activity/类不属于旧宿主链，不得混写成“已完全移除 Godot 引擎组件”。

### 6.1 历史归档：uni-app x / UTS / HBuilderX（ADR-0013 已移除）

> 以下 HBuilderX、DCloud、UTS、AAR、云基座和 hybrid 记录仅用于追溯历史环境和证据，不再作为当前构建、运行或验收入口。

| 项目 | 当前值 |
|---|---|
| HBuilderX | 5.39.2026120809 |
| 蒸汽模式支持 | Android 5.21+、iOS 5.11+，当前版本满足 |
| Web 蒸汽模式 | 需要 5.41+，当前版本不满足；本项目只做 Android/iOS，暂不影响 |
| 相关插件 | `uniappx-launcher`、`uniappx-vapor-launcher` 已存在 |

已创建 `apps/mobile/` 蒸汽模式工程并由 HBuilderX 导入。已创建 `uni_modules/godot-runtime` UTS 插件：

- Android P0 通过 `com.godot.game.GodotAppLauncher` 全屏 Activity 启动 Godot；AAR 已放入插件 `utssdk/app-android/libs/`。
- UTS v1 已实现 `launch/close/pause/resume/sendAppEvent/onGameEvent/offGameEvent/getRuntimeInfo`；Android Plugin v2 与 GDScript 客户端共用 `docs/native/GODOT_RUNTIME_CONTRACT.md` 契约。
- iOS 侧 Engine-resident Swift/ObjC/UTS 桥和 `exitApp` 已落盘；桥接源码位于 `native/ios/Embedding/`，由 `tools/build_ios_godot_runtime.sh` 生成忽略入库的 device-arm64 动态 `WarfireIOSGodotEmbedding.framework`：脚本先将同版本 Godot/MoltenVK/AccessKit 静态库预链接进动态框架，再执行 `strip -S -x`。框架使用 ObjC Clang module，不携带本地 Swift `.swiftmodule`，避免云端 Xcode/Swift 版本不兼容；PCK 每次从当前 Godot 工程重新导出。`tools/compile_ios_uts.sh` 已通过；hybrid Debug QA 已完成程序化真机验证，纯云正式基座与人工交互验收仍待完成。
- **v12 自定义基座已通过 HBuilderX CLI 云打包成功**：
  - 包名：`com.warfire.mobile`
  - 产物：`apps/mobile/unpackage/debug/android_debug_vapor.apk`（约 44 MB）
  - APK 已确认包含 `com.godot.game.GodotAppLauncher`、`assets/godot/` 和 `libgodot_android.so`
- HBuilderX CLI 编译成功；v12 自定义基座已手动安装（`com.warfire.mobile`）；真机已验证“大厅 → `GodotAppLauncher` → Battle”。当前基座已能在页面侧收到 `LAUNCHED` 事件。
- 本地 QA 基座已包含最终 `closeRuntime/getRuntimeState` 包装和宿主回跳，实测 close 后可返回大厅。
- 2026-12-13 历史记录：官方 `versionCode=13` 基座曾因当日额度耗尽未生成；2026-12-15 已由 `bc064c3` 云打包生成并验证，但仍需从当前 HEAD 重打。`native-view` 内嵌方案仍未实现；Android P0 当前采用“可证据化进程重建 + 事件/状态恢复”的降级方案。

### 7.1 P1 iOS 可玩版验证

- 主场景已切换为 `game/godot/scenes/game/Battle.tscn`。
- 中文字体使用项目内 `Noto Sans SC` OFL 子集，避免依赖 iOS 系统字体；`FONT_MANIFEST.json` 固化字符集与 TTF 哈希，重新生成固定上游 `v41`。当前 UI 子集为 586 字符、146264 字节，`--check` 已通过（SHA-256 `e0babd2c37db4eea43716e5e3619aec23ee704a03d60fa8ad74fc8a501f08b9a`；`chars_sha256=53e4b6c6dce4a0928eee3d2d2de8944585e144a648964c897b02d81a492701d9`）。
- iPhone 11 真机截图：`~/.warfire/smoke/ios-battle-final5.png`（本机证据，不入库）。
- 历史（批准前，2026-12-14 `0.2.0` 修复批次）：65 项 Simulation、61 项 Visibility、24 项 Time Limit、22 项 Technology Tree、32 项 Pathfinding、17 项 Combat Targeting、62 项 Input Gesture、16 项 Formation、10 项 Movement 和 90 项 Battle UI/命令集成通过；后端 Maven 10 项通过。2026-12-15 AI smoke 在使用内容包 `AIProfile` 后 crossroads Tick `2588`、grand frontier Tick `2429`，均 0 deferred；两局均未到 `age.4`，见 P1-D 阻塞记录。以下 0.1.2/0.1.3 数据仅保留为历史性能基线。
- iPhone 11 上一 0.1.2 构建：`WARFIRE_RENDER_QA=1` 五次 1 秒采样 FPS `59/60/60/60/60`（最低 59、平均 59.8），Tick Rate `19.96/s`，结束 Tick 160，实体 19，`ok=true`；证据 `~/.warfire/smoke/p1-playability-20261214/iphone11-render-qa.json`。真实手指触控矩阵仍未完成。旧的 0.1.1 `WARFIRE_AI_PERF_QA` 数据仅作历史对照。
- Xiaomi 25019PNF3C 提交 `c0900e4` 上一 0.1.2 Debug 构建使用 `simulation_version=0.1.2`：`WARFIRE_RUNTIME_PROBE=1` + `WARFIRE_DRAW_PROBE=1` 实测 120 FPS、Tick Rate 19.8–20.0/s；crossroads 实体 19、Tick 1.5–1.9ms、地图 0.01ms、实体绘制 3.2–3.8ms；grand frontier 实体 49、Tick 2.9–3.2ms、实体绘制 6.0–6.8ms；两张图均 0 deferred。证据：`~/.warfire/smoke/p1-playability-20261214/`。
- 历史（2026-12-13 旧构建）：iPhone 11 执行 `WARFIRE_LOCAL_QA=1`，结果 `ok=true`、`tick=27`、无 failures；旧截图保存在 `~/.warfire/smoke/p1-ios-touch-20261213/`。当前 0.2.1 自动 QA 结果见下方新证据，不能与该旧记录混用。
- 上述 0.1.1 性能 JSON 仅作为历史对照；当前构建的 120 FPS/20 Tick 证据通过 `WARFIRE_RUNTIME_PROBE`/`WARFIRE_DRAW_PROBE` 实时日志采集，持久化结果见 `~/.warfire/smoke/p1-playability-20261214/`。
- 0.1.2 性能验证使用 native-smoke `com.warfire.host`；该数据只代表上一构建。2026-12-15 已用当前正式自定义基座补测 Android/iOS 的 `0.2.0` 内容/`0.1.3` 模拟渲染与 Tick，见下条。
- 2026-12-14 HBuilderX CLI `compile app-android --uni_module godot-runtime` 编译成功；当时 `compile app-ios` 被本机 HBuilderX 缺失 `swift-parser-cli` 阻塞。
- 2026-12-15 `swift-parser-cli` 已按官方插件包修复；`tools/build_ios_godot_runtime.sh && tools/compile_ios_uts.sh` 通过，HBuilderX 日志无 `编译失败/error:/Undefined symbols`。编译脚本会主动检查日志，不能只信 HBuilderX CLI 退出码。
- 2026-12-14 已使用 HBuilderX CLI 云打包 `com.warfire.mobile` 上一 0.1.2 自定义基座（Android 云端证书，`iscustom=true`），安装后 `WARFIRE_RENDER_QA=1` 实测 120 FPS、19.88 Tick/s、`simulation_version=0.1.2`、`ok=true`；该证书仅用于开发调试基座，不是正式发布签名。
- 2026-12-15 Android 官方自定义基座（干净提交 `bc064c3` 云打包，`com.warfire.mobile` versionCode `13`，APK SHA-256 `58182da6c21ffd1594c159c529f69459d4bd8f65a4c972c69cfd7b3aa08ed5aa`）真机验证：大厅 → 全屏 `GodotAppLauncher` → `LAUNCHED`（`matchId=local.p0a`）；真实 adb 点击开始作战；Back 进入暂停层、计时冻结 `00:45→00:45`、继续后恢复 `00:48`；Home 后台 62 秒收到 `APP_PAUSED`→`APP_RESUMED`，PID 保持 `14071`，恢复后从 `01:10` 继续到 `01:13`；比赛内退出回大厅显示“已返回大厅 / USER_EXIT”，按 ADR-0011 使用 `ProcessPhoenix`（PID `14071→24494`，引擎非常驻）；连续重进到 `launch #5` 每次重新启动；大厅退出 App 后进程结束并回到桌面。`WARFIRE_VISIBILITY_QA` `ok=true`；`WARFIRE_RENDER_QA` `ok=true`、FPS `119–121`、平均 `120.2`、Tick Rate `19.90/s`、`simulation_version=0.1.3`、`entities=19`。证据：`~/.warfire/smoke/p0b-android-current-20261215/`。该 APK 来源是 `bc064c3`，不是当前 HEAD；DCloud 额度未恢复前不得写成“当前 HEAD Android 通过”。
- 2026-12-15 Android 真机手动验收（仍为 `bc064c3` 基座，使用本地 `launch app-android --customType device` 下发当前调试资源，未云打包）：P0-B 全部通过——大厅/进入/`LAUNCHED`、农民选择/食物与木材采集、暂停/恢复（`01:30` 冻结后恢复 `01:33`）、Back（`01:42` 冻结）、Home 64 秒（`APP_PAUSED`→`APP_RESUMED`、PID `30264` 不变、计时 `00:02→00:02`）、比赛内退出（PID `30264→571`、`USER_EXIT`、`EXITED`、ProcessPhoenix）、连续 3 次重进（`launch #4/#5/#6`、每局 `00:02`）、大厅退出 App（PID `2502→<none>`）、Visibility/Render QA `ok=true`（Render 119–121 FPS、19.93 Tick/s）。P1 手动验证覆盖框选、移动、攻击移动、停止、采集、建造兵营、训练剑士、编队保存/召回、小地图跳转、结算层与回放入口；日志/截图见 `~/.warfire/smoke/android-manual-20261215/`。测试发现高帧率下 Replay 播放器 `_accumulator` 每帧清零导致 Tick 停在 0/2255，已在 `game/godot/scripts/presentation/replay_controller.gd` 修复并补 `run_replay_playback_tests.gd` 120 FPS 回归（13 项通过、`tools/ci.sh` 快速门禁通过），但设备在复测前断开，真机回放复测待补。
- 2026-12-15 iOS P0-B 修复：补上 `GDTAppDelegateService` 子类窗口属性与 scene-based `UniAppX.AppDelegate.window` 公共运行时适配，修复启动崩溃与首帧呈现崩溃；引擎初始化为 0.5 秒主队列调度，Debug QA 支持 `WARFIRE_IOS_QA_LAUNCH_CONFIG` 自动进入同一 `launchGodot` 路径，但该 hook 现在要求嵌入 Profile 的 `get-task-allow=true`；关闭 uni 统计以移除启动期网络噪音。提交 `acaf178`、`a2fbbd6`、`d1bcd93` 已推送。
- 2026-12-15 iOS **hybrid Debug QA** 真机验证（不是正式基座）：iPhone 11 fresh install（先卸载清掉旧 `Documents/uni-app-x` 缓存）后大厅正常显示，首次系统“允许使用无线数据？”弹窗在点选前停留（不阻塞本地模式）；卸载/重装时若保留旧 Documents 调试资源会黑屏，后续统一用 fresh install 或清理应用数据。程序化自动进入同一 `launchGodot` 路径日志 `WARFIRE_IOS_QA_AUTO_ENTER ACCEPTED`、`Setting up an OpenGL ES 3.0 context`、`WARFIRE_RUNTIME_EVENT LAUNCHED`（`matchId=ios.qa.20261215`）；`WARFIRE_RENDER_QA=1` 结果 `ok=true`、FPS `60/60/60/60/60`、Tick Rate `19.99/s`、`simulation_version=0.1.3`、`entities=19`、`tick=160`。证据：`~/.warfire/smoke/p0b-ios-final-d1bcd93/`（`qa-console.log`、`render_qa_result.json`、`lobby.png`）。该次已验证 IPA 的 SHA-256 为 `849118fcc06622c16eabf08bfb90df116966e378849904b778e00f03e9a50fdd`，备存在 `~/.warfire/smoke/p0b-ios-final-d1bcd93.ipa`；Bundle ID `com.warfire.game`，纯云包和 Release 证据待补，不得把 hybrid 包标成正式基座。
- 2026-12-15 iOS hybrid Debug QA 新包准备（对应代码 `a7e3856`，不安装、不测试、不云打包）：重新导出当前 Godot PCK/`WarfireIOSGodotEmbedding.framework`、编译当前 `unimoduleGodotRuntime.framework`，替换旧 hybrid 基座中的框架/PCK/uni-app 资源并使用 `WarfireGame_Development_iPhone11` Development Profile 重签。新 IPA 路径 `apps/mobile/unpackage/debug/iOS_debug_vapor.ipa`，SHA-256 `1aff74dea264bf66e706da03bdb1320b6cb345f89be243e834af42f875f71e40`；`codesign --verify --deep --strict` 通过，解包确认含 `CLOSE_RETRY/closeRetryPending/developmentQaEnabled/get-task-allow/isCloseRetryPending/isDevelopmentQaEnabled` 及新 UTS framework，Profile UUID `bc54b8df-19e6-447e-bfec-cd7832854311`、`get-task-allow=true`。证据：`~/.warfire/smoke/p0b-ios-hybrid-a7e3856-20261215/`。该包**计划明天再上 iPhone 11 真机测试**，当前不得标为已安装或已通过真机验证。Replay 高帧率播放修复晚于该包，未包含在 `1aff74...` 中；明天测试前如需带上该修复须重新本地重签。
- 2026-12-15 纯云打包复验（干净提交 `e20d66e`、Bundle ID `com.warfire.game`、`WarfireGame_Development_iPhone11` Profile）：HBuilderX CLI 完成本地 `项目 mobile 编译成功` 后提交云端，随后返回“你今天已打包很多次了，让云打包服务器休息休息吧，你可以明天再来”；CLI 退出码仍为 0，但日志明确为额度拒绝，不能标成成功。日志：`~/.warfire/smoke/p0b-pure-cloud-e20d66e-20261215.log`。额度重置的精确时间未知（提示“明天再来”，需后续重试确认）；本次未覆盖当时 IPA。Android 当前连接列表为空，不能从 `e20d66e` 重打/安装 v13；保留 `bc064c3` APK 的历史证据，不写成当前 HEAD Android 通过。
- 2026-12-15 Bundle ID/Profile 核验：用户重新下载的 `/Users/wangchangdian/Downloads/WarfireGame_Development_iPhone11.mobileprovision` 与仓库已有 Profile 文件逐字节一致，SHA-256 均为 `7a1f5003196c5e4ae4e259c41b7b1a14cc718e146d64e35b294f734eecb3c337`，UUID `bc54b8df-19e6-447e-bfec-cd7832854311`，App ID `TKHFWTT3L9.com.warfire.game`。仓库没有 `com.warfire.mobile` 的 iOS Profile；当前开发 QA 保留 `com.warfire.game`，正式包名统一列为发布前待办，不能静默换包名。
- 2026-12-15 iOS 启动告警：`~/.warfire/smoke/p0b-ios-final-d1bcd93/qa-console.log` 记录 `Class DCloudUTSConfig is implemented in both .../unimoduleGodotRuntime.framework/... and .../DCloudUTSExtAPI.framework/...`（以及 `unixv9C13BD4.framework`）重复类警告。当前 hybrid 包仍能启动大厅并完成 LAUNCHED/Render QA，但根因和 release 影响尚未证明；不得写成“无重复警告”，纯云包需复查。
- 2026-12-15 QA signal 9 说明：`qa-console.log` 末尾 `App terminated due to signal 9` 不是原生崩溃。该次运行使用 `WARFIRE_RENDER_QA=1` 且为 Debug QA 路径，`battle_controller.gd::_qa_exit()` 在 iOS Debug 下主动执行 `OS.kill(OS.get_process_id())` 结束 QA harness；复现命令见 §7.1，日志路径同上。该 `OS.kill` 不得用于比赛内退出、错误路径或静默异常处理。
- 2026-12-15 `class_addMethod(window)` 适配：`WarfireIOSGodotBridge.m` 在宿主 `AppDelegate` 缺少 `window`/`setWindow:` 时，通过 public Objective-C runtime 添加兼容 accessor，用 associated object 保存窗口，以适配 scene-based uni-app x 宿主与 Godot Apple Embedded 的窗口读取。它不是私有 selector，也不调用未版本化 Godot 内部 API，但属于进程级全局 class 修改；代码先用 `class_respondsToSelector` 防重复，仍存在宿主版本差异风险。当前只验证 iPhone 11 / iOS 27.2.1，发布前需覆盖 iOS 15 到当前系统并做真实显隐循环/前后台。
- 2026-12-15 `CLOSE_TIMEOUT` 安全重试：原生桥在 3 秒未收到 `MATCH_STOPPED` 时保持 `stopRendering` 与 `PAUSED`，保留游戏视图并显示原生“重试返回大厅”overlay；按钮只重新发送 `PAUSE_MATCH`/`STOP_MATCH`，不 dismiss、不强制返回。文件桥测试已覆盖“首次 STOP 未 ACK → 冻结/回 Boot → 重试 PAUSE/STOP → MATCH_STOPPED”；原生 overlay 真机点击与再次超时体验待人工验收，详见 `~/.warfire/smoke/p0b-close-retry-filebridge-20261215.log`。
- 2026-12-15 QA-only 门禁（ADR-0013 当前客户端）：Runtime Probe、Render/Zoom/Visibility/Age4 UI/P1 Combat/AI Perf/Local/Replay/Time Limit/Capture/Auto Start/Network QA/Network Trace/No Focus Pause/Debug Map/Replay Path/Client Trace 与 iOS 文件桥 `WARFIRE_IOS_*` 均由 GDScript `OS.is_debug_build()` 门禁；Release 配置包不启用。新增 `game/godot/tests/run_release_qa_gate_tests.gd` 12 项通过，并在 iPhone 11 Release 配置 QA 包上完成 8 个 `user://*.flag`、三组 QA 环境变量和文件桥变量的真机负向验证（证据 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`）；历史 hybrid Profile hook 只作 §3 归档。
- P1-B1/P1-D 四时代闭环（2026-12-15 更新）：`AGE_PROGRESSION_SPEC.md`、四时代 Age/科技/单位/建筑和科技树已落地；ADR-0012 已获项目负责人批准，`map.warfire_crossroads` 食物/木材/黄金调整为 `5000/3000/2200`，内容包升至 `0.2.1`（60 文件，Catalog Hash `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913`）。标准 AI `ai.normal` 增加最低人口建筑/最低防御/时代优先/最新时代单位字段；四时代闭环 83 项通过，双向 `age.4`，预算 `--strict`、双地图 AI smoke、Maven 与后端 V10 全链路通过；日志 `~/.warfire/smoke/p1d-age-progression-20261215.log`、`p1d-ai-smoke-crossroads-20261215.log`、`p1d-ai-smoke-grand-frontier-20261215.log`、`p1d-backend-dev-smoke-v10-20261215.log`。
- 2026-12-15 Xiaomi 旧 APK 补测（`037b1d00...`，来源 `0f9e37e`，非 0.2.1 新包）：`WARFIRE_RENDER_QA` `ok=true`（FPS `119/118/120/121/120`、平均 `119.6`、Tick Rate `19.938/s`、Tick `160`、实体 `19`）；`WARFIRE_VISIBILITY_QA` `ok=true`（`own_base=[8,8]`、`enemy_base=[39,39]`、`scout_id=19`）；回放 1× `Tick 0→51/2255`、暂停 `Tick 59`、4× `Tick 267`、Seek `Tick 597/2255`，高帧率回放卡 0 已复测修复；证据 `~/.warfire/smoke/android-p1-supplement-20261215/EVIDENCE.md`。设备在回放复测后断开，攻击/维修截图与 raw two-finger 真机项待补。
- 2026-12-15 iPhone 11 人工验收：项目负责人使用 Debug IPA `game/godot/build/ios/lobby-20261215-155200/Warfire.ipa`（SHA-256 `22d83b94949c708ba7c04f62228adff7c4c03e8178ce21d0187352643233fafd`）人工确认真实手指进入游戏、比赛内退出返回大厅、再次进入新局、前后台 5 分钟暂停/恢复、大厅退出二次确认取消/确定、音频/安全区/横屏/中文文案均正常；来源为项目负责人人工验收，不是 Codex 自动化日志，记录 `~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md`。该人工记录只对应旧包；后续 Release 配置 QA 包的自动验证见下条，正式 Bundle ID 在发布阶段确定。
- 2026-12-15 0.2.1 双端 Debug 构建基线：Android `game/godot/build/android/lobby-20261215-173501/Warfire.apk`（SHA-256 `8b3a220fc36ffad2fa28c59ab7129262af0a013cf4ceb19228318c58c7b284b3`，`com.warfire.game` versionCode 1）；iOS Debug `game/godot/build/ios/lobby-20261215-173519/Warfire.ipa`（SHA-256 `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7`，`com.warfire.game` 0.1.0 (1)，local-only）。Android 0.2.1 APK 已安装 Xiaomi 并完成 Render（120 FPS、19.9896 Tick/s）、Visibility、四时代 UI（5/5）和战斗/维修/引擎内双触点（4/4）QA，证据 `~/.warfire/smoke/p1d-android-qa-20261215/EVIDENCE.md`；raw `sendevent` 被 SELinux 拒绝，真实手指双指矩阵待人工。iOS Debug IPA 自动 QA 见下条。
- 2026-12-15 上一轮 iPhone 11 0.2.1 iOS Debug IPA 真机复检（现已被 Release QA 包替换安装）：`ac095967...` SHA-256 校验通过，fresh uninstall 后安装成功（原 `Documents` 为空；Info.plist / codesign / `WarfireGame_Development_iPhone11` Profile 通过；无旧宿主标记）。冷启动大厅 `01-ios-lobby-0.2.1.png` 横屏/中文/安全区正常，无崩溃。通过 `devicectl` 注入环境变量运行自动 QA：Render `ok=true`（60 FPS、Tick Rate `19.9985/s`、Tick 160、实体 19）、Visibility `ok=true`、Age4 UI `ok=true`（5/5）、P1 Combat/Repair `ok=true`（4/4）、Local QA `ok=true`（11 张截图）、附加 Zoom `ok=true`（viewport `1558×720`、min `0.73075`、max `2.4`）与 Replay `ok=true`（4×/Tick 60/120）。Debug QA 结束由 `OS.kill` 触发 `devicectl` 的 signal 9 是预期退出，不是崩溃；系统崩溃日志无对应 Warfire 记录。证据 `~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md`。
- 2026-12-15 iPhone 11 当前 iOS Release 配置 QA 包真机自动验证：`game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`（SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`，Xcode Release/`--export-release`、Development Profile、arm64、`com.warfire.game` 0.1.0 (1)）。fresh uninstall 后安装，安装后 `Documents` 为空；冷启动大厅横屏/中文/安全区正常，无崩溃；大厅不显示“退出 App”按钮（`OS.is_debug_build()==false` 行为检查），按上一版按钮物理位置点击无画面变化、未弹确认层、未触发 `OS.kill`；8 个 QA flag、三组 QA 环境变量及 `WARFIRE_IOS_*` 文件桥变量均不生效；进入实战并退出返回大厅正常。真实手指系统手势退出仍待项目负责人确认，未标为人工通过；证据 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`。
- 基线说明：上一版已安装 Debug IPA `ac095967...` 仍是旧基线包（未重建/未重装）；本轮产品脚本改动仅增加 Debug 默认放行的 QA 门禁与 `debug_build` 启动日志，Debug 行为未变，历史自动 QA 证据未被覆盖。
- 历史（2026-12-14 旧构建）：用户已在 iPhone 11 真实手指验证框选兵力/农民并移动到指定位置；旧 `WARFIRE_ZOOM_QA=1` 在 Android viewport `1600×720`（min `0.7760`、max `2.4`）和 iOS viewport `1558×720`（min `0.7308`、max `2.4`）均 `ok=true`，证据 `~/.warfire/smoke/p1-zoom-current7-20261214/` 与 `~/.warfire/smoke/p1-zoom-current7-ios-20261214/`；旧可见性 QA 证据 `~/.warfire/smoke/p1-visibility-qa-20261214/` 与 `~/.warfire/smoke/p1-visibility-qa-ios-20261214/` 保留作历史对照。当前 0.2.1 iOS 自动 QA 见上条；真实双指手势矩阵与小屏/大字号“更多”仍待人工验收。

iPhone 性能复现：

```bash
xcrun devicectl device process launch --console --terminate-existing \
  -e '{"WARFIRE_AI_PERF_QA":"1"}' \
  --device 00008030-0009203A263B402E com.warfire.game
```

Android 设备恢复后，可在 Debug APK 中使用同一 QA hook（`PKG` 按安装包替换，例如 `com.warfire.game` 或 `com.warfire.mobile`）：

```bash
PKG=com.warfire.game
adb shell run-as "$PKG" sh -c 'mkdir -p files; touch files/warfire_ai_perf_qa.flag'
adb shell am force-stop "$PKG"
adb shell monkey -p "$PKG" 1
# 等待结果后：
adb exec-out run-as "$PKG" cat files/ai_perf_qa_result.json
```

### 7.2 历史：P1 Android 模拟器触控验证

- AVD：`Resizable_Experimental`，arm64，Android 14 / api 34。
- 主场景以横屏 OpenGL ES 3.1 启动，`GodotAppLauncher` 为前台 Activity。
- 已实际注入触控：
  - 点击“开始作战”进入对局；
  - 点击“选择农民”按钮；
  - 点击食物资源点下发采集；
  - 食物从 `300` 增加到 `440`。
- 证据截图：`~/.warfire/smoke/android-started-final.png`、`~/.warfire/smoke/android-gather-final.png`（本机证据，不入库）。
- 修复项：显式启用 `input_devices/pointing/emulate_mouse_from_touch=true`，确保移动端 Control/Button 接收触控。

### 7.2.1 历史：P1 Xiaomi 真机触控验证（旧 native-smoke 包）

- 设备：Xiaomi 25019PNF3C，Android 17 / API 37，3200×1440。
- 安装当前 `com.warfire.host` native-smoke APK；有效 Launch Config 后启动 `Battle.tscn`。
- 真实触控结果：
  - 点击“开始作战”进入战斗；
  - 点击“选择农民”；
  - 点击食物资源点后显示“采集命令已下达”，食物 `300 -> 330`；
  - 点击“暂停”进入暂停层，点击“继续作战”恢复；
  - 点击“框选”进入“框选模式：拖动选择己方部队”，`input touchscreen swipe` 释放后选中 1 个农民；
  - 默认模式单指拖动平移镜头，未误发移动命令。
- 证据目录：`~/.warfire/smoke/p1-android-touch-20261213/`，含准备层、战斗、采集、暂停和框选模式截图。
- 未完成：真实双指手势矩阵、小屏/大字号横向滑动和“更多”按钮触控；不能用本次结果宣称全部触控矩阵通过。

### 7.3 P2 Headless 网络基线

- 启动命令：`./tools/run_network_smoke.sh`
- 协议：`docs/protocol/GAME_PROTOCOL.md`
- 当前通过：Join Ticket 7 项、Protocol 12 项、Snapshot/Applier 17 项、Time Limit 24 项、单客户端 ENet 14 项、双 Roster 客户端各 19 项、观战客户端 21 项；P2-A 控制面 **218 项**、P2-B 联机大厅/房间 **168 项**、大厅回归 **71 项**、P2-C Battle 网络客户端 **105 项**（含重复 ACK 忽略）、P2-C 生命周期 **56 项**通过；本机 UDP 弱网代理 `run_weak_network_smoke.sh` 通过（35ms 延迟/15ms 抖动/确定性丢包与重复包、鲜票重连、前后命令各单次 ACK），证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`。
- 双人链路：Spring Boot Room 创建/加入/准备/开始、两名玩家独立票据、Headless Trusted Roster、`MATCH_READY`、Identity-bound 命令和伪造命令拒绝。
- 观战链路：Room `IN_MATCH` 后可为认证非成员签发 `SPECTATOR` 票据；观战者不影响 Ready/开局，接收完整双方延迟快照，命令与 Ready 均返回只读拒绝。开发默认延迟 60 秒，Smoke 使用 2 秒。
- Battle Remote QA：`Battle.tscn` 从 Headless Snapshot 重建世界，成功执行采集命令并继续接收推进快照。
- Battle/Replay HUD 已接入移动端安全区换算，覆盖刘海横向 inset 与底部系统手势区域；桌面 Headless 布局保持零 inset。
- 历史（2026-12-13 旧 Debug IPA）：`game/godot/build/ios/dev-reconnect-20261213-122330/Warfire.ipa` 已构建、签名并安装到 iPhone 11；Local QA、Replay QA 与 Time Limit QA 均为 `ok=true`。证据目录 `~/.warfire/smoke/ios-reconnect-122430/` 包含 11 张本地 QA 截图、Replay QA 开始/中点截图、Time Limit 截图及三份结果 JSON，覆盖暂停/编队/操作栏/集结点、非法建造/研究/集结点失败原因、播放推进/4×/Seek Tick 60 和结算退出入口。
- 历史（旧 Debug IPA）：`WARFIRE_LOCAL_QA=1` 已在 iPhone 11 执行通过：自动开始、选择轻松 AI、暂停/继续、训练/取消生产和截图链路均无失败，结果文件为 `ok=true`；设备 `Documents/settings.json` 同时写入 `{"ai_difficulty":"easy"}`，证明难度持久化落盘。证据 `~/.warfire/smoke/ios-localqa-pass.png`。
- 历史（旧 Debug IPA）：`WARFIRE_TIME_LIMIT_QA=1` 已在 iPhone 11 执行通过：实际触发 TIME_LIMIT，结果层显示主基地 `1:1`、生命 `100%:0%`、军力 `0:0`，并显示胜利与回放入口；结果 `ok=true`。
- Spring Boot 与 Godot 使用同一固定测试向量验证票据格式互操作；票据密钥只从环境变量读取。
- `tools/run_backend_dev_smoke.sh` 已完成真实 PostgreSQL/Redis + Spring Boot API + Game Server Agent + Godot Headless 双玩家与延迟观战客户端完整链路。
- 历史（旧 Debug IPA）：iOS 真机已安装包含 Remote 代码的 Debug IPA；本地单机模式已验证。真机首次 LAN 连接会触发 iOS 本地网络权限，等待用户点“允许”时提示会跨重装保留，因此最终安装的是不含本地网络权限描述的 local-only IPA；设备重启后当前处于锁屏状态，需用户解锁后启动 Warfire。
- 公网服务器临时 Headless Smoke 已验证 Godot Linux 容器可启动，但云安全组未放行 UDP 高位端口，真机/本地公网 ENet 无法接入；临时容器和文件已清理。桌面双客户端和 Battle Remote QA 不受影响。
- ENet 已显式绑定 `WARFIRE_SERVER_BIND_IP=0.0.0.0`，修复 Linux 容器只监听 UDP6 的问题。
- 内容包当前为 60 个文件，content version `0.2.1`；AIProfile（含时代优先/最低防御/最低人口/最新时代单位字段）、四时代 Age/Technology 与 `TechnologyTreeDefinition` 已进入内容目录，`simulation_version=0.1.3`，内容 Catalog Hash 为 `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913`。Schema、内容包、字体 `--check`、预算 `--strict`、四时代闭环 83 项、双地图 AI smoke、Maven 11 项与后端 V10 全链路均通过；基线 `df2c524` 的干净工作区执行 `tools/ci.sh --full` 结果 `CI FULL PASSED`，日志 `~/.warfire/smoke/p1d-four-age-ci-full-20261215.log`；本轮验收状态见 `docs/testing/P1_ACCEPTANCE_REPORT.md`。

### 7.4 P2 客户端控制面、联机大厅与 Battle 重连（2026-12-16）

- 配置来源优先级：`WARFIRE_BACKEND_BASE_URL` → `user://backend_config.json` → `res://backend.local.json`（工作区 `game/godot/backend.local.json`，已 `.gitignore`）。本地文件格式为 `{"base_url":"http://127.0.0.1:8080"}`（示例仅本地开发）。
- 未配置或非法配置 fail-closed 返回 `BACKEND_NOT_CONFIGURED` / `BACKEND_URL_INVALID`，不阻断离线单人；禁止在代码或仓库中写死局域网/生产地址、账号或密钥。
- 游客会话存于应用私有 `user://backend_session.json`，字段 `playerId/nickname/accessToken`；房间开局交接写入 `user://network_session.json`（含 `room_id`/`protocol_version`/`content_catalog_hash`），Battle 读取后立即消费，进入单机或返回大厅/结束时再次清理。日志只记方法/路径/状态，不打印 accessToken/joinTicket/Authorization。
- Boot 默认“单人游戏”，首次选择“联机对战”才懒加载控制面客户端；房间 UI 从内容包 Registry 动态生成地图选项，支持 1V1–4V4、开放房间列表、创建/加入/准备/取消准备/离开/房主开始、轮询清理与两种票据交接路径。
- Battle 网络客户端支持 `room_id` 鲜票重连、有界退避、`RESYNC_RESPONSE` 恢复、AUTH/快照/Tick 校验、断线未确认命令标记和重连/失败覆盖层；网络模式禁用本地重开/回放，MATCH_END/退出清理 `NetworkRuntime`、全局 peer、重连控制面客户端和会话文件。
- P2-D 资料/战绩与比赛查询（2026-12-16）：Backend 新增 `GET /api/v1/matches/{matchId}`（仅 `PLAYER` 参与者；404 `MATCH_NOT_FOUND`、403 `MATCH_PARTICIPANT_REQUIRED`、401；返回房间/锁定地图/结果/玩家摘要/回放元数据，不泄露内部字段）与 `GET /api/v1/players/me/matches?limit=N`（默认 20、1..100、倒序、空数组），OpenAPI 升至 `0.6.0`；客户端严格 DTO 校验 `get_match`/`list_my_matches`，资料 GET/PATCH 同步昵称与会话文件；联机大厅新增“资料 / 战绩”面板、昵称修改、最近比赛卡片、空/错/加载/离线状态和返回取消。真实后端桌面联调 `REAL_BACKEND_PROFILE_CHECK_PASSED checks=17`，截图 `profile-empty.png`、`profile-history-win.png`、`profile-nickname-saved.png`；`BACKEND MATCH QUERY SMOKE PASSED`；证据 `~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`。移动端真实排版、真机触控与 8 台物理设备仍待验收。
- 回归：`run_backend_client_tests.gd` → **218 checks**，`run_online_lobby_tests.gd` → **168 checks**（含资料/战绩面板与轮询阻塞回归），`run_lobby_tests.gd` → **71 checks**，`run_battle_network_client_tests.gd` → **105 checks**（新增重复 ACK 忽略），`run_battle_network_lifecycle_tests.gd` → **56 checks**。证据：控制面 `~/.warfire/smoke/p2-client-control-api-20261216/EVIDENCE.md`、P2-B `~/.warfire/smoke/p2-client-lobby-ui-20261216/EVIDENCE.md`、P2-C 本机双 UI `~/.warfire/smoke/p2-client-lan-20261216/EVIDENCE.md`、地图席位容量 `~/.warfire/smoke/map-slot-capacity-20261216/EVIDENCE.md`、真机 LAN 1V1 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`、4V4 LAN `~/.warfire/smoke/p2p3-4v4-lan-20261216/EVIDENCE.md`、比赛详情/战绩/资料面板 `~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`。
- 本地弱网回归（2026-12-16）：`tools/run_weak_network_smoke.sh` 经 `tools/udp_fault_proxy.py` 以 35ms 延迟/15ms 抖动、每方向每 17 包丢 1、每 19 包复制 1 完成鲜票重连与前后命令各单次 ACK；证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`。该结果只覆盖本机回环丢包/重复/延迟，不替代真机弱网或带宽/拥塞验收。
- 当前未完成：Android 真机联调（OPPO PFVM10 当前 adb 已连接、Wi-Fi radio 开启但未关联/无 IP/默认路由，且历史 ColorOS 安装安全验证阻塞）、8 台物理设备 4V4、真机弱网/丢包/延迟矩阵与带宽限速、移动端资料/战绩面板真实排版、90 秒断线后的托管/判负规则（ADR-0014 待批准）；Android LAN APK 已含 `android.permission.INTERNET`，但不得把离线/未关联设备写成真机通过。

## 7. Python / Schema

| 项目 | 当前值 |
|---|---|
| 用户默认 `python3` | 3.13.16（`~/.local/bin/python3` → Homebrew Python 3.13） |
| 系统 Python | 3.9.6，未删除 |
| 项目虚拟环境 | `.venv/`（Python 3.13） |
| 依赖 | `jsonschema 4.26.0`、`referencing 0.37.0`，见 `tools/requirements.txt` |
| 校验命令 | `.venv/bin/python tools/validate_content_templates.py` |

实际执行结果：

```text
SCHEMA VALIDATION PASSED: 21 schemas, 15 templates, 4 negative cases
```

## 8. 远程开发依赖

远程服务器由项目负责人提供。**地址、账号、密码、数据库口令不得写入仓库**；本机连接信息保存在：

```text
~/.warfire/dev.env   (chmod 600)
```

该文件使用以下变量名：

```text
WARFIRE_DB_HOST
WARFIRE_DB_PORT
WARFIRE_DB_NAME
WARFIRE_DB_USER
WARFIRE_DB_PASSWORD
WARFIRE_REDIS_HOST
WARFIRE_REDIS_PORT
WARFIRE_REDIS_DB
WARFIRE_REDIS_PASSWORD
WARFIRE_JOIN_TICKET_SECRET
WARFIRE_CONTENT_CATALOG_HASH
WARFIRE_GAME_SERVER_HOST
WARFIRE_GAME_SERVER_PORT
WARFIRE_GAME_SERVER_AGENT_URL
WARFIRE_GAME_SERVER_AGENT_TOKEN
WARFIRE_GAME_SERVER_RESULT_CALLBACK_BASE_URL
WARFIRE_INTERNAL_RESULT_TOKEN
WARFIRE_SERVER_BIND_IP
WARFIRE_SPECTATOR_DELAY_SECONDS
WARFIRE_SPECTATOR_SNAPSHOT_INTERVAL_TICKS
WARFIRE_LOCAL_QA
WARFIRE_TIME_LIMIT_QA
```

联机开发时额外使用 `WARFIRE_MATCH_ID`、`WARFIRE_MAP_ID` 和短时 `WARFIRE_JOIN_TICKET`；票据不得写入仓库。

### 8.1 PostgreSQL

| 项目 | 当前值 |
|---|---|
| 服务 | 服务器 Docker 容器 `mall4j-postgresql`，镜像 `postgres:16` |
| 版本 | PostgreSQL 16.15 |
| 开发库 | `warfire_dev` |
| 应用账号 | `warfire_app`（仅用于本项目） |
| 端口 | 5432 |
| 连接验证 | 已从本机通过 psql 成功连接，返回 `current_database=warfire_dev`、`current_user=warfire_app` |

**版本基线：** 项目负责人已批准将首版基线定为 PostgreSQL 16.15，长期维护范围为 16–18 受支持主版本，详见 `docs/adr/0008-postgresql-version-baseline.md`。当前固定 16.15；同一主版本内跟进安全补丁，跨主版本升级（如 16 → 18）必须补 ADR、迁移演练和回归测试。

### 8.2 Redis

| 项目 | 当前值 |
|---|---|
| 服务 | 服务器 Docker 容器 `mall4j-redis`，镜像 `redis:6.0` |
| 版本 | Redis 6.0.20 |
| 使用 DB | 11（已确认 `DBSIZE=0`） |
| 端口 | 6379 |
| 键前缀 | 统一使用 `rts:`（按蓝图 §11） |

**DB 选择：** 项目负责人已确认使用 DB 11。DB 9 已有 64 个键，可能属于现有业务；为避免误删/键冲突，warfire 开发环境不使用 DB 9。若后续必须迁回 DB 9，应先确认现有键的归属并评估清理策略。

### 8.3 MySQL

服务器同时存在 MySQL 8.0.30（3306），项目负责人提供的 JDBC 连接串也是 MySQL 格式。但本项目规范明确使用 **PostgreSQL**，因此当前没有使用 MySQL，也没有向其写入数据。若后续确实要改用 MySQL，必须先修改架构基线并补 ADR，不能直接替换。

### 8.4 Docker

| 项目 | 当前值 |
|---|---|
| 本机 Docker | 未安装；当前不需要 |
| 服务器 Docker | 23.0.3（CentOS 7） |
| 本机后端开发 | Spring Boot 4.2.0 Maven Wrapper，直接连接远程 PostgreSQL/Redis，无需本地容器 |

Git LFS 的 Docker 方案不能解决 Gitee 仓库问题：LFS 是 Git 客户端 + Git 托管平台的配套能力，单独在服务器上跑 LFS 容器不会让 Gitee 使用它。详见 §9。

### 8.5 Spring Boot 控制面

| 项目 | 当前值 |
|---|---|
| 工程 | `backend/spring-app/` |
| 框架 | Spring Boot 4.2.0 |
| 编译目标 | Java 17（本机运行时 JDK 21.0.11） |
| 构建 | Maven Wrapper 3.10.3 |
| 依赖 | Web MVC、Validation、Actuator、JDBC、Flyway、PostgreSQL、Redis |
| 测试 | `./mvnw test` 通过（12 项：上下文、游客/资料、Join Ticket、Room/Match Result/Draw、地图席位容量拒绝与 OpenAPI ErrorResponse 回归） |
| 开发库迁移 | Flyway V1–V11 已成功应用；V10 将 `game_map` 刷至 `0.2.1` / `sha256:c516d5d1...d1913`，V11 增加 `max_slots_per_team` 并写入十字路 1、大战前线 4（2026-12-16 日志 `~/.warfire/smoke/map-slot-capacity-20261216/backend-dev-smoke.log`） |
| 健康检查 | `/actuator/health` 总体 UP，PostgreSQL 与 Redis 均为 UP |
| 业务 API | 游客登录、Bearer 鉴权、个人资料读取/修改；令牌仅以 SHA-256 Key 存 Redis |
| Join Ticket | HMAC-SHA256、120 秒默认有效、绑定 Match/Player/Team/Role/Content Hash/Nonce |
| 一键验证 | `./tools/run_backend_dev_smoke.sh`（健康、游客/资料、Room、Agent 启动 Headless、双 PLAYER 与延迟 SPECTATOR 全链路） |

## 9. Git LFS 与大文件策略

当前状态：

- 本机已安装 `git-lfs 3.8.1` 并执行 `git lfs install`；
- 仓库**没有** `.gitattributes`，没有启用 LFS；
- Gitee 免费版 LFS 配额为 0 GB，LFS 仅对付费企业开放。

可选方案：

1. **Gitee 付费企业 LFS**：官方支持，1 GB 起步，可扩容；适合正式仓库。
2. **大文件不入 Git**：美术、音频、地图大资源放 OSS/对象存储或团队共享盘，仓库只保存资源清单、SHA-256 和下载脚本。这是当前阶段的默认策略。
3. **自建 Git 服务**：在服务器用 Gitea/GitLab + LFS 容器自托管；但这会脱离 Gitee，需要单独运维和备份。
4. **IDEA 不能替代 LFS**：IDEA 只是 Git 客户端，仍需要 `git-lfs` 可执行文件；它不提供 Gitee 的 LFS 托管。

## 10. 安全注意事项

当前远程开发环境存在以下风险，正式环境必须收敛：

- PostgreSQL 5432、Redis 6379、MySQL 3306 当前监听在公网地址，且 Redis 密码已由项目负责人提供。开发期可用，但应尽快通过安全组/防火墙限制来源 IP。
- PostgreSQL 使用明文连接（未强制 TLS），Redis 也未启用 TLS；不得把该配置直接用于生产。
- 服务器为 CentOS 7（已 EOL），Docker 23.0.3 较旧；P2/P5 前应评估升级或迁移到受支持的系统。
- 服务器 root 密码不应写入任何仓库文件；建议改为 SSH Key 登录并限制 root 密码登录。
- 所有密码、Token、签名私钥、keystore 均不得提交到 Git。

## 11. 未完成项与下一步

- [x] 创建 Godot 4.8 `project.godot`、Boot 大厅、Battle/Replay 场景与 Android/iOS export presets。
- [x] Boot 大厅停留、AI 难度持久化、进入 Battle、Back/各退出入口返回大厅、退出 App 二次确认、pause/audio 清理自动化测试通过。
- [x] 创建 Godot 独立 Android APK / iOS IPA 构建脚本。
- [x] Android 0.2.1 APK 构建、签名、Xiaomi Render/Visibility/四时代 UI/战斗维修 QA，以及 OPPO PFVM10 Replay UI 复测。
- [x] 历史：上一 Debug IPA `22d83b94...` 构建、签名、iPhone 11 fresh install/启动，以及项目负责人 2026-12-15 人工生命周期验收（进入/返回大厅/重进新局/前后台 5 分钟/退出确认/音频/安全区/横屏/中文文案）。
- [x] 上一轮 0.2.1 Debug IPA `ac095967...` SHA 校验、fresh uninstall/安装、冷启动大厅与 iPhone 11 自动 QA（Render/Visibility/Age4 UI/P1 Combat/Repair/Local，附加 Zoom/Replay）均通过（证据保留，已被当前 Release QA 替换安装）。
- [x] 当前 0.2.1 iOS Release 配置 QA IPA `0dae65cc...` 构建/签名、iPhone 11 fresh install、隐藏退出按钮、旧退出区域点击无 `OS.kill`、QA flag/env/文件桥门禁关闭、进入实战并退出返回大厅自动验证通过；2026-12-16 阶段 4 再次 fresh uninstall/install 并冷启动正常大厅（证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`）。
- [x] 2026-12-16 P1 三档平衡冻结：按现有矩阵保留 `ai.normal` 四时代主线、`ai.easy` 低压力快节奏早期决战、`ai.hard` 更早扩军进攻；不改内容/AIProfile/阈值/产物。
- [ ] 当前 Release 配置 QA 包真实手指系统手势退出；真实手指生命周期/前后台 5 分钟/音频/安全区/横屏/中文文案、raw 双指硬件触控矩阵、小屏/大字号操作栏“更多”专项；正式 Distribution 发布包未构建。
- [x] 创建 Spring Boot 4.2 后端骨架，使用 Maven Wrapper，连接 `warfire_dev` 并执行 Flyway 基线。
- [x] 实现 Room 创建/加入/准备/开始，并由开始流程自动签发 Join Ticket。
- [x] 手机 `Battle.tscn` 接入 Headless Snapshot/Command 模式，并保留本地单机回退。
- [x] 实现本机 Game Server Agent 自动开服、端口分配和进程监管。
- [x] 4V4 地图、8-Human Room、Agent 和 Headless 8 客户端基线。
- [x] 2026-12-16 iPhone 11 + 桌面 Godot Boot/Battle UI 真实 LAN 1V1（自动注入，CoreDevice HID/桌面驱动）。
- [x] 2026-12-16 4V4 真实 LAN：1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动（8/8、4/4、命令 ACK、owner 鲜票重连），不是 8 台物理设备。
- [x] 2026-12-16 比赛详情/我的战绩/资料战绩面板：Backend 只读 API、客户端严格校验、桌面真实后端 17 项联调与 UI 截图。
- [x] 2026-12-16 本机可复现 UDP 弱网代理回归（延迟/抖动/确定性丢包/重复包、鲜票重连、单次 ACK、重复 ACK 忽略、MATCH_END/退出清理）；证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`。
- [ ] Android 真机联机（OPPO PFVM10 Wi-Fi 未关联/历史 ColorOS 安装安全验证阻塞）、8 台物理设备 4V4 体验验收与真机弱网矩阵、移动端资料战绩真实排版。
- [ ] 保持 PostgreSQL 16.15；同一主版本内跟进安全补丁，跨主版本升级前补 ADR、迁移演练和回归测试。
- [ ] 决定大文件策略（Gitee 企业 LFS 或 OSS，不把大资源直接提交 Git）。

## 12. 复现命令

```bash
# 工具版本
/Applications/Godot.app/Contents/MacOS/Godot --version
python3 --version
node --version
xcodebuild -version

# Schema 校验
.venv/bin/python tools/validate_content_templates.py

# Godot 独立大厅测试与双端构建
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_lobby_tests.gd
./tools/build_android_debug_apk.sh
WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_debug_ipa.sh
WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_release_qa_ipa.sh

# Android 真机
~/Library/Android/sdk/platform-tools/adb devices -l
~/Library/Android/sdk/emulator/emulator -list-avds
xcrun simctl list devices available

# Godot 模板
cat "$HOME/Library/Application Support/Godot/export_templates/4.8.stable/version.txt"

# 远程数据库/Redis（变量来自 ~/.warfire/dev.env）
"$(brew --prefix libpq)/bin/psql" -h "$WARFIRE_DB_HOST" -p "$WARFIRE_DB_PORT" -U "$WARFIRE_DB_USER" -d "$WARFIRE_DB_NAME" -c "select version();"
redis-cli -h "$WARFIRE_REDIS_HOST" -p "$WARFIRE_REDIS_PORT" -a "$WARFIRE_REDIS_PASSWORD" -n "$WARFIRE_REDIS_DB" ping

# P2 双人网络
./tools/run_network_smoke.sh
./tools/run_weak_network_smoke.sh
./tools/run_network_roster_smoke.sh
./tools/run_battle_network_smoke.sh
./tools/run_online_ui_lan_smoke.sh
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_backend_client_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_online_lobby_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_battle_network_client_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_battle_network_lifecycle_tests.gd
python3 tools/agent/test_game_server_agent.py

# 地图三哈希
cd tools && python3 test_map_hashes.py

# P1 寻路性能固定场景（含 CI 断言）
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_pathfinding_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_combat_targeting_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_ai_smoke.gd
WARFIRE_AI_MAP=map.warfire_grand_frontier /Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_ai_smoke.gd

# Spring Boot + Headless 完整链路
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire/backend/spring-app && ./mvnw test
cd /Users/wangchangdian/Desktop/gitee/Age-of-Warfire && ./tools/run_backend_dev_smoke.sh
```
