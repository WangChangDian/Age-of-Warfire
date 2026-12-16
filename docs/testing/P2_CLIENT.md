# P2 客户端联机与控制面 API

> 更新时间：2026-12-16
> 当前阶段：**P2-A 控制面基础层、P2-B 联机大厅/房间 UI、P2-C 联机 Battle 闭合与重连、P2-D 比赛详情/我的战绩/资料面板均已实现**；2026-12-16 完成 iPhone 11 + 桌面 Boot/Battle UI 真实 LAN 1V1、1 台 iPhone + 7 个本机 Boot/Battle UI 驱动的 4V4 LAN（自动注入）、本机 UDP 延迟/抖动/丢包/重复包弱网回归，并修复 Android INTERNET 权限、房间轮询竞争与过期文案；Android OPPO 当前 Wi-Fi 未关联且历史 ColorOS 安装安全验证阻塞，8 台物理设备与真机弱网仍待后续。

## 1. 范围与边界

- Godot 客户端新增独立的控制面 API 层；不复制权威模拟、战斗、经济、时代、视野或匹配规则。
- 默认入口仍是离线单人 AI 对战。未配置后端或后端不可达时，客户端不崩溃、不自动进入联机，离线单人不受影响。
- 当前 API 地址不写死在代码中，只从环境变量或本地配置文件读取；不得把局域网/生产地址或凭据提交到仓库。

## 2. 后端地址配置

优先级固定为：

1. 环境变量 `WARFIRE_BACKEND_BASE_URL`；
2. 忽略入库的本地 `user://backend_config.json`；
3. 忽略入库的 `res://backend.local.json`（工作区路径 `game/godot/backend.local.json`）。

本地文件只接受对象 `base_url` 字段：

```json
{
  "base_url": "http://127.0.0.1:8080"
}
```

- 仅允许 `http://` / `https://`，校验主机、可选端口 `1..65535`、可选路径前缀和 URL 长度；不接受 userinfo、query、fragment、空白或 `//` 路径。
- 缺失配置返回 `BACKEND_NOT_CONFIGURED`；非法 URL 或非法文件返回稳定错误码并 fail-closed，不回退到其他来源。
- 环境变量优先于文件；非法环境变量直接失败，避免静默使用旧配置。
- `game/godot/backend.local.json` 已加入 `.gitignore`；`user://backend_config.json` 位于应用私有目录，不提交。

## 3. 游客会话与凭据边界

- `WarfireBackendSession` 将 `playerId`、`nickname`、`accessToken` 保存到应用私有 `user://backend_session.json`（仅开发本地，不入库）。
- 提供 `restore` / `reset` / `clear`；恢复时严格校验 UUID、昵称和 token 字段类型，非法文件 fail-closed。
- 受保护请求收到 `401` 时先清理本地会话，再最多重建一次游客身份并重试原请求；第二次 `401` 直接返回 `AUTH_UNAUTHORIZED`，不会无限重试。
- 客户端日志只记录方法、路径、HTTP 状态或稳定错误码；**不记录 accessToken、joinTicket、Authorization 头、响应正文或本地密钥**。`joinTicket` 仅用于应用私有 `user://network_session.json` 的 Battle 交接，不写日志、不写入文档或仓库。

## 4. 控制面 HTTP 客户端

- 模块：`WarfireBackendConfig`（配置）、`WarfireBackendSession`（游客会话）、`WarfireBackendClient`（控制面调用）、`WarfireBackendTransport`（可注入 transport 抽象）、`WarfireBackendHttpTransport`（Godot `HTTPRequest` 实现）。
- 使用异步 `HTTPRequest`；单请求超时、取消和网络错误均有稳定错误码。取消会立即结束等待并清理本次请求，不阻塞 UI 或场景切换。
- 支持 fake transport 注入，headless 测试完全不依赖真实后端。
- 严格按 `contracts/http-openapi.yaml` 校验成功响应字段与类型，覆盖：
  - `POST /api/v1/auth/guest`（`201`）
  - `GET/PATCH /api/v1/profile/me`
  - `GET/POST /api/v1/rooms`
  - `GET /api/v1/rooms/{roomId}`
  - `POST /api/v1/rooms/{roomId}/join|leave|ready|start`
  - `GET /api/v1/rooms/{roomId}/join-ticket`
  - `GET /api/v1/rooms/{roomId}/spectator-ticket`（接口/DTO 已备，暂不接 UI）
  - `GET /api/v1/matches/{matchId}`（参与者比赛详情；严格校验房间/地图锁定快照、结果、玩家摘要与回放元数据；不返回内部字段）
  - `GET /api/v1/players/me/matches?limit=N`（当前认证玩家历史摘要，默认 20、范围 1–100、倒序）
