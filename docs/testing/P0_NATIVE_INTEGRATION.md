# P0 原生集成验收清单

> 适用范围：Android/iOS 宿主嵌入 Godot，并由 uni-app x 蒸汽模式外壳启动全屏 GodotRuntime。
> 依据：技术蓝图 §12/§15、`docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`、`docs/testing/QUALITY_GATES.md`。

## 1. 交付物

| 交付物 | 路径 | 状态 |
|---|---|---|
| Godot 客户端工程 | `game/godot/` | 已创建 |
| Android 工程 AAR 导出预设 | `game/godot/export_presets.cfg` → `Android AAR` | 已创建并导出成功 |
| Android 原生宿主 smoke | `apps/native-smoke/android/` | standalone 通过；已接入同一份 Runtime Bridge 源码和 Debug QA receiver |
| iOS 原生宿主 smoke | `apps/native-smoke/ios/`（独立 UIKit/XcodeGen 嵌入宿主） | 编译、签名、iPhone 11 安装通过；正式 iOS uni-app x Engine-resident 基座已完成程序化 `LAUNCHED`/渲染 QA；真实手指显隐/前后台/退出仍待人工验收 |
| uni-app x App 外壳 | `apps/mobile/` | 已创建，待接 native-view |
| GodotRuntime UTS 插件 | `apps/mobile/uni_modules/godot-runtime/` | Android v1 API/Bridge 与 iOS Swift/ObjC/UTS Engine-resident 桥均已编译通过；Android 自动化闭环已通过，iOS 程序化首帧/渲染 QA 已通过，人工交互验收待完成 |

## 2. 构建前置

- Godot 4.8 Stable，导出模板版本一致。
- JDK 17、Android SDK 36 / build-tools 36.1.0、NDK 29.0.14206865。
- Xcode 27.2、CocoaPods 1.17.0。
- 真机：Android Xiaomi 25019PNF3C（Android 17 / API 37）、iPhone 11。
- 测试前确认 `docs/ENVIRONMENT.md` 中的环境状态和凭据引用。

## 3. Android 验收用例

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

## 4. iOS 验收用例

| # | 用例 | 通过标准 |
|---|---|---|
| I1 | 生成 Xcode 工程 | ✅ `Warfire.xcodeproj`、XCFramework、pck、图标完整 |
| I2 | Xcode 真机签名 | ✅ `WarfireGame_Development_iPhone11` + Apple Development 签名成功 |
| I3 | 启动全屏 Godot | ✅ iPhone 11 安装启动，PID 3607，OpenGL ES 3.0 |
| I4 | 触控 | ✅ iPhone 真机确认 |
| I5 | 前后台 | ✅ iPhone 11 切到 Safari 再返回，Warfire PID 保持 `3654`；日志记录音频中断/恢复 |
| I6 | 退出释放 | ✅ iPhone 点击 EXIT 可退出（调试版） |
| I7 | 返回 App | ✅ 2026-12-15 iOS 正式基座已显示 uni-app x 大厅，并可在同一进程内创建/呈现 Engine-resident 游戏视图；真实手指返回大厅仍待人工确认 |
| I8 | Apple Embedded Spike | ✅ 独立宿主与正式 iOS uni-app x 宿主均已完成编译和设备启动；`WarfireIOSGodotAppDelegateService`、scene-based AppDelegate `window` 适配、首帧 `LAUNCHED` 与 `WARFIRE_RENDER_QA=1` 自动化通过；触控、安全区、显隐循环仍待人工验收 |
| I9 | 比赛内 EXIT → 大厅 | ⏳ Headless 文件协议已覆盖暂停冻结、停止、进程常驻和不同 Launch Config 重进局；设备上已确认 `LAUNCHED` 与渲染 QA，关闭 `GDTViewController` 后发送 `EXITED` 并返回大厅仍待真实手指验收 |
| I10 | 大厅“退出 App” | ⏳ API/UI 已限制仅在 IDLE 且二次确认后调用；Android 已真机确认进程结束；iOS 真正结束进程仍待真实手指验收（ADR-0011 审核风险已记录） |

> iOS 模拟器不可用于本阶段：Godot 4.8 导出模板的 simulator `libgodot.a` 为 x86_64，而 AccessKit simulator 切片为 arm64，无法链接。P0 以 arm64 真机为准。

## 5. uni-app x / UTS 桥接验收用例

