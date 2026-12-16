# iOS GodotRuntime 嵌入可行性 Spike

**日期：** 2026-12-13
**状态：** 已归档（2026-12-15，ADR-0013 移除 uni-app x 嵌入宿主，改由 Godot 独立 App 导出）
**依据：** 技术蓝图 §12.3、Godot 4.8 `drivers/apple_embedded/` 源码、本地 `Warfire.xcframework` 符号与 uni-app x `UTSiOSHookProxy`。

> **归档说明：** 本文仅记录 2026-12-13～15 的 iOS 嵌入可行性调查与 PoC 结论，不再是当前产品路线。当前 iOS 构建入口见 `docs/BUILD_SIGNING.md` 与 `tools/build_ios_debug_ipa.sh`。

## 1. 结论

Godot 4.8 的 Apple Embedded 模板**存在可嵌入的 UIViewController API**，因此 P0-B 可以继续做最小 PoC，不需要立即放弃为独立 Godot App。

已确认的公开/可链接入口：

- `GDTViewController : UIViewController`
  - `@property(nonatomic, readonly, strong) GDTView *godotView`
  - `@property(nonatomic, readonly, strong) GDTKeyboardInputView *keyboardView`
- `GDTAppDelegateService`
  - `+setViewController:`
  - `application:didFinishLaunchingWithOptions:` 内部调用 `apple_embedded_main(...)`
  - 处理 iOS 前后台、音频中断、内存警告与终止
- `GDTView`
  - `startRendering`
  - `stopRendering`
- `UTSiOSHookProxy`
  - 可在 `applicationDidFinishLaunchingWithOptions` 阶段向 uni-app x 宿主注入 SDK/服务
  - 可转发 `applicationWillResignActive`、`applicationDidBecomeActive`、前后台等回调

本地 XCFramework 符号已验证存在：

```text
_OBJC_CLASS_$_GDTViewController
_OBJC_CLASS_$_GDTAppDelegateIOS
_OBJC_CLASS_$_GDTAppDelegateService
_OBJC_CLASS_$_GDTView
_OBJC_CLASS_$_GDTViewRenderer
godot_swift_module.GodotSwiftUIViewController
```

Godot 4.8 源码还提供了 SwiftUI 最小用法：

```swift
let viewController = GDTViewController()
GDTAppDelegateService.viewController = viewController
return viewController
```

`GDTViewController` 在 `viewDidAppear:` 调用 `godotView.startRendering`，在 `viewDidDisappear:` 调用 `stopRendering`。

## 2. 当前导出的缺口

`ios.zip` 的静态库包含上述 Objective-C 符号，但导出的 `Warfire.xcframework` **没有随包提供头文件和 `.swiftmodule`**。当前完整 App 模板无需它们，所以未被暴露给宿主。

因此 PoC 必须先解决以下之一：

1. 从固定 Godot 4.8 源码 vendoring 所需公开头文件，并验证 ABI；
2. 构建带 headers/modulemap 的 embedding XCFramework；
3. 使用 Godot `apple_embedded_xcode` 源模板产出可复用宿主工程。

禁止通过运行时字符串反射或私有 selector 猜测接口。

## 3. 推荐的 PoC 架构

### 方案 A：Engine-resident（推荐先验证）

- App 启动时由 `UTSiOSHookProxy` 向 `GDTAppDelegate` 注册 `GDTAppDelegateService`。
- `GDTAppDelegateService` 启动 Godot 引擎。
- “进入游戏”时创建并全屏 present `GDTViewController`，设置 service 的 `viewController`。
- “退出游戏”时 dismiss controller，`viewDidDisappear` 停止渲染，但引擎保留在 App 进程内。
- 再次进入时重新创建/复用 controller。

优点：

- 最符合 Godot 4.8 现有 AppDelegate/Service 设计。
- 不依赖私有的 engine start/stop API。
- 前后台、音频和触控生命周期复用引擎实现。

代价：

