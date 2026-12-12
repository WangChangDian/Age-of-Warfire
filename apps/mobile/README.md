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

也可以用 CLI：

```bash
/Applications/HBuilderX.app/Contents/MacOS/cli pack --project "$PWD" \
  --platform android --iscustom true \
  --android.packagename com.warfire.mobile \
  --android.androidpacktype 0 \
  --android.certalias testalias \
  --android.certfile "<交接目录>/安卓/test.keystore" \
  --android.certpassword "<keystore密码>" \
  --android.storepassword "<keystore密码>" \
  --ignoreWarnings true

/Applications/HBuilderX.app/Contents/MacOS/cli launch app-android \
  --project "$PWD" --deviceId e0ca50c3 --playground custom --native-log true

# 基座已经手动安装到设备时，指定设备上的基座
/Applications/HBuilderX.app/Contents/MacOS/cli launch app-android \
  --project "$PWD" --deviceId e0ca50c3 --playground custom \
  --customType device --packageName com.warfire.mobile --native-log true
```

HyperOS 首次安装自定义基座可能弹出“安装”确认；未及时允许会出现 `INSTALL_FAILED_USER_RESTRICTED`。可先手动执行：

```bash
adb -s e0ca50c3 install -r -d -t unpackage/debug/android_debug_vapor.apk
```

当前基座产物：`unpackage/debug/android_debug_vapor.apk`（`com.warfire.mobile`，约 44 MB）。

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
