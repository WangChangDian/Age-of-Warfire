# P2 客户端联机与控制面 API

> 更新时间：2026-12-16
> 当前阶段：**P2-A 控制面客户端基础层与 P2-B 联机大厅/房间 UI 已实现**；P2-C Battle 断线重连与真实局域网联调在后续阶段补充。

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
- 缺失字段、错误类型、无效 JSON、无效 UUID/端口/Catalog Hash、错误枚举均 fail-closed 为 `BACKEND_RESPONSE_INVALID` / `BACKEND_RESPONSE_JSON_INVALID`，不静默补默认值。

## 5. 联机大厅与房间 UI（P2-B）

- Boot 大厅默认保持“单人游戏”；新增“单人游戏 / 联机对战”模式入口。首次点击“联机对战”才懒加载 `WarfireBackendClient`，启动大厅本身不发起任何网络请求。
- 未配置后端时，联机面板 fail-closed 显示“未配置联机后端”，单人入口、AI 难度、退出确认与离线体验不变。
- 进入联机面板后自动 `ensure_session()`，复用/恢复游客身份；面板显示当前后端地址与游客昵称。若刷新时收到 401，控制面客户端按既有规则单次重建游客并刷新房间列表。
- 房间列表支持刷新、加入；房间创建地图选项从 `WarfireContentRegistry` 动态读取并显示本地化名称，当前两张地图的 `mapRevision` 集中配置为 1（`MAP_CATALOG_REVISIONS`），`slotsPerTeam` 支持 1–4（1V1–4V4，默认 1V1）。
- 房间页支持准备/取消准备、离开、房主开始；显示房间码、地图、模式、房主、成员/队伍/席位、准备状态及开局条件。所有异步操作有 loading/禁用/防重复提交，错误统一映射中文文案。
- 房间页定时轮询 `GET /rooms/{roomId}`；离开房间、返回单人、切后台、节点销毁时停止定时器并取消在途请求。轮询会同步房主转移、房间关闭与 `IN_MATCH` 状态。
- 开局交接：
  - 房主使用 `POST /rooms/{roomId}/start` 返回的 `StartMatchResponse`；
  - 其他成员在房间进入 `IN_MATCH` 后单独调用 `GET /rooms/{roomId}/join-ticket`；
  - 客户端校验房间/对局 ID、地图、端口、协议版本与 Catalog Hash 后，将 snake_case 会话写入 `user://network_session.json` 再切换 `Battle.tscn`；不共享、不打印票据。
- 进入单人前会清理残留 `user://network_session.json`，避免玩过联机后误入网络模式；现有 `WARFIRE_JOIN_TICKET` 环境变量入口与 QA smoke 不受影响。
- 当前未实现：Battle 自动重连（P2-C）、真实桌面双客户端/真机局域网联调；房间 UI 暂无截图证据，仅完成 Boot 场景内 fake transport 自动回归。

## 6. 错误码与中文用户文案

后端控制面已按现有 OpenAPI `ErrorResponse` 约定，将业务 `ResponseStatusException` 的 reason 输出为 `{"error":"<CODE>","message":"<CODE>"}`（由 `ControlPlaneExceptionHandler` 统一处理；参数校验/不可解析请求体返回 `BAD_REQUEST`）。客户端解析 `error` / `message` / `code`，并映射为稳定错误码和中文用户文案，例如：

| 错误码 | 中文用户文案 |
|---|---|
| `ALREADY_IN_ROOM` | 你已在其他房间中，请先离开当前房间 |
| `ROOM_NOT_OPEN` | 房间已不再开放 |
| `TEAM_FULL` / `ROOM_FULL` | 所选队伍已满 / 房间已满 |
| `MEMBERS_NOT_READY` / `TEAMS_NOT_BALANCED` | 还有成员未准备 / 双方人数不平衡 |
| `ROOM_OWNER_REQUIRED` | 只有房主可以开始对局 |
| `MAP_NOT_FOUND` / `MAP_CATALOG_MISMATCH` | 地图不存在或不可用 / 地图内容与当前版本不匹配 |
| `CONTENT_CATALOG_NOT_CONFIGURED` | 联机服务端内容目录尚未配置 |
| `AUTH_UNAUTHORIZED` / `UNAUTHORIZED` | 登录已失效，请重新进入联机 |

- 未识别的业务码返回 `BACKEND_UNKNOWN_ERROR`，不把服务器原始 message 直接暴露给 UI。
- 无业务码时按 HTTP 状态映射 `BACKEND_BAD_REQUEST` / `BACKEND_FORBIDDEN` / `BACKEND_NOT_FOUND` / `BACKEND_CONFLICT` / `BACKEND_RATE_LIMITED` / `BACKEND_SERVER_ERROR` 等稳定代码。
- 超时、不可达、取消分别返回 `REQUEST_TIMEOUT`、`NETWORK_UNREACHABLE`、`REQUEST_CANCELLED`。

## 7. 自动验证与真实验收记录

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_backend_client_tests.gd
./tools/ci.sh --full
```

- `run_backend_client_tests.gd`：**142 项通过**（fake transport，无真实后端依赖），覆盖成功响应、全部端点/请求体/路径、缺字段/错类型/无效 JSON、超时、不可达、取消、401 单次重建上限、403/404/409/503 映射、控制面通用错误别名（`BAD_REQUEST`/`FORBIDDEN`/`NOT_FOUND`/`CONFLICT`/`SERVICE_UNAVAILABLE`）、会话持久化/恢复/重置、未配置后端离线隔离、敏感 token/ticket 不出现在日志或错误文案。
- `run_online_lobby_tests.gd`：**79 项通过**（fake transport + 真实 Boot 场景），覆盖模式切换、懒加载、离线隔离、游客 401 恢复、房间列表/创建/加入/准备/离开、房主/成员权限、中文错误提示、轮询前后台启停、ui_cancel/Android Back、关闭房间、单人入口清理残留会话，以及房主 start 和成员 join-ticket 两种票据交接。
- `run_lobby_tests.gd`：**71 项通过**；保留原 69 项大厅回归，新增单人入口忽略并清理残留网络会话的断言。
- 真实 `HTTPRequest` transport 额外验证了本地 HTTP GET、取消、超时；真实 Spring Boot 控制面联调（两个客户端）完成游客登录、资料读取、房间列表/创建/加入/准备/离开，并确认重复创建房间收到 `ALREADY_IN_ROOM`。证据：`~/.warfire/smoke/p2-client-control-api-20261216/`（`EVIDENCE.md`、`live-backend-client.log`、`ci-quick.log`、`ci-full.log`）。
- 本轮 `tools/ci.sh --full` 通过（`CI FULL PASSED`，日志 `~/.warfire/smoke/p2-client-lobby-ui-20261216/ci-full.log`），字体检查 `561 chars / 139496 bytes`，Maven 11 项与 Network/4V4/Spectator/Backend dev/Backend 4V4 全链路通过；P2-B UI 证据：`~/.warfire/smoke/p2-client-lobby-ui-20261216/EVIDENCE.md`。
- 当前仍不宣称已完成 Battle 自动重连或真实局域网双客户端 Battle 联调；这些属于 P2-C。
