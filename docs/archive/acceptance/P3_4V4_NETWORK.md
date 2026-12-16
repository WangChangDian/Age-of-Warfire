# P3 4V4 网络基线验收

> 状态：4V4 地图、Room Roster、本机 Agent 和 8 客户端 Headless 网络基线已跑通；2026-12-16 新增 1 台 iPhone 11 + 7 个桌面/Headless 真实 Boot/Battle UI 驱动的真实 LAN 4V4 全链路（自动注入，不是 8 台物理设备）。
> 目标：验证 8 名玩家进入同一权威 Match、各自获得自己的席位和授权视图，并能提交己方命令。

## 1. 验证范围

- 地图：`map.warfire_grand_frontier`。
- 尺寸：64×64 逻辑格，2:1 伪等距表现。
- 队伍：Team 1 / Team 2，各 4 个席位。
- 出生点：8 个稳定 `spawn.warfire.team{1,2}.slot{1..4}`。
- 资源：40 个资源节点，按 180° 旋转逐点镜像，包含食物、木材、黄金。
- 阻挡与移动成本：固定旋转对称网格；中央岩脊形成通路但不能切断基地之间连接。
- 开局：`RoomService.start()` 要求两队人数相等且全员 Ready；4V4 正式验收流程由房主客户端额外等待 8 名成员到齐（4/4）后才点击 Start。
- Agent：一次 Match 启动一个独立 Headless 进程，返回独立 UDP Endpoint。
- 客户端：每名玩家使用自己的 Join Ticket；Snapshot 只能看到自己的玩家状态和当前视野。

## 2. 自动验证

```bash
.venv/bin/python tools/validate_content_pack.py game/godot/data/content_packs/core.base
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --script res://tests/run_grand_frontier_tests.gd
./tools/run_network_4v4_smoke.sh
./tools/run_backend_4v4_smoke.sh
```

## 3. 当前结果

- `run_grand_frontier_tests.gd`：29 项检查通过。
  - 8 玩家、8 主基地、40 资源节点；
  - 64×64 逻辑尺寸；
  - 两队基地路径连通；
  - 每名玩家均存在可操作主基地。
- 直接 Headless 4V4 Smoke：
  - 8 个客户端全部 `ROSTER CLIENT PASSED`；
  - 每客户端 19 项检查；
  - 8 个认证席位分别绑定 Player 1–8 / Team 1–2；
  - 8 人 `MATCH_READY` 后服务器推进 Tick；
  - 每人执行己方命令，越权单位命令被拒绝；每人收到仅属于自己的应用期 `COMMAND_REJECTED GAME_EVENT`。
- Battle 4V4 Smoke：
  - 真实 `Battle.tscn` 作为 Player 1/Team 1；
  - 7 个 Headless 客户端占满剩余席位；
  - Battle UI QA 收到 8 人视野快照并成功提交采集命令；
  - 其余 7 客户端全部通过。
- Backend 4V4 Smoke：
  - 8 个游客 Token、Room `slotsPerTeam=4`、自动分队 4/4；
  - 8 人 Ready、Owner Start；
  - Agent 分配 Headless Endpoint 并启动 8-Human Roster；
  - 8 张 API Join Ticket 被 Server 接受；
  - 8 客户端全部通过，服务器日志显示 `players=8 humans=8` 与 `MATCH_START`。
- 内容包：60 文件、版本 `0.2.1`（root hash `sha256:c516d5d1...d1913`），通过 Schema/引用/对称/资源站位校验；`balance.4v4.prototype.json` 时限为 18000 Tick（15 分钟）。
- Match Result 回调：内部 Token、winner/defeated 写入、`game_match_result`、Room CLOSED 和幂等回调通过 Backend 集成测试。

## 4. 2026-12-16 真机 + 多客户端 LAN 4V4 验收

