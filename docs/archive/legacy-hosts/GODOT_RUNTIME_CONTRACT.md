# GodotRuntime Contract v1

> **历史归档（2026-12-15，ADR-0013）：** 本文描述 uni-app x / UTS / Engine-resident 宿主桥契约。产品已切换为 Godot 完整客户端 App，本契约不再用于当前构建或验收；`game/godot/scripts/native/godot_runtime_bridge.gd` 仅作为 legacy/测试兼容保留。

**状态：Android v1 已实现，`bc064c3` 的 `com.warfire.mobile` v13 云基座已完成主要真机自动化（当前 HEAD 仍需重打）；iOS 正式宿主语义已由 ADR-0011 批准，Swift/ObjC/UTS 桥已通过 HBuilderX 编译和文件桥生命周期回归，iOS hybrid Debug QA 已通过程序化首帧/渲染，纯云正式基座与真实手指/Release 验收待完成。**
**适用范围：uni-app x 页面与 GodotRuntime 之间的低频原生桥接。**

## 1. 边界

GodotRuntime 只承载启动、生命周期、比赛结束和少量白名单应用事件。单位触控、战斗事件、网络快照、路径与帧更新不得经过 UTS Bridge。

当前 runtime handle 采用 **Godot Android Plugin v2 静态 Bridge**：

- Godot Plugin 持有 `Godot`/`Activity` 实例。
- UTS 通过静态方法请求 `close/pause/resume/sendAppEvent`。
- GDScript 通过 `Engine.get_singleton("WarfireRuntimeBridge")` 读取启动参数并上报 runtime 事件。
- 不通过反射遍历 Activity 或 Godot 实例。

实现位置：

- UTS API 与事件订阅：`apps/mobile/uni_modules/godot-runtime/utssdk/app-android/index.uts`
- Android Plugin：`.../app-android/WarfireRuntimeBridge.kt`
- Debug QA receiver：`.../app-android/WarfireRuntimeQaReceiver.kt`
- GDScript 客户端：`game/godot/scripts/native/godot_runtime_bridge.gd`
- AAR Manifest 固化工具：`tools/patch_android_aar_manifest.py`

## 2. 状态机

```text
IDLE -> LAUNCHING -> RUNNING <-> PAUSED
  |         |           |          |
  +---------+-----------+----------+-> CLOSING -> IDLE
```

- `launchGodot` 成功只代表启动请求被接受。
- 首帧完成后发送 `LAUNCHED`，此时状态才进入 `RUNNING`。
- 重复启动返回 `ALREADY_RUNNING`。
- 未运行时 `pause/resume` 返回 `NOT_RUNNING`。
- `closeGodot` 只发起关闭请求；`EXITED` 只发送一次，之后状态回到 `IDLE`。

## 3. UTS 类型

```ts
export type GodotRuntimeState =
  'IDLE' | 'LAUNCHING' | 'RUNNING' | 'PAUSED' | 'CLOSING'

export type GodotRuntimeEvent = {
  eventId: string
  type: 'LAUNCHED' | 'MATCH_ENDED' | 'EXITED' | 'ERROR'
  matchId: string
  reason: string
  tick: number
  payloadJson: string
}

export type GodotLaunchOptions = {
  contractVersion: number
  mode: 'LOCAL' | 'ONLINE'
  matchConfigJson: string
  ticket: string
}

export type GodotRuntimeInfo = {
  platform: string
  engineVersion: string
  contractVersion: number
  state: GodotRuntimeState
  bridgeCallCount: number
}
```

## 4. API

```ts
launchGodot(options): { ok: boolean, code: string }
closeGodot(reason): boolean
pauseGodot(): boolean
resumeGodot(): boolean
sendAppEvent(type): boolean
exitApp(): boolean
onGameEvent(callback): string
offGameEvent(subscriptionId): void
getRuntimeInfo(): GodotRuntimeInfo
```

规则：

- `matchConfigJson` UTF-8 上限 16 KiB。
- `ticket` 仅 `ONLINE` 必填；不得写入日志、崩溃上报或普通文件。
- `payloadJson` 上限 4 KiB。
- `onGameEvent` 首次订阅立即重放未消费事件；稳态以 5 秒低频轮询，启动/关闭阶段临时切到 250ms 快速轮询（最长 15 秒），收到 `LAUNCHED`/`EXITED`/`ERROR` 后回到 5 秒。稳定态仍以 `bridgeCallCount` 验证低频隔离。
- 所有回调在主线程执行；UTS 必须持有 callback 强引用。
- Android 正式使用 **应用级** `runtime/runtime_store.uts` 持有唯一订阅；页面只消费共享状态。`App.onExit` 调用 `disposeRuntimeStore()` / `offGameEvent`，避免页面重建造成重复订阅。页面不得再创建第二个 runtime 订阅。
- `eventId` 单调递增，客户端必须去重。
- `GodotRuntimeInfo.bridgeCallCount` 是 QA/性能观测字段；每次 `beginLaunch` 重置，用于验证低频隔离。
- `MATCH_ENDED` 必须先于 `EXITED`。
- `exitApp` 只能由大厅“退出游戏”按钮调用；比赛内关闭必须使用 `closeGodot`。Android/iOS 必须真正结束 App 进程；iOS 若 Release 无法满足，必须停止并报告，不得静默隐藏视图。
- 事件队列有界，至少保留 32 条；持久化后未消费事件可跨页面重建恢复。