- 缺失字段、错误类型、无效 JSON、无效 UUID/端口/Catalog Hash、错误枚举均 fail-closed 为 `BACKEND_RESPONSE_INVALID` / `BACKEND_RESPONSE_JSON_INVALID`，不静默补默认值。

## 5. 联机大厅与房间 UI（P2-B）

- Boot 大厅默认保持“单人游戏”；新增“单人游戏 / 联机对战”模式入口。首次点击“联机对战”才懒加载 `WarfireBackendClient`，启动大厅本身不发起任何网络请求。
- 未配置后端时，联机面板 fail-closed 显示“未配置联机后端”，单人入口、AI 难度、退出确认与离线体验不变。
- 进入联机面板后自动 `ensure_session()`，复用/恢复游客身份；面板显示当前后端地址与游客昵称。若刷新时收到 401，控制面客户端按既有规则单次重建游客并刷新房间列表。
- 房间列表支持刷新、加入；房间创建地图选项从 `WarfireContentRegistry` 动态读取并显示本地化名称，当前两张地图的 `mapRevision` 集中配置为 1（`MAP_CATALOG_REVISIONS`），`slotsPerTeam` 支持 1–4（1V1–4V4，默认 1V1）。
- 席位与地图容量联动：客户端从地图定义的 `player_spawns` 推导每队最大连续席位，十字路仅支持 1V1、大战前线支持 1V1–4V4；不支持的席位按钮禁用并显示“该地图最多支持 NvN”提示，切换地图会钳制已选席位，提交前再次校验。后端 `RoomService` 在创建与开局阶段按 `game_map.max_slots_per_team` 双重拒绝超出容量的请求，返回 `MAP_SLOTS_UNSUPPORTED`。
- 房间页支持准备/取消准备、离开、房主开始；显示房间码、地图、模式、房主、成员/队伍/席位、准备状态及开局条件。所有异步操作有 loading/禁用/防重复提交，错误统一映射中文文案。
- 房间页定时轮询 `GET /rooms/{roomId}`；离开房间、返回单人、切后台、节点销毁时停止定时器并取消在途请求。轮询会同步房主转移、房间关闭与 `IN_MATCH` 状态。用户点击刷新/创建/加入/准备/开局/离开时，如果房间轮询请求仍在途，先等待其完成再发起新请求；请求代际在面板关闭时失效，避免单请求 transport 返回 `NETWORK_REQUEST_BUSY`。
- 开局交接：
  - 房主使用 `POST /rooms/{roomId}/start` 返回的 `StartMatchResponse`；
  - 其他成员在房间进入 `IN_MATCH` 后单独调用 `GET /rooms/{roomId}/join-ticket`；
  - 客户端校验房间/对局 ID、地图、端口、协议版本与 Catalog Hash 后，将 snake_case 会话写入 `user://network_session.json` 再切换 `Battle.tscn`；不共享、不打印票据。