- 拓扑：1 台 iPhone 11（UDID `00008030-0009203A263B402E`，LAN Debug QA IPA `bd991ee...`，CoreDevice HID 自动注入）+ 7 个在 Mac 上以隔离 `HOME`/独立 `user://` 运行的真实 Godot Boot/Battle UI 驱动进程（1 owner + 6 member，`--headless`，使用生产 `Boot.tscn`/`OnlineLobbyPanel`/`Battle.tscn`/`WarfireBackendClient`，不使用测试 fake transport）。这是 **1 台物理设备 + 7 个本机 UI 客户端**，不是 8 台物理设备。
- 链路：Mac LAN `192.168.110.177`，Spring Boot `*:8080` → Agent HTTP `*:18112`（`advertise-host=192.168.110.177`、`bind-ip=0.0.0.0`）→ Headless UDP `18021`。
- 房间：`map.warfire_grand_frontier`、`slotsPerTeam=4`、房间码 `EF8AEA31`、room id `1f4decde-1a8d-4eb3-85ba-17ed50ed8bf3`。
- 结果：iPhone 房间页显示 `8/8`、Team 1 `4/4`、Team 2 `4/4`；Server 日志 `players=8 humans=8`、8 个 `WARFIRE_SERVER_AUTH`、8 个 `READY`、`MATCH_START tick=0 connected_humans=8`。
- 命令：7 个桌面 UI 客户端均输出 `WARFIRE_4V4_CLIENT_COMMAND ... accepted=true`；iPhone 点击食物资源后显示“采集命令已下达”，食物 300→490→770；显示 4V4 时限 `15:00`。
- 重连：owner 在 Server Tick 1104 断开后通过 `GET /rooms/{id}/join-ticket` 获取新票重连，Server 记录同一 `ticket_player` 的新 Peer `AUTH`；客户端日志 `WARFIRE_NETWORK_RECONNECT_SUCCESS attempts=1`、重连后命令 `accepted=true`、`WARFIRE_4V4_CLIENT_RECONNECTED id=owner attempts=1 tick=1108`（客户端 tick 与 Server 记录为观测时点差）。
- 退出：7 个桌面客户端均返回大厅并输出 `WARFIRE_4V4_CLIENT_COMPLETE ... reconnect_successes=0/1`，iPhone 点击“退出”回到 Boot 大厅；Server 记录全部席位断开。
- 观察项：7 个桌面客户端同时退出时，Server 日志出现若干 `Unable to send packet on channel 0, max channels: 0`（断开竞态噪声）；不影响本局 8 人认证、快照、命令 ACK、owner 鲜票重连或客户端清理，列为后续 Server 广播清理项。
- 证据：`~/.warfire/smoke/p2p3-4v4-lan-20261216/EVIDENCE.md`、`run2/logs/`、`server-4v4-match.log`、`iphone2/` 截图。

## 5. 当前限制

- 已完成 4V4 Headless 基线与 **1 台 iPhone 11 + 7 个本机 Boot/Battle UI 驱动**的真实 LAN 全链路；本机 `tools/run_weak_network_smoke.sh` 已覆盖 1V1 回环的延迟/抖动/丢包/重复包、鲜票重连与单次 ACK（证据 `~/.warfire/smoke/p2p3-weak-network-20261216/EVIDENCE.md`）；尚未完成 8 台物理设备、Android 真机（OPPO PFVM10 adb 已连接、Wi-Fi radio 开启但未关联/无 IP/默认路由，历史 ColorOS 安装安全验证阻塞）、4V4 真机弱网/带宽矩阵和真实手指触控。
- 当前快照仍为全量 JSON，尚未实现 Delta、分片、拥塞控制和客户端带宽预算。
- 暂无 4V4 专属大厅 UI、队伍语音/标记、观战 60 秒延迟和匹配系统。
- 地图平衡仍为原型参数，尚未做长时间 AI/真人混战和资源距离统计冻结。
- 4V4 的 Player 1–8 映射为当前 Simulation 的扩展 Roster；正式队伍协同体验、更多地图平衡与断线后的托管/判负策略仍需冻结。
- **断线策略待批准**：当前实现仅提供 1800 Tick（90 模拟秒）重连认证窗口，超时后保留席位/实体至比赛结束；ADR-0014 提议 AI 托管至恢复/基地被毁并允许原玩家恢复，状态为“提议/待项目负责人批准”，批准前不得实施或描述为已生效。
