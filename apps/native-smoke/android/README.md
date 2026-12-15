# Android 原生宿主 Smoke Test

> **历史归档（ADR-0013）：** 当前客户端为 Godot 独立 App，本目录仅保留为历史嵌入验证参考，不属于当前产品构建链或 CI 门禁。

最小 Android 宿主，用于验证 Godot 4.8 AAR 嵌入、全屏 Fragment 生命周期、横屏和返回。

## 依赖版本

- JDK 17
- Android SDK 36 / build-tools 36.1.0
- Gradle 8.14.5（wrapper）
- AGP 8.13.2
- Godot Android library：`org.godotengine:godot:4.8.0.stable`
- Godot 工程 AAR：由 `game/godot` 的 `Android AAR` 预设导出

## 构建步骤

1. 导出 Godot 工程 AAR（在仓库根目录执行）：

```bash
export JAVA_HOME="$(/usr/libexec/java_home -v 17)"
export ANDROID_HOME="$HOME/Library/Android/sdk"
tools/export_android_aar.sh
```

脚本会重新导出 AAR，并通过 `tools/patch_android_aar_manifest.py` 固化 Godot Activity 不进入最近任务、关闭 PiP、横屏和单实例策略。

2. 构建宿主 APK：

```bash
cd apps/native-smoke/android
./gradlew :app:assembleDebug
```

3. 安装到真机：

```bash
./gradlew :app:installDebug
```

或者手动：

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

## 验收

```bash
adb shell dumpsys activity activities | grep topResumedActivity
adb logcat -s Godot:V
```

预期：

- 宿主 Activity：`com.warfire.host/.MainActivity`
- 全屏横屏启动
- `Godot` 日志出现 `renderingDevice: opengl3`
- 返回键可退出游戏并释放引擎

## Runtime Bridge 真机 QA

Native smoke 通过 Kotlin 插件编译 `apps/mobile/uni_modules/godot-runtime/utssdk/app-android/` 下的同一份 Bridge 源码，避免 UTS 版本与测试版本分叉。

启动时传入带 Catalog Hash 的 Launch Config：

```bash
CONFIG='{"schemaVersion":1,"matchId":"local.p0a.smoke","mapId":"map.warfire_crossroads","contentCatalogHash":"sha256:0ba3248b5f54ce7976cf0eb8bec89c1d98b31a829e1e77156cdb1c6698bcc8fe","serverHost":"","serverPort":0}'
adb shell "am start -n com.warfire.host/.MainActivity \
  --es warfire_mode LOCAL \
  --es warfire_match_config '$CONFIG' \
  --es warfire_ticket ''"
```

Debug-only QA receiver（Release non-debuggable 进程 no-op）：

```bash
adb shell am broadcast -n com.warfire.host/uts.sdk.modules.godotRuntime.WarfireRuntimeQaReceiver --es command pause
adb shell am broadcast -n com.warfire.host/uts.sdk.modules.godotRuntime.WarfireRuntimeQaReceiver --es command resume
adb shell am broadcast -n com.warfire.host/uts.sdk.modules.godotRuntime.WarfireRuntimeQaReceiver --es command match_end
adb shell am broadcast -n com.warfire.host/uts.sdk.modules.godotRuntime.WarfireRuntimeQaReceiver --es command close
adb shell am broadcast -n com.warfire.host/uts.sdk.modules.godotRuntime.WarfireRuntimeQaReceiver --es command info
```

读取事件队列：

```bash
adb shell run-as com.warfire.host cat shared_prefs/warfire_runtime_bridge.xml
```

预期事件顺序示例：

```text
LAUNCHED(eventId=1) -> MATCH_ENDED(eventId=2) -> EXITED(eventId=3)
```

## 已验证

2026-12-13，Xiaomi 25019PNF3C（HyperOS OS4.0 / Android 17 / API 37）：

- `./gradlew :app:assembleDebug` 成功
- 真机安装并启动 `com.warfire.host/.MainActivity`
- 全屏横屏，状态栏/导航栏隐藏
- Godot 渲染：`opengl3` / `gl_compatibility`
- 触控命中 Godot：`Warfire touch received`
- Home 后恢复：PID 不变、无崩溃
- 返回：`Destroying Godot Engine`，进程进入系统缓存
- 连续启动/退出 3 次，无 fatal exception
- Runtime Bridge Plugin v2 注册成功；Launch Config 读取 `config_bytes=206`
- `LAUNCHED.matchId=local.p0a.smoke`
- pause/resume：`RUNNING -> PAUSED -> RUNNING`；暂停期间战斗计时保持 `00:13`，恢复 3 秒后为 `00:15`
- GDScript close：`WARFIRE_RUNTIME_CLOSE accepted=true state=CLOSING`
- pause/resume 连续 5 轮状态切换均成功
- Home/前台 `APP_PAUSED` / `APP_RESUMED`，PID 保持
- 事件顺序：`LAUNCHED -> MATCH_ENDED -> EXITED`
- 非法 schema：`ERROR/CONFIG_INVALID`；缺 ticket：`ERROR/TICKET_MISSING`
- `begin_twice` QA 路径的 `ALREADY_RUNNING` 断言保留给最终基座专项

## 说明

- Godot AAR 和 Gradle 构建产物不提交到 Git。
- `local.properties` 不入库；Android Studio 会自动生成，或由 `ANDROID_HOME` 提供。
- 当前使用 `GodotFragment` + `GodotHost`，这是后续 uni-app x `native-view`/UTS 插件要复用的嵌入方式。
- 当前 arm64-only debug APK 约 67 MB；未限制 ABI 前约 271 MB。正式包会继续做 ABI 拆分/裁剪。
- 屏幕左侧的白色短弧是 Android 系统手势把手，不是 Godot 渲染异常；游戏 UI 需要按安全区避让。
