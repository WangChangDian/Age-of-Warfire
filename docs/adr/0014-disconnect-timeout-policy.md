# ADR-0014：断线宽限期后的托管、判负与席位处理策略

- 状态：**提议（待项目负责人批准；批准前保持当前实现，不修改权威玩法规则）**
- 日期：2026-12-16
- 提出人：项目负责人与 Codex
- 关联版本：技术设计蓝图 v1.4、`docs/gameplay/GAMEPLAY_SPEC.md`、`docs/protocol/GAME_PROTOCOL.md`、`docs/testing/NETWORK_AND_BACKEND.md`

## 背景与问题

当前 Headless Server 在 `game/godot/scripts/server/headless_game_server.gd` 中定义 `RECONNECT_GRACE_TICKS = WarfireWorldState.TICK_RATE * 90`，当前为 20 Tick/s × 90 = **1800 模拟 Tick**。但当前 90 秒并不是完整的“超时后托管/判负/释放席位”规则，而只是**重连认证窗口**：

- ENet `peer_disconnected` 发生时记录 `disconnected_at_tick`；玩家再次 `HELLO` 时按 `simulation.world.tick - disconnected_at_tick <= 1800` 检查（闭区间）。
- `<= 1800`：允许鲜票重连，重新绑定 Peer，发送 `RESYNC_RESPONSE`。
- `> 1800`：只返回 `AUTH_RESULT accepted=false, reason=RECONNECT_WINDOW_EXPIRED`；**不挂 AI、不设 `defeated`、不移除单位/建筑/主基地、不释放席位**，模拟仍按固定 Tick 继续，直到正常胜负或时限结算。
- 当前没有后台超时扫描器；只有玩家再次 `HELLO` 才触发窗口检查。
- 比赛开始前 `world.tick` 不推进，启动阶段断线不会按 90 秒过期。
- 客户端自动重连按墙钟最多 6 次/60 秒，和服务端 1800 模拟 Tick 的时基不同。
- 当前 UI 文案曾错误显示“战场席位已释放”；该文案已改为“无法重新加入本局”，但权威规则尚未变更。

在 4V4 中，单人断线后若永久 AFK，队友将承受 3v4，且无人基地仍参与时限评分；若直接超时判负，需要明确定义个人失败、队伍胜负、时限指标、回放事件和 Backend 结果持久化；若释放席位，还需要目前不存在的中途加入/替补协议。因此在进入 P2/P3 产品化前，必须由项目负责人冻结 90 秒之后的政策。

## 当前实现边界（批准前保持不变）

- 赛中断线：0–1800 Tick 为认证宽限，允许重连；1801 Tick 起拒绝本人重连，但席位、控制实体与世界状态保留至比赛结束。
- 启动前断线：不计入比赛内 90 秒；后续可由控制面单独定义启动超时。
- 已排队/已接受命令：断线不取消，继续由权威 Simulation 执行；未确认命令不由客户端重放。
- 离线期间的应用期 `COMMAND_REJECTED` 不补发；重连以 `RESYNC_RESPONSE` 恢复当前全量视图。
- 赛后重连：当前未单独冻结，需随本 ADR 一并明确。

## 候选方案

| 方案 | 超过 1800 Tick 后的行为 | 优点 | 主要代价与风险 |
|---|---|---|---|
| **A. AI 托管至恢复/基地被毁**（推荐目标） | 服务端确定性 AI 接管该玩家；原玩家在比赛结束前重连可恢复控制；主基地被毁后停止托管，剩余实体按现行规则保留 | 不把 4V4 直接变成 3v4；避免掉线即送分；复用现有 Simulation 命令通道，无需中途替补 | 需要队伍级、观察受限、确定性的托管 AI；需定义 AI 与人类切换 Tick、AI 已排队命令、回放事件与兼容策略 |
| **B. 超时判负/释放席位** | 1801 Tick 将玩家标记为个人 `defeated` 并拒绝重连；是否释放席位待定 | 规则直观，能结束 AFK 送分 | 首发不支持中途加入；当前 `defeated` 从未赋值，`submit_command` 未检查，时限指标仍会计入其基地/军队；需新增结果原因、回放事件和 Backend 持久化；4V4 会立即变 3v4 |
| **C. 保留至比赛结束**（当前实现） | 1801 Tick 后拒绝本人重连，但保留席位、单位、建筑、基地并继续模拟；无 AI、无判负、无释放 | 改动最小，兼容旧回放，当前即可工作 | 断线玩家永久 AFK，其无人基地和军队仍参与时限评分；对 4V4 竞技公平性较差；仅适合作为过渡/回滚策略 |

## 推荐决策（待批准）

推荐采用 **方案 A**，并把 **方案 C 作为可配置回滚策略**（锁定在 Match Rules 中，旧比赛按原策略解释）。本 ADR 批准前不实现任何方案 A/B 的权威规则改动。

建议批准的参数与语义：

