# 烽火纪元（Age of Warfire）

移动端 2D 即时战略游戏。当前客户端为 **Godot 4.8 完整 App（Boot 大厅 + Battle + Replay）**（ADR-0013），已完成 P1 单机核心垂直切片，并已接入 P2-A/B/C/D 客户端控制面、联机大厅/房间/资料战绩 UI 与 Battle 重连清理；1V1 权威网络与 P3/P4 Headless 基线继续保留。

> 2026-12-15 架构调整：已移除 `uni-app x`、UTS、HBuilderX、DCloud 云/离线打包与 Engine-resident 宿主链。旧宿主实现和产物仅在 Git 历史及本机归档中保留，不再属于当前产品路径或构建要求。

## 当前验收状态（2026-12-16 更新）

- 上一轮验收基线 `8309297`，Release QA 门禁修复见 `aa6f772`；2026-12-16 仅冻结三档平衡与文档状态。内容包 `0.2.1`（Catalog Hash `sha256:c516d5d1...d1913`）、`simulation_version=0.1.3`、阈值与现有产物均未改。
- **2026-12-16 P2/P3 真机 LAN 1V1 已通过（自动注入）**：iPhone 11 独立 LAN Debug QA IPA 与桌面 Godot Boot/Battle UI 经真实局域网 Spring Boot→Agent→Headless 完成创建/加入/准备/开局/进入 Battle/采集命令 ACK/重连/主动返回大厅；证据 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`。CoreDevice HID/桌面驱动属于自动注入，不是真实手指人工通过；Android OPPO PFVM10 当前 adb 已连接、Wi-Fi radio 开启但未关联（`wlan0` NO-CARRIER、无 IP/默认路由），且历史 ColorOS 安装安全验证阻塞，未联调。
- **2026-12-16 P3 4V4 真机 + 多客户端 LAN 已通过（自动注入，非 8 台物理设备）**：1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动进程通过 `map.warfire_grand_frontier` 8 席位房间（`8/8`、4/4、4/4），完成 8 客户端认证/Ready/MATCH_START、全部桌面客户端命令 ACK、iPhone 采集命令（300→490→770）、owner 鲜票重连与重连后命令、双方返回大厅；证据 `~/.warfire/smoke/p2p3-4v4-lan-20261216/EVIDENCE.md`。当前 90 秒后的托管/判负规则见 ADR-0014（提议，待负责人批准）。
- **2026-12-16 本地 UDP 弱网回归已落地（本机回环，非真机弱网）**：新增 `tools/udp_fault_proxy.py` 与 `tools/run_weak_network_smoke.sh`，在 35ms 延迟/15ms 抖动、每方向每 17 包丢 1、每 19 包复制 1 下完成鲜票重连、前后命令各单次 ACK；`run_battle_network_client_tests.gd` 增至 105 项（含重复 ACK 忽略），`run_battle_network_lifecycle_tests.gd` 56 项（MATCH_END/退出清理）。证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`；真机弱网、带宽与拥塞矩阵仍待后续。
- **2026-12-16 P2-D 比赛详情/我的战绩/资料面板已实现**：Backend 新增 `GET /api/v1/matches/{matchId}`（仅 PLAYER 参与者；403/404/401/非法输入校验，不泄露内部字段）与 `GET /api/v1/players/me/matches?limit=N`（默认 20、1..100、倒序）；客户端严格校验、同步昵称会话并在联机大厅提供“资料 / 战绩”面板、昵称修改与最近比赛/空/错/离线状态。Maven 20 项、控制面 218 项、联机大厅 168 项、真实后端桌面联调 17 项通过；证据 `~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`。
- 自动化：`tools/ci.sh --full` 为 `CI FULL PASSED`（最新阶段 4 收口日志 `~/.warfire/smoke/p2p3-stage4-ci-full-20261216.log`，包含全部 Godot/Maven/Smoke 与新增本地弱网代理回归；上一轮日志 `~/.warfire/smoke/player-profile-matches-20261216/ci-full.log` 保留）。**三档平衡已按 2026-12-16 决策冻结（不改内容/Profile/阈值/产物）**：`ai.normal` 为标准四时代 P1-D 主线（3 Seed 均在 Tick `10092` 结束、双方 `age.4`、无研究死锁、性能预算通过）；`ai.easy` 为低压力快节奏早期决战（约 Tick `3348` / 双方 `age.3`），不承担四时代展示职责；`ai.hard` 为更早扩军/进攻的早期决战（约 Tick `2544` / 双方 `age.2`）。
- Android 0.2.1：Xiaomi 已完成 Render/Visibility/四时代 UI/战斗维修 QA；OPPO PFVM10 已完成当前 APK 的 Replay UI 1×/暂停/4×/Seek 复测。
- 上一轮 iOS 0.2.1 Debug IPA（`ac095967...`）自动 QA（Render/Visibility/Age4 UI/P1 Combat/Repair/Local，附加 Zoom/Replay）全部 `ok=true`，作为历史基线保留；Release 配置 QA IPA（`0dae65cc...`，Development 签名、非正式发布包）的隐藏退出按钮/QA 门禁/进入实战并退出返回大厅自动验证已归档。2026-12-16 阶段 4 已对 iPhone 11 fresh uninstall 后恢复安装 Release QA IPA，冷启动停在正常大厅（截图 SHA-256 `6b3ddf4a...a32d9`）；LAN Debug QA IPA `bd991ee...` 及其联调证据继续保留。
- **P1 完整收官仍未勾选**：三档平衡已冻结；仍待项目负责人确认当前 Release 配置 QA 包真实手指系统手势退出、真实手指生命周期/退出确认、raw 双指硬件矩阵、小屏/大字号“更多”等人工项；正式 Distribution 发布包未开始。详见 [P1_ACCEPTANCE_REPORT.md](docs/testing/P1_ACCEPTANCE_REPORT.md)。

