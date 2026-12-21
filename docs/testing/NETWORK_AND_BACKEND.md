# NETWORK_AND_BACKEND：联机、控制面与后端验证

> **M0 状态（2026-12-21，TRANSITIONAL / LEGACY）：** 本文当前联机路径为 P1 过渡：Godot Headless 权威 + Spring Boot 控制面 + ENet/UDP + 20 Tick/s、旧 1V1–4V4/8 人 Legacy 房间与 LAN/重连。TARGET 为 Java 21 + Netty + WSS/TLS + Protobuf、纯 Java Simulation Core、30 Tick/s/15 Hz 初始测试基线，见 [ADR-0015](../adr/0015-server-target-and-p1-transition.md)；P1 后单独迁移，未验证不删除旧系统。旧 4V4/多真机结果仅历史/回归，当前事实以 [STATUS.md](../STATUS.md) 为准。

**级别：MUST**（联机/后端相关任务的现行规范入口）
本文件合并原 `P2_CLIENT`、`P2_NETWORK`、`P3_4V4_NETWORK`、`BACKEND_SMOKE`、`GAME_SERVER_AGENT` 中仍然有效的规定，去除重复历史流水。当前安装状态、证据结论和未完成项以 [docs/STATUS.md](../STATUS.md) 为准；历史原文见 [docs/archive/INDEX.md](../archive/INDEX.md)。

## 1. 权威与安全不变量

- P1 过渡的唯一权威模拟位于 Godot Headless；Spring Boot 只处理游客身份、资料、房间/席位、Join Ticket、比赛目录和回放元数据，不得计算资源、移动、伤害、视野或结果。TARGET 改为纯 Java Simulation Core（Java 21/Netty），客户端与业务服务仍不得复制战斗规则（ADR-0015）。
- 默认入口保持离线单人；“联机对战”由用户主动进入。未配置后端或后端不可达时 fail-closed，不崩溃、不自动联机，不阻塞单人和返回大厅。
- 当前只实现开发游客登录，不是正式账号体系。访问 Token、Join Ticket、`WARFIRE_JOIN_TICKET_SECRET`、`~/.warfire/dev.env`、Authorization 和响应正文禁止写入仓库日志或证据。
- 原始访问 Token 只在创建游客身份时返回一次；Redis 只保存 Token 的 SHA-256 键。Join Ticket 只返回当前认证玩家，不向他人泄露。
- 后端地址不得硬编码。优先级固定为：`WARFIRE_BACKEND_BASE_URL` → `user://backend_config.json` → 忽略入库的 `game/godot/backend.local.json`。只接受合法 `http/https` URL；非法环境变量直接失败，不回退旧配置。
- 客户端日志只记录方法、路径、HTTP 状态和稳定错误码，不记录 `accessToken`、`joinTicket`、Authorization、响应正文或密钥。

## 2. 控制面契约

OpenAPI 当前契约为 `contracts/http-openapi.yaml`（OpenAPI 3.1.0 / API 0.6.0），端点范围：

- `POST /api/v1/auth/guest`
- `GET|PATCH /api/v1/profile/me`
- `GET|POST /api/v1/rooms`
- `GET /api/v1/rooms/{roomId}`
- `POST /api/v1/rooms/{roomId}/join|leave|ready|start`
- `GET /api/v1/rooms/{roomId}/join-ticket`
- `GET /api/v1/rooms/{roomId}/spectator-ticket`（接口已备，观战 UI 未接入）
- `GET /api/v1/matches/{matchId}`
- `GET /api/v1/players/me/matches?limit=N`
- `GET /api/v1/matches/{matchId}/replay`

接口级边界：

- 客户端逐字段严格校验成功响应；缺失字段、错误类型或非法枚举 fail-closed 为 `BACKEND_RESPONSE_INVALID` / `BACKEND_RESPONSE_JSON_INVALID`，不把未知响应当成功。
- Bearer 认证失败时清理本地会话并最多重建一次游客身份；第二次 `401` 返回 `AUTH_UNAUTHORIZED`。
- 历史列表默认 20 条、范围 1–100、倒序，按认证主体查询，不接受客户端 `playerId` 覆盖。
- 比赛详情对非参与者返回 403 `MATCH_PARTICIPANT_REQUIRED`，不存在返回 404 `MATCH_NOT_FOUND`；不得暴露 `rng_seed`、`stats_json`、房间服务器端点、`object_key`、`storage_provider` 等内部字段。
- 观战票据仅房间处于 `IN_MATCH` 后可签发；未开局返回 409。
- 后端统一错误体为 `{"error":"<CODE>","message":"<CODE>"}`；客户端映射稳定错误码和中文文案，未知业务码为 `BACKEND_UNKNOWN_ERROR`，不直接展示原始 message。

## 3. 房间、席位与开局交接

- 启动大厅不发起网络请求；进入“联机对战”才懒加载 `WarfireBackendClient`。
- P1/LEGACY 地图来自旧 `ContentRegistry`，席位按旧地图 `player_spawns` 与后端 `game_map.max_slots_per_team` 双重校验（十字路 1V1、大战前线旧 1V1–4V4）；超限返回 `MAP_SLOTS_UNSUPPORTED`。TARGET 采用 C v1.2 新地图/模式配置与 3V3 正式标准，旧 4V4 不再作为新版容量承诺（ADR-0016/0020）。
- 房间页轮询在离开、返回单人、切后台和节点销毁时停止并取消请求。用户房间操作等待在途轮询完成后再发起，避免单请求 transport 产生 `NETWORK_REQUEST_BUSY` 误报。
- 房主使用 `StartMatchResponse`，其他成员调用 `GET .../join-ticket`。双方都必须校验 room/match/map/port/协议/Catalog Hash，再写入 `user://network_session.json` 并切换 Battle；Battle `_ready()` 读取后立即消费，进入单人或返回大厅时再次清理。
- 联机会话输入来源固定为环境变量、`user://network_session.json`、忽略入库的 `res://network_session.local.json`；票据和会话文件不得提交 Git。
- 当前快照仍为全量 JSON；尚未实现 Delta、分片、压缩、拥塞控制或客户端带宽预算。

