# GAME_PROTOCOL：Headless 游戏网络协议 v1

> **M0 状态（2026-12-21，TRANSITIONAL）：** 本文件描述当前 P1 `protocol_version=1` / ENet/UDP / WFP1-JSON 的过渡协议，不是最终目标协议；不修改协议版本、字段或现有运行系统。TARGET 目标栈与迁移见 [ADR-0015](../adr/0015-server-target-and-p1-transition.md)，当前事实见 [STATUS.md](../STATUS.md)。旧 4V4/8 人测试仅为 LEGACY 回归；断线方案 C 按 [ADR-0014](../adr/0014-disconnect-timeout-policy.md) 保留，20 Tick/1800 为 P1 过渡参数。

**状态：P1 过渡（TRANSITIONAL）协议记录；当前 Headless/ENet/WFP1-JSON + 20 Tick/s 仍被现有 P1/Legacy 使用。TARGET 为 Java 21 + Netty + WSS/TLS + Protocol Buffers/紧凑高频编码 + 30 Tick/s/15 Hz 初始测试基线，尚未实现（ADR-0015）。**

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
| `MATCH_READY` | 玩家客户端已完成加载；所有 Human 都发送后服务器推进首个 Tick。观战者发送会收到 `SPECTATOR_READ_ONLY` |
| `COMMAND` | 玩家意图命令：`command_id`、`command_type`、`args` |
| `PING` | 往返时延与连接检查 |
| `RESYNC_REQUEST` | 请求当前权威全量快照 |

命令类型白名单：`MOVE`、`ATTACK`、`ATTACK_MOVE`、`GATHER`、`BUILD`、`REPAIR`、`STOP`、`SET_RALLY_POINT`、`TRAIN_UNIT`、`CANCEL_PRODUCTION`、`RESEARCH_TECH`。

## 4. 服务端消息

| 类型 | 用途 |
|---|---|
| `AUTH_RESULT` | 票据、玩家、内容哈希和协议兼容结果 |
| `MATCH_START` | 比赛开始信息（保留） |
| `COMMAND_ACK` | 命令是否进入 Simulation |
| `COMMAND_REJECTED` | 未认证、限速、非法命令或非法参数 |
| `FULL_SNAPSHOT` | 常规权威状态快照 |
| `RESYNC_RESPONSE` | 重连后的当前全量快照 |
| `GAME_EVENT` | 低频、按玩家过滤的权威事件 |
| `MATCH_END` | 胜负、结束原因、结束 Tick 与全量状态 Hash |
| `PONG` | PING 响应 |
| `SERVER_ERROR` | 协议、序号或服务器级错误 |

### 4.1 命令结果与 reason code

`COMMAND_ACK` Payload：

```json
{
  "command_id": "cmd-1-7",
  "accepted": false,
  "reason": "BUILDING_CELL_OCCUPIED"
}
```

`accepted=true` 只表示命令已进入 Simulation 队列，不代表后续 Tick 的规则应用一定成功。提交期校验失败使用 `COMMAND_ACK.accepted=false` 或 `COMMAND_REJECTED`；应用期拒绝由 Server 关联客户端 `command_id`，仅向命令所属玩家发送 `GAME_EVENT`：

```json
{
  "event_type": "COMMAND_REJECTED",
  "command_id": "cmd-1-7",
  "command_type": "BUILD",
  "reason": "BUILDING_CELL_OCCUPIED",
  "tick": 321
}
```

稳定 `reason` 如下。