## 当前能力

- [x] v1.4 规范、Schema、模板与 ADR 入库
- [x] Godot 4.8 独立客户端：Boot 大厅 → Battle → Replay 场景闭环
- [x] 大厅展示“烽火纪元 / AGE OF WARFIRE”、版本、AI 难度（轻松/标准/强硬）与进入/退出入口
- [x] AI 难度本地持久化（`user://settings.json`）
- [x] 比赛内退出统一停止模拟/音频/网络并返回 Godot 大厅
- [x] Android/iOS 独立 App 导出与签名脚本
- [x] 确定性 Simulation、固定 Tick、状态 Hash、战争迷雾与 TeamObservation
- [x] 1V1 标准发展战：采集、建造、生产、科技、时代、战斗、AI、时限与结算
- [x] 四时代内容/科技树/完整闭环、AI 节奏、预算门禁与性能预算回归
- [x] 移动端触控、安全区、小地图、视野框、缩放/惯性、编队与可滚动操作栏
- [x] 中文 UI 字体子集固化与离线哈希校验
- [x] 本地回放：播放、暂停、倍速、Seek 与 Checkpoint Hash
- [x] P2 1V1 Headless 权威网络、Join Ticket、重连与 Game Event 闭环（保留防退化）
- [x] P2-A Godot 客户端控制面 API 基础层：后端配置、游客会话、可注入 HTTPRequest transport、严格 OpenAPI DTO 校验、401 单次重建与中文错误映射，以及比赛详情/我的战绩 API 与资料昵称同步（218 项 fake-transport 测试）
- [x] P2-B Godot 联机大厅与房间 UI：默认单人入口不变；联机模式支持游客恢复、开放房间列表、动态地图选择、1V1–4V4 创建、加入、准备、离开、房主开局、房间轮询清理与票据交接，并修复轮询与用户操作竞争（168 项场景回归 + 71 项大厅回归）
- [x] P2-C 正式 Battle 联机重连与清理：鲜票 `join-ticket` provider、有界退避、`RESYNC_RESPONSE` 恢复、禁止旧票/重复命令、认证/快照/Tick 校验、重连/失败覆盖层、MATCH_END/退出清理与桌面两 UI 实例回环联调（105 + 56 项回归）
- [x] P2-D 比赛详情、最近战绩与资料面板：严格校验后端只读接口、资料 GET/PATCH 昵称会话同步、现有联机大厅内“资料 / 战绩”入口、最近比赛摘要/空/加载失败/离线状态、busy/取消/返回保护；真实后端桌面联调 17 项与截图已归档
- [x] Spring Boot 控制面、PostgreSQL/Flyway、Redis 与 Game Server Agent 基线
- [x] 4V4 Headless、延迟观战与 Backend 全链路 Smoke（保留防退化）
- [x] 2026-12-16 4V4 真机 + 多客户端 LAN 全链路：1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动，8/8 房间、4/4 分队、全命令 ACK 与 owner 鲜票重连；不等同于 8 台物理设备/Android/真机弱网验收
- [x] 2026-12-16 本地可复现 UDP 弱网代理（延迟/抖动/确定性丢包与重复包、鲜票重连、单次 ACK）；真机弱网/带宽/拥塞矩阵仍待后续
- [x] Android/iOS 构建、测试、字体与内容包本地完整门禁
- [ ] P1 完整收官：真实手指系统手势退出、Debug/Release 生命周期/退出确认/前后台/音频/安全区/横屏/中文文案、raw 双指硬件矩阵、小屏/大字号“更多”等人工项（三档平衡已冻结；四时代自动化、Android 0.2.1 主要 QA、iOS Release 配置 QA 的隐藏退出按钮/旧区域无响应/QA 门禁与进入实战返回大厅自动验证均已完成）
- [ ] 正式发布 ID、发布签名、商店配置与生产部署（当前开发阶段暂不处理）

