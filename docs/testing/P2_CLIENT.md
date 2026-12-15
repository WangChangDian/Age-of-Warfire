# P2 客户端联机与控制面 API

> 更新时间：2026-12-16
> 当前阶段：**P2-A 控制面客户端基础层已实现**；P2-B 大厅/房间 UI、P2-C 断线重连与真实局域网联调在本文件后续阶段补充。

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
- 客户端日志只记录方法、路径、HTTP 状态或稳定错误码；**不记录 accessToken、joinTicket、Authorization 头、响应正文或本地密钥**。`joinTicket` 只在内存中交给后续 Battle 会话交接，不写日志、不写入文档。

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

## 5. 错误码与中文用户文案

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

## 6. 自动验证与真实验收记录

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_backend_client_tests.gd
./tools/ci.sh --full
```

- `run_backend_client_tests.gd`：**137 项通过**（fake transport，无真实后端依赖），覆盖成功响应、全部端点/请求体/路径、缺字段/错类型/无效 JSON、超时、不可达、取消、401 单次重建上限、403/404/409/503 映射、会话持久化/恢复/重置、未配置后端离线隔离、敏感 token/ticket 不出现在日志或错误文案。
- 真实 `HTTPRequest` transport 额外验证了本地 HTTP GET、取消、超时；真实 Spring Boot 控制面联调（两个客户端）完成游客登录、资料读取、房间列表/创建/加入/准备/离开，并确认重复创建房间收到 `ALREADY_IN_ROOM`。证据：`~/.warfire/smoke/p2-client-control-api-20261216/`（`EVIDENCE.md`、`live-backend-client.log`、`ci-quick.log`、`ci-full.log`）。
- 后端 Maven 测试 11 项通过（新增 `businessErrorsUseOpenApiErrorResponse`，覆盖 `MAP_NOT_FOUND`、`ALREADY_IN_ROOM`、`BAD_REQUEST` 的 OpenAPI ErrorResponse 形状）。
- 本轮不宣称已完成联机大厅 UI、断线重连或真实局域网双端 Battle；这些属于阶段 5/6。
