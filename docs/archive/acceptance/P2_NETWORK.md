# P2 Headless 网络与控制面验收

> 更新时间：2026-12-16
> 状态：1V1、4V4 与 Headless 延迟观战闭环已打通；本机 Agent 自动开服已接入；P2-A 控制面 API/游客会话、P2-B Boot 联机大厅/房间 UI、P2-C 正式 Battle 重连/清理与 P2-D 比赛详情/我的战绩/资料面板已实现（客户端回归 218 + 168 + 71 + 105 + 56 项）。2026-12-16 完成本机双 UI、iPhone 11 + 桌面真实 LAN 1V1、1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动的真实 LAN 4V4、真实后端资料/战绩桌面闭环，以及可复现本机 UDP 延迟/抖动/丢包/重复包代理回归；Android OPPO PFVM10 当前 adb 已连接、Wi-Fi radio 开启但未关联（无 IP/默认路由）且历史 ColorOS 安装安全验证阻塞未联调；8 台物理设备、真机弱网质量、生产多实例 Agent、观战 UI 与移动端联机体验仍未完成。

## 1. 当前范围

- 独立 Godot Headless ENet Server 运行唯一权威 `WarfireSimulationRunner`；Java 和客户端不复制战斗规则。
- Spring Boot 提供游客鉴权、个人资料、Room 创建/加入/离开/准备/开始、地图目录校验和 Join Ticket 签发。
- Room 开局生成不可变 Match 记录，锁定地图三哈希、内容 Catalog Hash、RNG Seed、协议/模拟/规则版本。
- 每个玩家只获得自己的短时 Join Ticket；票据绑定 Match、Player UUID、Team、Role、Nonce、过期时间和内容 Catalog Hash。
- Headless Server 从可信 Match JSON 载入 Human/AI Roster，按票据 Player UUID 查找 Simulation Player/Team；不再把所有票据硬编码成 Player 1。
- Headless Server 显式使用 `WARFIRE_SERVER_BIND_IP`（默认 `0.0.0.0`）设置 ENet Bind IP，避免 Linux 上默认落到 `udp6` 通配地址导致 IPv4 客户端不可达；IPv6 Smoke 可设为 `::`。
- 双方连接且主动发送 `MATCH_READY` 后才推进首个 Tick，避免客户端仍在加载时开局。
- 客户端命令只按已认证连接绑定身份执行；payload 中的 `player_id`/`owner_id` 被删除。
- 快照按当前视野过滤，不发送视野外敌方主基地、敌方资源/科技/生产队列。
- 观战票据独立于 Room Roster；观战者不影响 Ready/开局，只接收默认 60 秒延迟的双方完整视图，Ready 与 Command 均被只读拒绝。
- 断线后席位保留；90 秒（1800 Tick）内允许鲜票重连，服务端换绑 Peer 后发送全量 `RESYNC_RESPONSE`。超过窗口后的托管/退出/判负规则由 ADR-0014 待批准冻结，不得在 Java 或客户端复制规则。
- `Battle.tscn` 支持两种模式：
  - 默认本地单机 + AI，保证离线可体验；
  - 检测到联机会话配置后，切换为 Headless Snapshot 驱动和远端命令 ACK，不推进本地 Simulation。

## 2. 权威开局链路

```text
POST /api/v1/rooms
  -> POST /api/v1/rooms/{id}/join
  -> POST /api/v1/rooms/{id}/ready
  -> POST /api/v1/rooms/{id}/start
       -> game_match + game_match_player
       -> caller Join Ticket
  -> GET /api/v1/rooms/{id}/join-ticket
       -> other member Join Ticket
  -> Boot 联机大厅校验票据并写入 user://network_session.json
       -> Battle.tscn
  -> Headless Server loads Match/Roster JSON
  -> HELLO + MATCH_READY for every human
  -> Tick 0 + authoritative snapshots
```

