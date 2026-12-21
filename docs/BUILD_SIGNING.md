# 构建与签名

> 更新时间：2026-12-21（M0 架构治理同步）
> 当前客户端为 **Godot 4.8 完整客户端 App**（ADR-0013）；不再使用 uni-app x、UTS、HBuilderX、DCloud 云/离线打包或 Engine-resident 宿主。旧构建与云打包记录见 [BUILD_SIGNING_HISTORY.md](archive/legacy-hosts/BUILD_SIGNING_HISTORY.md)。
> 当前阶段不进入正式发布：正式 Android applicationId / iOS Bundle ID、Distribution 签名和商店配置由项目负责人发布时另行指定；当前 `com.warfire.game` 仅为开发调试标识。当前设备安装状态与验收事实见 [STATUS.md](STATUS.md)。
> M0 只同步文档/治理，不改构建脚本、导出预设或现有产物；目标架构/双资源/新地图/2.5D 美术不改变当前 Debug/Release QA 包的性质或历史 SHA 记录。

## 1. Android 独立 Debug/LAN APK

### 1.1 构建入口与产物

```bash
./tools/build_android_debug_apk.sh
# LAN 构建使用显式输出目录，例如：
./tools/build_android_debug_apk.sh game/godot/build/android/lan-$(date +%Y%m%d-%H%M%S)
```

默认输出：`game/godot/build/android/lobby-<timestamp>/Warfire.apk`。脚本使用 Godot 4.8 `Android` 预设，当前开发包名 `com.warfire.game`、versionCode `1`，并校验：

- APK 的 Debug 签名可验证；
- 包含 `lib/arm64-v8a/libgodot_android.so` 与游戏资源；
- DEX/资源中不含旧 uni-app/UTS/host 宿主标记（`uts.sdk.modules.godotRuntime`、`WarfireRuntimeBridge`、`io.dcloud.uniappxv`、`UniAppX` 等）；
- manifest 必须包含 `android.permission.INTERNET`（`game/godot/export_presets.cfg` 的 `permissions/internet=true`），缺权限时构建失败。

历史 Android 单机包（如 `lobby-20261215-173501`）缺少 `INTERNET` 权限，不可用于联机；当前联机 LAN 包为 `lan-20261216-224343`，其哈希与两台在线设备的实测状态见 [STATUS.md](STATUS.md) §2–§3。

### 1.2 Debug 签名

- 当前 Godot Android Debug 构建使用 Godot 本地 debug keystore：`~/Library/Application Support/Godot/keystores/debug.keystore`，不是 `~/.android/debug.keystore`。
- 旧交接 `test.keystore`（别名 `testalias`）仅属于 ADR-0013 前的 `com.warfire.mobile` 自定义基座历史，当前 Godot 构建不使用它。
- 正式发布前生成项目专用 release keystore 并安全备份，不提交 Git；当前不构建正式签名包。

### 1.3 安装

```bash
adb devices -l
adb -s <android-serial> install -r -d -t <OUT_DIR>/Warfire.apk
```

HyperOS 首次安装如被系统弹窗拦截，可在设备上手动允许安装；不要把旧基座或旧 APK 结果当作当前构建验证。

## 2. iOS 独立 IPA

### 2.1 构建前置

需要：

- Xcode 27.2（Build 27B52）与 iOS 27.2 SDK；
- Apple Developer Team `TKHFWTT3L9`；
- 当前有效的 Apple Development 证书（钥匙串）与匹配 `WarfireGame_Development_iPhone11` 的 Development Profile；
- 当前开发 Bundle ID `com.warfire.game`。

### 2.2 当前 Development Profile 与仓库签名材料

- Name：`WarfireGame_Development_iPhone11`
- UUID：`bc54b8df-19e6-447e-bfec-cd7832854311`
- Bundle ID：`com.warfire.game`
- Team：`TKHFWTT3L9`
- 类型：Development（`get-task-allow=true`）
- 有效期至：2027-12-12
- 包含目标 iPhone 11 设备；Profile 的 SHA-256：`7a1f5003196c5e4ae4e259c41b7b1a14cc718e146d64e35b294f734eecb3c337`
- 已安装到：`~/Library/MobileDevice/Provisioning Profiles/bc54b8df-19e6-447e-bfec-cd7832854311.mobileprovision`

仓库中的公开材料位于 `docs/signing/ios/`：

```text
docs/signing/ios/
├── README.md
├── WarfireGame_Development_iPhone11.mobileprovision
├── development.cer
└── CertificateSigningRequest.certSigningRequest
```

说明：Profile 内包含多张开发证书；当前本机钥匙串中用于签名的有效身份为 `Apple Development: changdian wang (YH3Y4HRKHM)`（SHA-1 `E2C7CA1FDB451522A5FC0C0B2B24803AF615F14E`）。私钥 p12 仅在本地 `signing/ios/`，不提交 Git。

### 2.3 Debug IPA（local-only 与 LAN）

```bash
# 本地单机体验包：不加入 NSLocalNetworkUsageDescription
WARFIRE_IOS_LOCAL_ONLY=1 \
WARFIRE_IOS_SIGN_IDENTITY='Apple Development: changdian wang (YH3Y4HRKHM)' \
./tools/build_ios_debug_ipa.sh

# LAN Debug QA：加入本地网络用途描述；输出到显式目录
WARFIRE_IOS_LOCAL_ONLY=0 \
./tools/build_ios_debug_ipa.sh game/godot/build/ios/lan-<timestamp>
```

