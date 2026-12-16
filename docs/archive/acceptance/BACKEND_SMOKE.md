# Spring Boot 控制面 Smoke

## 覆盖范围

- Spring Boot 4.2.0 上下文启动。
- Flyway V1–V11：控制面基线、Room Membership、地图 Catalog、Room Server Endpoint、4V4 Grand Frontier 地图、Catalog Hash 刷新、P1-D 0.2.1 经济预算迁移与地图席位容量字段。
- PostgreSQL 与 Redis Actuator 健康检查。
- 游客身份创建与 Redis 短期 Token 签发。
- 未携带 Bearer 时返回 401。
- Bearer 鉴权后读取/修改个人资料。
- 双游客创建房间、自动分队、双方准备、房主开局；`map.warfire_crossroads` 超过 1V1 的 `slotsPerTeam` 被 `MAP_SLOTS_UNSUPPORTED` 拒绝，`map.warfire_grand_frontier` 支持 1V1–4V4。
- 开局创建 Match/Roster 记录；两名玩家分别获得自己的 Join Ticket。
- 票据 HMAC、Match、Player、Team 与内容 Catalog Hash 校验。
- Room 进入 `IN_MATCH` 后，认证非成员可获取独立 `SPECTATOR` 票据；未开局请求返回 `409`。
- Game Server Agent 从 Backend Match/Roster 请求分配端口并启动 Headless Server。
- 该 Agent 启动的 Server 接受同一组 API 票据，完成认证、`MATCH_READY` 与命令授权 Smoke。
- 同一场 Match 另取认证非成员的 `SPECTATOR` 票据，验证延迟完整视图和只读命令拒绝，且不影响玩家 Ready/开局。
- 历史比赛只读接口 `GET /api/v1/matches/{matchId}`：先判断比赛存在（不存在 `404 MATCH_NOT_FOUND`），再要求当前 Bearer 玩家为 `game_match_player.role='PLAYER'` 参与者（存在但非参与者 `403 MATCH_PARTICIPANT_REQUIRED`）；返回房间基础字段、按比赛锁定快照的 Map（`LEFT JOIN game_map` 仅补标题）、当前查看者视角结果、按队/席/玩家排序的 PLAYER 列表，以及不含对象存储内部字段的回放状态。
- 我的历史比赛接口 `GET /api/v1/players/me/matches?limit=N`：仅按 Bearer principal 查询当前玩家以 `PLAYER` 身份参与的比赛，返回裸 JSON 数组，按 `COALESCE(started_at, created_at) DESC, id DESC` 排序；`limit` 默认 20、范围 1..100，越界返回 `400 LIMIT_INVALID`，非整数由统一异常处理返回 `400 BAD_REQUEST`。
- OpenAPI 3.1 契约版本 `0.6.0` 补充上述路径与严格响应 Schema（字段集、nullable、状态/结果枚举、`limit` 范围）。

## 自动验证

```bash
./backend/spring-app/mvnw -f backend/spring-app/pom.xml test
./backend/spring-app/mvnw -f backend/spring-app/pom.xml -Dtest=MatchQueryIntegrationTests test
./tools/run_backend_dev_smoke.sh
```

`run_backend_dev_smoke.sh` 会：

1. 从 `~/.warfire/dev.env` 读取连接变量，不输出密码。
2. 启动 `dev` Profile并等待 `/actuator/health`。
3. 执行游客登录、401、资料读取和昵称修改。
4. 验证 `crossroads + 4V4` 创建返回 `409 MAP_SLOTS_UNSUPPORTED`，然后创建 1V1 Room，由第二个游客加入，双方准备并由房主开局。
5. 获取两名玩家各自的 Join Ticket 并验证签名和 claims。
6. 以真实开发库校验 `GET /api/v1/matches/{matchId}` 的参与者 200、非参与 403、不存在 404，以及 `GET /api/v1/players/me/matches?limit=1` 与 `limit=0` 边界，输出 `BACKEND MATCH QUERY SMOKE PASSED`。
7. 从 API 响应读取 Agent 分配的 Server Endpoint 和 Match/Roster/Seed。
8. 等待 Agent 启动的 Headless Server Ready，让两个 PLAYER 和一个 SPECTATOR 使用 API 票据接入。
9. 验证双人 `MATCH_READY`、Tick 推进、己方命令 ACK、越权命令拒绝，以及观战者延迟视图与只读拒绝。
10. 停止 Agent、它管理的游戏服务器与后端进程。

## 当前结果