当前开发期已提供本机 Game Server Agent：Room Start 通过私有 Agent API 分配 UDP 端口、生成只读 Match 配置并启动/监管 Headless 进程；未配置 Agent 时保留静态地址回退。正式环境需要在该安全边界上加服务发现、Token 轮换和进程指标。

## 3. 地图与内容锁定

- `tools/compute_map_hashes.py` 计算 `logical_map_hash`、`presentation_hash`、`map_root_hash`。
- 哈希字段采用封闭分类：未登记的新 MapDefinition 顶层字段会使工具失败，必须明确归类后才能生成新哈希。
- `game_map.content_catalog_hash` 与当前 `WARFIRE_CONTENT_CATALOG_HASH` 不一致时，Room 创建/开局被拒绝。
- Headless Match JSON 的内容 Catalog Hash 与本地内容 Registry 不一致时，服务器拒绝启动。
- Join Ticket 同时绑定内容 Catalog Hash，客户端内容不一致时认证失败。

## 4. 自动验证

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_simulation_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_battle_integration_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_join_ticket_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_protocol_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_network_snapshot_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_online_lobby_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_battle_network_client_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_battle_network_lifecycle_tests.gd

./tools/run_network_smoke.sh
./tools/run_weak_network_smoke.sh
./tools/run_network_roster_smoke.sh
./tools/run_network_spectator_smoke.sh
./tools/run_battle_network_smoke.sh
./tools/run_online_ui_lan_smoke.sh

cd backend/spring-app && ./mvnw test
cd ../.. && ./tools/run_backend_dev_smoke.sh

