# P3 4V4 网络基线验收

> 状态：4V4 地图、Room Roster、本机 Agent 和 8 客户端 Headless 网络基线已跑通。
> 目标：验证 8 名玩家进入同一权威 Match、各自获得自己的席位和授权视图，并能提交己方命令。

## 1. 验证范围

- 地图：`map.warfire_grand_frontier`。
- 尺寸：64×64 逻辑格，2:1 伪等距表现。
- 队伍：Team 1 / Team 2，各 4 个席位。
- 出生点：8 个稳定 `spawn.warfire.team{1,2}.slot{1..4}`。
- 资源：40 个资源节点，按 180° 旋转逐点镜像，包含食物、木材、黄金。
- 阻挡与移动成本：固定旋转对称网格；中央岩脊形成通路但不能切断基地之间连接。
- 开局：Room 必须两队人数相等、8 名成员全部 Ready，Owner 才能 Start。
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

- `run_grand_frontier_tests.gd`：24 项检查通过。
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
- 内容包：43 文件，root hash 重新计算并通过 Schema/引用/对称/资源站位校验；4V4 BalanceProfile 时限为 6000 Tick。
- Match Result 回调：内部 Token、winner/defeated 写入、`game_match_result`、Room CLOSED 和幂等回调通过 Backend 集成测试。

## 4. 当前限制

- 4V4 只完成 Headless 协议与 Room 控制面基线，尚未完成多台移动设备真实联机和网络质量压测。
- 当前快照仍为全量 JSON，尚未实现 Delta、分片、拥塞控制和客户端带宽预算。
- 暂无 4V4 专属大厅 UI、队伍语音/标记、观战 60 秒延迟和匹配系统。
- 地图平衡仍为原型参数，尚未做长时间 AI/真人混战和资源距离统计冻结。
- 4V4 的 Player 1–8 目前映射为当前 1V1 Simulation 的扩展 Roster；正式队伍协同、共享视野和断线托管规则需继续冻结。