| # | 用例 | 通过标准 |
|---|---|---|
| U1 | GodotRuntime 接口 | ✅ `launch/close/pause/resume/sendAppEvent/exitApp/onGameEvent/offGameEvent/getRuntimeInfo` 已实现；Android 真机 `launchGodot` 返回 `ACCEPTED` 并收到 `LAUNCHED`；iOS 正式基座自动进入同一 `launchGodot` 路径返回 `ACCEPTED` 并收到首帧 `LAUNCHED` |
| U2 | 全屏启动与返回 | ✅ Android 最终 Bridge 本地 QA 基座：大厅 → `GodotAppLauncher` → Battle → `ProcessPhoenix` 重建 → `UniAppActivity`；PID 变化但 launch 计数持久化、EXITED 送达、页面显示“已返回大厅”。iOS Engine-resident 视图关闭/再次进入仍待真实手指验收 |
| U2b | native-view 嵌入 | 后续方案；P0 先使用全屏 Activity 承载 |
| U2c | P0 EXIT 按钮 | ✅ Android 原生宿主/自定义基座验证 `Warfire exit requested`；iOS 确认可退出（调试版 `OS.kill`） |
| U3 | 低频事件 | ✅ `LAUNCHED -> MATCH_ENDED -> EXITED` 顺序和字段完整；进程重建后应用级订阅重放 EXITED；连续 10 次返回后队列为空 |
| U4 | 高频隔离 | ✅ 运行态 60 秒实测 `bridgeCallCount=18 < 20`；输入、战斗、快照和寻路不经过 UTS Bridge |
| U5 | 生命周期 | ✅ Android 当前云基座真机：Back 暂停冻结/恢复、Home 后台 62 秒 Tick 不推进、恢复后继续；custom base 与 native-smoke 均完成 5 轮状态切换。iOS 自动生命周期由文件协议回归覆盖，真机前后台/显隐循环待人工验收 |
| U6 | 失败处理 | ✅ 非法 schema → `ERROR/CONFIG_INVALID`；ONLINE 缺 ticket → `ERROR/TICKET_MISSING`；两者均在 10 秒内显示“返回大厅”，无黑屏。iOS 10 秒 `ERROR/LAUNCH_TIMEOUT` 与 3 秒 `ERROR/CLOSE_TIMEOUT` 策略由文件桥测试覆盖，原生 timeout 注入仍待真机专项 |

### 5.1 P0-A Bridge 验收矩阵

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

### 5.2 P0-A 当前限制

- 2026-12-13 HBuilderX 云打包额度已耗尽，官方 `versionCode=13` 自定义基座尚未生成。
- 为继续验证，本次使用本地组装 QA 基座：在原 v12 基座中装入最终 UTS classes.dex 与当前 `warfire.aar`，用于真机验证；该本地 QA APK 不作为发布产物。
- 官方 v13 基座重打后仍需复跑本表，尤其是设备族兼容、签名和最终包内容一致性。
- 后台 5 分钟已完成，PID 保持且只收到 `APP_PAUSED`/`APP_RESUMED`；低内存回收和直接 `ALREADY_RUNNING` 返回码仍需专项测试，双击已确认不会产生第二个 Godot 实例。

## 6. 证据记录

每个用例记录：

- Git commit、Godot 版本、AAR/APK/Xcode 构建产物哈希
- 设备型号、OS 版本、屏幕方向
- 命令与日志摘要
- 截图/录屏路径
- 通过/失败/跳过及原因

## 7. 当前状态

