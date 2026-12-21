# ADR-0011：iOS Engine-resident 宿主语义

> **替代状态（既有）：** 本 ADR 已由 ADR-0013（Godot 完整客户端 App）取代，仅保留历史记录。


- 状态：已被 ADR-0013 取代（历史记录；保留作追溯）
- 日期：2026-12-14
- 提出人：项目负责人与 Codex
- 关联蓝图版本：v1.4

> **归档说明：** 项目负责人于 2026-12-15 决定移除 uni-app x 宿主，客户端改为 Godot 完整 App（ADR-0013）。本 ADR 的 Engine-resident 宿主语义不再属于产品实现或当前验收范围，仅保留历史背景与回滚参考。

## 背景与问题

Godot 4.8 的 Apple Embedded 模板已提供 `GDTAppDelegateService`、`GDTViewController` 和 `GDTView`。当前原生 smoke 证明引擎可启动并创建 `GDTViewController`，但正式 uni-app x iOS 宿主还没有确定 `launchGodot/closeGodot` 的语义。

Android 使用全屏 Activity，关闭 Activity 会结束 Godot Activity 或触发宿主进程重建；iOS 若照搬 Android 的“关闭即销毁引擎”语义，可能依赖未公开的 `apple_embedded_finish`，无法保证重复初始化和内存释放安全。必须先冻结 iOS 的显示/隐藏生命周期，不能把两种平台的关闭行为伪装成完全一致。

## 决策

iOS 采用 **Engine-resident** 宿主：

1. App 启动阶段由 `UTSiOSHookProxy` 注册 `GDTAppDelegateService`，完成 Godot 引擎初始化。
2. `launchGodot` 只在宿主大厅之上创建/复用并全屏 present `GDTViewController`；引擎不因进入游戏而重新初始化。
3. 首帧完成后发送 `LAUNCHED`，runtime 状态进入 `RUNNING`。
4. `closeGodot` 停止游戏视图、dismiss `GDTViewController` 并发送 `EXITED`；引擎继续留在 App 进程内，状态回到 `IDLE`。
5. 已关闭但引擎常驻时再次 `launchGodot` 是合法的“重新显示游戏视图”，不得返回 `ALREADY_RUNNING`；只有游戏视图正在展示或正在启动时重复启动才返回 `ALREADY_RUNNING`。
6. `pauseGodot/resumeGodot` 转发到视图/场景生命周期；iOS 前后台切换不得伪造 `EXITED`。
7. `EXITED` 在 iOS 表示“游戏视图已离开前台并已停止渲染”，不等同于 App/引擎进程死亡；该差异必须写入 Contract v1 iOS 附录。
8. 事件队列、Launch Config 校验、ticket 处理、事件顺序和低频 Bridge 边界继续复用 v1 契约。
9. 比赛内 `closeGodot`、错误路径和静默异常处理不得调用 `OS.kill`。
10. 大厅“退出游戏”按钮是独立的 App 生命周期操作：Android 和 iOS 都必须真正结束 App 进程，不能只隐藏 Godot 视图或返回桌面。iOS 若使用 `OS.kill`，只能在用户明确点击大厅“退出游戏”后触发，并必须在 Release 构建验证；若平台审核/系统限制导致无法真正结束进程，停止实现并报告，不得静默降级为隐藏视图。
11. 关闭游戏视图后必须停止 Tick、渲染、音频和网络；再次进入游戏必须重新读取 Launch Config/ticket 并开新局，不得复用上一局；引擎初始化失败时大厅仍可用，`launchGodot` 返回稳定错误。
12. 官方 iOS 系统手势退出仍保留为正常系统路径，但它不是大厅按钮语义的替代品。

本次实现最小 iOS UTS/宿主桥用于 spike；不改 Simulation/Protocol/内容包，不启用私有 selector 或反射访问引擎内部。正式 Release 验收和审核风险仍需后续完成。

## 备选方案

1. **Engine-per-match**：每次比赛调用 `apple_embedded_main` / `apple_embedded_finish`。放弃原因：finish 不是当前公开稳定宿主接口，反复初始化/释放和全局状态恢复风险高。
2. **iOS 独立 Godot App**：每次由 App 自己结束进程。放弃原因：无法返回 uni-app x 大厅，不满足正式宿主目标。
3. **将 iOS 强行定义为 Android Activity 语义**：`closeGodot` 等同进程销毁。放弃原因：iOS 生命周期不具备相同语义，会导致事件、音频和内存释放不可控。

## 影响范围

- 模块：uni-app x iOS UTS 桥、iOS 宿主控制器、GodotRuntime 状态机、应用级 runtime store。
- 内容 Schema：不改变。
- 网络协议/回放：不改变；`EXITED` 仅为视图生命周期事件。
- Android/iOS：Android 语义保持不变；iOS 新增 Engine-resident 语义和视图显隐循环。
- 数据迁移：旧 Android 客户端不受影响；iOS 旧 stub 返回 `BRIDGE_UNAVAILABLE`，不兼容也不需要迁移。
- 工具链/构建：需要 vendoring/生成可公开链接的 Godot Apple Embedded 头文件和 UTSiOSHookProxy 接入；不得把 Xcode 临时工程当作正式实现。

## 兼容与迁移

iOS 正式宿主接入后，`launchGodot`、`closeGodot`、`pauseGodot`、`resumeGodot` 和事件类型继续保持 Contract v1 的字段形状；只对 iOS 的 `close/exited` 语义增加附录说明。宿主必须保证关闭视图后引擎常驻不会影响大厅、音频、方向或下一次进入游戏。旧 iOS stub 客户端必须升级到正式宿主，不存在静默回退。

## 验证与回滚

- 原生 smoke：引擎先于 `GDTViewController` 创建；pck basename 与 executable basename 一致。
- 生命周期：显隐循环至少 5 次、前后台至少 5 分钟、pause/resume、音频中断恢复和内存基线。
- UTS：`launch -> LAUNCHED -> close -> EXITED -> launch` 事件顺序和状态机可重放；关闭后大厅可用。
- 设备：iPhone 11 arm64 真机触控、安全区、横屏、返回大厅和音频证据；不得使用 iOS 模拟器替代。
- 回归：Android v1 生命周期、内容 Hash、回放和网络 Smoke 不得退化。
- 回滚：若 Engine-resident 在 2 天 timebox 内无法稳定返回大厅或实现大厅真正退出，停止并报告；按 ADR 备用方案评估全屏 UTS 原生控制器，不得无限试错，也不得把比赛内 `OS.kill` 带入 Release。
