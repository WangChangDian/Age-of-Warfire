# 烽火纪元项目工作日志历史记录

> 归档说明：以下为 2026-12-16 `docs/PROJECT_LOG.md` 原文快照，仅作追溯。2026-12-15 前涉及 uni-app x、UTS、HBuilderX、DCloud、Engine-resident 与 ProcessPhoenix 的记录已由 ADR-0013 取代，不代表当前架构、构建或验收依据。现行摘要见 `docs/PROJECT_LOG.md`，当前事实见 `docs/STATUS.md`。

---

# 烽火纪元项目工作日志

> 用途：记录所有任务、改动、验证结果、问题、方案调整和后续动作。
> 规则：方案或验收标准发生变化时，必须同步更新本日志，并同步修改受影响的蓝图/规范/ADR、P0 文档和环境文档。禁止只改代码、不改方案。

## 1. 工作规则

- 每个任务记录：日期、目标、改动文件、验证结果、问题、方案调整、提交。
- 架构或安全边界变化：先补 ADR，再实施。
- 环境/证书/签名变化：同步更新 `docs/ENVIRONMENT.md` 和 `docs/BUILD_SIGNING.md`。
- P0 验收变化：同步更新 `docs/testing/P0_NATIVE_INTEGRATION.md`。
- 未实际执行的验证必须标记“未执行/待真机”，不得写成通过。

## 2. 时间线

### 2026-12-12

| 事项 | 内容 | 结果 |
|---|---|---|
| 仓库初始化 | 将 v1.4 规范、Schema、模板提交到 Gitee | 提交 `d67dfba` |
| 环境盘点 | Godot/HBuilderX/Xcode/Android SDK/Python/数据库 | `docs/ENVIRONMENT.md` |
| Python | 默认 Python 升级到 3.13，`.venv` + `jsonschema`/`referencing` | Schema 校验通过 |
| 数据库 | PostgreSQL 16.15 `warfire_dev`，Redis DB 11 | 连接通过 |
| PostgreSQL 基线 | 由 18.7 调整为 16.15，范围 16–18 受支持主版本 | ADR-0008、蓝图更新 |
| Godot 骨架 | `game/godot` + Boot 场景 + Android/iOS 预设 | Android APK 真机通过 |
| uni-app x 骨架 | `apps/mobile` 蒸汽模式外壳 | HBuilderX 导入成功 |
| Android 原生宿主 | AAR + `GodotFragment` | 全屏/触控/返回通过 |
| iOS 导出 | Xcode 工程 + XCFramework + 设备 arm64 构建 | 通过 |

### 2026-12-13

