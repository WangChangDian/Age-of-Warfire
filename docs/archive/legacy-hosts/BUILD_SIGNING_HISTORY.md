# 构建与签名历史快照（旧宿主与云打包）

> 归档说明：以下为 2026-12-16 `docs/BUILD_SIGNING.md` 原文快照，仅作追溯。旧 uni-app x / UTS / HBuilderX / DCloud 云打包与 hybrid 宿主记录保留于本文；当前 Godot 构建与签名以 `docs/BUILD_SIGNING.md` 与 `docs/STATUS.md` 为准。

---

# 构建与签名

> 本文只记录流程和占位符。密码、keystore、p12、Provisioning Profile 不得提交到 Git。

> **当前阶段说明（2026-12-15）**：项目尚未进入发布阶段，正式 Android applicationId / iOS Bundle ID 尚未配置或确认。本文出现的 `com.warfire.mobile`、`com.warfire.game` 均为开发调试标识，不代表正式发布包名；正式 ID、发布证书和商店配置由项目负责人发布时指定，再单独执行配置、打包和验收。

> **架构修订（2026-12-15，ADR-0013）**：当前客户端是 **Godot 完整客户端 App**，不再使用 uni-app x、UTS、HBuilderX、DCloud 云/离线打包或 Engine-resident 宿主。当前构建入口为 `tools/build_android_debug_apk.sh` 与 `tools/build_ios_debug_ipa.sh`；本文中的 HBuilderX/云基座/hybrid 记录均标为历史归档，不得作为当前构建要求。

## 1. Android

### 1.1 产物与包名

| 产物 | 包名 | 用途 |
|---|---|---|
| Godot 独立 Android Debug APK | `com.warfire.game`（开发调试标识，非正式发布 ID） | 当前产品构建 |
| Godot 原生宿主 smoke（历史归档） | `com.warfire.host` | 仅验证历史 AAR/Fragment 嵌入，不属当前产品 |
| uni-app x 自定义基座（历史归档） | `com.warfire.mobile` | 已移除，不再构建 |

`com.warfire.mobile` 仅作为历史调试标识保留记录；正式 applicationId 在发布阶段另行配置。

### 1.2 证书

- 交接文件：`/Users/wangchangdian/Desktop/工作文档/李文智-交接/安卓/test.keystore`
- 别名：`testalias`
- 证书库密码/私钥密码：见交接文档或本地密码库，不写入仓库
- 该证书只作为开发测试证书使用；正式发布前应生成项目专用 keystore 并安全备份

### 1.3 Godot 独立 Android Debug APK（当前）

```bash
./tools/build_android_debug_apk.sh
```

默认输出：`game/godot/build/android/lobby-<timestamp>/Warfire.apk`。脚本使用 Godot 4.8 `Android` 预设，Debug 使用本机 `~/.android/debug.keystore`，并校验：

- 包名 `com.warfire.game` 与 versionCode `1`；
- APK Debug 签名可验证；
- `lib/arm64-v8a/libgodot_android.so` 与游戏资源存在；
- DEX 中不含旧 `uts.sdk.modules.godotRuntime`、`WarfireRuntimeBridge`、`io.dcloud.uniappxv`、`UniAppX` 宿主标记；
- APK manifest 必须包含 `android.permission.INTERNET`（`game/godot/export_presets.cfg` 的 `permissions/internet=true`），缺权限时构建失败。

标准 Godot Android 模板内部仍包含引擎自带的启动入口组件；项目不再通过 uni-app 宿主跨 Activity 跳转，也不使用 ProcessPhoenix 返回旧大厅。大厅“退出 App”在 Android 上由 `get_tree().quit()` 结束进程。2026-12-16 之前的 Android APK 未声明 `android.permission.INTERNET`，不可用于联机；LAN 联调使用 `game/godot/build/android/lan-20261216-140000/Warfire.apk`（SHA-256 `ecc229c45bab7e2f8a556f701794a78163b8f2f17380f6797714144ab6c80e0d`）。

### 1.4 历史归档：HBuilderX CLI 自定义基座（ADR-0013 已移除）

> 以下内容仅用于追溯 2026-12-13～15 的旧宿主链，不再执行，也不作为当前质量门禁。