- Maven 测试：20 项通过，包含地图席位容量创建/开局拒绝、Match Result 幂等/鉴权/结局持久化、时限平局、新增 Match Query 历史只读接口与 OpenAPI `ErrorResponse` 业务错误映射测试。
- Actuator：总体 `UP`，PostgreSQL `UP`，Redis `UP`。
- API Smoke：登录 `201`、未授权 `401`、资料读取/修改 `200`、Room 超容量席位 `409 MAP_SLOTS_UNSUPPORTED`、1V1 Room 创建 `201`、加入/准备/开局 `200`。
- Join Ticket：两张票据 Player/Team 独立，HMAC 与 claims 校验通过。
- Match Result：内部回调 Token 校验、winner/defeated、game_match_result、Match ENDED、Room CLOSED、replay_asset READY 元数据已通过 H2 集成测试。
- Draw Result：`winner_team_id=null` 的时限平局回调通过，双方最终状态均为 `DEFEATED`，不会伪造胜者。
- Replay Catalog：参与者读取元数据 200、`downloadAvailable=false`，非参与者和无 Token 路径由鉴权/服务校验覆盖。
- Match Query 详情：参与者读取 RUNNING/ENDED/平局/READY 回放/旧快照 200；非参与者或 `SPECTATOR` 行 403、不存在 404、未认证 401、非法 UUID 400；room/map/result/players/replay 字段集合精确，旧快照空版本/哈希不崩溃，不暴露 `rng_seed`、`stats_json`、`object_key`、`storage_provider` 或房间服务器端点。
- Match Query 列表：仅返回当前 Bearer 玩家作为 `PLAYER` 的比赛；已验证 `COALESCE(started_at, created_at) DESC, id DESC` 排序、默认 20 条、`limit=1/100` 边界、空列表 `200 []`、越界 `LIMIT_INVALID` 和非整数 `BAD_REQUEST`，客户端传入的额外 `playerId` 不改变查询主体。
- Spectator Ticket：Room `IN_MATCH` 前返回 `409`，开局后认证非成员返回 `role=SPECTATOR` 和独立短时票据；H2 集成测试通过。
- 完整链路：Backend → Agent → Headless Server；Agent 分配端口并启动进程，Spring Boot API 票据被 Server 接受，双 PLAYER 各 19 项、SPECTATOR 21 项检查全部通过。
- Flyway：真实 `warfire_dev` 已迁移至 V11，地图 Catalog Hash 为内容 `0.2.1` / `sha256:c516d5d1...d1913`；`game_map.max_slots_per_team` 为十字路 1、大战前线 4。
- 地图容量 Smoke：`BACKEND MAP SLOT CAPACITY SMOKE PASSED: crossroads 4V4 rejected`。
- Match Query API Smoke：`BACKEND MATCH QUERY SMOKE PASSED: participant detail, 403, 404, history limit bounds`（真实 PostgreSQL/Redis dev 库）。

- 错误响应：`ControlPlaneExceptionHandler` 将 `ResponseStatusException` 的 reason 序列化为 `{"error":"<CODE>","message":"<CODE>"}`，参数校验/不可解析请求体/类型不匹配（非法 UUID 或非整数 `limit`）返回 `BAD_REQUEST`；客户端可稳定映射 `MAP_NOT_FOUND`、`MAP_SLOTS_UNSUPPORTED`、`ALREADY_IN_ROOM`、`ROOM_NOT_OPEN`、`MATCH_NOT_FOUND`、`MATCH_PARTICIPANT_REQUIRED`、`LIMIT_INVALID` 等业务码。

## 安全边界

- 原始访问 Token 只返回客户端一次；Redis Key 使用 Token 的 SHA-256，不存储明文 Token。
- Join Ticket 只返回当前认证玩家，不在开局响应中批量泄漏其他玩家票据。
- Join Ticket Secret 必须来自 `WARFIRE_JOIN_TICKET_SECRET`；本地 Smoke 默认值只能用于开发。
- 当前是开发游客登录，不是正式账号体系。
- 比赛详情不返回 `rng_seed`、`stats_json`、房间 `server_instance_id/server_host/server_port`、回放 `object_key/storage_provider` 等内部字段；回放元数据当前固定 `downloadAvailable=false`。
- 我的历史比赛接口不接受客户端 `playerId` 查询参数，始终使用 Bearer 认证主体。
- 地图记录的内容 Catalog Hash 必须与部署配置一致，否则拒绝创建/开始房间。
- `~/.warfire/dev.env`、数据库密码、Redis 密码和票据不得入库。