## 目录结构

```text
.
├── AGENTS.md                         # 项目宪法，所有任务必读
├── Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md
├── game/
│   └── godot/
│       ├── project.godot
│       ├── scenes/
│       │   ├── boot/Boot.tscn        # 大厅（唯一启动入口）
│       │   └── game/{Battle,Replay}.tscn
│       ├── scripts/
│       │   ├── boot/                 # 大厅、难度设置、退出策略
│       │   ├── presentation/         # Battle/Replay 表现层、UI 与输入
│       │   ├── simulation/           # 权威模拟、可见性、寻路、战斗
│       │   ├── network/              # ENet 客户端/服务器与协议
│       │   ├── server/               # Headless 权威服务器
│       │   └── native/               # legacy Bridge 兼容（非产品入口）
│       ├── data/content_packs/core.base/
│       ├── assets/fonts/             # OFL 中文 UI 字体子集
│       ├── tests/                    # Headless 与场景集成测试
│       └── export_presets.cfg        # Android / iOS 导出预设
├── backend/spring-app/               # Spring Boot 业务控制面 + Flyway
├── tools/
│   ├── ci.sh                         # 快速 / 全量本地质量门禁
│   ├── build_android_debug_apk.sh    # Godot 独立 Android Debug APK
│   ├── build_ios_debug_ipa.sh        # Godot 独立 iOS Debug IPA
│   └── agent/game_server_agent.py    # 私有 Headless 进程 Agent
├── contracts/                        # OpenAPI、Game Protocol、Replay 契约
└── docs/                             # 规范、ADR、环境、测试与证据记录
```

## 常用验证