| 分类 | reason code |
|---|---|
| 身份与限速 | `NOT_AUTHENTICATED`、`SPECTATOR_READ_ONLY`、`RATE_LIMITED`、`COMMAND_INVALID` |
| 通用命令 | `NO_OWNED_UNITS`、`WORKER_REQUIRED`、`INVALID_TARGET_CELL`、`TARGET_NOT_FOUND`、`TARGET_NOT_ENEMY`、`TARGET_NOT_RESOURCE`、`TARGET_NOT_OWNED_BUILDING`、`INVALID_BUILDING`、`PATH_UNREACHABLE`、`UNKNOWN_COMMAND` |
| 建造 | `UNKNOWN_BUILDING`、`BUILDING_LOCKED`、`BUILDING_NOT_BUILDABLE`、`INSUFFICIENT_RESOURCES`、`BUILDING_OUT_OF_BOUNDS`、`BUILDING_TERRAIN_BLOCKED`、`BUILDING_CELL_OCCUPIED` |
| 生产 | `UNKNOWN_UNIT`、`UNIT_NOT_TRAINABLE`、`UNIT_LOCKED`、`QUEUE_FULL`、`POPULATION_CAP`、`PRODUCTION_QUEUE_INDEX_INVALID` |
| 研究/升时代 | `UNKNOWN_RESEARCH`、`BUILDING_NOT_COMPLETE`、`RESEARCH_IN_PROGRESS`、`AGE_ORDER_INVALID`、`RESEARCH_WRONG_BUILDING`、`RESEARCH_WRONG_AGE`、`RESEARCH_NOT_IN_TREE`、`RESEARCH_PREREQUISITE_MISSING`、`RESEARCH_ALREADY_COMPLETED` |
| 集结点 | `RALLY_NOT_SUPPORTED` |

约束：

- reason code 是稳定机器码；客户端不得依赖中文提示文本。
- 未知新 reason 必须按通用“操作无效”处理，不能崩溃或静默清空选择。
- 应用期 `COMMAND_REJECTED` 已通过按玩家过滤的 `GAME_EVENT` 下发，并携带原 `command_id`；敌方和观战者不会收到该玩家私有命令拒绝事件。客户端不得把 `accepted=true` 解释为应用期最终成功。

## 5. 快照

`FULL_SNAPSHOT`/`RESYNC_RESPONSE` Payload：

```json
{
  "tick": 160,
  "server_state_hash": "sha256:...",
  "view": {
    "viewer_player_id": 1,
    "tick_rate": 20,
    "match_time_limit_ticks": 3600,
    "match_end_reason": "",
    "players": [],
    "entities": []
  }
}
```

- `server_state_hash` 对完整权威 `WorldState` 计算，不包含表现层状态。
- 玩家快照的 `view.viewer_role=PLAYER`，仅包含己方完整状态；敌方资源、科技、队列不在视图中泄漏。
- 观战快照的 `view.viewer_role=SPECTATOR`、`viewer_player_id=0`，包含双方玩家、资源和全部实体；Payload 额外包含 `server_tick` 与 `delay_ticks`，其中 `tick` 始终不晚于 `server_tick-delay_ticks`。
- `match_time_limit_ticks` 来自比赛锁定的 BalanceProfile；`match_end_reason` 为 `BASE_DESTROYED`、`TIME_LIMIT` 或空字符串。`MATCH_END` Payload 同时携带 `reason`。
- Headless Server 默认保留 60 秒延迟快照历史，按 `WARFIRE_SPECTATOR_SNAPSHOT_INTERVAL_TICKS` 采样；观战者重连或新入只收到当前允许公开的历史快照。
- 当前 P2 基线按单位/建筑 `sight_cells` 过滤当前可见对象，尚未实现“已探索但当前不可见”的迷雾记忆。P1-A 先实现单机 `VisibilityService`/`TeamObservation`；A1 只复用可见性判定，不新增网络协议字段，完整迷雾快照/Delta 后置。

## 6. 安全与限速

- Join Ticket 为 `base64url(payload).base64url(HMAC-SHA256(secret, payload))`，绑定协议版本、Match、Player、Team、Role、过期时间、nonce 和内容目录哈希。
- Spring Boot `JoinTicketService` 与 Godot `WarfireJoinTicketVerifier` 使用固定测试向量完成互操作验证。
- 每个 nonce 只能使用一次；断线重连必须申请新票据。
- 每连接每 Tick 最多接受 8 条命令。
- 非认证连接只能发送 `HELLO`；不能发送命令或请求快照。
- 服务端从 Trusted Match Roster 将 Ticket Player UUID 映射到 Simulation Player/Team；未在 Roster 中的票据、Team Claim 不一致票据均被拒绝。
- `SPECTATOR` 票据不要求进入 Match Roster，也不绑定可控制席位；票据中的 Team 仅为 v1 线上格式占位，认证结果返回 `player_id=0`、`team_id=0`。观战者 Ready/Command 均被只读拒绝。
- 命令仍由 `WarfireCommandRouter`/Simulation 做所有权、资源和规则校验。

