# Android 原生宿主 Smoke Test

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

/Applications/Godot.app/Contents/MacOS/Godot --headless \
  --path game/godot \
  --export-release "Android AAR" \
  "$PWD/game/godot/build/android/warfire.aar"
```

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

## 说明

- Godot AAR 和 Gradle 构建产物不提交到 Git。
- `local.properties` 不入库；Android Studio 会自动生成，或由 `ANDROID_HOME` 提供。
- 当前使用 `GodotFragment` + `GodotHost`，这是后续 uni-app x `native-view`/UTS 插件要复用的嵌入方式。
- 当前 arm64-only debug APK 约 66 MB；未限制 ABI 前约 271 MB。正式包会继续做 ABI 拆分/裁剪。
- 屏幕左侧的白色短弧是 Android 系统手势把手，不是 Godot 渲染异常；游戏 UI 需要按安全区避让。