| 事项 | 内容 | 结果 |
|---|---|---|
| iOS Profile | 新 Bundle ID `com.warfire.game`，Development Profile | 已安装并用于签名 |
| iOS 真机 | Godot iOS 导出、IPA 签名、iPhone 11 安装启动 | PID 3607，OpenGL ES 3.0 |
| Android UTS | `godot-runtime` 插件 + AAR + `GodotAppLauncher` | 已打通大厅 → Godot → 返回 |
| Android 自定义基座 | HBuilderX CLI `pack --iscustom true` | `com.warfire.mobile`，44 MB |
| Android 自动安装问题 | HyperOS 弹窗拦截 `INSTALL_FAILED_USER_RESTRICTED` | 手动 `adb install -r -d -t` 成功 |
| Android 返回问题 | Godot Activity 结束导致 App 进程重建、首页重新 `onLaunch` | 记录为后续优化 |
| iOS 退出入口 | iPhone 上没有退出按钮，只能关闭后台 | 已增加 P0 调试 EXIT 按钮并重新安装 iOS IPA |
| 公钥签名材料 | 用户授权可入库 | `docs/signing/ios/` 提交 mobileprovision、cer、CSR；p12/keystore 仍在本地 `/signing/` |
| 工作日志 | 需要记录任务与方案调整 | 新增 `docs/PROJECT_LOG.md`，AGENTS 增加第 9 条同步规则 |
| Android EXIT | 新 AAR 需重新云打包 | 自定义基座重新打包成功，`com.warfire.mobile` 内含 EXIT；真机点击日志 `Warfire exit requested` |
| iOS EXIT | 旧 IPA 无退出按钮 | 新 Boot 场景已重新导出、签名、安装到 iPhone 11 |
| iOS EXIT 无响应 | 点击按钮无反应 | 日志确认点击已触发 `Warfire exit requested`；根因是 iOS 上 `get_tree().quit()` 不终止 App。已改为 iOS 调试版 `OS.kill(OS.get_process_id())`，真机确认可退出 |
| P0-A Android Runtime Bridge | 冻结并实现 `launch/close/pause/resume/sendAppEvent/onGameEvent/offGameEvent/getRuntimeInfo`；新增 Plugin v2、GDScript 客户端、Launch Config 校验和事件队列 | UTS 接口、Android Manifest、Kotlin Bridge、GDScript 客户端和测试已落地 |
| P0-A 首轮真机崩溃 | Plugin 在 GLThread 直接修改 Window flag | `CalledFromWrongThreadException`；已改为 `mainHandler.post`，native-smoke 无崩溃 |
| P0-A 启动事件竞态 | `LAUNCHED` 早于 `onGodotSetupCompleted`，`matchId` 为空 | 首帧前重新读取 Activity Intent；native-smoke `LAUNCHED.matchId=local.p0a.smoke` |
| P0-A 生命周期证据 | 缺少可程序化触发的 pause/resume/close | custom base 与 native-smoke 各连续 5 轮 `RUNNING->PAUSED->RUNNING`；计时冻结/恢复、Home/前台 `APP_PAUSED`/`APP_RESUMED` 和 close 全部通过 |
| P0-A 事件闭环 | 进程重建可能丢失 `EXITED` | close 前同步写 SharedPreferences；应用级 runtime store 在重建后立即重放；事件顺序 `LAUNCHED -> MATCH_ENDED -> EXITED` |
| P0-A 非法配置/ticket | 旧流程可能黑屏或静默失败 | 非法 schema 与缺 ticket 分别产生 `CONFIG_INVALID` / `TICKET_MISSING`，显示“返回大厅”；最新证据 `~/.warfire/smoke/p0a-20261213-154442/` |
| P0-A 返回重建降级 | `GodotActivity` 结束仍会触发 ProcessPhoenix | 增加宿主 Activity 回跳：先同步落盘 EXITED，再 `ProcessPhoenix.triggerRebirth`；PID `18993 -> 19809`，约 0.82 秒回大厅，持久 launch count/MATCH 状态恢复 |
| P0-A 事件恢复 | 进程重建后页面 onMounted 可能不重新订阅 | 改为 App 级 `runtime/runtime_store.uts` 单例订阅，App.onExit 才 offGameEvent；页面只消费共享状态 |
| P0-A 重复性 | 缺少 10 次启动/退出和高频计数证据 | 连续 10 次启动/退出全部返回大厅；双击只启动一个 Godot；60 秒运行态 bridgeCallCount=18 |
| P0-B iOS Apple Embedded Spike | 独立 Godot App 不能证明可嵌入；`GDTViewController` 初始化顺序和 pck 命名未验证 | 新增 `apps/native-smoke/ios/` UIKit 宿主和 `docs/native/IOS_EMBED_SPIKE.md`；iPhone 11 上引擎启动、`GDTViewController` 创建并进入 OpenGL ES 3.0；触控/安全区/显隐循环/uni-app x 接入未完成 |
| HBuilderX 云打包额度 | P0-A 第二次基座重打曾被每日次数限制拒绝 | 2026-12-13 当时 `versionCode=13` 未生成；2026-12-15 已由 `bc064c3` 云打包生成并复验，但该 APK 不是当前 HEAD，当前 HEAD 仍待额度恢复后重打 |
| Android EXIT 返回 | 点击 EXIT 可结束 Godot | 已验证；正常大厅流程返回 `UniAppActivity`，进程可能重建 |
| 私有仓库证书入库 | 用户授权提交私钥 | 公钥/Profile 已入库；p12/keystore 仍本地保存，需 ADR 安全例外后再决定是否入库 |
| P0 iOS 前后台 | 切到 Safari 后返回 Warfire | PID 保持 `3654`，音频中断/恢复日志已记录，P0 I5 通过 |
| P1 内容模型 | 新增 Gather/Production/Repair Profile，及建筑防御攻击、人口加成、攻击克制字段 | Schema、模板、Validator 和内容包哈希已同步并通过 |
| P1 Simulation | 固定 20 Tick、整数位置、命令排序、实体稳定排序和 SHA-256 状态 Hash | 63 项 Headless 检查通过，含集结点、录制命令按 Tick 重放、多检查点 Hash 对拍与跨基地路径 |
| P1 第一张地图 | `map.warfire_crossroads`、1V1、三类资源、住房/兵营/箭塔、五单位、两个时代、科技和被动 | 可完成采集到主基地胜负闭环；内容包校验通过 |
| P1 AI 与界面 | 命令式 AI、等距地图、开局说明、HUD、选择/框选/移动/攻击/建造预览确认/生产/维修/小地图/战斗特效/受击提示 | AI 对 AI 在 Tick `2546` 完成胜负；当前 Battle 集成检查为 84 项 |
| P1 局部避让 | 占格阻塞时单位只会原地等待 | 增加确定性侧移避让、卡住计数和按 MovementProfile 冷却重寻路；Movement 检查增至 10 项，AI 对局 Tick 2546 正常结算 |
| P1 寻路性能阻塞 | 二叉堆缺失、每单位重建阻挡、建筑/相邻路径重复 A*，AI smoke 实测 10.85 次搜索/Tick、单次最高约 944ms | 改为二叉堆 A*、建筑多目标和相邻目标单次 A*；新增路径缓存/Navigation Revision、每 Tick 4 次预算和失败延迟重试；Pathfinding 检查 27 项；AI smoke 264 次搜索、0.103 次/Tick、p95 `0.695ms`、p99 `0.968ms`（Mac headless）；simulation_version 升级到 `0.1.1`，加入 2048 node/Tick 确定性预算（该方案已于 2026-12-14 被 AStarGrid2D 取代，勿回退） |
| P1 群体移动 | MovementProfile 声明 FormationProfile，但运行时没有目标槽位分配 | 新增 `formation.core.box`、Registry/Validator/模板和确定性槽位规划；16 项 Formation 检查通过；内容 Catalog Hash 更新并由 Flyway V7 刷新 |
| P1 单位占格 | MovementProfile 声明容量，但运行时单位可无限叠在同一格 | 新增确定性占格预约和 `cell_capacity` 门禁；第五单位在容量 4 的共享格前等待；9 项 Movement 检查通过 |
| P1 生产取消 | 生产队列只能排队，UI/协议没有取消入口 | 新增 `CANCEL_PRODUCTION` 白名单、服务端队列索引校验和全额资源返还；Battle 动作栏按队列状态显示“取消生产”；Simulation 56、Battle 29、Protocol 12 项通过 |
| P1 单机暂停 | 切到后台后 AI 仍会继续推进 | 新增暂停/继续层和 App 失焦自动暂停；后台期间单机 Tick 不推进，联机模式保持服务器权威；Battle 集成检查增至 36 项 |
| P1 AI 难度 | 单机只有一套 AI 强度 | 开局界面增加轻松/标准/强硬三档，仅调整 AI 决策间隔、目标农民数和首次进攻门槛；Battle 集成检查增至 36 项 |
| P1 AI 设置持久化 | 重开或重启后 AI 难度回到标准 | 新增 `user://settings.json` 本地设置，保存并校验 AI 难度；未知设置字段保留；5 项 User Settings 测试通过 |
| iOS AI 设置落盘 | 本地设置只在桌面验证 | 最新 `dev-settings` 包在 iPhone 11 运行 Local QA 后，设备 `Documents/settings.json` 为 `{"ai_difficulty":"easy"}`，QA 结果 `ok=true` |
| 时限结果明细 | 时限结算只显示结论，玩家不理解判据 | 结果层增加主基地数、生命比例和军事价值明细；Battle 集成检查当时增至 39 项，当前为 84 项 |
| iOS 时限真机验收 | 时限结算只有单元测试 | 新增 `WARFIRE_TIME_LIMIT_QA=1`，iPhone 11 实际触发 TIME_LIMIT；结果显示主基地 `1:1`、生命 `100%:0%`、军力 `0:0` 和胜利/回放入口，结果 `ok=true` |
| iOS 避让回归 | 局部避让改动需要确认不影响真机开始/暂停/生产链路 | `dev-avoidance` 包安装到 iPhone 11，`WARFIRE_LOCAL_QA=1` 结果为 `ok=true`，覆盖开始、轻松 AI、暂停、训练和生产取消 |
| P1 时限胜负 | 对局只有主基地摧毁结算，没有有限时裁决 | 新增 BalanceProfile Schema/Registry/Validator 与 1V1/4V4 时限；按主基地数、生命比例、军事单位价值裁决，最终可平局；23 项 Time Limit 测试和 Draw 回调通过；Content Catalog Hash 更新并由 Flyway V8 刷新 |
| iOS final 包 | 最新代码需要重新进入 iPhone 11 | local-only Debug IPA 已重新构建、签名并安装；设备锁屏，`devicectl` 启动被系统拒绝，运行时截图待解锁 |
| iOS 体验包 | 暂停、AI 难度和占格逻辑更新后需重新安装 | 最新 `dev-player-20261213-080551/Warfire.ipa` 已构建、签名并安装；再次启动仍被系统以 `Locked` 拒绝 |
| iOS 真机运行 | 最新体验包尚未取得运行时画面 | iPhone 11 解锁后最新 `dev-timelimit-20261213-081753/Warfire.ipa` 成功启动；准备层与战场层截图确认安全区、AI 难度、暂停按钮和 `03:00` 时限显示 |
| iOS 字体子集 | 新增时限/难度文案在真机上出现方框乱码 | 重新扫描可见中文并生成 411 字形 UI 字体子集；`dev-fontfix` 真机截图确认准备层和战场层文字完整显示 |
| iOS Local QA | 真机按钮链路仍依赖人工点击 | 新增 Debug-only `WARFIRE_LOCAL_QA=1` 自动 Smoke：开始、轻松 AI、暂停/继续、训练/取消生产并截图；设备结果 `ok=true` |
| iOS 中文字体缺失 | iOS 真机首版文字为空 | 改为项目内 Noto Sans SC OFL 字体子集，重新导出后真机截图文字正常 |
| iOS P1 可玩版 | 主场景切换为 `Battle.tscn` 并安装到 iPhone 11 | 最终真机截图 `~/.warfire/smoke/ios-battle-final5.png`，OpenGL ES 3.0，无脚本错误 |
| Android 模拟器触控 | 开局、按钮触控与战场点击链路 | “开始作战”“选择农民”与食物点点击成功，食物 `300` → `440`；证据 `android-started-final.png`、`android-gather-final.png` |
| P1 Xiaomi 真机触控 | 需要验证原生 smoke 上的真实按钮、采集、暂停和框选拖动 | Xiaomi 25019PNF3C 真实触控完成开始作战、选择农民、食物采集（`300 -> 330`）、暂停/继续、框选拖动释放并选中 1 个农民；默认模式单指拖动仅平移镜头，未误发移动命令；证据 `~/.warfire/smoke/p1-android-touch-20261213/`；双指缩放和小屏“更多”仍待验收 |
| P1 iPhone 自动 UI smoke | 当前 iPhone 构建需要确认准备层、暂停、操作栏和错误状态 | 2026-12-13 22:33 `WARFIRE_LOCAL_QA=1` 结果 `ok=true`、`tick=27`、无 failures；证据 `~/.warfire/smoke/p1-ios-touch-20261213/`；真实手指触控仍需人工/XCUITest |
| P1 Xiaomi 性能 QA | 上一轮 Xiaomi ADB 不可用，Android 性能未复测 | 当前 Debug APK 使用 marker 触发 `WARFIRE_AI_PERF_QA=1`：Tick 2568、264 次搜索、0.1016 次搜索/Tick；p95 3.2–3.4ms、p99 6.7–8.2ms、max 61.5–71.2ms；最大 Tick 1581 的路径搜索约 29.6ms；p95/p99/max 红线通过，`ok=true` |
| 移动端按钮输入 | Button 未响应 ADB 触控 | 显式启用 `emulate_mouse_from_touch=true`，Control/Button 触控恢复 |
| 建造交互 | 单点即建造，缺少预览确认 | 改为足迹预览 + 合法性着色 + “确认建造”二次确认 |
| 首次体验入口 | 启动即计时且 AI 立即推进 | 增加规则说明和“开始作战”按钮；准备期间 Tick 与 AI 暂停 |
| 战场可读性 | 单位与建筑只有颜色/轮廓区分 | 增加职业短标签、建筑名称、主基地旗帜、箭塔射孔和战斗射线 |
| iOS 权限描述警告 | Camera/Microphone/Photo Library 为空 | 写入非权限用途说明并修正 iOS Photo Library 键名；最终导出三项警告均消失 |
| P2 协议基线 | 无版本化网络消息格式 | 新增 `WFP1` 帧头、协议版本、长度上限、消息/命令白名单、`MATCH_READY` 和 12 项 Protocol 测试 |
| P2 权威服务器 | 只有本地 Simulation | 新增独立 Headless ENet Server；客户端命令只按连接绑定玩家执行，伪造敌方单位命令被拒绝 |
| P2 授权快照 | 尚无可发客户端状态视图 | 新增视野过滤快照，隐藏视野外敌方主基地和敌方资源/科技状态 |
| P2 重连 | 无断线恢复链路 | 90 秒席位保留；重连使用新 Join Ticket 并发送全量 `RESYNC_RESPONSE`，ENet Smoke 14 项通过 |
| Spring Boot 骨架 | 后端工程缺失 | 使用官方 Initializr 创建 Spring Boot 4.2.0 / Java 17 / Maven Wrapper 工程，`./mvnw test` 通过 |
| 数据库基线 | 蓝图 DDL 未落地 | 新增 Flyway V1，创建 9 张控制面业务表和 v1.4 内容哈希字段，`warfire_dev` 迁移版本 `1|true` |
| 后端连通性 | 无法验证 PostgreSQL/Redis/Actuator | `/actuator/health` 总体 UP，PostgreSQL UP、Redis UP；一键脚本 `tools/run_backend_dev_smoke.sh` |
| 控制面业务闭环 | 后端只有骨架和健康检查 | 增加游客登录、Redis 短期访问令牌、Bearer 鉴权、个人资料读取/修改和 OpenAPI 契约 |
| 后端 API 真环境验证 | 仅有单元测试 | `warfire_dev` 上完成游客创建、未授权 401、Bearer 资料读取和昵称修改，Smoke 通过 |
| Join Ticket | P2 仍使用开发静态 Token | Spring Boot 生成 HMAC-SHA256 短时票据；Godot 验证 Match/Player/Team/Role/Content/Nonce/exp |
| 票据互操作 | Java 与 Godot 各自实现可能漂移 | Python 生成固定向量，Java 断言同一票据、Godot 验证同一票据；篡改、过期、跨 Match 和重放均被拒绝 |
| 重连换票 | 重连可能复用旧 Token | Network Smoke 为首次连接和重连分别生成不同 nonce 的票据，14 项客户端检查通过 |
| Room 控制面 | 只有鉴权/资料，无房间生命周期 | 新增 Room 创建/列表/详情/加入/离开/准备/开始、自动分队/席位、房主转移、事务锁和两人开局 |
| Room 自动开局 | Join Ticket 与房间流程脱节 | 开局创建 `game_match`/`game_match_player`，锁定地图三哈希、Catalog Hash、Seed、版本和 Tick Rate；每名玩家独立换票 |
| 地图三哈希 | 地图记录可能手填/伪造哈希 | 新增 `tools/compute_map_hashes.py` 与封闭字段 Hash Contract；逻辑/表现/根哈希可复现，4 项分离与 fail-closed 测试通过 |
| 地图 Catalog 门禁 | 旧 Catalog 地图仍可能开局 | Flyway V4 绑定 `game_map.content_catalog_hash`；创建/开局时与部署 Catalog 不一致即拒绝 |
| Trusted Roster | Server 硬编码所有票据为 Player 1/Team 1 | Match JSON 载入 Human/AI Roster，Ticket Player UUID 映射 Simulation Player/Team；当前双客户端各 19 项检查通过 |
| 开局 Ready 门控 | 客户端还在加载时服务器已推进 | 新增 `MATCH_READY`；全部 Human 已认证并 Ready 后才推进 Tick 0 |
| Snapshot Applier | Battle 只能读本地 Simulation | 新增权威 View → `WarfireWorldState` 重建；Snapshot/Applier 17 项通过，含观战完整视图、Catalog 篡改拒绝 |
| Battle Remote | 手机 UI 未接 Headless Server | `Battle.tscn` 自动检测联机会话配置，使用 Snapshot 驱动、远端命令 ACK；无配置时保持本地 AI 模式 |
| Battle Remote QA | 只验证裸网络客户端 | 真实 BattleController 双人 Smoke 收到快照并成功提交采集命令，对手越权命令被拒绝 |
| 完整控制面链路 | API 票据与 Headless 仅分别测试 | 真实 PostgreSQL/Redis 上由 Spring Boot 签发票据，Headless 双客户端完成认证、Ready、Tick、命令授权与关机 |
| ENet Linux Bind | Linux 容器默认只监听 UDP6 通配地址 | 新增 `WARFIRE_SERVER_BIND_IP`，默认 `0.0.0.0`；IPv4 Smoke 与显式 IPv6 Smoke 均通过 |
| iOS Remote 真机尝试 | 未能直接接入 Mac LAN | iPhone 正确弹出 iOS 本地网络权限；因 Mac 锁屏无法代点“允许”。公网 Headless 临时部署也因云安全组阻断 UDP，未声明真机远程通过；桌面 Battle Remote QA 已通过 |
| 最终 iOS 本地包 | 权限提示会跨重装覆盖本地模式 | 使用 `WARFIRE_IOS_LOCAL_ONLY=1` 构建无本地网络描述的最终 local-only IPA，并已安装到 iPhone；设备重启后当前锁屏，需用户解锁启动 |
| 后端测试 | Room 与 Full Chain 未覆盖 | Maven 10 项通过；真实 Flyway 已到 V8；OpenAPI 更新到 0.5.0 |
| Game Server Agent | 开局仍依赖手工启动游戏服务器 | 新增私有 Agent：Token 鉴权、Match 白名单、端口池、隔离配置/日志、Godot 进程启动、状态查询与优雅停止 |
| Agent 接入控制面 | Backend 只返回静态 server 地址 | Room Start 经 Agent 分配并启动 Headless；V5 持久化 `server_host/server_port`，换票复用原 Match Endpoint |
| Agent 真环境 Smoke | 仅模拟进程测试 | 真实链路 Backend → Agent → Godot Headless → 两客户端完成票据、Ready、Tick、命令授权；Agent cleanup 无残留进程 |
| P3 4V4 地图 | 只有 1V1 地图和双出生点 | 新增 64×64 `map.warfire_grand_frontier`，8 出生点、40 资源节点、旋转对称阻挡和路径连通测试 |
| P3 4V4 Headless | 最多双 Human Smoke | 8 客户端各自认证、Ready、快照和己方命令 ACK；越权命令拒绝，24 项地图检查通过 |
| P3 控制面 4V4 | Room 只能验证 1V1 | `slotsPerTeam=4`、8 游客、4/4 分队、Agent 启动 8-Human Server、8 张 API 票据全链路通过 |
| P3 结算回调 | Server 只广播 MATCH_END，控制面无结果落库 | 新增内部 Match Result API；winner/defeated、结果表、Match ENDED、Room CLOSED、Token 校验和幂等测试通过 |
| P3 Battle 4V4 | Battle Remote 只验证 1V1 | 真实 Battle.tscn + 7 Headless 席位通过 8 人视野快照、Ready 和采集命令 QA |
| P4 回放基础设施 | ReplayRecorder 只有自动测试，没有可操作播放 | 新增 `WarfireReplayPlayback` 和 `Replay.tscn`，支持播放/暂停、Seek、1/2/4 倍速和 Checkpoint Hash 对拍；8 项测试和场景 Smoke 通过 |
| P4 回放目录 | Match End 只回传 winner/tick | Server 回传 replay format/hash/size/duration；Backend 写入 `replay_asset` 并设置 `game_match.replay_status=READY`，本地开发标识 `SERVER_LOCAL` |
| P4 回放目录 API | 客户端无法查询已登记回放 | 新增参与者鉴权的 Replay Metadata API；不泄露 SERVER_LOCAL 路径，OSS 下载授权留作下一门禁 |
| P4 观战延迟流 | 协议已预留 `SPECTATOR`，但 Server 拒绝观战、无延迟队列 | 增加只读观战认证、双方完整延迟快照、`SPECTATOR_READ_ONLY` 门禁、Room 观战票据 API；直接 Smoke 与真实 Backend→Agent 链路均通过，默认延迟 60 秒 |
| P1 移动端安全区 | Battle/Replay HUD 使用固定边距，刘海和底部手势区可能覆盖资源栏/操作按钮 | 新增统一 `WarfireSafeArea` 换算，Battle 与 Replay 在移动端按 display safe area 调整顶栏、底栏、选择面板和小地图；9 项安全区测试通过 |
| iOS 安全区包 | 需要确认新 HUD 能进入真机 | local-only Debug IPA 构建、签名、安装成功；iPhone 11 当前锁屏，启动被系统拒绝，运行时安全区截图待解锁后验收 |
| P1 结局信息 | 战败时仍显示“所有敌方主基地已被摧毁”，首局结束时回放按钮可能仍禁用 | 结局层按胜负切换原因并显示作战时长；本地回放写入后立即解禁按钮；Battle 集成检查增至 22 项 |
| P1 联机 HUD | 人口栏固定读取 Player 1，非房主玩家会看到错误人口 | 人口改为读取 `local_player_id`；新增身份切换回归检查，Battle 集成检查增至 23 项 |
| 联机开局文案 | Grand Frontier 4V4 仍显示“1V1” | 开局副标题按地图显示 1V1/4V4，联机说明改为“所有玩家”；Battle 集成检查增至 25 项 |
| P1 移动操作可达性 | 上下文按钮在窄屏或建筑操作较多时可能超出可视区域 | 底部操作栏改为横向滚动容器并保留滚动位置；新增窄视口溢出、翻页与手势隔离测试，溢出时显示“更多 ›”；Battle 集成检查后续增至 84 项 |
| P1 编队与命令反馈 | 没有快捷编队，命令下发后缺少清晰的世界目标反馈 | 新增 1–4 编队保存/召回/阵亡清理、移动/攻击/采集/建造/维修/集结点目标标记、兵种角色成本标签、选择上限提示和稳定去重；Battle 集成检查增至 84 项 |
| P1 字体子集可复现 | 字体脚本每次动态下载，无法称为确定性构建 | 固定 Noto Sans SC 上游 `v41`/`skey`，新增 `FONT_MANIFEST.json` 固化字符集和 TTF SHA-256；增加离线 `--check`，未改字符集时上游字节漂移会失败；当前 452 字形、108440 字节 |
| P1 编队刷新性能 | 编队按钮在运行刷新中每 Tick 重算并重设文本 | 改为选择/编队/死亡/快照事件驱动，并增加编队状态签名去重，避免无变化 UI 重排 |
| P1 iOS 编队文案验收 | 新状态文案缺少真机截图，且真机 QA 路径曾把实体 ID 当实体对象 | 修复 QA 路径后，iPhone 11 上 `WARFIRE_LOCAL_QA=1` 以 16 项检查和 11 张本地 QA 截图通过；结果与图片位于 `~/.warfire/smoke/ios-reconnect-122430/`；最新 Time Limit QA 与结算退出按钮也通过 |
| P1 Android 返回键 | 工程默认 Back 可能直接退出游戏；命令模式与暂停没有统一返回语义 | 设置 `quit_on_go_back=false`，返回键先取消 BUILD/ATTACK_MOVE/REPAIR/RALLY/框选，再进入暂停；暂停层增加退出按钮。Battle 集成当前为 84 项，Android 14 模拟器实测首下返回打开暂停且 PID 保持 `2139` |
| P1 结算与集结点可达性 | 对局结束后结果层无法退出；集结点设置后不可见 | 结果层新增“退出游戏”并扩大面板；选中生产建筑持续绘制集结点小旗和连线；Battle 集成当前为 84 项；iPhone 11 Time Limit QA 截图确认三个按钮完整显示 |
| P4 回放 UI 真机验收 | 回放播放/倍速/Seek 只有 Headless 和桌面验证 | Local QA 以固定 Seed 生成 120 Tick 干净回放夹具；iPhone 11 `WARFIRE_REPLAY_QA=1` 实际播放、切 4× 并 Seek 到 Tick 60，结果 `ok=true`；证据 `~/.warfire/smoke/ios-reconnect-122430/` |
| P1 建造失败诊断 | 建造失败只显示笼统“无法放置”，玩家无法判断原因 | 新增越界、静态阻挡、占用、未解锁、主基地不可建细分诊断；服务端拒绝保留同一原因。Battle 集成当前为 84 项；iPhone 11 非法建造截图确认中文文案完整 |
| P1 研究失败诊断 | 研究/升时代在资源不足、建筑不匹配或已有研究时静默返回 | 新增建筑未完成、研究进行中、升级顺序、建筑类型、前置科技、已完成、时代不匹配和资源不足细分拒绝；研究期间按钮禁用。Battle 集成增至 84 项；iPhone 11 研究失败截图确认文案完整 |
| P1 集结点权威校验 | 可给住房、箭塔或未完工建筑设置集结点 | `SET_RALLY_POINT` 现在校验己方、建筑完成状态与 `rally_point_allowed`，不支持时返回细分拒绝且不修改状态；Simulation 增至 62 项，iPhone 11 未完工集结点截图通过 |
| P1 建造拒绝语义 | `_apply_build` 在 worker 为空时错误记录 `UNKNOWN_BUILDING` | 拆分为 `WORKER_REQUIRED` 与 `UNKNOWN_BUILDING`，新增直接应用级回归；Simulation 增至 63 项 |
| CI 质量门禁 | 仓库没有自动化门禁，核心/字体/内容测试依赖手工执行 | 新增 `tools/ci.sh` 快速/全量本地手动门禁，并保留 GitHub workflow 作为可选备份；内容包构建后漂移会使本地门禁失败，负向探针已验证。快速与 `--full` 均通过，完整日志 `~/.warfire/smoke/warfire-ci-full-122259.log`。远端为 Gitee，GitHub Actions 未在远端执行，Gitee Go 未配置 |
| P2/P3 命令结果闭环 | 应用期拒绝只写入世界事件，Remote 玩家拿不到最终失败原因 | Simulation 拒绝事件附加命令 sequence；Server 映射 `command_id` 后仅向所属玩家发送 `GAME_EVENT`；Battle Client/UI 与 Roster Smoke 已接入，双人和 4V4 每客户端增至 19 项检查 |
| P2 事件重连与观战隔离 | 应用期事件映射绑定旧 peer，重连后可能丢失；观战隔离缺少反向断言 | 提交 `0aa13c2`。转发改用玩家当前 `player_to_peer`；新增 7 项确定性路由测试覆盖重连 peer 与观战不接收；真实重连 Smoke 14 项、观战 Smoke 增至 21 项且确认无私有拒绝事件 |
| 2026-12-13 门禁策略决定 | 远端 Gitee Go、GitHub Actions 暂不接入当前阻断链路 | 提交 `0aa13c2`。**决定：暂不配置 Gitee Go，使用本地手动 `tools/ci.sh` / `tools/ci.sh --full` 作为当前正式质量门禁。** GitHub workflows 仅保留为未来镜像备份，不作为当前质量结论；启用时再对齐 PostgreSQL 16.15 / Redis 6.0.20 |
| 2026-12-13 CI/GAME_EVENT 收口 | 修复 workflow 后端路径、内容包漂移门禁，并补齐应用期命令拒绝网络闭环 | 提交 `d3ce560`。PR quick job 使用 backend/spring-app 工作目录；新增 Release full workflow；内容漂移负向测试通过；双人/4V4/Backend 每客户端 19 项、观战 21 项、Battle 84 项通过；完整日志 `~/.warfire/smoke/warfire-ci-full-122259.log`；最终 iPhone 包 `game/godot/build/ios/dev-reconnect-20261213-122330/Warfire.ipa` 的 Local/Replay/Time Limit QA 均为 `ok=true`，证据 `~/.warfire/smoke/ios-reconnect-122430/`。GitHub Actions/Gitee Go 仍未远端执行 |
| 2026-12-13 质量收口 Sprint | 无值守质量收口：修复建造/研究/集结点拒绝语义，补协议 reason 表与 CI，复跑 P1–P4 | 提交 `4130267`。`tools/ci.sh` 快速与 `--full` 均通过；完整日志 `~/.warfire/smoke/warfire-ci-full-103807.log`。最终 iPhone 包 `game/godot/build/ios/dev-quality-20261213-103418/Warfire.ipa` 的 Local/Replay/Time Limit QA 均为 `ok=true`，证据 `~/.warfire/smoke/ios-quality-103500/`。GitHub Actions 仅本地 YAML/脚本校验，远端 Gitee 未运行，Gitee Go 未配置 |
| 2026-12-14 双指缩放偏移/最小缩放过小 | 缩放时地图不跟手，最大缩放附近漂移；最小缩放 0.45 导致四周大面积黑边；镜头边界限制使四角无法拖到中心 | 保留双指中点锚定公式，缩放后仅按地图 AABB 限制镜头中心；最小缩放覆盖视口，安全区只约束 HUD；最大缩放提高到 2.4；新增 39 项 Input Gesture 回归（含最小/最大缩放锚定、四角中心化/角落 pinch）；`WARFIRE_ZOOM_QA` 在 Android/iOS 两端 `ok=true`，四角截图和结果 JSON 已保存到 `~/.warfire/smoke/p1-zoom-20261214/`；真实双指手势仍需人工/XCUITest |
| 2026-12-14 动态镜头取景 | 地图缩到最小时镜头停在角落，黑区占据大部分屏幕；底部操作栏会压住地图；动态边界在 pinch 中会把锚点拉走 | 新增底部 HUD clearance，最小缩放按 HUD 可玩区域 fit 整张地图；非手势态的镜头中心限制随缩放从取景框中心放开到地图 AABB 四角；active pinch 期间不做 camera clamp，双指中点下的世界点优先保持不动；Input Gesture 增至 62 项，覆盖最小缩放取景、边界锚点、微/小/中/大/巨型地图矩阵、小地图视野框几何、单指惯性、最大缩放四角与 AABB 角不可见约束；当前 Android/iOS QA 已复核 |
| 2026-12-14 P1-A2 AI 侦察配置 | AI 难度参数散落在 BattleController，AI 只有静态出生点回退，没有最后已知敌方位置 | 新增 `AIProfile` Schema/模板/Registry/Validator 与 easy/normal/hard 内容；AI 记录最后观察的敌方建筑位置并优先侦察该位置，无记忆时才用静态出生点；战斗集成 86 项通过 |
| 2026-12-14 Android 导出重复字体 | `all_resources` 扫描到 `game/godot/android/build` Gradle 临时资产，APK 出现重复字体 ZIP 条目并签名失败 | 三个导出预设的 `exclude_filter` 增加 `android/build/**`；清理临时缓存后 Android Debug APK 导出、签名和 QA 通过；源码/内容包未改变 |
| 2026-12-14 P1-A1/A2 单机权威迷雾 | 客户端只有显示层黑幕时，AI/hit-test/命令仍可读取全图；A2 还缺少 AI 最后已知位置与双端真机证据 | 新增 `VisibilityService`/`TeamObservation`，按 team 共享当前/已探索状态；主视图、小地图、hit-test、命令校验、AI 和网络快照只读观察；新增 AIProfile、AI 最后已知建筑位置和优先侦察；`TARGET_NOT_VISIBLE` 与已探索记忆生效；Visibility 25 项、Battle 90 项通过；Android/iOS `WARFIRE_VISIBILITY_QA=1` 均 `ok=true`（scout_id 20/19），未知/当前可见/已探索截图已归档；AI 对局 crossroads Tick 3600、grand frontier Tick 3915；真实手指迷雾矩阵仍待人工/XCUITest |
| 2026-12-14 P1-B0 科技树去悬空/去硬编码 | `civ.warfire` 引用不存在的 `technology_tree.core.warfire`；BattleController/SimpleAI 写死 age/tech；时代升级缺少权威建筑/科技前置 | 新增 ADR-0010、`TechnologyTreeDefinition` Schema/模板/内容树/Registry；Validator 检查单根、重复/未知引用、科技时代匹配、前置一致、不可达和有环；Simulation 校验树外科技与升时代科技/建筑前置；UI/AI 研究项、时代名称/成本、解锁和兵种选择改读 Definition/Registry；Simulation 65、Battle 90、Technology Tree 22、AI smoke 双地图 0 deferred；`simulation_version=0.1.3`、content root `sha256:b3e91403749d2f898244dcdb566491dd797684ea480f27abef3b5ea5cc50fa9a`；0.1.3 双端真机 UI 复测仍待执行；本轮工作区未提交，正式 `tools/ci.sh` 的内容漂移检查和提后复跑仍待执行 |
| 2026-12-14 P1-B1 四时代内容/策略骨架 | 四时代只有 Age 1/2 数据，科技树没有 3/4 节点，建造菜单和 AI 军事生产仍有建筑白名单 | 新增 `docs/gameplay/AGE_PROGRESSION_SPEC.md`；增加 `age.3`/`age.4`、drill/heavy_armor/siege_engineering、重装骑兵、攻城槌、马厩、攻城工坊及生产/攻击/移动 Profile；树补齐 age3/age4 节点和前置；建造菜单改为 Age 解锁列表生成；AI 军事建筑/生产改为读取 Age 解锁和 ProductionProfile，AIProfile 新增经济单位、人口建筑、资源优先级和军事队列上限；四时代原型时限调整为 1v1 12000 Tick、4v4 18000 Tick；字体子集重建为 469 chars/113040 bytes；内容包 60 文件、content version `0.2.0`、root `sha256:0ba3248b5f54ce7976cf0eb8bec89c1d98b31a829e1e77156cdb1c6698bcc8fe`；按负责人要求本轮暂不执行测试，测试统一延后到契约与策略完成之后 |
| 2026-12-14 P1-C 战斗/交互契约 | 选择信息、目标面板、攻击移动、小屏动作栏和命令反馈缺少独立冻结边界 | 新增 `docs/gameplay/COMBAT_UX_SPEC.md`，明确单选/多选、当前可见/已探索/未知目标、攻击/攻击移动、权威事件表现、小屏滚动“更多”、编队反馈和 P1-C 验收清单；按负责人要求本轮不执行测试 |
| 2026-12-14 P1-C 选择/目标信息实现 | 选择面板只有摘要，单位生命/角色/属性/命令和可见目标信息不足；已探索建筑仍显示实时 HP/队列 | 扩展底部选择面板为摘要 + `CombatDetail` 两行；单位显示生命、角色、攻击、护甲、视野、命令、可见目标和记忆目标；建筑/资源仅在当前可见时显示实时值；目标详情统一读 `TeamObservation`；面板高度同步安全区；按要求未执行测试，字体 `--check` 延后 |
| 2026-12-14 P1-D 验收契约 | 四时代闭环、性能、双端证据和回放的通过条件容易在测试时临时变化 | 新增 `docs/testing/P1_D_ACCEPTANCE.md`，冻结固定输入、四时代闭环、寻路/Tick/客户端性能、双端证据、回放 Hash 和失败判定；当前仅冻结契约，未执行测试 |
| 2026-12-14 P0-B iOS 宿主语义 | Android Activity 式 close 不能直接套用到 Godot 4.8 Apple Embedded；PoC 已验证 Engine-resident 可行但语义未获批准 | 项目负责人批准 ADR-0011：比赛内 `close` 只 dismiss 游戏视图并发送 EXITED，引擎常驻；大厅“退出游戏”必须 Android/iOS 真正结束 App，iOS 仅允许该明确按钮或 Debug QA 使用 `OS.kill`，Release 受限则停止报告；Contract v1 iOS 附录同步；`app-ios/index.uts` 在 spike 完成前继续 `BRIDGE_UNAVAILABLE`；未执行测试 |
| 2026-12-14 P1 反馈修复批次 | Time Limit 测试仍期望旧 6000；后端默认仍为 0.1.2；选择/目标详情仍读 canonical world；AI 资源选择读取全图实时剩余；缺少合成地图尺寸测试；迷雾逐格绘制；新文件版本规则不清 | Time Limit 改为读取 1v1 `12000`/4v4 `18000`；后端 application/application-test/RoomService/测试 fixture 统一 `0.1.3`；BattleController 目标/选择改用 `TeamObservation.get_view_entity`；AI 资源只从可见观察实体选择；Visibility 增至 61 项并覆盖 16/24/32/48/64/96 合成地图；Battlefield/Minimap 迷雾改为横向 run 批量绘制；新文件 content_version 统一 `0.2.0` 并补单文件版本规则；当前 Godot 快速集、Maven 10 项、Schema/内容/字体检查通过；正式 `tools/ci.sh` 待提交后复跑 |
| 2026-12-14 P0-B iOS 最小宿主实现 | 仅有独立 UIKit smoke，无法证明 uni-app x 宿主可显隐返回；比赛内退出和 iOS 大厅真正退出语义未分开 | 新增 `Package.swift`、`hybrid.swift`、`Embedding` ObjC 桥、iOS UTS API/`UTSiOSHookProxy`、文件事件/控制通道和 `exitApp`；比赛内 `closeGodot` 只 dismiss 并返回大厅，大厅按钮才结束进程；Android UTS 同步增加 `exitApp`；GDScript 增加 iOS 文件桥 fallback；Android UTS 编译通过、Swift/ObjC 语法检查通过、`tools/ci.sh` 快速门禁通过；HBuilderX iOS 编译被本机缺少 `swift-parser-cli` 阻塞，未真机验证 |
| 2026-12-14 P1-A0 可见性契约 | 单机迷雾、网络快照、AI、hit-test 和命令授权缺少统一边界 | 新增 `docs/gameplay/VISIBILITY_SPEC.md` 与 ADR-0009；固定 TeamObservation 只读边界、距离视野 MVP、已探索记忆、AI/命令校验、CI 分层、合成地图尺寸和 iOS spike；本轮尚未实现运行时迷雾 |
| 2026-12-14 开发优先级调整 | 联网对战与 P1 单机内容同时推进，责任边界不清 | **决定：单机基础玩法优先，联网对战整体后置。** 当前主线为 P1-A 战争迷雾、P1-B 四时代与内容骨架、P1-C 战斗/交互、P1-D 平衡/性能；现有网络代码与 Smoke 只保留防退化，不新增网络功能。已建立 `docs/gameplay/VISIBILITY_SPEC.md`、ADR-0009 和 P1-A0 验收契约 |
| 2026-12-14 小地图白框左边框缺失 | 主相机向左移动并放大后，裁剪后的视野多边形没有闭合，左侧白框消失 | 小地图将 `Geometry2D.intersect_polygons` 结果显式闭合；新增 `WARFIRE_ZOOM_QA` 左移截图，当前 Android QA `ok=true` |
| 2026-12-14 双指缩放回弹 | 第一次 pinch 放大后，第二次 pinch 会沿用上一轮 pinch 距离，首次拖动把缩放拉回旧值 | 每次第二指按下/新手势开始重新 seed `pinch_distance`/`pinch_midpoint`，改用类型化字段，移除 `set_meta/get_meta`；新增 18 项 Input Gesture 回归；选中部队增加目标环/连线与交战目标生命显示 |
| 2026-12-14 正式 UTS 基座重打 | `com.warfire.mobile` 仍是旧 AAR，用户在 Android 复测仍得到 PPT 级卡顿 | 使用 HBuilderX CLI 云打包（Android 云端证书、`iscustom=true`）成功并安装；`com.warfire.mobile` 内 `WARFIRE_RENDER_QA=1` 实测 120 FPS、19.88 Tick/s、`simulation_version=0.1.2`、`ok=true`。确认旧基座卡顿来自旧 AAR，不是新构建回归；云端证书仅用于开发调试基座 |
| 2026-12-14 用户真机确认 | 之前手机卡顿如 PPT，无法正常游玩 | 用户确认 Xiaomi 25019PNF3C 上 0.1.2 构建“不卡了、很顺滑”；随后按用户反馈修复拖动误发移动与地图外点击，并保留 120 FPS/20 Tick 证据 |
| 2026-12-14 P0 生命周期收口 | 启动无超时看门狗；事件轮询固定 5 秒；页面内容 Catalog Hash 硬编码，内容更新后可能直接启动失败 | 桥接增加 10 秒 `LAUNCH_TIMEOUT` 与 3 秒 `CLOSE_TIMEOUT`；启动/关闭阶段 250ms 快速轮询、稳态 5 秒；新增 `check_runtime_content_hash.py` 并做负向测试；HBuilderX CLI 的 Android/iOS UTS 模块本地编译均通过；`com.warfire.mobile` 基座重打仍待云打包额度/证书密码 |
| 2026-12-14 iPhone 11 当前构建 | 0.1.2 只有 Android 真机数据，iPhone 仍引用旧 0.1.1 数据 | `WARFIRE_RENDER_QA=1` 五次 1 秒采样 FPS 59/60/60/60/60、最低 59、平均 59.8；Tick Rate 19.96/s、Tick 160、实体 19、`ok=true`；真实手指触控矩阵仍待人工/XCUITest |
| 2026-12-14 手机拖动误发移动 | 单指拖动地图后抬手被识别为点击，已选部队朝手指释放点移动；地图外黑色区域仍会提交 MOVE 并显示“命令失败” | 单指拖动阈值 12→24px，按下到释放距离/过程最大距离超阈值均按拖动处理；触摸期间屏蔽模拟鼠标重复事件；点击黑色区域在地图逻辑范围外时直接提示“请在地图内选择”且不下发 MOVE/BUILD/ATTACK_MOVE/RALLY；服务端仍以 `INVALID_TARGET_CELL` 兜底；新增 16 项 Input Gesture 回归 |
| 2026-12-14 可玩性/渲染阻塞 | 手机实测 3–4 FPS、Tick 仅 10/s；2048 node/Tick 在 64×64 上让长路径永久 `DEFERRED`，1v1 AI 3000 Tick 未结束、18,940 deferred | 提交 `c0900e4`。寻路改为 `AStarGrid2D`（C++）+ 32 请求/64 目标搜索确定预算；静态地形一次性渲染到 `ImageTexture`，地图绘制 125ms→0.01ms；Xiaomi 实测 120 FPS、20 Tick/s、0 deferred；新增 64×64 长路径/长移动/Combat Targeting 回归；`simulation_version=0.1.2`，旧回放不兼容；证据 `~/.warfire/smoke/p1-playability-20261214/` |
| 2026-12-15 P0-B iOS UTS/生命周期闭环 | HBuilderX 缺 `swift-parser-cli`；本地 `Package.swift` 不被 UTS 主工程消费；事件文件未读；关闭未停 Tick/音频/网络；再次进入可能复用旧局；后端 Smoke 因 V8 Catalog 旧哈希返回 409 | 用 DCloud 官方插件包补齐并校验 `swift-parser-cli`；改为 ObjC 桥 `XCFramework` + HBuilderX `Frameworks/`，新增 `tools/build_ios_godot_runtime.sh`、`tools/compile_ios_uts.sh` 日志门禁；主场景改 Boot，增加双向 command/control/event JSONL，并按 uni-app x 基座 executable `UniAppX` 从当前 Godot 源码重新导出并物化 `UniAppX.pck`；`GDTAppDelegate.addService`、首帧后 `LAUNCHED`、Launch/Close timeout、暂停 Tick 冻结/静音、停止网络/Tick、回 Boot、不同 Launch Config 重进局、引擎失败不阻断大厅、exitApp 仅 IDLE；iOS 云打包输入改为预链接 device-arm64 动态 ObjC framework，避开静态 `libgodot.a` 体积和云端 Swift 模块版本问题；新增 `tools/test_ios_runtime_file_bridge.py` 并纳入快速门禁；新增 V9 Flyway 刷新两地图 Catalog 到 `sha256:0ba3...`；HBuilderX iOS UTS 编译通过，`tools/ci.sh --full`（含 Maven、网络/4V4/观战、Backend 全链路和 Android/iOS UTS 日志门禁）通过，日志 `~/.warfire/smoke/p0b-ci-full-final-20261215-012126.log`；正式 iOS 基座/真机生命周期与 Release 退出仍未验证 |
| 2026-12-15 iOS hybrid Debug QA 启动/首帧修复 | 首次真机启动崩溃 `-[GDTAppDelegateService setWindow:]`；修复后又出现 `-[UniAppX.AppDelegate window]` 首帧崩溃；旧 `Documents/uni-app-x` 缓存导致覆盖安装黑屏；DCloud 免费云打包额度耗尽 | 提交 `acaf178`（窗口服务子类）、`a2fbbd6`（scene-based AppDelegate `window` 兼容 shim、0.5s 引擎初始化、Debug QA 自动进入、关闭 uni 统计）；fresh install 后大厅正常显示，`WARFIRE_IOS_QA_AUTO_ENTER ACCEPTED`、OpenGL ES 3.0、`LAUNCHED`（`ios.qa.20261215`），`WARFIRE_RENDER_QA` `ok=true`（FPS 60、Tick 19.99/s、`simulation_version=0.1.3`、entities=19）；证据 `~/.warfire/smoke/p0b-ios-final-d1bcd93/`；最终工作区 IPA SHA-256 `849118fcc06622c16eabf08bfb90df116966e378849904b778e00f03e9a50fdd`；该包为最近云基座 + 本机框架/PCK 重签，不是纯云包，云额度恢复后需补归档 |
| 2026-12-15 Android P0-B 云基座自动化验收 | 需要确认 0.2.0 内容下大厅/进入游戏/Back/Home/退出/重进/退出 App | 用 `bc064c3` 云打包 APK（SHA-256 `58182da6...`，versionCode 13）复验：`LAUNCHED`、真实 adb 触控、Back 暂停冻结/恢复、Home 62 秒暂停/恢复 PID 14071 保持、4 次重进到 `launch #5`、大厅退出 App 进程结束；`WARFIRE_VISIBILITY_QA` 与 `WARFIRE_RENDER_QA` `ok=true`（119–121 FPS、19.90 Tick/s、0.1.3）；比赛内退出按 ADR-0011 走 ProcessPhoenix，PID 14071→24494，引擎非常驻；该 APK 不是当前 HEAD；证据 `~/.warfire/smoke/p0b-android-current-20261215/` |
| 2026-12-15 P1-D 四时代探测与首版资源预算阻塞 | 标准 1V1 AI 未到 `age.4`；需要判断是 AI 节奏、时限还是内容成本 | AI smoke 改用内容包 `AIProfile` 并记录 age/tech/building/unit：crossroads Tick `2588` 双方 `age.2`，grand frontier Tick `2429` 玩家 2 `age.3`/玩家 1 升级 `age.3`；仅调整 AI 优先级的试验可达双方 `age.3`，但食物/黄金耗尽后无法 `age.4`；旧口径资源审计显示双方到 `age.4` 缺食物 200、缺黄金 280，研究/升级仅约 4000 Tick；按任务要求停止并提交 `docs/adr/0012-four-age-economy-budget.md` 提议，不改地图/不降阈值；证据 `~/.warfire/smoke/p1d-age-probe-20261215.log`、`p1d-economy-audit-20261215.txt` |
| 2026-12-15 P0-B 文档/证据纠偏与 CLOSE_TIMEOUT 安全重试 | 文档曾把 iOS hybrid Debug QA 误写为正式基座；QA hooks 缺少原生 Profile 门禁；`CLOSE_TIMEOUT` 只有冻结没有重试入口；Android APK 来源和 iOS 警告未写清 | 文档区分“进入游戏/返回大厅”、Android/iOS 验收状态与纯云/混合包；新增 Profile `get-task-allow` 判定（缺失/分发签名 fail-closed）并验证下载 Profile 与仓库文件 SHA-256 一致；新增 iOS 原生“重试返回大厅”overlay，超时仅冻结并重新发送 `PAUSE_MATCH`/`STOP_MATCH`，不强制返回；文件桥测试覆盖首次 STOP 无 ACK 后安全重试；记录 DCloudUTSConfig 重复类警告、signal 9 是 QA 主动 `OS.kill`、`class_addMethod(window)` 兼容 shim 风险；`tools/ci.sh --full` 通过，日志 `~/.warfire/smoke/p0b-close-retry-ci-full-20261215-2.log`；证据 `~/.warfire/smoke/p0b-close-retry-filebridge-20261215.log`、`~/.warfire/smoke/p0b-qa-profile-check-20261215.log`、`~/.warfire/smoke/p0b-close-retry-uts-compile-20261215.log` |
| 2026-12-15 ADR-0012 预算修订（待批准） | 旧 +200 食物/+280 黄金只覆盖最低科技路线，未覆盖标准 AI 的房子、部队和 age.4 新建筑/单位 | 新增 `tools/check_p1d_age_budget.py` + `tools/fixtures/p1d_age_budget_scenario.json`，按 2 房 + 6 剑士 + 1 重骑 + 1 攻城槌 + 18% margin 复算：每玩家食物 2330/木材 1470/黄金 1040，建议地图总量 4900/3000/2200；明确 AI 节奏（延迟首次进攻、保留最低防御、优先 age.3/4）必须同批调整；未改 `initial_amount`、content version 或任何门槛；详细证据 `~/.warfire/smoke/p1d-age-diag-20261215.log`、`~/.warfire/smoke/p1d-age-budget-audit-20261215.txt` |
| 2026-12-15 Android 真机手动验收与回放 Bug 修复 | 需要在 `bc064c3` v13 基座上完成 P0-B 真实点击及 P1 手动体验，并记录设备断开前发现的问题 | 使用 `cli launch app-android --customType device` 下发当前调试资源（不云打包）；完成大厅/LAUNCHED、农民选择、食物/木材采集、暂停/恢复、Back、Home 64 秒（`APP_PAUSED`→`APP_RESUMED`、PID 30264、00:02 冻结）、比赛内退出（ProcessPhoenix、`EXITED`/`USER_EXIT`）、3 次重进（launch #4/#5/#6）、大厅退出 App、Visibility/Render QA `ok=true`；P1 手动验证框选、编队、移动/攻击移动/停止、建造兵营、训练剑士、小地图跳转、维修模式、结算层/回放入口；发现 120 FPS 下 Replay `_accumulator` 每帧清零导致 Tick 停在 0/2255，已修复 `replay_controller.gd` 并补 120 FPS 回归（Replay 13 项、`tools/ci.sh` 快速门禁通过）；证据 `~/.warfire/smoke/android-manual-20261215/`；设备约 11:50 断开，真机回放复测、双指缩放、实际点击敌人攻击和受损建筑实际回血待补 |
| 2026-12-15 iOS hybrid Debug QA a7e3856 准备 | 明天需要测试新 UTS/`CLOSE_TIMEOUT` 重试/Profile 门禁，但今天不能云打包、不安装设备 | 本地重新导出当前 Godot PCK/`WarfireIOSGodotEmbedding.framework`、编译当前 `unimoduleGodotRuntime.framework`，替换旧 hybrid 基座并用 `WarfireGame_Development_iPhone11` 重签；新 IPA `apps/mobile/unpackage/debug/iOS_debug_vapor.ipa` SHA-256 `1aff74dea264bf66e706da03bdb1320b6cb345f89be243e834af42f875f71e40`；`codesign --verify --deep --strict`、Profile/entitlements、框架字符串和解包资源校验通过；未安装/未测试，计划 2026-12-16 上 iPhone 11；Replay 高帧率修复晚于该包，未包含在此 IPA；证据 `~/.warfire/smoke/p0b-ios-hybrid-a7e3856-20261215/` |
| 2026-12-15 ADR-0013 架构迁移 | 需要停止 uni-app x / UTS / HBuilderX / DCloud 宿主链，避免双工程和 Engine-resident 生命周期维护成本 | 新增 `docs/adr/0013-godot-complete-client.md`；Godot 成为完整客户端 App（Boot 大厅 + Battle + Replay）；删除 `apps/mobile`、UTS/HBuilderX 宿主脚本；Boot 大厅和比赛内返回大厅闭环落地；旧宿主记录归档 |
| 2026-12-15 Godot 独立 App 双端构建/验收 | 需要从当前 HEAD 生成不依赖旧宿主的 Android APK 和 iOS IPA，并验证大厅导航 | Android APK `game/godot/build/android/lobby-20261215-135508/Warfire.apk` SHA-256 `84c1fdcf48112f6c3778a08e403f5990bceb1d6933980a46471aed88fc686451`，模拟器完成大厅→Battle→Back/顶部退出→新局→退出 App；iOS IPA `game/godot/build/ios/lobby-20261215-140500/Warfire.ipa` SHA-256 `6a488b80127d3af8c8c5651ed444ab54d24a063577e9004bec73a630052557be`，codesign/Profile/Bundle ID/版本通过；旧 hybrid 数据 fresh uninstall 后安装到 iPhone 11，`08-fresh-install-lobby.png` 确认 Boot 大厅显示，真实手势生命周期待人工；首次全量门禁发现 Battle UI Smoke 仍启动主场景，已改为显式加载 `Battle.tscn`，`tools/ci.sh --full` 复跑通过，日志 `~/.warfire/smoke/godot-client-ci-full-20261215-2.log` |

