# P0 原生集成验收清单

> 适用范围：Android/iOS 宿主嵌入 Godot，并由 uni-app x 蒸汽模式外壳启动全屏 GodotRuntime。
> 依据：技术蓝图 §12/§15、`docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`、`docs/testing/QUALITY_GATES.md`。

## 1. 交付物

| 交付物 | 路径 | 状态 |
|---|---|---|
| Godot 客户端工程 | `game/godot/` | 已创建 |
| Android 工程 AAR 导出预设 | `game/godot/export_presets.cfg` → `Android AAR` | 已创建并导出成功 |
| Android 原生宿主 smoke | `apps/native-smoke/android/` | 已验证通过（standalone） |
| iOS 原生宿主 smoke | `apps/native-smoke/ios/`（Godot 导出 Xcode 工程） | Xcode 工程与设备 arm64 构建通过；签名/真机启动待配置 |
| uni-app x App 外壳 | `apps/mobile/` | 已创建，待接 native-view |
| GodotRuntime UTS 插件 | `apps/mobile/uni_modules/godot-runtime/` | Android 编译成功；自定义基座已安装到设备，真机 launch 验证中 |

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
| I7 | 返回 App | 待 uni-app x 宿主接入后验证 |

> iOS 模拟器不可用于本阶段：Godot 4.8 导出模板的 simulator `libgodot.a` 为 x86_64，而 AccessKit simulator 切片为 arm64，无法链接。P0 以 arm64 真机为准。

## 5. uni-app x / UTS 桥接验收用例

| # | 用例 | 通过标准 |
|---|---|---|
| U1 | GodotRuntime 启动接口 | ✅ Android `launchGodot` 已实现并跑通；`close`/`pause`/`resume`/事件回调待补 |
| U2 | 全屏启动与返回 | ✅ 自定义基座 `com.warfire.mobile`：大厅 → `GodotAppLauncher` → 全屏 Godot → 返回 `UniAppActivity`；当前返回会重建 App 进程并重新执行 `onLaunch`，后续用独立进程/native-view 优化无缝返回 |
| U2b | native-view 嵌入 | 后续方案；P0 先使用全屏 Activity 承载 |
| U2c | P0 EXIT 按钮 | ✅ Android 原生宿主/自定义基座验证 `Warfire exit requested`；iOS 确认可退出（调试版 `OS.kill`） |
| U3 | 低频事件 | 启动参数、退出、比赛结束、错误事件双向可通 |
| U4 | 高频隔离 | 单位输入/网络包不走 UTS Bridge |
| U5 | 生命周期 | App 前后台、方向切换、返回键行为符合规范；Android 返回键已验证取消命令/进入暂停，完整宿主生命周期仍待桥接 |
| U6 | 失败处理 | Godot 启动失败有明确错误回调，不静默黑屏 |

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
- iOS 宿主：Xcode 工程、签名 IPA、iPhone 11 安装和启动通过；触控、前后台、退出均已确认。uni-app x iOS 宿主仍未接入。
- UTS 桥接：Android 启动接口已跑通（自定义基座 `com.warfire.mobile`）；iOS 侧仍为不可用 stub。
- Android 返回键：战斗内首下 Back 打开暂停层，PID 与前台 Activity 保持；证据 `~/.warfire/smoke/android-backqa-paused.png`。
- Android UTS 证据：HBuilderX CLI 编译成功；`adb install` 基座成功；`GodotAppLauncher` 从 `com.warfire.mobile` 启动并带启动 extras；uiautomator 可见 `WARFIRE` / `BOOT SCENE`；返回后回到 `io.dcloud.uniappxv.UniAppActivity`。
- iOS 证据：`com.warfire.game` 签名 IPA、Profile `bc54b8df-19e6-447e-bfec-cd7832854311`、iPhone 11 安装成功、日志 `Setting up an OpenGL ES 3.0 context`；最新 `dev-researchreason` 包已成功启动；`WARFIRE_LOCAL_QA=1`、`WARFIRE_REPLAY_QA=1` 与 `WARFIRE_TIME_LIMIT_QA=1` 均为 `ok=true`，完整截图与结果文件位于 `~/.warfire/smoke/ios-researchreason-101530/`。
- 未完成项不得标记为通过；模拟器不能替代真机验收。

### Android 验证证据

- 设备：Xiaomi 25019PNF3C，HyperOS OS4.0，Android 17 / API 37，arm64-v8a
- Activity：`com.warfire.host/.MainActivity`
- Godot：`4.8.stable.official.6b1d9928d`，OpenGL3 / `gl_compatibility`
- 触控日志：`Warfire touch received: (600.0, 270.0)`
- 引擎销毁日志：`GodotRenderer: Destroying Godot Engine`
- 截图（本机不入库）：`~/.warfire/smoke/android-host-fullscreen.png`、`~/.warfire/smoke/android-host-touch.png`
- AAR 和 APK 构建产物不提交 Git；`apps/native-smoke/android/README.md` 记录复现命令。