- `closeGodot` 不再等于“销毁引擎进程”，需要将 iOS 契约定义为“停止渲染并返回大厅”。
- 需要新的桥接事件 `VIEW_SHOWN / VIEW_HIDDEN` 或将 `LAUNCHED/EXITED` 明确解释为视图形生命周期。
- 需要 ADR 或 Contract v1 iOS 附录确认该语义。

### 方案 B：Engine-per-match

- 每次开始时调用 `apple_embedded_main`，结束时调用 `apple_embedded_finish`。
- 更接近 Android 的启动/关闭语义。

风险：

- `apple_embedded_finish` 不是当前公开头文件中的稳定宿主 API。
- Godot 4.8 模板按 App 生命周期设计；反复 init/finish 的内存释放与全局状态恢复未验证。
- 需要先证明多次初始化安全，不能直接作为首发路径。

## 4. 1–2 天 PoC 验收

| # | 项目 | 当前结果 |
|---|---|---|
| I-PoC-1 | 编译 | ✅ 原生 smoke 宿主已链接 XCFramework、签名并在 iPhone 11 安装 |
| I-PoC-2 | 展示 | ⚠️ 已启动 Godot 引擎并创建/全屏 present `GDTViewController`，日志进入 `Setting up an OpenGL ES 3.0 context`；截图工具在 iOS 27.2 上不可用，视觉截图待补 |
| I-PoC-3 | 触控 | ⏳ 待验证 |
| I-PoC-4 | 安全区/方向 | ⏳ 待验证 |
| I-PoC-5 | 前后台 | ⏳ 待验证 |
| I-PoC-6 | 显隐循环 | ⏳ 待验证 |
| I-PoC-7 | uni-app x | ⏳ 待接入 |
| I-PoC-8 | 发布 | ⏳ 待验证 |

若 I-PoC-1/2 在 2 天内失败，停止嵌入尝试并改用“全屏 UTS 原生控制器承载”的备用方案；不得无限期试错。

## 5. 契约影响

若采用 Engine-resident：

- `launchGodot` = 创建并展示 game view。
- `closeGodot` = 停止渲染并 dismiss game view；App/engine 进程继续存活。
- `pauseGodot/resumeGodot` = 转发到 VC/场景生命周期。
- `EXITED` 表示“game view 已离开前台”，不等同于进程死亡。
- 事件队列、`bridgeCallCount` 和 Launch Config 哈希校验保持不变。

该差异必须在实施前写入 Contract v1 的 iOS 附录，并评估是否需要 ADR；不能把 iOS 的 show/hide 语义伪装成 Android 的 Activity close。

## 6. 当前决定

- **Go：** 做 1–2 天最小 iOS 原生宿主 PoC。
- **先不接正式 uni-app x iOS 包：** 先证明 `GDTViewController` 可编译、可 present、可触控和可恢复。
- **不采用私有 API。**
- **不把 `OS.kill` 带入 Release。**
- **不修改 Simulation/Protocol/内容包。**
- **Engine-resident 实现已进入本地编译闭环：** 2026-12-14 项目负责人批准 ADR-0011；2026-12-15 修复 HBuilderX 官方 iOS UTS 插件缺件后，`tools/compile_ios_uts.sh` 通过。Swift/ObjC 源码位于 `native/ios/Embedding/`，构建产物不入库；文件桥首次进入、暂停/恢复、停止、进程常驻和再次进入已由 Headless 文件桥测试覆盖。正式 iOS 基座和真机验收仍未完成，不能宣称 P0-B 通过。

## 7. 2026-12-13 真机 Spike 结果

`apps/native-smoke/ios/` 已作为独立验证宿主落地（该目录已从当前仓库移除，完整副本归档于 `~/.warfire/archive/native-smoke-20261216/ios/`），使用 XcodeGen 生成工程，链接固定 Godot 4.8 `Warfire.xcframework`、`MoltenVK.xcframework` 和 `AccessKit.xcframework`。