cd tools && python3 test_map_hashes.py
```

## 5. 当前结果

- Simulation：65 项通过。
- Battle UI/命令集成：100 项通过，含时限平局结果层、编队、操作栏、命令目标反馈、四时代 UI 与科技树时代前置按钮状态。
- Time Limit：24 项通过，含快照字段、基地数量/生命比例/军事价值裁决、平局和后端 Draw 回调。
- Join Ticket：7 项通过。
- Protocol：12 项通过，含 `MATCH_READY`。
- Snapshot/Applier：17 项通过，含玩家视野、观战完整视图、快照重建与 Catalog 篡改拒绝。
- 命令事件路由：7 项通过，覆盖应用期拒绝、重连后当前 peer 路由、command_id 保留、映射清理与观战不接收私有事件。
- 单客户端 ENet：14 项通过，含换票重连、`RESYNC_RESPONSE` 和重连后事件路由回归。
- 双 Roster 客户端：各 19 项通过，分别认证 Player 1/Team 1 与 Player 2/Team 2；己方命令 ACK、越权命令拒绝，并验证 `BUILD` 提交 ACK 成功但应用期占用失败时收到带 `command_id` 的私有 `GAME_EVENT`。
- 观战客户端：21 项通过；认证为 `SPECTATOR`、`player_id=0/team_id=0`，Ready 与命令均被 `SPECTATOR_READ_ONLY` 拒绝，接收双方完整延迟快照且不影响比赛开局，并显式确认收不到玩家私有 `COMMAND_REJECTED` 事件。
- Battle Remote QA：真实 `BattleController` 接入双人服务器，收到权威快照并成功提交采集命令；应用期拒绝通过私有 `GAME_EVENT` 映射为玩家可见状态。
- Spring Boot Maven：20 项通过（含 Match Query 8 项：比赛详情参与者/403/404/401、RUNNING/ENDED/平局、回放元数据、历史列表排序/limit/空列表，以及 OpenAPI ErrorResponse 业务错误映射回归）。
- P2-A/B/C/D Godot 客户端：`run_backend_client_tests.gd` 218 项、`run_online_lobby_tests.gd` 168 项、`run_lobby_tests.gd` 71 项、`run_battle_network_client_tests.gd` 105 项、`run_battle_network_lifecycle_tests.gd` 56 项通过；覆盖游客会话、401 恢复、地图出生点容量与席位联动、房间列表/创建/加入/准备/离开/开局票据交接、轮询清理与在途轮询等待、资料 GET/PATCH 与会话同步、比赛详情/我的战绩严格校验与 limit 边界、最近比赛/空态/失败重试/离线态、单人隔离、鲜票换票重连、RESYNC 恢复、重连上限、MATCH_END/退出清理与网络 UI 结果层。历史证据见 `~/.warfire/smoke/p2-client-control-api-20261216/`、`p2-client-lobby-ui-20261216/`、`p2-client-lan-20261216/`、`map-slot-capacity-20261216/`、`p2p3-real-device-lan-20261216/phase1-1v1/`、`p2p3-4v4-lan-20261216/`；比赛详情/战绩/资料面板证据见 `~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`。
- P2-D 真实控制面联调：`tools/run_backend_dev_smoke.sh` 新增参与者详情 200、非参与 403、不存在 404、历史 `limit=1/0` 边界，输出 `BACKEND MATCH QUERY SMOKE PASSED`；桌面真实 Boot UI + `WarfireBackendClient` 经真实 Spring Boot/PostgreSQL/Agent 完成 17 项检查（资料 GET/PATCH 会话同步、RUNNING/ENDED WIN 详情、`list_my_matches`、资料 UI 历史卡片与昵称保存），截图 `profile-empty.png`、`profile-history-win.png`、`profile-nickname-saved.png`，`REAL_BACKEND_PROFILE_CHECK_PASSED checks=17`。
- 4V4 真实 LAN 验收（2026-12-16）：1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动进程（隔离 `user://`，1 owner + 6 member，`--headless`），房间 `EF8AEA31`、`map.warfire_grand_frontier`、`slotsPerTeam=4`；8/8 成员、4/4 队伍，Server `players=8 humans=8`、8 AUTH/READY、`MATCH_START connected_humans=8`；7 桌面客户端命令 `accepted=true`，iPhone 采集命令食物 300→490→770，owner 鲜票重连/重连后命令通过，全部返回大厅。该拓扑**不是 8 台物理设备**。
- 本地 UDP 弱网回归（2026-12-16）：`tools/udp_fault_proxy.py` + `tools/run_weak_network_smoke.sh` 以 `delay=35ms`、`jitter=15ms`、每方向每 17 包丢 1、每 19 包复制 1、`seed=20261216` 代理真实 ENet；归档运行 `~/.warfire/smoke/p2p3-weak-network-20261216/proxy-run/proxy-stats.json` 统计 `received=174 forwarded=173 dropped=9 duplicated=8 delayed=173 max_queue=11`（固定丢包/复制规则一致，包总数随调度会有小幅差异），客户端完成初始票认证、鲜票重连、重连前后各 1 条 `MOVE` 且每条仅 1 次 accepted ACK；服务端 `MATCH_START`、重连 AUTH 与 `SHUTDOWN` 正常。`run_battle_network_client_tests.gd` 105 项补充重复 ACK 忽略断言；`run_battle_network_lifecycle_tests.gd` 56 项覆盖 MATCH_END/退出清理。证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`。这是本机回环工具，不是手机真机弱网验收。
- Android 联机构建门禁：`game/godot/export_presets.cfg` 已设置 `permissions/internet=true`，`tools/build_android_debug_apk.sh` 通过 `aapt dump permissions` 强制断言 `android.permission.INTERNET`；历史 `lobby-20261215-173501` APK 缺少该权限，不得用于联机；新 LAN APK `lan-20261216-140000` 已构建；OPPO PFVM10 当前 adb 已连接、Wi-Fi radio 开启但 `wlan0` 未关联（无 IP/默认路由）且历史 ColorOS 安装安全验证阻塞，未完成 Android 真机 LAN 联调。
- 真实 PostgreSQL/Redis Smoke：Room 创建/加入/双人准备/开局、两张独立票据和 HMAC 校验通过。
- Agent Smoke：Token 鉴权、Match 校验、端口分配、进程 `RUNNING`、停止和状态查询通过。
- 完整链路 Smoke：Spring Boot → Game Server Agent → Headless Server；Agent 签发的两张 PLAYER 票据与一张 SPECTATOR 票据被 Server 接受，双玩家完成 Ready/Tick/命令授权，观战者完成延迟完整视图与只读拒绝检查。
- P3 4V4 基线：`run_grand_frontier_tests.gd` 29 项通过；直接 8 客户端和 Backend 4V4 全链路均通过。
- Flyway：V1–V11 已真实应用；V10 将地图 Catalog 刷新到内容 `0.2.1`（`sha256:c516d5d1...d1913`）；V11 为 `game_map` 增加 `max_slots_per_team`（十字路 1、大战前线 4），创建/开局对超容量席位返回 `MAP_SLOTS_UNSUPPORTED`。

## 6. 本机联机会话配置

开发版 `Battle.tscn` 检测以下任一来源：

1. 环境变量：`WARFIRE_JOIN_TICKET`、`WARFIRE_MATCH_ID`、`WARFIRE_MAP_ID`、`WARFIRE_SERVER_HOST`、`WARFIRE_SERVER_PORT`；
2. `user://network_session.json`（P2-B 房间 UI 开局交接写入；Battle `_ready()` 消费后立即清理，返回大厅/结束时再次幂等清理）；
3. `res://network_session.local.json`。