| 2026-12-15 大厅退出二次确认与双端重建 | Android 大厅点击退出 App 直接 quit，iOS Debug QA 也缺少确认；需要同步构建并做真机验收 | Boot 新增“退出游戏 / 确认结束 App 进程？ / 取消 / 确定退出”确认层，阻止底层误触并处理 Android Back / `ui_cancel` 取消；Android/桌面确认后 `quit()`，iOS Debug 确认后 `OS.kill`，iOS Release 隐藏按钮且不显示确认层；Lobby 测试增至 69 项；Xiaomi 25019PNF3C 真机通过确认/取消/Back/进入/返回/重入/确认退出；新 APK `game/godot/build/android/lobby-20261215-155110/Warfire.apk` SHA-256 `037b1d00f1dca1058b5c61a57c59c544920c24c6a347c531c710a8ab6190c369`，新 IPA `game/godot/build/ios/lobby-20261215-155200/Warfire.ipa` SHA-256 `22d83b94949c708ba7c04f62228adff7c4c03e8178ce21d0187352643233fafd`；iPhone 11 fresh install 后大厅截图通过；`tools/ci.sh --full` 通过，日志 `~/.warfire/smoke/godot-exit-confirm-ci-full-20261215.log`；证据 `~/.warfire/smoke/godot-exit-confirm-android-20261215/EVIDENCE.md`、`~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md` |
| 2026-12-15 P1-D 四时代闭环实施（ADR-0012 已批准） | 批准前标准 1V1 AI 卡在 `age.2/3`；地图预算只覆盖最低科技路线，缺最低防御/age.4 建筑与新单位资源；AI 需要配套节奏而非降低门槛 | ADR-0012 改为已批准：crossroads 食物 4×1250=5000、木材 4×750=3000、黄金 2×1100=2200；内容包升 `0.2.1`、Catalog Hash `sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913`；AIProfile 新增 `minimum_population_buildings`/`minimum_defense_units`/`prioritize_age_progression`/`prefer_latest_age_units` 并同步 Schema/模板/Validator；`ai.normal` 保留最低防御、优先时代/前置科技建筑、首次进攻延至 Tick 9000、最高时代按 ProductionProfile 训练重装骑兵/攻城槌；AI 资源侦察限定本方资源且只读 TeamObservation 记忆；修复建筑/维修相邻目标格被占满时的寻路死循环；新增 `run_age_progression_tests.gd`（83 检查）、`--strict` 预算门禁、回放时代/科技/建筑/主基地检查点与旧 Catalog 拒绝；新增 Flyway V10；验证通过：预算 strict、四时代 Tick 10092 双方 age.4、双地图 AI smoke p95 3.279/5.050ms、p99 8.971/6.197ms、max 24.363/23.493ms、0 deferred、Maven 10 项、后端 dev smoke V10；日志 `~/.warfire/smoke/p1d-age-progression-20261215.log`、`p1d-ai-smoke-crossroads-20261215.log`、`p1d-ai-smoke-grand-frontier-20261215.log`、`p1d-age-budget-strict-20261215.txt`、`p1d-backend-dev-smoke-v10-20261215.log`；干净工作区 `tools/ci.sh --full` 通过（`CI FULL PASSED`，日志 `~/.warfire/smoke/p1d-four-age-ci-full-20261215.log`） |
| 2026-12-15 iPhone 11 项目负责人人工验收 | 文档仍将当前 Godot 独立 App 的真实手指生命周期标为待人工；需要归档真实人工结论并区分 Debug/Release | **来源：项目负责人 2026-12-15 人工验收，不是 Codex 自动化日志。** 使用 Debug IPA `game/godot/build/ios/lobby-20261215-155200/Warfire.ipa`（SHA-256 `22d83b94949c708ba7c04f62228adff7c4c03e8178ce21d0187352643233fafd`）在 iPhone 11 确认真实手指进入游戏、比赛内退出返回大厅、再次进入新局、前后台 5 分钟暂停/恢复、iOS Debug 大厅退出二次确认取消/确定、音频/安全区/横屏/中文文案均正常；记录 `~/.warfire/smoke/godot-exit-confirm-ios-20261215/EVIDENCE.md`。iOS Release 隐藏退出按钮仅策略测试通过，Release 构建/真机待验证；正式 Bundle ID 发布阶段再定 |
| 2026-12-15 Xiaomi 旧 APK 补测与 0.2.1 双端构建 | 旧 `037b1d00...` 独立 APK 需要补 Render/Visibility/高帧率回放真机复测；同时从 0.2.1 工作区重建当前双端产物 | Xiaomi 25019PNF3C 上旧 APK：`WARFIRE_RENDER_QA` `ok=true`（FPS 118–121、平均 119.6、Tick 19.938/s）、`WARFIRE_VISIBILITY_QA` `ok=true`、回放 `Tick 0→51→59→267→597/2255`，确认不再卡 0；从 0.2.1 工作区构建 Android `game/godot/build/android/lobby-20261215-173501/Warfire.apk`（SHA-256 `8b3a220fc36ffad2fa28c59ab7129262af0a013cf4ceb19228318c58c7b284b3`）与 iOS Debug `game/godot/build/ios/lobby-20261215-173519/Warfire.ipa`（SHA-256 `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7`）；Xiaomi 复连后安装 0.2.1 APK，Render `120 FPS/19.9896 Tick/s`、Visibility `ok=true`、四时代 UI QA 5/5（age.3/age.4 科技与升时代、马厩/攻城工坊建造、重装骑兵/攻城槌生产）、战斗/维修/引擎内双触点 QA 4/4（剑士攻击 180→162、住房维修 133→293、缩放 1.3→2.4 锚点漂移 0.0）；raw `sendevent` 被 SELinux 拒绝，真实手指双指矩阵与 iPhone 新 IPA 安装仍待人工；证据 `~/.warfire/smoke/p1d-android-qa-20261215/EVIDENCE.md`、`android-p1-supplement-20261215/EVIDENCE.md` |
| 2026-12-15 P1 可体验版收官验收与 AI 三档矩阵 | 需要区分 P1 自动通过、Android 0.2.1 真机通过、iOS 0.2.1 下一轮待人工和平衡待决策；旧文档缺少三档矩阵与新 APK Replay 复测 | 新增 `tools/diagnostics/ai_difficulty_matrix.gd`、`tools/run_ai_difficulty_matrix.sh` 与 `docs/testing/P1_ACCEPTANCE_REPORT.md`；固定 Seed `20261213/14/15` 跑完 `ai.easy`/`ai.normal`/`ai.hard` 共 9 局（0 技术失败）：`ai.normal` 3/3 通过（Tick 10092、双方 age.4、无研究死锁、性能预算通过），`ai.easy` 固定 Tick 3348/双方 age.3、`ai.hard` 固定 Tick 2544/双方 age.2，均无研究死锁且性能预算通过；未修改 AIProfile/内容/阈值。OPPO PFVM10 安装当前 0.2.1 APK（SHA `8b3a220f...`）实际运行强硬 AI 对局生成内容 0.2.1 回放（66 命令/10 检查点/Tick 2172），Replay UI 复测 1× Tick 49、暂停 55、4× 257、暂停 281、Seek 916/2172；证据 `~/.warfire/smoke/p1-android-021-replay-20261215/EVIDENCE.md`。矩阵日志 `~/.warfire/smoke/p1-ai-difficulty-matrix-20261215.log`。本轮未安装/启动/测试 iOS 0.2.1 IPA `ac095967...`；上一 Debug IPA `22d83b94...` 人工验收仅对应旧 hash。P1 完整收官仍未勾选，待 iOS 0.2.1 真机、raw 双指、小屏“更多”、Release 隐藏退出与平衡冻结 |
| 2026-12-15 iOS 0.2.1 Debug IPA 真机复检 | 需要验证 0.2.1 iOS 当前 IPA 在 iPhone 11 的实际安装、冷启动与自动 QA，同时保留上一版 `22d83b94...` 的人工验收历史且不误写真实手指通过 | iPhone 11 `00008030-0009203A263B402E`（iOS 27.2.1，connected/paired/booted/wired）校验 IPA `ac095967...` SHA 后执行 fresh uninstall + 安装 `Payload/Warfire.app`，安装后 `Documents` 为空；Info.plist/codesign/`WarfireGame_Development_iPhone11` Profile 均通过，无旧宿主标记。冷启动大厅正常（1792×828 横屏、中文/安全区正常），未产生本次会话的系统崩溃日志。通过 `devicectl` 注入环境变量启动并运行自动 QA：Render `ok=true`（5×60 FPS、`19.9985 Tick/s`、Tick 160、实体 19）、Visibility `ok=true`、Age4 UI `ok=true`/5 检查、P1 Combat/Repair `ok=true`/4 检查、Local QA `ok=true`（11 截图），附加 Zoom `ok=true`（viewport `1558×720`、min `0.73075`、max `2.4`）与 Replay `ok=true`（4×/Tick 60/120）。Debug QA 以 `OS.kill` 退出导致 signal 9 属预期，不是崩溃。真实手指生命周期/退出确认、raw 双指缩放、音频/安全区/横屏/中文文案、小屏或大字号“更多”仍待项目负责人人工验收；上一版 `22d83b94...` 旧包人工记录保留不覆盖；证据 `~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md`。本轮未修改产品代码/内容，未重建产物；P1 完整收官仍未勾选 |
| 2026-12-15 iOS Release 配置 QA 包真机验证与 QA 门禁修复 | 需要验证 Release 配置下隐藏退出入口、QA 环境变量/flag 不生效、进入游戏退出返回大厅，并修正“iPhone 离线待安装”过期状态 | 修复当前客户端 QA 入口 Release 门禁（`battle_controller.gd`、`battlefield_view.gd`、`replay_controller.gd`、`network_roster_client.gd`、`godot_runtime_bridge.gd`），`Boot.gd` 增加 `debug_build` 启动日志；新增 `run_release_qa_gate_tests.gd` 12 项与 `tools/build_ios_release_qa_ipa.sh`（临时工程副本注入 Development 签名/`application/export_method_release=1`，不改跟踪预设或正式发布签名）。构建 Release 配置 QA IPA `game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`，SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`；Xcode `Release`/`--export-release`、arm64、Development Profile、codesign 通过。iPhone 11 fresh uninstall 后安装，`Documents` 为空；自动验证大厅无“退出 App”按钮（`OS.is_debug_build()==false` 行为检查）、旧按钮物理位置点击无变化/无 `OS.kill`、8 个 QA flag/三组 QA 环境变量/`WARFIRE_IOS_*` 文件桥变量均不生效、进入实战并退出返回大厅正常、无崩溃；证据 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`（含 IPA 副本、构建/安装/截图/日志）。`tools/ci.sh --full` 通过，日志 `~/.warfire/smoke/p1-ios-release-qa-ci-full-20261215.log`。真实手指系统手势退出仍待人工；上一已安装 Debug IPA `ac095967...` 仍对应旧基线（Debug 行为未变、未重建/未重装），旧包 `22d83b94...` 证据保留不覆盖，P1 完整收官未勾选 |