1. **宽限阈值**：`reconnect_grace_ticks` 默认 1800，作为锁定 Match Rules 的配置项，不再仅依赖代码常量；`delta <= 1800` 仍为宽限，`delta >= 1801` 进入 AI 托管。
2. **重连与恢复**：AI 托管期间允许原玩家凭新鲜 Join Ticket 重连，在确定 Tick 停止托管 AI 并把控制权交还人类；人类恢复后不得重复执行 AI 已排队命令，命令顺序必须进入权威 replay 记录。
3. **AI 约束**：托管 AI 在服务端执行，使用固定 Seed/确定性决策，只读取 `TeamObservation` 与允许的地图静态信息；4V4 必须支持敌方队伍多目标，不能沿用单人 AI 的硬编码敌方玩家假设；不得读取客户端 AI 难度或隐藏敌方实时状态。
4. **结束条件**：保持现行胜利目标与 `BASE_DESTROYED` / `TIME_LIMIT` 结算原因；主基地被毁后按 `GAMEPLAY_SPEC.md` 规则处理剩余实体，不再继续建造/生产主基地专属内容。是否新增个人超时判负原因不在本提案中默认引入。
5. **席位**：托管期间不释放席位，不开放给队友或新玩家；首发不支持中途替补。若要释放/替补，必须另立 ADR 并新增中途加入协议。
6. **启动前断线**：不与比赛内 90 秒混用；由控制面/大厅定义独立的准备超时与取消规则，但不改变已开局比赛规则。
7. **可见状态**：若托管状态进入玩家可见状态或 `WorldState` 规范化字段，必须同步快照 Schema、`SIMULATION_VERSION` 与回放兼容策略；切换事件需可复现，并在客户端显示“AI 托管中/已恢复控制”，不得静默切换。
8. **回放**：AI 命令、断线 Tick、托管开始/结束 Tick 和重连恢复 Tick 进入可复现事件/命令流；固定 Seed、固定输入下最终 Hash 必须一致。旧回放按原规则/原策略版本读取，不静默套用新策略。

## 影响范围

- **模式与规则**：Simulation/WorldState/PlayerState（若持久化控制模式）、胜负/时限统计与 `GAMEPLAY_SPEC.md`。
- **网络**：Headless Server 的断线状态机、`HELLO` 重连、`RESYNC_RESPONSE`、快照与 `MATCH_END`；`GAME_PROTOCOL.md` 的 reason/语义表；客户端 Battle 状态提示与重连窗口。
- **AI**：`WarfireSimpleAIController` 或新的确定性托管控制器，必须支持 1V1–4V4 敌方队伍与观察视图；不得影响单机 AIProfile。
- **回放**：命令序列、托管/恢复事件、检查点和旧回放兼容版本。
- **Backend**：若方案 A 不改变团队胜负原因，`game_match_result` 无需新增列；若未来需要个人超时判负持久化，必须新增迁移、结果回调和测试。
- **Agent/Match Config**：若 `reconnect_grace_ticks`/`disconnect_policy` 需要配置化，通过 Match Rules 锁定并传入 `WARFIRE_MATCH_CONFIG`，不放在客户端或 Java 规则里。
- **内容 Schema**：本 ADR 不新增内容包 Definition 字段；若后续需要托管 AIProfile，必须按内容规范同步 Schema、模板、Validator、Registry、Studio Inspector 与测试。

## 兼容与迁移

- 旧比赛/回放：保留当前“90 秒认证窗口 + 超时保留至结束”的规则版本，不在未迁移时改变旧回放语义。
- 新比赛：由 Match Rules 记录 `disconnect_policy` 与 `reconnect_grace_ticks`；只有双方/全员规则锁定后才启用方案 A。
- 若采用方案 A 且不修改 `WorldState` 规范化字段，可避免世界 Hash 变更；若增加控制模式字段或事件流，必须升级 `SIMULATION_VERSION` 并保留旧版本读取路径。
- 回滚：控制面把新比赛的 `disconnect_policy` 切回 `RETAIN_UNTIL_END`（方案 C）即可；已开局比赛继续使用其锁定的策略，不迁移已有比赛数据。

## 验证与回滚要求

批准并实现方案 A 时至少新增/通过：

1. 1800 Tick 边界（`<=1800` 重连成功、`>=1801` 进入托管）与启动前断线不错误计时。
2. 断线期间席位、单位、建筑、主基地、资源、生产/研究队列保留；已接受命令只执行一次，未确认命令不重放。
3. 4V4 托管 AI 只读 `TeamObservation`，不读取隐藏敌方实时状态；不误伤队友；多目标选择确定。
4. 托管后原玩家重连在确定 Tick 恢复控制；AI 排队命令不重复执行；重复断线/重连幂等。
5. `BASE_DESTROYED` / `TIME_LIMIT` 结算与现行规则一致；必要时明确个人超时判负的结果原因。
6. Replay/检查点：AI 命令与托管切换事件可复现，固定 Seed/命令下最终 Hash 一致；旧回放仍可读取。
7. `tools/run_network_smoke.sh`、`tools/run_network_4v4_smoke.sh`、`tools/run_online_ui_lan_smoke.sh`、Battle/Backend 4V4 Smoke、`tools/ci.sh --full` 无回归。
8. 回滚演练：把策略切换为 `RETAIN_UNTIL_END`，确认已开局比赛按锁定策略完成且无数据迁移。

## 本次不做的内容

- 不修改 90 秒/1800 Tick 阈值、不新增托管 AI、不改变 `defeated`/胜负/时限语义。
- 不新增中途替补/席位释放协议。
- 不修改客户端 AI 难度、内容包、Catalog Hash、`simulation_version` 或网络协议版本。
- 仅修正 UI 过期文案并归档 4V4 真机/多客户端 LAN 证据；等待项目负责人批准后再实施权威规则。
