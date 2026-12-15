# GodotRuntime UTS 插件

页面侧低频桥接入口：

```ts
import {
  launchGodot,
  closeGodot,
  exitApp,
  pauseGodot,
  resumeGodot,
  sendAppEvent,
  onGameEvent,
  offGameEvent,
  getRuntimeInfo,
} from '@/uni_modules/godot-runtime'

const subscriptionId = onGameEvent((event) => {
  console.log(event.type, event.eventId, event.reason)
})

const result = launchGodot({
  contractVersion: 1,
  mode: 'LOCAL',
  matchConfigJson: JSON.stringify({
    schemaVersion: 1,
    matchId: 'local.p0a',
    mapId: 'map.warfire_crossroads',
    contentCatalogHash: 'sha256:...',
    serverHost: '',
    serverPort: 0,
  }),
  ticket: '',
})
```

契约详见 `docs/native/GODOT_RUNTIME_CONTRACT.md`。高频输入、战斗事件、网络快照和路径更新禁止经过 UTS Bridge。

## Android

实现文件：

- `utssdk/app-android/index.uts`：页面侧 API、事件轮询、订阅管理
- `utssdk/app-android/WarfireRuntimeBridge.kt`：Godot Android Plugin v2 静态 Bridge
- `utssdk/app-android/WarfireRuntimeQaReceiver.kt`：Debug-only 生命周期 QA 入口
- `utssdk/app-android/AndroidManifest.xml`：Plugin v2 与 QA receiver 注册
- `utssdk/app-android/libs/warfire.aar`：Godot 工程 AAR

Android 路径使用 `com.godot.game.GodotAppLauncher` 全屏 Activity。AAR 导出后由 `tools/patch_android_aar_manifest.py` 固化以下策略：

- `excludeFromRecents=true`
- `supportsPictureInPicture=false`
- `resizeableActivity=false`
- `screenOrientation=sensorLandscape`
- Godot Activity 保持单一实例，不进入最近任务

重新生成 Godot AAR：

```bash
tools/export_android_aar.sh
```

脚本会导出 AAR、修补 Manifest、复制到本插件 `libs/`。

## iOS

`app-ios/index.uts` 已按 ADR-0011 实现 Engine-resident 最小桥：

- `launchGodot` 展示 `GDTViewController`，引擎常驻；
- `closeGodot` dismiss 游戏视图并发送 `EXITED`，返回大厅；
- `exitApp` 只由大厅“退出 App”按钮调用，比赛内不得使用；
- Swift 门面位于 `utssdk/app-ios/hybrid.swift`；ObjC/C++ 源码位于 `native/ios/Embedding/`；
- `tools/build_ios_godot_runtime.sh` 将桥接源码与同版本 Godot/MoltenVK/AccessKit 静态库预链接为 device-arm64 动态 `WarfireIOSGodotEmbedding.framework`，执行符号裁剪并从当前 Godot 工程重新导出 PCK；正式 uni-app x 基座 executable 为 `UniAppX`，因此同时生成 `UniAppX.pck`，独立 smoke 继续使用 `Warfire.pck`；
- `UTSiOSHookProxy` 调 `GDTAppDelegate.addService`，引擎常驻；主场景 Boot 通过 command/control/event JSONL 完成启动、暂停、停止和再次进入；
- HBuilderX 本地 UTS 编译使用：

```bash
tools/build_ios_godot_runtime.sh
tools/compile_ios_uts.sh
```

当前 P0-B 已完成本地 UTS 编译、文件桥生命周期回归和 iOS hybrid Debug QA 程序化首帧/渲染验证；纯云正式基座、真机触控、音频、显隐循环、内存和 Release 退出仍待验证。