## 5. Launch Config v1

`matchConfigJson` 是小型 JSON，`schemaVersion` 必须为 1：

```json
{
  "schemaVersion": 1,
  "matchId": "match-id-or-empty-for-local",
  "mapId": "map.warfire_crossroads",
  "contentCatalogHash": "sha256:...",
  "serverHost": "",
  "serverPort": 0
}
```

- `LOCAL`：`matchId/ticket/server` 可为空，但 mode 必须显式。
- `ONLINE`：`matchId`、`serverHost`、合法 `serverPort`、`ticket` 必填。
- `contentCatalogHash` 必须与已加载内容 Catalog 一致，否则发 `ERROR/CONTENT_MISMATCH` 并拒绝开局。
- 未知 `schemaVersion`、超大字段、缺字段或非法 JSON 不得静默修复。
- Android Plugin 在首帧前重新读取 Activity Intent，避免 `LAUNCHED` 事件早于 `onGodotSetupCompleted` 时丢失 `matchId`。
- GDScript 将 `camelCase` Launch Config 转换为内部网络配置；`ticket` 只消费一次，不写日志。

## 6. 事件

```json
{
  "eventId": "1",
  "type": "MATCH_ENDED",
  "matchId": "match-id",
  "reason": "BASE_DESTROYED",
  "tick": 2546,
  "payloadJson": "{\"winnerTeamId\":1}"
}
```

稳定 `reason` 示例：

`LAUNCH_ACCEPTED`、`FIRST_FRAME`、`USER_EXIT`、`BASE_DESTROYED`、`TIME_LIMIT`、`CONFIG_INVALID`、`TICKET_MISSING`、`CONTENT_MISMATCH`、`LAUNCH_TIMEOUT`、`CLOSE_TIMEOUT`、`ENGINE_ERROR`。

`ERROR.payloadJson` 可携带 `{"code":"...","messageKey":"..."}`；UI 文案不得依赖 `reason` 原文。

## 7. sendAppEvent 白名单

当前只允许：

- `APP_PAUSED`
- `APP_RESUMED`
- `MATCH_RESULT_ACK`
- `OPEN_REPLAY`

未知类型返回 `EVENT_INVALID`。该接口不是通用 RPC。

## 8. 错误码

| code | 含义 |
|---|---|
| `OK` | 操作成功 |
| `ACCEPTED` | 启动请求已接受，尚未就绪 |
| `ALREADY_RUNNING` | runtime 已启动或正在启动 |
| `NOT_RUNNING` | 当前没有可控制 runtime |
| `BRIDGE_UNAVAILABLE` | Bridge 未注册 |
| `ENGINE_INIT_FAILED` | iOS 引擎初始化失败；大厅仍可继续使用 |
| `CONFIG_INVALID` | JSON、schemaVersion、大小或必填字段非法 |
| `TICKET_MISSING` | ONLINE 缺少票据 |
| `CONTENT_MISMATCH` | 内容 Catalog Hash 不一致 |
| `LAUNCH_FAILED` | Activity 启动失败 |
| `LAUNCH_TIMEOUT` | 10 秒内未收到首帧，看门狗结束本次启动 |
| `CLOSE_TIMEOUT` | 关闭请求 3 秒内未完成，看门狗停止渲染并冻结视图，等待用户重试安全停止；不得直接 dismiss |
| `EVENT_INVALID` | 非白名单应用事件 |
| `ALREADY_CLOSING` | 已处于关闭流程 |

## 9. Android 生命周期与 Manifest

