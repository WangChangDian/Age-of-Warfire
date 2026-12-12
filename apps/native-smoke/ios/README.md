# iOS 原生宿主 Smoke Test

iOS 侧直接使用 Godot 4.8 导出的 Xcode 工程验证全屏 Godot。导出的 Xcode 工程是构建产物，不提交 Git；本目录记录复现步骤和签名要求。

## 导出

```bash
cd <repo-root>
mkdir -p game/godot/build/ios
/Applications/Godot.app/Contents/MacOS/Godot --headless \
  --path game/godot \
  --export-debug "iOS" \
  "$PWD/game/godot/build/ios/Warfire"
```

导出路径必须是目录形式，且不要以 `/` 结尾；否则 Godot 生成的 Xcode 工程名会为空。

产物：

```text
game/godot/build/ios/
├── Warfire.xcodeproj
├── Warfire.xcframework
├── Warfire.pck
├── AccessKit.xcframework
├── MoltenVK.xcframework
└── Warfire/
```

## 设备 arm64 未签名构建

```bash
cd game/godot/build/ios
xcodebuild -project Warfire.xcodeproj -scheme Warfire \
  -configuration Debug -sdk iphoneos -destination 'generic/platform=iOS' \
  -derivedDataPath "$PWD/DerivedData-device" \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO build
```

产物：

```text
game/godot/build/ios/DerivedData-device/Build/Products/Debug-iphoneos/Warfire.app
```

## 真机签名前置

- Xcode → Settings → Accounts 登录 Apple ID，并选择 Team `TKHFWTT3L9`。
- 或在 Apple Developer 后台为 `com.warfire.game` 创建 App ID 和 Development Provisioning Profile，并安装到本机。
- 当前已有的 5 个 Profile 都属于 `com.fhnotary.ExistingEvidence`，不能复用。

签名配置完成后，用 Xcode 打开 `Warfire.xcodeproj`，在 Signing & Capabilities 中选择 Team，连接 iPhone 11 运行；或用 `xcodebuild -allowProvisioningUpdates` 构建。

## 已知限制

Godot 4.8 `ios.zip` 的模拟器切片架构不匹配：

- 项目 `Warfire.xcframework` 的 simulator `libgodot.a` 只有 x86_64
- `AccessKit.xcframework` 的 simulator 切片只有 arm64

因此 iOS 模拟器无法完成链接。P0 以 **arm64 真机**为准，不把模拟器作为验收依据。