后两种文件包含短时票据，已加入 `.gitignore`，禁止提交。配置结构：

```json
{
  "match_id": "uuid",
  "map_id": "map.warfire_crossroads",
  "server_host": "192.168.1.20",
  "server_port": 17777,
  "join_ticket": "base64url.payload",
  "room_id": "uuid",
  "protocol_version": 1,
  "content_catalog_hash": "sha256:..."
}
```

`room_id`、`protocol_version`、`content_catalog_hash` 为 P2-B/P2-C 交接可选字段；存在 `room_id` 且控制面可达时，Battle 通过 `GET /rooms/{roomId}/join-ticket` 获取全新短时票据重连；旧环境变量/文件配置仍可首次连接但无票据刷新能力。无配置时保持本地单机模式，不因联机开发影响离线可玩版本。

## 7. 剩余门禁

- 将当前本机 Agent 扩展为私网多实例 Agent：服务发现、Token 轮换、审计、指标、崩溃回收与端口池治理。
- 4V4 地图、八席位 Room、本机 Agent 与 8 客户端 Headless 网络基线已通过；2026-12-16 1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动的真实 LAN 4V4 已通过；8 台物理设备、Android 真机、队伍协同体验和网络质量压测尚未完成。
- 2026-12-16 阶段 4 已对 iPhone 11 fresh uninstall 后恢复安装 Release 配置 QA IPA `0dae65cc...`，冷启动正常大厅（证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`）；LAN Debug QA IPA `bd991ee...` 与真实 LAN 1V1 证据保留归档。CoreDevice HID/桌面驱动属自动注入，不写成真实手指通过；Android 真机仍因 Wi-Fi 未关联/历史安装安全验证阻塞未联调。
- 本机 UDP 故障代理已覆盖丢包、重复包、延迟与抖动；二进制协议、Delta Snapshot、分片、拥塞控制、带宽限速/预算和真机弱网体验仍待验收。
- 完整“已探索但当前不可见”迷雾记忆；观战仅完成 Headless 延迟流，尚无观战 UI、带宽预算和真机验收。
- P2-C/D 本机闭环、iPhone 11 + 桌面真实 LAN 1V1、1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动 4V4、桌面真实后端资料/战绩流程与本机 UDP 弱网代理回归已完成（重取 join-ticket、RESYNC 恢复、网络 UI、MATCH_END/退出清理、堵截旧票/重复命令、比赛详情/战绩/资料面板、重复 ACK 忽略）；8 台物理设备、Android 真机、多真机 UI 排版与真机弱网矩阵仍需另行验收。
- 断线超时后的托管/退出/判负规则见 `docs/adr/0014-disconnect-timeout-policy.md`（提议，待项目负责人批准）；批准前保持当前 1800 Tick 重连窗口与超时后保留至结束的实现，不在 Java/客户端复制规则。
