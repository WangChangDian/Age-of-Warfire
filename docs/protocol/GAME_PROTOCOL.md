# GAME_PROTOCOL：Headless 游戏网络协议 v1

**状态：P2 开发基线。当前由 Headless Server 与自动化测试客户端使用，尚未接入正式手机大厅。**

## 1. 传输与帧格式

- 传输：Godot `ENetMultiplayerPeer`，UDP，高频测试先使用可靠 RPC 通道验证正确性。
- 通道 1：客户端 → 服务端低频消息。
- 通道 2：服务端 → 客户端快照、ACK、事件与错误。
- 最大数据包：`256 KiB`。
- 帧头：4 字节魔数 `WFP1` + 2 字节无符号协议版本 + 4 字节无符号 JSON 长度。
- JSON 使用固定字段排序序列化；权威逻辑不使用 JSON 浮点状态。

## 2. 统一消息信封

```json
{
  "protocol_version": 1,
  "message_type": "COMMAND",
  "match_id": "match.dev.local",
  "sequence": 7,
  "client_tick_hint": 920,
  "payload": {}
}
```

约束：

- `sequence` 必须为正整数，同一连接内严格递增；重复或回退序号被拒绝。
- `match_id` 必须与服务器进程锁定的比赛一致。
- 未知消息类型、未知命令类型、非法长度和协议版本不匹配必须拒绝。
- 客户端消息中的 `player_id`/`owner_id` 不参与授权；服务器只使用已认证连接绑定的玩家身份。

## 3. 客户端消息

| 类型 | 用途 |
|---|---|
| `HELLO` | HMAC 短时 Join Ticket 与内容目录哈希声明 |
| `COMMAND` | 玩家意图命令：`command_id`、`command_type`、`args` |
| `PING` | 往返时延与连接检查 |
| `RESYNC_REQUEST` | 请求当前权威全量快照 |

命令类型白名单：`MOVE`、`ATTACK`、`ATTACK_MOVE`、`GATHER`、`BUILD`、`REPAIR`、`STOP`、`SET_RALLY_POINT`、`TRAIN_UNIT`、`RESEARCH_TECH`。

## 4. 服务端消息

| 类型 | 用途 |
|---|---|
| `AUTH_RESULT` | 票据、玩家、内容哈希和协议兼容结果 |
| `MATCH_START` | 比赛开始信息（保留） |
| `COMMAND_ACK` | 命令是否进入 Simulation |
| `COMMAND_REJECTED` | 未认证、限速、非法命令或非法参数 |
| `FULL_SNAPSHOT` | 常规权威状态快照 |
| `RESYNC_RESPONSE` | 重连后的当前全量快照 |
| `GAME_EVENT` | 低频关键事件（保留） |
| `MATCH_END` | 胜负、结束 Tick 与全量状态 Hash |
| `PONG` | PING 响应 |
| `SERVER_ERROR` | 协议、序号或服务器级错误 |

## 5. 快照

`FULL_SNAPSHOT`/`RESYNC_RESPONSE` Payload：

```json
{
  "tick": 160,
  "server_state_hash": "sha256:...",
  "view": {
    "viewer_player_id": 1,
    "tick_rate": 20,
    "players": [],
    "entities": []
  }
}
```

- `server_state_hash` 对完整权威 `WorldState` 计算，不包含表现层状态。
- `view` 是仅针对当前玩家的授权视图：己方完整状态；敌方的资源、科技、队列不在视图中泄漏。
- 当前 P2 基线按单位/建筑 `sight_cells` 过滤当前可见对象，尚未实现“已探索但当前不可见”的迷雾记忆。

## 6. 安全与限速

- Join Ticket 为 `base64url(payload).base64url(HMAC-SHA256(secret, payload))`，绑定协议版本、Match、Player、Team、Role、过期时间、nonce 和内容目录哈希。
- Spring Boot `JoinTicketService` 与 Godot `WarfireJoinTicketVerifier` 使用固定测试向量完成互操作验证。
- 每个 nonce 只能使用一次；断线重连必须申请新票据。
- 每连接每 Tick 最多接受 8 条命令。
- 非认证连接只能发送 `HELLO`；不能发送命令或请求快照。
- 命令仍由 `WarfireCommandRouter`/Simulation 做所有权、资源和规则校验。

## 7. 重连

- 断线后席位保留 90 秒。
- 宽限窗口内同一玩家重新 `HELLO`，服务器重新绑定 Peer，并发送 `RESYNC_RESPONSE` 当前全量授权视图。
- 超出窗口后的托管、退出或判负规则由 Match Rules 后续冻结。

## 8. 尚未实现

- Room 创建/开始后由控制面自动签发 Join Ticket 的完整流程。
- 二进制命令/快照编解码与带宽优化。
- Delta Snapshot、消息分片、拥塞控制和网络质量自适应。
- 完整战争迷雾记忆、观战延迟队列和正式手机客户端接入。