| 2026-12-16 P1 三档平衡冻结与文档收口 | 三档矩阵已完成，需冻结 normal/easy/hard 定位并清理“平衡待决策/Release 待验证”等当前状态表述，同时不改内容、AIProfile、阈值或现有 APK/IPA | **决定：按现有三档矩阵冻结 P1 平衡，不修改产品代码、内容包、AIProfile、阈值或现有 APK/IPA。** `ai.normal` 为标准四时代 P1-D 主线（Seed 20261213/14/15 均 Tick 10092、双方 age.4、无研究死锁、性能预算通过）；`ai.easy` 为低压力快节奏早期决战（约 Tick 3348/双方 age.3，不承担四时代展示）；`ai.hard` 为更早扩军/进攻的早期决战（约 Tick 2544/双方 age.2，保持节奏差异）。同步更新 README、ENVIRONMENT、P1_ACCEPTANCE_REPORT、P1_D_ACCEPTANCE、P1_VERTICAL_SLICE、游戏规范/ADR-0005 与当前风险表；保留旧矩阵与旧包历史记录。iOS 当前 Release 配置 QA 包隐藏按钮/旧区域无响应/QA 门禁已自动通过，真实手指系统手势退出仍待人工；P1 完整收官仍未勾选。证据 `~/.warfire/smoke/p1-balance-freeze-20261216/EVIDENCE.md`；矩阵日志 `~/.warfire/smoke/p1-ai-difficulty-matrix-20261215.log` |
| 2026-12-16 P2-A 客户端控制面基础层 | 需要为 Godot 客户端建立可单测的后端配置/游客会话/HTTPRequest API 层，严格匹配 OpenAPI 并避免凭据入日志，同时保持离线单人默认入口不受影响 | 新增 `WarfireBackendConfig`、`WarfireBackendSession`、`WarfireBackendClient`、`WarfireBackendTransport` 与 `WarfireBackendHttpTransport`：base URL 支持 `WARFIRE_BACKEND_BASE_URL`/`user://backend_config.json`/ignored `game/godot/backend.local.json`，仅允许合法 http(s) URL 并 fail-closed；游客会话持久化 `user://backend_session.json`，401 清理并最多重建一次；严格校验游客/资料/房间/票据/开局响应 DTO，业务错误映射稳定代码与中文文案，日志不记录 token/ticket/Authorization；HTTPRequest transport 支持超时/取消/不可达。后端新增 `ControlPlaneExceptionHandler` 将 `ResponseStatusException` reason 序列化为既有 OpenAPI `ErrorResponse`，Maven 测试增至 11 项。新增 `run_backend_client_tests.gd` 137 项并接入 `tools/ci.sh`；字体子集更新至 539 chars/132340 bytes 并 `--check` 通过；真实 Spring Boot 双客户端控制面基础联调通过（房间创建/加入/准备/离开，重复创建映射 `ALREADY_IN_ROOM`）。证据 `~/.warfire/smoke/p2-client-control-api-20261216/EVIDENCE.md`。本轮未接完整大厅 UI、重连或局域网 Battle；离线单人默认不受影响 |
| 2026-12-16 P2-B 联机大厅与房间 UI | 需要在 Boot 保留离线单人默认入口的同时接入真实房间流程，并避免启动大厅即联网、异步轮询泄漏、单人误用残留联机会话或泄露 token/ticket | Boot 新增“单人游戏 / 联机对战”入口与独立全屏 `WarfireOnlineLobbyPanel`：首次选择联机才懒加载控制面客户端；支持游客恢复/401 刷新、开放房间列表、从 ContentRegistry 动态生成地图与 1V1–4V4 创建、加入、准备/取消准备、离开、房主开始、房主转移/关闭状态、轮询在后台/离房/返回/节点销毁时停止；房主 `StartMatchResponse` 与其他成员 `GET join-ticket` 分别校验房间/对局/地图/端口/协议/Catalog Hash 后写入 `user://network_session.json` 再切 Battle，单人与返回大厅清理残留会话；控制面通用错误别名（BAD_REQUEST/FORBIDDEN/NOT_FOUND/CONFLICT/SERVICE_UNAVAILABLE）补充映射。`run_backend_client_tests.gd` 增至 142 项、新增 `run_online_lobby_tests.gd` 79 项并接入 `tools/ci.sh`，Lobby 回归 71 项；字体更新至 561 chars/139496 bytes、SHA-256 `4a52711c7a1c7dfb34e761ce8cdce051ea4a19ce5801e5e7e4761662556c943d`；`tools/ci.sh --full` 通过（`CI FULL PASSED`，Maven 11 项与 Network/4V4/Spectator/Backend 全链路）。证据 `~/.warfire/smoke/p2-client-lobby-ui-20261216/EVIDENCE.md`。Battle 自动重连与真实局域网双客户端联调留给 P2-C |
| 2026-12-16 P2-C 联机 Battle 重连与真实本机链路 | Battle Remote 已有初始 ENet 连接但缺自动重连、鲜票刷新、失败 UI、退出/结算清理；用户担心断线后席位无法恢复或重复执行命令 | `WarfireBattleNetworkClient` 增加明确状态与有界重连（最多 6 次/60 秒、阶梯退避）、每次重连通过 provider 重取短时票据并拒绝旧票、`PLAYER_ALREADY_CONNECTED` 可恢复重试、AUTH/SNAPSHOT/身份/版本/Tick/state_hash 严格校验、PONG 与 12 秒服务器活动检测；断线未确认命令标记 `RECONNECTED_UNKNOWN` 且不自动重放；MATCH_END/shutdown 幂等终止。BattleController 接入 `GET /rooms/{roomId}/join-ticket` 重连 provider、一次性消费 `user://network_session.json`、重连/失败覆盖层与返回大厅、网络模式隐藏本地重开/回放、MATCH_END 结果原因、退出/异常销毁清理 `NetworkRuntime`/全局 peer/后台客户端；APP_RESUMED 检查连接。新增 `run_battle_network_client_tests.gd` 98 项、`run_battle_network_lifecycle_tests.gd` 48 项并接入 CI；`tools/run_online_ui_lan_smoke.sh` 成功启动两个独立 Godot Boot/Battle UI 进程走真实 Spring Boot（127.0.0.1:8080）→Agent（18112）→Headless（18020），完成房间创建/加入/准备/开局、双方首轮命令 ACK、owner 断线换票重连（1 次尝试）与重连后双方命令 ACK、返回大厅清理；桌面可见窗口另存 5 张 1280×720 截图。`tools/ci.sh --full` 通过（`CI FULL PASSED`），字体 574 chars/143024 bytes、Maven 11 项、Network/4V4/Spectator/Backend dev/Backend 4V4 与本机双 UI 链路全部通过。证据 `~/.warfire/smoke/p2-client-lan-20261216/EVIDENCE.md`；本机回环不替代 iPhone/Android 多设备 LAN、弱网或 4V4 真机验收 |
| 2026-12-16 清理历史 `apps/native-smoke` 宿主 | ADR-0013 后 `apps/native-smoke` 仅作历史归档，但目录仍留在仓库且当前文档存在可执行路径引用，容易与 Godot 完整客户端产品链混淆 | 定向核对 29 个已跟踪文件无产品、CI、脚本调用点后，将完整 1010 文件/约 620 MB 目录归档到 `~/.warfire/archive/native-smoke-20261216/`，执行 `git rm -r apps/native-smoke` 并移走本机 ignored 构建残留；保留 `game/godot/scripts/native/godot_runtime_bridge.gd`（Battle/启动配置/测试仍使用）。更新 README 目录树、ENVIRONMENT 历史入口、QUALITY_GATES、P0_NATIVE_INTEGRATION 历史表格、IOS_EMBED_SPIKE 复现命令、蓝图当前基线与 ADR-0013 后续清理附注；历史验收与 ADR 原文保留。同步 SHA256SUMS 并运行快速门禁与 SHA 校验 |
| 2026-12-16 P2 完成审计补缺：房间列表字段与联机准备层状态 | 完成审计发现房间列表将房间码放在“房主”标签后且未显示房间状态；网络 Battle 准备层在 CONNECTING/AUTHENTICATING/首快照阶段缺少可见动态状态；iPhone 真机 LAN 仍受 local-only 包与 devicectl 超时阻塞 | 房间卡片改为第一行“房间码：CODE · 模式 · 状态”、第二行“房主：ID/你 · 地图名 · 人数/上限”，补齐 owner/map/mode/status 信息并保留滚动/省略；Battle 准备层新增 `ready_network_status_label`，显示连接、认证、等待首快照、重连、失败与可进入状态。`run_online_lobby_tests.gd` 79→81 项、`run_battle_network_lifecycle_tests.gd` 48→55 项；字体更新至 575 chars/143340 bytes、SHA-256 `05f1614838a050fcbb584129fa9f16415ee054d123926bcca69f7e9d0c481253`。iPhone 11 现有 Release QA IPA 经读取 Info.plist 确认为 local-only（无 `NSLocalNetworkUsageDescription`），`timeout 30 xcrun devicectl list devices` 返回 124；未覆盖设备安装包，按约定采用桌面双 UI + 真实 Backend/Agent/Headless 降级证据并明确不写成手机通过。证据 `~/.warfire/smoke/p2-completion-audit-20261216/EVIDENCE.md` |
| 2026-12-16 修复地图出生点容量与房间席位选择联动 | 审查发现 `crossroads` 只有 2 个出生点（仅 1V1），但客户端对任意地图开放 1V1–4V4，后端也未校验地图容量，导致十字路 2V2/3V3/4V4 占用 `slot2+` 时 Headless 报 `player N has no valid spawn` | 后端新增 Flyway V11，为 `game_map` 增加 `max_slots_per_team SMALLINT NOT NULL CHECK 1..4` 并写入十字路 1、大战前线 4；`RoomRepository` 读取容量，`RoomService.create()` 与 `start()` 双重校验并返回 `409 MAP_SLOTS_UNSUPPORTED`；客户端从内容包 `player_spawns` 推导每队最大学位，禁用不支持席位、显示“该地图最多支持 NvN”、切换地图钳制当前席位并在提交前校验；OpenAPI、中文错误映射、蓝图/玩法/地图/环境/测试文档同步。验证：Maven 12 项通过（含创建拒绝、大战前线 1V1–4V4 接受、陈旧房间开局拒绝）；真实 Backend dev smoke 应用 V11 并输出 `BACKEND MAP SLOT CAPACITY SMOKE PASSED`；`run_backend_client_tests.gd` 145 项、`run_online_lobby_tests.gd` 92 项通过；字体 577 chars/143768 bytes、SHA-256 `e99a94a440345c3080b3f3224899a34970122c4a023baa9bfe3a735371cbf819`。证据 `~/.warfire/smoke/map-slot-capacity-20261216/EVIDENCE.md` |
| 2026-12-16 P2/P3 真机 LAN 1V1、Android 联机权限与轮询竞争修复 | iPhone 11 与桌面 Godot Boot/Battle UI 需要在真实局域网完成 1V1；旧 Android APK 缺少 INTERNET 权限；房间轮询与点击准备竞争触发 `NETWORK_REQUEST_BUSY` | Android 导出预设增加 `permissions/internet=true`，构建脚本用 aapt 断言 `android.permission.INTERNET`；LAN APK `lan-20261216-140000` SHA `ecc229c4...` 通过校验，但 OPPO PFVM10 无 Wi-Fi/ColorOS 安装安全验证阻塞，未联调。房间 UI 新增 `_wait_for_poll_idle()`，用户操作等待在途轮询后再发请求；在线大厅回归 92→96 项。iPhone 11 安装 LAN Debug QA IPA `bd991ee0...`（含 `NSLocalNetworkUsageDescription`，CoreDevice HID 自动注入本地网络/无线数据权限），与桌面 Boot/Battle UI 经 Spring Boot `192.168.110.177:8080` → Agent `18112`（UDP advertise）→ Headless `18021` 完成 1V1：房间 `CF1AB5C1`，iPhone 采集命令显示“采集命令已下达”（食物 300→330→380→1270），桌面 owner 首轮/重连后命令 `accepted=true`、`reconnect_successes=1`，iPhone 主动退出返回大厅；服务端记录 2 认证/2 准备/MATCH_START、player=1 换票重连与双方断开。`tools/ci.sh --full` 为 `CI FULL PASSED`（日志 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/ci-full.log`）。证据 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`。CoreDevice HID/桌面驱动不是真实手指人工验收 |
| 2026-12-16 P2/P3 4V4 真机+多客户端 LAN 与 ADR-0014 | 需要验证 4V4 8 席位真实 LAN、全部客户端命令 ACK、至少一次鲜票重连，并明确 90 秒后的托管/判负政策但不得提前改规则 | 1 台 iPhone 11（LAN Debug QA IPA `bd991ee...`，CoreDevice HID 自动注入）+ 7 个隔离 `user://` 的本机真实 Boot/Battle UI 驱动（owner + 6 member，`--headless`）通过 `map.warfire_grand_frontier` 房间 `EF8AEA31`（`slotsPerTeam=4`）：iPhone 房间页 8/8、Team1 4/4、Team2 4/4；Server `players=8 humans=8`、8 AUTH/8 READY、`MATCH_START connected_humans=8`；7 桌面客户端命令 `accepted=true`，iPhone 采集命令显示“采集命令已下达”（食物 300→490→770，4V4 时限 15:00）；owner 鲜票重连 `reconnect_successes=1` 且重连后命令 `accepted=true`；7 桌面客户端返回大厅，iPhone 退出回大厅。观察：同时退出时 Server 出现若干 ENet `Unable to send packet on channel 0, max channels: 0` 噪声，不影响本局流程，列为后续清理项。新增 `docs/adr/0014-disconnect-timeout-policy.md`（状态：提议/待负责人批准，推荐 AI 托管至恢复/基地被毁，保留至结束作为回滚），当前权威规则未改；修正 Battle 过期提示为“无法重新加入本局”，`run_battle_network_lifecycle_tests.gd` 55→56 项。证据 `~/.warfire/smoke/p2p3-4v4-lan-20261216/EVIDENCE.md`；该拓扑是 1 台物理设备 + 7 个本机 UI 客户端，不是 8 台物理设备 |
| 2026-12-16 P2-D 比赛详情/我的战绩/资料面板与真实后端联调 | 需要补齐基础 App 的比赛详情、个人战绩与资料修改接口，并在 Godot 联机大厅提供资料/战绩入口，同时保持离线单人和既有房间/重连回归 | Backend 新增只读 `GET /api/v1/matches/{matchId}`与 `GET /api/v1/players/me/matches?limit=N`，不新增迁移；参与者详情校验 404→403 顺序、RUNNING/ENDED/平局/WIN-LOSS-DRAW 视角、回放元数据 `downloadAvailable=false`、隐藏 server/rng/stats/storage 内部字段；列表仅当前 principal 的 PLAYER 记录、倒序、默认 20/1..100、空数组、越界 `LIMIT_INVALID`；OpenAPI 升至 0.6.0。Godot `WarfireBackendClient` 严格校验 `get_match`/`list_my_matches`，资料 GET/PATCH 成功同步昵称并写回会话；联机大厅 browser 增加“资料 / 战绩”入口、昵称编辑/保存、最近比赛卡片与空/加载/失败重试/离线状态、busy/取消/返回保护。测试：Maven 20 项（MatchQuery 8 项）；`run_backend_client_tests.gd` 145→218，`run_online_lobby_tests.gd` 96→168，`run_lobby_tests.gd` 71；`run_backend_dev_smoke.sh` 真实开发库输出 `BACKEND MATCH QUERY SMOKE PASSED`；真实 Boot UI + `WarfireBackendClient` 桌面联调 17 项通过（资料 GET/PATCH、RUNNING/ENDED WIN 详情、历史列表、资料/历史/昵称保存截图）；字体 586 chars/146264 bytes（SHA-256 `e0babd2c37db4eea43716e5e3619aec23ee704a03d60fa8ad74fc8a501f08b9a`）；`tools/ci.sh --full` 为 `CI FULL PASSED`（日志 `~/.warfire/smoke/player-profile-matches-20261216/ci-full.log`）。证据 `~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`。真实手机/Android 与 8 台物理设备未验收 |