```bash
# 快速 / 全量本地质量门禁
tools/ci.sh
tools/ci.sh --full

# 字体与内容
.venv/bin/python tools/build_ui_font_subset.py --check
.venv/bin/python tools/validate_content_templates.py
.venv/bin/python tools/build_content_pack.py game/godot/data/content_packs/core.base
.venv/bin/python tools/validate_content_pack.py game/godot/data/content_packs/core.base

# 大厅、战斗、回放与核心模拟
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_lobby_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_battle_integration_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_replay_playback_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_simulation_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_age_progression_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_visibility_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --script res://tests/run_pathfinding_tests.gd

# 网络与后端防退化 Smoke
./tools/run_network_smoke.sh
./tools/run_weak_network_smoke.sh
./tools/run_network_4v4_smoke.sh
./tools/run_backend_dev_smoke.sh
```

## Android 独立 Debug APK

```bash
./tools/build_android_debug_apk.sh
```

输出路径：`game/godot/build/android/lobby-<timestamp>/Warfire.apk`。脚本使用 Godot `Android` 预设，校验包名、versionCode、ARM64 Godot 运行库、`android.permission.INTERNET`、Debug 签名以及旧 uni-app/UTS 宿主标记。

历史 0.2.1 单机 APK：`game/godot/build/android/lobby-20261215-173501/Warfire.apk`（SHA-256 `8b3a220fc36ffad2fa28c59ab7129262af0a013cf4ceb19228318c58c7b284b3`）**未声明 `android.permission.INTERNET`，不可用于联机**，仅保留为历史单机验收产物。
当前联机 LAN Debug APK：`game/godot/build/android/lan-20261216-140000/Warfire.apk`（SHA-256 `ecc229c45bab7e2f8a556f701794a78163b8f2f17380f6797714144ab6c80e0d`），已含 `android.permission.INTERNET` 并通过脚本断言；OPPO PFVM10 当前 adb 已连接、Wi-Fi radio 开启但未关联（`wlan0` NO-CARRIER、无 IP/默认路由）且历史 ColorOS 安装安全验证阻塞，尚未完成 LAN 真机联调。开发调试包名仍为 `com.warfire.game`，versionCode `1`；正式发布 applicationId 尚未配置。设备连接后可执行：

```bash
adb install -r -d -t game/godot/build/android/lobby-<timestamp>/Warfire.apk
```

大厅入口：停留大厅 → 选择 AI 难度 → 进入游戏 → 比赛内退出返回大厅 → 再次进入新局 → 大厅“退出 App” → 二次确认后结束进程。确认层支持“取消”和 Android Back / `ui_cancel` 取消。

## iOS 独立 Debug IPA

```bash
WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_debug_ipa.sh
```

输出路径：`game/godot/build/ios/lobby-<timestamp>/Warfire.ipa`。脚本使用 Godot `iOS` 预设、Xcode Archive/Development 导出和 `WarfireGame_Development_iPhone11` Profile，校验 codesign、Bundle ID `com.warfire.game`、版本 `0.1.0 (1)` 与旧宿主残留。联机 LAN Debug QA 使用 `WARFIRE_IOS_LOCAL_ONLY=0 ./tools/build_ios_debug_ipa.sh <独立目录>` 生成含 `NSLocalNetworkUsageDescription` 的包。