- 一个进程最多一个 Godot 实例。
- Godot Activity 不进入最近任务，关闭 Picture-in-Picture。
- 横屏锁定；退出后恢复 uni-app 大厅方向。
- 重复启动必须返回 `ALREADY_RUNNING`；不得复用旧局参数。
- 对局中保持屏幕常亮。
- 回调与插件方法在主线程执行。
- 返回大厅时记录 PID、`onLaunch` 计数、task 栈和 logcat。
- 进程重建只能作为有证据的降级方案：结果不丢、状态可恢复、方向恢复、1 秒内可用。
- `requestClose` 在关闭前同步持久化唯一一条 `EXITED`，即使 Godot Activity 最终触发进程重建，事件也不会丢。
- UTS 启动时把 `UniAppActivity` 类名写入 `warfire_return_activity`。`requestClose` 先同步写入 `EXITED`，再通过 `ProcessPhoenix.triggerRebirth(hostIntent)` 重启到宿主 Activity；实测约 0.82 秒回到大厅，`onLaunch` 持久计数递增，上一局 `EXITED` 被应用级订阅消费且页面显示“已返回大厅”。
- 这是已证据化的进程重建降级：结果不丢、大厅状态可恢复、方向恢复且 1 秒内可用。正式 `versionCode=13` 云基座仍需复验。
- Debug QA receiver 由 `android.permission.DUMP` 保护，且只在 `FLAG_DEBUGGABLE` 进程中响应；Release 中必须为 no-op。
- 手动 QA 命令：
  - `am broadcast -n <package>/uts.sdk.modules.godotRuntime.WarfireRuntimeQaReceiver --es command pause`
  - `... --es command resume`
  - `... --es command close`
  - `... --es command match_end`
  - `... --es command info`

## 10. 验收矩阵

| # | 用例 | 标准 |
|---|---|---|
| A1 | 冷启动 | ≤10s 收到 `LAUNCHED`，含 engine/contract version，非黑屏；超时收到 `ERROR/LAUNCH_TIMEOUT` |
| A2 | 返回大厅 | `onLaunch` 计数不变或按降级标准恢复，结果不丢 |
| A3 | pause/resume | Tick/帧停止并恢复，连续 5 次稳定 |
| A4 | 事件 | 4 类事件字段完整，重放不重复，`MATCH_ENDED` 在 `EXITED` 前 |
| A5 | 高频隔离 | 60 秒对局 bridge 调用 <20 次，无输入/快照过桥 |
| A6 | 失败处理 | 非法 config/ticket 在 10s 内 `ERROR`，无黑屏；引擎不首帧时 10s 看门狗触发 |
| A7 | 重复/异常 | 连续启动 10 次；双击 `ALREADY_RUNNING`；后台 5 分钟 |
| A8 | 证据 | logcat、录屏、事件 JSON 存入 `~/.warfire/smoke/p0a-<timestamp>/` |

### 10.1 Android v1 已验证证据

2026-12-13，Xiaomi 25019PNF3C（HyperOS OS4.0 / Android 17）：

- Plugin v2 注册成功：`Initializing Godot plugin WarfireRuntimeBridge`
- Launch Config 真机读取：`config_bytes=206`，Catalog Hash 校验通过
- `LAUNCHED.matchId` 修复后为 `local.p0a.smoke`
- cold launch：0.1.1 证据为 `ACCEPTED` 后 5.35 秒收到 `LAUNCHED`（当时 5 秒轮询）；0.1.2 起启动阶段 250ms 轮询，需在重打基座后复测新时延
- pause/resume：custom base 连续 5 轮 `RUNNING -> PAUSED -> RUNNING`；native-smoke 另验证暂停期间计时保持 `00:13`，恢复后推进到 `00:15`
- Home → 前台：`APP_PAUSED` / `APP_RESUMED`，PID 保持
- return：PID `18993 -> 19809`，`ProcessPhoenix` 后约 0.82 秒回到 `UniAppActivity`，launch 持久计数 `2`，页面显示“已返回大厅”
- repeated runs：连续 10 次启动/退出，事件队列始终清空，launch 计数到 `22`
- event order：`LAUNCHED -> MATCH_ENDED -> EXITED`
- failures：非法 schema -> `CONFIG_INVALID`；ONLINE 缺 ticket -> `TICKET_MISSING`，均有返回大厅界面
- high-frequency isolation：运行态 60 秒 `bridgeCallCount=18`
- 证据目录：`~/.warfire/smoke/p0a-20261213-154442/`（截图、logcat、事件 XML、30 秒录屏；本机不入库）

当前限制：2026-12-13 HBuilderX 云打包额度已耗尽，因此最终 `versionCode=13` 的 uni-app 自定义基座尚未重打。Android native-smoke 已使用同一份 Kotlin Bridge 源码与最新 AAR 通过验证；最终 U1–U6 基座复验为下一步发布门禁。

## 11. iOS

### 11.1 已批准的 Engine-resident 语义

ADR-0011（已批准）规定 iOS 采用 Engine-resident：App 启动后引擎常驻，`launchGodot` 展示 `GDTViewController`，`closeGodot` dismiss 视图并发送 `EXITED`，不销毁 App/引擎进程。详细边界见 `docs/adr/0011-ios-engine-resident-host.md`。

