# ADR-0013：Godot 完整客户端 App

> **目标/过渡边界（2026-12-21）：** Godot 4.8 完整客户端 App 继续有效；最终服务端目标为 ADR-0015 的 Java 21/Netty/纯 Java Simulation Core，P1 临时保留 Godot Headless/ENet/20 Tick，不把 Engine-resident/旧宿主恢复为当前路径。


- 状态：已批准（2026-12-15 项目负责人决定）
- 日期：2026-12-15
- 提出人：项目负责人与 Codex
- 关联蓝图版本：v1.4（经本 ADR 修订客户端与原生集成章节）

## 背景与问题

项目此前以 uni-app x 蒸汽模式作为 App 外壳，通过 UTS 插件、Android AAR/GodotAppLauncher、ProcessPhoenix 和 iOS Engine-resident 宿主桥启动 Godot。该路线已经验证过部分原生链路，但也积累了三类持续成本：

1. 本地 HBuilderX、DCloud 离线/云打包、证书、额度与 iOS 嵌入工程形成独立且脆弱的构建链；
2. Game App 的外壳只有薄大厅，登录、房间、匹配等外围业务尚未实现，当前收益不足以抵消双工程维护成本；
3. 战斗、回放、设置和返回大厅均已能在 Godot 内闭环，继续通过宿主桥管理生命周期会引入重复状态与额外失败面。

2026-12-15，项目负责人决定停止继续建设 uni-app x / DCloud 离线与云打包工程，改由 Godot 直接承载完整客户端。

## 决策

1. **Godot 4.8 成为完整客户端 App**，负责 Boot 大厅、Battle、Replay、用户设置和后续客户端内业务页面。
2. **移除 uni-app x 宿主链**：删除 `apps/mobile/`、UTS 插件、HBuilderX 工程、DCloud 云/离线打包流程、Android `GodotAppLauncher`/ProcessPhoenix 宿主跳转和 iOS Engine-resident 宿主桥。
3. **Boot 大厅是唯一启动入口**：
   - 启动后停留大厅，不自动进入 Battle；
   - 展示“烽火纪元 / AGE OF WARFIRE”、副标题、版本号、AI 难度（轻松/标准/强硬）、进入游戏和退出 App；
   - AI 难度读写 `WarfireUserSettings`（`user://settings.json`）；
   - 使用 `WarfireUI-Regular.ttf` 与安全区布局；
   - 大厅不暂停 SceneTree，不静音音频。
4. **比赛内退出统一返回 Godot 大厅**：
   - 准备层、暂停层、结算层、顶部“退出”、致命错误“返回大厅”和 Back 触发的退出均走同一返回大厅路径；
   - 返回前停止对局模拟、关闭网络客户端、停止场景音频、恢复 `get_tree().paused=false` 与 `AudioServer.set_bus_mute(0,false)`，再切换到 `res://scenes/boot/Boot.tscn`；
   - 比赛内退出不得调用 `OS.kill`，也不得退出 App；
   - “再来一局”继续重载 Battle，Replay 流程保持不变。
5. **大厅“退出 App”策略**：
   - Android 和桌面使用 `get_tree().quit()` 真正结束 App；
   - iOS Debug QA 允许在大厅明确点击“退出 App”后使用 `OS.kill(OS.get_process_id())`；
   - iOS Release 隐藏“退出 App”按钮，使用系统手势退出；
   - `OS.kill` 不得用于比赛内返回大厅、错误路径或静默异常处理。
6. **双端独立构建**：
   - Android 使用 `Android` 导出预设生成标准 Godot Debug APK，脚本输出到 `game/godot/build/android/lobby-<timestamp>/Warfire.apk`；
   - iOS 使用 `iOS` 导出预设与 `WarfireGame_Development_iPhone11` Development Profile 生成独立 Debug IPA，脚本输出到 `game/godot/build/ios/lobby-<timestamp>/Warfire.ipa`；
   - 当前开发调试标识继续使用 `com.warfire.game`；正式 applicationId/Bundle ID、发布签名与商店配置未配置，发布阶段另行确定。
7. **旧桥接代码仅作历史兼容**：`game/godot/scripts/native/godot_runtime_bridge.gd` 和 `apps/native-smoke/` 暂时保留为 legacy/测试兼容，不再作为产品入口、CI 宿主链或当前验收依据。Boot 不得依赖 RuntimeBridge。

## 备选方案

- **继续修复 uni-app x 离线工程**：需要长期维护 HBuilderX、UTS、本地 Framework/PCK 注入和双端原生宿主，外壳收益低，放弃。
- **保留 iOS Engine-resident 宿主，Android 用独立 Godot App**：会形成双端不同的退出/重进语义，增加维护与测试成本，放弃。
- **改做 SwiftUI/原生 Android 大厅壳**：当前大厅仅承担少量入口功能，重写两套原生外壳没有足够收益；后续如账号/匹配页面复杂度上升，再单独提出 ADR，不在本次预埋。
- **只保留独立 iOS App、继续 Android 宿主**：不符合统一客户端架构，放弃。

## 影响范围