```bash
/Applications/HBuilderX.app/Contents/MacOS/cli pack \
  --project "$PWD/apps/mobile" \
  --platform android \
  --iscustom true \
  --android.packagename com.warfire.mobile \
  --android.androidpacktype 0 \
  --android.certalias testalias \
  --android.certfile "/Users/wangchangdian/Desktop/工作文档/李文智-交接/安卓/test.keystore" \
  --android.certpassword "<keystore密码>" \
  --android.storepassword "<keystore密码>" \
  --ignoreWarnings true
```

说明：

- `--iscustom true`：生成自定义调试基座
- `--android.androidpacktype 0`：自有证书
- `--android.androidpacktype 1/2`：公共/老版证书，CLI 帮助注明仅适用于 uni-app 项目，uni-app x 不使用
- 云打包需要登录 DCloud 账号；当前 CLI 已登录 `415856208@qq.com`
- 自定义基座生成后，用 `cli launch` 运行：

```bash
/Applications/HBuilderX.app/Contents/MacOS/cli launch app-android \
  --project "$PWD/apps/mobile" \
  --deviceId e0ca50c3 \
  --playground custom \
  --native-log true
```

首次使用自定义基座可能需要先安装/关联基座；HBuilderX GUI 的“制作自定义调试基座”与 CLI `pack --iscustom true` 等价。

## 2. iOS

### 2.1 本地 Xcode 构建

需要：

- Apple Developer Team ID：`TKHFWTT3L9`
- 有效签名证书（已在钥匙串）
- 与 Bundle ID 匹配的 Provisioning Profile
- Xcode 登录 Apple ID，或在开发者后台创建 App ID/Profile

设备 arm64 未签名构建已通过；真机安装必须有匹配的 Profile。

### 2.2 当前烽火纪元开发 Profile（已就绪）

公钥证书、Profile 和 CSR 按项目负责人授权复制到：

```text
docs/signing/ios/
├── WarfireGame_Development_iPhone11.mobileprovision
├── development.cer
└── CertificateSigningRequest.certSigningRequest
```

私钥 p12/keystore 仍只在本地 `/signing/`，不提交 Git。

Profile 信息：

- Name：`WarfireGame_Development_iPhone11`
- UUID：`bc54b8df-19e6-447e-bfec-cd7832854311`
- Bundle ID：`com.warfire.game`
- Team：`TKHFWTT3L9`
- 类型：Development（`get-task-allow=true`）
- 有效期至：2027-12-12
- 设备：包含 iPhone 11 UDID
- 已安装到：`~/Library/MobileDevice/Provisioning Profiles/bc54b8df-19e6-447e-bfec-cd7832854311.mobileprovision`

匹配的签名身份：

```text
E2C7CA1FDB451522A5FC0C0B2B24803AF615F14E
Apple Development: changdian wang (YH3Y4HRKHM)
```

`development.cer` 的 SHA-1 与该身份一致；私钥已在钥匙串中，可直接用于 Xcode 本地签名。

### 2.3 交接证书的可用性

交接目录：

```text
/Users/wangchangdian/Desktop/工作文档/李文智-交接/苹果/证书/
├── dev/123456.p12
├── dev/ios-cfy-main-dev.mobileprovision
├── dev/ios-cfy-extension-dev.mobileprovision
├── appstore/zhengshi_ios_123456.p12
├── appstore/ioscfymainproduct.mobileprovision
└── appstore/ios-cfyextensionproduct.mobileprovision
```

检查结果：

- 所有 mobileprovision 的 App ID 都是 `com.fhnotary.ExistingEvidence` 或其录屏扩展
- Team ID 都是 `TKHFWTT3L9`
- p12 可以作为同团队签名证书复用（密码见交接文档），但 **profile 不能用于 `com.warfire.mobile` / `com.warfire.game`**
- 直接拿这些 profile 给烽火纪元打包会因 Bundle ID 不匹配失败

结论：

- Android `test.keystore`：可以直接用于自定义基座
- iOS p12：可以复用
- iOS mobileprovision：不能直接复用；必须为烽火纪元的 Bundle ID 新建 Profile，或让 Xcode 自动签名生成

### 2.4 历史归档：HBuilderX 云打包 iOS（ADR-0013 已移除）

> 以下内容仅用于追溯旧 DCloud 云打包流程，不再执行；当前 iOS 构建见 §2.5。

