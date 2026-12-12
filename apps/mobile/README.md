# uni-app x 蒸汽模式 App 外壳

HBuilderX 5.39+，蒸汽模式已在 `manifest.json` 开启。

## 运行前置

`uni_modules/godot-runtime` 包含：

- 原生 AAR：`utssdk/app-android/libs/warfire.aar`
- Godot Android library 依赖（`config.json`）

因此**不能使用 HBuilderX 标准基座**运行，必须：

1. HBuilderX 打开本目录；
2. 运行 → 运行到手机或模拟器 → **制作自定义调试基座**；
3. 选择 Android，等待基座构建/安装完成；
4. 再运行到已连接的 Android 真机。

首次制作基座可能需要登录 DCloud 账号；后续改动 UTS/AAR 后需要重新制作基座。

## Android 启动链路

首页“进入游戏”按钮：

```text
uni-app x 首页
  → UTS launchGodot()
  → com.godot.game.GodotAppLauncher（Godot 工程 AAR 内的全屏 Activity）
  → 返回键退出 Godot，回到 uni-app x
```

Godot 工程 AAR 更新：

```bash
tools/export_android_aar.sh
```

脚本会重新导出 AAR 并复制到 `uni_modules/godot-runtime/utssdk/app-android/libs/`。

## iOS

当前 `app-ios/index.uts` 返回 `false`。iOS 原生宿主 Xcode 工程已生成并通过设备 arm64 未签名构建，但真机签名需要 Apple ID / Provisioning Profile；完成后实现 iOS 桥接。