`apps/mobile/uni_modules/godot-runtime/utssdk/app-ios/index.uts` 已接入 Engine-resident 实现：`GDTViewController` 显隐、文件事件/控制通道和 `exitApp`。`native/ios/Embedding/` 的 ObjC/C++ 源码由 `tools/build_ios_godot_runtime.sh` 在本地链接为 device-arm64 动态 `WarfireIOSGodotEmbedding.framework`；它是 ObjC Clang module，不携带本地 Swift `.swiftmodule`，避免云端 Xcode/Swift 版本不兼容。静态 Godot/MoltenVK/AccessKit 库已提前链接进动态框架，不再上传完整静态 `libgodot.a`。

iOS 文件桥协议：

- `WARFIRE_IOS_EVENT_FILE`：Godot -> 宿主，JSONL；`LAUNCHED` 由 Battle 首帧后写入，顺序必须先于 `MATCH_ENDED`/`ERROR`；宿主 dismiss 完成后只写一次 `EXITED`。
- `WARFIRE_IOS_CONTROL_FILE`：Godot -> 宿主，JSONL；承载 `CLOSE_REQUEST`、`PAUSED`、`RESUMED`、`MATCH_STOPPED`、`STOP_FAILED`。
- `WARFIRE_IOS_COMMAND_FILE`：宿主 -> Godot，JSONL；承载 `START_MATCH`、`STOP_MATCH`、`PAUSE_MATCH`、`RESUME_MATCH`。
- `WARFIRE_IOS_LAUNCH_FILE`：宿主每次 `prepareLaunch` 原子写入本次 Launch Config/mode/ticket；Battle 每次加载都重新读取，不能依赖进程启动时的旧环境变量。
- `project.godot` 主场景为 Boot。常驻引擎空闲时停在 Boot、暂停 SceneTree 并静音 Master；`START_MATCH` 才切换 Battle 并重新读取 Launch Config/ticket。
- Godot Embedded 按宿主 executable basename 查找 PCK。uni-app x iOS 基座 executable 为 `UniAppX`，构建脚本必须同时生成 `UniAppX.pck` 与独立 smoke 使用的 `Warfire.pck`，两者内容必须一致。
- `PAUSE_MATCH` 必须暂停 SceneTree、停止 Tick/AI/网络发送、静音音频；`RESUME_MATCH` 才恢复。
- `closeGodot` 是异步受理：宿主先写 `PAUSE_MATCH` 再写 `STOP_MATCH`；确认暂停后 Battle 停止网络/音频并回 Boot，写 `MATCH_STOPPED`，宿主再 dismiss 并写 `EXITED`。
- 3 秒内没有 `MATCH_STOPPED` 时发送 `ERROR/CLOSE_TIMEOUT`，保持游戏视图安全暂停，并在原生层提供“重试返回大厅”按钮；按钮只重新发送 `PAUSE_MATCH`/`STOP_MATCH`，不得直接 dismiss 或强制返回。再次 `CLOSE_TIMEOUT` 继续显示重试入口。
- 10 秒内没有首帧 `LAUNCHED` 时发送 `ERROR/LAUNCH_TIMEOUT`，随后安全停止并返回大厅。
- Godot App 生命周期 hook 不得因引擎初始化失败阻断大厅；`launchGodot` 返回 `ENGINE_INIT_FAILED`，再次启动前可重试。

`tools/build_ios_godot_runtime.sh --check` 和 `tools/compile_ios_uts.sh` 已通过；`tools/test_ios_runtime_file_bridge.py` 覆盖首次进入、暂停/恢复、停止、进程常驻、再次进入以及 `CLOSE_TIMEOUT` 后安全重试。当前真机证据来自 iOS hybrid Debug QA（`com.warfire.game`，本地重签）；纯云正式基座、触控、音频恢复、显隐循环和 Release 退出仍未真机验收，在验证前不得宣称 P0-B 或 Release 通过。

### 11.2 固定约束

- P0-B 在 P0-A 契约和证据通过前不得开工。
- iOS 必须复用本契约的字段、事件队列、Launch Config 和低频边界。
- `OS.kill` 只允许 Debug QA 或用户明确点击大厅“退出游戏”的路径；比赛内关闭、错误和静默异常禁止使用，Release 使用前必须独立验证。
- 大厅“退出游戏”按钮必须在 Android/iOS 都真正结束 App 进程；比赛内关闭视图和错误路径不得使用 `OS.kill`。`exitApp` 仅在 runtime `IDLE` 时返回成功，页面要求二次确认。若 iOS Release 无法满足该语义，必须停止并报告，不得静默改成隐藏视图。
- 不允许私有 selector、任意运行时反射或未版本化 Godot 内部 API。唯一例外是已在 `WarfireIOSGodotBridge.m` 记录的 public runtime compatibility shim：仅当宿主 `AppDelegate` 缺少 `window`/`setWindow:` 时通过 `class_addMethod` 补齐窗口 accessor；必须保持 `class_respondsToSelector` 防重复，并作为宿主版本风险在发布前复验。
