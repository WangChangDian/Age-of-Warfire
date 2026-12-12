# P2 Headless 网络验收

## 当前范围

- 独立 Godot Headless ENet Server。
- 服务端运行唯一权威 `WarfireSimulationRunner`；Java/客户端不复制规则。
- 客户端命令使用连接身份绑定，不信任 payload 中的玩家/所有者字段。
- 按玩家视野过滤快照，不向客户端发送视野外敌方主基地和敌方资源状态。
- 断线席位保留 90 秒；重连后发送当前全量 `RESYNC_RESPONSE`。
- 比赛结束时输出 `user://network_match_replay.json`。

## 自动验证

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_protocol_tests.gd
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_network_snapshot_tests.gd
./tools/run_network_smoke.sh
```

当前结果：

- Protocol：10 项检查通过，覆盖魔数、版本、长度、序号、确定性编码和命令白名单。
- Snapshot Filter：6 项检查通过，覆盖己方完整实体、敌方主基地隐藏和敌方资源状态不泄漏。
- ENet Smoke：12 项检查通过，覆盖认证、合法命令 ACK、伪造敌方单位命令拒绝、PING/PONG、推进快照和重连全量 RESYNC。

## 运行开发服务器

```bash
WARFIRE_JOIN_TOKEN=local-dev-token \
WARFIRE_SERVER_PORT=17777 \
WARFIRE_MATCH_ID=match.dev.local \
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://scripts/server/server_main.gd
```

## 剩余门禁

- 正式签名票据与 Spring Boot 控制面。
- 客户端 UI 从本地 Simulation 切换到 Server Snapshot 驱动。
- 8 客户端 4V4、观战、延迟、丢包、重连窗口边界和性能压测。
- 二进制协议、Delta 快照和完整迷雾记忆。