- 模块：Boot、BattleController、测试、客户端构建脚本、CI、项目文档。
- 内容 Schema：不修改。
- 网络协议/回放：不修改；现有网络代码与 Smoke 保留防退化。
- Android/iOS：移除 UTS/HBuilderX/Engine-resident 链路；改为 Godot 标准导出，原产物仅作历史证据。
- 数据迁移：无业务数据库迁移；`user://settings.json` 继续沿用既有 AI 难度字段。
- 工具链/构建：新增 `tools/build_android_debug_apk.sh`；调整 `tools/build_ios_debug_ipa.sh`；删除 UTS/HBuilderX 宿主脚本与 swift-parser 相关门禁。
- 文档：ADR-0011、旧宿主桥/IOS 嵌入调查及相关 P0 宿主记录标为历史归档（见 `docs/archive/INDEX.md`）；当前入口更新为 ADR-0013。

## 兼容与迁移

- 迁移前基线为提交 `4817461`；`apps/mobile`、UTS 插件与旧宿主脚本可从 Git 历史恢复。
- 迁移前被忽略的旧 Android APK / iOS hybrid 产物已备份到本机 `~/.warfire/archive/uni-app-mobile-20261215/`，不进入 Git，也不再作为当前产品包。
- 现有 `Battle.tscn`、`Replay.tscn`、Simulation/Visibility/Network 协议保持兼容；启动入口由 Boot 大厅显式进入 Battle。
- 历史 P0 文档、证据和项目日志不删除，但统一注明由本 ADR 取代。
- `SHA256SUMS.txt` 在迁移完成后重新生成并独立校验。

## 验证与回滚

验收要求：

1. Lobby 自动化测试覆盖：不自动进入 Battle、标题/副标题/版本/按钮/难度设置、难度写入 `settings.json`、返回大厅恢复 pause/audio、退出 App 平台策略；
2. Battle 集成测试覆盖：顶部、准备层、暂停层、结算层退出入口均连接到返回大厅逻辑，旧 Battle 场景退出时被释放；
3. `tools/ci.sh --full`、字体 `--check`、`git diff --check` 与 SHA-256 独立校验通过；
4. Android ARM64 Debug APK 可构建并校验包名/versionCode/无旧 uni-app/UTS 宿主标记；设备或模拟器可用时验证大厅 → 进入游戏 → 退出回大厅 → 再进新局 → 大厅退出 App；
5. iOS Debug IPA 可签名、解包并通过 codesign、Bundle ID/版本及旧宿主残留检查；设备或模拟器可用时确认大厅启动，真机人工项单独记录，不把未执行项写成通过。

回滚策略：如迁移引入不可接受的回归，可回退到 `4817461` 并恢复 `apps/mobile` 与宿主脚本；因为本 ADR 不改数据库、内容 Schema、网络协议和回放格式，回滚不涉及数据迁移。禁止 force push 或改写已推送历史。

## 实施结果（2026-12-15）

- 迁移前 Replay/Android 验收已单独保存为提交 `4817461`。
- `apps/mobile`、UTS/HBuilderX 宿主脚本已移除；Godot Boot 大厅、Battle 返回大厅和双端独立构建脚本已落地。
- 自动化：Lobby 44 项、Battle 94 项通过；`tools/ci.sh` 快速门禁通过。
- Android：Debug APK `game/godot/build/android/lobby-20261215-135508/Warfire.apk`，SHA-256 `84c1fdcf48112f6c3778a08e403f5990bceb1d6933980a46471aed88fc686451`；Android 17/API 37 arm64 模拟器完成大厅 → Battle → Back/顶部退出回大厅 → 新局 → 大厅退出 App。
- iOS：Debug IPA `game/godot/build/ios/lobby-20261215-140500/Warfire.ipa`，SHA-256 `6a488b80127d3af8c8c5651ed444ab54d24a063577e9004bec73a630052557be`；codesign、Profile、Bundle ID/版本通过。旧 hybrid 数据 fresh uninstall 后安装到 iPhone 11，`08-fresh-install-lobby.png` 已确认 Boot 大厅完整显示；真实手指进入/返回、前后台和退出 App 仍列入待验收。
- 迁移注意：覆盖安装会保留旧 `Documents/uni-app-x` 数据并导致黑屏；从 hybrid/uni-app 包切换必须 fresh uninstall 后再安装独立 IPA。
- iOS 模拟器：Godot 4.8 simulator `libgodot.a` 与 `AccessKit` slice 架构不匹配，ARM64/x86_64 构建均链接失败并已记录。
- 全量：`tools/ci.sh --full` 通过，日志 `~/.warfire/smoke/godot-client-ci-full-20261215-2.log`。


## 后续清理（2026-12-16）

- 历史 `apps/native-smoke/` 已从当前仓库移除；完整目录仅保存在本机 `~/.warfire/archive/native-smoke-20261216/`，不再属于产品入口、构建链或当前验收门禁。
- `game/godot/scripts/native/godot_runtime_bridge.gd` 继续保留，因为 Battle 的远程启动配置兼容与相关测试仍使用它；该文件不改变 Godot 完整客户端的产品入口决策。