- 进入单人前会清理残留 `user://network_session.json`，避免玩过联机后误入网络模式；现有 `WARFIRE_JOIN_TICKET` 环境变量入口与 QA smoke 不受影响。
- 房间 UI 与票据交接已由 `run_online_lobby_tests.gd` 96 项、真实双进程 Boot 联调，以及 **iPhone 11 + 桌面 Godot Boot/Battle UI 真实 LAN 1V1** 验证；iPhone 侧使用 CoreDevice HID 自动注入（不是真实手指），完成连网权限、加入/准备/进入 Battle/采集命令 ACK/主动返回大厅；证据 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`。Android OPPO PFVM10 当前 adb 已连接、Wi-Fi radio 开启但未关联（无 IP/默认路由）且历史 ColorOS 安装安全验证阻塞，未完成 LAN 真机联调。

## 6. 联机 Battle 闭合、重连与清理（P2-C）

- `WarfireBattleNetworkClient` 提供明确状态：`CONNECTING → AUTHENTICATING → AUTHENTICATED → LIVE`、`RECONNECTING`、`ENDED`、`FAILED`、`STOPPED`。主动 `shutdown()` 幂等终止并断开所有全局 multiplayer 信号。
- 首次连接认证后等待 `RESYNC_RESPONSE` 或 `FULL_SNAPSHOT`；认证与快照均有超时；`PING/PONG` 与 12 秒无服务器活动检测覆盖切后台恢复和半开连接。
- 重连采用有界策略：最多 6 次尝试、总截止 60 秒、指数/阶梯退避（首次立即，其后 0.5/1/2/4/5 秒）。每次重连都通过注入的票据 provider 重新请求票据，禁止复用旧票；`PLAYER_ALREADY_CONNECTED` 作为可恢复拒绝退避重试，身份/端点/协议/Catalog/对局不匹配直接 fail-closed。
- BattleController 在存在 `room_id` 时创建重连控制面客户端，调用 `ensure_session()`（恢复控制面游客身份）和 `GET /rooms/{roomId}/join-ticket`。票据刷新不打印 token/ticket。
- 客户端校验 `AUTH_RESULT` 的 role、player/team 身份、protocol、simulation version、tick rate、Catalog Hash、match_id；校验快照 envelope/`tick`/`state_hash`/viewer 身份/版本/单调 Tick，再用 `WarfireRemoteSnapshotApplier` 重建世界。重连完成应用 `RESYNC_RESPONSE` 后恢复 LIVE，清除可能过期的建造预览和输入模式，保留最后一份世界直到新快照到达。
- 断线时未确认的 `pending_commands` 不自动重放，逐个以 `RECONNECTED_UNKNOWN` 失败结果结束，防止服务端重复执行；重连恢复后新命令可继续 ACK。
- 失败/重连状态使用全屏 `联机重连中 / 联机连接失败` 覆盖层，提供“返回大厅”；重连成功自动隐藏。网络模式不显示本地“再来一局”、不写本地回放，结算层区分胜利/战败/平局并显示结束原因，退出按钮为“返回大厅”。
- `user://network_session.json` 是一次性 Battle 交接：Battle 在 `_ready()` 读取后立即清理；`MATCH_END`、主动退出、`_exit_tree()` 和返回大厅会幂等清理会话、停止重连、释放 `/root/NetworkRuntime`、全局 `multiplayer_peer` 与重连控制面客户端。进入单机前仍由 Boot 清理残留会话。
- 当前限制：本机双 Godot UI 进程回环、iPhone 11 + 桌面 Boot/Battle UI 真实 LAN 1V1、iPhone 11 + 7 个本机 Boot/Battle UI 驱动的 4V4 LAN（1 台物理设备 + 7 个 UI 客户端，不是 8 台物理设备）、桌面真实后端资料/战绩流程与本机 UDP 故障代理回归已通过；Android OPPO PFVM10 当前 adb 已连接、Wi-Fi radio 开启但未关联（无 IP/默认路由）且历史 ColorOS 安装安全验证阻塞，未完成 Android 真机联调；8 台物理设备、多真机资料/战绩 UI 排版、真机弱网/带宽矩阵仍待完成。90 秒重连窗口后的托管/判负策略见 ADR-0014（提议，待负责人批准），不得在客户端或 Java 复制规则。

## 6.1 资料/战绩与比赛历史（P2-D）

- 控制面接口：
  - `GET /api/v1/matches/{matchId}` 仅对 Bearer 认证的 `PLAYER` 参与者返回比赛、房间基础信息、锁定地图与版本、当前查看者视角结果、按队/席排序的双方玩家摘要及回放状态/元数据；非参与者 403 `MATCH_PARTICIPANT_REQUIRED`，不存在 404 `MATCH_NOT_FOUND`，非法 UUID 400；不暴露房间服务器端点、`rng_seed`、`stats_json`、`object_key`/`storage_provider`，`downloadAvailable=false`。
  - `GET /api/v1/players/me/matches?limit=N` 仅按认证 principal 返回当前玩家历史摘要，默认 20、范围 1..100，倒序；无记录返回 `200 []`，越界 400 `LIMIT_INVALID`。