## 7. Match Roster

Headless Server 可通过 `WARFIRE_MATCH_CONFIG` 读取只读 JSON：

```json
{
  "match_id": "uuid",
  "map_id": "map.warfire_crossroads",
  "rng_seed": 123,
  "content_catalog_hash": "sha256:...",
  "players": [
    {
      "player_id": "backend-player-uuid",
      "simulation_player_id": 1,
      "team_id": 1,
      "team_slot": 1,
      "civilization_id": "civ.warfire",
      "spawn_id": "spawn.warfire.team1.slot1",
      "controller": "HUMAN"
    }
  ]
}
```

- `controller` 只允许 `HUMAN`/`AI`。
- Simulation ID、Ticket UUID、Team Slot 必须唯一且合法。
- Config Catalog Hash 必须等于服务器加载的 Registry Catalog Hash。
- 未提供 Config 时使用单 Human + AI 的 Legacy Smoke Roster，便于既有重连测试。
- Server ENet Bind IP 由 `WARFIRE_SERVER_BIND_IP` 显式设置，默认 `0.0.0.0`；IPv6 测试可配置 `::`。

## 8. 重连与断线宽限（ADR-0014 已批准：方案 C）

- 服务端常量 `RECONNECT_GRACE_TICKS = TICK_RATE * 90 = 1800`（20 Tick/s），以**模拟 Tick**计；`peer_disconnected` 记录 `disconnected_at_tick`，玩家重新 `HELLO` 时检查 `current_tick - disconnected_at_tick <= 1800`（闭区间）。
- 宽限窗口内同一玩家凭新鲜 Join Ticket 重新 `HELLO`，服务器换绑 Peer 并发送 `RESYNC_RESPONSE` 当前全量授权视图。
- 超过 1800 Tick 后再 `HELLO` 返回 `AUTH_RESULT accepted=false, reason=RECONNECT_WINDOW_EXPIRED`。**ADR-0014 已批准方案 C**：只拒绝本人重连，不挂 AI、不设置 `defeated`、不移除单位/建筑/主基地、不释放席位；席位、单位、建筑、主基地、资源、生产/研究队列保留至比赛结束，世界继续模拟至正常 `BASE_DESTROYED` 或 `TIME_LIMIT` 结算。
- 当前只在玩家再次 `HELLO` 时检查窗口，没有后台超时扫描；比赛开始前 `world.tick` 不推进，启动前断线不会按 90 秒过期。该启动阶段超时应由控制面单独定义。
- 断线期间不接收新命令；断线前已经接受并进入 Simulation 队列的移动/攻击/采集/生产/研究命令继续执行，队列结束后兵力与农民原地待命；未确认命令不由客户端重放；离线期间的应用期 `COMMAND_REJECTED` 不补发，重连以 `RESYNC_RESPONSE` 恢复当前授权状态。
- **ADR-0014 已批准方案 C：保留至比赛结束。** 超窗拒绝本人重连但保留席位与实体至结束，无 AI 托管、判负、席位释放或中途替补；已接受命令继续执行，未确认命令不重放。客户端过期文案明确为“无法重新加入本局”，不得宣称席位已释放；启动前断线不计入比赛内 90 秒。

## 9. 尚未实现

- 生产级私网多实例 Agent：服务发现、Token 轮换、审计、指标、崩溃回收和多区域调度。
- 4V4 多真机、队伍协同、匹配系统、完整异常恢复与网络质量压测。
- 二进制命令/快照编解码、Delta Snapshot、分片、拥塞控制和网络质量自适应。
- 完整战争迷雾记忆、观战 UI/分发、观战带宽预算和 iOS 双设备真机联机验收。
- 战斗、建造完成、死亡、结果和回放通知等其余 `GAME_EVENT` 类型的授权过滤与客户端表现。