## 4. 权威开局与 Battle 重连

```text
创建/加入/准备/开始房间
→ 生成不可变 Match/Roster 与独立 Join Ticket
→ 客户端写入一次性网络会话
→ Headless 加载可信 Match/Roster
→ HELLO + 全部人类 MATCH_READY
→ Tick 0 + 权威快照
```

- Match 必须锁定地图三哈希、Catalog Hash、RNG Seed、协议/模拟/规则版本；`game_map.content_catalog_hash`、Headless 本地 Registry 与 Join Ticket 必须一致，否则拒绝创建、启动或认证。
- 每张 Join Ticket 绑定 Match、Player UUID、Team、Role、Nonce、过期时间和 Catalog Hash；每次重连必须重新获取新鲜票据。
- 所有人类发送 `MATCH_READY` 后才推进首个 Tick；命令身份由认证连接决定，payload 中的 `player_id`/`owner_id` 被移除。
- 快照按当前视野过滤。观战票据独立于 Room Roster，默认 60 秒延迟完整视图；观战者发送 `MATCH_READY` 或 `COMMAND` 返回 `SPECTATOR_READ_ONLY`，不计入 Ready 集合，不影响开局。
- Headless 绑定 `WARFIRE_SERVER_BIND_IP`（默认 `0.0.0.0`；IPv6 Smoke 可设 `::`）。
- `WarfireBattleNetworkClient` 实现有界重连：最多 6 次、总截止 60 秒、阶梯退避；校验 AUTH/快照/Tick/身份/协议/内容/对局，成功后应用 `RESYNC_RESPONSE`；身份或版本不匹配 fail-closed。
- 断线时未确认命令不自动重放，逐个以 `RECONNECTED_UNKNOWN` 结束；网络模式隐藏本地“再来一局”，不写本地回放；`MATCH_END`、退出和节点销毁时幂等清理会话、重连器、`/root/NetworkRuntime` 与全局 peer。
- 当前断线规则（ADR-0014 已批准：方案 C，保留至比赛结束）：90 秒 / 1800 Tick 宽限内允许鲜票重连；超过窗口只拒绝本人重连，席位、单位、建筑、主基地、资源、生产/研究队列与世界状态保留至比赛结束；无 AI 托管、判负、席位释放或中途替补。断线期间不接收新命令；断线前已接受/已排队的移动、攻击、采集、生产、研究命令继续由权威 Simulation 执行，队列结束后兵力/农民原地待命；未确认命令不重放。正常胜负与时限结算继续，启动前断线不计入比赛内 90 秒。

## 5. 验证入口

按改动范围选用最小集合，不默认每次跑全量。所有命令在仓库根目录执行，详细测试分层见 [QUALITY_GATES.md](QUALITY_GATES.md) 与 [REGRESSION_TESTS.md](REGRESSION_TESTS.md)。

- 客户端配置/DTO/房间/重连脚本测试：`run_backend_client_tests.gd`、`run_online_lobby_tests.gd`、`run_battle_network_client_tests.gd`、`run_battle_network_lifecycle_tests.gd`（由 Godot headless 执行）。
- 本机权威链路 Smoke：`tools/run_network_smoke.sh`、`tools/run_network_roster_smoke.sh`、`tools/run_battle_network_smoke.sh`、`tools/run_network_spectator_smoke.sh`、`tools/run_network_4v4_smoke.sh`、`tools/run_backend_4v4_smoke.sh`、`tools/run_online_ui_lan_smoke.sh`。
- 本机 UDP 弱网代理：`tools/run_weak_network_smoke.sh`（固定延迟/抖动/丢包/重复包；仅本机回环，不是真机弱网）。
- 后端测试：`backend/spring-app/mvnw -f backend/spring-app/pom.xml test`；`tools/run_backend_dev_smoke.sh` 依赖 `~/.warfire/dev.env`、PostgreSQL、Redis 和 Agent，执行前确认环境已准备好。
- 地图三哈希与内容校验：`tools/compute_map_hashes.py`、`tools/test_map_hashes.py`、`tools/validate_content_pack.py`；新增 MapDefinition 字段必须明确归类，不得静默跳过哈希分类。
- 完整链路门禁：仅跨模块/高风险联机、协议、权威模拟或发布候选使用 `tools/ci.sh --full`，并记录精简结果/日志路径。

## 6. 当前限制与证据

当前尚未验收或未实现：8 台物理设备 4V4、Android 真机完整联机最新状态、真机弱网/带宽/拥塞矩阵、观战 UI 与 OSS/CDN 分发、已探索但当前不可见的完整迷雾记忆、生产级多实例 Agent（服务发现、Token 轮换、审计、指标、崩溃回收、端口池治理）。详细状态与未完成项只维护在 [STATUS.md](../STATUS.md)。

本机证据目录索引（仅引用，不复制流水）：

- `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`：iPhone 11 + 桌面真实 LAN 1V1（自动注入）。
- `~/.warfire/smoke/p2p3-4v4-lan-20261216/EVIDENCE.md`：1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动（不是 8 台物理设备）。
- `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`：本机回环 UDP 故障代理。
- `~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`：资料/战绩面板真实后端桌面联调。
- `~/.warfire/smoke/p2p3-4v4-three-devices-20261216-final/`：最新三真机 + 5 本机 UI 尝试，**无最终 `EVIDENCE.md`，未通过**，仅作本机待办证据。