- 客户端 `WarfireBackendClient` 增加 `get_match(match_id)` 与 `list_my_matches(limit=20)`，逐字段严格校验成功响应，缺失/错类型/非法枚举/非法时间均 fail-closed；`get_profile()`/`update_profile()` 校验返回 `playerId` 与当前会话一致，成功后同步 `session.nickname` 并写回 `user://backend_session.json`，写盘失败返回稳定错误码。
- 联机大厅 browser 游客信息旁新增“资料 / 战绩”入口；资料页显示游客昵称、玩家 ID，支持昵称修改（trim、2–32 字符、loading/禁用/防重复、成功同步标签与会话），并展示最近比赛摘要（胜/负/平/进行中、地图名、日期、房间码、队伍/席位）；空态“暂无最近比赛记录”、加载态、失败态“暂时无法加载战绩”与重试；未配置后端显示离线状态且不发请求。
- 请求生命周期沿用 `_begin_busy`/`_request_generation`/取消逻辑：切回大厅、关闭 overlay、隐藏节点或切换页面会取消在途资料/战绩请求并丢弃迟到回调；返回按钮不被请求锁定。资料页不改变 Boot 默认离线单人入口或既有房间轮询/票据交接。
- 测试：`run_backend_client_tests.gd` **218 项通过**；`run_online_lobby_tests.gd` **168 项通过**；真实后端集成（真实 Boot 场景 + 真实 `WarfireBackendClient` + Spring Boot/PostgreSQL/Agent）17 项通过，验证资料 GET/PATCH、RUNNING/ENDED WIN 比赛详情、历史摘要与资料 UI 截图；证据 `~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`。

## 7. 错误码与中文用户文案

后端控制面已按现有 OpenAPI `ErrorResponse` 约定，将业务 `ResponseStatusException` 的 reason 输出为 `{"error":"<CODE>","message":"<CODE>"}`（由 `ControlPlaneExceptionHandler` 统一处理；参数校验/不可解析请求体返回 `BAD_REQUEST`）。客户端解析 `error` / `message` / `code`，并映射为稳定错误码和中文用户文案，例如：

| 错误码 | 中文用户文案 |
|---|---|
| `ALREADY_IN_ROOM` | 你已在其他房间中，请先离开当前房间 |
| `ROOM_NOT_OPEN` | 房间已不再开放 |
| `TEAM_FULL` / `ROOM_FULL` | 所选队伍已满 / 房间已满 |
| `MEMBERS_NOT_READY` / `TEAMS_NOT_BALANCED` | 还有成员未准备 / 双方人数不平衡 |
| `ROOM_OWNER_REQUIRED` | 只有房主可以开始对局 |
| `MAP_NOT_FOUND` / `MAP_CATALOG_MISMATCH` | 地图不存在或不可用 / 地图内容与当前版本不匹配 |
| `MAP_SLOTS_UNSUPPORTED` | 该地图不支持所选人数，请选择较小的对战规模 |
| `CONTENT_CATALOG_NOT_CONFIGURED` | 联机服务端内容目录尚未配置 |
| `AUTH_UNAUTHORIZED` / `UNAUTHORIZED` | 登录已失效，请重新进入联机 |

- 未识别的业务码返回 `BACKEND_UNKNOWN_ERROR`，不把服务器原始 message 直接暴露给 UI。
- 无业务码时按 HTTP 状态映射 `BACKEND_BAD_REQUEST` / `BACKEND_FORBIDDEN` / `BACKEND_NOT_FOUND` / `BACKEND_CONFLICT` / `BACKEND_RATE_LIMITED` / `BACKEND_SERVER_ERROR` 等稳定代码。
- 超时、不可达、取消分别返回 `REQUEST_TIMEOUT`、`NETWORK_UNREACHABLE`、`REQUEST_CANCELLED`。

