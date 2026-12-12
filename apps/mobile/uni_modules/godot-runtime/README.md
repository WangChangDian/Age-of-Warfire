# GodotRuntime UTS 插件

页面侧唯一入口：

```ts
import { launchGodot } from '@/uni_modules/godot-runtime'

launchGodot({
  matchConfig: '',
  ticket: ''
})
```

## Android

P0 使用 `com.godot.game.GodotAppLauncher` 全屏 Activity：

- Godot 工程 AAR：`utssdk/app-android/libs/warfire.aar`
- Godot Android library：`org.godotengine:godot:4.8.0.stable`（`config.json`）
- 启动后由 Godot 接管全屏、横屏和生命周期
- 返回键退出 Godot，回到 uni-app x 页面
- 高频输入/网络不经过 UTS Bridge

更新 Godot 工程后，在仓库根目录执行：

```bash
tools/export_android_aar.sh
```

该脚本会重新导出 `game/godot/build/android/warfire.aar`，并复制到本插件的 `libs/`。

## iOS

`app-ios/index.uts` 当前明确返回 `false`。iOS 原生宿主需要先完成 Apple ID/Provisioning Profile 配置和真机启动，再实现 XCFramework 桥接。
