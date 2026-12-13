# GodotRuntime UTS 插件

页面侧低频桥接入口：

```ts
import {
  launchGodot,
  closeGodot,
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

`app-ios/index.uts` 当前明确返回 `BRIDGE_UNAVAILABLE`。iOS 正式宿主仍属于 P0-B，不得复用 Android 的 Activity 生命周期假设。