## 8. 自动验证与真实验收记录

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_backend_client_tests.gd
./tools/run_weak_network_smoke.sh
./tools/ci.sh --full
```

- `run_backend_client_tests.gd`：**218 项通过**（fake transport，无真实后端依赖），覆盖成功响应、全部端点/请求体/路径、缺字段/错类型/无效 JSON、超时、不可达、取消、401 单次重建上限、403/404/409/503 映射（含 `MAP_SLOTS_UNSUPPORTED`、`MATCH_NOT_FOUND`、`MATCH_PARTICIPANT_REQUIRED`、`LIMIT_INVALID` 与中文提示）、控制面通用错误别名（`BAD_REQUEST`/`FORBIDDEN`/`NOT_FOUND`/`CONFLICT`/`SERVICE_UNAVAILABLE`）、会话持久化/恢复/重置、资料 GET/PATCH 同步昵称与身份校验、`get_match`/`list_my_matches` 严格校验与 limit 边界、未配置后端离线隔离、敏感 token/ticket 不出现在日志或错误文案。
- `run_online_lobby_tests.gd`：**168 项通过**（fake transport + 真实 Boot 场景），覆盖模式切换、懒加载、离线隔离、游客 401 恢复、房间列表字段（房间码/房主/地图/模式/人数上限/状态）、地图出生点容量与席位联动/创建/加入/准备/离开、房主/成员权限、中文错误提示、轮询前后台启停、在途轮询阻塞时用户操作等待、`NETWORK_REQUEST_BUSY` 误报防护、资料/战绩入口、资料 GET/PATCH 与昵称同步、最近比赛列表/空态/加载失败重试/离线不发请求、请求取消与返回、ui_cancel/Android Back、关闭房间、单人入口清理残留会话，以及房主 start 和成员 join-ticket 两种票据交接。
- `run_lobby_tests.gd`：**71 项通过**；保留原 69 项大厅回归，新增单人入口忽略并清理残留网络会话的断言。
- `run_battle_network_client_tests.gd`：**105 项通过**（fake connect/provider，无真实 ENet），覆盖首次流程、鲜票重连、`PLAYER_ALREADY_CONNECTED` 重试、旧票拒绝、非可恢复票据错误、重试耗尽、shutdown 取消、身份变化、AUTH/快照/单调 Tick 校验、重复 `COMMAND_ACK` 仅处理一次、MATCH_END 终止、无 provider 断开和 APP_RESUMED 活动超时。
- `run_battle_network_lifecycle_tests.gd`：**56 项通过**，覆盖网络 Battle 准备层 CONNECTING/AUTHENTICATING/AUTHENTICATED/LIVE/重连/失败状态文字、重连/失败覆盖层、重连窗口过期不宣称席位释放、胜利/战败/平局原因、MATCH_END 与主动退出清理、`NetworkRuntime`/全局 peer 释放、一次性会话消费，以及控制面 `get_join_ticket` 的映射/错误/超时/对局变化回归。
- 真实 `HTTPRequest` transport 额外验证了本地 HTTP GET、取消、超时；真实 Spring Boot 控制面联调（两个客户端）完成游客登录、资料读取、房间列表/创建/加入/准备/离开，并确认重复创建房间收到 `ALREADY_IN_ROOM`。证据：`~/.warfire/smoke/p2-client-control-api-20261216/`（`EVIDENCE.md`、`live-backend-client.log`、`ci-quick.log`、`ci-full.log`）。
- 本轮（阶段 4）`tools/ci.sh --full` 通过（`CI FULL PASSED`，日志 `~/.warfire/smoke/p2p3-stage4-ci-full-20261216.log`），字体检查 `586 chars / 146264 bytes`，Maven 20 项（含 MatchQuery 8 项）与 Network/Weak Network/4V4/Spectator/Backend dev/Backend 4V4、真实本机双 UI 全链路及 `BACKEND MATCH QUERY SMOKE PASSED` 通过；地图席位容量修复、Android `INTERNET` 权限、房间轮询竞争/过期文案修复、iPhone+桌面 1V1 与 iPhone+7 UI 驱动 4V4 证据在 `~/.warfire/smoke/p2p3-real-device-lan-20261216/phase1-1v1/EVIDENCE.md`、`~/.warfire/smoke/p2p3-4v4-lan-20261216/EVIDENCE.md`；比赛详情/战绩/资料面板真实后端与截图证据在 `~/.warfire/smoke/player-profile-matches-20261216/EVIDENCE.md`。
- 本地 UDP 弱网回归（2026-12-16）：`tools/run_weak_network_smoke.sh` 通过 35ms 延迟/15ms 抖动、每方向每 17 包丢 1、每 19 包复制 1 的真实 ENet 回环；鲜票重连成功、前后命令各仅 1 次 accepted ACK，归档运行 `proxy stats dropped=9 duplicated=8 delayed=173 max_queue=11`；`run_battle_network_client_tests.gd` 105 项验证重复 ACK 忽略，`run_battle_network_lifecycle_tests.gd` 56 项验证 MATCH_END/退出清理。证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`；真机弱网与 Android 真机仍未验收。
- 设备收尾（2026-12-16）：iPhone 11 fresh uninstall 后恢复安装归档 Release 配置 QA IPA `0dae65cc...`，冷启动正常大厅（截图 SHA-256 `6b3ddf4a...a32d9`）；证据 `~/.warfire/smoke/p2p3-ios-restore-release-qa-20261216/EVIDENCE.md`。LAN Debug QA IPA `bd991ee...` 及其 1V1/4V4 证据保留归档；真实手指系统手势退出仍未人工验收。
- 真实本机链路：`tools/run_online_ui_lan_smoke.sh` 启动两个独立 Godot Boot/Battle UI 进程，经真实 Spring Boot → Agent → Headless 完成创建/加入/准备/开局、双方首轮命令 ACK、owner 断线换票重连、双方重连后命令 ACK 和返回大厅清理；快速与完整门禁均通过。桌面可见窗口截图见 `~/.warfire/smoke/p2-client-lan-20261216/visible-ui/screenshots/`，总证据见同目录 `EVIDENCE.md`。真实本机属于回环拓扑，不替代多设备真机联调。
- 2026-12-16 真实后端资料/战绩链路：`real_backend_profile_check.gd` 用真实 `WarfireBoot`/`OnlineLobbyPanel`/`WarfireBackendClient` 连接真实 Spring Boot/PostgreSQL/Agent，完成游客创建、资料 GET、昵称 PATCH 与会话同步、创建/加入/准备/开局、RUNNING 与 ENDED WIN 比赛详情、`list_my_matches` 摘要及资料/历史 UI 截图；`REAL_BACKEND_PROFILE_CHECK_PASSED checks=17`，证据 `~/.warfire/smoke/player-profile-matches-20261216/real-client.log`、`screenshots/profile-empty.png`、`profile-history-win.png`、`profile-nickname-saved.png`。该流程为桌面可见窗口自动 QA，不是手机真机/真实手指。
- 2026-12-16 真实 LAN 1V1：Mac `192.168.110.177` 上启动 Spring Boot `*:8080`、Agent `*:18112`（`advertise-host=192.168.110.177`、`bind-ip=0.0.0.0`）和 Headless UDP `18021`；iPhone 11 安装 LAN Debug QA IPA `bd991ee...`（CoreDevice HID 自动注入）与桌面 Godot Boot/Battle UI 经真实 LAN 完成 1V1。客户端日志无 token/ticket/Authorization 泄漏；iPhone 采集命令显示“采集命令已下达”，食物 300→330→380→1270；桌面 owner 首轮命令与重连后命令 `accepted=true`、`reconnect_successes=1`。证据同上目录 `phase1-1v1/EVIDENCE.md`。
- 2026-12-16 真实 LAN 4V4：同一 LAN 栈上，1 台 iPhone 11 + 7 个隔离 `user://` 的真实 Boot/Battle UI 驱动进程（owner + 6 member，`--headless`）进入 `map.warfire_grand_frontier` 房间 `EF8AEA31`；房间显示 8/8、Team 1 4/4、Team 2 4/4，Server `players=8 humans=8`、8 次 AUTH/READY、`MATCH_START connected_humans=8`，7 个桌面客户端命令 `accepted=true`，iPhone 采集命令食物 300→490→770，owner 鲜票重连后命令 `accepted=true`，全部客户端退出清理。证据 `~/.warfire/smoke/p2p3-4v4-lan-20261216/EVIDENCE.md`；该拓扑不是 8 台物理设备。