`tools/build_ios_debug_ipa.sh` 默认 `WARFIRE_IOS_LOCAL_ONLY=0`（LAN 包）；如要生成不带本地网络描述的单机体验包，必须显式设置 `WARFIRE_IOS_LOCAL_ONLY=1`。`WARFIRE_IOS_SIGN_IDENTITY` 默认使用 `Apple Development`，也可传入钥匙串中的实际身份名。

默认输出：`game/godot/build/ios/lobby-<timestamp>/Warfire.ipa`；脚本执行 Godot iOS 导出、Xcode Archive、Development 导出、IPA 解包、`codesign --verify --deep --strict`，并校验 Bundle ID/版本、Profile 与旧宿主残留。

- `WARFIRE_IOS_LOCAL_ONLY=1` 不加入 `NSLocalNetworkUsageDescription`，避免首次启动出现无关本地网络权限提示。
- `WARFIRE_IOS_LOCAL_ONLY=0` 加入本地网络用途描述；iPhone 首次连接 LAN 服务器时会显示“允许查找本地网络中的设备”，需要用户确认。直连局域网 HTTP 控制面已实测不受 ATS 拦截；不为此引入无必要的全局 ATS 例外。

### 2.4 iOS Release 配置 QA 包（非正式发布）

```bash
WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_release_qa_ipa.sh
```

- 输出：`game/godot/build/ios/release-qa-<timestamp>/Warfire.ipa`。
- 性质：Xcode `Release` 配置 + Godot release 导出 + Apple Development/debugging 手动签名（`contracts/ios-export-options.plist` 为 `method=debugging`），当前默认 `WARFIRE_IOS_LOCAL_ONLY=1`。脚本在临时工程副本中注入构建参数，不修改已跟踪的 `game/godot/export_presets.cfg`、正式 Bundle ID 或商店配置。
- **不是正式 Distribution 发布包**；正式发布仍需独立 Distribution Profile、发布签名和商店配置。
- Release 策略：大厅隐藏“退出 App”按钮，使用系统手势退出；Debug QA 才显示退出确认层，用户确认后允许 `OS.kill`。比赛内退出只返回 Godot 大厅，任何模式都不得调用 `OS.kill`。

### 2.5 安装、恢复与旧数据边界

`tools/build_ios_debug_ipa.sh` 会在输出目录 `install/Payload/Warfire.app` 解包可安装的应用；直接使用归档 IPA 时可先解包：

```bash
ditto -x -k <OUT_DIR>/Warfire.ipa <TEMP_DIR>
xcrun devicectl device uninstall app --device <iPhone-UDID> com.warfire.game
xcrun devicectl device install app --device <iPhone-UDID> <TEMP_DIR>/Payload/Warfire.app
```

- `devicectl install` 接受 `.app` 目录，不接受 `.ipa` 文件本身。
- 从旧 hybrid/uni-app 包或不同签名来源切换时，先 fresh uninstall 再安装独立 Godot IPA；覆盖安装可能保留旧数据容器并出现黑屏/状态污染。
- 当前设备恢复与截图记录见 [STATUS.md](STATUS.md) §3；2026-12-17 恢复安装证据为 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261217/EVIDENCE.md`。

## 3. 归档包记录（本机 `game/godot/build/`）

以下为本机归档包哈希记录，用于追溯；哪些包当前安装、哪些是历史归档，只以 [STATUS.md](STATUS.md) 为准。构建产物目录被 `.gitignore` 排除，不提交 Git。

| 类型 | 路径 | SHA-256 |
|---|---|---|
| Android LAN Debug（最新） | `game/godot/build/android/lan-20261216-224343/Warfire.apk` | `9900d3cdc6bea137918bc42038795ee44ba666c521a9695dc880af9f8fce09a9` |
| Android LAN Debug（上一版） | `game/godot/build/android/lan-20261216-140000/Warfire.apk` | `ecc229c45bab7e2f8a556f701794a78163b8f2f17380f6797714144ab6c80e0d` |
| Android 0.2.1 单机 Debug（历史） | `game/godot/build/android/lobby-20261215-173501/Warfire.apk` | `8b3a220fc36ffad2fa28c59ab7129262af0a013cf4ceb19228318c58c7b284b3` |
| iOS LAN Debug QA（最新） | `game/godot/build/ios/lan-20261216-224256/Warfire.ipa` | `3d01cee167c02f47cebd552b63134056310ead813a1af0f3193fb23356e654e2` |
| iOS LAN Debug QA（1V1 归档） | `game/godot/build/ios/lan-20261216-135901/Warfire.ipa` | `bd991ee046c4b30e4685c65a0fd75da6cb0ba3329558265fe8b4fc5d4a906b54` |
| iOS 0.2.1 Debug QA（历史基线） | `game/godot/build/ios/lobby-20261215-173519/Warfire.ipa` | `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7` |
| iOS Release 配置 QA | `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa` | `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0` |

iOS Release QA 与历史 Debug 单机包不含 `NSLocalNetworkUsageDescription`；两个 LAN Debug QA IPA 包含该键。两个 Android LAN APK 均含 `android.permission.INTERNET`，历史 `lobby-20261215-173501` 缺少该权限。

## 4. 安全约束

- 公钥 `.cer`、Development Profile、CSR 可在项目负责人授权下入库；p12、私钥、keystore、密码和长期 Token 禁止提交 Git。
- 密码和私钥只存本机安全存储，不写入文档、脚本、日志、聊天之外的仓库文件。
- 正式发布前生成项目专用发布证书和独立发布 ID，不把当前 Development QA 包冒充正式发布包。
- 当前 iOS Distribution 发布包、Android release 签名和商店资料尚未建立，属于发布阶段任务。
