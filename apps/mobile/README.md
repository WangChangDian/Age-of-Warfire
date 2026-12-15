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

当前基座产物：`unpackage/debug/android_debug_vapor.apk`（`com.warfire.mobile`，约 44 MB，versionCode `13`，来自提交 `bc064c3`，不是当前 HEAD）。`manifest.json` 的 `versionCode` 已提升到 `13`；当前 HEAD 对应的 APK 仍需在云打包额度恢复后重打并复跑证据。

HBuilderX 云打包存在每日次数限制。达到限制后不得把旧基座结果冒充新原生代码验证，应改用 `apps/native-smoke/android` 或等待额度恢复。

## Android 启动链路

首页“进入游戏”按钮：

```text
uni-app x 首页
  → UTS launchGodot({ contractVersion: 1, mode, matchConfigJson, ticket })
  → WarfireRuntimeBridge.beginLaunch()
  → com.godot.game.GodotAppLauncher（Godot 工程 AAR 内的全屏 Activity）
  → FIRST_FRAME / LAUNCHED
  → GDScript 校验 matchConfig / Catalog Hash
  → EXITED / 返回 uni-app x
```

事件订阅由应用级 `runtime/runtime_store.uts` 持有，页面只消费共享状态；`App.onExit` 才释放订阅。事件队列保存在 Android SharedPreferences，进程重建后立即重放未消费事件。

Godot Activity 仍受 Godot 4.8 `ProcessPhoenix` 约束：退出会重建进程。Bridge 会在关闭前同步写入 `EXITED`，并通过宿主 Activity 回跳 Intent 触发重建；本地 QA 实测约 0.82 秒回到大厅，持久 launch 计数和上一局结果均可恢复。这是有证据的 P0-A 降级方案，`native-view` 仍是后续正式优化。

桥接 API 语义、错误码和验收标准见 `docs/native/GODOT_RUNTIME_CONTRACT.md`。

Godot 工程 AAR 更新：

```bash
tools/export_android_aar.sh
```

脚本会重新导出 AAR 并复制到 `uni_modules/godot-runtime/utssdk/app-android/libs/`。

## iOS

ADR-0011 已批准 iOS Engine-resident 方向，`app-ios/index.uts` 已接入最小 Swift/ObjC 宿主桥：

- `launchGodot` 展示 `GDTViewController`，`closeGodot` dismiss 并返回大厅；
- 比赛内退出只关闭视图，引擎常驻；再次进入重新读取 Launch Config/ticket；
- 大厅“退出 App”按钮走独立 `exitApp`，Android/iOS 都真正结束进程；
- `WARFIRE_IOS_EVENT_FILE` / `WARFIRE_IOS_CONTROL_FILE` / `WARFIRE_IOS_COMMAND_FILE` / `WARFIRE_IOS_LAUNCH_FILE` 承载低频事件、停止确认、宿主命令和每次重新读取的 Launch Config；
- 正式 iOS 插件使用预链接的 device-arm64 动态框架，云端不再接收完整静态 `libgodot.a`；
- `project.godot` 主场景为 Boot，引擎空闲时常驻并暂停，首次/再次进入才加载 Battle 和新 Launch Config；
- HBuilderX 本地 iOS UTS 编译：

```bash
tools/build_ios_godot_runtime.sh
tools/compile_ios_uts.sh
```

编译已通过；iOS hybrid Debug QA 已完成程序化首帧/渲染，纯云正式基座、真机触控、音频、显隐循环、Release 退出验证尚未完成，不能宣称 P0-B 通过。