| 2026-12-16 P2/P3 本地弱网代理与设备收尾 | 需要可复现验证弱网下鲜票重连、命令 ACK 不重复与 MATCH_END/退出清理；真机联调后需恢复归档 Release QA 包并保留证据边界 | 新增 `tools/udp_fault_proxy.py` 与 `tools/run_weak_network_smoke.sh` 并接入 `tools/ci.sh --full`：35ms 延迟/15ms 抖动、每方向每 17 包确定性丢弃、每 19 包复制、seed 20261216；归档运行代理统计 `received=174/forwarded=173/dropped=9/duplicated=8/delayed=173/max_queue=11`，真实 ENet 客户端完成初始认证、鲜票重连、前后命令各单次 accepted ACK；`run_battle_network_client_tests.gd` 98→105 项（重复 ACK 忽略），`run_battle_network_lifecycle_tests.gd` 56 项（MATCH_END/退出清理）；iPhone 11 阶段 4 fresh uninstall 后恢复安装 Release QA IPA `0dae65cc...`（SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`）并冷启动正常大厅，截图 `release-qa-lobby.png` SHA-256 `6b3ddf4a4b2f894119b751a420dad072da2e787ab5c8024247b6cb29771a32d9`，LAN Debug QA `bd991ee...` 保留归档；Android OPPO PFVM10 当前 adb 已连接但 Wi-Fi 未关联（`wlan0` NO-CARRIER、无 IP/默认路由）且历史 ColorOS 安装安全验证阻塞，未完成真机联调；证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`、`~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`；最终 `tools/ci.sh --full` 日志 `~/.warfire/smoke/p2p3-stage4-ci-full-20261216.log`（`CI FULL PASSED`）；`SHA256SUMS` 与 `git diff --check` 通过 |