上一轮 0.2.1 Debug IPA：`game/godot/build/ios/lobby-20261215-173519/Warfire.ipa`（SHA-256 `ac095967734eeda80fbc1faa5aa31aa698c303ec7406130327ff4fdc49f41cc7`）。已在 iPhone 11（UDID `00008030-0009203A263B402E`）完成自动 QA（Render/Visibility/Age4 UI/P1 Combat/Repair/Local + Zoom/Replay），证据 `~/.warfire/smoke/p1-ios-021-recheck-20261215/EVIDENCE.md`。
归档 LAN Debug QA IPA：`game/godot/build/ios/lan-20261216-135901/Warfire.ipa`（SHA-256 `bd991ee046c4b30e4685c65a0fd75da6cb0ba3329558265fe8b4fc5d4a906b54`），含本地网络用途描述；已安装到 iPhone 11 并完成真实局域网 1V1 联调，证据 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`。

## iOS 独立 Release 配置 QA IPA

```bash
WARFIRE_IOS_LOCAL_ONLY=1 ./tools/build_ios_release_qa_ipa.sh
```

输出路径：`game/godot/build/ios/release-qa-<timestamp>/Warfire.ipa`。脚本在 `/tmp` 临时工程副本注入 Development 签名和 `application/export_method_release=1`，由 Godot `--export-release` + Xcode `Release` 构建，校验 codesign、Bundle ID/版本、arm64、Development Profile 与旧宿主残留；不修改跟踪的 `export_presets.cfg` 或正式发布签名。

归档的 0.2.1 Release 配置 QA IPA：`game/godot/build/ios/release-qa-20261215-232751/Warfire.ipa`，SHA-256 `0dae65cca920bc475ffa909a666d8005abe811098d360d3c622da74c475ee7d0`（`com.warfire.game`、`0.1.0 (1)`，Apple Development 签名，**不是正式发布包**）。已完成 fresh uninstall 后安装与自动验证：大厅无“退出 App”按钮、旧退出区域点击无响应、QA flag/环境变量与 iOS 文件桥变量不生效、进入实战并退出返回大厅正常，证据 `~/.warfire/smoke/p1-ios-release-qa-20261215/EVIDENCE.md`。2026-12-16 阶段 4 已对 iPhone 11 fresh uninstall 后恢复安装该 Release QA 包，冷启动停在正常大厅，证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`；真实手指系统手势退出待项目负责人确认。

从旧 hybrid/uni-app 包切换时必须 fresh uninstall，避免残留的 `Documents/uni-app-x` 缓存导致黑屏：

```bash
xcrun devicectl device uninstall app --device <iPhone-UDID> com.warfire.game
```

大厅“退出 App”在 iOS Debug QA 允许通过“退出游戏 / 确认结束 App 进程？ / 取消 / 确定退出”二次确认后结束 QA 进程；iOS Release 隐藏该按钮并保留系统手势退出。比赛内退出只返回 Godot 大厅，不结束 App。正式 Bundle ID、发布签名和 App Store 配置在发布阶段另行确定。

## 联机会话

开发期 ENet 联机会话可通过环境变量或已忽略的 `game/godot/network_session.local.json` 注入；桌面/设备正常流程从 Boot 的“联机对战”进入大厅与房间，开局后由客户端写入应用私有 `user://network_session.json` 再切换 Battle；Battle 读取后立即消费文件，返回/结束时再次清理。无配置时默认仍是本地 AI 模式，短时 Join Ticket 禁止提交到仓库；进入单机前也会清理残留网络会话。

## P2 客户端联机大厅、房间 UI 与 Battle 重连（阶段 4–6）

Godot 客户端在 `WarfireBackendConfig`、`WarfireBackendSession`、`WarfireBackendClient` 与可注入 HTTPRequest transport 之上新增 Boot 联机大厅面板；默认“单人游戏”入口、AI 难度与离线体验保持不变，首次选择“联机对战”才加载联机 UI 并发起请求。