在拥有匹配 Profile 后：

```bash
/Applications/HBuilderX.app/Contents/MacOS/cli pack \
  --project "$PWD/apps/mobile" \
  --platform ios \
  --iscustom true \
  --ios.bundle com.warfire.mobile \
  --ios.supporteddevice iPhone,iPad \
  --ios.profile "<com.warfire.mobile>.mobileprovision" \
  --ios.certfile "/Users/wangchangdian/Desktop/工作文档/李文智-交接/苹果/证书/dev/123456.p12" \
  --ios.certpassword "<p12密码>"
```

当前不能执行 `com.warfire.mobile` 纯云包，因为还没有该 Bundle ID 的 iOS Profile。项目已有 `com.warfire.game` Development Profile（`WarfireGame_Development_iPhone11`，UUID `bc54b8df-19e6-447e-bfec-cd7832854311`，SHA-256 `7a1f5003196c5e4ae4e259c41b7b1a14cc718e146d64e35b294f734eecb3c337`）；用户 2026-12-15 重新下载的 `/Users/wangchangdian/Downloads/WarfireGame_Development_iPhone11.mobileprovision` 与仓库文件逐字节一致，无需重复入库。当前开发 QA 暂保留 `com.warfire.game`，正式包名统一列为发布前待办；2026-12-15 从干净提交 `e20d66e` 重试 `.game` 纯云包时 DCloud 仍返回当日额度耗尽（“明天再来”），日志 `~/.warfire/smoke/p0b-pure-cloud-e20d66e-20261215.log`；现有本地重签 hybrid 包只作 Debug QA，纯云包待额度恢复补打。

### 2.5 当前：Godot 独立 iOS Debug IPA

```bash
WARFIRE_IOS_LOCAL_ONLY=1 \
WARFIRE_IOS_SIGN_IDENTITY='Apple Development: changdian wang (YH3Y4HRKHM)' \
./tools/build_ios_debug_ipa.sh
```

默认输出：`game/godot/build/ios/lobby-<timestamp>/Warfire.ipa`。脚本执行 Godot iOS 导出、Xcode Archive、Development 导出、IPA 解包、`codesign --verify --deep --strict`、Bundle ID `com.warfire.game` 与版本 `0.1.0 (1)` 校验，并检查旧 `WarfireIOSGodotEmbedding` / `unimoduleGodotRuntime` / `UniAppX.pck` 宿主残留。输出目录被 `.gitignore` 排除，不包含私钥。

Release 配置 QA 包（Xcode `Release` + Godot `--export-release`，但使用 Development 签名，**不是正式发布包**）使用独立入口：

```bash
WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_release_qa_ipa.sh
```

脚本在 `/tmp` 临时工程副本中为 iOS 预设注入 `Apple Development`、`WarfireGame_Development_iPhone11` Profile UUID 与 `application/export_method_release=1`（development），不修改已跟踪的 `game/godot/export_presets.cfg`、不改变正式 Bundle ID 或商店发布签名；输出到 `game/godot/build/ios/release-qa-<timestamp>/Warfire.ipa`。

`WARFIRE_IOS_LOCAL_ONLY=1` 不加入 `NSLocalNetworkUsageDescription`，避免本地单机体验首次启动出现无关权限提示。联机测试需使用 `WARFIRE_IOS_LOCAL_ONLY=0`，并在 iPhone 首次启动时允许“查找本地网络中的设备”和无线局域网访问；2026-12-16 对直连 `http://192.168.x.x:8080` 的实测未触发 ATS 拦截，无需新增 ATS 例外。

从旧 hybrid/uni-app 包切换时，`com.warfire.game` 的 `Documents` 数据容器会保留旧 `uni-app-x` 缓存；必须先执行 fresh uninstall，再安装独立 IPA。2026-12-15 实测覆盖安装会黑屏，fresh uninstall + install 后已显示 Boot 大厅：

```bash
xcrun devicectl device uninstall app --device <iPhone-UDID> com.warfire.game
xcrun devicectl device install app --device <iPhone-UDID> path/to/Warfire.app
```