已验证：

```text
WarfireEmbedSmoke Godot engine start result=true
WarfireEmbedSmoke engineStarted=true launched=true
Setting up an OpenGL ES 3.0 context.
```

iPhone 11（`00008030-0009203A263B402E`）上完成 Debug 签名、安装和启动；应用保持运行，未出现 `GDTView` 初始化崩溃。

同时确认两个必须固化的集成约束：

1. **引擎先于 `GDTViewController` 初始化。** 若先创建 `GDTViewController`，`GDTView` 初始化会访问尚未建立的 Godot `_GLOBAL_DEF` 全局状态并崩溃。当前宿主先启动 `GDTAppDelegateService`，再由大厅创建并 present `GDTViewController`。
2. **pck 文件名必须匹配可执行文件 basename。** Godot 嵌入式启动器按 executable basename 查找 pck；smoke 目标使用 `Warfire` 作为 `EXECUTABLE_NAME`，对应 `Warfire.pck`。改名为 `WarfireEmbedSmoke` 时，即使 pck 存在也会启动失败。

尚未完成：真机视觉截图校验、触控矩阵、安全区/方向、5 分钟前后台、显隐循环 5 次、音频中断恢复、`UTSiOSHookProxy` 接入和 TestFlight/Release 归档。因此本 Spike 只能证明“原生宿主可启动并创建 Godot 视图”，不能替代 P0-B 正式验收。

## 8. 复现入口

```bash
cd ~/.warfire/archive/native-smoke-20261216/ios
xcodegen generate --spec project.yml
xcodebuild -project WarfireEmbedSmoke.xcodeproj \
  -scheme WarfireEmbedSmoke -configuration Debug \
  -sdk iphoneos -destination 'generic/platform=iOS' \
  -derivedDataPath /tmp/warfire-embed-smoke-derived build
```

`project.yml` 生成的 `.xcodeproj` 是构建产物，不提交 Git。真机安装和 `WARFIRE_SMOKE_AUTO_SHOW=1` 启动方式见同目录 `README.md`。

## 9. 2026-12-15 HBuilderX/文件桥更新

- HBuilderX 5.39 的 `uts-development-ios` 官方插件包 MD5 `2bdd39b549c960e1ab87b064b044683b` 已核对；缺失的 `swift-parser-cli` MD5 `508aff78f2e5c1faa15acc61f064f8d6`，Apple Developer ID 签名有效。
- 本地 `Package.swift` 不会被当前 UTS iOS 工程自动消费；正式布局改为 `utssdk/app-ios/Frameworks/` 下的预生成 XCFramework。
- `tools/build_ios_godot_runtime.sh` 用 XcodeGen 将桥接源码与同版本 Godot/MoltenVK/AccessKit 静态库预链接为 device-arm64 动态 `WarfireIOSGodotEmbedding.framework`，执行 `strip -S -x` 后再调用 Godot `--export-pack iOS` 从当前源码重新导出 PCK（不信任旧构建产物）；`tools/compile_ios_uts.sh` 检查 HBuilderX 日志，避免 CLI 假通过。
- `project.godot` 主场景改为 Boot；宿主通过 `WARFIRE_IOS_COMMAND_FILE` 控制 `START_MATCH/STOP_MATCH/PAUSE_MATCH/RESUME_MATCH`，Godot 通过 control/event 文件回传确认与事件。
- `tools/test_ios_runtime_file_bridge.py` 已纳入 `tools/ci.sh` 快速门禁。
- 文件桥测试覆盖首帧、暂停 Tick 冻结/恢复、停止、进程常驻和不同 Launch Config 重进局；这是 macOS Headless 协议测试，不是 ObjC/UTS 真机测试。
- 尚未完成：正式 iOS uni-app x 基座打包、timeout 注入、iPhone 触控/音频/安全区、显隐循环 5 次、5 分钟前后台、内存水位和 Release `exitApp`。
