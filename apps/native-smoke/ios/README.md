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

## 真机签名（已配置）

- Bundle ID：`com.warfire.game`
- Team：`TKHFWTT3L9`
- Profile：`WarfireGame_Development_iPhone11`
- Profile UUID：`bc54b8df-19e6-447e-bfec-cd7832854311`
- Profile 已安装到 `~/Library/MobileDevice/Provisioning Profiles/`
- 签名身份：`Apple Development: changdian wang (YH3Y4HRKHM)`
- 本机签名材料：`signing/ios/`（`.gitignore` 忽略）

Godot 导出预设已写入 debug profile UUID，导出命令可直接完成签名：

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless \
  --path game/godot \
  --export-debug "iOS" \
  "$PWD/game/godot/build/ios/Warfire"
```

产物：

```text
game/godot/build/ios/Warfire.ipa
game/godot/build/ios/Warfire.xcarchive
```

Boot 场景已加入 P0 调试 `EXIT` 按钮，由 `warfire/debug_exit_button` 控制；iOS IPA 已重新安装，点击 EXIT 应结束 Godot 并返回系统/宿主。

安装到 iPhone 11：

```bash
xcrun devicectl device install app \
  --device 00008030-0009203A263B402E \
  game/godot/build/ios/Warfire.xcarchive/Products/Applications/Warfire.app

xcrun devicectl device process launch \
  --device 00008030-0009203A263B402E \
  com.warfire.game
```

## 已知限制

Godot 4.8 `ios.zip` 的模拟器切片架构不匹配：

- 项目 `Warfire.xcframework` 的 simulator `libgodot.a` 只有 x86_64
- `AccessKit.xcframework` 的 simulator 切片只有 arm64

因此 iOS 模拟器无法完成链接。P0 以 **arm64 真机**为准，不把模拟器作为验收依据。