## 3. 方案调整记录

| 日期 | 原方案 | 调整后 | 原因 |
|---|---|---|---|
| 2026-12-12 | PostgreSQL 18.7 | PostgreSQL 16.15，允许 16–18 | 现有服务器稳定实例；ADR-0008 |
| 2026-12-12 | Android 优先 native-view 页内嵌入 | P0 先使用 AAR 内 `GodotAppLauncher` 全屏 Activity | 先验证“启动/返回/全屏”；native-view 作为后续优化 |
| 2026-12-12 | iOS 模拟器验收 | iOS 真机验收 | Godot 4.8 模拟器切片架构不匹配 |
| 2026-12-13 | 交接 iOS Profile 直接复用 | 为 `com.warfire.game` 新建 Profile | 旧 Profile 绑定 `com.fhnotary.ExistingEvidence` |
| 2026-12-13 | Android 返回保持大厅状态 | 先接受进程重建，再优化独立进程/native-view | HyperOS 下 Godot Activity 结束导致同进程应用重启 |
| 2026-12-13 | 严格等待 iOS uni-app x 宿主完成后再开发玩法 | 先并行开发 platform-independent P1 Simulation 与独立 iOS 真机可玩版；iOS 正式宿主仍作为发布前门禁 | 用户要求明天可体验；Simulation、Headless 和独立 Godot 真机可独立验证，不依赖宿主形态 |
| 2026-12-13 | P2 先实现私网 Game Server Agent 再串完整链路 | 先用受控静态地址 + 只读 Match JSON 启动 Headless 进程完成权威双人闭环；随后实现本机 Agent 并接入 Room Start，静态地址保留回退 | 先验证票据、Roster、Ready、命令和快照真实链路，再叠加进程编排 |
| 2026-12-13 | Room Start 直接假定服务器已运行 | Start 记录 Match 并返回配置地址，Smoke 读取 Match/Roster/Seed 启动服务器；生产由 Agent 接管 | 保持控制面与游戏权威分离，同时让当前开发环境可重复验证 |
| 2026-12-13 | 地图三哈希由字段内容临时拼装 | 引入版本化封闭分类 Hash Contract；未分类字段 fail-closed | 防止后续地图字段变更漏算逻辑/表现哈希 |
| 2026-12-13 | 主场景固定本地 Simulation | 默认本地 AI 回退；检测环境变量或已忽略的 local session 文件时切换 Remote | 保证无后端时仍可离线体验，又能验证手机 Battle 权威网络链路 |
| 2026-12-13 | iOS 包默认加入本地网络权限描述 | 联机测试包默认加入；最终本地可玩包使用 `WARFIRE_IOS_LOCAL_ONLY=1` 去除描述 | iOS 权限提示会跨重装覆盖本地单机，必须区分联机 Debug 与本地体验包 |
| 2026-12-13 | 4V4 地图先等待正式编辑器 | 先使用确定性生成器与 Schema/Validator 校验的 headless 地图资产；Studio 美术编辑留作后续 | 不阻断 P3 权威网络基线，同时保持地图数据可复现 |
| 2026-12-15 | 把正式 Bundle ID、发布签名、商店配置和双端包名统一作为当前待办 | 明确当前仍在开发阶段，不进入发布准备；正式 applicationId/Bundle ID、发布签名与商店资料由项目负责人发布时另行指定；当前调试标识不作为发布决策 | 用户明确项目未开发完毕，暂时不考虑发布，避免把发布配置误写成当前阻塞 |
| 2026-12-15 | uni-app x 蒸汽模式 + GodotRuntime/UTS 宿主 | Godot 4.8 完整客户端 App（Boot 大厅 + Battle + Replay）；移除 HBuilderX/DCloud/Engine-resident/ProcessPhoenix 产品路径 | ADR-0013；薄大厅收益不足、离线/云打包和双端宿主维护成本过高 |

