# Game Server Agent 验收

> 状态：本机开发版已实现，并已接入 Spring Boot Room 开局。
> 依据：技术蓝图 §9.3、§14、§15 P5。

## 1. 安全边界

- 默认只监听 `127.0.0.1`，不得直接暴露公网。
- 业务请求必须携带 `X-Warfire-Agent-Token`；Token 从环境变量读取，不写仓库。
- 可执行文件、Godot project、固定参数、日志目录和 UDP 端口范围由 Agent 启动参数确定；请求不能传任意 shell 命令或命令行参数。
- Match 请求必须通过 ID、Hash、Player、Team、Slot、Controller 白名单校验。
- 每个实例使用独立配置文件和日志文件；配置写入后权限为 `0600`。
- Join Ticket Secret 只存在于 Agent 与 Headless Server 环境，不进入 API 响应。
- Match End 回调使用内部 Token；回调 URL 必须为 `http/https`。

## 2. HTTP 契约

### `POST /internal/v1/game-servers`

请求头：

```text
X-Warfire-Agent-Token: <secret>
Content-Type: application/json
```

请求体：

```json
{
  "match_id": "uuid",
  "map_id": "map.warfire_crossroads",
  "map_revision": 1,
  "rng_seed": 123,
  "content_catalog_hash": "sha256:...",
  "protocol_version": 1,
  "tick_rate": 20,
  "result_callback_url": "http://127.0.0.1:8080/internal/v1/matches/<matchId>/result",
  "result_callback_token": "<internal result token>",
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

成功返回 `201`，包含 `instance_id`、`match_id`、`state`、`host`、`port`、`process_id`、`log_path`、`started_at`、`exit_code`。

### `GET /internal/v1/game-servers/{instanceId}`

返回 `STARTING`、`RUNNING`、`EXITED` 或 `STOPPED`。

### `POST /internal/v1/game-servers/{instanceId}/stop`

先 SIGTERM 整个进程组，5 秒后仍未退出则 SIGKILL。

### `GET /internal/v1/health`

无业务 Token，仅供本机监管探活。

## 3. 启动与接线

```bash
export WARFIRE_AGENT_TOKEN='<at least 24 chars>'
export WARFIRE_JOIN_TICKET_SECRET='<at least 24 chars>'

python3 tools/agent/game_server_agent.py \
  --host 127.0.0.1 --port 18100 \
  --advertise-host 127.0.0.1 --bind-ip 0.0.0.0 \
  --port-range 17980-17999 --max-instances 4 \
  --godot-bin /Applications/Godot.app/Contents/MacOS/Godot \
  --project-root "$PWD/game/godot" \
  --log-dir /tmp/warfire-game-server-agent
```

Backend 使用 `WARFIRE_GAME_SERVER_AGENT_URL` 与 `WARFIRE_GAME_SERVER_AGENT_TOKEN` 接入。未配置 Agent URL 时，保持静态 `WARFIRE_GAME_SERVER_HOST/PORT` 回退。

## 4. 自动验证

```bash
python3 tools/agent/test_game_server_agent.py
./tools/run_backend_dev_smoke.sh
./tools/run_backend_4v4_smoke.sh
```

## 5. 当前结果

- Agent 模拟进程测试通过：未授权拒绝、Match 校验、端口分配、`RUNNING` 状态、停止和状态查询。
- Room 开局已真实经过 Agent：Backend 创建 Match/Roster → Agent 分配端口并启动 Godot → Backend 保存 endpoint → 票据被该 Headless 进程认证。
- 两客户端与八客户端链路均完成 Ready、Tick 推进、己方命令 ACK 和越权命令拒绝。
- 临时实例由 Smoke cleanup 停止，无残留 Godot 进程。
- 内部 Match Result API 的 winner/defeated、结果表、Match ENDED、Room CLOSED 和幂等回调已通过 Backend 集成测试。

## 6. 后续门禁

- Agent 状态目前保存在单进程内存；多 Agent 部署需要服务发现和持久实例目录。
- 需要补充 Agent Token 轮换、请求速率限制、审计日志、CPU/内存指标和崩溃自动回收。
- 生产环境由 Supervisor/Systemd/Kubernetes 管理 Agent；Agent 再为每场比赛隔离 Godot 进程。
- 当前只实现本机进程执行，云端 Agent 分配、私网 mTLS 和多区域调度尚未实现。