iOS 大厅“退出 App”仅在 Debug QA 且用户明确点击确认后允许 `OS.kill`；点击后必须先显示“退出游戏 / 确认结束 App 进程？ / 取消 / 确定退出”确认层。Release 隐藏该按钮、不显示确认层并保留系统手势退出。比赛内退出只返回 Godot 大厅，不调用 `OS.kill`。

iPhone 首次连接 LAN 游戏服务器时会显示“允许查找本地网络中的设备”，必须由用户点击“允许”；这不影响无联机会话时的本地单机模式。

## 3. 安全约束

- 不把 keystore/p12/mobileprovision/密码提交到 Git
- 不把密码写入 `docs/`、`README`、构建脚本或聊天记录之外的仓库文件
- 正式发布前生成项目专用证书，并做好异地备份和权限控制
- 交接证书只用于当前开发验证，不作为最终发布证书

## 4. 当前状态

### 4.1 当前 Godot 独立 App（ADR-0013）

- Android 历史单机 APK（0.2.1，缺少 `android.permission.INTERNET`，不可用于联机）：`game/godot/build/android/lobby-20261215-173501/Warfire.apk`，SHA-256 `8b3a220fc36ffad2fa28c59ab7129262af0a013cf4ceb19228318c58c7b284b3`，包名 `com.warfire.game`、versionCode `1`、versionName `0.1.0`；`apksigner v2/v3`、ARM64 运行库、内容 0.2.1/无旧宿主 DEX 标记检查通过；Xiaomi 25019PNF3C 的历史 Render/Visibility/四时代 UI/战斗维修 QA 保留归档。
- Android 当前联机 LAN APK（2026-12-16）：`game/godot/build/android/lan-20261216-140000/Warfire.apk`，SHA-256 `ecc229c45bab7e2f8a556f701794a78163b8f2f17380f6797714144ab6c80e0d`，`aapt` 确认 `android.permission.INTERNET`；OPPO PFVM10 当前 adb 已连接、Wi-Fi radio 开启但 `wlan0` 未关联（NO-CARRIER、无 IP/默认路由），且历史 ColorOS 安装安全验证阻塞，尚未完成 LAN 真机联调，不写成 Android 真机通过。
- Android 上一验收 APK：`game/godot/build/android/lobby-20261215-155110/Warfire.apk`，SHA-256 `037b1d00f1dca1058b5c61a57c59c544920c24c6a347c531c710a8ab6190c369`（来源 `0f9e37e`）；Xiaomi 25019PNF3C 真机完成退出二次确认、导航闭环，并补跑 Render/Visibility QA 与 Replay 真机复测，证据 `~/.warfire/smoke/godot-exit-confirm-android-20261215/`、`~/.warfire/smoke/android-p1-supplement-20261215/EVIDENCE.md`。
- iOS 上一轮 Debug IPA（0.2.1 自动 QA 基线）：`game/godot/build/ios/lobby-20261215-173519/Warfire.ipa`，SHA-256 `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7`，`com.warfire.game`、0.1.0 (1)，local-only（无 `NSLocalNetworkUsageDescription`）；`codesign --verify --deep --strict`、解包与旧宿主符号检查通过；构建日志 `~/.warfire/smoke/p1d-ios-build-20261215.log`。该 Debug IPA 已在 iPhone 11 完成 fresh uninstall/安装与自动 QA，后由 Release 配置 QA 包验证；`ac095967...` 继续作为历史基线。
- iOS 联调 LAN Debug QA IPA（2026-12-16 归档）：`game/godot/build/ios/lan-20261216-135901/Warfire.ipa`，SHA-256 `bd991ee046c4b30e4685c65a0fd75da6cb0ba3329558265fe8b4fc5d4a906b54`；Xcode Debug + Godot `--export-debug`，`com.warfire.game`、0.1.0 (1)、arm64，`codesign --verify --deep --strict` 通过，含 `NSLocalNetworkUsageDescription`；已 fresh uninstall 后安装到 iPhone 11 并与桌面 Godot Boot/Battle UI 完成真实 LAN 1V1（CoreDevice HID 自动注入），证据 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`。该包现保留归档，设备已由阶段 4 恢复安装 Release QA 包。
- iOS 当前 Release 配置 QA 包（0.2.1，Development 签名，非正式发布包）：`game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`，SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`；Xcode `Release`/`--export-release`、`com.warfire.game` 0.1.0 (1)、arm64、Development Profile `WarfireGame_Development_iPhone11`、`codesign --verify --deep --strict` 通过。该包已完成隐藏退出按钮/QA 门禁/进入实战退出自动验证；2026-12-16 阶段 4 再次 fresh uninstall 后安装到 iPhone 11 并冷启动停在正常大厅（截图 SHA-256 `6b3ddf4a...a32d9`，证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`）；真实手指系统手势退出仍待项目负责人确认，不写成人工通过。
- iOS 上一人工验收 Debug IPA：`game/godot/build/ios/lobby-20261215-155200/Warfire.ipa`，SHA-256 `22d83b94949c708ba7c04f62228adff7c4c03e8178ce21d0187352643233fafd`；项目负责人于 2026-12-15 在 iPhone 11 人工验收通过（真实手指进入游戏、比赛内退出返回大厅、再次进入新局、前后台 5 分钟暂停/恢复、大厅退出二次确认取消/确定、音频/安全区/横屏/中文文案），记录 `~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md`；来源为人工验收，不是 Codex 自动化日志。
- 大厅退出策略：Android/桌面确认后 `get_tree().quit()`；iOS Debug QA 确认后 `OS.kill(OS.get_process_id())`；iOS Release 隐藏“退出 App”按钮且不显示确认层，使用系统手势退出。确认层显示时阻止大厅其他按钮输入，Android Back / `ui_cancel` 取消，重复点击不会绕过确认。Release 配置 QA 包已自动验证隐藏按钮、旧区域点击无效且未调用 `OS.kill`；正式 Distribution 发布包与真实手指系统手势退出仍待后续/人工确认。
- iOS 模拟器 ARM64/x86_64 均因 Godot 4.8 simulator `libgodot.a` 与 `AccessKit` slice 架构不匹配无法链接；证据 `~/.warfire/smoke/godot-standalone-ios-20261215/ios-simulator-blocker.txt`。
- 当前开发调试标识：Android/iOS 均为 `com.warfire.game`；正式 ID 未配置。
- 比赛内退出返回 Godot Boot 大厅，不再通过 ProcessPhoenix、UTS 或 Engine-resident 宿主桥；`GDTViewController` 仍存在于 Godot 4.8 引擎二进制中，属于引擎内部类，不是旧 uni-app 自定义宿主。

### 4.2 历史归档（uni-app x / UTS / hybrid，ADR-0011）

> 以下均为 2026-12-13～15 的历史状态，已被 ADR-0013 取代；旧产物已从仓库移除，仅在本机 `~/.warfire/archive/uni-app-mobile-20261215/` 和既有 smoke 证据中保留。

- Android 自定义基座：v12 历史云打包成功；2026-12-15 已由 `bc064c3` 云打包生成 `com.warfire.mobile` v13（APK SHA-256 `58182da6c21ffd1594c159c529f69459d4bd8f65a4c972c69cfd7b3aa08ed5aa`）
  - 产物：`apps/mobile/unpackage/debug/android_debug_vapor.apk`（约 44 MB）
  - 包名：`com.warfire.mobile`
  - 已确认 APK 内含 `com.godot.game.GodotAppLauncher`、`WarfireRuntimeBridge` metadata、`assets/godot/`、`lib/arm64-v8a/libgodot_android.so`
  - `apps/mobile/manifest.json` 已提升到 `versionCode=13`；2026-12-13 曾因额度耗尽未重打，2026-12-15 的 `bc064c3` v13 已补齐，但该 APK 不是当前 HEAD；云额度恢复后需从当前 HEAD 重打
- Android 编译：HBuilderX CLI 编译成功（`项目 mobile 编译成功`，UTS 插件 `godot-runtime` 已识别）
- 2026-12-14 Android UTS 模块本地编译通过；2026-12-15 已用 DCloud 官方插件包补齐 HBuilderX 缺失的 `swift-parser-cli`，`tools/build_ios_godot_runtime.sh && tools/compile_ios_uts.sh` 通过。
- iOS 桥接使用本地预链接的 device-arm64 动态 `WarfireIOSGodotEmbedding.framework`（ObjC Clang module），Godot/MoltenVK/AccessKit 静态库不再作为独立云打包输入；`Warfire.pck` 每次从当前工程导出。生成物位于忽略目录，不提交 Git；hybrid Debug QA 已完成程序化首帧/渲染，纯云正式基座和 Release 退出仍需真机验证。
- 2026-12-14 `com.warfire.mobile` 自定义基座已用 HBuilderX CLI 云打包成功（Android **云端证书**、`iscustom=true`）；APK 已安装，`WARFIRE_RENDER_QA=1` 实测 120 FPS/19.88 Tick。云端证书仅用于开发调试基座，不是正式发布签名；正式发布仍需项目专用 keystore。
- Android 自定义基座安装：HBuilderX CLI 自动安装时被 HyperOS 安装弹窗拦截（`INSTALL_FAILED_USER_RESTRICTED`），已用 `adb install -r -d -t` 手动安装成功（`com.warfire.mobile` 已在设备上）
- Android 真机运行：已验证
  - 首页：`com.warfire.mobile/io.dcloud.uniappxv.UniAppActivity`
  - 点击“进入游戏”后：`com.warfire.mobile/com.godot.game.GodotAppLauncher`
  - 页面“进入游戏”后启动当前 Battle 场景；v12 基座日志可收到 `WARFIRE_RUNTIME_EVENT` 的 `LAUNCHED`
  - 返回 `UniAppActivity`；v12 基座实测 App 进程重建
  - 最终 native Bridge 在 close 前同步写入 `EXITED`，并通过 `ProcessPhoenix.triggerRebirth` 回到宿主；本地 QA 实测约 0.82 秒恢复大厅
- Android P0-A Bridge：UTS/Plugin v2 已实现 `close/pause/resume/onGameEvent`；`bc064c3` 官方 v13 云基座完成大厅 → Godot → Back/Home/退出/重进/退出 App 自动化验证；`native-view` 与当前 HEAD 重打仍待补
- 预检 warning：x86 ABI 未勾选；`com.warfire.mobile` 首次打包时自动作为测试包名；云打包体积计费提示
- iOS：Godot iOS 导出成功，使用 `WarfireGame_Development_iPhone11` Profile 签名并生成 IPA
  - IPA：`game/godot/build/ios/Warfire.ipa`
  - Bundle ID：`com.warfire.game`
  - 签名身份：Apple Development: changdian wang
  - 已安装到 iPhone 11 并启动，日志出现 `Setting up an OpenGL ES 3.0 context`
  - 2026-12-15 当前工作区 IPA 已更新为对应 `a7e3856` 的 hybrid Debug QA（最近云基座 + 本机重编框架/PCK/调试资源 + 授权重签，SHA-256 `1aff74dea264bf66e706da03bdb1320b6cb345f89be243e834af42f875f71e40`），不是纯云正式包；**计划 2026-12-16 上 iPhone 11 真机测试，今天未安装/未测试**
  - 触控、前后台、关闭返回大厅、显隐循环仍需人工确认；纯云打包待 DCloud 额度恢复
- iOS Xcode 工程/设备 arm64 未签名构建：通过
- iOS 真机签名：已完成，最终 local-only `com.warfire.game` IPA 已签名并安装
- iOS 本地网络描述：已由 `tools/build_ios_debug_ipa.sh` 写入并校验；联机首次连接必须由用户在 iPhone 上确认权限
- iOS 远程 Headless：桌面双客户端和 Battle Remote QA 已通过；真机连接仍需权限确认与可达 UDP/服务端地址
- Godot P0 EXIT 按钮：已加入 Boot 场景，`warfire/debug_exit_button=true` 控制显示；Android 原生宿主和自定义基座已验证 `Warfire exit requested`。
- iOS EXIT：真机确认可退出。日志确认 `Warfire exit requested` 已执行；根因是 iOS 上 `get_tree().quit()` 不终止 App，已改为 iOS 调试版 `OS.kill(OS.get_process_id())`
- 比赛内退出不得使用 `OS.kill`：Engine-resident 事件桥应停止当前对局并 dismiss `GDTViewController` 返回同一大厅；`OS.kill`/`exitApp` 只允许 Debug QA 或大厅“退出游戏”显式按钮（ADR-0011）
- 签名材料：公钥 `.cer`、`.mobileprovision`、CSR 已复制到 `docs/signing/ios/` 并允许入库；p12/keystore/私钥仍只在本地 `/signing/`，不提交