## 4. 已知问题与待办

> 2026-12-15 ADR-0013 起，下表涉及 uni-app x、UTS、Engine-resident、GodotAppLauncher/ProcessPhoenix 云基座的行均只作历史记录，不再代表当前构建或验收路径。

| 问题 | 影响 | 处理 |
|---|---|---|
| 当前 Godot 独立 App iOS 手势生命周期 | iPhone 11 当前已 fresh uninstall 后安装 Release 配置 QA IPA `0dae65cc...`（Development 签名，非正式发布包），自动验证隐藏退出按钮、旧退出区域无响应/无 `OS.kill`、QA flag/env/文件桥不生效、进入实战并退出返回大厅；上一 Debug IPA `ac095967...` 自动 QA 保留为历史基线；真实手指系统手势退出/生命周期待人工 | 项目负责人按 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md` 确认真实手指系统手势退出，并按 `~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md` 保留 Debug 自动基线；正式 Distribution 包未构建 |
| 旧 hybrid 覆盖安装黑屏 | 旧 `Documents/uni-app-x` 与 runtime 数据会保留，即使已切换独立 IPA | fresh uninstall + install；当前证据 `~/.warfire/smoke/godot-standalone-ios-20261215/08-fresh-install-lobby.png` |
| 旧 uni-app x / UTS 宿主链 | 已由 ADR-0013 从当前产品路径移除；历史脚本和 ignored 产物不再维护 | 旧源码从 Git `4817461` 回溯；旧 ignored 产物归档在 `~/.warfire/archive/uni-app-mobile-20261215/`；当前构建使用 `tools/build_android_debug_apk.sh`、`tools/build_ios_debug_ipa.sh` 与 `tools/build_ios_release_qa_ipa.sh` |
| Android 返回时大厅重建 | 2026-12-15 v13 云基座复验确认仍走 `ProcessPhoenix`（PID `14071→24494`）；ADR-0011 明确 Android 语义保持不变 | 功能可用且 EXITED 事件已持久化；`native-view`/常驻引擎作为后续优化，不在 P0-B 契约中声称 Android 常驻 |
| P0 最终自定义基座 | 2026-12-15 Android `bc064c3` v13 云基座已完成主要自动化；iOS 当前只有 hybrid Debug QA（最近云基座 + 本机重编重签）完成程序化 `LAUNCHED`/渲染 QA；从干净提交 `e20d66e` 重试 iOS `.game` 纯云包仍被 DCloud 当日额度拒绝（`~/.warfire/smoke/p0b-pure-cloud-e20d66e-20261215.log`），未覆盖 hybrid IPA | DCloud 额度重置精确时间未知（提示“明天再来”），恢复后从当前 HEAD 补 Android APK 与 iOS 纯云包归档，并保留 iOS 人工验收；Android 当前无连接设备，不能写成当前 HEAD 安装通过 |
| iOS 已退出，但独立 App 直接结束 | 正式宿主需返回大厅 | Engine-resident hybrid Debug QA 已接入并通过程序化首帧/渲染 QA；真实手指关闭视图返回大厅、大厅退出 App 仍待人工验收 |
| 当前未进入发布阶段 | 正式 Android applicationId / iOS Bundle ID、发布签名和商店资料均未配置；当前 Android/iOS 开发 QA 均使用 `com.warfire.game`（Release 配置 QA 仍是 Development 签名） | 用户明确发布时再指定正式标识；当前不统一、不补正式 Profile、不作为开发阻塞；发布时再单独配置和验收 |
| iOS 模拟器不可用 | 不能使用模拟器验收 | 使用 arm64 真机 |
| 证书/私钥入库风险 | p12/keystore 泄露 | 私钥不入库；公钥证书/Profile 按授权记录 |
| iOS uni-app x Engine-resident 宿主 | 已接入并通过程序化 `LAUNCHED` 与 `WARFIRE_RENDER_QA`；真实手指显隐循环、前后台恢复、返回大厅和退出按钮尚未人工验收 | 按 ADR-0011 人工验收；首次启动如遇系统“无线数据”弹窗，选择“不允许”即可 |
| iOS 覆盖安装旧调试资源缓存 | 保留 `Documents/uni-app-x` 旧资源时，覆盖安装后可能出现黑屏；fresh uninstall + install 正常 | DCloud 调试资源缓存失效策略待确认；设备 QA 统一卸载重装或清理应用数据，云正式包不受影响 |
| P1-D 四时代资源预算 | 标准 AI 含 2 房/6 剑士/重骑/攻城槌口径下，crossroads 曾缺食物 2099、木材 570、黄金 1155；标准 1V1 AI smoke 曾卡在 `age.2/3` | **已解决**：ADR-0012 批准并落地 0.2.1（5000/3000/2200），预算 `--strict` 通过，四时代闭环 83 项与双地图 AI smoke 通过，双方 age.4，未降时限/研究时间 |
| Android 回放高帧率播放修复 | `bc064c3` v13 在 120 FPS 下点击播放后 `Tick 0/2255` 不前进；根因 `ReplayController._process` 每帧清零 accumulator | **当前 0.2.1 APK 已真机复测**：OPPO PFVM10 上实际运行对局生成 0.2.1 回放并在 Replay UI 验证 1× `Tick 49`→暂停 `55`→4× `257`→暂停 `281`→Seek `916/2172`，证据 `~/.warfire/smoke/p1-android-021-replay-20261215/EVIDENCE.md`；历史 `037b1d00...` 的 0→51→59→267→597 结果保留为旧包证据。Replay 自动测试 15 项通过 |
| iOS `CLOSE_TIMEOUT` 原生重试 | 文件协议/策略测试通过；原生 overlay 按钮真机点击、连续超时体验待人工 | 只做安全重试，不作强制返回；证明 Tick/音频/网络停止后再评估强制返回 |
| iOS DCloudUTSConfig 重复类警告 | `qa-console.log` 同时出现 `unimoduleGodotRuntime` 与 `DCloudUTSExtAPI`/`unixv9C13BD4` 重复类；hybrid 包仍可运行，但根因/Release 影响未证明 | 纯云包复查并记录；不得写成“无重复警告” |
| P1 触控未全量人工验收 | 手势组合仍可能有设备差异；Xiaomi 已完成当前 0.2.1 四时代 UI/战斗/维修/引擎内双触点程序化 QA；OPPO 完成 0.2.1 Replay UI；iPhone 11 当前 Release 配置 QA 包已完成隐藏退出入口/旧区域无响应、QA 门禁、进入实战并退出返回大厅自动验证；上一 Debug IPA 自动 QA 与旧包人工记录保留 | 仍需项目负责人真实验证当前 Release QA 包的系统手势退出，以及在 Debug/Release 包上的真实手指生命周期/退出确认、raw 双指硬件矩阵、小屏或大字号“更多”按钮；不得把 ADB/CoreDevice HID 导航、程序化 QA 或引擎内双触点写成 raw 手指通过 |
| 新 0.2.1 双端包复验边界 | Android `8b3a220f...` 已在 Xiaomi 完成 Render/Visibility/四时代 UI/战斗维修 QA，并在 OPPO PFVM10 完成 Replay UI；iOS 当前 Release 配置 QA IPA `0dae65cc...` 已在 iPhone 11 fresh uninstall 后安装，自动验证隐藏退出按钮、旧退出区域无 `OS.kill`、QA flag/env/文件桥不生效、进入实战并退出返回大厅；上一 Debug IPA `ac095967...` 自动 QA 保留为历史基线 | 项目负责人仍需在 iPhone 11 上真实手指确认 Release QA 包系统手势退出及生命周期/退出确认/前后台/音频/安全区/横屏/中文文案、raw 双指缩放；小屏或大字号“更多”待专项验收；正式 Distribution 发布包未构建；不得把旧包、CoreDevice HID 导航、ADB 注入或程序化 QA 冒充人工通过 |
| AI 三档平衡矩阵 | `ai.normal` 在 Seed 20261213/14/15 均双方 age.4、Tick 10092、正常门禁 3/3；`ai.easy` 固定 Tick 3348/双方 age.3，`ai.hard` 固定 Tick 2544/双方 age.2，均无研究死锁且性能预算通过 | **2026-12-16 已冻结三档定位**：`normal` 四时代主线，`easy` 低压力快节奏早期决战（不承担四时代展示），`hard` 更早扩军/进攻早期决战；不改 AIProfile/内容/阈值；日志 `~/.warfire/smoke/p1-ai-difficulty-matrix-20261215.log` |
| P2 客户端控制面、联机大厅/房间 UI、Battle 重连与资料战绩 | P2-A/B/C/D 已完成后端配置、游客会话、房间 UI、鲜票重连、RESYNC 恢复、认证/快照/Tick 校验、MATCH_END/退出清理、本机双 UI 链路、iPhone 11 + 桌面真实 LAN 1V1、iPhone + 7 个本机 Boot/Battle UI 驱动 4V4 LAN、比赛详情/我的战绩 REST 与资料/战绩面板（218 + 168 + 71 + 105 + 56 项客户端回归；Maven 20 项），并新增本机 UDP 延迟/抖动/丢包/重复包弱网代理回归（`~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`） | Android OPPO PFVM10 当前 adb 已连接、Wi-Fi radio 开启但未关联（无 IP/默认路由）且历史 ColorOS 安装安全验证阻塞，未完成真机联调；8 台物理设备 4V4、移动端资料面板真实排版与真机弱网/带宽矩阵仍待完成；90 秒后托管/判负规则见 ADR-0014（待批准）；不把自动注入或本机回环写成真实手指/真机弱网通过 |
| P1 寻路真机性能长尾 | iPhone 分位数与 max 已通过（预热后）；Xiaomi 加入 2048 node/Tick 确定性预算后 p95/p99/max 通过，最大 Tick 1581 的 A* 约 29.6ms | 继续观察非寻路长尾并保留 `max < 100ms` 门禁；证据 `~/.warfire/smoke/p1-path-perf-20261213/android-xiaomi-ai_perf_qa_result.json`。该 0.1.1/2048 数据已被 2026-12-14 的 0.1.2 AStarGrid2D/地形纹理复测取代 |
| 回放 Keyframe Index 缓存未落地 | P1-D 已覆盖固定 Seed 命令回放、自动检查点与最终 Hash 对拍；大回放仍从头重建，Seek 成本高 | 后续增加 Keyframe Index/缓存，不改变当前权威重放语义 |
| Agent 仍为单机开发版 | 实例状态在 Agent 内存；无服务发现、mTLS、Token 轮换和崩溃指标 | 扩展多实例私网 Agent、审计、速率限制、指标和 Supervisor/Systemd/Kubernetes 监管 |
| iPhone 真机 LAN 1V1 已通过，Android/双物理设备 4V4 未验收 | 2026-12-16 iPhone 11 LAN Debug QA IPA `bd991ee...` + 桌面 Boot/Battle UI 完成真实 LAN 1V1（自动注入），阶段 4 已恢复安装 Release QA IPA `0dae65cc...` 至正常大厅；Android OPPO 当前 adb 已连接、Wi-Fi radio 开启但未关联/无默认路由且有历史 ColorOS 安装安全验证阻塞；本机 UDP 弱网代理回归通过，但 4V4 多客户端/多物理设备与真机弱网尚未验收 | 保持 iPhone LAN 包与 Release QA 证据归档；待 Android 联网且解除安装安全验证后补测；继续使用桌面/Headless 与弱网代理做 4V4/异常网络验收 |
| 4V4 多真机未完全验收 | 2026-12-16 已通过 1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动（8/8、4/4、全部命令 ACK、owner 鲜票重连）；本机 UDP 弱网代理已覆盖 1V1 重连/单次 ACK；8 台物理设备、Android 真机、真实手指触控、4V4 真机弱网与带宽压测仍未验收 | 补充物理设备/Android 真机后执行 4V4 真机矩阵与弱网压测；当前证据不得写成 8 台物理设备通过 |
| 结算回放资产未上传 | Replay 元数据已落库，但文件仍为 Server 本机 `SERVER_LOCAL` 路径 | 增加回放 OSS 上传、下载授权、哈希/大小校验和 replay-ready 回调 |
| 回放 UI 真实手指触控 | iPhone 自动 QA 已验证播放、4×、Seek 和截图 | 仍需人工确认滑杆拖动、播放/速度按钮触控手感 |
| Snapshot 仍为全量 JSON | 带宽和移动网络成本未达正式预算 | 增加 Delta、二进制编码、分片和拥塞策略 |
| 迷雾 MVP 未含地形遮挡 | 已实现距离视野、队伍共享、已探索记忆与资源最后已知量；`blocks_sight` 按 ADR-0009 后置 | 后续单独做地形遮挡 Schema/地图数据/Validator/测试，不在文档中声称已生效 |
| 断线超时规则待批准 | 当前实现：1800 Tick 重连窗口内允许鲜票重连；超时后拒绝重连但保留席位/实体至比赛结束（无 AI、无判负、无释放）；ADR-0014 提议 AI 托管至恢复/基地被毁并允许原玩家恢复 | 项目负责人批准 ADR-0014 后再实施权威规则与回放兼容；批准前保持现状，不在 Java/客户端复制规则 |
| 其余 GAME_EVENT 未接入 | 应用期命令拒绝已按玩家下发；战斗、建造完成、死亡、结果与回放通知仍主要依靠快照 | 扩展事件分类、授权过滤和客户端表现 |

## 5. 证书与签名记录

- iOS Bundle ID：`com.warfire.game`
- iOS Team：`TKHFWTT3L9`
- iOS Profile：`WarfireGame_Development_iPhone11`，UUID `bc54b8df-19e6-447e-bfec-cd7832854311`
- iOS 签名身份：`Apple Development: changdian wang (YH3Y4HRKHM)`
- Android 当前独立 App 包名：`com.warfire.game`（开发调试标识；正式 applicationId 未配置）
- Android 历史自定义基座包名：`com.warfire.mobile`（ADR-0013 归档）
- Android Debug APK：使用本机 `~/.android/debug.keystore`；历史自定义基座使用交接 `test.keystore`，别名 `testalias`
- 私钥/证书密码：本地安全存储；不写入本日志或代码

> 安全说明：p12/keystore 包含私钥，不建议提交 Git；公钥证书和 Profile 可按项目负责人授权记录。当前 `signing/` 为本地目录，私钥不入库。

## 6. 相关文档

- `docs/ENVIRONMENT.md`
- `docs/BUILD_SIGNING.md`
- `docs/testing/P0_NATIVE_INTEGRATION.md`
- `docs/testing/P1_ACCEPTANCE_REPORT.md`
- `docs/adr/0008-postgresql-version-baseline.md`
- `Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md`