- Godot AAR 导出：已完成，产物 `game/godot/build/android/warfire.aar`（不提交 Git）。
- Android 宿主源码：已完成，Gradle 构建成功。
- Android 真机安装与运行：已完成，A1–A8 通过。
- iOS 宿主：独立 Xcode 工程、签名 IPA、iPhone 11 安装和启动通过；2026-12-15 正式 uni-app x Engine-resident 基座已启动大厅、首帧 `LAUNCHED` 和程序化渲染 QA 通过。真实手指触控、显隐循环、前后台恢复、关闭返回大厅与大厅退出 App 仍待人工验收。
- iOS Apple Embedded Spike：`apps/native-smoke/ios/` 已完成 XcodeGen 工程、签名、安装、引擎启动和 `GDTViewController` 创建；复现时必须在引擎初始化后创建视图，并保持可执行文件 basename 与 `Warfire.pck` 一致。视觉、触控、安全区、显隐循环和正式 `UTSiOSHookProxy` 接入未完成，详见 `docs/native/IOS_EMBED_SPIKE.md`。
- UTS 桥接：Android/ iOS v1 接口、应用级 runtime store 与原生 Bridge 均已实现。Android 当前 `com.warfire.mobile` 云打包基座（versionCode 13）完成大厅 → Godot → `LAUNCHED`、Back/暂停、Home 62 秒后台、退出回大厅、4 次重进新局与大厅退出 App（进程结束）；退出回大厅仍按 ADR-0011 使用 `ProcessPhoenix`，PID 会重建、引擎非常驻。iOS `com.warfire.game` Engine-resident 基座完成编译、真机 fresh install、大厅显示、程序化 `LAUNCHED` 与 `WARFIRE_RENDER_QA`；`tools/test_ios_runtime_file_bridge.py` 覆盖首次进入、暂停/恢复、停止、进程常驻和再次进入。iOS 真实手指显隐/前后台/退出与 Release 退出仍待人工验收。
- Android 返回键：战斗内首下 Back 打开暂停层，PID 与前台 Activity 保持；证据 `~/.warfire/smoke/android-backqa-paused.png`。
- Android UTS 证据：HBuilderX CLI 编译成功；`adb install` 基座成功；`GodotAppLauncher` 从 `com.warfire.mobile` 启动并带启动 extras；uiautomator 可见 `WARFIRE` / `BOOT SCENE`；返回后回到 `io.dcloud.uniappxv.UniAppActivity`。
- Android Bridge 事件证据：`WARFIRE_RUNTIME_BRIDGE available=true mode=LOCAL config_bytes=206`；`WARFIRE_RUNTIME_EVENT` JSON 含 `eventId/type/matchId/reason/tick/payloadJson`；SharedPreferences 顺序 `LAUNCHED -> MATCH_ENDED -> EXITED`。
- Android Bridge 生命周期证据：custom base 连续 5 轮 pause/resume；Home/前台 `APP_PAUSED`/`APP_RESUMED` 且 PID 保持；`WARFIRE_RUNTIME_CLOSE accepted=true state=CLOSING`。
- Android 返回证据：PID `18993 -> 19809`，ProcessPhoenix 重启后约 0.82 秒回到 `UniAppActivity`；持久 launch count `2`，页面显示“已返回大厅”。
- Android 重复性证据：连续 10 次启动/退出均回到大厅，launch 计数到 `22`，事件队列为空；双击只产生一个 Godot 实例。
- Android 高频隔离证据：60 秒运行态 `bridgeCallCount=18`。
- Android 错误证据：非法 schema 为 `ERROR/CONFIG_INVALID`，ONLINE 缺 ticket 为 `ERROR/TICKET_MISSING`；均有返回大厅界面。
- 最新完整证据目录：`~/.warfire/smoke/p0a-20261213-154442/`。
- iOS 正式基座证据（2026-12-15）：`com.warfire.game` 签名 IPA 安装到 iPhone 11；fresh install 后大厅正常显示（首次启动有系统无线数据权限弹窗，选择“不允许”即可继续本地单机）；程序化自动进入同一 `launchGodot` 路径日志 `WARFIRE_IOS_QA_AUTO_ENTER ACCEPTED`、`Setting up an OpenGL ES 3.0 context`、`WARFIRE_RUNTIME_EVENT LAUNCHED matchId=ios.qa.20261215`；`WARFIRE_RENDER_QA=1` 结果 `ok=true`、FPS `60/60/60/60/60`、Tick Rate `19.99/s`、`simulation_version=0.1.3`、`entities=19`。证据目录 `~/.warfire/smoke/p0b-ios-final-20261215/`。真实手指返回大厅、前后台、显隐循环与大厅退出 App 未验证，列人工清单。
- 未完成项不得标记为通过；模拟器不能替代真机验收。

### Android 验证证据

- 设备：Xiaomi 25019PNF3C，HyperOS OS4.0，Android 17 / API 37，arm64-v8a
- Activity：`com.warfire.host/.MainActivity`
- Godot：`4.8.stable.official.6b1d9928d`，OpenGL3 / `gl_compatibility`
- 触控日志：`Warfire touch received: (600.0, 270.0)`
- 引擎销毁日志：`GodotRenderer: Destroying Godot Engine`
- 截图（本机不入库）：`~/.warfire/smoke/android-host-fullscreen.png`、`~/.warfire/smoke/android-host-touch.png`
- AAR 和 APK 构建产物不提交 Git；`apps/native-smoke/android/README.md` 记录复现命令。
