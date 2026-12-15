# iOS 原生嵌入 Smoke 宿主

> **历史归档（ADR-0013）：** 当前客户端为 Godot 独立 App，本目录仅保留为历史嵌入验证参考，不属于当前产品构建链或 CI 门禁。

本目录用于验证 Godot 4.8 Apple Embedded 视图能否嵌入现有 UIKit host，不等同于正式 uni-app x 宿主。正式结论、契约差异和未完成项见 `docs/native/IOS_EMBED_SPIKE.md`。

## 前置产物

先从正式 Godot 工程导出 iOS 构建产物：

```bash
cd <repo-root>
/Applications/Godot.app/Contents/MacOS/Godot --headless \
  --path game/godot \
  --export-debug "iOS" \
  "$PWD/game/godot/build/ios/Warfire"
```

本宿主需要以下已存在文件：

```text
game/godot/build/ios/Warfire.xcframework
game/godot/build/ios/MoltenVK.xcframework
game/godot/build/ios/AccessKit.xcframework
game/godot/build/ios/Warfire.pck
```

## 生成与签名

使用 XcodeGen 生成临时工程；`.xcodeproj` 是构建产物，不提交 Git：

```bash
cd apps/native-smoke/ios
xcodegen generate --spec project.yml
xcodebuild -project WarfireEmbedSmoke.xcodeproj \
  -scheme WarfireEmbedSmoke -configuration Debug \
  -sdk iphoneos -destination 'generic/platform=iOS' \
  -derivedDataPath /tmp/warfire-embed-smoke-derived-signed build
```

签名参数在 `project.yml` 中固定为：

- Bundle ID：`com.warfire.game`
- Team：`TKHFWTT3L9`
- Profile：`WarfireGame_Development_iPhone11`
- Profile UUID：`bc54b8df-19e6-447e-bfec-cd7832854311`

私钥和口令只保存在本机 `signing/ios/`，不得提交。

## 安装与启动

```bash
xcrun devicectl device install app \
  --device 00008030-0009203A263B402E \
  /tmp/warfire-embed-smoke-derived-signed/Build/Products/Debug-iphoneos/WarfireEmbedSmoke.app

xcrun devicectl device process launch --console \
  -e '{"WARFIRE_SMOKE_AUTO_SHOW":"1"}' \
  --device 00008030-0009203A263B402E com.warfire.game
```

`WARFIRE_SMOKE_AUTO_SHOW=1` 会在一秒后自动全屏 present `GDTViewController`；正常流程应先显示宿主大厅，再由“进入 Godot”按钮进入。

## 关键约束

1. **先初始化 Godot 引擎，再创建 `GDTViewController`。** `GDTView` 初始化会访问 Godot 全局设置；在 `apple_embedded_main` 之前创建会崩溃。
2. **pck basename 与可执行文件一致。** 本 target 使用 `EXECUTABLE_NAME: Warfire`，因此资源包保留 `Warfire.pck`。不要只改 target 名而忘记同步 pck 名。
3. **不通过反射/私有 selector 访问引擎内部。** 只使用 vendored 的 Godot 4.8 公开 Apple Embedded 头文件。

## 当前状态与限制

- 已验证 Xcode 编译、签名、iPhone 11 安装、引擎启动和 `GDTViewController` 创建；日志进入 `Setting up an OpenGL ES 3.0 context`。
- 尚未完成触控、安全区、前后台、显隐循环、音频恢复和 `UTSiOSHookProxy` 的正式验收。
- iOS 模拟器不可用于本阶段：Godot 4.8 `Warfire.xcframework` simulator `libgodot.a` 为 x86_64，而 `AccessKit` simulator 切片为 arm64，不能完成链接。
- 本目录的宿主不是正式 uni-app x iOS 工程；正式接入仍受 P0-B 门禁约束。