- 后端地址通过 `WARFIRE_BACKEND_BASE_URL`
- 大厅显示游客身份/后端地址，支持开放房间刷新/加入、从 `ContentRegistry` 动态读取地图名称创建房间、1V1–4V4 席位选择（默认 1V1）、准备/取消准备、离开与房主开始。席位与地图出生点容量联动：十字路仅可选 1V1，大战前线可选 1V1–4V4；不支持席位禁用并显示提示，后端创建/开局双重校验 `MAP_SLOTS_UNSUPPORTED`。
- “资料 / 战绩”入口位于联机大厅 browser 页：显示游客昵称/玩家 ID，支持修改昵称并同步 `user://backend_session.json`，最近比赛卡片显示胜/负/平/进行中、地图名、日期、房间码与队伍席位；空态/加载中/加载失败重试/未配置后端离线态均不阻塞单人与返回大厅。`get_match`/`list_my_matches` 逐字段严格校验并保留取消、代际与防重复提交。
- 房间页轮询在离开、返回单人、切后台和节点销毁时停止；房主离开后的新房主/关闭状态通过轮询刷新。用户房间操作会在在途轮询完成后发起，避免与单请求 transport 冲突产生 `NETWORK_REQUEST_BUSY`。房主 start 响应与其他成员 `join-ticket` 均经协议/地图/Catalog Hash 校验后写入 `user://network_session.json` 再进入 Battle，Battle `_ready()` 读取后立即消费；进入单机前也清理残留文件。
- 联机 Battle 在配置含 `room_id` 时通过控制面 `GET /rooms/{roomId}/join-ticket` 获取新票自动重连；每次重连使用鲜票，最多 6 次/60 秒退避；校验 AUTH/快照/Tick/身份后应用 `RESYNC_RESPONSE`，断线未确认命令标记 `RECONNECTED_UNKNOWN` 且不重放。`MATCH_END`、退出和节点销毁清理会话、`NetworkRuntime`、全局 peer 与重连控制面客户端；网络模式隐藏本地“再来一局”。
- `user://backend_session.json` 保存开发游客会话，`user://network_session.json` 仅作短时 Battle 交接；`accessToken`、`joinTicket` 与 Authorization 不写日志、不提交仓库；401 会清理会话并最多重建一次游客身份。
- 测试：`run_backend_client_tests.gd` **218 项**、`run_online_lobby_tests.gd` **168 项**、`run_lobby_tests.gd` **71 项**、`run_battle_network_client_tests.gd` **105 项**、`run_battle_network_lifecycle_tests.gd` **56 项**通过；`tools/ci.sh --full` 为 `CI FULL PASSED`，字体 `586 chars / 146264 bytes`，Maven 20 项（含 Match Query 8 项），并连续通过 Network/Weak Network/4V4/Spectator/Backend dev/Backend 4V4、真实本机双 UI 与 `BACKEND MATCH QUERY SMOKE PASSED`。2026-12-16 真实 LAN 证据：iPhone 11 + 桌面 1V1 `phase1-1v1/EVIDENCE.md`、iPhone 11 + 7 个本机 Boot/Battle UI 驱动 4V4 `p2p3-4v4-lan-20261216/EVIDENCE.md`；比赛详情/战绩/资料面板真实后端桌面联调 `REAL_BACKEND_PROFILE_CHECK_PASSED checks=17` 与截图见 `~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`；本机弱网代理证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`。本机回环、混合 4V4 与桌面自动 QA 不替代 Android 真机、8 台物理设备、移动端资料面板排版或真机弱网验收。详见 [P2_CLIENT.md](docs/testing/P2_CLIENT.md) 与 [P2_NETWORK.md](docs/testing/P2_NETWORK.md)。

## 必读文档

- `AGENTS.md`：项目宪法与架构不变量
- `Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md`：总体技术蓝图
- `docs/adr/0013-godot-complete-client.md`：Godot 完整客户端 App 决策
- `docs/INDEX.md`：按任务查找必读规范
- `docs/ENVIRONMENT.md`：开发机、工具链与当前环境状态
- `docs/BUILD_SIGNING.md`：Android/iOS 独立构建与签名
- `docs/gameplay/GAMEPLAY_SPEC.md`、`docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`：玩法与输入规范
- `docs/testing/QUALITY_GATES.md`：本地质量门禁与分层
- `docs/testing/P1_ACCEPTANCE_REPORT.md`：P1 可体验版收官验收、AI 三档矩阵与 Android/iOS 0.2.1 证据汇总
- `docs/testing/P2_CLIENT.md`：P2 客户端控制面（含比赛详情/我的战绩/资料同步）、联机大厅/房间/资料战绩 UI、Battle 重连/清理、会话/错误映射与 fake-transport 回归
